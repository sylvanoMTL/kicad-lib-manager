"""The migration window, part 3: Run, the failure and Result views, and the commit step (Phase 13 Plan 16).

Every test uses a fake MigrationCore (dataclasses.replace) with small hand-built Inventory /
MigrationPlan / GateOutcome / MigrationResult values; the live Custom/ is never read, and no test
ever opens a real modal dialog or a real git repository.
"""

import threading
from dataclasses import replace
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QGuiApplication

from kicad_lib_manager.importer.commit_plan import CommitFile, CommitPlan
from kicad_lib_manager.importer.commit_step import CommitOutcome, CommitProbe
from kicad_lib_manager.importer.migration.applier import MigrationResult
from kicad_lib_manager.importer.migration.gate import GateOutcome
from kicad_lib_manager.importer.migration.inventory import Inventory
from kicad_lib_manager.importer.migration.plan import MigrationPlan, PartPlan
from kicad_lib_manager.importer.migration.precheck import Precheck
from kicad_lib_manager.importer.plan import PartText, ToolContext
from kicad_lib_manager.kicad_setup import CheckoutMismatch, wrong_checkout_refusal
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets.migration_dialog import (
    MigrationCore,
    MigrationDialog,
    RUN_REFUSAL_ACTION,
)

KEY_A = ("Custom/Symbols/Connector_USB_GCT.kicad_sym", "USB1")


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path / "qsettings"),
    )


def _empty_inventory(layout) -> Inventory:
    return Inventory(
        layout=layout, parts=(), footprints=(), models=(), model_linkers={}, bak_files=(),
        symbol_libraries=(), footprint_libraries=(), issues=(),
    )


def _part(key, source_library, target_library, new_name, *, mpn=None) -> PartPlan:
    return PartPlan(
        key=key,
        source_library=source_library,
        target_library=target_library,
        suggestion=None,
        old_name=key[1],
        new_name=new_name,
        mpn=mpn or new_name,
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


def _plan_for(inventory, parts=()) -> MigrationPlan:
    return MigrationPlan(
        layout=inventory.layout,
        parts=tuple(parts),
        ops=(),
        library_map=(),
        symbol_renames=(),
        footprint_links=(),
        model_renames=(),
        leftovers=(),
        families=(),
        conflicts=(),
        removed_libraries=(),
        bak_files=(),
        map_text="Old -> New\nFoo -> Atomic_Connector\n",
        issues=(),
    )


def core_with(tmp_path: Path, **changes) -> MigrationCore:
    fields = {
        "check_custom": lambda custom_dir, repo_root: Precheck(True, (), "head", "main", ""),
        "read_inventory": lambda layout: _empty_inventory(layout),
        "detect_tools": lambda kicad_fp_dir: ToolContext(),
        "prepare_context": lambda inventory, tools, kicad_fp_dir, progress=None: "ctx",
        "build_plan": lambda inventory, choices, ctx: _plan_for(inventory),
        "check_plan": lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        "fingerprints": lambda inventory: {},
        "load_draft": lambda path, repo_root: Issue(Severity.INFO, "draft.none", "No saved migration draft yet."),
        "draft_file": lambda repo_root: tmp_path / "draft.json",
        "checkout_mismatch": lambda repo_root: None,
        "kicad_running": lambda: [],
        "ask_kicad_open": lambda parent, names: ConfirmAnswer.DECLINE,
        "ensure_tag": lambda custom_dir, repo_root: [],
        "apply": lambda plan, **kw: MigrationResult(True, (), (), (), None, plan, {}),
        **changes,
    }
    return replace(MigrationCore(), **fields)


@pytest.fixture
def make_dialog(qtbot, tmp_path):
    def make(core: MigrationCore | None = None) -> MigrationDialog:
        dialog = MigrationDialog(tmp_path, None, core=core or core_with(tmp_path))
        qtbot.addWidget(dialog)
        return dialog

    return make


# -- Task 1: Run itself -------------------------------------------------------------------------


def test_run_applies_on_a_worker_with_tag_first(qtbot, make_dialog, tmp_path):
    import threading

    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    calls = {"ensure_tag": 0, "apply": 0}
    gate = threading.Event()

    def fake_ensure_tag(custom_dir, repo_root):
        calls["ensure_tag"] += 1
        return [Issue(Severity.INFO, "migration.tagged", "Tagged Custom as pre-atomic at abc1234")]

    def fake_apply(plan, *, backup_root=None, progress=None, before_first_write=None, tools=None):
        calls["apply"] += 1
        pre_issues = before_first_write() if before_first_write is not None else []
        assert any(i.code == "migration.tagged" for i in pre_issues)
        if progress is not None:
            progress("Writing files...", 1, 2)
        gate.wait(60)  # held open so the test can observe the running page before it completes
        return MigrationResult(True, tuple(pre_issues), ("x",), (), None, plan, {})

    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        ensure_tag=fake_ensure_tag,
        apply=fake_apply,
    )
    dialog = make_dialog(core)
    dialog.show()
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)

    dialog._run_btn.click()
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._running_page, timeout=30000)
    assert dialog.is_running()
    qtbot.waitUntil(lambda: dialog._running_label.text() == "Writing files...", timeout=30000)

    dialog.close()
    assert dialog.isVisible()  # a close attempt is ignored while Run is active

    gate.set()
    qtbot.waitUntil(lambda: calls["apply"] == 1 and not dialog.is_running(), timeout=30000)
    assert calls["ensure_tag"] == 1


