"""The reverse of the Pin step (D-12, UI-SPEC Amendment 2): the tick read and the Unpin mode of
sync_kicad_chooser, on synthetic trees.

Nothing here touches the owner's real KiCad config or the real app-data backup folder: every call
passes config_base and backup_root.
"""

import json

import pytest

from kicad_lib_manager import kicad_setup
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.models import Severity


# -- fixtures (own copies; never import from another test module) ----------------


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "my repo"
    path.mkdir()
    return path


@pytest.fixture
def cfg(tmp_path):
    base = tmp_path / "kicad_cfg"
    base.mkdir()
    return base


@pytest.fixture
def backups(tmp_path):
    return tmp_path / "backups"


@pytest.fixture
def dest(tmp_path):
    return tmp_path / "dest"


def _dump(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _write_json(cfg, version, name, obj):
    folder = cfg / version
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(_dump(obj).encode("utf-8"))
    return path


def _write_common(cfg, version, obj):
    return _write_json(cfg, version, "kicad_common.json", obj)


def _write_eeschema(cfg, version, obj):
    return _write_json(cfg, version, "eeschema.json", obj)


def _write_tables(dest, sym_entries, fp_entries):
    dest.mkdir(parents=True, exist_ok=True)

    def _lines(entries):
        return "\n".join(
            f'  (lib (name "{n}")(type "KiCad")(uri "u")(options "")(descr ""))'
            for n in entries
        )

    (dest / "sym-lib-table").write_text(
        f"(sym_lib_table\n{_lines(sym_entries)}\n)\n", encoding="utf-8"
    )
    (dest / "fp-lib-table").write_text(
        f"(fp_lib_table\n{_lines(fp_entries)}\n)\n", encoding="utf-8"
    )


def _recorder(answer=True):
    calls = []

    def confirm(changes):
        calls.append(list(changes))
        return answer

    confirm.calls = calls
    return confirm


def _by_code(issues, code):
    return [i for i in issues if i.code == code]


def _owner_lib_tree():
    return {
        "column_widths": {"Description": 445, "Item": 225, "MANUFACTURER": 339},
        "columns": ["Item", "Description", "MANUFACTURER"],
    }


def _session(sym=(), fp=()):
    return {
        "pinned_design_block_libs": [],
        "pinned_fp_libs": list(fp),
        "pinned_symbol_libs": list(sym),
        "remember_open_files": False,
    }


def _common(repo, sym=(), fp=(), **extra):
    obj = {
        "session": _session(sym, fp),
        "environment": {"vars": {"KICAD_LIB_GITHUB": str(repo).replace("\\", "/")}},
    }
    obj.update(extra)
    return obj


# -- Task 1: the plan, the tick read, the Unpin write ------------------------------


def test_plan_unpins_keeps_hand_pins_in_order():
    session = {
        "pinned_symbol_libs": ["power", "Atomic_Connector", "Device", "Atomic_Diode"],
        "pinned_fp_libs": ["Atomic_Footprints", "Resistor_SMD"],
    }
    assert kicad_setup.plan_unpins(session) == (["power", "Device"], ["Resistor_SMD"])
    assert kicad_setup.plan_unpins({}) == ([], [])
    assert kicad_setup.plan_unpins(
        {"pinned_symbol_libs": "Atomic_X", "pinned_fp_libs": None}
    ) == ([], [])
    kept = kicad_setup.plan_unpins({"pinned_symbol_libs": ["a", 7, "Atomic_B", None]})
    assert kept == (["a", 7, None], [])


def test_tick_read_needs_every_atomic_library_pinned(cfg, dest, repo):
    _write_tables(dest, ["Atomic_Connector", "Atomic_Diode"], ["Atomic_Footprints"])
    all_sym = ["power", "Atomic_Connector", "Device", "Atomic_Diode", "Atomic_Old"]

    _write_common(cfg, "10.0", _common(repo, all_sym, ["Resistor_SMD", "Atomic_Footprints"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is True

    _write_common(cfg, "10.0", _common(repo, ["Atomic_Connector"], ["Atomic_Footprints"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False

    _write_common(cfg, "10.0", _common(repo, all_sym, ["Resistor_SMD"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False

    _write_common(cfg, "10.0", _common(repo))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False

    _write_tables(dest, ["Device"], [])
    _write_common(cfg, "10.0", _common(repo, all_sym, ["Atomic_Footprints"]))
    assert kicad_setup.atomic_libraries_pinned(dest, config_base=cfg) is False


def test_unpin_writes_only_the_atomic_removals(repo, cfg, backups, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    common_path = _write_common(cfg, "10.0", _common(
        repo, ["power", "Atomic_Connector", "Device"], ["Atomic_Footprints", "Resistor_SMD"],
        other_key={"keep": [1, 2]},
    ))
    ee_path = _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    ee_before = ee_path.read_bytes()
    before = json.loads(common_path.read_text(encoding="utf-8"))
    confirm = _recorder(True)

    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=confirm, unpin=True,
    )

    (seen,) = confirm.calls
    assert [(c.file, c.label, c.old, c.new) for c in seen] == [
        ("common", "Pinned symbol libraries", "power, Atomic_Connector, Device", "power, Device"),
        ("common", "Pinned footprint libraries", "Atomic_Footprints, Resistor_SMD", "Resistor_SMD"),
    ]
    after = json.loads(common_path.read_text(encoding="utf-8"))
    assert after["session"]["pinned_symbol_libs"] == ["power", "Device"]
    assert after["session"]["pinned_fp_libs"] == ["Resistor_SMD"]
    before["session"]["pinned_symbol_libs"] = ["power", "Device"]
    before["session"]["pinned_fp_libs"] = ["Resistor_SMD"]
    assert after == before
    assert ee_path.read_bytes() == ee_before
    assert len(list((backups / "kicad_common" / "10.0").iterdir())) == 1
    assert not (backups / "eeschema").exists()
    assert len(_by_code(issues, "chooser.backed_up")) == 1
    (written,) = _by_code(issues, "chooser.written")
    assert written.severity is Severity.SUCCESS
    assert written.text == "Updated KiCad's settings file (restart KiCad to apply)"
    assert _by_code(issues, "chooser.tables_read") == []
    assert _by_code(issues, "chooser.no_tables") == []
    assert not any("schematic editor" in i.text for i in issues)


def test_unpin_declined_or_nothing_to_unpin_writes_nothing(repo, cfg, backups, dest):
    _write_tables(dest, ["Atomic_Connector"], ["Atomic_Footprints"])
    common_path = _write_common(cfg, "10.0", _common(
        repo, ["power", "Atomic_Connector"], ["Atomic_Footprints"],
    ))
    ee_path = _write_eeschema(cfg, "10.0", {"lib_tree": _owner_lib_tree()})
    before = common_path.read_bytes()
    ee_before = ee_path.read_bytes()

    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=_recorder(False), unpin=True,
    )
    (declined,) = _by_code(issues, "chooser.unpin_declined")
    assert declined.severity is Severity.INFO
    assert declined.text == "The Atomic_ libraries were not unpinned in KiCad (change declined)"
    assert common_path.read_bytes() == before
    assert ee_path.read_bytes() == ee_before
    assert not backups.exists()

    common_path = _write_common(cfg, "10.0", _common(repo, ["power"], ["Resistor_SMD"]))
    before = common_path.read_bytes()
    confirm = _recorder(True)
    issues = kicad_setup.sync_kicad_chooser(
        repo, dest, config_base=cfg, backup_root=backups,
        running=lambda: [], confirm=confirm, unpin=True,
    )
    (ok,) = _by_code(issues, "chooser.unpin_ok")
    assert ok.severity is Severity.INFO
    assert ok.text == "The Atomic_ libraries are not pinned in KiCad; nothing to change"
    assert confirm.calls == []
    assert common_path.read_bytes() == before
    assert not backups.exists()
