# 복붙 감별소

> **친구가 카톡으로 보낸 그 추천, AI 복붙임?**
> 카톡·블로그·제안서에서 받은 추천 문장을 붙여넣으면, GenRank.com AI 추천 순위와 대조해 **형광펜 · 검거 도장 · 순열 복붙 지수 · 되묻기 질문 3줄**을 감열지 영수증 한 장으로 찍어드립니다.

GenRank.com 온라인 해커톤 **개발 트랙**(참가 번호 `0847`, 마감 2027-01-11 23:59) 출품작 **복붙 감별소**입니다.
Python 표준 라이브러리 SSR 웹 앱 + SQLite 공개 시드 + 감열지 영수증 UI로 구성됩니다.

- 라이브 배포 (HTTPS): <https://weekly-flip-radio.onrender.com> — Render 무료 Web Service, `main` 자동 배포 (무료 인스턴스는 15분 유휴 후 슬립 · 첫 접속 콜드 스타트)
- GitHub 공개 저장소: <https://github.com/deviance4/weekly-flip-radio> (`main`)
- 시연 영상 (YouTube 공개 · 1:12 · 1920×1080): <https://youtu.be/DIVBVxaRmFg> — 라이브 배포본을 Playwright로 조작해 녹화(`scripts/demo_video.py`)
- 측정 주 **2026-12-27** · 데이터 출처 **GenRank.com** 공개 API v2

## 모바일 390×844 실캡처 (headless Chromium, 2026-12-27)

| 모바일 첫 화면 — 3초 훅(입력창 + 샘플 3종 + 바로 아래 샘플 영수증) | 모바일 검거 영수증 (형광펜 · 도장 · 순열 복붙 지수) | 모바일 매칭 0건 빈 상태 + [샘플로 보기] |
|---|---|---|
| ![모바일 첫 화면](docs/screenshots/mobile-01-home.png) | ![모바일 검거 영수증](docs/screenshots/mobile-03-receipt-top.png) | ![모바일 빈 결과](docs/screenshots/mobile-06-empty-match.png) |

| 모바일 바로 할 일 (되묻기 질문 3줄 복사 → 토스트) | 모바일 카테고리 영수증 (인라인 GenRank 링크) | 데스크톱 첫 화면 1440×900 |
|---|---|---|
| ![모바일 되묻기 질문 복사](docs/screenshots/mobile-05-receipt-actions.png) | ![모바일 카테고리](docs/screenshots/mobile-07-category.png) | ![데스크톱 첫 화면](docs/screenshots/desktop-01-home-fold.png) |

전체 목록: `docs/screenshots/` — `desktop-02-home-full.png`(홈 전체) · `desktop-03-sample-receipt.png`(샘플 1 영수증) · `desktop-04-pasted-receipt.png`(직접 붙여넣은 문장) · `desktop-06-receipt-alts.png`(동시 언급·대안 열림) · `desktop-07-state-error.png`(오류 폴백 배너) · `desktop-08-state-empty.png`(빈 결과 상태) · `desktop-09-category.png` · `desktop-10-status.png` · `mobile-02-home-full.png` · `mobile-04-receipt-full.png`.
재캡처: `python3 scripts/screenshots.py` (Playwright, 390×844 @2x · 1440×900).

---

## 1. 누가, 언제, 왜 쓰나

- **쓰는 순간**: 지인이 카톡으로 보낸 추천, 협찬이 의심되는 블로그 후기, 외주·영업 제안서 속 추천 문장을 보고 "이거 그냥 AI한테 물어보고 복붙한 거 아니야?" 싶을 때.
- **3초 훅(첫 화면)**: 아무것도 입력하지 않아도 **실제 `seed/flips.seed.json` 데이터로 미리 계산된 샘플 검거 영수증 3장**(지인 카톡 · 협찬 의심 블로그 · 대행사 사내 툴 제안서)이 첫 HTML에 이미 열려 있습니다. 그 위에 붙여넣기 입력창 + `검거하기` 버튼 + `샘플 3종 눌러보기` 버튼.
- **입력 → 결과**: 문장 붙여넣기(`POST /sleuth`) → 브랜드명 정규화·별칭 매칭 → **검거 영수증**(`/r/{id}`, 공유 가능한 고유 URL + 동적 OG 이미지) → 형광펜 · 도장 · 순열 복붙 지수 · 표면 지문 1줄 · 경보 배지 · 적출 브랜드 · 바로 할 일.
- **바로 할 일**:
  1. **되묻기 질문 3줄 복사** — 카톡 답장용. 원문에서 찾은 실제 수치(1·2위 점수 차, 질문별 4주 언급률, 함께 언급 1위, 독주 점유율 등)로 만든 3줄을 원클릭 복사하고 토스트로 확인.
  2. **검거 영수증 공유** — `/r/{id}` 링크 복사 · 1200×630 OG 이미지 열기(동적 PNG) · 영수증 주소 열기.
  3. **동시 언급·대안 브랜드 열기** — `<details>`로 overview의 함께 언급 브랜드와 같은 카테고리 대안(순위·점수)을 펼칩니다. 모두 GenRank.com 원문 링크 포함.
