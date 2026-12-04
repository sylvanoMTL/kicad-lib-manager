"""Offscreen MainWindow tests for the "Pin Atomic Libraries in KiCad..." menu action (TBL-02, D-17).

Own fixture (tests do not import from other test modules): isolated QSettings, the library folder passed to MainWindow, patched
load_kicad_fp_dir / scan_all / kicad_running, and sync_kicad_chooser wrapped
to run against a synthetic KiCad config tree and backup folder in tmp_path, never the
owner's real %APPDATA% KiCad config.
"""

import json
import threading
from pathlib import Path

import path_var_seam
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QMessageBox

from kicad_lib_manager import kicad_project, kicad_setup, main_window, settings
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.models import ScanResult

# captured before the make_window fixture replaces it on the class
_REAL_ASK_CHOOSER_KICAD_OPEN = main_window.MainWindow._ask_chooser_kicad_open


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path / "qsettings"),
    )
    file_name = Path(settings.get_settings().fileName()).resolve()
    assert tmp_path.resolve() in file_name.parents


def _owner_session():
    return {"pinned_symbol_libs": [], "pinned_fp_libs": [], "remember_open_files": False}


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
    def make(sym_entries=("Atomic_Connector",), fp_entries=("Atomic_Footprints",), wait=True,
             no_dest=False):
        repo = tmp_path / "repo"
        repo.mkdir(parents=True, exist_ok=True)
        fp_dir = tmp_path / "kicad_fp"
        fp_dir.mkdir(exist_ok=True)

        # The KiCad project box starts on the last project used (D-06): the repo folder is made a project and
        # remembered, so its tables live directly in repo and the Pin tests read them there
        if not no_dest:
            make_project(repo)
            _write_tables(repo, list(sym_entries), list(fp_entries))

        config_base = tmp_path / "kicad_cfg"
        repo_str = str(repo).replace("\\", "/")
        _write_json(config_base / "10.0" / "kicad_common.json", {
            "session": _owner_session(),
            "environment": {"vars": {"KICAD_LIB_GITHUB": repo_str}},
        })
        _write_json(config_base / "10.0" / "eeschema.json", {"lib_tree": _owner_lib_tree()})
        make.config_base = config_base
        make.backup_root = tmp_path / "backups"
        make.repo = repo

        def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None, prefixes=None):
            return ScanResult()

        def fake_chooser(repo_root, dest_tables, **kwargs):
            kwargs.setdefault("running", lambda: [])
            return kicad_setup.sync_kicad_chooser(
                repo_root, dest_tables, **kwargs,
                config_base=config_base, backup_root=make.backup_root,
            )

        monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
        monkeypatch.setattr(main_window, "scan_all", fake_scan)
        monkeypatch.setattr(main_window, "sync_kicad_chooser", fake_chooser)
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

    # Patched at fixture level so no test can block on a real modal dialog;
    # tests set make.answer to choose the reply and read make.questions for the calls
    def fake_question(window, *args):
        make.questions.append((window, *args))
        return make.answer

    monkeypatch.setattr(main_window.MainWindow, "_question", fake_question)
    make.answer = QMessageBox.StandardButton.Yes
    make.questions = []
    # The Pin confirm stays the message box above; a path-variable question is the Now / After dialog (D-09)
    path_var_seam.install(monkeypatch, make.questions, lambda: make.answer)

    # The KiCad-open check runs on a worker thread: record where it ran and what it found.
    # make.running is the answer; make.running_queue (if not empty) gives one answer per check.
    make.running = []
    make.running_queue = []
    make.check_threads = []

    def fake_running():
        make.check_threads.append(threading.get_ident())
        if make.running_queue:
            return list(make.running_queue.pop(0))
        return list(make.running)

    # The chooser's KiCad-open dialog is replaced the same way as the Yes/No question, so no
    # test blocks on a real modal dialog
    make.kicad_answers = []
    make.kicad_calls = []

    def fake_ask_chooser_kicad_open(self, lines, names):
        make.kicad_calls.append((list(lines), list(names)))
        if make.kicad_answers:
            return make.kicad_answers.pop(0)
        return ConfirmAnswer.DECLINE

    monkeypatch.setattr(main_window, "kicad_running", fake_running)
    monkeypatch.setattr(main_window.MainWindow, "_ask_chooser_kicad_open", fake_ask_chooser_kicad_open)
    return make


def settle(qtbot, w):
    """Wait until the off-thread KiCad check and the chooser confirm are done."""
    qtbot.waitUntil(lambda: not w._chooser_busy, timeout=30000)


