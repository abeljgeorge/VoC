# VoC Copilot — Design Document

*Engineering design: the "how". The product plan (what and why) is
`docs/00_product_plan.md`; every decision and its reason is in
`docs/09_decision_log.md`.*

---

## 1. Design goals and invariants

| # | Invariant | Enforced by |
|---|---|---|
| I1 | **The LLM labels, code counts.** Every number shown is computed by SQL/Python over stored rows. | Stage 4 is pure code. No model is asked "how many". |
| I2 | **Every quote is verbatim.** A quote not found in its source text is dropped. | Stage 2 snaps near-verbatim quotes to the longest exact span of the source (D-107); stage 4 `verify()` against the redacted text the model saw (whitespace-tolerant only). |
| I3 | **Each agent returns validated JSON or fails loudly.** | Pydantic contract per agent; Ollama structured output; one retry with the error echoed; then dead-letter. |
| I4 | **No raw customer text leaves the laptop.** | Stage 1 redaction; cloud routes in `llm.py` refuse payloads not marked `cloud_safe`. |
| I5 | **Every stage is idempotent and cached.** | Content-hash of each stage's input; skip when an `ok` run exists for that hash. |
| I6 | **One model in memory at a time.** | `models.py` loads/unloads per stage (8 GB RAM / 4 GB VRAM). |

---

## 2. System architecture

```
 PUBLIC SOURCES              LOCAL LAPTOP
 ┌──────────────┐  collect   ┌──────────┐   stage 0 reads   ┌──────────────────────────────┐
 │ ombudsman    │──────────▶ │  raw/    │ ────────────────▶ │ orchestrator (graph runner)  │
 │ regulator DB │  (polite,  │ (files)  │                   │  s0 → s1 → s2 → s3 → s4      │
 │ app reviews  │  network)  └──────────┘                   │  → s5 → s6 ⇄ s7              │
 └──────────────┘                                           └──────────────┬───────────────┘
                                                                           │ reads/writes
                                                                  SQLite voc_<domain>.db
                                                                           │
                                         redacted theme summaries only ────┤──── export (voc.export)
                                                     ▼                     ▼
                                           Groq / Gemini (or local)  static HTML dashboard + pipeline page
```

- **Collection is separate from the pipeline.** `python -m voc.collect` fetches
  into `raw/` (git-ignored); the pipeline only reads `raw/`, so runs are
  offline and reproducible, and stage 0's cache key is the data on disk.
- **One SQLite file per domain** (`voc_<domain>.db`).
- **The dashboard never runs the pipeline**; it reads an exported, trimmed copy.

### Module layout

```
voc/
  orchestrator.py   stage registry + topological runner; --domain, --target, --db
  config.py         paths; active domain (VOC_DOMAIN, default card_disputes); DB per domain
  db.py             schema, migrations, cache_hit / invalidate, run_log, dead_letter
  llm.py            Ollama adapter: JSON schema output, retry, thinking off, output cap; cloud stubs
  models.py         one-model-at-a-time lifecycle (Ollama LLM, embedder, optional Whisper)
  schemas.py        shared contracts (Severity, ThemeName, Recommendation, Verdict, ...)
  collect.py        CLI: fetch public data for a domain into raw/
  report.py         CLI: read-only report from stage-4 output
  connectors/       http (polite client), fos, cfpb, appstore
  domains/          __init__ (pack loading, schema generation, prompt check), card_disputes
  prompts/<domain>/ s2_extract.md, s3_name.md
  stages/           s0_ingest, s1_clean, s2_extract, s3_themes, s4_evidence
evals/
  make_golden.py    labelling sheet for a domain
  eval_golden.py    score a model + prompt against the sheet
```

---

## 3. Data model (SQLite, one file per domain)

