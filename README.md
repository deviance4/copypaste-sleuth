# 복붙 감별소 v2 — 친구가 카톡으로 보낸 그 추천, AI 복붙임?

> **브랜드 점검 리포트가 아니라, 사람이 보낸 추천 대화를 포렌식해 감열지 영수증으로 찍는 도구 — 문장 1개 또는 카톡 대화방 `.txt` 통째.**
> 카톡·블로그·제안서의 추천 문장을 붙여넣으면 GenRank.com AI 추천 순위와 대조해 형광펜 · 검거 도장 · 순열 복붙 지수 · 되묻기 질문 3줄을 영수증 한 장으로. 카톡 대화방 내보내기(.txt)는 브라우저에서만 읽어(서버 전송 0B) 화자별 순위 그대로 나열 · 질문→답장 2분 내 장문 · 링크 패턴을 찍습니다. GenRank.com 공모전 2027 개발 트랙 참가번호 `0847` · 측정 주 **2026-12-27**.

- 라이브: <https://copypaste-sleuth.onrender.com> (`/` · `/chat` · `/status`) · GitHub: <https://github.com/deviance4/copypaste-sleuth> · Render `main` 자동 배포 · 구 주소 <https://weekly-flip-radio.onrender.com> 는 같은 경로로 **301** 리다이렉트
- 시연 영상 (YouTube 공개 · 1:12 · 1920×1080 · 7.7MB): <https://youtu.be/3toouM490FM> — 제목 「[GenRank 공모전 2027 개발 트랙] 복붙 감별소 v2 — 카톡 단톡방 AI 복붙 통째 검거」 · 라이브 배포본을 Playwright로 조작해 녹화(`scripts/demo_video.py`)

## 3줄 실행

```bash
python3 server/app.py --port 8787              # → http://127.0.0.1:8787/ · /chat · /status · /?state=empty|slow|error
python3 -m unittest discover -s tests          # 전체 테스트(네트워크 호출 없음 — 시드·임시 DB·로컬 mock HTTP)
python3 collector/collect.py --print-plan      # 주간 갱신이 부를 GenRank.com API v2 경로 출력 (호출 0회)
```

## 모바일 390×844 실캡처 (headless Chromium, `scripts/screenshots.py`)

| 모바일 첫 화면 — 3초 훅 + 2탭(문장 1개 / 카톡 대화방 .txt) + 검거하기 | 모바일 `/chat` 단톡방 검거 영수증 — 샘플 `.txt` 1클릭, 브라우저에서만 처리(서버 전송 0B) |
|---|---|
| ![모바일 첫 화면 — 2탭과 입력창](docs/screenshots/mobile-01-home.png) | ![모바일 단톡방 검거 영수증](docs/screenshots/mobile-09-chat-receipt.png) |

| 모바일 내 검거함(localStorage) — 저장 1건 · 다음 측정 주 2027-01-03 D-7 · `.ics` | 모바일 검거 영수증 — 형광펜 · 도장 · 추천 유통기한 배지 · `[검거함에 보관]` |
|---|---|
| ![모바일 내 검거함](docs/screenshots/mobile-11-vault.png) | ![모바일 검거 영수증](docs/screenshots/mobile-03-receipt-top.png) |

- 반응형 근거: `server/static/style.css`의 `@media (max-width: 640px)` · `html, body { overflow-x: hidden }` · 터치 타깃 `min-height: 44px` (버튼·탭·요약·입력 모두). 실측: 390×844에서 가로 넘침 `false`(홈·영수증·빈 결과·카테고리·`/chat`·`/status`), 44px 미만 컨트롤 `0개`, JS 오류 `0건`. 표(`<table>`)·그라데이션·카드 격자·6개 AI 비교표 `0건`.
- 전체 캡처: `docs/screenshots/` — `desktop-01-home-fold` · `desktop-03-sample-receipt` · `desktop-12-chat-receipt` · `desktop-13-vault-filled` · `desktop-07-state-error` · `desktop-08-state-empty` · `desktop-10-status` · `mobile-02-home-full` · `mobile-04-receipt-full` · `mobile-10-chat-receipt-full` 등. 재캡처: `python3 scripts/screenshots.py --url https://copypaste-sleuth.onrender.com`.

