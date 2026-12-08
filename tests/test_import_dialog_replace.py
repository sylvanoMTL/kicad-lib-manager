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


def package(
    folder: Path, name: str, *, units=1, footprint="SOIC-8", pads=("1", "2"), step=STEP_BYTES, symbol=PART, props=ATOMIC_PROPS
) -> Path:
    """A package for one part: the symbol (units give it more pins), one footprint and one 3D model."""
    folder.mkdir(parents=True, exist_ok=True)
    members = [
        (f"{symbol}.kicad_sym", vendor_symbol_lib(symbol, units=units, props=props)),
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
    # nobody knows what the broken step did: it does not claim that nothing was changed (22-REVIEW WR-02)
    assert call.lines[0].endswith(f"The replace stopped unexpectedly, so some files may have changed. Check {LIB} before you go on.")
    assert "Nothing was changed" not in call.lines[0] and dialog.files_unsure()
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


@pytest.mark.slow
@requires_git
def test_acceptance_a_wrong_part_that_was_never_committed_is_replaced_and_committed(qtbot, real_window, tmp_path, dialogs):
    """22-REVIEW WR-01, the owner's way: import wrong, do not commit, import the right package with Replace, Commit."""
    repos, root = make_new_collection(tmp_path / "git_scene")
    window = real_window(root)
    folder = tmp_path / "packages"
    wrong = package(folder, "wrong.zip", symbol="LM2904", footprint="SOIC-8")
    corrected = package(
        folder, "corrected.zip", symbol="LM2904", footprint="SOIC-14", pads=("1", "2", "3", "4"), units=2, step=NEW_STEP
    )
    library = "Atomic_Comparator"  # a library of its own: nothing of it was ever committed
    first = import_through_the_window(qtbot, window, wrong, library, replace_it=False)
    qtbot.waitUntil(lambda: first._commit_panel.state() == "ready", timeout=60000)
    first._result_view.close_button.click()
    qtbot.waitUntil(lambda: window._import_dialog is None, timeout=30000)
    qtbot.waitUntil(lambda: window._worker is None and not window._scan_running, timeout=30000)
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()

    second = import_through_the_window(qtbot, window, corrected, library, replace_it=True)
    assert not second._result_view._removed_box.isHidden()  # the result still says that the old footprint is gone
    panel = second._commit_panel
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=60000)
    pretty = f"Footprints/{footprint_library_for(library)}.pretty"
    files = ["3DModels/LM2904.step", f"{pretty}/SOIC-14.kicad_mod", f"Symbols/{library}.kicad_sym"]
    shown = [panel._files_list.item(row).text() for row in range(panel._files_list.count())]
    assert [text.removeprefix("\u26a0 ") for text in shown] == [f"Custom/{rel}" for rel in files]
    assert panel._files_heading.text() == "Files to commit (3)"
    assert panel.message().splitlines()[0] == f"Replace LM2904 in {library}" and "Removed:" not in panel.message()
    commit_in_result(qtbot, second)

    changed = repos.git(repos.custom, "diff-tree", "--no-commit-id", "--name-status", "-r", "--no-renames", "HEAD").splitlines()
    assert sorted(changed) == sorted(f"A\t{rel}" for rel in files)
    assert repos.git(repos.custom, "rev-parse", "HEAD~1").strip() == head
    # the new library is in no project's list (none is picked), which Install Part says; the commit needs no dialog
    assert {call.title for call in dialogs.calls} <= {"Install Part"}


def test_a_failed_replace_that_left_files_changed_is_remembered_for_the_main_window(qtbot, make_dialog, packages, dialogs):
    install_wrong_part(qtbot, make_dialog, packages)

    def answer(*codes):
        issues = tuple(Issue(Severity.ERROR, code, code) for code in codes)
        return lambda plan, **kw: InstallResult(ok=False, library=plan.library, new_library=False, touched=(), issues=issues)

    dialog = make_dialog(packages["corrected"], core_with(apply_plan=answer("install.in_use", "install.rolled_back")))
    tick_replace(qtbot, dialog)
    dialog._install_btn.click()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1, timeout=30000)
    wait_current(qtbot, dialog)
    assert not dialog.files_unsure()  # every file is back

    dialog._core = replace(dialog._core, apply_plan=answer("install.in_use", "install.rollback_failed"))
    qtbot.waitUntil(lambda: dialog._install_btn.isEnabled(), timeout=30000)
    dialog._install_btn.click()
    qtbot.waitUntil(lambda: len(dialogs.calls) == 2, timeout=30000)
    assert dialog.files_unsure()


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


