# 2. Pipeline stages

The plan defines eight stages (0–7). All eight and the dashboard are built
(18 Dec). Every built stage follows the same contract
(`DESIGN.md` §6.2):

1. compute `input_hash` over its input rows plus anything that changes its
   output (prompt version, model, parameters);
2. if `run_log` has an `ok` row for that hash, skip (cache hit, invariant I5);
3. make the one model it needs resident (I6);
4. run, writing its own tables;
5. write a `run_log` row (status, model, latency).

Per-item failures are written to `dead_letter` and the batch continues; a
stage-level failure halts the run, and the cache makes the next run resume at
the failed stage.

```
0 ingest ─▶ 1 clean ─┬─▶ 2 extract ─▶ 3 themes ─▶ 4 evidence ─┐
                     │                                          ├─▶ 6 recommend ⇄ 7 critic ─▶ dashboard
                     └─▶ 5 signals ─────────────────────────────┘
      built: 0–7, export, dashboard
```

---

## Stage 0 — Ingest (`voc/stages/s0_ingest.py`) — built

**What:** loads every source of the active domain pack into SQLite.

- Text sources → `items` (id, source, source_id, created_at, text, metadata,
  company, market, url).
- Structured sources with no free text (CFPB) → `public_complaints`. These are
  counted in code only and never sent to a model.
