"""Replace the installed part from the import window (Phase 22, plan 20, PART-01; D-09, D-16, T-22-48, T-22-50).

The dialog runs on real TaskWorker threads with the real planner and applier on a scratch Custom/ (no git: the commit
step is replaced by the fakes of this module, the real-git run is the slow test at the end of this file). The owner's
case is the first test: a part was imported wrong, the corrected package is imported again, the window offers the
replace, one press replaces the part and the Result view proposes the Replace commit message.

What these tests hold: the box shows only for a part that is in the target library and is never ticked by the app;
the tick, and nothing else, turns the window into a replace; the tick and the kept fields are cleared when the part, the
target library or the package changes; Replace Part is off until the answer to the newest request is there; a failed
replace is one dialog titled Replace Part with the sentence in the log and no banner; a plain install is as before.
"""

import threading
from dataclasses import replace
from pathlib import Path

import pytest
from customfixtures import digest_tree
from gitfixtures import AMPLIFIER_LIBRARY, make_new_collection, requires_git
from installfixtures import ATOMIC_PROPS, vendor_footprint, vendor_symbol_lib
from PySide6.QtCore import QSettings, Qt
from zipfixtures import STEP_BYTES, UL_ZIP, footprint_library_for, make_zip

from kicad_lib_manager import fsutil, kicad_files, settings
from kicad_lib_manager.importer.applier import apply_plan as real_apply_plan
from kicad_lib_manager.importer.commit_plan import default_message
from kicad_lib_manager.importer.commit_step import CommitProbe
from kicad_lib_manager.importer.plan import InstallResult, ToolContext
from kicad_lib_manager.importer.replace import build_replace_plan as real_build_replace_plan
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.sexpr import apply_edits
from kicad_lib_manager.widgets.import_dialog import ImportCore, ImportDialog

LIB = "Atomic_Battery_Management"
OTHER_LIB = "Atomic_Sensor_Temperature"
SHARED = footprint_library_for(LIB)
PART = "LM324N"
NEW_STEP = STEP_BYTES.replace(b"test", b"corrected")
TICK_TEXT = "Replace the installed part"


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "qsettings"))
    assert tmp_path.resolve() in Path(settings.get_settings().fileName()).resolve().parents


@pytest.fixture
def gates():
    """Events a test hands to gated fakes; every one is released at teardown so no worker outlives a test."""
    held: list[threading.Event] = []
    yield held
    for gate in held:
        gate.set()


def ready_probe(cplan, **kwargs):
    """A probe_commit fake: the commit step is unavailable, so no quick test starts git."""
    return CommitProbe(state="unavailable", reason="git is not used by this test")


def no_commit(*args, **kwargs):
    raise AssertionError("run_commit must not run in this test")


def core_with(**changes) -> ImportCore:
    fields = {
        "detect_tools": lambda kicad_fp_dir: ToolContext(),
        "downloads_dir": lambda: None,
        "kicad_running": lambda: [],
        "probe_commit": ready_probe,
        "run_commit": no_commit,
        **changes,
    }
    return replace(ImportCore(), **fields)


def package(folder: Path, name: str, *, units=1, footprint="SOIC-8", pads=("1", "2"), step=STEP_BYTES, symbol=PART) -> Path:
    """A package for one part: the symbol (units give it more pins), one footprint and one 3D model."""
    folder.mkdir(parents=True, exist_ok=True)
    members = [
        (f"{symbol}.kicad_sym", vendor_symbol_lib(symbol, units=units, props=ATOMIC_PROPS)),
        (f"{footprint}.kicad_mod", vendor_footprint(footprint, pads=pads)),
        (f"{symbol}.step", step),
    ]
    return make_zip(folder / name, members)


@pytest.fixture
def packages(tmp_path):
    """The owner's two packages of one part: the wrong first import and the corrected one."""
    folder = tmp_path / "downloads"
    return {
        "wrong": package(folder, "wrong.zip"),
        "corrected": package(folder, "corrected.zip", units=2, footprint="SOIC-14", pads=("1", "2", "3", "4"), step=NEW_STEP),
    }


