# 5. Evals and models

## 5.1 Principles

- **Measure every model stage against labels**, not by eyeballing output.
- **Code checks what code can check**: counts (I1) and verbatim quotes (I2)
  are enforced in stage 4, so they don't depend on the model being good.
- **Report failures honestly** — failure analysis matters more than a high score.
- Every score is appended to a results file with its date, model and prompt
  version, so before/after comparisons are traceable.

## 5.2 Stage-3 clustering eval (restored 18 Dec, D-098)

While the core pipeline was built (Nov–Dec 2026) it was scored against a
synthetic test dataset with planted ground truth: stage 2 feature-area F1
0.806, quote faithfulness 0.995; stage 3 16 themes vs 8 planted, purity 0.75.
The dataset was removed on 18 Dec (D-080). At the user's request the
clustering part was **restored as a neutral fixture** (no product names).

`py -m evals.eval_clustering` feeds hand-labelled issue texts straight into
stage 3's own clustering code, so the score measures clustering only (the old
eval ran after stage 2 and mixed both stages' errors). Results are appended
to `evals/results/clustering.txt`.

| Fixture | n | Themes vs gold | Purity | Completeness | ARI | NMI |
|---|---|---|---|---|---|---|
| Synthetic, 8 planted themes | 168 | 11 vs 8 | 0.68 | 0.57 | 0.38 | 0.62 |
| Amex golden, gold = failure mode | 81 | **2** vs 7 | **0.36** | 0.81 | -0.04 | 0.11 |

**Reading:** on the synthetic set, clustering mixes themes that share words
(e.g. the two billing themes). **On Amex it hardly separates anything:**
81 short issue texts fall into 2 clusters that each mix dispute outcome,
evidence and status problems. Two causes: too few points for HDBSCAN at
`min_cluster_size=5`, and issue texts that all look alike to the embedder
("dispute ... Amex ..."). The full Amex run (331 pain points) gave 16 themes,
but this result means **those themes need checking before they are trusted**.
Next: try smaller cluster sizes and clustering within each failure mode
(open items).

## 5.3 Amex golden set (public data, no planted truth)

Real data has no ground truth, so a labelled sample was built.

