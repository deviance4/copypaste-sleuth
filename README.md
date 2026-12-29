# 복붙 감별소 v4 — 친구가 카톡으로 보낸 그 추천, 어느 AI가 쓴 문장일까?

> **문장 1건의 원산지 포렌식 영수증 + 「AI 맹점 채우기」 2턴 팩트체크.** 추천 문장을 붙여넣으면 GenRank.com 공개 API v2의 **100질문·600답변 실측 기준선**과 3단 표면 지문으로 ① 원산지 도장(확정/유력/참고/미검출) ② 실측 평균 대비 겹침 배수 ③ AI 맹점 1줄 ④ 다음 행동 3단 루프를 감열지 영수증 한 장으로 찍습니다. **같은 질문에 6개 AI가 겹쳐 인용한 출처는 99/100 질문에서 0곳 — 'AI가 다 추천한다'는 말은 실측상 성립하지 않습니다**(1위가 6개 다 다른 질문 14/100 · 단점을 한 곳도 안 꺼낸 질문 30/100). 복붙했다/안 했다를 단정하지 않고 지문·겹침 신호만 말합니다. GenRank.com 공모전 2027 개발 트랙 참가번호 `0847` · 측정 주 **2026-12-27**.
>
> **주간 자동 갱신 ● 활성**: `.github/workflows/weekly-refresh.yml` (일 02:00 KST, cron `0 17 * * 6`) · 저장소 Secret `GENRANK_API_KEY` 등록 완료 · 최근 실행 [Actions #6](https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314) `workflow_dispatch`(`force=true`) **전 단계 성공**(테스트 통과 · 수집 36회 호출 · 커밋 `3317814` 푸시 → Render 자동 배포) · **다음 2027-01-03(일) 02:00 KST (D-5)**

- 라이브: <https://copypaste-sleuth.onrender.com> (`/` · `/baseline` · `/chat` · `/status` · `/status#gallery`) · GitHub: <https://github.com/deviance4/copypaste-sleuth> · Render `main` 자동 배포 · 구 주소 <https://weekly-flip-radio.onrender.com> 는 같은 경로로 **301**
- 시연 영상 (YouTube 공개 · 1:12 · 1920×1080 · v2 시절 화면): <https://youtu.be/3toouM490FM> — 마감 전 재촬영 예정(`scripts/demo_video.py`)

## v4 실측 사양 (모바일 390×844@2x = 780×1688 PNG · 데스크톱 1440×900)

1. **첫 화면 390×844 실측**: 헤더 `78px` · h1 질문 1줄 `86~153px`(67px) + 행동 1줄 `추천 문장 붙여넣기 → AI 출처·맹점 영수증 3초`(하단 `179px`) · 입력창 top `195px`(높이 `96px`) · `검거하기` 48px 버튼 bottom `353px` · 샘플 칩 4개 bottom `433px` · 통념 반박 티커 bottom `503px` → **첫 폴드는 티커에서 끝**(설명 문단 0 · kicker 0 · 모드 탭은 하단 이동) · 가로 넘침 `0` · 44px 미만 터치 `0`
2. **영수증 첫 폴드 390×844 실측**: 원산지 도장·배수(`325~397px`) → AI 맹점 1줄 → 근거 3행 → **다음 행동 3단(AI 맹점 채우기) bottom `824px ≤ 844px`** — ① AI가 빠뜨린 조건 되묻기 3줄 복사(주 버튼 48px) ② `[친구 답장 붙여넣기 — 맹점 보강 확인]` 클릭 시 펼침 ③ 자동 보관 · 일요일 재검거(`.ics`·보관 빼기)
3. **상태 안내**: 매칭 0건 영수증(안에 `[다시 붙여넣기]` 폼) · 빈 입력 `?state=empty` “빈 결과 상태…” / `?state=slow` “지연 안내 — 응답이 400ms를 넘어 저장본…”(0.45초 실제 지연) / `?state=error` “오류 배너 · SQLite 폴백 … 공개 시드로 만든 폴백 저장본” / 404·500·`/chat` 빈 파일 안내 — 실캡처 3장 · `/status#states`
4. **색·타이포**: 감열지 `#FBF8F1` · 잉크 `#161513` · 도장 `#C22B2B` · 형광펜 `#FFE27A` · Noto Serif KR 800(모바일 h1 27px) · Noto Sans KR 16px/1.62 · `word-break: keep-all` · `@media (max-width: 640px)` · `<table>` 0 · 그라데이션 0 · 외부 CDN 0
5. **실캡처 26장** `docs/screenshots/` (모바일 13장 + 데스크톱 13장), 라이브 실캡처 6장은 `server/static/shots/` → `/status#gallery`. 재캡처 `python3 scripts/screenshots.py --url https://copypaste-sleuth.onrender.com` (실측값 `docs/v4-metrics.json`)
6. **테스트 86개 통과** (`python3 -m unittest discover -s tests`: v2 61 + v3 10 + v4 15) · JS 오류 0 · 가로 넘침 0 · 44px 미만 터치 0

| 모바일 390×844 첫 화면 — 설명 0, 질문 1줄+행동 1줄 → 입력 → 검거하기 → 샘플 → 티커 | 모바일 영수증 첫 폴드 — 도장·배수 → 맹점 → 근거 3행 → 다음 행동 3단(≤844px) |
|---|---|
| ![모바일 첫 화면 390×844](docs/screenshots/mobile-00-home-first-fold.png) | ![모바일 영수증 첫 폴드 390×844](docs/screenshots/mobile-03-receipt-top.png) |

| 친구 답장 맹점 보강 확인 — 단점·가격·취향·용도 있음/없음(사실만) | 매칭 0건 빈 결과 — 샘플로 보기 + 바로 입력하는 다시 붙여넣기 |
|---|---|
| ![친구 답장 맹점 보강 확인](docs/screenshots/mobile-04-reply-check.png) | ![매칭 0건 빈 결과](docs/screenshots/mobile-06-empty-match.png) |

## 3줄 실행

```bash
python3 server/app.py --port 8787              # → http://127.0.0.1:8787/ · /baseline · /chat · /status · /?state=empty|slow|error
python3 -m unittest discover -s tests          # 전체 86개(네트워크 호출 없음 — 시드·임시 DB·로컬 mock HTTP)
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

## v4 새 기능 (S1~S7)

1. **S1 행동 우선 첫 화면** — 첫 폴드에서 `hook-kicker`·`hook-sub` 2문장·모드 탭을 제거/하단 이동. 질문 h1 1줄 + 행동·출력 1줄 `추천 문장 붙여넣기 → AI 출처·맹점 영수증 3초` → 입력창 96px → `검거하기` 48px → 샘플 4칩 → 통념 반박 티커(≤560px). 카톡 .txt 모드 탭은 샘플 영수증 아래로 이동, 설명 문구는 `how`·`/baseline` 첫머리로 이동.
2. **S2 「AI 맹점 채우기」 2턴 루프** — 영수증 첫 폴드 하단 `다음 행동` 3단: ① 매칭 질문의 조건어 실측 카운트(예: 단점 1/6·가격 5/6·취향 0/6·용도 4/6)로 맞춤 되묻기 3줄 복사 → ② `[친구 답장 붙여넣기 — 맹점 보강 확인]`(클릭 시 펼침) → `POST /sleuth mode=reply&parent={원문}` → `/r/{답장}?parent={원문}`에서 **사실만** 나란히: 답장 단점·주의/가격·예산/취향/용도 있음·없음 + 이 질문 AI 6표면 카운트 + 답장 원산지 지문(있으면) · 고정 문구 “사실만 판독하며 복붙·이어붙임을 단정하지 않습니다.” → ③ `/r/` 영수증은 열면 이 기기 검거함(localStorage)에 **자동 보관**(샘플 제외 · [보관 빼기] · 서버 전송 0) + 일요일 재검거 `.ics`·주간 diff.
3. **S3 새 사실 박기(역풍 0)** — 홈 티커·영수증 `합의 실측` 행·`/baseline` 상단 2행에 “6개 AI 인용 출처 0겹침 질문 99/100 · 1위 제각각 질문 14/100(대표 질문 제목만: 요즘 재밌는 게임 추천해 줘 / 러닝 입문자에게 좋은 러닝화는?) · 단점 0건 맹점 질문 30/100”. 1위 브랜드 6개 나열·표·쌍별 일치율 0.
4. **S4 빈 결과·실패 안내 동선** — 매칭 0건 `/r/` 본문에 바로 입력하는 `[다시 붙여넣기]` 폼(`POST /sleuth`), `/?state=empty|slow|error` 배너, `/status#states` 절 + 실캡처 3장, 404·500·`/chat` 빈 파일 안내.
5. **S5 디자인·모바일 증빙** — 라이브 재캡처 26장(모바일 780×1688 PNG 13장 + 데스크톱 1440×900 13장), README 상단 px 실측 6줄 + 캡처 4장, `/status#gallery` 정적 이미지 절(`/static/shots/` 6장).
6. **S6 GenRank 연결·검색 노출** — 영수증 첫 폴드 수치 옆 `이 질문 실측 기준선 →` + `GenRank.com ↗`(+카테고리 Link) 클릭 링크, 영수증 푸터·`/status`에 `weekly-refresh.yml`·Actions #6·`refresh-log` 링크, `/question/{slug}` 100개 각각 고유 `title`·`description`·`og:image`·`canonical`(100/100, sitemap 755 URL 중 질문 104).
7. **S7 제출 초안** — `scratch/submit_v4/{desc.txt, ai.txt, 체크리스트.md}` (≤2,000자 / ≤500자).

## 상세 — 화면과 주소

| 주소 | 내용 | head / OG |
|---|---|---|
| `/` | h1 질문 1줄+행동 1줄 → 입력 → 샘플 3종+단톡방 → 통념 반박 티커 → 내 검거함(hidden) → 샘플 영수증 3장 → 기준선 핵심 3줄 → 모드 탭 → how | `/og/home.png` |
| `POST /sleuth` | 문장(≤600자) → 303 `/r/{zlib+base64url 무상태 ID}` · `mode=reply&parent=` → 303 `/r/{답장}?parent={원문}` | — |
| `/r/{id}` · `/sample/{1·2·3}` | 원산지 감정 전표: 메타 → 형광펜 원문 → 도장·배수·GenRank 링크 → AI 맹점 → 근거 3행 → **다음 행동 3단** → 접힌 참고 지수 → AI 답변 원문 → 적출 브랜드 → 순위 대조 → 지문 상세 → 경보 배지 → 바로 할 일(맞춤 되묻기 3줄·공유·대안·보관·`.ics`·후속 메모) → 접힌 판정 기준 | `/og/receipt-{id}.png` · `/og/sample-{n}.png` |
| `/r/{답장}?parent={원문}` | 친구 답장 맹점 보강 확인 블록 + 답장 문장 영수증(브랜드 0건이어도 확인 블록 유지) | `/og/receipt-{id}.png` |
| `/baseline` | 감별 기준선 전표 9행(① 인용 출처 0겹침 99/100 ② 1위 제각각 14/100 + 대표 질문 제목 ③~⑨) + 산식 + GenRank 링크, 표·차트 없음 | `/og/baseline.png` |
| `/question/{slug}` | 질문 실측 기준선(1위 합의·TOP3 겹침·인용 도메인·AI 맹점·조건 언급 n/6) — 100개 질문, 1위 6개 모두 다르면 lead 강조 | `/og/question-{slug}.png` |
| `/chat` | 카톡 단톡방 `.txt` 로컬 검거 — 브라우저 FileReader만(서버 전송 0B) | `/og/chat.png` |
| `/watch/{id}.ics` | 매주 일요일 09:00 KST 반복 일정 + `VALARM` (RFC 5545) | — |
| `/status` | 데이터 출처·상태: 주간 자동 갱신 링크 · API 경로 · 상태 안내(`#states`) · 실캡처(`#gallery`) · 상태 재현 링크 | `/og/status.png` |
| `/?state=empty\|slow\|error` | 빈 결과 · 0.45초 실제 지연 · SQLite 오류 배너 + 공개 시드 폴백 | `/og/state-{state}.png` |
| `/robots.txt` · `/sitemap.xml` · `/healthz` · `/static/…` | 색인 · 헬스체크 · `shots/` 실캡처 · `brand_dict.json` · `sample-room.txt` | — |

## 상세 — 지표와 규칙 (모두 시드에서 계산, 하드코딩 수치 0)

- **원산지 포렌식 판정 1줄**: `실측 평균 대비 {배수}배 겹침` + `이 문장 A% (TOP3와 n/m곳 겹침) ÷ 실측 기준선 B% (이 질문 6표면 TOP3 겹침 평균)` (예: 샘플 1 → 9.1배, 66.7%(2/3곳) ÷ 7.3%). 지문 일치는 원산지 추정 신호이며 복붙 여부를 판정하지 않습니다.
- **표면 지문 3단**: 하드(고정 면책문 100/100 · `utm_source=openai` 94/100 · naver.com 링크 89/100 · “아래 정보를” 25/100) → 확정 · 복합 양식 → 유력 · 단일 표면 독점 브랜드 → 참고. 지문 일치 시 표면 하나만 적습니다(비교표 0).
- **AI 맹점·조건어 카운트**: 단점·주의·아쉬·한계·부족 18.2%(109/600) · 0/6표면 맹점 질문 30/100 · 가격 38.8% · 용도 28.0% · 취향 21.2%. 질문별 `cond_blind_n`·`cond_price_n`·`cond_taste_n`·`cond_use_n`가 되묻기 3줄과 답장 판독의 기준입니다. 카운트는 “이 질문 6개 AI 답변 · 측정 주 2026-12-27” 출처를 함께 표기하고, 단독 판정·점수화에 쓰지 않습니다.
- **핵심 수치(100질문·600응답)**: 6표면 1위 완전 합의 6.0%(6/100) · 4곳 이상 합의 24.0% · 합의조차 없음 70% · 공통 인용 도메인 0개 질문 99/100(99%) · 1위 제각각 질문 14/100(14%) · TOP3 단일 표면 전용 69.0%(663/961) · TOP3 Jaccard 평균 24.3% · 리스트클 제목 43.8%(402/917) · 상위 10개 도메인 점유 34.9%(도메인 432개) · TOP10 주간 변동 64%(64/100)·1위 교체 6/10 · **쌍별 일치율·`/matrix`·표면별 편향 수치는 UI에 노출하지 않습니다(내부 집계 전용).**
- **자동 보관**: `/r/`·답장 확인 영수증을 열면 이 기기 `localStorage`(`cps_sleuth_vault_v1`)에 자동 저장(최대 50건). `[보관 빼기]`는 `cps_sleuth_vault_skip_v1`에 기록해 다시 열어도 담지 않습니다. 샘플 영수증(`/sample/1~3`, 홈 미리보기)은 제외. 서버 전송 0.

## 상세 — 저장소 구조 · 테스트 · 한계

```
server/app.py        SSR 서버 (/ · /sleuth(reply) · /r/{id}[?parent] · /baseline · /chat · /watch/{id}.ics · /og/*.png · /static/shots)
server/sleuth.py     문장 포렌식 엔진 + v4 question_conditions·blind_ask·reply_condition_check
server/render.py     감열지 영수증 렌더러 (v4 첫 화면·next-loop 3단·답장 확인·/baseline 9행·/question 100·/status#gallery·#states)
server/static/       style.css · app.js(자동 보관·답장 펼침·/chat 로컬 파싱) · brand_dict.json · sample-room.txt · shots/ 6장
collector/           collect.py · genrank_client.py(키 격리·ETag·백오프·한도 로그) · schema.sql(cond_* 4열 추가)
common/              db.py(시드 부트스트랩·컬럼 마이그레이션) · findings.py(v4 조건어 카운트·top1_all_different) · weekcode.py
scripts/             build_public_seed.py · build_brand_dict.py · screenshots.py(v4 실측 JSON) · demo_video.py · fetch_fonts.py
docs/                refresh-log.md · v4-metrics.json · screenshots/ 실캡처 26장
seed/flips.seed.json 공개 응답·집계만 · tests/ test_sleuth · test_site · test_collector · test_v2 · test_v3 · test_v4
```

- **테스트**: `python3 -m unittest discover -s tests` — 총 **86개 통과**(v2 61 + v3 10 + v4 15: 행동 우선 첫 화면·CSS 계약·새 findings/조건어 재계산·next-loop/자동 보관·답장 보강 확인(단위·POST 303·렌더)·`/baseline` 2행과 브랜드 나열 0·`/question` 100개 고유 meta·빈 결과 폼·상태·`/status#gallery`·워크플로/Actions 링크·금지어 0). 네트워크 호출 없음(시드·임시 DB·로컬 mock HTTP).
- **알려진 한계**: (1) 주간 자동 갱신(`--with-s4`)은 일요일 대회 키 일 한도 100회 안에서 추적 5개 카테고리+overview 질문(≤50질문)만 갱신하므로, 100질문 기준선 전수 갱신은 평일 수동 `--v3 --only-questions`로 보충합니다. (2) 표면 지문은 규칙 기반이며 문장을 바꿔 쓴 경우 미검출로 남습니다. (3) 조건어 카운트는 응답 원문의 단어 포함 여부(가격·취향·용도·단점류)로만 셉니다. (4) 무료 Render는 15분 유휴 후 슬립(첫 접속 콜드 스타트). (5) 순위·점수는 AI 답변에서 이름이 오른 정도이며 제품 품질·판매 순위가 아님.
- **쓴 도구**: 설계·교차검증 Muse(`muse.ai`) · Google Gemini(Neon) · Pickle / 구현·검증 Pickle. 데이터는 GenRank.com 공개 API v2 응답만 사용, 외부 JS·CSS·CDN 없음. 폰트 Noto Sans KR·Noto Serif KR(SIL Open Font License).

## 검증 로그 (라이브 `curl` 실측 — 2026-12-29 KST, 배포 후 갱신)

- `GET /` → `200` · `<title>복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임?</title>` · `og:image https://copypaste-sleuth.onrender.com/og/home.png` · `canonical https://copypaste-sleuth.onrender.com/` · 첫 폴드 `fact-ticker`에 `99/100`·`14/100`·`30/100` 렌더
- `GET /baseline` → `200` · `<title>이번 주 감별 기준선 전표 — 복붙 감별소</title>` · 9행(① 6개 AI 인용 출처 0겹침 질문 99/100 ② 6개 AI 1위 제각각 질문 14/100)
- `GET /status` → `200` · `<title>데이터 출처·상태 — 복붙 감별소</title>` · `#states`·`#gallery`·Actions #6 링크 · `/static/shots/*.png` 200 image/png
- `GET /chat` → `200` · `<title>카톡 단톡방 통째 검거 — 브라우저에서만 처리 · 복붙 감별소</title>` · `canonical …/chat`
- `GET /sample/1` → `200` · `<title>샘플 1 · 지인 카톡 — 공유기·러닝화 추천 — 복붙 감별소</title>` · `next-loop` 3단·미리보기
- `GET /question/running-shoes-beginners-ko` → `200` · `<title>러닝 입문자에게 좋은 러닝화는? — 6표면 1위 6곳 분산 | 복붙 감별소</title>` · `og:image …/og/question-running-shoes-beginners-ko.png` · `canonical …/question/running-shoes-beginners-ko` · lead `6개 AI가 꼽은 1위가 6개 모두 다름`
- `GET /question/gaming-best-general` → `200` · `<title>요즘 재밌는 게임 추천해 줘 — 6표면 1위 6곳 분산 | 복붙 감별소</title>` · `og:image …/og/question-gaming-best-general.png`
- 질문 페이지 **100/100 고유 title·description·og:image·canonical** (중복 0) · `sitemap.xml` **755 URL** 전부 200 (질문 104 = 100질문 + overview 질문 4 · 카테고리 635 · 브랜드 6 · 샘플 3 · 샘플 영수증 3 · `/`·`/chat`·`/status`·`/baseline`)
- **라이브 실캡처 26장 갱신**(2026-12-29 `--url https://copypaste-sleuth.onrender.com`) — 모바일 390×844 실측값 동일(입력창 top 195 · 검거하기 bottom 353 · 티커 bottom 503 · 영수증 next-loop bottom 824) · 가로 넘침 0 · 44px 미만 터치 0 · JS 오류 0 · 실측 JSON `docs/v4-metrics.json`
- `POST /sleuth` 샘플 1 → `303 /r/{id}` → `200` · `data-auto-vault` · `다음 행동 — AI 맹점 채우기` · `이 질문 6개 AI 중 단점 1/6 · 가격 5/6 · 취향 0/6 · 용도 4/6`
- `POST /sleuth` (`mode=reply&parent={id}`, 친구 답장) → `303 /r/{reply}?parent={id}` → `200` · “친구 답장 맹점 보강 확인” · “사실만 판독하며 복붙·이어붙임을 단정하지 않습니다.”
- `GET /?state=empty|slow|error` → `200` · `GET /r/{매칭0건}` → `200` `[다시 붙여넣기]` 폼 · `GET /r/!!bad!!` → `404`
- 구현 지점: `server/render.py:render_head()` · `server/app.py:_receipt()`(parent) · `_serve_static()`(shots 하위 폴더 허용) · `do_POST /sleuth`(mode=reply) · `common/findings.py:compute()`(cond_*·top1_all_different) · `scripts/screenshots.py`(v4 실측 JSON).
- **제출 초안**: `scratch/submit_v4/desc.txt`(≤2,000자) · `ai.txt`(≤500자) · `체크리스트.md` — 2026-12-30 00:05 KST 자정 재제출용.

출처: GenRank.com — 측정 주 2026-12-27 공개 API v2 응답. GenRank.com 순위는 AI 답변에서 이름이 오른 정도를 잰 것이며 제품의 품질이나 판매 순위가 아닙니다.
