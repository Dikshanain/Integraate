"""Stage 6: acquisition accounting for India, per group_policies.md §4 - proportionate NCI,
goodwill (and, for consistency, NCI) retranslated at the closing rate, same as every other
balance-sheet item. Net assets at completion and consideration are transcribed from
acquisition_note.md - a one-off prose document, not data worth writing a generic parser for.
"""
from decimal import Decimal

from . import load
from .translate import rate

NET_ASSETS_AT_COMPLETION_INR = Decimal("678000000.00")  # acquisition_note.md
CONSIDERATION_INR = Decimal("690000000.00")  # acquisition_note.md


def acquisition_accounting():
    ownership = Decimal(next(e["ownership_pct"] for e in load.load_entities() if e["entity_id"] == "IN")) / 100
    closing_rate = rate(load.load_fx_rates(), "GBP", "INR", "closing")
    lineage = [{"file": "acquisition_note.md", "row": "net assets at completion"}]
    return {
        "goodwill_at_acquisition": (CONSIDERATION_INR - NET_ASSETS_AT_COMPLETION_INR * ownership) / closing_rate,
        "nci_at_acquisition": (NET_ASSETS_AT_COMPLETION_INR * (1 - ownership)) / closing_rate,
        "nci_pct": 1 - ownership,
        "lineage": lineage,
    }
