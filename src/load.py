"""Reads the raw take-home data files into plain Python structures. No validation here."""
import csv
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "Northwind_TakeHome_v2" / "data"


def _read_csv(name):
    with open(DATA / name, newline="", encoding="utf-8") as f:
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
    with open(DATA / "adjustments.json", encoding="utf-8") as f:
        return json.load(f)["entries"]
