"""Aside 브라우저(사람이 쓰는 실제 브라우저)로 업체 MSDS 화면을 몇 개만 따라가며 화면 글을 원자료로 저장한다.

무엇을: scripts/walkthroughs/<업체>.js(Playwright식 JS, 아래 도우미 사용)를 `aside repl` 한 번으로 돌리고,
  rec()로 찍은 화면마다 URL·제목·시각·document.body.innerText를 docs/msds/walkthroughs/<업체>.json·.md에 저장한다.
  예절: 화면 이동(visit·act) 사이 1.6초 이상, 한 번에 한 탭, 로그인·가입·문의 제출·파일 받기 없음.
  기록: tmp/msds-access/request-log.jsonl에 Aside 호출 1줄(kind aside) + 연 화면마다 1줄(kind aside-page).
  예산: 총 150 · Aside 50 (research_requests.configure). 넘으면 부르기 전에 멈춘다.
JS 도우미: visit(url) 새 탭으로 열기 · act('설명', async () => {...}) 클릭·입력처럼 화면을 바꾸는 동작 ·
  rec('이름') 지금 화면 글 저장 · note('메모') 원자료에 메모 · page는 지금 탭.
어떻게: py -3 scripts/aside_walk.py <업체 id>            # 저장: docs/msds/walkthroughs/<id>.json/.md
       py -3 scripts/aside_walk.py <업체 id> --explore  # 찾아보기: tmp/msds-access/aside/<id>-explore-<n>.json, 화면 글은 출력만
검증: 출력 끝 줄 "화면 n개 · 오류 m개", 저장 파일의 steps[].text가 비지 않았는지 출력.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.parse
from datetime import datetime
from pathlib import Path

import research_requests as rr

ROOT = Path(__file__).resolve().parents[1]
ASIDE = "C:/Users/USER/AppData/Local/Aside/CLI/current/aside.exe"
WALK_DIR = ROOT / "scripts/walkthroughs"
OUT_DIR = ROOT / "docs/msds/walkthroughs"
CACHE = ROOT / "tmp/msds-access"
BUDGET_TOTAL, BUDGET_ASIDE = 150, 50
GAP_MS = 1600
TEXT_LIMIT = 20000
TIMEOUT_SECONDS = 170

PRELUDE = """
const __out = {steps: [], errors: [], notes: []};
let __last = 0;
async function __pace() { const w = %(gap)d - (Date.now() - __last); if (w > 0) await sleep(w); __last = Date.now(); }
async function visit(url) { await __pace(); const t = Date.now(); await openTab(url);
  __out.steps.push({kind: 'nav', action: 'open ' + url, url: page.url(), t}); }
async function act(desc, fn) { await __pace(); const t = Date.now(); await fn();
  __out.steps.push({kind: 'nav', action: desc, url: page.url(), t}); }
async function rec(label) {
  let text = '';
  try { text = await page.evaluate(() => document.body ? document.body.innerText : ''); } catch (e) { text = 'innerText 실패: ' + e; }
  __out.steps.push({kind: 'screen', label, url: page.url(), title: await page.title(), at: new Date().toISOString(), text}); }