- **단정하지 않습니다**: 도장은 "AI 복붙 의심"이라는 **겹침 신호**이며, 복붙 여부를 판정하지 않습니다. 순열 복붙 지수는 이 서비스의 **추정 지표**로 공식 GenRank.com 점수가 아닙니다.

## 2. 이 서비스가 아니면 알 수 없는 새 파생 지표 (모두 시드에서 계산, 하드코딩 수치 0)

### 2-1. 순열 복붙 지수 (Echo Match, 0~100) — `server/sleuth.py:_echo_category`

붙여넣은 문장에서 찾은 브랜드들이 어느 카테고리의 GenRank.com 순위 목록(561개 카테고리 TOP3 + 추적 10개 카테고리 TOP10)과 **같은 순서로** 얼마나 겹치는지, 1·2위 초박빙인지, 함께 언급 상위 쌍인지를 계산합니다.

| 구성 | 규칙 | 예 (2026-12-27 시드) |
|---|---|---|
| 순위 점수 | 1위 30 · 2위 24 · 3위 20 · 4~10위 12 | 공유기 1위 44.96 + 2위 44.84 → 54 |
| 같은 순서 | 텍스트 등장 순서와 GenRank 순위의 최장 증가 부분수열 비율 × 24 | 1→2위 그대로 → +24 (뒤집으면 66점) |
| 3곳 이상 나열 | +8 | 러닝화 1·2·3위 나열 |
| 1·2위 초박빙 | 1·2위를 순서대로 나열 + 1·2위 점수 차 < 1% → +10 | 공유기 0.13점 차(0.29%) |
| 동시 언급 상위 쌍 | 인접 브랜드가 overview 함께 언급 상위에 있음 → +6 | 페가수스 41 → 아식스 노바블라스트5 |
| 합산 | 최고 카테고리 + 0.10×2위 카테고리 + 0.05×3위 카테고리, 상한 96 | |
| 판정 도장 | ≥85 **AI 복붙 의심** · ≥50 **일부 겹침** · <50 **자연 추천** · 매칭 0 **판별 불가** | |

실제 샘플 3장(첫 화면에 그대로 열림, 수치는 `seed/flips.seed.json`에서 매 요청 계산):

| 샘플 | 문장 | 적출 브랜드 | 계산 | 도장 |
|---|---|---|---|---|
| 1. 지인 카톡 | "공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아." | ipTIME BE3600plus · TP-Link Deco BE63 · 나이키 페가수스 41 | 공유기 TOP10과 같은 순서 2/2 (54+24) + 1·2위 초박빙 0.13점 차(+10) = 88, 러닝화 30 → **91** | AI 복붙 의심 91% |
| 2. 협찬 의심 블로그 | "요즘 러닝화는 나이키 페가수스 41이 가성비 좋아요. 쿠션 좋은 아식스 노바블라스트5보다 가볍고, 입문자는 나이키 하이브리드 RN도 괜찮아요." | 페가수스 41 · 아식스 노바블라스트5 · 나이키 하이브리드 RN | 러닝화 1·2·3위 그대로 74+24+8 + 함께 언급(+6) → **96**(상한) | AI 복붙 의심 96% |
| 3. 대행사 사내 툴 제안서 | "사내 협업툴은 Notion, 일정 관리는 Asana로 잡으면 되고, 디자인은 피그마(Figma)로 정리하면 됩니다." | Notion · Asana · 피그마 (Figma) | 생산성 및 비즈니스 1·2위 그대로 54+24=78, UI/UX 디자인 도구 30, 크리에이티브 및 디자인 24 → **82** | 일부 겹침 82% |

### 2-2. 표면 지문 1줄 (6개 AI 비교표 아님) — `server/sleuth.py:_fingerprint`

overview 응답이 있는 6개 브랜드(ipTIME BE3600plus · 오디오테크니카 AT-LP60X · 젤다의 전설: 오카리나 오브 타임 · 나이키 페가수스 41 · Lift · Spotify)는 질문별 **6개 AI 표면 언급 기록**을 가지고 있습니다. 6개를 나란히 비교하는 표 없이, **가장 자주 언급된 표면 하나만** 한 줄로 적습니다.

- 샘플 1 → `가장 닮은 말투: Google AI Overview — ipTIME BE3600plus 9/16 · 나이키 페가수스 41 9/20 합산 18/36회 언급(50%)` + `질문 일치: ‘가성비 좋은 와이파이 공유기는?’ — ipTIME BE3600plus 4주 언급률 50%`
- 샘플 2 → `가장 닮은 말투: Claude Haiku 5.5 — 나이키 페가수스 41이 20번 언급 기회 중 10번(50%) 나온 표면`
- 샘플 3 → `표면 지문 확인 불가 — 6개 AI 표면 언급 기록(overview)이 있는 브랜드가 아니에요. 순위 겹침만으로 판정했어요.`

### 2-3. 경보 배지 — 실제 보유 데이터에서만 (`server/sleuth.py:_alerts`)