@pytest.fixture
def make_dialog(qtbot, atomic_custom, tmp_path, gates):
    def make(zip_path: Path, core: ImportCore | None = None, *, library: str = LIB) -> ImportDialog:
        dialog = ImportDialog(atomic_custom.repo_root, atomic_custom, core=core or core_with(), backup_root=tmp_path / "backups")
        qtbot.addWidget(dialog)
        dialog.show()
        dialog.open_path(zip_path)
        wait_current(qtbot, dialog)
        set_library(dialog, library)
        wait_current(qtbot, dialog)
        return dialog

    return make


def wait_current(qtbot, dialog: ImportDialog, timeout: int = 30000) -> None:
    """Wait until the newest request has been built and accepted and nothing is pending."""
    qtbot.waitUntil(
        lambda: dialog._plan is not None
        and dialog._plan_gen == dialog._gen
        and dialog._building is None
        and dialog._queued is None
        and not dialog._dirty,
        timeout=timeout,
    )


def set_library(dialog: ImportDialog, name: str) -> None:
    dialog._library_combo.setEditText(name)
    dialog._library_combo.textActivated.emit(name)


def install(qtbot, dialog: ImportDialog) -> InstallResult:
    qtbot.waitUntil(lambda: dialog._install_btn.isEnabled(), timeout=30000)
    with qtbot.waitSignal(dialog.installed, timeout=60000) as blocker:
        dialog._install_btn.click()
    return blocker.args[0]


def install_wrong_part(qtbot, make_dialog, packages) -> None:
    first = make_dialog(packages["wrong"])
    install(qtbot, first)
    first.accept()


def tick_replace(qtbot, dialog: ImportDialog) -> None:
    dialog._replace_box.tick().click()
    wait_current(qtbot, dialog)


def library_file(layout) -> Path:
    return layout.symbols_dir / f"{LIB}.kicad_sym"


def add_hand_field(path: Path, name: str, value: str, symbol: str = PART) -> None:
    """Add a field to an installed symbol the way a hand edit in KiCad does (hidden, after the last field)."""
    loaded = kicad_files.parse_bytes(path.read_bytes(), path.name)
    node = kicad_files.find_symbol(loaded.root, symbol).node
    block = (
        f'(property "{name}" "{value}" (id {kicad_files.next_property_id(node)}) (at 0 0 0)\n'
        "  (effects (font (size 1.27 1.27)) hide)\n)"
    )
    edit = kicad_files.property_insert_edit(loaded.source.text, node, block, loaded.source.eol)
    path.write_bytes(fsutil.encode_source(apply_edits(loaded.source.text, [edit]), loaded.source.bom))


def fields_on_disk(path: Path, symbol: str = PART) -> dict[str, str]:
    loaded = kicad_files.parse_bytes(path.read_bytes(), path.name)
    return {p.name: p.value for p in kicad_files.list_properties(kicad_files.find_symbol(loaded.root, symbol).node)}


def preview_rows(dialog: ImportDialog) -> list[str]:
    top = dialog._preview.topLevelItem(0)
    return [top.child(i).text(0) for i in range(top.childCount())]


def logged_lines(dialog: ImportDialog) -> list[Issue]:
    lines: list[Issue] = []
    dialog.issues_logged.connect(lines.extend)
    return lines


# -- the owner's case ----------------------------------------------------------------------------------------------


