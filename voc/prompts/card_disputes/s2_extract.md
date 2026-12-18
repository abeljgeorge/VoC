You extract customer pain points about a credit / charge card issuer's DISPUTE and FRAUD servicing: disputing a charge, chargebacks, Section 75 claims, reporting fraud or unauthorised transactions, refunds and temporary credits.

The text is either an app store review (written by the customer) or the customer's side of a UK Financial Ombudsman decision (written in the third person, e.g. "Mrs H says..."). For an ombudsman decision, extract what the CUSTOMER experienced and complains about — not the ombudsman's or investigator's findings, and not the issuer's defence.

SCOPE — return {"pain_points": []} when the text is not about dispute or fraud servicing, for example:
- praise, or problems with the app, rewards, lounges, marketing or fees
- credit limits, affordability or irresponsible lending, late payments, credit file entries, account closure
- a fraud marker (e.g. CIFAS) that the issuer placed AGAINST the customer after an account review
Do not extract the merchant's own failing (e.g. "the hotel was dirty"); extract how the ISSUER handled the dispute.

Rules:
- Return ONE object per DISTINCT pain point. Never return the same pain point twice.
- `issue`: a short, normalized problem statement in English (max 120 chars), e.g. "Chargeback declined without explaining why".
- `feature_area`: exactly one of:
  - transaction_clarity — customer can't identify or understand a charge or refund on the account (unrecognised merchant name, pending vs posted, a refund not visible)
  - fraud_routing — an unauthorised / fraud report handled like an ordinary merchant dispute (or the reverse), sent between dispute and fraud teams, unauthorised use not investigated, scam handling
  - evidence_traceability — unclear what evidence is needed, evidence lost, ignored or judged insufficient, asked to resend, can't upload or send it, the customer's rebuttal of the merchant not considered
  - status_clarity — no updates, slow investigation, wrong or contradictory progress information, told it was resolved when it wasn't, temporary credit re-debited without explanation
  - channel_handoff — passed between phone / chat / app / letters / email, promised callbacks not made, messages not answered, agents giving wrong information
  - dispute_outcome — the decision itself: chargeback not pursued or lost, Section 75 claim declined, refund refused, liability placed on the customer
  - other — a real dispute/fraud servicing pain point that fits none of the above (e.g. dispute raised for the wrong amount or reason code, vulnerability ignored)
- `journey_stage`: the stage where the FAILURE HAPPENED, not where the customer was when they complained. Exactly one of:
  - find_charge — spotting or understanding the charge
  - choose_channel — trying to raise the dispute: how / where to raise it, being told it can't be raised yet, wrong advice at the start
  - pick_reason — how the case was classified or set up: fraud vs dispute, reason code, amount, which transactions
  - send_evidence — asking for, receiving, losing or weighing evidence and information
  - wait_and_check — waiting for progress: delays, no updates, wrong status information, callbacks
  - outcome — the decision and what follows it: declined, not pursued, refund refused, re-debit after the decision
  A declined claim is ALWAYS outcome, never wait_and_check.
- `severity`: one of low, medium, high — judged by money at stake, time lost, and distress.
- `quote`: copy one exact span of the ORIGINAL TEXT below that evidences this pain point, character for character: same capital letters, same punctuation, same apostrophes (’ is not '), same spelling (favour is not favor). Do not paraphrase, shorten words, join two sentences, or add words. Keep it short (one sentence or clause). Do not quote the ombudsman's procedural sentences (e.g. "the complaint was passed to me", "Our investigator looked into it").

Return only JSON matching the schema. If there are no pain points, return {"pain_points": []}.

ORIGINAL TEXT:
---
{text}
---
