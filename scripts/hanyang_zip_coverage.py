"""한양상사 MSDS 묶음(한양MSDS.zip)을 풀어 파일 목록·작성/개정일·물질명·CAS를 뽑고 177종과 맞춰 덮는 수를 센다.

무엇을: zip(이름은 cp949)을 tmp/msds-cache/hanyang/extracted/에 풀고, PDF마다 본문에서
  제품명(1-가), 구성성분 CAS(3절, 체크숫자 맞는 것만), 최초작성일자·최종 개정일자(16절)를 뽑는다.
  177종(output/msds/msds_links.json)과 맞추는 규칙:
    같은 물질 = 파일 이름(정규화)이 약품 이름과 같거나 MATCH_TABLE의 관용명 대응. 약품에 CAS가 있으면 PDF 3절 CAS와도 대조해 표시.
    다른 물질 = DIFFERENT_TABLE(이름만 같고 CAS가 다른 물질). 덮는 수에 넣지 않음.
    수화물(시트르산 1수화물·황산구리 5수화물)은 같은 물질로 치고 "CAS 다름"으로 표시한다.
    묽힌 용액 = DILUTE_TABLE(묽은 염산 0.1M → 염산, 지시약 용액 → 색소 등), 그리고 이름이 맞아도
               CAS 있는 약품인데 3절 주성분 함유량 < DILUTE_BELOW_PERCENT(50%)인 파일(빙초산.pdf 10%, 암모니아수.pdf 9%). 시판 원액과 농도가 달라 '덮는 수'에 넣지 않고 따로 센다
                (첫 MSDS 임무 규칙: 표준액·묽힌 용액 <50%는 그 약품의 MSDS로 치지 않음).
  zip은 저장소에 넣지 않는다(tmp/는 git 제외). 결과는 tmp/msds-cache/hanyang/inventory.json.
어떻게: py -3 -I scripts/hanyang_zip_coverage.py [zip 경로]   (-I: 받은 파일 옆 코드를 불러오지 않게)
검증: 출력 끝 줄 "파일 n · 최종 개정일 최소~최대 · 177종 중 같은 물질 k종(묽힌 용액만 m종)"을 보고서 숫자와 대조.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path

import fitz  # PyMuPDF(이미 설치됨)

ROOT = Path(__file__).resolve().parents[1]
ZIP = ROOT / "tmp/msds-cache/hanyang/hanyang_msds.zip"
OUT_DIR = ROOT / "tmp/msds-cache/hanyang/extracted"
INVENTORY = ROOT / "tmp/msds-cache/hanyang/inventory.json"
CHEMICALS = ROOT / "output/msds/msds_links.json"

# 파일 이름(확장자 뺌) → 177종 약품 이름. 이름이 정규화로 바로 같지 않은 관용명만 적는다.
MATCH_TABLE = {
    "메칠알콜": ["메탄올"],                 # 메틸알코올 = 메탄올
    "에틸알코올": ["에탄올"],
    "요오드화칼륨": ["아이오딘화 칼륨"],     # 옛 이름
    "이산화망간": ["이산화 망가니스"],
    "철분": ["철 가루"],
    "시트르산(구연산)": ["시트르산"],
    "녹말": ["전분"],                       # PDF 제품명 "녹말(전분)(Starch, Corn)"
    "빙초산": ["아세트산"],                 # 빙초산 = 순 아세트산
    "활성탄소,잘게부순숯": ["활성탄", "숯"],
    "황산구리": ["황산 구리(II)"],
    "수단Ⅲ용액": ["수단(III) 용액"],
    "아이오딘아이오딘화칼륨용액": ["아이오딘 용액"],  # 아이오딘-아이오딘화 칼륨 용액(루골 용액)
}
# 묽힌 용액: 그 약품의 시판 원액 MSDS가 아니다. 덮는 수에 넣지 않고 따로 센다.
DILUTE_TABLE = {
    "묽은과산화수소10%": "과산화 수소",
    "묽은수산화나트륨용액0.1M": "수산화 나트륨",
    "묽은수산화나트륨용액1%": "수산화 나트륨",
    "묽은수산화나트륨용액10%": "수산화 나트륨",
    "묽은염산0.1M": "염산",
    "묽은염산10%": "염산",
    "묽은황산": "황산",
    "시트르산용액10%": "시트르산",
    "질산은용액0.1Mol": "질산 은",
    "황산구리용액": "황산 구리(II)",
    "황산구리용액1%": "황산 구리(II)",
    "메틸렌블루": "메틸렌 블루",   # PDF 제품명 "메틸렌 블루용액"(지시약 용액), 약품은 고체 색소
    "메틸오렌지": "메틸 오렌지",   # PDF 제품명 "메틸 오렌지용액"
}
# 이름은 같지만 다른 물질: 덮는 수에 넣지 않고 이유를 남긴다.
DIFFERENT_TABLE = {
    "백반, 백반분말": "백반 · PDF는 암모늄 백반(Aluminum ammonium sulfate, 7784-26-1), 177종의 백반은 칼륨 백반(10043-67-1)",
}
WATER_CAS = "7732-18-5"
DILUTE_BELOW_PERCENT = 50  # 주성분 함유량이 이보다 낮으면 묽힌 용액(첫 MSDS 임무 규칙)
CAS_RE = re.compile(r"\b(\d{2,7})-(\d{2})-(\d)\b")
DATE_RE = r"(\d{4})\s*[.\-년/]\s*(\d{1,2})\s*[.\-월/]\s*(\d{1,2})"


def normalize(name: str) -> str:
    return re.sub(r"[\s·,]", "", unicodedata.normalize("NFKC", name)).lower()


def cas_ok(a: str, b: str, check: str) -> bool:
    digits = (a + b)[::-1]
    return sum((i + 1) * int(d) for i, d in enumerate(digits)) % 10 == int(check)


def zip_name(info: zipfile.ZipInfo) -> str:
    return info.filename if info.flag_bits & 0x800 else info.filename.encode("cp437").decode("cp949")


def extract(zip_path: Path) -> list[Path]:
    """zip을 풀고 PDF 경로 목록을 돌려준다(경로 밖으로 나가는 이름은 거부)."""
    files = []
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            target = (OUT_DIR / zip_name(info)).resolve()
            if OUT_DIR.resolve() not in target.parents:
                raise SystemExit(f"zip 안 경로가 밖을 가리킴: {zip_name(info)}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(z.read(info))
            files.append(target)
    return sorted(files)


def date_after(label: str, text: str) -> str | None:
    match = re.search(label + r"[^0-9]{0,40}" + DATE_RE, text)
    if not match:
        return None
    y, m, d = match.groups()
    return f"{y}-{int(m):02d}-{int(d):02d}"


def main_percent(section3: str) -> float | None:
    """3절에서 물이 아닌 첫 성분의 함유량(%) 상한. "99-100%"→100, "90% 이상"→90, "10%"→10. 못 찾으면 None."""
    for m in CAS_RE.finditer(section3):
        if m.group(0) == WATER_CAS or not cas_ok(*m.groups()):
            continue
        after = re.match(r"\s*(?:>\s*)?([\d.]+)(?:\s*[-~]\s*([\d.]+))?\s*%", section3[m.end():])
        if after:
            return max(float(x) for x in after.groups() if x)
        return None
    return None


def read_pdf(path: Path) -> dict:
    with fitz.open(path) as doc:
        text = "\n".join(page.get_text() for page in doc)
        pages = doc.page_count
    product = re.search(r"가\.\s*제품명\s*\n(.+)", text)
    section3 = text[text.find("3. 구성성분"): text.find("4. 응급조치")] if "3. 구성성분" in text else ""
    cas = sorted({m.group(0) for m in CAS_RE.finditer(section3) if cas_ok(*m.groups())})
    supplier = re.search(r"업체명\s*:\s*(\S+)", text)
    return {
        "file": path.name, "pages": pages,
        "product": product.group(1).strip() if product else None,
        "cas": cas,
        "main_percent": main_percent(section3),
        "supplier": supplier.group(1) if supplier else None,
        "first_written": date_after(r"최초\s*작성\s*일자", text),
        "revised": date_after(r"최종\s*개정\s*일자", text),
    }


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    zip_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ZIP
    chemicals = json.loads(CHEMICALS.read_text(encoding="utf-8"))
    by_norm = {normalize(c["name"]): c for c in chemicals}
    by_name = {c["name"]: c for c in chemicals}
    rows, covers, dilute = [], {}, {}
    for path in extract(zip_path):
        info = read_pdf(path)
        stem = path.stem
        names = MATCH_TABLE.get(stem) or ([by_norm[normalize(stem)]["name"]]
                                          if normalize(stem) in by_norm and stem not in DILUTE_TABLE and stem not in DIFFERENT_TABLE else [])
        if names and all(by_name[n]["cas"] for n in names) and (info["main_percent"] or 100) < DILUTE_BELOW_PERCENT:
            # 이름은 원액(빙초산·암모니아수)인데 3절 함유량이 낮다 → 묽힌 용액으로 돌린다
            for name in names:
                dilute.setdefault(by_name[name]["id"], {"name": name, "files": []})["files"].append(path.name)
            info["dilute_by_percent"] = names
            names = []
        for name in names:
            chem = by_name[name]
            cas_check = ("CAS 없음(약품)" if not chem["cas"] else
                         "CAS 일치" if chem["cas"] in info["cas"] else f"CAS 다름 PDF {info['cas']} · 약품 {chem['cas']}")
            covers.setdefault(chem["id"], {"name": name, "files": [], "cas_check": []})
            covers[chem["id"]]["files"].append(path.name)
            covers[chem["id"]]["cas_check"].append(cas_check)
        if stem in DILUTE_TABLE:
            chem = by_name[DILUTE_TABLE[stem]]
            dilute.setdefault(chem["id"], {"name": chem["name"], "files": []})["files"].append(path.name)
        info.update(matched=names, dilute_of=DILUTE_TABLE.get(stem), different=DIFFERENT_TABLE.get(stem))
        rows.append(info)
    dilute_only = {k: v for k, v in dilute.items() if k not in covers}
    dates = sorted(r["revised"] for r in rows if r["revised"])
    firsts = sorted(r["first_written"] for r in rows if r["first_written"])
    result = {"zip": str(zip_path.name), "zip_bytes": zip_path.stat().st_size, "files": rows,
              "revised_min": dates[0] if dates else None, "revised_max": dates[-1] if dates else None,
              "first_written_min": firsts[0] if firsts else None, "first_written_max": firsts[-1] if firsts else None,
              "covers": covers, "dilute_only": dilute_only,
              "dilute_below_percent": DILUTE_BELOW_PERCENT,
              "different": {k: v for k, v in DIFFERENT_TABLE.items()}}
    INVENTORY.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for r in rows:
        print(f"{r['file']} | {r['product']} | CAS {','.join(r['cas']) or '-'} | 주성분 {r['main_percent']}% | 최초 {r['first_written']} · 개정 {r['revised']}"
              f" | {r['supplier']} | → {', '.join(r['matched']) or '-'}{' (묽힌 용액: ' + r['dilute_of'] + ')' if r['dilute_of'] else ''}")
    for cid, c in covers.items():
        print(f"같은 물질: {c['name']} ← {', '.join(c['files'])} · {'; '.join(c['cas_check'])}")
    for r in rows:
        if r.get("dilute_by_percent"):
            print(f"함유량 {r['main_percent']}% < {DILUTE_BELOW_PERCENT}%라 묽힌 용액으로 뺌: {r['file']} → {', '.join(r['dilute_by_percent'])}")
    for stem, why in DIFFERENT_TABLE.items():
        print(f"다른 물질(덮지 않음): {stem} → {why}")
    print(f"날짜 없는 파일: {sum(not r['revised'] for r in rows)} · 공급자 한양상사 아닌 파일: "
          f"{[r['file'] for r in rows if r['supplier'] != '한양상사']}")
    print(f"파일 {len(rows)} · 최종 개정일 {result['revised_min']}~{result['revised_max']} · "
          f"최초 작성일 {result['first_written_min']}~{result['first_written_max']} · "
          f"177종 중 같은 물질 {len(covers)}종(묽힌 용액만 {len(dilute_only)}종: {', '.join(v['name'] for v in dilute_only.values())})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
