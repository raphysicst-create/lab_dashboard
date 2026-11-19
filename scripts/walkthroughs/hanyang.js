// 한양상사(HYC) 교사 순서 두 곳.
// A 사이언쌤: 첫 화면 → 자료실 → 글 "한양 MSDS 자료입니다" → 첨부 "한양MSDS.zip"
// B 미래과학: 첫 화면 → 게시판 MSDS 자료실 → 기간 "전체"·제목 "한양상사" 찾기 → 약품 글 → 첨부 이름
const dialogsY = [];
await visit('https://www.srs7909.co.kr/');
page.on('dialog', async d => { dialogsY.push(d.message()); await d.dismiss(); });
await rec('A1 사이언쌤 첫 화면');
const linksA = await page.locator('a').evaluateAll(els => els.filter(e => /자료|bd_notice|data/i.test(e.innerText + ' ' + e.getAttribute('href'))).map(e => e.innerText.trim() + ' -> ' + e.getAttribute('href')));
note('사이언쌤 자료실 링크 후보: ' + linksA.slice(0, 15).join(' | '));
const dataLink = page.locator('a[href*="bdtype=data"], a[href*="boardid=bd_notice"]').first();
if (await dataLink.count()) {
  await act('click 자료실 메뉴', async () => { await dataLink.click({ force: true }); await page.waitForLoadState('domcontentloaded'); });
  await rec('A2 사이언쌤 자료실 목록');
  const postA = page.locator('a').filter({ hasText: '한양' }).first();
  if (await postA.count()) { await act('click 글 "한양 MSDS 자료입니다"', async () => { await postA.click(); await page.waitForLoadState('domcontentloaded'); }); }
  else { note('목록에서 한양 글 못 찾음 → 글 주소로 이동'); await act('open 글 bdNo=82', async () => { await page.goto('https://www.srs7909.co.kr/board/bd_view.html?boardid=bd_notice&bdtype=data&bdNo=82'); }); }
} else {
  note('자료실 메뉴 못 찾음 → 글 주소로 이동');
  await act('open 글 bdNo=82', async () => { await page.goto('https://www.srs7909.co.kr/board/bd_view.html?boardid=bd_notice&bdtype=data&bdNo=82'); });
}
await rec('A3 글 "한양 MSDS 자료입니다"(첨부 이름)');
await act('open https://miraes.co.kr/', async () => { await page.goto('https://miraes.co.kr/'); });
await rec('B1 미래과학 첫 화면');
const linksB = await page.locator('a').evaluateAll(els => els.filter(e => /MSDS|board_no=7/i.test(e.innerText + ' ' + e.getAttribute('href'))).map(e => e.innerText.trim() + ' -> ' + e.getAttribute('href')));
note('미래과학 MSDS 링크 후보: ' + linksB.slice(0, 10).join(' | '));
const msdsB = page.locator('a[href*="board_no=7"], a[href*="/7/"]').filter({ hasText: /MSDS|자료/ }).first();
if (await msdsB.count()) { await act('click 메뉴 MSDS 자료실', async () => { await msdsB.click({ force: true }); await page.waitForLoadState('domcontentloaded'); }); }
else { note('메뉴 못 찾음 → 목록 주소로 이동'); await act('open 목록', async () => { await page.goto('https://miraes.co.kr/board/free/list.html?board_no=7'); }); }
await rec('B2 미래과학 MSDS 자료실 목록');
await act('기간 "전체", "제목", 검색어 "한양상사" → "찾기"', async () => {
  await page.locator('select#search_date').selectOption('all').catch(e => note('기간 선택 실패 ' + e.message));
  await page.locator('select#search_key').selectOption('subject').catch(e => note('검색 조건 실패 ' + e.message));
  await page.locator('input#search').fill('한양상사').catch(e => note('검색어 실패 ' + e.message));
  await page.getByRole('link', { name: '찾기' }).first().click().catch(async e => { note('찾기 링크 실패 ' + e.message); await page.locator('input#search').press('Enter'); });
  await page.waitForLoadState('domcontentloaded'); await sleep(800); });
await rec('B3 제목 "한양상사" 검색 결과');
const postB = page.locator('a[href*="read.html"]').filter({ hasText: '한양상사' }).first();
note('고른 글: ' + await postB.innerText().catch(e => '없음'));
await act('click 첫 "…-한양상사" 글', async () => { await postB.click(); await page.waitForLoadState('domcontentloaded'); });
await rec('B4 한양상사 약품 글(첨부 이름)');
note('알림창: ' + (dialogsY.length ? dialogsY.join(' | ') : '없음'));
