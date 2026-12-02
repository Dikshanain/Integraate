from decimal import Decimal

import pytest

from src import load
from src.scope import scoped_rows


@pytest.fixture(scope="module")
def rows():
    return scoped_rows()


def _in_amount(rows, group_code):
    return sum(r["amount"] for r in rows if r["entity"] == "IN" and r["group_code"] == group_code)


def test_india_revenue_restricted_to_post_acquisition(rows):
    assert _in_amount(rows, "4100") == Decimal("-437000000.00")


def test_india_post_acquisition_profit_is_42m(rows):
    pl_codes = ["4100", "5100", "6100", "6200", "6400", "6500", "7100", "8100"]
    assert -sum(_in_amount(rows, c) for c in pl_codes) == Decimal("42000000.00")


def test_india_balance_sheet_unaffected(rows):
    assert _in_amount(rows, "1200") == Decimal(next(
        r["amount"] for r in load.load_tb_in() if r["ledger_code"] == "IN-AR"
    ))


def test_india_row_count_unchanged(rows):
    assert sum(r["entity"] == "IN" for r in rows) == len(load.load_tb_in())


def test_us_and_uk_untouched(rows):
    from src.normalize import normalize_all
    full = normalize_all()
    assert [r for r in rows if r["entity"] != "IN"] == [r for r in full if r["entity"] != "IN"]
