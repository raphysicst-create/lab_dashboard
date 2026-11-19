"""MSDS 링크 데이터(output/msds/msds_links.json)를 검사하고 링크가 살아 있는지 확인한다.

무엇을: 177건 모두 status가 넷(확인됨·공공만·해당 없음·미확인) 중 하나이고 빈 칸이 없는지 보고,
  확인됨·공공만 약품의 링크마다 HEAD(안 되면 Range 0-2047 GET)로 응답 헤더만 본다: 상태 코드와 Content-Type,
  그리고 application/octet-stream·file/unknown이면 Content-Disposition의 파일 이름이 .pdf인지(대정화금은 파일이 없을 때도
  200 octet-stream에 filename=""을 준다). 본문은 읽지 않고 PDF를 저장하지 않는다.
  같은 호스트 요청 사이는 msds_sources.REQUEST_DELAY_SECONDS(1.2초) 이상 쉬고(3xx로 가는 요청도),
  호스트를 번갈아 부른다. 리디렉션 처리와 간격은 py -3 scripts/test_msds_redirects.py로 시험한다.
  결과(checked_at·http_status·content_type)는 JSON에 다시 쓰고, 상태별 개수를 출력한다.
어떻게:
  py -3 scripts/check_msds_links.py            # 새 실행. 시간 제한에 걸리면 종료 코드 2
  py -3 scripts/check_msds_links.py --resume   # 같은 실행을 이어서(이미 확인한 링크는 건너뜀)
  py -3 scripts/check_msds_links.py --offline  # 네트워크 없이 형식만 검사
검증: 완료 기준 1 = 위 첫 명령(또는 --resume 이어서) → 종료 코드 0과 상태별 개수.
  종료 코드: 0 통과 · 1 형식 오류나 죽은 링크 · 2 시간 제한으로 멈춤(--resume로 이어서).
진행 상태는 tmp/msds_check_state.json에 링크마다 바로 쓴다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path

from msds_sources import Pacer, polite_request

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "output/msds/msds_links.json"
STATE = ROOT / "tmp/msds_check_state.json"
EXPECTED_COUNT = 177
STATUSES = ("확인됨", "공공만", "해당 없음", "미확인")
LINKED_STATUSES = ("확인됨", "공공만")
LINK_FIELDS = ("supplier", "url", "kind")
KINDS = ("제조사", "공공")
DEFAULT_MAX_SECONDS = 540  # Bash 한 번 10분 제한 안쪽
OK_TYPES = ("application/pdf", "application/octet-stream", "file/unknown", "text/html")
# 이름 없는 이진 파일 형식: 첨부 파일 이름이 .pdf여야 통과(삼현제약 자료실은 file/unknown을 준다)
ATTACHMENT_TYPES = ("application/octet-stream", "file/unknown")
KST = timezone(timedelta(hours=9))


def now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def format_errors(records: list[dict]) -> list[str]:
    """빈 칸·상태값·링크 형식을 검사한다(네트워크 없음)."""
    errors = []
    if len(records) != EXPECTED_COUNT:
        errors.append(f"건수 {len(records)} ≠ {EXPECTED_COUNT}")
    if len({r.get("id") for r in records}) != len(records):
        errors.append("id 중복")
    for r in records:
        tag = f"{r.get('id')} {r.get('name')}"
        for field in ("id", "name", "status", "note"):
            if not r.get(field):
                errors.append(f"{tag}: {field} 빈 칸")
        if r.get("status") not in STATUSES:
            errors.append(f"{tag}: status '{r.get('status')}'")
        if r.get("status") in LINKED_STATUSES:
            if not r.get("cas") or not r.get("cas_source"):
                errors.append(f"{tag}: cas·cas_source 빈 칸")
            kinds = [l.get("kind") for l in r.get("links", [])]
            if "공공" not in kinds and r["status"] == "공공만":
                errors.append(f"{tag}: 공공만인데 공공 링크 없음")
            if r["status"] == "확인됨" and "제조사" not in kinds:
                errors.append(f"{tag}: 확인됨인데 제조사 링크 없음")
            if r["status"] == "공공만" and "제조사" in kinds:
                errors.append(f"{tag}: 공공만인데 제조사 링크 있음")
        for l in r.get("links", []):
            if any(not l.get(f) for f in LINK_FIELDS) or l.get("kind") not in KINDS:
                errors.append(f"{tag}: 링크 칸 오류 {l}")
            elif not l["url"].startswith("https://"):
                errors.append(f"{tag}: https 아님 {l['url']}")
    return errors


def request(url: str, method: str, pacer: Pacer) -> tuple[int, str, str]:
    """상태 코드·Content-Type·Content-Disposition 헤더만 돌려준다. 본문은 읽지 않는다.
    GET은 Range 0-2047로 보낸다. 3xx는 polite_request가 같은 method·Range로 직접 따라가며 매번 쉰다."""
    headers = {"Range": "bytes=0-2047"} if method == "GET" else {}
    status, found, _, _ = polite_request(url, pacer, method, headers, read_body=False)
    if found is None:
        return status, "", ""
    return status, found.get("Content-Type", ""), found.get("Content-Disposition", "")


def attachment_is_pdf(disposition: str) -> bool:
    """'attachment; filename="x.pdf"'처럼 헤더의 파일 이름이 .pdf인가. 대정화금은 파일이 없으면 filename=""을 준다."""
    names = re.findall(r"filename\*?=(?:UTF-8'')?\"?([^\";]*)", disposition, re.I)
    return any(name.strip().lower().endswith(".pdf") for name in names)


def interleave_hosts(urls: list[str]) -> list[str]:
    """호스트를 번갈아 부르도록 순서를 바꾼다(한 업체에 몰리지 않게)."""
    by_host: dict[str, list[str]] = {}
    for url in urls:
        by_host.setdefault(urllib.parse.urlsplit(url).netloc, []).append(url)
    queues = list(by_host.values())
    ordered = []
    while any(queues):
        for queue in queues:
            if queue:
                ordered.append(queue.pop(0))
    return ordered


def check_link(url: str, pacer: Pacer) -> dict:
    """HEAD → (2xx가 아니면) Range GET. 헤더만으로 판정한다.
    통과 = 2xx이고 Content-Type이 PDF·HTML, 또는 octet-stream이면서 Content-Disposition 파일 이름이 .pdf."""
    try:
        status, ctype, disposition = request(url, "HEAD", pacer)
    except Exception as error:  # 연결 오류는 GET으로 다시 본다
        status, ctype, disposition = 0, f"HEAD 오류: {error}", ""
    if not 200 <= status < 300:
        try:
            status, ctype, disposition = request(url, "GET", pacer)
        except Exception as error:
            status, ctype, disposition = 0, f"GET 오류: {error}", ""
    kind = ctype.split(";")[0].strip().lower()
    ok = 200 <= status < 300 and kind in OK_TYPES
    if kind in ATTACHMENT_TYPES:
        ok = ok and attachment_is_pdf(disposition)
    return {"checked_at": now(), "http_status": status, "content_type": ctype,
            "content_disposition": disposition, "ok": ok}


def load_state(resume: bool) -> dict:
    if resume and STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"run_started": now(), "results": {}}


def save_state(state: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def check_all(records: list[dict], state: dict, max_seconds: float) -> bool:
    """모든 링크를 확인한다. 시간 제한에 걸리면 False."""
    urls = [l["url"] for r in records if r["status"] in LINKED_STATUSES for l in r["links"]]
    todo = interleave_hosts([u for u in dict.fromkeys(urls) if u not in state["results"]])
    print(f"링크 {len(set(urls))}개 중 남은 {len(todo)}개 확인 (실행 시작 {state['run_started']})", flush=True)
    started, pacer = time.time(), Pacer()
    for index, url in enumerate(todo, 1):
        if time.time() - started > max_seconds:
            save_state(state)
            return False
        state["results"][url] = check_link(url, pacer)
        save_state(state)
        if index % 25 == 0:
            print(f"  {index}/{len(todo)}", flush=True)
    return True


def apply_results(records: list[dict], state: dict) -> list[str]:
    """확인 결과를 JSON 링크 칸에 쓰고 죽은 링크 목록을 돌려준다."""
    dead = []
    for r in records:
        for l in r["links"]:
            result = state["results"].get(l["url"])
            if not result:
                continue
            l.update(checked_at=result["checked_at"], http_status=result["http_status"],
                     content_type=result["content_type"])
            if r["status"] in LINKED_STATUSES and not result["ok"]:
                dead.append(f"{r['name']} · {l['supplier']} · {result['http_status']} {result['content_type']} · {l['url']}")
    return dead


def print_counts(records: list[dict]) -> None:
    counts = {s: sum(1 for r in records if r["status"] == s) for s in STATUSES}
    print("상태별 개수:", " · ".join(f"{s} {n}" for s, n in counts.items()), f"(합계 {sum(counts.values())})")
    for kind, label in (("제조사", "제조사 링크"), ("공공", "공공 링크")):
        n = sum(1 for r in records if any(l["kind"] == kind for l in r["links"]))
        print(f"  {label}가 있는 약품: {n}")
    suppliers: dict[str, int] = {}
    for r in records:
        for name in {l["supplier"] for l in r["links"]}:
            suppliers[name] = suppliers.get(name, 0) + 1
    print("  업체별 약품 수:", ", ".join(f"{k} {v}" for k, v in sorted(suppliers.items(), key=lambda x: -x[1])))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="MSDS 링크 데이터 검사")
    parser.add_argument("--resume", action="store_true", help="tmp/msds_check_state.json의 실행을 이어서")
    parser.add_argument("--offline", action="store_true", help="네트워크 없이 형식만 검사")
    parser.add_argument("--max-seconds", type=float, default=DEFAULT_MAX_SECONDS)
    args = parser.parse_args()

    records = json.loads(DATA.read_text(encoding="utf-8"))
    errors = format_errors(records)
    for e in errors:
        print("형식 오류:", e)
    print_counts(records)
    if args.offline:
        return 1 if errors else 0

    state = load_state(args.resume)
    if not check_all(records, state, args.max_seconds):
        print(f"시간 제한({args.max_seconds:.0f}초)으로 멈춤. 이어서: py -3 scripts/check_msds_links.py --resume")
        return 2
    dead = apply_results(records, state)
    DATA.write_text(json.dumps(records, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for d in dead:
        print("죽은 링크:", d)
    checked = len(state["results"])
    failed = sum(1 for result in state["results"].values() if not result["ok"])
    print(f"링크 확인 {checked}개 · 통과 {checked - failed} · 실패 {failed} · 실행 {state['run_started']} ~ {now()}")
    return 1 if errors or dead else 0


if __name__ == "__main__":
    sys.exit(main())
