"""Export — a read-only bundle + a self-contained HTML dashboard (D-113).

    python -m voc.export --domain card_disputes
    -> exports/<pack>/bundle.json, dashboard.html and pipeline.html

Everything here is SQL over stored rows: no model is called (the dashboard
never calls one either). Numbers come from stages 3-7 and the public stats
tables (I1); quotes are only those stage 4 verified (I2). The bundle holds no
raw text: theme labels and summaries (written from redacted text), verified
short quotes with their source links, counts, signals and recommendations.

The dashboard is one HTML file with the bundle embedded: no server, no CDN,
no build step. Open it locally or host it on any static host. pipeline.html is
an animated map of the agents and the orchestrator with the last run's real
numbers (D-124), from run_log and table counts only.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import config, db, domains, llm, orchestrator
from .stages import s6_recommend

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).resolve().parent / "dashboard_template.html"
FLOW_TEMPLATE = Path(__file__).resolve().parent / "pipeline_template.html"


def flow(conn) -> dict:
    """Per stage: what ran, with which model, how long, and what it produced.
    `full_ms` is the longest successful run (the one that did the work);
    later runs are often cache hits (I5)."""
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]  # noqa: E731
    stages = {}
    for st in orchestrator.REGISTRY:
        last = conn.execute("""SELECT status, model, latency_ms, created_at FROM run_log
                               WHERE stage = ? ORDER BY rowid DESC LIMIT 1""", (st.STAGE,)).fetchone()
        full = conn.execute("""SELECT model, latency_ms, created_at FROM run_log
                               WHERE stage = ? AND status IN ('ok', 'partial')
                               ORDER BY latency_ms DESC LIMIT 1""", (st.STAGE,)).fetchone()
        stages[st.STAGE] = {
            "deps": list(st.DEPS), "needs_model": st.NEEDS_MODEL,
            "last_status": last["status"] if last else None,
            "last_at": last["created_at"] if last else None,
            "full_ms": full["latency_ms"] if full else None,
            "full_model": full["model"] if full else None,
        }
    src = dict(conn.execute("""SELECT i.source, COUNT(*) FROM items i JOIN clean_items c
                               ON c.id = i.id WHERE c.is_duplicate = 0 GROUP BY 1""").fetchall())
    recs = dict(conn.execute("SELECT status, COUNT(*) FROM recommendations GROUP BY 1").fetchall())
    n_recs, n_verdicts = sum(recs.values()), one("SELECT COUNT(*) FROM critic_verdicts")
    return {
        "stages": stages,
        "models": {"extract": llm.LOCAL_MODEL, "fallback": llm.FALLBACK_MODELS,
                   "critic": llm.CRITIC_LOCAL_MODEL, "embedder": config.EMBED_MODEL},
        "counts": {
            "sources": src,
            "cfpb": one("SELECT COUNT(*) FROM public_complaints"),
            "india_stats": one("SELECT COUNT(DISTINCT period) FROM public_complaint_stats"),
            "items": one("SELECT COUNT(*) FROM items"),
            "clean": one("SELECT COUNT(*) FROM clean_items WHERE is_duplicate = 0"),
            "duplicates": one("SELECT COUNT(*) FROM clean_items WHERE is_duplicate = 1"),
            "in_scope": one("SELECT COUNT(DISTINCT item_id) FROM pain_points"),
            "pain_points": one("SELECT COUNT(*) FROM pain_points"),
            "themes": one("SELECT COUNT(*) FROM themes"),
            "quotes_checked": one("SELECT COUNT(*) FROM verified_quotes"),
            "quotes_verified": one("SELECT COALESCE(SUM(verified), 0) FROM verified_quotes"),
            "flags": one("SELECT COUNT(*) FROM churn_flags"),
            "flagged_items": one("SELECT COUNT(DISTINCT item_id) FROM churn_flags"),
            "recommendations": n_recs, "approved": recs.get("approved", 0),
            "needs_review": recs.get("needs_review", 0),
            "verdicts": n_verdicts, "revisions": max(0, n_verdicts - n_recs),
            "dead_letter": one("SELECT COUNT(*) FROM dead_letter"),
            "dead_letter_open": one("SELECT COUNT(*) FROM dead_letter WHERE resolved = 0"),
        },
    }


def bundle(conn) -> dict:
    pack = domains.active()
    q = lambda sql, *a: [dict(r) for r in conn.execute(sql, a).fetchall()]  # noqa: E731

    by_source = q("""SELECT i.source, i.market, COUNT(*) AS items,
                            SUM(EXISTS (SELECT 1 FROM pain_points p WHERE p.item_id=i.id)) AS with_pain
                     FROM clean_items c JOIN items i ON i.id=c.id
                     WHERE c.is_duplicate=0 GROUP BY i.source, i.market
                     ORDER BY i.source, i.market""")
    areas = q("""SELECT feature_area AS area, COUNT(DISTINCT item_id) AS items,
                        COUNT(*) AS pain_points
                 FROM pain_points GROUP BY feature_area ORDER BY items DESC, area""")
    for a in areas:
        a["description"] = pack.FEATURE_AREAS.get(a["area"], "")
    heat = q("""SELECT feature_area AS area, journey_stage AS stage,
                       COUNT(DISTINCT item_id) AS items
                FROM pain_points GROUP BY 1, 2""")

    themes = s6_recommend.summary(conn)
    ev = {r["theme_id"]: r for r in q(
        "SELECT theme_id, top_quotes, low_evidence FROM theme_evidence")}
    for rank, t in enumerate(themes, 1):
        e = ev.get(t["theme_id"], {})
        t["rank"] = rank
        t["low_evidence"] = bool(e.get("low_evidence"))
        t["quotes"] = [{k: v for k, v in x.items() if k in ("quote", "source", "market", "url")}
                       for x in json.loads(e.get("top_quotes") or "[]")]

    recs = q("SELECT id, rank, title, rationale, theme_ids, status FROM recommendations "
             "ORDER BY rank")
    for r in recs:
        r["theme_ids"] = json.loads(r["theme_ids"])
        r["verdicts"] = q("SELECT attempt, verdict, reason FROM critic_verdicts "
                          "WHERE rec_id=? ORDER BY attempt", r["id"])

    signals = q("""SELECT f.flag, i.source, COUNT(DISTINCT f.item_id) AS items
                   FROM churn_flags f JOIN items i ON i.id=f.item_id
                   GROUP BY f.flag, i.source ORDER BY f.flag, i.source""")
    # One row per pain point (theme, failure mode, stage, severity, item) so the
    # dashboard can recount under any filter combination - still code counting
    # stored rows (I1), just in the browser. Items carry source/market only.
    items = q("""SELECT DISTINCT i.id, i.source, i.market FROM items i
                 JOIN pain_points p ON p.item_id = i.id ORDER BY i.id""")
    idx = {r["id"]: k for k, r in enumerate(items)}
    tix = {t["theme_id"]: k for k, t in enumerate(themes)}
    points = [[tix[r["theme_id"]], r["feature_area"], r["journey_stage"], r["severity"],
               idx[r["item_id"]]]
              for r in q("""SELECT m.theme_id, p.feature_area, p.journey_stage, p.severity,
                                   p.item_id FROM pain_points p
                            JOIN theme_members m ON m.pain_point_id = p.id
                            ORDER BY m.theme_id, p.id""")
              if r["theme_id"] in tix]
    item_flags: dict[int, list[str]] = {}
    for r in q("SELECT item_id, flag FROM churn_flags ORDER BY item_id, flag"):
        if r["item_id"] in idx:
            item_flags.setdefault(idx[r["item_id"]], []).append(r["flag"])

    stats = q("""SELECT source, company, market, period, dimension, category, value, url
                 FROM public_complaint_stats ORDER BY period, dimension, value DESC""")
    verified = conn.execute(
        "SELECT COUNT(*), SUM(verified) FROM verified_quotes").fetchone()

    return {
        "meta": {
            "pack": pack.NAME, "company": getattr(pack, "COMPANY", None),
            "window": [getattr(pack, "DATE_FROM", None), getattr(pack, "DATE_TO", None)],
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "source_weights": getattr(pack, "SOURCE_WEIGHTS", {}),
            "stages": list(pack.JOURNEY_STAGES),
            "signal_definitions": getattr(pack, "SIGNAL_DEFINITIONS", {}),
            "quotes_checked": verified[0], "quotes_verified": verified[1] or 0,
            "pain_points": conn.execute("SELECT COUNT(*) FROM pain_points").fetchone()[0],
        },
        "sources": by_source, "areas": areas, "heat": heat, "themes": themes,
        "recommendations": recs, "signals": signals, "public_stats": stats,
        "items": [[r["source"], r["market"]] for r in items],
        "points": points, "item_flags": item_flags,
        "area_descriptions": dict(pack.FEATURE_AREAS),
        "flow": flow(conn),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Write the read-only bundle + dashboard.")
    ap.add_argument("--domain", help="domain pack (default: card_disputes)")
    args = ap.parse_args(argv)
    if args.domain:
        os.environ["VOC_DOMAIN"] = args.domain
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    conn = db.connect()
    db.init_db(conn)
    data = bundle(conn)
    out = ROOT / "exports" / data["meta"]["pack"]
    out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1)
    (out / "bundle.json").write_text(text, encoding="utf-8")
    embed = lambda d: json.dumps(d, ensure_ascii=False).replace("</", "<\\/")  # noqa: E731
    pages = ((TEMPLATE, "dashboard.html", data),
             (FLOW_TEMPLATE, "pipeline.html", {"meta": data["meta"], "flow": data["flow"]}))
    for tpl, name, d in pages:
        html = tpl.read_text(encoding="utf-8").replace("/*__BUNDLE__*/null", embed(d))
        (out / name).write_text(html, encoding="utf-8")
    print(f"wrote {out / 'bundle.json'}, {out / 'dashboard.html'} and {out / 'pipeline.html'} "
          f"({len(data['themes'])} themes, {len(data['recommendations'])} recommendations)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
