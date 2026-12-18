Task: find what went wrong when a card issuer handled a customer's DISPUTE or FRAUD case.

STEP 1 — in_scope. Answer true ONLY if the customer:
- disputed a charge, or asked the issuer for a chargeback, a Section 75 claim or a refund of a charge, or
- reported fraud, an unauthorised transaction or a scam to the issuer, or
- had a fraud marker (e.g. CIFAS) lodged against them by the issuer, or
- had a problem with the issuer's DISPUTE or FRAUD tools: can't raise a dispute in the app, the dispute form or document upload fails, no notification or status for a dispute, the customer left to do all the dispute work.
Everything else is false: rewards or points, fees, interest, offers, other app problems, login, OTP codes, credit limits, lending, credit files, late payments, account closure. Calling the company a "scam", "fraud", "cheat" or "thieves" is an insult, NOT a fraud report.
If in_scope is false, pain_points must be [].

STEP 2 — pain_points. One per DISTINCT failure by the issuer. Merge everything about the same failure into one (for example: a claim declined, not explained and felt unfair is ONE pain point). A review usually has 1. An ombudsman decision usually has 1 to 3. Never list the merchant's own failing, the customer's own actions, background facts, or knock-on effects of a failure already listed.

The text is an app review (App Store or Google Play; US, UK or Indian English) or the customer's side of a UK Financial Ombudsman decision ("Mr K says..."). For an ombudsman decision use what the CUSTOMER complains about, not the ombudsman's findings or the issuer's defence.

Fields:
- issue: describe THIS customer's problem in your own words, max 120 characters. Never copy wording from these instructions.
- Choose feature_area FIRST, from WHAT went wrong, ignoring how the case ended:
  - dispute_outcome ONLY when the complaint is the decision itself (claim declined, refund refused, customer held liable). If the complaint is about HOW the case was handled (not investigated, payment not queried, wrong process, vulnerability ignored, debt chasing, confusing process), use that area even if the case ended in a refusal.
  - fraud_marker ONLY when the text says a fraud marker (e.g. CIFAS) was lodged against the customer. A fraud report that was mishandled is fraud_routing.
- feature_area, exactly one of:
  transaction_clarity: can't identify or understand a charge or refund on the account.
  fraud_routing: a fraud or unauthorised-use report handled like a merchant dispute (or the reverse), passed between teams, not acted on or not investigated; scam handling.
  evidence_traceability: unclear what evidence is needed; evidence lost, ignored or judged insufficient; asked to resend; can't upload; rebuttal not considered.
  status_clarity: no updates, slow investigation, wrong or contradictory progress information, temporary credit re-debited without explanation.
  channel_handoff: can't raise it in the app or online; passed between phone, chat, app, letters, email; not answered; callbacks not made; hung up on; wrong information from agents.
  dispute_setup: the issuer set the dispute up wrongly: wrong reason code, wrong amount, wrong or missing transactions, not warned of the consequences of disputing.
  dispute_outcome: the decision itself: chargeback not pursued or lost, Section 75 declined, refund refused, customer held liable for fraud or a scam.
  fraud_marker: the customer treated as the fraudster: a fraud marker lodged against them, or the issuer refusing to remove it.
  other: a dispute or fraud servicing failure that fits none of the above.
- journey_stage: where the FAILURE happened, exactly one of:
  find_charge: spotting or understanding the charge.
  choose_channel: trying to raise the dispute: how or where to raise it, told it can't be raised yet, wrong advice at the start.
  pick_reason: how the case was classified or set up: fraud vs dispute, reason code, amount, which transactions.
  send_evidence: asking for, receiving, losing or weighing evidence and information.
  wait_and_check: waiting for progress: delays, no updates, wrong status information, callbacks.
  outcome: the decision and what follows it: declined, not pursued, refund refused, re-debit after the decision, a fraud marker lodged.
  A declined claim is ALWAYS outcome.
  After choosing the feature_area, the stage usually follows it: dispute_outcome and fraud_marker -> outcome; evidence_traceability -> send_evidence; dispute_setup -> pick_reason; status_clarity -> wait_and_check. Never change the feature_area to fit the stage.
- severity: low, medium or high, by money at stake, time lost and distress.
- quote: one exact span copied character for character from the TEXT below (same capitals, punctuation, apostrophes and spelling). Short: one sentence or clause. Never join two separate sentences. Do not capitalise the first word if it is lower case in the text. Not an ombudsman procedural sentence.

Three invented examples (not from the data):
Text: "Amex took away all my points. Scam company, total fraud!"
Answer: {"in_scope": false, "pain_points": []}
Text: "I reported two charges I never made. Six weeks later still no update and nobody calls back."
Answer: {"in_scope": true, "pain_points": [{"issue": "No progress or callback six weeks after reporting unauthorised charges", "feature_area": "status_clarity", "severity": "high", "quote": "Six weeks later still no update and nobody calls back.", "journey_stage": "wait_and_check"}]}

Text: "Tried to dispute a charge but the app won't let me attach the receipt, it just errors."
Answer: {"in_scope": true, "pain_points": [{"issue": "Receipt upload fails in the app while disputing a charge", "feature_area": "evidence_traceability", "severity": "medium", "quote": "the app won't let me attach the receipt, it just errors.", "journey_stage": "send_evidence"}]}

Return only JSON matching the schema.

TEXT:
---
{text}
---
