"""Delete Part in the main window (Phase 22, plan 18; D-13 to D-16, PART-02): from the tree to the result and every refusal.

The quick tests build a scratch collection with real files and run the real scan, plan and delete (no Git: the Commit
step of the result then says it is unavailable); the slow ones use real Git (`real_git_state`) so the count after the
delete and the commit are the real ones. Every delete happens in a collection a test built, with the backups in a
folder the test owns, and no real modal loop can run (`_no_real_delete_dialog`).
"""

import threading
from pathlib import Path

import pytest
from customfixtures import digest_tree
from deletefixtures import LIB, SHARED, make_layout, part, write_files, write_library
from gitfixtures import make_new_collection
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from kicad_lib_manager import fsutil, gitstate, main_window
from kicad_lib_manager.collection import Source
from kicad_lib_manager.importer import applier, delete_part
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.widgets.delete_part_dialog import DeletePartDialog
from kicad_lib_manager.widgets.part_deleted_dialog import PartDeletedDialog

REG = "Atomic_Regulator_Linear"
LONE = "Atomic_Lonely"
SHARED_LIB = "Atomic_Shared"
NESTED = "Atomic_Nested"
SELECT_TIP = "Select one part of Custom in the Symbols list first."
DELETE_TIP = "Delete the selected part from its library in Custom. You are asked first."
NOT_COMMITTED = (
    "Not committed yet: the deleted part stays as an uncommitted change in Custom. "
    "Use Git > Commit Changes... to commit it."
)


@pytest.fixture(autouse=True)
def _no_real_delete_dialog(request, monkeypatch):
    """A real exec() of the question or of the result window fails the test at once instead of hanging until the timeout.

    Built like conftest's _no_real_path_vars_dialog: the app opens both with open(); an exec() is a regression.
    """
    titles = []

    def refuse(self, *args, **kwargs):
        titles.append(self.windowTitle())
        raise AssertionError(f"{request.node.nodeid} opened a real modal loop ({self.windowTitle()!r}): use open()")

    monkeypatch.setattr(DeletePartDialog, "exec", refuse)
    monkeypatch.setattr(PartDeletedDialog, "exec", refuse)
    yield
    assert not titles


def build_scene(tmp_path: Path) -> RepoLayout:
    """Custom with: two parts with their own files, a lone part, two parts sharing a footprint and a part of a subfolder."""
    layout = make_layout(tmp_path)
    write_library(layout, LIB, part("LM324N"), part("LM358N"))
    write_files(layout, "LM324N")
    write_files(layout, "LM358N")
    write_library(layout, LONE, part("LONE"))
    write_files(layout, "LONE")
    write_library(layout, SHARED_LIB, part("SH1", footprint="SHARED_FP"), part("SH2", footprint="SHARED_FP"))
    write_files(layout, "SHARED_FP")
    write_library(layout, NESTED, part("LM324N", footprint="NESTED_FP"), folder=layout.symbols_dir / "Sub")
    write_files(layout, "NESTED_FP")
    return layout


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, _no_git_state_read):
    """make(layout=None): a MainWindow on a scratch collection with the real scan; backups go to tmp_path/backups."""
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])
    monkeypatch.setattr(main_window, "DELETE_BACKUP_ROOT", tmp_path / "backups")

    def make(layout: RepoLayout | None = None, *, root: Path | None = None):
        root = root if root is not None else (layout or build_scene(tmp_path / "scene")).repo_root
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        qtbot.waitUntil(lambda: window._git_state_task is None, timeout=30000)
        return window

    make.backups = tmp_path / "backups"
    return make


def part_row(window, library: str, name: str):
    """The part row `name` under the library row of `library` (its file name without the suffix)."""
    for rel_path, item in window._tree._sym_items.items():
        if Path(rel_path).stem == library:
            for index in range(item.childCount()):
                if item.child(index).text(0) == name:
                    return item.child(index)
    raise AssertionError(f"no row {name} in {library}: {sorted(window._tree._sym_items)}")


def select(window, item):
    window._tree._sym_tree.clearSelection()
    window._tree._sym_tree.setCurrentItem(item)
    window._tree._sym_tree.scrollToItem(item)


def log_lines(window) -> list[str]:
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


def open_question(qtbot, window, library: str, name: str, *, from_menu: bool = False) -> DeletePartDialog:
    item = part_row(window, library, name)
    select(window, item)
    if from_menu:
        assert window._act_delete_part.isEnabled()
        window._act_delete_part.trigger()
    else:
        window._tree.delete_part_requested.emit(*window._tree.selected_part())
    qtbot.waitUntil(lambda: window._delete_dialog is not None, timeout=20000)
    return window._delete_dialog


def press_delete(qtbot, dialog):
    qtbot.mouseClick(dialog.delete_button(), Qt.MouseButton.LeftButton)


def wait_result(qtbot, window) -> PartDeletedDialog:
    qtbot.waitUntil(lambda: window._deleted_dialog is not None, timeout=30000)
    return window._deleted_dialog


def wait_free(qtbot, window):
    qtbot.waitUntil(
        lambda: window._delete_phase is None and window._worker is None and window._own_worker is None
        and not window._scan_running,
        timeout=30000,
    )


def custom_digest(layout: RepoLayout) -> dict[str, str]:
    return digest_tree(layout.custom_dir)


# -- the item, the entry and their tips -------------------------------------------------------------------------------


def test_the_item_follows_the_selection_and_needs_no_git(qtbot, make_window):
    window = make_window()
    # the guard answers "no Git found": every Git item is greyed out, and Delete Part is not one of them
    assert not window._act_commit_changes.isEnabled()
    assert window._act_delete_part.text() == "Delete &Part..."
    assert not window._act_delete_part.isEnabled()
    assert window._act_delete_part.toolTip() == window._act_delete_part.statusTip() == SELECT_TIP
    assert window._act_delete_part.shortcut().isEmpty()

    select(window, part_row(window, LIB, "LM324N"))
    assert window._act_delete_part.isEnabled()
    assert window._act_delete_part.toolTip() == window._act_delete_part.statusTip() == DELETE_TIP

    # a library row, or nothing, is not a part
    select(window, window._tree._sym_items[f"Custom/Symbols/{LIB}.kicad_sym"])
    assert not window._act_delete_part.isEnabled() and window._act_delete_part.toolTip() == SELECT_TIP
    window._tree._sym_tree.clearSelection()
    assert not window._act_delete_part.isEnabled()


