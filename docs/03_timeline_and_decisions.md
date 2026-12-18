# 3. Timeline and decisions

Chronological record of what was done, when, why, and what changed from the
plan. Times are IST (UTC+5:30). Sources: git history, the session transcripts
and the run logs in the SQLite databases.

---

## 3.1 Phase 1 — Plan and design (October – 12 Nov 2026)

| When | What | Why |
|---|---|---|
| Oct 2026 | First product plan written (draft v2): 8 stages, free tools, local-first, for a single consumer-app domain. Replaced on 18 Dec by `docs/00_product_plan.md` (Amex, generic). | AI PM portfolio project; show an evaluated multi-agent workflow, not a demo. |
| 12 Nov, 18:14 | Repository created (`abeljgeorge/VoC`). | — |
| 12 Nov, 18:16 | `DESIGN.md` (engineering design, invariants I1–I6, data model, agent contracts, orchestration) and a **synthetic test dataset** with planted ground truth (8 planted themes, 186 labelled support tickets, plus audio and screenshot samples not used). | Planted ground truth makes every stage measurable while the pipeline is built; no privacy risk. Removed 18 Dec (D-080). |

## 3.2 Phase 2 — Core pipeline, stages 0–2, on the synthetic test set (12 Nov 2026)

| When | What | Why / notes |
|---|---|---|
| 12 Nov, 18:47 | Commit `4705e37`: **graph-shaped orchestrator**, SQLite layer with content-hash cache and run log, Pydantic contracts, **stage 0 ingest** and **stage 1 clean**. | Built as a graph from day one so a later LangGraph port is mechanical. |
| 12 Nov, 19:44 | Commit `848209f`: **stage 2 extractor**, `llm.py` adapter (Ollama structured output, validation-aware retry, cloud routes stubbed with a redaction gate), `models.py` one-model-at-a-time lifecycle, **stage 2 eval**. | Baseline phi4-mini: feature-area F1 **0.806**, recall 0.831, quote faithfulness **0.995**, 0 failures. Weak spots: 10/20 non-pain tickets got pain points; recall on one subtle area 0.29. (Test set and eval removed 18 Dec, D-080.) |

**Model decision (Phase 2):** `phi4-mini` via Ollama, 4-bit. The plan
called for a bake-off between Phi-4-mini, Gemma 3 4B and Qwen3 4B; phi4-mini
was used first because it fits the 4 GB GPU. The bake-off itself was deferred
(it started on 18 Dec, on Amex data — see Phase 6).

## 3.3 Phase 3 — Stage 3 (17 Dec 2026)

| When | What | Why / notes |
|---|---|---|
| 17 Dec, 19:34 | Status check: stages 0–2 built, entry point `python -m voc.orchestrator`. Next step agreed: stage 3. | — |
| 17 Dec, ~19:45–20:09 | **Stage 3 built**: multilingual-e5-small + BERTopic (UMAP → HDBSCAN), outlier reassignment, LLM naming. Committed as `2e8786f` at 20:09 (with "make-style" cache freshness, replaced later the same evening). | Baseline: 16 themes vs 8 planted, purity 0.75, ARI 0.40, NMI 0.65 (synthetic test set) — over-splits at sub-issue level; two similar planted themes merged. Accepted as a baseline, tuning deferred. |

## 3.4 Phase 4 — Pivot to Amex card disputes on public data (17 Dec 2026)

