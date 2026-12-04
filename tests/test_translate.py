from decimal import Decimal

import pytest

from src import load
from src.translate import rate, translate_all, translate_entities, retranslate_uk_monetary_items
from src.scope import scoped_rows


@pytest.fixture(scope="module")
def fx():
    return load.load_fx_rates()


@pytest.fixture(scope="module")
def group_coa():
    return load.load_group_coa()


def test_gbp_inr_bridges_through_usd(fx):
    assert rate(fx, "GBP", "INR", "closing") == Decimal("1.2530") * Decimal("85.62")


def test_gbp_sgd_closing_unavailable(fx):
    assert rate(fx, "GBP", "SGD", "closing") is None


def test_us_cash_translated_at_closing_rate(group_coa, fx):
    rows = translate_entities(scoped_rows(), group_coa, fx)
    cash = next(r for r in rows if r["entity"] == "US" and r["group_code"] == "1100")
    assert cash["amount"] == Decimal("4875000.00") / Decimal("1.2530")


def test_us_revenue_translated_at_fy_average(group_coa, fx):
    rows = translate_entities(scoped_rows(), group_coa, fx)
    revenue = next(r for r in rows if r["entity"] == "US" and r["group_code"] == "4100")
    assert revenue["amount"] == Decimal("-18400000.00") / Decimal("1.2780")


def test_us_share_capital_translated_at_closing_rate(group_coa, fx):
    rows = translate_entities(scoped_rows(), group_coa, fx)
    capital = next(r for r in rows if r["entity"] == "US" and r["group_code"] == "3100")
    assert capital["amount"] == Decimal("-2000000.00") / Decimal("1.2530")


def test_india_equity_translated_at_closing_rate(group_coa, fx):
    rows = translate_entities(scoped_rows(), group_coa, fx)
    capital = next(r for r in rows if r["entity"] == "IN" and r["group_code"] == "3100")
    expected_rate = Decimal("1.2530") * Decimal("85.62")
    assert capital["amount"] == Decimal("-250000000.00") / expected_rate


def test_india_pl_translated_at_h2_average(group_coa, fx):
    rows = translate_entities(scoped_rows(), group_coa, fx)
    revenue = next(r for r in rows if r["entity"] == "IN" and r["group_code"] == "4100")
    expected_rate = Decimal("1.2840") * Decimal("83.95")
    assert revenue["amount"] == Decimal("-437000000.00") / expected_rate


def test_uk_rows_pass_through_unscaled(group_coa, fx):
    rows = translate_entities(scoped_rows(), group_coa, fx)
    uk_before = [r for r in scoped_rows() if r["entity"] == "UK"]
    uk_after = [r for r in rows if r["entity"] == "UK"]
    assert uk_before == uk_after


def test_uk_usd_payable_retranslated_at_closing_and_differenced_to_7300(fx):
    adjustments, _ = retranslate_uk_monetary_items(fx)
    expected_diff = (Decimal("-629840.00") / Decimal("1.2530")) - Decimal("-490707.72")
    payable_adj = next(a for a in adjustments if a["group_code"] == "2150")
    fx_adj = next(a for a in adjustments if a["group_code"] == "7300")
    assert payable_adj["amount"] == expected_diff
    assert fx_adj["amount"] == -expected_diff


def test_uk_sgd_bank_left_unadjusted_with_a_note(fx):
    adjustments, notes = retranslate_uk_monetary_items(fx)
    assert not [a for a in adjustments if a["group_code"] == "1100" and a["lineage"][0]["row"] == 3]
    sgd_note = next(n for n in notes if "SGD" in n["text"])
    assert sgd_note["group_code"]  # the real group_code this note affects, not left unresolved


def test_only_two_uk_monetary_items_need_retranslation(fx):
    adjustments, _ = retranslate_uk_monetary_items(fx)
    assert len(adjustments) == 2
    assert sum(a["amount"] for a in adjustments) == 0


def test_raises_a_clear_error_when_map_uk_csv_is_missing_a_monetary_item_code(monkeypatch, fx):
    monkeypatch.setattr(load, "load_map_uk", lambda: {})
    with pytest.raises(ValueError, match="map_uk.csv"):
        retranslate_uk_monetary_items(fx)


def test_translate_entities_raises_a_clear_error_when_a_required_fx_rate_is_missing(group_coa):
    rows = [{"entity": "US", "group_code": "4100", "amount": Decimal("-100.00"),
              "lineage": [{"file": "tb_us.csv", "row": 2}]}]
    with pytest.raises(ValueError, match="GBP/USD average"):
        translate_entities(rows, group_coa, [])  # no fx rates at all
