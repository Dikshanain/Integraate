"""Stage 5: retranslate entity trial balances into GBP per group_policies.md §2-3.

UK's functional currency is already GBP, so UK's own lines need no FX translation - only
the foreign-currency monetary items booked inside UK's GBP books (the USD intercompany
payable, the SGD bank account) get retranslated, per policy §3.
"""
from decimal import Decimal

from . import load
from .scope import scoped_rows

ENTITY_CURRENCY = {"US": "USD", "IN": "INR"}
PL_RATE_TYPE = {"US": "average", "IN": "h2_average"}


def _direct_rate(fx_rates, base, quote, rate_type):
    return next((Decimal(r["rate"]) for r in fx_rates
                 if r["base_currency"] == base and r["quote_currency"] == quote and r["rate_type"] == rate_type),
                None)


def rate(fx_rates, base, quote, rate_type):
    """Per policy §2: bridge through USD when the pair isn't quoted directly."""
    direct = _direct_rate(fx_rates, base, quote, rate_type)
    if direct is not None:
        return direct
    leg1, leg2 = _direct_rate(fx_rates, base, "USD", rate_type), _direct_rate(fx_rates, "USD", quote, rate_type)
    return leg1 * leg2 if leg1 and leg2 else None


def translate_entities(rows, group_coa, fx_rates):
    """PL accounts use the entity's average rate; everything else (assets, liabilities, and
    equity) uses the closing rate - policy only names a rate for equity-adjacent accounting
    via §4's goodwill closing rate, so closing is applied consistently rather than guessing
    a separate "historical" rate. The group's real opening equity (prior_year_group.csv) and
    this year's translated profit are what actually build closing equity (Stage 8).
    """
    out = []
    for r in rows:
        if r["entity"] not in ENTITY_CURRENCY:
            out.append(r)
            continue
        currency = ENTITY_CURRENCY[r["entity"]]
        is_pl = group_coa[r["group_code"]]["statement"] == "PL"
        rate_type = PL_RATE_TYPE[r["entity"]] if is_pl else "closing"
        gbp_rate = rate(fx_rates, "GBP", currency, rate_type)
        if gbp_rate is None:
            raise ValueError(f"fx_rates.csv: cannot derive a GBP/{currency} {rate_type} rate, "
                              f"needed to translate {r['entity']}'s trial balance")
        out.append({**r, "local_amount": r["amount"], "rate": gbp_rate, "amount": r["amount"] / gbp_rate})
    return out


def retranslate_uk_monetary_items(fx_rates):
    """UK's own foreign-currency monetary items, retranslated at closing rate, difference to
    7300. Each pair of adjustment rows sums to zero. Returns (adjustments, notes) - notes list
    what couldn't be retranslated (missing rate), never filled in with a guess. Each note carries
    the real group_code it affects, so downstream code can link it to that row without guessing.
    """
    local_to_group = load.load_map_uk()
    adjustments, notes = [], []
    for i, r in enumerate(load.load_tb_uk()):
        currency = r["txn_currency"]
        if currency == "GBP":
            continue
        closing = rate(fx_rates, "GBP", currency, "closing")
        if not closing:
            notes.append({
                "group_code": local_to_group.get(r["nominal_code"]),
                "text": f"{r['nominal_code']} {r['description']}: no GBP/{currency} closing rate available, "
                        "left at its booked amount",
            })
            continue
        diff = (Decimal(r["txn_amount"]) / closing) - Decimal(r["balance"])
        lineage = [{"file": "tb_uk.csv", "row": i + 2}]
        if r["nominal_code"] not in local_to_group:
            raise ValueError(f"tb_uk.csv: nominal_code {r['nominal_code']!r} not found in map_uk.csv")
        group_code = local_to_group[r["nominal_code"]]
        adjustments += [
            {"entity": "UK", "group_code": group_code, "amount": diff, "lineage": lineage},
            {"entity": "UK", "group_code": "7300", "amount": -diff, "lineage": lineage},
        ]
    return adjustments, notes


def translate_all():
    group_coa, fx_rates = load.load_group_coa(), load.load_fx_rates()
    rows = translate_entities(scoped_rows(), group_coa, fx_rates)
    adjustments, notes = retranslate_uk_monetary_items(fx_rates)
    return rows + adjustments, notes
