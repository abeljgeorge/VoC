"""Domain pack: card dispute & fraud servicing, from public data.

Taxonomy = the failure modes from the Amex dispute-experience case study
(status clarity, fraud-vs-dispute routing, evidence traceability, channel
handoff, transaction clarity), plus three found in the data: `dispute_outcome`
(ombudsman decisions are dominated by customers contesting the result),
`dispute_setup` (issuer set the dispute up wrongly, D-101) and `fraud_marker`
(customer treated as the fraudster, e.g. CIFAS, D-100).

Journey stages = the case study's five stages, plus `outcome` (after the
issuer has decided), so every pain point lands on the slide-2 grid.

Sources (public only):
  UK  FOS final decisions             text  -> items                  (weight 1.0)
  US  CFPB complaint database         rows  -> public_complaints       (no narratives)
  IN  Amex India complaint disclosures stats -> public_complaint_stats (RBI-mandated, annual)
  US+UK+IN App Store reviews          text  -> items                  (weight 0.3)
  US+UK+IN Google Play reviews        text  -> items                  (weight 0.3)
Reddit is planned (needs API credentials).
"""
from __future__ import annotations

from ..connectors.appstore import AppStoreLoader
from ..connectors.bank_disclosure import BankDisclosureLoader
from ..connectors.cfpb import CfpbLoader
from ..connectors.fos import FosLoader
from ..connectors.playstore import PlayStoreLoader

NAME = "card_disputes"
COMPANY = "American Express"

# Analysis window (inclusive, ISO dates), applied in stage 0 to every source.
DATE_FROM = "2024-01-01"
DATE_TO = "2026-12-31"

# Per-source identifiers for the company under study.
SOURCE_IDS = {
    "fos": "American Express",                    # FOS listed business contains this
    "cfpb": "AMERICAN EXPRESS COMPANY",           # CFPB company field
    "appstore": {"us": 362348516, "gb": 399021772,   # Amex (US), Amex United Kingdom
                 "in": 984568659},                   # Amex India
    "playstore": {"us": "com.americanexpress.android.acctsvcs.us",
                  "gb": "com.americanexpress.android.acctsvcs.uk",
                  "in": "com.americanexpress.android.acctsvcs.in"},
    "bank_disclosure": {                             # Amex India annual complaint analysis
        "slug": "american_express_india", "market": "IN",
        "reports": {f"FY{y}-{(y + 1) % 100:02d}": (
            "https://www.americanexpress.com/content/dam/amex/in/legal/"
            "customer-complaint-grievance-redressal-policy/"
            f"american-express-banking-corp-fy-{y}-{(y + 1) % 100:02d}.pdf")
            for y in (2023, 2024, 2025)},            # FYs ending 2024, 2025, 2026
    },
}

# Stage 2 prompts per text type (D-103). Ombudsman decisions use
# s2_extract.md; short app reviews use their own prompt, which first answers
# "in scope?" (most reviews that say "fraud" or "scam" are insults about points
# or fees, not fraud reports).
SCOPE_GATE = False

# Failure modes whose journey stage is fixed by definition (D-108): a decision
# about the claim, or a fraud marker lodged, always happens at `outcome` (all
# 34 such golden pain points are labelled `outcome`). Code overrides the
# model's stage for these; stage accuracy on the golden set 0.58 -> 0.62.
STAGE_FOR_AREA = {"dispute_outcome": "outcome", "fraud_marker": "outcome"}
S2_VARIANTS = {
    "app_review": ("s2_extract_reviews.md", True),
    "play_review": ("s2_extract_reviews.md", True),
}

FEATURE_AREAS = {
    "transaction_clarity": "customer can't identify or understand a charge: unrecognised "
                           "merchant descriptor, pending vs posted, amount or date confusion",
    "fraud_routing": "a fraud / unauthorised-use concern handled like a merchant dispute, "
                     "or vice versa; card security, account takeover, scam handling",
    "evidence_traceability": "unclear what evidence is needed, evidence lost or ignored, "
                             "asked to resend, can't see what was received",
    "status_clarity": "no updates, long or unclear timelines, can't see case status, "
                      "temporary credit reversed without explanation",
    "channel_handoff": "passed between phone / chat / app / letters, repeating the story, "
                       "agents without context, can't reach the right team",
    "dispute_setup": "the issuer set the dispute up wrongly: wrong reason code, wrong "
                     "amount, wrong or missing transactions, not warned of the "
                     "consequences of disputing (D-101)",
    "dispute_outcome": "customer disagrees with the decision: chargeback or Section 75 "
                       "claim declined, liability placed on the customer, refund refused",
    "fraud_marker": "the customer treated as the fraudster: a fraud marker (e.g. CIFAS) "
                    "lodged against them, or the issuer refusing to remove it (D-100)",
    "other": "a real dispute / fraud servicing pain point that fits none of the above",
}

JOURNEY_STAGES = {
    "find_charge": "spotting and understanding the charge",
    "choose_channel": "deciding how / where to raise it (app, web, phone, chat)",
    "pick_reason": "choosing the dispute reason or fraud vs dispute",
    "send_evidence": "providing documents and information",
    "wait_and_check": "waiting for and checking progress",
    "outcome": "the decision and what happens after it",
}

# Evidence confidence by source type (case study: impact x evidence confidence).
SOURCE_WEIGHTS = {
    "ombudsman_decision": 1.0,   # independently investigated, both sides heard
    "cfpb_complaint": 0.6,       # formal complaint, company responded; no text
    "app_review": 0.3,           # unverified, short, self-selected
    "play_review": 0.3,          # same, Google Play
}

CHURN_FLAGS = ["close_account", "cancel_card", "switch_issuer", "regulator_escalation"]


def text_sources() -> list:
    return [
        FosLoader(SOURCE_IDS["fos"]),
        AppStoreLoader(COMPANY, SOURCE_IDS["appstore"]),
        PlayStoreLoader(COMPANY, SOURCE_IDS["playstore"]),
    ]


def structured_sources() -> list:
    return [CfpbLoader(SOURCE_IDS["cfpb"], COMPANY)]


def stats_sources() -> list:
    bd = SOURCE_IDS["bank_disclosure"]
    return [BankDisclosureLoader(bd["slug"], COMPANY, bd["market"], bd["reports"])]
