"""MSDS 조회·검사의 리디렉션 처리와 요청 간격을 네트워크 없이 시험한다.

무엇을: 127.0.0.1에 작은 서버를 띄워 302 → 200(PDF 헤더)을 흉내 내고,
  ① 리디렉션으로 가는 요청도 같은 호스트 간격(REQUEST_DELAY_SECONDS)을 지키는지
  ② 검사기의 HEAD는 리디렉션 뒤에도 HEAD, Range GET은 리디렉션 뒤에도 Range가 붙는지
  ③ 대정화금처럼 200 octet-stream에 filename=""이면 실패로 보는지
  ④ 조회(fetch)도 리디렉션 간격을 지키는지 본다.
어떻게: py -3 scripts/test_msds_redirects.py   (표준 라이브러리 unittest, 몇 초)
검증: 종료 코드 0, "OK".
"""
from __future__ import annotations

import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_msds_links  # noqa: E402
import msds_sources  # noqa: E402

TEST_DELAY_SECONDS = 0.3  # 시험이 빨리 끝나도록 간격만 줄인다(규칙은 같다)
SLACK_SECONDS = 0.02


class FakeSite(BaseHTTPRequestHandler):
    """/r → /pdf 302, /pdf = 200 PDF, /empty = 200 octet-stream filename="", /nohead = HEAD 405 · GET 302 → /pdf."""

    log: list[tuple[float, str, str, str | None]] = []

    def _record(self) -> None:
        FakeSite.log.append((time.time(), self.command, self.path, self.headers.get("Range")))

    def _send(self, code: int, headers: dict[str, str], body: bytes = b"") -> None:
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _route(self) -> None:
        self._record()
        if self.path == "/r" or (self.path == "/nohead" and self.command == "GET"):
            self._send(302, {"Location": "/pdf"})
        elif self.path == "/nohead":
            self._send(405, {"Content-Type": "text/html"})
        elif self.path == "/pdf":
            self._send(200, {"Content-Type": "application/octet-stream",
                             "Content-Disposition": 'attachment; filename="x_R1.pdf"'}, b"%PDF-1.4")
        elif self.path == "/empty":
            self._send(200, {"Content-Type": "application/octet-stream",
                             "Content-Disposition": "attachment; filename=\"\"; filename*=UTF-8''"})
        elif self.path == "/page":
            self._send(200, {"Content-Type": "text/html; charset=utf-8"}, "<h3>시험</h3>".encode())
        elif self.path == "/to-page":
            self._send(302, {"Location": "/page"})
        else:
            self._send(404, {"Content-Type": "text/html"})

    do_GET = _route
    do_HEAD = _route

    def log_message(self, *args) -> None:  # 시험 출력 조용히
        pass


class RedirectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeSite)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.saved_delay = msds_sources.REQUEST_DELAY_SECONDS
        msds_sources.REQUEST_DELAY_SECONDS = TEST_DELAY_SECONDS

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        msds_sources.REQUEST_DELAY_SECONDS = cls.saved_delay

    def setUp(self) -> None:
        FakeSite.log.clear()

    def assert_spaced(self) -> None:
        times = [entry[0] for entry in FakeSite.log]
        gaps = [later - earlier for earlier, later in zip(times, times[1:])]
        self.assertTrue(gaps, "요청이 두 번 이상이어야 한다")
        self.assertGreaterEqual(min(gaps), TEST_DELAY_SECONDS - SLACK_SECONDS, f"간격 {gaps}")

    def test_head_redirect_keeps_head_and_waits(self) -> None:
        result = check_msds_links.check_link(self.base + "/r", msds_sources.Pacer())
        self.assertTrue(result["ok"], result)
        self.assertEqual([(m, p) for _, m, p, _ in FakeSite.log], [("HEAD", "/r"), ("HEAD", "/pdf")])
        self.assert_spaced()

    def test_get_fallback_keeps_range_and_waits(self) -> None:
        result = check_msds_links.check_link(self.base + "/nohead", msds_sources.Pacer())
        self.assertTrue(result["ok"], result)
        self.assertEqual([(m, p) for _, m, p, _ in FakeSite.log],
                         [("HEAD", "/nohead"), ("GET", "/nohead"), ("GET", "/pdf")])
        self.assertEqual([r for _, m, _, r in FakeSite.log if m == "GET"], ["bytes=0-2047"] * 2)
        self.assert_spaced()

    def test_empty_attachment_fails(self) -> None:
        result = check_msds_links.check_link(self.base + "/empty", msds_sources.Pacer())
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["http_status"], 200)

    def test_fetch_follows_redirect_with_wait(self) -> None:
        saved_cache = msds_sources.CACHE
        with tempfile.TemporaryDirectory() as folder:
            msds_sources.CACHE = Path(folder)
            try:
                text = msds_sources.fetch(self.base + "/to-page", "test/page")
            finally:
                msds_sources.CACHE = saved_cache
        self.assertIn("시험", text)
        self.assertEqual([(m, p) for _, m, p, _ in FakeSite.log], [("GET", "/to-page"), ("GET", "/page")])
        self.assert_spaced()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    unittest.main(verbosity=2)
