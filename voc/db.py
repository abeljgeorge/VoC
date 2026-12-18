"""SQLite layer: schema, connection, run-log and content-hash cache helpers.

Design invariants served here:
  I1/I2  counts & quotes live in their own computed tables (stage 4 fills them).
  I5     every stage is idempotent: `cache_hit()` lets the orchestrator skip a
         stage whose input_hash already has an 'ok' run_log row.
"""
from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from . import config

# --- Schema -----------------------------------------------------------------
# One statement per table so SQLite can execute the whole script at once.
SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
  id          TEXT PRIMARY KEY,
  source      TEXT NOT NULL,
  source_id   TEXT,
  created_at  TEXT,
  text        TEXT NOT NULL,
  lang        TEXT,
  metadata    TEXT,
  company     TEXT,
  market      TEXT,
  url         TEXT
);

CREATE TABLE IF NOT EXISTS clean_items (
  id            TEXT PRIMARY KEY REFERENCES items(id),
  text_redacted TEXT NOT NULL,
  lang          TEXT NOT NULL,
  is_duplicate  INTEGER NOT NULL DEFAULT 0,
  dup_of        TEXT
);

CREATE TABLE IF NOT EXISTS pain_points (
  id           TEXT PRIMARY KEY,
  item_id      TEXT NOT NULL REFERENCES items(id),
  issue        TEXT NOT NULL,
  feature_area TEXT NOT NULL,
  severity     TEXT NOT NULL,
  quote        TEXT NOT NULL,
  journey_stage TEXT
);

CREATE TABLE IF NOT EXISTS themes (
  id      TEXT PRIMARY KEY,
  label   TEXT NOT NULL,
  summary TEXT
);

CREATE TABLE IF NOT EXISTS theme_members (
  theme_id      TEXT NOT NULL REFERENCES themes(id),
  pain_point_id TEXT NOT NULL REFERENCES pain_points(id),
  PRIMARY KEY (theme_id, pain_point_id)
);

CREATE TABLE IF NOT EXISTS theme_evidence (
  theme_id   TEXT PRIMARY KEY REFERENCES themes(id),
  n_mentions INTEGER NOT NULL,
  n_total    INTEGER NOT NULL,
  top_quotes TEXT NOT NULL,
  weighted_score REAL,
  low_evidence   INTEGER
);

-- Stage 4: per-theme counts along each reporting dimension (market, source,
-- journey_stage, feature_area, severity, outcome). Distinct items, never model-authored.
CREATE TABLE IF NOT EXISTS theme_breakdown (
  theme_id  TEXT NOT NULL REFERENCES themes(id),
  dimension TEXT NOT NULL,
  value     TEXT NOT NULL,
  n_items   INTEGER NOT NULL,
  PRIMARY KEY (theme_id, dimension, value)
);

-- Stage 4: I2 check result per pain point (quote found verbatim in the text shown).
CREATE TABLE IF NOT EXISTS verified_quotes (
  pain_point_id TEXT PRIMARY KEY REFERENCES pain_points(id),
  verified      INTEGER NOT NULL
);

-- Stage 2 per-item checkpoint: the validated model answer, committed as soon
-- as it arrives, so an interrupted run resumes instead of starting over.
-- key = hash(redacted text, prompt version, model); any change -> new call.
CREATE TABLE IF NOT EXISTS s2_checkpoint (
  item_id    TEXT NOT NULL,
  key        TEXT NOT NULL,
  result     TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (item_id, key)
);

CREATE TABLE IF NOT EXISTS churn_flags (
  item_id    TEXT NOT NULL REFERENCES items(id),
  flag       TEXT NOT NULL,
  method     TEXT NOT NULL,
  confidence REAL,
  PRIMARY KEY (item_id, flag)
);

CREATE TABLE IF NOT EXISTS recommendations (
  id        TEXT PRIMARY KEY,
  rank      INTEGER NOT NULL,
  title     TEXT NOT NULL,
  rationale TEXT NOT NULL,
  theme_ids TEXT NOT NULL,
  status    TEXT NOT NULL DEFAULT 'pending'
);

CREATE TABLE IF NOT EXISTS critic_verdicts (
  rec_id     TEXT NOT NULL REFERENCES recommendations(id),
  attempt    INTEGER NOT NULL,
  verdict    TEXT NOT NULL,
  reason     TEXT,
  created_at TEXT NOT NULL,
  PRIMARY KEY (rec_id, attempt)
);

