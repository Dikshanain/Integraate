from decimal import Decimal

import pytest

from src.aggregate import aggregate
from src.finalize import (check_translation_reserve_movement, control_figures, finalize_issues,
                           journal_counts, recheck_balance_sheet_construction, recheck_goodwill)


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


def test_finalize_issues_tags_group_codes_only_where_genuinely_known():
    issues = finalize_issues()
    by_line = {(i["file"], i["line"]): i for i in issues}
    # JE-006's own two lines reference 2300 and 4100 directly (US entity - no mapping needed).
    assert by_line[("adjustments.json", "JE-006")]["group_codes"] == ["2300", "4100"]
    # UK's AR control code (local 1100) maps to group 1200 per map_uk.csv.
    assert by_line[("subledger_controls.csv", "UK-AR")]["group_codes"] == ["1200"]
    # The SGD note (the tb_uk.csv one, not the generic fx_rates.csv one) names the real
    # group_code the unresolved rate affects.
    sgd_issue = next(i for i in issues if "SGD" in i["description"] and i["file"] == "tb_uk.csv")
    assert sgd_issue["group_codes"] == ["1100"]
    generic_fx_issue = next(i for i in issues if i["file"] == "fx_rates.csv" and "SGD" in i["description"])
    assert generic_fx_issue["group_codes"] is None
    # UK goodwill gap is explicitly tied to the two rows it actually affects.
    goodwill_issue = next(i for i in issues if i["file"] == "acquisition_note.md")
    assert goodwill_issue["group_codes"] == ["1700", "3300"]
    # A whole-TB fact (not one row) is left unlinked rather than forced onto a row.
    fx_issue = next(i for i in issues if i["file"] == "fx_rates.csv")
    assert fx_issue["group_codes"] is None


def test_journal_counts_match_dispositions():
    counts = journal_counts()
    assert counts["posted"] + counts["rejected"] + counts["held"] == 20


def test_translation_reserve_movement_is_not_flagged_on_real_data(result):
    assert check_translation_reserve_movement(result) is None


def test_translation_reserve_movement_is_flagged_when_implausibly_large(result):
    anomalous = {**result, "translation_reserve_movement": result["total_assets"] * Decimal("0.5")}
    issue = check_translation_reserve_movement(anomalous)
    assert issue["group_codes"] == ["3300"]
    assert "exceeds 5%" in issue["description"]


def test_control_figures_has_the_twelve_required_keys(result):
    cf = control_figures(result)
    required = {"group_revenue", "group_profit", "profit_owners", "profit_nci", "nci_closing",
                "goodwill_closing", "translation_reserve_movement", "total_assets", "total_equity",
                "intercompany_difference", "sgd_bank_gbp", "journals"}
    assert required == set(cf)
    assert cf["sgd_bank_gbp"]["value"] is None and cf["sgd_bank_gbp"]["reason"]
