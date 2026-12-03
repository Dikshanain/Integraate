import csv
import json
from decimal import Decimal

import pytest

from src import write_output
from src.aggregate import aggregate
from src.finalize import control_figures as compute_control_figures


@pytest.fixture(scope="module", autouse=True)
def run_pipeline(tmp_path_factory):
    # Stage 11's narration calls hit a real, rate-limited network service - never exercise them
    # from the test suite, so tests stay fast, deterministic and don't burn the free-tier quota.
    original_narrate, original_narrate_rows = write_output.narrate_issues, write_output.narrate_rows
    write_output.narrate_issues = lambda payload: {}
    write_output.narrate_rows = lambda payload: {}
    write_output.OUTPUT = tmp_path_factory.mktemp("output")
    write_output.LOGS = tmp_path_factory.mktemp("logs")
    write_output.run()
    yield
    write_output.narrate_issues = original_narrate
    write_output.narrate_rows = original_narrate_rows


def _read_csv(name):
    with open(write_output.OUTPUT / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _read_json(name):
    with open(write_output.OUTPUT / name, encoding="utf-8") as f:
        return json.load(f)


def test_every_pipeline_stage_is_logged_as_passed():
    log_files = list(write_output.LOGS.glob("run_*.log"))
    assert len(log_files) == 1
    text = log_files[0].read_text(encoding="utf-8")
    for label in ("Consolidated trial balance built", "Financial statements assembled",
                  "Issues validated and finalized", "Issue narration complete",
                  "Row-level AI explanations generated", "Output files written"):
        assert f"PASS: {label}" in text


def test_a_failed_stage_is_logged_before_the_exception_propagates(tmp_path, monkeypatch):
    write_output.LOGS = tmp_path
    monkeypatch.setattr(write_output, "aggregate", lambda: (_ for _ in ()).throw(ValueError("boom")))
    with pytest.raises(ValueError):
        write_output.run()
    log_files = list(tmp_path.glob("run_*.log"))
    assert len(log_files) == 1
    assert "FAILED: boom" in log_files[0].read_text(encoding="utf-8")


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


def test_consolidated_tb_and_eliminations_carry_an_ai_explanation_column_even_when_ai_is_unavailable():
    # The fixture stubs narrate_rows to {} (same soft-fail shape as a real unconfigured call) -
    # every row still gets the honest fallback text, never a blank.
    for row in _read_csv("consolidated_tb.csv"):
        assert row["ai_explanation"] == write_output.AI_UNAVAILABLE
    for row in _read_csv("eliminations.csv"):
        assert row["ai_explanation"] == write_output.AI_UNAVAILABLE


def test_issues_json_carries_an_ai_note_per_issue_even_when_ai_is_unavailable():
    issues = _read_json("issues.json")
    assert issues  # the fixture's real data always produces at least one issue
    assert all(i["ai_note"] == write_output.AI_UNAVAILABLE for i in issues)


def test_rows_payload_links_only_the_issues_tagged_for_that_exact_row():
    from src.finalize import finalize_issues
    from src.write_output import _rows_payload

    tb = aggregate()["tb"]
    group_coa = {code: {"account_name": "x"} for code in tb}
    issues = finalize_issues()
    payload = {r["group_code"]: r for r in _rows_payload(tb, group_coa, [], issues)}

    je006_descriptions = {i["description"] for i in payload["2300"]["linked_issues"]}
    assert any("JE-006" in d for d in je006_descriptions)
    # A row with no linked issue gets an empty list, not a guessed or omitted one.
    linked_codes = {c for i in issues if i["group_codes"] for c in i["group_codes"]}
    unrelated_code = next(c for c in tb if c not in linked_codes)
    assert payload[unrelated_code]["linked_issues"] == []


def test_rows_payload_gives_each_elimination_row_its_own_lineage_not_the_tb_aggregates():
    from src.finalize import finalize_issues
    from src.write_output import _rows_payload

    result = aggregate()
    tb, group_coa = result["tb"], {code: {"account_name": "x"} for code in result["tb"]}
    elim_rows = [r for r in result["rows"] if r["entity"] == "ELIM"]
    issues = finalize_issues()
    payload = _rows_payload(tb, group_coa, elim_rows, issues)

    elim_entries = [p for p in payload if p["key"].startswith("elim:")]
    assert len(elim_entries) == len(elim_rows)
    for entry, row in zip(elim_entries, elim_rows):
        assert entry["lineage"] == row["lineage"]
