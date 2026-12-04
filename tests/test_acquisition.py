from decimal import Decimal

import pytest

from src import load
from src.acquisition import acquisition_accounting, CONSIDERATION_INR, NET_ASSETS_AT_COMPLETION_INR
from src.translate import rate


@pytest.fixture(scope="module")
def result():
    return acquisition_accounting()


def test_ownership_pct_read_from_entities_csv():
    ownership = next(e["ownership_pct"] for e in load.load_entities() if e["entity_id"] == "IN")
    assert ownership == "80"


def test_goodwill_before_translation_is_147_6m_inr():
    assert CONSIDERATION_INR - NET_ASSETS_AT_COMPLETION_INR * Decimal("0.80") == Decimal("147600000.00")


def test_nci_before_translation_is_135_6m_inr():
    assert NET_ASSETS_AT_COMPLETION_INR * Decimal("0.20") == Decimal("135600000.00")


def test_nci_pct_is_the_complement_of_ownership(result):
    assert result["nci_pct"] == Decimal("0.20")


def test_goodwill_and_nci_translated_at_closing_rate(result):
    closing_rate = rate(load.load_fx_rates(), "GBP", "INR", "closing")
    assert result["goodwill_at_acquisition"] == Decimal("147600000.00") / closing_rate
    assert result["nci_at_acquisition"] == Decimal("135600000.00") / closing_rate


def test_raises_a_clear_error_when_entities_csv_has_no_india_row(monkeypatch):
    monkeypatch.setattr(load, "load_entities", lambda: [])
    with pytest.raises(ValueError, match="entities.csv"):
        acquisition_accounting()


def test_raises_a_clear_error_when_fx_rates_csv_cannot_bridge_gbp_inr(monkeypatch):
    monkeypatch.setattr(load, "load_fx_rates", lambda: [])
    with pytest.raises(ValueError, match="fx_rates.csv"):
        acquisition_accounting()