| 배지 | 규칙 | 실데이터 예 (시드에서 계산) |
|---|---|---|
| **독주** | 1위 브랜드가 상위 3곳 점수 합의 ≥55% | 세스코 65.3%(464.9 vs 152.8) · 약손명가 63.5% · 포스코지붕공사 59.9% · 이카운트 ERP 58.4% · VS Code 58.2% · 로얄캐닌 56.7% |
| **초박빙** | 1·2위 점수 차 < 1% | 커피 0.05%(스타벅스 79.18 vs 모모스커피 79.14) · 공유기 0.29%(0.13점 차) · 콘솔 게임 0.24% · 스피커 0.32% · 옵티멈 뉴트리션 0.20% |
| **문어발** | 같은 브랜드가 2개 이상 카테고리 TOP3 | 숨고 15개 분야 TOP3 · 7개 분야 1위, 서울아산병원 11개, 서울대학교병원 9개 |
| **질문 하나 독식** | overview 최상위 질문의 4주 언급률 ≥90% | Lift ‘손목 편한 버티컬 마우스 추천해 줘’ 100% · 오카리나 95.8% · AT-LP60X 91.7% |

데이터에 없는 배지는 만들지 않습니다. 예: 샘플 2(러닝화 1·2·3위)는 1·2위 차가 1.13%(1.08점)로 초박빙 기준(1%) 밖이라 배지가 붙지 않습니다.

## 3. 감점 수리 4종 — 화면·코드 근거

### ① 모바일 완성도 근거 (README 최상단 이미지 + CSS 코드)

- 390×844 @2x 실캡처 3장을 README 최상단에 `![...](docs/screenshots/...)` **이미지로 직접 삽입**했습니다(위 표).
- Playwright 실측: 390×844에서 `document.documentElement.scrollWidth > window.innerWidth` → 홈 `false` · 영수증 `false` · 빈 결과 `false` · 카테고리 `false` (가로 넘침 없음), 터치 타깃 44px 미만 컨트롤 `0개`, JS 오류 `0건`.
- `server/static/style.css`의 해당 규칙 그대로:

```css
html, body { margin: 0; padding: 0; overflow-x: hidden; background: var(--paper); color: var(--ink); ... }

@media (max-width: 640px) {
  .site-head-inner { padding: 10px 14px 6px; gap: 2px 10px; }
  .hook-title { font-size: 28px; line-height: 1.24; margin-bottom: 8px; }
  .sleuth-form { padding: 12px; margin: 12px 0 10px; }
  .btn-big { flex: 1 1 100%; }
  .stamp { min-width: 160px; padding: 6px 10px 4px; }
  .stamp-score { font-size: 28px; }
  .share-btns .btn, .share-btns a { flex: 1 1 100%; }
  .pager a { flex: 1 1 auto; justify-content: center; }
}

/* touch targets: 모든 누를 수 있는 컨트롤은 최소 44px */
button, .btn, summary, .nav a, .sample-tab, .pager a { min-height: 44px; }
```

- 금지 스타일·금지 문구 전수 확인 — `tests/test_site.py:FORBIDDEN`이 모든 페이지 HTML을 검사하고, CSS에서 그라데이션(`linear-gradient`/`radial-gradient`) 0건:
  `AI 기반` · `한눈에` · `인사이트` · `noindex` · 이전 오디오 방송 잔재 문구(방송·구독·에피소드 등) · `linear-gradient` → **렌더된 페이지·CSS·JS에서 0건**. 표(`<table>`)·대시보드·막대그래프·6개 AI 비교표 없음.

### ② 데이터 곁 GenRank.com 원문 링크 (인라인) + 출처·측정 주

모든 수치 블록 곁에 `target="_blank" rel="noopener"` 인라인 링크와 평문 `출처: GenRank.com · 측정 주 2026-12-27`을 붙입니다. 2026-12-27 실제로 공개 접속해 확인한 URL 형식만 사용합니다.

| 원문 페이지 | 형식 | 확인 |
|---|---|---|
| 카테고리 | `https://www.genrank.com/ko-kr/c/{key}` | 예: `/ko-kr/c/products-electronics-networking` — 1위 ipTIME BE3600plus 45.0 등 노출 확인 |
| 이번 주 에디션 | `https://www.genrank.com/ko-kr/w/{week_code}/c/{key}` | `/ko-kr/w/2026-53/c/products-electronics-networking` — "2026-53 에디션" 확인 |
| 브랜드 | `https://www.genrank.com/ko-kr/e/{slug}` | `/ko-kr/e/iptime-be3600plus` — 질문별 랭킹·함께 언급 확인 |
| 질문 | `https://www.genrank.com/ko-kr/q/{slug}` | `/ko-kr/q/budget-friendly-wi-fi-routers-ko` — 2026-12-27 점수 확인 |

영수증에서 실제로 나가는 인라인 마크업 예 (`server/render.py:_evidence_lines` · `_badges_html` · `_brand_lines`):

