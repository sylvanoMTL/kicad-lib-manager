"""The undo of an import, a replace, a delete, a migration and an atomic fix never takes a save of another program (plan 22-28).

The same rule as the undo of a Pull (tests/test_pull_user_files.py): a file is put back only while it holds exactly what
the app put there, or is missing because the app deleted it. KiCad can save a library in the second the app works, and that
save has no copy anywhere; the original is in the backup folder. Each case plays the save for every file its change touches:

- after the app's last step, right before the change fails and is undone;
- while the undo waits for the program that holds the file;
- while the change itself waits for that program (the write and the delete look at the file again after each wait).

No git, no network and no window.
"""

import hashlib
from pathlib import Path

import pytest
from customfixtures import digest_tree
from installfixtures import target_lib
from test_atomic_fixes import SYMBOL_REL
from test_delete_part import LIB as DELETE_LIB
from test_delete_part import _library, _part, _plan, _with_files
from test_install_apply import LIB, _hand_plan
from test_migration_apply import _plan as migration_plan
from test_replace_plan import NEW_STEP, PART, V6, Scene
from zipfixtures import write_custom_layout

from kicad_lib_manager import atomic_fixes, fsutil
from kicad_lib_manager.importer import applier, usage
from kicad_lib_manager.importer.delete_part import apply_delete
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.migration import applier as migration_applier
from kicad_lib_manager.importer.migration.applier import apply_migration
from kicad_lib_manager.importer.migration.plan import MigrationOp
from kicad_lib_manager.models import Issue, Severity

SAVED = b"(kicad_symbol_lib (saved by another program a moment ago))\n"
KINDS = ("import", "replace", "delete", "migration")


@pytest.fixture(autouse=True)
def _fresh_cache():
    usage._cache.clear()
    yield
    usage._cache.clear()


class Change:
    """One change of Custom ready to run: the files it writes or deletes, how to run it and how to make its last check fail."""

    def __init__(self, kind: str, tmp_path: Path, stack: list):
        self.kind = kind
        if kind == "replace":
            scene = Scene(tmp_path)
            stack.append(scene.close)
            scene.install(mpn="OLDMPN", mpn_now=PART)
            plan = scene.replace(fp="FP2", pads=("1", "2", "3"), model=NEW_STEP, units=2).plan
            self.layout = scene.layout
        elif kind == "import":
            write_custom_layout(tmp_path, [], [])
            self.layout = RepoLayout.for_repo(tmp_path)
            plan = _hand_plan(self.layout, new_library=False)
        elif kind == "delete":
            write_custom_layout(tmp_path, [], ["Atomic_Footprints"])
            self.layout = RepoLayout.for_repo(tmp_path)
            library = _library(self.layout, DELETE_LIB, _part("LM324N"), _part("LM358N"))
            _with_files(self.layout, "LM324N")
            plan = _plan(self.layout, library, "LM324N")
        else:
            self.layout = RepoLayout.for_repo(tmp_path)
            self.layout.symbols_dir.mkdir(parents=True)
            ops = []
            for name, old, new in (("New", None, b"new"), ("Changed", b"changed old", b"changed new"), ("Old", b"goes", None)):
                path = self.layout.symbols_dir / f"{name}.kicad_sym"
                if old is not None:
                    path.write_bytes(old)
                base = hashlib.sha256(old).hexdigest() if old is not None else None
                op_kind = "delete" if new is None else "write"
                ops.append(MigrationOp(op_kind, path, f"Custom/Symbols/{path.name}", data=new, base_sha256=base))
            plan = migration_plan(self.layout, tuple(ops))
        self.plan = plan
        self.ops = [op for op in plan.ops if op.kind != "mkdir"]
        self.backups = tmp_path / "bk_undo"
        self.before = self.files()

    def files(self) -> dict[str, str]:
        return digest_tree(self.layout.custom_dir)

    def run(self):
        if self.kind == "migration":
            return apply_migration(self.plan, backup_root=self.backups)
        if self.kind == "delete":
            return apply_delete(self.plan, backup_root=self.backups)
        return applier.apply_plan(self.plan, backup_root=self.backups)

    def fail_at_the_end(self, monkeypatch, first=lambda: None) -> None:
        """Everything is written; then first() happens and the last check says no, so the change is undone."""
        if self.kind == "migration":
            def verify(*_args):
                first()
                return [Issue(Severity.ERROR, "migration.verify_failed", "forced")]

            monkeypatch.setattr(migration_applier, "_verify", verify)
            return

        def gone(ops):
            first()
            return [next(iter(ops)).path]

        monkeypatch.setattr(applier.verify, "deleted_files_gone", gone)

    def check(self, result, target: Path, original: bytes | None) -> None:
        """The save is on the disk, every other file is as it was, and the answer names the file and the old version."""
        assert not result.ok
        assert target.read_bytes() == SAVED, [issue.text for issue in result.issues]
        after = self.files()
        differing = {key for key in {*after, *self.before} if after.get(key) != self.before.get(key)}
        rel = target.relative_to(self.layout.custom_dir).as_posix()
        assert {str(key).replace("\\", "/") for key in differing} <= {rel}
        said = " ".join(issue.text for issue in result.issues)
        assert target.name in said and "every change was undone" not in said and "Nothing was changed" not in said
        if original is not None:
            assert str(result.backup_dir) in said
            (copy,) = [path for path in result.backup_dir.iterdir() if path.name.startswith(f"{target.name}_backup_")]
            assert copy.read_bytes() == original