def test_the_entry_of_the_right_click_menu_carries_the_state_of_the_item(qtbot, make_window):
    window = make_window()
    item = part_row(window, LIB, "LM324N")
    entry = window._tree._build_context_menu(window._tree._sym_tree, item).actions()[-1]
    assert entry.text() == "Delete Part..." and entry.isEnabled()
    window._scan_running = True
    window._refresh_delete_part_action()
    entry = window._tree._build_context_menu(window._tree._sym_tree, item).actions()[-1]
    assert not entry.isEnabled() and entry.toolTip() == gitstate.BUSY_SCAN
    window._scan_running = False
    window._refresh_delete_part_action()
    assert window._tree._build_context_menu(window._tree._sym_tree, item).actions()[-1].isEnabled()


@pytest.mark.parametrize(
    "setup, tip",
    [
        (lambda w: setattr(w, "_scan_running", True), gitstate.BUSY_SCAN),
        (lambda w: setattr(w, "_import_dialog", object()), gitstate.BUSY_IMPORT),
        (lambda w: setattr(w, "_migration_dialog", object()), gitstate.BUSY_MIGRATION),
        (lambda w: setattr(w, "_catalog_busy", lambda: True), gitstate.BUSY_CATALOG),
    ],
    ids=["scan", "import window", "migration window", "catalog"],
)
def test_a_stale_trigger_while_busy_is_one_information_dialog_with_the_tip_and_the_log_line(
    qtbot, make_window, dialogs, setup, tip
):
    window = make_window()
    select(window, part_row(window, LIB, "LM324N"))
    before = custom_digest(RepoLayout.for_repo(window._root))
    try:
        setup(window)
        window._refresh_delete_part_action()
        assert not window._act_delete_part.isEnabled() and window._act_delete_part.toolTip() == tip
        window._open_delete_part()
        window._tree.delete_part_requested.emit(*window._tree.selected_part())
        assert [(c.title, c.lines, c.level) for c in dialogs.calls] == [("Delete Part", (tip,), "info")] * 2
        assert log_lines(window).count(tip) == 2
        assert window._delete_dialog is None and window._delete_phase is None
    finally:
        for name in ("_scan_running", "_import_dialog", "_migration_dialog"):
            setattr(window, name, False if name == "_scan_running" else None)
        window.__dict__.pop("_catalog_busy", None)
    assert custom_digest(RepoLayout.for_repo(window._root)) == before


# -- the question and Keep Part ---------------------------------------------------------------------------------------


def test_the_question_lists_what_goes_and_keep_part_writes_nothing_and_logs_nothing(qtbot, make_window, dialogs, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    before, log_before = custom_digest(layout), log_lines(window)

    dialog = open_question(qtbot, window, LIB, "LM324N")
    assert dialog.lead_text() == f"Delete LM324N from {LIB}?"
    assert [what for what, _where in dialog.rows()] == ["Symbol", "Footprint", "3D model"]
    assert dialog.keep_button().isDefault() and dialog.focusWidget() is dialog.keep_button()
    assert window._delete_phase == "question" and not window._act_delete_part.isEnabled()

    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    qtbot.waitUntil(lambda: window._delete_dialog is None, timeout=5000)
    wait_free(qtbot, window)
    assert custom_digest(layout) == before
    assert log_lines(window) == log_before
    assert dialogs.calls == [] and window._deleted_dialog is None
    assert backup_folders(make_window.backups) == []
    assert window._act_delete_part.isEnabled() is True  # the part is still selected and the window is free again


# -- the whole path, without Git --------------------------------------------------------------------------------------


def test_delete_without_git_removes_the_files_keeps_the_backup_and_the_commit_step_says_it_is_unavailable(
    qtbot, make_window, dialogs, tmp_path
):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    lib_path = layout.symbols_dir / f"{LIB}.kicad_sym"
    kept_text_before = lib_path.read_text(encoding="utf-8")
    # a tick of another library survives the delete
    scan = window._scan_result
    ticked = next(lib for lib in scan.symbol_libs if lib.nickname == SHARED_LIB)
    ticked.selected = True
    window._populate_tree(scan)
    window._progress = None  # the start scan's window is over; a later one would set it again

    dialog = open_question(qtbot, window, LIB, "LM324N", from_menu=True)
    assert dialog.plan().uncommitted  # no Git, so only the backup keeps it
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)

    # the files: the symbol left the library, its footprint and 3D model are gone, every other file is as before
    assert "LM324N" not in lib_path.read_text(encoding="utf-8") and "LM358N" in lib_path.read_text(encoding="utf-8")
    assert not (layout.footprints_dir / f"{SHARED}.pretty" / "LM324N.kicad_mod").exists()
    assert not (layout.models_dir / "LM324N.step").exists()
    assert (layout.footprints_dir / f"{SHARED}.pretty" / "LM358N.kicad_mod").exists() and (layout.models_dir / "LM358N.step").exists()
    assert kept_text_before != lib_path.read_text(encoding="utf-8")
    # the backup holds the three originals
    folders = backup_folders(make_window.backups)
    assert len(folders) == 1 and sorted(f.name for f in folders[0].iterdir()) == [
        f"{LIB}.kicad_sym_backup_1", "LM324N.kicad_mod_backup_1", "LM324N.step_backup_1",
    ]
    # the trees: the part is gone, the other library and its tick are kept, no Loading Libraries window opened
    wait_free(qtbot, window)
    assert "LM324N" not in [part_row_name for part_row_name in rows_of(window, LIB)] and "LM358N" in rows_of(window, LIB)
    assert window._progress is None
    assert next(lib for lib in window._scan_result.symbol_libs if lib.nickname == SHARED_LIB).selected
    # the log and the result window
    assert f"Deleted LM324N from {LIB}" in log_lines(window)
    # the log keeps where the copy is, also after the result window has closed (T-22-58)
    assert any(" kept for other parts. Backup: " in line and line.endswith(folders[0].name) for line in log_lines(window))
    assert result_window.windowTitle() == "Part Deleted - KiCad Library Manager"
    assert result_window.isModal() is True
    qtbot.waitUntil(lambda: result_window.commit_panel().state() == "unavailable", timeout=30000)
    assert result_window.commit_panel().message().splitlines()[0] == f"Remove LM324N from {LIB}"
    assert dialogs.calls == []
    # Close
    result_window.result_view().close_button.click()
    qtbot.waitUntil(lambda: window._deleted_dialog is None, timeout=5000)


