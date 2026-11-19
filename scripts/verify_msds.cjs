// 약품 상세 "MSDS 받는 곳" 칸 브라우저 검사.
// 약품 3개(바로 링크 있음·업체 자료로만·해당 없음)를 PC(1440px)와 폰(375px)에서 열어
// 칸·링크·업체 줄, 새 탭·noopener, 가로 스크롤 0을 본다. 기대값은 site/dist/data/msds.json에서 읽는다.
// 실행: py -3 -m http.server 4173 --bind 127.0.0.1 --directory site/dist 를 켠 뒤
//       node scripts/verify_msds.cjs   (브라우저 바꾸기: LAB_DASHBOARD_BROWSER_CHANNEL=chrome)
// 결과: 검사 n/n 출력, 하나라도 실패하면 종료 코드 1.
const { chromium } = require('playwright');
const fs = require('node:fs/promises');
const path = require('node:path');

const output = process.env.LAB_DASHBOARD_TEST_OUTPUT || path.resolve(__dirname, '../output/validation/msds/browser');
const base = process.env.LAB_DASHBOARD_TEST_BASE_URL || 'http://127.0.0.1:4173/';
const SAMPLES = [
  { name: '염화 나트륨', kind: 'direct' },
  { name: '석회수', kind: 'see', see: '수산화 칼슘' },
  { name: '가솔린', kind: 'none' },
];
const VIEWPORTS = [{ label: 'pc', width: 1440, height: 1000 }, { label: 'phone', width: 375, height: 800 }];
const FORBIDDEN = ['kueong', '사이언쌤', 'srs7909', '실연', 'robots', '앞 임무'];
const EXPECTED_SUPPLIERS = 8;

const results = [];
function check(name, ok, detail = '') {
  results.push({ name, ok: Boolean(ok), detail });
}

async function openChemical(page, name) {
  await page.goto(base);
  await page.locator('#open-chemicals:not([disabled])').click();
  await page.locator('#chemical-search').fill(name);
  await page.locator('#chemical-results').getByRole('button', { name, exact: true }).click();
  await page.locator('#msds-section[aria-busy="false"] .msds-suppliers').waitFor();
}

async function linkFacts(locator) {
  return locator.evaluateAll(links => links.map(link => ({
    text: link.textContent, href: link.href, target: link.target, rel: link.rel,
  })));
}

// 주소·문구가 맞아도 숨겨져 있으면 교사가 못 본다. 요소마다 화면에 보이는지(크기 > 0,
// display·visibility·opacity) 세고, 기대 개수와 모두 보이는 개수가 같아야 참이다(0개도 거짓).
async function shownCount(locator) {
  return locator.evaluateAll(elements => elements.filter(element => {
    const box = element.getBoundingClientRect();
    return box.width > 0 && box.height > 0
      && element.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  }).length);
}

async function allShown(locator, expected) {
  return expected > 0 && await locator.count() === expected && await shownCount(locator) === expected;
}

