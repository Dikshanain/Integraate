from decimal import Decimal

import pytest

from src.aggregate import aggregate
from src.statements import balance_sheet, changes_in_equity, profit_and_loss


@pytest.fixture(scope="module")
def result():
    return aggregate()


def test_balance_sheet_balances(result):
    bs = balance_sheet()
    assert sum(bs["assets"].values()) == pytest.approx(bs["total_assets"])
    assert sum(bs["liabilities"].values()) == pytest.approx(bs["total_liabilities"])
    assert sum(bs["equity"].values()) == pytest.approx(bs["total_equity"])
    assert bs["total_assets"] == pytest.approx(bs["total_liabilities"] + bs["total_equity"])


def test_balance_sheet_shows_investment_in_subsidiary_eliminated_to_zero(result):
    bs = balance_sheet()
    assert bs["assets"]["1600"] == pytest.approx(0) and bs["assets"]["1610"] == pytest.approx(0)
    assert bs["assets"]["1700"] == pytest.approx(float(result["goodwill_closing"]))


def test_profit_and_loss_matches_aggregate_profit(result):
    pl = profit_and_loss()
    net = sum(pl["revenue"].values()) - sum(pl["expenses"].values())
    assert net == pytest.approx(float(result["group_profit"]))
    assert pl["profit_owners"] + pl["profit_nci"] == pytest.approx(pl["group_profit"])


def test_changes_in_equity_rolls_from_opening_to_closing(result):
    coe = changes_in_equity()
    assert coe["opening"]["3100"] + 0 == pytest.approx(coe["closing"]["3100"])  # no new capital issued
    expected_retained = coe["opening"]["3200"] + coe["profit_owners"]
    assert coe["closing"]["3200"] == pytest.approx(expected_retained)
    expected_reserve = coe["opening"]["3300"] + coe["translation_reserve_movement"]
    assert coe["closing"]["3300"] == pytest.approx(expected_reserve)


def test_changes_in_equity_nci_closing_matches_aggregate(result):
    coe = changes_in_equity()
    assert coe["closing"]["3400"] == pytest.approx(float(result["nci_closing"]))