- Published statistics (optional pack hook `stats_sources()`; e.g. Amex
  India's annual complaint disclosures) → `public_complaint_stats`, filtered
  by period end date (D-093).

**Why:** one unified table lets every later stage ignore where the feedback
came from.

**How:**

- Loaders read local files only (`raw/`). Each loader has a `fingerprint()`, and the stage's cache key is
  those fingerprints plus the pack's date window. New data on disk or a new
  window means a re-run.
- **Date window** (added 17 Dec, user decision "2024 to 2026, three years"): rows
  outside `DATE_FROM`–`DATE_TO`, or with no date, are not ingested.
- Items are **upserted**, not deleted and re-inserted, because later tables
  point at `items` by foreign key.
- Items no source yields any more (for example, now outside the window) are
  removed together with their downstream rows, in foreign-key order
  (`theme_members`, `verified_quotes`, `pain_points`, `churn_flags`,
  `clean_items`, `items`).
- `public_complaints` is rebuilt every run (nothing points at it).

**Not built:** audio transcription (Whisper) and image OCR loaders. No Amex
public source needs them; `models.py` keeps optional Whisper support for a
future pack that does (D-083).

**Numbers now:** Amex 191 items (165 Ombudsman decisions,
26 app reviews) plus 4,297 CFPB rows; 4,553 rows were outside the window.

---

## Stage 1 — Clean (`voc/stages/s1_clean.py`) — built

**What:** writes `clean_items`: de-duplicated, language-tagged, PII-redacted
text. `text_redacted` is the only text any model ever sees (I4).

**How:**

- **Duplicates:** exact match after lower-casing and collapsing whitespace;
  the first id is canonical, later copies are flagged `is_duplicate=1`.
- **Language:** `langdetect` (seeded, deterministic).
- **Redaction:** Microsoft Presidio if installed, otherwise a regex fallback
  for emails, phone numbers and (added 17 Dec for Amex) **card numbers**
  (15–16 digits with optional separators, replaced by `<CARD_NUMBER>` before
  the phone rule so a card number is never half-redacted). Phone patterns cover
  US, UK, India and any "+country" number; India also gets Aadhaar and PAN
  (`<ID_NUMBER>`), applied after Presidio too (D-094, version `s1-v3`).

**Deviation:** Presidio and spaCy are listed in `requirements.txt` but are not
installed, so the **regex fallback is what actually runs** (the run log prints
`redactor: regex fallback`). Personal names are therefore not redacted by
code. For Amex this is low-risk because Ombudsman decisions are already
anonymised by the publisher ("Mr B", "Ms K"), but it should be fixed before
any non-public data is used.

---

## Stage 2 — Extract pain points (`voc/stages/s2_extract.py`) — built, being tuned

**What:** for each non-duplicate item, the local LLM returns 0..N atomic pain
points. Each pain point has:

| Field | Meaning |
|---|---|
| `issue` | short normalised problem statement, max 120 chars |
| `feature_area` | one taxonomy key (the "failure mode" for Amex) |
| `journey_stage` | (packs with stages) where in the journey the failure happened |
| `severity` | low / medium / high |
| `quote` | the evidence, copied word for word from the text (max 300 chars for generated schemas) |

**Why an LLM here:** reading a 2,000-character Ombudsman narrative and
splitting it into distinct, classified pains is language understanding, not
counting. The LLM only labels; it never counts (I1).

**How:**

- Prompt per pack: `voc/prompts/<pack>/s2_extract.md`. The text is inserted
  with `str.replace("{text}", ...)`, not `.format`, because prompts contain
  literal JSON braces.
- Output is constrained to the Pydantic schema through Ollama structured
  output (the JSON schema is passed as `format`, so the model can only produce
  valid JSON in that shape). Invalid output → one retry with the validation
  error echoed → dead-letter.
- **Checkpointing** (added 17 Dec): each model answer is saved to
  `s2_checkpoint` and committed before the next item, keyed by
  hash(text, prompt version, model). An interrupted run resumes; failed items
  are not saved, so they are retried.
- **Cache key:** item texts + prompt version + model id, plus (for generated
  schemas, added 18 Dec) the output schema itself.
- Before rebuilding, the stage deletes its downstream rows (`theme_members`,
  `verified_quotes`) and explicitly invalidates stages 3 and 4.

**Amex taxonomy** (from the case study's five failure modes, plus `dispute_outcome` and `other`):

| feature_area | Meaning |
|---|---|
| `transaction_clarity` | can't identify or understand a charge or refund on the account |
| `fraud_routing` | a fraud / unauthorised report handled like a merchant dispute (or the reverse), teams bouncing, scam handling |
| `evidence_traceability` | unclear what evidence is needed; evidence lost, ignored, judged insufficient; can't upload |
| `status_clarity` | no updates, slow investigation, wrong status, temporary credit re-debited without explanation |
| `channel_handoff` | passed between phone/chat/app/letters, callbacks not made, agents giving wrong information |
| `dispute_outcome` | the decision itself: chargeback lost/not pursued, Section 75 declined, refund refused |
| `other` | real dispute/fraud pain that fits none of the above |

**Amex journey stages** (the case study's five plus `outcome`): `find_charge`,
`choose_channel`, `pick_reason`, `send_evidence`, `wait_and_check`, `outcome`.

**Prompt versions (Amex):**

| Version | Date | Change | Why |
|---|---|---|---|
| v1 | 17 Dec | customer's pain with the issuer's handling, not the merchant problem; all keys listed; verbatim quotes | first version |
| v2 | 18 Dec | explicit scope (lending, credit file, account closure, fraud markers against the customer → empty); sharper area definitions; journey stage = **where the failure happened**, a declined claim is always `outcome`; strict quote rules (same apostrophes, capitals, spelling; no procedural ombudsman sentences) | the golden-set labelling showed these exact error types (see [evals](05_evals_and_models.md)) |
| v3 / v4 / per-source | 18 Dec | v3 precision rules + `fraud_marker`, `dispute_setup`; v4 short reviews prompt with `in_scope` first; then one prompt per source | D-103 |
| **v5.2** | 18 Dec | reviews: v4 + dispute/fraud-tool problems in scope, third example, stage follows failure mode; Ombudsman: v3.1 + "a refusal is outcome even after a long wait" | best on every measure of the golden set (D-106) |

**Quote snapping (D-107):** before a pain point is stored, a quote that is not
verbatim is replaced by the longest exact span of it in the source text
(whole words, ≥ 25 chars and ≥ half the quote; `voc/quotes.py`). Otherwise it
is stored as returned and stage 4 drops it. Verbatim rate 0.70 → 0.99.

**Run times:** Amex 191 items in
2 h 14 min (phi4-mini; long texts; laptop on the Power Saver plan for the
first ~1.5 h).

---

## Stage 3 — Themes (`voc/stages/s3_themes.py`) — built

**What:** groups pain points into themes and names each theme.

**Why code clusters and the LLM only names:** clustering by an algorithm is
reproducible and auditable; the model is used only for what it is good at
(writing a short label and summary), and never sees or produces counts.

**How:**

1. Embed each pain point's `issue` with **multilingual-e5-small** (with the
   model's required `"query: "` prefix).
2. **BERTopic**: UMAP (10 neighbours, 5 components, min_dist 0, cosine,
   seed 42) → HDBSCAN (min cluster size 5).
3. HDBSCAN outliers are reassigned to the nearest theme by embedding
   similarity, so every pain point lands in exactly one theme.
4. Swap models (I6): unload the embedder, load the LLM. For each theme the LLM
   sees the 8 members nearest the centroid plus 6 keywords and returns a
   `ThemeName` (label ≤ 60 chars, summary ≤ 200 chars). If naming fails, a
   keyword label is used and the call is dead-lettered.
5. Theme id = hash of its member ids (stable across re-runs).

**Same-problem merge (D-109):** after naming, themes in the same failure
mode are merged when their names are identical (ignoring case and plural) or
when the local LLM says yes to "same customer problem?" for every pair in the
group (complete linkage). Merged themes are named again. Amex 18 Dec: 26
clusters → 22 themes.

**Stage rule (D-108):** stage 2 stores `outcome` as the journey stage for
`dispute_outcome` and `fraud_marker` pain points (pack field `STAGE_FOR_AREA`).

All parameters are part of the cache key. Deletes `theme_evidence`,
`theme_breakdown`, `theme_members`, `themes` before rebuilding and invalidates
stage 4.

**Results:** on the synthetic test set (removed, D-080) stage 3 over-split:
16 themes for 8 planted, purity 0.75. Amex: 16 themes from 331 pain points in 79 s; two themes got the
same name, and several "chargeback declined" variants should be one theme.

---

## Stage 4 — Evidence (`voc/stages/s4_evidence.py`) — built 17 Dec

**What:** verified quotes, counts and breakdowns per theme. No model, ever.

**How:**

- **I2 quote check:** a pain point's quote is verified only if it appears in
  the redacted text the model was shown. Exact substring, or equal after
  collapsing whitespace. Result per pain point → `verified_quotes`.
- **I1 counts** per theme → `theme_evidence`:
  - `n_mentions`: distinct items with ≥ 1 pain point in the theme;
  - `n_total`: distinct non-duplicate items analysed;
  - `weighted_score`: sum over those items of the pack's source weight
    (evidence confidence; impact × confidence instead of raw volume);
  - `low_evidence`: 1 if no member has a verified quote (kept, flagged, nothing invented).
- **Breakdowns** → `theme_breakdown`: distinct items per value of market,
  source, journey stage, failure mode, severity and Ombudsman outcome.
- **Top quotes:** up to 3 verified quotes, one per item. Members whose
  failure mode is the theme's dominant one come first (v2 of the selection,
  added after a mis-clustered outlier became the face of a theme in testing),
  then by source weight, severity, readable length (40–280 chars) and id.

**Results:** Amex 272/331 verified,
59 dropped — 39 were invented by the model, 20 started word for word and then
drifted. All 16 Amex themes had at least one verified quote.

**Report:** `py -m voc.report --domain <pack>` prints themes ranked by
weighted score with breakdowns and quotes + source links, a failure-mode ×
journey-stage grid (distinct items with a verified pain point), and CFPB
counts by year, sub-issue and company response.

---

## Stage 5 — Customer-reaction signals (`s5_signals`) — built 18 Dec

**What:** per in-scope item, which reactions the CUSTOMER shows: close account,
cancel card, switch issuer, regulator escalation, compensation sought (D-110,
D-111). Stored in `churn_flags` (method `keyword+llm`).

**How:** code finds sentences where the customer is the subject of the action
("Mr/Mrs X …", "he/she …" in Ombudsman text, "I/we …" in reviews; D-118); the
local model confirms on those snippets only; a flag needs both. Items with no
such sentence get no model call. `regulator_escalation` is not asked for
Ombudsman decisions (true of all of them).

**18 Dec run:** 24 candidate items, 19 flags (compensation sought 11, cancel
card 3, close account 2, regulator 2, switch 1). Spot-check ~11 / 14 right
(misses: a letter's "we will be … cancelling your Card", one ambiguous). The
first, broad-keyword version gave 67 flags, mostly the issuer's own actions.
Not yet scored against labels.

## Stage 6 — Recommender (`s6_recommend`) — built 18 Dec

**Code picks the themes** (D-117): the highest weighted-score theme of each
failure mode, ranked by weighted score, top 5. **The model writes one
recommendation per theme**, seeing only that theme's code-built summary
(counts, markets, sources, severity, signals; no raw text, cloud-safe, I4) and
6 of its pain points. The theme id is set by code. Numbers not present in the
data are flagged (I1). **Model:** Groq when wired; until then phi4-mini.

## Stage 7 — Critic (`s7_critic`) — built 18 Dec

Per recommendation: code checks first — invented numbers → `unsupported`,
a title opening with a general aim (Improve / Enhance / Streamline …) →
`vague` (D-119). Then the critic answers two yes/no checks against the cited
theme only: `themes_match` (else `uncited`) and `supported` (else
`unsupported`). Rejected → rewritten by the recommender with the reason, at
most twice, then `needs_review`. Every verdict is stored per attempt.
**Model:** Gemini when wired; until then qwen3:4b with reasoning on (a
different family from the recommender; 12 / 12 on a critic test set, D-119).

**18 Dec run:** 5 recommendations; 1 approved (fraud-marker review process),
4 to human review (mostly `uncited` after two revisions).

## Export + dashboard — built 18 Dec, redesigned 18 Dec

`python -m voc.export --domain card_disputes` writes `exports/<pack>/bundle.json`
and `exports/<pack>/dashboard.html`: one self-contained file (no server, no
CDN, never calls a model) (D-113). The bundle carries one row per pain point
(`points`: theme, failure mode, stage, severity, text) plus each text's
source / market (`items`) and reaction flags (`item_flags`), so the page
recounts everything as distinct texts under any filter (D-120).

The page is built for a product manager finding problems:

- **Filter bar:** market, source, high severity only; a focus label with ×.
- **4 KPI tiles:** texts with a problem, distinct problems, % high severity,
  customers reacting. All follow the filters.
- **Where disputes break:** failure mode × journey stage heatmap. Click a
  cell, a row or a column to focus the page on it.
- **How customers react:** bars per reaction (compensation, cancel, close,
  regulator, switch). Click one to see only those texts.
- **Top problems:** themes ranked by evidence-weighted score, with a severity
  mini-stack and a recommendation marker. Click one to open a side panel:
  summary, 3 stats, markets, journey stages, reactions, recommendation with
  the critic trail, verified quotes with links.
- **Recommendations:** cards with critic status; hover for the reasoning,
  click for the problem.
- **Collapsed:** India RBI disclosure; sources and method.

User guide: [10_dashboard_guide.md](10_dashboard_guide.md).

**Pipeline page** (`exports/<pack>/pipeline.html`, D-124): an animated flow
chart of the sources, the orchestrator, stages 0–7, export and dashboard.
Agents (model-run stages) are blue, code is neutral, data is dashed. Each box
shows its count from the last run; "Replay last run" steps through the stages
in run order with their real durations (sped up) and writes a run log; clicking
a box explains what it does, its model and fallback, and how it fails. Numbers
come from `run_log` and table counts only (`export.flow`). Linked from the
dashboard header.
