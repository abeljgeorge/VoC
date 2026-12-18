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

Quotes are snapped to the longest exact span of the source text (voc.quotes,
D-107) before storing; stage 4 still enforces verbatim-ness. The prompt shows
the model the REDACTED text, so stored quotes are privacy-safe by construction.
"""
from __future__ import annotations

import json
import sqlite3

from .. import db, domains, llm, quotes

STAGE = "s2_extract"
DEPS = ["s1_clean"]
NEEDS_MODEL = llm.LOCAL_MODEL


class _Variant:
    """One (prompt, schema) pair. Packs may give each source its own prompt
    and scope gate (domains.s2_variant, D-103)."""

    def __init__(self, pack, filename: str, gate: bool):
        self.template = domains.prompt(pack, filename)
        self.schema = domains.extraction_model(pack.NAME, gate)
        # Prompt text is part of the cache key: edit the prompt (or the
        # taxonomy it must list) -> re-run (I5).
        self.version = db.content_hash(
            filename, self.template,
            json.dumps(self.schema.model_json_schema(), sort_keys=True))[:12]


def _variants() -> dict[tuple[str, bool], _Variant]:
    pack = domains.active()
    return {v: _Variant(pack, *v) for v in domains.s2_variants(pack)}


def _rows(conn: sqlite3.Connection):
    return conn.execute(
        """SELECT c.id, c.text_redacted, i.source FROM clean_items c
           JOIN items i ON i.id = c.id WHERE c.is_duplicate=0 ORDER BY c.id"""
    ).fetchall()


def input_hash(conn: sqlite3.Connection) -> str:
    rows = _rows(conn)
    body = db.digest_rows((r["id"], r["source"], r["text_redacted"]) for r in rows)
    # Every prompt and output schema is part of the contract (a new field
    # limit or prompt edit must re-run).
    parts = []
    for key, v in sorted(_variants().items()):
        parts += [str(key), v.version, json.dumps(v.schema.model_json_schema(), sort_keys=True)]
    stage_rules = sorted(getattr(domains.active(), "STAGE_FOR_AREA", {}).items())
    exclude = getattr(domains.active(), "EXCLUDE_ISSUE", None)
    return db.content_hash(body, NEEDS_MODEL, quotes.VERSION, stage_rules, exclude, *parts)


def run(conn: sqlite3.Connection) -> dict:
    rows = _rows(conn)
    pack = domains.active()
    variants = _variants()
    # Idempotent rebuild. theme_members references pain_points (FK), so clear it
    # first and invalidate stage 3, whose output that was (db.invalidate).
    conn.execute("DELETE FROM theme_members")
    conn.execute("DELETE FROM verified_quotes")   # stage 4 output, also FK -> pain_points
    db.invalidate(conn, "s3_themes")
    db.invalidate(conn, "s4_evidence")
    conn.execute("DELETE FROM pain_points")

    model = NEEDS_MODEL
    n_points = n_fail = n_reused = n_fallback = n_excluded = 0
    for row in rows:
        item_id, text = row["id"], row["text_redacted"]
        v = variants[domains.s2_variant(pack, row["source"])]
        template, version, schema = v.template, v.version, v.schema
        key = db.content_hash(text, version, model)
        saved = conn.execute(
            "SELECT result, model FROM s2_checkpoint WHERE item_id=? AND key=?", (item_id, key)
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

        for pp in domains.accepted_pain_points(result):
            if domains.excluded(pack, pp.issue):      # a reaction, not a failure (D-114)
                n_excluded += 1
                continue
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
                    quotes.snap(pp.quote, text),
                    domains.stage_for(pack, pp.feature_area,  # D-108
                                      getattr(pp, "journey_stage", None)),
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
            "answered_by_fallback": n_fallback, "reused_from_checkpoint": n_reused,
            "excluded_as_reaction": n_excluded}