def test_wrong_checkout_refuses_run(qtbot, make_dialog, tmp_path):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    mismatch = CheckoutMismatch("D:/Work/Libs-importer", "D:/Work/Libs")
    calls = {"kicad_running": 0, "ensure_tag": 0, "apply": 0}

    def fake_kicad_running():
        calls["kicad_running"] += 1
        return []

    def fake_ensure_tag(custom_dir, repo_root):
        calls["ensure_tag"] += 1
        return []

    def fake_apply(plan, **kw):
        calls["apply"] += 1
        return MigrationResult(True, (), (), (), None, plan, {})

    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        checkout_mismatch=lambda repo_root: mismatch,
        kicad_running=fake_kicad_running,
        ensure_tag=fake_ensure_tag,
        apply=fake_apply,
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)

    dialog._run_btn.click()
    qtbot.waitUntil(lambda: not dialog._run_failure_banner.isHidden(), timeout=30000)
    text = dialog._run_failure_body.toPlainText()
    assert wrong_checkout_refusal(mismatch, RUN_REFUSAL_ACTION) in text
    assert "Running it here would rewrite a copy KiCad does not read." in text

    qtbot.wait(50)
    assert calls["kicad_running"] == 0
    assert calls["ensure_tag"] == 0
    assert calls["apply"] == 0
    assert dialog._stack.currentWidget() is dialog._edit_page
    assert dialog._run_btn.isEnabled()
    assert not dialog.is_running()

    # None (no mismatch) runs normally: a second dialog with checkout_mismatch returning None
    apply_calls = []
    core2 = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        checkout_mismatch=lambda repo_root: None,
        apply=lambda plan, **kw: apply_calls.append(1) or MigrationResult(True, (), (), (), None, plan, {}),
    )
    dialog2 = make_dialog(core2)
    qtbot.waitUntil(lambda: dialog2._run_btn.isEnabled(), timeout=30000)
    dialog2._run_btn.click()
    qtbot.waitUntil(lambda: len(apply_calls) == 1, timeout=30000)


