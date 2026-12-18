"""Build a hand-labelling sheet (golden set) for a domain pack.

Samples items deterministically, stratified by source (and by ombudsman
outcome, so upheld and not-upheld decisions are both represented), and
pre-fills each row with the model's stage-2 pain points. You then CORRECT the
`gold_pain_points` column by hand and set `reviewed` to "y".

    python -m evals.make_golden --domain card_disputes --n 50

Re-running keeps rows you already reviewed (matched by item_id) and only
refreshes the others, so labelling work is never overwritten.

Column `gold_pain_points` is a JSON list of objects with the same fields as the
stage-2 contract (issue, feature_area, journey_stage, severity, quote).

The sheet holds source texts, so it is written to evals/golden/local/
(gitignored); the public labels file is written next to it on every run
(evals/golden/<domain>_labels.csv, no texts; D-121, evals/golden_io.py).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from voc import db  # noqa: E402
from evals import golden_io  # noqa: E402

FIELDS = ["item_id", "source", "market", "outcome", "url", "text",
          "model_pain_points", "gold_pain_points", "reviewed", "notes"]


def _stratum(row) -> str:
    meta = json.loads(row["metadata"] or "{}")
    return f"{row['source']}|{meta.get('outcome', '')}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", required=True)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--review-share", type=float, default=0.2,
                    help="share of the sample drawn from app reviews")
    args = ap.parse_args(argv)
    os.environ["VOC_DOMAIN"] = args.domain

    out_path = golden_io.local_path(args.domain)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    conn = db.connect()
    db.init_db(conn)
    items = conn.execute(
        """SELECT i.id, i.source, i.market, i.url, i.metadata, c.text_redacted
           FROM items i JOIN clean_items c ON c.id = i.id
           WHERE c.is_duplicate = 0"""
    ).fetchall()
    if not items:
        print("No clean items. Collect data and run stages 0-1 first.")
        return 1

    # Deterministic shuffle: order by a hash of the id.
    strata: dict[str, list] = defaultdict(list)
    for r in sorted(items, key=lambda r: db.content_hash("golden", r["id"])):
        strata[_stratum(r)].append(r)

    n_reviews = round(args.n * args.review_share)
    review_keys = [k for k in strata if k.startswith("app_review")]
    other_keys = [k for k in strata if not k.startswith("app_review")]
    quota = {}
    for keys, total in ((review_keys, n_reviews), (other_keys, args.n - n_reviews)):
        for i, k in enumerate(sorted(keys)):
            quota[k] = total // len(keys) + (1 if i < total % len(keys) else 0) if keys else 0

    sample = []
    for k, rows in strata.items():
        sample.extend(rows[: quota.get(k, 0)])
    # Top up if a stratum was too small.
    chosen = {r["id"] for r in sample}
    for r in sorted(items, key=lambda r: db.content_hash("golden", r["id"])):
        if len(sample) >= args.n:
            break
        if r["id"] not in chosen:
            sample.append(r)
            chosen.add(r["id"])

    existing = {}
    if out_path.exists():
        with out_path.open(encoding="utf-8-sig", newline="") as f:
            existing = {r["item_id"]: r for r in csv.DictReader(f)}

    pps = defaultdict(list)
    for p in conn.execute("SELECT item_id, issue, feature_area, journey_stage, severity, quote "
                          "FROM pain_points").fetchall():
        pps[p["item_id"]].append({k: p[k] for k in
                                  ("issue", "feature_area", "journey_stage", "severity", "quote")})

    rows_out, kept = [], 0
    for r in sorted(sample, key=lambda r: r["id"]):
        prev = existing.get(r["id"])
        if prev and prev.get("reviewed", "").strip():  # "y" (you) or "claude"
            rows_out.append(prev)
            kept += 1
            continue
        model = json.dumps(pps.get(r["id"], []), ensure_ascii=False)
        rows_out.append({
            "item_id": r["id"], "source": r["source"], "market": r["market"],
            "outcome": json.loads(r["metadata"] or "{}").get("outcome", ""),
            "url": r["url"], "text": r["text_redacted"],
            "model_pain_points": model, "gold_pain_points": model,
            "reviewed": "", "notes": "",
        })

    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows_out)

    by_src = defaultdict(int)
    for r in rows_out:
        by_src[r["source"]] += 1
    print(f"wrote {len(rows_out)} rows to {out_path} ({kept} reviewed rows kept)")
    print("  by source:", dict(by_src))
    print(f"wrote public labels {golden_io.publish(args.domain)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
