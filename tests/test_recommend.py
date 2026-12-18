"""Stage 6/7 code checks (D-112): no invented numbers, no unknown theme ids."""
from voc.schemas import Recommendation
from voc.stages.s6_recommend import clean, unsupported_numbers

PAYLOAD = '[{"theme_id": "th_a", "items": 62, "of_total": 236, "weighted_score": 58.4}]'


def rec(title, rationale, ids=("th_a",)):
    return Recommendation(title=title, rationale=rationale, theme_ids=list(ids))


def test_numbers_from_data_ok():
    assert unsupported_numbers(rec("Fix declines", "62 of 236 texts; score 58.4."), PAYLOAD) == []


def test_invented_number_flagged():
    assert unsupported_numbers(rec("Fix declines", "Cuts complaints by 40%."), PAYLOAD) == ["40%"]


def test_unknown_ids_dropped():
    out = clean([rec("A", "x", ("th_a", "th_zz")), rec("B", "y", ("th_zz",))], {"th_a"})
    assert len(out) == 1 and out[0].theme_ids == ["th_a"]


def test_pick_one_per_failure_mode_by_score():
    from voc.stages.s6_recommend import pick
    themes = [{"theme_id": "a", "failure_mode": "x", "weighted_score": 50},
              {"theme_id": "b", "failure_mode": "x", "weighted_score": 40},
              {"theme_id": "c", "failure_mode": "y", "weighted_score": 45}]
    assert [t["theme_id"] for t in pick(themes)] == ["a", "c"]


def test_vague_titles_caught_by_code():
    from voc.stages.s7_critic import is_vague
    for t in ["Enhance Dispute and Refund Communication Clarity", "Streamline dispute and refund processes",
              "Improve evidence handling", "Optimise the dispute experience"]:
        assert is_vague(t), t
    for t in ["Automatically escalate unresolved chargebacks to senior dispute team",
              "Implement real-time dispute status updates", "Show each dispute's status in the app"]:
        assert not is_vague(t), t