def test_kicad_open_asks_before_run(qtbot, make_dialog, tmp_path):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")

    def plan_core(**overrides):
        return core_with(
            tmp_path,
            build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
            check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
            ensure_tag=lambda custom_dir, repo_root: [],
            **overrides,
        )

    # -- Cancel: writes nothing --
    ask_calls: list = []
    apply_calls: list = []

    def ask_cancel(parent, names):
        ask_calls.append(list(names))
        return ConfirmAnswer.DECLINE

    core = plan_core(
        kicad_running=lambda: ["kicad"],
        ask_kicad_open=ask_cancel,
        apply=lambda plan, **kw: apply_calls.append(1) or MigrationResult(True, (), (), (), None, plan, {}),
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: len(ask_calls) == 1, timeout=30000)
    assert ask_calls[0] == ["kicad"]
    qtbot.wait(50)
    assert apply_calls == []
    assert not dialog.is_running()

    # -- Retry: checks again --
    running_calls = {"n": 0}
    ask_calls2: list = []
    apply_calls2: list = []

    def kicad_running_retry():
        running_calls["n"] += 1
        return ["kicad"] if running_calls["n"] == 1 else []

    def ask_retry(parent, names):
        ask_calls2.append(list(names))
        return ConfirmAnswer.RETRY

    core2 = plan_core(
        kicad_running=kicad_running_retry,
        ask_kicad_open=ask_retry,
        apply=lambda plan, **kw: apply_calls2.append(1) or MigrationResult(True, (), (), (), None, plan, {}),
    )
    dialog2 = make_dialog(core2)
    qtbot.waitUntil(lambda: dialog2._run_btn.isEnabled(), timeout=30000)
    dialog2._run_btn.click()
    qtbot.waitUntil(lambda: len(apply_calls2) == 1, timeout=30000)
    assert running_calls["n"] == 2
    assert len(ask_calls2) == 1

    # -- Run anyway: applies --
    ask_calls3: list = []
    apply_calls3: list = []

    def ask_anyway(parent, names):
        ask_calls3.append(list(names))
        return ConfirmAnswer.WRITE

    core3 = plan_core(
        kicad_running=lambda: ["kicad"],
        ask_kicad_open=ask_anyway,
        apply=lambda plan, **kw: apply_calls3.append(1) or MigrationResult(True, (), (), (), None, plan, {}),
    )
    dialog3 = make_dialog(core3)
    qtbot.waitUntil(lambda: dialog3._run_btn.isEnabled(), timeout=30000)
    dialog3._run_btn.click()
    qtbot.waitUntil(lambda: len(apply_calls3) == 1, timeout=30000)
    assert len(ask_calls3) == 1


def test_failed_run_shows_reasons_and_rebuilds(qtbot, make_dialog, tmp_path):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    load_calls = {"n": 0}

    def fake_read_inventory(layout):
        load_calls["n"] += 1
        return _empty_inventory(layout)

    issue1 = Issue(Severity.ERROR, "migration.outside_custom", "oops1 is outside Custom; nothing was written")
    issue2 = Issue(Severity.ERROR, "migration.outside_custom", "oops2 is outside Custom; nothing was written")
    rolled_back = Issue(Severity.INFO, "migration.rolled_back", "The migration failed; every change was undone.")

    def fake_apply(plan, **kw):
        return MigrationResult(False, (issue1, issue2, rolled_back), (), (), None, plan, {})

    core = core_with(
        tmp_path,
        read_inventory=fake_read_inventory,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        apply=fake_apply,
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    assert load_calls["n"] == 1

    dialog._run_btn.click()
    qtbot.waitUntil(lambda: not dialog._run_failure_banner.isHidden(), timeout=30000)
    text = dialog._run_failure_body.toPlainText()
    assert issue1.text in text
    assert issue2.text in text
    assert "Every file was restored." in text

    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._edit_page, timeout=30000)
    qtbot.waitUntil(lambda: load_calls["n"] == 2, timeout=30000)

    # migration.rollback_incomplete: the banner names the backup folder
    backup_dir = tmp_path / "backup"
    incomplete = Issue(
        Severity.ERROR, "migration.rollback_incomplete",
        f"file.txt could not be restored (reason); see the backup folder at {backup_dir}",
    )

    def fake_apply2(plan, **kw):
        return MigrationResult(False, (issue1, incomplete), (), (), backup_dir, plan, {})

    core2 = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        apply=fake_apply2,
    )
    dialog2 = make_dialog(core2)
    qtbot.waitUntil(lambda: dialog2._run_btn.isEnabled(), timeout=30000)
    dialog2._run_btn.click()
    qtbot.waitUntil(lambda: not dialog2._run_failure_banner.isHidden(), timeout=30000)
    text2 = dialog2._run_failure_body.toPlainText()
    assert incomplete.text in text2
    assert str(backup_dir) in text2


# -- Task 2: the Result view, map, Copy/open file, Generate/chooser buttons, the commit panel -----


