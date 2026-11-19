"""납품 업체 MSDS 묶음·게시판 자료 목록(output/msds/supplier_resources.json)을 만들고 주소를 검사한다.

무엇을: 약품별 고정 파일 링크가 아니라 "업체 자료 한 건"으로 기록할 곳(묶음 zip, 쇼핑몰 MSDS 게시판)을 적는다.
  covers(177종 약품 id)는 한양 zip은 hanyang_zip_coverage.py 결과(tmp/msds-cache/hanyang/inventory.json),
  게시판은 저장한 첫 쪽 제목에서 부서장이 대조한 이름(BOARD_COVERS, 같은 물질만. 묽힌 용액 제외)이다.
  --check는 url마다 research_requests.logged_request로 GET 한 번(robots 허용 확인·간격·요청 기록)을 보내
  http_status·checked_at을 다시 쓰고, 모두 2xx이고 robots가 허용하면 종료 코드 0.
어떻게:
  py -3 -I scripts/hanyang_zip_coverage.py   # 먼저(한양 zip 대조)
  py -3 scripts/supplier_resources.py          # 목록 만들기(네트워크 없음, 기존 http_status·checked_at 유지)
  py -3 scripts/supplier_resources.py --check  # 주소 검사(외부 요청 = 자료 수만큼, 예산에 셈)
검증: --check 종료 코드 0, 출력 "자료 n건 · 2xx n · robots 허용 n".
"""
from __future__ import annotations

import json
import sys
import urllib.parse
from datetime import datetime
from pathlib import Path

from research_requests import KST, ensure_robots, logged_request, path_allowed

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/msds/supplier_resources.json"
CHEMICALS = ROOT / "output/msds/msds_links.json"
INVENTORY = ROOT / "tmp/msds-cache/hanyang/inventory.json"
HANYANG_SEARCH = "https://miraes.co.kr/board/free/list.html?board_no=7&search_key=subject&search=" + urllib.parse.quote("한양상사")

# 게시판 첫 쪽 제목 → 177종 이름(같은 물질만). 근거: tmp/msds-cache/pages/의 저장 원본.
BOARD_COVERS = {
    "miraes": ["페놀프탈레인 용액", "탄산수소 나트륨"],  # "물질안전보건자료(페놀프탈레인용액)-한양상사", "(탄산수소나트륨)-한양상사"
    "sciencemall": ["헥세인", "요소", "싸이오사이안산 칼륨"],  # "n-헥산 … [110-54-3]", "요소(Urea)[57-13-6]", "티오시안산칼륨 … [333-20-0]"
}

RESOURCES = [
    {
        "key": "hanyang_zip",
        "supplier": "한양상사",
        "url": "https://www.srs7909.co.kr/board/bd_view.html?boardid=bd_notice&bdtype=data&bdNo=82",
        "kind": "유통사 자료실",
        "format": "zip",
        "where": "사이언쌤(srs7909.co.kr) 자료실 글 '한양 MSDS 자료입니다'(관리자), 첨부 한양MSDS.zip 12,889,849 bytes, PDF 44개",
        "posted_at": "2017-09-20",
        "note": "날짜는 PDF 16절 '최종 개정일자'. 공급자 칸 44개 모두 업체명 한양상사·전화 02-762-1105"
                "(주소 표기는 '익선동 103' 28개, '삼일대로30길 49(익선동)' 16개). "
                "묽힌 용액 MSDS만 있는 약품(과산화 수소·수산화 나트륨·염산·황산·질산 은·메틸렌 블루·메틸 오렌지, "
                "함유량 10%인 빙초산 → 아세트산, 9%인 암모니아수)과 "
                "암모늄 백반(177종 백반은 칼륨 백반)은 covers에 넣지 않음.",
    },
    {
        "key": "miraes",
        "supplier": "한양상사",
        "url": HANYANG_SEARCH,
        "kind": "유통사 자료실",
        "format": "게시판",
        "where": "미래과학(miraes.co.kr) 자료실 제목 검색 '한양상사': 첫 쪽 15건(글 번호 121~107, 2025-07-22), 약품별 글·첨부 PDF",
        "posted_at": "2025-07-22",
        "note": "첫 쪽만 봄: 다음 쪽(page=)과 첨부 받기(/exec/front/)는 robots.txt가 막아 요청하지 않음. "
                "그래서 개정일은 확인 불가, covers는 첫 쪽 제목 중 같은 물질 2종뿐(나머지 13건은 묽힌 용액·제빵소다용액).",
    },
    {
        "key": "sciencemall",
        "supplier": "태진상사",
        "url": "https://sciencemall.kr/board/msds%EC%9E%90%EB%A3%8C%EC%8B%A4/7/",
        "kind": "유통사 자료실",
        "format": "게시판",
        "where": "태진상사 사이언스몰 'MSDS자료실'(태진상사제품 MSDS자료실): 첫 쪽 15건(글 번호 380~366, 작성자 박용진), 약품별 글·첨부 PDF",
        "posted_at": "2026-10-12",
        "note": "첫 쪽만 봄: 다음 쪽(page=)과 첨부 받기(/exec/front/)는 robots.txt가 막아 요청하지 않음. 글 번호로 보아 약 380건. "
                "개정일 확인 불가. covers는 첫 쪽 제목 중 같은 물질 3종뿐(대리석 조각[471-34-1]은 제품이 달라 탄산 칼슘에 넣지 않음).",
    },
]


