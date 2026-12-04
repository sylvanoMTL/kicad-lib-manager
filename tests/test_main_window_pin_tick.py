"""Offscreen MainWindow tests for the tick on "Pin Atomic Libraries in KiCad..." and the Unpin
click (D-12, UI-SPEC Amendment 2).

Own fixture (tests do not import from other test modules): isolated QSettings, the library folder
passed to MainWindow, patched load_kicad_fp_dir / scan_all / kicad_running, and the Pin step and
the tick read wrapped to run against a synthetic KiCad config tree and backup folder in tmp_path,
never the owner's real KiCad config.
"""

import json
import shutil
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


# -- Task 2: every tick state, the fresh read at the press, Unpin's gates and dialogs ---------


ALL_SYM = ("power", "Atomic_Connector", "Device")
ALL_FP = ("Atomic_Footprints", "Resistor_SMD")
UNPIN_TITLE = "Unpin Atomic Libraries in KiCad"
UNPIN_QUESTION = "Unpin Atomic libraries in KiCad?"
PIN_QUESTION = "Pin Atomic libraries in KiCad?"


def _log_text(w) -> str:
    return w._log._text.toPlainText()


def _set_pins(make, sym, fp, **extra_vars):
    data = _read(make.common_path)
    data["session"]["pinned_symbol_libs"] = list(sym)
    data["session"]["pinned_fp_libs"] = list(fp)
    data["environment"]["vars"].update(extra_vars)
    _write_json(make.common_path, data)


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _confirm_box(qtbot, w, text: str):
    """Put text in the KiCad project box and let the off-thread project check answer (the tick follows it)."""
    w._dest_combo.setEditText(text)
    w._resolve_project()
    qtbot.waitUntil(lambda: w._project_check is None, timeout=30000)


def _tick(w) -> bool:
    w._settings_menu.aboutToShow.emit()
    return w._act_setup_chooser.isChecked()


def test_tick_follows_the_settings_menu_read(qtbot, make_window, tmp_path):
    # every Atomic_ library pinned: the tick
    w = make_window(pinned_sym=ALL_SYM, pinned_fp=ALL_FP)
    assert _tick(w) is True

    # it changes only through the read: the file changes, the menu does not open
    _set_pins(make_window, (), ())
    assert w._act_setup_chooser.isChecked() is True
    assert _tick(w) is False

    # partly pinned: the symbol library but not Atomic_Footprints
    _set_pins(make_window, ALL_SYM, ("Resistor_SMD",))
    assert _tick(w) is False

    # all pinned again, then a folder that is no project in the box
    _set_pins(make_window, ALL_SYM, ALL_FP)
    assert _tick(w) is True
    plain = tmp_path / "plain"
    plain.mkdir()
    _confirm_box(qtbot, w, str(plain))
    assert _tick(w) is False
    _confirm_box(qtbot, w, "")
    assert _tick(w) is False
    _confirm_box(qtbot, w, str(make_window.repo))
    assert _tick(w) is True

    # KiCad's settings unreadable, then missing
    make_window.common_path.write_text("{ not json", encoding="utf-8")
    assert _tick(w) is False
    shutil.rmtree(make_window.config_base)
    assert _tick(w) is False


def test_tick_is_off_with_no_project_and_with_no_atomic_library(qtbot, make_window):
    w = make_window(pinned_sym=ALL_SYM, pinned_fp=ALL_FP, no_dest=True)
    assert _tick(w) is False

    w = make_window(sym_entries=("Device",), fp_entries=(), pinned_sym=ALL_SYM, pinned_fp=ALL_FP)
    assert _tick(w) is False


def test_tick_read_runs_on_the_gui_thread_and_says_nothing(qtbot, make_window, dialogs):
    w = make_window(pinned_sym=ALL_SYM, pinned_fp=ALL_FP)
    files = _snapshot(make_window.config_base)
    log_before = _log_text(w)
    del make_window.read_threads[:]

    for _ in range(10):
        w._settings_menu.aboutToShow.emit()

    assert len(make_window.read_threads) == 10
    assert set(make_window.read_threads) == {threading.get_ident()}
    assert _log_text(w) == log_before
    assert dialogs.calls == []
    assert _snapshot(make_window.config_base) == files
    assert not make_window.backup_root.exists()

    w._chooser_busy = True
    del make_window.read_threads[:]
    w._settings_menu.aboutToShow.emit()
    assert make_window.read_threads == []
    w._chooser_busy = False