```sql
-- Stage 0: text items (become LLM input)
CREATE TABLE items (
  id TEXT PRIMARY KEY,           -- e.g. fos_DRN-5417793, as_gb_13979552141
  source TEXT NOT NULL,          -- ombudsman_decision | app_review | ...
  source_id TEXT, created_at TEXT,
  text TEXT NOT NULL,            -- for FOS: the customer's side of the decision only
  lang TEXT, metadata TEXT,      -- JSON: outcome, rating, business, ...
  company TEXT, market TEXT, url TEXT
);
-- Stage 0: structured complaints with no text (counted only, never modelled)
-- Stage 0: published complaint statistics (e.g. RBI-mandated bank disclosures)
CREATE TABLE public_complaint_stats (source, company, market, period, period_end,
  dimension, category, value INTEGER, url,          -- dimension: summary | top_category | ground
  PRIMARY KEY (source, company, period, dimension, category));
CREATE TABLE public_complaints (
  id TEXT PRIMARY KEY, source TEXT NOT NULL, company TEXT, market TEXT,
  date_received TEXT, product TEXT, sub_product TEXT, issue TEXT, sub_issue TEXT,
  company_response TEXT, timely TEXT, state TEXT, url TEXT
);
-- Stage 1
CREATE TABLE clean_items (
  id TEXT PRIMARY KEY REFERENCES items(id),
  text_redacted TEXT NOT NULL,   -- the ONLY text a model sees
  lang TEXT NOT NULL, is_duplicate INTEGER NOT NULL DEFAULT 0, dup_of TEXT
);
-- Stage 2
CREATE TABLE pain_points (
  id TEXT PRIMARY KEY,           -- hash(item_id, issue)
  item_id TEXT NOT NULL REFERENCES items(id),
  issue TEXT NOT NULL, feature_area TEXT NOT NULL, severity TEXT NOT NULL,
  quote TEXT NOT NULL, journey_stage TEXT
);
CREATE TABLE s2_checkpoint (     -- per-item answers, committed as they arrive
  item_id TEXT NOT NULL, key TEXT NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL,
  PRIMARY KEY (item_id, key)     -- key = hash(text, prompt version, model)
);
-- Stage 3
CREATE TABLE themes (id TEXT PRIMARY KEY, label TEXT NOT NULL, summary TEXT);
CREATE TABLE theme_members (theme_id TEXT REFERENCES themes(id),
  pain_point_id TEXT REFERENCES pain_points(id), PRIMARY KEY (theme_id, pain_point_id));
-- Stage 4 (computed, never model-authored)
CREATE TABLE theme_evidence (theme_id TEXT PRIMARY KEY REFERENCES themes(id),
  n_mentions INTEGER NOT NULL, n_total INTEGER NOT NULL, top_quotes TEXT NOT NULL,
  weighted_score REAL, low_evidence INTEGER);
CREATE TABLE theme_breakdown (theme_id TEXT REFERENCES themes(id), dimension TEXT,
  value TEXT, n_items INTEGER, PRIMARY KEY (theme_id, dimension, value));
CREATE TABLE verified_quotes (pain_point_id TEXT PRIMARY KEY REFERENCES pain_points(id),
  verified INTEGER NOT NULL);
-- Stages 5-7
CREATE TABLE churn_flags (...); CREATE TABLE recommendations (...); CREATE TABLE critic_verdicts (...);
-- Cross-cutting
CREATE TABLE run_log (run_id, stage, input_hash, status, model, latency_ms, tokens, error, created_at);
CREATE TABLE dead_letter (stage, item_id, payload, error, created_at);
```

Missing columns are added to older files by `db._migrate()`.

---

## 4. Agent contracts

### Stage 2 — extractor (generated per domain)

`domains.extraction_model(pack)` builds the contract from the pack:

