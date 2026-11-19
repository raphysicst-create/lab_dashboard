// 덕산약품공업 교사 순서: 첫 화면 → "(M)SDS" → 검색 칸에 물질명 → "SEARCH" → 제품 줄의 "인쇄" 그림 → 국문 MSDS 팝업(브라우저 인쇄로 PDF 저장)
const dialogsK = [];
await visit('https://duksan.kr/');
page.on('dialog', async d => { dialogsK.push(d.message()); await d.dismiss(); });
await rec('1 덕산약품 첫 화면');
await act('click "(M)SDS 검색"', async () => { await page.locator('a[href="/page/03/msds.php"]').first().click(); await page.waitForLoadState('domcontentloaded'); });
await rec('2 (M)SDS 검색 화면');
await act('검색 칸에 "염화나트륨" 입력 → "SEARCH"', async () => {
  await page.getByPlaceholder('MSDS물질명, 상품명, CASno 로 검색').fill('염화나트륨');
  await page.getByRole('button', { name: 'SEARCH' }).click(); await page.waitForLoadState('domcontentloaded'); });
await rec('3 검색 결과');
const rowK = page.locator('tr').filter({ hasText: 'Sodium Chloride' }).filter({ hasNotText: 'N/1' }).filter({ hasNotText: '_KP' }).filter({ hasNotText: '1N-' }).first();
note('고른 줄: ' + (await rowK.innerText()).replace(/\s+/g, ' '));
note('영문 PDF 링크: ' + await rowK.locator('a').first().getAttribute('href'));
const treeK = (await snapshot(page, { interactive: true })).tree;
__out.steps.push({kind: 'screen', label: '3b 검색 결과 버튼(접근성 트리: "인쇄" 그림 = 국문, "MSDS English PDF" = 영문)', url: page.url(), title: await page.title(), at: new Date().toISOString(), text: treeK});
const mainK = page;
await act('그 줄의 "인쇄" 그림 클릭 → 새 창(팝업)', async () => {
  await rowK.locator('img[alt="인쇄"]').click().catch(e => note('클릭 실패: ' + e.message));
  await sleep(6000); });
let found = [];
for (let i = 0; i < 10; i++) {
  const all = await listBrowserTabs();
  found = all.filter(t => /msds_erp/.test(t.url || ''));
  if (found.length) break;
  await sleep(1500);
}
note('브라우저 탭 중 msds_erp: ' + found.map(t => t.url + ' / ' + t.title).join(' | '));
if (found.length) {
  const popK = await attachBrowserTab(found[found.length - 1].targetId);
  let txt = '';
  try { txt = (await snapshot(popK)).tree; } catch (e) { txt = 'snapshot 실패: ' + e.message; }
  __out.steps.push({kind: 'screen', label: '4 국문 MSDS 팝업(접근성 트리)', url: found[found.length - 1].url, title: found[found.length - 1].title || '', at: new Date().toISOString(), text: txt});
  try { await closeTab(popK); } catch (e) { note('팝업 닫기 실패 ' + e.message); }
}
note('알림창: ' + (dialogsK.length ? dialogsK.join(' | ') : '없음'));
