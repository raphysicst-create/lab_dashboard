"""Check site/dist/hub-manifest.json against the public activity and achievement data."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
read = lambda path: json.loads((ROOT / path).read_text(encoding='utf-8-sig'))

check = subprocess.run([sys.executable, str(ROOT / 'scripts/build_hub_manifest.py'), '--check'],
                       capture_output=True, text=True)
assert check.returncode == 0, check.stdout + check.stderr

manifest = read('site/dist/hub-manifest.json')
activities = read('site/dist/data/activities.json')
achievements = read('site/dist/data/achievements.json')
code_by_id = {item['id']: item['code'] for item in achievements}
valid_codes = set(code_by_id.values())

assert manifest['schema'] == 'hub-manifest/v1'
assert manifest['project'] == 'lab_dashboard'
assert manifest['base_url'].startswith('https://') and manifest['base_url'].endswith('/')
items = manifest['items']
assert manifest['item_count'] == len(items) == len(activities) == 1276
assert [item['id'] for item in items] == [activity['id'] for activity in activities]
assert len({item['id'] for item in items}) == len(items)

null_standards = 0
for item, activity in zip(items, activities):
    assert item['title'] == activity['title']
    assert item['publisher'] == activity['publisher_raw']
    assert item['grade_key'] == activity['grade_key']
    # 미확인(null)과 빈 목록([])을 바꾸지 않는다.
    assert item['equipment'] == activity['equipment']
    assert item['supplies'] == activity['supplies']
    assert item['path'] == '#activity=' + activity['id']
    if item['standards'] is None:
        assert not activity.get('achievement_ids')
        null_standards += 1
    else:
        assert item['standards'] == [code_by_id[i] for i in activity['achievement_ids']]
        assert all(code in valid_codes and not code.startswith('[') for code in item['standards'])

middle = [item for item in items if item['school_level'] == '중학교']
report = {
    'status': 'passed',
    'items': len(items),
    'middle_school_items': len(middle),
    'items_with_standards': len(items) - null_standards,
    'items_with_unconfirmed_standards': null_standards,
}
print(json.dumps(report, ensure_ascii=False, indent=2))