@pytest.fixture
def change(request, tmp_path):
    stack: list = []
    yield lambda kind: Change(kind, tmp_path, stack)
    for close in stack:
        close()


def old_content(change, op) -> bytes | None:
    path = getattr(op, "listed_path", None) or op.path
    return path.read_bytes() if path.exists() else None


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("number", range(5))
def test_a_save_after_the_last_step_is_kept_and_the_rest_is_put_back(change, monkeypatch, kind, number):
    made = change(kind)
    if number >= len(made.ops):
        assert kind != "replace"  # the replace has three writes and two deletes, the others three steps
        return
    target = made.ops[number].path
    original = old_content(made, made.ops[number])

    def save():
        target.write_bytes(SAVED)

    made.fail_at_the_end(monkeypatch, save)
    result = made.run()
    made.check(result, target, original)
    if kind == "delete":
        assert result.issues[0].code == "delete.not_restored" and target.name in result.issues[0].text
    elif kind in ("import", "replace"):
        assert result.kept == (target,) and applier.not_all_back(result.issues)


@pytest.mark.parametrize("kind", KINDS)
def test_a_save_while_the_undo_waits_for_the_file_is_kept(change, monkeypatch, kind):
    made = change(kind)
    op = next(op for op in made.ops if op.base_sha256 is not None)
    target, original = op.path, old_content(made, op)
    state = {"undo": False, "saved": False}
    made.fail_at_the_end(monkeypatch, lambda: state.update(undo=True))
    real = fsutil.os.replace

    def replace(source, destination):
        if state["undo"] and not state["saved"] and Path(destination) == target:
            state["saved"] = True
            target.write_bytes(SAVED)  # the program that held the file saves it and lets it go
            raise PermissionError(13, "in use")
        return real(source, destination)

    monkeypatch.setattr(fsutil.os, "replace", replace)
    result = made.run()
    assert state["saved"]
    made.check(result, target, original)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("step", ["write", "delete"])
def test_a_save_while_the_change_itself_waits_for_the_file_is_never_overwritten_or_deleted(change, monkeypatch, kind, step):
    made = change(kind)
    op = next((op for op in made.ops if op.base_sha256 is not None and (op.kind == "delete") == (step == "delete")), None)
    if op is None:
        assert (kind, step) == ("import", "delete")  # a plain import deletes nothing
        return
    target, saved = op.path, []

    def held(path) -> bool:
        if Path(path) == target and not saved:
            saved.append(1)
            target.write_bytes(SAVED)
            return True
        return False

    if step == "write":
        real = fsutil.os.replace

        def replace(source, destination):
            if held(destination):
                raise PermissionError(13, "in use")
            return real(source, destination)

        monkeypatch.setattr(fsutil.os, "replace", replace)
    else:
        real_unlink = Path.unlink

        def unlink(self, *args, **kwargs):
            if held(self):
                raise PermissionError(13, "in use")
            return real_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", unlink)
    result = made.run()
    assert saved and not result.ok
    assert target.read_bytes() == SAVED
    after = made.files()
    differing = {str(key).replace("\\", "/") for key in {*after, *made.before} if after.get(key) != made.before.get(key)}
    assert differing == {target.relative_to(made.layout.custom_dir).as_posix()}  # every earlier step is undone
    assert any(target.name in issue.text for issue in result.issues)


def test_a_file_that_vanished_after_the_app_wrote_it_is_put_back(change, monkeypatch):
    made = change("import")
    op = next(op for op in made.ops if op.base_sha256 is not None)
    made.fail_at_the_end(monkeypatch, op.path.unlink)
    result = made.run()
    assert not result.ok and made.files() == made.before  # no content was at risk, and the original belongs there


