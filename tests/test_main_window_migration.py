"""Offscreen MainWindow tests for wiring the migration window into the menu (D-13, D-24).

Own fixture (tests do not import from other test modules): isolated QSettings, the library folder passed to MainWindow, patched
load_kicad_fp_dir / scan_all / kicad_running / sync_kicad_path_vars (same
isolation as tests/test_main_window.py), plus a real Custom/Symbols folder so
migration_reason() finds (or does not find) something to migrate, and MigrationDialog
replaced by a lightweight fake that records its construction and connections instead of
reading a real inventory or opening a real Qt window -- migration_dialog.py's own
behavior is covered by tests/test_migration_dialog*.py.
"""

import os
import threading
from pathlib import Path

import path_var_seam
import pytest
from dataclasses import replace

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QDialog, QMessageBox

from kicad_lib_manager import kicad_project, kicad_setup, library_scanner, main_window, settings
from kicad_lib_manager.importer.migration.applier import MigrationResult
from kicad_lib_manager.importer.migration.gate import GateOutcome
from kicad_lib_manager.importer.migration.inventory import Inventory
from kicad_lib_manager.importer.migration.plan import MigrationPlan, PartPlan
from kicad_lib_manager.importer.migration.precheck import Precheck
from kicad_lib_manager.importer.plan import PartText, ToolContext
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.models import FootprintLibrary, Issue, ScanResult, Severity, SymbolLibrary
from kicad_lib_manager.widgets.migration_dialog import MigrationCore, MigrationDialog as RealMigrationDialog


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path / "qsettings"),
    )
    file_name = Path(settings.get_settings().fileName()).resolve()
    assert tmp_path.resolve() in file_name.parents


class FakeMigrationDialog(QDialog):
    """Stands in for the real MigrationDialog: records construction/connections only.

    migration_dialog.py's own behavior (the preview, Run, the Result view) is tested in
    tests/test_migration_dialog*.py; these tests only need the signals and status methods
    the main window wires against.
    """

    help_requested = Signal()
    migrated = Signal(object)
    generate_requested = Signal()
    setup_chooser_requested = Signal()
    destination_changed = Signal(str)
    issues_logged = Signal(list)
    atomic_check_requested = Signal(str, str)

    instances: list["FakeMigrationDialog"] = []

    def __init__(self, repo_root, kicad_fp_dir, *, core=None, identity_core=None, show_guide=None, parent=None):
        super().__init__(parent)
        self.repo_root = repo_root
        self.kicad_fp_dir = kicad_fp_dir
        self.core = core
        self.identity_core = identity_core  # what the Commit step's Git Name and Email... window opens with (plan 22-10)
        self.show_guide = show_guide
        self._running = False
        self._committing = False
        self.opened = False
        self.destinations: list[str] = []
        self.notes: list[str | None] = []
        self.folders: list[str] = []
        self.statuses: list[tuple[str, Severity]] = []
        FakeMigrationDialog.instances.append(self)

    def set_destination(self, text: str, note: str | None = None, *, folder: str = ""):
        self.destinations.append(text)
        self.notes.append(note)
        self.folders.append(folder)

    def set_result_status(self, text: str, severity: Severity):
        self.statuses.append((text, severity))

    def is_running(self) -> bool:
        return self._running

    def is_committing(self) -> bool:
        return self._committing

    def is_busy(self) -> bool:
        return self._running or self._committing

    def open(self):
        self.opened = True
        super().open()


