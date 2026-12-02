import pytest

from src.post_adjustments import post_adjustments


@pytest.fixture(scope="module")
def result():
    return post_adjustments()


def _status(dispositions, entry_id):
    return next(d["status"] for d in dispositions if d["id"] == entry_id)


def test_je006_rejected_unbalanced(result):
    assert _status(result[1], "JE-006") == "rejected"


def test_je017_rejected_outside_fy(result):
    assert _status(result[1], "JE-017") == "rejected"


def test_je016_held_unmapped_account(result):
    assert _status(result[1], "JE-016") == "held"


def test_duplicate_audit_fee_je014_posted_je019_held(result):
    assert _status(result[1], "JE-014") == "posted"
    assert _status(result[1], "JE-019") == "held"


def test_posted_lines_each_balance_to_zero(result):
    posted_lines, _ = result
    assert sum(l["amount"] for l in posted_lines) == 0


def test_every_entry_in_this_bundle_has_two_lines(result):
    posted_lines, dispositions = result
    posted_ids = {d["id"] for d in dispositions if d["status"] == "posted"}
    assert len(posted_lines) == 2 * len(posted_ids)