def backup_folders(root: Path) -> list[Path]:
    """The folders the app made under its backup root (installs/<time>_<library>)."""
    return [folder for folder in root.glob("*/*") if folder.is_dir()] if root.exists() else []


def rows_of(window, library: str) -> list[str]:
    for rel_path, item in window._tree._sym_items.items():
        if Path(rel_path).stem == library:
            return [item.child(i).text(0) for i in range(item.childCount())]
    return []


def test_only_the_part_of_the_row_goes_never_one_of_the_same_name_elsewhere(qtbot, make_window, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    nested = layout.symbols_dir / "Sub" / f"{NESTED}.kicad_sym"
    top = layout.symbols_dir / f"{LIB}.kicad_sym"
    top_before = top.read_bytes()

    dialog = open_question(qtbot, window, NESTED, "LM324N")
    assert dialog.rows()[0] == ("Symbol", f"LM324N in Custom/Symbols/Sub/{NESTED}.kicad_sym")
    press_delete(qtbot, dialog)
    wait_result(qtbot, window)

    assert not nested.exists()  # the lone part of that file: the library file goes with it
    assert top.read_bytes() == top_before  # the LM324N of the other library is untouched
    assert (layout.footprints_dir / f"{SHARED}.pretty" / "LM324N.kicad_mod").exists()
    assert not (layout.footprints_dir / f"{SHARED}.pretty" / "NESTED_FP.kicad_mod").exists()


def test_the_last_part_takes_the_library_with_it_and_every_surface_agrees(qtbot, make_window, dialogs, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    select(window, part_row(window, LONE, "LONE"))
    window._act_delete_part.trigger()
    qtbot.waitUntil(lambda: window._delete_dialog is not None, timeout=20000)
    dialog = window._delete_dialog
    assert [what for what, _where in dialog.rows()][-1] == "Library file"
    assert dialog.consequence_texts()[-1].startswith(f"This is the last part of {LONE}, so the library file is deleted too.")
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)
    wait_free(qtbot, window)

    assert not (layout.symbols_dir / f"{LONE}.kicad_sym").exists()
    assert f"Custom/Symbols/{LONE}.kicad_sym" not in window._tree._sym_items
    assert LONE not in [lib.nickname for lib in window._scan_result.symbol_libs]
    status = (
        f"{LONE} was deleted because this was its last part. "
        "Press Generate Tables to remove it from the library lists of your KiCad project."
    )
    assert result_window.result_view().status_text("library_list") == f"Library list: {status}"
    assert status in log_lines(window)
    assert dialogs.calls == []  # the Part Deleted window is the surface: no extra box
    # the file tree of the other libraries is unchanged
    assert (layout.symbols_dir / f"{LIB}.kicad_sym").exists()


def test_the_status_row_of_a_library_that_stays_counts_its_parts(qtbot, make_window, tmp_path):
    window = make_window()
    dialog = open_question(qtbot, window, LIB, "LM358N")
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)
    assert result_window.result_view().status_text("library_list") == f"Library list: {LIB} now holds 1 part."


def test_a_shared_footprint_stays_and_the_result_says_which_parts_use_it(qtbot, make_window, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    dialog = open_question(qtbot, window, SHARED_LIB, "SH1")
    assert dialog.kept_lines()[0] == "The footprint SHARED_FP stays: SH2 also uses it."
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)
    assert (layout.footprints_dir / f"{SHARED}.pretty" / "SHARED_FP.kicad_mod").exists()
    view = result_window.result_view()
    assert view._kept_list.count() == 2 and "also used by SH2" in view._kept_list.item(0).text()
    assert view._files_heading.text() == "Files deleted (1)" and view._kept_heading.text() == "Files kept (2)"


# -- refusals ----------------------------------------------------------------------------------------------------------


def test_a_part_that_is_no_longer_in_the_file_is_refused_with_one_dialog_and_nothing_is_written(
    qtbot, make_window, dialogs, tmp_path
):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    select(window, part_row(window, LIB, "LM324N"))
    write_library(layout, LIB, part("LM358N"))  # the file changed on disk after the scan
    before = custom_digest(layout)

    window._act_delete_part.trigger()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=20000)
    wait_free(qtbot, window)

    sentence = f"LM324N is no longer in {LIB}. Rescan the libraries, then try again."
    call = dialogs.calls[0]
    assert (call.title, call.lines, call.level) == ("Delete Part", (sentence,), "warning")
    assert sentence in log_lines(window)
    assert window._delete_dialog is None and window._deleted_dialog is None
    assert custom_digest(layout) == before and backup_folders(make_window.backups) == []


def test_a_part_other_parts_are_built_on_is_refused_with_the_names(qtbot, make_window, dialogs, tmp_path):
    layout = make_layout(tmp_path / "scene")
    write_library(layout, LIB, part("BASE"), part("CHILD"))
    library = layout.symbols_dir / f"{LIB}.kicad_sym"
    # CHILD is derived from BASE: an `extends` property in its block
    text = library.read_text(encoding="utf-8")
    child = text.index('(symbol "CHILD"')
    text = text[:child] + text[child:].replace('(symbol "CHILD"', '(symbol "CHILD"\n    (extends "BASE")', 1)
    library.write_text(text, encoding="utf-8", newline="")
    window = make_window(layout)
    select(window, part_row(window, LIB, "BASE"))
    window._act_delete_part.trigger()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=20000)
    sentence = "BASE is the base of CHILD, so it cannot be deleted on its own. Delete those parts first, or keep it."
    assert (dialogs.calls[0].title, dialogs.calls[0].lines, dialogs.calls[0].level) == ("Delete Part", (sentence,), "warning")
    assert sentence in log_lines(window)
    wait_free(qtbot, window)
    assert window._delete_dialog is None