@pytest.fixture(autouse=True)
def _reset_fake_dialogs():
    FakeMigrationDialog.instances = []
    yield
    FakeMigrationDialog.instances = []


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, make_project):
    def make(
        results, repo=None, wait=True,
        symbols=("IC_LDO_TI",), pretty_dirs=(), bak_files=(),
    ):
        repo = Path(repo) if repo is not None else tmp_path / "repo"
        make_project(repo)  # the library folder is also the KiCad project the lists are written into
        repo.mkdir(parents=True, exist_ok=True)
        fp_dir = tmp_path / "kicad_fp"
        fp_dir.mkdir(exist_ok=True)

        custom_symbols = repo / "Custom" / "Symbols"
        custom_footprints = repo / "Custom" / "Footprints"
        custom_symbols.mkdir(parents=True, exist_ok=True)
        custom_footprints.mkdir(parents=True, exist_ok=True)
        # Real files on disk, so migration_reason() finds (or does not find) something to
        # migrate exactly as it would in the real repo (D-13); listing-only, so an empty
        # .kicad_sym stub is enough
        for stem in symbols:
            (custom_symbols / f"{stem}.kicad_sym").write_text(
                "(kicad_symbol_lib)\n", encoding="utf-8"
            )
        for stem in pretty_dirs:
            (custom_footprints / f"{stem}.pretty").mkdir(parents=True, exist_ok=True)
        for name in bak_files:
            (custom_symbols / name).write_text("", encoding="utf-8")

        queue = list(results)

        def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None, prefixes=None):
            item = queue.pop(0) if len(queue) > 1 else queue[0]
            return item() if callable(item) else item

        # The real sync runs, but only against a synthetic KiCad tree and backup folder in tmp_path
        config_base = tmp_path / "kicad_cfg"
        config_base.mkdir(exist_ok=True)

        def fake_sync(repo_root, **kwargs):
            kwargs.setdefault("running", lambda: [])
            return library_scanner.sync_kicad_path_vars(
                repo_root, **kwargs, config_base=config_base, backup_root=tmp_path / "backups",
            )

        def fake_chooser(repo_root, dest_tables, **kwargs):
            kwargs.setdefault("running", lambda: [])
            return kicad_setup.sync_kicad_chooser(
                repo_root, dest_tables, **kwargs,
                config_base=config_base, backup_root=tmp_path / "backups",
            )

        # D-26: the checkout check must never read the owner's real %APPDATA% KiCad config
        monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
        monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
        monkeypatch.setattr(main_window, "scan_all", fake_scan)
        monkeypatch.setattr(main_window, "sync_kicad_path_vars", fake_sync)
        monkeypatch.setattr(main_window, "sync_kicad_chooser", fake_chooser)
        monkeypatch.setattr(main_window, "MigrationDialog", FakeMigrationDialog)
        make.repo = repo
        make.config_base = config_base
        w = main_window.MainWindow(repo)
        qtbot.addWidget(w)
        if wait:
            qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
        return w

    make.repo = None
    make.config_base = None

    # Patched at fixture level so no test can block on a real modal dialog
    def fake_question(window, *args):
        make.questions.append((window, *args))
        return make.answer

    monkeypatch.setattr(main_window.MainWindow, "_question", fake_question)
    make.answer = QMessageBox.StandardButton.Yes
    make.questions = []
    # The path-variable question is the Now / After dialog (D-09): it records into the same list
    path_var_seam.install(monkeypatch, make.questions, lambda: make.answer)

    make.running = []

    def fake_running():
        return list(make.running)

    def fake_ask_kicad_open(self, changes, names):
        return ConfirmAnswer.DECLINE

    monkeypatch.setattr(main_window, "kicad_running", fake_running)
    monkeypatch.setattr(main_window.MainWindow, "_ask_kicad_open", fake_ask_kicad_open)
    return make


def settle(qtbot, w):
    """Wait until the scan and the off-thread KiCad check / path-variable question are done."""
    qtbot.waitUntil(lambda: w._worker is None and not w._path_var_busy, timeout=30000)


# The Result view's status after a Generate of the two Atomic_ symbol libraries and Atomic_Footprints (the project is "proj")
WROTE_ATOMIC = "Wrote the library lists of proj: 2 symbol and 1 footprint library."


