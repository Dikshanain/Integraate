"""Stage 3: post valid adjustments. Rejected/held entries are not posted; reasons recorded.

Dispositions (see DECISIONS.md):
- rejected: fails group_policies.md §6 (unbalanced, or dated outside FY2024) - a direct rule, not a judgment call.
- held: references an unmapped account, or is a later duplicate of an earlier entry - policy is silent here,
  so neither posted nor dropped; left visible for manual review.
- posted: everything else.
"""
from decimal import Decimal

from . import load
from .normalize import UK_OVERRIDES
from .validate import classify_journals


def _group_code(entity, local_account, map_uk, map_in):
    # US's own chart already uses group codes; UK/India entries use local codes that need mapping.
    if entity == "UK":
        return UK_OVERRIDES.get(local_account, map_uk[local_account])
    if entity == "IN":
        return map_in[local_account]
    return local_account


def post_adjustments():
    map_uk, map_in = load.load_map_uk(), load.load_map_in()
    entries = load.load_adjustments()
    facts = classify_journals(entries, load.load_group_coa(), map_uk, map_in)

    posted_lines, dispositions = [], []
    for f in facts:
        e = f["entry"]
        if not f["balanced"] or not f["in_fy"]:
            status = "rejected"
            reason = "fails group_policies.md §6 (unbalanced or outside FY2024)"
        elif f["unmapped"]:
            status, reason = "held", f"references unmapped account(s) {f['unmapped']}"
        elif f["duplicate_of"]:
            status, reason = "held", f"duplicates {f['duplicate_of']}"
        else:
            status, reason = "posted", None
        dispositions.append({"id": e["id"], "entity": e["entity"], "status": status, "reason": reason})
        if status == "posted":
            posted_lines += [
                {"entity": e["entity"], "group_code": _group_code(e["entity"], l["account"], map_uk, map_in),
                 "amount": Decimal(l["debit"]) - Decimal(l["credit"]),
                 "lineage": [{"file": "adjustments.json", "row": e["id"]}]}
                for l in e["lines"]
            ]
    return posted_lines, dispositions