def test_menu_open_never_probes_the_project_folder(qtbot, make_window, monkeypatch):
    # WR-03: opening the Settings menu is not an action the user started; a project on a dead drive must not
    # freeze the window. The tick follows the state the off-thread project check already holds.
    w = make_window(pinned_sym=ALL_SYM, pinned_fp=ALL_FP)
    resolves = []
    real_resolve = main_window.kicad_project.resolve

    def spy(*args, **kwargs):
        resolves.append(args)
        return real_resolve(*args, **kwargs)

    monkeypatch.setattr(main_window.kicad_project, "resolve", spy)

    assert _tick(w) is True
    assert resolves == []

    # text typed and not yet confirmed (no check has answered for it): no tick, still no probe
    w._dest_combo.setEditText(str(make_window.repo / "typed"))
    assert w._project_text != w._dest_text()
    assert _tick(w) is False
    assert resolves == []

    # a state that is not a project: no tick
    w._dest_combo.setEditText(str(make_window.repo))
    w._project = main_window.kicad_project.ProjectState(main_window.kicad_project.EMPTY)
    w._project_text = w._dest_text()
    assert _tick(w) is False
    assert resolves == []

    # the press keeps its own fresh read
    make_window.answer = NO
    w._act_setup_chooser.trigger()
    settle(qtbot, w)
    assert resolves


def test_declined_unpin_keeps_the_tick(qtbot, make_window, dialogs):
    w = make_window(pinned_sym=ALL_SYM, pinned_fp=ALL_FP)
    files = _snapshot(make_window.config_base)
    assert _tick(w) is True
    make_window.answer = NO

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert [q[1] for q in make_window.questions] == [UNPIN_QUESTION]
    assert _snapshot(make_window.config_base) == files
    assert not make_window.backup_root.exists()
    assert "The Atomic_ libraries were not unpinned in KiCad (change declined)" in _log_text(w)
    assert dialogs.calls == []
    assert w._act_setup_chooser.isChecked() is True


def test_partial_click_pins_the_rest_and_ticks(qtbot, make_window):
    w = make_window(pinned_sym=("Atomic_Connector",), pinned_fp=())
    assert _tick(w) is False
    make_window.answer = YES

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    (question,) = make_window.questions
    assert question[1] == PIN_QUESTION
    assert "Symbol chooser columns" in question[2]
    assert _read(make_window.common_path)["session"]["pinned_fp_libs"] == ["Atomic_Footprints"]
    columns = _read(make_window.eeschema_path)["lib_tree"]["columns"]
    assert "MPN" in columns and "Manufacturer" in columns and "MANUFACTURER" not in columns
    assert w._act_setup_chooser.isChecked() is True


def test_press_decides_from_a_fresh_read(qtbot, make_window):
    # the tick shown, then the file loses its pins: the press asks Pin's question
    w = make_window(pinned_sym=ALL_SYM, pinned_fp=ALL_FP)
    assert _tick(w) is True
    _set_pins(make_window, (), ())
    make_window.answer = NO
    w._act_setup_chooser.trigger()
    settle(qtbot, w)
    assert [q[1] for q in make_window.questions] == [PIN_QUESTION]

    # no tick shown, then the file holds every pin: the press asks Unpin's question
    del make_window.questions[:]
    assert _tick(w) is False
    _set_pins(make_window, ALL_SYM, ALL_FP)
    w._act_setup_chooser.trigger()
    settle(qtbot, w)
    assert [q[1] for q in make_window.questions] == [UNPIN_QUESTION]


def test_nothing_to_unpin_after_the_press(qtbot, make_window, dialogs):
    w = make_window(pinned_sym=ALL_SYM, pinned_fp=ALL_FP)
    assert _tick(w) is True
    # KiCad's file changes after the press, while the KiCad check runs
    make_window.running_hook = lambda: _set_pins(make_window, ("power", "Device"), ("Resistor_SMD",))

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert make_window.questions == []
    assert "The Atomic_ libraries are not pinned in KiCad; nothing to change" in _log_text(w)
    assert dialogs.calls == []
    assert w._act_setup_chooser.isChecked() is False


def _all_pinned(make_window, **kwargs):
    return make_window(pinned_sym=("Atomic_Connector",), pinned_fp=("Atomic_Footprints",), **kwargs)


