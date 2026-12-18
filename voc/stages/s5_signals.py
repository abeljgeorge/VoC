"""Stage 5 — Customer-reaction signals (keywords -> local LLM on snippets).

Signals are the customer's REACTION to a failure, not failures themselves
(D-110): closing the account, cancelling the card, switching issuer, going to a
regulator, asking for compensation. They are stored per item in `churn_flags`
and aggregated per theme downstream (stage 6 input, export).

Method (D-111):
  1. Only in-scope items are read: items with >= 1 pain point (stage 2).
  2. Code finds candidate sentences with the pack's SIGNAL_KEYWORDS (broad).
     An item with no keyword hit gets no flags and no model call.
  3. The local model sees ONLY those sentences (+ one neighbour each side) and
     answers which signals show the CUSTOMER's own action or intent. Keyword
     hits alone are never stored: "Amex closed his account" or "Amex offered
     £50 compensation" match a keyword but are not customer signals.
  4. A flag is kept only if the model names it AND its keyword hit (so the
     model cannot invent a signal the text never mentions).
  5. Signals the pack marks as inherent to a source (SIGNAL_SKIP, e.g. every
     Ombudsman decision is a regulator escalation) are not asked or stored.

Per-item failures are dead-lettered (per-item failure policy, DESIGN §6.3).
"""
from __future__ import annotations

import json
import re
import sqlite3

from .. import db, domains, llm
from ..schemas import ChurnJudgment

STAGE = "s5_signals"
DEPS = ["s2_extract"]
NEEDS_MODEL = llm.LOCAL_MODEL

_VERSION = "s5-v1"
MAX_SNIPPET_CHARS = 1500
_SENT = re.compile(r"[^.!?\n]+[.!?]*")


def _cfg():
    pack = domains.active()
    kw = getattr(pack, "SIGNAL_KEYWORDS", {})
    flags = [f for f in pack.CHURN_FLAGS if f in kw]
    return pack, flags, {f: re.compile(kw[f], re.I) for f in flags}


def _prompt() -> str | None:
    pack = domains.active()
    try:
        text = domains.prompt(pack, "s5_signals.md")
    except FileNotFoundError:
        return None
    return text


def _rows(conn: sqlite3.Connection):
    return conn.execute(
        """SELECT c.id, c.text_redacted, i.source FROM clean_items c
           JOIN items i ON i.id = c.id
           WHERE c.is_duplicate = 0
             AND EXISTS (SELECT 1 FROM pain_points p WHERE p.item_id = c.id)
           ORDER BY c.id"""
    ).fetchall()


def input_hash(conn: sqlite3.Connection) -> str:
    pack, flags, _ = _cfg()
    body = db.digest_rows((r["id"], r["source"], r["text_redacted"]) for r in _rows(conn))
    return db.content_hash(
        body, _VERSION, NEEDS_MODEL, _prompt() or "", flags,
        json.dumps(getattr(pack, "SIGNAL_KEYWORDS", {}), sort_keys=True),
        json.dumps(getattr(pack, "SIGNAL_DEFINITIONS", {}), sort_keys=True),
        json.dumps(getattr(pack, "SIGNAL_SKIP", {}), sort_keys=True))


def candidates(text: str, source: str, flags: list[str], pats: dict, skip: dict):
    """(flags with a keyword hit, snippet text) for one item."""
    sents = [m.group().strip() for m in _SENT.finditer(text) if m.group().strip()]
    allowed = [f for f in flags if f not in skip.get(source, [])]
    hit_flags, keep = set(), set()
    for k, s in enumerate(sents):
        for f in allowed:
            if pats[f].search(s):
                hit_flags.add(f)
                keep.update({k - 1, k, k + 1})
    snippet = " ".join(sents[k] for k in sorted(keep) if 0 <= k < len(sents))
    return sorted(hit_flags), snippet[:MAX_SNIPPET_CHARS]


def run(conn: sqlite3.Connection) -> dict:
    pack, flags, pats = _cfg()
    template = _prompt()
    conn.execute("DELETE FROM churn_flags")
    rows = _rows(conn)
    if not template or not flags:
        conn.commit()
        return {"items": len(rows), "flags": 0, "note": "pack defines no signals"}
    defs = getattr(pack, "SIGNAL_DEFINITIONS", {})
    skip = getattr(pack, "SIGNAL_SKIP", {})

    n_calls = n_fail = n_flags = 0
    for r in rows:
        hit, snippet = candidates(r["text_redacted"], r["source"], flags, pats, skip)
        if not hit:
            continue
        n_calls += 1
        prompt = (template
                  .replace("{definitions}", "\n".join(f"- {f}: {defs.get(f, f)}" for f in hit))
                  .replace("{snippets}", snippet))
        try:
            res = llm.complete(prompt, ChurnJudgment, route="local")
        except llm.LLMError as exc:
            n_fail += 1
            db.dead_letter(conn, stage=STAGE, item_id=r["id"], payload=snippet[:500],
                           error=str(exc))
            continue
        for f in sorted(set(res.flags) & set(hit)):     # step 4: no invented flags
            conn.execute(
                "INSERT OR REPLACE INTO churn_flags (item_id, flag, method, confidence) "
                "VALUES (?,?,?,?)", (r["id"], f, "keyword+llm", res.confidence))
            n_flags += 1
    conn.commit()
    return {"items": len(rows), "attempted": n_calls, "failed": n_fail, "flags": n_flags}