def test_setup_chooser_confirmed_writes_both_files(qtbot, make_window):
    w = make_window()
    make_window.answer = QMessageBox.StandardButton.Yes

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    common = json.loads(
        (make_window.config_base / "10.0" / "kicad_common.json").read_text(encoding="utf-8")
    )
    assert common["session"]["pinned_symbol_libs"] == ["Atomic_Connector"]
    assert common["session"]["pinned_fp_libs"] == ["Atomic_Footprints"]

    eeschema = json.loads(
        (make_window.config_base / "10.0" / "eeschema.json").read_text(encoding="utf-8")
    )
    assert "MPN" in eeschema["lib_tree"]["columns"]
    assert "Manufacturer" in eeschema["lib_tree"]["columns"]
    assert "MANUFACTURER" not in eeschema["lib_tree"]["columns"]

    assert len(make_window.questions) == 1
    _window, title, text = make_window.questions[0][0], make_window.questions[0][1], make_window.questions[0][2]
    assert title == "Pin Atomic libraries in KiCad?"
    assert text.startswith("These KiCad settings would change to pin the Atomic_ libraries:")
    for label in ("Pinned symbol libraries", "Pinned footprint libraries", "Symbol chooser columns"):
        assert label in text

    # The KiCad-open check ran off the GUI thread (REV-04 discipline)
    assert make_window.check_threads
    assert all(ident != threading.get_ident() for ident in make_window.check_threads)

    log_text = w._log._text.toPlainText()
    assert "Updated KiCad's settings file" in log_text
    assert "Updated KiCad's schematic editor settings" in log_text


def test_setup_chooser_menu_entry(qtbot, make_window):
    w = make_window()

    assert w._act_setup_chooser in w._settings_menu.actions()
    assert w._act_setup_chooser.text() == "&Pin Atomic Libraries in KiCad..."
    assert w._act_setup_chooser.shortcut() == QKeySequence("Ctrl+Shift+K")
    assert w._act_setup_chooser.toolTip() == (
        "Pin the Atomic_ libraries at the top of KiCad's library lists and show the "
        "MPN and Manufacturer columns when you place a symbol"
    )
    assert w._act_setup_chooser.statusTip() == w._act_setup_chooser.toolTip()

    w._set_scan_running(True)
    assert not w._act_setup_chooser.isEnabled()
    w._set_scan_running(False)
    assert w._act_setup_chooser.isEnabled()


# -- Task 2: KiCad open, Retry, busy guard, close during the check, no destination (D-17) --------


def test_chooser_kicad_open_change_anyway_writes(qtbot, make_window):
    make_window.running = ["eeschema", "kicad"]
    make_window.kicad_answers = [ConfirmAnswer.WRITE]
    w = make_window()

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert len(make_window.kicad_calls) == 1
    lines, names = make_window.kicad_calls[0]
    assert names == ["eeschema", "kicad"]
    assert any("Pinned symbol libraries" in line for line in lines)
    assert make_window.questions == []

    common = json.loads(
        (make_window.config_base / "10.0" / "kicad_common.json").read_text(encoding="utf-8")
    )
    assert common["session"]["pinned_symbol_libs"] == ["Atomic_Connector"]
    log_text = w._log._text.toPlainText()
    assert "KiCad is open (eeschema, kicad)" in log_text


def test_chooser_retry_then_closed_asks_yes_no(qtbot, make_window):
    make_window.running_queue = [["kicad"], []]
    make_window.kicad_answers = [ConfirmAnswer.RETRY]
    w = make_window()

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert len(make_window.kicad_calls) == 1
    assert len(make_window.questions) == 1
    assert len(make_window.check_threads) == 2
    common = json.loads(
        (make_window.config_base / "10.0" / "kicad_common.json").read_text(encoding="utf-8")
    )
    assert common["session"]["pinned_symbol_libs"] == ["Atomic_Connector"]


def test_chooser_not_now_writes_nothing(qtbot, make_window):
    make_window.answer = QMessageBox.StandardButton.No
    w = make_window()
    common_before = (make_window.config_base / "10.0" / "kicad_common.json").read_bytes()
    eeschema_before = (make_window.config_base / "10.0" / "eeschema.json").read_bytes()

    w._act_setup_chooser.trigger()
    settle(qtbot, w)

    assert (make_window.config_base / "10.0" / "kicad_common.json").read_bytes() == common_before
    assert (make_window.config_base / "10.0" / "eeschema.json").read_bytes() == eeschema_before
    assert not make_window.backup_root.exists()
    assert "The Atomic_ libraries were not pinned in KiCad (change declined)" in w._log._text.toPlainText()


