"""요청 기록(request-log.jsonl)이 요청 예절을 지켰는지 검사한다.

무엇을: (1) 총 요청 수 ≤ 예산, Aside 호출 ≤ Aside 예산, (2) 같은 호스트 연속 HTTP 요청 간격 최소 ≥ 1.0초
  (robots Crawl-delay가 더 길면 그 값), Aside 구글 검색끼리도 ≥ 1.0초, Aside로 연 화면(aside-page)도 같은 호스트끼리 ≥ 1.0초.
  웹 검색 도구(websearch)는 사이트가 아니라 도구 서비스로 가는 호출이라 예산에만 센다,
  (3) robots.txt 금지 경로 HTTP 요청 0(저장한 robots 규칙으로 다시 판정, robots.txt 자체는 제외).
  Aside 화면은 사람이 브라우저로 여는 것이라 robots 판정 대상이 아니지만, 금지 경로를 연 수는 따로 출력한다.
  호스트별 요청 수·최소 간격도 출력한다.
어떻게: py -3 scripts/check_request_log.py [--mission recheck2|access-guide] [--log <경로>]
  recheck2(기본) = tmp/msds-cache, 예산 60·Aside 15 / access-guide = tmp/msds-access, 예산 150·Aside 50
검증: 종료 코드 0 = 위반 없음, 1 = 위반 있음(위반 줄을 출력).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import research_requests as rr

MISSIONS = {
    "recheck2": (rr.ROOT / "tmp/msds-cache", 60, 15),
    "access-guide": (rr.ROOT / "tmp/msds-access", 150, 50),
}
GAP_KINDS = ("http", "aside", "aside-page")


def check(entries: list[dict]) -> list[str]:
    problems = []
    aside = sum(e["kind"] == "aside" for e in entries)
    if len(entries) > rr.BUDGET_TOTAL:
        problems.append(f"총 요청 {len(entries)} > 예산 {rr.BUDGET_TOTAL}")
    if aside > rr.BUDGET_ASIDE:
        problems.append(f"Aside {aside} > {rr.BUDGET_ASIDE}")
    last: dict[str, float] = {}
    gaps: dict[str, float] = {}
    aside_disallowed = 0
    for e in sorted((e for e in entries if e["kind"] in GAP_KINDS), key=lambda e: e["t"]):
        host = e["host"]
        robots = rr.load_robots(host) if e["kind"] != "aside" else None
        need = max(rr.MIN_GAP_SECONDS, (robots or {}).get("crawl_delay", 0.0))
        key = f"{e['kind']}:{host}" if e["kind"] == "aside-page" else host
        if key in last:
            gap = e["t"] - last[key]
            gaps[key] = min(gaps.get(key, gap), gap)
            if gap < need:
                problems.append(f"간격 {gap:.3f}초 < {need}: {e['at']} {e['url']}")
        last[key] = e["t"]
        if e["kind"] == "aside":
            continue
        if e["kind"] == "aside-page":
            if robots and not rr.path_allowed([tuple(r) for r in robots["rules"]], e["url"]):
                aside_disallowed += 1
            continue
        if e.get("note") == "robots.txt" or e["url"].split("?")[0].endswith("/robots.txt"):
            continue
        if robots is None:
            problems.append(f"robots.txt 확인 없이 요청: {e['url']}")
        elif not rr.path_allowed([tuple(r) for r in robots["rules"]], e["url"]):
            problems.append(f"robots 금지 경로 요청: {e['url']}")
    print(f"총 요청 {len(entries)}/{rr.BUDGET_TOTAL} · Aside {aside}/{rr.BUDGET_ASIDE} · "
          f"Aside 화면 {sum(e['kind'] == 'aside-page' for e in entries)} · "
          f"웹 검색 도구 {sum(e['kind'] == 'websearch' for e in entries)} · HTTP {sum(e['kind'] == 'http' for e in entries)}")
    hosts: dict[str, int] = {}
    for e in entries:
        k = f"{e['kind']}:{e['host']}" if e["kind"] == "aside-page" else e["host"]
        hosts[k] = hosts.get(k, 0) + 1
    for host, n in sorted(hosts.items(), key=lambda x: -x[1]):
        gap = f"최소 간격 {gaps[host]:.2f}초" if host in gaps else "연속 요청 없음"
        print(f"  {host}: {n}회 · {gap}")
    all_gaps = list(gaps.values())
    print(f"같은 호스트 연속 요청 최소 간격: {min(all_gaps):.2f}초" if all_gaps else "같은 호스트 연속 요청 없음")
    print(f"Aside로 연 화면 중 robots 금지 경로(사람 브라우징, 정보): {aside_disallowed}")
    return problems


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="요청 기록 예절 검사")
    parser.add_argument("--mission", choices=sorted(MISSIONS), default="recheck2")
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    rr.configure(*MISSIONS[args.mission])
    log = args.log or rr.LOG
    entries = [json.loads(l) for l in log.read_text(encoding="utf-8").splitlines() if l.strip()]
    problems = check(entries)
    for p in problems:
        print("위반:", p)
    print("robots 금지 경로 요청:", sum("robots 금지" in p for p in problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
