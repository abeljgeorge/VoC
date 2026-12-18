# 8. Open items

## 8.1 Waiting on the user

| Item | Why it matters | Ref |
|---|---|---|
| Spot-check ~10 golden-set rows (especially Ombudsman ones) | Turns the labels from "agreement with Claude" into a human-checked reference | D-066 |
| Reddit API credentials (if Reddit is wanted) | Only route to early-journey and US text | D-016 |
| Groq / Gemini API keys (for stages 6–7, or a cloud model for stage 2) | Stages 6–7 run locally without them (D-112); a stronger model is the main lever on extraction quality and recommendation quality | D-055, D-114 |

## 8.2 Next technical steps

1. ~~Model comparison~~ done (D-091). ~~Prompt v5.2~~ done (D-106).
2. ~~Full re-run~~ done 18 Dec (332 items, 0 failures, 98% verbatim quotes).
3. **Over-use of `dispute_outcome`** (≈ 61% vs 33% in the labels; `status_clarity` under-found). Option C done (D-114): phi4-mini ignores the prompt rules; next lever is a stronger model (Groq / Gemini keys).
4. Label a second, unseen sample (~30 items) to get an honest score (D-076).
5. ~~Fix stage 3 on Amex~~: two-level themes (D-102) and same-problem merging (D-109) built.
6. Install Presidio + spaCy so names are redacted by code.
7. ~~Build stages 5–7, export and dashboard~~ done 18 Dec (D-111 to D-119). Next: label signals on the golden set (stage 5 is only spot-checked); review the 4 `needs_review` recommendations; wire Groq / Gemini when keys exist.
10. ~~Compare with the case study~~ done 18 Dec: `docs/11_case_study_comparison.md` (D-122). Follow-ups it found: collect the 2 cited Ombudsman decisions and older decisions (110 of 167 are Aug–Oct 2026); the pipeline missed the fraud routing in DRN-5447356.
8. Optional: `OLLAMA_FLASH_ATTENTION` / `KV_CACHE_TYPE=q8_0` to fit more of the model on the GPU.
9. Label real Amex themes (finer than failure modes) for the Amex clustering fixture.

## 8.3 Known weaknesses

- Extraction quality on Amex (see evals): failure-mode accuracy 0.60, pain-point precision 0.45; app-review failure mode weak (0.25, n=4).
- Stage 3 over-split into near-duplicate themes; merging (D-109) is built but not scored by the clustering eval.
- CFPB volume trend not normalised.
- App Store feed truncates some reviews and only shows the latest ~500.
- Regex-only redaction.
- India text is thin: 5 relevant reviews, all about reward points, not disputes.

## 8.4 Agent-failure fallbacks — built 18 Dec

Model fallback chain, Ollama retry, `partial` stage status and
`--retry-failed` are built and tested (D-086 to D-090; `DESIGN.md` §6.3).
Exercised on the 18 Dec full run: no failures, fallback not needed.
