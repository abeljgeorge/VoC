"""Stage 5 candidate finding (D-111): keywords pick snippets; skip rules apply."""
import os
import re

os.environ.setdefault("VOC_DOMAIN", "card_disputes")
from voc.domains import card_disputes as pack          # noqa: E402
from voc.stages.s5_signals import candidates           # noqa: E402

PATS = {f: re.compile(p, re.I) for f, p in pack.SIGNAL_KEYWORDS.items()}
FLAGS = [f for f in pack.CHURN_FLAGS if f in PATS]


def test_review_cancel_and_switch():
    t = "Dispute ignored for weeks. I will cancel my card. I will never use AmEx again."
    hit, snip = candidates(t, "play_review", FLAGS, PATS, pack.SIGNAL_SKIP)
    assert {"cancel_card", "switch_issuer"} <= set(hit)
    assert "cancel my card" in snip


def test_ombudsman_never_regulator():
    t = "Mr A asked for an ombudsman's decision. He wants £200 compensation."
    hit, _ = candidates(t, "ombudsman_decision", FLAGS, PATS, pack.SIGNAL_SKIP)
    assert "regulator_escalation" not in hit and "compensation_sought" in hit


def test_no_keyword_no_candidate():
    hit, snip = candidates("The chargeback was declined.", "app_review", FLAGS, PATS,
                           pack.SIGNAL_SKIP)
    assert hit == [] and snip == ""


def test_issuer_actions_are_not_customer_signals():
    for t in ["AESEL cancelled Mr A’s card and sent him a new one.",
              "It closed his credit card account without warning.",
              "It applied £30 credit to his account as a gesture of goodwill."]:
        hit, _ = candidates(t, "ombudsman_decision", FLAGS, PATS, pack.SIGNAL_SKIP)
        assert hit == [], (t, hit)


def test_customer_subject_matches():
    hit, _ = candidates("Mr U subsequently closed his credit card account.",
                        "ombudsman_decision", FLAGS, PATS, pack.SIGNAL_SKIP)
    assert hit == ["close_account"]
