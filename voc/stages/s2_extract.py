"""Stage 2 — Pain-point extractor (local LLM).

For each non-duplicate clean item, ask the local model for atomic pain points
and validate them against the pack's generated extraction contract. Per-item failures are
dead-lettered and the batch continues (per-item failure policy, DESIGN §6.3).

Checkpointing: each successful model answer is saved to `s2_checkpoint` and
committed before the next item, keyed by (item, text, prompt version, model).
A crashed or interrupted run therefore loses at most the item in flight; the
next run reuses every saved answer and only calls the model for the rest.
Failed items are not checkpointed, so they are retried next time.

Fallback: llm.complete_ex tries the primary model, then each fallback model
(VOC_FALLBACK_MODELS). The answering model is stored on the checkpoint and on
each pain point (`extracted_by`), so fallback answers stay auditable.

Quotes are stored as returned; stage 4 enforces verbatim-ness. The prompt shows
the model the REDACTED text, so stored quotes are privacy-safe by construction.
"""
from __future__ import annotations

import json
import sqlite3

from .. import db, domains, llm

STAGE = "s2_extract"
DEPS = ["s1_clean"]
NEEDS_MODEL = llm.LOCAL_MODEL


def _prompt() -> tuple[str, str]:
    """(template, version) for the active pack. Prompt text is part of the
    cache key: edit the prompt (or the taxonomy it must list) -> re-run (I5)."""
    template = domains.prompt(domains.active(), "s2_extract.md")
    return template, db.content_hash(template)[:12]


def _rows(conn: sqlite3.Connection):
    return conn.execute(
        "SELECT id, text_redacted FROM clean_items WHERE is_duplicate=0 ORDER BY id"
    ).fetchall()


def input_hash(conn: sqlite3.Connection) -> str:
    rows = _rows(conn)
    body = db.digest_rows((r["id"], r["text_redacted"]) for r in rows)
    # The output schema is part of the contract: a change to it (e.g. a new
    # field limit) must re-run.
    schema = domains.extraction_model(domains.active().NAME)
    return db.content_hash(body, _prompt()[1], NEEDS_MODEL,
                           json.dumps(schema.model_json_schema(), sort_keys=True))


def run(conn: sqlite3.Connection) -> dict:
    rows = _rows(conn)
    template, version = _prompt()
    schema = domains.extraction_model(domains.active().NAME)
    # Idempotent rebuild. theme_members references pain_points (FK), so clear it
    # first and invalidate stage 3, whose output that was (db.invalidate).
    conn.execute("DELETE FROM theme_members")
    conn.execute("DELETE FROM verified_quotes")   # stage 4 output, also FK -> pain_points
    db.invalidate(conn, "s3_themes")
    db.invalidate(conn, "s4_evidence")
    conn.execute("DELETE FROM pain_points")

    model = NEEDS_MODEL
    n_points = n_fail = n_reused = n_fallback = 0
    for row in rows:
        item_id, text = row["id"], row["text_redacted"]
        key = db.content_hash(text, version, model)
        saved = conn.execute(
            "SELECT result FROM s2_checkpoint WHERE item_id=? AND key=?", (item_id, key)
        ).fetchone()
        if saved is not None:
            result = schema.model_validate_json(saved["result"])
            answered_by = saved["model"] or model
            n_reused += 1
        else:
            prompt = template.replace("{text}", text)  # NOT .format — prompt has literal braces
            try:
                result, answered_by = llm.complete_ex(prompt, schema, route="local")
            except llm.LLMError as exc:
                n_fail += 1
                db.dead_letter(conn, stage=STAGE, item_id=item_id, payload=text[:500],
                               error=str(exc))
                continue
            if answered_by != model:
                n_fallback += 1
            conn.execute(
                "INSERT OR REPLACE INTO s2_checkpoint (item_id, key, result, created_at, model) "
                "VALUES (?,?,?,?,?)",
                (item_id, key, result.model_dump_json(), db._now(), answered_by),
            )

        for pp in result.pain_points:
            conn.execute(
                """INSERT OR REPLACE INTO pain_points
                   (id, item_id, issue, feature_area, severity, quote, journey_stage,
                    extracted_by)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    db.content_hash(item_id, pp.issue),
                    item_id,
                    pp.issue,
                    pp.feature_area,
                    pp.severity,
                    pp.quote,
                    getattr(pp, "journey_stage", None),  # only packs with stages
                    answered_by,
                ),
            )
            n_points += 1
        conn.commit()  # checkpoint: this item's answer survives a crash

    # A batch where every item failed is an infrastructure fault, not a result.
    # Raise so it is NOT cached as 'ok' and the run halts loudly (DESIGN §6.3).
    if rows and n_fail == len(rows):
        raise RuntimeError(
            f"stage 2 failed on all {n_fail} items - check the LLM backend "
            f"(first error in dead_letter table)"
        )
    return {"items": len(rows), "pain_points": n_points, "failed": n_fail,
            "answered_by_fallback": n_fallback, "reused_from_checkpoint": n_reused}
