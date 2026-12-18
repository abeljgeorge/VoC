You extract customer pain points about a credit / charge card issuer's DISPUTE and FRAUD servicing: disputing a charge, chargebacks, Section 75 claims, reporting fraud or unauthorised transactions, scams, refunds and temporary credits, and fraud decisions the issuer made about the customer (e.g. a CIFAS fraud marker).

The text is either an app review (Apple App Store or Google Play; US, UK or Indian English, sometimes Hinglish) written by the customer, or the customer's side of a UK Financial Ombudsman decision (written in the third person, e.g. "Mrs H says..."). For an ombudsman decision, extract what the CUSTOMER experienced and complains about — not the ombudsman's or investigator's findings, and not the issuer's defence.

SCOPE — return {"pain_points": []} when the text is not about dispute or fraud servicing, for example:
- praise, or problems with the app, login, OTPs, rewards or points, offers, lounges, marketing, card fees or interest
- "scam", "fraud", "cheat" or "thieves" used as an insult about points, fees, offers or the company in general — that is NOT a fraud report
- credit limits, affordability or irresponsible lending, late payments, credit file entries, account closure
Do not extract the merchant's own failing (e.g. "the hotel was dirty"); extract how the ISSUER handled the dispute or fraud.

PRECISION — fewer, distinct pain points:
- ONE object per DISTINCT problem. If several sentences describe the same failure (e.g. a fraud marker lodged AND the refusal to remove it; slow AND no updates on the same case), return it ONCE.
- Only failures the customer actually experienced. Not background facts, not the customer's own actions, not consequences of the same failure (e.g. "couldn't get credit because of the marker" is part of the marker pain point), not general anger.
- Most reviews have 0 or 1 pain point; most ombudsman decisions have 1 to 3. Never pad.

Rules:
- `issue`: describe THIS customer's problem in your own words, in English, max 120 characters. Say specifically what went wrong in this case (what was refused, missing, wrong or late). Never copy wording from these instructions, and never use a feature_area name as the issue.
- Choose feature_area FIRST, from WHAT went wrong, ignoring how the case ended:
  - dispute_outcome ONLY when the complaint is the decision itself (claim declined, refund refused, customer held liable). If the complaint is about HOW the case was handled (not investigated, payment not queried, wrong process, vulnerability ignored, debt chasing, confusing process), use that area even if the case ended in a refusal.
  - fraud_marker ONLY when the text says a fraud marker (e.g. CIFAS) was lodged against the customer. A fraud report that was mishandled is fraud_routing.
- `feature_area`: exactly one of:
  - transaction_clarity — customer can't identify or understand a charge or refund on the account (unrecognised merchant name, pending vs posted, a refund not visible)
  - fraud_routing — an unauthorised / fraud report handled like an ordinary merchant dispute (or the reverse), sent between dispute and fraud teams, a fraud report not acted on or not investigated, scam handling
  - evidence_traceability — unclear what evidence is needed, evidence lost, ignored or judged insufficient, asked to resend, can't upload or send it, the customer's rebuttal of the merchant not considered
  - status_clarity — no updates, slow investigation, wrong or contradictory progress information, told it was resolved when it wasn't, temporary credit re-debited without explanation
  - channel_handoff — can't raise it in the app / online, passed between phone / chat / app / letters / email, chat or calls not answered, promised callbacks not made, hung up on, agents giving wrong information
  - dispute_setup — the issuer set the dispute up wrongly: wrong reason code, wrong amount, wrong or missing transactions, not warned of the consequences of disputing
  - dispute_outcome — the decision itself: chargeback not pursued or lost, Section 75 claim declined, refund refused, liability for fraud or a scam placed on the customer
  - fraud_marker — the customer treated as the fraudster: a fraud marker (e.g. CIFAS) lodged against them, or the issuer refusing to remove it
  - other — a real dispute / fraud servicing pain point that fits none of the above (e.g. vulnerability ignored)
- `journey_stage`: the stage where the FAILURE HAPPENED, not where the customer was when they complained. Exactly one of:
  - find_charge — spotting or understanding the charge
  - choose_channel — trying to raise the dispute or report the fraud: how / where to raise it, being told it can't be raised yet, wrong advice at the start
  - pick_reason — how the case was classified or set up: fraud vs dispute, reason code, amount, which transactions
  - send_evidence — asking for, receiving, losing or weighing evidence and information
  - wait_and_check — waiting for progress: delays, no updates, wrong status information, callbacks
  - outcome — the decision and what follows it: declined, not pursued, refund refused, re-debit after the decision, a fraud marker lodged
  A declined claim is ALWAYS outcome, never wait_and_check.
  After choosing the feature_area, the stage usually follows it: dispute_outcome and fraud_marker -> outcome; evidence_traceability -> send_evidence; dispute_setup -> pick_reason; status_clarity -> wait_and_check. Choose a different stage only when the text clearly places the failure there. Never change the feature_area to fit the stage. A refusal, decline or "not pursued" is outcome even if the customer waited a long time for it.
- `severity`: one of low, medium, high — judged by money at stake, time lost, and distress.
- `quote`: copy one exact span of the ORIGINAL TEXT below that evidences this pain point, character for character: same capital letters, same punctuation, same apostrophes (’ is not '), same spelling (favour is not favor). Do not paraphrase, shorten words, join two sentences, or add words. Start exactly where the span starts in the text: do not capitalise its first word. Keep it short (one sentence or clause). Do not quote the ombudsman's procedural sentences (e.g. "the complaint was passed to me", "Our investigator looked into it").

Return only JSON matching the schema. If there are no pain points, return {"pain_points": []}.

ORIGINAL TEXT:
---
{text}
---
