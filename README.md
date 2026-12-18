# VoC Copilot

A local, multi-stage pipeline that turns public customer feedback into counted,
quote-backed evidence for product teams. The current focus is **American Express
card disputes (US, UK and India, 2024–2026)**. Other companies and domains plug in as
*domain packs* (`voc/domains/<name>.py` plus prompts) with no changes to the
pipeline.

## What it produces

A self-contained HTML dashboard for product managers: where disputes break
(failure mode × journey stage), the top problems ranked by evidence, how
customers react, and recommendations checked by a critic model.

![Dashboard overview: KPI tiles, the failure mode × journey stage map, customer reactions, top problems and recommendations](docs/images/dashboard_overview.png)

Click any cell, row or column of the map, or a customer reaction, and the whole
page recounts for it. Here it shows the *wait and check* stage:

![Dashboard focused on the wait-and-check stage](docs/images/dashboard_focus.png)

Each problem also opens a side panel with its markets, journey stages,
recommendation and verified customer quotes (not shown here). How to read it:
[docs/10_dashboard_guide.md](docs/10_dashboard_guide.md).

## Run it

```bash
pip install -r requirements.txt                       # plus Ollama with phi4-mini and qwen3:4b
py -m voc.collect --domain card_disputes              # fetch public data into raw/
py -m voc.orchestrator --domain card_disputes         # run stages 0-7 (local models)
py -m voc.export --domain card_disputes               # write exports/card_disputes/dashboard.html
```

Stages: ingest → clean → extract pain points → themes → evidence → customer
signals → recommendations ⇄ critic. Every number is counted by code; every
quote shown is checked word for word against its source.

Documentation: [docs/README.md](docs/README.md). Engineering design: [DESIGN.md](DESIGN.md).
How the findings compare with a hand-made case study:
[docs/11_case_study_comparison.md](docs/11_case_study_comparison.md).