def _managed_table(tag, entries):
    lines = [f"({tag}", "  (version 7)"]
    for name, rel in entries:
        lines.append(
            f'  (lib (name "{name}")(type "KiCad")'
            f'(uri "${{KICAD_LIB_GITHUB}}/{rel}")(options "")(descr ""))'
        )
    lines.append(")")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _v1_result():
    sym = SymbolLibrary(
        nickname="IC_LDO_TI", rel_path="Custom/Symbols/IC_LDO_TI.kicad_sym",
        source="Custom", selected=True,
    )
    fp = FootprintLibrary(
        nickname="IC_LDO_TI", rel_path="Custom/Footprints/IC_LDO_TI.pretty",
        source="Custom", selected=True,
    )
    return ScanResult(symbol_libs=[sym], footprint_libs=[fp])


def _atomic_result():
    sym1 = SymbolLibrary(
        nickname="Atomic_Connector", rel_path="Custom/Symbols/Atomic_Connector.kicad_sym",
        source="Custom",
    )
    sym2 = SymbolLibrary(
        nickname="Atomic_LED", rel_path="Custom/Symbols/Atomic_LED.kicad_sym",
        source="Custom",
    )
    fp_lib = FootprintLibrary(
        nickname="Atomic_Footprints", rel_path="Custom/Footprints/Atomic_Footprints.pretty",
        source="Custom",
    )
    return ScanResult(symbol_libs=[sym1, sym2], footprint_libs=[fp_lib])


# -- Task 1: migrate, rescan, Generate: the new Atomic_ libraries reach the tables -----------
# (D-13, D-24, P-01)


def test_generate_after_migration_keeps_atomic_libraries(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sym-lib-table").write_bytes(
        _managed_table("sym_lib_table", [("IC_LDO_TI", "Custom/Symbols/IC_LDO_TI.kicad_sym")])
    )
    (repo / "fp-lib-table").write_bytes(
        _managed_table("fp_lib_table", [("IC_LDO_TI", "Custom/Footprints/IC_LDO_TI.pretty")])
    )

    w = make_window([_v1_result(), _atomic_result()], repo=repo)

    assert {lib.rel_path for lib in w._scan_result.symbol_libs if lib.selected} == {
        "Custom/Symbols/IC_LDO_TI.kicad_sym",
    }

    w._open_migration()
    assert len(FakeMigrationDialog.instances) == 1
    dialog = FakeMigrationDialog.instances[0]
    assert dialog.opened
    assert dialog.repo_root == repo

    dialog.migrated.emit(object())
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)

    assert {lib.rel_path for lib in w._scan_result.symbol_libs if lib.selected} == {
        "Custom/Symbols/Atomic_Connector.kicad_sym", "Custom/Symbols/Atomic_LED.kicad_sym",
    }
    assert {lib.rel_path for lib in w._scan_result.footprint_libs if lib.selected} == {
        "Custom/Footprints/Atomic_Footprints.pretty",
    }
    log_text = w._log._text.toPlainText()
    assert "Selected 3 Atomic_ libraries for Generate Tables" in log_text

    dialog.generate_requested.emit()
    settle(qtbot, w)

    sym_table = (repo / "sym-lib-table").read_text(encoding="utf-8")
    fp_table = (repo / "fp-lib-table").read_text(encoding="utf-8")
    assert '(lib (name "Atomic_Connector")' in sym_table
    assert '(lib (name "Atomic_LED")' in sym_table
    assert "IC_LDO_TI" not in sym_table
    assert '(lib (name "Atomic_Footprints")' in fp_table
    assert "IC_LDO_TI" not in fp_table

    log_text = w._log._text.toPlainText()
    assert (
        "Removed 1 symbol library from the library lists of proj because it is no longer in your collection: "
        "IC_LDO_TI. Parts from it stop loading in this project."
    ) in log_text
    assert (
        "Removed 1 footprint library from the library lists of proj because it is no longer in your collection: "
        "IC_LDO_TI. Parts from it stop loading in this project."
    ) in log_text
    assert "removed stale entry" not in log_text
    assert (
        "The old library names were removed from the library lists; KiCad projects that used "
        "them need the relink steps in MIGRATION-ATOMIC.md"
    ) in log_text


