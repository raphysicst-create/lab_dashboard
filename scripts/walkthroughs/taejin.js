// 태진상사(사이언스몰) 교사 순서: 첫 화면 → 상단 "MSDS자료실" → 기간 "전체"·제목 "요소" → 찾기 → 글 → 첨부 이름 누르기
const dialogsT = [];
const pt = await openTab('about:blank');
page.on('dialog', async d => { dialogsT.push(d.message()); await d.dismiss(); });
await act('open https://sciencemall.kr/', async () => { await page.goto('https://sciencemall.kr/'); });
await rec('1 사이언스몰 첫 화면');
await act('click 상단 메뉴 "MSDS자료실"', async () => { await page.getByRole('link', { name: 'MSDS자료실' }).first().click(); await page.waitForLoadState('domcontentloaded'); });
await rec('2 MSDS자료실 목록');
await act('기간 "전체", 검색 "제목", 검색어 "요소", "찾기" 클릭', async () => {
  await page.locator('select#search_date').selectOption('all').catch(async () => { await page.locator('select').filter({ hasText: '일주일' }).selectOption('all'); });
  await page.locator('select#search_key').selectOption('subject').catch(() => {});
  await page.locator('input#search').fill('요소').catch(async () => { await page.locator('input[name="search"]').fill('요소'); });
  await page.getByRole('link', { name: '찾기' }).click(); await page.waitForLoadState('domcontentloaded'); });
await rec('3 제목 "요소" 검색 결과');
await act('click 글 "요소(Urea)[57-13-6] MSDS"', async () => { await page.getByRole('link', { name: '요소(Urea)[57-13-6] MSDS' }).first().click(); await page.waitForLoadState('domcontentloaded'); });
await rec('4 글 화면(첨부 파일 이름)');
const att = page.locator('a').filter({ hasText: '.pdf' }).first();
note('첨부 링크 글자: ' + await att.innerText());
await act('click 첫 첨부 파일 이름(받기 시작되는지·로그인 요구되는지만 확인, 파일은 저장하지 않음)', async () => {
  const dl = page.waitForEvent('download', { timeout: 15000 }).catch(e => null);
  await att.click();
  const d = await dl;
  if (d) { note('받기 시작됨: 파일 이름 ' + d.suggestedFilename() + ' (저장 안 함, 취소)'); await d.cancel().catch(() => {}); }
  else note('15초 안에 받기 시작 안 됨');
});
note('알림창: ' + (dialogsT.length ? dialogsT.join(' | ') : '없음'));
await rec('5 첨부 누른 뒤 화면');
await act('open 사용자가 준 글 https://sciencemall.kr/board/free/read.html?no=14877&board_no=7', async () => { await page.goto('https://sciencemall.kr/board/free/read.html?no=14877&board_no=7'); });
await rec('6 사용자가 준 글 14877(대리석 조각 MSDS)');