def test_successful_run_shows_result_and_clears_draft(qtbot, make_dialog, tmp_path):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    clear_calls = []
    migrated_results = []
    plan_holder = {}

    def fake_clear_draft(path):
        clear_calls.append(path)
        return None

    def fake_apply(plan, **kw):
        plan_holder["plan"] = plan
        return MigrationResult(True, (), (), (), None, plan, {})

    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        apply=fake_apply,
        clear_draft=fake_clear_draft,
    )
    dialog = make_dialog(core)
    dialog.migrated.connect(lambda result: migrated_results.append(result))
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)

    dialog._run_btn.click()
    # the worker chain (checkout/kicad/apply) ends on a later event-loop turn: wait for the page the test asserts
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._result_page, timeout=30000)

    assert dialog._stack.currentWidget() is dialog._result_page
    assert len(clear_calls) == 1
    assert len(migrated_results) == 1
    assert migrated_results[0].ok
    assert dialog._result_title.text() == "Migration done"
    assert dialog._result_map_text.isReadOnly()
    assert dialog._result_map_text.toPlainText() == plan_holder["plan"].map_text
    assert dialog._next_steps_label.text() == (
        "Next: check the KiCad project the library lists go into, press Generate Tables so KiCad finds the new "
        "libraries, then commit below, then press Pin Atomic Libraries in KiCad... to pin them and show the MPN "
        "and Manufacturer columns."
    )


def test_copy_and_open_map(qtbot, make_dialog, tmp_path):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    open_calls = []

    def fake_open_file(path):
        open_calls.append(path)

    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        open_file=fake_open_file,
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._result_page, timeout=30000)
    assert dialog._stack.currentWidget() is dialog._result_page

    dialog._copy_map_btn.click()
    clipboard = QGuiApplication.clipboard()
    assert clipboard.text() == dialog._result_map_text.toPlainText()

    dialog._open_map_btn.click()
    assert len(open_calls) == 1
    assert open_calls[0] == dialog._layout.custom_dir / "MIGRATION-ATOMIC.md"


def test_generate_and_chooser_buttons_emit(qtbot, make_dialog, tmp_path):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._result_page, timeout=30000)
    assert dialog._stack.currentWidget() is dialog._result_page

    generate_calls = []
    chooser_calls = []
    dialog.generate_requested.connect(lambda: generate_calls.append(1))
    dialog.setup_chooser_requested.connect(lambda: chooser_calls.append(1))

    dialog._generate_btn.click()
    assert generate_calls == [1]
    dialog._chooser_btn.click()
    assert chooser_calls == [1]


def test_commit_panel_offered_and_probed(qtbot, make_dialog, tmp_path):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    commit_plan_calls = []
    probe_calls = []
    recheck_calls = []
    run_commit_calls = []
    open_check_calls = []
    commit_gate = threading.Event()

    def fake_commit_plan(result, plan):
        cplan = CommitPlan(
            repo_root=tmp_path,
            custom_dir=tmp_path / "Custom",
            custom_rel="Custom",
            files=(
                CommitFile(
                    "Symbols/Atomic_Connector.kicad_sym", "Custom/Symbols/Atomic_Connector.kicad_sym",
                    tmp_path / "Custom/Symbols/Atomic_Connector.kicad_sym", "symbol_lib", "sha", None,
                ),
                CommitFile(
                    "Symbols/Old.kicad_sym", "Custom/Symbols/Old.kicad_sym",
                    tmp_path / "Custom/Symbols/Old.kicad_sym", "symbol_lib", "", None, deleted=True,
                ),
            ),
            library="Atomic_ libraries", new_library=False, symbol="", footprint=None, model=None,
            vendor="Atomic_ migration", package=None, date="2026-01-01", overwrite=False, backup_dir=None,
            issues=(), message="Migrate Custom parts to Atomic_ libraries",
        )
        commit_plan_calls.append((result, plan))
        return cplan

    def fake_probe_commit(cplan, *, kicad_fp_dir=None, cancelled=None, git=None):
        probe_calls.append(cplan)
        return CommitProbe(state="ready", branch="feature", head="abc1234", parent_ok=False)

    def fake_recheck_commit(cplan, *, kicad_fp_dir=None, cancelled=None, git=None):
        recheck_calls.append(cplan)
        return (cplan, CommitProbe(state="ready", branch="feature", head="abc1234", parent_ok=False))

    def fake_run_commit(cplan, message, bump_parent, *, expected_branch=None, progress=None, kicad_fp_dir=None, git=None):
        run_commit_calls.append((cplan, message, bump_parent))
        commit_gate.wait(5)
        return CommitOutcome(custom_commit="abc1234", custom_branch="feature")

    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        commit_plan=fake_commit_plan,
        probe_commit=fake_probe_commit,
        recheck_commit=fake_recheck_commit,
        run_commit=fake_run_commit,
    )
    dialog = make_dialog(core)
    dialog.show()
    dialog.atomic_check_requested.connect(lambda rel, name: open_check_calls.append((rel, name)))
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._result_page, timeout=30000)
    assert dialog._stack.currentWidget() is dialog._result_page

    qtbot.waitUntil(lambda: len(commit_plan_calls) == 1, timeout=30000)
    qtbot.waitUntil(lambda: len(probe_calls) == 1, timeout=30000)

    panel = dialog._commit_panel
    assert panel is not None
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=30000)
    assert any("deleted" in panel._files_list.item(i).text() for i in range(panel._files_list.count()))

    panel.open_check_requested.emit("Custom/Symbols/Atomic_Connector.kicad_sym", "P1")
    assert open_check_calls == [("Custom/Symbols/Atomic_Connector.kicad_sym", "P1")]

    panel.check_again_requested.emit()
    qtbot.waitUntil(lambda: len(recheck_calls) == 1, timeout=30000)

    panel.commit_requested.emit("Migrate parts", True)
    qtbot.waitUntil(lambda: len(run_commit_calls) == 1, timeout=30000)
    assert run_commit_calls[0][1] == "Migrate parts"
    assert run_commit_calls[0][2] is True
    assert dialog.is_committing()

    dialog.close()
    assert dialog.isVisible()  # closing is blocked while the commit runs

    commit_gate.set()
    qtbot.waitUntil(lambda: not dialog.is_committing(), timeout=30000)