## 쓴 GenRank.com API v2 경로 (전부 `Authorization: Bearer $GENRANK_API_KEY`)

| 엔드포인트 | 쓰임 | 시드 양 |
|---|---|---|
| `GET /api/v2/runs?language=ko&weeks=2` | 주간 측정 완료 주 확인(갱신 게이트) | 4주 |
| `GET /api/v2/categories?language=ko&limit=1000` | 카테고리 622개 + 상위 3(`leaders_json`) | 561개 TOP3 |
| `GET /api/v2/categories/{key}/rankings?language=ko&limit=10` | 추적 10개 카테고리 TOP10 + `previous_rank` → 추천 유통기한 배지·1위 교체 | 100행 |
| `GET /api/v2/entities/{id}/overview?language=ko` | 질문별 4주 언급률(6개 AI 표면)·함께 언급(후속 답장 대조 메모)·4주 추이 | 브랜드 6개 |
| `GET /api/v2/categories/{key}/questions?language=ko&limit=20` | S4 대표 질문 후보 (수집기 `--with-s4`) + 추적 브랜드 overview 질문 29개(질문 목록 호출 0회) | 질문 45개 |
| `GET /api/v2/questions/results?slugs=…&language=ko` | S4 실제 AI 답변 원문(`response_text`)·인용 출처 — 반환 질문 수만큼 한도 차감 | 45질문 × 6표면 263응답 (2026-12-27) |
| `GET /api/v2/categories/{key}/citations?language=ko&limit=20&urls=3` | 카테고리별 AI 인용 도메인 (`/chat` 링크 교차) | 카테고리 11개 |

- **키 격리**: `GENRANK_API_KEY`는 `collector/genrank_client.py`만 환경변수로 읽어 `Authorization` 헤더에 넣습니다. `server/`·`server/static/*`·`seed/flips.seed.json`·`server/static/brand_dict.json`·README·화면에 키·이메일·전화번호 0건(`scripts/build_public_seed.py`·`scripts/build_brand_dict.py` 누출 스캔). 웹 서버는 요청 시 GenRank.com API를 호출하지 않습니다(API 호출 0회).
- **S4 데이터가 없을 때**: 영수증의 「실제 AI 답변 원문 · 인용 출처」 블록은 통째로 생략됩니다(빈칸·0건 표시 없음). 수집분이 있으면 표면 1개만 1문장 ≤120자 발췌 + 인용 도메인 + `/ko-kr/q/{slug}` 링크.

## 주간 자동 갱신 (매주 일요일 02:00 KST = `cron: '0 17 * * 6'` UTC)

`.github/workflows/weekly-refresh.yml` → `collector/collect.py --with-s4` → `scripts/build_public_seed.py` → `scripts/build_brand_dict.py` → 변경 시 커밋·푸시 → Render Auto-Deploy. Secret은 GitHub 저장소 Secret `GENRANK_API_KEY`에만 있습니다. 수동 절차: `GENRANK_API_KEY=… python3 collector/collect.py --with-s4 && python3 scripts/build_public_seed.py && python3 scripts/build_brand_dict.py` 후 커밋·푸시. **다음 자동 갱신: 2027-01-03(일) 02:00 KST (D-7)** — 푸터·`/status`에도 오늘 날짜(KST) 기준으로 동적 계산해 표시합니다.