- **Builder:** `evals/make_golden.py` — stratified, deterministic sample
  (source × Ombudsman outcome; 20% app reviews) → `evals/golden/local/card_disputes_golden.csv`
  (private, git-ignored since D-121) with columns item_id, source, market, outcome, url, text, model_pain_points,
  gold_pain_points (pre-filled with the model's answer), reviewed, notes.
  Re-running keeps reviewed rows. Written as UTF-8 with BOM for Excel (D-075).
- **Sample:** 50 items — 40 Ombudsman decisions, 10 app reviews.
- **Labels (17 Dec, D-066):** written by Claude at the user's request, marked
  `reviewed=claude`, every judgement call explained in `notes`, every quote
  checked with the stage-4 rule. **Result: 37/50 items have pain points,
  81 pain points**:
  - failure modes: dispute_outcome 29, evidence_traceability 15,
    status_clarity 14, other 9, fraud_routing 7, channel_handoff 5,
    transaction_clarity 2;
  - journey stages: outcome 34, wait_and_check 19, send_evidence 16,
    pick_reason 8, choose_channel 3, find_charge 1.
- **Labelling rules** (the reasons are in the decision log):
  - customer's pain with the issuer's handling only, not the merchant's failing;
  - fraud markers lodged against the customer, lending, credit file, account
    closure, marketing, praise → no pain points (D-067);
  - journey stage = where the failure happened (D-068);
  - dispute set-up errors → `other` for now (D-069);
  - no quotes of the ombudsman's procedural sentences or the investigator's
    own findings.
- **Caveats:** (1) it measures agreement with Claude, not human ground truth —
  the user should spot-check ~10 rows; (2) prompt v2 was written from the same
  50 items, so v2 scores are optimistic until a second, unseen sample is
  labelled (D-076); (3) DRN-6480063 has almost no text; its labels are guesses.

- **Public vs private (D-121):** the sheet holds source texts that are not
  ours to republish, and the repository is public. So the sheet stays on the
  local machine, and every run of `make_golden` (or
  `python -m evals.golden_io --domain card_disputes`) writes
  `evals/golden/card_disputes_labels.csv`: ids, source, market, outcome, url,
  gold pain points with each quote replaced by its character `span` in the
  cleaned text, reviewed, notes. Without the private sheet, the eval rebuilds
  texts and gold quotes from the local pipeline DB by item id (all 92 gold
  quotes rebuild exactly). Differences from the private sheet:
  `fos_DRN-6290493` (no pain points) is no longer in the DB, so n = 69; and
  3 DB texts changed after the snapshot, so faithfulness of old saved answers
  scores lower (0.92 vs 0.96 on the same answers). `--baseline` needs the
  private sheet; `--labels-only` shows what a fresh clone scores.

### Scorer — `evals/eval_golden.py`

Runs a model + prompt on the golden texts (a fixed snapshot, D-073), caches
answers per (model, prompt + schema) in `evals/results/golden_runs/` (git-ignored, D-121; resumable;
failed calls never cached, D-074), then scores:

| Metric | Definition |
|---|---|
| Relevance P/R/F1 | item level: does the item have ≥ 1 pain point? |
| Pain-point P/R/F1 | model ↔ gold pairs per item, matched by quote word overlap ≥ 0.5, greedy one-to-one (D-072) |
| Area accuracy | share of matched pairs with the same failure mode |
| Stage accuracy | share of matched pairs with the same journey stage |
| Faithful | share of model quotes found verbatim in the text (stage-4 rule) |
| sec/item | mean model time per item |
| errors | items where the model failed after its retry |

History is appended to `evals/results/golden_card_disputes.txt`.

### Results

| Run | Date | Relevance F1 | Pain-point F1 (P / R) | Area | Stage | Verbatim | s/item | Errors |
|---|---|---|---|---|---|---|---|---|
| phi4-mini, prompt v1 (the pipeline's output) | 17 Dec | 0.88 | 0.56 (0.51 / 0.63) | 0.49 | 0.37 | 0.83 | — | 0 |
| phi4-mini, prompt v2 | 18 Dec | 0.86 | 0.50 (0.47 / 0.53) | 0.51 | **0.58** | 0.78 | 39 | 3 |
| qwen3:4b, prompt v2 + quote cap | 18 Dec | 0.87 | **0.57** (0.58 / 0.56) | 0.51 | 0.56 | 0.55 ⚠ | **21** | 0 |
| phi4-mini, prompt v2 + quote cap | 18 Dec | 0.88 | 0.50 (0.43 / **0.59**) | **0.56** | **0.60** | **0.72** | 24 | 0 |

**Reading so far:** prompt v2 fixed the journey-stage confusion (0.37 → 0.58)
but phi4-mini didn't absorb the sharper failure-mode definitions (0.49 →
0.51), and it loops on some long decisions. Its own baseline had 12% invented
quotes (39/331 in the full Amex run).

**qwen3:4b (quote cap):** best pain-point F1 (0.57), no errors, twice as fast
(21 s/item), but only **55% of its quotes are word for word** (phi4-mini 78%).
Stage 4 drops non-verbatim quotes, so on qwen3 nearly half the evidence would
be thrown away.

**Prompt rounds on the 70-item golden set (18 Dec; labels updated for
`fraud_marker` and `dispute_setup`, +20 Google Play / India items):**

| Setup | Relevance P | Pain-point P / R | Failure mode | Stage | Verbatim | Notes |
|---|---|---|---|---|---|---|
| v2 (50 old items only) | 0.89 | 0.44 / 0.58 | 0.55 | 0.59 | 0.72 | reference |
| v3: precision rules, new modes | 0.71 | 0.40 / 0.62 | 0.54 | 0.49 | 0.86 | scope rules ignored on reviews (India review P 0.15); example issue copied in 20% of answers |
| v4: short, `in_scope` first, examples | 0.90 | 0.36 / 0.40 | 0.49 | 0.51 | 0.72 | reviews P 0.78, but Ombudsman P 0.32 |
| per-source: reviews v4 + Ombudsman v3.1 | 0.90 | 0.43 / 0.50 | 0.61 | 0.54 | 0.76 | was chosen (D-103); no copied issues |

**v5 rounds (D-106), scored with quote snapping (D-107).** Snapping changes
which pain points match the labels, so the per-source baseline is re-scored
on the same basis (failure mode 0.61 → 0.59). "Verbatim" = after snapping
(model's raw rate in brackets).

| Setup | Relevance P | Pain-point P / R | Failure mode | Stage | Verbatim (raw) | Notes |
|---|---|---|---|---|---|---|
| per-source (baseline, re-scored) | 0.90 | 0.43 / 0.50 | 0.59 | 0.54 | 0.98 (0.76) | |
| v5: + "stage follows failure mode" rule, dispute-tool problems in scope for reviews | 0.92 | 0.44 / 0.53 | 0.53 | **0.63** | 0.99 (0.72) | reviews much better (App F1 0.75→0.89, Play 0.62→0.77, UK R 0.33→0.67); rule worked backwards on Ombudsman: "ended in refusal → dispute_outcome" |
| v5.1: "choose failure mode first", narrower `dispute_outcome` / `fraud_marker`, quote first-word rule | 0.92 | 0.43 / 0.51 | 0.55 | 0.55 | 0.99 (0.67) | longer prompt, worse; wording changes move phi4-mini around |
| **v5.2: reviews v5 + Ombudsman v3.1 + one line "a refusal is outcome even after a long wait"** | **0.92** | **0.45 / 0.52** | **0.60** | 0.58 | **0.99** (0.70) | chosen (D-106): ahead of the baseline on every measure |
| v5.2 + stage rule (D-108) | 0.92 | 0.45 / 0.52 | 0.60 | 0.62 | 0.99 (0.70) | code: decisions and fraud markers → `outcome` |
| v6: one decision per claim, compensation not a pain point, status problems during the case | 0.92 | 0.41 / 0.49 | 0.62 | 0.64 | 0.96 (0.77) | rules ignored: compensation pain points 7 → 11; archived |
| **final: v5.2 + stage rule + compensation filter in code (D-114)** | **0.92** | **0.47 / 0.51** | **0.62** | **0.64** | **0.99** (0.69) | **in use** |

v5.2 by source: Ombudsman P 0.40 / R 0.49, failure mode 0.62, stage 0.56;
App Store reviews P 1.00 / R 0.80; Google Play P 0.83 / R 0.71; India review
precision 0.67. On Ombudsman decisions phi4-mini stays near 0.40 precision
whatever the prompt; part of that is the metric (matched by the quoted
passage). Remaining weak spots: failure mode on app reviews (0.25, n=4) and
journey stage on Ombudsman decisions.

**Decision (D-091, by rule D-053):** phi4-mini stays primary. On identical
prompt and schema it has the higher recall (0.59 vs 0.56) and is ahead on
failure mode, journey stage and verbatim quotes. qwen3:4b becomes the
fallback model (D-086). phi4-mini's weak spot is precision (0.43: 112
predicted vs 81 gold pain points), i.e. it over-splits or over-extracts;
that is the next thing to fix in the prompt.

**Error analysis of the baseline (phi4-mini, v1):**

- flagged pain points in 10 items that have none (lending, CIFAS, account
  closure, praise);
- tagged textbook fraud-vs-dispute routing cases as `dispute_outcome`;
- journey stage: `wait_and_check` 63 times vs 19 in the labels; `outcome` 8 vs 34;
- invented ombudsman-style sentences as quotes ("Mr L asked that I direct
  Amex…" does not exist in the decision); changed `’` to `'`, "favour" to
  "favor", or the case of the first letter;
- returned the same pain point twice.

## 5.4 Models

| Model | Role | Size | Why | Status |
|---|---|---|---|---|
| **phi4-mini** (3.8B, Q4) via Ollama | stage 2 extraction, stage 3 naming | 2.5 GB file, 3.7 GB loaded; ~64% on GPU, 36% on CPU (GTX 1650 4 GB) | strong instruction following for its size; fits the GPU (D-054) | in use; being compared |
| **qwen3:4b** (Q4) via Ollama | stage 2 candidate | 2.5 GB file, 3.5 GB loaded | plan's bake-off candidate; strong structured output; user expected it to be better (D-059). Thinking mode off (D-060) | under evaluation |
| gemma3:4b | candidate | ~3.3 GB | plan's third candidate | not yet tested |
| **multilingual-e5-small** (sentence-transformers) | stage 3 embeddings | small, CPU | multilingual, light (D-043) | in use |
| Groq / Gemini free tiers | stages 6 / 7 | cloud | different families for recommender vs critic (D-055) | not wired; `llm.py` falls back to local |

**LLM call settings** (`voc/llm.py`): temperature 0; JSON schema passed as
Ollama `format` (structured output); one retry with the validation error;
`num_predict` 1,024 output tokens (D-061); `think=False` for qwen3 /
deepseek-r1 / magistral; context 4,096 (Ollama default). Generated schemas cap
`issue` at 120 chars and `quote` at 300 chars (D-062).

**Problems found with small models and their fixes:**

| Problem | Model | Fix |
|---|---|---|
| Repetition loop until the context fills (1,789 tokens seen) | phi4-mini | output cap 1,024 tokens (D-061) |
| Loop inside the quote string (copies text, repeats one sentence) | qwen3:4b | quote max 300 chars, enforced during generation (D-062) |
| Invented or altered quotes | both | stage-4 verification drops them (I2); prompt v2 quote rules |
| Thinking trace before the answer | qwen3:4b | `think=False` (D-060) |

**Selection rule (plan, D-053):** among models with ≥ 95% valid JSON on the
first try, pick the best recall; break ties on speed. For Amex, pain-point
F1, verbatim rate and failure-mode/stage accuracy are reported alongside.
If no small model is good enough, the next options are a 7–8B model (slow on
this laptop) or a cloud model for stage 2 (the data is public and redacted).