def test_a_file_that_gained_a_user_after_the_question_stops_the_delete_before_anything_changes(
    qtbot, make_window, dialogs, tmp_path
):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    dialog = open_question(qtbot, window, LIB, "LM324N")
    # another part now links the footprint that was going to be deleted
    write_library(layout, REG, part("NEWCOMER", footprint="LM324N"))
    before = custom_digest(layout)

    press_delete(qtbot, dialog)
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_free(qtbot, window)

    assert dialogs.calls[0].title == "Delete Part" and dialogs.calls[0].level == "warning"
    assert dialogs.calls[0].lines[0].startswith("Another part now uses ")
    assert dialogs.calls[0].lines[0].endswith("Nothing was changed. Rescan the libraries, then try again.")
    assert dialogs.calls[0].lines[0] in log_lines(window)
    assert custom_digest(layout) == before
    assert window._deleted_dialog is None
    assert backup_folders(make_window.backups) == []


def test_a_library_file_changed_between_the_question_and_the_press_refuses(qtbot, make_window, dialogs, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    dialog = open_question(qtbot, window, LIB, "LM324N")
    library = layout.symbols_dir / f"{LIB}.kicad_sym"
    library.write_bytes(library.read_bytes().replace(b"Test part LM358N", b"Edited meanwhile"))
    before = custom_digest(layout)

    press_delete(qtbot, dialog)
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_free(qtbot, window)

    assert dialogs.calls[0].lines == (
        f"{LIB}.kicad_sym changed since you were asked. Nothing was changed. Rescan the libraries, then try again.",
    )
    assert dialogs.calls[0].level == "warning" and window._deleted_dialog is None
    assert custom_digest(layout) == before


@pytest.mark.parametrize("step", ["write", "delete"])
def test_a_failed_delete_is_one_dialog_with_the_sentence_every_file_is_back_and_no_result_window(
    qtbot, make_window, dialogs, tmp_path, monkeypatch, step
):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    dialog = open_question(qtbot, window, LIB, "LM324N")
    before = custom_digest(layout)
    if step == "write":
        real = fsutil.atomic_write_bytes
        monkeypatch.setattr(
            fsutil, "atomic_write_bytes",
            lambda path, data, **kw: delete_part.Issue(delete_part.Severity.ERROR, "fs.write_failed", "injected")
            if Path(path).suffix == ".kicad_sym" else real(path, data, **kw),
        )
    else:
        monkeypatch.setattr(
            applier, "_unlink_with_retry",
            lambda path: delete_part.Issue(delete_part.Severity.ERROR, "install.delete_failed", f"{Path(path).name} could not be deleted (injected)"),
        )

    press_delete(qtbot, dialog)
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_free(qtbot, window)

    call = dialogs.calls[0]
    assert (call.title, call.level, len(call.lines)) == ("Delete Part", "error", 1)
    assert call.lines[0].startswith("LM324N could not be deleted: ") and "injected" in call.lines[0]
    assert call.lines[0].endswith("Nothing was changed. Close any program that has these files open, then try Delete Part again.")
    assert call.lines[0] in log_lines(window)
    assert custom_digest(layout) == before
    assert window._deleted_dialog is None
    # the window is free again and the part is still there
    assert "LM324N" in rows_of(window, LIB) and window._delete_phase is None


def test_a_delete_that_cannot_put_a_file_back_says_so_and_the_trees_show_what_custom_holds(
    qtbot, make_window, dialogs, tmp_path, monkeypatch
):
    """22-REVIEW WR-02: the model is open in another program and the library file is locked when it has to be restored."""
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    dialog = open_question(qtbot, window, LIB, "LM324N")
    real, writes = fsutil.atomic_write_bytes, []

    def write(path, data, **kwargs):
        if Path(path).suffix == ".kicad_sym":
            writes.append(path)
            if len(writes) == 2:
                return delete_part.Issue(delete_part.Severity.ERROR, "fs.write_failed", "injected")
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", write)
    monkeypatch.setattr(
        applier, "_unlink_with_retry",
        lambda path: delete_part.Issue(delete_part.Severity.ERROR, "install.in_use", f"{Path(path).name} is in use and could not be deleted"),
    )

    press_delete(qtbot, dialog)
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_free(qtbot, window)

    call = dialogs.calls[0]
    assert (call.title, call.level, len(call.lines)) == ("Delete Part", "error", 1)
    assert call.lines[0].startswith(f"LM324N could not be deleted, and some files could not be put back. Check {LIB} before you go on. ")
    assert str(make_window.backups) in call.lines[0] and "Nothing was changed" not in call.lines[0]
    assert call.lines[0] in log_lines(window)
    # the part is gone from the library file, and the tree says so without a Rescan; its files are still there
    qtbot.waitUntil(lambda: "LM324N" not in rows_of(window, LIB), timeout=30000)
    assert "LM358N" in rows_of(window, LIB) and (layout.models_dir / "LM324N.step").is_file()
    assert window._deleted_dialog is None and len(dialogs.calls) == 1


@pytest.mark.parametrize("unsure", [False, True])
def test_custom_is_read_again_after_an_import_window_that_could_not_put_every_file_back(make_window, monkeypatch, unsure):
    """The same rule for Install Part and Replace Part: the trees never go on showing a state that is gone."""
    window = make_window()
    reads = []
    monkeypatch.setattr(window, "_rescan_own", lambda on_done=None: reads.append(on_done))

    class Closed:
        def deleteLater(self):
            pass

        def files_unsure(self):
            return unsure

    window._import_dialog = Closed()
    window._on_import_dialog_finished(0)
    assert reads == ([None] if unsure else []) and window._import_dialog is None


# -- while it runs: nothing else starts, and the window waits ----------------------------------------------------------


def test_while_the_delete_runs_nothing_else_starts_and_the_close_of_the_window_waits(qtbot, make_window, monkeypatch, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    gate = threading.Event()
    started = threading.Event()
    real = delete_part.apply_delete

    def held(plan, **kwargs):
        started.set()
        gate.wait(20)
        return real(plan, **kwargs)

    monkeypatch.setattr(main_window.delete_part, "apply_delete", held)
    dialog = open_question(qtbot, window, LIB, "LM324N")
    press_delete(qtbot, dialog)
    qtbot.waitUntil(started.is_set, timeout=10000)
    try:
        assert window._delete_phase == "running"
        assert window.statusBar().currentMessage() == "Deleting LM324N..."
        assert QApplication.overrideCursor() is not None
        assert window._git_busy_reason() == gitstate.BUSY_DELETE == "Wait for the delete to finish."
        for action in (
            window._act_import, window._act_rescan, window._act_migrate, window._act_commit_changes, window._act_pull,
            window._act_generate, window._act_delete_part, window._act_setup_chooser, window._act_set_kicad_path,
        ):
            assert not action.isEnabled(), action.text()
        assert window._act_delete_part.toolTip() == "Wait for the delete to finish."
        assert not window._rescan_btn.isEnabled() and not window._import_part_action.isEnabled()
        assert window._switch_refusal() is not None
        # no scan, no import, no migration starts programmatically either
        window._start_scan()
        assert window._worker is None
        window._open_import()
        assert window._import_dialog is None
        # the app's close waits for the delete: the window stays, and closes by itself when the delete has ended
        window.close()
        assert window.isVisible() or window._close_after_delete
        assert window._close_after_delete is True
        assert window._delete_phase == "running"
    finally:
        gate.set()
    qtbot.waitUntil(lambda: window._delete_phase is None, timeout=30000)
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=30000)  # the close that waited went on, with no result window
    assert window._deleted_dialog is None
    assert not (layout.models_dir / "LM324N.step").exists()


def test_closing_the_window_with_the_question_open_answers_keep_part(qtbot, make_window, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    open_question(qtbot, window, LIB, "LM324N")
    before = custom_digest(layout)
    window.close()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)
    assert custom_digest(layout) == before and window._delete_dialog is None


def test_the_kicad_check_adds_an_amber_line_and_refuses_nothing(qtbot, make_window, monkeypatch, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    monkeypatch.setattr(main_window, "kicad_running", lambda: ["kicad.exe"])
    dialog = open_question(qtbot, window, LIB, "LM324N")
    qtbot.waitUntil(lambda: any("KiCad is open" in text for text in dialog.note_texts()), timeout=10000)
    assert dialog.delete_button().isEnabled() and window._delete_phase == "question"
    press_delete(qtbot, dialog)
    wait_result(qtbot, window)


# -- the wrong checkout (D-26): the sentence, in the question, the result and the log, never a refusal -----------------


def test_the_wrong_checkout_sentence_is_in_the_question_the_result_and_the_log_once(
    qtbot, make_window, monkeypatch, tmp_path
):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    from kicad_lib_manager.kicad_setup import CheckoutMismatch

    mismatch = CheckoutMismatch(kicad_folder="OtherFolder", library_folder=str(layout.repo_root))
    monkeypatch.setattr(main_window, "checkout_mismatch", lambda root, config_base=None: mismatch)
    sentence = main_window.wrong_checkout_delete_warning(mismatch)
    # a delete says what is true here: the part stays visible in KiCad until it is deleted there too (never "new parts")
    assert sentence != main_window.wrong_checkout_warning(mismatch)
    assert "KiCad still shows this part until it is deleted from OtherFolder too." in sentence
    assert "new libraries or parts" not in sentence
    assert "OtherFolder" in sentence and str(layout.repo_root) in sentence  # both folders are named

    dialog = open_question(qtbot, window, LIB, "LM324N")
    assert f"⚠ {sentence}" in dialog.note_texts()
    assert log_lines(window).count(sentence) == 0  # asking logs nothing
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)
    assert result_window.result_view().status_text("checkout_hint") == sentence  # the same sentence in the result
    assert log_lines(window).count(sentence) == 1  # and in the log, once


# -- real Git (slow): the tracer ----------------------------------------------------------------------------------------


def commit_everything(repos, message="Everything"):
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", message)


@pytest.mark.slow
def test_tracer_right_click_lm324n_delete_part_and_commit_the_removal(qtbot, make_window, tmp_path, real_git_state, dialogs):
    repos, root = make_new_collection(tmp_path / "git_scene")
    commit_everything(repos)
    window = make_window(root=root)
    qtbot.waitUntil(lambda: window._git_state is not None and window._act_commit_changes.isEnabled() is False, timeout=30000)
    assert window._commit_changes_btn.isHidden()  # everything is committed

    menu = window._tree._build_context_menu(window._tree._sym_tree, part_row(window, "Atomic_Amplifier_Operational", "LM324N"))
    assert [a.text() for a in menu.actions() if not a.isSeparator()] == ["Expand All", "Collapse All", "Delete Part..."]
    menu.actions()[-1].trigger()
    qtbot.waitUntil(lambda: window._delete_dialog is not None, timeout=30000)
    dialog = window._delete_dialog
    assert dialog.plan().uncommitted is False  # the part is in the last commit: Git history keeps it too
    assert dialog.note_texts() == [delete_part.COMMITTED_NOTE]
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)

    custom = repos.custom
    assert not (custom / "3DModels" / "LM324N.step").exists()
    assert not (custom / "Footprints" / "Atomic_Footprints.pretty" / "LM324N.kicad_mod").exists()
    assert "LM324N" not in (custom / "Symbols" / "Atomic_Amplifier_Operational.kicad_sym").read_text(encoding="utf-8")
    assert "Deleted LM324N from Atomic_Amplifier_Operational" in log_lines(window)
    assert "LM324N" not in rows_of(window, "Atomic_Amplifier_Operational")
    assert "LM358N_NOPB" in rows_of(window, "Atomic_Amplifier_Operational")
    # the count: one changed library file is waiting (the two removed files are the same change)
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (1)" and not window._commit_changes_btn.isHidden(), timeout=30000)

    # the Commit step of the window
    panel = result_window.commit_panel()
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=60000)
    assert panel.message().splitlines()[0] == "Remove LM324N from Atomic_Amplifier_Operational"
    button = result_window.result_view()._commit_button
    qtbot.waitUntil(button.isEnabled, timeout=30000)
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(panel.committed, timeout=60000)

    assert repos.git(custom, "log", "-1", "--format=%s").strip() == "Remove LM324N from Atomic_Amplifier_Operational"
    names = repos.git(custom, "diff-tree", "--no-commit-id", "--name-status", "-r", "HEAD").splitlines()
    assert sorted(line.split("\t") for line in names) == sorted([
        ["M", "Symbols/Atomic_Amplifier_Operational.kicad_sym"],
        ["D", "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod"],
        ["D", "3DModels/LM324N.step"],
    ])
    result_window.result_view().close_button.click()
    qtbot.waitUntil(lambda: window._deleted_dialog is None, timeout=5000)
    qtbot.waitUntil(lambda: window._commit_changes_btn.isHidden(), timeout=30000)  # nothing is waiting after the commit
    assert dialogs.calls == []


