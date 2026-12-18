# 9. Decision log

Every decision in the project, with its reason. Newest decisions are appended
at the end; nothing is deleted. A decision that is later reversed stays in the
log and gets a status of **Superseded by D-xxx**.

**Fields**

- **Date** in IST.
- **By** says who made it: *Plan* (the original product plan, Oct 2026), *User*,
  *Claude → User* (Claude proposed, the user approved), or *Claude* (a
  technical choice made while building, explained here so it can be
  challenged).
- **Status** is Active, Superseded, Deferred or Rejected.

**Rule for future work:** any new decision (product, data, model, parameter,
threshold, process) gets a new entry here, in the same change that implements
it.

---

## A. Product and scope

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-001 | Oct 2026 | Plan | Build a **Voice of Customer pipeline of specialist agents** (extract → cluster → evidence → churn → recommend → critique) | single "summarise feedback" prompt; off-the-shelf VoC tool | Shows an evaluated multi-agent product, not a demo; each agent gets its own contract and eval | Active |
| D-002 | Oct 2026 | Plan | First domain: a **single consumer-app domain** | other app categories | Plentiful public reviews and clear churn signals to build against | **Superseded** by D-006 and D-080 (Amex only; test domain removed) |
| D-003 | Oct 2026 | Plan | **Local-first, near-zero budget**: Ollama for per-item work, free cloud tier only for stages 6–7 | all-cloud APIs | Free; private; the cloud steps only see redacted summaries | Active |
| D-004 | Oct 2026 | Plan | **Output quality bar**: "12 of 50 reviews mention X" with quotes, never "users are unhappy with X" | narrative summaries | Product teams act on counted, quoted evidence | Active |
| D-005 | Oct 2026 | Plan | Build and test the core pipeline on **synthetic data with planted ground truth** | real company data | Every stage becomes measurable; no privacy or consent issues | **Superseded** by D-080 (dataset removed 18 Dec; Amex uses a golden set, D-066) |
| D-006 | 17 Dec 19:59 | User | Apply the pipeline to **Amex card disputes** | stay on the first test domain | User's case study *Amex Dispute Experience — Product Strategy* | Active |
| D-007 | 17 Dec 20:05 | User | Make it **a system that analyses public data of different companies in different domains** | one-off Amex fork of the code | Reusable product; the next company/domain should be config, not code | Active (→ D-020) |
| D-008 | 17 Dec 20:09 | User | **Amex only** (no competitor issuers) | Amex + other issuers for comparison | Keep scope buildable; the case study is about Amex | Active |
| D-009 | 17 Dec 20:09 | User | **US and UK only** | US, UK and India (as in the case study) | India complaint data is harder to obtain; two markets are enough to start | **Superseded** by D-092 (India re-added 18 Dec) |
| D-010 | 17 Dec 20:48 | User | **Only data from 2024-01-01 to 2026-12-31** (three years) | all available years | Recent, comparable period; older CFPB data reflects older processes | Active |
| D-011 | 17 Dec 20:58 | Claude → User | Build **stage 4 now; defer stages 5–7** until Amex results and golden-set tuning | build all remaining stages at once | Nothing can be read without stage 4; stages 5–7 depend on trustworthy stage 2–3 output | Active |
| D-012 | 17 Dec 23:17 | User | **Commit and push** the Amex work to GitHub (public data and labels included; `raw/` and `*.db` excluded) | keep local | Version history and backup; raw data is large and rebuildable | Active |
| D-013 | 18 Dec 12:05 | User | Write **full project documentation** in `docs/` and **log every decision with its reason** | rely on DESIGN.md + commits | Traceability for the portfolio write-up; nothing should be lost between sessions | Active (this file) |