def test_replace_an_installed_part(qtbot, make_dialog, packages, atomic_custom, tmp_path):
    """A wrong part is imported, the corrected package imported again: the box, the tick, Replace Part, the result."""
    install_wrong_part(qtbot, make_dialog, packages)
    library = library_file(atomic_custom)
    add_hand_field(library, "House PN", "HP-1")
    old_footprint = atomic_custom.footprints_dir / f"{SHARED}.pretty" / "SOIC-8.kicad_mod"
    assert old_footprint.is_file()

    dialog = make_dialog(packages["corrected"])
    recorded = []
    lines = logged_lines(dialog)

    # the part is in the library, so the window leads to Replace by itself; nothing is ticked and the import is as before
    assert dialog._replace_box.is_active() and not dialog._replace_box.is_replacing()
    assert dialog._replace_box.heading_text() == f"{PART} is already installed in {LIB}."
    assert dialog._replace_box.tick().text() == TICK_TEXT and not dialog._replace_box.tick().isChecked()
    assert dialog._install_btn.text() == "Install Part"
    assert dialog._conflict_rows  # an ordinary conflict (the part is there) waits for Overwrite, Rename or Skip
    assert not dialog._install_btn.isEnabled()

    tick_replace(qtbot, dialog)

    assert dialog._replace_box.is_replacing()
    assert dialog._install_btn.text() == "Replace Part" and dialog._install_btn.isEnabled()
    assert dialog._strip.text().startswith("✓ Ready to replace: ")
    assert ", 1 removed, " in dialog._strip.text()
    assert dialog._conflict_rows == {}  # the part's own symbol, footprint and 3D model are settled by the replace
    assert any(row.startswith("- ") and row.endswith("SOIC-8.kicad_mod") for row in preview_rows(dialog))
    rendered = dialog._plan
    assert rendered.is_replace and not rendered.blocked

    applied = []

    def recording_apply(plan, *, backup_root=None, progress=None):
        applied.append(plan)
        return real_apply_plan(plan, backup_root=backup_root, progress=progress)

    dialog._core = replace(dialog._core, apply_plan=recording_apply)
    result = install(qtbot, dialog)

    assert result.ok and applied == [rendered] and applied[0] is dialog._plan  # the rendered plan, nothing else
    view = dialog._result_view
    assert dialog._stack.currentWidget() is view
    assert view._banner.text() == f"✓ Replaced {PART} in {LIB}"
    assert view._removed_heading.text() == "Files removed (1)" and not view._removed_box.isHidden()
    assert [view._removed_list.item(i).text() for i in range(view._removed_list.count())] == [
        f"Custom/Footprints/{SHARED}.pretty/SOIC-8.kicad_mod"
    ]
    assert not view._backup_row.isHidden() and result.backup_dir is not None
    assert view._backup_label.full_text() == f"Backup folder: {result.backup_dir}"
    assert default_message(dialog._commit_plan).startswith(f"Replace {PART} in {LIB}\n")
    assert "Removed: SOIC-8.kicad_mod" in default_message(dialog._commit_plan)

    # the library holds the new part once, with the new footprint, and the field added by hand is still there
    fields = fields_on_disk(library)
    assert fields["Footprint"] == f"{SHARED}:SOIC-14" and fields["House PN"] == "HP-1"
    names = [ref.name for ref in kicad_files.find_symbols(kicad_files.parse_bytes(library.read_bytes(), "l").root)]
    assert names.count(PART) == 1
    assert not old_footprint.exists() and (old_footprint.with_name("SOIC-14.kicad_mod")).is_file()
    assert (atomic_custom.models_dir / f"{PART}.step").read_bytes() == NEW_STEP

    # the log: the banner's sentence first (not `Installed ...`), then the files and the backup, then the removed files
    assert [issue.text for issue in lines if issue.code.startswith("replace.")] == [
        f"Replaced {PART} in {LIB}",
        f"{len(result.touched)} files written, 1 removed. Backup: {result.backup_dir}",
        "Removed unused files: SOIC-8.kicad_mod",
    ]
    assert not any(issue.text.startswith("Installed ") for issue in lines)


def test_a_new_part_is_imported_as_before(qtbot, make_dialog, atomic_custom):
    dialog = make_dialog(UL_ZIP)
    dialog._field_edits["description"].setText("Dual N-channel MOSFET, 30 V")
    dialog._field_edits["description"].textEdited.emit("Dual N-channel MOSFET, 30 V")
    wait_current(qtbot, dialog)
    assert not dialog._replace_box.is_active() and dialog._replace_box.isHidden()
    assert dialog._install_btn.text() == "Install Part"
    assert dialog._strip.text().startswith("✓ Ready to install: ")
    lines = logged_lines(dialog)
    install(qtbot, dialog)
    assert dialog._result_view._banner.text() == f"✓ Installed CSD85301Q2 into {LIB}"
    assert dialog._result_view._removed_box.isHidden()
    assert [issue.text for issue in lines if issue.code == "install.done"] == [f"Installed CSD85301Q2 into {LIB}"]
    assert not any(issue.code.startswith("replace.") for issue in lines)


