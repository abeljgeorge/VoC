# 11. Case study vs pipeline: claim by claim

Compares the case study *Amex Dispute Experience — Product Strategy* (6
slides, and the longer write-up *Interview Case Study v3, Public VoC*, both
researched 12 Dec 2026) with what the VoC pipeline found in the 18 Dec run.

## What each side is

| | Case study | Pipeline (18 Dec run) |
|---|---|---|
| Method | Purposive desk scan: a handful of hand-picked cases, coded by hand | Every collected text, processed the same way; counts by code, quotes checked word for word |
| Texts | ~3 Ombudsman decisions, a few reviews, Reddit, Trustpilot | 332 texts: 167 Ombudsman (UK), 165 App Store / Google Play reviews (US 107, UK 32, IN 26); 211 with a dispute or fraud problem |
| Other data | Amex India FY2024–25 disclosure | Amex India FY2023–24 to FY2025–26 disclosures; 4,297 CFPB complaints (US) |
| Output | 5 failure modes rated by judgement (impact × confidence) | 9 failure modes, 22 problems, 5 recommendations, all counted |

**Two readings of our data.** "Pipeline" is what phi4-mini extracted from
all 211 texts. "Hand labels" is the golden set: 70 texts labelled by Claude,
48 with a problem. The hand labels correct the model's known bias: it puts too
much under "dispute outcome" and misses status problems (D-114). Neither
reading measures how common a problem is among all customers. Both count
self-selected public complaints.

**Verdicts:** ✅ supported · 🟡 partly / weak · ❌ not supported ·
⬜ can't test with our data · ➕ new, not in the case study.

## A. The failure modes (slide 1)

| # | Case study claim | Pipeline | Hand labels | Verdict |
|---|---|---|---|---|
| 1 | **Status clarity** is a major failure mode (large bubble; FOS + reviews) | 11 texts (5%) | 12 of 48 (25%), #3 | ✅ Real and large in the hand labels. The pipeline under-counts it: it found 3 of 16 labelled status pain points (known limit) |
| 2 | **Fraud vs dispute routing** is the biggest bubble (one FOS case) | 14 texts (7%) | 8 of 48 (17%) | 🟡 Real and recurring: 14 texts, not one case. But it is mid-sized, not the biggest |
| 3 | **Evidence traceability** is a medium signal (FOS + forums) | 29 texts (14%), #2 | 15 of 48 (31%), #2 | ✅ Stronger than the case study rates it: the biggest process problem in both readings. 28 of 29 are Ombudsman decisions |
| 4 | **Channel handoff** (reviews; India chat / phone waits) | 25 texts (12%) | 6 of 48 (12%) | ✅ Supported, mainly by US Google Play reviews (17). India: 2 texts. Long waits named in only 3 texts |
| 5 | **Transaction clarity** is only a hypothesis | 11 texts (5%) | 2 of 48 (4%) | 🟡 It exists but is the smallest. "Pending" appears in 7 texts; merchant-descriptor confusion in 0 |
| 6 | Counter-signal: overall app ratings stay high | — | — | ⬜ We collect only dispute-related reviews (mean 1.0–3.0 stars), not all reviews. This fits "a targeted problem", but can't test the overall rating |
| 7 | Title: "Four failure modes" | — | — | The slide shows five bubbles; the write-up counts four plus transaction clarity as a hypothesis |

## B. What the case study does not cover

| # | Finding | Evidence | Verdict |
|---|---|---|---|
| 8 | **The decision itself is the biggest complaint.** Customers mostly complain that the claim was declined (chargeback refused, Section 75 rejected), not about routing, evidence or status | Pipeline 158 of 211 texts (75%); hand labels 26 of 48 (54%), #1. Also 21 of 45 complaining reviews, so not just an Ombudsman effect. Section 75 is named in 74 texts. CFPB: 83% of 4,297 US complaints are "isn't resolving a dispute" | ➕ The biggest gap. The case study's journey stops at "wait and check"; it has no outcome stage |
| 9 | **Fraud markers (CIFAS)** lodged against customers | 19 texts, all Ombudsman; 17 name CIFAS or a marker | ➕ Not in the case study. The only recommendation the critic approved is about this |
| 10 | **Dispute set up wrongly** (wrong type, wrong amount, not raised) | 20 texts | ➕ Not in the case study |
| 11 | **Customer reactions** | 19 texts: compensation 11, cancel 3, close 2, regulator 2, switch 1 | ➕ Shows which problems cost customers |

Caution on 8: Ombudsman decisions are disputes about a decision by
definition, which inflates "outcome". The reviews and CFPB data point the same
way, though.

## C. Journey stages (slide 2)

| # | Case study friction | Pipeline (texts) | Hand labels (pain points) | Verdict |
|---|---|---|---|---|
| 12 | Stage 5 wait and check: status unclear, story repeated (FOS + reviews) | 48, #2 | 22, #2 | ✅ The most-hit process stage. "Repeat my story" wording in only 4 texts |
| 13 | Stage 4 send evidence: unclear, hard to trace (FOS + forums) | 15 | 16 | ✅ |
| 14 | Stage 2 choose channel: fraud handled as a merchant dispute (FOS case) | 9 | 5 | 🟡 Real but small |
| 15 | Stage 3 pick reason: reasons may not match (hypothesis) | 6 | 8 | 🟡 Weak. Explicit reason-mismatch wording in 1 text |
| 16 | Stage 1 find charge: descriptor or pending (hypothesis) | 14 | 1 | 🟡 Pending: some. Descriptor: none |
| 17 | (none) | Outcome: 181 | Outcome: 40 | ➕ The missing sixth stage, the largest in both readings |

