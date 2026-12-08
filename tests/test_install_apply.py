"""apply_plan as a transaction: preconditions, the kicad-cli load gate, backups, rollback and the fault matrix (Phase 4, plan 07).

Plans come from build_plan over the atomic_custom / ul_package fixtures (an isolated Custom/ built in code),
or are built by hand over a synthetic Custom/ tree. Nothing here writes the real Custom/ folder or
the owner's app-data backup folder: every install gets backup_root under tmp_path.
"""

import dataclasses
import hashlib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from customfixtures import BATTERY_CHARGER
from fakecli import FakeCli
from installfixtures import UL_DESCRIPTION, V6_VERSION, target_lib, vendor_footprint, vendor_symbol_lib
from zipfixtures import STEP_BYTES, footprint_library_for, write_custom_layout

from kicad_lib_manager import fsutil
from kicad_lib_manager.importer import applier
from kicad_lib_manager.importer.applier import apply_plan
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.plan import MODEL_DIR_VAR, FileOp, InstallOptions, InstallPlan, ToolContext
from kicad_lib_manager.importer.planner import build_plan
from kicad_lib_manager.models import Issue, Severity

UL_LIBRARY = BATTERY_CHARGER
LIB = "Atomic_Analog"
EXE = Path("kicad-cli-for-tests.exe")


def _codes(issues) -> list[str]:
    return [i.code for i in issues]


def _errors(issues) -> list[Issue]:
    return [i for i in issues if i.severity is Severity.ERROR]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _with_cli(plan: InstallPlan, fake: FakeCli) -> InstallPlan:
    """The same plan with a scripted kicad-cli attached after it was built."""
    return dataclasses.replace(plan, tools=ToolContext(kicad_cli=EXE, cli_runner=fake))


def _ul_plan(atomic_custom, ul_package) -> InstallPlan:
    _, candidate = ul_package
    plan = build_plan(candidate, InstallOptions(library=UL_LIBRARY, description=UL_DESCRIPTION), atomic_custom)
    assert not plan.blocked, plan.issues
    return plan


def _hand_plan(layout: RepoLayout, *, new_library: bool, **fields) -> InstallPlan:
    """A consistent plan that installs PART/FP/X.stp into LIB and passes verify_install.

    new_library True: mkdir, model, footprint, symbol_lib with no base. False: the same
    files into an existing pair, the symbol library carrying the hash of what is on disk.
    """
    sym = vendor_symbol_lib("PART", footprint_field=f"{footprint_library_for(LIB)}:FP")
    footprint = vendor_footprint("FP", model=f"{MODEL_DIR_VAR}/X.stp")
    sym_path = layout.symbols_dir / f"{LIB}.kicad_sym"
    pretty = layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty"
    ops: list[FileOp] = []
    base = None
    if new_library:
        ops.append(FileOp("mkdir", pretty))
    else:
        existing = target_lib(V6_VERSION, ("EXISTING_A",))
        sym_path.write_bytes(existing)
        pretty.mkdir()
        base = _sha(existing)
    ops.append(FileOp("model", layout.models_dir / "X.stp", data=STEP_BYTES))
    ops.append(FileOp("footprint", pretty / "FP.kicad_mod", data=footprint))
    ops.append(FileOp("symbol_lib", sym_path, data=sym, base_sha256=base))
    values = dict(
        vendor="Ultra Librarian",
        source=layout.repo_root / "pkg.zip",
        layout=layout,
        tools=ToolContext(),
        library=LIB,
        new_symbol_lib=new_library,
        new_footprint_lib=new_library,
        symbol_names=("PART",),
        footprint_names=("FP",),
        linked_footprint="FP",
        footprint_library=footprint_library_for(LIB),
        model_file="X.stp",
        source_version=V6_VERSION,
        target_version=V6_VERSION,
        normalised=False,
        ops=tuple(ops),
        conflicts=(),
        renames=(),
        issues=(),
    )
    values.update(fields)
    return InstallPlan(**values)


@pytest.fixture
def hand_layout(tmp_path) -> RepoLayout:
    write_custom_layout(tmp_path, [], [])
    return RepoLayout.for_repo(tmp_path)


# -- D-03 load gate at apply time ---------------------------------------------------------


def test_gate_rejects_before_any_write(atomic_custom, ul_package, tmp_path, snapshot):
    plan = _with_cli(_ul_plan(atomic_custom, ul_package), FakeCli({"sym upgrade": "reject"}))
    before = snapshot(atomic_custom.custom_dir)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert "install.cli_gate_failed" in _codes(_errors(result.issues))
    assert snapshot(atomic_custom.custom_dir) == before
    assert not (tmp_path / "bk").exists()
    assert result.backup_dir is None


def test_gate_runs_on_planned_bytes(atomic_custom, ul_package, tmp_path):
    plan = _ul_plan(atomic_custom, ul_package)
    fake = FakeCli()
    result = apply_plan(_with_cli(plan, fake), backup_root=tmp_path / "bk")

    assert result.ok, result.issues
    assert [c[1:3] for c in fake.calls] == [["sym", "upgrade"], ["fp", "upgrade"]]
    symbol_op = next(op for op in plan.ops if op.kind == "symbol_lib")
    footprint_op = next(op for op in plan.ops if op.kind == "footprint")
    assert fake.inputs[0] == {f"{UL_LIBRARY}.kicad_sym": symbol_op.data}
    assert fake.inputs[1] == {footprint_op.path.name: footprint_op.data}


def test_gate_blames_merge_or_target_with_the_original_bytes(hand_layout):
    plan = _hand_plan(hand_layout, new_library=False)
    fake = FakeCli({"sym upgrade": ["reject", "upgrade"]})

    issues = applier.run_load_gate(_with_cli(plan, fake))

    (issue,) = _errors(issues)
    assert issue.code == "install.cli_gate_failed"
    assert "the merged part is the cause" in issue.text
    assert fake.inputs[1] == {f"{LIB}.kicad_sym": plan.symbol_lib_path.read_bytes()}


def test_gate_standalone_writes_nothing(hand_layout, snapshot):
    plan = _hand_plan(hand_layout, new_library=False)
    before = snapshot(hand_layout.custom_dir)

    assert applier.run_load_gate(_with_cli(plan, FakeCli())) == []
    assert _errors(applier.run_load_gate(_with_cli(plan, FakeCli({"fp upgrade": "reject"}))))
    assert snapshot(hand_layout.custom_dir) == before


def test_gate_skipped_without_cli(hand_layout):
    plan = _hand_plan(hand_layout, new_library=False)
    assert plan.tools.kicad_cli is None

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    assert _codes(result.issues).count("install.cli_not_found") == 1
    assert _codes(result.issues)[-1] == "install.done"


def test_gate_cli_note_emitted_once_when_the_planner_already_added_it(hand_layout):
    note = Issue(Severity.INFO, "install.cli_not_found", "kicad-cli was not found")
    plan = _hand_plan(hand_layout, new_library=True, issues=(note,))

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    assert _codes(result.issues).count("install.cli_not_found") == 1


def test_gate_not_run_for_a_model_only_plan(hand_layout):
    fake = FakeCli()
    plan = _hand_plan(hand_layout, new_library=True)
    model_only = dataclasses.replace(
        plan, ops=tuple(op for op in plan.ops if op.kind == "model"), tools=ToolContext(kicad_cli=EXE, cli_runner=fake)
    )

    assert applier.run_load_gate(model_only) == []
    assert fake.calls == []


