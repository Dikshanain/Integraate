"""Stage 4: consolidation scope per entity. US and UK's trial balances are already FY2024
only, so they need no adjustment. India was acquired 1 July 2024: its balance sheet (a
point-in-time position) is taken as given at 31 Dec, but its P&L (a period flow) must be
restricted to the post-acquisition months, so pre-acquisition trading is excluded.
"""
from decimal import Decimal

from . import load
from .normalize import normalize_all
from .post_adjustments import post_adjustments

POST_ACQUISITION_MONTHS = {"2024-07", "2024-08", "2024-09", "2024-10", "2024-11", "2024-12"}


def _in_pl_post_acquisition(map_in):
    # Sum each group account's Jul-Dec monthly rows, keeping every contributing row as lineage
    # (several monthly rows can roll up into one group-level total).
    post_rows = [(i, r) for i, r in enumerate(load.load_in_pl_monthly()) if r["month"] in POST_ACQUISITION_MONTHS]
    unmapped = sorted({r["ledger_code"] for _, r in post_rows if r["ledger_code"] not in map_in})
    if unmapped:
        raise ValueError(f"in_pl_monthly.csv: ledger_code(s) not found in map_in.csv: {', '.join(unmapped)}")

    groups = {}
    for i, r in post_rows:
        code = map_in[r["ledger_code"]]
        amount = Decimal(r["amount"]) if r["dr_cr"] == "Dr" else -Decimal(r["amount"])
        bucket = groups.setdefault(code, {"amount": Decimal("0"), "lineage": []})
        bucket["amount"] += amount
        bucket["lineage"].append({"file": "in_pl_monthly.csv", "row": i + 2})
    return groups


def scoped_rows():
    """normalize_all()'s rows, with India's full-year P&L rows replaced by the post-acquisition-only
    total, plus every posted adjustment (already dated within scope, so added as-is)."""
    group_coa, map_in = load.load_group_coa(), load.load_map_in()
    post_totals = _in_pl_post_acquisition(map_in)
    # Drop India's full-year P&L rows (they include pre-acquisition trading); its balance-sheet
    # rows pass through untouched since a closing position needs no period restriction.
    rows = [r for r in normalize_all()
            if not (r["entity"] == "IN" and group_coa[r["group_code"]]["statement"] == "PL")]
    rows += [
        {"entity": "IN", "group_code": code, "amount": bucket["amount"], "lineage": bucket["lineage"]}
        for code, bucket in post_totals.items()
    ]
    posted_lines, _ = post_adjustments()
    return rows + posted_lines
