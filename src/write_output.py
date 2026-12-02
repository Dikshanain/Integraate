"""Stage 12: run the full pipeline once and write every required file to /output. Amounts are
rounded to 2dp only here - every earlier stage keeps full Decimal precision.
"""
import csv
import json
from decimal import Decimal
from pathlib import Path

from . import load
from .aggregate import aggregate
from .eliminate import eliminate_intercompany
from .finalize import control_figures, finalize_issues
from .llm import narrate_issues
from .statements import balance_sheet, changes_in_equity, profit_and_loss
from .translate import translate_all

OUTPUT = Path(__file__).resolve().parent.parent / "output"


def _round(x):
    if isinstance(x, Decimal):
        return float(x.quantize(Decimal("0.01"))) + 0.0  # +0.0 clears a -0.00 sign artifact
    if isinstance(x, float):
        return round(x, 2) + 0.0
    if isinstance(x, dict):
        return {k: _round(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_round(v) for v in x]
    return x


def _write_json(name, data):
    (OUTPUT / name).write_text(json.dumps(_round(data), indent=2))


def _refs(lineage):
    return "; ".join(f"{r['file']}:{r['row']}" for r in lineage)


def write_consolidated_tb(tb, group_coa):
    with open(OUTPUT / "consolidated_tb.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group_code", "account_name", "amount_gbp", "source_rows"])
        for code, bucket in sorted(tb.items()):
            w.writerow([code, group_coa[code]["account_name"],
                        bucket["amount"].quantize(Decimal("0.01")) + 0, _refs(bucket["lineage"])])


def write_eliminations(rows):
    with open(OUTPUT / "eliminations.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group_code", "amount_gbp", "source_rows"])
        for r in rows:
            if r["entity"] == "ELIM":
                w.writerow([r["group_code"], r["amount"].quantize(Decimal("0.01")) + 0, _refs(r["lineage"])])


def run():
    OUTPUT.mkdir(exist_ok=True)
    group_coa = load.load_group_coa()
    result = aggregate()
    translated_rows, _ = translate_all()
    eliminated_rows, _ = eliminate_intercompany(translated_rows, load.load_fx_rates())
    issues = finalize_issues()
    narrate_issues(issues)  # advisory only, logged to /transcripts - never changes issues.json

    write_consolidated_tb(result["tb"], group_coa)
    write_eliminations(eliminated_rows)
    _write_json("balance_sheet.json", balance_sheet())
    _write_json("profit_and_loss.json", profit_and_loss())
    _write_json("changes_in_equity.json", changes_in_equity())
    _write_json("issues.json", issues)
    _write_json("control_figures_dn.json", control_figures(result))
    print(f"Wrote all required outputs to {OUTPUT}")