## B. Data sources and collection

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-014 | 17 Dec 20:05 | Claude → User | Amex sources: **UK Financial Ombudsman (FOS) decisions, US CFPB complaint database, App Store reviews (US + UK)**; Reddit later | Trustpilot, Google Play, news, social media | All public and legal to access; FOS decisions are long, detailed and dispute-specific; CFPB is the US regulator's own data | Active |
| D-015 | 17 Dec 20:24 | User | **FOS by automated keyword search, done politely** | manual download; bypass the reCAPTCHA on the business filter | Keyword search is public; bypassing a captcha is not acceptable | Active |
| D-016 | 17 Dec 20:24 | User | **Reddit: add it later** | build now | Needs API credentials | Deferred |
| D-017 | 17 Dec | Claude | FOS search queries: **"American Express" + chargeback / section 75 / dispute / fraud**, newest first; cap split evenly across queries (default 300 decisions) | one broad query | These four terms cover dispute and fraud decisions; even split avoids one query crowding out the rest | Active |
| D-018 | 17 Dec | Claude | Keep a FOS result only if **its listed business contains the company name**, and only if the customer's story matches a **dispute/fraud relevance pattern** | keep every search hit | Keyword search returns other firms and unrelated complaints (lending, closures) | Active (184 indexed → 165 relevant) |
| D-019 | 17 Dec | Claude | Use only the **customer's side of each FOS decision**: "The complaint" + "What happened", stopping before the ombudsman's reasoning; **cap 6,000 characters** | whole decision | The ombudsman's findings are not customer voice; the cap keeps prompts inside the 4k context | Active (extended by D-047) |
| D-020 | 17 Dec | Claude | **Politeness**: one request at a time, fixed delay (3 s default, 2 s App Store), retries with backoff on 429/5xx, generic User-Agent, cached downloads | parallel fetching | Respect public servers; no personal details sent | Active |
| D-021 | 17 Dec | Claude | CFPB: send **Python's default User-Agent** | custom descriptive UA | CFPB returned HTTP 403 to the custom UA; the default UA is honest and accepted | Active |
| D-022 | 17 Dec | Claude | CFPB is **structured-only**: stored in `public_complaints`, counted in code, never sent to a model | treat as text | CFPB no longer publishes complaint narratives (absent from the API and bulk CSV, Dec 2026) | Active |
| D-023 | 17 Dec | Claude | CFPB filter: company "AMERICAN EXPRESS COMPANY", credit card products, five dispute/fraud issues | all Amex complaints | Keep to dispute and fraud servicing | Active |
| D-024 | 17 Dec | Claude | App Store: public RSS, 10 pages per market, merged into one file so history accumulates; keep reviews matching a dispute/fraud pattern | Google Play; paid review APIs | RSS is public and free; it only exposes the latest ~500 per market, so merging preserves older ones | Active (26 relevant reviews, all 2026) |
| D-025 | 17 Dec | Claude | **Source weights**: Ombudsman 1.0, CFPB 0.6, App Store 0.3 (unknown source 0.5) | equal weights; volume only | Evidence confidence: an adjudicated, detailed decision > a structured complaint > a one-line review. Values are judgement calls, open to change | Active |
| D-026 | 17 Dec | Claude | **Undated rows are excluded** when a window is set | keep them | A row with no date can't be shown to be in the window | Active |
| D-027 | 17 Dec | Claude | Collection (`voc.collect`, network) is **separate from the pipeline** (offline, reads `raw/`) | fetch inside stage 0 | Reproducible runs; stage 0's cache key is the data on disk | Active |

## C. Architecture and engineering

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-028 | Oct 2026 | Plan | **Invariants I1–I6** (code counts, verbatim quotes, validated JSON, no raw text to cloud, cached stages, one model at a time) | — | The whole system's trust story | Active |
| D-029 | Oct 2026 | Plan | **SQLite**, one file | Postgres + pgvector | Zero setup, single file, easy to ship | Active |
| D-030 | Oct 2026 | Plan | **Plain-Python graph orchestrator** first, LangGraph port later | CrewAI, AutoGen, LangGraph first | Debuggable; honest before/after comparison | Active (port deferred) |
| D-031 | Oct 2026 | Plan | **Pydantic** contracts for every model output | manual checks | Enforces JSON contracts (I3) | Active |
| D-032 | Oct 2026 | Plan | **SQLite `run_log`** for tracing | Langfuse (needs Docker), Arize Phoenix | Docker would compete for 8 GB RAM | Active |
| D-033 | 17 Dec | Claude → User | **Domain packs**: taxonomy, journey stages, weights, churn flags, window and loaders as a Python module per domain; prompts per pack | if/else per domain in each stage | A new company or domain is config, not code (D-007) | Active |
| D-034 | 17 Dec | Claude | **Stage-2 schema generated from the pack taxonomy** (the first pack pinned its original schema) | hand-written schema per pack | No schema code per domain | Active (pinning removed, D-084) |
| D-035 | 17 Dec | Claude | `domains.prompt()` **refuses an extraction prompt that doesn't name every taxonomy key** | trust the author | The prompt hash is part of the cache key, so it must also fingerprint the taxonomy | Active |
| D-036 | 17 Dec | Claude | **One SQLite file per domain** (`voc_<pack>.db`; the first pack kept `voc.db` until D-081) | one shared DB with a domain column | Isolation; no risk of mixing domains in counts | Active |
| D-037 | 17 Dec | Claude | Items are **upserted**; stale items deleted with downstream rows in FK order | delete and re-insert all | Downstream tables reference items by foreign key | Active |
| D-038 | 17 Dec ~21:30 | Claude | **Cache: hash-only + explicit `invalidate()`** when a stage deletes another stage's rows | make-style (re-run if any upstream ran later), committed in `2e8786f` | Make-style would force an hour-long stage-2 re-run whenever ingest re-ran on identical data | Active (supersedes the make-style rule) |
| D-039 | 17 Dec | Claude | **Card-number redaction** (15–16 digits), applied before phone redaction | none | Dispute text can contain card numbers; ordering avoids half-redaction | Active |
| D-040 | 17 Dec 22:24 | User | **Stage 2 saves each answer as it goes** (`s2_checkpoint`, keyed by text + prompt version + model) | save at the end | A crash or sleep during a multi-hour run lost everything | Active |
| D-041 | 17 Dec | Claude | Failed items are **not checkpointed** | save failures | So they are retried on the next run | Active |

