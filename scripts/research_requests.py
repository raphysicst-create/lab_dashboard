"""MSDS 업체 조사용 요청 함수 하나: 모든 외부 요청을 여기로 보내고 tmp/msds-cache/request-log.jsonl에 남긴다.

무엇을: 페이지·파일 GET/HEAD를 보낼 때 (1) 예산을 넘지 않는지, (2) 그 호스트 robots.txt가 허용하는 경로인지,
  (3) 같은 호스트 앞 요청과 DELAY_SECONDS(robots Crawl-delay가 더 길면 그것) 이상 떨어졌는지를 요청 직전에 확인하고, 요청마다 한 줄 기록한다.
  같은 호스트 간격은 기록 파일의 마지막 시각에서 이어 가므로, 프로세스를 여러 번 띄워도 간격이 지켜진다.
  3xx는 직접 따라가며 매 단계를 같은 규칙으로 검사·기록한다. 웹 검색 도구·Aside(구글) 검색은 `log` 명령으로 같은 파일에 센다.
어떻게:
  py -3 scripts/research_requests.py get  <url> <저장 파일>     # 본문 저장, 상태·최종 URL 출력
  py -3 scripts/research_requests.py head <url>                 # 헤더만
  py -3 scripts/research_requests.py log aside|websearch "<검색어>" [원본 저장 경로]
  py -3 scripts/research_requests.py count                      # 지금까지 쓴 예산
검증: py -3 scripts/check_request_log.py (예산·간격·robots 위반 0이면 종료 코드 0)
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

from msds_sources import USER_AGENT, _OPENER, decode

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "tmp/msds-cache"
LOG = CACHE / "request-log.jsonl"
ROBOTS_DIR = CACHE / "robots"
BUDGET_TOTAL = 60          # 웹 검색 도구 + 페이지 + 파일 + Aside
BUDGET_ASIDE = 15
MIN_GAP_SECONDS = 1.0      # 검사 기준
DELAY_SECONDS = 1.5        # 실제로 쉬는 시간(기준보다 여유)
MAX_REDIRECTS = 5
EXTERNAL_KINDS = ("aside", "websearch")
KST = timezone(timedelta(hours=9))


def configure(cache_dir: Path, budget_total: int, budget_aside: int) -> None:
    """다른 임무가 자기 기록 파일·예산으로 쓰게 바꾼다(기본값은 업체 재조사 2 임무의 것).
    예: MSDS 받는 곳 안내 임무 = tmp/msds-access, 150, 50 (scripts/aside_walk.py, check_supplier_access.py)."""
    global CACHE, LOG, ROBOTS_DIR, BUDGET_TOTAL, BUDGET_ASIDE
    CACHE, BUDGET_TOTAL, BUDGET_ASIDE = cache_dir, budget_total, budget_aside
    LOG, ROBOTS_DIR = CACHE / "request-log.jsonl", CACHE / "robots"


def read_log() -> list[dict]:
    if not LOG.exists():
        return []
    return [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines() if line.strip()]


def append_log(entry: dict) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def stamp(t: float) -> str:
    return datetime.fromtimestamp(t, KST).isoformat(timespec="milliseconds")


def check_budget(kind: str) -> None:
    entries = read_log()
    if len(entries) >= BUDGET_TOTAL:
        raise SystemExit(f"예산 소진: 요청 {len(entries)}/{BUDGET_TOTAL}")
    if kind == "aside" and sum(e["kind"] == "aside" for e in entries) >= BUDGET_ASIDE:
        raise SystemExit(f"Aside 예산 소진: {BUDGET_ASIDE}")


# ---------------- robots.txt ----------------
def robots_rules(text: str) -> list[tuple[str, str]]:
    """User-agent: * 묶음의 (Allow|Disallow, 경로 패턴) 목록."""
    rules, agents, in_rules = [], [], False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        field, value = (p.strip() for p in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value)
        elif field in ("allow", "disallow"):
            in_rules = True
            if "*" in agents and value:
                rules.append((field, value))
    return rules


def robots_crawl_delay(text: str) -> float:
    """User-agent: * 가 든 묶음의 Crawl-delay(초). 없으면 0."""
    agents, in_rules, delay = [], False, 0.0
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        field, value = (p.strip() for p in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(value)
        else:
            in_rules = True
            if field == "crawl-delay" and "*" in agents:
                try:
                    delay = max(delay, float(value))
                except ValueError:
                    pass
    return delay


def pattern_matches(pattern: str, path: str) -> bool:
    """구글식 robots 패턴: * 아무 문자열, 끝의 $는 끝 고정. 앞에서부터 맞춘다."""
    anchored = pattern.endswith("$")
    body = re.escape(pattern.rstrip("$")).replace(r"\*", ".*")
    return re.match(body + ("$" if anchored else ""), path) is not None


def path_allowed(rules: list[tuple[str, str]], url: str) -> bool:
    """가장 긴 패턴이 이긴다. 길이가 같으면 Allow."""
    parts = urllib.parse.urlsplit(url)
    path = (parts.path or "/") + (("?" + parts.query) if parts.query else "")
    best = ("allow", "")
    for field, pattern in rules:
        if pattern_matches(pattern, path) and (len(pattern) > len(best[1]) or (len(pattern) == len(best[1]) and field == "allow")):
            best = (field, pattern)
    return best[0] == "allow"


def robots_file(host: str) -> Path:
    return ROBOTS_DIR / (re.sub(r"[^0-9A-Za-z.-]", "_", host) + ".json")


def load_robots(host: str) -> dict | None:
    path = robots_file(host)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ---------------- 요청 ----------------
def host_delay(host: str) -> float:
    """그 호스트에서 지킬 간격: 기본 DELAY_SECONDS와 robots Crawl-delay 중 큰 값."""
    saved = load_robots(host)
    return max(DELAY_SECONDS, (saved or {}).get("crawl_delay", 0.0) + 0.2)


def last_time(host: str) -> float:
    times = [e["t"] for e in read_log() if e.get("host") == host]
    return max(times) if times else 0.0


def send(url: str, method: str, headers: dict, note: str) -> tuple[int, object, bytes, str | None]:
    """요청 하나(리디렉션 따라가지 않음). 직전에 예산·간격 확인, 직후 기록."""
    check_budget("http")
    host = urllib.parse.urlsplit(url).netloc
    gap = host_delay(host) - (time.time() - last_time(host))
    if gap > 0:
        time.sleep(gap)
    started = time.time()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers}, method=method)
    location = None
    try:
        with _OPENER.open(request, timeout=40) as response:
            status, found, body = response.status, response.headers, (response.read() if method == "GET" else b"")
    except urllib.error.HTTPError as error:
        status, found, body = error.code, error.headers, b""
        location = error.headers.get("Location") if error.headers else None
    except Exception as error:  # 연결 오류도 요청 한 번으로 센다
        append_log({"t": started, "at": stamp(started), "kind": "http", "method": method, "host": host,
                    "url": url, "status": 0, "error": str(error)[:200], "note": note})
        raise
    append_log({"t": started, "at": stamp(started), "kind": "http", "method": method, "host": host, "url": url,
                "status": status, "content_type": found.get("Content-Type", "") if found else "",
                "content_length": found.get("Content-Length", "") if found else "", "note": note})
    return status, found, body, location


def ensure_robots(host: str, scheme: str) -> dict:
    """그 호스트 robots.txt를 한 번 받아 저장한다. 4xx·없음 = 모두 허용, 5xx·연결 오류 = 모두 금지."""
    saved = load_robots(host)
    if saved:
        return saved
    url, status, text, final = f"{scheme}://{host}/robots.txt", 0, "", None
    for _ in range(MAX_REDIRECTS + 1):  # robots.txt 자체와 그 리디렉션은 robots 검사 대상이 아니다
        try:
            status, found, body, location = send(url, "GET", {}, "robots.txt")
        except Exception:
            status, location, body = 0, None, b""
        if location and 300 <= status < 400:
            url = urllib.parse.urljoin(url, location)
            continue
        text, final = decode(body), url
        break
    if 200 <= status < 300:
        rules, policy = robots_rules(text), "rules"
    elif 400 <= status < 500:
        rules, policy = [], "allow-all (robots.txt 없음)"
    else:
        rules, policy = [("disallow", "/")], "disallow-all (robots.txt 받기 실패)"
    delay = robots_crawl_delay(text) if 200 <= status < 300 else 0.0
    saved = {"host": host, "status": status, "final_url": final, "policy": policy, "rules": rules,
             "crawl_delay": delay, "text": text[:20000]}
    path = robots_file(host)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
    return saved


def logged_request(url: str, method: str = "GET", headers: dict | None = None, note: str = "") -> tuple[int, object, bytes, str]:
    """robots가 허용하는 경로만, 간격을 지켜, 기록하며 보낸다. 3xx도 단계마다 같은 검사.
    돌려주는 것: (상태, 헤더, 본문, 마지막 URL)."""
    for _ in range(MAX_REDIRECTS + 1):
        parts = urllib.parse.urlsplit(url)
        robots = ensure_robots(parts.netloc, parts.scheme)
        if not path_allowed([tuple(r) for r in robots["rules"]], url):
            raise SystemExit(f"robots.txt 금지 경로라 요청하지 않음: {url}")
        status, found, body, location = send(url, method, headers or {}, note)
        if location and 300 <= status < 400:
            url = urllib.parse.urljoin(url, location)
            continue
        return status, found, body, url
    raise SystemExit(f"리디렉션 {MAX_REDIRECTS}번 넘음: {url}")


def log_external(kind: str, query: str, raw_path: str = "") -> None:
    """웹 검색 도구·Aside 구글 검색을 예산에 센다(요청은 그 도구가 보냄)."""
    check_budget(kind)
    if kind == "aside":  # 구글 검색끼리도 같은 간격을 둔다(검색은 이 기록 직후 시작)
        gap = DELAY_SECONDS - (time.time() - last_time(kind))
        if gap > 0:
            time.sleep(gap)
    t = time.time()
    append_log({"t": t, "at": stamp(t), "kind": kind, "host": kind, "url": query, "status": "",
                "raw": raw_path, "note": "검색"})


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    command = args[0]
    if command in ("get", "head"):
        method = "GET" if command == "get" else "HEAD"
        status, found, body, final = logged_request(args[1], method, note=args[3] if len(args) > 3 else "")
        if command == "get" and len(args) > 2:
            out = Path(args[2])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(body)
        print(json.dumps({"status": status, "final_url": final,
                          "content_type": found.get("Content-Type", "") if found else "",
                          "content_length": found.get("Content-Length", "") if found else "",
                          "content_disposition": found.get("Content-Disposition", "") if found else "",
                          "last_modified": found.get("Last-Modified", "") if found else "",
                          "bytes": len(body)}, ensure_ascii=False))
        return 0
    if command == "log":
        log_external(args[1], args[2], args[3] if len(args) > 3 else "")
    entries = read_log()
    print(f"요청 {len(entries)}/{BUDGET_TOTAL} · Aside {sum(e['kind'] == 'aside' for e in entries)}/{BUDGET_ASIDE} · "
          f"웹 검색 도구 {sum(e['kind'] == 'websearch' for e in entries)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
