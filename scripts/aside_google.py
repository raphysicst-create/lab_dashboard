"""Aside 브라우저의 googleSearch로 구글 검색 1회를 하고 결과 원본을 저장한다(사람이 구글에 치는 것과 같은 결과를 보려고).

무엇을: 예산 기록(research_requests.log_external) → `aside repl`에서 googleSearch.search(검색어, ko/kr, 10건) → JSON 저장.
  한글 검색어는 JS \\u 이스케이프로 넘긴다(Git Bash→aside.exe 인자에서 한글이 깨져 첫 검색이 헛돌았다).
  읽기만 한다: 로그인·가입·게시·문의 없음. 브라우저(Aside.exe)가 떠 있어야 한다.
어떻게: py -3 scripts/aside_google.py <번호> "<검색어>" [--access-guide]  → tmp/msds-cache/aside/<번호>.json
  --access-guide: MSDS 받는 곳 안내 임무 기록·예산(tmp/msds-access, 150·50)으로 센다 → tmp/msds-access/aside/google-<번호>.json
검증: 저장 파일의 query가 넣은 검색어와 같은지 출력한다.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import research_requests as rr

ASIDE = "C:/Users/USER/AppData/Local/Aside/CLI/current/aside.exe"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    number, query = sys.argv[1], sys.argv[2]
    if "--access-guide" in sys.argv[3:]:
        rr.configure(rr.ROOT / "tmp/msds-access", 150, 50)
        out = rr.CACHE / "aside" / f"google-{number}.json"
    else:
        out = rr.CACHE / "aside" / f"{number}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rr.log_external("aside", query, str(out.relative_to(rr.ROOT)).replace("\\", "/"))
    q = json.dumps(query)  # ensure_ascii: 한글을 \uXXXX로
    var = f"g{number}"
    code = (f"const {var} = await googleSearch.search({q}, {{ limit: 10, language: 'ko', country: 'kr' }}); "
            f"console.log(JSON.stringify({{query: {q}, at: new Date().toISOString(), results: {var}}}))")
    done = subprocess.run([ASIDE, "repl", code], capture_output=True, timeout=150)
    text = done.stdout.decode("utf-8", "replace")
    start, end = text.find("{"), text.rfind("}")
    payload = json.loads(text[start:end + 1]) if start >= 0 else {"query": query, "error": text[-2000:]}
    payload["exit_code"] = done.returncode
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"query 일치: {payload.get('query') == query} · 결과 {len(payload.get('results', []))}건 · {out}")
    for r in payload.get("results", []):
        print(f"- {r.get('title')} | {r.get('url')}\n    {(r.get('snippet') or '')[:160]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