@pytest.mark.slow
def test_skipping_the_commit_leaves_the_deletion_for_commit_changes(qtbot, make_window, tmp_path, real_git_state):
    repos, root = make_new_collection(tmp_path / "git_scene")
    commit_everything(repos)
    window = make_window(root=root)
    dialog = open_question(qtbot, window, "Atomic_Amplifier_Operational", "LM324N", from_menu=True)
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)
    qtbot.waitUntil(lambda: result_window.commit_panel().state() == "ready", timeout=60000)
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    result_window.result_view().close_button.click()
    qtbot.waitUntil(lambda: window._deleted_dialog is None, timeout=5000)
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == head  # nothing was committed
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (1)", timeout=30000)
    # closing without a commit says so once in the log, as a warning (plan 22-19)
    assert log_lines(window).count(NOT_COMMITTED) == 1


def commit_all_in_commit_changes(qtbot, window):
    """Open Commit Changes from the action-bar button and commit everything ticked, then close the window."""
    qtbot.mouseClick(window._commit_changes_btn, Qt.MouseButton.LeftButton)
    dialog = window._commit_changes_dialog
    assert dialog is not None
    qtbot.waitUntil(lambda: dialog._panel.state() == "ready" and dialog._commit_button.isEnabled(), timeout=60000)
    rows = [(dialog._tree.topLevelItem(i).text(0), dialog._tree.topLevelItem(i).text(2)) for i in range(dialog._tree.topLevelItemCount())]
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(dialog._panel.committed, timeout=60000)
    qtbot.mouseClick(dialog._close_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: window._commit_changes_dialog is None, timeout=10000)
    return rows