> 저장소 안내: 현재 GitHub 연결 토큰에 `workflows` 권한이 없어 `.github/workflows/` 파일을 직접 푸시할 수 없었습니다. 같은 워크플로 정의를 `collector/github-workflows/weekly-refresh.yml`에 커밋해 두었고(저장소 설정 → Actions Secrets에 `GENRANK_API_KEY` 추가 후 이 파일을 `.github/workflows/weekly-refresh.yml`로 옮기면 활성화), 그 전까지는 Pickle 주간 스케줄 작업(`scheduled-actions/🗓️-복붙-감별소-주간-갱신/action.md`, 매주 일 02:00 KST)이 같은 명령을 실행합니다.

## v2 새 기능 4줄

1. **내 검거함 (무로그인 localStorage)** — 영수증의 `[검거함에 보관]` → 헤더 우측 `검거함 (N)` 배지(저장 0건이면 빈 점선 박스 숨김, 1건 이상이면 첫 화면 "내 검거함 — 저장 N건 · 다음 측정 주 2027-01-03(일) · D-n" 목록 박스 노출)에서 저장 시점 vs 현재 순위 비교(추천 유통기한 지남 ▲▼) · 다시 열기 · 지우기.
2. **매주 일요일 재검거 알림 `.ics`** — `GET /watch/{id}.ics` (RFC 5545 · `RRULE:FREQ=WEEKLY;BYDAY=SU` · 일 09:00 KST · `VALARM`), 추천 유통기한 배지(`previous_rank`·4주 `trend`·`flips`) · 후속 답장 대조 메모(동시언급 1위, 관찰 기록만 — 단정하지 않음).
3. **카톡 단톡방 `.txt` 통째 로컬 검거 `/chat`** — 브라우저 `FileReader`로만 파싱(**서버 전송 0B**), PC·Android·iPhone 3형식(+CSV), 화자 A/B/C 익명으로 ① 순위 그대로 나열 ② 질문→답장 2분 내 장문(≥80자) ③ 링크 교차(인용 도메인 vs `utm_`·`coupa.ng`·`link.coupang.com`·`?ref=` 패턴) ④ 최다 언급 브랜드 TOP3. 1클릭 `sample-room.txt` 체험.
4. **실제 AI 답변 원문 · 인용 출처** — S4 `question_results`(표면 1개·1문장 발췌·인용 도메인·질문 원문 링크). 측정 주 2026-12-27 45질문·263응답 수집 완료 — 샘플 1·2·3 영수증에 실제 답변 발췌가 인쇄되며, 없는 브랜드는 블록을 통째로 생략합니다. 갱신은 `collector/collect.py --with-s4`(일요일 자동 갱신 또는 수동).

**왜 275편·「맞장구」와 다른가**: 예선 275편 제목 전수 확인 당시 카톡·단톡·대화 내보내기(`.txt`) 분석작은 0편이었습니다. 평가 대상이 '브랜드'가 아니라 **사람이 보낸 대화**이고, 보여 주는 것은 대조 결과가 아니라 **대화의 정황(순서·시간·길이·링크·화자·주간 변화)**입니다. 첫 화면 3초 훅(미리 계산된 샘플 영수증 3장)과 감열지 영수증 톤은 그대로입니다.

---

## 상세 — 시연 영상 (1:12 · 1920×1080 · 25fps · H.264, 음성 없음)

- 흐름: 인트로 카드 → 첫 화면(2탭 + 검거하기 + 샘플 3종) → 내 검거함(비어 있음 · 다음 측정 주 2027-01-03 D-7) → 샘플 1 영수증(도장 91%) → **추천 유통기한 배지**(이번 주 1위 교체 · 최근 4주 8→5→3→1 · Deco BE63 1위→2위 ▼1) → **[검거함에 보관] 클릭 → 토스트 · `.ics` 안내** → **후속 답장 대조 메모** 관찰 기록 → 첫 화면 **내 검거함(저장 1건 · 다시 열기 · `.ics` · 지우기)** → 내 문장 검거 → **`/chat` 샘플 단톡방 `.txt` 1클릭 검거**(① 4건 · ② 1분 뒤 113자 · ③ 링크 교차 · ④ TOP3) → `/status`(주간 자동 갱신 · D-n) → **모바일 390×844**(첫 화면 → 내 검거함 → `/chat` 단톡방 영수증) → 아웃트로.
- 누계·재녹화: `python3 scripts/demo_video.py --url https://copypaste-sleuth.onrender.com --out scratch/demo_v2` (Playwright + ffmpeg). 화면 아래 캡션 바·커서·클릭 표시는 녹화용 오버레이이며 사이트 자체에는 없습니다.
- 파일: `handoffs/🛠️-복붙-감별소-v2-s1-s4-구현-배포-영상/deliverables/copypaste-sleuth-v2-demo-1080p.mp4` (+ `intro-card.png`, `outro-card.png`, `record_demo.py`).