def test_chooser_box_texts(qtbot, make_window):
    w = make_window()

    box, answers = w._kicad_open_box(
        None, ["eeschema", "kicad"],
        intro="These KiCad settings would change to pin the Atomic_ libraries:",
        lines=["Pinned symbol libraries: (none) -> Atomic_Connector"],
        outro="KiCad may undo them when it exits. Close KiCad, then press Retry.",
    )
    text = box.text()
    assert "KiCad is open (eeschema, kicad). These KiCad settings would change to pin the Atomic_ libraries:" in text
    assert "Pinned symbol libraries: (none) -> Atomic_Connector" in text
    assert "KiCad may undo them when it exits. Close KiCad, then press Retry." in text
    assert {b.text() for b in box.buttons()} == {"Retry", "Change anyway", "Not now"}

    # Called without the chooser keywords, today's path-variable text is unchanged
    changes = [("KICAD_LIB_GITHUB", None, "C:/repo")]
    box2, _answers2 = w._kicad_open_box(changes, ["eeschema", "kicad"])
    text2 = box2.text()
    assert "These KiCad path variables in KiCad's settings file would change:" in text2
    assert "KICAD_LIB_GITHUB: (not set) -> C:/repo" in text2
    assert "This is separate from Install Part and Generate Tables" in text2
    assert "Close KiCad, then press Retry." in text2


def test_pin_box_text_is_unchanged_by_the_path_variable_wording(qtbot, make_window, monkeypatch):
    w = make_window()
    boxes = []
    real = w._kicad_open_box

    def spy(*args, **kwargs):
        box, answers = real(*args, **kwargs)
        boxes.append(box)
        monkeypatch.setattr(box, "exec", lambda: 0)
        return box, answers

    monkeypatch.setattr(w, "_kicad_open_box", spy)
    # the make_window fixture replaces the method on the class, so call the real one by its source
    real_ask = _REAL_ASK_CHOOSER_KICAD_OPEN
    real_ask(w, ["Pinned symbol libraries: (none) -> Atomic_Connector"], ["kicad"])
    (box,) = boxes
    text = box.text()
    assert "Install Part" not in text and "Generate Tables" not in text
    assert text == (
        "KiCad is open (kicad). These KiCad settings would change to pin the Atomic_ libraries:\n\n"
        "Pinned symbol libraries: (none) -> Atomic_Connector\n\n"
        "KiCad may undo them when it exits. Close KiCad, then press Retry."
    )


def test_second_click_starts_no_second_check(qtbot, make_window, monkeypatch):
    w = make_window()
    gate = threading.Event()

    def gated_running():
        make_window.check_threads.append(threading.get_ident())
        gate.wait(5)
        return []

    monkeypatch.setattr(main_window, "kicad_running", gated_running)
    try:
        w._act_setup_chooser.trigger()
        w._act_setup_chooser.trigger()
    finally:
        gate.set()
    settle(qtbot, w)

    assert len(make_window.check_threads) == 1
    assert len(make_window.questions) == 1


def test_close_waits_for_chooser_check(qtbot, make_window, monkeypatch):
    w = make_window()
    w.show()
    gate = threading.Event()

    def gated_running():
        gate.wait(5)
        return []

    monkeypatch.setattr(main_window, "kicad_running", gated_running)
    try:
        w._act_setup_chooser.trigger()
        w.close()
        # The check is still held: the window stays, nothing was asked
        assert w.isVisible()
        assert make_window.questions == []
    finally:
        gate.set()
    qtbot.waitUntil(lambda: not w.isVisible(), timeout=30000)


def test_no_destination_writes_nothing(qtbot, make_window):
    w = make_window(no_dest=True)

    w._act_setup_chooser.trigger()

    assert not w._chooser_busy
    sentence = (
        "No KiCad project picked, so the Atomic_ libraries were not pinned in KiCad. "
        "Press Browse... and pick a project."
    )
    assert main_window._NO_DEST_CHOOSER_TEXT == sentence
    assert sentence in w._log._text.toPlainText()
    assert make_window.check_threads == []


class _StatusDialog:
    """Stands in for the open migration window: it only keeps what its status line was given."""

    def __init__(self):
        self.statuses = []

    def set_result_status(self, text, severity):
        self.statuses.append((text, severity))


def _settings_bytes(config_base: Path) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(config_base.rglob("*")) if p.is_file()}


