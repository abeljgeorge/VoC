"""Stage 7 — Critic: approve or reject each recommendation; revise up to twice.

For each recommendation from stage 6 (D-112):
  1. Code checks first (no model): a number in the title / rationale that the
     theme summary does not contain -> reject "unsupported" (I1).
  2. Otherwise the critic model judges it against ONLY the themes it cites:
     approve, or reject with reason vague / uncited / unsupported.
  3. A rejected recommendation goes back to the recommender with the reason
     and is checked again: at most MAX_REVISIONS times. Still rejected ->
     status 'needs_review' (human queue). Approved -> 'approved'.
Every verdict is stored per attempt in `critic_verdicts` (audit trail).

The critic is a different model family from the recommender (route 'critic':
Gemini when wired; until then qwen3:4b locally, llm.CRITIC_LOCAL_MODEL), so it
does not grade its own work.
"""
from __future__ import annotations

import json
import re
import sqlite3

from .. import db, domains, llm
from ..schemas import CriticChecks, Recommendation, Verdict
from . import s6_recommend

STAGE = "s7_critic"
DEPS = ["s6_recommend"]
NEEDS_MODEL = llm.CRITIC_LOCAL_MODEL

_VERSION = "s7-v5"   # checks (D-116), per-theme revise (D-117), vague in code + thinking critic (D-119)
MAX_REVISIONS = 2

_FEEDBACK = ("\n\nAn earlier draft was REJECTED by a reviewer ({reason}{detail}). "
             "Earlier draft: \"{title}\". Write a better one that fixes that problem.")


def _prompt() -> str:
    return domains.prompt(domains.active(), "s7_critic.md")


def input_hash(conn: sqlite3.Connection) -> str:
    recs = conn.execute(
        "SELECT id, rank, title, rationale, theme_ids FROM recommendations ORDER BY rank"
    ).fetchall()
    return db.content_hash([tuple(r) for r in recs], _prompt(), _VERSION, MAX_REVISIONS,
                           llm.CRITIC_LOCAL_MODEL, llm.LOCAL_MODEL)


# A title that opens with a general-aim verb names no specific change (D-119).
# qwen3:4b could not judge this: on 5 concrete + 5 vague titles it answered
# all-false with one prompt wording and all-true with another.
VAGUE_TITLE = re.compile(
    r"^\s*(?:improve|enhance|streamline|optimi[sz]e|increase|boost|strengthen|better|"
    r"elevate|foster|ensure|focus on|address|review|revamp|upgrade)\b", re.I)


def is_vague(title: str) -> bool:
    return bool(VAGUE_TITLE.match(title or ""))


def _judge(rec: Recommendation, cited: list[dict], payload: str) -> tuple[Verdict, str]:
    """(verdict, detail). Code checks first (numbers, vague title), then the model."""
    if is_vague(rec.title):
        return (Verdict(verdict="reject", reason="vague"),
                " (title states a general aim, not a specific change; start with what is built or done)")
    bad = s6_recommend.unsupported_numbers(rec, payload)
    if bad:
        return (Verdict(verdict="reject", reason="unsupported"),
                f" (numbers not in the data: {', '.join(bad)})")
    prompt = (_prompt().replace("{title}", rec.title).replace("{rationale}", rec.rationale)
              .replace("{themes}", json.dumps(cited, ensure_ascii=False)))
    c = llm.complete(prompt, CriticChecks, route="critic", cloud_safe=True)
    # code derives the verdict from the checks (D-116); first failed check wins
    for ok, reason in ((c.themes_match, "uncited"), (c.supported, "unsupported")):
        if not ok:
            return Verdict(verdict="reject", reason=reason), ""
    return Verdict(verdict="approve"), ""


def run(conn: sqlite3.Connection) -> dict:
    conn.execute("DELETE FROM critic_verdicts")
    themes = {t["theme_id"]: t for t in s6_recommend.summary(conn)}
    payload = json.dumps(list(themes.values()), ensure_ascii=False)
    rows = conn.execute(
        "SELECT id, title, rationale, theme_ids FROM recommendations ORDER BY rank"
    ).fetchall()

    counts = {"approved": 0, "needs_review": 0}
    n_calls = n_fail = n_revised = 0
    for row in rows:
        rec = Recommendation(title=row["title"], rationale=row["rationale"],
                             theme_ids=json.loads(row["theme_ids"]))
        status = "needs_review"
        for attempt in range(1, MAX_REVISIONS + 2):
            cited = [themes[i] for i in rec.theme_ids if i in themes]
            try:
                n_calls += 1
                verdict, detail = _judge(rec, cited, payload)
            except llm.LLMError as exc:
                n_fail += 1
                db.dead_letter(conn, stage=STAGE, item_id=row["id"],
                               payload=rec.title, error=str(exc))
                break                       # unjudged -> human review
            conn.execute(
                "INSERT INTO critic_verdicts (rec_id, attempt, verdict, reason, created_at) "
                "VALUES (?,?,?,?,?)",
                (row["id"], attempt, verdict.verdict, verdict.reason, db._now()))
            if verdict.verdict == "approve":
                status = "approved"
                break
            if attempt > MAX_REVISIONS:
                break
            # revise with the recommender (local primary / Groq), then re-judge
            try:
                tid = rec.theme_ids[0]
                revised = s6_recommend.recommend_for(
                    themes[tid], s6_recommend.examples(conn, tid),
                    _FEEDBACK.format(reason=verdict.reason, detail=detail, title=rec.title))
            except llm.LLMError as exc:
                n_fail += 1
                db.dead_letter(conn, stage=STAGE, item_id=row["id"],
                               payload=f"revise: {rec.title}", error=str(exc))
                break
            cleaned = s6_recommend.clean([revised], set(themes))
            if not cleaned:
                break                       # revision cited nothing real
            rec = cleaned[0]
            n_revised += 1
            conn.execute(
                "UPDATE recommendations SET title=?, rationale=?, theme_ids=? WHERE id=?",
                (rec.title, rec.rationale, json.dumps(rec.theme_ids), row["id"]))
        conn.execute("UPDATE recommendations SET status=? WHERE id=?", (status, row["id"]))
        counts[status] += 1
    conn.commit()
    return {"recommendations": len(rows), **counts, "revisions": n_revised,
            "attempted": n_calls, "failed": n_fail}
