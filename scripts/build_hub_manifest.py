"""Build site/dist/hub-manifest.json, the activity list that the 실험 허브 reads.

공개 데이터(site/dist/data/activities.json, achievements.json)만 읽으므로 로컬 원자료 없이 실행된다.
원문 값은 그대로 옮긴다. 미확인 목록(null)과 확인된 빈 목록([])을 구분해 보존하고,
연결된 성취기준이 없으면 standards를 null로 둔다(없음이 아니라 미확인).

    python scripts/build_hub_manifest.py          # 목록 파일 재생성
    python scripts/build_hub_manifest.py --check  # 현재 파일이 공개 데이터와 일치하는지 검사
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'site/dist/data'
OUTPUT = ROOT / 'site/dist/hub-manifest.json'
SCHEMA = 'hub-manifest/v1'
BASE_URL = 'https://raphysicst-create.github.io/lab_dashboard/'
HASH_PREFIX = '#activity='


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build():
    activities_path = DATA / 'activities.json'
    achievements_path = DATA / 'achievements.json'
    activities = json.loads(activities_path.read_text(encoding='utf-8-sig'))
    achievements = json.loads(achievements_path.read_text(encoding='utf-8-sig'))
    code_by_id = {item['id']: item['code'] for item in achievements}
    items = []
    for activity in activities:
        ids = activity.get('achievement_ids') or []
        standards = [code_by_id[achievement_id] for achievement_id in ids] or None
        items.append({
            'id': activity['id'],
            'title': activity['title'],
            'school_level': activity['school_level'],
            'grade_key': activity['grade_key'],
            'unit': activity['unit'],
            'publisher': activity['publisher_raw'],
            'standards': standards,
            'equipment': activity['equipment'],
            'supplies': activity['supplies'],
            'path': HASH_PREFIX + activity['id'],
        })
    manifest = {
        'schema': SCHEMA,
        'project': 'lab_dashboard',
        'base_url': BASE_URL,
        'notes': {
            'standards': '2022 개정 성취기준 코드(대괄호 없음). null은 연결 미확인.',
            'equipment_supplies': 'null은 준비물 목록 미확인, []는 확인된 목록에서 해당 분류 없음.',
            'path': 'base_url 뒤에 붙이면 해당 활동 상세가 열린다.',
        },
        'source_sha256': {
            'data/activities.json': sha256(activities_path),
            'data/achievements.json': sha256(achievements_path),
        },
        'item_count': len(items),
        'items': items,
    }
    return json.dumps(manifest, ensure_ascii=False, indent=1) + '\n'


def main():
    text = build()
    if '--check' in sys.argv[1:]:
        current = OUTPUT.read_text(encoding='utf-8') if OUTPUT.exists() else None
        if current != text:
            print('hub-manifest.json이 공개 데이터와 다릅니다. python scripts/build_hub_manifest.py로 다시 만드세요.')
            sys.exit(1)
        print('hub-manifest.json 일치')
        return
    OUTPUT.write_text(text, encoding='utf-8')
    print(f'wrote {OUTPUT.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
