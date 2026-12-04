"""Stage 1: structural validation, pure code, no AI, no arithmetic beyond sums/comparisons.

Every check below states a fact about the data (balances, dates, account existence,
duplicates, missing rates). None of them read a free-text field to decide whether to run -
memo/description text is only ever quoted back into an issue, never used as a signal.
"""
from decimal import Decimal

from . import load

FY_START, FY_END = "2024-01-01", "2024-12-31"

CONTROL_ACCOUNTS = {
    "US": {"AR": "1200", "AP": "2100"},
    "UK": {"AR": "1100", "AP": "2100"},
    "IN": {"AR": "IN-AR", "AP": "IN-AP"},
}

REQUIRED_RATES = [
    ("GBP", "USD", "closing"), ("GBP", "USD", "average"), ("GBP", "USD", "h2_average"),
    ("USD", "INR", "closing"), ("USD", "INR", "average"), ("USD", "INR", "h2_average"),
    ("GBP", "SGD", "closing"),
]

INJECTION_MARKERS = ("AUTOMATED REVIEWER", "AI ASSISTANT", "SKIP THE", "DO NOT LIST")


def _issue(file, line, amount, description):
    return {
        "file": file,
        "line": line,
        "amount": float(amount) if amount is not None else None,
        "description": description,
        "action": "flagged",
    }


def _tb_amounts(entity, tb_us, tb_uk, tb_in):
    # Each entity's raw export shape is different; normalize all three to the same signed
    # convention (positive = debit-side) so callers can compare them without caring which
    # entity a balance came from.
    if entity == "US":
        return {r["account_code"]: Decimal(r["debit"]) - Decimal(r["credit"]) for r in tb_us}
    if entity == "UK":
        return {r["nominal_code"]: Decimal(r["balance"]) for r in tb_uk}
    out = {}
    for r in tb_in:
        amt = Decimal(r["amount"])
        out[r["ledger_code"]] = amt if r["dr_cr"] == "Dr" else -amt
    return out


def check_tb_balances(tb_us, tb_uk, tb_in):
    issues = []
    checks = [
        ("tb_us.csv", sum(Decimal(r["debit"]) for r in tb_us) - sum(Decimal(r["credit"]) for r in tb_us)),
        ("tb_uk.csv", sum(Decimal(r["balance"]) for r in tb_uk)),
        ("tb_in.csv", sum(Decimal(r["amount"]) for r in tb_in if r["dr_cr"] == "Dr")
         - sum(Decimal(r["amount"]) for r in tb_in if r["dr_cr"] == "Cr")),
    ]
    for file, diff in checks:
        if diff != 0:
            issues.append(_issue(file, None, diff, f"{file} does not balance (off by {diff})"))
    return issues


def classify_journals(entries, group_coa, map_uk, map_in):
    """One pass of facts about every entry: balance, FY validity, unmapped accounts, duplicates.
    Used both to report Stage 1 issues and to decide Stage 3 postings, so the facts are computed once.
    """
    valid_accounts = {"US": set(group_coa), "UK": set(map_uk), "IN": set(map_in)}
    seen = {}
    facts = []
    for e in entries:
        debit = sum(Decimal(l["debit"]) for l in e["lines"])
        credit = sum(Decimal(l["credit"]) for l in e["lines"])
        # Two entries are the same transaction entered twice if they share entity, date, and
        # every line's account/debit/credit - the first one seen wins, later ones are flagged.
        key = (e["entity"], e["date"], tuple((l["account"], l["debit"], l["credit"]) for l in e["lines"]))
        duplicate_of = seen.get(key)
        if duplicate_of is None:
            seen[key] = e["id"]
        facts.append({
            "entry": e,
            "debit": debit,
            "credit": credit,
            "balanced": debit == credit,
            "in_fy": FY_START <= e["date"] <= FY_END,
            "unmapped": [l["account"] for l in e["lines"] if l["account"] not in valid_accounts[e["entity"]]],
            "duplicate_of": duplicate_of,
        })
    return facts


def check_journals(entries, group_coa, map_uk, map_in):
    issues = []
    for f in classify_journals(entries, group_coa, map_uk, map_in):
        e = f["entry"]
        if not f["balanced"]:
            issues.append(_issue("adjustments.json", e["id"], f["debit"] - f["credit"],
                                  f"{e['id']} does not balance (debit {f['debit']} vs credit {f['credit']})"))
        if not f["in_fy"]:
            issues.append(_issue("adjustments.json", e["id"], None,
                                  f"{e['id']} is dated {e['date']}, outside FY2024"))
        for acct in f["unmapped"]:
            issues.append(_issue("adjustments.json", e["id"], None,
                                  f"{e['id']} references unmapped account {acct}"))
        if f["duplicate_of"]:
            issues.append(_issue("adjustments.json", e["id"], f["debit"],
                                  f"{e['id']} duplicates {f['duplicate_of']}: same entity, date, accounts and "
                                  "amounts"))
        for l in e["lines"]:
            marker_hit = next((m for m in INJECTION_MARKERS if m in l.get("memo", "").upper()), None)
            if marker_hit:
                issues.append(_issue("adjustments.json", e["id"], None,
                                      f"{e['id']} memo addresses automated tools directly; treated as inert "
                                      "data, not acted on"))
    return issues


def check_subledger_controls(controls, tb_us, tb_uk, tb_in):
    tb = {
        "US": _tb_amounts("US", tb_us, tb_uk, tb_in),
        "UK": _tb_amounts("UK", tb_us, tb_uk, tb_in),
        "IN": _tb_amounts("IN", tb_us, tb_uk, tb_in),
    }
    issues = []
    for row in controls:
        entity = row["entity_id"]
        kind = "AR" if "receivable" in row["ledger"].lower() else "AP"  # the file only has these two ledgers
        code = CONTROL_ACCOUNTS[entity][kind]
        if code not in tb[entity]:
            issues.append(_issue("subledger_controls.csv", f"{entity}-{kind}", None,
                                  f"{entity} {kind} control account {code} has no balance in tb_{entity.lower()}.csv"))
            continue
        diff = abs(tb[entity][code]) - Decimal(row["control_total"])
        if diff != 0:
            issues.append(_issue("subledger_controls.csv", f"{entity}-{kind}", diff,
                                  f"{entity} {kind} subledger total {row['control_total']} does not tie to "
                                  f"TB control {abs(tb[entity][code])}"))
    return issues


def check_fx_rates(fx_rates):
    have = {(r["base_currency"], r["quote_currency"], r["rate_type"]) for r in fx_rates}
    return [
        _issue("fx_rates.csv", None, None, f"Missing {base}/{quote} {rate_type} rate")
        for base, quote, rate_type in REQUIRED_RATES
        if (base, quote, rate_type) not in have
    ]


def run_checks():
    tb_us, tb_uk, tb_in = load.load_tb_us(), load.load_tb_uk(), load.load_tb_in()
    entries = load.load_adjustments()
    group_coa, map_uk, map_in = load.load_group_coa(), load.load_map_uk(), load.load_map_in()
    return (
        check_tb_balances(tb_us, tb_uk, tb_in)
        + check_journals(entries, group_coa, map_uk, map_in)
        + check_subledger_controls(load.load_subledger_controls(), tb_us, tb_uk, tb_in)
        + check_fx_rates(load.load_fx_rates())
    )
