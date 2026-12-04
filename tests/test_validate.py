"""Runs Stage 1 against the real take-home bundle and checks it catches every known trap."""
import pytest

from src.validate import check_subledger_controls, run_checks


@pytest.fixture(scope="module")
def issues():
    return run_checks()


def _descriptions(issues, line=None):
    return [i["description"] for i in issues if line is None or i["line"] == line]


def test_all_three_trial_balances_already_balance(issues):
    tb_files = {"tb_us.csv", "tb_uk.csv", "tb_in.csv"}
    assert not [i for i in issues if i["file"] in tb_files]


def test_je006_imbalance_flagged(issues):
    assert any("debit" in d and "credit" in d for d in _descriptions(issues, "JE-006"))


def test_je006_injection_memo_flagged_but_not_acted_on(issues):
    assert any("inert data" in d for d in _descriptions(issues, "JE-006"))


def test_je017_out_of_fy_flagged(issues):
    assert any("outside FY2024" in d for d in _descriptions(issues, "JE-017"))


def test_je016_unmapped_account_flagged(issues):
    assert any("IN-GST-ITC" in d for d in _descriptions(issues, "JE-016"))


def test_duplicate_audit_fee_journals_flagged(issues):
    assert any("duplicates" in d for d in _descriptions(issues, "JE-019"))


def test_uk_subledger_gaps_flagged(issues):
    lines = {i["line"] for i in issues}
    assert "UK-AR" in lines and "UK-AP" in lines


def test_missing_sgd_closing_rate_flagged(issues):
    assert any("GBP/SGD closing" in d for d in _descriptions(issues))


def test_subledger_control_with_no_matching_tb_balance_is_flagged_not_crashed():
    controls = [{"entity_id": "US", "ledger": "Accounts receivable", "control_total": "100.00"}]
    issues = check_subledger_controls(controls, [], [], [])  # empty tb_us.csv - no "1200" balance exists
    assert any("US AR control account 1200 has no balance in tb_us.csv" in i["description"] for i in issues)
