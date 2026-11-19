// 삼현제약 교사 순서: 첫 화면 → 메뉴 "자료실(MSDS)" → 목록에서 약품 글(예: 붕산) → 첨부 파일 이름
const dialogsH = [];
await visit('https://www.samhyunpharm.co.kr/');
page.on('dialog', async d => { dialogsH.push(d.message()); await d.dismiss(); });
await rec('1 삼현제약 첫 화면');
const menuH = await page.locator('a').evaluateAll(els => els.filter(e => /msds|자료실/i.test(e.innerText + ' ' + e.getAttribute('href'))).map(e => e.innerText.trim() + ' -> ' + e.getAttribute('href')));
note('MSDS·자료실 메뉴 링크: ' + menuH.join(' | '));
await act('click 메뉴 "자료실(MSDS)"', async () => { await page.locator('a[href*="bo_table=msds"]').first().click({ force: true }); await page.waitForLoadState('domcontentloaded'); });
await rec('2 자료실(MSDS) 목록');
const postH = page.locator('a[href*="bo_table=msds"][href*="wr_id"], a[href*="bo_table=msds"][href*="idx"]').filter({ hasText: '붕산' }).first();
note('고른 글: ' + await postH.innerText().catch(e => '없음 ' + e.message));
await act('click 목록의 "붕산" 글', async () => { await postH.click(); await page.waitForLoadState('domcontentloaded'); });
await rec('3 붕산 글(첨부 파일 이름)');
const attH = await page.locator('a[href*="download"]').evaluateAll(els => els.map(e => e.innerText.trim() + ' -> ' + e.getAttribute('href')));
note('첨부 링크: ' + attH.join(' | '));
note('알림창: ' + (dialogsH.length ? dialogsH.join(' | ') : '없음'));
await act('목록으로 돌아가 공지 "의약품·의약외품 MSDS 자료 제공 관련 안내" 클릭', async () => {
  await page.goBack(); await page.waitForLoadState('domcontentloaded');
  await page.locator('a[href*="bo_table=msds"][href*="idx"]').filter({ hasText: '의약외품' }).first().click(); await page.waitForLoadState('domcontentloaded'); });
await rec('4 의약품·의약외품 MSDS 안내 글');
