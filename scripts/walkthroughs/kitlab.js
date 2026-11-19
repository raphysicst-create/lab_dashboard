// 키트랩(아람과학사) 교사 순서: 첫 화면 → "MSDS 자료실"(게시판) → 아래 검색 칸(제목)에 물질명 → 검색 → "MSDS <물질>-<업체>" 글 → 첨부 이름
const dialogsL = [];
await visit('https://www.kitlab.co.kr/');
page.on('dialog', async d => { dialogsL.push(d.message()); await d.dismiss(); });
await rec('1 키트랩 첫 화면');
const mL = page.locator('a[href*="bdId=msds"]').first();
note('첫 화면 MSDS 게시판 링크 수: ' + await mL.count());
await act('click MSDS 자료실 링크(첫 화면 배너)', async () => { await mL.click({ force: true }); await page.waitForLoadState('domcontentloaded'); });
await rec('2 MSDS 자료실 목록(공지 포함)');
await act('검색 칸(제목)에 "붕산" → Enter', async () => {
  const box = page.locator('input[name="searchWord"]').first();
  await box.fill('붕산'); await box.press('Enter'); await page.waitForLoadState('domcontentloaded'); await sleep(800); });
await rec('3 "붕산" 검색 결과');
await act('click "MSDS 붕산 Boric Acid-한양상사" 글', async () => { await page.getByRole('link', { name: /붕산 Boric Acid-한양상사/ }).first().click(); await page.waitForLoadState('domcontentloaded'); await sleep(800); });
await rec('4 붕산-한양상사 글(첨부 이름)');
note('글 화면 첨부 링크: ' + (await page.locator('a[href*="download"]').evaluateAll(els => els.map(e => e.innerText.trim() + ' -> ' + e.getAttribute('href')))).join(' | '));
await act('뒤로 → 목록 공지 "☞☞☞☞☞ 최종개정일자 2025. 07. 16.MSDS..." 클릭', async () => {
  await page.goto('https://www.kitlab.co.kr/board/list.php?bdId=msds'); await page.waitForLoadState('domcontentloaded');
  await sleep(1700); await page.getByRole('link', { name: /최종개정일자 2025/ }).first().click(); await page.waitForLoadState('domcontentloaded'); await sleep(800); });
await rec('5 공지 "최종개정일자 2025. 07. 16" 글');
note('공지 첨부 링크: ' + (await page.locator('a[href*="download"]').evaluateAll(els => els.slice(0, 15).map(e => e.innerText.trim()))).join(' | '));
note('알림창: ' + (dialogsL.length ? dialogsL.join(' | ') : '없음'));
