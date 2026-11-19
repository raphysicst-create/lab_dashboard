"""사이트용 MSDS 받는 곳 자료(site/dist/data/msds.json)를 만든다.

무엇을: ops 조사 결과(output/msds/supplier_access.json, msds_links.json)에서
  교사에게 보일 것(링크·업체명·받는 순서·언어·날짜·주의 문구)만 골라 공개 파일 하나로 쓴다.
  원자료 경로·요청 기록·확인 방법 같은 내부 정보는 넣지 않는다.
  사용자 결정(2026-11-19)을 아래 상수로 적용한다.
    1. 링크만 둔다(모든 업체). MSDS 파일을 저장소·사이트에 복사하지 않는다 → 출력에는 http(s) 주소만.
    2. 한양상사는 최신판(키트랩 2025-07-16 묶음)을 안내하고 사이언쌤 2014~16 판은 뺀다.
    3. kueong in chemical은 넣지 않는다.
어떻게: py -3 scripts/build_msds_site_data.py
검증: 같은 명령을 두 번 돌려 해시가 같은지 본다(출력 마지막 줄 sha256).
  화면 검사는 node scripts/verify_msds.cjs(정적 서버 127.0.0.1:4173 필요).
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACCESS = ROOT / 'output/msds/supplier_access.json'
LINKS = ROOT / 'output/msds/msds_links.json'
CHEMICALS = ROOT / 'site/dist/data/chemicals.json'
DEST = ROOT / 'site/dist/data/msds.json'

# 결정 3: 업체를 특정하지 못한 상표는 사이트에 올리지 않는다.
EXCLUDED_SUPPLIERS = {'kueongin'}
EXPECTED_SUPPLIER_COUNT = 8
# 결정 2: 한양상사 옛 판(사이언쌤 2014~16 zip) 주소는 뺀다.
EXCLUDED_HOSTS = {'www.srs7909.co.kr', 'srs7909.co.kr'}
# 약품 하나에만 맞는 예시 주소(염화 나트륨 검색 결과·영문 PDF, 사용자가 준 글 하나)는
# 업체 안내에서 뺀다. 약품별 주소는 msds_links.json에서 따로 붙는다.
EXAMPLE_ONLY_URLS = {
    'https://www.daejungchem.co.kr/02_product/search/?TestType=ko&cNav=7&S_STR1=7647-14-5',
    'https://duksan.kr/uploads/msds_eng/825e_Sodium%20Chloride.pdf',
    'https://sciencemall.kr/board/free/read.html?no=14877&board_no=7',
}
# 공개 파일에 나오면 안 되는 내부 낱말(조사 방법·원자료·요청 기록·사람 결정).
INTERNAL_WORDS = ('실연', '앞 임무', 'MSDS 임무', 'robots', '검사기', '사람 결정', '사용자가 준',
                  'Aside', '구글', 'docs/', 'tmp/', 'output/', 'walkthrough', 'evidence',
                  '요청 기록', 'srs7909', '사이언쌤', 'kueong', '경인')
# msds_links.json의 업체 이름 → supplier_access.json의 업체 id. 공단은 업체가 아니다.
LINK_SUPPLIER_IDS = {'대정화금': 'daejung', '삼전순약공업': 'samchun',
                     '덕산약품공업': 'duksan', '삼현제약': 'samhyun'}
PUBLIC_REFERENCE = '안전보건공단'
LANG_LABELS = {'ko': '국문', 'en': '영문'}
PLACE_LABELS = {'검색': 'MSDS 검색 화면', '자료실': 'MSDS 자료실', '글': '게시 글', 'PDF': 'PDF'}
# 업체별 주의(교사에게 보일 문구). ops 보고서 주의 칸을 존댓말·사실만으로 옮겼다.
PUBLIC_CAUTIONS = {
    'daejung': [
        '검색 결과에 대정화금이 파는 일본 제조사(JUNSEI·KANTO·WAKO) 제품도 섞여 나옵니다. "DAEJUNG"으로 거른 뒤 병 라벨과 품번·등급·용량이 같은 줄을 고르세요.',
        'PDF는 화면에 열리지 않고 파일로 내려받아집니다.',
    ],
    'duksan': [
        '국문 MSDS는 "인쇄"를 누를 때마다 새 창으로 만들어져 주소를 저장할 수 없습니다. 팝업 차단을 풀고 매번 검색해서 여세요.',
        'MSDS 문의: 070-8858-9108(덕산 검색 화면 안내).',
    ],
    'samchun': [
        '삼전 검색 화면 안내(그대로): "본 MSDS 자료는 내부배포 및 사용만을 위해 복사가 가능하며 본 MSDS 자료의 일부 또는 전부를 복제하여 판매하거나 외부적 용도 사용을 위해 제 3자에게 판매 및 유출하는 행위는 저작권법에 의해 처벌받을 수 있음을 주의하시기 바랍니다." 학교 안 비치용으로 받아 쓰세요.',
        'MSDS 문의: 031-668-0700(삼전 검색 화면 안내).',
    ],
    'samhyun': [
        '자료실에는 원료 9종(명반·중조·유황·붕사·붕산·염산·아세톤·메틸알콜·글리세린) MSDS만 있습니다.',
        '소독용 에탄올 같은 의약품·의약외품 MSDS는 요청한 경우에만 제한적으로 제공합니다. 안내 글의 메일로 요청하세요.',
    ],
    'hanyang': [
        '한양상사 자체 누리집은 찾지 못했습니다. 키트랩·미래과학 자료실에 올라온 자료입니다.',
        '자료에 병 약품이 없거나 판이 오래됐으면 한양상사(02-762-1105)에 최신판을 요청하세요.',
        '한양상사 MSDS의 제조자 칸이 덕산약품·대정화금 등이면 그 제조사 안내도 함께 보세요.',
    ],
    'taejin': [
        '검색 기간 기본값이 "일주일"이라 "전체"로 바꿔야 결과가 나옵니다.',
        '한 글에 태진 자체 파일과 제조사 사본(대정·삼전)이 함께 있습니다. 병 라벨 업체와 같은 파일을 고르세요.',
    ],
    'kitlab': [
        '같은 약품도 업체별로 글이 따로 있습니다. 병 라벨 업체와 같은 글을 고르고, 글 날짜가 오래됐으면 업체 누리집의 최신판과 비교하세요.',
    ],
    'miraes': [
        '글 제목 끝에 MSDS 업체가 붙습니다("-한양상사", "-태진상사"). 병 라벨 업체와 같은 글을 고르세요.',
        '첫 화면의 자료실 버튼이 글자 없는 그림이라 이 주소로 바로 여는 편이 쉽습니다.',
    ],
}
DATE = re.compile(r'^(\d{4}-\d{2}-\d{2})')
PAREN = re.compile(r'\s*\([^()]*\)')
# "해당 없음" 메모의 "수산화 칼슘 항목을 본다" → 그 약품 화면으로 가는 버튼(see).
SEE_ALSO = re.compile(r'([^.()]+?) 항목')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def has_internal(text):
    return any(word in text for word in INTERNAL_WORDS)


def clean_step(text):
    """괄호 속 내부 메모(조사 방법 설명)만 지운다. 나머지 괄호는 남긴다."""
    return PAREN.sub(lambda m: '' if has_internal(m.group(0)) else m.group(0), text).strip()


def language(text):
    head = text.split('(')[0].strip()
    return '국문·영문' if head == '둘 다' else head


def public_place(access):
    match = DATE.match(access['latest_date'])
    return {
        'label': PLACE_LABELS.get(access['kind'], access['kind']),
        'url': access['url'],
        'language': language(access['language']),
        'latest_date': match.group(1) if match else None,
        'steps': [clean_step(step) for step in access['steps']],
    }


def keep_place(access):
    url = access['url']
    host = re.sub(r'^https?://([^/]+).*$', r'\1', url)
    return url.startswith(('http://', 'https://')) and host not in EXCLUDED_HOSTS \
        and url not in EXAMPLE_ONLY_URLS


def public_suppliers(source):
    suppliers = []
    for item in source['suppliers']:
        if item['id'] in EXCLUDED_SUPPLIERS:
            continue
        places = [public_place(access) for access in item['access'] if keep_place(access)]
        assert places, f"{item['id']}: 남은 받는 곳이 없다"
        suppliers.append({
            'id': item['id'], 'name': item['supplier'], 'role': item['role'],
            'aliases': item['aliases'], 'line': item['site_line'],
            'places': places, 'cautions': PUBLIC_CAUTIONS[item['id']],
        })
    return suppliers


def see_also(note, id_by_name):
    match = SEE_ALSO.search(note or '')
    if not match:
        return []
    names = [name.strip() for name in match.group(1).split('·')]
    missing = [name for name in names if name not in id_by_name]
    assert not missing, f'메모의 약품 이름을 찾지 못함: {missing}'
    return [id_by_name[name] for name in names]


def public_chemicals(links, chemicals):
    by_id = {item['id']: item for item in links}
    id_by_name = {chemical['name']: chemical['id'] for chemical in chemicals}
    chemical_ids = [chemical['id'] for chemical in chemicals]
    result = {}
    for chemical_id in sorted(chemical_ids):
        item = by_id.get(chemical_id)
        if item is None:
            result[chemical_id] = {'status': '자료 없음', 'links': []}
            continue
        entry = {'status': item['status'], 'links': []}
        for link in item['links']:
            if not link['url'].startswith(('http://', 'https://')) or link['http_status'] != 200:
                continue
            reference = link['supplier'] == PUBLIC_REFERENCE
            entry['links'].append({
                'supplier': link['supplier'],
                'supplier_id': None if reference else LINK_SUPPLIER_IDS[link['supplier']],
                'reference': reference,
                'url': link['url'],
                'language': LANG_LABELS[link['lang']],
                'product': link['product'],
                'revised': link['revised'],
            })
        # 공단(참고용)은 맨 뒤. 같은 묶음 안에서는 원래 순서를 지킨다.
        entry['links'].sort(key=lambda link: link['reference'])
        if item['status'] == '해당 없음' and see_also(item['note'], id_by_name):
            entry['see'] = see_also(item['note'], id_by_name)
        result[chemical_id] = entry
    return result


def check(data):
    text = json.dumps(data, ensure_ascii=False)
    problems = [word for word in INTERNAL_WORDS if word in text]
    ids = [supplier['id'] for supplier in data['suppliers']]
    if len(ids) != EXPECTED_SUPPLIER_COUNT:
        problems.append(f'업체 수 {len(ids)} != {EXPECTED_SUPPLIER_COUNT}')
    problems += [f'제외 업체 {i}' for i in EXCLUDED_SUPPLIERS if i in ids]
    urls = [place['url'] for supplier in data['suppliers'] for place in supplier['places']]
    urls += [link['url'] for entry in data['chemicals'].values() for link in entry['links']]
    urls.append(data['reference']['url'])
    problems += [f'링크가 아님 {url}' for url in urls if not url.startswith(('http://', 'https://'))]
    problems += [f'제외 주소 {url}' for url in urls if any(host in url for host in EXCLUDED_HOSTS)]
    hanyang = next(s for s in data['suppliers'] if s['id'] == 'hanyang')
    if '2025-07-16' not in [place['latest_date'] for place in hanyang['places']]:
        problems.append('한양상사 최신판(2025-07-16) 안내 없음')
    return problems


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    access = read(ACCESS)
    chemicals = read(CHEMICALS)
    chemical_ids = [chemical['id'] for chemical in chemicals]
    data = {
        'checked_at': access['checked_at'],
        'reference': {'name': access['fallback']['name'], 'url': access['fallback']['url']},
        'suppliers': public_suppliers(access),
        'chemicals': public_chemicals(read(LINKS), chemicals),
    }
    problems = check(data)
    if problems:
        print('실패:', *problems, sep='\n- ')
        return 1
    body = json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n'
    DEST.write_text(body, encoding='utf-8', newline='\n')
    entries = data['chemicals'].values()
    direct = sum(any(not link['reference'] for link in entry['links']) for entry in entries)
    reference_only = sum(bool(entry['links']) and all(link['reference'] for link in entry['links'])
                         for entry in entries)
    print(f'업체 {len(data["suppliers"])}곳: ' + ', '.join(s['name'] for s in data['suppliers']))
    print(f'약품 {len(chemical_ids)}종 · 업체 바로 링크 있음 {direct} · 안전보건공단만 {reference_only}'
          f' · 링크 없음 {len(chemical_ids) - direct - reference_only}')
    print(f'{DEST.relative_to(ROOT).as_posix()} {len(body.encode("utf-8")):,} B'
          f' sha256 {hashlib.sha256(body.encode("utf-8")).hexdigest()}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
