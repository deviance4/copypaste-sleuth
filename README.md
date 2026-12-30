# 복붙 감별소 v5 — 친구가 카톡으로 보낸 그 추천, 어느 AI가 쓴 문장일까?

> **추천 문장의 원재료(AI들이 근거로 단 글)를 역추적해 감열지 영수증으로 찍는 출처 포렌식 웹앱.** 단문을 붙여넣으면 GenRank.com 공개 API v2의 **100질문·600답변(인용 3,109행)** 실측에서 ① **「근거 원재료」 성분표**(이 질문에 AI들이 근거로 단 글 35건 중 순위·추천글 17건(48.6%) · 네이버 계열 12건(34.3%) · 공공기관 0건 + 공개 문서 제목 예시 2~3개) ② 원산지 도장·실측 평균 대비 겹침 배수 ③ AI 맹점 1줄 ④ 「AI 맹점 채우기」 2턴 루프를 영수증 한 장으로 찍습니다. **600개 AI 응답에 달린 근거 출처 3,109건 중 37.2%(1,156건)가 '계급도·TOP·추천' 순위글, 26.6%(826건)가 네이버 계열, 공공기관은 0.3%(10건, 인용 0건 질문 90/100)뿐** — 예: 러닝화 입문 48.6% · 고양이 습식 48.4%. 복붙했다/안 했다를 단정하지 않고 지문·겹침 신호만 말합니다. GenRank.com 공모전 2027 개발 트랙 참가번호 `0847` · 측정 주 **2026-12-27**.
>
> **주간 자동 갱신 ● 활성**: `.github/workflows/weekly-refresh.yml` (일 02:00 KST, cron `0 17 * * 6`) · 저장소 Secret `GENRANK_API_KEY` 등록 완료 · 최근 실행 [Actions #6](https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314) **전 단계 성공** · **다음 2027-01-03(일) 02:00 KST (D-4)**

- 라이브: <https://copypaste-sleuth.onrender.com> (`/` · `/baseline` · `/chat` · `/status` · `/status#gallery` · `/question/running-shoes-beginners-ko`) · GitHub: <https://github.com/deviance4/copypaste-sleuth> · Render `main` 자동 배포 · 구 주소 <https://weekly-flip-radio.onrender.com> 는 같은 경로로 **301**
- 시연 영상 (YouTube 공개 · 1:12 · 1920×1080 · v2 시절 화면): <https://youtu.be/3toouM490FM> — 마감 전 재촬영 예정(`scripts/demo_video.py`)

## v5 실측 사양 (모바일 390×844@2x = 780×1688 PNG · 데스크톱 1440×900)

1. **첫 화면 390×844 실측**: 헤더 `78px` · h1 질문 1줄 `86~153px` + 행동 1줄 `추천 문장 붙여넣기 → AI가 근거로 단 글·맹점 영수증 3초`(하단 `179px`) · 입력창 top `195px`(높이 `96px`) · `검거하기` 48px 버튼 bottom `353px` · 샘플 칩 4개 bottom `433px` · **근거 원재료 티커** bottom `503px ≤ 560px`(37.2%·26.6%·0.3% + 예시 질문 인라인 링크 러닝화 입문 48.6%·고양이 습식 48.4%) → 첫 폴드는 티커에서 끝 · 가로 넘침 `0` · 44px 미만 터치 `0`
2. **영수증 첫 폴드 390×844 실측**: 원산지 도장·배수(`327~380px`) → **「근거 원재료」 성분표+제목 2~3개**(`382~530px`, 높이 `148px`) → AI 맹점 1줄(`533~570px`) → **다음 행동 3단(AI 맹점 채우기) bottom `830px ≤ 844px`** — ① AI가 빠뜨린 조건 되묻기 3줄 **복사 + [카톡으로 보내기]**(`navigator.share`, 미지원 시 클립보드 폴백) ② `[친구 답장 붙여넣기 — 맹점 보강 확인]` 클릭 시 펼침 ③ 자동 보관 · 일요일 재검거(`.ics`·보관 빼기). 겹침 배수 상세·감정 근거 3행은 접힌 `<details>`로 이동
3. **상태 안내**: 매칭 0건 영수증(안에 `[다시 붙여넣기]` 폼) · 빈 입력 `?state=empty` / `?state=slow`(0.45초 실제 지연) / `?state=error`(오류 배너 + 공개 시드 폴백) / 404·500·`/chat` 빈 파일 안내 — 실캡처 3장 · `/status#states`
4. **색·타이포**: 감열지 `#FBF8F1` · 잉크 `#161513` · 도장 `#C22B2B` · 형광펜 `#FFE27A` · Noto Serif KR 800(모바일 h1 27px) · Noto Sans KR 16px/1.62 · `word-break: keep-all` · `@media (max-width: 640px)` · `<table>` 0 · 그라데이션 0 · 외부 CDN 0
5. **기기 기능(외부 API 0)**: 되묻기 3줄 `navigator.share` 공유 시트(미지원/실패 시 클립보드 복사 폴백) · PWA `manifest.webmanifest`(`display: standalone` · `share_target` POST `/sleuth` · 아이콘 192·512 PNG · `theme_color #161513`) → 홈 화면에 추가하면 공유 시트로 받은 추천 문장을 바로 검거
6. **실캡처 26장** `docs/screenshots/` (모바일 13장 + 데스크톱 13장), 라이브 실캡처 6장은 `server/static/shots/` → `/status#gallery`. 재캡처 `python3 scripts/screenshots.py --url https://copypaste-sleuth.onrender.com` (실측값 `docs/v5-metrics.json`)
7. **테스트 102개 통과** (`python3 -m unittest discover -s tests`: v2 61 + v3 10 + v4 15 + v5 16) · JS 오류 0 · 가로 넘침 0 · 44px 미만 터치 0

| 모바일 390×844 첫 화면 — 질문 1줄+행동 1줄 → 입력 → 검거하기 → 샘플 → 근거 원재료 티커(≤560px) | 모바일 영수증 첫 폴드 — 도장 → 근거 원재료 성분표+제목 → 맹점 → 다음 행동 3단(≤844px) |
|---|---|
| ![모바일 첫 화면 390×844](docs/screenshots/mobile-00-home-first-fold.png) | ![모바일 영수증 첫 폴드 390×844](docs/screenshots/mobile-03-receipt-top.png) |

| 친구 답장 맹점 보강 확인 — 단점·가격·취향·용도 있음/없음(사실만) | 매칭 0건 빈 결과 — 샘플로 보기 + 바로 입력하는 다시 붙여넣기 |
|---|---|
| ![친구 답장 맹점 보강 확인](docs/screenshots/mobile-04-reply-check.png) | ![매칭 0건 빈 결과](docs/screenshots/mobile-06-empty-match.png) |

## 3줄 실행

```bash
python3 server/app.py --port 8787              # → http://127.0.0.1:8787/ · /baseline · /chat · /status · /?state=empty|slow|error
python3 -m unittest discover -s tests          # 전체 102개(네트워크 호출 없음 — 시드·임시 DB·로컬 mock HTTP)
python3 collector/collect.py --print-plan --v3 --only-questions   # 수집 계획 출력 (호출 0회)
```

## 쓴 GenRank.com API v2 경로 (전부 `Authorization: Bearer $GENRANK_API_KEY`)

| 엔드포인트 | 쓰임 | 시드 양 |
|---|---|---|
| `GET /api/v2/runs?language=ko&weeks=2` | 주간 측정 완료 주 확인(갱신 게이트) | 4주 |
| `GET /api/v2/categories?language=ko&limit=1000` | 카테고리 657개 + 상위 3(`leaders_json`) | 635개 TOP3 |
| `GET /api/v2/categories/{key}/rankings?language=ko&limit=10` | 추적 10개 카테고리 TOP10 + `previous_rank` → 유통기한·1위 교체 | 100행 |
| `GET /api/v2/entities/{id}/overview?language=ko` | 질문별 4주 언급률·6표면·함께 언급·4주 추이 | 브랜드 6개 |
| `GET /api/v2/categories/{key}/questions?language=ko&limit=200` | v3 추적 11개 카테고리 활성 질문 후보 | 질문 100개 |
| `GET /api/v2/questions/results?slugs=…&language=ko` | 실제 AI 답변 원문(`response_text`)·인용 — 반환 질문 수만큼 한도 차감 | **100질문 × 6표면 = 600응답** (2026-12-27) |
| `GET /api/v2/categories/{key}/citations?language=ko&limit=50&urls=3` | 카테고리별 인용 도메인·표면별 `by_model`·`answers`·`types` | 카테고리 11개 |
| `GET /api/v2/categories/{key}/matrix?language=ko&limit=50` | 4주 표면별 mentions/trials — **내부 집계 전용(화면 비노출)** | 11개 카테고리 |
| `GET /api/v2/sources?language=ko&limit=100` · `GET /api/v2/models?language=ko` | 인덱스 전체 인용 통계·패널 가중치 — **내부 집계 전용(비교표 비노출)** | 각 1회 |

- **키 격리**: `GENRANK_API_KEY`는 `collector/genrank_client.py`만 환경변수로 읽습니다. `server/`·`server/static/*`·`seed/flips.seed.json`·`brand_dict.json`·README·화면에 키·이메일·전화번호 0건(`scripts/build_public_seed.py`·`scripts/build_brand_dict.py` 누출 스캔). 웹 서버는 요청 시 GenRank.com API를 호출하지 않습니다(API 호출 0회).
- **v4 집계도 로컬 재계산(0콜)**: `common/findings.py`가 `empirical_baselines`에 질문별 조건어 카운트 `cond_blind_n`·`cond_price_n`·`cond_taste_n`·`cond_use_n`(같은 규칙: 단점·주의·아쉬·한계·부족 / 가격 / 취향 / 용도)과 `findings_snapshot`에 `top1_all_different_count`(14)·`top1_all_different_rate`(0.14)를 추가합니다. 화면의 모든 수치는 하드코딩 0 — 이 테이블에서 렌더합니다.

## 주간 자동 갱신 (매주 일요일 02:00 KST = `cron: '0 17 * * 6'` UTC)

`.github/workflows/weekly-refresh.yml` → `collector/collect.py --with-s4 --refresh-log` → `scripts/build_public_seed.py` → `scripts/build_brand_dict.py` → 변경 시 커밋·푸시(시드·brand_dict·`docs/refresh-log.md`) → Render Auto-Deploy. 2026-12-28 10:48 KST [Actions #6](https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314)(`workflow_dispatch`, `force=true`)이 **전 단계 성공** — 테스트 71개 통과 → 수집기 36회 호출(S4 45질문·응답 263개, `findings_snapshot` 재계산 100질문·600응답) → 커밋 `3317814` 푸시 → Render Auto-Deploy. **다음 자동 갱신: 2027-01-03(일) 02:00 KST (D-5)** — 푸터·영수증·`/status`에 오늘 날짜(KST) 기준으로 동적 계산해 표시하고, 영수증·`/status`에 워크플로 파일·Actions #6·`docs/refresh-log.md` 클릭 링크를 붙입니다. 실행 이력: [`docs/refresh-log.md`](docs/refresh-log.md).

## v5 새 기능 (S1~S7, 2턴 루프 동결)

1. **S1 원재료 집계 (인용 행 분모 통일)** — `common/findings.py`가 `question_results.citations` 를 인용 행 단위로 세어 `findings_snapshot` 에 `cit_rows_total`(3,109) · `cit_rows_listicle`(1,156, 37.2%) · `cit_rows_naver`(826, 26.6%) · `cit_rows_public`(10, 0.3%) · `cit_rows_public_zero_q`(90/100) · `cit_rows_listicle_half_q`(15/100) · `cit_rows_domain_count`(980) · `cit_rows_examples` 를 저장합니다. 질문별 `Index.citation_mix[slug] = {n, listicle, naver, public, titles[]}` 는 제목 정규화(`html.unescape` → 제어문자 제거 → 공백 → @handle 제거 → 45자 말줄임, 빈 제목·도메인뿐 제목 제외) 후 순위·추천형 제목 우선 최대 3개. 기존 `listcle_*`(402/917, 43.8%)는 고유 URL 분모라 `/baseline` 각주 전용으로 유지.
2. **S2 M1 「근거 원재료」 성분표** — 영수증 첫 폴드 상단(도장·판정 바로 아래): `근거 원재료 · 이 질문에 AI들이 근거로 단 글 31건 중 순위·추천글 16건(51.6%) · 네이버 계열 7건(22.6%) · 공공기관 0건` + `AI 응답에 참고 출처로 달린 공개 문서 제목 예시` 2~3개(제목만·작성자 0·도메인 병기) + `[질문 기준선 →]` + 경계 고지 1줄. 매칭 질문이 없거나 인용 0건이면 블록 숨김. 겹침 배수 상세·감정 근거 3행은 접힌 `<details>`로 내려 `.next-loop` bottom **830px ≤ 844px** 유지.
3. **S3 M7 카피 전면 교체 + 강등** — 홈 `hook-action`(추천 문장 붙여넣기 → AI가 근거로 단 글·맹점 영수증 3초)·`fact-ticker`(3,109건 중 37.2%·26.6%·0.3%(10건) + 예시 질문 인라인 링크 러닝화 입문 48.6%·고양이 습식 48.4%)·기준선 3줄과 홈 meta description 을 원재료 수치로 바꿨니다. 영수증 `합의 실측` 행은 `근거 기준선`(AI 응답 인용 3,109건 중 순위·추천글 37.2% · 네이버 계열 26.6% · 공공기관 0.3%(10건))으로 교체, 99/100·14/100·30/100·`성립하지 않습니다`는 `/baseline` 「참고: AI 간 비교 지표」로 강등.
4. **S4 검거함 개인 기준선 (localStorage만)** — 검거함 상단 한 곳: N<3이면 `내 검거함 {N}건 · 기준선까지 {3-N}건 남음 — 받은 추천을 검거할수록 내 기준선이 자랍니다.`, N≥3이면 `내 검거함 N건 · AI 지문 확정/유력 K건(%) · 가장 자주 온 브랜드: X n번 · 답장 보강 확인 R건`. `vault_payload` 에 `origin_tier`·`origin_confidence`·`reply_checked` 를 추가, 서버 전송 0.
5. **S5 기기 기능 2종** — 되묻기 3줄 옆 `[카톡으로 보내기]`(`navigator.share`, 취소/미지원/실패 시 클립보드 복사 폴백 + 토스트) · PWA `server/static/manifest.webmanifest`(`display: standalone` · `share_target` POST `/sleuth` · 아이콘 192·512 PNG · `theme_color #161513`), `render_head` 에 `<link rel="manifest">`, `.webmanifest` MIME `application/manifest+json`. `POST /sleuth` 는 `text` 가 없으면 공유 시트의 `url` 을 받아 검거합니다.
6. **S6 `/question` 100 · `/chat` · `/baseline`** — 질문 페이지 100개 모두 「근거 원재료」 성분표+제목(고유 title·description·og:image·canonical 유지, 표면·맹점 실측은 접힌 참고 절), `/chat` 에 전체 원재료 한 줄(SSR + 로컬 영수증), `/baseline` 맨 앞에 「AI 추천의 원재료」 절(37.2·26.6·0.3% + 질문별 실측 예 + 분류 기준 주석 + 고유 URL 917건 기준 43.8% 각주) + 기존 AI 간 비교 지표는 「참고: AI 간 비교 지표」로 제목 강등.
7. **S7 검증·증빙·제출문** — 금지어/가드레일 테스트 포함 **테스트 102개 통과**(v5 16개: 인용행 불변식·제목 정규화·escape·금지어·manifest/아이콘/MIME·share 폴백·검거함 기준선·/question 100·/chat·/baseline·하드코딩 0) · 라이브 실캡처 26장·`docs/v5-metrics.json` · `scratch/submit_v5/desc.txt`(≤2,000자)·`ai_tools_v5.txt`(≤500자).

> v4의 「AI 맹점 채우기」 2턴 루프(맞춤 되묻기 3줄 → 친구 답장 맹점 보강 확인 → 자동 보관·일요일 재검거)는 v5에서 **동결** 했습니다.

## 상세 — 화면과 주소

| 주소 | 내용 | head / OG |
|---|---|---|
| `/` | h1 질문 1줄+행동 1줄 → 입력 → 샘플 3종+단톡방 → 근거 원재료 티커 → 내 검거함(hidden, 개인 기준선) → 샘플 영수증 3장 → 기준선 핵심 3줄 → 모드 탭 → how | `/og/home.png` |
| `POST /sleuth` | 문장(≤600자) → 303 `/r/{zlib+base64url 무상태 ID}` · `mode=reply&parent=` → 303 `/r/{답장}?parent={원문}` · `text` 없고 `url` 있으면 공유 시트 url 로 검거 | — |
| `/r/{id}` · `/sample/{1·2·3}` | 원산지 감정 전표: 메타 → 형광펜 원문 → 도장·배수·GenRank 링크 → **「근거 원재료」 성분표+제목** → AI 맹점 → **다음 행동 3단** → 접힌 감정 근거 3행 → 접힌 참고 지수·배수 상세 → AI 답변 원문 → 적출 브랜드 → 순위 대조 → 지문 상세 → 경보 배지 → 바로 할 일(맞춤 되묻기 3줄·공유·대안·보관·`.ics`·후속 메모) → 접힌 판정 기준 | `/og/receipt-{id}.png` · `/og/sample-{n}.png` |
| `/r/{답장}?parent={원문}` | 친구 답장 맹점 보강 확인 블록 + 답장 문장 영수증(브랜드 0건이어도 확인 블록 유지) | `/og/receipt-{id}.png` |
| `/baseline` | 「AI 추천의 원재료」(인용 행 3,109건 기준 37.2%·26.6%·0.3% + 질문별 실측 예 + 분류 기준 주석 + 고유 URL 917건 기준 43.8% 각주) → 「참고: AI 간 비교 지표」(①~⑨ 99/100·14/100 등) + 산식, 표·차트 없음 | `/og/baseline.png` |
| `/question/{slug}` | 「근거 원재료」 성분표+제목(본문 전면) + 접힌 실측 기준선(1위 합의·TOP3 겹침·인용 도메인·AI 맹점·조건 언급) — 100개 질문 고유 title 유지 | `/og/question-{slug}.png` |
| `/chat` | 카톡 단톡방 `.txt` 로컬 검거 — 브라우저 FileReader만(서버 전송 0B) + 전체 원재료 한 줄 | `/og/chat.png` |
| `/watch/{id}.ics` | 매주 일요일 09:00 KST 반복 일정 + `VALARM` (RFC 5545) | — |
| `/status` | 데이터 출처·상태: 주간 자동 갱신 링크 · API 경로 · 상태 안내(`#states`) · 실캡처(`#gallery`) · 상태 재현 링크 | `/og/status.png` |
| `/?state=empty\|slow\|error` | 빈 결과 · 0.45초 실제 지연 · SQLite 오류 배너 + 공개 시드 폴백 | `/og/state-{state}.png` |
| `/robots.txt` · `/sitemap.xml` · `/healthz` · `/static/…` | 색인 · 헬스체크 · `shots/` 실캡처 · `manifest.webmanifest` · `icon-192/512.png` · `brand_dict.json` · `sample-room.txt` | — |

## 상세 — 지표와 규칙 (모두 시드에서 계산, 하드코딩 수치 0)

- **근거 원재료(인용 행 3,109건 분모 하나)**: 100질문×6표면=600답변의 인용 행 3,109건 중 **순위·추천 글 제목 1,156건(37.2%)** — 제목에 `best·top·추천·순위·비교` 포함(대소문자 무시), 100개 질문 모두 1건 이상·질문 15/100은 절반 이상 · **네이버 계열 826건(26.6%)** — domain에 naver.com · **공공기관 10건(0.3%)** — citation type public, 인용 0건 질문 90/100 · 고유 도메인 980개. 예: 러닝 입문자에게 좋은 러닝화는? 35건 중 17건(48.6%) · 기호성 제일 좋은 고양이 습식 사료 추천해 줘 31건 중 15건(48.4%). 분류는 기계적 고정 규칙이며 가치판단 없음. **고유 URL 917건 기준 리스트클 402건(43.8%)은 분모가 다른 각주로 `/baseline` 에만** 적습니다.
- **원산지 포렌식 판정 1줄**: `실측 평균 대비 {배수}배 겹침` + `이 문장 A% (TOP3와 n/m곳 겹침) ÷ 실측 기준선 B% (이 질문 6표면 TOP3 겹침 평균)` (예: 샘플 1 → 9.1배, 66.7%(2/3곳) ÷ 7.3%). 지문 일치는 원산지 추정 신호이며 복붙 여부를 판정하지 않습니다.
- **표면 지문 3단**: 하드(고정 면책문 100/100 · `utm_source=openai` 94/100 · naver.com 링크 89/100 · “아래 정보를” 25/100) → 확정 · 복합 양식 → 유력 · 단일 표면 독점 브랜드 → 참고. 지문 일치 시 표면 하나만 적습니다(비교표 0).
- **AI 맹점·조건어 카운트**: 단점·주의·아쉬·한계·부족 18.2%(109/600) · 0/6표면 맹점 질문 30/100 · 가격 38.8% · 용도 28.0% · 취향 21.2%. 질문별 `cond_blind_n`·`cond_price_n`·`cond_taste_n`·`cond_use_n`가 되묻기 3줄과 답장 판독의 기준입니다. 카운트는 “이 질문 6개 AI 답변 · 측정 주 2026-12-27” 출처를 함께 표기하고, 단독 판정·점수화에 쓰지 않습니다.
- **참고 지표(/baseline 「참고: AI 간 비교 지표」 — v4까지 전면에 쓰던 수치, 전면에서는 제고)**: 6표면 1위 완전 합의 6.0%(6/100) · 4곳 이상 합의 24.0% · 합의조차 없음 70% · 공통 인용 도메인 0개 질문 99/100 · 1위 제각작 질문 14/100 · TOP3 단일 표면 전용 69.0%(663/961) · TOP3 Jaccard 평균 24.3% · 고유 URL 기준 리스트클 43.8%(402/917) · 상위 10개 도메인 점유 34.9%(도메인 432개) · TOP10 주간 변동 64%(64/100)·1위 교체 6/10 · **쌍별 일치율·`/matrix`·표면별 편향 수치는 UI에 노출하지 않습니다(내부 집계 전용).**
- **자동 보관·개인 기준선**: `/r/`·답장 확인 영수증을 열면 이 기기 `localStorage`(`cps_sleuth_vault_v1`)에 자동 저장(최대 50건). `vault_payload` 에 `origin_tier`·`origin_confidence`·`reply_checked` 가 들어가고, 검거함 상단 기준선은 N·확정/유력 K건(%)·최다 브랜드 n번·답장 보강 R건을 localStorage만으로 계산합니다(서버 전송 0). 샘플 영수증(`/sample/1~3`, 홈 미리보기)은 자동 보관 제외.

## 상세 — 저장소 구조 · 테스트 · 한계

```
server/app.py        SSR 서버 (/ · /sleuth(reply·share_target url 폴백) · /r/{id}[?parent] · /baseline · /chat · /watch/{id}.ics · /og/*.png · /static(manifest·icons·shots))
server/sleuth.py     문장 포렌식 엔진 + Index.citation_mix(질문별 원재료)·origin_mix · vault_payload(원산지 등급·답장 보강)
server/render.py     감열지 영수증 렌더러 (v5 origin-mix 성분표·접힌 ledger·/baseline 원재료 절·/question 원재료 전면·manifest 링크)
server/static/       style.css · app.js(검거함 기준선·share 폴백·/chat 로컬 파싱) · manifest.webmanifest · icon-192/512.png · brand_dict.json(material 포함) · sample-room.txt · shots/ 6장
collector/           collect.py · genrank_client.py(키 격리·ETag·백오프·한도 로그) · schema.sql(cond_* 4열 추가)
common/              db.py(시드 부트스트랩·컬럼 마이그레이션) · findings.py(v5 cit_rows_*·citation_mix_for·normalize_title) · weekcode.py
scripts/             build_public_seed.py · build_brand_dict.py · make_icons.py · screenshots.py(v5 실측 JSON) · demo_video.py · fetch_fonts.py
docs/                refresh-log.md · v5-metrics.json · screenshots/ 실캡처 26장
seed/flips.seed.json 공개 응답·집계만 · tests/ test_sleuth · test_site · test_collector · test_v2 · test_v3 · test_v4 · test_v5
```

- **테스트**: `python3 -m unittest discover -s tests` — 총 **102개 통과**(v2 61 + v3 10 + v4 15 + v5 16: 인용행 불변식·질문별 citation_mix 불변식·제목 정규화/escape·M1 첫 폴드 순서/숨김·홈 카피·전면 AI 비교 지표 제거·/question 100·/chat·/baseline·검거함 payload/JS 계약·manifest/아이콘/head/MIME·share 폴백·share_target url 폴백·금지어 0). 네트워크 호출 없음(시드·임시 DB·로컬 mock HTTP).
- **알려진 한계**: (1) 주간 자동 갱신(`--with-s4`)은 일요일 대회 키 일 한도 100회 안에서 추적 5개 카테고리+overview 질문(≤50질문)만 갱신하므로, 100질문 기준선 전수 갱신은 평일 수동 `--v3 --only-questions`로 보충합니다. (2) 표면 지문은 규칙 기반이며 문장을 바꿔 쓴 경우 미검출로 남습니다. (3) 조건어 카운트는 응답 원문의 단어 포함 여부(가격·취향·용도·단점류)로만 셉니다. (4) 무료 Render는 15분 유휴 후 슬립(첫 접속 콜드 스타트). (5) 순위·점수는 AI 답변에서 이름이 오른 정도이며 제품 품질·판매 순위가 아님.
- **쓴 도구**: 설계·교차검증 Muse(`muse.ai`) · Google Gemini(Neon) · Pickle / 구현·검증 Pickle. 데이터는 GenRank.com 공개 API v2 응답만 사용, 외부 JS·CSS·CDN 없음. 폰트 Noto Sans KR·Noto Serif KR(SIL Open Font License).

## 검증 로그 (라이브 `curl` 실측 — 2026-12-30 KST, 커밋 `34eeaf1` 배포 후)

- `GET /` → `200` · `<title>복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임?</title>` · `og:image https://copypaste-sleuth.onrender.com/og/home.png` · `canonical https://copypaste-sleuth.onrender.com/` · 첫 폴드 `fact-ticker`에 `3,109건`·`37.2%`·`26.6%`·`0.3%(10건)` + 예시 질문 인라인 링크(러닝화 입문 48.6% · 고양이 습식 48.4%) · meta description 첫머리 `600개 AI 응답에 달린 근거 출처 3,109건 중 37.2%` · 99/100·14/100·30/100·43.8 0
- `GET /baseline` → `200` · `<title>이번 주 감별 기준선 전표 — 복붙 감별소</title>` · 「AI 추천의 원재료」 절(3,109건 · 37.2%(1,156) · 26.6%(826) · 0.3%(10/3,109) · 90/100 · 질문별 실측 예 17/35 48.6%·15/31 48.4% · 고유 URL 917건 기준 43.8% 각주) → 「참고: AI 간 비교 지표」(99/100·14/100 포함 ①~⑨)
- `GET /status` → `200` · `<title>데이터 출처·상태 — 복붙 감별소</title>` · `#states`·`#gallery`·Actions #6 링크 · v5 원재료 집계·기기 기능 절 · `/static/shots/*.png` 200 image/png · 43.8 0
- `GET /chat` → `200` · `<title>카톡 단톡방 통째 검거 — 브라우저에서만 처리 · 복붙 감별소</title>` · AI 추천의 원재료 한 줄(3,109건·37.2%·26.6%·0.3%(10건)) · `canonical …/chat`
- `GET /sample/1` → `200` · `<title>샘플 1 · 지인 카톡 — 공유기·러닝화 추천 — 복붙 감별소</title>` · 첫 폴드 도장(`327~380px`) → 「근거 원재료」 성분표(`382~530px`: 31건 중 순위·추천글 16건(51.6%)·네이버 계열 7건(22.6%)·공공기관 0건 + 제목 3개) → AI 맹점(`533~570px`) → `next-loop` 3단 bottom `830px ≤ 844px` · `[카톡으로 보내기]` 공유 버튼 + 폴백 토스트
- `GET /question/running-shoes-beginners-ko` → `200` · `<title>러닝 입문자에게 좋은 러닝화는? — 6표면 1위 6곳 분산 | 복붙 감별소</title>` · `og:image …/og/question-running-shoes-beginners-ko.png` · `canonical …/question/running-shoes-beginners-ko` · 본문 전면 「근거 원재료」 35건 중 17건(48.6%) · 네이버 12건(34.3%) · 공공기관 0건 + 제목 예시, 실측 기준선은 접힌 `q-baseline`
- `GET /question/gaming-best-general` → `200` · `<title>요즘 재밌는 게임 추천해 줘 — 6표면 1위 6곳 분산 | 복붙 감별소</title>`
- 질문 페이지 **100/100 고유 title·description·og:image·canonical** (중복 0) · 100/100 에 원재료 수치 · `sitemap.xml` 755 URL 유지(질문 104)
- `GET /static/manifest.webmanifest` → `200 application/manifest+json; charset=utf-8` (name 복붙 감별소 · start_url / · display standalone · theme_color #161513 · share_target POST /sleuth · icons 192x192·512x512) · `GET /static/icon-192.png`·`/static/icon-512.png` → `200 image/png` (192×192·512×512)
- **라이브 실캡처 26장 갱신**(2026-12-30 `--url https://copypaste-sleuth.onrender.com`) — 모바일 390×844 실측: 입력창 top 195 · 검거하기 bottom 353 · 샘플 칩 bottom 433 · 티커 bottom **503 ≤ 560** · 영수증 원재료 382~530 · next-loop bottom **830 ≤ 844** · 가로 넘침 0 · 44px 미만 터치 0 · JS 오류 0 · 검거함 기준선 1건 문구(`내 검거함 1건 · 기준선까지 2건 남음 — …`) · 실측 JSON `docs/v5-metrics.json`
- `POST /sleuth` 샘플 1 → `303 /r/{id}` → `200` · `data-auto-vault`(origin_tier=hard · reply_checked=false) · `다음 행동 — AI 맹점 채우기` · `이 질문 6개 AI 중 단점 1/6 · 가격 5/6 · 취향 0/6 · 용도 4/6`
- `POST /sleuth` (`mode=reply&parent={id}`, 친구 답장) → `303 /r/{reply}?parent={id}` → `200` · “친구 답장 맹점 보강 확인” · “사실만 판독하며 복붙·이어붙임을 단정하지 않습니다.” · `data-auto-vault` reply_checked=true
- `POST /sleuth` (`text` 없이 `url` 만 — PWA share_target) → `303 /r/{url}` · 빈 입력 → `/?state=empty`
- `GET /?state=empty|slow|error` → `200` · `GET /r/{매칭0건}` → `200` `[다시 붙여넣기]` 폼 · `GET /r/!!bad!!` → `404`
- 구현 지점: `common/findings.py:citation_mix_for()·normalize_title()·compute()`(cit_rows_*) · `server/sleuth.py:Index.citation_mix·analyze(origin_mix)·vault_payload(origin_tier·reply_checked)` · `server/render.py:_origin_mix_html()·_v3_top_block()·home_body()·question_body()·baseline_body()·chat_page_body()·_next_loop_html()` · `server/app.py:MIME(.webmanifest)·_home/_baseline/_chat desc·do_POST url 폴백` · `server/static/app.js:vaultBaseline()·baselineText()·[data-share]` · `scripts/make_icons.py`.
- **제출 초안 v5**: `scratch/submit_v5/desc_v5.txt`(1,972자 ≤ 2,000) · `ai_tools_v5.txt`(402자 ≤ 500) — 2026-12-31 00:05 KST 재제출용.

출처: GenRank.com — 측정 주 2026-12-27 공개 API v2 응답. GenRank.com 순위는 AI 답변에서 이름이 오른 정도를 잰 것이며 제품의 품질이나 판매 순위가 아닙니다.
