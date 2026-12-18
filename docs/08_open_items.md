# 8. Open items

## 8.1 Waiting on the user

| Item | Why it matters | Ref |
|---|---|---|
| Spot-check ~10 golden-set rows (especially Ombudsman ones) | Turns the labels from "agreement with Claude" into a human-checked reference | D-066 |
| Decide on fraud markers (CIFAS) lodged against customers: in or out of scope? | Changes whether a whole theme exists | D-067 |
| Decide whether to add a `dispute_setup` failure mode | 9 labelled pain points currently sit in `other` | D-069 |
| Reddit API credentials (if Reddit is wanted) | Only route to early-journey and US text | D-016 |
| Confirm the comparison target: the case study (slides + .docx) as the AI-model study | Defines the benchmark | D-092 |
| Groq / Gemini API keys (for stages 6–7, or a cloud model for stage 2) | Needed to build stages 6–7 | D-055 |

## 8.2 Next technical steps

1. ~~Model comparison~~ done: phi4-mini primary, qwen3:4b fallback (D-091). Next: improve precision (0.43).
2. Re-run the Amex pipeline on the chosen model and prompt (stage 2 is checkpointed and the collector fix needs stage 0 to re-run).
3. Label a second, unseen sample (~30 items) to get an honest score (D-076).
4. **Fix stage 3 on Amex:** clustering eval purity 0.36 on the Amex fixture (D-098). Try smaller `min_cluster_size`, and clustering within each failure mode.
5. Install Presidio + spaCy so names are redacted by code.
6. Build stage 5 (churn / escalation signals — needs a redesign for Ombudsman data), then 6, 7, export and the dashboard.
7. Optional: `OLLAMA_FLASH_ATTENTION` / `KV_CACHE_TYPE=q8_0` to fit more of the model on the GPU.
8. Label real Amex themes (finer than failure modes) for the Amex clustering fixture.

## 8.3 Known weaknesses

- Extraction quality on Amex (see evals): failure-mode accuracy ~0.5.
- Stage 3 over-splits (seen in testing and on Amex: near-duplicate "chargeback declined" themes).
- CFPB volume trend not normalised.
- App Store feed truncates some reviews and only shows the latest ~500.
- Regex-only redaction.
- India text is thin: 5 relevant reviews, all about reward points, not disputes.

## 8.4 Agent-failure fallbacks — built 18 Dec

Model fallback chain, Ollama retry, `partial` stage status and
`--retry-failed` are built and tested (D-086 to D-090; `DESIGN.md` §6.3).
Not yet exercised on a real pipeline run.
