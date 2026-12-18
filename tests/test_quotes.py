"""voc.quotes.snap (D-107): snapped quotes are always exact substrings."""
from voc.quotes import snap

TEXT = ("Mr I has complained American Express lodged a fraud-related marker on CIFAS. "
        "He says AESEL incorrectly charging him for a reversed transaction was unfair. "
        "It’s very concerning that Amex refused to address a fraud on my card.")


def test_verbatim_unchanged():
    q = "lodged a fraud-related marker on CIFAS."
    assert snap(q, TEXT) == q


def test_lead_in_removed():
    q = "The complaint Mr I has complained American Express lodged a fraud-related marker"
    out = snap(q, TEXT)
    assert out in TEXT and out.startswith("Mr I has complained")


def test_capital_change_snaps_to_whole_words():
    out = snap("Refused to address a fraud on my card.", TEXT)
    assert out in TEXT and out == "refused to address a fraud on my card."


def test_widened_to_word_boundary():
    out = snap("XAESEL wrongly charging him for a reversed transaction was unfair.", TEXT)
    assert out in TEXT and not out[0].isalnum() or out.split()[0] in TEXT.split()


def test_invented_quote_kept_for_stage4_to_reject():
    q = "The bank never answered any of my twelve emails about this."
    assert snap(q, TEXT) == q


def test_always_substring_or_original():
    for q in ["He says AESEL incorrectly charging him. Mr I has complained",
              "concerning that Amex refused to address a fraud on my card!!"]:
        out = snap(q, TEXT)
        assert out in TEXT or out == q