| When | Decision / step | Why |
|---|---|---|
| 17 Dec, 19:59 | User: *"can we do this for AMEX card disputes?"* | — |
| 17 Dec, 20:05 | User attached the case study *Amex Dispute Experience — Product Strategy* (6 slides): 5 failure modes (status clarity, fraud-vs-dispute routing, evidence traceability, channel handoff, transaction clarity), a 5-stage journey (find charge, choose channel, pick reason, send evidence, wait and check), markets US/UK/India, sources FOS decisions, public reviews, Reddit, India complaints. Goal restated: **a system that analyses public data of different companies in different domains.** | Turns the project from one app into a reusable product. |
| 17 Dec, 20:09 | Decisions: **Amex only**, **US and UK only** (India dropped), commit stage 3. | Keep scope buildable in one evening; India complaint data is harder to get. |
| 17 Dec, 20:24 | Decisions: **Ombudsman (FOS) by automated keyword search, done politely**; **Reddit later** (needs API credentials); **build**. | FOS's business-name filter is behind a reCAPTCHA; keyword search is public and can be done politely. Bypassing the captcha was ruled out. |
| 17 Dec, ~20:24–20:42 | **Built:** domain packs (`voc/domains/`), per-pack prompts, generated stage-2 schema, connectors (`http`, `fos`, `appstore`, `cfpb`), `voc.collect` CLI, per-domain DB, stage 0 generalised, card-number redaction. | See [data sources](04_data_sources.md) for each connector. |
| 17 Dec, during build | **Problems hit and fixed:** CFPB returned HTTP 403 to the custom User-Agent → send Python's default UA. FOS `Keywords=` parameter redirected → correct parameter is `Keyword`. CFPB complaint **narratives are no longer published** → US data is structured-only (counted, never modelled). A shell heredoc turned `\b` in the card regex into a backspace → rewritten. | — |
| 17 Dec, 20:43 | First Amex pipeline run started (stages 0–3, phi4-mini). | — |
| 17 Dec, 20:48 | Decision: **only data from 2024 to 2026 (three years)** → `DATE_FROM`/`DATE_TO`, applied in stage 0. | Recent, comparable period. Removed 4,553 out-of-window rows (mostly older CFPB). |
| 17 Dec, 20:57–20:58 | Question: build stages 5–7 now or later? Agreed: **stage 4 now**; 5–7 after the Amex results and golden-set tuning. | Stage 4 is needed to read any result; 5–7 depend on trustworthy stage-2/3 output. |
| 17 Dec, ~21:00–21:55 | **Stage 4 + report built** and tested on the synthetic test set (201/202 quotes verified). Quote selection v2 (dominant failure mode first) after a mis-clustered outlier became a theme's face. | — |
| 17 Dec, ~21:30 | **Cache rule changed:** "make-style" freshness (a stage re-runs if any upstream stage ran later) replaced by **hash-only + explicit `invalidate()`** when a stage deletes another stage's rows. | The make-style rule would have forced an hour-long stage-2 re-run every time ingest re-ran, even on identical data. |

## 3.5 Phase 5 — Running Amex, speed problems, first results (17 Dec 2026)

| When | What | Why / outcome |
|---|---|---|
| 17 Dec, 22:01 | Update: stage 2 at ~2 min per item, ~5 h left. Options offered: leave it, add checkpointing, or shorten texts. User: leave it running. | — |
| 17 Dec, 22:24 | User: *"then make stage 2 save as it goes"* → **per-item checkpointing** built and tested (simulated crash on item 4: 3 answers kept, resume made only the remaining 180 calls). | The running process kept the old code; protection applies to later runs. |
| 17 Dec, 22:28–22:40 | Speed investigation: the laptop was on the **Power Saver plan while plugged in**; GPU at 615 MHz / 16 W. Windows 11 locks the Power mode slider under an old-style plan, so the plan was switched with `powercfg /setactive` to **High Performance** → 1,875 MHz / 38 W immediately. | The run finished ~4 h earlier than estimated. |
| 17 Dec, 22:52 | Proposal to send the model only ~2,000 chars per decision: **rejected**. Measured: median text already 2,329 chars (customer side only); a 2,000 cap would cut 103/165 decisions and drop the later journey stages and quotable text first. | Quality over speed. |
| 17 Dec, 22:58 | Model options discussed: reload with smaller KV cache (`OLLAMA_FLASH_ATTENTION`, `OLLAMA_KV_CACHE_TYPE=q8_0`) or a better model (qwen3:4b, gemma3:4b, 7–8B models, cloud). Decision: pick by **golden-set scores**, not guesswork. | — |
| 17 Dec, 22:59 | Amex stages 0–3 finished: 191 items, **331 pain points**, 1 failure (model hit a repetition limit), 16 themes. Stage 2 took 2 h 14 min. | — |
| 17 Dec, ~23:00 | Windowed re-run: stage 0 re-ran (CFPB 4,297 rows in window), stages 1–3 cache hits, stage 4: **272 quotes verified, 59 dropped** (39 invented, 20 drifted). First report produced ([results](07_amex_results_v1.md)). | Proved the I2 gate works on a weaker model. |
| 17 Dec, ~23:05 | Golden sheet built: 50 items, stratified (40 Ombudsman, 10 app reviews). Fixed for Excel: written as UTF-8 **with BOM** (curly quotes and £ were garbling). | — |
| 17 Dec, 23:11 | User: *"can you label it for me?"* → **Claude labelled all 50 rows**, marked `reviewed=claude` (not `y`), reasons in `notes`, every quote verified with the stage-4 check. `make_golden` changed to keep any reviewed row on re-run. | See [evals](05_evals_and_models.md) §5.3 for the labelling rules and the caveat (agreement with Claude, not human ground truth). |
| 17 Dec, 23:17 | Commit `1a29ac9` (27 files: domain packs, connectors, stage 4, report, checkpointing, golden set); **pushed** together with `2e8786f`. | — |

