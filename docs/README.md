# VoC Copilot — Project Documentation

Complete record of the Voice of Customer (VoC) Copilot: what it is, how every
stage works, what was built when and why, what changed along the way, how it is
evaluated, which models it uses, and how to run it.

All times are India Standard Time (IST, UTC+5:30) unless marked UTC.

| # | Document | Read it for |
|---|---|---|
| 0 | [Product plan](00_product_plan.md) | The what and why: problem, users, scope (Amex, US + UK + India), stages, success measures |
| 1 | [Project overview](01_project_overview.md) | Goal, design rules (invariants), architecture, repository map, how to run |
| 2 | [Pipeline stages](02_pipeline_stages.md) | Every stage 0–7: what, why, how, inputs/outputs, status |
| 3 | [Timeline and decisions](03_timeline_and_decisions.md) | Chronological log: when each step happened, every decision, what was added, skipped or diverted, and incidents |
| 4 | [Data sources](04_data_sources.md) | Amex public data (Ombudsman, CFPB, App Store), collection rules, limits |
| 5 | [Evals and models](05_evals_and_models.md) | How quality is measured, golden sets, all scores, model choices and the model comparison |
| 6 | [Operations and troubleshooting](06_operations_and_troubleshooting.md) | Hardware, run times, power settings, Ollama problems and fixes, commands |
| 7 | [Amex results (first run)](07_amex_results_v1.md) | What the first Amex card-disputes run found, with caveats |
| 8 | [Open items](08_open_items.md) | What is not built yet, known weaknesses, next steps |
| 9 | [**Decision log**](09_decision_log.md) | **Every decision (D-001…), who made it, alternatives, the reason, and its status** |
| 10 | [Dashboard guide](10_dashboard_guide.md) | How a product manager uses the dashboard to find problems; what each number means |
| 11 | [Case study comparison](11_case_study_comparison.md) | The case study's claims checked one by one against the pipeline's findings |

**Rule:** every new decision is added to the decision log, with its reason, in
the same change that implements it.

Related files at the repository root:

- `DESIGN.md` — the engineering design: the *how* (invariants, data model, contracts, failure policy, domain packs).
- `README.md` — short project summary and quick start.