def test_unpin_with_kicad_open_asks_retry(qtbot, make_window):
    make_window.running_queue = [["kicad"], []]
    make_window.kicad_answers = [ConfirmAnswer.RETRY]
    w = _all_pinned(make_window)
    assert _tick(w) is True

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert len(make_window.kicad_calls) == 1
    assert make_window.kicad_calls[0][2] == {"unpin": True}
    assert [q[1] for q in make_window.questions] == [UNPIN_QUESTION]
    assert len(make_window.check_threads) == 2
    session = _read(make_window.common_path)["session"]
    assert session["pinned_symbol_libs"] == [] and session["pinned_fp_libs"] == []
    assert w._act_setup_chooser.isChecked() is False


def test_unpin_with_kicad_open_change_anyway_warns(qtbot, make_window, dialogs):
    make_window.running = ["kicad"]
    make_window.kicad_answers = [ConfirmAnswer.WRITE]
    w = _all_pinned(make_window)

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert make_window.questions == []
    session = _read(make_window.common_path)["session"]
    assert session["pinned_symbol_libs"] == [] and session["pinned_fp_libs"] == []
    assert "KiCad is open (kicad); it may pin them again when it exits." in _log_text(w)
    assert [(c.title, c.level, c.done) for c in dialogs.calls] == [(UNPIN_TITLE, "warning", True)]


def test_unpin_with_kicad_open_not_now_keeps_the_tick(qtbot, make_window, dialogs):
    make_window.running = ["kicad"]
    make_window.kicad_answers = [ConfirmAnswer.DECLINE]
    w = _all_pinned(make_window)
    files = _snapshot(make_window.config_base)

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert _snapshot(make_window.config_base) == files
    assert dialogs.calls == []
    assert w._act_setup_chooser.isChecked() is True


def test_unpin_kicad_open_box_text(qtbot, make_window, monkeypatch):
    w = make_window()
    boxes = []
    real = w._kicad_open_box

    def spy(*args, **kwargs):
        box, answers = real(*args, **kwargs)
        boxes.append(box)
        monkeypatch.setattr(box, "exec", lambda: 0)
        return box, answers

    monkeypatch.setattr(w, "_kicad_open_box", spy)
    _REAL_ASK_CHOOSER_KICAD_OPEN(w, ["Pinned symbol libraries: Atomic_Connector -> (none)"], ["kicad"], unpin=True)
    (box,) = boxes
    assert box.text() == (
        "KiCad is open (kicad). These KiCad settings would change to unpin the Atomic_ libraries:\n\n"
        "Pinned symbol libraries: Atomic_Connector -> (none)\n\n"
        "KiCad may undo them when it exits. Close KiCad, then press Retry."
    )


