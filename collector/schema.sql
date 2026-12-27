-- 복붙 감별소 — SQLite schema (data/flips.db)
-- All timestamps are stored as ISO-8601 UTC strings unless prefixed with "week_".
-- GenRank.com weeks start Sunday 00:00 KST and are stored as YYYY-MM-DD (week_start).

CREATE TABLE IF NOT EXISTS meta (
  key   TEXT PRIMARY KEY,
  value TEXT
);

-- Weekly measurement runs read from GET /api/v2/runs?language=ko
CREATE TABLE IF NOT EXISTS runs (
  week_start          TEXT PRIMARY KEY,
  run_id              TEXT,
  scope               TEXT,
  language            TEXT,
  status              TEXT,        -- running | completed | failed
  questions_total     INTEGER,
  questions_completed INTEGER,
  started_at          TEXT,
  completed_at        TEXT,
  fetched_at          TEXT
);

-- Category directory read from GET /api/v2/categories?language=ko
CREATE TABLE IF NOT EXISTS categories (
  key          TEXT PRIMARY KEY,
  name_ko      TEXT,
  name_en      TEXT,
  level        INTEGER,
  parent_key   TEXT,
  questions    INTEGER,
  brands       INTEGER,
  leaders_json TEXT,               -- top 3 from the catalog response (current edition)
  catalog_week TEXT,               -- meta.generated_at when the catalog was read
  updated_at   TEXT
);

-- Categories tracked with a TOP10 ranking snapshot (the tracked 10 categories)
CREATE TABLE IF NOT EXISTS tracked_categories (
  key       TEXT PRIMARY KEY,
  name_ko   TEXT,
  source    TEXT,                  -- seed | config | auto-flip
  added_at  TEXT
);

-- One row per category edition read (mirrors the response envelope)
CREATE TABLE IF NOT EXISTS category_snapshots (
  week_start          TEXT NOT NULL,
  category_key        TEXT NOT NULL,
  category_name       TEXT,
  previous_week       TEXT,
  methodology_version TEXT,
  total               INTEGER,
  fetched_at          TEXT,
  PRIMARY KEY (week_start, category_key)
);

-- Ranking snapshot per category and edition (GET /api/v2/categories/{key}/rankings)
CREATE TABLE IF NOT EXISTS rankings (
  week_start     TEXT NOT NULL,
  category_key   TEXT NOT NULL,
  entity_id      TEXT NOT NULL,
  entity_slug    TEXT,
  entity_name    TEXT,
  rank           INTEGER NOT NULL,
  score          REAL,
  previous_rank  INTEGER,          -- rank in the previous kept edition (NULL when new/not comparable)
  fetched_at     TEXT,
  PRIMARY KEY (week_start, category_key, entity_id)
);

-- A "flip": the #1 of a category changed versus the previous kept edition
CREATE TABLE IF NOT EXISTS flips (
  week_start          TEXT NOT NULL,
  category_key        TEXT NOT NULL,
  category_name       TEXT,
  kind                TEXT NOT NULL,   -- flip (previous #1 dethroned) | new_entry (previous_rank NULL)
  new_leader_id       TEXT NOT NULL,
  new_leader_slug     TEXT,
  new_leader_name     TEXT NOT NULL,
  new_leader_score    REAL,
  new_leader_prev_rank INTEGER,
  prev_leader_id      TEXT,
  prev_leader_slug    TEXT,
  prev_leader_name    TEXT,
  prev_leader_score   REAL,
  runner_up_id        TEXT,
  runner_up_slug      TEXT,
  runner_up_name      TEXT,
  runner_up_score     REAL,
  score_gap           REAL,            -- new leader score - runner-up score (same edition)
  prev_week           TEXT,
  detected_at         TEXT,
  PRIMARY KEY (week_start, category_key)
);

-- Evidence behind a flip, from GET /api/v2/entities/{id}/overview?language=ko
CREATE TABLE IF NOT EXISTS entity_overviews (
  entity_id   TEXT PRIMARY KEY,
  slug        TEXT,
  name        TEXT,
  week_start  TEXT,
  fetched_at  TEXT,
  payload     TEXT NOT NULL
);

-- Multi-week top-3 history, from GET /api/v2/categories/{key}/history?language=ko
CREATE TABLE IF NOT EXISTS category_history (
  category_key TEXT NOT NULL,
  week_start   TEXT NOT NULL,          -- latest week the history was read for
  fetched_at   TEXT,
  payload      TEXT NOT NULL,
  PRIMARY KEY (category_key, week_start)
);

-- S4: raw answers per question surface (GET /api/v2/questions/results)
CREATE TABLE IF NOT EXISTS question_results (
  slug          TEXT NOT NULL,
  question_text TEXT,
  week_start    TEXT NOT NULL,
  model_id      TEXT NOT NULL,
  model_name    TEXT,
  response_text TEXT,
  entities_json TEXT,              -- [{"id","slug","name","rank"}] named in that answer
  citations_json TEXT,             -- [{"url","domain","title","type"}]
  PRIMARY KEY (slug, model_id, week_start)
);

-- S3/S4: domains AI answers cited per category and week (GET /api/v2/categories/{key}/citations)
CREATE TABLE IF NOT EXISTS category_citations (
  category_key TEXT NOT NULL,
  week_start   TEXT NOT NULL,
  domain       TEXT NOT NULL,
  type         TEXT,
  responses    INTEGER,
  questions    INTEGER,
  urls_json    TEXT,               -- most cited pages [{"url","title","responses"}]
  PRIMARY KEY (category_key, domain, week_start)
);

-- ETag cache (If-None-Match → 304) and last body for every API URL
CREATE TABLE IF NOT EXISTS http_cache (
  url        TEXT PRIMARY KEY,
  etag       TEXT,
  body       TEXT,
  status     INTEGER,
  fetched_at TEXT
);

-- Every HTTP request the collector made (for quota accounting and the /status page)
CREATE TABLE IF NOT EXISTS api_calls (
  id                    INTEGER PRIMARY KEY AUTOINCREMENT,
  ts                    TEXT NOT NULL,
  endpoint              TEXT NOT NULL,   -- e.g. /categories/products-food-coffee/rankings
  query                 TEXT,
  status                INTEGER,         -- 200, 304, 429, 503, ...
  bytes                 INTEGER,
  duration_ms           INTEGER,
  etag                  TEXT,
  quota_remaining       INTEGER,
  quota_limit           INTEGER,
  quota_month_remaining INTEGER,
  rate_remaining        INTEGER,
  note                  TEXT
);

CREATE INDEX IF NOT EXISTS idx_rankings_cat_week ON rankings (category_key, week_start, rank);
CREATE INDEX IF NOT EXISTS idx_flips_week ON flips (week_start);
CREATE INDEX IF NOT EXISTS idx_api_calls_ts ON api_calls (ts);
CREATE INDEX IF NOT EXISTS idx_question_results_slug ON question_results (slug, week_start);
CREATE INDEX IF NOT EXISTS idx_category_citations_cat ON category_citations (category_key, week_start);
