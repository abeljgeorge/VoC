"""Stage 4 — Evidence: verified quotes and counts. No model, ever.

This is where invariants I1 and I2 are enforced:

  I2  Every quote is verbatim. A pain point's quote is verified only if it is
      found in the text the model was shown (clean_items.text_redacted).
      The single tolerance is whitespace: runs of spaces/newlines compare
      equal, because PDF reflow can change line breaks. Anything else —
      paraphrase, fixed spelling, translated words — fails and is never shown.

  I1  Every number is computed here, by code, over stored rows:
        n_mentions      distinct items with >=1 pain point in the theme
        n_total         distinct items analysed (non-duplicate clean items)
        weighted_score  sum over those items of the pack's source weight
                        (evidence confidence: an ombudsman decision counts
                        more than an app review) — impact x confidence,
                        not raw volume
      plus theme_breakdown: distinct items per theme along market, source,
      journey_stage, feature_area, severity and (ombudsman) outcome.

A theme whose members have no verified quote is kept but flagged
low_evidence=1; nothing is invented to fill the gap.
"""
from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict

from .. import db, domains

STAGE = "s4_evidence"
DEPS = ["s3_themes"]
NEEDS_MODEL = None

N_TOP_QUOTES = 3
DEFAULT_WEIGHT = 0.5          # a source the pack doesn't weight
_VERSION = "s4-v2"            # bump when the counting / selection logic changes
_SEVERITY_RANK = {"high": 3, "medium": 2, "low": 1}
_WS = re.compile(r"\s+")


def _rows(conn: sqlite3.Connection):
    return conn.execute(
        """SELECT m.theme_id, p.id AS pp_id, p.item_id, p.feature_area, p.severity,
                  p.journey_stage, p.quote, i.source, i.market, i.url, i.metadata,
                  c.text_redacted
           FROM theme_members m
           JOIN pain_points p ON p.id = m.pain_point_id
           JOIN items i       ON i.id = p.item_id
           JOIN clean_items c ON c.id = p.item_id
           ORDER BY m.theme_id, p.id"""
    ).fetchall()


def _n_total(conn: sqlite3.Connection) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM clean_items WHERE is_duplicate = 0").fetchone()["n"]


def input_hash(conn: sqlite3.Connection) -> str:
    pack = domains.active()
    body = db.digest_rows(
        (r["theme_id"], r["pp_id"], r["quote"], r["severity"], r["journey_stage"],
         r["feature_area"], r["source"], r["market"], r["metadata"],
         db.content_hash(r["text_redacted"]))
        for r in _rows(conn)
    )
    weights = sorted(getattr(pack, "SOURCE_WEIGHTS", {}).items())
    return db.content_hash(body, _n_total(conn), weights, _VERSION)


def verify(quote: str, text: str) -> bool:
    """I2: exact substring, tolerant only of whitespace differences."""
    if not quote or not quote.strip():
        return False
    if quote in text:
        return True
    return _WS.sub(" ", quote).strip() in _WS.sub(" ", text)


def run(conn: sqlite3.Connection) -> dict:
    pack = domains.active()
    weights = getattr(pack, "SOURCE_WEIGHTS", {})
    rows = _rows(conn)
    n_total = _n_total(conn)

    conn.execute("DELETE FROM theme_breakdown")
    conn.execute("DELETE FROM theme_evidence")
    conn.execute("DELETE FROM verified_quotes")

    # --- I2: verify every quote --------------------------------------------
    verified: dict[str, bool] = {}
    for r in rows:
        verified[r["pp_id"]] = verify(r["quote"], r["text_redacted"])
    conn.executemany("INSERT OR REPLACE INTO verified_quotes VALUES (?,?)",
                     [(k, int(v)) for k, v in verified.items()])

    # --- I1: counts per theme ----------------------------------------------
    by_theme: dict[str, list] = defaultdict(list)
    for r in rows:
        by_theme[r["theme_id"]].append(r)

    n_low = 0
    for theme_id, members in by_theme.items():
        items: dict[str, sqlite3.Row] = {}
        for r in members:
            items.setdefault(r["item_id"], r)
        weighted = sum(weights.get(r["source"], DEFAULT_WEIGHT) for r in items.values())

        # Breakdowns count DISTINCT items per value. An item with two pain
        # points in different journey stages counts once in each.
        dims: dict[tuple[str, str], set[str]] = defaultdict(set)
        for r in members:
            for dim, val in (("market", r["market"]), ("source", r["source"]),
                             ("journey_stage", r["journey_stage"]),
                             ("feature_area", r["feature_area"]),
                             ("severity", r["severity"]),
                             ("outcome", _meta(r["metadata"]).get("outcome"))):
                if val:
                    dims[(dim, val)].add(r["item_id"])
        conn.executemany(
            "INSERT INTO theme_breakdown (theme_id, dimension, value, n_items) VALUES (?,?,?,?)",
            [(theme_id, d, v, len(ids)) for (d, v), ids in sorted(dims.items())],
        )

        quotes = _top_quotes(members, verified, weights)
        low = int(not quotes)
        n_low += low
        conn.execute(
            """INSERT INTO theme_evidence
               (theme_id, n_mentions, n_total, top_quotes, weighted_score, low_evidence)
               VALUES (?,?,?,?,?,?)""",
            (theme_id, len(items), n_total, json.dumps(quotes, ensure_ascii=False),
             round(weighted, 3), low),
        )

    conn.commit()
    n_ok = sum(verified.values())
    return {
        "themes": len(by_theme),
        "quotes_verified": n_ok,
        "quotes_dropped": len(verified) - n_ok,
        "low_evidence_themes": n_low,
    }


def _meta(raw: str | None) -> dict:
    try:
        meta = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return meta if isinstance(meta, dict) else {}


def _top_quotes(members, verified: dict[str, bool], weights: dict[str, float]) -> list[dict]:
    """Up to N verified quotes, one per item. Typical members first (their
    feature_area is the theme's dominant one), so a mis-clustered outlier is
    never the face of a theme; then strongest evidence: source weight,
    severity, a readable length, and id for stability."""
    areas: dict[str, int] = defaultdict(int)
    for r in members:
        areas[r["feature_area"]] += 1
    dominant = max(sorted(areas), key=lambda a: areas[a])

    def key(r):
        n = len(r["quote"])
        readable = 0 if 40 <= n <= 280 else 1
        return (r["feature_area"] != dominant,
                -weights.get(r["source"], DEFAULT_WEIGHT),
                -_SEVERITY_RANK.get(r["severity"], 0), readable, r["pp_id"])

    out, seen_items = [], set()
    for r in sorted(members, key=key):
        if not verified.get(r["pp_id"]) or r["item_id"] in seen_items:
            continue
        seen_items.add(r["item_id"])
        out.append({"quote": r["quote"], "item_id": r["item_id"], "source": r["source"],
                    "market": r["market"], "url": r["url"], "severity": r["severity"]})
        if len(out) == N_TOP_QUOTES:
            break
    return out