@pytest.mark.slow
def test_acceptance_a_wrong_part_in_deleted_and_committed_without_a_terminal(qtbot, make_window, tmp_path, real_git_state, dialogs):
    """The phase's acceptance line through the real windows on a scratch collection: LM324N and MCP1703T were imported and
    forgotten (the owner's case), they are committed in Commit Changes, then LM324N is deleted from the tree, the Commit step
    of the Part Deleted window is skipped, and Commit Changes lists the removal as Removed and commits it."""
    repos, root = make_new_collection(tmp_path / "git_scene")
    window = make_window(root=root)
    qtbot.waitUntil(lambda: window._git_state is not None and not window._commit_changes_btn.isHidden(), timeout=30000)
    assert window._commit_changes_btn.text() == "Commit Changes (2)"
    first = commit_all_in_commit_changes(qtbot, window)  # the wrong part is in, and committed
    assert ("LM324N", "Added") in first
    qtbot.waitUntil(window._commit_changes_btn.isHidden, timeout=30000)
    assert repos.git(repos.custom, "status", "--porcelain").strip() == ""
    committed_head = repos.git(repos.custom, "rev-parse", "HEAD").strip()

    # deleted from the tree; the Commit step of the result is skipped
    dialog = open_question(qtbot, window, "Atomic_Amplifier_Operational", "LM324N")
    assert dialog.plan().uncommitted is False
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)
    qtbot.waitUntil(lambda: result_window.commit_panel().state() == "ready", timeout=60000)
    result_window.result_view().close_button.click()
    qtbot.waitUntil(lambda: window._deleted_dialog is None, timeout=5000)
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == committed_head  # nothing was committed
    assert not (repos.custom / "3DModels" / "LM324N.step").exists()
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (1)", timeout=30000)

    # Commit Changes lists the removal, and committing it leaves nothing waiting
    qtbot.mouseClick(window._commit_changes_btn, Qt.MouseButton.LeftButton)
    changes = window._commit_changes_dialog
    qtbot.waitUntil(lambda: changes._panel.state() == "ready" and changes._commit_button.isEnabled(), timeout=60000)
    top = changes._tree.topLevelItem(0)
    assert [top.text(0), top.text(2)] == ["LM324N", "Removed"]
    assert sorted((top.child(i).text(0), top.child(i).text(2)) for i in range(top.childCount())) == [
        ("Custom/3DModels/LM324N.step", "Removed"),
        ("Custom/Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod", "Removed"),
        ("Custom/Symbols/Atomic_Amplifier_Operational.kicad_sym", "Changed"),  # the library file keeps its other part
    ]
    qtbot.mouseClick(changes._close_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: window._commit_changes_dialog is None, timeout=10000)
    commit_all_in_commit_changes(qtbot, window)
    qtbot.waitUntil(window._commit_changes_btn.isHidden, timeout=30000)
    assert repos.git(repos.custom, "status", "--porcelain").strip() == ""
    assert repos.git(repos.custom, "log", "-1", "--format=%s").strip().startswith("Remove LM324N")
    names = repos.git(repos.custom, "diff-tree", "--no-commit-id", "--name-status", "-r", "HEAD").splitlines()
    assert sorted(line.split("	") for line in names) == sorted([
        ["M", "Symbols/Atomic_Amplifier_Operational.kicad_sym"],
        ["D", "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod"],
        ["D", "3DModels/LM324N.step"],
    ])
    assert dialogs.calls == []


