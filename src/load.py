"""Reads the raw take-home data files into plain Python structures. No parsing-level
validation here - only that the required files are present (validate_manifest)."""
import csv
import json
import os
from pathlib import Path

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "Northwind_TakeHome_v2" / "data"

# Shared with frontend/server.py's upload check, so both entry points agree on what's required.
REQUIRED_FILES = [
    "entities.csv", "tb_us.csv", "tb_uk.csv", "tb_in.csv", "map_uk.csv", "map_in.csv",
    "group_coa.csv", "in_pl_monthly.csv", "prior_year_group.csv", "intercompany.csv",
    "subledger_controls.csv", "fx_rates.csv", "adjustments.json",
]


def _data_dir():
    # Resolved per call (not frozen at import) so the UI can point this at uploaded files.
    return Path(os.environ.get("NORTHWIND_DATA_DIR", DEFAULT_DATA))


def validate_manifest():
    """Fails fast with every missing filename, instead of letting whichever stage reads it
    first crash on a bare "file not found". The default data directory also holds reference
    docs (acquisition_note.md, group_policies.md) outside this list - that's expected, so only
    missing files are checked, never extra ones."""
    missing = [name for name in REQUIRED_FILES if not (_data_dir() / name).is_file()]
    if missing:
        raise FileNotFoundError(f"missing required data file(s): {', '.join(missing)}")


# Posted directly by aggregate.py/eliminate.py (goodwill, NCI, equity roll-forward, intercompany
# elimination) rather than read from a mapping file, so group_coa.csv must cover them explicitly.
ELIM_GROUP_CODES = {"1250", "1600", "1610", "1700", "2150", "3100", "3200", "3300", "3400", "4200", "6300", "7300"}


def check_group_codes():
    """Every group_code the pipeline will look up in group_coa.csv, checked once up front -
    instead of letting whichever stage hits a missing one first crash with a bare KeyError."""
    group_coa, map_uk, map_in = load_group_coa(), load_map_uk(), load_map_in()
    needed = ELIM_GROUP_CODES | set(map_uk.values()) | set(map_in.values()) | {r["account_code"] for r in load_tb_us()}
    missing = sorted(needed - set(group_coa))
    if missing:
        raise ValueError(f"group_coa.csv: missing group_code(s): {', '.join(missing)}")


def check_entity_data():
    """Each entity's trial balance must contribute at least one row - an empty file wouldn't
    raise anywhere else (that entity's whole balance sheet would just silently drop out of the
    group totals, and the translation-reserve plug would absorb the resulting hole)."""
    tb_by_file = {"tb_us.csv": load_tb_us(), "tb_uk.csv": load_tb_uk(), "tb_in.csv": load_tb_in()}
    empty = sorted(name for name, rows in tb_by_file.items() if not rows)
    if empty:
        raise ValueError(f"empty trial balance file(s) - every entity needs at least one row: {', '.join(empty)}")


def _read_csv(name):
    with open(_data_dir() / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_entities():
    return _read_csv("entities.csv")


def load_tb_us():
    return _read_csv("tb_us.csv")


def load_tb_uk():
    return _read_csv("tb_uk.csv")


def load_tb_in():
    return _read_csv("tb_in.csv")


def load_map_uk():
    return {r["local_code"]: r["group_code"] for r in _read_csv("map_uk.csv")}


def load_map_in():
    return {r["local_code"]: r["group_code"] for r in _read_csv("map_in.csv")}


def load_group_coa():
    return {r["account_code"]: r for r in _read_csv("group_coa.csv")}


def load_in_pl_monthly():
    return _read_csv("in_pl_monthly.csv")


def load_prior_year_group():
    return _read_csv("prior_year_group.csv")


def load_intercompany():
    return _read_csv("intercompany.csv")


def load_subledger_controls():
    return _read_csv("subledger_controls.csv")


def load_fx_rates():
    return _read_csv("fx_rates.csv")


def load_adjustments():
    with open(_data_dir() / "adjustments.json", encoding="utf-8") as f:
        return json.load(f)["entries"]