## 상세 — 화면과 주소

| 주소 | 내용 | head / OG |
|---|---|---|
| `/` | 훅 → 2탭 가로 2분할(문장 1개 / 카톡 .txt · 로컬 0B) → 입력창(1줄 카운터 `0/600 · 서버 저장 안 함`) → 1초 샘플 체험(샘플 3종 + 샘플 단톡방 `.txt`) → **내 검거함**(저장 1건 이상일 때만 노출 · 헤더 `검거함 (N)` 배지) → 샘플 영수증 3장(첫 폴드에 형광펜 문장 + 빨간 도장 미리보기) | `/og/home.png` |
| `POST /sleuth` | 문장(≤600자) → 303 `/r/{zlib+base64url 무상태 ID}` (서버에 원문 저장 안 함) | — |
| `/r/{id}` · `/sample/{1·2·3}` | 1줄 상단 바(다시 검거 · 영수증 이미지) → 검거 영수증: `NO. · 측정 주 · 출처: GenRank.com` 메타 → 형광펜 → 도장(지수 1줄 요약 통합) → 순위 대조 근거 → 표면 지문 1줄 → 경보 배지 → 적출 브랜드(추천 유통기한) → (S4 원문) → 바로 할 일(질문 3줄 · 공유 · 대안 · 보관·`.ics` · 후속 답장 메모) → 접힌 `ⓘ 판정 기준 및 유의사항` | `/og/receipt-{id}.png` · `/og/sample-{n}.png` |
| `/chat` | 카톡 단톡방 `.txt` 로컬 검거 — `<input type=file accept=".txt,text/plain,text/csv">`, 샘플 버튼, 결과 영수증(브라우저 렌더) | `/og/chat.png` |
| `/watch/{id}.ics` | 매주 일요일 09:00 KST 반복 일정 + `VALARM` (`text/calendar; charset=utf-8`) | — |
| `/category/{key}` · `/brand/{slug}` · `/question/{slug}` · `/status` | 카테고리 순위 · 브랜드 기록 · 질문 4주 언급률 · 데이터 출처·상태(주간 갱신·다음 갱신 D-n) | `/og/…png` |
| `/?state=empty\|slow\|error` | 빈 결과 · 0.45초 실제 지연 + 안내 · SQLite 오류 배너 + 공개 시드 폴백 | `/og/state-{state}.png` |
| `/robots.txt` · `/sitemap.xml` · `/healthz` · `/static/…` | 색인(`/chat` 포함) · 헬스체크 · `brand_dict.json`·`sample-room.txt` | — |

## 상세 — 새 지표와 규칙 (모두 시드에서 계산, 하드코딩 수치 0)

