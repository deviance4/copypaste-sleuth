# 복붙 감별소 — 주간 갱신 기록 (docs/refresh-log.md)

GenRank.com 주간 측정(일요일 00:00~01:36 KST) 완료 후 매주 일요일 02:00 KST(`cron: '0 17 * * 6'`)에
GitHub Actions `.github/workflows/weekly-refresh.yml`이 실행한 기록입니다.
수집기는 실행 끝에 이 파일과 `data/refresh-log.json`에 한 줄을 남깁니다.

- 2026-12-28T00:05:00Z · 측정 주 **2026-12-27** · 호출 23회 · 일 한도 잔여 918/1000 · 월 잔여 9893 · 질문 45개 · 응답 263개 · 수동 실행 (Pickle 주간 스케줄 — v2 S4 수집: 45질문·6표면 원문·인용)
- 2026-12-28T00:47:00Z · 측정 주 **2026-12-27** · HTTP 75회(일 한도 161단위 차감, 잔여 757/1000 · 월 잔여 9872) · 질문 100개 · 응답 600개 · 수동 실행 (v3 S1 실측 기준선 확장: 11개 추적 카테고리 활성 질문 100개 × 6표면 = 600응답 + `/categories/{key}/citations` by_model 11 + `/matrix` 11 + `/sources` + `/models`, `findings_snapshot` 자동 재계산. 첫 수집 후 활성 질문 필터·60개 풀 보정으로 3회 이어받기)

- 2026-12-28 10:03 KST · GitHub Actions `weekly-refresh.yml`을 GitHub 웹 UI(`deviance4` 세션)로 `.github/workflows/weekly-refresh.yml`에 커밋(`2962971`) — 워크플로 활성화. (직전 커밋 `42aa417`은 파일 내용이 잘려 Run #1 `52199380570` 실패 → 웹 UI 업로드로 덮어씀)
- 2026-12-28 10:07 KST · **Actions #2** `workflow_dispatch` (`force=true`, https://github.com/deviance4/copypaste-sleuth/actions/runs/52199838364) — 실패: Run tests 단계 `ModuleNotFoundError: PIL` (러너에 Pillow 없음) → `server/og.py`에 Pillow 없는 CI용 순수 PNG 폴백 추가
- 2026-12-28 10:11 KST · **Actions #3** https://github.com/deviance4/copypaste-sleuth/actions/runs/52200394432 — 실패: Python 3.11 f-string 백슬래시 `SyntaxError`(`server/render.py` nav) → nav 헬퍼 분리
- 2026-12-28 10:13 KST · **Actions #4** https://github.com/deviance4/copypaste-sleuth/actions/runs/52200596336 — 실패: mock 수집기 테스트에 키 환경변수 없음 → `tests/test_v2.py`에 로컬 더미 키 기본값
- 2026-12-28 10:15 KST · **Actions #5** https://github.com/deviance4/copypaste-sleuth/actions/runs/52200773094 `workflow_dispatch` (`force=true`) — **테스트 71개 통과**, `Run collector` 단계 실패: 저장소 Secret `GENRANK_API_KEY` 미등록(`RuntimeError: GENRANK_API_KEY is not set`) — GitHub 웹 UI 비밀값 입력 자동 주입 실패 → 같은 날 10:45 KST 저장소 Secret `GENRANK_API_KEY` 등록(볼트 값 직접 주입, 평문 미노출)
- 2026-12-28 10:48 KST · **Actions #6** `workflow_dispatch` (`force=true`) https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314 — **전 단계 성공**: 테스트 71개 통과 → 수집기 36회 호출 · S4 질문 45개·응답 263개 · `findings_snapshot` 재계산(질문 100개·응답 600개, 4곳 이상 합의 24.0%·공통 인용 0개 99/100 유지) · 일 한도 잔여 678/1000 · 월 잔여 9875 → 시드·브랜드 사전·`docs/refresh-log.md` 커밋 `3317814`(`주간 자동 갱신: GenRank 측정 주 2026-12-27 (weekly-refresh.yml)`) 푸시 → Render Auto-Deploy. **이 실행부터 GitHub Actions가 저장소 Secret으로 정상 수집·커밋합니다.**

> GitHub Actions(`weekly-refresh.yml`)가 수집까지 성공하는 실행부터 이 아래에 자동으로 추가됩니다.
- 2026-12-28T01:49:04Z · 측정 주 **2026-12-27** · 호출 36회 · 일 한도 잔여 678/1000 · 월 잔여 9875 · 질문 100개 · 응답 600개 · Actions Run <https://github.com/deviance4/copypaste-sleuth/actions/runs/52204765314>