# -- the crash paths: one error dialog, the same line in the log ----------------------------------------------------


def test_a_plan_that_breaks_is_one_error_dialog_and_the_window_is_free_again(qtbot, make_window, monkeypatch, dialogs, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)

    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(main_window.delete_part, "plan_delete", broken)
    select(window, part_row(window, LIB, "LM324N"))
    window._act_delete_part.trigger()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=20000)
    wait_free(qtbot, window)
    sentence = dialogs.calls[0].lines[0]
    assert (dialogs.calls[0].title, dialogs.calls[0].level) == ("Delete Part", "error")
    assert sentence.startswith("LM324N could not be deleted: the delete stopped unexpectedly (RuntimeError: boom).")
    assert sentence in log_lines(window) and window._delete_dialog is None and window._act_delete_part.isEnabled()


def test_a_delete_that_breaks_reads_custom_again_and_says_so_once(qtbot, make_window, monkeypatch, dialogs, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    dialog = open_question(qtbot, window, LIB, "LM324N")

    def broken(plan, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(main_window.delete_part, "apply_delete", broken)
    press_delete(qtbot, dialog)
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=20000)
    wait_free(qtbot, window)
    assert dialogs.calls[0].level == "error" and "stopped unexpectedly (RuntimeError: boom)" in dialogs.calls[0].lines[0]
    assert dialogs.calls[0].lines[0] in log_lines(window)
    assert QApplication.overrideCursor() is None and window.statusBar().currentMessage() == ""
    assert window._deleted_dialog is None


def test_a_second_trigger_while_the_question_is_open_is_refused_with_the_busy_sentence(qtbot, make_window, dialogs, tmp_path):
    layout = build_scene(tmp_path / "scene")
    window = make_window(layout)
    dialog = open_question(qtbot, window, LIB, "LM324N")
    window._open_delete_part()
    window._tree.delete_part_requested.emit(*window._tree.selected_part())
    assert [(c.title, c.lines) for c in dialogs.calls] == [("Delete Part", ("Wait for the delete to finish.",))] * 2
    assert window._delete_dialog is dialog  # still the one question
    dialog.keep_button().click()
    wait_free(qtbot, window)


# -- the Part Deleted window and its Commit step (fake core: no git) ----------------------------------------------------


def make_result(tmp_path):
    layout = build_scene(tmp_path / "scene")
    plan = delete_part.plan_delete(layout, f"Symbols/{LIB}.kicad_sym", "LM324N", git=None)
    return delete_part.apply_delete(plan, backup_root=tmp_path / "bk")


def fake_core(gate: threading.Event, outcomes: list):
    from kicad_lib_manager.importer.commit_step import CommitOutcome, CommitProbe
    from kicad_lib_manager.widgets.part_deleted_dialog import DeleteCore

    def run(cplan, message, bump_parent, **kwargs):
        outcomes.append((cplan, message))
        gate.wait(20)
        return CommitOutcome(custom_commit="a" * 40, custom_branch="main")

    return DeleteCore(
        probe_commit=lambda cplan, **kw: CommitProbe(state="ready", branch="main", head="b" * 40, parent_mode="none"),
        run_commit=run,
    )


def test_the_part_deleted_window_cannot_close_while_a_commit_runs(qtbot, tmp_path):
    result = make_result(tmp_path)
    gate, outcomes = threading.Event(), []
    window = PartDeletedDialog(result, None, core=fake_core(gate, outcomes))
    qtbot.addWidget(window)
    window.show()
    panel = window.commit_panel()
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=20000)
    assert window.windowTitle() == "Part Deleted - KiCad Library Manager"
    assert panel.message().splitlines()[0] == f"Remove LM324N from {LIB}"
    assert window.result_view()._banner.text() == f"✓ Deleted LM324N from {LIB}"
    button = window.result_view()._commit_button
    qtbot.waitUntil(button.isEnabled, timeout=10000)
    # nothing is committed before a click on Commit
    assert outcomes == []
    qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(window.is_committing, timeout=10000)
    try:
        assert not window.result_view().close_button.isEnabled()
        window.close()
        window.reject()
        assert window.isVisible()
    finally:
        gate.set()
    qtbot.waitUntil(panel.committed, timeout=20000)
    qtbot.waitUntil(lambda: window.result_view().close_button.isEnabled(), timeout=10000)
    cplan, message = outcomes[0]
    assert [f.deleted for f in cplan.files if f.rel.endswith(".step")] == [True]
    assert message.splitlines()[0] == f"Remove LM324N from {LIB}"
    window.result_view().close_button.click()
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)


def test_enter_on_the_part_deleted_window_closes_it_and_commits_nothing(qtbot, tmp_path):
    result = make_result(tmp_path)
    gate, outcomes = threading.Event(), []
    gate.set()
    window = PartDeletedDialog(result, None, core=fake_core(gate, outcomes))
    qtbot.addWidget(window)
    window.show()
    qtbot.waitUntil(lambda: window.commit_panel().state() == "ready", timeout=20000)
    assert window.result_view().close_button.isDefault()
    qtbot.keyClick(window, Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: not window.isVisible(), timeout=10000)
    assert outcomes == []


def test_the_result_lists_what_went_what_stays_and_always_names_the_backup(qtbot, tmp_path):
    result = make_result(tmp_path)
    gate, outcomes = threading.Event(), []
    window = PartDeletedDialog(result, None, core=fake_core(gate, outcomes), checkout_text="KiCad reads another folder.")
    qtbot.addWidget(window)
    window.show()
    view = window.result_view()
    assert view._files_heading.text() == "Files deleted (3)"
    assert [view._files_list.item(i).text() for i in range(3)] == [
        f"Custom/Symbols/{LIB}.kicad_sym: Deleted LM324N",
        f"Custom/Footprints/{SHARED}.pretty/LM324N.kicad_mod: Deleted",
        "Custom/3DModels/LM324N.step: Deleted",
    ]
    assert view._kept_box.isHidden()  # nothing stays: no `Files kept` heading
    assert view.status_text("library_list") == f"Library list: {LIB} now holds 1 part."
    assert view._status_labels["tables"].isHidden()  # an install row: not for a delete
    assert view._backup_row.isVisible() and str(result.backup_dir) in view._backup_label.full_text()
    assert view.status_text("checkout_hint") == "KiCad reads another folder."
    assert view._warnings_summary.text() == "No warnings."
    window.commit_panel()  # the panel exists whatever the probe says