```python
PainPoint_<pack>:
  issue: str            (max 120 chars)
  feature_area: Literal[<pack.FEATURE_AREAS keys>]
  severity: Literal["low", "medium", "high"]
  quote: str            (max 300 chars; verified verbatim in stage 4)
  journey_stage: Literal[<pack.JOURNEY_STAGES keys>]   # if the pack has stages
ExtractionResult_<pack>:
  pain_points: list[PainPoint_<pack>]                   # may be empty
```

The JSON schema is passed to Ollama as `format`, so the model can only emit
that shape; the length limits are enforced while it generates.

### Stage 3 — theme namer

```python
class ThemeName(BaseModel):
    label: str = Field(max_length=60)
    summary: str = Field(max_length=200)   # redacted, cloud-safe
```

### Stages 5–7

```python
class ChurnJudgment(BaseModel):            # flag names from pack.CHURN_FLAGS
    flags: list[str]; confidence: float (0..1)
class Recommendation(BaseModel):
    title: str; rationale: str; theme_ids: list[str]   # must reference real themes
class CriticChecks(BaseModel):             # stage 7 asks these; code derives Verdict
    themes_match: bool; supported: bool      # vagueness + numbers checked by code
class Verdict(BaseModel):
    verdict: Literal["approve", "reject"]
    reason: Optional[Literal["vague", "uncited", "unsupported"]]  # required iff reject
```

---

## 5. LLM adapter (`llm.py`)

`complete(prompt, schema, route=..., model=None)`:

- **local** → Ollama: `format=<json schema>`, `temperature 0`,
  `num_predict` = `VOC_MAX_OUTPUT_TOKENS` (default 1,024, stops repetition
  loops), `think=False` for hybrid reasoning families (qwen3, deepseek-r1,
  magistral).
- Parse into the schema; on a validation error, **retry once** with the error
  echoed back; then raise `LLMError` (the stage dead-letters the item).
- **recommender / critic** (cloud) → refuse unless `cloud_safe=True` (I4).
  Groq/Gemini are not wired yet, so these routes fall back to local with a warning.

---

## 6. Orchestration and execution

### 6.1 Graph

```
0 ingest ─▶ 1 clean ─┬─▶ 2 extract ─▶ 3 themes ─▶ 4 evidence ─┐
                     └─▶ 5 signals ──────────────────────────────┴─▶ 6 recommend ⇄ 7 critic ─▶ export
```

Each stage module declares `STAGE`, `DEPS`, `NEEDS_MODEL`, `input_hash(conn)`,
`run(conn)`. `--target` runs a stage and its dependencies only.

### 6.2 Per-stage contract

1. compute `input_hash` over input rows + everything that changes the output
   (prompt version, model id, output schema, parameters, code version tags);
2. **cache check:** skip if `run_log` has `status='ok'` for (stage, hash);
3. make the needed model resident (I6);
4. run; write output tables;
5. write a `run_log` row.

**Invalidation:** the cache is hash-only. A stage that deletes another stage's
rows because of a foreign key (stage 2 clears `theme_members` and
`verified_quotes`; stage 3 clears stage-4 tables) calls `db.invalidate()` on
that stage, so it recomputes next time.

### 6.3 Failure policy

| Failure | Granularity | Behaviour |
|---|---|---|
| Model output fails validation | per call | retry once with the error echoed → **next model in the fallback chain** (`VOC_FALLBACK_MODELS`, default `qwen3:4b`; swapped in one at a time, I6) → dead-letter the item → continue |
| Model loops / runs long | per call | output cap ends it → treated as a validation failure (above) |
| Ollama unreachable | per call | wait 10 s and 30 s and retry; no model fallback (all local models share the server) → dead-letter |
| Explicit model requested (evals) | per call | **no fallback**, so a model comparison never mixes in another model's answers |
| Theme naming fails (all models) | per theme | keyword-based label; call dead-lettered |
| Quote not verbatim | per quote | dropped; theme flagged low-evidence if it has no verified quote |
| Cloud route unavailable | per call | falls back to local Ollama |
| Stage failure rate > `VOC_MAX_FAIL_RATE` (5%) | per stage | logged **`partial`**: output still flows downstream, but the stage is **not cached**, so the next run re-runs it and retries only the failed items (successes are checkpointed) |
| Some items failed, ≤ 5% | per stage | logged `ok` (cached); failed items stay as open dead letters; `--retry-failed` re-runs just those |
| Every item fails | per stage | stage raises; run halts; next run resumes from the checkpoint |