def test_a_new_folder_stays_only_while_it_holds_the_save_of_another_program(tmp_path, monkeypatch):
    write_custom_layout(tmp_path, [], [])
    layout = RepoLayout.for_repo(tmp_path)
    plan = _hand_plan(layout, new_library=True)
    footprint = next(op.path for op in plan.ops if op.kind == "footprint")

    def gone(ops):
        footprint.write_bytes(SAVED)
        return [next(iter(ops)).path]

    monkeypatch.setattr(applier.verify, "deleted_files_gone", gone)
    result = applier.apply_plan(plan, backup_root=tmp_path / "bk")
    assert footprint.read_bytes() == SAVED and result.kept == (footprint,)
    assert [issue.code for issue in result.issues if issue.code in (applier.ROLLBACK_FAILED, applier.KEPT_CHANGE)] == [applier.KEPT_CHANGE]
    assert "the original is in" not in result.issues[-1].text  # there was no file before
    assert not (layout.symbols_dir / f"{LIB}.kicad_sym").exists()


def fix_preview(tmp_path):
    """Two symbol libraries with one planned fix each, as the Check Atomic Parts window hands them over."""
    changes = []
    for name in ("One", "Two"):
        rel = str(Path(SYMBOL_REL).with_name(f"{name}.kicad_sym").as_posix())
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        data = target_lib(V6, (name,))
        path.write_bytes(data)
        changes.append(atomic_fixes.FileChange(
            path=path, rel_path=rel, old_text=data.decode("utf-8"), new_text=data.decode("utf-8") + "\n", new_bytes=None,
            base_sha256=hashlib.sha256(data).hexdigest(), bom=False,
        ))
    return atomic_fixes.FixPreview(tmp_path, changes, [], []), changes


@pytest.mark.parametrize("moment", ["before the undo", "before the second write"])
def test_the_atomic_fixes_follow_the_same_rule(tmp_path, monkeypatch, moment):
    preview, (first, second) = fix_preview(tmp_path)
    originals = {change.path: change.path.read_bytes() for change in (first, second)}
    real = fsutil.atomic_write_text

    def write(path, text, **kwargs):
        if path == second.path:
            if moment == "before the second write":
                second.path.write_bytes(SAVED)  # after the check of the whole batch
                return real(path, text, **kwargs)
            first.path.write_bytes(SAVED)
            return Issue(Severity.ERROR, "fs.write_failed", "disk full")
        return real(path, text, **kwargs)

    monkeypatch.setattr(fsutil, "atomic_write_text", write)
    result = atomic_fixes.apply_preview(preview, backup_root=tmp_path / "bk")
    assert not result.ok
    saved, other = (second, first) if moment == "before the second write" else (first, second)
    assert saved.path.read_bytes() == SAVED and other.path.read_bytes() == originals[other.path]
    assert any(saved.rel_path in issue.text for issue in result.issues)
    if moment == "before the undo":
        assert result.issues[-1].text == (
            f"{first.rel_path} was changed by another program meanwhile, so that version was kept; "
            f"the original is in {result.backup_dir}"
        )


# -- the two building blocks ----------------------------------------------------------------------------------------------


def test_a_guard_is_asked_before_every_attempt_and_its_answer_leaves_the_file_alone(tmp_path):
    target, asked = tmp_path / "a.txt", []
    target.write_bytes(b"old")

    def guard():
        asked.append(target.read_bytes())
        return Issue(Severity.ERROR, "x.changed", "changed") if target.read_bytes() != b"old" else None

    assert fsutil.atomic_write_bytes(target, b"new", guard=guard) is None and target.read_bytes() == b"new"
    assert asked == [b"old"]
    problem = fsutil.atomic_write_bytes(target, b"newer", guard=guard)
    assert problem.code == "x.changed" and target.read_bytes() == b"new"
    assert [path.name for path in tmp_path.iterdir()] == ["a.txt"]  # no temp file stays


def test_a_file_the_guard_cannot_read_is_waited_for(tmp_path):
    target, waits = tmp_path / "a.txt", []
    target.write_bytes(b"old")

    def guard():
        if len(waits) < 2:
            raise PermissionError(13, "in use")
        return None

    assert fsutil.atomic_write_bytes(target, b"new", guard=guard, sleep=waits.append) is None
    assert len(waits) == 2 and target.read_bytes() == b"new"


def test_what_is_read_is_the_file_at_the_end_of_the_read(tmp_path, monkeypatch):
    target = tmp_path / "a.txt"
    target.write_bytes(b"first")
    real, reads = Path.read_bytes, []

    def read_bytes(self):
        data = real(self)
        reads.append(data)
        if len(reads) == 1:
            target.write_bytes(b"saved while it was read")
        return data

    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    assert fsutil.read_now(target) == b"saved while it was read" and len(reads) == 2
    assert fsutil.read_now(tmp_path / "none") is None
