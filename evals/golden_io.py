"""Golden set files: a private labelling sheet and public labels (D-121).

The source texts (App Store / Google Play reviews, Ombudsman decisions) are
not ours to republish, and the repository is public. So the golden set lives
in two files:

  evals/golden/local/<domain>_golden.csv   PRIVATE, gitignored. The labelling
      sheet: full text, model pain points, gold pain points with quotes.
  evals/golden/<domain>_labels.csv         PUBLIC, committed. Labels only: ids,
      source, market, outcome, url, gold pain points with each quote replaced
      by its character span in the item's cleaned text, reviewed, notes.

Anyone with the collected data rebuilds texts and quotes from the local
pipeline DB (`clean_items.text_redacted`) by item id; `load_labels` does it.

    python -m evals.golden_io --domain card_disputes     # private -> public
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from voc import db  # noqa: E402

GOLDEN_DIR = ROOT / "evals" / "golden"
LOCAL_DIR = GOLDEN_DIR / "local"
LABEL_FIELDS = ["item_id", "source", "market", "outcome", "url",
                "gold_pain_points", "reviewed", "notes"]


def local_path(domain: str) -> Path:
    return LOCAL_DIR / f"{domain}_golden.csv"


def labels_path(domain: str) -> Path:
    return GOLDEN_DIR / f"{domain}_labels.csv"


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def publish(domain: str) -> Path:
    """Write the public labels file from the private sheet. Spans index the
    DB text (what `load_labels` rebuilds from), else the sheet's own text.
    Fails if a gold quote is not found word for word."""
    conn = db.connect()
    db.init_db(conn)
    out = []
    for r in _read(local_path(domain)):
        hit = conn.execute("SELECT text_redacted FROM clean_items WHERE id = ?",
                           (r["item_id"],)).fetchone()
        text, gold = (hit[0] if hit else r["text"]), []
        for g in json.loads(r["gold_pain_points"] or "[]"):
            start = text.find(g["quote"])
            if start < 0:
                raise ValueError(f"{r['item_id']}: gold quote not in text: {g['quote'][:60]!r}")
            span = [start, start + len(g["quote"])]
            gold.append({**{k: v for k, v in g.items() if k != "quote"}, "span": span})
        out.append({**{k: r.get(k, "") for k in LABEL_FIELDS},
                    "gold_pain_points": json.dumps(gold, ensure_ascii=False)})
    path = labels_path(domain)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=LABEL_FIELDS)
        w.writeheader()
        w.writerows(out)
    return path


def load_labels(domain: str) -> list[dict]:
    """Public labels + texts from the local pipeline DB, in the sheet's shape
    (text, gold quotes). Items not in the DB are skipped with a note."""
    conn = db.connect()
    db.init_db(conn)
    rows, missing = [], []
    for r in _read(labels_path(domain)):
        hit = conn.execute("SELECT text_redacted FROM clean_items WHERE id = ?",
                           (r["item_id"],)).fetchone()
        if not hit:
            missing.append(r["item_id"])
            continue
        text, gold = hit[0], []
        for g in json.loads(r["gold_pain_points"] or "[]"):
            s, e = g.pop("span")
            gold.append({**g, "quote": text[s:e]})
        rows.append({**r, "text": text, "gold_pain_points": json.dumps(gold, ensure_ascii=False)})
    if missing:
        print(f"note: {len(missing)} labelled item(s) not in the local DB, skipped "
              f"(collect data and run stages 0-1): {', '.join(missing[:5])}", file=sys.stderr)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write the public labels file from the private sheet.")
    ap.add_argument("--domain", required=True)
    args = ap.parse_args(argv)
    os.environ["VOC_DOMAIN"] = args.domain
    print(f"wrote {publish(args.domain)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
