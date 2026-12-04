from decimal import Decimal

import pytest

from src import load
from src.eliminate import eliminate_intercompany, find_in_transit_invoice
from src.translate import rate, translate_all


@pytest.fixture(scope="module")
def fx():
    return load.load_fx_rates()


@pytest.fixture(scope="module")
def eliminated(fx):
    translated_rows, _ = translate_all()
    return eliminate_intercompany(translated_rows, fx)


def _elim(rows, group_code):
    return next(r["amount"] for r in rows if r["entity"] == "ELIM" and r["group_code"] == group_code)


def test_in_transit_invoice_is_the_december_one():
    assert find_in_transit_invoice()["doc_ref"] == "INV-US-2291"


def test_balance_sheet_side_eliminates_to_exactly_zero(eliminated):
    rows, _ = eliminated
    assert abs(_elim(rows, "1250") + _elim(rows, "2150")) < Decimal("1e-15")


def test_income_expense_leave_an_fx_residual_at_7300(eliminated, fx):
    rows, control = eliminated
    closing, average = rate(fx, "GBP", "USD", "closing"), rate(fx, "GBP", "USD", "average")
    expected_income = Decimal("-640000.00") / average
    expected_expense = Decimal("490707.72") + Decimal("10160.00") / closing
    expected_fx = expected_income + expected_expense
    assert _elim(rows, "4200") == -expected_income
    assert _elim(rows, "6300") == -expected_expense
    assert _elim(rows, "7300") == expected_fx
    assert control["intercompany_difference_fx"] == expected_fx


def test_timing_volume_control_figure_is_the_in_transit_amount(eliminated, fx):
    _, control = eliminated
    closing = rate(fx, "GBP", "USD", "closing")
    assert control["intercompany_difference_timing_volume"] == Decimal("10160.00") / closing


def test_all_elimination_rows_sum_to_zero(eliminated):
    rows, _ = eliminated
    assert abs(sum(r["amount"] for r in rows if r["entity"] == "ELIM")) < Decimal("1e-15")


def test_raises_a_clear_error_when_intercompany_csv_has_no_in_transit_invoice(monkeypatch):
    monkeypatch.setattr(load, "load_intercompany", lambda: [])
    with pytest.raises(ValueError, match="intercompany.csv"):
        find_in_transit_invoice()


def test_raises_a_clear_error_when_fx_rates_has_no_gbp_usd_closing_rate():
    with pytest.raises(ValueError, match="fx_rates.csv"):
        eliminate_intercompany([], [])