# -- Gap G-13-1-g: the Result view shows and changes the Destination (13-28) ---------------------


def _result_dialog(qtbot, make_dialog, tmp_path, **changes):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        **changes,
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._result_page, timeout=30000)
    assert dialog._stack.currentWidget() is dialog._result_page
    return dialog


def test_result_view_shows_the_project_and_browse_picks_one(qtbot, make_dialog, tmp_path):
    from kicad_lib_manager.widgets.migration_dialog import (
        DESTINATION_LABEL,
        NO_PROJECT_PLACEHOLDER,
    )
    from kicad_lib_manager.widgets.theme import AMBER

    folder = tmp_path / "board"
    gone = tmp_path / "gone"
    other = tmp_path / "other" / "other.kicad_pro"
    picks = []
    answers = {"value": str(other)}

    def fake_pick(parent, start):
        picks.append((parent, start))
        return answers["value"]

    dialog = _result_dialog(qtbot, make_dialog, tmp_path, pick_project=fake_pick)
    assert DESTINATION_LABEL == "Library lists go to:"
    assert dialog._dest_edit.isReadOnly()
    assert dialog._dest_edit.placeholderText() == NO_PROJECT_PLACEHOLDER == "No KiCad project picked"

    dialog.set_destination(f"board ({folder})", None, folder=str(folder))
    assert dialog._dest_edit.text() == f"board ({folder})"
    assert dialog.destination_text() == f"board ({folder})"
    assert dialog._dest_note.isHidden()

    note = "No KiCad project is picked. Press Browse... to pick the project the library lists go into."
    dialog.set_destination("", note)
    assert dialog._dest_edit.text() == ""
    assert dialog.destination_text() == ""
    assert not dialog._dest_note.isHidden()
    assert dialog._dest_note.text() == note
    assert AMBER in dialog._dest_note.styleSheet()

    # a typed text is shown as typed, with the note of its state
    dialog.set_destination("A&B <x>", "This folder does not exist.", folder=str(gone))
    assert dialog._dest_edit.text() == "A&B <x>"
    assert dialog._dest_note.text() == "This folder does not exist."
    assert not dialog._dest_note.isHidden()

    # the dialog never looks at the disk: a folder that does not exist given with no note shows no note
    dialog.set_destination(f"ghost ({gone})", None, folder=str(gone))
    assert dialog._dest_note.isHidden()

    dialog.set_destination(f"board ({folder})", None, folder=str(folder))
    emitted = []
    dialog.destination_changed.connect(emitted.append)
    dialog._browse_dest_btn.click()
    assert emitted == [str(other)]
    assert picks == [(dialog, str(folder))]

    answers["value"] = ""
    dialog._browse_dest_btn.click()
    assert emitted == [str(other)]

    # no folder known: the pick starts in the home folder
    dialog.set_destination("", note)
    picks.clear()
    dialog._browse_dest_btn.click()
    assert picks == [(dialog, str(Path.home()))]


