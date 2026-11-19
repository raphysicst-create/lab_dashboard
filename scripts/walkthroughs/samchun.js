// 삼전순약공업 교사 순서: 첫 화면(국문) → "MSDS 검색" → 검색 조건 "제품명(한글)"·"포함" → 물질명 입력 → 검색 → 줄의 "국문" PDF
const dialogsS = [];
await visit('http://www.samchun.com/kr/index.asp');
page.on('dialog', async d => { dialogsS.push(d.message()); await d.dismiss(); });
await rec('1 삼전순약 첫 화면');
await act('click "MSDS 검색"', async () => { await page.locator('a[href="/kr/sub/product/msds.asp"]').first().click(); await page.waitForLoadState('domcontentloaded'); });
await rec('2 MSDS 검색 화면(안내·이용 제한 문구)');
await act('조건 "제품명(한글)"·"포함", 검색어 "염화나트륨" → Enter', async () => {
  const sel = page.locator('select').filter({ hasText: '제품명(한글)' }).first();
  await sel.selectOption('KorName');
  const box = page.locator('input[type=text]').filter({ visible: true }).last();
  await box.fill('염화나트륨'); await box.press('Enter'); await page.waitForLoadState('domcontentloaded'); await sleep(1000); });
await rec('3 검색 결과');
const treeS = (await snapshot(page, { interactive: true })).tree;
__out.steps.push({kind: 'screen', label: '3b 검색 결과 링크(접근성 트리)', url: page.url(), title: await page.title(), at: new Date().toISOString(), text: treeS});
const linksS = await page.locator('a[href*="/upload/"]').evaluateAll(els => els.slice(0, 12).map(e => (e.innerText || e.querySelector('img')?.alt || '').trim() + ' -> ' + e.getAttribute('href')));
note('PDF 링크(처음 12개): ' + linksS.join(' | '));
note('알림창: ' + (dialogsS.length ? dialogsS.join(' | ') : '없음'));