function note(s) { __out.notes.push(String(s)); }
"""

EPILOGUE = """
} catch (e) { __out.errors.push(String(e && ((e.message || "") + " | " + (e.stack || "")) || e)); }
finally {
  for (const t of [...tabs]) { try { await closeTab(t); } catch (e) {} }
  console.log('@@WALK@@' + JSON.stringify(__out) + '@@END@@');
}
"""


def ascii_js(code: str) -> str:
    """한글을 JS \\uXXXX로 바꾼다(문자열·주석 안에서 같은 뜻). aside.exe 인자에서 한글이 깨진 적이 있다(11-19 recheck2)."""
    out = []
    for ch in code:
        if ord(ch) < 128:
            out.append(ch)
        else:  # UTF-16 단위로(한 글자가 둘일 수도 있음)
            units = ch.encode("utf-16-be")
            out += [f"\\u{units[i]:02x}{units[i + 1]:02x}" for i in range(0, len(units), 2)]
    return "".join(out)


def run(code: str) -> tuple[dict, str, int]:
    done = subprocess.run([ASIDE, "repl", ascii_js(code)], capture_output=True, timeout=TIMEOUT_SECONDS)
    text = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
    start, end = text.find("@@WALK@@"), text.find("@@END@@")
    if start < 0 or end < 0:
        return {"steps": [], "errors": ["출력에 결과 표시 없음"], "notes": []}, text, done.returncode
    return json.loads(text[start + 8:end]), text[:start] + text[end + 7:], done.returncode


def log_pages(result: dict) -> None:
    for s in result["steps"]:
        if s["kind"] != "nav":
            continue
        t = s["t"] / 1000
        rr.append_log({"t": t, "at": rr.stamp(t), "kind": "aside-page", "host": urllib.parse.urlsplit(s["url"]).netloc,
                       "url": s["url"], "status": "", "note": s["action"][:200]})


def write_markdown(path: Path, supplier: str, result: dict) -> None:
    lines = [f"# Aside 실연 원자료: {supplier}", "",
             f"만든 명령: `py -3 scripts/aside_walk.py {supplier}` (스크립트 `scripts/walkthroughs/{supplier}.js`). "
             f"화면 글은 `document.body.innerText` 그대로(화면당 {TEXT_LIMIT}자까지).", ""]
    if result["notes"]:
        lines += ["## 메모", *[f"- {n}" for n in result["notes"]], ""]
    if result["errors"]:
        lines += ["## 오류", *[f"- {e}" for e in result["errors"]], ""]
    lines.append("## 동작 순서")
    for i, s in enumerate(result["steps"], 1):
        when = datetime.fromtimestamp(s["t"] / 1000).strftime("%H:%M:%S") if s["kind"] == "nav" else s["at"]
        lines.append(f"{i}. {'[화면] ' + s['label'] if s['kind'] == 'screen' else s['action']} · {s['url']} · {when}")
    for i, s in enumerate(result["steps"], 1):
        if s["kind"] != "screen":
            continue
        lines += ["", f"## {i}. 화면: {s['label']}", f"- URL: {s['url']}", f"- 제목: {s['title']}", f"- 시각: {s['at']}",
                  "", "```text", s["text"][:TEXT_LIMIT], "```"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Aside로 업체 MSDS 화면 따라가기")
    parser.add_argument("supplier")
    parser.add_argument("--explore", action="store_true")
    args = parser.parse_args()
    rr.configure(CACHE, BUDGET_TOTAL, BUDGET_ASIDE)
    body = (WALK_DIR / f"{args.supplier}.js").read_text(encoding="utf-8")
    code = PRELUDE % {"gap": GAP_MS} + "try {\n" + body + "\n" + EPILOGUE
    if args.explore:
        n = len(list((CACHE / "aside").glob(f"{args.supplier}-explore-*.json"))) + 1
        out = CACHE / "aside" / f"{args.supplier}-explore-{n}.json"
    else:
        out = OUT_DIR / f"{args.supplier}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rr.log_external("aside", f"walk {args.supplier}{' explore' if args.explore else ''}", str(out.relative_to(ROOT)).replace("\\", "/"))
    result, console, code_ = run(code)
    log_pages(result)
    for s in result["steps"]:
        s["text"] = s.get("text", "")[:TEXT_LIMIT] if s["kind"] == "screen" else None
    result.update({"supplier": args.supplier, "exit_code": code_, "script": f"scripts/walkthroughs/{args.supplier}.js"})
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    if not args.explore:
        write_markdown(out.with_suffix(".md"), args.supplier, result)
    if console.strip():
        print(console.strip()[-6000:])
    screens = [s for s in result["steps"] if s["kind"] == "screen"]
    for s in screens:
        print(f"[{s['label']}] {s['url']} · 글 {len(s['text'])}자")
        if args.explore:
            print(s["text"][:4000])
    for e in result["errors"]:
        print("오류:", e[:1500])
    print(f"화면 {len(screens)}개 · 오류 {len(result['errors'])}개 · 저장 {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
