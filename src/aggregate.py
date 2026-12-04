"""Stage 8: combine entities into the consolidated TB, roll forward group equity from
prior_year_group.csv, and solve for the translation reserve movement.

Group equity comes from the roll-forward (opening + this year's profit + NCI), not from
summing each entity's own local equity lines - those, and the "investment in subsidiary"
accounts, only make sense at entity level. Goodwill and NCI are computed properly (policy
§4); the translation reserve is the plug that makes the balance sheet balance, absorbing
every other FX effect (rate mismatches, acquisition-date measurement differences, and UK's
undeterminable 2016 goodwill - see DECISIONS.md) without having to decompose each by hand.
Every one of these figures is posted back into the TB as a real, lineage-carrying entry (not
left as an invisible side-calculation), so consolidated_tb.csv ties to balance_sheet.json.
"""
from decimal import Decimal

from . import load
from .acquisition import acquisition_accounting
from .eliminate import eliminate_intercompany
from .translate import translate_all

INVESTMENT_IN_SUBSIDIARY_CODES = {"1600", "1610"}
NCI_POLICY_LINEAGE = [{"file": "group_policies.md", "row": "§4 NCI share of post-acquisition profit"}]
PLUG_LINEAGE = [{"file": "group_policies.md", "row": "§2-3 BS/PL translation rate difference"}]


def consolidated_tb(rows):
    """One row per group account: amounts summed, lineage = every contributing source row."""
    totals = {}
    for r in rows:
        bucket = totals.setdefault(r["group_code"], {"amount": Decimal("0"), "lineage": []})
        bucket["amount"] += r["amount"]
        bucket["lineage"] += r["lineage"]
    return totals


def acquisition_and_equity_entries(tb, acq, opening, profit_nci, translation_reserve_closing):
    """Reverse each entity's own raw local equity and both investment-in-subsidiary accounts
    (zeroed out, never netted against each other - netting UK's investment against UK's
    current equity would wrongly sweep its 8 years of real post-acquisition profit into the
    plug below), then post goodwill/NCI from India's real acquisition data, the group's real
    opening equity, NCI's profit share, and the translation reserve movement. This year's
    profit is never touched here - it stays in its own revenue/expense rows and reconciles to
    the closing retained earnings in balance_sheet.json by addition, not by direct equality.
    """
    # Lineage is left empty on these reversals - they cancel the original rows already in the
    # TB, so the trace to source data is still exactly those rows, not a duplicate citation.
    entries = [{"entity": "ELIM", "group_code": code, "amount": -tb[code]["amount"], "lineage": []}
               for code in ("1600", "1610", "3100", "3200") if code in tb]
    entries += [
        {"entity": "ELIM", "group_code": "1700", "amount": acq["goodwill_at_acquisition"], "lineage": acq["lineage"]},
        {"entity": "ELIM", "group_code": "3400", "amount": -acq["nci_at_acquisition"], "lineage": acq["lineage"]},
        {"entity": "ELIM", "group_code": "3400", "amount": -profit_nci, "lineage": NCI_POLICY_LINEAGE},
    ]
    entries += [{"entity": "ELIM", "group_code": code, "amount": -opening[code],
                 "lineage": [{"file": "prior_year_group.csv", "row": code}]}
                for code in ("3100", "3200", "3300", "3400")]
    movement = translation_reserve_closing - opening["3300"]
    entries.append({"entity": "ELIM", "group_code": "3300", "amount": -movement, "lineage": PLUG_LINEAGE})
    return entries


def aggregate():
    fx_rates, group_coa = load.load_fx_rates(), load.load_group_coa()
    translated_rows, translation_notes = translate_all()
    rows, ic_control = eliminate_intercompany(translated_rows, fx_rates)
    tb = consolidated_tb(rows)
    acq = acquisition_accounting()
    opening = {r["group_account"]: Decimal(r["amount_gbp"]) for r in load.load_prior_year_group()}
    missing = sorted({"3100", "3200", "3300", "3400"} - set(opening))
    if missing:
        raise ValueError(f"prior_year_group.csv: missing group_account(s): {', '.join(missing)}")

    # Credit-normal P&L amounts are stored negative in our convention, so profit = -(this sum).
    india_profit = -sum(r["amount"] for r in rows
                         if r["entity"] == "IN" and group_coa[r["group_code"]]["statement"] == "PL")
    group_profit = -sum(b["amount"] for code, b in tb.items() if group_coa[code]["statement"] == "PL")
    profit_nci = acq["nci_pct"] * india_profit
    profit_owners = group_profit - profit_nci

    nci_closing = opening["3400"] + acq["nci_at_acquisition"] + profit_nci
    retained_earnings_before_cta = opening["3200"] + profit_owners
    share_capital = opening["3100"]  # no new capital issued this year

    # Assets/liabilities are debit/credit-normal respectively, so our signed amounts are
    # already asset magnitudes; liabilities need negating to read as positive magnitudes.
    total_assets = acq["goodwill_at_acquisition"] + sum(
        b["amount"] for code, b in tb.items()
        if group_coa[code]["account_type"] == "Asset" and code not in INVESTMENT_IN_SUBSIDIARY_CODES
    )
    total_liabilities = -sum(b["amount"] for code, b in tb.items() if group_coa[code]["account_type"] == "Liability")

    translation_reserve_closing = (total_assets - total_liabilities
                                    - share_capital - retained_earnings_before_cta - nci_closing)
    total_equity = share_capital + retained_earnings_before_cta + nci_closing + translation_reserve_closing

    posted = acquisition_and_equity_entries(tb, acq, opening, profit_nci, translation_reserve_closing)
    final_tb = consolidated_tb(rows + posted)

    return {
        "tb": final_tb,
        "rows": rows + posted,
        "group_revenue": -sum(b["amount"] for code, b in tb.items() if group_coa[code]["account_type"] == "Revenue"),
        "group_profit": group_profit,
        "profit_owners": profit_owners,
        "profit_nci": profit_nci,
        "share_capital_closing": share_capital,
        "retained_earnings_closing": retained_earnings_before_cta,
        "translation_reserve_closing": translation_reserve_closing,
        "nci_closing": nci_closing,
        "goodwill_closing": acq["goodwill_at_acquisition"],
        "translation_reserve_movement": translation_reserve_closing - opening["3300"],
        "opening_equity": opening,
        "total_assets": total_assets,
        "total_liabilities": total_liabilities,
        "total_equity": total_equity,
        "intercompany_difference": ic_control,
        "translation_notes": translation_notes,
    }
