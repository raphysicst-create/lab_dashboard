# MSDS 업체별 받는 곳·받는 순서 안내
상태: 중단(예산)(재검수 1회 소진. LEADS 4-8: 남은 실패 1건(기준2 문구 2곳)을 검수자 지적대로 고치고 문구 확인 → 총괄 마감 요청)
부서: ops
라운드: 2/2
검수: 차단(실패 1·미실행 0)
사람 결정: 3
총괄에게: ① 재검수 실패 1건(기준2) = 대정 검색 칸 이름 "품명, 품번, CAS넘버, 이명"이 커밋 원자료에 없음 → "\"MSDS\" 탭의 검색 칸"으로, 한양 "(최신판)" 단정 → "\"최종개정일자 2025. 07. 16\" 표기 묶음"(+키트랩 2026-06-12 한양 개별 글 있음)으로 고침. 확인: 두 문구 grep 0건(JSON·보고서), `check_supplier_access.py --offline` 통과. 기준1·3은 재검수 통과, 북극성 예. ② 결과: 업체 9곳 중 8곳 받는 순서 실연(지표 8/9), 태진 글은 로그인 없이 열리고 첨부도 바로 받아짐(사용자 질문 답), 한양 2025 표기 묶음이 키트랩에 있음. ③ 사람 결정 3건(보고서 "사람 결정" 절): 삼전 공개 안내 여부, 한양 옛 판 안내 여부, kueong in 병 라벨 사진. ④ Aside 화면 중 로봇 금지 꼴 주소 8개(검색 버튼이 만든 page=1), 남은 덕산 새 창 탭 1개는 닫지 못함
갱신: 2026-11-19 17:19 · 커밋 cb26445

## 브리프
방식 C(헤드리스) ops 부서장. 북극성(11-19 바뀜): 교사가 실험 준비물과 약품 안전 정보를 한 곳에서 찾고, 가진 약품의 업체 MSDS에 닿는다 · 지표: MSDS 받는 곳 안내가 있는 업체 수 / 학교 납품 업체 수.

사용자 원문(2026-11-19, 폰): "어떤 약품에 있는 것만 넣는게 중요한게 아니라, 그 약품을 가진 사람들이 msds에 접근하게 하는게 중요한거야" / "hyc 한양상사고" / 태진상사 글 `https://sciencemall.kr/board/free/read.html?no=14877&board_no=7` → "아예 들어가지지 않는거야?" / "토큰 사용량 좀 써도 되니까 자동 수집 안해도 돼, 국문이면 좋지만 아니면 영문이여도 돼. 조사부터 ㄱㄱ"

임무: 업체(상표)마다 "MSDS 받는 곳과 받는 순서" 안내. 업체: 대정화금, 덕산약품공업, 삼전순약공업, 삼현제약, 한양상사(HYC), 태진상사, kueong in chemical (+국내 상표 5곳까지).
산출물: `output/msds/supplier_access.json`, `docs/msds/msds-access-guide-2026-11-19.md`. `msds_links.json`은 그대로.
완료 기준(고정): 1) 업체 전부가 json·표에 있고 칸 비지 않음 2) 업체마다 Aside 실연 원자료, 순서 마지막 화면이 실제 보임 3) `py -3 scripts/check_supplier_access.py` 모든 주소 2xx/정상 3xx, exit 0 4) gpt-6-astra read-only 독립 검수, 기준별 판정 + 북극성 "교사가 이 안내만 보고 MSDS에 닿을 수 있는가".
예산: 라운드 ≤2 · 재검수 1회 · 외부 요청 ≤150 · Aside 호출 ≤50 · 3시간.
금지: 로그인·가입·문의 제출, 캡차 우회, 자동 수집, 프로젝트 밖 수정(ops/knowledge/recent.md 덧붙이기 허용), push·배포, site/ 수정, MSDS 파일 저장소에 넣기.

## 총괄 메모
- 2026-11-19 17:17 · 마감(LEADS 4-8): 재검수 실패 1건(문구 2곳)을 지적대로 고친 것을 총괄이 보고 마감. check_supplier_access.py --offline 통과 확인. 커밋 cb26445·8131917. 지표 8/9. 사람 결정 3건(삼전 공개 안내, 한양 옛 판 안내, kueong in 병 라벨)은 총괄이 사용자에게 올림. Aside에 덕산 인쇄 창 탭 1개가 남음 — 사용자에게 알림

## 라운드
### R1 (16:40~17:04)
- Aside 실연 9곳(대정·덕산·삼전·삼현·한양·태진·kueong in(구글)·추가 키트랩·미래과학) → 원자료 `docs/msds/walkthroughs/`. 산출물 `output/msds/supplier_access.json`(업체 9 · 안내 15건), 보고서 `docs/msds/msds-access-guide-2026-11-19.md`.
- 기준1·2 코드 검사: `py -3 scripts/check_supplier_access.py --offline` → "업체 9곳(필수 7) · 안내 15건 · 칸·원자료 문제 0 · 종료: 통과", exit 0. (처음엔 실패 2: 태진 사용자 글 evidence가 원자료에 없음 → taejin.js에 6번 화면 추가, kueong in kind "확인 불가" 이유 없음 → "확인 불가(업체 미특정)")
- 기준3: `py -3 scripts/check_supplier_access.py` → 주소 14개 모두 `OK 200 HEAD`, "종료: 통과", exit 0 (`tmp/msds-access/check-run1.log`). 요청 기록: 총 143/150 · Aside 30/50 · 같은 호스트 최소 1.50초 · robots 금지 HTTP 0.
- 새로 안 것: 태진 첨부는 로그인 없이 누르면 바로 받아짐(앞 임무는 robots 때문에 누르지 않았을 뿐). 키트랩에 한양상사 2025-07-16 판 zip 5개 공지. 덕산 국문 새 창은 REPL `tabs`에 안 잡혀 `listBrowserTabs`+`attachBrowserTab`로 읽음.
- 배운 것: Aside REPL 찾아보기는 `openTab` 직접 호출이 기록에서 빠진다 → 보정 15줄(`kind: correction`). 처음부터 `visit()`만 쓸 것.
- R1 검수(astra, read-only, 원본 `codex-review-r1.md` 스크래치): 기준1 통과 · 기준2 실패(로그인 확인 범위 확대, 키트랩 공지 "맨 위" 틀림, 미래과학 주소 조건 다름, 폰·"자체 누리집 없음" 단정) · 기준3 실패(fallback 주소 미검사) · 북극성 예 → 차단(실패 2).

