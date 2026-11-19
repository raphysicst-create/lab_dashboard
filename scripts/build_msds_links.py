"""약품 177종의 MSDS 링크 데이터(output/msds/msds_links.json)를 만든다.

무엇을: output/msds/cas_candidates.json의 CAS 후보를 안전보건공단 MSDS에서 찾아
  물질명·이명이 사이트 약품명과 맞는지 확인하고(cas_source = 공단 상세 화면),
  같은 CAS로 국내 시약사(대정화금·삼전순약·덕산약품) MSDS 바로 받기 링크를 찾는다.
  검색 API가 없는 업체(삼현제약 자료실)는 output/msds/extra_supplier_links.json에 손으로 대조한 링크를 붙인다.
어떻게: 조회 결과는 tmp/msds_cache/에 캐시하므로 끊겨도 다시 돌리면 이어진다.
  py -3 scripts/build_msds_links.py --fetch kosha     # 출처별로 따로(동시에) 돌릴 수 있다
  py -3 scripts/build_msds_links.py --fetch daejung   # samchun, duksan 도 같다
  py -3 scripts/build_msds_links.py                   # JSON을 만든다(캐시가 있으면 네트워크 없이, 없으면 조회)
검증: py -3 scripts/check_msds_links.py  (링크 상태 확인, 상태별 개수, 종료 코드 0)
페이지 받기·해석은 scripts/msds_sources.py(같은 호스트 1.2초 간격, 캐시).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

from msds_sources import (CACHE, DUKSAN_SEARCH, SAMCHUN_SEARCH, daejung_rows, duksan_rows, key,  # noqa: F401
                          kosha_detail, kosha_search, samchun_rows)

ROOT = Path(__file__).resolve().parents[1]
CHEMICALS = ROOT / "site/dist/data/chemicals.json"
CANDIDATES = ROOT / "output/msds/cas_candidates.json"
OUTPUT = ROOT / "output/msds/msds_links.json"
CHECK_STATE = ROOT / "tmp/msds_check_state.json"  # check_msds_links.py가 쓰는 링크 검사 결과
KNOWN_DEAD = ROOT / "output/msds/known_dead_links.json"  # 한 번이라도 죽었던 링크(빌드마다 쌓임)
EXTRA = ROOT / "output/msds/extra_supplier_links.json"  # 업체 자료실에서 손으로 대조한 링크(삼현제약)
DEAD: set[str] = set()

# 표준액·적정액·지시약·묽힌 용액·촉매는 그 시약의 MSDS가 아니므로 고르지 않는다.
# 진한 산처럼 시판 시약 자체가 수용액인 것(cas_candidates.json "sold_as_solution")은 "60%"처럼 농도만 붙어
# 이 목록에 걸리지 않으며, 그 제품이 곧 시약이다.
SOLUTION_WORDS = re.compile(
    r"solution|standard|buffer|용액|표준|\bN/\d|\d\s*N-|\bmol\b|mol/L|ppm|\(\d+(\.\d+)?M\)|indicator|test paper|in water|in ethanol|TS\b"
    r"|raney|catalyst",  # 촉매 합금(Raney nickel 등)은 판·가루 금속과 다른 제품
    re.I,
)

# 2014년 무렵 바뀐 화합물 이름과 옛 이름(사이트 이름 → 공단이 쓸 수 있는 표기).
SPELLING = [
    ("망가니즈", "망간"), ("망가니스", "망간"), ("아이오딘", "요오드"), ("브로민", "브롬"),
    ("사이안", "시안"), ("싸이오", "티오"), ("크로뮴", "크롬"), ("폼알데하이드", "포름알데히드"),
    ("폼산", "포름산"), ("다이", "디"), ("헥세인", "헥산"), ("플루오린", "플루오르"),
    ("몰리브데넘", "몰리브덴"), ("클로로폼", "클로로포름"), ("하이드", "히드"),
]
# 같은 물질의 관용명(사이트 이름 → 공단 이름·이명에서 찾을 이름). 어떤 이름으로 맞았는지 기록한다.
SYNONYMS = {
    "글리세린": ["글리세롤"], "시트르산": ["구연산"], "주석산": ["타르타르산", "주석산"],
    "젖당": ["락토오스", "락토스", "유당"], "포도당": ["글루코오스", "글루코스", "덱스트로오스", "덱스트로스"],
    "설탕": ["수크로오스", "수크로스", "자당"], "요소": ["우레아"], "장뇌": ["캠퍼", "캄파"],
    "백반": ["황산알루미늄칼륨", "칼륨명반", "명반"], "표백분": ["차아염소산칼슘", "하이포아염소산칼슘", "표백분"],
    "송진": ["로진"], "바셀린": ["페트롤라툼", "바셀린"], "파라핀": ["파라핀왁스", "파라핀"],
    "아라비아 고무": ["아라비아검", "아카시아검"], "피마자유": ["피마자유", "아주까리기름", "캐스터오일"],
    "아마유": ["아마인유", "아마씨유"], "야자유": ["코코넛유", "코코넛오일", "야자유"], "올리브유": ["올리브오일", "올리브유"],
    "한천": ["아가", "한천"], "전분": ["녹말", "전분"], "타닌산": ["탄닌산"], "붉은인": ["적린", "인(적색)"],
    "활성탄": ["활성탄", "탄소", "카본블랙"], "칼슘 카바이드": ["탄화칼슘", "칼슘카바이드"],
    "붕산 나트륨": ["사붕산나트륨", "붕사", "사붕산이나트륨"], "규산 나트륨": ["규산나트륨", "물유리"],
    "탄산수소 나트륨": ["중탄산나트륨"], "암모니아수": ["수산화암모늄", "암모니아수"], "염산": ["염화수소", "염산"],
    "에틸 에테르": ["디에틸에테르", "에틸에테르"], "디아스타제": ["디아스타제", "아밀라아제", "아밀라제"],
    "사이안화철(II)산 칼륨": ["페로시안화칼륨", "헥사시아노철(II)산칼륨", "황혈염"],
    "사이안화철(III)산 칼륨": ["페리시안화칼륨", "헥사시아노철(III)산칼륨", "적혈염"],
    "다이크로뮴산 칼륨": ["중크롬산칼륨"], "다이크로뮴산 암모늄": ["중크롬산암모늄"],
    "황화 철": ["황화철(II)"], "황화 수은": ["황화수은(II)"], "산화 납": ["산화납(II)", "일산화납"],
    "염화 코발트": ["염화코발트(II)"], "이산화 망가니스": ["이산화망간", "산화망간(IV)"],
    "수은": ["수은"], "황": ["황"], "주석": ["주석"], "페놀프탈레인": ["페놀프탈레인"],
    "메틸 오렌지": ["메틸오렌지"], "메틸렌 블루": ["메틸렌블루", "메틸티오니늄클로라이드"],
    "아세트산 알루미늄": ["아세트산알루미늄", "초산알루미늄"], "아세트산": ["초산", "빙초산"],
    "몰리브데넘산 암모늄": ["몰리브덴산암모늄", "칠몰리브덴산육암모늄"], "덱스트린": ["덱스트린"],
    "질산 은": ["질산은"], "인산": ["인산", "오르토인산"], "과염소산": ["과염소산"],
}
FORM_WORDS = re.compile(r"(가루|판|리본|선)$")  # 구리판 → 구리 처럼 형태 이름을 뗀 물질명도 본다


def norm(name: str) -> str:
    """공백을 없애고 Ⅱ 같은 호환 문자를 II로 바꿔 비교한다."""
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name)).upper()



def name_forms(name: str) -> list[tuple[str, str]]:
    """사이트 이름에서 비교할 이름들과 그 근거를 만든다."""
    forms = [(name, "이름")]
    base = FORM_WORDS.sub("", name.replace(" ", ""))
    if base != name.replace(" ", ""):
        forms.append((base, "형태 이름 뗌"))
    for old, new in SPELLING:
        for form, why in list(forms):
            if old in form:
                forms.append((form.replace(old, new), f"{why}+표기 변이({old}→{new})"))
    for alias in SYNONYMS.get(name, []):
        forms.append((alias, f"관용명({alias})"))
    return forms


def korean_part(kosha_name: str) -> str:
    """'산화 구리(II)(COPPER(II) OXIDE)'처럼 붙은 영문 괄호를 뗀다."""
    return re.split(r"\((?=[A-Z0-9,\- ]*[A-Z]{3})", kosha_name, maxsplit=1)[0]


def match_name(name: str, aliases: list[str], kosha_names: list[str]) -> str | None:
    """사이트 이름(또는 표기 변이·관용명)이 공단 물질명·이명의 한글 부분과 같으면 근거를 돌려준다."""
    targets = [norm(korean_part(k)) for k in kosha_names]
    for candidate in [name, *aliases]:
        for form, why in name_forms(candidate):
            wanted = norm(form)
            for index, target in enumerate(targets):
                if target == wanted:
                    where = "물질명" if index == 0 else "이명"
                    return f"{where} 일치({why})"
    return None


def english_name(kosha_title: str | None) -> str:
    found = re.search(r"\(([A-Z][A-Z0-9 ,()\-']+)\)\s*$", kosha_title or "")
    return found.group(1).lower() if found else ""


# ---------------- 업체 ----------------
LOW_PERCENT = 50  # 이보다 묽은 제품(예: 질산 9%, 아세트산 10%)은 묽힌 용액으로 보고 고르지 않는다
DILUTION_RATIO = re.compile(r"\b1\s*:\s*\d+\b")  # "Sulfuric Acid 1:2"처럼 물에 묽힌 제품도 고르지 않는다
# 이성질체 혼합 제품(Hexanes 등)은 순물질 제품(n-Hexane)이 있으면 그 뒤로
ISOMER_MIXTURE = re.compile(r"\bhexanes\b|\bxylenes\b|isomers", re.I)
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*[%％]")


SOLUTION_LOW_PERCENT = 25  # 시판 시약이 진한 수용액인 약품(과산화 수소 30%, 암모니아수 25% 등)의 기준


def is_dilute(product: str, low_percent: float = LOW_PERCENT) -> bool:
    percent = PERCENT.search(product)
    return bool(percent and float(percent.group(1)) < low_percent) or bool(DILUTION_RATIO.search(product))


def words(text: str) -> set[str]:
    spelled = text.lower().replace("aluminium", "aluminum").replace("sulphate", "sulfate")
    return set(re.findall(r"[a-z]{3,}", spelled))


def consensus_words(rows_by_supplier: dict[str, list[dict]], english: str) -> set[str]:
    """두 곳 이상 업체 제품명에 나오는 단어 + 공단 영문명 단어. 상표명·세정제 같은 엉뚱한 제품을 걸러 낸다."""
    counts: dict[str, int] = {}
    for rows in rows_by_supplier.values():
        for word in set().union(*(words(r["product"]) for r in rows)) if rows else set():
            counts[word] = counts.get(word, 0) + 1
    return {w for w, n in counts.items() if n >= 2} | words(english)


def pick(rows: list[dict], english: str, common: set[str], low_percent: float = LOW_PERCENT) -> dict | None:
    """표준액·묽힌 용액을 빼고 고른다: 공단 영문명과 같은 이름 → 이성질체 혼합이 아닌 것
    → 공통 단어 비율이 높은 이름 → 농도가 높은 것 → 짧은 이름.
    공통 단어가 하나도 없는 제품은 고르지 않는다(공통 단어를 정할 수 없을 때는 예외)."""
    pure = [r for r in rows if not SOLUTION_WORDS.search(r["product"]) and not is_dilute(r["product"], low_percent)]
    if common:
        pure = [r for r in pure if words(r["product"]) & common]
    if not pure:
        return None

    def score(row: dict) -> tuple:
        plain = re.split(r",|\(|\s\d", row["product"].lower())[0].strip()
        own = words(row["product"]) or {""}
        percent = PERCENT.search(row["product"])
        strength = float(percent.group(1)) if percent else 100.0  # % 표기가 없으면 시약 그대로로 본다
        mixed = bool(ISOMER_MIXTURE.search(row["product"]))
        return (0 if english and plain == english else 1, mixed, -len(own & common) / len(own), -strength,
                len(row["product"]))
    return sorted(pure, key=score)[0]



SUPPLIERS = {
    "daejung": ("대정화금", daejung_rows, "ko"),
    "samchun": ("삼전순약공업", samchun_rows, "ko"),
    "duksan": ("덕산약품공업", duksan_rows, "en"),
}


def load_inputs() -> tuple[list[dict], dict, dict]:
    chemicals = json.loads(CHEMICALS.read_text(encoding="utf-8"))
    candidates = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    names = [c["name"] for c in chemicals]
    listed = set(candidates["cas"]) | set(candidates["na"])
    missing = [n for n in names if n not in listed]
    extra = sorted(listed - set(names)) + sorted(set(candidates.get("manual", {})) - set(candidates["cas"]))
    if missing or extra or len(set(names)) != len(names):
        sys.exit(f"후보표와 약품 목록이 다르다: 빠짐 {missing} / 남음 {extra}")
    MANUAL.update(candidates.get("manual", {}))
    HYDRATES.update({k: v for k, v in candidates.get("hydrate_cas", {}).items() if not k.startswith("_")})
    SOLD_AS_SOLUTION.update({k: v for k, v in candidates.get("sold_as_solution", {}).items() if not k.startswith("_")})
    for extra in json.loads(EXTRA.read_text(encoding="utf-8"))["links"] if EXTRA.exists() else []:
        if extra["name"] not in names:
            sys.exit(f"extra_supplier_links.json의 약품 이름이 목록에 없다: {extra['name']}")
        EXTRA_LINKS.setdefault(extra["name"], []).append(extra)
    return chemicals, candidates["cas"], candidates["na"]


# 검색 API가 없는 업체 자료실에서 부서장이 손으로 대조한 링크(output/msds/extra_supplier_links.json).
EXTRA_LINKS: dict[str, list[dict]] = {}


# 업체가 수화물로만 파는 시약의 수화물 CAS(cas_candidates.json "hydrate_cas").
HYDRATES: dict[str, list[str]] = {}
HYDRATE_WORD = re.compile(r"hydrate", re.I)
# 시판 시약이 진한 수용액인 약품과 그 농도(cas_candidates.json "sold_as_solution").
SOLD_AS_SOLUTION: dict[str, str] = {}


def dead_links() -> set[str]:
    """링크 검사(check_msds_links.py)에서 실패한 URL을 KNOWN_DEAD에 쌓아 두고 돌려준다.
    다음 빌드는 이 URL을 고르지 않고 다음 후보 제품을 고른다."""
    known = set(json.loads(KNOWN_DEAD.read_text(encoding="utf-8"))) if KNOWN_DEAD.exists() else set()
    if CHECK_STATE.exists():
        results = json.loads(CHECK_STATE.read_text(encoding="utf-8")).get("results", {})
        known |= {url for url, result in results.items() if not result.get("ok")}
    KNOWN_DEAD.write_text(json.dumps(sorted(known), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return known


def supplier_rows(name: str, cas: str, rows_of) -> tuple[list[dict], str]:
    """대표 CAS의 순물질 제품을 먼저, 없으면 수화물 CAS에서 이름에 hydrate가 있는 제품을 돌려준다."""
    live = lambda r: r["url"] and r["url"] not in DEAD  # noqa: E731
    rows = [r for r in rows_of(cas) if live(r) and not SOLUTION_WORDS.search(r["product"])]
    if rows:
        return rows, cas
    for hydrate_cas in HYDRATES.get(name, []):
        rows = [r for r in rows_of(hydrate_cas) if live(r) and HYDRATE_WORD.search(r["product"])]
        if rows:
            return rows, hydrate_cas
    return [], cas


# 부서장이 출처 화면을 보고 같은 물질로 대조한 것(cas_candidates.json "manual").
MANUAL: dict[str, dict] = {}


def find_cas_source(chemical: dict, cas: str) -> tuple[dict | None, str | None, str | None, str]:
    """CAS 출처를 찾는다. 돌려주는 것: (공단 상세 또는 None, 출처 URL, 일치 근거, 못 찾은 이유).

    순서: ① 공단 물질명·이명 자동 일치 ② 부서장 대조표(공단) ③ 덕산 MSDS 검색 화면의 국문 제품명 자동 일치
    ④ 부서장 대조표(업체 검색 화면).
    """
    name = chemical["name"]
    details = [kosha_detail(h["chem_id"]) for h in kosha_search(cas)]
    details = [d for d in details if d["cas"] == cas]
    for detail in details:
        why = match_name(name, chemical.get("aliases") or [], detail["names"])
        if why:
            return detail, detail["url"], f"{detail['title']} · {why}", ""
    manual = MANUAL.get(name)
    if manual and manual["source"] == "kosha":
        for detail in details:
            if detail["title"] == manual["expect"]:
                return detail, detail["url"], f"{detail['title']} · 부서장 대조: {manual['reason']}", ""
    for row in duksan_rows(cas):
        why = match_name(name, chemical.get("aliases") or [], [row["product_ko"]])
        if why:
            reason = f"덕산약품 MSDS 검색 화면 국문명 '{row['product_ko']}' · {why.replace('물질명 ', '')}"
            return None, DUKSAN_SEARCH.format(cas=cas), reason, ""
    if manual and manual["source"] == "samchun":
        if any(r["product"] == manual["expect"] for r in samchun_rows(cas)):
            return None, SAMCHUN_SEARCH.format(cas=cas), f"삼전순약 MSDS 검색 화면 '{manual['expect']}' · 부서장 대조: {manual['reason']}", ""
    seen = "; ".join(d["title"] or "?" for d in details) or "공단 MSDS 검색 결과 없음"
    return None, None, None, f"CAS 후보 {cas}를 공공·업체 화면에서 이름으로 확인하지 못함(공단 물질명: {seen})."


def fetch_source(source: str) -> None:
    _, cas_map, _ = load_inputs()
    every_cas = set(cas_map.values()) if source == "kosha" else set(cas_map.values()) | {c for v in HYDRATES.values() for c in v}
    for index, cas in enumerate(sorted(every_cas), 1):
        try:
            if source == "kosha":
                for hit in kosha_search(cas):
                    kosha_detail(hit["chem_id"])
            else:
                SUPPLIERS[source][1](cas)
        except Exception as error:  # 한 건 실패는 기록하고 다음으로 간다
            print(f"[{source}] {cas} 실패: {error}", flush=True)
        if index % 20 == 0:
            print(f"[{source}] {index}건", flush=True)


def build_record(chemical: dict, cas_map: dict, na_map: dict) -> dict:
    record = {"id": chemical["id"], "name": chemical["name"], "cas": None, "cas_source": None,
              "cas_match": None, "status": None, "links": [], "note": ""}
    name = chemical["name"]
    if name in na_map:
        record.update(status="해당 없음", note=na_map[name])
        return record
    cas = cas_map[name]
    detail, source_url, why, failure = find_cas_source(chemical, cas)
    if not source_url:
        record.update(status="미확인", note=failure)
        return record
    record.update(cas=cas, cas_source=source_url, cas_match=why)
    english = english_name(detail["title"] if detail else None)
    found = {label: supplier_rows(name, cas, rows_of) for label, rows_of, _ in SUPPLIERS.values()}
    common = consensus_words({label: rows for label, (rows, _) in found.items()}, english)
    for label, _, lang in SUPPLIERS.values():
        rows, product_cas = found[label]
        chosen = pick(rows, english, common, SOLUTION_LOW_PERCENT if name in SOLD_AS_SOLUTION else LOW_PERCENT)
        if chosen:
            product = chosen["product"] if product_cas == cas else f"{chosen['product']} (수화물 CAS {product_cas})"
            record["links"].append(link(label, chosen["url"], "제조사", lang, product))
    for extra in EXTRA_LINKS.get(name, []):
        if extra["url"] not in DEAD:
            record["links"].append(link(extra["supplier"], extra["url"], "제조사", extra["lang"], extra["product"]))
    if detail:
        record["links"].append(link("안전보건공단", detail["url"], "공공", "ko", detail["title"], detail["revised"]))
    makers = [l["supplier"] for l in record["links"] if l["kind"] == "제조사"]
    if makers:
        record["status"] = "확인됨"
        record["note"] = f"제조사 {len(makers)}곳({', '.join(makers)})."
    elif detail:
        record["status"] = "공공만"
        record["note"] = "국내 3사 검색에서 같은 CAS의 순물질 제품 MSDS 바로 받기 링크 없음."
    else:
        record["status"] = "미확인"
        record["note"] = "CAS는 업체 화면에서 확인했으나 바로 받기 링크와 공단 MSDS가 모두 없음."
    if not detail and makers:
        record["note"] += " 공단 MSDS 항목이 없거나 다른 형태(흄·표준용액)라 공공 링크는 넣지 않음."
    if name in SOLD_AS_SOLUTION and makers:
        record["note"] += f" 시판 시약이 {SOLD_AS_SOLUTION[name]}이라 그 제품 MSDS를 연결함(표준액·묽힌 용액은 제외)."
    record["note"] += " 수화물·등급별 제품은 CAS가 다를 수 있다."
    return record


def link(supplier: str, url: str, kind: str, lang: str, product: str | None, revised: str | None = None) -> dict:
    return {"supplier": supplier, "url": url, "kind": kind, "lang": lang, "product": product,
            "revised": revised, "checked_at": None, "http_status": None, "content_type": None}


def build() -> None:
    chemicals, cas_map, na_map = load_inputs()
    DEAD.update(dead_links())
    if DEAD:
        print(f"지난 검사에서 실패한 링크 {len(DEAD)}개는 고르지 않음")
    records = [build_record(c, cas_map, na_map) for c in chemicals]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(records, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts: dict[str, int] = {}
    for r in records:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(json.dumps(counts, ensure_ascii=False), "→", OUTPUT.relative_to(ROOT))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fetch", choices=["kosha", *SUPPLIERS], help="이 출처만 받아 캐시에 넣는다")
    args = parser.parse_args()
    if args.fetch:
        fetch_source(args.fetch)
    else:
        build()


if __name__ == "__main__":
    main()
