# 1. Project overview

## 1.1 What the project is

**VoC Copilot** turns messy customer feedback into evidence a product team can
act on. A pipeline of specialist stages:

1. collects feedback,
2. cleans and redacts it,
3. extracts atomic pain points with a local LLM,
4. groups them into themes,
5. counts the evidence and attaches verified, word-for-word quotes,
6. flags customer reactions (closing, cancelling, switching, escalating,
   asking for compensation), recommends improvements and has a second model
   family critique them,
7. exports a read-only, self-contained HTML dashboard.

It is an AI product-management portfolio project, built to run on one laptop
with free tools.

## 1.2 Focus: Amex card disputes, on a pipeline built for any company

| Domain pack | Subject | Data | Status |
|---|---|---|---|
| `card_disputes` | **American Express card disputes, US + UK + India, 2024–2026** | Public data only: UK Financial Ombudsman decisions, US CFPB complaint records, Amex India complaint disclosures, App Store reviews | Stages 0–4 built; extraction being tuned against a 50-item golden set |

The current focus is **American Express only** (D-080). The pipeline itself is
**multi-company and multi-domain** ("a system which can analyse public data of
different companies in different domains"): everything that changes between
subjects lives in a **domain pack** (see 1.5), so another company or domain is
a new pack, not new pipeline code. The Amex work is driven by the case study
*Amex Dispute Experience — Product Strategy* (6 slides).

The core pipeline was first built and tested on a synthetic test dataset
(Nov–Dec 2026); that dataset and its test pack were removed on 18 Dec 2026
(D-080).

## 1.3 Design rules (invariants)

These come from `DESIGN.md` §1. Every design choice is checked against them.

| # | Rule | How it is enforced |
|---|---|---|
| I1 | **The LLM labels, code counts.** Every number is computed by SQL/Python over stored rows. | Stage 4 is pure code; no model is ever asked "how many". |
| I2 | **Every quote is verbatim.** A quote not found word for word in the source is dropped. | Stage 4 `verify()`; the only tolerance is whitespace (PDF line breaks). |
| I3 | **Every model call returns validated JSON or fails loudly.** | Pydantic contracts; one retry with the error echoed back; then dead-letter. |
| I4 | **No raw customer text leaves the laptop.** | Stage 1 redaction; cloud routes in `llm.py` refuse payloads not marked `cloud_safe`. |
| I5 | **Every stage is idempotent and cached.** | Content-hash of each stage's input; unchanged input = skipped stage. |
| I6 | **One model in memory at a time.** | `models.py` loads/unloads per stage (8 GB RAM / 4 GB VRAM). |

Product rule from the plan: the output must read like *"12 of 50 reviews
mention onboarding confusion"* with quotes — never *"users are unhappy with
onboarding"*.

## 1.4 Architecture

```
 python -m voc.collect          python -m voc.orchestrator --domain <pack>        python -m voc.export
 (network, polite)              (offline, local)                                  (read-only)
 ┌──────────────┐   raw/   ┌────────────────────────────────────────────────┐   ┌──────────────┐
 │ FOS / CFPB / │ ───────▶ │ s0 ingest → s1 clean → s2 extract → s3 themes  │──▶│ HTML dashboard│
 │ App Store    │          │ → s4 evidence → s5 signals → s6 ⇄ s7 critic    │   │ (+ voc.report)│
 └──────────────┘          └──────────────────┬─────────────────────────────┘   └──────────────┘
                                              │ reads/writes
                                       SQLite: voc_<pack>.db
```

- **Collection is separate from the pipeline.** Collectors write files into
  `raw/` (git-ignored). Stage 0 reads only `raw/`, so a pipeline run never
  touches the network and is reproducible.
- **One SQLite file per domain:** `voc_<pack>.db`, e.g. `voc_card_disputes.db`
  (D-036, D-081).
- **Orchestrator** = a small dependency graph runner. Each stage module
  declares `STAGE`, `DEPS`, `NEEDS_MODEL`, `input_hash(conn)` and `run(conn)`.
  The runner checks the cache, loads the needed model, runs the stage and
  writes a `run_log` row.

## 1.5 Domain packs

A pack is one Python module, `voc/domains/<name>.py`, plus prompts in
`voc/prompts/<name>/`:

| Field | Meaning | card_disputes value |
|---|---|---|
| `NAME`, `COMPANY` | identity | `card_disputes`, `American Express` |
| `FEATURE_AREAS` | taxonomy for each pain point | 7 failure modes (see §2, stage 2) |
| `JOURNEY_STAGES` | second tag on each pain point | 6 stages |
| `SOURCE_WEIGHTS` | evidence confidence per source | Ombudsman 1.0, CFPB 0.6, app review 0.3 |
| `CHURN_FLAGS` | customer-reaction signals (stage 5) | close account, cancel card, switch issuer, regulator escalation, compensation sought |
| `DATE_FROM` / `DATE_TO` | window applied in stage 0 | 2024-01-01 to 2026-12-31 |
| `text_sources()` | loaders that become `items` | Ombudsman + App Store |
| `structured_sources()` | loaders that become `public_complaints` | CFPB |

The stage-2 output schema is **generated from the taxonomy**
(`domains.extraction_model`), so a new domain needs no schema code.
`domains.prompt()` refuses an extraction prompt that does not mention every
taxonomy key, so the prompt's hash (part of the cache key) also fingerprints
the taxonomy.

**Adding a company or domain:** write a pack module (taxonomy, journey
stages, weights, date window, source ids), two prompts (`s2_extract.md`,
`s3_name.md`), and a connector + loader only if a source is new. Then
`py -m voc.collect --domain <pack>` and `py -m voc.orchestrator --domain <pack>`.

## 1.6 Repository map

```
voc/
  orchestrator.py      stage registry + runner, --domain/--target/--db
  config.py            paths, active domain, DB path per domain
  db.py                schema, migrations, cache (cache_hit / invalidate), run_log, dead_letter
  llm.py               Ollama adapter: schema-constrained JSON, retry, thinking-off, output cap
  models.py            one-model-at-a-time lifecycle (Ollama LLM / embedder / optional Whisper)
  schemas.py           shared Pydantic contracts (ThemeName, Recommendation, Verdict, ...)
  collect.py           CLI: fetch public data into raw/
  report.py            CLI: text report from stage 4 output + CFPB counts
  connectors/          http (polite client), fos, cfpb, appstore
  domains/             __init__ (pack loading, schema generation), card_disputes
  prompts/<pack>/      s2_extract.md, s3_name.md
  stages/              s0_ingest, s1_clean, s2_extract, s3_themes, s4_evidence
evals/
  make_golden.py                builds a hand-labelling sheet for a pack
  eval_golden.py                scores a model + prompt against the golden sheet
  golden_io.py                  private sheet <-> public labels (D-121)
  golden/card_disputes_labels.csv   public labels, no texts (quotes as spans)
  golden/local/                 private labelling sheet with texts (git-ignored)
  results/                      baselines, score history
  results/golden_runs/          cached model answers (git-ignored: they quote texts)
raw/                  downloaded public data (git-ignored)
docs/                 this documentation
```

## 1.7 How to run

Requires Python 3.14 (`py` launcher on Windows), Ollama with `phi4-mini`
(and optionally `qwen3:4b`), and `pip install -r requirements.txt`.

```bash
# Amex: collect public data (network; polite; resumable)
py -m voc.collect --domain card_disputes                  # all sources
py -m voc.collect --domain card_disputes --only fos --max-fos 300

# Run the pipeline (offline). Stages already done on the same input are skipped.
py -m voc.orchestrator --domain card_disputes --target s4_evidence
py -m voc.orchestrator                                     # default domain (card_disputes)

# Read the results
py -m voc.report --domain card_disputes --quotes 2 [--market UK]

# Evals
py -m evals.make_golden --domain card_disputes --n 50      # labelling sheet
py -m evals.eval_golden --domain card_disputes --baseline  # score pipeline output
py -m evals.eval_golden --domain card_disputes --model qwen3:4b
```

Keep the laptop plugged in and on the High Performance power plan for model
runs (see [operations](06_operations_and_troubleshooting.md)).
