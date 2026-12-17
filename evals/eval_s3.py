"""Eval — Stage 3 theme clustering vs the 8 planted themes (T01..T08).

Each predicted pain point is mapped to a ground-truth theme through its item:
  1. a gt pain point on the same item with the same feature_area, else
  2. the item's only gt theme, if it has exactly one.
Pain points that map to nothing (stage-2 false positives on praise/questions,
or wrong areas on multi-theme items) are reported but excluded from scoring.

Reports, with code doing the counting:
  - themes found vs planted
  - purity: share of each predicted theme belonging to its majority gt theme
  - completeness: share of each gt theme landing in its single biggest theme
  - ARI / NMI (sklearn) over the mapped pain points
  - per-theme table for failure analysis

Run AFTER stage 3:
    python -m evals.eval_s3
"""
from __future__ import annotations

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from voc import config, db  # noqa: E402

GROUND_TRUTH = config.DATA_DIR / "02_tickets" / "tickets_groundtruth.csv"
THEMES_JSON = config.DATA_DIR / "01_themes" / "themes.json"


def load_gt():
    """{item_id: [(feature_area, theme_id), ...]} and {theme_id: name}."""
    by_item: dict[str, list[tuple[str, str]]] = defaultdict(list)
    with GROUND_TRUTH.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for p in json.loads(row["pain_points_json"] or "[]"):
                by_item[row["id"]].append((p["feature_area"], p["theme_id"]))
    names = {t["theme_id"]: t["name"]
             for t in json.loads(THEMES_JSON.read_text(encoding="utf-8"))["themes"]}
    return by_item, names


def gt_theme_for(item_id: str, area: str, by_item) -> str | None:
    gts = by_item.get(item_id, [])
    for a, t in gts:
        if a == area:
            return t
    themes = {t for _, t in gts}
    return themes.pop() if len(themes) == 1 else None


def main() -> int:
    conn = db.connect()
    db.init_db(conn)
    rows = conn.execute(
        """SELECT m.theme_id, t.label, p.item_id, p.feature_area, p.issue
           FROM theme_members m
           JOIN themes t ON t.id = m.theme_id
           JOIN pain_points p ON p.id = m.pain_point_id"""
    ).fetchall()
    if not rows:
        print("No rows in `theme_members`. Run stage 3 first:")
        print("    python -m voc.orchestrator --target s3_themes")
        return 1

    by_item, gt_names = load_gt()
    labels = {r["theme_id"]: r["label"] for r in rows}

    pred, gold = [], []
    unmapped = 0
    members: dict[str, Counter] = defaultdict(Counter)   # pred theme -> gt counts
    for r in rows:
        g = gt_theme_for(r["item_id"], r["feature_area"], by_item)
        if g is None:
            unmapped += 1
            members[r["theme_id"]]["(none)"] += 1
            continue
        pred.append(r["theme_id"])
        gold.append(g)
        members[r["theme_id"]][g] += 1

    # purity: per predicted theme, majority gt share (over mapped members)
    pure = sum(max((c for k, c in cnt.items() if k != "(none)"), default=0)
               for cnt in members.values())
    purity = pure / len(pred) if pred else 0.0

    # completeness: per gt theme, share captured by its biggest predicted theme
    gt_to_pred: dict[str, Counter] = defaultdict(Counter)
    for p, g in zip(pred, gold):
        gt_to_pred[g][p] += 1
    complete = sum(cnt.most_common(1)[0][1] for cnt in gt_to_pred.values())
    completeness = complete / len(pred) if pred else 0.0

    try:
        from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score
        ari = adjusted_rand_score(gold, pred)
        nmi = normalized_mutual_info_score(gold, pred)
    except ImportError:
        ari = nmi = float("nan")

    # which planted themes "won" at least one predicted theme
    winners = {cnt.most_common(1)[0][0] for cnt in members.values()} - {"(none)"}
    missed = sorted(set(gt_names) - winners)

    print("=" * 72)
    print("STAGE 3 EVAL - theme clustering")
    print("=" * 72)
    print(f"pain points in themes : {len(rows)}  (scored {len(pred)}, unmapped {unmapped})")
    print(f"themes found          : {len(members)}   planted: {len(gt_names)}")
    print(f"purity                : {purity:.3f}")
    print(f"completeness          : {completeness:.3f}")
    print(f"ARI / NMI             : {ari:.3f} / {nmi:.3f}")
    print(f"planted themes with no theme of their own: "
          f"{', '.join(f'{t} ({gt_names[t]})' for t in missed) or 'none'}")
    print()
    print(f"{'size':>4}  {'purity':>6}  {'majority':<8} label")
    for tid, cnt in sorted(members.items(), key=lambda kv: -sum(kv[1].values())):
        size = sum(cnt.values())
        maj, n = cnt.most_common(1)[0]
        mix = ", ".join(f"{k}:{v}" for k, v in cnt.most_common())
        print(f"{size:4d}  {n/size:6.2f}  {maj:<8} {labels[tid]}")
        print(f"{'':22}{mix}")
    print("=" * 72)
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