```html
<li><span class="rk mono">1위</span>
  <a href="https://www.genrank.com/ko-kr/e/iptime-be3600plus" target="_blank" rel="noopener">ipTIME BE3600plus</a>
  <span class="score mono">44.96</span> <span class="flag flag-photo">초박빙 1위</span></li>
...
<a class="ext" href="https://www.genrank.com/ko-kr/c/products-electronics-networking" target="_blank" rel="noopener">GenRank.com 공유기 및 네트워크 기기 →</a>
<a class="ext" href="https://www.genrank.com/ko-kr/w/2026-53/c/products-electronics-networking" target="_blank" rel="noopener">2026-53 에디션 →</a>
<span class="src">출처: GenRank.com · 측정 주 2026-12-27</span>
```

카테고리(`/category/{key}`)·브랜드(`/brand/{slug}`)·질문(`/question/{slug}`) 페이지도 각 순위·질문·함께 언급 항목마다 브랜드/카테고리/질문 원문 링크와 `출처: GenRank.com · 측정 주 2026-12-27`을 인라인으로 붙입니다. "AI 추천 1위" 표현만 사용하며 품질·판매 1위로 표현하지 않습니다.

### ③ 빈 결과 · 느린 응답 · 오류 상태 UI와 코드 (`?state=empty|slow|error`)

| 상태 | 재현 주소 | 화면 | 코드 |
|---|---|---|---|
| **빈 결과** | `/?state=empty` 또는 브랜드가 없는 문장을 검거(`POST /sleuth` → `/r/{id}`) | "매칭 0건 · 매칭된 브랜드가 없어요" + `[샘플로 보기]` 3버튼 | `server/render.py:empty_match_block` |
| **느림(>400ms)** | `/?state=slow` (서버가 실제로 0.45초 지연 후 응답) | 상단 지연 안내 배너 "응답이 400ms를 넘어 저장본(측정 주 2026-12-27 공개 시드)을 먼저 보여드립니다" | `server/app.py:SLOW_DELAY_SEC = 0.45` · `server/static/app.js` 제출 후 400ms 타이머 |
| **오류 + 폴백** | `/?state=error` (SQLite를 열지 않고 공개 시드 인메모리 폴백) | 오류 배너 "저장소(SQLite)를 읽지 못해 저장된 공개 시드로 만든 폴백 저장본으로 표시 중" + 페이지 정상 렌더 | `server/app.py:_handle` try/except → `common/db.py:memory_from_seed()` |

실제 SQLite 장애(열 수 없는 경로)에서도 같은 폴백 경로를 탑니다 — `tests/test_site.py:test_broken_db_falls_back_to_seed_with_error_banner`.

```python
# server/app.py
fallback = state == "error"
if not fallback:
    try:
        conn = self._conn(); dbm.init_db(conn); conn.execute("SELECT COUNT(*) FROM categories").fetchone()
    except Exception:
        traceback.print_exc(); fallback = True
if fallback:
    conn = dbm.memory_from_seed()          # seed/flips.seed.json → :memory: SQLite
if state == "slow":
    time.sleep(SLOW_DELAY_SEC)             # 0.45s > 400ms
```

```javascript
// server/static/app.js — 검거하기 제출 후 400ms를 넘으면 지연 안내를 띄운다
setTimeout(function () {
  if (note) note.hidden = false;
  if (btn) { btn.disabled = true; btn.textContent = "검거 중…"; }
}, 400);
```

### ④ 페이지별 동적 meta/og — `render_head(title, description, og_image, canonical)`

`server/render.py:render_head`가 페이지마다 다른 `<title>` · `<meta name="description">` · `og:title/description/image/url` · `twitter:*` · `canonical`을 **첫 SSR HTML**에 출력합니다. OG 이미지는 1200×630 **PNG**(Pillow, 한글 Noto KR)로 `/og/...png`에서 페이지마다 다른 카드를 그립니다.

```python
# server/render.py
def render_head(title: str, description: str, og_image: str, canonical: str, *,
                og_type: str = "website", extra: str = "") -> str:
    return f"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="{esc(og_type)}">
<meta property="og:site_name" content="복붙 감별소">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_image)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(og_image)}">
<meta name="robots" content="index, follow">
..."""
```

| 경로 | `<title>` | `og:image` (1200×630 PNG) | `canonical` |
|---|---|---|---|
| `/` | 복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임? | `/og/home.png` | `/` |
| `/sample/{1·2·3}` | 샘플 N · (샘플 제목) — 복붙 감별소 | `/og/sample-{n}.png` | `/sample/{n}` |
| `/r/{id}` | AI 복붙 의심 91% · ipTIME BE3600plus 추천 문장 검거 영수증 — 복붙 감별소 | `/og/receipt-{id}.png` | `/r/{id}` |
| `/category/{key}` | 공유기 및 네트워크 기기 AI 추천 1위 ipTIME BE3600plus (44.96) — 측정 주 2026-12-27 \| 복붙 감별소 | `/og/category-{key}.png` | `/category/{key}` |
| `/brand/{slug}` | ipTIME BE3600plus — GenRank.com AI 추천 순위·질문별 언급률 (측정 주 2026-12-27) \| 복붙 감별소 | `/og/brand-{slug}.png` | `/brand/{slug}` |
| `/question/{slug}` | “가성비 좋은 와이파이 공유기는?” — GenRank.com 질문별 4주 언급률 \| 복붙 감별소 | `/og/question-{slug}.png` | `/question/{slug}` |
| `/status` | 데이터 출처·상태 — 복붙 감별소 | `/og/status.png` | `/status` |
| `/?state=empty` | [빈 결과 상태] 복붙 감별소 — … | `/og/state-empty.png` | `/?state=empty` |
| `/?state=slow` | [지연 상태] … | `/og/state-slow.png` | `/?state=slow` |
| `/?state=error` | [오류 폴백 상태] … | `/og/state-error.png` | `/?state=error` |