def test_destination_field_elides_in_the_middle_and_follows_the_width(qtbot, make_dialog, tmp_path):
    dialog = _result_dialog(qtbot, make_dialog, tmp_path)
    full = "Project (" + "C:/" + "/".join(["folder" * 2] * 6) + ")"
    edit = dialog._dest_edit

    # not shown yet: the field holds the whole text and is elided when it gets its width
    dialog.set_destination(full, None, folder="x")
    assert edit.text() == full

    dialog.resize(700, 600)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert "…" in edit.text() and edit.text() != full
    assert edit.text().startswith("Project (") and edit.text().endswith(")")
    assert edit.toolTip() == full
    assert dialog.destination_text() == full
    narrow = len(edit.text())

    dialog.resize(1700, 600)
    qtbot.waitUntil(lambda: edit.text() == full, timeout=10000)
    assert edit.toolTip() == full

    dialog.resize(dialog.minimumSizeHint().width(), 600)
    qtbot.waitUntil(lambda: edit.text() != full, timeout=10000)
    assert "…" in edit.text() and len(edit.text()) <= narrow + 2
    dialog.close()


def test_result_status_follows_severity(qtbot, make_dialog, tmp_path):
    from kicad_lib_manager.widgets.theme import AMBER, ERROR, MUTED, SUCCESS

    dialog = _result_dialog(qtbot, make_dialog, tmp_path)
    existing = tmp_path / "existing"
    existing.mkdir()
    dialog.set_destination(str(existing))
    for severity, colour in (
        (Severity.ERROR, ERROR),
        (Severity.SUCCESS, SUCCESS),
        (Severity.WARNING, AMBER),
        (Severity.INFO, MUTED),
    ):
        dialog.set_result_status("something happened", severity)
        assert not dialog._result_status.isHidden()
        assert dialog._result_status.text() == "something happened"
        assert colour in dialog._result_status.styleSheet()

    # the same folder again keeps the status; another folder clears it
    dialog.set_destination(str(existing))
    assert not dialog._result_status.isHidden()
    other = tmp_path / "other"
    other.mkdir()
    dialog.set_destination(str(other))
    assert dialog._result_status.isHidden()
    assert dialog._result_status.text() == ""


# -- Phase 18 plan 18-17 (A4, category D): the migration window also shows a dialog over itself ------


def test_refused_run_shows_a_dialog(qtbot, make_dialog, tmp_path, dialogs):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    mismatch = CheckoutMismatch("D:/Work/Libs-importer", "D:/Work/Libs")
    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        checkout_mismatch=lambda repo_root: mismatch,
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: not dialog._run_failure_banner.isHidden(), timeout=30000)

    (call,) = dialogs.calls
    assert call.parent is dialog
    assert (call.title, call.level) == ("Run Migration", "error")
    assert call.lines == (dialog._run_failure_title.text(), dialog._run_failure_body.toPlainText())
    assert wrong_checkout_refusal(mismatch, RUN_REFUSAL_ACTION) in call.lines[1]  # the banner keeps showing it


def test_failed_run_shows_a_dialog(qtbot, make_dialog, tmp_path, dialogs):
    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    issue1 = Issue(Severity.ERROR, "migration.outside_custom", "oops1 is outside Custom; nothing was written")
    issue2 = Issue(Severity.ERROR, "migration.outside_custom", "oops2 is outside Custom; nothing was written")
    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        apply=lambda plan, **kw: MigrationResult(False, (issue1, issue2), (), (), None, plan, {}),
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: not dialog._run_failure_banner.isHidden(), timeout=30000)

    (call,) = dialogs.calls
    assert call.parent is dialog
    assert (call.title, call.level) == ("Run Migration", "error")
    title, body = call.lines
    assert title == dialog._run_failure_title.text()
    assert issue1.text in body and issue2.text in body and "Every file was restored." in body
    assert dialog._run_failure_body.toPlainText() == body


