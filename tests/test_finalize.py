from decimal import Decimal

import pytest

from src.aggregate import aggregate
from src.finalize import (control_figures, finalize_issues, journal_counts,
                           recheck_balance_sheet_construction, recheck_goodwill)


@pytest.fixture(scope="module")
def result():
    return aggregate()


def test_recheck_goodwill_agrees_with_stage_6(result):
    assert recheck_goodwill(result)


def test_recheck_balance_sheet_construction_holds(result):
    """Not proof of correctness - this is a tautology by definition (see finalize.py docstring)."""
    assert recheck_balance_sheet_construction(result)


def test_finalize_issues_fills_in_what_stage_3_actually_did():
    issues = finalize_issues()
    actions = {i["line"]: i["action"] for i in issues if i["file"] == "adjustments.json"}
    assert actions["JE-016"] == "held"  # unmapped account
    assert actions["JE-019"] == "held"  # duplicate of JE-014
    assert actions["JE-017"] == "rejected"  # dated outside FY2024


def test_finalize_issues_includes_translation_notes():
    issues = finalize_issues()
    assert any(i["action"] == "assumed" and "SGD" in i["description"] for i in issues)


def test_journal_counts_match_dispositions():
    counts = journal_counts()
    assert counts["posted"] + counts["rejected"] + counts["held"] == 20


def test_control_figures_has_the_twelve_required_keys(result):
    cf = control_figures(result)
    required = {"group_revenue", "group_profit", "profit_owners", "profit_nci", "nci_closing",
                "goodwill_closing", "translation_reserve_movement", "total_assets", "total_equity",
                "intercompany_difference", "sgd_bank_gbp", "journals"}
    assert required == set(cf)
    assert cf["sgd_bank_gbp"]["value"] is None and cf["sgd_bank_gbp"]["reason"]
