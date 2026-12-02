"""Stage 9: assemble balance_sheet.json, profit_and_loss.json and changes_in_equity.json
from the consolidated TB (Stage 8), using group_coa.csv's account_type tags. Amounts are
flipped from the internal signed-debit convention to natural positive magnitudes.
"""
from . import load
from .aggregate import aggregate, INVESTMENT_IN_SUBSIDIARY_CODES


def _lines(tb, group_coa, account_type, sign=1, exclude=frozenset()):
    return {code: float(sign * b["amount"]) for code, b in tb.items()
            if group_coa[code]["account_type"] == account_type and code not in exclude}


def _equity(r):
    return {
        "3100": float(r["share_capital_closing"]),
        "3200": float(r["retained_earnings_closing"]),
        "3300": float(r["translation_reserve_closing"]),
        "3400": float(r["nci_closing"]),
    }


def balance_sheet():
    r = aggregate()
    group_coa = load.load_group_coa()
    assets = _lines(r["tb"], group_coa, "Asset", exclude=INVESTMENT_IN_SUBSIDIARY_CODES)
    assets["1700"] = float(r["goodwill_closing"])  # not in the TB; computed in Stage 6
    return {
        "assets": assets,
        "liabilities": _lines(r["tb"], group_coa, "Liability", sign=-1),
        "equity": _equity(r),
        "total_assets": float(r["total_assets"]),
        "total_liabilities": float(r["total_liabilities"]),
        "total_equity": float(r["total_equity"]),
    }


def profit_and_loss():
    r = aggregate()
    group_coa = load.load_group_coa()
    return {
        "revenue": _lines(r["tb"], group_coa, "Revenue", sign=-1),
        "expenses": _lines(r["tb"], group_coa, "Expense"),
        "group_profit": float(r["group_profit"]),
        "profit_owners": float(r["profit_owners"]),
        "profit_nci": float(r["profit_nci"]),
    }


def changes_in_equity():
    r = aggregate()
    opening = r["opening_equity"]
    return {
        "opening": {code: float(opening[code]) for code in ("3100", "3200", "3300", "3400")},
        "profit_owners": float(r["profit_owners"]),
        "profit_nci": float(r["profit_nci"]),
        "translation_reserve_movement": float(r["translation_reserve_movement"]),
        "closing": _equity(r),
    }
