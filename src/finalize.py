"""Stage 10: validate & recompute independently, then finalize issues.json and the
control_figures. Two cross-checks below exist purely to catch arithmetic bugs before output:
goodwill re-derived in a different order of operations, and the balance sheet re-summed.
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


def recheck_balance_sheet_balances(result):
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
