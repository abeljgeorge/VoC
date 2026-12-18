"""Stage 0 — Ingestion.

Load every source of the active domain pack into the database:
  - text sources       -> `items` (id, source, date, text, company, market, url, metadata)
  - structured sources -> `public_complaints` (no free text; counted, never modelled)
  - stats sources      -> `public_complaint_stats` (published aggregates; optional)

Loaders read local files only (raw/ is filled by `python -m voc.collect`), so
this stage is offline and its cache key is the loaders' fingerprints plus the
pack's date window: new data on disk or a new window triggers a re-run.

If the pack sets DATE_FROM / DATE_TO, rows outside the window — or with no
date — are not ingested, and items already in the DB that fall out of scope
are removed together with their downstream rows.

Needs no model.
"""
from __future__ import annotations

import sqlite3

from .. import db, domains

STAGE = "s0_ingest"
DEPS: list[str] = []
NEEDS_MODEL = None

_ITEM_COLS = ("id", "source", "source_id", "created_at", "text", "metadata",
              "company", "market", "url")
_ST_COLS = ("source", "company", "market", "period", "period_end", "dimension",
            "category", "value", "url")
_PC_COLS = ("id", "source", "company", "market", "date_received", "product", "sub_product",
            "issue", "sub_issue", "company_response", "timely", "state", "url")


def _window(pack) -> tuple[str, str] | None:
    lo, hi = getattr(pack, "DATE_FROM", None), getattr(pack, "DATE_TO", None)
    return (lo or "0000-01-01", hi or "9999-12-31") if (lo or hi) else None


def _in_window(date: str | None, window) -> bool:
    if window is None:
        return True
    return bool(date) and window[0] <= date[:10] <= window[1]


def _stats_sources(pack) -> list:
    fn = getattr(pack, "stats_sources", None)   # optional pack hook
    return fn() if fn else []


def input_hash(conn: sqlite3.Connection) -> str:
    pack = domains.active()
    parts: list = []
    for loader in pack.text_sources() + pack.structured_sources() + _stats_sources(pack):
        parts.extend(loader.fingerprint())
    window = _window(pack)
    if window:  # only packs with a window add parts, so others keep their key
        parts.extend(["window", *window])
    return db.content_hash(*parts)


def run(conn: sqlite3.Connection) -> dict:
    pack = domains.active()
    window = _window(pack)
    stats: dict[str, int] = {"items_ingested": 0, "out_of_window": 0}

    keep: set[str] = set()
    for loader in pack.text_sources():
        rows = []
        for r in loader.load():
            if not _in_window(r.get("created_at"), window):
                stats["out_of_window"] += 1
                continue
            rows.append(tuple(r.get(c) for c in _ITEM_COLS))
            keep.add(r["id"])
        # Upsert (not delete+insert): downstream tables reference items by FK.
        conn.executemany(
            f"""INSERT INTO items ({", ".join(_ITEM_COLS)}, lang)
                VALUES ({", ".join("?" * len(_ITEM_COLS))}, NULL)
                ON CONFLICT(id) DO UPDATE SET
                  source=excluded.source, source_id=excluded.source_id,
                  created_at=excluded.created_at, text=excluded.text,
                  metadata=excluded.metadata, company=excluded.company,
                  market=excluded.market, url=excluded.url""",
            rows,
        )
        stats[loader.source] = stats.get(loader.source, 0) + len(rows)
        stats["items_ingested"] += len(rows)

    stats["items_removed"] = _drop_stale_items(conn, keep)

    # No FKs point at public_complaints, so a plain rebuild is safe.
    conn.execute("DELETE FROM public_complaints")
    for loader in pack.structured_sources():
        rows = []
        for r in loader.load():
            if not _in_window(r.get("date_received"), window):
                stats["out_of_window"] += 1
                continue
            rows.append(tuple(r.get(c) for c in _PC_COLS))
        conn.executemany(
            f"""INSERT OR REPLACE INTO public_complaints ({", ".join(_PC_COLS)})
                VALUES ({", ".join("?" * len(_PC_COLS))})""",
            rows,
        )
        stats[loader.source] = stats.get(loader.source, 0) + len(rows)

    conn.execute("DELETE FROM public_complaint_stats")
    for loader in _stats_sources(pack):
        rows = []
        for r in loader.load():
            if not _in_window(r.get("period_end"), window):
                stats["out_of_window"] += 1
                continue
            rows.append(tuple(r.get(c) for c in _ST_COLS))
        conn.executemany(
            f"""INSERT OR REPLACE INTO public_complaint_stats ({", ".join(_ST_COLS)})
                VALUES ({", ".join("?" * len(_ST_COLS))})""",
            rows,
        )
        stats[loader.source] = stats.get(loader.source, 0) + len(rows)

    conn.commit()
    return stats


def _drop_stale_items(conn: sqlite3.Connection, keep: set[str]) -> int:
    """Remove items no source yields any more (e.g. now outside the window),
    with their downstream rows in FK order. Stages 1-2 then see changed input
    and recompute; stage 2's rebuild invalidates stage 3."""
    stale = [r["id"] for r in conn.execute("SELECT id FROM items") if r["id"] not in keep]
    if not stale:
        return 0
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS _stale (id TEXT PRIMARY KEY)")
    conn.execute("DELETE FROM _stale")
    conn.executemany("INSERT INTO _stale VALUES (?)", [(i,) for i in stale])
    for table in ("theme_members", "verified_quotes"):
        conn.execute(f"""DELETE FROM {table} WHERE pain_point_id IN
                    (SELECT id FROM pain_points WHERE item_id IN (SELECT id FROM _stale))""")
    for table, col in (("pain_points", "item_id"), ("churn_flags", "item_id"),
                       ("clean_items", "id"), ("items", "id")):
        conn.execute(f"DELETE FROM {table} WHERE {col} IN (SELECT id FROM _stale)")
    return len(stale)
