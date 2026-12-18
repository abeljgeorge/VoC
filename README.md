# VoC Copilot

A local, multi-stage pipeline that turns public customer feedback into counted,
quote-backed evidence for product teams. The current focus is **American Express
card disputes (US, UK and India, 2024–2026)**. Other companies and domains plug in as
*domain packs* (`voc/domains/<name>.py` plus prompts) with no changes to the
pipeline.

```bash
pip install -r requirements.txt                       # plus Ollama with phi4-mini
py -m voc.collect --domain card_disputes              # fetch public data into raw/
py -m voc.orchestrator --domain card_disputes         # run stages 0-4 (offline)
py -m voc.report --domain card_disputes --quotes 2    # read the results
```

Documentation: [docs/README.md](docs/README.md). Engineering design: [DESIGN.md](DESIGN.md).
