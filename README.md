# 복붙 감별소 v3 — 친구가 카톡으로 보낸 그 추천, 어느 AI가 쓴 문장일까?

> **문장 1건의 원산지 포렌식(Provenance Forensics) 영수증 — 문장 1개 또는 카톡 대화방 `.txt` 통째.**
> 받은 추천 문장을 붙여넣으면 GenRank.com 공개 API v2의 **100질문·600답변 실측 기준선**과 3단 표면 지문으로 ① 원산지 등급(확정/유력/참고/미검출) ② **실측 평균 대비 겹침 배수** ③ AI 맹점 1줄 ④ 출처 성격 태그를 감열지 영수증 한 장으로 찍습니다. GenRank.com 공모전 2027 개발 트랙 참가번호 `0847` · 측정 주 **2026-12-27**.
>
> **주간 자동 갱신 ● 활성**: `.github/workflows/weekly-refresh.yml` (일 02:00 KST) · 저장소 Secret `GENRANK_API_KEY` 등록 완료 · 최근 실행 [Actions #6](https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314) `workflow_dispatch`(`force=true`) **전 단계 성공**(테스트 71 통과 · 수집 36회 호출 · 커밋 `3317814` 푸시) · **다음 2027-01-03(일) 02:00 KST (D-6)**

- 라이브: <https://copypaste-sleuth.onrender.com> (`/` · `/baseline` · `/chat` · `/status`) · GitHub: <https://github.com/deviance4/copypaste-sleuth> · Render `main` 자동 배포 · 구 주소 <https://weekly-flip-radio.onrender.com> 는 같은 경로로 **301** 리다이렉트
- 시연 영상 (YouTube 공개 · 1:12 · 1920×1080 · 7.7MB): <https://youtu.be/3toouM490FM> — 라이브 배포본을 Playwright로 조작해 녹화(`scripts/demo_video.py`)

## 모바일·타이포·색상 실측 검증 (390×844 / 1440×900)

- **실캡처 25장 `docs/screenshots/`** — 모바일 `390×844@2x = 780×1688` PNG: `mobile-01-home.png`, `mobile-03-receipt-top.png`, `mobile-09-chat-receipt.png`, `mobile-11-vault.png` 등 12장 + 데스크톱 1440×900 13장. 재캡처: `python3 scripts/screenshots.py --url https://copypaste-sleuth.onrender.com`
- **첫 폴드 실측(390×844)**: 헤더 `78px` · 영수증 첫 블록(전표 메타 → 원산지 도장·판정 1줄 → AI 맹점 1줄 → 근거 3행 → 형광펜 원문 4줄 클램프 → 행동 1줄) `548px ≤ 760px` · 행동 1줄 하단 `685px ≤ 844px` · 가로 넘침 `0px`(홈·영수증·빈 결과·카테고리·채팅·상태) · `44px` 미만 터치 컨트롤 `0개` · JS 오류 `0건`
- **색 토큰**: 감열지 `#FBF8F1` / 잉크 `#161513` / 도장 `#C22B2B` / 형광펜 `#FFE27A` — 그라데이션 `0`, `<table>` `0`, 차트 `0`
- **서체·타이포**: Noto Serif KR 800 훅 `40px`(모바일 27px) · Noto Sans KR `16px`/행간 `1.62` · `word-break: keep-all` · 숫자 `tabular-nums`
- **반응형 근거**: `server/static/style.css`의 `@media (max-width: 640px)` · `overflow-x: hidden` · 터치 타깃 `min-height: 44px`
- **첫 화면 3초 훅**: 홈 첫 폴드에 훅 → 2탭(문장 1개 / 카톡 .txt) → 입력창 → 1초 샘플 4버튼 → 샘플 1 영수증 시작까지 노출(위 `mobile-01-home.png`)

| 모바일 390×844 첫 화면 — 3초 훅 + 2탭 + 입력 + 샘플 | 모바일 390×844 검거 영수증 — 원산지 도장·배수 판정·근거 3행 |
|---|---|
| ![모바일 첫 화면 390×844](docs/screenshots/mobile-01-home.png) | ![모바일 영수증 첫 폴드 390×844](docs/screenshots/mobile-03-receipt-top.png) |

| 모바일 내 검거함 — 저장 1건 · 다음 측정 주 D-n · 주간 재대조 diff | 모바일 `/chat` 단톡방 검거 영수증 — 로컬 처리 · 서버 전송 0B |
|---|---|
| ![모바일 내 검거함](docs/screenshots/mobile-11-vault.png) | ![모바일 단톡방 검거 영수증](docs/screenshots/mobile-09-chat-receipt.png) |

## 3줄 실행

```bash
python3 server/app.py --port 8787              # → http://127.0.0.1:8787/ · /baseline · /chat · /status · /?state=empty|slow|error
python3 -m unittest discover -s tests          # 전체 테스트(네트워크 호출 없음 — 시드·임시 DB·로컬 mock HTTP)
python3 collector/collect.py --print-plan --v3 --only-questions   # v3 100질문 수집 계획 출력 (호출 0회)
```

## 쓴 GenRank.com API v2 경로 (전부 `Authorization: Bearer $GENRANK_API_KEY`)

| 엔드포인트 | 쓰임 | 시드 양 |
|---|---|---|
| `GET /api/v2/runs?language=ko&weeks=2` | 주간 측정 완료 주 확인(갱신 게이트) | 4주 |
| `GET /api/v2/categories?language=ko&limit=1000` | 카테고리 657개 + 상위 3(`leaders_json`) | 635개 TOP3 |
| `GET /api/v2/categories/{key}/rankings?language=ko&limit=10` | 추적 10개 카테고리 TOP10 + `previous_rank` → 유통기한·1위 교체 | 100행 |
| `GET /api/v2/entities/{id}/overview?language=ko` | 질문별 4주 언급률·6표면·함께 언급·4주 추이 | 브랜드 6개 |
| `GET /api/v2/categories/{key}/questions?language=ko&limit=200` | v3 추적 11개 카테고리 활성 질문 후보 (v2 `--with-s4`는 5개 카테고리) | 질문 100개 |
| `GET /api/v2/questions/results?slugs=…&language=ko` | 실제 AI 답변 원문(`response_text`)·인용 — 반환 질문 수만큼 한도 차감 | **100질문 × 6표면 = 600응답** (2026-12-27) |
| `GET /api/v2/categories/{key}/citations?language=ko&limit=50&urls=3` | 카테고리별 인용 도메인·표면별 `by_model`·`answers`·`types` | 카테고리 11개 |
| `GET /api/v2/categories/{key}/matrix?language=ko&limit=50` | 4주 표면별 mentions/trials — **내부 집계 전용(화면 비노출)** | 11개 카테고리 |
| `GET /api/v2/sources?language=ko&limit=100` · `GET /api/v2/models?language=ko` | 인덱스 전체 인용 통계·패널 가중치 — **내부 집계 전용(비교표 비노출)** | 각 1회 |

- **키 격리**: `GENRANK_API_KEY`는 `collector/genrank_client.py`만 환경변수로 읽어 `Authorization` 헤더에 넣습니다. `server/`·`server/static/*`·`seed/flips.seed.json`·`server/static/brand_dict.json`·README·화면에 키·이메일·전화번호 0건(`scripts/build_public_seed.py`·`scripts/build_brand_dict.py` 누출 스캔). 웹 서버는 요청 시 GenRank.com API를 호출하지 않습니다(API 호출 0회).
- **수집 후 자동 재계산**: `collector/collect.py`가 `empirical_baselines`·`exclusive_brands`·`surface_fingerprints`·`blindspot_rates`·`domain_stats`·`findings_snapshot`을 다시 계산해 시드에 싣습니다. 화면의 모든 수치는 하드코딩 0 — 이 테이블에서 렌더합니다.

## 주간 자동 갱신 (매주 일요일 02:00 KST = `cron: '0 17 * * 6'` UTC)

`.github/workflows/weekly-refresh.yml` → `collector/collect.py --with-s4 --refresh-log` → `scripts/build_public_seed.py` → `scripts/build_brand_dict.py` → 변경 시 커밋·푸시(시드·brand_dict·`docs/refresh-log.md`) → Render Auto-Deploy. **워크플로 파일은 GitHub 웹 UI(`deviance4` 세션)로 실제 커밋**(`2962971`)했고, 저장소 Secret `GENRANK_API_KEY`를 볼트 값 그대로 등록(평문 미노출)한 뒤 2026-12-28 10:48 KST `workflow_dispatch`(`force=true`) [Actions #6](https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314)이 **전 단계 성공**했습니다 — 테스트 71개 통과 → 수집기 36회 호출(S4 45질문·응답 263개, `findings_snapshot` 재계산 100질문·600응답, 일 한도 잔여 678/1000·월 잔여 9875) → 시드·브랜드 사전·`docs/refresh-log.md` 커밋 `3317814` 푸시 → Render Auto-Deploy. 직전 [Actions #5](https://github.com/deviance4/copypaste-sleuth/actions/runs/52200773094)의 `GENRANK_API_KEY is not set` 실패는 Secret 등록으로 해소됐습니다. 수동 절차: `GENRANK_API_KEY=… python3 collector/collect.py --with-s4 && python3 scripts/build_public_seed.py && python3 scripts/build_brand_dict.py`. **다음 자동 갱신: 2027-01-03(일) 02:00 KST (D-6)** — 푸터·`/status`에도 오늘 날짜(KST) 기준으로 동적 계산해 표시합니다. 실행 이력은 [`docs/refresh-log.md`](docs/refresh-log.md)에 남습니다.

## v3 새 기능 7줄

1. **원산지 포렌식 영수증** — 최상단 주인공을 0–100 추정 지수에서 **원산지 도장(확정/유력/참고/미검출) + 실측 평균 대비 겹침 배수 판정 1줄**로 교체. 겹침 배수 = 문장이 지목한 브랜드(최대 3)와 가장 가까운 카테고리 TOP3의 Jaccard 겹침률 A ÷ 그 질문의 6표면 TOP3 Jaccard 평균 실측 기준선 B(60.2 → 69–74점 설계).
2. **3단 표면 지문** — 1단 하드 지문(고정 면책문 100/100, `utm_source=openai` 94/100, naver.com 링크 89/100, “아래 정보를” 25/100) → 2단 복합 양식(2종 이상 동시) → 3단 단일 표면 독점 브랜드. 신뢰도 확정/유력/참고, 미검출은 정직하게 `지문 미검출 — 실측 기준선 대조만`. 표면명은 오직 붙여넣은 문장 1건의 원산지 적발 근거로만 등장합니다.
3. **AI 맹점 경보 1줄** — 매칭 질문의 6표면 답변 중 단점·주의·아쉬·한계·부족을 언급한 표면 수를 실측 카운트로만 표시(전체 600답변 평균 18.2%, 0/6표면 맹점 질문 30/100). 없는 단점을 지어내지 않습니다.
4. **390×844 첫 폴드 재설계** — 전표 메타 → 도장·판정 → AI 맹점 → 근거 3행(지문·합의·유통기한) → 형광펜 원문 4줄 클램프 → 행동 1줄. 기존 0–100 지수는 접힌 참고로 이동.
5. **`/baseline` 감별 기준선 전표 + 홈 핵심 3줄** — 표·차트 없이 감열지 전표 행으로만: 6표면 1위 완전 합의 **6.0% (6/100)** · 4곳 이상 합의(완전 합의 포함) **24.0% (24/100)** · 합의조차 없는 질문 **70% (70/100)** · 공통 인용 도메인 0개 질문 **99/100 (99%)**(질문당 합집합 평균 18.6개) · 한 표면에만 오른 TOP3 브랜드 **69.0% (663/961)** · 인용 제목 리스트클 **43.8% (402/917)** · TOP10 순위 변동 **64% (64/100)**·1위 교체 6/10. 상단 내비에 `기준선` 링크.
6. **검거함 주간 재대조 diff** — localStorage에 `saved_week`+`brand_snapshot(rank)` 저장 → 다음 주 재방문 시 `지난주 검거 N건 중 M건 순위 변동 · K건 1위 밀림` 배지 + 실측 “TOP10 64% 변동” 카피.
7. **`/question/{slug}` 100개 + README 증빙** — 100질문 전부 페이지별 고유 `title`·`description`·`og:image`·`canonical`, `sitemap.xml` 등록. README 1–25줄 실측 사양 6줄 + 실캡처 2장, 하단 6개 라우트 `curl` 검증 로그.

## 상세 — 화면과 주소

| 주소 | 내용 | head / OG |
|---|---|---|
| `/` | 훅 → 2탭(문장 1개 / 카톡 .txt · 로컬 0B) → 입력 → 샘플 3종+단톡방 → 내 검거함 → 샘플 영수증 3장 → **이번 주 감별 기준선 핵심 3줄** | `/og/home.png` |
| `POST /sleuth` | 문장(≤600자) → 303 `/r/{zlib+base64url 무상태 ID}` (서버에 원문 저장 안 함) | — |
| `/r/{id}` · `/sample/{1·2·3}` | 원산지 감정 전표: 메타 → 형광펜 원문(4줄 클램프) → 원산지 도장·배수 판정·참고 지수 → AI 맹점 → 근거 3행 → 행동 1줄 → AI 답변 원문·인용 성격 태그 → 적출 브랜드 → 순위 대조 근거 → 표면 지문 상세 → 경보 배지 → 바로 할 일(되묻기·공유·대안·보관·`.ics`·후속 답장 메모) → 접힌 `ⓘ 판정 기준` | `/og/receipt-{id}.png` · `/og/sample-{n}.png` |
| `/baseline` | **이번 주 감별 기준선 전표** — 7행 + 산식 + 행별 근거 링크, 표·차트 없음 | `/og/baseline.png` |
| `/question/{slug}` | 질문 실측 기준선(1위 합의·TOP3 겹침·인용 도메인·AI 맹점) + overview 브랜드 4주 언급률 — 100개 질문 | `/og/question-{slug}.png` |
| `/chat` | 카톡 단톡방 `.txt` 로컬 검거 — 브라우저 FileReader만(서버 전송 0B) | `/og/chat.png` |
| `/watch/{id}.ics` | 매주 일요일 09:00 KST 반복 일정 + `VALARM` (RFC 5545) | — |
| `/category/{key}` · `/brand/{slug}` · `/status` | 카테고리 순위 · 브랜드 기록 · 데이터 출처·상태(주간 갱신·다음 갱신 D-n·기준선 스냅샷) | `/og/…png` |
| `/?state=empty\|slow\|error` | 빈 결과 · 0.45초 실제 지연 · SQLite 오류 배너 + 공개 시드 폴백 | `/og/state-{state}.png` |
| `/robots.txt` · `/sitemap.xml` · `/healthz` · `/static/…` | 색인 · 헬스체크 · `brand_dict.json`(464KB)·`sample-room.txt` | — |

## 상세 — 새 지표와 규칙 (모두 시드에서 계산, 하드코딩 수치 0)

- **원산지 포렌식 판정 1줄**: `실측 평균 대비 {배수}배 겹침` + `이 문장 A% (TOP3와 n/m곳 겹침) ÷ 실측 기준선 B% (이 질문 6표면 TOP3 겹침 평균)` (예: 샘플 1 → 9.1배, 66.7%(2/3곳) ÷ 7.3%). 질문을 특정할 수 없으면 전체(100질문) 기준선과 비교합니다. 기본 샘플 1은 측정 100/100답변에서 확인된 Naver AI Tab 고정 면책문 지문으로 **원산지 확정**이 찍히고, 기존 0–100 참고 지수는 첫 폴드 아래 접힌 `참고 지수 펼치기`로 이동했습니다. **복붙 판정이 아니라 겹침·지문 신호**이며 “지문 일치는 원산지 추정 신호이며 복붙 여부를 판정하지 않습니다” 문구를 유지합니다.
- **표면 지문 3단**: 1단 하드(면책문·`utm_source=openai`·naver.com 링크·“아래 정보를” 문형) → 확정 · 2단 복합 양식(표+주요 특징/고려 사항+합니다체 등 2종+) → 유력 · 3단 단일 표면 독점 브랜드(TOP3 이름의 69.0%가 한 표면에만) → 참고. 일상어(`다만`·`무난`)·이모지·굵은 글씨 단독은 지문으로 쓰지 않습니다.
- **AI 맹점**: 응답 원문에 단점·주의·아쉬·한계·부족 중 하나가 있는 답변 비율(단점 5.2% · 주의 6.2% · 합계 18.2%, 600답변)과 질문별 0/6 표면 맹점 질문 30/100. 0건일 때만 “내 예산·용도는 묻지 않은 추천입니다” 1줄.
- **출처 성격 태그**: 인용 도메인 옆에 `자사 플랫폼`(naver/google/youtube) · `순환 인용`(genrank.com) · `커뮤니티`(reddit·clien·a-ha) · `공식`(브랜드 도메인) · `리스트클`(제목에 best/top/추천/순위/비교, 43.8%) 중 1개.
- **기준선 핵심 수치(100질문·600응답)**: 6표면 1위 완전 합의 6.0%(6/100) · 4곳 이상 합의 24.0%(24/100) · 합의조차 없음 70.0%(70/100) · 공통 인용 도메인 0개 질문 99/100(99.0%) · TOP3 단일 표면 전용 69.0%(663/961) · TOP3 Jaccard 평균 24.3% · 인용 제목 리스트클 43.8%(402/917) · 상위 10개 도메인 점유 34.9%(도메인 432개) · blog.naver.com·youtube.com·genrank.com 11개 카테고리 전부 · TOP10 순위 변동 64.0%(64/100) · 1위 교체 6/10. **쌍별 일치율·`/matrix`·표면별 편향 수치는 UI에 노출하지 않습니다(내부 집계 전용).**
- **추천 유통기한 배지·후속 답장 대조 메모·경보 배지(독주·초박빙·문어발·질문 하나 독식)·단톡방 지표**는 v2 그대로 유지합니다. `/chat`은 로컬 파싱 0B, `.ics`·`robots`·`sitemap`·`?state=empty|slow|error` 유지.

## 상세 — 저장소 구조 · 테스트 · 한계

```
server/app.py        SSR 서버 (/ · /sleuth · /r/{id} · /baseline · /chat · /watch/{id}.ics · /og/*.png · sitemap)
server/sleuth.py     문장 포렌식 엔진 + v3 baseline_verdict·surface_fingerprint·blindspot_line·citation_character
server/render.py     감열지 영수증 렌더러 (v3 첫 폴드 · /baseline 전표 · /question 100 · 홈 3줄 · 검거함 diff)
server/chatroom.py   단톡방 .txt 레퍼런스 파서·분석기 (app.js 와 같은 규칙 — 테스트 검증용)
server/ics.py        RFC 5545 주간 재검거 .ics (VTIMEZONE Asia/Seoul · RRULE · VALARM)
server/og.py         1200×630 OG PNG (Pillow, 한글)
server/static/       style.css · app.js(검거함·재대조 diff·/chat 로컬 파싱) · brand_dict.json · sample-room.txt(가상)
collector/           collect.py(주간 수집 러너 · v3 --v3 100질문 확장) · genrank_client.py(키 격리·ETag·백오프·한도 로그) · schema.sql
collector/github-workflows/weekly-refresh.yml   ← GitHub 웹 UI로 .github/workflows/weekly-refresh.yml 에 커밋한 원본
common/              db.py(시드 부트스트랩·공개 테이블) · findings.py(v3 실측 집계) · weekcode.py(주차·D-day)
scripts/             build_public_seed.py · build_brand_dict.py · screenshots.py · demo_video.py · fetch_fonts.py
docs/refresh-log.md  주간 갱신 실행 기록 (Actions Run URL 포함) · docs/screenshots/ 실캡처 25장
seed/flips.seed.json 공개 응답·집계만(7.0MB) · tests/ test_sleuth · test_site · test_collector · test_v2 · test_v3
```

- **테스트**: `python3 -m unittest discover -s tests` — 총 **71개 통과**(v2 61개 + v3 10개: 실측 집계 일관성·홈 3줄·`/baseline` meta/og·`/question` 100개 동적 meta·3단 지문 확정/유력/미검출·배수 산술·AI 맹점 0/6 카운트·인용 성격 태그·검거함 `saved_week`/`brand_snapshot` diff·금지어/`<table>` 0). 네트워크 호출 없음(시드·임시 DB·로컬 mock HTTP).
- **알려진 한계**: (1) 주간 자동 갱신(`--with-s4`)은 일요일 대회 키 일 한도 100회 안에서 추적 5개 카테고리+overview 질문(≤50질문)만 갱신하므로, 100질문 기준선 전수 갱신은 평일 수동 `--v3 --only-questions`로 보충합니다. (2) 표면 지문은 규칙 기반(고정 문구·양식·단일 표면 독점 브랜드)이며 문장을 바꿔 쓴 경우 미검출로 남습니다. (3) 표면 지문·후속 답장 메모는 `question_results` 100질문·overview 6브랜드 범위에서만. (4) `/watch/{id}.ics` 알림은 기기 캘린더 기능이며 브라우저 Notification API는 쓰지 않음. (5) 무료 Render 인스턴스는 15분 유휴 후 슬립(첫 접속 콜드 스타트). (6) 순위·점수는 AI 답변에서 이름이 오른 정도이며 제품 품질·판매 순위가 아님.
- **쓴 도구**: 설계·교차검증 Muse(`muse.ai`) · Google Gemini(Neon) · Pickle / 구현·검증 Pickle. 데이터는 GenRank.com 공개 API v2 응답만 사용, 외부 JS·CSS·CDN 없음. 폰트 Noto Sans KR·Noto Serif KR(SIL Open Font License, `scripts/fetch_fonts.py`).

## 검증 로그 (라이브 `curl` 실측 — 2026-12-28 KST, 배포 후 갱신)

- `GET /` → `200` · `<title>복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임?</title>` · `og:image https://copypaste-sleuth.onrender.com/og/home.png` · `canonical https://copypaste-sleuth.onrender.com/` · `og:type website`
- `GET /baseline` → `200` · `<title>이번 주 감별 기준선 전표 — 복붙 감별소</title>` · `og:image …/og/baseline.png` · `canonical …/baseline` · `og:type website`
- `GET /question/cloud-storage-services-businesses-ko` → `200` · `<title>기업용으로 가장 좋은 클라우드 스토리지는? — 6표면 1위 4곳 분산 | 복붙 감별소</title>` · `og:image …/og/question-cloud-storage-services-businesses-ko.png` · `canonical …/question/cloud-storage-services-businesses-ko` (질문 100개 + overview 4개 = sitemap 104개, 전부 200)
- `GET /chat` → `200` · `<title>카톡 단톡방 통째 검거 — 브라우저에서만 처리 · 복붙 감별소</title>` · `og:image …/og/chat.png` · `canonical …/chat`
- `GET /status` → `200` · `<title>데이터 출처·상태 — 복붙 감별소</title>` · `og:image …/og/status.png` · `canonical …/status`
- `GET /sample/1` → `200` · `<title>샘플 1 · 지인 카톡 — 공유기·러닝화 추천 — 복붙 감별소</title>` · `og:image …/og/sample-1.png` · `canonical …/sample/1` · `og:type article`

- 구현 지점: `server/render.py:render_head()` (title·description·canonical·og:*/twitter:*/robots 전부 페이지 인자) · `server/app.py` 라우트별 `og_path` 분기 · `_state_meta_override()` · `og.py` 1200×630 PNG 생성.
- **Gemini(`Neon` + 사고 `높음`) 사후검증** (2026-12-28, 라이브 실캡처 4장 첨부): v2 60.2/80 대비 v3 예상 **69.5–72.0/80**(100점 환산 83.5–87.0), 지적 반영 후 **71.9–75.0/80**. 반영한 지적: ① 기본 샘플 1을 `지문 미검출` → **원산지 확정(Naver AI Tab 고정 면책문 100/100답변)**으로 교체 ② 참고 0–100 지수를 첫 폴드 아래 접힌 `<details>`로 이동 ③ 배수 산식 분자/분모 명시(`이 문장 66.7% (TOP3와 2/3곳 겹침) ÷ 실측 기준선 7.3%`) ④ AI 원문 발췌 질문을 판정 질문과 일치 ⑤ AI 맹점 문장을 결핍 주어로(`6개 AI 중 5곳이 … 한 마디도 안 꺼냄`) ⑥ 짧은 문장 `전체 보기` 숨김·상단 내비 `기준선` 링크·`/question` 평이화·검거 CTA. 남은 최우선 지적이던 저장소 Secret `GENRANK_API_KEY` 등록·Actions 수집 성공 1회는 2026-12-28 [Actions #6](https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314) 전 단계 성공(커밋 `3317814`)으로 해소.

출처: GenRank.com — 측정 주 2026-12-27 공개 API v2 응답. GenRank.com 순위는 AI 답변에서 이름이 오른 정도를 잰 것이며 제품의 품질이나 판매 순위가 아닙니다.