def test_generate_requested_during_rescan_waits(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sym-lib-table").write_bytes(
        _managed_table("sym_lib_table", [("IC_LDO_TI", "Custom/Symbols/IC_LDO_TI.kicad_sym")])
    )
    (repo / "fp-lib-table").write_bytes(
        _managed_table("fp_lib_table", [("IC_LDO_TI", "Custom/Footprints/IC_LDO_TI.pretty")])
    )

    gate = threading.Event()

    def atomic_result_gated():
        gate.wait(5)
        return _atomic_result()

    w = make_window([_v1_result(), atomic_result_gated], repo=repo)

    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]

    dialog.migrated.emit(object())
    qtbot.waitUntil(lambda: w._worker is not None, timeout=30000)

    dialog.generate_requested.emit()
    log_text = w._log._text.toPlainText()
    assert "Generate Tables runs when the rescan finishes" in log_text
    # Not written yet: the rescan (and the selection it carries) has not finished
    assert '(lib (name "Atomic_Connector")' not in (
        repo / "sym-lib-table"
    ).read_text(encoding="utf-8")

    gate.set()
    settle(qtbot, w)

    sym_table = (repo / "sym-lib-table").read_text(encoding="utf-8")
    assert '(lib (name "Atomic_Connector")' in sym_table
    # Generate ran exactly once after the scan finished (one "Generating the library lists" line)
    log_text = w._log._text.toPlainText()
    assert log_text.count("Generating the library lists of proj (") == 1


# -- Task 2: enable rule, exclusion with the importer, chooser hand-off, closing -------------
# (D-13, D-17)


def test_migrate_enabled_only_with_v1_libraries(qtbot, make_window, tmp_path):
    w1 = make_window([ScanResult()], repo=tmp_path / "repo1", symbols=("IC_LDO_TI",))
    assert w1._act_migrate.isEnabled()

    w2 = make_window(
        [ScanResult()], repo=tmp_path / "repo2",
        symbols=("Atomic_Connector",), pretty_dirs=("Atomic_Footprints",),
    )
    assert not w2._act_migrate.isEnabled()
    assert w2._act_migrate.toolTip() == main_window._NOTHING_TO_MIGRATE
    assert w2._act_migrate.statusTip() == main_window._NOTHING_TO_MIGRATE

    w3 = make_window(
        [ScanResult()], repo=tmp_path / "repo3",
        symbols=("Atomic_Connector",), pretty_dirs=("Atomic_Footprints",),
        bak_files=("Old.bak",),
    )
    assert w3._act_migrate.isEnabled()

    w3._set_scan_running(True)
    assert not w3._act_migrate.isEnabled()
    w3._set_scan_running(False)
    assert w3._act_migrate.isEnabled()


def test_import_and_migration_exclude_each_other(qtbot, make_window):
    w = make_window([ScanResult()])

    w._open_migration()
    assert len(FakeMigrationDialog.instances) == 1
    dialog = FakeMigrationDialog.instances[0]

    w._open_import()
    assert w._import_dialog is None
    assert "Close the migration window before importing." in w._log._text.toPlainText()

    dialog.reject()
    qtbot.waitUntil(lambda: w._migration_dialog is None, timeout=30000)

    w._import_dialog = object()  # simulate the import dialog being open
    try:
        w._open_migration()
        assert len(FakeMigrationDialog.instances) == 1  # no second dialog was created
        assert "Close the import window before migrating." in w._log._text.toPlainText()
    finally:
        w._import_dialog = None


def test_chooser_button_runs_the_menu_action(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "sym-lib-table").write_bytes(_managed_table("sym_lib_table", []))
    (repo / "fp-lib-table").write_bytes(_managed_table("fp_lib_table", []))
    w = make_window([ScanResult()], repo=repo)

    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]

    dialog.setup_chooser_requested.emit()
    assert w._chooser_busy
    qtbot.waitUntil(lambda: not w._chooser_busy, timeout=30000)


def test_close_blocked_while_migration_runs(qtbot, make_window):
    w = make_window([ScanResult()])
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    dialog._running = True

    event = QCloseEvent()
    w.closeEvent(event)
    assert not event.isAccepted()
    assert w._migration_dialog is dialog

    dialog._running = False
    event2 = QCloseEvent()
    w.closeEvent(event2)
    assert event2.isAccepted()
    assert w._migration_dialog is None


