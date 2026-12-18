"""Read-only text report over a domain's database (stage 4 output + CFPB stats).

    python -m voc.report --domain card_disputes
    python -m voc.report --domain card_disputes --quotes 2 --market UK

Every number printed here comes from SQL over stored rows (I1); every quote is
one stage 4 verified (I2). Themes are ranked by evidence-weighted score, not by
raw volume. Public complaints are a self-selected sample, so shares are
"share of analysed items", never prevalence across the customer base.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict

from . import config, db, domains


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Print the VoC evidence report.")
    ap.add_argument("--domain", help="domain pack (default: card_disputes)")
    ap.add_argument("--quotes", type=int, default=2, help="quotes per theme")
    ap.add_argument("--market", help="only items from this market, e.g. UK")
    args = ap.parse_args(argv)
    if args.domain:
        os.environ["VOC_DOMAIN"] = args.domain
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    pack = domains.active()
    conn = db.connect()
    db.init_db(conn)

    themes = conn.execute(
        """SELECT t.id, t.label, t.summary, e.n_mentions, e.n_total, e.weighted_score,
                  e.low_evidence, e.top_quotes
           FROM themes t JOIN theme_evidence e ON e.theme_id = t.id
           ORDER BY e.weighted_score DESC, e.n_mentions DESC, t.id"""
    ).fetchall()
    if not themes:
        print("No stage 4 output. Run: python -m voc.orchestrator "
              f"--domain {pack.NAME} --target s4_evidence")
        return 1

    bd: dict[str, dict[str, dict[str, int]]] = defaultdict(lambda: defaultdict(dict))
    for r in conn.execute("SELECT theme_id, dimension, value, n_items FROM theme_breakdown"):
        bd[r["theme_id"]][r["dimension"]][r["value"]] = r["n_items"]

    window = (f"{getattr(pack, 'DATE_FROM', '')} .. {getattr(pack, 'DATE_TO', '')}"
              if getattr(pack, "DATE_FROM", None) else "all dates")
    by_src = conn.execute(
        """SELECT i.source, i.market, COUNT(*) AS n FROM items i
           JOIN clean_items c ON c.id = i.id WHERE c.is_duplicate = 0
           GROUP BY 1, 2 ORDER BY 1, 2""").fetchall()

    print("=" * 78)
    print(f"VOICE OF CUSTOMER REPORT - {pack.NAME}"
          + (f" - {pack.COMPANY}" if getattr(pack, "COMPANY", None) else ""))
    print(f"window: {window}   db: {config.db_path().name}")
    print("analysed text items: " + ", ".join(
        f"{r['source']}{'/' + r['market'] if r['market'] else ''}={r['n']}" for r in by_src))
    print("ranking: evidence-weighted score (source weights: "
          + ", ".join(f"{k} {v}" for k, v in getattr(pack, "SOURCE_WEIGHTS", {}).items()) + ")")
    print("=" * 78)

    for rank, t in enumerate(themes, 1):
        b = bd[t["id"]]
        if args.market and args.market not in b.get("market", {}):
            continue
        share = t["n_mentions"] / t["n_total"] if t["n_total"] else 0
        flag = "  [LOW EVIDENCE: no verified quote]" if t["low_evidence"] else ""
        print(f"\n{rank:2d}. {t['label']}{flag}")
        if t["summary"]:
            print(f"    {t['summary']}")
        print(f"    items {t['n_mentions']}/{t['n_total']} ({share:.1%})  "
              f"weighted {t['weighted_score']:.1f}")
        for dim in ("market", "source", "outcome", "journey_stage", "feature_area"):
            if b.get(dim):
                vals = sorted(b[dim].items(), key=lambda kv: -kv[1])
                print(f"    {dim:<13} " + ", ".join(f"{k} {v}" for k, v in vals))
        for q in json.loads(t["top_quotes"])[: args.quotes]:
            text = q["quote"] if len(q["quote"]) <= 220 else q["quote"][:217] + "..."
            print(f'      > "{text}"')
            print(f"        {q['source']}{'/' + q['market'] if q.get('market') else ''}  {q.get('url') or q['item_id']}")

    _journey_grid(conn, pack)
    _public_complaints(conn)
    _complaint_stats(conn)
    print()
    return 0


def _journey_grid(conn, pack) -> None:
    stages = list(getattr(pack, "JOURNEY_STAGES", {}))
    if not stages:
        return
    areas = list(pack.FEATURE_AREAS)
    cells = defaultdict(set)
    for r in conn.execute("""SELECT p.item_id, p.feature_area, p.journey_stage
                             FROM pain_points p JOIN verified_quotes v
                               ON v.pain_point_id = p.id AND v.verified = 1"""):
        cells[(r["feature_area"], r["journey_stage"])].add(r["item_id"])
    print("\n" + "-" * 78)
    print("JOURNEY GRID - distinct items with a verified pain point (failure mode x stage)")
    abbrev = [s[:9] for s in stages]
    print(f"{'':22}" + "".join(f"{a:>10}" for a in abbrev) + f"{'total':>8}")
    for a in areas:
        row = [len(cells[(a, s)]) for s in stages]
        total = len(set().union(*(cells[(a, s)] for s in stages)))
        print(f"{a:22}" + "".join(f"{n:>10}" for n in row) + f"{total:>8}")


def _public_complaints(conn) -> None:
    n = conn.execute("SELECT COUNT(*) AS n FROM public_complaints").fetchone()["n"]
    if not n:
        return
    print("\n" + "-" * 78)
    print(f"STRUCTURED PUBLIC COMPLAINTS (no text; counted only) - {n} rows")
    for r in conn.execute("""SELECT source, market, substr(date_received,1,4) AS y, COUNT(*) AS n
                             FROM public_complaints GROUP BY 1,2,3 ORDER BY 1,2,3"""):
        print(f"  {r['source']}/{r['market']} {r['y']}: {r['n']}")
    print("  by sub-issue:")
    for r in conn.execute("""SELECT COALESCE(sub_issue, issue) AS k, COUNT(*) AS n
                             FROM public_complaints GROUP BY 1 ORDER BY 2 DESC LIMIT 5"""):
        print(f"    {r['n']:>6}  {r['k']}")
    closed = conn.execute("""SELECT company_response AS k, COUNT(*) AS n FROM public_complaints
                             WHERE company_response NOT LIKE 'In progress%'
                             GROUP BY 1 ORDER BY 2 DESC""").fetchall()
    tot = sum(r["n"] for r in closed)
    print("  company response (closed):")
    for r in closed:
        print(f"    {r['n']:>6}  {r['n'] / tot:5.1%}  {r['k']}")



def _complaint_stats(conn) -> None:
    """Published complaint statistics (e.g. Amex India's annual disclosure)."""
    rows = conn.execute("""SELECT market, company, period, dimension, category, value
                           FROM public_complaint_stats ORDER BY market, period""").fetchall()
    if not rows:
        return
    by = {}
    for r in rows:
        by.setdefault((r["market"], r["company"], r["period"]), {}).setdefault(
            r["dimension"], {})[r["category"]] = r["value"]
    print("\n== Published complaint statistics (aggregates; not modelled) ==")
    for (market, company, period), d in sorted(by.items()):
        s = d.get("summary", {})
        rec = s.get("received")
        print(f"  {market} {company} {period}: {rec:,} complaints received, "
              f"{s.get('pending_end', 0):,} open at year end")
        for cat, v in sorted(d.get("top_category", {}).items(), key=lambda kv: -kv[1]):
            share = f" ({v / rec:.0%})" if rec else ""
            print(f"      {v:>7,}  {cat}{share}")
        om = s.get("ombudsman_maintainable")
        if om:
            print(f"      RBI Ombudsman: {om} maintainable, {s.get('ombudsman_for_bank', 0)} "
                  f"in the bank's favour, {s.get('ombudsman_conciliated', 0)} settled/conciliated")

if __name__ == "__main__":
    raise SystemExit(main())