- **순열 복붙 지수(0~100, 추정)**: 1위 30 · 2위 24 · 3위 20 · 4~10위 12, 같은 순서 +24, 3곳 이상 +8, 1·2위 초박빙(<1%) +10, 동시 언급 상위 쌍 +6, 상한 96. ≥85 `AI 복붙 의심` · ≥50 `일부 겹침` · <50 `자연 추천` · 매칭 0 `판별 불가`. 샘플 3종: 91 · 96 · 82.
- **표면 지문 1줄**: 6개 AI 표면 중 가장 자주 언급된 표면 **하나만**(비교표 없음).
- **경보 배지**: 독주(≥55%) · 초박빙(<1%) · 문어발(2개 분야 이상 TOP3) · 질문 하나 독식(4주 언급률 ≥90%) — 실제 수치가 있을 때만.
- **추천 유통기한 배지**: 추적 10개 TOP10의 `previous_rank`·`flips`·overview 4주 `trend`가 있는 브랜드에만. 예: ipTIME BE3600plus `이번 주 1위 교체 — TP-Link Deco BE63 → ipTIME BE3600plus` · `최근 4주 8→5→3→1`, 테라로사 `추천 유통기한 — 지난 측정 주(2026-12-20) 4위 → 이번 주 3위 ▲1`.
- **후속 답장 대조 메모**: overview `co_mentions` 1위(예: ipTIME AX3000PLUS, 함께 언급 11회)를 관찰 기록용으로만 표시하고 `[후속 답장 등장 / 다른 브랜드 언급 / 확인 전]`을 localStorage에 기록. **단독으로 AI 복붙을 단정하는 근거는 아닙니다.**
- **단톡방 지표**(`server/chatroom.py` 레퍼런스 = `server/static/app.js` 동일 규칙): ① 한 메시지에 같은 카테고리 브랜드 2곳 이상이 1→2→3 순위 그대로 ② 직전 다른 화자 질문에 2분 내 ≥80자 답장 + 같은 규칙 충족(분 단위만: 같은 분/1분 뒤/2분 뒤) ③ URL 도메인 vs 추적 패턴 ④ 언급 횟수 TOP3. 단톡방 영수증은 최상단 빨간 판정 도장(`최다 의심: 화자 B`), 접힌 파서 상세(`로컬 파싱 상세`), `1~4위 순서 일치 — 스타벅스 → 모모스커피 → …` 화살표 체인, 접힌 `순위표 근거 보기 (GenRank 점수)`, 감열지 3색(먹색·빨강·형광펜) 팔레트로 표시합니다.

## 상세 — 감점 수리 근거(유지)

- 페이지별 동적 `<title>`·`description`·`og:image`(1200×630 PNG)·`canonical`·`robots index,follow` — `/chat`에도 적용, `sitemap.xml` 등록 (검색 노출 10 유지).
- 원문 링크·출처 인라인: 카테고리 `/ko-kr/c/{key}` · 에디션 `/ko-kr/w/{code}/c/{key}` · 브랜드 `/ko-kr/e/{slug}` · 질문 `/ko-kr/q/{slug}` + `출처: GenRank.com · 측정 주 2026-12-27` (새 블록에도 동일).
- 빈/지연/오류 3상태: `?state=empty|slow|error` — 실제 0.45초 지연 · SQLite 실패 시 공개 시드 인메모리 폴백 · `app.js` 제출 400ms 지연 안내.
- **UI 다이어트(2026-12-27, Gemini Neon 높음 진단 반영)**: 헤더 중복 태그라인 삭제, 모바일 헤더 2줄(125→78px, -37.6%), 탭 2개 가로 2분할, 저장 0건 검거함 숨김(헤더 `검거함 (N)` 배지), `word-break: keep-all` 전역, 면책 5줄 `<details>`, 단문·단톡방 영수증 정리 — 모바일 첫 폴드(390×844) 안에 형광펜 문장 + 빨간 도장까지 노출.
- 문구 정직성: `겹침 신호이며 복붙 여부를 판정하지 않습니다` 유지. 금지 문구와 표(`<table>`)·그라데이션 0건은 `tests/test_v2.py:FORBIDDEN_V2`가 홈·영수증·`/chat`·`/status`·샘플 페이지 모두에서 검사합니다.

## 상세 — 저장소 구조 · 테스트 · 한계

