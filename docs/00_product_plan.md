# 0. Product plan

*The what and why. Engineering detail is in `DESIGN.md`; the history is in
[the timeline](03_timeline_and_decisions.md) and every decision with its reason
in [the decision log](09_decision_log.md).*

## 0.1 Problem

Product teams have customer feedback scattered across public sources —
regulator complaint databases, ombudsman decisions, app reviews, forums — and
struggle to turn it into decisions. Reading it by hand doesn't scale; asking a
chatbot to "summarise the complaints" produces confident prose with invented
numbers and quotes.

## 0.2 Solution

A **multi-agent pipeline** that takes public feedback about a company and
returns counted, quoted evidence:

1. collect public data politely and store it locally;
2. clean and redact it;
3. extract atomic pain points with a local LLM, each tagged by failure mode
   and journey stage, with a word-for-word quote;
4. cluster pain points into themes;
5. count the evidence in code and keep only verified quotes;
6. *(built 18 Dec)* flag escalation / churn signals, recommend what to fix, and have
   a second model critique the recommendations;
7. *(built 18 Dec)* show it all in a read-only dashboard.

**First subject: American Express card disputes, US + UK + India, 2024–2026**, driven
by the case study *Amex Dispute Experience — Product Strategy* (five failure
modes: status clarity, fraud-vs-dispute routing, evidence traceability,
channel handoff, transaction clarity; five journey stages: find the charge,
choose a channel, pick a reason, send evidence, wait and check).

**Built to generalise:** everything specific to a company or domain — its
taxonomy, journey, sources, evidence weights, date window — is a *domain
pack*. Another company or domain is a new pack, not new code.

## 0.3 Design principles

- **The LLM labels, code counts.** "42 of 191 analysed items" comes from SQL,
  never from a model.
- **Every quote is verbatim.** Quotes are checked against the source; anything
  else is dropped.
- **Specialist agents with strict contracts.** Each agent does one job,
  returns validated JSON and has its own eval.
- **Local-first, near-zero budget.** Per-item work runs on the laptop with
  Ollama; only the last two stages would use a free cloud tier, and they see
  redacted theme summaries only.
- **Evidence-weighted, not volume-ranked.** An ombudsman decision counts more
  than a one-line review.
- **Public data, collected politely.** No access controls bypassed.

**Quality bar**

| | Example |
|---|---|
| Bad | "Customers are unhappy with disputes." |
| Good | "32 of 191 analysed complaints describe evidence that was lost, ignored or judged insufficient; 10 of them at the send-evidence step" — with quotes and links |

## 0.4 Workflow

| # | Stage | Input | Output | Runs on |
|---|---|---|---|---|
| 0 | Ingest | public data on disk | unified items + structured complaint rows | local code |
| 1 | Clean | items | de-duplicated, language-tagged, redacted text | local code |
| 2 | Extract | clean text | pain points: issue, failure mode, journey stage, severity, quote | local LLM |
| 3 | Themes | pain points | named themes | local embeddings + LLM |
| 4 | Evidence | themes | counts, weighted scores, breakdowns, verified quotes | local code |
| 5 | Escalation / churn signals | clean text | flags (close account, switch issuer, regulator escalation …) | keywords + local LLM (built, D-111) |
| 6 | Recommender | themes, counts, flags | ranked fixes with rationale | free cloud LLM; local phi4-mini until keys exist (built, D-112) |
| 7 | Critic | recommendations | approve / reject with reason | free cloud LLM, different family; local qwen3:4b until keys exist (built, D-112) |

## 0.5 Tool choices

| Need | Pick | Alternatives | Why |
|---|---|---|---|
| Local models | Ollama, 3–4B models at 4-bit (phi4-mini, qwen3:4b, gemma3:4b) chosen by bake-off | 7–9B models, cloud APIs | Fits a 4 GB GPU; larger models spill to CPU and crawl |
| Cloud models (stages 6–7) | Groq (recommender), Gemini (critic), Ollama fallback | one provider | Different families so the critic doesn't grade its own work |
| Embeddings | multilingual-e5-small | bge-m3, nomic-embed-text | Small, multilingual, leaves RAM free |
| Clustering | BERTopic (UMAP + HDBSCAN) | KMeans, LLM-only | Finds the number of clusters itself; reproducible |
| Storage | SQLite, one file per domain | Postgres | Zero setup |
| Validation | Pydantic | manual checks | Enforces every agent's contract |
| Orchestration | plain-Python graph runner; LangGraph port later | CrewAI, AutoGen | Debuggable first, honest comparison later |
| Redaction | Presidio (regex fallback today) | regex only | Standard open-source PII tool |
| Tracing | SQLite run log | Langfuse (Docker) | No extra RAM |
| Evals | own Python scorers + golden set | Promptfoo, Ragas | Same verification rules as the pipeline |
| Dashboard | Streamlit, read-only, free host → **built as one static HTML file** (D-113) | Gradio, Next.js | Fastest path; static HTML needs no server at all |

## 0.6 Model bake-off rule

Freeze everything except the model (same prompt, schema, temperature 0,
inputs). Per stage, pick the model with the **best recall among those with
≥ 95% valid JSON on the first try**; break ties on speed. Also report quote
faithfulness, failure-mode and journey-stage accuracy, and seconds per item.
If no small model is good enough: a 7–8B model, or a cloud model for stage 2
(the data is public and redacted).

## 0.7 Evals

| Component | Metric | Target |
|---|---|---|
| Pain-point extraction | precision / recall vs the golden set | report both; iterate prompts |
| Failure mode, journey stage | accuracy on matched pain points | report |
| Quote faithfulness | verbatim rate before stage 4 | 100% shown (enforced by code); report the raw rate |
| Counts | match to SQL | 100% (computed by code) |
| Clustering | human-rated coherence on ~20 themes | report % coherent |
| Escalation flags | precision / recall | report |
| Recommendations | 1–5 rubric: specific, evidenced, actionable | before vs after |

Golden set: 50 items now, growing to 100–150 with a held-out portion. Include
a failure analysis.

## 0.8 Dashboard (built 18 Dec as static HTML, D-113 / D-120)

Sidebar filters (market, source, date); cards (items analysed, top theme,
escalation count, new themes); themes ranked by weighted score; failure mode ×
journey stage heat-map; trend over time; quote panel with source links;
recommendations tab with the critic's verdict.

**As built:** market, source and severity filters; KPI tiles; failure mode ×
journey stage map that focuses the page; customer reactions; problems ranked
by weighted score; side panel with quotes and source links; recommendations
with the critic's verdict. **Not built:** the date filter and trend over time
(D-123: the collected Ombudsman decisions are skewed to Aug–Oct 2026, so a
trend line would show the collection, not customers). Guide:
[10_dashboard_guide.md](10_dashboard_guide.md).

## 0.9 Portfolio packaging

Problem framing one-pager; workflow diagram; case study of decisions and
trade-offs (from the decision log); eval report with before/after and failure
analysis; read-only live demo; 2-minute video; clean README; ethics note
(public data only, redaction, no raw dump published).
