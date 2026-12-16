const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');
const output = process.env.LAB_DASHBOARD_TEST_OUTPUT || path.resolve(__dirname, '../output/validation');
const base = process.env.LAB_DASHBOARD_TEST_BASE_URL || 'http://127.0.0.1:4173/';
const key = 'science-classroom-prep.preferences.v1';

(async () => {
  await fs.mkdir(output,{recursive:true});
  const browser = await chromium.launch({headless:true, ...(process.env.LAB_DASHBOARD_BROWSER_CHANNEL ? {channel:process.env.LAB_DASHBOARD_BROWSER_CHANNEL} : {})});
  const errors=[];
  const context=await browser.newContext({viewport:{width:1440,height:1000}});
  let page=await context.newPage();
  page.on('pageerror',e=>errors.push(String(e)));
  await page.goto(base);
  await page.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 1,276건');
  assert.equal(await page.locator('.activity-card').count(),30);
  assert.equal(await page.locator('#sort-order').inputValue(),'achievement');
  assert.equal(await page.locator('#sort-order option[value="source"]').count(),0);
  const activities = await (await page.request.get(new URL('data/activities.json',base).href)).json();
  const achievements = await (await page.request.get(new URL('data/achievements.json',base).href)).json();
  assert.equal(activities.length,1276);
  const middleActivities = activities.filter(activity => activity.school_level === '중학교');
  const highActivities = activities.filter(activity => activity.grade_key === 'high-1');
  assert.equal(middleActivities.length,862);
  assert.equal(highActivities.length,414);
  assert.equal(activities.some(activity => activity.id === 'donga_IS2_045'),false);
  assert.equal(activities.some(activity => activity.unit.includes('부록')),false);
  const publishers = [...new Set(activities.map(activity => activity.publisher_raw))];
  const expectedPublishers = ['동아출판','미래엔','비상교육','천재(임성숙)','천재(정대홍)','천재교과서','지학사','YBM'];
  assert.deepEqual([...publishers].sort(),[...expectedPublishers].sort());
  assert.deepEqual((await page.locator('input[data-publisher]').evaluateAll(inputs => inputs.map(input => input.dataset.publisher))).sort(), [...publishers].sort());
  const linkedIds = items => [...new Set(items.flatMap(activity => activity.achievement_ids))].sort();
  const checkPublisherCounts = async items => {
    for (const publisher of publishers) {
      assert.equal(await page.locator(`input[data-publisher="${publisher}"]`).locator('..').locator('small').innerText(),
        String(items.filter(activity => activity.publisher_raw === publisher).length), publisher);
    }
  };
  await checkPublisherCounts(activities);
  for (const grade of ['1', '2', '3', 'high-1']) {
    await page.locator('#reset-filters').click();
    await page.locator('#grade-filter').selectOption(grade);
    const gradeItems = activities.filter(activity => activity.grade_key === grade);
    await checkPublisherCounts(gradeItems);
    await page.locator('#unit-filter').selectOption(gradeItems[0].unit);
    const unitItems = gradeItems.filter(activity => activity.unit === gradeItems[0].unit);
    await checkPublisherCounts(unitItems);
    const standard = unitItems.flatMap(activity => activity.achievement_ids)[0];
    await page.locator('#achievement-filter').selectOption(standard);
    const standardItems = unitItems.filter(activity => activity.achievement_ids.includes(standard));
    await checkPublisherCounts(standardItems);
    for (const publisher of publishers) await page.locator(`input[data-publisher="${publisher}"]`).uncheck();
    await checkPublisherCounts(standardItems);
    assert.equal(await page.locator('#result-count').innerText(), '탐구활동 0건');
  }
  await page.locator('#reset-filters').click();
  await page.locator('#search').fill('염산');
  await checkPublisherCounts(activities.filter(activity =>
    [activity.title, activity.materials_raw, activity.achievement_raw, activity.unit, activity.publisher_raw]
      .some(value => String(value ?? '').includes('염산'))));
  await page.locator('#search').fill('일치하는활동이없는검색어12345');
  await checkPublisherCounts([]);
  await page.locator('#reset-filters').click();
  await checkPublisherCounts(activities);
  const optionIds = async () => (await page.locator('#achievement-filter option').evaluateAll(options => options.slice(1).map(option => option.value))).sort();
  const standardById = new Map(achievements.map(standard => [standard.id,standard]));
  const standardRank = standard => standard?.sort_order ?? standard?.unit_number ?? 999;
  const expectedOrder = [...activities].sort((a,b) => standardRank(standardById.get(a.achievement_id))-standardRank(standardById.get(b.achievement_id))
    || (standardById.get(a.achievement_id)?.sequence ?? 999)-(standardById.get(b.achievement_id)?.sequence ?? 999)
    || a.publisher_raw.localeCompare(b.publisher_raw,'ko') || a.source_row-b.source_row);
  while (await page.locator('#load-more').isVisible()) await page.locator('#load-more').click();
  assert.deepEqual(await page.locator('.activity-card').evaluateAll(cards=>cards.map(card=>card.dataset.activityId)),expectedOrder.map(activity=>activity.id));
  assert.deepEqual([...new Set(await page.locator('.publisher-tag').allTextContents())].sort(),[...expectedPublishers].sort());
  await page.locator('#sort-order').selectOption('title');
  await page.locator('#reset-filters').click();
  assert.equal(await page.locator('#sort-order').inputValue(),'achievement');
  assert.deepEqual(await page.locator('.activity-card').evaluateAll(cards=>cards.map(card=>card.dataset.activityId)),expectedOrder.slice(0,30).map(activity=>activity.id));
  await page.evaluate(key => localStorage.setItem(key, JSON.stringify({publishers:['동아','미래앤','비상','천재(임성숙)','천재(정대홍)'],classes:3,students:10,groupSize:4})), key);
  await page.reload();
  await page.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 1,276건');
  assert.equal(await page.locator('#materials-tab, #materials-view, #select-results, [data-select-activity]').count(),0);
  assert.ok(!await page.locator('body').innerText().then(text=>text.includes('교과서 대조 미확인')));
  await page.evaluate(key => localStorage.setItem(key, JSON.stringify({publishers:['비상'],publisherCatalog:['동아','미래앤','비상','천재(임성숙)','천재(정대홍)','지학사','YBM','동아출판','미래엔','비상교육','천재교과서']})),key);
  await page.reload();
  await page.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 209건');
  for(const publisher of publishers.filter(publisher => publisher !== '비상교육')) await page.locator(`input[data-publisher="${publisher}"]`).uncheck();
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 209건');
  assert.deepEqual(await page.locator('.activity-card').evaluateAll(cards=>cards.map(card=>card.dataset.activityId)),expectedOrder.filter(activity=>activity.publisher_raw==='비상교육').slice(0,30).map(activity=>activity.id));
  assert.equal(await page.locator('#settings-toggle, #settings-panel, #class-count, #students-per-class, #students-per-group').count(),0);
  const stored=await page.evaluate(key=>JSON.parse(localStorage.getItem(key)),key);
  assert.deepEqual(stored.publishers,['비상교육']);
  assert.deepEqual(Object.keys(stored),['publishers','publisherCatalog']);
  assert.equal(Object.hasOwn(stored,'selected'),false);
  await page.reload();
  await page.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 209건');
  assert.equal(await page.locator('input[data-publisher="비상교육"]').isChecked(),true);
  await page.close();
  page=await context.newPage();
  page.on('pageerror',e=>errors.push(String(e)));
  await page.goto(base);
  await page.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 209건');
  await page.locator('#reset-filters').click();
  // Canonical labels reach details as well as cards; all three 천재 labels stay distinct.
  for (const publisher of expectedPublishers.filter(name => name !== '지학사' && name !== 'YBM')) {
    const sample = activities.find(activity => activity.publisher_raw === publisher);
    assert.ok(sample);
    await page.locator('#search').fill(sample.title);
    const card = page.locator(`[data-activity-id="${sample.id}"]`);
    assert.equal(await card.locator('.publisher-tag').innerText(),publisher);
    await card.locator('.card-actions button').click();
    assert.equal(await page.locator('#dialog-content dt').filter({hasText:/^출판사·저자$/}).locator('xpath=following-sibling::dd[1]').innerText(),publisher);
    await page.locator('#close-dialog').click();
  }
  await page.locator('#reset-filters').click();
  const unitNumbers = async () => (await page.locator('#unit-filter option').allTextContents()).slice(1).filter(text => /^\d+/.test(text)).map(text => Number(text.match(/^\d+/)[0]));
  const achievementNumbers = async () => (await page.locator('#achievement-filter option').allTextContents()).slice(1).map(text => text.match(/^\d+-\d+/)?.[0]).filter(Boolean);
  const groupNumbers = async () => (await page.locator('#achievement-filter optgroup').evaluateAll(groups => groups.map(group => group.label))).filter(text => /^\d+\./.test(text)).map(text => Number(text.match(/^\d+/)[0]));
  const unitValue = async number => page.locator('#unit-filter option').evaluateAll((options, number) => options.find(option => Number(option.textContent.match(/^\d+/)?.[0]) === number).value, number);
  const checkUnitOptions = async (items,expectedCount) => {
    const options = await page.locator('#unit-filter option').evaluateAll(options => options.slice(1).map(option => ({value:option.value,label:option.textContent})));
    assert.equal(options.length,expectedCount);
    assert.equal(new Set(options.map(option => option.value)).size,expectedCount);
    assert.equal(new Set(options.map(option => option.label)).size,expectedCount);
    assert.deepEqual(options.map(option => option.value).sort(),[...new Set(items.map(activity => activity.unit))].sort());
  };
  const checkVisibleUnitActivities = async (grade,unit) => {
    const expected = expectedOrder.filter(activity => activity.grade_key === grade && activity.unit === unit);
    assert.equal(await page.locator('#result-count').innerText(),`탐구활동 ${expected.length.toLocaleString('ko-KR')}건`);
    while (await page.locator('#load-more').isVisible()) await page.locator('#load-more').click();
    assert.deepEqual(await page.locator('.activity-card').evaluateAll(cards => cards.map(card => card.dataset.activityId)),expected.map(activity => activity.id));
    assert.deepEqual([...new Set(await page.locator('.publisher-tag').allTextContents())].sort(),[...new Set(expected.map(activity => activity.publisher_raw))].sort());
  };
  assert.deepEqual(await page.locator('#grade-filter option').evaluateAll(options => options.map(option => option.value)), ['all','1','2','3','high-1']);
  assert.deepEqual((await page.locator('#grade-filter option').allTextContents()).slice(1), ['중1','중2','중3','고1']);
  assert.deepEqual(await unitNumbers(), Array.from({length:23}, (_, i) => i + 1));
  await checkUnitOptions(activities,29);
  assert.equal((await page.locator('#unit-filter').innerText()).includes('부록'),false);
  await page.locator('#search').fill('직업 탐구 활동');
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 0건');
  await page.locator('#search').fill('');
  assert.deepEqual(await groupNumbers(), Array.from({length:23}, (_, i) => i + 1));
  const achievementGroups = await page.locator('#achievement-filter optgroup').evaluateAll(groups => groups.map(group => group.label));
  assert.equal(new Set(achievementGroups).size,achievementGroups.length);
  assert.deepEqual(await optionIds(), linkedIds(activities));
  assert.equal(achievements.length, 118);
  const allStandards = await page.locator('#achievement-filter option').evaluateAll(options => options.slice(1).map(option => option.value));
  const linked = new Set(linkedIds(activities));
  assert.deepEqual(allStandards, [...achievements].filter(standard => linked.has(standard.id))
    .sort((a,b) => standardRank(a)-standardRank(b) || a.sequence-b.sequence).map(standard => standard.id));
  assert.ok(!(await page.locator('#achievement-filter').innerText()).includes('9과'));
  await page.locator('#grade-filter').selectOption('1');
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 328건');
  assert.deepEqual(await unitNumbers(), [1,2,3,4,5,6,7,8]);
  await checkUnitOptions(activities.filter(activity => activity.grade_key === '1'),8);
  assert.deepEqual(await groupNumbers(), [1,2,3,4,5,6,7,8]);
  assert.deepEqual(await optionIds(), linkedIds(activities.filter(activity => activity.grade_key === '1')));
  const firstUnit = await unitValue(1);
  await page.locator('#unit-filter').selectOption(firstUnit);
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 23건');
  await checkVisibleUnitActivities('1',firstUnit);
  assert.ok((await page.locator('.publisher-tag').allTextContents()).includes('지학사'));
  assert.ok((await page.locator('.publisher-tag').allTextContents()).includes('YBM'));
  assert.deepEqual(await achievementNumbers(), ['1-1','1-2','1-3']);
  await page.locator('#achievement-filter').selectOption({index:1});
  const firstAchievement = await page.locator('#achievement-filter').inputValue();
  await page.locator('#grade-filter').selectOption('all');
  assert.equal(await page.locator('#unit-filter').inputValue(),firstUnit);
  assert.equal(await page.locator('#achievement-filter').inputValue(),firstAchievement);
  await page.locator('#grade-filter').selectOption('2');
  assert.equal(await page.locator('#unit-filter').inputValue(),'all');
  assert.equal(await page.locator('#achievement-filter').inputValue(),'all');
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 446건');
  assert.deepEqual(await unitNumbers(), [8,9,10,11,12,13,14,15]);
  await checkUnitOptions(activities.filter(activity => activity.grade_key === '2'),8);
  assert.deepEqual(await groupNumbers(), [8,9,10,11,12,13,14,15]);
  assert.deepEqual(await optionIds(), linkedIds(activities.filter(activity => activity.grade_key === '2')));
  const ninthUnit = await unitValue(9);
  await page.locator('#unit-filter').selectOption(ninthUnit);
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 67건');
  await checkVisibleUnitActivities('2',ninthUnit);
  assert.ok((await page.locator('.publisher-tag').allTextContents()).includes('지학사'));
  assert.ok((await page.locator('.publisher-tag').allTextContents()).includes('YBM'));
  assert.deepEqual(await achievementNumbers(), ['9-1','9-2','9-3','9-4','9-5']);
  await page.locator('#achievement-filter').selectOption({index:1});
  await page.locator('#grade-filter').selectOption('1');
  assert.equal(await page.locator('#unit-filter').inputValue(),'all');
  assert.equal(await page.locator('#achievement-filter').inputValue(),'all');
  await page.locator('#unit-filter').selectOption(await unitValue(8));
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 45건');
  const sharedId = linkedIds(middleActivities.filter(activity => activity.grade === 1))
    .find(id => middleActivities.some(activity => activity.grade === 2 && activity.achievement_ids.includes(id)));
  assert.ok(sharedId);
  const sharedGradeTwoUnit = activities.find(activity => activity.grade === 2 && activity.achievement_id === sharedId).unit;
  await page.locator('#grade-filter').selectOption('2');
  await page.locator('#unit-filter').selectOption(sharedGradeTwoUnit);
  assert.ok((await optionIds()).includes(sharedId));
  await page.locator('#achievement-filter').selectOption(sharedId);
  assert.equal(await page.locator('#result-count').innerText(),
    `탐구활동 ${activities.filter(activity => activity.grade === 2 && activity.unit === sharedGradeTwoUnit && activity.achievement_id === sharedId).length}건`);
  await page.locator('#reset-filters').click();
  await page.locator('#search').fill('염산');
  assert.ok(await page.locator('.activity-card').count()>0);
  for(const text of await page.locator('.activity-card').allTextContents()) assert.ok(text.includes('염산'));
  await page.locator('#search').fill('아무결과없는검색어000');
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 0건');
  await page.locator('#reset-filters').click();
  await page.locator('#achievement-filter').selectOption({index:1});
  const compareCount=await page.locator('.activity-card').count();
  assert.ok(compareCount>0);
  assert.equal(await page.locator('#active-achievement').isVisible(),true);
  await page.screenshot({path:path.join(output,'achievement-comparison.png')});
  const detailId = await page.locator('.activity-card').first().getAttribute('data-activity-id');
  const detailActivity = activities.find(a => a.id === detailId);
  const displayItems = items => items == null ? '미확인' : items.length ? items.join(', ') : '해당 항목 없음';
  await page.locator('.card-actions button').first().click();
  assert.equal(await page.locator('#activity-dialog').isVisible(),true);
  assert.equal(await page.locator('#dialog-select').count(),0);
  assert.equal(await page.locator('#activity-dialog').getByRole('button',{name:'닫기',exact:true}).count(),1);
  await page.screenshot({path:path.join(output,'activity-detail.png')});
  assert.doesNotMatch(await page.locator('#dialog-content').innerText(), /준비 수량|교과서 수량|설정에 따른 수량/);
  assert.deepEqual(await page.locator('#dialog-content .dialog-section h3').allTextContents(), ['실험 기자재', '실험 준비물', '탐구 과정', '약품 관리']);
  assert.equal(await page.locator('#dialog-content .dialog-section').nth(0).locator('p').innerText(), displayItems(detailActivity.equipment));
  assert.equal(await page.locator('#dialog-content .dialog-section').nth(1).locator('p').innerText(), displayItems(detailActivity.supplies));
  assert.ok(!(await page.locator('#dialog-content').innerText()).includes('교과서 대조'));
  await page.keyboard.press('Escape');
  await page.locator('#reset-filters').click();
  await page.locator('#grade-filter').selectOption('3');
  assert.equal(await page.locator('#result-count').innerText(), '탐구활동 88건');
  assert.deepEqual(await unitNumbers(), [16,17,18,19,20,21,22,23]);
  await checkUnitOptions(activities.filter(activity => activity.grade_key === '3'),8);
  assert.deepEqual(await groupNumbers(), [16,17,18,19,20,21,22,23]);
  assert.deepEqual(await optionIds(), linkedIds(activities.filter(activity => activity.grade === 3)));
  assert.ok((await page.locator('.publisher-tag').allTextContents()).every(text => text === 'YBM'));
  await page.locator('#reset-filters').click();
  // Check actual category values for added books, missing lists, and empty categories.
  const examples = [middleActivities.find(a => a.id.startsWith('jihaksa_') && a.equipment?.length && a.supplies?.length),
    middleActivities.find(a => a.grade === 3 && a.supplies?.length),
    middleActivities.find(a => a.materials_raw == null), middleActivities.find(a => a.supplies?.length === 0)];
  for (const activity of examples) {
    assert.ok(activity);
    await page.locator('#search').fill(activity.title);
    await page.locator(`[data-activity-id="${activity.id}"] .card-actions button`).click();
    assert.deepEqual(await page.locator('#dialog-content .raw-materials').allTextContents(),
      [displayItems(activity.equipment), displayItems(activity.supplies)]);
    await page.locator('#close-dialog').click();
  }
  for (const activity of [
    middleActivities.find(a => a.id.startsWith('jihaksa_') && a.achievement_id),
    middleActivities.find(a => a.id.startsWith('jihaksa_') && a.achievement_id == null),
  ]) {
    assert.ok(activity);
    await page.locator('#search').fill(activity.title);
    await page.locator(`[data-activity-id="${activity.id}"] .card-actions button`).click();
    assert.equal(await page.locator('#dialog-content dt').filter({hasText:/^성취기준$/}).locator('xpath=following-sibling::dd[1]').innerText(), activity.achievement_raw ?? '미확인');
    assert.doesNotMatch(await page.locator('#dialog-content').innerText(), /9과\d{2}-\d{2}|scope_based|candidate|교과서 대조/);
    await page.locator('#close-dialog').click();
  }
  // High-school scope, volume-aware units, secondary standards, and classified lists.
  await page.locator('#reset-filters').click();
  await page.locator('#grade-filter').selectOption('high-1');
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 414건');
  await checkUnitOptions(highActivities,6);
  assert.deepEqual(await optionIds(), linkedIds(highActivities));
  assert.deepEqual((await page.locator('#unit-filter option').evaluateAll(options => options.slice(1).map(option => option.value))).sort(),
    [...new Set(highActivities.map(activity => activity.unit))].sort());
  const highUnit = highActivities.find(activity => activity.volume === 2 && activity.achievement_ids.length > 0).unit;
  await page.locator('#unit-filter').selectOption(highUnit);
  const unitActivities = highActivities.filter(activity => activity.unit === highUnit);
  assert.equal(await page.locator('#result-count').innerText(),`탐구활동 ${unitActivities.length}건`);
  assert.deepEqual(await optionIds(),linkedIds(unitActivities));
  await checkVisibleUnitActivities('high-1',highUnit);
  assert.equal(new Set(unitActivities.map(activity => activity.publisher_raw)).size,5);
  const highMultiple = highActivities.find(activity => activity.achievement_ids.length > 1 && activity.materials_raw);
  assert.ok(highMultiple);
  await page.locator('#unit-filter').selectOption('all');
  const secondaryId = highMultiple.achievement_ids[1];
  await page.locator('#achievement-filter').selectOption(secondaryId);
  const secondaryMatches = expectedOrder.filter(activity => activity.grade_key === 'high-1' && activity.achievement_ids.includes(secondaryId));
  assert.equal(await page.locator('#result-count').innerText(),`탐구활동 ${secondaryMatches.length}건`);
  while (await page.locator('#load-more').isVisible()) await page.locator('#load-more').click();
  assert.deepEqual(await page.locator('.activity-card').evaluateAll(cards => cards.map(card => card.dataset.activityId)),secondaryMatches.map(activity => activity.id));
  assert.equal(await page.locator(`[data-activity-id="${highMultiple.id}"]`).count(),1);
  const normalizeText = value => value.replace(/\s+/g,' ').trim();
  async function checkHighDetail(activity) {
    await page.locator('#reset-filters').click();
    await page.locator('#grade-filter').selectOption('high-1');
    await page.locator('#search').fill(activity.title);
    const card = page.locator(`[data-activity-id="${activity.id}"]`);
    assert.ok((await card.innerText()).includes('고1'));
    assert.equal(activity.material_classification_pending,false);
    const expectedMaterials = [displayItems(activity.equipment),displayItems(activity.supplies)];
    assert.deepEqual(await card.locator('.material-label').allTextContents(),['실험 기자재','실험 준비물']);
    assert.deepEqual(await card.locator('.raw-materials').allTextContents(),expectedMaterials);
    assert.ok(!(await card.innerText()).includes('실험 준비물 원문'));
    await card.locator('.card-actions button').click();
    const dialog = page.locator('#dialog-content');
    assert.deepEqual(await dialog.locator('.dialog-section h3').allTextContents(),['실험 기자재','실험 준비물','탐구 과정','약품 관리']);
    assert.deepEqual(await dialog.locator('.raw-materials').allTextContents(),expectedMaterials);
    const standardText = await dialog.locator('dt').filter({hasText:/^성취기준$/}).locator('xpath=following-sibling::dd[1]').innerText();
    assert.equal(normalizeText(standardText),normalizeText(activity.achievement_raw ?? '미확인'));
    for (const id of activity.achievement_ids) assert.ok(normalizeText(standardText).includes(normalizeText(standardById.get(id).raw_text)));
    assert.doesNotMatch(await dialog.innerText(),/material_classification_pending|content_alignment|준비 수량|교과서 대조/);
  }
  await checkHighDetail(highMultiple);
  await page.screenshot({path:path.join(output,'high-school-detail.png')});
  await page.locator('#close-dialog').click();
  const missingHighMaterials = highActivities.find(activity => activity.materials_raw == null);
  assert.ok(missingHighMaterials);
  assert.equal(missingHighMaterials.equipment,null);
  assert.equal(missingHighMaterials.supplies,null);
  await checkHighDetail(missingHighMaterials);
  assert.deepEqual(await page.locator('#dialog-content .raw-materials').allTextContents(),['미확인','미확인']);
  await page.keyboard.press('Escape');
  const highCategoryExamples = [
    highActivities.find(activity => activity.equipment?.length && activity.supplies?.length),
    highActivities.find(activity => activity.materials_raw != null && activity.supplies?.length === 0),
  ];
  for (const activity of highCategoryExamples) {
    assert.ok(activity);
    await checkHighDetail(activity);
    await page.locator('#close-dialog').click();
  }
  await page.locator('#reset-filters').click();
  for(const publisher of [...new Set(activities.map(a=>a.publisher_raw))]) await page.locator(`input[data-publisher="${publisher}"]`).uncheck();
  assert.equal(await page.locator('#result-count').innerText(),'탐구활동 0건');
  await page.reload();
  await page.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 0건');
  await page.locator('#reset-filters').click();
  await page.screenshot({path:path.join(output,'desktop.png')});
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.screenshot({path:path.join(output,'mobile.png')});
  await page.locator('#toggle-filters').click();
  await checkHighDetail(highMultiple);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.equal(await page.locator('#activity-dialog').evaluate(dialog=>dialog.scrollWidth<=dialog.clientWidth),true);
  await page.screenshot({path:path.join(output,'high-school-mobile.png')});
  await page.keyboard.press('Escape');
  // 활동 주소(#activity=<ID>): 실험 허브가 특정 활동 상세로 바로 연결할 때 쓴다.
  const linkTarget = middleActivities.find(activity => activity.equipment?.length);
  assert.ok(linkTarget);
  const linkContext=await browser.newContext({viewport:{width:1440,height:1000}});
  const linkPage=await linkContext.newPage();
  linkPage.on('pageerror',e=>errors.push(String(e)));
  const dialogTitle = () => linkPage.locator('#dialog-title').evaluate(node => node.textContent);
  const currentHash = () => linkPage.evaluate(() => decodeURIComponent(location.hash));
  // dialog의 close 이벤트는 다음 작업에서 발생하므로 주소가 지워질 때까지 기다린다.
  const hashCleared = target => target.waitForFunction(() => location.hash === '');
  await linkPage.goto(new URL(`#activity=${encodeURIComponent(linkTarget.id)}`, base).href);
  await linkPage.locator('#activity-dialog[open]').waitFor();
  assert.equal(await dialogTitle(), linkTarget.title);
  assert.equal(await linkPage.locator('#result-count').innerText(),'탐구활동 1,276건');
  await linkPage.locator('#close-dialog').click();
  await hashCleared(linkPage);
  const linkCard = linkPage.locator('.activity-card').first();
  const linkCardId = await linkCard.getAttribute('data-activity-id');
  await linkCard.getByRole('button',{name:'상세 보기'}).click();
  assert.equal(await currentHash(), `#activity=${linkCardId}`);
  await linkPage.keyboard.press('Escape');
  assert.equal(await linkPage.locator('#activity-dialog[open]').count(), 0);
  await hashCleared(linkPage);
  await linkPage.evaluate(id => { location.hash = `activity=${encodeURIComponent(id)}`; }, linkTarget.id);
  await linkPage.locator('#activity-dialog[open]').waitFor();
  assert.equal(await dialogTitle(), linkTarget.title);
  await linkPage.keyboard.press('Escape');
  const missingLinkPage=await linkContext.newPage();
  missingLinkPage.on('pageerror',e=>errors.push(String(e)));
  await missingLinkPage.goto(new URL('#activity=no_such_activity', base).href);
  await missingLinkPage.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 1,276건');
  assert.equal(await missingLinkPage.locator('#activity-dialog[open]').count(), 0);
  assert.equal(await missingLinkPage.evaluate(() => location.hash), '');
  await linkContext.close();
  const blocked=await browser.newContext();
  await blocked.addInitScript(()=>{Object.defineProperty(Storage.prototype,'setItem',{value(){throw new DOMException('Blocked','SecurityError')}})});
  const blockedPage=await blocked.newPage();
  await blockedPage.goto(base);
  await blockedPage.waitForFunction(()=>document.getElementById('result-count').textContent==='탐구활동 1,276건');
  await blockedPage.locator('input[data-publisher="비상교육"]').uncheck();
  assert.equal(await blockedPage.locator('#storage-warning').isVisible(),true);
  assert.equal(await blockedPage.locator('#result-count').innerText(),'탐구활동 1,067건');
  const failed=await browser.newContext();
  await failed.route('**/data/activities.json*',route=>route.fulfill({status:500,body:'unavailable'}));
  const failedPage=await failed.newPage();
  await failedPage.goto(base);
  await failedPage.getByRole('button',{name:'다시 불러오기'}).waitFor();
  assert.equal(errors.length,0,errors.join('\n'));
  await browser.close();
  const report={status:'passed',activityRows:activities.length,highRows:highActivities.length,standards:achievements.length,checked:['removed appendix activity and unit absent','source data load','canonical publisher filter, cards and details','legacy publisher preference migration and three separate 천재 labels','classroom controls and quantity displays removed','localStorage reload and new tab','preparation list controls removed','grade mapping and unit boundary','linked grade, unit and achievement filters','numeric unit and achievement ordering','incompatible filter reset and compatible selection retention','material and chemical query','no results','achievement comparison','linked and unconfirmed detail text','detail modal and Escape','high-school grade isolation and volume-aware units','secondary achievement matching','high-school equipment and supplies in cards and details','high-school null lists and empty category displays','high-school multiple standards detail','empty publisher selection persistence','desktop and mobile layout including high-school dialog','activity deep link open, card update, close clear, hashchange and unknown id','storage denied graceful failure','data-load error'],pageErrors:errors};
  await fs.writeFile(path.join(output,'browser-report.json'),JSON.stringify(report,null,2));
  console.log(JSON.stringify(report,null,2));
})().catch(e=>{console.error(e);process.exit(1)});
