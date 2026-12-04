"""Offscreen MainWindow tests for the tick on "Pin Atomic Libraries in KiCad..." and the Unpin
click (D-12, UI-SPEC Amendment 2).

Own fixture (tests do not import from other test modules): isolated QSettings, the library folder
passed to MainWindow, patched load_kicad_fp_dir / scan_all / kicad_running, and the Pin step and
the tick read wrapped to run against a synthetic KiCad config tree and backup folder in tmp_path,
never the owner's real KiCad config.
"""

import json
import threading
from pathlib import Path

import path_var_seam
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QMessageBox

from kicad_lib_manager import kicad_setup, main_window, settings
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.models import ScanResult

# captured before the make_window fixture replaces it on the class
_REAL_ASK_CHOOSER_KICAD_OPEN = main_window.MainWindow._ask_chooser_kicad_open

YES = QMessageBox.StandardButton.Yes
NO = QMessageBox.StandardButton.No


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path / "qsettings"),
    )
    file_name = Path(settings.get_settings().fileName()).resolve()
    assert tmp_path.resolve() in file_name.parents


def _owner_lib_tree():
    return {
        "columns": ["Item", "Description", "MANUFACTURER"],
        "column_widths": {"Item": 225, "Description": 445, "MANUFACTURER": 339},
    }


def _write_json(path: Path, obj: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _write_tables(dest: Path, sym_entries, fp_entries):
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


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, make_project):
    def make(sym_entries=("Atomic_Connector",), fp_entries=("Atomic_Footprints",), pinned_sym=(),
             pinned_fp=(), wait=True, no_dest=False):
        repo = tmp_path / "repo"
        repo.mkdir(parents=True, exist_ok=True)
        fp_dir = tmp_path / "kicad_fp"
        fp_dir.mkdir(exist_ok=True)

        # The KiCad project box starts on the last project used (D-06): the repo folder is made a
        # project and remembered, so its tables live directly in repo
        if not no_dest:
            make_project(repo)
            _write_tables(repo, list(sym_entries), list(fp_entries))

        config_base = tmp_path / "kicad_cfg"
        repo_str = str(repo).replace("\\", "/")
        _write_json(config_base / "10.0" / "kicad_common.json", {
            "session": {
                "pinned_symbol_libs": list(pinned_sym),
                "pinned_fp_libs": list(pinned_fp),
                "remember_open_files": False,
            },
            "environment": {"vars": {"KICAD_LIB_GITHUB": repo_str}},
        })
        _write_json(config_base / "10.0" / "eeschema.json", {"lib_tree": _owner_lib_tree()})
        make.config_base = config_base
        make.backup_root = tmp_path / "backups"
        make.repo = repo
        make.common_path = config_base / "10.0" / "kicad_common.json"
        make.eeschema_path = config_base / "10.0" / "eeschema.json"

        def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None, prefixes=None):
            return ScanResult()

        def fake_chooser(repo_root, dest_tables, **kwargs):
            kwargs.setdefault("running", lambda: [])
            make.chooser_kwargs.append(dict(kwargs))
            return kicad_setup.sync_kicad_chooser(
                repo_root, dest_tables, **kwargs,
                config_base=config_base, backup_root=make.backup_root,
            )

        def fake_pinned(dest_tables, **kwargs):
            make.read_threads.append(threading.get_ident())
            return kicad_setup.atomic_libraries_pinned(dest_tables, config_base=config_base)

        monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
        monkeypatch.setattr(main_window, "scan_all", fake_scan)
        monkeypatch.setattr(main_window, "sync_kicad_chooser", fake_chooser)
        monkeypatch.setattr(main_window, "atomic_libraries_pinned", fake_pinned)
        w = main_window.MainWindow(repo)
        qtbot.addWidget(w)
        if no_dest:
            w._dest_combo.setEditText("")
        if wait:
            qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
        return w

    make.repo = None
    make.config_base = None
    make.backup_root = None
    make.read_threads = []
    make.chooser_kwargs = []

    def fake_question(window, *args):
        make.questions.append((window, *args))
        return make.answer

    monkeypatch.setattr(main_window.MainWindow, "_question", fake_question)
    make.answer = YES
    make.questions = []
    path_var_seam.install(monkeypatch, make.questions, lambda: make.answer)

    make.running = []
    make.running_queue = []
    make.check_threads = []
    make.running_hook = None

    def fake_running():
        make.check_threads.append(threading.get_ident())
        if make.running_hook is not None:
            make.running_hook()
        if make.running_queue:
            return list(make.running_queue.pop(0))
        return list(make.running)

    make.kicad_answers = []
    make.kicad_calls = []

    def fake_ask_chooser_kicad_open(self, lines, names, **kwargs):
        make.kicad_calls.append((list(lines), list(names), dict(kwargs)))
        if make.kicad_answers:
            return make.kicad_answers.pop(0)
        return ConfirmAnswer.DECLINE

    monkeypatch.setattr(main_window, "kicad_running", fake_running)
    monkeypatch.setattr(main_window.MainWindow, "_ask_chooser_kicad_open", fake_ask_chooser_kicad_open)
    return make