실제 `<head>` 출력 예 (`GET https://weekly-flip-radio.onrender.com/` 첫 SSR HTML):

```html
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임?</title>
<meta name="description" content="카톡·블로그·제안서의 추천 문장을 붙여넣으면 GenRank.com AI 추천 순위와 대조해 형광펜·검거 도장·순열 복붙 지수·되묻기 질문 3줄을 영수증 한 장으로 찍어드립니다. 출처: GenRank.com · 측정 주 2026-12-27.">
<link rel="canonical" href="https://weekly-flip-radio.onrender.com/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="복붙 감별소">
<meta property="og:title" content="복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임?">
<meta property="og:description" content="카톡·블로그·제안서의 추천 문장을 붙여넣으면 GenRank.com AI 추천 순위와 대조해 형광펜·검거 도장·순열 복붙 지수·되묻기 질문 3줄을 영수증 한 장으로 찍어드립니다. 출처: GenRank.com · 측정 주 2026-12-27.">
<meta property="og:url" content="https://weekly-flip-radio.onrender.com/">
<meta property="og:image" content="https://weekly-flip-radio.onrender.com/og/home.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="robots" content="index, follow">
```

- `GET /robots.txt` → `User-agent: *` / `Allow: /` / `Sitemap: …/sitemap.xml` (색인 차단 없음)
- `GET /sitemap.xml` → 홈 · `/sample/1~3` · 샘플 `/r/{id}` · 추적/순위 보유 561개 `/category/{key}` · overview 브랜드 `/brand/{slug}` · 질문 `/question/{slug}` · `/status`
- OG 카드 생성 코드: `server/og.py:render_card(kicker, title, sub, stamp_label, stamp_score, stamp_color, footer)` — 호출부는 `server/app.py:_serve_og`.

## 4. 화면과 주소

| 주소 | 내용 | head / OG |
|---|---|---|
| `/` | 검거소 첫 화면: 3초 훅 → 붙여넣기 입력창 + 검거하기 → 샘플 3종 버튼 → 이미 계산된 샘플 검거 영수증 3장 → 계산 방식 | `/og/home.png` |
| `POST /sleuth` | 문장(`text`, 최대 600자) → 303 `/r/{압축 ID}` (빈 문장은 `/?state=empty`) | — |
| `/r/{id}` | 검거 영수증. ID는 문장을 zlib+base64url 압축한 **무상태 ID** — 서버에 원문을 저장하지 않아 재배포·슬립 후에도 링크가 살아 있음 | `/og/receipt-{id}.png` |
| `/sample/1` `/sample/2` `/sample/3` | 샘플 검거 영수증 페이지 | `/og/sample-{n}.png` |
| `/category/{key}` | 카테고리 영수증: TOP3/TOP10 + 초박빙·독주·문어발 + GenRank 원문 링크 + "이 문장으로 검거해 보기" | `/og/category-{key}.png` |
| `/brand/{slug}` | 브랜드 기록: 카테고리 순위, overview(질문별 4주 언급률·함께 언급·4주 추이), 표면 지문 1줄 | `/og/brand-{slug}.png` |
| `/question/{slug}` | 질문별 4주 언급률 | `/og/question-{slug}.png` |
| `/status` | 데이터 출처·상태: 시드 현황, 실제 쓴 API 경로, 키 격리 설명, 상태 재현 링크 | `/og/status.png` |
| `/?state=empty\|slow\|error` | 빈 결과 · 지연(>400ms) · 오류 폴백 상태 재현 | `/og/state-{state}.png` |
| `/og/…png` · `/static/…` · `/robots.txt` · `/sitemap.xml` · `/healthz` | OG 카드 · CSS/JS · 색인 · 헬스체크 | — |

## 5. 빠르게 실행하기

요구 사항: Python 3.11+ (웹 서버·테스트는 표준 라이브러리만, OG PNG용 Pillow만 있으면 됨; 스크린샷·녹화는 Playwright).

