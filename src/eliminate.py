"""Stage 7: eliminate the US/UK intercompany invoices, per group_policies.md §5.

UK hadn't booked the invoice its sender (US) already had - in transit at year end - so it
is recorded at closing rate before anything is eliminated (policy §5). After that, the
balance-sheet receivable and payable cancel exactly (both are now consistently at closing
rate). The income and expense sides don't cancel exactly, because US's income is translated
at the group's average rate while UK's expense keeps the historical rates each invoice was
actually booked at - that leftover is the real FX difference policy sends to account 7300,
not an error to fix.
"""
from decimal import Decimal

from . import load
from .translate import rate


def find_in_transit_invoice():
    """The invoice the sender (US) booked that the receiver (UK) hasn't - i.e. still in transit."""
    ic = load.load_intercompany()
    us_refs = {r["doc_ref"] for r in ic if r["reporting_entity"] == "US"}
    uk_refs = {r["doc_ref"] for r in ic if r["reporting_entity"] == "UK"}
    in_transit = us_refs - uk_refs
    if len(in_transit) != 1:
        raise ValueError(f"intercompany.csv: expected exactly one in-transit invoice "
                          f"(booked by US, not yet by UK), found {len(in_transit)}")
    missing_ref = next(iter(in_transit))
    return next(r for r in ic if r["doc_ref"] == missing_ref and r["reporting_entity"] == "US")


def _amount(rows, entity, group_code):
    return sum(r["amount"] for r in rows if r["entity"] == entity and r["group_code"] == group_code)


def eliminate_intercompany(rows, fx_rates):
    closing = rate(fx_rates, "GBP", "USD", "closing")
    if closing is None:
        raise ValueError("fx_rates.csv: cannot derive a GBP/USD closing rate")
    in_transit = find_in_transit_invoice()
    in_transit_gbp = Decimal(in_transit["doc_amount"]) / closing
    lineage = [{"file": "intercompany.csv", "row": in_transit["doc_ref"]}]

    # Book the invoice UK hadn't recorded yet, at closing rate (policy §5), before eliminating.
    rows = rows + [
        {"entity": "UK", "group_code": "6300", "amount": in_transit_gbp, "lineage": lineage},
        {"entity": "UK", "group_code": "2150", "amount": -in_transit_gbp, "lineage": lineage},
    ]

    receivable, payable = _amount(rows, "US", "1250"), _amount(rows, "UK", "2150")
    income, expense = _amount(rows, "US", "4200"), _amount(rows, "UK", "6300")
    fx_difference = income + expense  # what's left once the in-transit volume is already booked above

    eliminations = [
        {"entity": "ELIM", "group_code": "1250", "amount": -receivable, "lineage": lineage},
        {"entity": "ELIM", "group_code": "2150", "amount": -payable, "lineage": lineage},
        {"entity": "ELIM", "group_code": "4200", "amount": -income, "lineage": lineage},
        {"entity": "ELIM", "group_code": "6300", "amount": -expense, "lineage": lineage},
        {"entity": "ELIM", "group_code": "7300", "amount": fx_difference, "lineage": lineage},
    ]
    control_figures = {
        # SESSION_SUMMARY: the overall difference has two distinct causes - report both, not netted.
        "intercompany_difference_timing_volume": in_transit_gbp,
        "intercompany_difference_fx": fx_difference,
    }
    return rows + eliminations, control_figures