```
server/app.py        SSR 서버 (/ · /sleuth · /r/{id} · /chat · /watch/{id}.ics · /og/*.png · sitemap)
server/sleuth.py     문장 포렌식 엔진 + 추천 유통기한(movement) · 후속 답장 메모 · S4 발췌(pick_ai_excerpt) · vault_payload
server/render.py     감열지 영수증 HTML 렌더러 (검거함 · 2탭 · /chat SSR · S4 블록)
server/chatroom.py   단톡방 .txt 레퍼런스 파서·분석기 (app.js 와 같은 규칙 — 테스트 검증용)
server/ics.py        RFC 5545 주간 재검거 .ics (VTIMEZONE Asia/Seoul · RRULE · VALARM)
server/og.py         1200×630 OG PNG (Pillow, 한글)
server/static/       style.css · app.js(검거함·메모·/chat 로컬 파싱) · brand_dict.json(464KB) · sample-room.txt(가상)
collector/           collect.py(주간 수집 러너) · genrank_client.py(키 격리·ETag·백오프·한도 로그) · schema.sql
common/              db.py(시드 부트스트랩·공개 테이블) · weekcode.py(주차·D-day·다음 갱신)
scripts/             build_public_seed.py · build_brand_dict.py · screenshots.py · demo_video.py · fetch_fonts.py
.github/workflows/   weekly-refresh.yml (일 02:00 KST · Secret GENRANK_API_KEY · contents: write)
seed/flips.seed.json 공개 응답만(0.5MB) · tests/ test_sleuth · test_site · test_collector · test_v2
```

- **테스트**: `python3 -m unittest discover -s tests` — 총 61개 통과(UI 다이어트 DOM·문구 테스트 2개 추가). `test_v2.py`: README 상단 80줄 규칙 · `collect.py` 전체/`--only-questions`(mock API) · 다음 갱신 D-n 동적 계산 · `.ics` RFC 5545·VALARM·줄바꿈 75옥텟 · 검거함·배지·메모 렌더와 금지어 0건 · `movement`·`co_mention_memo` 실데이터 · `brand_dict.json` 수(1,468 브랜드·1,797 변형·561 카테고리·누출 0) · `sample-room.txt` 레퍼런스 파서 기대 사건(순위 나열·1분 뒤 113자 답장·인용/추적 링크·TOP3) · 3형식+CSV·멀티라인·시스템 줄 파서 · `/chat` meta/og/sitemap/2탭 · S4 결정론적 발췌·데이터 있을 때만 블록 렌더.
- **알려진 한계**: (1) S4 `question_results`는 아직 시드에 없어 라이브에서 해당 블록이 생략됨 — `collector/collect.py --with-s4`를 일요일 자동 갱신이나 수동으로 돌리면 채워집니다. (2) 표면 지문·후속 답장 메모는 overview가 있는 6개 브랜드에서만. (3) 추천 유통기한 배지는 추적 10개 카테고리 TOP10·overview 4주 추이에만. (4) 단톡방 파서는 한국어 로케일 PC·Mac·Android·iPhone(+CSV) 형식 지원, 영문 로케일 파일은 줄 단위 폴백. (5) `/watch/{id}.ics` 알림은 기기 캘린더 기능이며 브라우저 Notification API는 쓰지 않음. (6) 무료 Render 인스턴스는 15분 유휴 후 슬립(첫 접속 콜드 스타트). (7) 순위·점수는 AI 답변에서 이름이 오른 정도이며 제품 품질·판매 순위가 아님.
- **쓴 도구**: 설계·교차검증 Muse(`muse.ai`) · Google Gemini(Neon) · Pickle / 구현·검증 Pickle. 데이터는 GenRank.com 공개 API v2 응답만 사용, 외부 JS·CSS·CDN 없음. 폰트 Noto Sans KR·Noto Serif KR(SIL Open Font License, `scripts/fetch_fonts.py`).

출처: GenRank.com — 측정 주 2026-12-27 공개 API v2 응답. GenRank.com 순위는 AI 답변에서 이름이 오른 정도를 잰 것이며 제품의 품질이나 판매 순위가 아닙니다.
