"""Stage 2: map each entity's local accounts to group account codes, carrying lineage.

Amount convention: a signed "debit" value (positive = debit-side), which is how all three
raw sources naturally express a balance once dr_cr/sign is applied, so entity totals stay
zero after mapping with no extra sign logic needed.
"""
from decimal import Decimal

from . import load

# Stage 0 build-time review override: map_uk.csv wrongly sends local 2310 "Deferred income"
# to group 4100 (Revenue); group_coa.csv shows 2300 is the liability "Deferred income".
UK_OVERRIDES = {"2310": "2300"}


def normalize_us(tb_us):
    return [
        {"entity": "US", "group_code": r["account_code"],
         "amount": Decimal(r["debit"]) - Decimal(r["credit"]),
         "lineage": [{"file": "tb_us.csv", "row": i + 2}]}
        for i, r in enumerate(tb_us)
    ]


def normalize_uk(tb_uk, map_uk):
    unmapped = sorted({r["nominal_code"] for r in tb_uk
                        if r["nominal_code"] not in UK_OVERRIDES and r["nominal_code"] not in map_uk})
    if unmapped:
        raise ValueError(f"tb_uk.csv: nominal_code(s) not found in map_uk.csv: {', '.join(unmapped)}")
    return [
        {"entity": "UK", "group_code": UK_OVERRIDES.get(r["nominal_code"], map_uk[r["nominal_code"]]),
         "amount": Decimal(r["balance"]),
         "lineage": [{"file": "tb_uk.csv", "row": i + 2}]}
        for i, r in enumerate(tb_uk)
    ]


def normalize_in(tb_in, map_in):
    unmapped = sorted({r["ledger_code"] for r in tb_in if r["ledger_code"] not in map_in})
    if unmapped:
        raise ValueError(f"tb_in.csv: ledger_code(s) not found in map_in.csv: {', '.join(unmapped)}")
    return [
        {"entity": "IN", "group_code": map_in[r["ledger_code"]],
         "amount": Decimal(r["amount"]) if r["dr_cr"] == "Dr" else -Decimal(r["amount"]),
         "lineage": [{"file": "tb_in.csv", "row": i + 2}]}
        for i, r in enumerate(tb_in)
    ]


def normalize_all():
    return (
        normalize_us(load.load_tb_us())
        + normalize_uk(load.load_tb_uk(), load.load_map_uk())
        + normalize_in(load.load_tb_in(), load.load_map_in())
    )
