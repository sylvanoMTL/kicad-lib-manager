"""The D-26 wrong-checkout check: compares the app's repo folder with the folder
KiCad's KICAD_LIB_GITHUB names, read from the newest kicad_common.json.

Nothing here touches the owner's real %APPDATA% KiCad config: every call passes
config_base. Used by Generate Tables, Install Part, the migration and the chooser.
"""

import json
from pathlib import Path

import pytest

from kicad_lib_manager import kicad_setup
from kicad_lib_manager.models import Severity


def _dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _write_common(cfg, version, obj):
    folder = cfg / version
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "kicad_common.json"
    path.write_text(_dump(obj), encoding="utf-8")
    return path


def _vars_config(value):
    return {"environment": {"vars": {"KICAD_LIB_GITHUB": value} if value is not None else None}}


def test_mismatch_names_both_folders(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    other = tmp_path / "other"
    _write_common(cfg, "10.0", _vars_config(str(other)))

    mismatch = kicad_setup.checkout_mismatch(repo, config_base=cfg)

    assert mismatch is not None
    assert mismatch.library_folder == str(repo).replace("\\", "/")
    assert mismatch.kicad_folder == str(other).replace("\\", "/")


def test_same_checkout_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    repo.mkdir()
    spelled = str(repo).replace("/", "\\") + "\\"
    if __import__("sys").platform == "win32":
        spelled = spelled.upper()
    _write_common(cfg, "10.0", _vars_config(spelled))

    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_absent_config_folder_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_absent_kicad_common_file_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    (cfg / "10.0").mkdir(parents=True)
    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_absent_vars_key_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    _write_common(cfg, "10.0", {"system": {"a": 1}})
    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_null_vars_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    _write_common(cfg, "10.0", {"environment": {"vars": None}})
    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_blank_value_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    _write_common(cfg, "10.0", _vars_config("   "))
    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_non_string_value_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    _write_common(cfg, "10.0", {"environment": {"vars": {"KICAD_LIB_GITHUB": 123}}})
    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_invalid_json_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    path = cfg / "10.0" / "kicad_common.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b'{"environment": ')
    assert kicad_setup.checkout_mismatch(repo, config_base=cfg) is None


def test_newest_version_wins(tmp_path):
    cfg = tmp_path / "cfg"
    repo = tmp_path / "repo"
    other = tmp_path / "other"
    _write_common(cfg, "9.0", _vars_config(str(repo)))
    _write_common(cfg, "10.0", _vars_config(str(other)))

    mismatch = kicad_setup.checkout_mismatch(repo, config_base=cfg)

    assert mismatch is not None
    assert mismatch.kicad_folder == str(other).replace("\\", "/")


def test_warning_text(tmp_path):
    repo = tmp_path / "repo"
    other = tmp_path / "other"
    mismatch = kicad_setup.wrong_checkout(repo, str(other))

    text = kicad_setup.wrong_checkout_warning(mismatch)

    assert str(repo).replace("\\", "/") in text
    assert str(other).replace("\\", "/") in text
    assert "this app is working on" in text
    assert "will not see new libraries or parts" in text
    assert "Settings > Library Folder > Use KiCad's Folder" in text
    assert "push" not in text
    assert "pull" not in text


def test_delete_warning_text(tmp_path):
    """Delete Part says what is true: the part stays visible in KiCad until it is deleted from the folder KiCad reads."""
    repo = tmp_path / "repo"
    other = tmp_path / "other"
    mismatch = kicad_setup.wrong_checkout(repo, str(other))

    text = kicad_setup.wrong_checkout_delete_warning(mismatch)

    other_text = str(other).replace("\\", "/")
    assert str(repo).replace("\\", "/") in text
    assert other_text in text
    assert "this app is working on" in text
    assert f"KiCad still shows this part until it is deleted from {other_text} too." in text
    assert "new libraries or parts" not in text  # that sentence is for a write, not for a delete
    assert "Settings > Library Folder > Use KiCad's Folder" in text
    assert "push" not in text
    assert "pull" not in text


def test_refusal_text(tmp_path):
    repo = tmp_path / "repo"
    other = tmp_path / "other"
    mismatch = kicad_setup.wrong_checkout(repo, str(other))

    text = kicad_setup.wrong_checkout_refusal(mismatch, "The migration cannot run")

    assert text.startswith("The migration cannot run: ")
    assert "this app is working on" in text
    assert str(repo).replace("\\", "/") in text
    assert str(other).replace("\\", "/") in text
    assert "(KICAD_LIB_GITHUB)" in text
    assert "Settings > Library Folder > Use KiCad's Folder" in text
    assert text.endswith("then try again.")


def test_configured_library_folder_returns_text_as_written(tmp_path):
    cfg = tmp_path / "cfg"
    _write_common(cfg, "10.0", _vars_config(r"C:\Parts\Kicad"))

    assert kicad_setup.configured_library_folder(config_base=cfg) == r"C:\Parts\Kicad"


def test_configured_library_folder_newest_version_wins(tmp_path):
    cfg = tmp_path / "cfg"
    _write_common(cfg, "9.0", _vars_config("/old"))
    _write_common(cfg, "10.0", _vars_config("/new"))

    assert kicad_setup.configured_library_folder(config_base=cfg) == "/new"


@pytest.mark.parametrize("data", [
    {"system": {"a": 1}},
    {"environment": {"vars": None}},
    {"environment": {"vars": {"KICAD_LIB_GITHUB": "   "}}},
    {"environment": {"vars": {"KICAD_LIB_GITHUB": 123}}},
    {"environment": {"vars": {"KICAD_LIB_GITHUB": ["x"]}}},
])
def test_configured_library_folder_odd_values_are_none(tmp_path, data):
    cfg = tmp_path / "cfg"
    _write_common(cfg, "10.0", data)

    assert kicad_setup.configured_library_folder(config_base=cfg) is None


def test_configured_library_folder_missing_config_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    assert kicad_setup.configured_library_folder(config_base=cfg) is None
    (cfg / "10.0").mkdir(parents=True)
    assert kicad_setup.configured_library_folder(config_base=cfg) is None


def test_configured_library_folder_invalid_json_is_none(tmp_path):
    cfg = tmp_path / "cfg"
    path = cfg / "10.0" / "kicad_common.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(b'{"environment": ')
    assert kicad_setup.configured_library_folder(config_base=cfg) is None