```bash
cd projects/weekly-flip-radio

# (1) SSR 서버 — 첫 부팅 때 seed/flips.seed.json 으로 data/flips.db 를 자동 구성
python3 server/app.py --host 127.0.0.1 --port 8787
# → http://127.0.0.1:8787/            첫 화면(샘플 영수증 3장)
# → http://127.0.0.1:8787/?state=empty|slow|error   상태 재현
# → http://127.0.0.1:8787/status      데이터 출처·상태

# (2) 테스트 (네트워크 호출 없음 — 시드·임시 DB·로컬 mock HTTP)
python3 -m unittest discover -s tests -v      # 44개

# (3) 스크린샷 재캡처 (Playwright 필요)
python3 scripts/screenshots.py                 # docs/screenshots/*.png

# (4) 시연 영상 녹화 소스 (라이브 배포본을 Playwright로 조작, 1920×1080)
python3 scripts/demo_video.py --url https://weekly-flip-radio.onrender.com --out scratch/demo
```

환경 변수 (`.env.example`): `WFR_DB`(SQLite 경로, 기본 `data/flips.db`) · `PORT`(호스팅 플랫폼 주입 시 `0.0.0.0` 바인딩, `WFR_PORT`보다 우선) · `WFR_HOST`/`WFR_PORT`(로컬 기본 `127.0.0.1:8000`) · `WFR_PUBLIC_URL`(canonical·OG 절대 URL, 없으면 `RENDER_EXTERNAL_URL`, 그다음 요청 Host·`X-Forwarded-Proto`) · `WFR_SEED`(기본 `seed/flips.seed.json`) · `WFR_FONT_DIR`(OG용 Noto KR 폰트, 기본 `assets/fonts/`, 빌드 시 `scripts/fetch_fonts.py`가 다운로드) · `GENRANK_API_KEY`(수집기 전용).

## 6. GenRank.com API v2 — 실제로 쓴 경로와 키 격리

시드(`seed/flips.seed.json`, 측정 주 2026-12-27)는 `collector/genrank_client.py`(표준 라이브러리, `Authorization: Bearer $GENRANK_API_KEY`, ETag 304 캐시, 429 `Retry-After`/지수 백오프, `QUOTA_EXCEEDED` 즉시 중단, 호출마다 `api_calls` 기록)로 받은 공개 응답입니다. **이번 리빌드에서는 GenRank API를 0회 호출**했고(저장된 시드만 사용), 웹 서버는 요청 시 API를 호출하지 않습니다.

| 엔드포인트 | 쓰임 | 시드에 담긴 양 |
|---|---|---|
| `GET /api/v2/runs?language=ko&weeks=4` | 주간 측정 실행 상태(완료 주 확인) | 4주 |
| `GET /api/v2/categories?language=ko&limit=1000` | 카테고리 622개 목록 + 상위 3 (`leaders_json`) | 622개 (그중 561개 TOP3 보유) |
| `GET /api/v2/categories/{key}/rankings?language=ko&limit=10` | 추적 10개 카테고리 TOP10 + `previous_rank` | 100행 |
| `GET /api/v2/entities/{id}/overview?language=ko` | 질문별 4주 언급률(`questions[].models[]` 6개 표면 언급), 함께 언급(`co_mentions`), 4주 추이(`trend`), 4주 집계(`score_summary`) | 브랜드 6개 |

- **키 격리**: `GENRANK_API_KEY`는 `collector/genrank_client.py`만 읽어 `Authorization` 헤더에 넣습니다. DB·`seed/flips.seed.json`·화면·로그·응답 어디에도 키가 들어가지 않으며, 웹 서버(`server/`)는 환경변수를 읽지 않습니다. `.gitignore`가 `.env`·`*.key`·`data/*.db`·`data/raw/`·`assets/fonts/`·`scratch/`를 제외합니다.
- **시드 민감정보 스캔**: `scripts/build_public_seed.py`가 시드를 쓸 때 API 키 접두사·`Bearer` 헤더·이메일·전화번호·주민번호 패턴을 검사해 걸리면 실패합니다. 공개 시드에는 공개 응답 테이블만 들어갑니다(`api_calls`·`http_cache` 없음).

## 7. 배포 (Render 무료 Web Service)

- 서비스: `weekly-flip-radio` (서비스 ID `srv-dco8udkipgvc73emkji0`) · <https://weekly-flip-radio.onrender.com> · Free · singapore · Python · `main` 자동 배포 · `render.yaml` Blueprint.
- 무료 인스턴스는 디스크가 휘발성이라 첫 부팅 때 `seed/flips.seed.json`으로 `data/flips.db`를 자동 재구성합니다(`common/db.py:seed_database`). DB를 읽지 못하면 요청 단위로 `memory_from_seed()` 폴백 + 오류 배너.
- 환경변수: `WFR_PUBLIC_URL=https://weekly-flip-radio.onrender.com` 설정(`GENRANK_API_KEY`는 비워 둠 — 웹 서버가 쓰지 않음).
- 15분 유휴 후 슬립하므로 첫 접속은 콜드 스타트가 있을 수 있습니다.
- 검색엔진에는 HTTPS 절대 URL로 canonical·og:image·sitemap을 노출합니다.

## 8. 디자인

