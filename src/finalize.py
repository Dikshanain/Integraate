"""Stage 10: validate & recompute independently, then finalize issues.json and the
control_figures. Only `recheck_goodwill` is a genuine independent check (a different order of
operations that could catch a real arithmetic bug); `recheck_balance_sheet_construction` is a
tautology, not a check - `translation_reserve_closing` in aggregate.py is defined as exactly
`assets - liabilities - equity`, so this is guaranteed to hold by algebra regardless of whether
upstream figures (goodwill, NCI) are right. Kept only as a sanity check that the construction
itself hasn't been broken by a code change, not as evidence the numbers are correct.
"""
from decimal import Decimal

from . import load
from .acquisition import CONSIDERATION_INR, NET_ASSETS_AT_COMPLETION_INR, acquisition_accounting
from .post_adjustments import post_adjustments
from .translate import rate, translate_all
from .validate import run_checks

TOLERANCE = Decimal("1e-6")


def recheck_goodwill(result):
    """Translate consideration and net assets to GBP separately, then subtract - the reverse
    order of operations from acquisition.py's subtract-then-translate."""
    closing_rate = rate(load.load_fx_rates(), "GBP", "INR", "closing")
    ownership = 1 - acquisition_accounting()["nci_pct"]
    alt = CONSIDERATION_INR / closing_rate - (NET_ASSETS_AT_COMPLETION_INR / closing_rate) * ownership
    return abs(alt - result["goodwill_closing"]) < TOLERANCE


def recheck_balance_sheet_construction(result):
    """Tautological by definition (see module docstring) - not proof the numbers are correct."""
    return abs(result["total_assets"] - result["total_liabilities"] - result["total_equity"]) < TOLERANCE


def journal_counts():
    _, dispositions = post_adjustments()
    counts = {"posted": 0, "rejected": 0, "held": 0}
    for d in dispositions:
        counts[d["status"]] += 1
    return counts


def finalize_issues():
    """Stage 1 flags every suspect journal the same way ("flagged"); fill in what Stage 3
    actually did with it (posted/rejected/held), and add the stages' own honest-null notes."""
    issues = run_checks()
    by_id = {d["id"]: d["status"] for d in post_adjustments()[1]}
    for issue in issues:
        if issue["line"] in by_id:
            issue["action"] = by_id[issue["line"]]
    notes = translate_all()[1]
    issues += [{"file": "tb_uk.csv", "line": None, "amount": None, "description": n, "action": "assumed"}
               for n in notes]
    issues.append({
        "file": "acquisition_note.md", "line": None, "amount": None,
        "description": "UK's goodwill and at-acquisition equity split cannot be determined: "
                        "acquisition_note.md covers only India's 2024 acquisition, not UK's 2016 purchase. "
                        "UK's investment account and local equity are eliminated to zero without recognizing "
                        "a UK goodwill figure; any resulting difference is carried in the translation reserve "
                        "alongside genuine FX effects, not reported as goodwill.",
        "action": "assumed",
    })
    return issues


def control_figures(result):
    sgd_note = next((n for n in translate_all()[1] if "SGD" in n), None)
    return {
        "group_revenue": result["group_revenue"],
        "group_profit": result["group_profit"],
        "profit_owners": result["profit_owners"],
        "profit_nci": result["profit_nci"],
        "nci_closing": result["nci_closing"],
        "goodwill_closing": result["goodwill_closing"],
        "translation_reserve_movement": result["translation_reserve_movement"],
        "total_assets": result["total_assets"],
        "total_equity": result["total_equity"],
        "intercompany_difference": result["intercompany_difference"],
        "sgd_bank_gbp": {"value": None, "reason": sgd_note},
        "journals": journal_counts(),
    }