## D. Market personas (slide 3)

| # | Case study claim | Our data | Verdict |
|---|---|---|---|
| 18 | US: friction at stages 4–5 (evidence and waiting) | 30 US texts, all reviews. Top problems: channel handoff 14, outcome 13; stages: outcome 14, wait 9, send evidence 3 | 🟡 Waiting yes, evidence no; channel / support access matters more |
| 19 | UK: stage 2, fraud handled as a merchant dispute; several unrecognised merchants | 173 UK texts: outcome 161, wait 38; fraud routing 11; several merchants 3 | 🟡 Present but not the main UK friction: outcome, evidence and fraud markers lead |
| 20 | India: stages 1 + 3 (pending blocks, category rules) | 8 India texts: find charge 2, pick reason 0 | ⬜ Too few India texts to test |

## E. Numbers

| # | Case study | Our data | Verdict |
|---|---|---|---|
| 21 | Amex India FY2024–25: 34,469 credit-card complaints, up 54% from 22,324 | 34,469 and 22,325 (+54%) | ✅ (base year differs by 1) |
| 22 | 19,392 "Card Member Disputes"; 13,680 "Billing, Payments, Fraud and Disputes" | 19,392 and 13,680 | ✅ |
| 23 | FY2025–26 disclosure not retrievable | FY2025–26: Card Member Disputes **17,549 (−10%)**; credit-card complaints 34,512 (flat); complaints the RBI Ombudsman found maintainable against Amex 571 (up from 303) | ➕ Disputes fell for the first time in the three years; Ombudsman-maintainable complaints nearly doubled |
| 24 | CFPB not coded | 4,297 Amex complaints, Jan 2024 – Dec 2026: 83% "isn't resolving a dispute", 15% "charged for something you did not purchase". Responses: 69% closed with explanation, 26% monetary relief. Per year: 833, 1,270, 2,194 (not normalised) | ➕ The US complaint is mostly about resolution, matching finding 8 |

## F. The cases the case study cites

| # | Case | Our data | Verdict |
|---|---|---|---|
| 25 | DRN-5447356: fraud routing | In our data. The text confirms it: Amex "raised a dispute rather than passing the case to the fraud team" | ✅ for the case study. ❌ for the pipeline: phi4-mini labelled it dispute outcome + evidence and **missed the fraud routing** |
| 26 | DRN-5841694 (status) and DRN-5646259 (evidence upload) | Not collected | Coverage gap: we take the newest ~75 decisions per keyword, so 110 of 167 are from Aug–Oct 2026 |

## G. Recommendations vs the product response (slide 4)

| Case study opportunity | Pipeline recommendation | Critic | Match |
|---|---|---|---|
| Explain the transaction | none (smallest problem) | — | Both see it as least urgent |
| Route urgent fraud safely | "Implement real-time fraud detection and immediate blocking" | needs review | 🟡 Same area, different fix: detection vs routing |
| Capture usable evidence once | "Enhance evidence submission and traceability" | needs review | ✅ Same |
| Make the next action visible | "Implement real-time dispute status updates" | needs review | ✅ Same |
| (none) | "Automatically escalate unresolved chargebacks to senior dispute team" | needs review | ➕ For the outcome problem |
| (none) | "Implement a robust fraud marker review process" | **approved** | ➕ For fraud markers |

## Summary

**Where they agree.** The four process problems (status, fraud routing,
evidence, channel handoff) are real and recur across many texts, not single
cases. Evidence and status are the strongest of them, and transaction clarity
is the weakest. Three of the five recommendations match the case study's
product response.

**Where the pipeline adds.**
- The case study frames disputes as a process problem. The largest share of
  public complaints, though, is about the decision itself: declined
  chargebacks and Section 75 claims. That shows in the Ombudsman decisions,
  the reviews and CFPB alike.
- Two more problems the case study lacks: fraud markers lodged against
  customers, and disputes set up wrongly.
- Newer numbers: the India FY2025–26 disclosure (disputes −10%,
  Ombudsman-maintainable complaints nearly doubled) and US CFPB volume.

**Where the case study is stronger.**
- It read its cases closely. The pipeline missed the fraud routing in one of
  those exact cases (DRN-5447356).
- It covers sources we don't collect: Reddit and Trustpilot.
- It has the current-state journey per market, from Amex help pages.

**What neither can say.** How common any problem is among Amex customers.
Both use self-selected public complaints. US and India text in our data is
thin (30 and 8 texts).

**What would sharpen this.**
- A stronger extraction model: fixes the status under-count and the missed
  fraud routing.
- Collect the cited decisions and older Ombudsman decisions: fixes the date
  skew.
- Add Reddit (credentials): adds US and early-journey texts.
