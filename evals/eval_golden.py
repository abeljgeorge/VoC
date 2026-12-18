"""Eval — stage 2 extraction vs a domain's golden set.

Runs the extractor on the golden items with a chosen model and prompt, then
scores it against `gold_pain_points`. Texts come from the private labelling
sheet (evals/golden/local/<domain>_golden.csv, a fixed snapshot) when it
exists; otherwise from the public labels (evals/golden/<domain>_labels.csv)
plus the local pipeline DB, read-only (D-121, evals/golden_io.py). Model
answers are cached per (model, prompt) under evals/results/golden_runs/
(gitignored: they quote the texts), so an interrupted run resumes and a
finished one is free to re-score.

    python -m evals.eval_golden --domain card_disputes --baseline
    python -m evals.eval_golden --domain card_disputes --model qwen3:4b
    python -m evals.eval_golden --domain card_disputes --model phi4-mini --prompt-file old.md

`--baseline` scores the sheet's `model_pain_points` column (what the pipeline
produced) without calling any model; it needs the private sheet.
`--labels-only` ignores the private sheet (checks what a fresh clone scores).

Metrics (all counted in code):
  relevance      item level: does the item have >=1 pain point? P / R / F1
  pain points    matched model<->gold pairs per item; P / R / F1
  area / stage   accuracy of feature_area / journey_stage on matched pairs
  faithful       share of quotes verbatim in the text AFTER snapping (what stage 4 sees)
  raw            the same share for the model's own quotes, before snapping (D-107)
  sec/item       mean model latency (cached runs keep their original timing)

Matching: within an item, a model pain point matches a gold one when their
quotes overlap (word containment >= 0.5) — both should cite the same passage.
Pairs are taken greedily, best overlap first, one-to-one.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from voc import db, domains, llm, quotes  # noqa: E402
from voc.stages.s4_evidence import verify  # noqa: E402
from evals import golden_io  # noqa: E402

GOLDEN_DIR = ROOT / "evals" / "golden"
RUNS_DIR = ROOT / "evals" / "results" / "golden_runs"
RESULTS = ROOT / "evals" / "results"
MATCH_AT = 0.5
_WORD = re.compile(r"[a-z0-9£$€]+")


def _words(s: str) -> set[str]:
    return set(_WORD.findall(s.lower().replace("’", "'")))


def overlap(a: str, b: str) -> float:
    wa, wb = _words(a), _words(b)
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / min(len(wa), len(wb))


def match(model_pps: list[dict], gold_pps: list[dict]) -> list[tuple[dict, dict]]:
    cands = sorted(
        ((overlap(m["quote"], g["quote"]), i, j)
         for i, m in enumerate(model_pps) for j, g in enumerate(gold_pps)),
        reverse=True)
    used_m, used_g, pairs = set(), set(), []
    for score, i, j in cands:
        if score < MATCH_AT:
            break
        if i in used_m or j in used_g:
            continue
        used_m.add(i); used_g.add(j)
        pairs.append((model_pps[i], gold_pps[j]))
    return pairs


def load_sheet(domain: str, labels_only: bool = False) -> list[dict]:
    path = golden_io.local_path(domain)
    if path.exists() and not labels_only:
        rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))
    else:
        rows = golden_io.load_labels(domain)
    return [r for r in rows if r.get("reviewed", "").strip()]


def run_model(rows, model: str, template: str | None, pack) -> tuple[dict, dict]:
    """Extract for every row; cache answers per (model, prompt version).
    template=None uses the pack's per-source prompts (domains.s2_variant);
    a template string (--prompt-file) is used for every row."""
    if template is not None:
        variants = {None: (template, domains.extraction_model(pack.NAME))}
        pick = lambda r: None                                   # noqa: E731
    else:
        variants = {v: (domains.prompt(pack, v[0]), domains.extraction_model(pack.NAME, v[1]))
                    for v in domains.s2_variants(pack)}
        pick = lambda r: domains.s2_variant(pack, r["source"])  # noqa: E731
    # prompts + output schemas: any change means a fresh run
    version = db.content_hash(*[part for k in sorted(variants, key=str) for part in
                                (str(k), variants[k][0],
                                 json.dumps(variants[k][1].model_json_schema(), sort_keys=True))])[:12]
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = RUNS_DIR / f"{pack.NAME}__{model.replace(':', '_')}__{version}.jsonl"
    cache: dict[str, dict] = {}
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            if rec.get("error"):        # failed calls are retried, never reused
                continue
            cache[rec["item_id"]] = rec
    todo = [r for r in rows if r["item_id"] not in cache]
    print(f"model {model}  prompt {version}  cached {len(cache)}  to run {len(todo)}")
    with cache_path.open("a", encoding="utf-8") as out:
        for k, r in enumerate(todo, 1):
            t0 = time.perf_counter()
            try:
                tpl, schema = variants[pick(r)]
                res = llm.complete(tpl.replace("{text}", r["text"]), schema,
                                   route="local", model=model)
                pps, err = [p.model_dump() for p in domains.accepted_pain_points(res)], None
            except llm.LLMError as exc:
                pps, err = [], str(exc)[:300]
            rec = {"item_id": r["item_id"], "pain_points": pps, "error": err,
                   "secs": round(time.perf_counter() - t0, 1)}
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()                       # checkpoint every item
            cache[r["item_id"]] = rec
            print(f"  [{k}/{len(todo)}] {r['item_id']} {rec['secs']}s"
                  f" {len(pps)} pp{'  ERROR' if err else ''}", flush=True)
    return cache, {"version": version, "cache": cache_path.name}


def score(rows, predictions: dict[str, dict]) -> dict:
    c = Counter()
    secs = []
    errors = 0
    for r in rows:
        gold = json.loads(r["gold_pain_points"] or "[]")
        rec = predictions.get(r["item_id"], {"pain_points": []})
        raw = [p for p in rec["pain_points"]                   # D-114
               if not domains.excluded(domains.active(), p["issue"])]
        # what the pipeline stores: snapped quote (D-107), pack stage rule (D-108)
        pred = [{**p, "quote": quotes.snap(p["quote"], r["text"]),
                 "journey_stage": domains.stage_for(domains.active(), p["feature_area"], p.get("journey_stage"))}
                for p in raw]
        errors += bool(rec.get("error"))
        if rec.get("secs") is not None:
            secs.append(rec["secs"])
        has_g, has_p = bool(gold), bool(pred)
        c["rel_tp"] += has_g and has_p
        c["rel_fp"] += has_p and not has_g
        c["rel_fn"] += has_g and not has_p
        pairs = match(pred, gold)
        c["pp_tp"] += len(pairs)
        c["pp_pred"] += len(pred)
        c["pp_gold"] += len(gold)
        c["area_ok"] += sum(m["feature_area"] == g["feature_area"] for m, g in pairs)
        c["stage_ok"] += sum(m.get("journey_stage") == g.get("journey_stage") for m, g in pairs)
        c["faithful"] += sum(verify(m["quote"], r["text"]) for m in pred)
        c["raw_faithful"] += sum(verify(m["quote"], r["text"]) for m in raw)
    f = lambda tp, n: tp / n if n else 0.0
    rp, rr = f(c["rel_tp"], c["rel_tp"] + c["rel_fp"]), f(c["rel_tp"], c["rel_tp"] + c["rel_fn"])
    pp, pr = f(c["pp_tp"], c["pp_pred"]), f(c["pp_tp"], c["pp_gold"])
    f1 = lambda p, r: 2 * p * r / (p + r) if p + r else 0.0
    return {
        "items": len(rows), "errors": errors,
        "rel_P": rp, "rel_R": rr, "rel_F1": f1(rp, rr),
        "pp_P": pp, "pp_R": pr, "pp_F1": f1(pp, pr),
        "n_pred": c["pp_pred"], "n_gold": c["pp_gold"], "n_matched": c["pp_tp"],
        "area_acc": f(c["area_ok"], c["pp_tp"]), "stage_acc": f(c["stage_ok"], c["pp_tp"]),
        "faithful": f(c["faithful"], c["pp_pred"]),
        "raw_faithful": f(c["raw_faithful"], c["pp_pred"]),
        "sec_per_item": sum(secs) / len(secs) if secs else None,
    }


def report(label: str, s: dict) -> str:
    sec = f"{s['sec_per_item']:.0f}s" if s["sec_per_item"] is not None else "n/a"
    return (f"{label:<38} relF1 {s['rel_F1']:.2f} (P {s['rel_P']:.2f} R {s['rel_R']:.2f})  "
            f"ppF1 {s['pp_F1']:.2f} (P {s['pp_P']:.2f} R {s['pp_R']:.2f}; "
            f"{s['n_matched']}/{s['n_pred']} pred, {s['n_gold']} gold)  "
            f"area {s['area_acc']:.2f}  stage {s['stage_acc']:.2f}  "
            f"faithful {s['faithful']:.2f} (raw {s['raw_faithful']:.2f})  {sec}/item  errors {s['errors']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", required=True)
    ap.add_argument("--model", help="Ollama model, e.g. qwen3:4b")
    ap.add_argument("--prompt-file", help="prompt template to use instead of the pack's")
    ap.add_argument("--baseline", action="store_true",
                    help="score the sheet's model_pain_points column (no model calls)")
    ap.add_argument("--label", help="row label in the results file")
    ap.add_argument("--cache-file", help="score saved answers from a golden_runs .jsonl "
                    "(no model calls); only the items in it are scored")
    ap.add_argument("--labels-only", action="store_true",
                    help="use the public labels + local DB even if the private sheet exists")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    os.environ["VOC_DOMAIN"] = args.domain
    pack = domains.active()
    rows = load_sheet(args.domain, args.labels_only)
    if not rows:
        print("no reviewed rows in the golden sheet")
        return 1

    if args.cache_file:
        preds = {}
        for line in Path(args.cache_file).read_text(encoding="utf-8").splitlines():
            rec = json.loads(line)
            preds[rec["item_id"]] = rec
        rows = [r for r in rows if r["item_id"] in preds]
        label = args.label or f"saved answers {Path(args.cache_file).stem}"
    elif args.baseline:
        if any("model_pain_points" not in r for r in rows):
            ap.error("--baseline needs the private sheet (evals/golden/local/)")
        preds = {r["item_id"]: {"pain_points": json.loads(r["model_pain_points"] or "[]")}
                 for r in rows}
        label = args.label or "baseline (pipeline output)"
    else:
        if not args.model:
            ap.error("--model is required unless --baseline")
        template = (Path(args.prompt_file).read_text(encoding="utf-8") if args.prompt_file
                    else None)
        preds, meta = run_model(rows, args.model, template, pack)
        label = args.label or f"{args.model} prompt {meta['version']}"

    s = score(rows, preds)
    line = report(f"{label} [n={len(rows)}]", s)
    # Per-segment scores: each source, and each market among reviews.
    segments = defaultdict(list)
    for r in rows:
        segments[r["source"]].append(r)
        if r["source"] != "ombudsman_decision":
            segments[f"reviews/{r['market']}"].append(r)
    seg_lines = [report(f"  {k} [n={len(v)}]", score(v, preds))
                 for k, v in sorted(segments.items())]
    print("\n" + line + "\n" + "\n".join(seg_lines))
    RESULTS.mkdir(parents=True, exist_ok=True)
    with (RESULTS / f"golden_{args.domain}.txt").open("a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M  ") + line + "\n")
        for sl in seg_lines:
            f.write(" " * 18 + sl + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
