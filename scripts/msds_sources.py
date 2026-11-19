"""MSDS 출처 페이지 받기와 해석: 안전보건공단 MSDS, 대정화금·삼전순약·덕산약품 MSDS 검색.

무엇을: CAS 하나로 각 출처를 GET으로 조회해 물질명·CAS·바로 받기 URL을 뽑는다.
  받은 페이지는 tmp/msds_cache/에 그대로 저장하고, 다음에는 네트워크 없이 캐시를 읽는다.
  같은 호스트 요청 사이는 REQUEST_DELAY_SECONDS 이상 쉰다(3xx도 직접 따라가며 매번 쉰다).
  가입·로그인 페이지는 부르지 않는다. 검사기(check_msds_links.py)도 여기의 polite_request를 쓴다.
어떻게: build_msds_links.py가 불러 쓴다(혼자 돌리는 파일이 아니다).
검증: py -3 scripts/test_msds_redirects.py (네트워크 없는 리디렉션·간격 시험)
  그다음 py -3 scripts/build_msds_links.py 후 py -3 scripts/check_msds_links.py
"""
from __future__ import annotations

import hashlib
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "tmp/msds_cache"
REQUEST_DELAY_SECONDS = 1.2
USER_AGENT = "Mozilla/5.0 (compatible; lab-dashboard-msds-check/1.0)"

KOSHA = "https://msds.kosha.or.kr/MSDSInfo/kcic"
KOSHA_SEARCH = KOSHA + "/msdssearchMsds.do?searchCondition=cas_no&searchKeyword={cas}&listType=msds&pageIndex=1&pageSize=50"
KOSHA_DETAIL = KOSHA + "/msdsdetail.do?chem_id={chem_id}&viewType=msds"
DAEJUNG = "https://www.daejungchem.co.kr"
DAEJUNG_LIST = DAEJUNG + "/02_product/search/_get.List.php?page=1&list_per_page=100&page_scale=10&S_STR1={cas}&S_KINDS=&S_KINDS2=&S_ORDER=&S_ADESC=&S_MAKER=&S_LIKE=&cNav=7"
DAEJUNG_FILE = DAEJUNG + "/api/get_file.php?type=msds&SEQ={seq}&FN=2"
SAMCHUN = "https://www.samchun.com"
SAMCHUN_SEARCH = SAMCHUN + "/en/sub/product/msds.asp?s_opt1=CASNumber&s_opt2=e&s_keyword={cas}"
DUKSAN = "https://duksan.kr"
DUKSAN_SEARCH = DUKSAN + "/page/03/msds.php?s_type=A.msds_prod1_Cas&keyword={cas}"

MAX_REDIRECTS = 5


class Pacer:
    """같은 호스트로 가는 요청 사이를 REQUEST_DELAY_SECONDS 이상 띄운다(리디렉션으로 가는 요청도 포함)."""

    def __init__(self) -> None:
        self.last: dict[str, float] = {}

    def wait(self, url: str) -> None:
        host = urllib.parse.urlsplit(url).netloc
        gap = REQUEST_DELAY_SECONDS - (time.time() - self.last.get(host, 0.0))
        if gap > 0:
            time.sleep(gap)
        self.last[host] = time.time()