def settle(qtbot, w):
    """Wait until the off-thread KiCad check and the chooser confirm are done."""
    qtbot.waitUntil(lambda: not w._chooser_busy, timeout=30000)


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# -- Task 1: the item, the tick and the tracer ------------------------------------


def test_pin_item_is_checkable_and_otherwise_unchanged(qtbot, make_window):
    w = make_window()

    assert w._act_setup_chooser.isCheckable()
    assert w._act_setup_chooser.text() == "&Pin Atomic Libraries in KiCad..."
    assert w._act_setup_chooser.shortcut() == QKeySequence("Ctrl+Shift+K")
    assert w._act_setup_chooser.toolTip() == (
        "Pin the Atomic_ libraries at the top of KiCad's library lists and show the "
        "MPN and Manufacturer columns when you place a symbol"
    )
    assert w._act_setup_chooser.statusTip() == w._act_setup_chooser.toolTip()
    assert w._settings_menu.actions()[-1] is w._act_setup_chooser


def test_click_on_ticked_item_unpins_only_the_atomic_pins(qtbot, make_window):
    w = make_window(
        pinned_sym=("power", "Atomic_Connector", "Device"),
        pinned_fp=("Atomic_Footprints", "Resistor_SMD"),
    )
    eeschema_before = make_window.eeschema_path.read_bytes()
    w._settings_menu.aboutToShow.emit()
    assert w._act_setup_chooser.isChecked()
    make_window.answer = YES

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert len(make_window.questions) == 1
    _window, title, text, buttons, default = make_window.questions[0]
    assert title == "Unpin Atomic libraries in KiCad?"
    assert text == (
        "These KiCad settings would change to unpin the Atomic_ libraries:\n\n"
        "Pinned symbol libraries: power, Atomic_Connector, Device -> power, Device\n"
        "Pinned footprint libraries: Atomic_Footprints, Resistor_SMD -> Resistor_SMD\n\n"
        "KiCad shows them after a restart. Change them?"
    )
    assert buttons == YES | NO
    assert default == NO

    session = _read(make_window.common_path)["session"]
    assert session["pinned_symbol_libs"] == ["power", "Device"]
    assert session["pinned_fp_libs"] == ["Resistor_SMD"]
    assert make_window.eeschema_path.read_bytes() == eeschema_before
    assert len(list((make_window.backup_root / "kicad_common" / "10.0").iterdir())) == 1
    assert not (make_window.backup_root / "eeschema").exists()
    assert "Updated KiCad's settings file (restart KiCad to apply)" in w._log._text.toPlainText()

    assert make_window.check_threads
    assert all(ident != threading.get_ident() for ident in make_window.check_threads)
    assert make_window.chooser_kwargs[-1]["unpin"] is True
    assert not w._act_setup_chooser.isChecked()