# -- plan 22-21: the table, Keep mine, the file lists, the reasons, and the two fixes made after plan 22-20 -----------------

ALREADY = f"{PART} is already installed. Tick Replace the installed part to replace it, or choose Rename below to keep both."
HAND_DESCRIPTION = "Quad op amp, 3 V to 32 V (my note)"
NEW_DESCRIPTION = "Quad operational amplifier"
NEW_PROPS = {**ATOMIC_PROPS, "Description": NEW_DESCRIPTION}


def correct_by_hand(layout) -> Path:
    """The owner's case: the installed part got a corrected Description and a field of its own after it was imported."""
    path = library_file(layout)
    text = path.read_bytes().decode("utf-8")
    assert '"Test part"' in text
    path.write_bytes(text.replace('"Test part"', f'"{HAND_DESCRIPTION}"').encode("utf-8"))
    add_hand_field(path, "House PN", "HP-1")
    return path


@pytest.fixture
def corrected_props(packages, tmp_path):
    """The corrected package, now with a Description of its own (the installed one was corrected by hand)."""
    packages["corrected_text"] = package(
        tmp_path / "downloads3", "corrected_text.zip", units=2, footprint="SOIC-14", pads=("1", "2", "3", "4"),
        step=NEW_STEP, props=NEW_PROPS,
    )
    return packages


def reason_texts(dialog: ImportDialog) -> list[str]:
    return [reason.text for reason in dialog._strip_reasons]


def description_on_disk(layout) -> str:
    return fields_on_disk(library_file(layout))["Description"]


def name_is_whole(dialog: ImportDialog, text: str, drawn: str) -> bool:
    """True when the drawn Item text ends with the file name whole, or when the name does not fit the cell even on its own
    (then only the name itself is cut, in the middle, and the folders are gone)."""
    from PySide6.QtGui import QFontMetrics

    tree = dialog._preview
    name = text.rsplit("/", 1)[-1]
    room = tree.columnWidth(0) - tree.indentation() - 12
    bold = QFontMetrics(tree.font())
    if drawn.endswith(name):
        return True
    return bold.horizontalAdvance(text[:2] + name) > room and "/" not in drawn


def drawn_file_rows(dialog: ImportDialog) -> list[tuple[str, str]]:
    """(the row's text, the text the Item cell draws) for every Files row, as the tree paints them at its present size."""
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QStyleOptionViewItem

    tree = dialog._preview
    section = tree.topLevelItem(0)
    assert section.text(0).startswith("Files")
    delegate = tree.itemDelegateForColumn(0)
    rows = []
    for index in range(section.childCount()):
        item = section.child(index)
        option = QStyleOptionViewItem()
        option.font = item.font(0)
        option.rect = QRect(0, 0, tree.columnWidth(0) - tree.indentation(), 20)
        delegate.initStyleOption(option, tree.indexFromItem(item, 0))
        rows.append((item.text(0), option.text))
    return rows


# fix 1: the strip leads to the tick, and Overwrite on the part's own items is the tick