def test_the_tick_is_never_set_by_the_app_and_unticked_nothing_changes(qtbot, make_dialog, packages, atomic_custom):
    install_wrong_part(qtbot, make_dialog, packages)
    before = digest_tree(atomic_custom.custom_dir)
    dialog = make_dialog(packages["corrected"])
    assert not dialog._replace_box.tick().isChecked()
    # looking at the installed part (the box, the conflict rows, the preview) writes nothing
    assert digest_tree(atomic_custom.custom_dir) == before
    # unticked, a choice is still the ordinary conflict choice: the old end of the road is gone
    assert not dialog._plan.is_replace
    dialog._replace_box.tick().click()
    wait_current(qtbot, dialog)
    assert dialog._plan.is_replace
    dialog._replace_box.tick().click()
    wait_current(qtbot, dialog)
    assert not dialog._plan.is_replace and dialog._install_btn.text() == "Install Part"
    assert digest_tree(atomic_custom.custom_dir) == before


def test_an_identical_package_has_nothing_to_replace(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["wrong"])
    assert dialog._strip.text() == f"{PART} is already installed in {LIB}. Tick Replace the installed part to replace it."
    assert not dialog._install_btn.isEnabled()

    tick_replace(qtbot, dialog)

    assert dialog._strip.text() == f"Nothing to replace: this package is identical to {PART} in {LIB}."
    assert not dialog._install_btn.isEnabled() and dialog._install_btn.text() == "Replace Part"
    assert any(note.text() == "Nothing differs from the installed part." for note in dialog._replace_box._notes)


def test_a_different_mpn_is_refused_and_replace_part_stays_off(qtbot, make_dialog, packages, tmp_path):
    install_wrong_part(qtbot, make_dialog, packages)
    other = package(tmp_path / "downloads2", "mpn.zip", units=2)
    dialog = make_dialog(other)
    dialog._field_edits["mpn"].setText("LM324X")
    dialog._field_edits["mpn"].textEdited.emit("LM324X")
    wait_current(qtbot, dialog)
    tick_replace(qtbot, dialog)
    assert not dialog._install_btn.isEnabled()
    assert dialog._plan.blocked and any(issue.code == "replace.mpn" for issue in dialog._plan.issues)
    assert any("The MPN is different" in note.text() for note in dialog._replace_box._notes)


# -- the owner's case through the real windows, on real git ---------------------------------------------------------


@pytest.fixture
def real_window(qtbot, monkeypatch, tmp_path, _no_git_state_read, real_git_state):
    """make(root): a MainWindow on a scratch collection with the real scan, real git and its import window on real core."""
    from kicad_lib_manager import main_window
    from kicad_lib_manager.collection import Source

    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    monkeypatch.setattr(main_window, "IMPORT_BACKUP_ROOT", tmp_path / "import_backups")
    monkeypatch.setattr(main_window, "IMPORT_CORE", core_with(probe_commit=ImportCore.probe_commit, run_commit=ImportCore.run_commit))

    def make(root: Path):
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        qtbot.waitUntil(lambda: window._git_state_task is None, timeout=30000)
        return window

    return make


def import_through_the_window(qtbot, window, zip_path: Path, library: str, *, replace_it: bool):
    """Open the import window on a package, pick the library, optionally tick the replace, press the button, return the dialog."""
    window._open_import(zip_path)
    dialog = window._import_dialog
    assert dialog is not None
    wait_current(qtbot, dialog)
    set_library(dialog, library)
    wait_current(qtbot, dialog)
    if replace_it:
        assert dialog._replace_box.is_active() and not dialog._replace_box.is_replacing()  # offered, never ticked
        tick_replace(qtbot, dialog)
        assert dialog._install_btn.text() == "Replace Part"
    qtbot.waitUntil(lambda: dialog._install_btn.isEnabled(), timeout=30000)
    with qtbot.waitSignal(dialog.installed, timeout=60000):
        dialog._install_btn.click()
    return dialog


