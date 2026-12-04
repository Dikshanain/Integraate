import pytest

from src import load


def test_validate_manifest_passes_on_the_real_data_bundle():
    load.validate_manifest()  # the default directory also holds non-required reference docs - that's fine


def test_validate_manifest_names_every_missing_file(tmp_path, monkeypatch):
    (tmp_path / "entities.csv").touch()
    monkeypatch.setenv("NORTHWIND_DATA_DIR", str(tmp_path))
    with pytest.raises(FileNotFoundError, match=r"tb_us\.csv.*map_in\.csv") as exc:
        load.validate_manifest()
    assert "entities.csv" not in str(exc.value)


def test_check_group_codes_passes_on_the_real_data_bundle():
    load.check_group_codes()


def test_check_group_codes_names_every_missing_code(monkeypatch):
    monkeypatch.setattr(load, "load_group_coa", lambda: {})
    with pytest.raises(ValueError, match=r"group_coa\.csv.*1250"):
        load.check_group_codes()


def test_check_entity_data_passes_on_the_real_data_bundle():
    load.check_entity_data()


def test_check_entity_data_names_every_empty_tb_file(monkeypatch):
    monkeypatch.setattr(load, "load_tb_uk", lambda: [])
    monkeypatch.setattr(load, "load_tb_in", lambda: [])
    with pytest.raises(ValueError, match=r"tb_in\.csv.*tb_uk\.csv") as exc:
        load.check_entity_data()
    assert "tb_us.csv" not in str(exc.value)