def test_refused_start_shows_a_dialog(qtbot, make_dialog, tmp_path, dialogs):
    text = "The migration cannot start: Custom has uncommitted changes. Commit or delete them first."
    second = "A second reason of the check."
    core = core_with(
        tmp_path,
        check_custom=lambda custom_dir, repo_root: Precheck(
            False,
            (Issue(Severity.ERROR, "migration.uncommitted", text), Issue(Severity.WARNING, "migration.other", second)),
            None, None, "",
        ),
    )
    dialog = make_dialog(core)
    qtbot.waitUntil(lambda: dialog._stack.currentWidget() is dialog._refusal_page, timeout=30000)

    (call,) = dialogs.calls
    assert call.parent is dialog
    assert (call.title, call.level, call.lines) == ("Migrate to Atomic Libraries", "error", (text, second))
    assert text in dialog._refusal_text.toPlainText()  # the refusal page keeps its text


def _commit_dialog(qtbot, make_dialog, tmp_path, **changes):
    """A dialog on its Result view with a commit plan and a ready probe; `changes` replace more core fields."""
    cplan = CommitPlan(
        repo_root=tmp_path, custom_dir=tmp_path / "Custom", custom_rel="Custom",
        files=(
            CommitFile(
                "Symbols/Atomic_Connector.kicad_sym", "Custom/Symbols/Atomic_Connector.kicad_sym",
                tmp_path / "Custom/Symbols/Atomic_Connector.kicad_sym", "symbol_lib", "sha", None,
            ),
        ),
        library="Atomic_ libraries", new_library=False, symbol="", footprint=None, model=None,
        vendor="Atomic_ migration", package=None, date="2026-01-01", overwrite=False, backup_dir=None,
        issues=(), message="Migrate Custom parts to Atomic_ libraries",
    )
    fields = {
        "commit_plan": lambda result, plan: cplan,
        "probe_commit": lambda cplan, *, kicad_fp_dir=None, cancelled=None, git=None: CommitProbe(
            state="ready", branch="feature", head="abc1234", parent_ok=False
        ),
        **changes,
    }
    dialog = _result_dialog(qtbot, make_dialog, tmp_path, **fields)
    panel_ready = lambda: dialog._commit_panel is not None and dialog._commit_panel.state() == "ready"  # noqa: E731
    qtbot.waitUntil(panel_ready, timeout=30000)
    return dialog, dialog._commit_panel


def test_failed_migration_commit_shows_a_dialog(qtbot, make_dialog, tmp_path, dialogs):
    refusal = Issue(Severity.ERROR, "commit.branch_changed", "Custom switched from main to feature/x; nothing was committed")
    dialog, panel = _commit_dialog(
        qtbot, make_dialog, tmp_path,
        run_commit=lambda cplan, message, bump, **kw: CommitOutcome(issues=(refusal,)),
    )
    assert dialogs.calls == []
    panel.commit_requested.emit("Migrate parts", False)
    qtbot.waitUntil(lambda: bool(dialogs.calls) and not dialog.is_committing(), timeout=30000)

    (call,) = dialogs.calls
    assert call.parent is dialog
    assert (call.title, call.level, call.lines) == ("Commit", "error", (refusal.text,))
    assert panel.outcome_lines()[0] == f"✖ {refusal.text}"  # the panel keeps its line


def test_successful_migration_commit_shows_no_dialog(qtbot, make_dialog, tmp_path, dialogs):
    dialog, panel = _commit_dialog(
        qtbot, make_dialog, tmp_path,
        run_commit=lambda cplan, message, bump, **kw: CommitOutcome(custom_commit="abc1234", custom_branch="feature"),
    )
    panel.commit_requested.emit("Migrate parts", False)
    qtbot.waitUntil(lambda: panel.committed() and not dialog.is_committing(), timeout=30000)
    assert dialogs.calls == []


def test_failed_migration_switch_shows_a_dialog(qtbot, make_dialog, tmp_path, dialogs):
    from kicad_lib_manager.importer.commit_step import SwitchOutcome

    reason = "git refused to switch Custom to main; nothing was committed"
    cplan = CommitPlan(
        repo_root=tmp_path, custom_dir=tmp_path / "Custom", custom_rel="Custom", files=(),
        library="Atomic_ libraries", new_library=False, symbol="", footprint=None, model=None,
        vendor="Atomic_ migration", package=None, date="2026-01-01", overwrite=False, backup_dir=None,
        issues=(), message="Migrate",
    )
    dialog = _result_dialog(
        qtbot, make_dialog, tmp_path,
        commit_plan=lambda result, plan: cplan,
        probe_commit=lambda cplan, *, kicad_fp_dir=None, cancelled=None, git=None: CommitProbe(
            state="offer_switch", reason="Custom is not on a branch: it is on the old commit abc1234, which is part of main.", head="abc1234" + "0" * 33,
            parent_dir=cplan.repo_root, parent_ok=True, parent_branch="main",
        ),
        switch_to_main=lambda cplan, **kw: SwitchOutcome(
            ok=False, issues=(Issue(Severity.ERROR, "commit.switch_failed", reason),), output="error"
        ),
    )
    qtbot.waitUntil(lambda: dialog._commit_panel is not None and dialog._commit_panel.state() == "offer_switch", timeout=30000)
    dialog._commit_panel._switch_button.click()
    qtbot.waitUntil(lambda: bool(dialogs.calls), timeout=30000)

    (call,) = dialogs.calls
    assert call.parent is dialog
    assert (call.title, call.level, call.lines) == ("Commit", "error", (reason,))