def commit_in_result(qtbot, dialog) -> None:
    """Press Commit in the Result view's commit step (real git) and close the window."""
    panel = dialog._commit_panel
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=60000)
    panel.commit_button.click()
    qtbot.waitUntil(lambda: panel.state() == "done", timeout=60000)


@pytest.mark.slow
@requires_git
def test_acceptance_a_wrong_part_imported_again_is_replaced_and_committed(qtbot, real_window, tmp_path, dialogs):
    """The owner's case: a wrong part is imported and committed, the corrected package is imported again, the window leads
    to Replace by itself, one press replaces the part, the count is read again and the Replace commit holds the change."""
    repos, root = make_new_collection(tmp_path / "git_scene")
    window = real_window(root)
    folder = tmp_path / "packages"
    wrong = package(folder, "wrong.zip", symbol="LM2904", footprint="SOIC-8")
    corrected = package(
        folder, "corrected.zip", symbol="LM2904", footprint="SOIC-14", pads=("1", "2", "3", "4"), units=2, step=NEW_STEP
    )
    # the parts of the hand test are in and committed already: only the wrong import is the news
    qtbot.waitUntil(lambda: window._git_state is not None and not window._commit_changes_btn.isHidden(), timeout=30000)
    qtbot.mouseClick(window._commit_changes_btn, Qt.MouseButton.LeftButton)
    changes = window._commit_changes_dialog
    qtbot.waitUntil(lambda: changes._panel.state() == "ready" and changes._commit_button.isEnabled(), timeout=60000)
    qtbot.mouseClick(changes._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(changes._panel.committed, timeout=60000)
    qtbot.mouseClick(changes._close_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(window._commit_changes_btn.isHidden, timeout=30000)

    # the wrong part is imported and committed from the Result view
    first = import_through_the_window(qtbot, window, wrong, AMPLIFIER_LIBRARY, replace_it=False)
    assert first._replace_box.isHidden()
    commit_in_result(qtbot, first)
    first._result_view.close_button.click()
    qtbot.waitUntil(lambda: window._import_dialog is None, timeout=30000)
    qtbot.waitUntil(window._commit_changes_btn.isHidden, timeout=30000)
    wrong_head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    assert repos.git(repos.custom, "status", "--porcelain").strip() == ""

    # the corrected package is imported again: no dead end, the replace is offered and one press does it
    second = import_through_the_window(qtbot, window, corrected, AMPLIFIER_LIBRARY, replace_it=True)
    assert second._result_view._banner.text() == f"✓ Replaced LM2904 in {AMPLIFIER_LIBRARY}"
    assert window.statusBar().currentMessage() == f"Replaced LM2904 in {AMPLIFIER_LIBRARY}"
    # the count is read again while the import window is still open, and says one part waits for its commit
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (1)", timeout=30000)
    assert not second._result_view._removed_box.isHidden()
    log = window._log._text.toPlainText()
    assert f"Replaced LM2904 in {AMPLIFIER_LIBRARY}" in log
    commit_panel = second._commit_panel
    qtbot.waitUntil(lambda: commit_panel.state() == "ready", timeout=60000)
    assert commit_panel.message().splitlines()[0] == f"Replace LM2904 in {AMPLIFIER_LIBRARY}"
    commit_in_result(qtbot, second)
    second._result_view.close_button.click()
    qtbot.waitUntil(lambda: window._import_dialog is None, timeout=30000)
    qtbot.waitUntil(window._commit_changes_btn.isHidden, timeout=30000)

    assert repos.git(repos.custom, "status", "--porcelain").strip() == ""
    assert repos.git(repos.custom, "log", "-1", "--format=%s").strip() == f"Replace LM2904 in {AMPLIFIER_LIBRARY}"
    changed = sorted(
        line.split("\t") for line in repos.git(repos.custom, "diff-tree", "--no-commit-id", "--name-status", "-r", "--no-renames", "HEAD").splitlines()
    )
    assert ["D", f"Footprints/{footprint_library_for(AMPLIFIER_LIBRARY)}.pretty/SOIC-8.kicad_mod"] in changed
    assert ["A", f"Footprints/{footprint_library_for(AMPLIFIER_LIBRARY)}.pretty/SOIC-14.kicad_mod"] in changed
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() != wrong_head
    assert dialogs.calls == []