### R2 (17:07~17:16)
- 이 라운드가 북극성을 움직이는가: 예 — 교사가 따라 할 순서(공지 위치·검색 주소)와 로그인 안내가 틀리면 MSDS에 못 닿는다.
- 고침: JSON login 칸을 "어디까지 실연·받기 근거" 로 나눔(키트랩·미래과학은 "받기 로그인 확인 안 함"), 키트랩 공지 "공지 10개 중 9번째", 미래과학 주소 `search_date=all` 추가(robots `/*?*sort=` 때문에 빈 `board_sort=` 제거), 폰·누리집 단정 삭제, 삼전 검색 조건 짝 맞춤(개선 제안), 검사기에 fallback 주소·`--only-new`(통과한 주소 재사용) 추가.
- 검사: `py -3 scripts/check_supplier_access.py --only-new` → 3차 "주소 15개 · 통과 15 · 종료: 통과", exit 0(`tmp/msds-access/check-run3.log`). 요청 최종 147/150 · Aside 31/50 · HTTP 최소 간격 1.50초 · robots 금지 HTTP 0.
- 재검수(astra, `codex-review-r2.md`): 기준1 통과 · 기준3 통과 · 기준2 실패(대정 검색 칸 이름 원자료 없음, 한양 "(최신판)" 단정) · 북극성 예 → 차단(실패 1). LEADS 4-8대로 지적 그대로 고침, grep 0건·offline 통과 확인.
- 배운 것: 실연 원자료로 innerText만 저장하면 입력 칸의 안내 글(placeholder)·그림 버튼 이름이 빠진다 → 버튼·칸 이름을 안내에 쓸 화면은 접근성 트리(snapshot interactive)도 같이 저장.

## 결정
- 요청 기록을 이 임무 전용(`tmp/msds-access`, 예산 150·Aside 50)으로 나눔: `research_requests.configure()` 추가, `check_request_log.py --mission access-guide`. 기본값은 앞 임무 그대로(되돌리기: 함수·옵션 삭제).
- 추가 업체 2곳(키트랩=아람과학사, 미래과학): 여러 업체 MSDS를 모아 둔 학교 교구 쇼핑몰 자료실이고 한양 최신판이 키트랩에 있음.
- 원자료(화면 글)는 `docs/msds/walkthroughs/`에 커밋(약 340KB, MSDS 파일 아님). 첨부 파일은 받지 않음(태진 1건은 받기 시작만 확인하고 취소).
- 삼전 이용 제한 문구는 브리프의 요약("구매 회사만 사용") 대신 이번 화면 문구 그대로 적음.

## 백로그
1. 사이트 연결 임무: 약품 상세에 "병 라벨 업체 → 받는 순서" 칸(`supplier_access.json`의 site_line + steps). 삼전·한양 옛 판은 사람 결정 뒤.
2. 키트랩·미래과학 첨부 받기에 로그인이 필요한지 사람이 한 번 눌러 확인(헤드리스에서는 첨부를 누르지 않음).
3. `check_supplier_access.py`의 evidence 검사를 steps에 인용한 버튼·칸 이름 전부로 넓히기(검수 개선 제안: 같은 지적 2회 → 코드로).

## 회고
① 업체별 MSDS 안내는 "누가 무엇을 어디까지 확인했나"를 칸마다 나눠 적는다: 로그인 칸에 "이번 실연으로 본 화면 / 받기까지 확인한 근거(이번·앞 임무 HTTP) / 확인 안 함"을 구분. 근거: astra R1 차단(키트랩·미래과학 첨부 미클릭인데 보고서는 일괄 "로그인 필요 없음").
② Aside REPL로 화면 실연할 때: 탐색은 `visit()`/`act()` 도우미로만 이동(직접 `openTab`은 요청 기록에서 빠짐 → 보정 15줄), 팝업 새 창은 REPL `tabs`에 안 잡히니 `listBrowserTabs()`+`attachBrowserTab()`+`snapshot()`(인쇄 창이 innerText를 막음), 버튼·입력 칸 이름은 innerText에 없으니 접근성 트리도 저장. 근거: 덕산 새 창 읽기 5회 시도, astra R2 차단(대정 칸 이름 원자료 없음).
③ 브리프에 빠졌던 것: 남은 요청 예산으로 검수 뒤 주소 재검사가 가능한지(재검사는 `--only-new`로 3회만 씀), Aside 화면을 robots 기준으로 셀지 여부(사람 클릭이 만든 `page=1` 주소 8개).
