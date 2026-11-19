"""요청 기록(tmp/msds-cache/request-log.jsonl)이 요청 예절을 지켰는지 검사한다.

무엇을: (1) 총 요청 수 ≤ 예산, Aside ≤ Aside 예산, (2) 같은 호스트 연속 HTTP 요청 간격 최소 ≥ 1.0초
  (robots Crawl-delay가 더 길면 그 값), Aside 구글 검색끼리도 ≥ 1.0초. 웹 검색 도구(websearch)는 사이트가 아니라
  도구 서비스로 가는 호출이라 예산에만 센다,
  (3) robots.txt 금지 경로 요청 0(저장한 robots 규칙으로 다시 판정, robots.txt 자체는 제외).
  호스트별 요청 수·최소 간격도 출력한다.
어떻게: py -3 scripts/check_request_log.py [--log <경로>]
검증: 종료 코드 0 = 위반 없음, 1 = 위반 있음(위반 줄을 출력).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from research_requests import (BUDGET_ASIDE, BUDGET_TOTAL, LOG, MIN_GAP_SECONDS, load_robots,
                               path_allowed)


def check(entries: list[dict]) -> list[str]:
    problems = []
    aside = sum(e["kind"] == "aside" for e in entries)
    if len(entries) > BUDGET_TOTAL:
        problems.append(f"총 요청 {len(entries)} > 예산 {BUDGET_TOTAL}")
    if aside > BUDGET_ASIDE:
        problems.append(f"Aside {aside} > {BUDGET_ASIDE}")
    last: dict[str, float] = {}
    gaps: dict[str, float] = {}
    for e in sorted((e for e in entries if e["kind"] in ("http", "aside")), key=lambda e: e["t"]):
        host = e["host"]
        robots = load_robots(host) if e["kind"] == "http" else None
        need = max(MIN_GAP_SECONDS, (robots or {}).get("crawl_delay", 0.0))
        if host in last:
            gap = e["t"] - last[host]
            gaps[host] = min(gaps.get(host, gap), gap)
            if gap < need:
                problems.append(f"간격 {gap:.3f}초 < {need}: {e['at']} {e['url']}")
        last[host] = e["t"]
        if e["kind"] == "aside":
            continue
        if e.get("note") == "robots.txt" or e["url"].split("?")[0].endswith("/robots.txt"):
            continue
        if robots is None:
            problems.append(f"robots.txt 확인 없이 요청: {e['url']}")
        elif not path_allowed([tuple(r) for r in robots["rules"]], e["url"]):
            problems.append(f"robots 금지 경로 요청: {e['url']}")
    print(f"총 요청 {len(entries)}/{BUDGET_TOTAL} · Aside {aside}/{BUDGET_ASIDE} · "
          f"웹 검색 도구 {sum(e['kind'] == 'websearch' for e in entries)} · HTTP {sum(e['kind'] == 'http' for e in entries)}")
    hosts: dict[str, int] = {}
    for e in entries:
        hosts[e["host"]] = hosts.get(e["host"], 0) + 1
    for host, n in sorted(hosts.items(), key=lambda x: -x[1]):
        gap = f"최소 간격 {gaps[host]:.2f}초" if host in gaps else "연속 요청 없음"
        print(f"  {host}: {n}회 · {gap}")
    all_gaps = list(gaps.values())
    print(f"같은 호스트 연속 요청 최소 간격: {min(all_gaps):.2f}초" if all_gaps else "같은 호스트 연속 요청 없음")
    return problems


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="요청 기록 예절 검사")
    parser.add_argument("--log", type=Path, default=LOG)
    args = parser.parse_args()
    entries = [json.loads(l) for l in args.log.read_text(encoding="utf-8").splitlines() if l.strip()]
    problems = check(entries)
    for p in problems:
        print("위반:", p)
    print("robots 금지 경로 요청:", sum("robots 금지" in p for p in problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