def test_the_migration_commit_step_that_cannot_sign_offers_git_name_and_email_and_checks_again_after_it(qtbot, make_dialog, tmp_path):
    from kicad_lib_manager import gitconfig, gittexts
    from kicad_lib_manager.gitops import GitContext
    from kicad_lib_manager.widgets.git_identity_dialog import IdentityCore

    saved: list = []

    def write(ctx, repo, name, email, *, everywhere=False, account_file=None):
        saved.append((name, email, everywhere))

    def probe(cplan, *, kicad_fp_dir=None, cancelled=None, git=None):
        if saved:
            return CommitProbe(state="ready", branch="main", head="abc1234", parent_ok=False)
        return CommitProbe(state="no_identity", reason=gittexts.IDENTITY_UNKNOWN, branch="main")

    part_a = _part(KEY_A, "Lib", "Atomic_Connector", "P1")
    commit_plan = CommitPlan(
        repo_root=tmp_path, custom_dir=tmp_path / "Custom", custom_rel="Custom",
        files=(
            CommitFile(
                "Symbols/Atomic_Connector.kicad_sym", "Custom/Symbols/Atomic_Connector.kicad_sym",
                tmp_path / "Custom/Symbols/Atomic_Connector.kicad_sym", "symbol_lib", "sha", None,
            ),
        ),
        library="Atomic_ libraries", new_library=False, symbol="", footprint=None, model=None,
        vendor="Atomic_ migration", package=None, date="2026-01-01", overwrite=False, backup_dir=None,
        issues=(), message="Migrate Custom parts to Atomic_ libraries",
    )
    core = core_with(
        tmp_path,
        build_plan=lambda inventory, choices, ctx: _plan_for(inventory, (part_a,)),
        check_plan=lambda plan, inventory, kicad_fp_dir: GateOutcome((), {}),
        commit_plan=lambda result, plan: commit_plan,
        probe_commit=probe,
        recheck_commit=lambda cplan, *, kicad_fp_dir=None, cancelled=None, git=None: (cplan, probe(cplan)),
    )
    dialog = make_dialog(core)
    dialog._identity_core = IdentityCore(
        read_identity=lambda ctx, repo, **kw: gitconfig.Identity("", "", gitconfig.SOURCE_NOT_SET), write_identity=write,
        find_git=lambda root: GitContext(Path("git")),
    )
    dialog.show()
    qtbot.waitUntil(lambda: dialog._run_btn.isEnabled(), timeout=30000)
    dialog._run_btn.click()
    qtbot.waitUntil(lambda: dialog._commit_panel is not None and dialog._commit_panel.state() == "no_identity", timeout=30000)
    panel = dialog._commit_panel
    assert not panel._identity_button.isHidden() and not panel._check_again_button.isHidden()

    panel._identity_button.click()
    window = dialog._identity_dialog
    assert window is not None and window.parent() is dialog
    qtbot.waitUntil(lambda: window.identity() is not None, timeout=10000)
    window._name.setText("Alex Example")
    window._name.textEdited.emit("Alex Example")
    window._email.setText("alex@example.com")
    window._email.textEdited.emit("alex@example.com")
    window._save_button.click()
    qtbot.waitUntil(lambda: bool(saved), timeout=10000)
    qtbot.waitUntil(lambda: window._result.isVisibleTo(window), timeout=10000)
    window._close_button.click()
    qtbot.waitUntil(lambda: panel.state() == "ready", timeout=30000)
    assert panel.commit_button.isEnabled() and dialog._identity_dialog is None