Bookkeeping: the model that answered each item is stored
(`s2_checkpoint.model`, `pain_points.extracted_by`). Dead letters have a
`resolved` flag: a stage re-run closes its open letters, and items that fail
again get new ones, so open dead letters always mean "failed in the latest
run". Tests: `tests/test_fallback.py`.

### 6.4 Resource lifecycle

```
stage 0, 1, 4  no model
stage 2        load LLM (Ollama) → extract
stage 3        unload LLM, load embedder → cluster → unload embedder, load LLM → name themes
stage 5        LLM (phi4-mini) on keyword snippets only
stage 6        recommender: Groq when wired, else phi4-mini
stage 7        critic: Gemini when wired, else qwen3:4b with reasoning (swapped in, I6)
```

---

## 7. Domain packs

A pack is `voc/domains/<name>.py` plus `voc/prompts/<name>/`:

| Field | Purpose |
|---|---|
| `NAME`, `COMPANY` | identity; `NAME` is also the prompts folder |
| `FEATURE_AREAS` | taxonomy key → description (stage 2 `feature_area`) |
| `JOURNEY_STAGES` | optional second tag (`pain_points.journey_stage`) |
| `SOURCE_WEIGHTS` | evidence confidence per source (0..1) |
| `CHURN_FLAGS` | escalation / attrition signals (stage 5) |
| `DATE_FROM`, `DATE_TO` | window applied in stage 0 (undated rows excluded) |
| `SOURCE_IDS` | company identifiers per source (search names, app ids) |
| `text_sources()` | loaders → `items` |
| `structured_sources()` | loaders → `public_complaints` |
| `stats_sources()` | optional: loaders → `public_complaint_stats` (published aggregates) |
| `SCOPE_GATE`, `S2_VARIANTS` | optional: per-source stage-2 prompt and an `in_scope` field answered first (code drops pain points if false) |

`domains.prompt()` refuses an `s2_*` prompt that doesn't mention every
taxonomy and journey key, so the prompt's hash also fingerprints the taxonomy.

**Adding a company or domain:** write a pack module (taxonomy, stages,
weights, sources), two prompts, and — if its sources are new — a connector
with `collect()` (network) and a loader with `load()` + `fingerprint()`
(offline). No stage code changes.

### 7.1 `card_disputes` (American Express, US + UK + India, 2024–2026)

| Source | Market | Kind | Weight |
|---|---|---|---|
| UK Financial Ombudsman final decisions | UK | text | 1.0 |
| CFPB complaint database (no narratives) | US | structured | 0.6 |
| Amex India annual complaint disclosures (RBI-mandated) | India | statistics | — (not modelled) |
| App Store reviews | US + UK + India | text | 0.3 |
| Reddit | US + UK + India | text | planned |

Details, numbers and limits: `docs/04_data_sources.md`.

---

## 8. Observability

`run_log` answers which stage ran, failed or was a cache hit, with latency
and model; `dead_letter` holds every failed item with its error;
`s2_checkpoint` holds every raw extraction answer. Eval history is appended to
`evals/results/golden_<domain>.txt`.

---

## 9. Open design questions

- Cluster granularity: HDBSCAN min cluster size and merging near-duplicate themes.
- Taxonomy: whether to add a `dispute_setup` failure mode; whether fraud markers lodged against customers are in scope.
- Critic calibration against hand labels before relying on the reject loop.
- Embedding upgrade (bge-m3) only if theme coherence is weak.
