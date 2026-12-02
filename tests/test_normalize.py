from decimal import Decimal

import pytest

from src import load, normalize


@pytest.fixture(scope="module")
def rows():
    return normalize.normalize_all()


def test_uk_deferred_income_override_applied(rows):
    row = next(r for r in rows if r["entity"] == "UK" and r["lineage"][0]["row"] == 12)
    assert row["group_code"] == "2300"
    assert row["amount"] == Decimal("-180000.00")


def test_entity_totals_unchanged_after_mapping(rows):
    for entity in ("US", "UK", "IN"):
        assert sum(r["amount"] for r in rows if r["entity"] == entity) == 0


def test_every_group_code_exists_in_coa(rows):
    coa = load.load_group_coa()
    assert {r["group_code"] for r in rows} <= set(coa)


def test_row_counts_preserved_per_entity(rows):
    assert sum(r["entity"] == "US" for r in rows) == len(load.load_tb_us())
    assert sum(r["entity"] == "UK" for r in rows) == len(load.load_tb_uk())
    assert sum(r["entity"] == "IN" for r in rows) == len(load.load_tb_in())
