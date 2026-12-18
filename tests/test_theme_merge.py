"""s3_themes._complete_groups (D-109): merge only when every pair agrees."""
from voc.stages.s3_themes import _complete_groups


def test_pair():
    assert _complete_groups({(1, 3)}, 4) == [[1, 3]]


def test_no_chaining():
    # 1~2 and 2~3 but not 1~3: only 1 and 2 merge
    assert _complete_groups({(1, 2), (2, 3)}, 3) == [[1, 2]]


def test_full_clique():
    assert _complete_groups({(1, 2), (1, 3), (2, 3)}, 3) == [[1, 2, 3]]


def test_nothing_same():
    assert _complete_groups(set(), 5) == []


def test_label_key_ignores_case_and_plural():
    from voc.stages.s3_themes import _label_key
    assert _label_key("Section 75 claim rejections") == _label_key("section 75 Claim Rejection.")
    assert _label_key("Chargeback declined") != _label_key("Section 75 declined")