# -- Gap G-13-1-g: the Result view shows and changes the Destination (13-28, D-24) -------------


def _real_dialog_core(tmp_path, pick):
    """A migration core for the real dialog: one part, an empty gate, a successful apply, no Custom/ read."""
    part = PartPlan(
        key=("Custom/Symbols/IC_LDO_TI.kicad_sym", "U1"),
        source_library="IC_LDO_TI",
        target_library="Atomic_Connector",
        suggestion=None,
        old_name="U1",
        new_name="P1",
        mpn="P1",
        parent=None,
        footprint_old="",
        footprint_new="",
        footprint_target="shared",
        model_files=(),
        field_changes=(),
        generated_text=PartText(),
        part_text=PartText(),
        issues=(),
    )

    def plan_for(inventory, choices, ctx):
        return MigrationPlan(
            layout=inventory.layout, parts=(part,), ops=(), library_map=(), symbol_renames=(),
            footprint_links=(), model_renames=(), leftovers=(), families=(), conflicts=(),
            removed_libraries=(), bak_files=(), map_text="Old -> New\n", issues=(),
        )

    def inventory_for(layout):
        return Inventory(
            layout=layout, parts=(), footprints=(), models=(), model_linkers={}, bak_files=(),
            symbol_libraries=(), footprint_libraries=(), issues=(),
        )

    return replace(
        MigrationCore(),
        check_custom=lambda custom_dir, repo_root: Precheck(True, (), "head", "main", ""),
        read_inventory=inventory_for,
        detect_tools=lambda kicad_fp_dir: ToolContext(),
        prepare_context=lambda inventory, tools, kicad_fp_dir, progress=None: "ctx",
        build_plan=plan_for,
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        fingerprints=lambda inventory: {},
        load_draft=lambda path, repo_root: Issue(Severity.INFO, "draft.none", "No saved migration draft yet."),
        draft_file=lambda repo_root: tmp_path / "draft.json",
        checkout_mismatch=lambda repo_root: None,
        kicad_running=lambda: [],
        ask_kicad_open=lambda parent, names: ConfirmAnswer.DECLINE,
        ensure_tag=lambda custom_dir, repo_root: [],
        apply=lambda plan, **kw: MigrationResult(True, (), (), (), None, plan, {}),
        pick_project=pick,
    )


def test_real_result_view_changes_the_destination_end_to_end(
    qtbot, make_window, monkeypatch, tmp_path, make_project
):
    repo = tmp_path / "repo"
    missing = tmp_path / "gone"
    picked = make_project(tmp_path / "picked")
    picks = []

    def fake_pick(parent, start):
        picks.append((parent, start))
        return str(picked)

    w = make_window([_v1_result(), _atomic_result()], repo=repo)
    monkeypatch.setattr(main_window, "MigrationDialog", RealMigrationDialog)
    monkeypatch.setattr(main_window, "MIGRATION_CORE", _real_dialog_core(tmp_path, fake_pick))
    w._dest_combo.setCurrentText(str(missing))
    w._on_dest_changed()

    w._open_migration()
    dialog = w._migration_dialog
    assert isinstance(dialog, RealMigrationDialog)
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._result_page, timeout=30000)
    settle(qtbot, w)
    qtbot.waitUntil(lambda: not w._pending_migration, timeout=30000)
    settle(qtbot, w)
    assert dialog.windowModality() == Qt.WindowModality.WindowModal

    # The Result view shows the typed folder with the amber note of its state
    assert dialog.destination_text() == str(missing)
    assert not dialog._dest_note.isHidden()
    assert dialog._dest_note.text() == "This folder does not exist. Press Browse... and pick a KiCad project."

    # Generate writes nothing and the Result view says why
    dialog._generate_btn.click()
    assert not missing.exists()
    assert dialog._result_status.text() == (
        f"The folder {missing} does not exist. Press Browse... and pick a KiCad project."
    )
    assert not dialog._result_status.isHidden()

    # Browse... changes the main window's Destination and shows the new folder
    dialog._browse_dest_btn.click()
    assert picks and picks[0][0] is dialog
    assert picks[0][1] == str(tmp_path / "gone")  # it starts in the folder the box held
    # the pick is resolved off the GUI thread: the box shows the project when the answer is in
    qtbot.waitUntil(lambda: w._project_check is None, timeout=30000)
    assert w._dest_combo.currentText() == "proj (picked)"  # two projects named proj
    qtbot.waitUntil(lambda: dialog.destination_text() == f"proj ({picked})", timeout=30000)
    assert dialog._dest_note.isHidden()
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    # the pick is answered and its ticks are read before Generate runs (CR-01)
    qtbot.waitUntil(lambda: w._ticks_for == os.path.normcase(str(picked / "proj.kicad_pro")), timeout=30000)

    # Generate again: the tables go to the picked folder and the Result view reports it
    dialog._generate_btn.click()
    settle(qtbot, w)
    assert '(lib (name "Atomic_Connector")' in (picked / "sym-lib-table").read_text(encoding="utf-8")
    assert dialog._result_status.text() == WROTE_ATOMIC
    assert dialog.windowModality() == Qt.WindowModality.WindowModal


