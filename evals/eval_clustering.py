"""Eval — stage-3 clustering against labelled groups, isolated from stage 2.

Feeds hand-labelled pain-point `issue` texts straight into stage 3's own
embedding + clustering code (`s3_themes._cluster`) and compares the clusters
with the labels. Because stage 2 is not involved, a score change here is a
clustering change, nothing else.

Fixtures (CSV: item_id, issue, gold):
  tests/fixtures/clustering_synthetic.csv      168 pain points, 8 planted themes
      (neutral synthetic test set; the only fixture with true theme labels)
  tests/fixtures/clustering_card_disputes.csv  81 Amex golden pain points;
      gold = failure mode. Failure modes are COARSER than themes, so read
      purity (is each theme one failure mode?) and ignore "themes vs gold".

Metrics (code counts): themes found vs gold groups, purity, completeness,
ARI, NMI. Each run is appended to evals/results/clustering.txt.

    py -m evals.eval_clustering                                   # both fixtures
    py -m evals.eval_clustering --fixture tests/fixtures/clustering_card_disputes.csv
    VOC_S3_MIN_CLUSTER=4 py -m evals.eval_clustering              # try a parameter
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from voc import config, models  # noqa: E402
from voc.stages import s3_themes  # noqa: E402

FIXTURES = [ROOT / "tests" / "fixtures" / "clustering_synthetic.csv",
            ROOT / "tests" / "fixtures" / "clustering_card_disputes.csv"]
RESULTS = ROOT / "evals" / "results" / "clustering.txt"


def score(pred: list[int], gold: list[str]) -> dict:
    from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

    by_pred: dict[int, Counter] = defaultdict(Counter)
    by_gold: dict[str, Counter] = defaultdict(Counter)
    for p, g in zip(pred, gold):
        by_pred[p][g] += 1
        by_gold[g][p] += 1
    n = len(gold)
    return {
        "n": n,
        "themes": len(by_pred),
        "gold_groups": len(by_gold),
        "purity": sum(c.most_common(1)[0][1] for c in by_pred.values()) / n,
        "completeness": sum(c.most_common(1)[0][1] for c in by_gold.values()) / n,
        "ari": adjusted_rand_score(gold, pred),
        "nmi": normalized_mutual_info_score(gold, pred),
        "table": {p: c.most_common(3) for p, c in sorted(by_pred.items(),
                                                          key=lambda kv: -sum(kv[1].values()))},
    }


def run(fixture: Path, embedder) -> dict:
    rows = list(csv.DictReader(fixture.open(encoding="utf-8")))
    issues = [r["issue"] for r in rows]
    emb = embedder.encode([f"query: {t}" for t in issues], batch_size=32,
                          normalize_embeddings=True, show_progress_bar=False)
    # Two-level mode (stage 3's default, D-102) needs a failure mode per row:
    # fixtures with an `area` column use it (= a perfect stage 2, an upper bound).
    areas = [r["area"] for r in rows] if rows and "area" in rows[0] else None
    if s3_themes.BY_AREA and areas:
        topics, _, _ = s3_themes.cluster_by_area(issues, emb, areas)
    else:
        topics, _, _ = s3_themes._cluster(issues, emb)
    return score([str(t) for t in topics], [r["gold"] for r in rows])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fixture", action="append", help="fixture CSV (repeatable)")
    ap.add_argument("--label", default="", help="note for the results file")
    args = ap.parse_args(argv)
    fixtures = [Path(f) for f in args.fixture] if args.fixture else FIXTURES

    embedder = models.ensure(models.EMBEDDER)
    params = (f"by_area={int(s3_themes.BY_AREA)} min_split={s3_themes.MIN_GROUP_TO_SPLIT} "
              f"min_cluster={s3_themes.MIN_CLUSTER_SIZE} umap_nn={s3_themes.UMAP_NEIGHBORS} "
              f"umap_dim={s3_themes.UMAP_COMPONENTS} seed={s3_themes.SEED} embed={config.EMBED_MODEL}")
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    try:
        for fx in fixtures:
            s = run(fx, embedder)
            line = (f"{datetime.now():%Y-%m-%d %H:%M}  {fx.stem:<28} n={s['n']:<4} "
                    f"themes {s['themes']} vs {s['gold_groups']} gold  purity {s['purity']:.2f}  "
                    f"completeness {s['completeness']:.2f}  ARI {s['ari']:.2f}  NMI {s['nmi']:.2f}  "
                    f"[{params}] {args.label}")
            print(line)
            for t, top in s["table"].items():
                print(f"    theme {t}: " + ", ".join(f"{g} {c}" for g, c in top))
            with RESULTS.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    finally:
        models.release()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