async function checkSample(page, data, idByName, sample, viewport) {
  const tag = `${viewport.label} ${sample.name}`;
  await openChemical(page, sample.name);
  const section = page.locator('#msds-section');
  const entry = data.chemicals[idByName.get(sample.name)];
  check(`${tag}: 칸 제목·안내 한 줄`, await section.locator('h3').innerText() === 'MSDS 받는 곳'
    && (await section.locator('.msds-lead').innerText()).includes('병 라벨에 적힌 업체')
    && !(await section.innerText()).includes('비치하세요')
    && await allShown(section.locator('h3, .msds-lead'), 2));

  const direct = await linkFacts(section.locator('.msds-links a'));
  if (sample.kind === 'direct') {
    const expected = entry.links.map(link => link.url);
    check(`${tag}: 바로 받기 링크 ${expected.length}개 일치`, JSON.stringify(direct.map(l => l.href)) === JSON.stringify(expected),
      direct.map(l => l.text).join(', '));
    check(`${tag}: 링크에 업체명·언어`, direct.length === entry.links.length
      && direct.every((l, i) => l.text === `${entry.links[i].supplier} · ${entry.links[i].language}`));
    check(`${tag}: 바로 받기 링크가 화면에 보임`, await allShown(section.locator('.msds-links a'), entry.links.length),
      `${await shownCount(section.locator('.msds-links a'))}/${entry.links.length}`);
    // 빈 목록의 every()는 참이므로 개수를 따로 맞춘다: 공단 줄마다 보이는 "참고용" 하나, 업체 줄에는 없음.
    const linkRows = section.locator('.msds-links li');
    const expectedReference = entry.links.filter(link => link.reference).length;
    const referenceRows = linkRows.filter({ hasText: '안전보건공단' });
    const tags = referenceRows.locator('.msds-tag:visible');
    check(`${tag}: 안전보건공단은 참고용 표시`, expectedReference > 0
      && await referenceRows.count() === expectedReference
      && await tags.count() === expectedReference
      && (await tags.allInnerTexts()).every(text => text === '참고용')
      && await linkRows.locator('.msds-tag').count() === expectedReference,
      `공단 ${await referenceRows.count()}줄 · 표시 ${await tags.count()}`);
  } else {
    check(`${tag}: 바로 받기 링크 없음 안내`, direct.length === 0
      && (await section.locator('.msds-direct').innerText()).includes('병 라벨의 업체로 찾으세요'));
    const reference = await linkFacts(section.locator('.msds-reference a'));
    check(`${tag}: 공단 검색 참고용 링크`, reference.length === 1 && reference[0].href === data.reference.url
      && (await section.locator('.msds-reference .msds-tag').innerText()) === '참고용'
      && await allShown(section.locator('.msds-reference a, .msds-reference .msds-tag'), 2));
  }

  const rows = section.locator('.msds-supplier');
  const rowNames = await rows.locator('.msds-supplier-name strong').allInnerTexts();
  check(`${tag}: 업체 줄 ${EXPECTED_SUPPLIERS}개`, rowNames.length === EXPECTED_SUPPLIERS
    && JSON.stringify(rowNames) === JSON.stringify(data.suppliers.map(s => s.name)), rowNames.join(', '));
  const lines = await rows.locator('.msds-line').allInnerTexts();
  check(`${tag}: 업체 줄마다 안내 한 줄`, JSON.stringify(lines) === JSON.stringify(data.suppliers.map(s => s.line)));
  const opens = await linkFacts(rows.locator('.msds-open a'));
  check(`${tag}: 업체 화면 링크`, JSON.stringify(opens.map(l => l.href)) === JSON.stringify(data.suppliers.map(s => s.places[0].url)));
  const shown = {};
  for (const [name, selector] of [['업체명', '.msds-supplier-name strong'], ['안내 한 줄', '.msds-line'],
    ['업체 화면 링크', '.msds-open a'], ['받는 순서 열기', 'summary']]) {
    shown[name] = await shownCount(rows.locator(selector));
  }
  check(`${tag}: 업체 줄(업체명·안내·링크·펼치기)이 화면에 보임`,
    Object.values(shown).every(count => count === EXPECTED_SUPPLIERS), JSON.stringify(shown));
  const stepsHidden = await rows.first().locator('.msds-steps').first().isVisible() === false;
  for (const summary of await rows.locator('summary').all()) await summary.click();
  const stepCount = await rows.locator('.msds-steps li:visible').count();
  const expectedSteps = data.suppliers.reduce((n, s) => n + s.places.reduce((m, p) => m + p.steps.length, 0), 0);
  check(`${tag}: 받는 순서는 접혀 있다가 펼치면 보임`, stepsHidden && stepCount === expectedSteps, `${stepCount}/${expectedSteps}`);
  const hanyang = await rows.filter({ hasText: '한양상사' }).first().innerText();
  check(`${tag}: 한양상사 최신판(2025-07-16)`, hanyang.includes('2025-07-16') && !hanyang.includes('2014'));

  const all = await linkFacts(section.locator('a'));
  check(`${tag}: 모든 링크 새 탭·noopener noreferrer`, all.length > 0 && all.every(l => l.target === '_blank'
    && l.rel.split(/\s+/).includes('noopener') && l.rel.split(/\s+/).includes('noreferrer')), `${all.length}개`);
  check(`${tag}: 링크는 외부 주소만(파일 재게시 없음)`, all.length > 0 && all.every(l => /^https?:\/\//.test(l.href) && !l.href.startsWith(base)));
  const text = await section.innerText();
  check(`${tag}: 제외 업체·내부 낱말 없음`, FORBIDDEN.every(word => !text.includes(word) && all.every(l => !l.href.includes(word))));

  const overflow = await page.evaluate(() => {
    const dialog = document.getElementById('chemical-dialog');
    return {
      page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      dialog: dialog.scrollWidth - dialog.clientWidth,
      wide: [...document.querySelectorAll('#msds-section *')].filter(el => el.getBoundingClientRect().right > dialog.getBoundingClientRect().right + 1).length,
    };
  });
  check(`${tag}: 가로 스크롤 0`, overflow.page <= 0 && overflow.dialog <= 0 && overflow.wide === 0, JSON.stringify(overflow));
  await section.screenshot({ path: path.join(output, `${viewport.label}-${sample.kind}.png`) });

  if (sample.kind === 'see') {
    await section.getByRole('button', { name: `${sample.see} MSDS 보기` }).click();
    await page.locator('#msds-section[aria-busy="false"] .msds-suppliers').waitFor();
    const seeEntry = data.chemicals[idByName.get(sample.see)];
    const seeLinks = await linkFacts(page.locator('#msds-section .msds-links a'));
    check(`${tag}: "${sample.see} MSDS 보기"로 그 약품 바로 받기 링크`,
      (await page.locator('#chemical-title').innerText()) === sample.see
      && seeLinks.length === seeEntry.links.length && seeLinks.some(l => !l.text.startsWith('안전보건공단')));
  }
}

(async () => {
  await fs.mkdir(output, { recursive: true });
  const root = path.resolve(__dirname, '../site/dist/data');
  const data = JSON.parse(await fs.readFile(path.join(root, 'msds.json'), 'utf8'));
  const chemicals = JSON.parse(await fs.readFile(path.join(root, 'chemicals.json'), 'utf8'));
  const idByName = new Map(chemicals.map(chemical => [chemical.name, chemical.id]));
  const browser = await chromium.launch({ headless: true, ...(process.env.LAB_DASHBOARD_BROWSER_CHANNEL ? { channel: process.env.LAB_DASHBOARD_BROWSER_CHANNEL } : {}) });
  try {
    for (const viewport of VIEWPORTS) {
      const page = await browser.newPage({ viewport: { width: viewport.width, height: viewport.height } });
      const errors = [];
      const msdsRequests = [];
      page.on('pageerror', error => errors.push(String(error)));
      page.on('request', request => { if (request.url().includes('/data/msds.json')) msdsRequests.push(request.url()); });
      await page.goto(base);
      await page.locator('#open-chemicals:not([disabled])').click();
      await page.locator('#chemical-results .chemical-card').first().waitFor();
      check(`${viewport.label}: 약품 목록만 열 때 msds.json 요청 없음`, msdsRequests.length === 0);
      for (const sample of SAMPLES) await checkSample(page, data, idByName, sample, viewport);
      check(`${viewport.label}: 페이지 오류 없음`, errors.length === 0, errors.join(' | '));
      await page.close();
    }
  } finally {
    await browser.close();
  }
  const passed = results.filter(result => result.ok).length;
  for (const result of results) console.log(`${result.ok ? 'OK  ' : 'FAIL'} ${result.name}${result.detail ? ` (${result.detail})` : ''}`);
  console.log(`검사 ${passed}/${results.length} 통과 · 화면 ${output}`);
  await fs.writeFile(path.join(output, 'msds-browser-report.json'), JSON.stringify({ passed, total: results.length, results }, null, 2));
  process.exitCode = passed === results.length ? 0 : 1;
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
