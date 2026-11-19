"""MSDS 받는 곳 안내(output/msds/supplier_access.json)를 검사한다.

무엇을:
  (1) 칸 검사: 필수 업체(REQUIRED_IDS)가 모두 있고, 업체·access마다 필수 칸이 비지 않았는지.
      칸을 못 채웠으면 "확인 불가"로 시작하고 이유가 붙어야 한다(글자만 "확인 불가"면 실패).
  (2) 원자료 검사: walkthrough_raw에 적힌 원자료 파일이 있고, access마다 evidence(마지막 화면에 보이는 글자)가
      그 원자료 안에 그대로 있는지.
  (3) 주소 검사: url이 http(s)인 access와 fallback.url마다 한 번씩만 요청한다(HEAD, 405·403이면 GET 한 번). 모든 요청은
      research_requests.logged_request(robots·같은 호스트 1.5초 간격·예산·기록)로 보내고, 기록은
      tmp/msds-access/request-log.jsonl. 2xx 또는 정상 3xx(따라가서 2xx)면 통과.
  (4) 요청 기록 예절 검사(check_request_log.check)도 같이 돈다.
어떻게: py -3 scripts/check_supplier_access.py            # 전부
       py -3 scripts/check_supplier_access.py --only-new # 앞 실행에서 통과한 주소는 재사용, 새·바뀐 주소만 요청
       py -3 scripts/check_supplier_access.py --offline  # (1)(2)만, 네트워크 없음
검증: 종료 코드 0 = 모두 통과, 1 = 실패(실패 줄 출력). 결과 요약은 tmp/msds-access/check-result.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import research_requests as rr
from check_request_log import check as check_log

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "output/msds/supplier_access.json"
CACHE = ROOT / "tmp/msds-access"
BUDGET_TOTAL, BUDGET_ASIDE = 150, 50
REQUIRED_IDS = ["daejung", "duksan", "samchun", "samhyun", "hanyang", "taejin", "kueongin"]
SUPPLIER_FIELDS = ["supplier", "aliases", "role", "access", "cautions", "site_line", "walkthrough_raw", "checked_at"]
ACCESS_FIELDS = ["url", "kind", "steps", "language", "login", "latest_date", "evidence"]
KINDS = {"검색", "자료실", "글", "PDF"}  # 못 정하면 "확인 불가(이유)"
SITE_LINE_MAX = 80
RAW_PATH = re.compile(r"docs/msds/walkthroughs/[\w.-]+\.(?:md|json)")


def empty(value) -> bool:
    if isinstance(value, str):
        return not value.strip() or value.strip() == "확인 불가"
    if isinstance(value, list):
        return not value or any(empty(v) for v in value)
    return value is None


def raw_text(supplier: dict) -> tuple[str, list[str]]:
    paths = RAW_PATH.findall(supplier.get("walkthrough_raw", ""))
    missing = [p for p in paths if not (ROOT / p).exists()]
    text = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in paths if (ROOT / p).exists())
    return text, (missing if paths else ["원자료 경로 없음"])


def check_fields(data: dict) -> list[str]:
    problems = []
    ids = [s.get("id") for s in data["suppliers"]]
    for need in REQUIRED_IDS:
        if need not in ids:
            problems.append(f"필수 업체 없음: {need}")
    for s in data["suppliers"]:
        sid = s.get("id")
        for f in SUPPLIER_FIELDS:
            if empty(s.get(f)):
                problems.append(f"{sid}: 빈 칸 {f}")
        if len(s.get("site_line", "")) > SITE_LINE_MAX:
            problems.append(f"{sid}: site_line {len(s['site_line'])}자 > {SITE_LINE_MAX}")
        text, missing = raw_text(s)
        for m in missing:
            problems.append(f"{sid}: 원자료 없음 {m}")
        for i, a in enumerate(s.get("access", []), 1):
            for f in ACCESS_FIELDS:
                if empty(a.get(f)):
                    problems.append(f"{sid} access{i}: 빈 칸 {f}")
            if a.get("kind") not in KINDS and not str(a.get("kind")).startswith("확인 불가("):
                problems.append(f"{sid} access{i}: kind {a.get('kind')} 허용 밖")
            if a.get("evidence") and a["evidence"] not in text:
                problems.append(f"{sid} access{i}: 원자료에 evidence 없음: {a['evidence']}")
    return problems


def all_urls(data: dict) -> list[tuple[str, str]]:
    """(업체 id, 주소) 목록: 업체 access의 http 주소 + 대체 자료(fallback) 주소. 같은 주소는 한 번."""
    pairs = [(s["id"], a["url"]) for s in data["suppliers"] for a in s["access"]]
    if data.get("fallback", {}).get("url"):
        pairs.append(("fallback", data["fallback"]["url"]))
    seen, out = set(), []
    for sid, url in pairs:
        if url.startswith("http") and url not in seen:
            seen.add(url)
            out.append((sid, url))
    return out


def check_urls(data: dict, passed_before: dict[str, dict]) -> tuple[list[str], list[dict]]:
    """passed_before에 이미 통과한 주소는 다시 요청하지 않고 그 결과를 쓴다(주소마다 한 번만 요청)."""
    problems, results = [], []
    for sid, url in all_urls(data):
        if url in passed_before:
            results.append({**passed_before[url], "supplier": sid, "reused": True})
            print(f"OK  {passed_before[url]['status']} (앞 실행 결과 재사용) {sid} {url}")
            continue
        try:
            status, found, _, final = rr.logged_request(url, "HEAD", note=f"check_supplier_access {sid}")
            method = "HEAD"
            if status in (403, 405, 501):
                status, found, _, final = rr.logged_request(url, "GET", headers={"Range": "bytes=0-1023"},
                                                            note=f"check_supplier_access {sid} GET")
                method = "GET"
        except SystemExit as stop:  # robots 금지·예산 소진은 요청하지 않고 실패로 적는다
            status, final, method, found = 0, str(stop), "-", None
        except Exception as error:
            status, final, method, found = 0, f"연결 오류: {error}", "-", None
        ok = 200 <= status < 300
        results.append({"supplier": sid, "url": url, "method": method, "status": status, "final_url": final,
                        "content_type": found.get("Content-Type", "") if found else "", "ok": ok})
        print(f"{'OK ' if ok else 'BAD'} {status} {method} {sid} {url}" + ("" if final == url else f" → {final}"))
        if not ok:
            problems.append(f"{sid}: 주소 {status} {url} ({final})")
    return problems, results


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="MSDS 받는 곳 안내 검사")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--only-new", action="store_true",
                        help="앞 실행(check-result.json)에서 통과한 주소는 다시 요청하지 않음(요청 예산 아끼기)")
    args = parser.parse_args()
    rr.configure(CACHE, BUDGET_TOTAL, BUDGET_ASIDE)
    data = json.loads(DATA.read_text(encoding="utf-8"))
    problems = check_fields(data)
    access_n = sum(len(s["access"]) for s in data["suppliers"])
    print(f"업체 {len(data['suppliers'])}곳(필수 {len(REQUIRED_IDS)}) · 안내 {access_n}건 · 칸·원자료 문제 {len(problems)}")
    results = []
    if not args.offline:
        before = {}
        if args.only_new and (CACHE / "check-result.json").exists():
            old = json.loads((CACHE / "check-result.json").read_text(encoding="utf-8"))["results"]
            before = {r["url"]: r for r in old if r["ok"]}
        url_problems, results = check_urls(data, before)
        problems += url_problems
        entries = rr.read_log()
        problems += [f"요청 기록: {p}" for p in check_log(entries)]
        print(f"주소 {len(results)}개 · 통과 {sum(r['ok'] for r in results)}")
        (CACHE / "check-result.json").write_text(json.dumps({"results": results, "problems": problems},
                                                            ensure_ascii=False, indent=1), encoding="utf-8")
    for p in problems:
        print("실패:", p)
    print("종료:", "통과" if not problems else f"실패 {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
