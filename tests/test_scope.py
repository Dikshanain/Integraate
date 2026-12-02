from decimal import Decimal

import pytest

from src import load
from src.normalize import normalize_all
from src.post_adjustments import post_adjustments
from src.scope import scoped_rows


@pytest.fixture(scope="module")
def rows():
    return scoped_rows()


def _in_amount(rows, group_code):
    return sum(r["amount"] for r in rows if r["entity"] == "IN" and r["group_code"] == group_code)


def test_india_revenue_restricted_to_post_acquisition(rows):
    assert _in_amount(rows, "4100") == Decimal("-437000000.00")


def test_india_post_acquisition_profit_includes_posted_adjustments(rows):
    # 42m from the monthly P&L, less 9.2m of posted December accruals/depreciation (JE-012,
    # 013, 018, 020); JE-015 just reclassifies COGS/OTH so it nets to zero.
    pl_codes = ["4100", "5100", "6100", "6200", "6400", "6500", "7100", "8100"]
    assert -sum(_in_amount(rows, c) for c in pl_codes) == Decimal("32800000.00")


def test_india_balance_sheet_unaffected(rows):
    assert _in_amount(rows, "1200") == Decimal(next(
        r["amount"] for r in load.load_tb_in() if r["ledger_code"] == "IN-AR"
    ))


def test_india_row_count_includes_posted_adjustment_lines(rows):
    posted_lines, _ = post_adjustments()
    in_posted = sum(r["entity"] == "IN" for r in posted_lines)
    assert sum(r["entity"] == "IN" for r in rows) == len(load.load_tb_in()) + in_posted


def test_us_and_uk_rows_are_normalized_plus_posted_adjustments(rows):
    posted_lines, _ = post_adjustments()
    expected = ([r for r in normalize_all() if r["entity"] != "IN"]
                + [r for r in posted_lines if r["entity"] != "IN"])
    assert [r for r in rows if r["entity"] != "IN"] == expected