def test_unticked_the_strip_leads_to_the_tick_in_one_sentence(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    assert reason_texts(dialog) == [ALREADY]
    assert dialog._strip_reasons[0].target == "replace"
    assert dialog._strip.text().startswith("⚠ Install is blocked: ") and ALREADY in dialog._strip.text()
    assert "Choose Overwrite" not in dialog._strip.text() and ALREADY in dialog._strip.toolTip()
    # the conflict rows themselves stay usable: Rename is the way to keep both parts
    assert dialog._conflict_rows and all(row._rename_btn.isEnabled() for row in dialog._conflict_rows.values())
    dialog._on_reason_link("reason:0")
    assert dialog.focusWidget() is dialog._replace_box.tick()
    assert not dialog._replace_box.tick().isChecked()  # the link moves the focus, it never ticks


def test_a_conflict_with_another_parts_file_still_stands_in_the_strip(qtbot, make_dialog, packages, tmp_path):
    install_wrong_part(qtbot, make_dialog, packages)
    other = make_dialog(package(tmp_path / "other", "other.zip", symbol="LM358N", footprint="SOIC-14", pads=("1", "2", "3", "4")))
    install(qtbot, other)
    other.accept()
    # the corrected package brings a SOIC-14 that is not the installed part's: another part's file is in the way
    clash = package(tmp_path / "clash", "clash.zip", units=2, footprint="SOIC-14", pads=("1", "2", "3"), step=NEW_STEP)
    dialog = make_dialog(clash)
    assert reason_texts(dialog)[0] == ALREADY
    assert any(text.startswith("Choose Overwrite, Rename or Skip for footprint SOIC-14") for text in reason_texts(dialog))
    assert not any("symbol" in text or "3D model" in text for text in reason_texts(dialog)[1:])
    tick_replace(qtbot, dialog)
    # ticked, the part's own items are settled; the other part's footprint still needs its choice
    assert any(text.startswith("Choose Overwrite, Rename or Skip for footprint SOIC-14") for text in reason_texts(dialog))
    assert ALREADY not in reason_texts(dialog) and not dialog._install_btn.isEnabled()


def test_overwrite_for_the_parts_own_symbol_is_the_tick(qtbot, make_dialog, packages, atomic_custom):
    install_wrong_part(qtbot, make_dialog, packages)
    before = digest_tree(atomic_custom.custom_dir)
    dialog = make_dialog(packages["corrected"])
    key = f"symbol:{LIB}:{PART}"
    dialog._conflict_rows[key]._overwrite_btn.click()
    wait_current(qtbot, dialog)
    # one way to replace: the tick, with its table, its lists and its backup; a bare overwrite was not stored
    assert dialog._replace_box.is_replacing() and dialog._plan.is_replace
    assert key not in dialog._resolutions and dialog._conflict_rows == {}
    assert dialog._install_btn.text() == "Replace Part" and dialog._install_btn.isEnabled()
    assert dialog._strip.text().startswith("✓ Ready to replace: ")
    assert digest_tree(atomic_custom.custom_dir) == before  # nothing is written until Replace Part is pressed
    dialog._replace_box.tick().click()  # the user takes the tick off again
    wait_current(qtbot, dialog)
    assert not dialog._plan.is_replace and reason_texts(dialog) == [ALREADY]  # the choice was never kept


def test_overwrite_for_the_parts_own_3d_model_is_the_tick_too(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    key = next(k for k in dialog._conflict_rows if k.startswith("model:"))
    dialog._conflict_rows[key]._overwrite_btn.click()
    wait_current(qtbot, dialog)
    assert dialog._replace_box.is_replacing() and dialog._plan.is_replace and key not in dialog._resolutions


def test_rename_keeps_both_parts_and_the_strip_then_asks_for_the_rest(qtbot, make_dialog, packages, atomic_custom):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    symbol_key = f"symbol:{LIB}:{PART}"
    dialog._conflict_rows[symbol_key]._rename_btn.click()
    wait_current(qtbot, dialog)
    assert not dialog._replace_box.is_replacing() and not dialog._plan.is_replace
    assert ALREADY not in reason_texts(dialog)  # a second part is made: the rest of its items ask for themselves
    for key in [k for k in dialog._conflict_rows if k != symbol_key and k in {c.key for c in dialog._plan.unresolved_conflicts}]:
        dialog._conflict_rows[key]._rename_btn.click()
        wait_current(qtbot, dialog)
    assert dialog._install_btn.isEnabled() and dialog._install_btn.text() == "Install Part"
    install(qtbot, dialog)
    names = [ref.name for ref in kicad_files.find_symbols(kicad_files.parse_bytes(library_file(atomic_custom).read_bytes(), "l").root)]
    assert names.count(PART) == 1 and f"{PART}_2" in names  # the installed part is untouched and the second one is added


def test_a_part_that_is_not_installed_has_no_own_items_and_its_conflicts_read_as_before(qtbot, make_dialog, packages):
    dialog = make_dialog(packages["wrong"])
    assert not dialog._replace_box.is_active() and dialog._plan_answer.own == frozenset()
    assert ALREADY not in reason_texts(dialog)


# the table of what differs, Keep mine, the lists


def test_the_table_shows_both_values_and_keep_mine_keeps_the_hand_corrected_description(
    qtbot, make_dialog, corrected_props, atomic_custom
):
    install_wrong_part(qtbot, make_dialog, corrected_props)
    library = correct_by_hand(atomic_custom)
    dialog = make_dialog(corrected_props["corrected_text"])
    tick_replace(qtbot, dialog)
    box = dialog._replace_box
    table = box.table()
    rows = {table.item(r, 0).text(): (table.item(r, 1).text(), table.item(r, 2).text()) for r in range(table.rowCount())}
    # every difference is there: the user's own description beside the package's, the field only the installed part has
    assert rows["Description"] == (HAND_DESCRIPTION, NEW_DESCRIPTION) and rows["House PN"] == ("HP-1", "none")
    assert [table.item(r, 0).text() for r in range(3)] == ["Pins", "Footprint", "3D model"]
    assert box.keep_box("field:House PN").isChecked() and not box.keep_box("description").isChecked()
    assert dialog._strip.text().startswith("✓ Ready to replace: ")

    box.keep_box("description").click()
    wait_current(qtbot, dialog)
    assert box.kept_fields() == {"description": True} and box.keep_box("description").isChecked()
    assert table.item(list(rows).index("Description"), 2).toolTip().startswith("Not used: you kept the installed value.")
    # the preview shows the value that will be written, not the package's
    changes = [dialog._preview.topLevelItem(i) for i in range(dialog._preview.topLevelItemCount())]
    field_rows = next(item for item in changes if item.text(0).startswith("Field changes"))
    texts = [field_rows.child(i).text(0) + " " + field_rows.child(i).text(1) for i in range(field_rows.childCount())]
    assert any(text.startswith("Set Description") and HAND_DESCRIPTION in text for text in texts)

    result = install(qtbot, dialog)
    assert result.ok
    assert description_on_disk(atomic_custom) == HAND_DESCRIPTION  # a value the user typed is not lost
    fields = fields_on_disk(library)
    assert fields["House PN"] == "HP-1" and fields["Footprint"] == f"{SHARED}:SOIC-14"


@pytest.fixture
def segoe_ui(qapp):
    """Segoe UI 9, the font of the owner's screen, for a test of what fits in a cell (the offscreen stand-in is twice as wide)."""
    import os

    from PySide6.QtGui import QFont, QFontDatabase

    path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "segoeui.ttf"
    if not path.is_file():
        pytest.skip("Segoe UI is not installed on this machine, so what fits in a cell cannot be measured")
    font_id = QFontDatabase.addApplicationFont(str(path))
    old = qapp.font()
    qapp.setFont(QFont("Segoe UI", 9))
    yield
    qapp.setFont(old)
    QFontDatabase.removeApplicationFont(font_id)


def test_two_descriptions_of_fifty_characters_can_be_read_and_compared_at_the_first_size(
    qtbot, make_dialog, packages, atomic_custom, tmp_path, segoe_ui
):
    """The owner's complaint (plan 22-22): the values were cut to ten characters, so Keep mine was a guess."""
    from kicad_lib_manager.widgets.import_dialog import _EDIT_SIZE
    from kicad_lib_manager.widgets.replace_box import CELL_PAD_X, wrap_text

    old_text = "Quad op amp, 3 V to 32 V, low power (my note)"
    new_text = "Quad operational amplifier, 3 V to 32 V (TI spec)"
    assert 44 <= len(old_text) <= 52 and 44 <= len(new_text) <= 52
    install_wrong_part(qtbot, make_dialog, packages)
    path = library_file(atomic_custom)
    path.write_bytes(path.read_bytes().decode("utf-8").replace('"Test part"', f'"{old_text}"').encode("utf-8"))
    corrected = package(
        tmp_path / "downloads4", "long.zip", units=2, footprint="SOIC-14", pads=("1", "2", "3", "4"), step=NEW_STEP,
        props={**ATOMIC_PROPS, "Description": new_text},
    )
    dialog = make_dialog(corrected)
    dialog.resize(_EDIT_SIZE)  # the size the edit step opens at
    tick_replace(qtbot, dialog)
    qtbot.wait(100)
    table = dialog._replace_box.table()
    row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == "Description")
    for column, text in ((1, old_text), (2, new_text)):
        assert table.item(row, column).text() == text
        lines, cut = wrap_text(table.font(), text, table.columnWidth(column) - 2 * CELL_PAD_X)
        assert not cut, f"column {column} cuts {text!r}: {lines}"
        assert " ".join(lines) == text
    assert table.rowHeight(row) >= 2 * table.fontMetrics().lineSpacing()  # the row grew to hold the lines
    assert not table.horizontalScrollBar().isVisible()


def test_without_keep_mine_the_package_value_is_written_and_the_hand_field_stays_without_a_click(
    qtbot, make_dialog, corrected_props, atomic_custom
):
    install_wrong_part(qtbot, make_dialog, corrected_props)
    correct_by_hand(atomic_custom)
    dialog = make_dialog(corrected_props["corrected_text"])
    tick_replace(qtbot, dialog)
    assert dialog._replace_box.kept_fields() == {}  # nothing was clicked
    install(qtbot, dialog)
    fields = fields_on_disk(library_file(atomic_custom))
    assert fields["Description"] == NEW_DESCRIPTION and fields["House PN"] == "HP-1"


def test_taking_the_tick_off_a_hand_added_field_removes_it_from_the_library(
    qtbot, make_dialog, corrected_props, atomic_custom
):
    install_wrong_part(qtbot, make_dialog, corrected_props)
    correct_by_hand(atomic_custom)
    dialog = make_dialog(corrected_props["corrected_text"])
    tick_replace(qtbot, dialog)
    dialog._replace_box.keep_box("field:House PN").click()
    wait_current(qtbot, dialog)
    assert dialog._replace_box.kept_fields() == {"field:House PN": False}
    install(qtbot, dialog)
    assert "House PN" not in fields_on_disk(library_file(atomic_custom))


def test_a_part_whose_only_differences_are_kept_fields_has_nothing_to_replace_until_a_tick_is_taken_off(
    qtbot, make_dialog, packages, atomic_custom
):
    install_wrong_part(qtbot, make_dialog, packages)
    path = library_file(atomic_custom)
    path.write_bytes(path.read_bytes().decode("utf-8").replace('"Test part"', f'"{HAND_DESCRIPTION}"').encode("utf-8"))
    dialog = make_dialog(packages["wrong"])
    tick_replace(qtbot, dialog)
    assert dialog._install_btn.isEnabled()  # the package's Description differs from the corrected one
    dialog._replace_box.keep_box("description").click()
    wait_current(qtbot, dialog)
    assert dialog._strip.text() == f"Nothing to replace: this package is identical to {PART} in {LIB}."
    assert not dialog._install_btn.isEnabled()
    assert not dialog._replace_box._diff_box.isHidden()  # the table stays, so a tick can be taken off
    assert dialog._replace_box._notes == []  # and the `Nothing differs` line is not shown
    dialog._replace_box.keep_box("description").click()
    wait_current(qtbot, dialog)
    assert dialog._install_btn.isEnabled()


def test_another_part_another_library_or_a_new_package_clears_the_kept_fields(qtbot, make_dialog, corrected_props, atomic_custom):
    install_wrong_part(qtbot, make_dialog, corrected_props)
    correct_by_hand(atomic_custom)
    dialog = make_dialog(corrected_props["corrected_text"])
    tick_replace(qtbot, dialog)
    dialog._replace_box.keep_box("description").click()
    wait_current(qtbot, dialog)
    set_library(dialog, OTHER_LIB)
    wait_current(qtbot, dialog)
    assert dialog._replace_box.kept_fields() == {} and not dialog._replace_box.is_active()
    set_library(dialog, LIB)
    wait_current(qtbot, dialog)
    assert not dialog._replace_box.is_replacing() and dialog._replace_box.kept_fields() == {}


def test_the_lists_name_the_files_that_go_and_the_files_that_stay_before_the_press(qtbot, make_dialog, packages, tmp_path, atomic_custom):
    install_wrong_part(qtbot, make_dialog, packages)
    # LM358N uses the installed part's footprint (a second part on SOIC-8), so SOIC-8 stays
    second = make_dialog(package(tmp_path / "second", "second.zip", symbol="LM358N", footprint="SOIC-8B"))
    install(qtbot, second)
    second.accept()
    path = library_file(atomic_custom)
    path.write_bytes(path.read_bytes().decode("utf-8").replace(f"{SHARED}:SOIC-8B", f"{SHARED}:SOIC-8").encode("utf-8"))
    dialog = make_dialog(package(tmp_path / "same_name", "same_name.zip", units=2, footprint="SOIC-8", pads=("1", "2", "3")))
    tick_replace(qtbot, dialog)
    box = dialog._replace_box
    assert box._removed_box.isHidden()  # nothing goes: SOIC-8 is another part's too
    assert not box._kept_box.isHidden() and box._kept_title.text() == "Files kept for other parts (1)"
    texts = [label.text() for label in box._kept_rows.findChildren(type(box._explain))]
    assert texts[0] == f"Custom/Footprints/{SHARED}.pretty/SOIC-8.kicad_mod stays: LM358N also uses it."
    assert texts[1] == f"The new footprint is added as SOIC-8_{PART}, beside it."


def test_the_removed_files_are_named_in_the_box_and_in_amber_in_the_preview(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    tick_replace(qtbot, dialog)
    box = dialog._replace_box
    assert box._removed_title.text() == "Files that will be removed (1)" and not box._removed_box.isHidden()
    assert box._removed_list.item(0).text() == f"Custom/Footprints/{SHARED}.pretty/SOIC-8.kicad_mod"
    removed_row = next(r for r in range(dialog._preview.topLevelItem(0).childCount())
                       if dialog._preview.topLevelItem(0).child(r).text(0).startswith("- "))
    item = dialog._preview.topLevelItem(0).child(removed_row)
    assert item.text(1) == "removed" and item.foreground(1).color().name() == "#8a5200"


def test_a_different_mpn_gives_the_reason_link_that_focuses_the_tick(qtbot, make_dialog, packages, tmp_path):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(package(tmp_path / "downloads2", "mpn.zip", units=2))
    dialog._field_edits["mpn"].setText("LM324X")
    dialog._field_edits["mpn"].textEdited.emit("LM324X")
    wait_current(qtbot, dialog)
    tick_replace(qtbot, dialog)
    assert reason_texts(dialog) == ["The MPN differs from the installed part"]
    assert dialog._strip_reasons[0].target == "replace" and not dialog._install_btn.isEnabled()
    dialog._on_reason_link("reason:0")
    assert dialog.focusWidget() is dialog._replace_box.tick()


def test_the_kicad_open_line_follows_the_tick_and_refuses_nothing(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"], core_with(kicad_running=lambda: ["kicad.exe"]))
    box = dialog._replace_box
    assert box._kicad_line.isHidden()  # looking at an installed part starts no check
    tick_replace(qtbot, dialog)
    qtbot.waitUntil(lambda: not box._kicad_line.isHidden(), timeout=10000)
    assert box._kicad_line.text().startswith("⚠ KiCad is open and may hold an old copy of this library.")
    assert dialog._install_btn.isEnabled()  # it only warns
    box.tick().click()
    assert box._kicad_line.isHidden()
    quiet = make_dialog(packages["corrected"], core_with(kicad_running=lambda: []))
    tick_replace(qtbot, quiet)
    qtbot.wait(100)
    assert quiet._replace_box._kicad_line.isHidden()


def test_the_base_of_other_parts_is_a_reason_that_focuses_the_tick(qtbot, make_dialog, packages):
    from kicad_lib_manager.importer.form import FormStatus, blocking_reasons
    from kicad_lib_manager.importer.plan import InstallPlan

    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    sentence = f"{PART} is the base of LM324N_B, so it cannot be replaced on its own. Delete those parts first, or keep it."
    issue = Issue(Severity.ERROR, "replace.base", sentence)
    plan = replace(dialog._plan, issues=(*dialog._plan.issues, issue))
    status = dialog._form_status()
    reasons = blocking_reasons(replace(status, updating=False, own_items=frozenset()), plan)
    assert [r for r in reasons if r.text == sentence][0].target == "replace"


# fix 2: the preview tree shows the file name whole at the window's first size


def test_at_the_first_size_a_files_row_shows_its_file_name_whole_for_a_replace(qtbot, make_dialog, packages):
    install_wrong_part(qtbot, make_dialog, packages)
    dialog = make_dialog(packages["corrected"])
    tick_replace(qtbot, dialog)
    assert (dialog.width(), dialog.height()) == (1100, 720) or dialog.width() >= 1000
    rows = drawn_file_rows(dialog)
    assert len(rows) == 4
    for text, drawn in rows:
        assert name_is_whole(dialog, text, drawn), (text, drawn)  # the file name whole, the folders gave way
        assert drawn[:2] == text[:2]  # the glyph stays in front
    section = dialog._preview.topLevelItem(0)
    removed = next(section.child(i).toolTip(0) for i in range(section.childCount()) if section.child(i).text(0).startswith("- "))
    assert removed == f"- Custom/Footprints/{SHARED}.pretty/SOIC-8.kicad_mod"  # the whole path is the tooltip


def test_a_plain_import_keeps_its_look_and_shows_the_file_names_whole(qtbot, make_dialog):
    dialog = make_dialog(UL_ZIP)
    dialog._field_edits["description"].setText("Dual N-channel MOSFET, 30 V")
    dialog._field_edits["description"].textEdited.emit("Dual N-channel MOSFET, 30 V")
    wait_current(qtbot, dialog)
    rows = drawn_file_rows(dialog)
    assert rows
    for text, drawn in rows:
        assert name_is_whole(dialog, text, drawn), (text, drawn)
    assert dialog._preview.itemDelegateForColumn(1) is not dialog._preview.itemDelegateForColumn(0)  # only Item is drawn so
    assert dialog._strip.text().startswith("✓ Ready to install: ")


def test_a_150_character_part_in_the_real_window_does_not_widen_it_or_scroll_sideways(qtbot, make_dialog, tmp_path):
    long_part = "LONGPART" + "X" * 142
    first = make_dialog(package(tmp_path / "long1", "long1.zip", symbol=long_part))
    install(qtbot, first)
    first.accept()
    dialog = make_dialog(package(tmp_path / "long2", "long2.zip", symbol=long_part, units=2, footprint="SOIC-14", pads=("1", "2", "3", "4"), props=NEW_PROPS))
    width, hint = dialog.width(), dialog.minimumSizeHint().width()
    tick_replace(qtbot, dialog)
    qtbot.wait(100)
    assert dialog.width() == width and dialog.minimumSizeHint().width() <= max(hint, width)
    left = dialog._left_scroll
    assert not left.horizontalScrollBar().isVisible()
    assert dialog._replace_box.width() <= left.viewport().width()
    assert not dialog._replace_box.table().horizontalScrollBar().isVisible()
    part = dialog._plan_answer.part  # the importer keeps a part name to 64 characters
    assert len(part) == 64 and dialog._replace_box.heading_text() == f"{part} is already installed in {LIB}."