def test_pin_refuses_a_box_without_a_usable_project(qtbot, make_window, monkeypatch, tmp_path, dialogs):
    w = make_window(no_dest=True)
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", make_window.config_base)
    before = _settings_bytes(make_window.config_base)

    # An empty box: the sentence is logged and recorded in one dialog and no check starts
    w._act_setup_chooser.trigger()
    assert not w._chooser_busy
    assert make_window.check_threads == []
    assert [(c.title, c.lines, c.level) for c in dialogs.calls] == [
        ("Pin Atomic Libraries in KiCad", (main_window._NO_DEST_CHOOSER_TEXT,), "warning"),
    ]
    assert main_window._NO_DEST_CHOOSER_TEXT in w._log._text.toPlainText()

    # KiCad's global settings folder, a plain folder and a folder with two projects: line A's sentence, no mark
    plain = tmp_path / "plain"
    plain.mkdir()
    two = tmp_path / "two"
    two.mkdir()
    (two / "a.kicad_pro").write_text("{}\n", encoding="utf-8")
    (two / "b.kicad_pro").write_text("{}\n", encoding="utf-8")
    for folder in (make_window.config_base / "10.0", plain, two):
        del dialogs.calls[:]
        w._dest_combo.setEditText(str(folder))
        state = kicad_project.resolve(str(folder), w._global_folders())
        sentence = kicad_project.state_line(state)
        assert sentence and "⚠" not in sentence

        w._act_setup_chooser.trigger()

        assert not w._chooser_busy
        assert [(c.title, c.lines, c.level) for c in dialogs.calls] == [
            ("Pin Atomic Libraries in KiCad", (sentence,), "warning"),
        ]
        assert sentence in w._log._text.toPlainText()
    assert make_window.check_threads == []
    assert _settings_bytes(make_window.config_base) == before
    assert not make_window.backup_root.exists()

    # With the migration window open the dialog goes over it and its status line shows the sentence
    migration = _StatusDialog()
    w._migration_dialog = migration
    del dialogs.calls[:]
    w._act_setup_chooser.trigger()
    w._migration_dialog = None
    assert [c.parent for c in dialogs.calls] == [migration]
    assert migration.statuses == [(sentence, main_window.Severity.WARNING)]


def test_pin_reads_the_resolved_project(qtbot, make_window, make_project, tmp_path, monkeypatch):
    w = make_window()
    other = make_project(tmp_path / "other", remember=False)
    seen = []
    real = main_window.sync_kicad_chooser

    def spy(repo_root, dest, **kwargs):
        seen.append(dest)
        return real(repo_root, dest, **kwargs)

    monkeypatch.setattr(main_window, "sync_kicad_chooser", spy)
    # Typed into the box, not confirmed: the press still resolves it
    w._dest_combo.setEditText(str(other))
    w._act_setup_chooser.trigger()
    settle(qtbot, w)
    assert [Path(d) for d in seen] == [other]


def test_pin_outcomes_show_dialogs(qtbot, make_window, monkeypatch, dialogs):
    title = "Pin Atomic Libraries in KiCad"

    def run(*issues):
        w = make_window()
        monkeypatch.setattr(main_window, "sync_kicad_chooser", lambda *a, **k: list(issues))
        del dialogs.calls[:]
        w._act_setup_chooser.trigger()
        settle(qtbot, w)
        return [(c.title, c.lines, c.level, c.done) for c in dialogs.calls]

    def issue(severity, code, text):
        return main_window.Issue(severity, code, text)

    S = main_window.Severity
    assert run(issue(S.WARNING, "chooser.no_tables", "No lists.")) == [(title, ("No lists.",), "warning", True)]
    assert run(issue(S.WARNING, "chooser.kicad_running", "KiCad is open.")) == [
        (title, ("KiCad is open.",), "warning", True),
    ]
    assert run(issue(S.WARNING, "chooser.not_found", "Not found.")) == [(title, ("Not found.",), "warning", False)]
    assert run(
        issue(S.WARNING, "chooser.no_tables", "No lists."), issue(S.WARNING, "chooser.not_found", "Not found."),
    ) == [(title, ("No lists.", "Not found."), "warning", False)]
    assert run(issue(S.ERROR, "chooser.verify_failed", "Verify failed.")) == [
        (title, ("Verify failed.",), "error", False),
    ]
    # The user's own answers and a success show nothing
    assert run(issue(S.INFO, "chooser.declined", "Declined.")) == []
    assert run(issue(S.SUCCESS, "chooser.written", "Done.")) == []
