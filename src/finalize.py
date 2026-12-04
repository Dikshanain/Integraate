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
from .aggregate import aggregate
from .post_adjustments import _group_code, post_adjustments
from .translate import rate, translate_all
from .validate import CONTROL_ACCOUNTS, run_checks

TOLERANCE = Decimal("1e-6")

# No policy-stated threshold (see DECISIONS.md) - a one-year translation-reserve movement this
# large relative to total assets is implausible FX noise for two modest foreign subsidiaries,
# and far more likely a missing/broken entity feed that the plug (aggregate.py's
# translation_reserve_closing, defined to force the balance sheet to balance) absorbed silently.
TRANSLATION_RESERVE_MATERIALITY = Decimal("0.05")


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


def check_translation_reserve_movement(result):
    """The plug absorbs ANY upstream arithmetic error, not just real FX effects, and still
    reports a "balanced" sheet - so flag it, rather than silently trust it, when it's implausibly
    large for what it's supposed to represent. Returns an issue dict, or None if plausible."""
    movement, assets = result["translation_reserve_movement"], result["total_assets"]
    limit = TRANSLATION_RESERVE_MATERIALITY * abs(assets)
    if abs(movement) <= limit:
        return None
    return {
        "file": "control_figures", "line": None, "amount": float(movement),
        "description": f"translation_reserve_movement ({movement:.2f}) exceeds "
                        f"{TRANSLATION_RESERVE_MATERIALITY:.0%} of total_assets ({assets:.2f}) - implausible "
                        "for FX translation noise alone, likely an upstream data problem the plug absorbed",
        "action": "flagged", "group_codes": ["3300"],
    }


def journal_counts():
    _, dispositions = post_adjustments()
    counts = {"posted": 0, "rejected": 0, "held": 0}
    for d in dispositions:
        counts[d["status"]] += 1
    return counts


def _journal_group_codes(entry, map_uk, map_in):
    """Every group_code this journal entry's lines touch - skips a line whose account doesn't
    map to anything (that's exactly why it's unmapped), never guesses one."""
    codes = set()
    for l in entry["lines"]:
        try:
            codes.add(_group_code(entry["entity"], l["account"], map_uk, map_in))
        except KeyError:
            pass
    return sorted(codes) or None


def finalize_issues():
    """Stage 1 flags every suspect journal the same way ("flagged"); fill in what Stage 3
    actually did with it (posted/rejected/held), and add the stages' own honest-null notes.
    Each issue is also tagged with the group_code(s) it affects, wherever the code already
    knows that for certain (never guessed from text) - this is what lets Agent 2's per-row
    explanations say *why* a row looks the way it does without the AI inventing the connection
    itself (see DECISIONS.md).
    """
    map_uk, map_in = load.load_map_uk(), load.load_map_in()
    entries_by_id = {e["id"]: e for e in load.load_adjustments()}

    issues = run_checks()
    by_id = {d["id"]: d["status"] for d in post_adjustments()[1]}
    for issue in issues:
        if issue["line"] in by_id:
            issue["action"] = by_id[issue["line"]]
        if issue["file"] == "adjustments.json" and issue["line"] in entries_by_id:
            issue["group_codes"] = _journal_group_codes(entries_by_id[issue["line"]], map_uk, map_in)
        elif issue["file"] == "subledger_controls.csv":
            entity, kind = issue["line"].split("-")
            issue["group_codes"] = [_group_code(entity, CONTROL_ACCOUNTS[entity][kind], map_uk, map_in)]

    notes = translate_all()[1]
    issues += [{"file": "tb_uk.csv", "line": None, "amount": None, "description": n["text"],
                "action": "assumed", "group_codes": [n["group_code"]] if n["group_code"] else None}
               for n in notes]
    issues.append({
        "file": "acquisition_note.md", "line": None, "amount": None,
        "description": "UK's goodwill and at-acquisition equity split cannot be determined: "
                        "acquisition_note.md covers only India's 2024 acquisition, not UK's 2016 purchase. "
                        "UK's investment account and local equity are eliminated to zero without recognizing "
                        "a UK goodwill figure; any resulting difference is carried in the translation reserve "
                        "alongside genuine FX effects, not reported as goodwill.",
        "action": "assumed",
        "group_codes": ["1700", "3300"],
    })
    movement_issue = check_translation_reserve_movement(aggregate())
    if movement_issue:
        issues.append(movement_issue)
    for issue in issues:
        issue.setdefault("group_codes", None)
    return issues


def control_figures(result):
    sgd_note = next((n["text"] for n in translate_all()[1] if "SGD" in n["text"]), None)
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
