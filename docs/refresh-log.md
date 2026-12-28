# 복붙 감별소 — 주간 갱신 기록 (docs/refresh-log.md)

GenRank.com 주간 측정(일요일 00:00~01:36 KST) 완료 후 매주 일요일 02:00 KST(`cron: '0 17 * * 6'`)에
GitHub Actions `.github/workflows/weekly-refresh.yml`이 실행한 기록입니다.
수집기는 실행 끝에 이 파일과 `data/refresh-log.json`에 한 줄을 남깁니다.

- 2026-12-28T00:05:00Z · 측정 주 **2026-12-27** · 호출 23회 · 일 한도 잔여 918/1000 · 월 잔여 9893 · 질문 45개 · 응답 263개 · 수동 실행 (Pickle 주간 스케줄 — v2 S4 수집: 45질문·6표면 원문·인용)
- 2026-12-28T00:47:00Z · 측정 주 **2026-12-27** · HTTP 75회(일 한도 161단위 차감, 잔여 757/1000 · 월 잔여 9872) · 질문 100개 · 응답 600개 · 수동 실행 (v3 S1 실측 기준선 확장: 11개 추적 카테고리 활성 질문 100개 × 6표면 = 600응답 + `/categories/{key}/citations` by_model 11 + `/matrix` 11 + `/sources` + `/models`, `findings_snapshot` 자동 재계산. 첫 수집 후 활성 질문 필터·60개 풀 보정으로 3회 이어받기)

> GitHub Actions(`weekly-refresh.yml`) 실제 실행 기록은 워크플로 활성화 후 아래에 자동으로 추가됩니다.