def test_destination_changed_in_the_result_view_is_used_by_generate(qtbot, make_window, tmp_path, make_project):
    repo = tmp_path / "repo"
    new = make_project(tmp_path / "newdest")
    w = make_window([_v1_result(), _atomic_result()], repo=repo)
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    assert dialog.destinations == [f"proj ({repo})"]
    assert dialog.notes == [None]
    assert dialog.folders == [str(repo)]

    dialog.migrated.emit(object())
    settle(qtbot, w)

    dialog.destination_changed.emit(str(new))
    # the pick is resolved off the GUI thread; the box and the recent list follow its answer
    qtbot.waitUntil(lambda: w._project_check is None, timeout=30000)
    assert w._dest_combo.currentText() == "proj (newdest)"  # two projects named proj
    assert settings.load_dest_history()[0] == str(new / "proj.kicad_pro")
    # echoed back once the main window has resolved the picked project
    qtbot.waitUntil(lambda: dialog.destinations[-1] == f"proj ({new})", timeout=30000)
    assert dialog.notes[-1] is None
    assert dialog.folders[-1] == str(new)
    # the pick is answered and its ticks are read before Generate runs (CR-01)
    qtbot.waitUntil(lambda: w._ticks_for == os.path.normcase(str(new / "proj.kicad_pro")), timeout=30000)

    dialog.generate_requested.emit()
    settle(qtbot, w)
    assert '(lib (name "Atomic_Connector")' in (new / "sym-lib-table").read_text(encoding="utf-8")
    assert dialog.statuses[-1] == (WROTE_ATOMIC, Severity.SUCCESS)