## 3.6 Phase 6 — Model comparison and tuning (17–18 Dec 2026)

| When | What | Why / outcome |
|---|---|---|
| 17 Dec, 23:18 | User: *"install and check qwen first? I guess that'll be a better model."* `qwen3:4b` downloaded. `llm.py`: thinking mode turned off for hybrid reasoning models (qwen3, deepseek-r1, magistral). | Thinking traces are slow and can push the JSON out of the context window. |
| 17 Dec, ~23:20 | `evals/eval_golden.py` written (scores a model + prompt on the golden sheet; caches answers per model+prompt). Baseline scored: phi4-mini + prompt v1 — pain-point F1 **0.56**, failure mode **0.49**, journey stage **0.37**, quotes verbatim **0.83**. | — |
| 17 Dec, ~23:20 | **Prompt v2** written from the labelling findings. **Collector fix:** 11 Ombudsman decisions ran on into the ombudsman's findings (other headings: "My findings", "Provisional findings", "I issued a provisional decision", "I've considered all the available evidence and arguments"); fixed, with an exception for "I issued my provisional decision… below is a copy", which introduces the story. Gold quotes re-checked: none lost. | — |
| 17 Dec, ~23:25 | Session ended (Claude usage limit reached). phi4-mini + v2 eval left running. | — |
| overnight | The eval process **stalled at 15/50** (model stuck generating; laptop likely slept). | Not detected until morning. |
| 18 Dec, 10:58 | Resumed. **Mistake:** Claude reported the overnight run as "cut off" without checking it was still alive, and started a second copy. Two runs contended; Ollama hung ("Stopping…"). | Lesson: check for running processes before restarting a job. |
| 18 Dec, 11:00–11:06 | Cleanup: stale processes stopped, Ollama restarted, 18 qwen3 "answers" that were connection errors deleted; scorer changed so **failed calls are never cached** (always retried). | — |
| 18 Dec, 11:10 | Laptop found **on battery**: GPU 645 MHz, and the plan sleeps after 10 min on battery — the likely cause of the overnight stall. User plugged in. | — |
| 18 Dec, 11:12 | Ollama server log: one answer had reached **1,789 output tokens** (normal 200–400) — a repetition loop. **Output cap** added: `num_predict = 1024` (`VOC_MAX_OUTPUT_TOKENS`). Loops now fail in ~2–4 min, retry once, then dead-letter. | — |
| 18 Dec, 11:41 | **phi4-mini + prompt v2:** journey stage **0.37 → 0.58**; failure mode 0.49 → 0.51; pain-point F1 0.56 → 0.50; quotes 0.83 → 0.78; 3 items looped to the cap. | Prompt fixed the stage confusion; phi4-mini is near its ceiling. |
| 18 Dec, ~11:50 | qwen3:4b run: 4 of 8 Ombudsman items failed. Raw output showed qwen3 copying the decision into `quote` and then **repeating one sentence until the cap**. **Fix:** `quote` limited to **300 characters** in the generated schema (enforced by Ollama's grammar while generating). Schema added to the stage-2 cache key and the eval cache key. Both models re-run on the same schema. | Fair comparison requires identical prompt + schema. |
| 18 Dec, 12:05 | User requested full project documentation → this `docs/` folder. | — |
| 18 Dec, ~12:30 | User: **every decision must be logged with its reason** → `09_decision_log.md` (D-013). | Standing rule. |

## 3.7 Phase 7 — Amex-only focus (18 Dec 2026)

| When | What | Why / outcome |
|---|---|---|
| 18 Dec | User: remove the earlier test domain and all its data from documents and code; **focus only on Amex**; the pipeline must still take data for **other companies and domains**. | D-080. |
| 18 Dec | Removed: the test domain pack and its prompts, the synthetic dataset, its two evals and baselines, its database, the old plan document. Wrote `docs/00_product_plan.md`; rewrote `DESIGN.md` and these docs. | The multi-domain machinery (packs, generated schema, per-domain DB, connectors) is untouched, so a new company is still a new pack. |
| 18 Dec | Default domain → `card_disputes`; DB always `voc_<pack>.db` (D-081). Phone redaction → US/UK formats (D-082). Audio/OCR dependencies dropped from requirements (D-083). Schema pinning removed (D-084). | Each needed only by the removed pack. |

---

## 3.8 Phase 8 — Fallbacks, model choice, India (18 Dec 2026)

| When | What | Why / outcome |
|---|---|---|
| 18 Dec | User: Claude should have warned before removing the stage-3 eval. Rule added (D-085). Deletion still uncommitted and recoverable. | — |
| 18 Dec | **Fallbacks built** (D-086 to D-090): model fallback chain, Ollama retry, `partial` stage status, `--retry-failed`, answering model recorded. 6 tests with a fake Ollama pass. | User request. |
| 18 Dec, 12:46 | phi4-mini + prompt v2 + quote cap scored. **phi4-mini kept**, qwen3:4b = fallback (D-091). | Rule D-053. |
| 18 Dec | **India added** (D-092): Amex India App Store reviews; Amex India annual complaint disclosures FY23-24 to FY25-26 (new `public_complaint_stats` table, D-093); India redaction (D-094); App Store empty-page fix (D-095). Researched and rejected: consumercomplaints.in, Indian Kanoon; Google Play awaiting decision. | To compare with the case study and with the Gemini / OpenAI / Anthropic studies. |
| 18 Dec | User: collect Google Play (the case study used it) → 134 relevant reviews (D-097). Stage-3 test restored as a neutral fixture; new clustering eval run in isolation: synthetic purity 0.68, **Amex purity 0.36 (2 themes for 7 failure modes)** (D-098). Ombudsman filter widened, +3 dispute decisions (D-099). | — |
| 18 Dec | **Full re-run started**: 332 items (167 Ombudsman, 31 App Store, 134 Google Play), prompt v2 + quote cap, phi4-mini with qwen3:4b fallback, `--retry-failed`. Log: `evals/results/run_2026-12-18_full.log`. | Results before this run predate prompt v2, the collector fix, India and Google Play. |

## 3.8b Phase 9 — Prompt v5.2, stages 5–7, dashboard, public repo (18 Dec 2026)

| When | What | Why / outcome |
|---|---|---|
| 18 Dec, afternoon | New failure modes `fraud_marker` (CIFAS) and `dispute_setup` (D-100, D-101); two-level themes, by failure mode first (D-102); per-source prompts (D-103); golden set extended to 70 items (D-104, D-105). Committed `5e6fbcf`. | User decisions on scope; stage 3 had merged 7 failure modes into 2 themes. |
| 18 Dec | **Prompt v5.2** combines the best of v2–v4 (D-106); **quote snapping** raises verbatim quotes from 0.67–0.76 to 0.98–0.99 (D-107); fixed outcome stage for decision failure modes (D-108); same-problem theme merge, 26 → 22 themes (D-109). Committed `e512189`. | User: if v5 doesn't win, improve it rather than keep old prompts. |
| 18 Dec | Compensation requests become a signal, not a pain point (D-110); prompt v6 tried and archived, compensation dropped in code instead (D-114); HDBSCAN `leaf` selection (D-115). | User option 1 and option C. |
| 18 Dec | **Stages 5–7 built:** customer-reaction signals (D-111, D-118); recommender, one call per code-picked theme (D-112, D-117); critic with code checks plus qwen3:4b with reasoning (D-116, D-119). End-to-end run: 5 recommendations, 1 approved, 4 needs review. | User: finish building the pipeline. |
| 18 Dec | **Dashboard** as one static HTML file (D-113), then redesigned for product managers: clickable map, reaction filter, ranked problems, side panel (D-120). Guide: `docs/10`. Committed `96c022b`. | User: too text-heavy; make it interactive. |
| 18 Dec, ~20:27 | **No source texts in the public repo** (D-121): golden sheet and saved model answers made local-only; public labels store quotes as spans; git history rewritten and force-pushed (backup bundle kept outside the repo). | Repo is public; the texts are not ours to republish. |
| 18 Dec, ~20:55 | **Case study comparison**, claim by claim (D-122, `docs/11`). | User: compare once the pipeline is built. |
| 18 Dec, evening | README shows dashboard screenshots; docs brought up to date (D-123). | People opening the GitHub link should see the output. |
| 19 Dec | **Live pipeline flow chart** (D-124): `pipeline.html` with replay of the last run; Mermaid diagram + screenshot in the README. | User: show the agents and orchestrator as a live flow chart. |

## 3.9 Deviations from the plan

### Added (not in the original plan)

| Addition | When | Why |
|---|---|---|
| Domain packs (multi-company, multi-domain) | 17 Dec | User goal: analyse public data of any company/domain. |
| Public-data connectors + `voc.collect` | 17 Dec | Amex has no private data; FOS, CFPB, App Store are public. |
| `public_complaints` table (counted, never modelled) | 17 Dec | CFPB has no text any more but its volumes and outcomes are evidence. |
| `journey_stage` on every pain point | 17 Dec | The case study is organised by journey stage. |
| Source weights and evidence-weighted ranking | 17 Dec | An ombudsman decision is stronger evidence than a 1-line review; rank by impact × confidence, not volume. |
| Date window (2024–2026) | 17 Dec | User decision. |
| Card-number redaction | 17 Dec | Card disputes text can contain card numbers. |
| `theme_breakdown`, `verified_quotes`, report CLI | 17 Dec | Needed to read results per market/source/stage. |
| Stage-2 checkpointing | 17 Dec | Long runs on a laptop must survive crashes. |
| Golden-set builder and scorer for public data | 17 Dec | No planted ground truth exists for real data. |
| Output-token cap, quote-length cap, thinking-off | 18 Dec | Small models loop; qwen3 thinks by default. |
| Quote snapping | 18 Dec | Most invented quotes were stitched from real pieces; snapping keeps the longest exact piece (D-107). |
| Customer-reaction signals incl. compensation | 18 Dec | Compensation is the customer's reaction, not the issuer's failure (D-110). |
| Public labels with quote spans | 18 Dec | Public repo must not republish source texts (D-121). |

### Changed / diverted

| Change | From → To | Why |
|---|---|---|
| Subject | One consumer-app domain (synthetic test data) → Amex card disputes on public data, on a multi-domain pack system | User direction, 17 Dec; test domain removed 18 Dec (D-080). |
| Markets | US, UK, India (case study) → US + UK (17 Dec) → **US + UK + India** (18 Dec) | User decisions D-009, D-092. |
| Cache freshness | make-style upstream timestamps → hash-only + explicit invalidation | Avoid hour-long needless re-runs. |
| FOS collection | filter by business name → keyword search + keep only Amex results | Business filter is captcha-gated; not circumvented. |
| US text data | CFPB narratives → CFPB structured counts + App Store reviews | Narratives no longer published. |
| Stage-2 schema | static Pydantic model → generated from the pack taxonomy | New domains need no schema code. |
| Labelling | user labels the golden set → Claude labels, user spot-checks | User request; marked `reviewed=claude` for transparency. |
| Dashboard | Streamlit app → one static HTML file | No server or hosting needed; can never call a model (D-113). |
| Recommender / critic | cloud models (Groq / Gemini) → local phi4-mini / qwen3:4b stand-ins | No API keys yet; same call sites when keys arrive (D-112). |

### Skipped or deferred

| Item | Status | Why |
|---|---|---|
| Whisper (audio) and OCR (screenshots) in stage 0 | not built; dependencies removed | No Amex public source needs them (D-083). |
| Presidio/spaCy redaction | not installed; regex fallback runs | Names not redacted by code (FOS already anonymised). Must fix before private data. |
| Stages 5–7, export, dashboard | deferred 17 Dec, **built 18 Dec** (D-111 to D-120) | Waited for trustworthy stage-2/3 output. |
| Reddit | deferred ("add it later") | Needs API credentials. |
| India market | dropped 17 Dec, **re-added 18 Dec** | D-092: to compare with the case study. |
| Stage-3 tuning (over-splitting) | deferred, then **done 18 Dec**: two-level themes, same-problem merge, leaf selection (D-102, D-109, D-115) | Fixed extraction first; clustering quality depends on it. |
| Shortening Ombudsman texts for speed | rejected | Would remove 62% of decisions' later journey stages. |
| Original model bake-off (phi4-mini vs Gemma 3 vs Qwen3) | started 18 Dec on Amex golden set (phi4-mini vs qwen3:4b) | Needed a labelled set first. |