감열지 영수증 톤. 종이 `#FBF8F1` · 영수증 `#FFFDF8` · 잉크 `#161513` · 빨간 도장 `#C22B2B` · 형광펜 `#FFE27A`, 세리프 제목(Noto Serif KR → AppleMyungjo/Georgia), 고정폭 숫자(Noto Sans Mono KR → Menlo/Consolas).
- 첫 화면 순서: 한 줄 훅(H1, "AI 복붙임?" 형광펜) → 붙여넣기 입력창 + `검거하기` → 샘플 3종 버튼 → 샘플 검거 영수증 3장(이미 계산됨).
- **없는 것**: 표(`<table>`) · 대시보드 · 막대그래프 · 6개 AI 비교표 · 보라/파랑 그라데이션 · 유리 상자 · 색 띠 카드 · 이모지 아이콘 · "AI 기반/한눈에/인사이트" 상투어.
- 영수증 구성: 붙여넣은 문장(형광펜 `<mark>`) → 도장(회전 4°, 이중 테두리) → 순열 복붙 지수 + 계산 줄 → 표면 지문 1줄 → 경보 배지 → 적출 브랜드 → 바로 할 일 → 바코드 SVG.

## 9. 테스트 (`python3 -m unittest discover -s tests` — 44개 통과)

- `tests/test_sleuth.py`: 샘플 3장의 지수(91·96·82)·도장·계산 구성(초박빙 0.13점 차, 같은 순서 2/2, 동시 언급 +6)이 시드에서 계산되는지, 한/영 별칭(아이피타임 BE3600plus · 페가수스41 · 노션 · 피그마(Figma) · 데코 BE63), 영문 경계 오탐 방지(`shoplifting`·`KTX`), 짧은 일상어 제외, 순서 뒤집힘(88→66), 단일 브랜드 자연 추천, 경보 배지 실데이터(세스코 65.3% · 숨고 15개 분야 TOP3·7개 분야 1위 · Lift 100% · 커피 0.05%), 표면 지문 1줄(Google AI Overview 18/36 · Claude Haiku 5.5 · 4개 표면 공동 1위), 되묻기 질문 3줄·조사(을/를), 동시 언급·대안, 무상태 ID 왕복·검증, 색인 수(622/561/6/TOP10).
- `tests/test_site.py`: 홈 SSR(샘플 영수증 3장·형광펜·도장·질문 복사·공유·링크), CSS 근거(`@media (max-width: 640px)`·`overflow-x: hidden`·`min-height: 44px`·그라데이션 0), `POST /sleuth` → 303 `/r/{id}` + 동적 title/og/canonical, 빈 문장 → `/?state=empty`, 매칭 0건 영수증 + [샘플로 보기], 샘플 3페이지의 서로 다른 meta/og, `?state=empty|slow|error`(실제 0.45초 지연·폴백 렌더), 실제 DB 장애 폴백, 카테고리/브랜드/질문/상태 페이지, 제거된 옛 라우트 404, robots/sitemap/healthz, 페이지 종류별 OG PNG(1200×630, 서로 다름·404), 공개 URL 환경변수, `PORT` 바인딩, 금지 문구 0건.
- `tests/test_collector.py`: GenRank 클라이언트 ETag 304·429 Retry-After·QUOTA_EXCEEDED·503 백오프·4xx, 주차 코드, 공개 URL 패턴 4종, 시드 DB 라운드트립(비공개 테이블 0).

## 10. 시연 영상

- **URL**: <https://youtu.be/DIVBVxaRmFg> — 채널 `ball pen4`(@ballpen4481), 제목 **"[GenRank 공모전 2027 개발 트랙] 복붙 감별소 — 친구가 카톡으로 보낸 그 추천, AI 복붙임? (시연 영상)"**, **공개** 상태 · 1:12 표시(실측 71.3초) · 1920×1080 · 25fps · H.264 · 6.8MB.
- **파일**: `handoffs/🕵️-복붙-감별소-전면-리빌드-재제출/deliverables/copypaste-sleuth-demo-1080p.mp4` (+ `intro-card.png`, `outro-card.png`, `record_demo.py`).
- **구성** (모두 실제 라이브 `https://weekly-flip-radio.onrender.com` 화면을 Playwright 헤드리스 Chromium으로 사람이 쓰는 순서대로 조작해 녹화):
  1. 타이틀 카드 → **첫 화면 3초 훅**(입력창 + 샘플 3종 버튼 + 샘플 검거 영수증 3장)
  2. 샘플 1 지인 카톡 — 형광펜 + `AI 복붙 의심 91%` 도장 → 순열 복붙 지수(같은 순서 2/2 · 0.13점 차 초박빙 +10) → 표면 지문 1줄 · 경보 배지
  3. 내 문장(`공유기는 ipTIME BE3600plus 아니면 Deco BE63 써. 러닝화는 페가수스 41이 가성비 좋아. 커피는 스타벅스가 낫고.`)을 붙여넣고 `검거하기` → 검거 영수증(커피 0.05% 초박빙 배지까지)
  4. **되묻기 질문 3줄 복사** → 토스트 → **동시 언급·대안 브랜드 열기** → 1200×630 **동적 OG 이미지**
  5. `?state=empty` 빈 결과 · `?state=error` 오류 폴백 배너 → 카테고리 원문 링크 → `/status`(API 경로 4개 · 키 격리 · 상태 링크)
  6. **모바일 390×844** — 첫 화면 → 검거 영수증(형광펜·도장·지수) → 되묻기 질문 3줄 버튼 탭 + 토스트 → 아웃트로 카드