def test_unpin_refusals_show_unpin_dialogs(qtbot, make_window, dialogs, tmp_path):
    w = _all_pinned(make_window)
    assert _tick(w) is True
    before = _snapshot(make_window.config_base)

    # a git worktree
    (make_window.repo / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    w._act_setup_chooser.trigger()
    settle(qtbot, w)
    (call,) = dialogs.calls
    assert call.title == UNPIN_TITLE and call.level == "warning"
    (line,) = call.lines
    assert line.startswith("Not unpinning the Atomic_ libraries in KiCad: the library folder")
    assert line in _log_text(w)
    assert make_window.questions == []
    assert _snapshot(make_window.config_base) == before
    assert w._act_setup_chooser.isChecked() is True
    (make_window.repo / ".git").unlink()

    # KICAD_LIB_GITHUB naming another folder
    del dialogs.calls[:]
    other = str(tmp_path / "other checkout").replace("\\", "/")
    _set_pins(make_window, ("Atomic_Connector",), ("Atomic_Footprints",), KICAD_LIB_GITHUB=other)
    before = _snapshot(make_window.config_base)
    w._act_setup_chooser.trigger()
    settle(qtbot, w)
    (call,) = dialogs.calls
    assert call.title == UNPIN_TITLE
    (line,) = call.lines
    assert line.startswith("Not unpinning the Atomic_ libraries in KiCad: this app is working on")
    assert line in _log_text(w)
    assert make_window.questions == []
    assert _snapshot(make_window.config_base) == before
    assert w._act_setup_chooser.isChecked() is True


def test_unpin_outcomes_show_dialogs(qtbot, make_window, monkeypatch, dialogs):
    def run(*issues):
        w = make_window()
        seen = []

        def fake(*args, **kwargs):
            seen.append(kwargs)
            return list(issues)

        monkeypatch.setattr(main_window, "atomic_libraries_pinned", lambda *a, **k: True)
        monkeypatch.setattr(main_window, "sync_kicad_chooser", fake)
        del dialogs.calls[:]
        w._act_setup_chooser.trigger()
        settle(qtbot, w)
        assert seen and seen[0]["unpin"] is True
        return [(c.title, c.lines, c.level, c.done) for c in dialogs.calls]

    def issue(severity, code, text):
        return main_window.Issue(severity, code, text)

    S = main_window.Severity
    assert run(issue(S.WARNING, "chooser.kicad_running", "KiCad is open.")) == [
        (UNPIN_TITLE, ("KiCad is open.",), "warning", True),
    ]
    assert run(issue(S.WARNING, "chooser.not_found", "Not found.")) == [
        (UNPIN_TITLE, ("Not found.",), "warning", False),
    ]
    assert run(issue(S.ERROR, "chooser.verify_failed", "Verify failed.")) == [
        (UNPIN_TITLE, ("Verify failed.",), "error", False),
    ]
    assert run(issue(S.INFO, "chooser.unpin_declined", "Declined.")) == []
    assert run(issue(S.INFO, "chooser.unpin_ok", "Nothing.")) == []
    assert run(issue(S.SUCCESS, "chooser.written", "Done.")) == []


def test_busy_press_keeps_the_tick_and_starts_nothing(qtbot, make_window, monkeypatch):
    w = _all_pinned(make_window)
    assert _tick(w) is True
    gate = threading.Event()

    def gated_running():
        make_window.check_threads.append(threading.get_ident())
        gate.wait(5)
        return []

    monkeypatch.setattr(main_window, "kicad_running", gated_running)
    make_window.answer = NO
    try:
        w._act_setup_chooser.trigger()
        reads = len(make_window.read_threads)
        w._act_setup_chooser.trigger()
        assert len(make_window.read_threads) == reads
        assert w._act_setup_chooser.isChecked() is True
    finally:
        gate.set()
    settle(qtbot, w)

    assert len(make_window.check_threads) == 1
    assert [q[1] for q in make_window.questions] == [UNPIN_QUESTION]
    assert w._act_setup_chooser.isChecked() is True


@pytest.mark.parametrize("pinned", [True, False])
def test_step_ends_cleanly_when_its_question_raises(qtbot, make_window, monkeypatch, pinned):
    # WR-04: a failure inside the step must not leave it busy for the session, and the error is not swallowed
    w = _all_pinned(make_window) if pinned else make_window()
    assert _tick(w) is pinned

    fake_question = main_window.MainWindow._question
    failures = []

    def boom(self, *args):
        if not failures:
            failures.append(1)
            raise RuntimeError("the question could not open")
        return fake_question(self, *args)

    monkeypatch.setattr(main_window.MainWindow, "_question", boom)
    refreshes = []
    real_refresh = main_window.MainWindow._refresh_library_actions
    monkeypatch.setattr(
        main_window.MainWindow, "_refresh_library_actions",
        lambda self: (refreshes.append(self._chooser_busy), real_refresh(self))[1],
    )
    with qtbot.capture_exceptions() as caught:
        w._act_setup_chooser.trigger()
        qtbot.waitUntil(lambda: not w._chooser_busy, timeout=30000)

    assert w._chooser_busy is False
    assert refreshes[-1] is False  # the actions were refreshed after the step ended
    assert w._act_setup_chooser.isChecked() is pinned  # the tick shows the real state again
    assert [type(error[1]) for error in caught] == [RuntimeError]
    assert w._switch_refusal() is None  # nothing keeps a folder switch refused

    # the next press works
    make_window.answer = NO
    w._act_setup_chooser.trigger()
    settle(qtbot, w)
    assert make_window.questions


def test_migration_pin_button_never_unpins(qtbot, make_window):
    w = make_window(pinned_sym=("power", "Atomic_Connector"), pinned_fp=("Atomic_Footprints",))
    make_window.answer = YES

    w._on_setup_chooser()
    settle(qtbot, w)

    (question,) = make_window.questions
    assert question[1] == PIN_QUESTION
    assert "Symbol chooser columns" in question[2]
    session = _read(make_window.common_path)["session"]
    assert session["pinned_symbol_libs"] == ["power", "Atomic_Connector"]
    assert session["pinned_fp_libs"] == ["Atomic_Footprints"]
    assert "MPN" in _read(make_window.eeschema_path)["lib_tree"]["columns"]
