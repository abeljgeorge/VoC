"""Stage 6 — Roadmap recommender.

Input is a compact JSON summary built by CODE from stages 3-5: per theme its
id, label, summary, failure mode, counts, weighted score, markets, sources and
customer-signal counts. No raw text and no quotes leave this stage, so the
payload is cloud-safe (I4): it is built only from redacted stage-2/3 strings
and code-computed numbers.

Code picks the themes (D-117): the highest weighted-score theme of each
failure mode, ranked by weighted score, top N_RECOMMENDATIONS - so the list
covers different problems and the rank is computed, not generated (I1). The
model writes ONE recommendation per chosen theme, seeing only that theme and
a few of its pain points; the theme id is set by code, so a recommendation
cannot cite the wrong theme. Code then enforces (D-112):
  - every cited theme id must exist; unknown ids are dropped, and a
    recommendation left with no valid id is dropped;
  - every number in the title / rationale must appear in the summary it was
    given (I1: the model may repeat counts, never invent them); a
    recommendation that fails is kept but marked 'needs_review' with the
    offending numbers, and stage 7 may get it revised.

Route 'recommender' = Groq when wired; until then the local primary model.
"""
from __future__ import annotations

import json
import re
import sqlite3

from .. import db, domains, llm
from ..schemas import Recommendation, RoadmapResult

STAGE = "s6_recommend"
DEPS = ["s4_evidence", "s5_signals"]
NEEDS_MODEL = llm.LOCAL_MODEL

_VERSION = "s6-v2"   # v2: one theme per call, code picks themes (D-117)
N_RECOMMENDATIONS = 5
_NUM = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?%?")


def _prompt() -> str:
    return domains.prompt(domains.active(), "s6_recommend.md")


def summary(conn: sqlite3.Connection) -> list[dict]:
    """The cloud-safe theme summary (all numbers computed here, I1)."""
    themes = conn.execute(
        """SELECT t.id, t.label, t.summary, e.n_mentions, e.n_total, e.weighted_score
           FROM themes t JOIN theme_evidence e ON e.theme_id = t.id
           ORDER BY e.weighted_score DESC, t.id"""
    ).fetchall()
    out = []
    for t in themes:
        bd: dict[str, dict] = {}
        for r in conn.execute(
            "SELECT dimension, value, n_items FROM theme_breakdown WHERE theme_id=? "
            "ORDER BY dimension, n_items DESC, value", (t["id"],)
        ):
            bd.setdefault(r["dimension"], {})[r["value"]] = r["n_items"]
        signals = {r["flag"]: r["n"] for r in conn.execute(
            """SELECT f.flag, COUNT(DISTINCT f.item_id) AS n
               FROM churn_flags f
               JOIN pain_points p ON p.item_id = f.item_id
               JOIN theme_members m ON m.pain_point_id = p.id
               WHERE m.theme_id = ? GROUP BY f.flag ORDER BY f.flag""", (t["id"],))}
        area = max(bd.get("feature_area", {"?": 0}).items(), key=lambda kv: kv[1])[0]
        out.append({
            "theme_id": t["id"], "label": t["label"], "summary": t["summary"],
            "failure_mode": area,
            "items": t["n_mentions"], "of_total": t["n_total"],
            "weighted_score": round(t["weighted_score"], 1),
            "markets": bd.get("market", {}), "sources": bd.get("source", {}),
            "severity": bd.get("severity", {}), "signals": signals,
        })
    return out


def unsupported_numbers(rec: Recommendation, payload: str) -> list[str]:
    """Numbers in the recommendation's text that the summary does not contain."""
    allowed = set(_NUM.findall(payload))
    return [n for n in _NUM.findall(f"{rec.title} {rec.rationale}") if n not in allowed]


def clean(recs: list[Recommendation], valid_ids: set[str]) -> list[Recommendation]:
    """Drop unknown theme ids; drop recommendations left without any."""
    out = []
    for r in recs:
        ids = [i for i in dict.fromkeys(r.theme_ids) if i in valid_ids]
        if ids:
            out.append(r.model_copy(update={"theme_ids": ids}))
    return out


def pick(themes: list[dict]) -> list[dict]:
    """Best theme per failure mode, by weighted score, top N (D-117)."""
    best: dict[str, dict] = {}
    for t in themes:                       # summary() is sorted by weighted score
        best.setdefault(t["failure_mode"], t)
    return sorted(best.values(), key=lambda t: (-t["weighted_score"], t["theme_id"]))[
        :N_RECOMMENDATIONS]


def examples(conn: sqlite3.Connection, theme_id: str, n: int = 6) -> list[str]:
    """Distinct pain-point issues of a theme, high severity first (redacted text)."""
    rows = conn.execute(
        """SELECT DISTINCT p.issue FROM pain_points p
           JOIN theme_members m ON m.pain_point_id = p.id WHERE m.theme_id = ?
           ORDER BY CASE p.severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                    p.issue LIMIT ?""", (theme_id, n)).fetchall()
    return [r["issue"] for r in rows]


def recommend_for(theme: dict, issues: list[str], feedback: str = "") -> Recommendation:
    """One recommendation for one theme; theme_ids forced to that theme."""
    prompt = (_prompt().replace("{feedback}", feedback)
              .replace("{theme_id}", theme["theme_id"])
              .replace("{theme}", json.dumps(theme, ensure_ascii=False))
              .replace("{issues}", "\n".join(f"- {i}" for i in issues)))
    rec = llm.complete(prompt, Recommendation, route="recommender", cloud_safe=True)
    return rec.model_copy(update={"theme_ids": [theme["theme_id"]]})


def input_hash(conn: sqlite3.Connection) -> str:
    themes = summary(conn)
    ex = [examples(conn, t["theme_id"]) for t in pick(themes)]
    return db.content_hash(json.dumps(themes, sort_keys=True), ex, _prompt(),
                           _VERSION, N_RECOMMENDATIONS, llm.LOCAL_MODEL)


def run(conn: sqlite3.Connection) -> dict:
    conn.execute("DELETE FROM critic_verdicts")
    conn.execute("DELETE FROM recommendations")
    db.invalidate(conn, "s7_critic")
    themes = summary(conn)
    chosen = pick(themes)
    n_fail = n_bad_numbers = 0
    rank = 0
    for t in chosen:
        payload = json.dumps(t, ensure_ascii=False)
        try:
            r = recommend_for(t, examples(conn, t["theme_id"]))
        except llm.LLMError as exc:
            n_fail += 1
            db.dead_letter(conn, stage=STAGE, item_id=t["theme_id"], payload=t["label"],
                           error=str(exc))
            continue
        rank += 1
        n_bad_numbers += bool(unsupported_numbers(r, payload))
        conn.execute(
            "INSERT INTO recommendations (id, rank, title, rationale, theme_ids, status) "
            "VALUES (?,?,?,?,?,?)",
            (f"rec_{rank}", rank, r.title, r.rationale, json.dumps(r.theme_ids), "pending"))
    conn.commit()
    if chosen and n_fail == len(chosen):
        raise RuntimeError("stage 6: the recommender failed on every theme")
    return {"themes_in": len(themes), "attempted": len(chosen), "failed": n_fail,
            "recommendations": rank, "with_unsupported_numbers": n_bad_numbers}