class _NoAutoRedirect(urllib.request.HTTPRedirectHandler):
    """urllib의 자동 리디렉션을 끈다. 자동으로 따라가면 대기를 건너뛰고 HEAD·Range가 바뀐다."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        return None


_OPENER = urllib.request.build_opener(_NoAutoRedirect)


def polite_request(url: str, pacer: Pacer, method: str = "GET", headers: dict | None = None,
                   read_body: bool = True) -> tuple[int, object, bytes, str]:
    """요청 하나를 보낸다. 3xx는 Location을 직접 따라가며, 매 요청 전에 호스트별로 쉬고 method·headers를 그대로 쓴다.
    돌려주는 것: (마지막 상태 코드, 마지막 응답 헤더, 본문(read_body일 때만), 마지막 URL)."""
    for _ in range(MAX_REDIRECTS + 1):
        pacer.wait(url)
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})}, method=method)
        try:
            with _OPENER.open(request, timeout=40) as response:
                return response.status, response.headers, response.read() if read_body else b"", url
        except urllib.error.HTTPError as error:
            location = error.headers.get("Location") if error.headers else None
            if 300 <= error.code < 400 and location:
                url = urllib.parse.urljoin(url, location)
                continue
            return error.code, error.headers, b"", url
    raise RuntimeError(f"리디렉션이 {MAX_REDIRECTS}번을 넘음: {url}")


PACER = Pacer()


def fetch(url: str, cache_key: str) -> str:
    """캐시에 있으면 읽고, 없으면 호스트별로 쉬었다가 받는다."""
    path = CACHE / f"{cache_key}.html"
    if path.exists():
        return path.read_text(encoding="utf-8")
    status, _, raw, _ = polite_request(url, PACER)
    if not 200 <= status < 300:
        raise RuntimeError(f"HTTP {status}: {url}")
    text = decode(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def decode(raw: bytes) -> str:
    for encoding in ("utf-8", "cp949"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def key(source: str, value: str) -> str:
    return f"{source}/" + re.sub(r"[^0-9A-Za-z-]", "_", value)[:60] + "-" + hashlib.sha1(value.encode()).hexdigest()[:6]


def text_of(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


# ---------------- 안전보건공단 ----------------
def kosha_search(cas: str) -> list[dict]:
    page = fetch(KOSHA_SEARCH.format(cas=cas), key("kosha_search", cas))
    hits = []
    for match in re.finditer(r"getDetail\('msds'\s*,\s*'(\d+)'\)", page):
        row = page[match.start(): page.find("</tr>", match.start())]
        cells = [text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        hits.append({"chem_id": match.group(1), "cells": cells})
    unique = {h["chem_id"]: h for h in hits}
    return list(unique.values())


def kosha_detail(chem_id: str) -> dict:
    url = KOSHA_DETAIL.format(chem_id=chem_id)
    page = fetch(url, key("kosha_detail", chem_id))
    title = re.search(r'<h3 class="BodyTit01">(.*?)</h3>', page, re.S)
    cas = re.search(r"CAS No : </dt>\s*<dd[^>]*>([^<&]*)", page)
    synonyms = re.search(r"이명\(관용명\)</th>\s*<td[^>]*>(.*?)</td>", page, re.S)
    revised = re.search(r"최종 개정일자\s*(?:</[^>]+>\s*)*([0-9]{4}-[0-9]{2}-[0-9]{2})", text_of(page)) or re.search(
        r"최종 개정일자 ([0-9]{4}-[0-9]{2}-[0-9]{2})", text_of(page))
    names = [text_of(title.group(1))] if title else []
    if synonyms:
        names += [s.strip() for s in text_of(synonyms.group(1)).split(";") if s.strip()]
    return {
        "url": url,
        "title": names[0] if names else None,
        "cas": cas.group(1).strip() if cas else None,
        "names": names,
        "revised": revised.group(1) if revised else None,
    }

# ---------------- 업체 MSDS 검색 ----------------
def daejung_rows(cas: str) -> list[dict]:
    page = fetch(DAEJUNG_LIST.format(cas=cas), key("daejung", cas))
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        seq = re.search(r"onView_attfile\((\d+),'([^']*)'\)", tr)
        maker = re.search(r"/update/maker/([A-Za-z]+)_", tr)
        tds = [text_of(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if seq and maker and maker.group(1) == "DJ" and len(tds) > 3 and tds[1] == cas:
            rows.append({"product": seq.group(2), "url": DAEJUNG_FILE.format(seq=seq.group(1))})
    return rows


def samchun_rows(cas: str) -> list[dict]:
    page = fetch(SAMCHUN_SEARCH.format(cas=cas), key("samchun", cas))
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) >= 3 and text_of(tds[0]) == cas:
            korean = re.search(r'href="(/upload/pdf/[^"]+)"', tds[2])
            if korean:
                rows.append({"product": text_of(tds[1]), "url": SAMCHUN + urllib.parse.quote(korean.group(1), safe="/")})
    return rows


def duksan_rows(cas: str) -> list[dict]:
    page = fetch(DUKSAN_SEARCH.format(cas=cas), key("duksan", cas))
    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) >= 4 and text_of(tds[0]) == cas:
            english_pdf = re.search(r'href="(/uploads/msds_eng/[^"?]+)', tds[3])
            rows.append({
                "product": text_of(tds[1]), "product_ko": text_of(tds[2]),
                "url": DUKSAN + english_pdf.group(1) if english_pdf else None,
            })
    return rows
