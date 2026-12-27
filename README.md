# Weekly Flip Radio

> 일요일 아침, 출근 준비 전 60초. GenRank.com 주간 측정에서 **AI 추천 1위가 바뀐 카테고리**만 골라 들려주는 주간 라디오.

GenRank.com 온라인 해커톤 **개발 트랙**(참가 번호 `0847`, 마감 2027-01-11 23:59) 출품작 `Weekly Flip Radio`의 MVP입니다.
SSR 웹 앱 + 주간 측정 감지 폴러 + SQLite 저장소 + 60초 한국어 라디오 대본으로 구성됩니다.

- 이번 주 편성(2026-12-27 측정): `docs/episode-2026-12-27.md` — TTS 음성 실측 **55.87초** 타임스탬프 포함
- GitHub 공개 저장소: <https://github.com/deviance4/weekly-flip-radio>
- Render 무료 배포 (HTTPS): <https://weekly-flip-radio.onrender.com> — `render.yaml` Blueprint, free plan (콜드 스타트 후 첫 응답 ~50초)
- 시연 영상 (YouTube 공개 · 1:28 · 1920×1080): <https://youtu.be/AEKYg8PBSgc> — 라이브 배포본을 `scripts/demo_video.py`(Playwright)로 사람이 쓰는 순서 그대로 조작해 녹화하고, 재생 버튼을 누른 순간에 맞춰 실제 TTS 음성(55.87초)을 입혀 합성
- 설계·대본 교차검증 기록(Muse · Gemini Neon/높음): `docs/cross-validation.md`
- 스크린샷: `docs/screenshots/` (데스크톱 1440px · 모바일 390px, headless Chromium 실캡처)

| 데스크톱 (첫 화면) | 모바일 (첫 화면) |
|---|---|
| `docs/screenshots/01-home-desktop-fold.png` | `docs/screenshots/07-home-mobile-fold.png` |
| `docs/screenshots/03-home-desktop-playing.png` (재생 중) | `docs/screenshots/09-home-mobile-playing.png` |
| `docs/screenshots/02-home-desktop-full.png` (전체) | `docs/screenshots/08-home-mobile-full.png` (전체) |
| `docs/screenshots/04-home-desktop-my-subs.png` (내 구독만 보기) | |
| `docs/screenshots/05-category-desktop.png` (카테고리 근거 페이지) | `docs/screenshots/06-status-desktop.png` (수집 상태) |

---

## 1. 무엇을, 누가, 언제 쓰나

- **쓰는 순간**: 일요일 00:00(KST)에 시작한 GenRank.com 주간 측정이 끝난 뒤(이번 주는 **01:29 KST 완료**) 출근 준비 전 60초. 브라우저를 열면 이번 주 방송(TTS 음성 **55.87초**, 보이스 `ko-kr-podcaster-9`)이 바로 재생되고, 대본이 실측 타임스탬프에 맞춰 넘어갑니다.
- **다시 찾아올 이유**: 매주 일요일 새 회차(1위가 바뀐 곳만) + **관심 카테고리 구독**(다음 주엔 구독한 곳의 변동만 먼저) + RSS/캘린더 알림.
- **핵심 결과는 GenRank API 응답 그대로**: 요청 시 API를 호출하지 않고, 수집기가 응답을 SQLite에 저장해 두고 SSR로 보여줍니다.

## 2. 구조 요약

```
GenRank.com API v2  ──►  collector/poller.py  ──►  data/flips.db (SQLite)  ──►  server/app.py (SSR)  ──►  브라우저
  /runs                    systemd timer           runs / categories /          HTML + CSS + player.js
  /categories              (일요일 02:10·06:30 KST) rankings / flips /          / · /episode/{week} · /archive
  /categories/{k}/rankings  + 월요일 벌크 scan      overviews / episodes         /category/{k} · /brand/{slug}
  /entities/{id}/overview   ETag 304 · 429 백오프   http_cache / api_calls       /question/{slug} · /status
```