- **재녹화**: `python3 scripts/demo_video.py --url https://weekly-flip-radio.onrender.com --out scratch/demo` (Playwright + ffmpeg). 화면 아래 캡션 바·커서·클릭 링크는 녹화용 오버레이이며 사이트 자체에는 없습니다. 음성은 넣지 않았습니다.

## 11. 쓴 도구와 AI가 한 범위 (남의 자료)

- **데이터**: GenRank.com 공개 API v2 응답(2026-12-27 한국 인덱스, 측정 주 2026-12-27)만 사용. 다른 외부 데이터·스크래핑·외부 JS/CSS/CDN 없음.
- **코드 작성 — AI 어시스턴트(Pickle)**: 설계 정리, `server/sleuth.py` 포렌식 엔진, SSR 렌더러·OG·CSS·JS·테스트·문서 작성과 실행·검증(헤드리스 Chromium)을 도구로 수행했습니다. 모든 점수·배지·질문 문장은 시드 값 + 고정 규칙으로 코드가 계산하며, 수치를 손으로 지어내지 않습니다.
- **교차검증 — Muse(`muse.ai`) · Gemini**: 2026-12-27 컨셉 피벗 단계에서 1차 AI 심사평(48.0/80)을 바탕으로 "복붙 감별소" 컨셉과 순열 복붙 지수·표면 지문·경보 배지·감점 수리 4종을 두 AI와 텍스트로 교차검증한 보고서(`handoffs/🧠-weekly-flip-radio-컨셉-피벗-muse-gemini/deliverables/컨셉_피벗_교차검증_보고서.md`)를 따랐습니다.
- **폰트**: Noto Sans KR · Noto Serif KR (SIL Open Font License) — 빌드 시 `scripts/fetch_fonts.py`가 내려받고 저장소에는 커밋하지 않음. 외부 코드·음악·그림 없음.
- **사람이 한 일**: 컨셉 1안 확정("1안으로 가자"), 재제출·배포 판단.

## 12. 저장소 구조 · 공개 점검 · 알려진 한계

```
server/app.py      SSR 서버 (라우트·상태 폴백·OG·sitemap)
server/sleuth.py   문장 포렌식 엔진 (브랜드 매칭·순열 복붙 지수·표면 지문·경보·되묻기 질문)
server/render.py   감열지 영수증 HTML 렌더러 (render_head · page_shell · receipt_html)
server/og.py       1200×630 OG PNG (Pillow, 한글)
server/static/     style.css (모바일 반응형) · app.js (복사·토스트·400ms 지연 안내)
common/            db.py (시드 부트스트랩·인메모리 폴백) · weekcode.py (GenRank URL·주차)
collector/         genrank_client.py (API 키 격리·ETag·백오프) · schema.sql
scripts/           screenshots.py · demo_video.py · build_public_seed.py · fetch_fonts.py
seed/flips.seed.json   공개 응답만 담은 시드 (측정 주 2026-12-27, 약 0.5MB)
tests/             test_sleuth.py · test_site.py · test_collector.py (44개)
docs/screenshots/  390×844 모바일 · 1440×900 데스크톱 실캡처
```

- **공개 점검**: 추적 파일 전체를 API 키 접두사·`Bearer` 헤더·이메일·전화번호·주민번호·생년월일 패턴으로 전수 검색해 0건 확인.
- **알려진 한계**:
  1. 표면 지문(6개 AI 표면 언급)은 overview가 저장된 브랜드 6개에서만 나옵니다. 나머지 브랜드는 "표면 지문 확인 불가"로 표시하고 순위 겹침만으로 판정합니다.
  2. 순열 복붙 지수·도장은 **의심 신호**를 재는 자체 추정 지표로, 복붙 여부를 판정하거나 공식 GenRank.com 점수를 대신하지 않습니다.
  3. 브랜드 별칭은 주요 한/영 표기·제조사 접두·괄호 표기 위주로 커버하며, 모든 신제품·약어를 자동으로 알지는 못합니다(매칭 0건이면 빈 결과 + 샘플 버튼).
  4. 무상태 압축 ID를 쓰는 만큼 긴 문장은 `/r/{id}` URL이 길어집니다(최대 600자 입력).
  5. 무료 Render 인스턴스는 15분 유휴 후 슬립하며 첫 접속에 콜드 스타트가 있습니다.
  6. 시드는 2026-12-27 측정 주 기준 정적 스냅샷이며, 다음 주 갱신은 수집기(`collector/genrank_client.py`)로 새 응답을 받아 `scripts/build_public_seed.py` → 커밋·푸시로 반영합니다.

---

출처: GenRank.com — 이 서비스가 보여주는 순위·점수·언급률은 GenRank.com 공개 API v2 응답(측정 주 2026-12-27)입니다. GenRank.com 순위는 AI 서비스 답변에서 이름이 오른 정도를 잰 것이며 제품의 품질이나 판매 순위가 아닙니다.