def now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def ids_by_name() -> dict[str, str]:
    return {c["name"]: c["id"] for c in json.loads(CHEMICALS.read_text(encoding="utf-8"))}


def build() -> list[dict]:
    names = ids_by_name()
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    old = {r["url"]: r for r in json.loads(OUT.read_text(encoding="utf-8"))["resources"]} if OUT.exists() else {}
    rows = []
    for spec in RESOURCES:
        row = {k: v for k, v in spec.items() if k != "key"}
        if spec["key"] == "hanyang_zip":
            row.update(newest_revision=inventory["revised_max"], oldest_revision=inventory["revised_min"],
                       covers=sorted(inventory["covers"]), files=len(inventory["files"]))
        else:
            row.update(newest_revision=None, oldest_revision=None,
                       covers=sorted(names[n] for n in BOARD_COVERS[spec["key"]]))
        row["covers_names"] = sorted(n for n, i in names.items() if i in row["covers"])
        previous = old.get(spec["url"], {})
        row.update(checked_at=previous.get("checked_at"), http_status=previous.get("http_status"))
        rows.append(row)
    return rows


def check(rows: list[dict]) -> int:
    ok_status = ok_robots = 0
    for row in rows:
        parts = urllib.parse.urlsplit(row["url"])
        robots = ensure_robots(parts.netloc, parts.scheme)
        allowed = path_allowed([tuple(r) for r in robots["rules"]], row["url"])
        ok_robots += allowed
        if not allowed:
            print("robots 금지:", row["url"])
            continue
        status, _, _, final = logged_request(row["url"], "GET", note="supplier_resources 검사")
        row.update(http_status=status, checked_at=now())
        ok_status += 200 <= status < 300
        print(f"{status} · {row['supplier']} · {row['format']} · {row['url']}" + (f" → {final}" if final != row["url"] else ""))
    print(f"자료 {len(rows)}건 · 2xx {ok_status} · robots 허용 {ok_robots}")
    return 0 if ok_status == ok_robots == len(rows) else 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = build()
    code = check(rows) if "--check" in sys.argv else 0
    OUT.write_text(json.dumps({
        "_설명": "학교 납품 업체 MSDS를 약품별 고정 링크가 아니라 묶음·게시판으로 받을 수 있는 곳. "
                 "근거: docs/msds/msds-suppliers-recheck2-2026-11-19.md. 만들기·검사: scripts/supplier_resources.py",
        "resources": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for row in rows:
        print(f"{row['supplier']} · {row['format']} · covers {len(row['covers'])} · {row['newest_revision']} · {row['http_status']}")
    return code


if __name__ == "__main__":
    sys.exit(main())
