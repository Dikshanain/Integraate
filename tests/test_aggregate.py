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


def test_investments_in_subsidiaries_are_eliminated_to_zero_in_the_tb(result):
    assert abs(result["tb"]["1600"]["amount"]) < Decimal("1e-6")
    assert abs(result["tb"]["1610"]["amount"]) < Decimal("1e-6")


def test_goodwill_is_posted_into_the_tb_not_just_the_result_dict(result):
    assert result["tb"]["1700"]["amount"] == result["goodwill_closing"]
    assert result["tb"]["1700"]["lineage"] == acquisition_accounting()["lineage"]


def test_nci_posted_in_tb_is_the_full_closing_balance(result):
    # Unlike retained earnings (below), NCI's movement isn't independently visible elsewhere
    # in the TB, so the full closing figure is posted directly rather than just the opening.
    assert abs(-result["tb"]["3400"]["amount"] - result["nci_closing"]) < Decimal("1e-6")


def test_translation_reserve_posted_in_tb_is_the_full_closing_balance(result):
    assert abs(-result["tb"]["3300"]["amount"] - result["translation_reserve_closing"]) < Decimal("1e-6")


def test_retained_earnings_posted_in_tb_is_opening_only_not_closing(result):
    # This year's profit is never swept into 3100/3200/3300/3400 - it stays visible in its own
    # revenue/expense rows, so a reader can reconcile opening + visible P&L to the closing
    # balance sheet figure themselves, instead of it being silently folded into the plug.
    opening_re = result["opening_equity"]["3200"]
    assert abs(-result["tb"]["3200"]["amount"] - opening_re) < Decimal("1e-6")
    reconciled = -result["tb"]["3200"]["amount"] + result["profit_owners"]
    assert abs(reconciled - result["retained_earnings_closing"]) < Decimal("1e-6")


def test_share_capital_posted_in_tb_matches_closing_since_no_capital_was_issued(result):
    assert abs(-result["tb"]["3100"]["amount"] - result["share_capital_closing"]) < Decimal("1e-6")


def test_rows_exposes_every_elim_entry_for_eliminations_csv(result):
    elim_codes = {r["group_code"] for r in result["rows"] if r["entity"] == "ELIM"}
    assert {"1250", "2150", "4200", "6300", "7300"} <= elim_codes  # intercompany (Stage 7)
    assert {"1600", "1610", "1700", "3100", "3200", "3300", "3400"} <= elim_codes  # acquisition (Stage 8)
    assert consolidated_tb(result["rows"]) == result["tb"]  # the single source of truth for both outputs


def test_raises_a_clear_error_when_prior_year_group_csv_is_missing_an_equity_code(monkeypatch):
    monkeypatch.setattr(load, "load_prior_year_group", lambda: [{"group_account": "3100", "amount_gbp": "0"}])
    with pytest.raises(ValueError, match=r"prior_year_group\.csv.*3200.*3300.*3400"):
        aggregate()
