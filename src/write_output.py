"""Stage 12: run the full pipeline once and write every required file to /output. Amounts are
rounded to 2dp only here - every earlier stage keeps full Decimal precision.
"""
import csv
import json
from decimal import Decimal
from pathlib import Path

from . import load
from .aggregate import aggregate
from .finalize import control_figures, finalize_issues
from .llm import narrate_issues, narrate_rows
from .statements import balance_sheet, changes_in_equity, profit_and_loss

OUTPUT = Path(__file__).resolve().parent.parent / "output"
AI_UNAVAILABLE = "AI explanation unavailable"

# These two codes show their opening balance, not closing - this year's movement already
# appears in the TB's own P&L rows (see DECISIONS.md #8), so it isn't shown a second time here.
OPENING_BALANCE_CODES = {"3100", "3200"}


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


def _linked_issues(group_code, issues):
    return [{"description": i["description"], "action": i["action"]} for i in issues
            if i["group_codes"] and group_code in i["group_codes"]]


def _rows_payload(tb, group_coa, elim_rows, issues):
    """One entry per TB row plus one per elimination entry, carrying only code-verified facts
    for Agent 2 to phrase - the amount and lineage already written to consolidated_tb.csv /
    eliminations.csv, plus any issue already tied to that exact group_code (see finalize.py's
    group_codes tagging). Nothing here is the model's to derive or judge. Keyed "tb:<code>" /
    "elim:<index>" so each explanation lands back on the exact row it describes - an elimination
    row shares a group_code with its TB total but has its own lineage, so it needs its own entry
    rather than reusing the TB row's explanation.
    """
    payload = [
        {"key": f"tb:{code}", "group_code": code, "account_name": group_coa[code]["account_name"],
         "amount_gbp": float(bucket["amount"].quantize(Decimal("0.01"))) + 0.0,
         "lineage": bucket["lineage"], "linked_issues": _linked_issues(code, issues)}
        for code, bucket in sorted(tb.items())
    ]
    payload += [
        {"key": f"elim:{idx}", "group_code": r["group_code"], "account_name": group_coa[r["group_code"]]["account_name"],
         "amount_gbp": float(r["amount"].quantize(Decimal("0.01"))) + 0.0,
         "lineage": r["lineage"], "linked_issues": _linked_issues(r["group_code"], issues)}
        for idx, r in enumerate(elim_rows)
    ]
    return payload


def _issues_payload(issues):
    """One entry per issue, keyed "issue:<index>" - issue["line"] alone isn't a safe key since
    the same journal entry can carry several distinct issues (e.g. JE-006 is both unbalanced and
    has an inert-memo flag)."""
    return [{"key": f"issue:{idx}", "file": i["file"], "line": i["line"], "amount": i["amount"],
             "description": i["description"], "action": i["action"]}
            for idx, i in enumerate(issues)]


def write_consolidated_tb(tb, group_coa, explanations):
    with open(OUTPUT / "consolidated_tb.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group_code", "account_name", "amount_gbp", "source_rows", "ai_explanation"])
        for code, bucket in sorted(tb.items()):
            name = group_coa[code]["account_name"]
            if code in OPENING_BALANCE_CODES:
                name += " (opening balance - this year's movement is in the P&L rows, not yet closed in)"
            w.writerow([code, name, bucket["amount"].quantize(Decimal("0.01")) + 0, _refs(bucket["lineage"]),
                        explanations.get(f"tb:{code}", AI_UNAVAILABLE)])


def write_eliminations(elim_rows, explanations):
    with open(OUTPUT / "eliminations.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group_code", "amount_gbp", "source_rows", "ai_explanation"])
        for idx, r in enumerate(elim_rows):
            w.writerow([r["group_code"], r["amount"].quantize(Decimal("0.01")) + 0, _refs(r["lineage"]),
                        explanations.get(f"elim:{idx}", AI_UNAVAILABLE)])


def run(on_progress=lambda label: None):
    """on_progress is called with a short label after each real checkpoint below - used by the
    UI (frontend/server.py) to show live progress. The CLI (main.py) ignores it.
    """
    OUTPUT.mkdir(exist_ok=True)
    group_coa = load.load_group_coa()
    result = aggregate()
    on_progress("Consolidated trial balance built")
    bs, pl, coe = balance_sheet(), profit_and_loss(), changes_in_equity()
    on_progress("Financial statements assembled")
    issues = finalize_issues()
    on_progress("Issues validated and finalized")

    issue_notes = narrate_issues(_issues_payload(issues))
    for idx, issue in enumerate(issues):
        issue["ai_note"] = issue_notes.get(f"issue:{idx}", AI_UNAVAILABLE)
    on_progress("Issue narration complete")

    elim_rows = [r for r in result["rows"] if r["entity"] == "ELIM"]
    explanations = narrate_rows(_rows_payload(result["tb"], group_coa, elim_rows, issues))
    on_progress("Row-level AI explanations generated")

    write_consolidated_tb(result["tb"], group_coa, explanations)
    write_eliminations(elim_rows, explanations)
    _write_json("balance_sheet.json", bs)
    _write_json("profit_and_loss.json", pl)
    _write_json("changes_in_equity.json", coe)
    _write_json("issues.json", issues)
    _write_json("control_figures_dn.json", control_figures(result))
    on_progress("Output files written")
    print(f"Wrote all required outputs to {OUTPUT}")
