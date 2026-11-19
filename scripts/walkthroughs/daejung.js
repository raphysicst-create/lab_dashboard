// 대정화금 교사 순서: 첫 화면 → "MSDS" 탭 → 품명·CAS 입력 → Search → 결과 목록 "DAEJUNG" → 제품 줄의 "SDS" → 팝업(국문 PDF·저장하기)
const dialogsD = [];
await visit('https://www.daejungchem.co.kr/');
page.on('dialog', async d => { dialogsD.push(d.message()); await d.dismiss(); });
await rec('1 대정화금 첫 화면');
await page.getByRole('link', { name: 'MSDS', exact: true }).first().click();
await act('"MSDS" 탭 칸에 CAS "7647-14-5"(염화 나트륨) 입력 → "Search" 클릭', async () => {
  await page.locator('form[name=confirm02] input[name=S_STR1]').fill('7647-14-5');
  await page.locator('form[name=confirm02] input[type=button], form[name=confirm02] a.search, form[name=confirm02] button').first().click();
  await page.waitForLoadState('domcontentloaded'); await sleep(1500); });
await rec('2 (M)SDS 검색 결과');
await act('결과 위 "DAEJUNG" 클릭(대정 제조 제품만)', async () => { await page.getByRole('link', { name: 'DAEJUNG', exact: true }).click(); await sleep(2000); });
await rec('3 DAEJUNG 제품만');
const rowD = page.getByRole('link', { name: 'Sodium chloride', exact: true }).first();
note('고른 제품: ' + await rowD.innerText());
let popD = null;
await act('"Sodium chloride" 줄의 "SDS" 클릭 → 팝업', async () => {
  const pp = page.waitForEvent('popup', { timeout: 10000 }).catch(() => null);
  const tr = page.locator('tr, li, div.list_row').filter({ has: rowD }).last();
  await tr.getByRole('link', { name: 'SDS', exact: true }).first().click();
  popD = await pp; await sleep(2500); });
if (popD) { note('팝업 URL: ' + popD.url()); const t = await popD.evaluate(() => document.body.innerText).catch(e => 'innerText 실패 ' + e);
  __out.steps.push({kind: 'screen', label: '4 SDS 팝업', url: popD.url(), title: await popD.title(), at: new Date().toISOString(), text: t});
  const btns = await popD.locator('a, button, input[type=button]').evaluateAll(els => els.map(e => (e.innerText || e.value || '').trim() + ' -> ' + (e.getAttribute('href') || e.getAttribute('onclick') || '')).filter(s => s.length > 4).slice(0, 30));
  note('팝업 버튼: ' + btns.join(' | '));
} else { note('팝업 없음, 같은 창'); await rec('4 SDS 누른 뒤 화면'); }
note('알림창: ' + (dialogsD.length ? dialogsD.join(' | ') : '없음'));
