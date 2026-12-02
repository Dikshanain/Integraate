from decimal import Decimal

import pytest

from src import load
from src.acquisition import acquisition_accounting
from src.aggregate import aggregate, consolidated_tb
from src.eliminate import eliminate_intercompany
from src.translate import rate, translate_all


@pytest.fixture(scope="module")
def fx():
    return load.load_fx_rates()


@pytest.fixture(scope="module")
def rows(fx):
    translated_rows, _ = translate_all()
    eliminated_rows, _ = eliminate_intercompany(translated_rows, fx)
    return eliminated_rows


@pytest.fixture(scope="module")
def result():
    return aggregate()


def test_consolidated_tb_sums_and_keeps_every_contributing_row(rows):
    tb = consolidated_tb(rows)
    cash_rows = [r for r in rows if r["group_code"] == "1100"]  # US cash + UK's two bank accounts
    assert tb["1100"]["amount"] == sum(r["amount"] for r in cash_rows)
    assert len(tb["1100"]["lineage"]) == len(cash_rows)


def test_intercompany_income_fully_eliminated(result):
    assert abs(result["tb"]["4200"]["amount"]) < Decimal("1e-9")


def test_india_profit_nci_share(result, fx):
    h2_rate = rate(fx, "GBP", "INR", "h2_average")
    expected_india_profit = Decimal("32800000.00") / h2_rate
    assert abs(result["profit_nci"] - Decimal("0.20") * expected_india_profit) < Decimal("1e-6")


def test_profit_owners_is_group_profit_less_nci_share(result):
    assert result["profit_owners"] == result["group_profit"] - result["profit_nci"]


def test_nci_closing_rolls_opening_plus_acquisition_plus_profit_share(result):
    acq = acquisition_accounting()
    opening_nci = next(Decimal(r["amount_gbp"]) for r in load.load_prior_year_group()
                        if r["group_account"] == "3400")
    assert result["nci_closing"] == opening_nci + acq["nci_at_acquisition"] + result["profit_nci"]


def test_goodwill_matches_acquisition_stage(result):
    assert result["goodwill_closing"] == acquisition_accounting()["goodwill_at_acquisition"]


def test_balance_sheet_balances_by_construction(result):
    assert abs(result["total_assets"] - result["total_liabilities"] - result["total_equity"]) < Decimal("1e-6")


def test_group_revenue_is_positive(result):
    assert result["group_revenue"] > 0
