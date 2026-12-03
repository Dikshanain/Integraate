import csv
import json
from decimal import Decimal

import pytest

from src import write_output
from src.aggregate import aggregate
from src.finalize import control_figures as compute_control_figures


@pytest.fixture(scope="module", autouse=True)
def run_pipeline(tmp_path_factory):
    # Stage 11's narration call hits a real, rate-limited network service - never exercise it
    # from the test suite, so tests stay fast, deterministic and don't burn the free-tier quota.
    original_narrate = write_output.narrate_issues
    write_output.narrate_issues = lambda issues: None
    write_output.OUTPUT = tmp_path_factory.mktemp("output")
    write_output.run()
    yield
    write_output.narrate_issues = original_narrate


def _read_csv(name):
    with open(write_output.OUTPUT / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _read_json(name):
    with open(write_output.OUTPUT / name, encoding="utf-8") as f:
        return json.load(f)


def test_every_required_file_was_written():
    for name in ("consolidated_tb.csv", "balance_sheet.json", "profit_and_loss.json",
                 "changes_in_equity.json", "eliminations.csv", "issues.json", "control_figures_dn.json"):
        assert (write_output.OUTPUT / name).exists()


def test_consolidated_tb_matches_aggregate_rounded_to_2dp():
    rows = {r["group_code"]: r for r in _read_csv("consolidated_tb.csv")}
    tb = aggregate()["tb"]
    for code, bucket in tb.items():
        assert Decimal(rows[code]["amount_gbp"]) == bucket["amount"].quantize(Decimal("0.01"))
        assert rows[code]["source_rows"]  # every balance carries its source rows


def test_eliminations_csv_has_both_intercompany_and_acquisition_entries():
    codes = {r["group_code"] for r in _read_csv("eliminations.csv")}
    assert {"1250", "2150", "4200", "6300", "7300"} <= codes  # intercompany (Stage 7)
    assert {"1600", "1610", "1700", "3100", "3200", "3300", "3400"} <= codes  # acquisition (Stage 8)


def test_consolidated_tb_labels_opening_balance_codes():
    rows = {r["group_code"]: r for r in _read_csv("consolidated_tb.csv")}
    assert "opening balance" in rows["3200"]["account_name"]
    assert "opening balance" in rows["3100"]["account_name"]
    assert "opening balance" not in rows["3300"]["account_name"]  # this one shows the full closing figure


def test_control_figures_file_matches_finalize_output():
    written = _read_json("control_figures_dn.json")
    expected = compute_control_figures(aggregate())
    assert written["group_revenue"] == pytest.approx(float(expected["group_revenue"]), abs=0.01)
    assert written["sgd_bank_gbp"]["value"] is None and written["sgd_bank_gbp"]["reason"]


def test_balance_sheet_json_still_balances_after_rounding():
    bs = _read_json("balance_sheet.json")
    assert bs["total_assets"] == pytest.approx(bs["total_liabilities"] + bs["total_equity"], abs=0.02)