def test_folder_without_a_project_is_noted_and_refused_in_the_result_view(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    plain = tmp_path / "plain"
    plain.mkdir()
    w = make_window([_v1_result(), _atomic_result()], repo=repo)
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    dialog.migrated.emit(object())
    settle(qtbot, w)

    w._dest_combo.setCurrentText(str(plain))
    w._on_dest_changed()
    qtbot.waitUntil(lambda: dialog.notes[-1] == kicad_project.NOT_A_PROJECT_NOTE_TEXT, timeout=30000)
    assert dialog.destinations[-1] == str(plain)
    assert dialog.folders[-1] == str(plain)

    dialog.generate_requested.emit()
    assert dialog.statuses[-1] == (kicad_project.NOT_A_PROJECT_TEXT, Severity.ERROR)
    assert not (plain / "sym-lib-table").exists()


def test_blank_destination_is_reported_in_the_result_view(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    w = make_window([_v1_result(), _atomic_result()], repo=repo)
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    w._dest_combo.setCurrentText("")
    w._on_dest_changed()
    assert dialog.destinations[-1] == ""
    assert dialog.notes[-1] == kicad_project.EMPTY_NOTE_TEXT

    dialog.generate_requested.emit()
    assert dialog.statuses[-1] == (kicad_project.NO_PROJECT_TEXT, Severity.WARNING)
    assert not (repo / "sym-lib-table").exists()
    assert kicad_project.NO_PROJECT_TEXT in w._log._text.toPlainText()

    dialog.setup_chooser_requested.emit()
    assert dialog.statuses[-1] == (main_window._NO_DEST_CHOOSER_TEXT, Severity.WARNING)


def test_deferred_generate_is_reported_in_the_result_view(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    gate = threading.Event()

    def atomic_result_gated():
        gate.wait(5)
        return _atomic_result()

    w = make_window([_v1_result(), atomic_result_gated], repo=repo)
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    dialog.migrated.emit(object())
    qtbot.waitUntil(lambda: w._worker is not None, timeout=30000)

    dialog.generate_requested.emit()
    assert dialog.statuses == [("Generate Tables runs when the rescan finishes", Severity.INFO)]

    gate.set()
    settle(qtbot, w)
    assert dialog.statuses[-1] == (WROTE_ATOMIC, Severity.SUCCESS)


def test_open_project_is_reported_in_the_result_view_in_its_severity(qtbot, make_window, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    w = make_window([_v1_result(), _atomic_result()], repo=repo)
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    dialog.migrated.emit(object())
    settle(qtbot, w)
    (repo / "~proj.kicad_pro.lck").write_text('{"username": "me", "hostname": "PC1"}', encoding="utf-8")
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    monkeypatch.setattr(kicad_project, "process_check", lambda: ["kicad"])

    dialog.generate_requested.emit()

    assert dialog.statuses[-1] == (kicad_project.PROJECT_OPEN_TEXT, Severity.WARNING)
    assert not (repo / "sym-lib-table").exists()


def test_migration_generate_dialog_is_over_the_migration_window(qtbot, make_window, tmp_path, monkeypatch, dialogs):
    repo = tmp_path / "repo"
    w = make_window([_v1_result(), _atomic_result()], repo=repo)
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    dialog.migrated.emit(object())
    settle(qtbot, w)
    (repo / "~proj.kicad_pro.lck").write_text('{"username": "me", "hostname": "PC1"}', encoding="utf-8")
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    monkeypatch.setattr(kicad_project, "process_check", lambda: ["kicad"])
    dialogs.calls.clear()

    dialog.generate_requested.emit()

    assert [(c.parent, c.title, c.lines, c.level) for c in dialogs.calls] == [
        (dialog, "Generate Tables", (kicad_project.PROJECT_OPEN_TEXT,), "warning"),
    ]
    assert dialog.statuses[-1] == (kicad_project.PROJECT_OPEN_TEXT, Severity.WARNING)


def test_shadowing_line_is_appended_to_the_result_views_status(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    w = make_window([_v1_result(), _atomic_result()], repo=repo)
    # KiCad's global symbol list already holds Atomic_LED
    global_folder = make_window.config_base / "10.0"
    global_folder.mkdir(parents=True)
    (global_folder / "sym-lib-table").write_bytes(
        _managed_table("sym_lib_table", [("Atomic_LED", "Custom/Symbols/Atomic_LED.kicad_sym")])
    )
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    dialog.migrated.emit(object())
    settle(qtbot, w)

    dialog.generate_requested.emit()
    settle(qtbot, w)

    shadow = "KiCad's global lists also hold 1 of these libraries; this project uses its own row: Atomic_LED."
    assert dialog.statuses[-1] == (f"{WROTE_ATOMIC} {shadow}", Severity.WARNING)
    # a second run finds nothing to change: the info line is raised to a warning by the shadowing line
    dialog.generate_requested.emit()
    settle(qtbot, w)
    assert dialog.statuses[-1] == (
        f"The library lists of proj are already up to date: 2 symbol and 1 footprint library. {shadow}",
        Severity.WARNING,
    )


def test_migration_window_is_window_modal(qtbot, make_window):
    w = make_window([ScanResult()])
    w._open_migration()
    dialog = FakeMigrationDialog.instances[0]
    assert dialog.isModal()
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