- **폴러(Python 표준 라이브러리만)**: 새 주 완료 감지 → 추적 카테고리 순위 읽기 → 지난주 1위와 비교해 **1위 변동(flip)** 추출 → 바뀐 1위 브랜드의 `overview`로 근거(4주 추이·질문별 언급률·함께 언급된 브랜드·인용 출처) 수집 → 60초 대본 생성.
- **SSR 웹(Python 표준 라이브러리만)**: 저장된 DB만 읽어 첫 HTML에 이번 주 에피소드 대본·변동 6건·근거를 담아 응답. 외부 JS/CSS·폰트 CDN 없음.
- **음성(TTS)**: `data/audio/{week}.mp3`가 있으면 플레이어가 `<audio>`로 재생합니다. 이번 주 음성은 **55.87초**(ffprobe 실측)·`ko-kr-podcaster-9` 합성이며, 서버는 `GET /audio/{week}.mp3`로 HTTP Range 요청에 **`206 Partial Content`**로 스트리밍합니다(탐색·이어듣기 지원). 서버는 `data/audio/`(로컬 합성 출력, `.gitignore`) → `assets/audio/`(배포용 공개 음성, 저장소 포함: `assets/audio/2026-12-27.mp3`) 순서로 파일을 찾습니다.
- **프런트**: ① TTS 음성 플레이어 + 실측 타임스탬프 자막 동기화(음성이 없으면 60초 타이머 폴백) ② 관심 카테고리 구독(쿠키, 폼 POST라 JS 없이도 동작) → `?only=subs` 나만의 방송 필터 ③ 지난 호 아카이브 · 카테고리/브랜드/질문 근거 페이지 ④ 빈 상태·지연(stale)·404·500 안내.

## 3. 빠르게 실행하기

요구 사항: Python 3.11+ (표준 라이브러리만; OG 이미지용 Pillow는 있으면 사용), 선택: Playwright(스크린샷 전용).

```bash
cd projects/weekly-flip-radio

# (1) 수집기 — API 키는 서버 환경변수로만 주입 (발급: https://www.genrank.com/api-key)
export GENRANK_API_KEY=...
python3 collector/poller.py runs        # GET /runs
python3 collector/poller.py catalog     # GET /categories
python3 collector/poller.py track       # collector/seed-categories.txt 의 10곳을 추적 목록에 시드
python3 collector/poller.py collect --track   # 추적 카테고리 순위 + 1위 변동 감지 (키워드 지정: --keys a,b,c)
python3 collector/poller.py evidence    # 바뀐 1위의 overview 근거 수집
python3 collector/poller.py episode     # 60초 대본 생성 (API 호출 없음)
python3 collector/poller.py status      # 저장 현황 · 오늘 API 사용량
# (2) SSR 서버
python3 server/app.py --host 127.0.0.1 --port 8787
# → http://127.0.0.1:8787/

# (3) 테스트 (실제 API 호출 없음 — 로컬 mock HTTP 서버와 임시 DB 사용)
python3 -m unittest discover -s tests -v

# (4) 문서·스크린샷 재생성
python3 scripts/export_docs.py          # docs/episode-2026-12-27.md
python3 scripts/screenshots.py          # docs/screenshots/*.png  (pip install playwright 필요)

# (5) TTS 음성 합성 뒤 — 실측 길이로 자막 타임스탬프 재계산 (ffprobe로 길이 측정, DB의 episodes 갱신)
python3 scripts/apply_audio.py --week 2026-12-27 --voice ko-kr-podcaster-9

# (6) 시연 영상 원본 녹화 — 라이브 배포본을 헤드리스 Chromium으로 조작 (Playwright 필요, 약 88초)
python3 scripts/demo_video.py --url https://weekly-flip-radio.onrender.com --out scratch/demo
#   → scratch/demo/<hash>.webm (1920×1080·25fps) + events.json(재생 클릭·오디오 종료 시각)
#   녹화본에 assets/audio/2026-12-27.mp3를 events.json의 재생 클릭 시각에 맞춰 ffmpeg로 얹습니다.
```