## D. Pipeline method choices

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-042 | Oct 2026 | Plan | **Clustering by BERTopic (UMAP + HDBSCAN)**; the LLM only names themes | KMeans; LLM-only grouping | Finds the number of clusters itself; reproducible; recognisable method | Active |
| D-043 | Oct 2026 | Plan | **multilingual-e5-small** embeddings | bge-m3, nomic-embed-text | Small, multilingual, leaves RAM free; upgrade only if clusters are weak | Active |
| D-044 | Nov/Dec | Claude | Stage-3 parameters: UMAP 10 neighbours, 5 components, min_dist 0, cosine, seed 42; HDBSCAN min cluster 5; 8 representatives and 6 keywords for naming; outliers reassigned by embedding similarity | BERTopic defaults | Small datasets (≈200–330 points) need small neighbourhoods; reassignment means every pain point is counted in stage 4 | Active (tuning deferred, D-071) |
| D-045 | 17 Dec | Claude | Amex taxonomy = the case study's **5 failure modes + `dispute_outcome` + `other`**; journey = the **5 case-study stages + `outcome`** | case study only | Many complaints are about the decision itself, which no case-study failure mode covers | Active (see D-066) |
| D-046 | 17 Dec | Claude | Extraction prompt: extract **the customer's pain with the issuer's handling**, not the merchant's failing | extract all complaints | The product question is the issuer's dispute experience | Active |
| D-047 | 17 Dec ~23:20 | Claude | Collector fix: also stop at "My/Provisional findings", "I issued a provisional decision", "I've considered all the available evidence and arguments"; **except** an "I issued… below is a copy" intro | leave as is | 11 decisions included the ombudsman's findings; 2 decisions' stories follow that intro | Active |
| D-048 | 17 Dec | Claude | Stage 4 quote check tolerates **whitespace only** | fuzzy matching | PDF reflow changes line breaks; anything looser would let paraphrases through (I2) | Active |
| D-049 | 17 Dec | Claude | A theme with no verified quote is **kept and flagged low-evidence** | drop it | Don't hide a signal; don't invent evidence | Active |
| D-050 | 17 Dec | Claude | Top quotes: up to 3, one per item, **dominant failure mode first**, then weight, severity, readable length (40–280), id | first 3 found | A mis-clustered outlier became a theme's face in testing | Active (selection v2) |
| D-051 | 17 Dec | Claude | Report ranks themes by **evidence-weighted score**, shares shown as "share of analysed items", never prevalence | rank by count | Public complaints are a self-selected sample | Active |
| D-052 | 17 Dec 22:52 | User (after Claude's measurement) | **Do not shorten Ombudsman texts to ~2,000 chars** for speed | 2,000-char cap | Median was already 2,329; the cap would cut 62% of decisions and drop the later journey stages and quotes | Rejected option recorded |

## E. Models and LLM behaviour

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-053 | Oct 2026 | Plan | Local model by **bake-off on our own golden set**: phi4-mini vs Gemma 3 4B vs Qwen3 4B; rule: best recall among models with ≥ 95% valid JSON first try, ties broken on speed | leaderboard pick | Our data, our task | Active (in progress) |
| D-054 | 12 Nov | Claude | Start with **phi4-mini** before the bake-off | wait for the bake-off | Fits the 4 GB GPU; unblocked building stages 2–4 | Active (being compared) |
| D-055 | Oct 2026 | Plan | Cloud models for stages 6–7: **Groq (recommender) and Gemini (critic)**, different families, Ollama fallback | one cloud model | A critic from a different family doesn't grade its own work | Deferred with stages 6–7 |
| D-056 | 12 Nov | Claude | **Temperature 0** and Ollama structured output (JSON schema as `format`) | free text + parsing | Deterministic, and malformed JSON is impossible / measured | Active |
| D-057 | 12 Nov | Claude | **One retry with the validation error echoed**, then dead-letter | no retry; many retries | Lifts the valid-JSON rate of small models; bounded cost | Active |
| D-058 | 17 Dec 22:58 | Claude → User | Choose a better model **by golden-set scores**, not by guess | switch to qwen3 immediately | Evidence before change | Active |
| D-059 | 17 Dec 23:18 | User | **Install and test qwen3:4b** | gemma3:4b first | User expected it to be better; it was also the plan's candidate | Active |
| D-060 | 17 Dec 23:18 | Claude | **Thinking mode off** for hybrid reasoning models (qwen3, deepseek-r1, magistral) | leave on | Thinking is slow and can push the JSON out of the 4k context; the plan said the same | Active |
| D-061 | 18 Dec 11:12 | Claude | **Output cap: 1,024 tokens** per answer (`VOC_MAX_OUTPUT_TOKENS`) | no cap; repeat penalty | A loop reached 1,789 tokens (normal 200–400); a repeat penalty would also penalise copying verbatim quotes | Active |
| D-062 | 18 Dec ~11:50 | Claude | **`quote` max 300 characters** in generated schemas (enforced by Ollama's grammar during generation) | rely on the token cap | qwen3 looped inside the quote string; the cap forces the string to close, and its opening stays verbatim | Active |
| D-063 | 18 Dec ~11:50 | Claude | **Output schema is part of the stage-2 and eval cache keys** (generated schemas only) | prompt + model only | A schema change must re-run | Active (applies to every pack since D-084) |
| D-064 | 17 Dec 22:40 | Claude (user agreed) | **High Performance power plan** via `powercfg` | Power Saver (was active); Balanced | GPU ran at 615 MHz on Power Saver even on mains; 1,875 MHz after | Active |

## F. Evaluation

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-065 | Oct 2026 | Plan | Evals with **Promptfoo + own Python scripts** | Ragas, DeepEval | Free and simple | Changed: only own Python scripts so far (simpler to keep caching and the stage-4 verify rule identical); Promptfoo not used |
| D-066 | 17 Dec 23:11 | User | **Claude labels the 50-item golden set**; rows marked `reviewed=claude`, reasons in `notes`; user spot-checks ~10 | user labels all 50 | User request. Marking keeps it honest: the set measures agreement with Claude, not human ground truth | Active |
| D-067 | 17 Dec 23:11 | Claude | Labelling scope: **fraud markers (CIFAS) lodged against the customer are out of scope**; lending, credit-file, account-closure complaints → no pain points | include them | They are account management, not dispute/fraud servicing; flagged for the user to overrule | **Superseded** by D-100 (user, 18 Dec) |
| D-068 | 17 Dec 23:11 | Claude | Labelling rule: **journey stage = where the failure happened**; a declined claim is `outcome` | where the customer was when complaining | The model labelled almost everything `wait_and_check`, which is useless for the journey grid | Active |
| D-069 | 17 Dec 23:11 | Claude | Dispute set-up errors (wrong reason code, wrong amount, not warned) labelled **`other`** for now; suggest a new area `dispute_setup` | invent the area now | Taxonomy changes are the user's call | **Superseded** by D-101 (user, 18 Dec) |
| D-070 | 17 Dec | Claude | Golden sample: **stratified and deterministic** (source × outcome; 20% reviews), 50 items | random | Covers both upheld and not-upheld decisions and both sources; reproducible | Active |
| D-071 | 17 Dec | Claude | **Fix extraction before clustering**; stage-3 tuning deferred | tune both | Clustering quality depends on extraction quality | Active |
| D-072 | 17 Dec ~23:20 | Claude | Golden scorer matches model ↔ gold pain points by **quote word overlap ≥ 0.5**, greedy one-to-one | match by issue text; by area | Both should cite the same passage; issue wording varies too much | Active |
| D-073 | 17 Dec ~23:20 | Claude | The scorer uses the **sheet's text snapshot**, not the live pipeline text | read the DB | Every model run is scored on identical input, even after collector fixes | Active |
| D-074 | 18 Dec 11:06 | Claude | **Failed model calls are never cached** in the scorer | cache everything | 18 "answers" were connection errors and would have been reused | Active |
| D-075 | 17 Dec | Claude | Golden CSV written as **UTF-8 with BOM** | plain UTF-8 | Excel garbled curly apostrophes and £ without the BOM | Active |
| D-076 | 18 Dec | Claude | Scores are **optimistic until a second, unseen sample is labelled** | trust them | Labels and prompt v2 were written from the same 50 items | Active (to do) |

## G. Process

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-077 | 17 Dec | Claude | **Ask before committing or pushing**; never push without a request | auto-commit | Outward-facing actions need the user's go-ahead | Active |
| D-078 | 18 Dec 11:06 | Claude | **Check for running processes before restarting any long job** | restart blindly | A stale run and a new one competed and hung Ollama | Active |
| D-079 | 18 Dec 11:10 | User | **Keep the laptop plugged in** for model runs | battery | On battery the GPU throttles to ~640 MHz and the laptop sleeps after 10 idle minutes | Active |

## I. Amex-only focus (18 Dec 2026)

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-080 | 18 Dec | User | **Focus on American Express only.** Remove the first test domain from code and docs: its pack and prompts, synthetic dataset, two evals and baselines, database, and the old plan document (replaced by `docs/00_product_plan.md`). The multi-company / multi-domain machinery stays. | keep the test domain as a second example pack | One clear subject; the pack system, generated schema, per-domain DB and connectors still let any company or domain be added as a new pack. **Cost:** the only ground-truth stage-3 eval is gone (open item). | Active |
| D-081 | 18 Dec | Claude | Default domain → **`card_disputes`**; DB always **`voc_<pack>.db`** (`VOC_DB` still overrides) | keep `voc.db` special case | The special case existed only for the removed pack | Active |
| D-082 | 18 Dec | Claude | Phone redaction switched from an Indian-only pattern to **US/UK/international formats**; stage 1 version tag (`s1-v2`) added to its cache key | keep the old pattern | Amex data is US/UK; the old regex would miss their numbers. Tested on 12 cases; it does not catch amounts, dates, case refs or card numbers. The version tag makes a rule change re-run stage 1. | Active |
| D-083 | 18 Dec | Claude | **Audio transcription and OCR dependencies removed** from `requirements.txt` (faster-whisper, pytesseract, pillow); optional Whisper support kept in `models.py` | keep them installed | No Amex public source is audio or images; smaller install. A future pack can add them back. | Active |
| D-084 | 18 Dec | Claude | **Schema pinning removed**; every pack's extraction schema is generated from its taxonomy | keep the pin mechanism | Only the removed pack used it | Active |

| D-085 | 18 Dec | User | **Before removing or replacing anything, state what capability is lost and get approval first.** | mention the cost afterwards | Removing the synthetic test set (D-080) also removed the only ground-truth stage-3 eval; Claude reported this only after deleting. The deletion is uncommitted and recoverable from git. | Active |

## J. Failure handling (18 Dec 2026)

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-086 | 18 Dec | User + Claude | **Model fallback chain:** primary (`phi4-mini`) → `VOC_FALLBACK_MODELS` (default `qwen3:4b`) → dead-letter. Models swapped one at a time (I6), primary restored after. | retry the same model more; cloud fallback | A second, differently trained model often succeeds where the first loops or breaks the schema. Local only, so I4 holds. Stage 4 still verifies every quote, which matters because qwen3's quotes are word-for-word only 55% of the time. | Active |
| D-087 | 18 Dec | Claude | **No fallback when a call names its model explicitly** (the eval scorer) | fallback everywhere | A model comparison must contain only that model's answers. | Active |
| D-088 | 18 Dec | Claude | **Ollama unreachable:** wait 10 s, then 30 s, and retry; no model fallback | fail immediately; fall back to another model | The server may be restarting. Every local model runs in the same server, so switching models can't help. | Active |
| D-089 | 18 Dec | Claude | **Stage status `partial`** when more than `VOC_MAX_FAIL_RATE` (5%) of a stage's items fail: output flows downstream but the stage isn't cached, so the next run retries only the failed items | halt the run; cache as `ok` | Before this, a mid-run Ollama crash left failed items dead-lettered and the stage cached as `ok`, so they were never retried. Halting would block results over a few failures. | Active |
| D-090 | 18 Dec | Claude | **`--retry-failed`** re-runs stages with open dead letters. Dead letters get a `resolved` flag, closed when the stage re-runs. The answering model is stored (`extracted_by`, `s2_checkpoint.model`). | manual SQL | Failures under 5% are cached as `ok` and still need a retry path. Recording the model keeps fallback answers auditable. | Active |

## K. India, model choice, data fixes (18 Dec 2026)

| ID | Date | By | Decision | Alternatives considered | Reason | Status |
|---|---|---|---|---|---|---|
| D-091 | 18 Dec | Claude (by rule D-053) | **phi4-mini stays the stage-2 model; qwen3:4b is its fallback** (D-086) | switch to qwen3:4b | Same prompt v2 + quote cap, 50 golden items, 0 errors each. phi4-mini wins on the rule's metric (recall 0.59 vs 0.56) and on failure mode (0.56 vs 0.51), journey stage (0.60 vs 0.56) and verbatim quotes (72% vs 55%). qwen3 has higher precision/F1 (0.57 vs 0.50) and is a little faster (21 vs 24 s/item). The quote cap also stopped phi4-mini's loops (3 errors → 0). | Active |
| D-092 | 18 Dec | User | **Add India** (reverses D-009), as in the case study, so the pipeline's findings can be compared with the case study and with studies by Gemini, OpenAI and Anthropic models. Sources: **App Store India reviews** and **Amex India's annual complaint disclosures**. Not used: consumercomplaints.in, Indian Kanoon. Google Play pending the user's decision. | all case-study India sources | Disclosures are official and cover all 3 years. consumercomplaints.in has 187 complaints in total, last updated May 2024, with personal details in the posts. Indian Kanoon has 1 Amex consumer case since 2024. Google Play has no public review feed (unofficial scraper needed), so that's the user's call. | Active |
| D-093 | 18 Dec | Claude | New table **`public_complaint_stats`** and optional pack hook **`stats_sources()`**; the disclosure parser fails loudly and checks that grounds sum to the total | put aggregates in `public_complaints`; type the figures in by hand | Aggregates aren't complaints (I1 counts must not mix them). Generic: any bank's RBI disclosure or any published statistics fit. Parsing keeps the numbers reproducible. | Active |
| D-094 | 18 Dec | Claude | **India redaction:** Indian mobile numbers, Aadhaar, PAN; stage-1 version `s1-v3`; regex IDs also applied after Presidio | rely on Presidio | India text can carry national IDs; Presidio has no Aadhaar/PAN recognizer by default. Tested on 9 positive and 12 negative cases; one known over-redaction (a bare 10-digit amount starting 6–9), the safe direction. | Active |
| D-095 | 18 Dec | Claude | App Store collector **stops only after two empty pages in a row** | stop at first empty page | Apple's India feed returned an empty page 1 while page 2 had 50 reviews | Active |
| D-096 | 18 Dec | Claude | **Relevance-filter recall gap**: the Ombudsman filter missed e.g. "payment … without his approval" (DRN-6313980) and a Section 75 repair claim (DRN-6588530) | — | Found while checking India ingest | **Fixed** by D-099 |
| D-097 | 18 Dec | User | **Collect Google Play reviews** for the Amex US, UK and India apps with the unofficial `google-play-scraper`; newest first back to 2024-01-01, max 6,000 per app, 3 s between batches; reviewer names and Amex replies not stored | App Store only | The case study cites the Amex India Play Store page; Android dominates in India, and App Store India gave only 5 relevant reviews. Google has no public feed, so the unofficial route was the user's call. | Active |
| D-098 | 18 Dec | User | **Restore the stage-3 test as a neutral fixture** and score clustering **in isolation**: hand-labelled issue texts → stage 3's own `_cluster()` → purity / completeness / ARI / NMI (`evals/eval_clustering.py`). Two fixtures: synthetic (168 pain points, 8 planted themes, from git history, no product names) and Amex (81 golden pain points, gold = failure mode). | restore the old eval as it was (it scored after stage 2, mixing two stages' errors) | A clustering score should change only when clustering changes. The same script works for any domain's labelled pain points. | Active |
| D-099 | 18 Dec | Claude | Ombudsman relevance filter widened: "without his/her approval/consent", purchases on a card, "repair or replacement", blocked card/transactions | leave as is | Adds exactly 3 in-window dispute decisions (DRN-4967226, DRN-6313980, DRN-6588530), no false additions | Active |
| D-100 | 18 Dec | User | **Fraud markers lodged against customers (e.g. CIFAS) are in scope**, as a new failure mode **`fraud_marker`** | fold into `fraud_routing` | User decision. Kept separate (Claude) because "customer treated as the fraudster" is a different problem from the case study's "fraud handled as a dispute"; mixing them would blur the comparison. 4 golden items relabelled. | Active |
| D-101 | 18 Dec | User | **New failure mode `dispute_setup`**: the issuer set the dispute up wrongly (wrong reason code, wrong amount, wrong/missing transactions, not warned of consequences) | keep under `other` | User decision; 4 golden pain points moved from `other`. | Active |
| D-102 | 18 Dec | User + Claude | **Two-level themes:** stage 3 groups pain points by failure mode first (the case study's 5 + `dispute_outcome`, `dispute_setup`, `fraud_marker`, `other`), then clusters within each; groups under 15 stay one theme (`VOC_S3_BY_AREA`, `VOC_S3_MIN_SPLIT`) | flat clustering (old); use the case study's 5 as the only themes | User asked whether the case study's themes are used. Flat clustering ignored them and mixed failure modes (Amex fixture purity 0.33). Two-level, with correct failure modes, on the synthetic fixture: purity 0.68 → 0.89, ARI 0.38 → 0.65, NMI 0.62 → 0.84. Themes now map onto the case study's slide-1 bubbles, and the sub-themes add detail the case study didn't measure. **Cost:** theme quality now depends on stage-2 failure-mode accuracy (~0.55). | Active |
| D-103 | 18 Dec | User + Claude | **Per-source stage-2 prompts** (`S2_VARIANTS`): app reviews use `s2_extract_reviews.md` (v4: short, answers `in_scope` first, invented examples; code drops pain points when `in_scope` is false); Ombudsman decisions use `s2_extract.md` (v3 + "describe the issue in your own words, never copy instructions or a category name") | one prompt for all (v2, v3, v4 tried) | User: precision must improve, adjust the prompt. On 70 golden items: v3 didn't improve precision (0.40) and copied its example issue into 20% of answers; v4 fixed reviews (precision 0.78) but hurt Ombudsman (0.32). Per-source: relevance precision 0.71 → **0.90**, failure-mode accuracy **0.61** (best; it drives two-level themes, D-102), no copied issues; pain-point P 0.43 / R 0.50. Prompts archived in `evals/prompts_archive/`. | Active |
| D-104 | 18 Dec | User | **Golden set extended to 70 items**: +20 Google Play / India items (5 App Store India, 8 Play India, 4 Play US, 3 Play UK), Claude-labelled; 13 of the 20 have no pain points (points / fees / "scam" used as an insult) | label only Ombudsman items | User asked to measure extraction on Google Play and India; the new rows also test precision on insults | Active |
| D-105 | 18 Dec | Claude | Scorer reports **per segment** (source, and market for reviews) and can **re-score saved answers** (`--cache-file`) against updated labels | re-run the model | Per-source quality was unmeasured; re-scoring saved answers lets prompt v2 be compared on the new labels without a 30-min run | Active |
| D-106 | 18 Dec | User + Claude | **Prompt v5.2** (combined best of v2–v4): reviews use v5 (v4 + dispute/fraud-tool problems in scope — can't raise a dispute in the app, upload fails, no dispute notification, customer left to do the work — + a third invented example + "stage usually follows failure mode"); Ombudsman decisions use v3.1 + one line "a refusal, decline or 'not pursued' is outcome even if the customer waited a long time". Archived as `evals/prompts_archive/card_disputes_s2_extract_v5*.md`. | keep per-source v4 / v3.1 (D-103); v5; v5.1 | User asked for a v5 combining the best of v2, v3, v4, and said: if it doesn't beat the current prompts, **improve it** rather than fall back. Per-version Ombudsman scores showed each version best at something (v2 stage 0.59, v3 recall/verbatim, v3.1 failure mode). Main stage error: refusals labelled `wait_and_check`. Rounds (70 items, quote snapping D-107 applied to all): v5 won on everything but failure mode (0.53 vs 0.59, the stage rule pulled Ombudsman areas toward `dispute_outcome` / `fraud_marker`); v5.1 (area-first wording) was worse overall; **v5.2 beats the baseline on every measure**: relevance P 0.90→0.92, pain-point P/R 0.43/0.50→0.45/0.52, failure mode 0.59→0.60, stage 0.54→0.58, verbatim 0.98→0.99. Full table in docs/05. | Active; supersedes D-103's prompt choice (per-source design stays) |
| D-107 | 18 Dec | Claude | **Quote snapping** (`voc/quotes.py`): before stage 2 stores a quote that is not verbatim, it is replaced by the longest span of it that occurs EXACTLY in the source text, widened to whole words; kept only if ≥ 25 characters and ≥ half the model's quote, otherwise the quote is stored as returned and stage 4 rejects it. Part of the stage-2 cache key (`snap-v1`). The eval scores snapped quotes (what stage 4 sees) and still reports the model's **raw** verbatim rate. | keep fighting it with prompt wording | 24–37% of phi4-mini's quotes were not verbatim on every prompt version (v3.1 0.76, v5 0.72, v5.1 0.67), mostly two sentences stitched together or a lead-in added ("The complaint …"); one India quote only capitalised its first word. Stage 4 discarded all of them as evidence. Prompt wording moved the rate in both directions (noise), so a deterministic fix is safer. Re-scoring saved answers: verbatim 0.67–0.76 → **0.98–0.99** for every version, with pain-point P/R unchanged. I2 still holds by construction: a snapped quote is always a real substring of the redacted text the model saw. 6 unit tests (`tests/test_quotes.py`). **Risk:** a snapped span is a shorter piece of what the model cited; it can be less complete as evidence, never invented. | Active |
| D-108 | 18 Dec | User (option A) | **Fixed journey stage for decision failure modes:** pack field `STAGE_FOR_AREA = {dispute_outcome: outcome, fraud_marker: outcome}`; stage 2 stores that stage instead of the model's (`domains.stage_for`); part of the stage-2 cache key; the eval scores the same way | leave the model's stage; more prompt wording | The full run (v5.2) labelled 72 `dispute_outcome` pain points `wait_and_check`, although most read "claim declined …"; in the golden labels all 34 decision / fraud-marker pain points are `outcome`. Re-scoring saved v5.2 answers: stage 0.58 → **0.62**, nothing else changes. No model re-run needed (answers come from the stage-2 checkpoint). Other packs are unaffected unless they set the field. | Active |
| D-109 | 18 Dec | User (option B) | **Merge same-problem themes** in stage 3, within one failure mode, after naming: (1) themes with the same name (case, punctuation, plural -s ignored) always merge; (2) every other pair gets a yes/no check by the local LLM (`s3_merge.md`, `SameProblem`), shown both names and 4 representative pain points each, told that Section 75 / chargeback / unauthorised / scam / compensation are different problems; (3) a group merges only if **every pair** in it said yes (complete linkage, no chaining). Merged themes are named again from their members. `VOC_S3_MERGE=1` (default); `MERGE_METHOD` is in the cache key; packs without `s3_merge.md` never merge; a failed pair check = not merged (dead-lettered). | centroid similarity; label word overlap; one LLM call grouping the whole list | The full run gave 4 themes meaning "Section 75 claim declined" and vague near-duplicates. Centroid similarity can't separate themes (all same-mode centroids 0.96–0.98 with e5-small). **Attempt 1** (LLM groups a numbered list): 26 → 12 themes, over-merged — Section 75 and chargeback declines in one 129-pain-point theme, a 77-item "Disputed payment issues" catch-all, scams mixed with unauthorised transactions. **Attempt 2** (pairwise + complete linkage): 26 → 23, too cautious — two themes both named "Section 75 claim rejections" stayed apart. **Attempt 3** (+ same-name rule): **26 → 22**; duplicates merged, scam / unauthorised / compensation / Section 75 / chargeback kept apart. Residual: "Section 75 claim disputes" (29) and "Section 75 claim declines" (19) still separate; some vague names ("Dispute and Fraud Resolution Issues"). The LLM only judges names; counts stay in code (I1). 7 unit tests (`tests/test_theme_merge.py`). Not covered by the clustering eval (no naming there). | Active |


## H. Deviations from the original plan (cross-reference)

| Plan said | What happened | Decision |
|---|---|---|
| Single consumer-app domain with Play Store reviews | Replaced by Amex card disputes on public data | D-006, D-080 |
| Whisper + OCR in stage 0 (week 1) | Not built; dependencies removed | D-083 |
| Presidio redaction | Regex fallback runs (Presidio not installed) | To fix before any private data |
| Bake-off in week 2, before building stages 2–4 | Stages 2–4 built on phi4-mini first; bake-off started 18 Dec on Amex | D-054, D-058 |
| User hand-labels the golden set | Claude labelled, user spot-checks | D-066 |
| Promptfoo for evals | Own Python scripts | D-065 |
| Stages 5–7 + dashboard in week 3 | Deferred | D-011 |