# -- stale plan (T-04-18) -----------------------------------------------------------------


def test_stale_plan_target_changed(atomic_custom, ul_package, tmp_path, snapshot):
    plan = _ul_plan(atomic_custom, ul_package)
    plan.symbol_lib_path.write_bytes(plan.symbol_lib_path.read_bytes() + b"\n")
    before = snapshot(atomic_custom.custom_dir)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    stale = [i for i in _errors(result.issues) if i.code == "install.stale_plan"]
    assert stale and plan.symbol_lib_path.name in stale[0].text and "rebuild" in stale[0].text
    assert snapshot(atomic_custom.custom_dir) == before
    assert not (tmp_path / "bk").exists()


@pytest.mark.parametrize("name", ["FP.kicad_mod", "fp.KICAD_MOD"])
def test_stale_plan_created_path_exists(hand_layout, snapshot, name):
    plan = _hand_plan(hand_layout, new_library=False)
    (plan.pretty_path / name).write_bytes(b"(footprint)")
    before = snapshot(hand_layout.custom_dir)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    assert "install.stale_plan" in _codes(_errors(result.issues))
    assert snapshot(hand_layout.custom_dir) == before


def test_stale_plan_new_library_folder_appeared(hand_layout):
    plan = _hand_plan(hand_layout, new_library=True)
    (hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty").mkdir()

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    assert "install.stale_plan" in _codes(_errors(result.issues))
    assert not (hand_layout.models_dir / "X.stp").exists()


def test_stale_plan_target_deleted(hand_layout):
    plan = _hand_plan(hand_layout, new_library=False)
    plan.symbol_lib_path.unlink()

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    assert "install.stale_plan" in _codes(_errors(result.issues))


# -- stale plan across the gate window (CR-02) --------------------------------------------


def _first_call_hook(change):
    """A FakeCli on_call hook that runs change() on its first call only and counts the runs."""
    state = {"ran": 0}

    def hook(argv):
        if state["ran"] == 0:
            state["ran"] += 1
            change()

    return state, hook


def test_stale_plan_target_edited_during_gate(hand_layout, tmp_path):
    plan = _hand_plan(hand_layout, new_library=False)
    original = plan.symbol_lib_path.read_bytes()
    edited = original + b"\n# edited in KiCad\n"
    state, hook = _first_call_hook(lambda: plan.symbol_lib_path.write_bytes(edited))
    fake = FakeCli(on_call=hook)

    result = apply_plan(_with_cli(plan, fake), backup_root=tmp_path / "bk")

    assert state["ran"] == 1
    assert fake.calls[0][1:3] == ["sym", "upgrade"]
    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.stale_plan"]
    assert plan.symbol_lib_path.read_bytes() == edited
    assert not (hand_layout.models_dir / "X.stp").exists()
    assert not (plan.pretty_path / "FP.kicad_mod").exists()
    assert "install.done" not in _codes(result.issues)
    assert result.backup_dir is not None
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").read_bytes() == edited
    assert result.touched == ()


def test_stale_plan_ul_target_edited_during_gate(atomic_custom, ul_package, tmp_path):
    plan = _ul_plan(atomic_custom, ul_package)
    edited = plan.symbol_lib_path.read_bytes() + b"\n# edited in KiCad\n"
    state, hook = _first_call_hook(lambda: plan.symbol_lib_path.write_bytes(edited))
    fake = FakeCli(on_call=hook)

    result = apply_plan(_with_cli(plan, fake), backup_root=tmp_path / "bk")

    assert state["ran"] == 1
    assert fake.calls[0][1:3] == ["sym", "upgrade"]
    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.stale_plan"]
    assert plan.symbol_lib_path.read_bytes() == edited
    assert not (atomic_custom.models_dir / "CSD85301Q2.stp").exists()
    assert not (plan.pretty_path / "DQK0006B.kicad_mod").exists()


def test_stale_plan_created_path_appears_during_gate(hand_layout, tmp_path):
    plan = _hand_plan(hand_layout, new_library=False)
    original = plan.symbol_lib_path.read_bytes()
    foreign = plan.pretty_path / "FP.kicad_mod"
    state, hook = _first_call_hook(lambda: foreign.write_bytes(b"foreign"))
    fake = FakeCli(on_call=hook)

    result = apply_plan(_with_cli(plan, fake), backup_root=tmp_path / "bk")

    assert state["ran"] == 1
    assert not result.ok
    (stale,) = _errors(result.issues)
    assert stale.code == "install.stale_plan" and "FP.kicad_mod" in stale.text
    assert foreign.read_bytes() == b"foreign"
    assert not (hand_layout.models_dir / "X.stp").exists()
    assert plan.symbol_lib_path.read_bytes() == original
    assert result.backup_dir is None


def _change_before_write(plan: InstallPlan, kind: str, change):
    """A progress callback that runs change() just before the op of this kind is written."""
    wanted = next(i for i, op in enumerate(plan.ops) if op.kind == kind)
    state = {"ran": 0}

    def progress(message, current, total):
        if current == wanted:
            state["ran"] += 1
            change()

    return state, progress


def test_stale_plan_target_edited_between_writes(hand_layout):
    plan = _hand_plan(hand_layout, new_library=False)
    edited = plan.symbol_lib_path.read_bytes() + b"\n# edited\n"
    state, progress = _change_before_write(plan, "symbol_lib", lambda: plan.symbol_lib_path.write_bytes(edited))

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk", progress=progress)

    assert state["ran"] == 1
    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.stale_plan", "install.rolled_back"]
    assert not (hand_layout.models_dir / "X.stp").exists()
    assert not (plan.pretty_path / "FP.kicad_mod").exists()
    assert plan.symbol_lib_path.read_bytes() == edited


def test_stale_plan_created_path_appears_between_writes(hand_layout):
    plan = _hand_plan(hand_layout, new_library=False)
    original = plan.symbol_lib_path.read_bytes()
    foreign = plan.pretty_path / "FP.kicad_mod"
    state, progress = _change_before_write(plan, "footprint", lambda: foreign.write_bytes(b"foreign"))

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk", progress=progress)

    assert state["ran"] == 1
    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.stale_plan", "install.rolled_back"]
    assert not (hand_layout.models_dir / "X.stp").exists()
    assert foreign.read_bytes() == b"foreign"
    assert plan.symbol_lib_path.read_bytes() == original


# -- the staged source (WR-04) -----------------------------------------------------------


def test_source_changed_at_apply(atomic_custom, ul_package, tmp_path, snapshot):
    _, candidate = ul_package
    plan = _ul_plan(atomic_custom, ul_package)
    model = candidate.models[0].file.path
    original = model.read_bytes()
    model.write_bytes(original + b" ")
    before = snapshot(atomic_custom.custom_dir)
    try:
        result = apply_plan(plan, backup_root=tmp_path / "bk")
    finally:
        model.write_bytes(original)

    assert not result.ok
    assert "install.source_changed" in _codes(_errors(result.issues))
    assert snapshot(atomic_custom.custom_dir) == before
    assert not (tmp_path / "bk").exists()


def test_source_gone_at_apply(atomic_custom, ul_package, tmp_path, snapshot):
    _, candidate = ul_package
    plan = _ul_plan(atomic_custom, ul_package)
    model = candidate.models[0].file.path
    original = model.read_bytes()
    model.unlink()
    before = snapshot(atomic_custom.custom_dir)
    try:
        result = apply_plan(plan, backup_root=tmp_path / "bk")
    finally:
        model.write_bytes(original)

    assert not result.ok
    assert "install.source_gone" in _codes(_errors(result.issues))
    assert snapshot(atomic_custom.custom_dir) == before


# -- containment (T-04-19) ---------------------------------------------------------------


def test_path_outside_custom(hand_layout, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    plan = _hand_plan(hand_layout, new_library=True)
    escaped = dataclasses.replace(plan, ops=(*plan.ops, FileOp("model", outside / "X.stp", data=STEP_BYTES)))

    result = apply_plan(escaped, backup_root=tmp_path / "bk")

    assert not result.ok
    assert "install.path_outside_custom" in _codes(_errors(result.issues))
    assert list(outside.iterdir()) == []
    assert not (hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty").exists()
    assert not (tmp_path / "bk").exists()


def test_path_outside_custom_through_a_link(hand_layout, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    link = hand_layout.custom_dir / "3DModels" / "linked"
    _link_dir(link, outside)
    plan = _hand_plan(hand_layout, new_library=True)
    escaped = dataclasses.replace(plan, ops=(FileOp("model", link / "X.stp", data=STEP_BYTES),))

    result = apply_plan(escaped, backup_root=tmp_path / "bk")

    assert not result.ok
    assert "install.path_outside_custom" in _codes(_errors(result.issues))
    assert list(outside.iterdir()) == []


# -- empty plan (INST-07 edge) -----------------------------------------------------------


def test_noop_plan_writes_nothing_and_runs_no_gate(hand_layout, snapshot):
    fake = FakeCli()
    plan = dataclasses.replace(_hand_plan(hand_layout, new_library=True), ops=(), tools=ToolContext(kicad_cli=EXE, cli_runner=fake))
    before = snapshot(hand_layout.custom_dir)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok and result.touched == ()
    assert "install.nothing_to_do" in _codes(result.issues)
    assert result.backup_dir is None
    assert fake.calls == []
    assert snapshot(hand_layout.custom_dir) == before
    assert not (hand_layout.repo_root / "bk").exists()


def test_blocked_plan_is_refused_before_noop(hand_layout):
    boom = Issue(Severity.ERROR, "install.no_symbol", "nothing to install")
    plan = dataclasses.replace(_hand_plan(hand_layout, new_library=True), ops=(), issues=(boom,))

    result = apply_plan(plan)

    assert not result.ok and "install.nothing_to_do" not in _codes(result.issues)


# -- helpers for the transaction tests ---------------------------------------------------


def _flaky_writes(monkeypatch, fail_on: int) -> dict:
    """Make the fail_on-th forward atomic write return an Issue; later calls (the undo) are real."""
    real = fsutil.atomic_write_bytes
    state = {"calls": 0, "failed": False, "paths": []}

    def flaky(path, data, **kwargs):
        if not state["failed"]:
            state["calls"] += 1
            state["paths"].append(path)
            if state["calls"] == fail_on:
                state["failed"] = True
                return Issue(Severity.ERROR, "fs.write_failed", "injected")
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", flaky)
    return state


def _stamp_folder(installs: Path, stamp: str, library: str = "IC_Old_TI") -> Path:
    folder = installs / f"{stamp}_{library}"
    folder.mkdir(parents=True)
    (folder / "x.kicad_sym_backup_1").write_bytes(b"old")
    return folder


def _link_dir(link: Path, target: Path) -> None:
    """Make link a directory link to target (symlink, or a junction on Windows); skip when neither works."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        made = (
            sys.platform == "win32"
            and subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True).returncode == 0
        )
        if not made:
            pytest.skip("directory links are not available here")


# -- D-19 backups --------------------------------------------------------------------------


def test_backup_folder_named_and_contains_preimage(hand_layout):
    plan = _hand_plan(hand_layout, new_library=False)
    original = plan.symbol_lib_path.read_bytes()

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    assert result.backup_dir.parent == hand_layout.repo_root / "bk" / "installs"
    assert re.fullmatch(rf"\d{{8}}-\d{{6}}(-\d+)?_{LIB}", result.backup_dir.name)
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").read_bytes() == original
    assert [p.name for p in result.backup_dir.iterdir()] == [f"{LIB}.kicad_sym_backup_1"]


def test_backup_not_created_for_create_only_plan(hand_layout):
    plan = _hand_plan(hand_layout, new_library=True)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    assert result.backup_dir is None
    assert not (hand_layout.repo_root / "bk").exists()


def test_backup_folder_name_gets_a_suffix_when_taken(hand_layout, monkeypatch):
    monkeypatch.setattr(applier.time, "strftime", lambda fmt, *a: "20260101-120000")
    installs = hand_layout.repo_root / "bk" / "installs"
    _stamp_folder(installs, "20260101-120000", LIB)
    _stamp_folder(installs, "20260101-120000-2", LIB)
    plan = _hand_plan(hand_layout, new_library=False)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    assert result.backup_dir.name == f"20260101-120000-3_{LIB}"


def test_prune_keeps_newest_ten(tmp_path):
    installs = tmp_path / "installs"
    for day in range(1, 13):
        _stamp_folder(installs, f"202601{day:02d}-101010")
    _stamp_folder(installs, "20260105-101010-2")
    (installs / "notes").mkdir()
    (installs / "20260101-000000_a_file").write_bytes(b"not a folder")

    issues = applier.prune_install_backups(installs)

    assert issues == []
    names = sorted(p.name for p in installs.iterdir())
    folders = [n for n in names if n[:2] == "20" and (installs / n).is_dir()]
    assert len(folders) == 10
    assert "20260101-101010_IC_Old_TI" not in names and "20260102-101010_IC_Old_TI" not in names
    # the suffixed folder of the same second is newer than the plain one
    assert "20260105-101010-2_IC_Old_TI" in names
    assert "notes" in names and "20260101-000000_a_file" in names


def test_prune_orders_suffixed_folders_after_plain_ones(tmp_path):
    installs = tmp_path / "installs"
    _stamp_folder(installs, "20260101-101010")
    _stamp_folder(installs, "20260101-101010-2")

    assert applier.prune_install_backups(installs, keep=1) == []

    assert [p.name for p in installs.iterdir()] == ["20260101-101010-2_IC_Old_TI"]


def test_prune_never_follows_a_link(tmp_path):
    installs = tmp_path / "installs"
    installs.mkdir()
    outside = tmp_path / "precious"
    outside.mkdir()
    (outside / "keep.txt").write_bytes(b"keep")
    _link_dir(installs / "20250101-000000_IC_Old_TI", outside)
    _stamp_folder(installs, "20260101-101010")

    applier.prune_install_backups(installs, keep=1)

    assert (outside / "keep.txt").read_bytes() == b"keep"


def test_prune_after_an_install_bounds_the_folder(hand_layout):
    installs = hand_layout.repo_root / "bk" / "installs"
    for day in range(1, 13):
        _stamp_folder(installs, f"202501{day:02d}-101010")
    plan = _hand_plan(hand_layout, new_library=False)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    folders = sorted(p.name for p in installs.iterdir())
    assert len(folders) == applier.INSTALL_BACKUPS_KEPT == 10
    assert result.backup_dir.name in folders
    assert "20250101-101010_IC_Old_TI" not in folders


def test_prune_failure_warns(hand_layout, monkeypatch):
    installs = hand_layout.repo_root / "bk" / "installs"
    for day in range(1, 13):
        _stamp_folder(installs, f"202501{day:02d}-101010")

    def refuse(path, *args, **kwargs):
        raise OSError(13, "in use")

    monkeypatch.setattr(applier.shutil, "rmtree", refuse)
    plan = _hand_plan(hand_layout, new_library=False)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    warnings = [i for i in result.issues if i.code == "install.backup_prune_failed"]
    assert warnings and all(w.severity is Severity.WARNING for w in warnings)


# -- verification results (cross-plan finding from 04-05) ------------------------------------


def test_success_keeps_the_soft_verify_warnings(hand_layout):
    # symbol pins are 1 and 2; the footprint has pad 3 as well
    fp = vendor_footprint("FP", pads=("1", "2", "3"), model=f"{MODEL_DIR_VAR}/X.stp")
    other = hand_layout.symbols_dir / "Atomic_Sensor_Temperature.kicad_sym"
    other.write_bytes(target_lib(V6_VERSION, ("PART",)))
    plan = _hand_plan(hand_layout, new_library=True)
    plan = dataclasses.replace(
        plan,
        ops=tuple(dataclasses.replace(op, data=fp) if op.kind == "footprint" else op for op in plan.ops),
    )

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    codes = _codes(result.issues)
    assert "verify.pin_pad_mismatch" in codes and "verify.name_elsewhere" in codes
    assert codes[-1] == "install.done"
    assert all(i.severity is not Severity.ERROR for i in result.issues)


def test_progress_is_called_once_per_write(hand_layout):
    plan = _hand_plan(hand_layout, new_library=True)
    seen = []

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk", progress=lambda *a: seen.append(a))

    assert result.ok, result.issues
    assert seen == [(f"Writing {op.path.name}", n, len(plan.ops)) for n, op in enumerate(plan.ops)]


# -- D-18 folders and rollback -----------------------------------------------------------------


def test_mkdir_then_rollback_removes_folder(hand_layout, snapshot, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=True)
    before = snapshot(hand_layout.custom_dir)
    _flaky_writes(monkeypatch, fail_on=3)  # model, footprint, then the symbol library fails

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["fs.write_failed", "install.rolled_back"]
    assert not (hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty").exists()
    assert snapshot(hand_layout.custom_dir) == before


def test_mkdir_creates_missing_parents(tmp_path):
    write_custom_layout(tmp_path, [], [])
    layout = RepoLayout.for_repo(tmp_path)
    layout.footprints_dir.rmdir()
    plan = _hand_plan(layout, new_library=True)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert result.ok, result.issues
    assert (layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty" / "FP.kicad_mod").is_file()
    assert [p.name for p in result.touched] == ["X.stp", "FP.kicad_mod", f"{LIB}.kicad_sym"]


def test_mkdir_missing_parents_are_removed_by_rollback(tmp_path, snapshot, monkeypatch):
    write_custom_layout(tmp_path, [], [])
    layout = RepoLayout.for_repo(tmp_path)
    layout.footprints_dir.rmdir()
    plan = _hand_plan(layout, new_library=True)
    before = snapshot(layout.custom_dir)
    _flaky_writes(monkeypatch, fail_on=2)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert not layout.footprints_dir.exists()
    assert snapshot(layout.custom_dir) == before


def test_rollback_restores_case_twin(hand_layout, snapshot, monkeypatch):
    original = b"original model bytes"
    twin = hand_layout.models_dir / "foo.STEP"
    twin.write_bytes(original)
    plan = _hand_plan(hand_layout, new_library=True)
    overwrite = FileOp(
        "model", hand_layout.models_dir / "Foo.step", data=STEP_BYTES, base_sha256=_sha(original), listed_path=twin
    )
    plan = dataclasses.replace(plan, ops=tuple(overwrite if op.kind == "model" else op for op in plan.ops))
    before = snapshot(hand_layout.custom_dir)
    _flaky_writes(monkeypatch, fail_on=2)  # the model overwrite succeeds, the footprint fails

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    spellings = [n for n in os.listdir(hand_layout.models_dir) if n.casefold() == "foo.step"]
    assert spellings == ["foo.STEP"]
    assert twin.read_bytes() == original
    assert snapshot(hand_layout.custom_dir) == before
    assert (result.backup_dir / "foo.STEP_backup_1").read_bytes() == original


def test_rollback_failed_step_continues(hand_layout, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=False)
    original = plan.symbol_lib_path.read_bytes()
    real = fsutil.atomic_write_bytes
    seen = {"sym": 0}

    def write(path, data, **kwargs):
        if path == plan.symbol_lib_path:
            seen["sym"] += 1
            if seen["sym"] == 2:  # the restore, after the forward write
                return Issue(Severity.ERROR, "fs.locked", "injected lock")
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", write)
    monkeypatch.setattr(
        applier.verify, "verify_install", lambda p: [Issue(Severity.ERROR, "verify.link_unresolved", "forced")]
    )

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    # the undo went on past the failed restore
    assert not (hand_layout.models_dir / "X.stp").exists()
    assert not (hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty" / "FP.kicad_mod").exists()
    left = [i for i in result.issues if i.code == "install.rollback_failed"]
    assert len(left) == 1 and left[0].severity is Severity.ERROR
    assert str(plan.symbol_lib_path) in left[0].text and str(result.backup_dir) in left[0].text
    assert "install.rolled_back" in _codes(result.issues)
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").read_bytes() == original


def test_rollback_on_verify_error(hand_layout, snapshot, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=False)
    before = snapshot(hand_layout.custom_dir)
    monkeypatch.setattr(
        applier.verify, "verify_install", lambda p: [Issue(Severity.ERROR, "verify.symbol_missing", "forced")]
    )

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["verify.symbol_missing", "install.rolled_back"]
    assert snapshot(hand_layout.custom_dir) == before
    assert result.touched == ()


# -- more rollback edges -----------------------------------------------------------------------


def test_rollback_restores_each_path_once(hand_layout, snapshot, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=False)
    symbol_op = next(op for op in plan.ops if op.kind == "symbol_lib")
    plan = dataclasses.replace(plan, ops=(*plan.ops, symbol_op))  # the same file written a second time
    before = snapshot(hand_layout.custom_dir)
    real = fsutil.atomic_write_bytes
    writes = []

    def counting(path, data, **kwargs):
        writes.append(path)
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", counting)
    monkeypatch.setattr(applier.verify, "verify_install", lambda p: [Issue(Severity.ERROR, "verify.symbol_missing", "forced")])

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    # two forward writes and one restore, from the pre-image the first write saw
    assert writes.count(plan.symbol_lib_path) == 3
    assert snapshot(hand_layout.custom_dir) == before


def test_rollback_reports_a_created_file_it_cannot_remove(hand_layout, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=True)
    real_unlink = Path.unlink

    def unlink(self, *args, **kwargs):
        if self.name == "X.stp":
            raise PermissionError(13, "in use")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)
    monkeypatch.setattr(applier.verify, "verify_install", lambda p: [Issue(Severity.ERROR, "verify.symbol_missing", "forced")])

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    (left,) = [i for i in result.issues if i.code == "install.rollback_failed"]
    assert str(hand_layout.models_dir / "X.stp") in left.text
    # the folder and the other files were still undone
    assert not (hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty").exists()
    assert not plan.symbol_lib_path.exists()


def test_rollback_drops_a_file_written_under_another_spelling(tmp_path, monkeypatch):
    # Only a case-sensitive filesystem lists both spellings; fake that listing and watch the unlink
    restore = tmp_path / "foo.STEP"
    written = tmp_path / "Foo.step"
    restore.write_bytes(b"x")
    removed = []
    monkeypatch.setattr(applier.os, "listdir", lambda folder: ["foo.STEP", "Foo.step"])
    monkeypatch.setattr(Path, "unlink", lambda self, *a, **k: removed.append(self.name))

    applier._drop_twin(applier._Undo("file", restore, written, b"x"))

    assert removed == ["Foo.step"]


def test_rollback_keeps_the_only_spelling_on_a_case_insensitive_listing(tmp_path, monkeypatch):
    restore = tmp_path / "foo.STEP"
    written = tmp_path / "Foo.step"
    removed = []
    monkeypatch.setattr(applier.os, "listdir", lambda folder: ["foo.STEP"])
    monkeypatch.setattr(Path, "unlink", lambda self, *a, **k: removed.append(self.name))

    applier._drop_twin(applier._Undo("file", restore, written, b"x"))

    assert removed == []


# -- INST-07 fault matrix: a failure at every write of both plan shapes -------------------------

SHAPES = ("existing", "new")
# Writes (not folders) of each plan shape; test_rollback_matrix_covers_every_write ties this to the plans
MATRIX_WRITES = 3


def _shape_plan(shape: str, request, tmp_path) -> tuple[InstallPlan, RepoLayout]:
    if shape == "existing":
        layout = request.getfixturevalue("atomic_custom")
        plan = _ul_plan(layout, request.getfixturevalue("ul_package"))
    else:
        write_custom_layout(tmp_path, [], [])
        layout = RepoLayout.for_repo(tmp_path)
        plan = _hand_plan(layout, new_library=True)
    return plan, layout


def _writes_of(plan: InstallPlan) -> int:
    return sum(1 for op in plan.ops if op.kind != "mkdir")


@pytest.mark.parametrize(
    ("shape", "n"),
    [(shape, n) for shape in SHAPES for n in range(1, MATRIX_WRITES + 1)],
    ids=[f"{shape}-{n}" for shape in SHAPES for n in range(1, MATRIX_WRITES + 1)],
)
def test_rollback_fail_on_nth_write(shape, n, request, tmp_path, snapshot, monkeypatch):
    plan, layout = _shape_plan(shape, request, tmp_path)
    assert _writes_of(plan) == MATRIX_WRITES  # the matrix must cover every write of the plan
    before = snapshot(layout.custom_dir)
    state = _flaky_writes(monkeypatch, fail_on=n)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert state["failed"]
    assert not result.ok
    assert _codes(_errors(result.issues)) == ["fs.write_failed", "install.rolled_back"]
    assert result.touched == ()
    assert snapshot(layout.custom_dir) == before
    assert not list(layout.custom_dir.rglob("*.tmp"))


@pytest.mark.parametrize("shape", SHAPES)
def test_rollback_fail_with_locked_target(shape, request, tmp_path, snapshot, monkeypatch):
    plan, layout = _shape_plan(shape, request, tmp_path)
    before = snapshot(layout.custom_dir)
    real_replace = os.replace
    real_write = fsutil.atomic_write_bytes
    sym_name = plan.symbol_lib_path.name

    def replace(src, dst):
        if os.path.basename(dst) == sym_name:
            raise PermissionError(13, "in use")
        return real_replace(src, dst)

    def quick_write(path, data, *, retry_delays=(), sleep=None, guard=None):
        # the real function with the one-second lock wait removed
        return real_write(path, data, retry_delays=(0.0,), sleep=lambda seconds: None, guard=guard)

    monkeypatch.setattr(fsutil.os, "replace", replace)
    monkeypatch.setattr(fsutil, "atomic_write_bytes", quick_write)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["fs.locked", "install.rolled_back"]
    assert snapshot(layout.custom_dir) == before
    assert not list(layout.custom_dir.rglob("*.tmp"))


def test_rollback_backup_failure(atomic_custom, ul_package, tmp_path, snapshot, monkeypatch):
    plan = _ul_plan(atomic_custom, ul_package)
    before = snapshot(atomic_custom.custom_dir)
    failure = Issue(Severity.ERROR, "fs.backup_failed", "Could not back up the library: disk full")
    monkeypatch.setattr(fsutil, "backup_file", lambda path, backup_dir, **kwargs: failure)
    state = _flaky_writes(monkeypatch, fail_on=99)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert _errors(result.issues) == [failure]
    assert state["calls"] == 0
    assert snapshot(atomic_custom.custom_dir) == before


def test_success_touched_order(atomic_custom, ul_package, tmp_path):
    plan = _ul_plan(atomic_custom, ul_package)
    pretty = plan.pretty_path

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert result.ok, result.issues
    assert result.touched == (
        atomic_custom.models_dir / "CSD85301Q2.stp",
        pretty / "DQK0006B.kicad_mod",
        plan.symbol_lib_path,
    )
    assert result.issues[-1].severity is Severity.SUCCESS and result.issues[-1].code == "install.done"


# -- exception safety (CR-01) ---------------------------------------------------------------------


def _raising_writes(monkeypatch, fail_on: int, error: BaseException) -> dict:
    """Make the fail_on-th forward atomic write raise error; later calls (the undo) are real."""
    real = fsutil.atomic_write_bytes
    state = {"calls": 0, "raised": False}

    def raising(path, data, **kwargs):
        if not state["raised"]:
            state["calls"] += 1
            if state["calls"] == fail_on:
                state["raised"] = True
                raise error
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", raising)
    return state


def test_rollback_unexpected_error_in_a_write(hand_layout, snapshot, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=True)
    before = snapshot(hand_layout.custom_dir)
    state = _raising_writes(monkeypatch, fail_on=2, error=RuntimeError("injected"))  # model written, footprint raises

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert state["raised"]
    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.unexpected", "install.rolled_back"]
    assert "RuntimeError" in _errors(result.issues)[0].text
    assert result.touched == ()
    assert snapshot(hand_layout.custom_dir) == before
    assert not list(hand_layout.custom_dir.rglob("*.tmp"))


def test_rollback_interrupt_in_a_write_is_reraised(hand_layout, snapshot, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=True)
    before = snapshot(hand_layout.custom_dir)
    state = _raising_writes(monkeypatch, fail_on=2, error=KeyboardInterrupt())

    with pytest.raises(KeyboardInterrupt):
        apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert state["raised"]
    assert snapshot(hand_layout.custom_dir) == before


def test_rollback_unexpected_error_in_verify(hand_layout, snapshot, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=False)
    original = plan.symbol_lib_path.read_bytes()
    before = snapshot(hand_layout.custom_dir)

    def explode(p):
        raise RuntimeError("injected")

    monkeypatch.setattr(applier.verify, "verify_install", explode)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.unexpected", "install.rolled_back"]
    assert "RuntimeError" in _errors(result.issues)[0].text
    assert snapshot(hand_layout.custom_dir) == before
    assert result.backup_dir is not None
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").read_bytes() == original


def test_rollback_interrupt_in_verify_is_reraised(hand_layout, snapshot, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=False)
    before = snapshot(hand_layout.custom_dir)

    def interrupt(p):
        raise KeyboardInterrupt

    monkeypatch.setattr(applier.verify, "verify_install", interrupt)

    with pytest.raises(KeyboardInterrupt):
        apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert snapshot(hand_layout.custom_dir) == before


def test_unexpected_error_before_any_write(hand_layout, snapshot, monkeypatch):
    plan = _with_cli(_hand_plan(hand_layout, new_library=False), FakeCli())
    before = snapshot(hand_layout.custom_dir)

    def explode(*args, **kwargs):
        raise RuntimeError("injected")

    monkeypatch.setattr(applier.kicad_cli, "load_gate", explode)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.unexpected"]
    assert snapshot(hand_layout.custom_dir) == before
    assert not (hand_layout.repo_root / "bk").exists()


def test_progress_error_does_not_abort_the_install(hand_layout):
    plan = _hand_plan(hand_layout, new_library=True)
    seen = []

    def progress(message, index, total):
        seen.append(index)
        if index == 2:
            raise RuntimeError("display gone")

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk", progress=progress)

    assert result.ok, result.issues
    assert seen == [0, 1, 2]
    pretty = hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty"
    assert pretty.is_dir()
    assert (hand_layout.models_dir / "X.stp").is_file()
    assert (pretty / "FP.kicad_mod").is_file()
    assert plan.symbol_lib_path.is_file()
    assert result.touched == (hand_layout.models_dir / "X.stp", pretty / "FP.kicad_mod", plan.symbol_lib_path)
    (warning,) = [i for i in result.issues if i.code == "install.progress_failed"]
    assert warning.severity is Severity.WARNING and "RuntimeError" in warning.text
    assert _codes(result.issues)[-1] == "install.done"


def test_rollback_interrupt_in_progress_is_reraised(hand_layout, snapshot):
    plan = _hand_plan(hand_layout, new_library=True)
    before = snapshot(hand_layout.custom_dir)

    def progress(message, index, total):
        if index == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        apply_plan(plan, backup_root=hand_layout.repo_root / "bk", progress=progress)

    # the model written at index 1 and the created .pretty folder are gone
    assert not (hand_layout.models_dir / "X.stp").exists()
    assert not (hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty").exists()
    assert snapshot(hand_layout.custom_dir) == before


def test_make_folders_resolve_error_is_an_issue(hand_layout, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=True)
    mkdir_op = plan.ops[0]
    assert mkdir_op.kind == "mkdir"
    undo = []

    def refuse(self, *args, **kwargs):
        raise OSError(5, "injected")

    monkeypatch.setattr(Path, "resolve", refuse)

    issue = applier._make_folders(plan, mkdir_op, undo)

    assert isinstance(issue, Issue) and issue.code == "fs.write_failed"
    assert undo == []
    assert not mkdir_op.path.exists()


def test_rollback_step_error_is_reported(hand_layout, monkeypatch):
    plan = _hand_plan(hand_layout, new_library=True)
    real_unlink = Path.unlink

    def unlink(self, *args, **kwargs):
        if self == plan.symbol_lib_path:
            raise RuntimeError("injected")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)
    monkeypatch.setattr(applier.verify, "verify_install", lambda p: [Issue(Severity.ERROR, "verify.symbol_missing", "forced")])

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert not result.ok
    (left,) = [i for i in result.issues if i.code == "install.rollback_failed"]
    assert left.severity is Severity.ERROR and str(plan.symbol_lib_path) in left.text
    # the later undo steps still ran
    assert not (hand_layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty").exists()
    assert not (hand_layout.models_dir / "X.stp").exists()


# -- the running install's backup folder (WR-01) --------------------------------------------------


def test_prune_never_deletes_the_new_backup_folder(hand_layout, monkeypatch):
    monkeypatch.setattr(applier.time, "strftime", lambda fmt, *a: "20200101-000000")
    installs = hand_layout.repo_root / "bk" / "installs"
    for day in range(1, 11):
        _stamp_folder(installs, f"202601{day:02d}-101010")
    plan = _hand_plan(hand_layout, new_library=False)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    assert result.backup_dir.name == f"20200101-000000_{LIB}"
    assert (result.backup_dir / f"{LIB}.kicad_sym_backup_1").is_file()
    folders = sorted(p.name for p in installs.iterdir())
    assert len(folders) == applier.INSTALL_BACKUPS_KEPT
    assert result.backup_dir.name in folders
    assert "20260101-101010_IC_Old_TI" not in folders


def test_prune_exclude_counts_toward_keep(tmp_path):
    installs = tmp_path / "installs"
    oldest = _stamp_folder(installs, "20260101-101010")
    _stamp_folder(installs, "20260102-101010")
    _stamp_folder(installs, "20260103-101010")

    issues = applier.prune_install_backups(installs, keep=2, exclude=oldest)

    assert issues == []
    assert sorted(p.name for p in installs.iterdir()) == ["20260101-101010_IC_Old_TI", "20260103-101010_IC_Old_TI"]


def test_prune_exclude_absent_changes_nothing(tmp_path):
    installs = tmp_path / "installs"
    for day in range(1, 4):
        _stamp_folder(installs, f"202601{day:02d}-101010")

    issues = applier.prune_install_backups(installs, keep=2, exclude=installs / "20250101-000000_IC_Old_TI")

    assert issues == []
    assert sorted(p.name for p in installs.iterdir()) == ["20260102-101010_IC_Old_TI", "20260103-101010_IC_Old_TI"]


def test_backup_stamp_is_utc(hand_layout, monkeypatch):
    monkeypatch.setattr(applier.time, "gmtime", lambda *a: time.struct_time((2026, 3, 29, 1, 30, 0, 6, 88, 0)))
    plan = _hand_plan(hand_layout, new_library=False)

    result = apply_plan(plan, backup_root=hand_layout.repo_root / "bk")

    assert result.ok, result.issues
    assert result.backup_dir.name.startswith("20260329-013000")


# -- deletes in the one transaction (Phase 22, plan 07: Delete Part and Replace Part) -----------------------------

OLD_FOOTPRINT = b"(footprint OLD1)"
OLD_MODEL = b"OLD STEP MODEL BYTES"


def _delete_plan(layout: RepoLayout) -> tuple[InstallPlan, Path, Path]:
    """_hand_plan (three writes) plus two delete operations of files that exist: a footprint and a 3D model."""
    plan = _hand_plan(layout, new_library=False)
    old_footprint = layout.footprints_dir / f"{footprint_library_for(LIB)}.pretty" / "OLD1.kicad_mod"
    old_model = layout.models_dir / "OLD2.step"
    old_footprint.write_bytes(OLD_FOOTPRINT)
    old_model.write_bytes(OLD_MODEL)
    deletes = (
        FileOp("delete", old_footprint, base_sha256=_sha(OLD_FOOTPRINT)),
        FileOp("delete", old_model, base_sha256=_sha(OLD_MODEL)),
    )
    return dataclasses.replace(plan, ops=(*plan.ops, *deletes)), old_footprint, old_model


def test_a_delete_operation_needs_a_hash_and_no_content(tmp_path):
    with pytest.raises(ValueError):
        FileOp("delete", tmp_path / "x.step")
    with pytest.raises(ValueError):
        FileOp("delete", tmp_path / "x.step", data=b"x", base_sha256=_sha(b"x"))


def test_delete_ops_are_backed_up_removed_and_reported(hand_layout, tmp_path):
    plan, old_footprint, old_model = _delete_plan(hand_layout)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert result.ok, result.issues
    assert result.removed == (old_footprint, old_model)
    assert old_footprint not in result.touched and old_model not in result.touched
    assert not old_footprint.exists() and not old_model.exists()
    assert (hand_layout.models_dir / "X.stp").exists()
    # each deleted file is in the backup folder, byte for byte
    assert (result.backup_dir / "OLD1.kicad_mod_backup_1").read_bytes() == OLD_FOOTPRINT
    assert (result.backup_dir / "OLD2.step_backup_1").read_bytes() == OLD_MODEL


def test_deletes_run_after_every_write(hand_layout, tmp_path):
    plan, _, _ = _delete_plan(hand_layout)
    messages = []

    result = apply_plan(plan, backup_root=tmp_path / "bk", progress=lambda message, current, total: messages.append(message))

    assert result.ok, result.issues
    assert messages == ["Writing X.stp", "Writing FP.kicad_mod", f"Writing {LIB}.kicad_sym", "Deleting OLD1.kicad_mod", "Deleting OLD2.step"]


@pytest.mark.parametrize("n", [1, 2, 3])
def test_delete_plan_failure_at_each_write_puts_everything_back(n, hand_layout, tmp_path, snapshot, monkeypatch):
    plan, old_footprint, old_model = _delete_plan(hand_layout)
    before = snapshot(hand_layout.custom_dir)
    state = _flaky_writes(monkeypatch, fail_on=n)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert state["failed"] and not result.ok
    assert _codes(_errors(result.issues)) == ["fs.write_failed", "install.rolled_back"]
    assert result.touched == () and result.removed == ()
    assert old_footprint.read_bytes() == OLD_FOOTPRINT and old_model.read_bytes() == OLD_MODEL
    assert snapshot(hand_layout.custom_dir) == before


def _flaky_deletes(monkeypatch, fail_on: int) -> dict:
    """Make the fail_on-th delete fail as a refused unlink does; the deletes before it really happen."""
    real = applier._unlink_with_retry
    state = {"calls": 0, "failed": False}

    def flaky(path):
        state["calls"] += 1
        if state["calls"] == fail_on:
            state["failed"] = True
            return Issue(Severity.ERROR, "install.delete_failed", f"{path.name} could not be deleted (injected)")
        return real(path)

    monkeypatch.setattr(applier, "_unlink_with_retry", flaky)
    return state


@pytest.mark.parametrize("n", [1, 2])
def test_delete_plan_failure_at_each_delete_puts_everything_back(n, hand_layout, tmp_path, snapshot, monkeypatch):
    plan, old_footprint, old_model = _delete_plan(hand_layout)
    before = snapshot(hand_layout.custom_dir)
    state = _flaky_deletes(monkeypatch, fail_on=n)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert state["failed"] and not result.ok
    assert _codes(_errors(result.issues)) == ["install.delete_failed", "install.rolled_back"]
    assert result.touched == () and result.removed == ()
    # the first delete really happened for n=2 and is undone, byte for byte
    assert old_footprint.read_bytes() == OLD_FOOTPRINT and old_model.read_bytes() == OLD_MODEL
    assert snapshot(hand_layout.custom_dir) == before
    assert not list(hand_layout.custom_dir.rglob("*.tmp"))
    assert (result.backup_dir / "OLD1.kicad_mod_backup_1").read_bytes() == OLD_FOOTPRINT
    assert (result.backup_dir / "OLD2.step_backup_1").read_bytes() == OLD_MODEL


def test_a_failed_restore_of_a_deleted_file_is_reported_with_the_backup_folder(hand_layout, tmp_path, monkeypatch):
    plan, old_footprint, old_model = _delete_plan(hand_layout)
    _flaky_deletes(monkeypatch, fail_on=2)
    real = fsutil.atomic_write_bytes

    def write(path, data, **kwargs):
        if Path(path) == old_footprint:  # the undo of the first delete
            return Issue(Severity.ERROR, "fs.write_failed", "injected")
        return real(path, data, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_bytes", write)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert "install.rollback_failed" in _codes(result.issues)
    leftover = next(i for i in result.issues if i.code == "install.rollback_failed")
    assert "OLD1.kicad_mod" in leftover.text and str(result.backup_dir) in leftover.text
    assert (result.backup_dir / "OLD1.kicad_mod_backup_1").read_bytes() == OLD_FOOTPRINT
    assert old_model.read_bytes() == OLD_MODEL


def test_a_file_another_program_holds_is_in_use_and_everything_is_put_back(hand_layout, tmp_path, snapshot, monkeypatch):
    plan, old_footprint, old_model = _delete_plan(hand_layout)
    before = snapshot(hand_layout.custom_dir)
    monkeypatch.setattr(applier, "DELETE_RETRY_DELAYS", (0.0, 0.0))
    real_unlink = Path.unlink
    attempts = []

    def unlink(self, *args, **kwargs):
        if self.name == "OLD2.step":
            attempts.append(self)
            raise PermissionError(13, "in use")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    (error, rolled) = _errors(result.issues)
    assert error.code == "install.in_use" and error.text.startswith("OLD2.step is in use and could not be deleted")
    assert rolled.code == "install.rolled_back"
    assert len(attempts) == 3  # one per retry delay and the last try
    assert snapshot(hand_layout.custom_dir) == before


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to delete a file another handle has open")
def test_a_file_held_open_by_another_handle_is_in_use(hand_layout, tmp_path, snapshot, monkeypatch):
    plan, old_footprint, old_model = _delete_plan(hand_layout)
    before = snapshot(hand_layout.custom_dir)
    monkeypatch.setattr(applier, "DELETE_RETRY_DELAYS", (0.0,))

    with open(old_model, "rb"):
        result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert "install.in_use" in _codes(_errors(result.issues))
    assert snapshot(hand_layout.custom_dir) == before


def _delete_only(layout: RepoLayout, path: Path, data: bytes = b"x") -> tuple[InstallPlan, tuple[FileOp, ...]]:
    ops = (FileOp("delete", path, base_sha256=_sha(data)),)
    return dataclasses.replace(_hand_plan(layout, new_library=True), ops=ops, new_symbol_lib=False, symbol_names=()), ops


def test_a_delete_through_a_junction_inside_custom_is_refused_before_any_backup(hand_layout, tmp_path, snapshot):
    real_folder = hand_layout.models_dir / "real"
    real_folder.mkdir()
    (real_folder / "x.step").write_bytes(b"x")
    link = hand_layout.models_dir / "linked"
    _link_dir(link, real_folder)
    plan, _ = _delete_only(hand_layout, link / "x.step")
    before = snapshot(hand_layout.custom_dir)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.link_refused"]
    assert snapshot(hand_layout.custom_dir) == before
    assert not (tmp_path / "bk").exists()


def test_a_delete_that_resolves_outside_custom_is_refused_and_the_outside_file_stays(hand_layout, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "precious.txt").write_bytes(b"precious")
    link = hand_layout.models_dir / "out"
    _link_dir(link, outside)
    plan, _ = _delete_only(hand_layout, link / "precious.txt", b"precious")

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert "install.path_outside_custom" in _codes(_errors(result.issues))
    assert (outside / "precious.txt").read_bytes() == b"precious"
    assert not (tmp_path / "bk").exists()


def test_a_delete_with_a_dot_dot_in_its_path_is_refused_even_when_it_lands_inside_custom(hand_layout, tmp_path):
    (hand_layout.models_dir / "sub").mkdir()
    target = hand_layout.models_dir / "x.step"
    target.write_bytes(b"x")
    plan, _ = _delete_only(hand_layout, hand_layout.models_dir / "sub" / ".." / "x.step")

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert "install.path_outside_custom" in _codes(_errors(result.issues))
    assert target.read_bytes() == b"x"
    assert not (tmp_path / "bk").exists()


def test_a_delete_whose_file_is_a_link_is_refused(hand_layout, tmp_path, monkeypatch):
    target = hand_layout.models_dir / "x.step"
    target.write_bytes(b"x")
    plan, _ = _delete_only(hand_layout, target)
    real = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda self: True if self.name == "x.step" else real(self))

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.link_refused"]
    assert target.read_bytes() == b"x"
    assert not (tmp_path / "bk").exists()


def test_a_delete_whose_file_changed_is_stale_before_any_backup(hand_layout, tmp_path, snapshot):
    plan, old_footprint, _ = _delete_plan(hand_layout)
    old_footprint.write_bytes(OLD_FOOTPRINT + b" edited")
    before = snapshot(hand_layout.custom_dir)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.stale_plan"]
    assert snapshot(hand_layout.custom_dir) == before
    assert not (tmp_path / "bk").exists()


def test_a_delete_whose_file_vanished_is_stale(hand_layout, tmp_path):
    plan, _, old_model = _delete_plan(hand_layout)
    old_model.unlink()

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.stale_plan"]
    assert not (tmp_path / "bk").exists()


def test_a_delete_whose_file_changes_right_before_it_is_stale_and_everything_is_put_back(hand_layout, tmp_path):
    plan, old_footprint, old_model = _delete_plan(hand_layout)
    state, progress = _change_before_write(plan, "delete", lambda: old_footprint.write_bytes(b"someone else's change"))
    original_library = plan.symbol_lib_path.read_bytes()

    result = apply_plan(plan, backup_root=tmp_path / "bk", progress=progress)

    assert state["ran"] == 1 and not result.ok
    assert _codes(_errors(result.issues)) == ["install.stale_plan", "install.rolled_back"]
    assert old_footprint.read_bytes() == b"someone else's change"  # the other program's file is never touched
    assert old_model.read_bytes() == OLD_MODEL
    assert plan.symbol_lib_path.read_bytes() == original_library
    assert not (hand_layout.models_dir / "X.stp").exists()


def test_a_deleted_path_that_is_back_after_the_check_is_an_error_and_what_came_back_stays(hand_layout, tmp_path, monkeypatch):
    """Changed in 22-28: the file that came back was saved by another program, so the undo leaves it and names it."""
    plan, old_footprint, old_model = _delete_plan(hand_layout)
    real = applier.verify.verify_install

    def bring_it_back(checked):
        old_model.write_bytes(b"came back")
        return real(checked)

    monkeypatch.setattr(applier.verify, "verify_install", bring_it_back)

    result = apply_plan(plan, backup_root=tmp_path / "bk")

    assert not result.ok
    assert _codes(_errors(result.issues)) == ["install.still_there", "install.rolled_back", "install.kept_change"]
    assert old_footprint.read_bytes() == OLD_FOOTPRINT and old_model.read_bytes() == b"came back"
    assert result.kept == (old_model,)
    assert result.issues[-1].text == (
        f"{old_model} was changed by another program meanwhile, so that version was kept; the original is in {result.backup_dir}"
    )
    assert (result.backup_dir / f"{old_model.name}_backup_1").read_bytes() == OLD_MODEL


def test_run_ops_asks_the_last_question_before_the_backup_folder_is_made(hand_layout, tmp_path, snapshot):
    old = hand_layout.models_dir / "OLD.step"
    old.write_bytes(OLD_MODEL)
    ops = (FileOp("delete", old, base_sha256=_sha(OLD_MODEL)),)
    before = snapshot(hand_layout.custom_dir)
    seen = []

    def refuse():
        seen.append((tmp_path / "bk").exists())
        return Issue(Severity.WARNING, "delete.in_use_now", "Another part now uses OLD.step.")

    done = applier.run_ops(hand_layout, ops, library=LIB, backup_root=tmp_path / "bk", before_first_write=refuse)

    assert seen == [False] and not done.ok
    assert _codes(done.issues) == ["delete.in_use_now"]
    assert not (tmp_path / "bk").exists()  # a refusal leaves no backup folder
    assert snapshot(hand_layout.custom_dir) == before


def test_run_ops_undoes_everything_and_reports_an_unexpected_error_in_the_check(hand_layout, tmp_path, snapshot):
    old = hand_layout.models_dir / "OLD.step"
    old.write_bytes(OLD_MODEL)
    ops = (FileOp("delete", old, base_sha256=_sha(OLD_MODEL)),)
    before = snapshot(hand_layout.custom_dir)

    def explode():
        raise RuntimeError("injected")

    done = applier.run_ops(hand_layout, ops, library=LIB, backup_root=tmp_path / "bk", check=explode)

    assert not done.ok
    assert _codes(done.issues) == ["install.unexpected", "install.rolled_back"]
    assert snapshot(hand_layout.custom_dir) == before
    assert (done.backup_dir / "OLD.step_backup_1").read_bytes() == OLD_MODEL


def test_the_undo_of_a_delete_writes_the_file_back_under_its_on_disk_spelling(hand_layout, tmp_path, monkeypatch):
    listed = hand_layout.models_dir / "OLD.STEP"
    listed.write_bytes(OLD_MODEL)
    second = hand_layout.models_dir / "second.step"
    second.write_bytes(b"second")
    ops = (
        FileOp("delete", hand_layout.models_dir / "old.step", base_sha256=_sha(OLD_MODEL), listed_path=listed),
        FileOp("delete", second, base_sha256=_sha(b"second")),
    )
    _flaky_deletes(monkeypatch, fail_on=2)

    done = applier.run_ops(hand_layout, ops, library=LIB, backup_root=tmp_path / "bk")

    assert not done.ok
    assert "OLD.STEP" in os.listdir(hand_layout.models_dir)
    assert "old.step" not in os.listdir(hand_layout.models_dir)
    assert listed.read_bytes() == OLD_MODEL and second.read_bytes() == b"second"