환경 변수: `GENRANK_API_KEY`(수집기 전용 — SSR 서버는 API를 호출하지 않아 배포 서비스에는 필요 없음), `WFR_DB`(기본 `data/flips.db`), `PORT`(호스팅 플랫폼이 주입; 설정되면 `0.0.0.0`에 바인딩하고 `WFR_PORT`보다 우선), `WFR_HOST`·`WFR_PORT`(로컬 기본 `127.0.0.1:8000`), `WFR_PUBLIC_URL`(canonical·OG·RSS 절대 URL; 없으면 `RENDER_EXTERNAL_URL`, 그다음 요청 Host·`X-Forwarded-Proto` 사용), `WFR_FONT_DIR`(OG 카드용 Noto CJK KR 폰트 폴더; 없으면 `assets/fonts/` → 시스템 글꼴 폴더 자동 탐색), `WFR_SEED`(기본 `seed/flips.seed.json`). `.env.example` 참고.

### systemd (주간 자동 수집)

`collector/weekly-flip-radio.service` + `.timer`: **일요일 02:10, 06:30 KST** 두 번 시도(측정이 끝나기 전이면 `--require-new-week`가 건너뜀).
`collector/weekly-flip-radio-scan.service` + `.timer`: **월요일 09:00 KST** 벌크 스캔(평일 한도 1,000건/일 때 `scan --max 120`으로 표본 확대).

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin weekly-flip-radio
sudo cp collector/weekly-flip-radio*.service collector/weekly-flip-radio*.timer /etc/systemd/system/
sudo install -m 600 /dev/null /etc/weekly-flip-radio.env   # GENRANK_API_KEY=... , WFR_DB=/var/lib/weekly-flip-radio/flips.db
sudo chown -R weekly-flip-radio:weekly-flip-radio /opt/weekly-flip-radio /var/lib/weekly-flip-radio
sudo systemctl daemon-reload
sudo systemctl enable --now weekly-flip-radio.timer weekly-flip-radio-scan.timer
```

### Render 무료 Web Service (render.yaml)

Render 무료 인스턴스는 디스크가 휘발성(재시작 때 `data/` 초기화)이고 `PORT`를 주입합니다. 저장소에는 **공개 데이터만** 추린 시드와 음성이 들어 있어 첫 부팅부터 이번 주 방송이 나옵니다.

| 파일 | 역할 |
|---|---|
| `render.yaml` | Blueprint: `runtime: python`, `plan: free`, `region: singapore`, `buildCommand: pip install -r requirements.txt && python3 scripts/fetch_fonts.py`, `startCommand: python3 server/app.py`, `healthCheckPath: /healthz` |
| `seed/flips.seed.json` | 공개 테이블만 담은 시드 (`runs`·`categories`·`tracked_categories`·`category_snapshots`·`rankings`·`flips`·`entity_overviews`·`category_history`·`episodes`) — `api_calls`·`http_cache`·`meta`는 **미포함**. `scripts/build_public_seed.py`로 생성하며 키·이메일·전화번호 패턴을 스캔해 걸리면 실패 |
| `assets/audio/2026-12-27.mp3` | 55.87초 TTS 음성 (447,596바이트). `/audio/2026-12-27.mp3` Range 206 서빙용 |
| `assets/fonts/` | 빌드 시 `scripts/fetch_fonts.py`가 내려받는 Noto KR 가변 폰트 (git 제외, ~34MB) — `/og/*.png` 한글 렌더링 |
| `requirements.txt` | OG 카드용 `Pillow` (나머지는 표준 라이브러리만) |

서버는 시작할 때 대상 DB(`WFR_DB`, 기본 `data/flips.db`)에 에피소드가 없으면 `seed/flips.seed.json`에서 자동으로 재구성합니다(`common/db.py: seed_database`). 다시 시작해도 이미 채워진 DB는 덮어쓰지 않습니다.

```bash
# 로컬에서 배포 환경 그대로 확인 (Render가 주입하는 PORT·0.0.0.0 바인딩)
PORT=10000 WFR_DB=/tmp/wfr-render.db python3 server/app.py
# → http://127.0.0.1:10000/  (같은 WFR_DB를 다시 열면 시드 재적용 없음)

# 시드 재생성 (data/flips.db → seed/flips.seed.json, 민감 패턴 스캔 포함)
python3 scripts/build_public_seed.py
```

Render 대시보드에서는 **New + → Blueprint** 로 이 저장소를 고르면 `render.yaml`이 그대로 적용됩니다. 환경 변수 `WFR_PUBLIC_URL`(발급된 `https://….onrender.com`)은 선택 값이며, 비워 두면 Render가 자동으로 넣는 `RENDER_EXTERNAL_URL`을 사용합니다. `GENRANK_API_KEY`는 웹 서비스가 API를 호출하지 않으므로 비워 두어도 됩니다(수집기를 같은 서비스에서 돌릴 때만 필요). 무료 플랜은 15분 유휴 후 슬립되며 다음 요청에서 콜드 스타트가 있습니다.

**현재 배포 상태**: Blueprint `weekly-flip-radio`(서비스 ID `srv-dco8udkipgvc73emkji0`), `https://weekly-flip-radio.onrender.com`, Free · singapore · Python 3 · `main` 자동 배포. Render 환경변수는 `WFR_PUBLIC_URL`만 설정(`GENRANK_API_KEY`는 빈 값 — 웹 서버가 쓰지 않음). 호스팅본의 `/status` '오늘 API 호출'은 0건으로 보입니다: 공개 시드에 `api_calls`·`http_cache`를 넣지 않았기 때문이며, 수집 로그는 로컬에만 남습니다. 주간 갱신은 아직 로컬 수집기(systemd)가 만든 뒤 `scripts/build_public_seed.py` → 커밋·푸시로 배포본에 반영하는 방식입니다.

## 4. GenRank.com API v2 — 실제로 쓴 경로

키는 서버 환경변수(`Authorization: Bearer $GENRANK_API_KEY`)로만 보내고, **저장소·DB·로그·화면 어디에도 남기지 않습니다**.
모든 데이터 요청에 `language=ko`, 응답은 ETag 캐시(`If-None-Match` → 304면 저장 본문 재사용), 호출마다 `api_calls` 테이블에 상태·남은 한도·소요 시간 기록.

| 엔드포인트 | 쓰임 | 오늘(2026-12-27) 호출 |
|---|---|---|
| `GET /api/v2/runs?language=ko&weeks=4` | 주간 측정 실행 상태 — 새 주가 `completed`인지 확인 | 1회 |
| `GET /api/v2/categories?language=ko&limit=1000` | 카테고리 622개 목록·상위 3·질문/브랜드 수 (추적 후보 고르기) | 2회 (초기 점검 1 + 수집기 1) |
| `GET /api/v2/categories/{key}/rankings?language=ko&limit=10` | 카테고리별 이번 주 순위 + `previous_rank` → **1위 변동 판정**, 상위 10 저장 | 12회 (후보 10곳 + 재시도 1 + `products-food-coffee` 중복 1) |
| `GET /api/v2/entities/{id}/overview?language=ko` | 바뀐 1위의 근거: 최근 4주 추이(`trend`), 질문별 4주 언급률(`questions`), 함께 언급된 브랜드(`co_mentions`), 인용 출처(`sources`), 4주 집계(`score_summary`) | 7회 (성공 6 + 429 후 재시도 1) |
| `GET /api/v2/categories/{key}/history?language=ko&weeks=4&top=3` | (수집기 `history` 명령 — 지원하지만 오늘 한도 절약을 위해 호출 안 함) | 0회 |
| `GET /api/v2/categories/{key}/questions` | (등록 때 사전 점검용으로 이전 작업에서 1회 확인) | — |

### 오늘의 API 사용량 (2026-12-27 일요일 · 일 한도 100)

- 오늘 우리가 보낸 요청 **22회**(초기 카테고리 점검 1 + 수집기 기록 21) → **일 한도 차감 21건**, 429 `RATE_LIMITED` 1건은 분 한도 초과라 일 한도 미차감.
- 남은 한도: **75 / 100** (월 9,975 / 10,000). 오전 등록 테스트 4건이 먼저 차감된 상태에서 시작.
- 분 한도(10/분)를 실제로 넘겨 **02:42:26에 429 `RATE_LIMITED`** 를 받았고, 클라이언트가 `Retry-After`(35초)를 기다린 뒤 **02:43:01에 200으로 재시도 성공**했습니다(`api_calls` 표에 그대로 남아 있음 — `/status` 화면에서 확인 가능).
- 대량 스캔은 하지 않았습니다. 평일 1,000건 한도에서 `poller.py scan --max 120`으로 추적 범위를 넓히도록 만들어 두었습니다.

## 5. 저장소 스키마 (`collector/schema.sql`)

`runs`(측정 실행) · `categories`(카테고리 디렉터리) · `tracked_categories`(추적 목록) · `category_snapshots`(회차별 응답 봉투) · `rankings`(회차×카테고리 순위 행, `previous_rank` 포함) · `flips`(1위 변동 1행: 새 1위·밀려난 1위·2위·점수차·이전 순위) · `entity_overviews`(근거 원문 JSON) · `category_history` · `episodes`(대본 JSON — 실측 TTS 기준 `start`/`end`/`start_label`과 `audio` 메타 포함 —, `duration_sec`, `audio_path`) · `http_cache`(URL별 ETag·본문) · `api_calls`(호출 로그).

## 6. 화면과 주소

| 주소 | 내용 | title · description · og:image |
|---|---|---|
| `/` | 이번 주 60초 방송: 플레이어 → 편성표 → 변동 6건(발견 태그·추이·근거·GenRank 링크·3줄 브리핑) → 구독 → 제작 방식 | 페이지별 고유 |
| `/episode/{week}` | 회차별 방송 (지난 회차도 영구 보존) | `/og/episode-{week}.png` |
| `/archive` | 지난 호 목록 | 공통 |
| `/category/{key}` | 카테고리: 변동 근거(질문별 언급률·동시 언급·인용 출처·4주 추이) + 상위 10 순위표 + 구독 버튼 | `/og/category-{key}.png` |
| `/brand/{slug}` | 브랜드: 카테고리 순위·4주 추이·질문별 언급률·동시 언급·인용 출처 | `/og/brand-{slug}.png` |
| `/question/{slug}` | 질문: 그 질문에서 기록된 브랜드와 4주 언급률 | `/og/question-{slug}.png` |
| `/status` | 수집 상태: 측정 실행·오늘 API 사용·저장 건수·지연 경고 | 공통 |
| `/audio/{week}.mp3` | TTS 음성(MP3). HTTP Range 요청에 `206 Partial Content` + `Content-Range`, `Accept-Ranges: bytes` 응답 → `<audio>` 탐색·구간 재생 | — |
| `POST /subscribe` | 관심 카테고리 쿠키(`wfr_subs`, 180일) 저장 → 되돌아감. `?only=subs`로 내 구독만 보기 | — |
| `/feed.xml` (`?cats=`), `/calendar.ics` | 내 구독 RSS · 매주 일요일 07:30 KST 반복 알림(.ics) | — |
| `/robots.txt`, `/sitemap.xml`, `/healthz` | 색인 허용(차단 없음)·사이트맵·헬스체크 | — |

- 모든 페이지 푸터·키커에 평문 **`출처: GenRank.com`**, 데이터 옆에 **측정 주**(`측정 주 2026-12-27`) 표기.
- 모든 변동 항목에 그 데이터가 나온 GenRank.com 페이지 링크: 카테고리(`/ko-kr/c/{key}`) · 이번 주 에디션(`/ko-kr/w/2026-53/c/{key}`) · 새 1위·밀려난 1위 브랜드(`/ko-kr/e/{slug}`) · 질문(`/ko-kr/q/{slug}`).
- 검색엔진 색인 차단 메타 없음, 첫 HTML 응답에 대본·변동·근거 포함(SSR). `canonical`·`og:image`는 절대 URL(1200×630 PNG, Pillow로 생성).
- 상태 화면: 빈 DB(첫 방송 전 안내), 측정 미완료/방송 지연(경고 배너), API 오류 응답, 없는 주소(404), 렌더 오류(500) 안내.

## 7. 디자인

종이 라디오 편성표/에디토리얼 톤. 오프화이트 `#F4EFE6` · 잉크 `#1C1917` · 터라코타 `#B4472A` 포인트, 세리프 제목(`Noto Serif CJK KR` → `AppleMyungjo`/`Georgia`), 고정폭 타임스탬프(`Noto Sans Mono CJK KR` → `Menlo`/`Consolas`), 모바일 반응형(390px에서 가로 넘침 없음).

- 보라/파랑 그라데이션 없음 · 이모지 아이콘 없음(재생·정지도 SVG) · 유리 상자 없음 · 비슷한 카드/숫자 상자 격자 없음(헤어라인 편성표·목록).
- 공식 금지 상투어 3종·검색 색인 차단 메타 미사용 — 테스트에서 검사.
- 첫 화면 순서: 한 줄 정의(H1) → 라디오 콘솔(EP 번호·재생 버튼·눈금·6구간 테이프·현재 자막) → 편성표 → 변동 목록.

## 8. Flip Anatomy — "이 서비스가 아니면 알 수 없던" 발견

GenRank.com 응답의 숫자를 그대로 옮기는 데서 그치지 않고, **밀려난 1위와 새 1위를 교차 분석**해 역전의 성격을 자동 분류합니다(`common/anatomy.py`, 추가 API 호출 0).

| 태그 | 규칙 | 2026-12-27 사례 |
|---|---|---|
| 계단식 돌파 | 최근 4주 순위가 3계단 이상, 뒤로 밀린 주 없이 상승 | 공유기 ipTIME BE3600plus 8→5→3→1 |
| 질문 하나 독식 | 최고 질문의 최근 4주 답변 언급률 ≥ 90% | 스피커 턴테이블 91.7%, 콘솔 95.8%, 주변기기 100%, 음악 앱 100% |
| 초박빙 | 2위와 점수 차가 1위 점수의 1% 미만 | 공유기 0.28%, 스피커 0.32%, 콘솔 0.24% |
| 밀려난 1위와 동시 언급 없음 | 밀려난 1위가 새 1위의 함께 언급 상위 5곳에 없음 | 공유기·스피커·콘솔·주변기기 |

대본의 상세 대목은 이 태그로 근거 각도를 고릅니다: 계단식 돌파 → 4주 추이, 질문 독식 → 그 질문의 언급률, 그 외 → 2위와의 점수 차.

## 9. 안정성·보안

- **키 비노출**: `GENRANK_API_KEY`는 `collector/genrank_client.py`에서만 읽어 `Authorization` 헤더에 넣습니다. DB·`api_calls`·로그·화면·응답 어디에도 쓰지 않으며, `.gitignore`가 `.env`·`*.key`·`data/raw/`·`data/*.db`·`data/audio/`·`__pycache__/`·`scratch/`·`.cache/`를 제외합니다. `.env.example`에는 빈 값만 있습니다.
- **TTS 음성 서빙**: `GET /audio/{week}.mp3`는 `data/audio/` → `assets/audio/`의 파일만 읽고 `..`·하위 경로를 거부합니다. Range 헤더가 있으면 `206 Partial Content`(잘못된 구간은 `416`), 없으면 `200` + `Accept-Ranges: bytes`. 로컬 DB(`data/flips.db`)와 로컬 합성 음성(`data/audio/`)은 저장소에 커밋하지 않으며, 배포용으로 공개 응답만 담은 `seed/flips.seed.json`과 이번 주 공개 음성 `assets/audio/2026-12-27.mp3`만 포함합니다.
- **ETag 304**: URL별 `ETag`와 본문을 `http_cache`에 보관 — `If-None-Match`로 304가 오면 저장 본문을 재사용.
- **429/503 백오프**: `Retry-After`(+0.5초 여유)를 우선 사용, 없으면 지수 백오프(1.5·2ⁿ + 지터), 최대 4회. `QUOTA_EXCEEDED`는 재시도 없이 중단. (실제 429 1건을 `api_calls`에 기록.)
- **웹 서버는 DB만 읽음**: 요청 시 GenRank.com 호출 없음. API가 느리거나 끊겨도 화면은 저장본으로 즉시 응답.
- **상태 안내**: 빈 DB → "아직 첫 브리핑이 올라오기 전입니다", 측정 미완료 → `/status` 경고 배너, 404/500 페이지, 구독 0건 필터 안내, 구독 카테고리 변동 0건 → "조용한 곳 — 1위 OOO 유지".
- **테스트**: `python3 -m unittest discover -s tests` — 22개 통과 (클라이언트 304/429/503/QUOTA, flip 판정, 주차 코드, Flip Anatomy, 대본 불변식, 실측 오디오 타임라인(`retime_episode`), SSR 페이지·OG·구독 쿠키·빈 상태·지연 경고, `/audio/{week}.mp3` Range 206 서빙·실측 타임스탬프 일치, 공개 시드 부트스트랩(비공개 테이블 0건)·`assets/audio` 폴백·`PORT` 바인딩·`RENDER_EXTERNAL_URL`/`X-Forwarded-Proto` 절대 URL). 실제 API 호출 없음.

## 10. 이번 주 대본 (2026-12-27, 375자 · 6개 대목 · 실측 55.87초)

음성: `data/audio/2026-12-27.mp3` — 보이스 `ko-kr-podcaster-9`, **55.87초**(ffprobe 실측), 447,596바이트 MP3. 아래 시간은 실측 길이에 맞춰 대목별 발음 글자 수(공백 제외) 비례로 재계산한 자막 타임스탬프이며, 플레이어의 `<audio>` 재생 위치와 같습니다.

| 시간 | 대본 |
|---|---|
| 00:00–00:06 | 일요일 아침 60초. AI 추천 1위가 바뀐 곳만 전합니다. 12월 27일 측정. |
| 00:06–00:16 | 공유기. ipTIME BE3600plus가 4주간 8·5·3위를 거쳐 0.13점 차로 TP-Link를 제쳤습니다. |
| 00:16–00:32 | 스피커·홈오디오. JBL 플립 7에서 오디오테크니카 AT-LP60X로 0.27점 차 역전. '입문용 턴테이블 추천해 줘' 질문, 최근 4주 AI 답변 91.7%가 이 이름을 언급했습니다. |
| 00:32–00:46 | 단신입니다. 콘솔 게임은 젤다 오카리나 오브 타임이, 러닝화는 나이키 페가수스 41이, 주변기기는 로지텍 버티컬 마우스 Lift가, 음악 앱은 스포티파이가 새로 1위에 올랐습니다. |
| 00:46–00:52 | 관심 카테고리를 구독하면 다음 주엔 그곳 변동만 먼저 들려드립니다. |
| 00:52–00:56 | AI 추천 측정, 출처는 GenRank.com. |

숫자는 모두 DB에 저장된 GenRank API 응답값이며, 대본은 `collector/episode.py`가 같은 규칙으로 자동 생성합니다. 6건 전체의 근거 표와 GenRank 원문 링크는 `docs/episode-2026-12-27.md`.

## 11. 쓴 도구와 AI가 한 범위

- **데이터**: GenRank.com 공개 API v2만 사용 (2026-12-27 한국 인덱스). 다른 외부 데이터·스크래핑 없음.
- **코드 작성 — AI 어시스턴트(Pickle)**: 설계 정리, 폴러·SSR 서버·CSS·JS·테스트·문서 초안 작성과 실행·검증을 도구(터미널·헤드리스 브라우저)로 수행했습니다. 대본 문장은 DB 값 + 고정 템플릿으로 코드가 생성하며, 문장을 손으로 지어내지 않습니다.
- **교차검증(Muse · Gemini Neon/높음)**: 최종 빌드 전에 콘셉트·채점 대응 전략·대본 초안을 **텍스트로만** 보내 검토받고, 지적 16건을 반영했습니다(`docs/cross-validation.md`). 나머지 1건(TTS)은 후속 단계에서 완료했고, 지적을 그대로 따르지 않은 항목(근거 없는 수식어·인과 표현 등)은 기록에 사유를 남겼습니다.
- **음성 합성(TTS)**: 대본 6줄을 한국어 뉴럴 보이스 `ko-kr-podcaster-9`로 합성해 MP3로 인코딩(24kHz 모노 64kbps, 447,596바이트, 실측 **55.87초**). 합성 뒤 실측 길이에 맞춰 자막 타임스탬프를 비례 재계산(`scripts/apply_audio.py`)했고, 음성 파일 자체는 `.gitignore`로 저장소에서 제외했습니다.
- **스크린샷**: Playwright + Chromium 헤드리스(로컬 실행)로 실캡처.
- **사람이 한 일**: 작품 확정, 2026-12-27 실제 API 수집 방향과 한도 절약 기준 제시, 머지·배포·제출 판단.
- **시연 영상**: 라이브 배포본(<https://weekly-flip-radio.onrender.com>)을 Playwright 헤드리스 Chromium으로 조작해 녹화(`scripts/demo_video.py`) — 1920×1080·25fps·88초. 앞뒤 타이틀 카드와 화면 아래 자막 바·커서 표시는 녹화용 오버레이입니다. 재생 버튼을 누른 시각에 맞춰 실제 TTS 음성(55.87초)을 ffmpeg로 입혔고, YouTube에 공개로 올렸습니다: <https://youtu.be/AEKYg8PBSgc>
- **공모전 제출**: GenRank.com 공모전 2027 개발 트랙, 참가 번호 `0847` (마감 2027-01-11 23:59) — 배포 주소·이 커밋·시연 영상·설명 제출.

## 12. 알려진 한계와 다음 단계

1. **음성 TTS 합성(완료)**: `data/audio/2026-12-27.mp3` — **55.87초**, `ko-kr-podcaster-9`. 서버가 `GET /audio/2026-12-27.mp3`로 Range `206` 서빙하고, 플레이어는 `<audio>` 재생 위치에 맞춰 자막을 넘깁니다(음성이 없는 회차는 60초 타이머 폴백). 다만 주간 TTS 합성은 아직 `scripts/apply_audio.py` 수동 실행 단계입니다.
2. **표본 확대**: 오늘은 일요일 한도 때문에 10개 카테고리만 수집(622개 중). 평일 `poller.py scan --max 120`으로 넓히고, `tracked_categories`가 늘면 구독 목록도 자동으로 늘어납니다.
3. **GitHub 연결·배포(완료)**: 공개 저장소 <https://github.com/deviance4/weekly-flip-radio>(`main`) · Render 무료 Web Service <https://weekly-flip-radio.onrender.com> (`render.yaml` Blueprint, Free, region singapore, `main` autoDeploy, 서비스 ID `srv-dco8udkipgvc73emkji0`). `WFR_PUBLIC_URL`을 설정해 canonical·og:image·RSS·.ics가 HTTPS 절대 URL로 나옵니다. 무료 인스턴스는 15분 유휴 후 슬립(첫 응답 콜드 스타트)이고 디스크가 휘발성이라 재시작 때마다 `seed/flips.seed.json`에서 DB를 재구성합니다. 다음 주 회차는 로컬 수집기 → `scripts/build_public_seed.py` → 커밋·푸시로 반영합니다. 시연 영상(YouTube 공개)과 공모전 제출(개발 트랙·참가 번호 0847)까지 마쳤습니다.
4. **아카이브 누적**: 다음 주 측정이 쌓이면 `/archive`와 `/episode/{week}`에 회차가 추가됩니다(테이블·라우트는 지금 그대로 동작).

## 13. GitHub 공개 저장소

- 저장소: <https://github.com/deviance4/weekly-flip-radio> (public, 기본 브랜치 `main`)
- 포함: 소스(`collector/`·`server/`·`common/`·`scripts/`·`tests/`), 문서(`README.md`, `docs/`), 스크린샷(`docs/screenshots/`), 시연 녹화 스크립트(`scripts/demo_video.py`), systemd 유닛, `.env.example`, Render 배포 설정(`render.yaml`·`requirements.txt`), 공개 시드(`seed/flips.seed.json` — 공개 응답 테이블 9개만), 이번 주 공개 음성(`assets/audio/2026-12-27.mp3`)
- 제외(`.gitignore`): `data/flips.db`·`data/raw/`·`data/audio/`(로컬 합성 출력)·`.env`·`*.key`·`assets/fonts/`(빌드 시 다운로드)·`__pycache__/`·`scratch/`·`.cache/` — 저장소에는 API 키·개인정보·수집 로그(`api_calls`)·ETag 본문 캐시(`http_cache`)가 들어가지 않습니다.
- 공개 전 점검: 추적 파일 전체를 API 키 접두사·전화번호·이메일·생년월일·주소·비밀번호 패턴으로 전수 검색해 0건을 확인했습니다. `scripts/build_public_seed.py`도 시드를 쓸 때 키 접두사·`Bearer` 헤더·이메일·전화번호·주민번호 패턴을 스캔해 걸리면 실패합니다.

---

출처: GenRank.com — 이 서비스가 보여주는 순위·점수·언급률은 GenRank.com 공개 API v2 응답입니다. GenRank.com 순위는 AI 서비스 답변에서 이름이 오른 정도를 잰 것이며 제품의 품질이나 판매 순위가 아닙니다.