CREATE TABLE IF NOT EXISTS run_log (
  run_id     TEXT NOT NULL,
  stage      TEXT NOT NULL,
  input_hash TEXT NOT NULL,
  status     TEXT NOT NULL,
  model      TEXT,
  latency_ms INTEGER,
  tokens     INTEGER,
  error      TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dead_letter (
  stage      TEXT NOT NULL,
  item_id    TEXT,
  payload    TEXT,
  error      TEXT,
  created_at TEXT NOT NULL
);

-- Structured public complaints with no free text (e.g. CFPB). Counted in code
-- for volume / trend / outcome; never sent to a model.
CREATE TABLE IF NOT EXISTS public_complaints (
  id               TEXT PRIMARY KEY,
  source           TEXT NOT NULL,
  company          TEXT,
  market           TEXT,
  date_received    TEXT,
  product          TEXT,
  sub_product      TEXT,
  issue            TEXT,
  sub_issue        TEXT,
  company_response TEXT,
  timely           TEXT,
  state            TEXT,
  url              TEXT
);

-- Published complaint STATISTICS (e.g. Indian banks' RBI-mandated annual
-- disclosures). Aggregates, not complaints: shown in code, never modelled.
CREATE TABLE IF NOT EXISTS public_complaint_stats (
  source     TEXT NOT NULL,
  company    TEXT NOT NULL,
  market     TEXT,
  period     TEXT NOT NULL,         -- e.g. FY2024-25
  period_end TEXT,                  -- ISO date, used for the date window
  dimension  TEXT NOT NULL,         -- summary | top_category | ground
  category   TEXT NOT NULL,
  value      INTEGER NOT NULL,
  url        TEXT,
  PRIMARY KEY (source, company, period, dimension, category)
);

CREATE INDEX IF NOT EXISTS ix_run_log_lookup ON run_log(stage, input_hash, status);
"""


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """Open the pipeline DB with sensible pragmas and row access by name."""
    path = Path(path) if path else config.db_path()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create all tables if absent. Safe to call every run."""
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.commit()


# Columns added after a DB may already exist. CREATE TABLE IF NOT EXISTS won't
# add them to an old file, so add any that are missing (all nullable).
_ADDED_COLUMNS = {
    "items": ["company TEXT", "market TEXT", "url TEXT"],
    "pain_points": ["journey_stage TEXT", "extracted_by TEXT"],
    "s2_checkpoint": ["model TEXT"],          # which model answered (fallbacks)
    "dead_letter": ["resolved INTEGER NOT NULL DEFAULT 0"],
    "theme_evidence": ["weighted_score REAL", "low_evidence INTEGER"],
}


def _migrate(conn: sqlite3.Connection) -> None:
    for table, cols in _ADDED_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col in cols:
            if col.split()[0] not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col}")


# --- Hashing / cache --------------------------------------------------------
def content_hash(*parts: object) -> str:
    """Stable sha256 over the given parts. Used for ids and cache keys (I5)."""
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p).encode("utf-8"))
        h.update(b"\x1f")  # unit separator so ("a","b") != ("ab",)
    return h.hexdigest()


def digest_rows(rows: Iterable[tuple]) -> str:
    """Order-independent digest of rows — a stage's input fingerprint."""
    acc = sorted(content_hash(*r) for r in rows)
    return content_hash(*acc)


def cache_hit(
    conn: sqlite3.Connection, stage: str, input_hash: str, deps: Iterable[str] = ()
) -> bool:
    """True if this stage already succeeded on this exact input (I5) and that
    success has not been invalidated since.

    `deps` is accepted for the orchestrator's call signature but not used: an
    upstream re-run whose output is identical leaves this stage's input_hash
    unchanged, and that SHOULD be a cache hit (no 1-hour stage-2 rerun just
    because ingest re-ran). The one case that breaks this — an upstream stage
    deleting this stage's rows because of a foreign key — is handled where it
    happens: that stage calls `invalidate()`.
    """
    row = conn.execute(
        "SELECT 1 FROM run_log WHERE stage=? AND input_hash=? AND status='ok' LIMIT 1",
        (stage, input_hash),
    ).fetchone()
    return row is not None


def invalidate(conn: sqlite3.Connection, stage: str) -> None:
    """Mark a stage's successful runs stale, forcing it to recompute next time.
    Called by a stage that deletes another stage's output rows (FK cleanup).
    Rows are relabelled, not deleted, so the history stays auditable."""
    conn.execute(
        "UPDATE run_log SET status='invalidated' WHERE stage=? AND status='ok'", (stage,)
    )


def log_run(
    conn: sqlite3.Connection,
    *,
    run_id: str,
    stage: str,
    input_hash: str,
    status: str,
    model: str | None = None,
    latency_ms: int | None = None,
    tokens: int | None = None,
    error: str | None = None,
) -> None:
    conn.execute(
        """INSERT INTO run_log
           (run_id, stage, input_hash, status, model, latency_ms, tokens, error, created_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        (run_id, stage, input_hash, status, model, latency_ms, tokens, error, _now()),
    )
    conn.commit()


def dead_letter(
    conn: sqlite3.Connection, *, stage: str, item_id: str | None, payload: str, error: str
) -> None:
    conn.execute(
        "INSERT INTO dead_letter (stage, item_id, payload, error, created_at) VALUES (?,?,?,?,?)",
        (stage, item_id, payload, error, _now()),
    )
    conn.commit()


def resolve_dead_letters(conn: sqlite3.Connection, stage: str) -> None:
    """A stage is about to re-run, which retries every item it failed before:
    close its open dead letters. Items that fail again get new rows."""
    conn.execute("UPDATE dead_letter SET resolved=1 WHERE stage=? AND resolved=0", (stage,))
    conn.commit()


def open_dead_letters(conn: sqlite3.Connection) -> dict[str, int]:
    """Unresolved dead letters per stage."""
    return {r[0]: r[1] for r in conn.execute(
        "SELECT stage, COUNT(*) FROM dead_letter WHERE resolved=0 GROUP BY stage")}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