# -- Generate Tables after the last part of a library (D-15) ------------------------------------------------------------


def _sym_row(name: str, rel: str) -> str:
    return f'  (lib (name "{name}")(type "KiCad")(uri "${{KICAD_LIB_GITHUB}}/{rel}")(options "")(descr ""))\n'


def test_generate_tables_drops_the_row_of_a_library_that_went_with_its_last_part_and_touches_no_other_row(
    qtbot, make_window, make_project, tmp_path
):
    layout = build_scene(tmp_path / "scene")
    project = make_project(tmp_path / "board", "board")
    user_row = '  (lib (name "Local")(type "KiCad")(uri "${KIPRJMOD}/local.kicad_sym")(options "")(descr "mine"))\n'
    pcm_row = (
        '  (lib (name "PCM_Foo")(type "KiCad")(uri "${KICAD10_3RD_PARTY}/symbols/foo/Foo.kicad_sym")'
        '(options "")(descr "from KiCad"))\n'
    )
    fp_rows = f'  (lib (name "{SHARED}")(type "KiCad")(uri "${{KICAD_LIB_GITHUB}}/Custom/Footprints/{SHARED}.pretty")(options "")(descr ""))\n'
    (project / "sym-lib-table").write_bytes((
        "(sym_lib_table\n  (version 7)\n" + user_row + _sym_row(LIB, f"Custom/Symbols/{LIB}.kicad_sym")
        + pcm_row + _sym_row(LONE, f"Custom/Symbols/{LONE}.kicad_sym") + ")\n"
    ).encode("utf-8"))
    (project / "fp-lib-table").write_bytes(("(fp_lib_table\n  (version 7)\n" + fp_rows + ")\n").encode("utf-8"))

    window = make_window(layout)
    qtbot.waitUntil(lambda: window._ticks_for is not None and not window._ticks_pending, timeout=30000)  # the ticks are read
    select(window, part_row(window, LONE, "LONE"))
    window._act_delete_part.trigger()
    qtbot.waitUntil(lambda: window._delete_dialog is not None, timeout=20000)
    press_delete(qtbot, window._delete_dialog)
    result_window = wait_result(qtbot, window)
    wait_free(qtbot, window)
    result_window.result_view().close_button.click()
    qtbot.waitUntil(lambda: window._deleted_dialog is None, timeout=5000)
    assert not (layout.symbols_dir / f"{LONE}.kicad_sym").exists()
    before_sym = (project / "sym-lib-table").read_text(encoding="utf-8")
    assert f"{LONE}.kicad_sym" in before_sym  # the project still names the library: nothing wrote the lists yet

    window._on_generate()
    qtbot.waitUntil(lambda: not window._path_var_busy, timeout=30000)
    wait_free(qtbot, window)

    text = (project / "sym-lib-table").read_text(encoding="utf-8")
    assert f"{LONE}.kicad_sym" not in text  # the row of the emptied library is gone
    lines = text.splitlines(keepends=True)
    assert [line for line in lines if line in (user_row, pcm_row)] == [user_row, pcm_row]  # the other rows: byte for byte, in order
    assert f'(name "{LIB}")' in text and f"Custom/Symbols/{LIB}.kicad_sym" in text  # the library that stays keeps its row
    assert len([line for line in lines if "(lib " in line]) == 3  # Local, PCM_Foo and the one library of the collection
    gone = (
        f"Removed 1 symbol library from the library lists of board because it is no longer in your collection: {LONE}. "
        "Parts from it stop loading in this project."
    )
    assert gone in log_lines(window)  # the existing line of a library that left the collection
    assert (project / "sym-lib-table_backup_1").read_text(encoding="utf-8") == before_sym  # the old lists are backed up
    assert LIB in text and SHARED in (project / "fp-lib-table").read_text(encoding="utf-8")


@pytest.mark.slow
@pytest.mark.parametrize(
    "library, name",
    [("Atomic_Amplifier_Operational", "LM324N"), ("Atomic_Regulator_Linear", "MCP1703T-1202E_CB")],
    ids=["library committed", "library never committed"],
)
def test_deleting_a_part_that_was_never_committed_says_that_nothing_is_left_to_commit(
    qtbot, make_window, tmp_path, real_git_state, dialogs, library, name
):
    """22-REVIEW WR-01 through the windows: import, do not commit, delete. Commit is off and says why in plain words."""
    repos, root = make_new_collection(tmp_path / "git_scene")
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    window = make_window(root=root)
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (2)", timeout=30000)
    dialog = open_question(qtbot, window, library, name, from_menu=True)
    assert dialog.plan().uncommitted and dialog.plan().never_committed
    press_delete(qtbot, dialog)
    result_window = wait_result(qtbot, window)

    panel = result_window.commit_panel()
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=60000)
    assert panel._strip.text() == "\u26a0 Nothing to commit: the deleted files were never committed, so Git has nothing to record"
    assert not panel._strip.isHidden()
    assert panel._files_heading.text() == "Files to commit (0)" and panel._files_list.isHidden()
    assert not result_window.result_view()._commit_button.isEnabled()
    result_window.result_view().close_button.click()
    qtbot.waitUntil(lambda: window._deleted_dialog is None, timeout=5000)

    # nothing about the part waits: no Not committed line, and only the other part is counted
    assert NOT_COMMITTED not in log_lines(window)
    qtbot.waitUntil(lambda: window._commit_changes_btn.text() == "Commit Changes (1)", timeout=30000)
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == head and dialogs.calls == []
