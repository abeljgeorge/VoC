# 7. Amex results — first run (17 Dec 2026)

> **Superseded.** This is the first run, kept for the record. The final 18 Dec
> run (prompt v5.2, 332 texts incl. India and Google Play, stages 0–7) is in
> the dashboard (`py -m voc.export`, [guide](10_dashboard_guide.md)); its
> findings are summarised against the case study in
> [11_case_study_comparison.md](11_case_study_comparison.md).

Pipeline run with **phi4-mini and extraction prompt v1**, before the golden-set
tuning. Treat as a first look; the extraction quality limits are measured in
[evals](05_evals_and_models.md). Regenerate with
`py -m voc.report --domain card_disputes`.

## 7.1 Inputs

191 text items (165 UK Ombudsman decisions, 26 app reviews: 14 UK, 12 US) and
4,297 US CFPB complaints, all 2024–2026. 331 pain points → 16 themes.
272 quotes verified, 59 dropped (39 invented by the model, 20 drifted).

## 7.2 What the data says

- **Disputes declined without a clear reason dominate.** `dispute_outcome`
  covers 127 of 191 items; the top six themes are variants of it (chargeback
  declined without explanation, Section 75 rejections, refund reversals).
- **Evidence traceability — 32 items.** Example: Amex asked for evidence it
  already had, then said it never received it (DRN-6588855).
- **Status clarity — 31 items.** Clearest pattern: temporary credits
  re-debited without explanation (16 items).
- **Fraud routing — 13 items.** Includes fraud markers lodged on CIFAS (12
  items) — which the later labelling treats as **out of scope** (D-067), so this
  theme is expected to shrink.
- **US (CFPB):** 82.6% of complaints are "isn't resolving a dispute"; closed
  71% with explanation only, 27% with money back; volume 833 → 1,270 → 2,194
  (2024 → 2026, not normalised).

## 7.3 Journey grid (distinct items with a verified pain point)

| failure mode | find charge | choose channel | pick reason | send evidence | wait & check | outcome | total |
|---|---|---|---|---|---|---|---|
| transaction_clarity | 1 | 0 | 0 | 0 | 2 | 0 | 3 |
| fraud_routing | 3 | 0 | 0 | 1 | 6 | 3 | 13 |
| evidence_traceability | 1 | 0 | 0 | 10 | 20 | 2 | 32 |
| status_clarity | 3 | 0 | 0 | 0 | 25 | 4 | 31 |
| channel_handoff | 1 | 1 | 0 | 2 | 5 | 0 | 8 |
| dispute_outcome | 13 | 1 | 3 | 6 | 96 | 25 | 127 |
| other | 0 | 0 | 0 | 0 | 0 | 1 | 1 |

The heavy "wait & check" column is a **model error** (it tagged where the
customer was, not where the failure happened); prompt v2 targets this.

## 7.4 Known problems with this run

1. 12% of quotes invented (caught by stage 4, never shown).
2. Journey stage almost always `wait_and_check`.
3. Duplicate themes (themes 1 and 2 have the same name; several "chargeback
   declined" variants should merge).
4. Some verified quotes are procedural ("Mr S didn't agree, the complaint was
   passed to me to decide"); theme 15's quotes don't match its name.
5. Ombudsman sided with Amex in 79% of decisions — these are perceived failures.
6. Early journey stages are under-represented because Ombudsman cases start late.

The pipeline will be re-run on the winning model + prompt after the
comparison; results will be added here as v2.
