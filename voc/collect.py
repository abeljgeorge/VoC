"""Fetch public data for a domain pack into raw/ (network; run on demand).

    python -m voc.collect --domain card_disputes                 # all sources
    python -m voc.collect --domain card_disputes --only fos --max-fos 100

Kept separate from the pipeline on purpose: the pipeline is offline and
reproducible from raw/, and collection is where rate limits and site terms
apply. Every connector is polite (fixed delay, backoff, cached downloads).
"""
from __future__ import annotations

import argparse
import os

from . import domains
from .connectors import appstore, cfpb, fos


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Collect public data for a domain pack.")
    ap.add_argument("--domain", required=True)
    ap.add_argument("--only", choices=["fos", "appstore", "cfpb"], action="append",
                    help="limit to these sources (repeatable)")
    ap.add_argument("--max-fos", type=int, default=300, help="cap on FOS decisions indexed")
    args = ap.parse_args(argv)

    os.environ["VOC_DOMAIN"] = args.domain
    pack = domains.active()
    ids = getattr(pack, "SOURCE_IDS", {})
    want = set(args.only or ids)

    if "fos" in want and "fos" in ids:
        print(f"[fos] collecting decisions about {ids['fos']} (max {args.max_fos}) ...")
        print(f"[fos] {fos.collect(ids['fos'], max_decisions=args.max_fos)}")
    if "appstore" in want and "appstore" in ids:
        print("[appstore] collecting reviews ...")
        print(f"[appstore] {appstore.collect(ids['appstore'])}")
    if "cfpb" in want and "cfpb" in ids:
        print(f"[cfpb] collecting structured complaints for {ids['cfpb']} ...")
        print(f"[cfpb] {cfpb.collect(ids['cfpb'])}")


if __name__ == "__main__":
    main()
