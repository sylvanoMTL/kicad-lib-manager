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


# -- the tick and the kept fields belong to one part in one library --------------------------------------------------


def test_the_tick_and_the_kept_fields_are_cleared_when_the_library_changes(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    tick_replace(qtbot, dialog)
    dialog._replace_box.set_keep("description", True)
    wait_current(qtbot, dialog)
    assert dialog._replace_box.kept_fields() == {"description": True}

    set_library(dialog, OTHER_LIB)  # the part is not in this library
    wait_current(qtbot, dialog)
    assert not dialog._replace_box.is_active() and not dialog._replace_box.is_replacing()
    assert dialog._replace_box.kept_fields() == {}
    assert dialog._install_btn.text() == "Install Part"

    set_library(dialog, LIB)  # back where the part is: offered again, never ticked again
    wait_current(qtbot, dialog)
    assert dialog._replace_box.is_active()
    assert not dialog._replace_box.is_replacing() and dialog._replace_box.kept_fields() == {}
    assert dialog._install_btn.text() == "Install Part" and not dialog._plan.is_replace


def test_the_tick_is_cleared_while_the_library_name_is_typed(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    tick_replace(qtbot, dialog)
    dialog._library_combo.setEditText(LIB[:-1])
    dialog._on_library_text_edited(LIB[:-1])
    assert not dialog._replace_box.is_replacing()  # at once, before the quiet period ends
    wait_current(qtbot, dialog)
    assert not dialog._replace_box.is_replacing()


def test_another_part_of_the_package_clears_the_tick(qtbot, make_dialog, packages, tmp_path):
    install_wrong_part(qtbot, make_dialog, packages)
    folder = tmp_path / "two"
    folder.mkdir()
    members = [
        (f"{PART}.kicad_sym", vendor_symbol_lib(PART, units=2, props=ATOMIC_PROPS)),
        ("OTHER.kicad_sym", vendor_symbol_lib("OTHER9", units=1, props=ATOMIC_PROPS)),
        ("SOIC-14.kicad_mod", vendor_footprint("SOIC-14", pads=("1", "2", "3", "4"))),
        (f"{PART}.step", NEW_STEP),
    ]
    dialog = make_dialog(make_zip(folder / "two.zip", members))
    assert dialog._symbol_combo is not None
    dialog._symbol_combo.setCurrentIndex(0)
    wait_current(qtbot, dialog)
    assert dialog._chosen_symbol_name() == PART and dialog._replace_box.is_active()
    tick_replace(qtbot, dialog)
    assert dialog._replace_box.is_replacing()

    dialog._symbol_combo.setCurrentIndex(1)
    wait_current(qtbot, dialog)
    assert dialog._chosen_symbol_name() == "OTHER9"
    assert not dialog._replace_box.is_replacing() and not dialog._replace_box.is_active()


def test_a_new_package_starts_with_no_tick(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    tick_replace(qtbot, dialog)
    dialog._on_change()
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._start_page, timeout=30000)
    assert not dialog._replace_box.is_replacing() and not dialog._replace_box.is_active()
    dialog.open_path(packages["corrected"])
    wait_current(qtbot, dialog)
    set_library(dialog, LIB)
    wait_current(qtbot, dialog)
    assert dialog._replace_box.is_active() and not dialog._replace_box.is_replacing()


# -- an older answer never replaces a newer one -----------------------------------------------------------------------


def test_replace_part_is_off_until_the_newest_answer_is_there(qtbot, make_dialog, packages, gates):
    install_wrong_part(qtbot, make_dialog, packages)
    started: list[bool] = []

    def gated_replace(candidate, options, layout, tools=ToolContext(), **kwargs):
        gate = threading.Event()
        gates.append(gate)
        started.append(True)
        assert gate.wait(30)
        return real_build_replace_plan(candidate, options, layout, tools, **kwargs)

    dialog = make_dialog(packages["corrected"], core_with(build_replace_plan=gated_replace))
    dialog._replace_box.tick().click()  # the replace build starts and is held
    qtbot.waitUntil(lambda: len(started) == 1, timeout=30000)
    assert dialog._install_btn.text() == "Replace Part" and not dialog._install_btn.isEnabled()
    assert not dialog._plan.is_replace  # the plan on screen is still the import's

    dialog._replace_box.tick().click()  # untick while the first answer is still being built
    assert not dialog._install_btn.isEnabled()
    gates[0].set()  # the answer to the older request arrives now
    wait_current(qtbot, dialog)
    # it never replaced the newer one: the plan on screen is the plain import's, and the button says so
    assert not dialog._plan.is_replace and dialog._install_btn.text() == "Install Part"
    assert not dialog._replace_box.is_replacing()

    dialog._replace_box.tick().click()  # tick again: a new replace build, held at its own gate
    qtbot.waitUntil(lambda: len(started) == 2, timeout=30000)
    assert not dialog._install_btn.isEnabled()
    gates[1].set()
    wait_current(qtbot, dialog)
    assert dialog._plan.is_replace and dialog._install_btn.isEnabled()


def test_a_press_with_the_tick_off_never_applies_a_replace_plan(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    tick_replace(qtbot, dialog)
    assert dialog._install_btn.isEnabled()
    applied = []
    dialog._core = replace(dialog._core, apply_plan=lambda plan, **kw: applied.append(plan))
    # the tick was taken off without the window noticing: the plan on screen is a replace and the tick is off
    dialog._replace_box.clear()
    dialog._install_btn.setEnabled(True)
    dialog._on_install_clicked()
    assert applied == [] and not dialog.is_installing()


# -- a replace that fails has one surface; a plain install keeps its own ---------------------------------------------


def flaky_writes(monkeypatch, fail_on: int) -> dict:
    real = fsutil.atomic_write_bytes
    state = {"calls": 0, "failed": False}

    def flaky(path, data, **kwargs):
        if not state["failed"]:
            state["calls"] += 1
            if state["calls"] == fail_on:
                state["failed"] = True
                return Issue(Severity.ERROR, "fs.write_failed", "injected")
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", flaky)
    return state


def test_a_failed_replace_is_one_dialog_one_log_line_and_the_old_part_is_still_there(
    qtbot, make_dialog, packages, atomic_custom, monkeypatch, dialogs
):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    lines = logged_lines(dialog)
    tick_replace(qtbot, dialog)
    before = digest_tree(atomic_custom.custom_dir)
    state = flaky_writes(monkeypatch, 2)

    dialog._install_btn.click()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_current(qtbot, dialog)

    assert state["failed"]
    (call,) = dialogs.calls
    assert (call.title, call.level) == ("Replace Part", "error") and call.parent is dialog
    (sentence,) = call.lines
    assert sentence.startswith(f"{PART} could not be replaced: ")
    assert f"Nothing was changed and the old part is still in {LIB}. " in sentence
    assert "Close any program that has these files open, then press Replace Part again. The backup is in " in sentence
    assert "backups" in sentence.rsplit("The backup is in ", 1)[1]
    # one surface: no banner, and the log holds the same sentence once
    assert dialog._failure_banner.isHidden()
    assert [issue.text for issue in lines if issue.text.startswith(f"{PART} could not be replaced")] == [sentence]
    assert digest_tree(atomic_custom.custom_dir) == before  # the old part is byte for byte as it was
    assert dialog._stack.currentWidget() is dialog._edit_page
    assert dialog._replace_box.is_replacing() and dialog._install_btn.text() == "Replace Part"
    assert dialog._install_btn.isEnabled()  # ready to try again


def test_a_worker_that_crashes_is_the_same_one_dialog(qtbot, make_dialog, packages, dialogs):
    install_wrong_part(qtbot, make_dialog, packages)

    def broken(plan, *, backup_root=None, progress=None):
        raise RuntimeError("boom")

    dialog = make_dialog(packages["corrected"], core_with(apply_plan=broken))
    lines = logged_lines(dialog)
    tick_replace(qtbot, dialog)
    dialog._install_btn.click()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_current(qtbot, dialog)

    (call,) = dialogs.calls
    assert (call.title, call.level) == ("Replace Part", "error")
    assert call.lines[0].startswith(f"{PART} could not be replaced: RuntimeError: boom. ")
    assert dialog._failure_banner.isHidden()
    assert [issue.text for issue in lines if "could not be replaced" in issue.text] == [call.lines[0]]
    assert dialog._install_btn.isEnabled() and dialog._install_btn.text() == "Replace Part"


def test_a_refusal_at_the_last_question_keeps_its_own_sentence(qtbot, make_dialog, packages, dialogs):
    install_wrong_part(qtbot, make_dialog, packages)
    sentence = "Another part now uses SOIC-8.kicad_mod. Nothing was changed. Rescan the libraries, then try again."

    def refusing(plan, *, backup_root=None, progress=None):
        issue = Issue(Severity.WARNING, "replace.in_use_now", sentence)
        return InstallResult(ok=False, library=plan.library, new_library=False, touched=(), issues=(issue,))

    dialog = make_dialog(packages["corrected"], core_with(apply_plan=refusing))
    lines = logged_lines(dialog)
    tick_replace(qtbot, dialog)
    dialog._install_btn.click()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_current(qtbot, dialog)
    (call,) = dialogs.calls
    assert (call.title, call.lines, call.level) == ("Replace Part", (sentence,), "warning")
    assert [issue.text for issue in lines].count(sentence) == 1 and dialog._failure_banner.isHidden()


def test_a_replace_that_could_not_put_every_file_back_does_not_say_nothing_was_changed(
    qtbot, make_dialog, packages, dialogs, tmp_path
):
    install_wrong_part(qtbot, make_dialog, packages)
    saved = tmp_path / "backups" / "install_1"

    def rolled_back_badly(plan, *, backup_root=None, progress=None):
        issues = (
            Issue(Severity.ERROR, "install.unexpected", "The install stopped unexpectedly (OSError: disk)"),
            Issue(Severity.ERROR, "install.rollback_failed", "SOIC-8.kicad_mod could not be restored"),
        )
        return InstallResult(ok=False, library=plan.library, new_library=False, touched=(), issues=issues, backup_dir=saved)

    dialog = make_dialog(packages["corrected"], core_with(apply_plan=rolled_back_badly))
    tick_replace(qtbot, dialog)
    dialog._install_btn.click()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    (call,) = dialogs.calls
    assert call.title == "Replace Part" and "some files could not be put back" in call.lines[0]
    assert "Nothing was changed" not in call.lines[0] and str(saved) in call.lines[0]


def test_a_plain_install_that_fails_keeps_its_banner_and_its_dialog(qtbot, make_dialog, packages, monkeypatch, dialogs):
    dialog = make_dialog(packages["wrong"])
    state = flaky_writes(monkeypatch, 2)
    dialog._install_btn.click()
    qtbot.waitUntil(lambda: dialog._failure_banner.isVisible() and len(dialogs.calls) == 1, timeout=30000)
    assert state["failed"] and dialogs.calls[0].title == "Install Part"
    assert dialog._install_btn.text() in ("Install Part", "Installing...")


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


def test_a_replace_that_removes_nothing_logs_no_removed_line(qtbot, make_dialog, packages, tmp_path):
    install_wrong_part(qtbot, make_dialog, packages)
    same_footprint = package(tmp_path / "again", "again.zip", units=2, pads=("1", "2", "3"))  # SOIC-8 again, other content
    dialog = make_dialog(same_footprint)
    lines = logged_lines(dialog)
    tick_replace(qtbot, dialog)
    assert ", 0 removed, " in dialog._strip.text()
    result = install(qtbot, dialog)
    texts = [issue.text for issue in lines if issue.code.startswith("replace.")]
    assert texts == [
        f"Replaced {PART} in {LIB}",
        f"{len(result.touched)} files written, 0 removed. Backup: {result.backup_dir}",
    ]
    assert dialog._result_view._removed_box.isHidden()  # nothing removed: no empty list
    assert not dialog._result_view._backup_row.isHidden()  # the backup row is always shown after a replace


def test_the_replace_info_names_the_conflicts_it_settled_and_the_sentences_take_no_folder_when_none_was_made(
    qtbot, make_dialog, packages
):
    from kicad_lib_manager.importer.replace import failed_text, not_restored_text, replaced_text

    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    tick_replace(qtbot, dialog)
    settled = dialog._plan_answer.info.settled
    assert f"symbol:{LIB}:{PART}" in settled and all(key in {c.key for c in dialog._plan.conflicts} for key in settled)
    assert dialog._plan.unresolved_conflicts == ()  # nothing is left to choose: the window shows no conflict row

    assert failed_text("P", "L", "it broke.") == (
        "P could not be replaced: it broke. Nothing was changed and the old part is still in L. "
        "Close any program that has these files open, then press Replace Part again."
    )
    assert failed_text("P", "L", "it broke", "C:/bk").endswith(" The backup is in C:/bk.")
    assert not_restored_text("P", "L").endswith("Check L before you go on.")
    assert replaced_text("A\nB", "L") == "Replaced A B in L"
