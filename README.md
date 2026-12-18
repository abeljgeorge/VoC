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

## How it works

Eight stages run by a small orchestrator. Five are AI agents (local models,
blue below); the rest is plain code. Every stage reads and writes one SQLite
file, and the orchestrator skips any stage whose inputs did not change.

```mermaid
flowchart LR
  subgraph SRC["Public sources"]
    direction TB
    FOS["Ombudsman decisions (UK)"]
    APP["App Store reviews"]
    PLAY["Google Play reviews"]
    CFPB["CFPB complaints (US, counts only)"]
    IND["Amex India complaint reports"]
  end
  COL["Collect<br/>polite, network"] --> RAW[("raw/ files")]
  SRC --> COL
  subgraph ORCH["Orchestrator: cache · one model at a time · run log · dead letters"]
    S0["0 Ingest"] --> S1["1 Clean + redact"] --> S2["2 Extract pain points<br/>phi4-mini → qwen3:4b fallback"]
    S2 --> S3["3 Themes<br/>e5-small + BERTopic + phi4-mini"] --> S4["4 Evidence<br/>counts, verified quotes"]
    S2 --> S5["5 Customer reactions<br/>phi4-mini"]
    S4 --> S6["6 Recommend<br/>phi4-mini (Groq later)"]
    S5 --> S6
    S6 --> S7["7 Critic<br/>qwen3:4b (Gemini later)"]
    S7 -.->|rejected: revise up to 2x| S6
  end
  RAW --> S0
  S7 --> EXP["Export<br/>no model"] --> DASH["dashboard.html<br/>pipeline.html"]
  classDef agent fill:#eef5fe,stroke:#257de0,color:#191919
  classDef code fill:#ffffff,stroke:#9a9a9a,color:#191919
  classDef data fill:#fafaf8,stroke:#9a9a9a,stroke-dasharray:4 3,color:#191919
  class S2,S3,S5,S6,S7 agent
  class COL,S0,S1,S4,EXP code
  class FOS,APP,PLAY,CFPB,IND,RAW,DASH data
```

The export also writes an animated version, `pipeline.html`, which replays the
last run step by step with its real counts and timings. Click any box for what
it does, which model runs it and what happens when it fails:

![Pipeline page after replaying the last run: sources, orchestrator with stages 0-7, export and dashboard, each with its count](docs/images/pipeline_flow.png)

## Run it

```bash
pip install -r requirements.txt                       # plus Ollama with phi4-mini and qwen3:4b
py -m voc.collect --domain card_disputes              # fetch public data into raw/
py -m voc.orchestrator --domain card_disputes         # run stages 0-7 (local models)
py -m voc.export --domain card_disputes               # write the dashboard and pipeline pages
```

Stages: ingest → clean → extract pain points → themes → evidence → customer
signals → recommendations ⇄ critic. Every number is counted by code; every
quote shown is checked word for word against its source.

Documentation: [docs/README.md](docs/README.md). Engineering design: [DESIGN.md](DESIGN.md).
How the findings compare with a hand-made case study:
[docs/11_case_study_comparison.md](docs/11_case_study_comparison.md).
