"""Carry out a list of file operations as one transaction: back up, write in order, delete, verify, undo on any failure (D-18, D-19).

An install hands its InstallPlan to apply_plan; Delete Part (Phase 22) hands its own operations to run_ops. Both
go through the same code, so a delete is backed up, undone and refused through links exactly as a write is.

fsutil and verify are called through their module attributes so tests can inject a failure
at any write (the same seam table_generator.write_project_tables uses).
"""

import hashlib
import os
import re
import shutil
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple, Protocol

from .. import fsutil, gitops
from ..models import Issue, Severity
from . import kicad_cli, usage, verify
from .layout import RepoLayout
from .plan import FileOp, InstallPlan, InstallResult


def _err(code: str, text: str) -> Issue:
    return Issue(Severity.ERROR, code, text)


def _result(plan: InstallPlan, ok: bool, issues, touched=(), backup_dir=None, removed=(), kept=()) -> InstallResult:
    return InstallResult(
        ok=ok,
        library=plan.library,
        new_library=plan.new_library,
        touched=tuple(touched),
        issues=tuple(issues),
        backup_dir=backup_dir,
        vendor=plan.vendor,
        source=plan.source,
        removed=tuple(removed),
        kept=tuple(kept),
    )


INSTALL_BACKUPS_KEPT = 10
_BACKUP_FOLDER_RE = re.compile(r"(\d{8})-(\d{6})(?:-(\d+))?_.+")
# How long a file another program holds is retried before a delete gives up: the sum is about one second (D-05)
DELETE_RETRY_DELAYS = (0.05, 0.1, 0.2, 0.3, 0.35)


class _HasLayout(Protocol):
    layout: RepoLayout


class _Scope(NamedTuple):
    """The only thing the write helpers need from a plan: where Custom is."""

    layout: RepoLayout


@dataclass(frozen=True)
class OpsResult:
    """What run_ops did. On a failure `issues` holds every line to show; on success the other lines are kept apart
    so the caller can put them where its own result wants them."""

    ok: bool
    issues: tuple[Issue, ...] = ()
    touched: tuple[Path, ...] = ()
    removed: tuple[Path, ...] = ()
    backup_dir: Path | None = None
    gate: tuple[Issue, ...] = ()
    housekeeping: tuple[Issue, ...] = ()
    notes: tuple[Issue, ...] = ()
    warnings: tuple[Issue, ...] = ()
    kept: tuple[Path, ...] = ()  # files another program changed meanwhile: the undo left them alone


class _Undo(NamedTuple):
    """How to reverse one step: restore is the on-disk spelling, written is what the install wrote.

    digest is the SHA-256 of the bytes this step wrote, None when the step deleted the file: the undo touches the file
    only while it is still in that state.
    """

    kind: str  # "file" | "mkdir"
    restore: Path
    written: Path
    pre_image: bytes | None
    digest: str | None = None


ROLLBACK_FAILED = "install.rollback_failed"  # a file the undo could not put back
KEPT_CHANGE = "install.kept_change"  # a file another program changed meanwhile: its content stays


def _rollback_failed(text: str) -> Issue:
    return _err(ROLLBACK_FAILED, text)


def not_all_back(issues: Iterable[Issue]) -> bool:
    """True when a failed change left a file other than it was before: one could not be put back, or another program changed it."""
    return any(issue.code in (ROLLBACK_FAILED, KEPT_CHANGE) for issue in issues)


@dataclass
class _Transaction:
    """What one install has done so far, kept outside the writing code so the guard in apply_plan can undo it."""

    undo: list[_Undo] = field(default_factory=list)
    touched: list[Path] = field(default_factory=list)
    removed: list[Path] = field(default_factory=list)
    backup_dir: Path | None = None
    rolled_back: bool = False
    leftovers: list[Issue] = field(default_factory=list)
    kept: list[Path] = field(default_factory=list)  # what the undo left alone: another program changed it meanwhile
    notes: list[Issue] = field(default_factory=list)
    progress: Callable | None = None
    # casefolded on-disk spelling -> sha256 the file must have right now, or None when it must not exist
    expected: dict[str, str | None] = field(default_factory=dict)


def _drop_twin(step: _Undo, digest: str | None = None) -> None:
    """After a restore, remove the file written under another spelling when both spellings now coexist.

    digest, when given, is what the install wrote there: a file with other content belongs to another program and stays.
    """
    if step.written.name == step.restore.name:
        return
    names = os.listdir(step.written.parent)
    if step.written.name in names and step.restore.name in names:
        if digest is not None and fsutil.file_state(step.written) != digest:
            return
        step.written.unlink()


def _rollback(undo: list[_Undo], backup_dir: Path | None, kept: list[Path] | None = None) -> list[Issue]:
    """Reverse the writes in reverse order; keep going past a failed step and report every leftover (INST-07).

    A file is put back only while it holds exactly what this step wrote, or is missing because this step deleted it
    (fsutil.put_back): another program may have saved it in between, and that save has no copy anywhere. Such a file stays, is
    added to kept and is named with the backup folder that holds the old one.
    """
    leftovers: list[Issue] = []
    where = f"; the original is in {backup_dir}" if backup_dir is not None else ""
    # Several writes to one path restore once, from the earliest pre-image, when the file still is what the last one left
    first: dict[str, _Undo] = {}
    last: dict[str, _Undo] = {}
    for step in undo:
        if step.kind == "file":
            first.setdefault(str(step.restore).casefold(), step)
            last[str(step.restore).casefold()] = step
    for step in reversed(undo):
        if step.kind == "file" and first[str(step.restore).casefold()] is not step:
            continue
        what = "restored" if step.pre_image is not None else "removed"
        try:
            if step.kind == "mkdir":
                step.written.rmdir()
                continue
            digest = last[str(step.restore).casefold()].digest
            target = step.written if step.pre_image is None else step.restore
            problem = fsutil.put_back(target, step.pre_image, digest)
            if problem is not None and problem.code == fsutil.CHANGED_MEANWHILE:
                original = where if step.pre_image is not None else ""
                leftovers.append(_err(KEPT_CHANGE, f"{problem.text}{original}"))
                if kept is not None:
                    kept.append(target)
                continue
            if problem is not None:
                leftovers.append(_rollback_failed(f"{target} could not be {what} ({problem.text}){where}"))
            if step.pre_image is not None:
                _drop_twin(step, digest)
        except FileNotFoundError:
            continue
        except OSError as e:
            if step.kind == "mkdir" and any(step.written in path.parents for path in kept or ()):
                continue  # the new folder holds the version of another program, which is already named
            leftovers.append(_rollback_failed(f"{step.written} could not be {what} ({e.strerror or e}){where}"))
        except Exception as e:
            leftovers.append(_rollback_failed(f"{step.written} could not be {what} ({type(e).__name__}: {e}){where}"))
    return leftovers


def _notify(txn: _Transaction, message: str, current: int, total: int) -> None:
    """Call the progress callback; a callback that raises is dropped for the rest of the run and noted once."""
    if txn.progress is None:
        return
    try:
        txn.progress(message, current, total)
    except Exception as e:
        txn.progress = None
        txn.notes.append(
            Issue(
                Severity.WARNING,
                "install.progress_failed",
                f"The progress display failed ({type(e).__name__}: {e}); the install went on without it",
            )
        )


# Accepted limitation (T-04-40): rolled_back is set before the restore starts, so a KeyboardInterrupt or
# SystemExit that lands inside _rollback itself stops the restore part-way and it is not retried. Every
# Exception in a step is caught per step, so only a BaseException-only signal (a second Ctrl+C, the process
# exiting) can do that, and retrying would mean ignoring it. The pre-images are in the app-data backup
# folder, which with `git status` in Custom is the D-19 recovery path.
def _rollback_once(txn: _Transaction) -> list[Issue]:
    """Undo the transaction's writes at most once and return what could not be undone."""
    if not txn.rolled_back:
        txn.rolled_back = True
        txn.leftovers = _rollback(txn.undo, txn.backup_dir, txn.kept)
    return txn.leftovers


def prune_install_backups(installs_dir: Path, keep: int = INSTALL_BACKUPS_KEPT, *, exclude: Path | None = None) -> list[Issue]:
    """Keep the newest `keep` install backup folders and delete the rest (D-19).

    The folder `exclude` names (the running install's own backup, its rollback safety net) is never
    deleted and counts as one of the kept folders.

    Only direct child folders named <YYYYmmdd>-<HHMMSS>[-<n>]_<library> are candidates, and a
    link whose target lies elsewhere is never followed; anything else in installs_dir is left alone.
    """
    try:
        root = installs_dir.resolve()
        children = list(installs_dir.iterdir())
    except OSError as e:
        return [Issue(Severity.WARNING, "install.backup_prune_failed", f"Could not list the install backups in {installs_dir}: {e.strerror or e}")]
    is_junction = getattr(os.path, "isjunction", lambda path: False)
    found = []
    for child in children:
        match = _BACKUP_FOLDER_RE.fullmatch(child.name)
        if match is None:
            continue
        try:
            if child.is_symlink() or is_junction(child) or not child.is_dir() or child.resolve().parent != root:
                continue
        except OSError:
            continue
        # A suffix-less name is the first of its second, so -2 is newer than none
        found.append(((match[1], match[2], int(match[3] or 1), child.name), child))
    found.sort(key=lambda item: item[0], reverse=True)
    kept_extra = 0
    if exclude is not None:
        try:
            same_parent = exclude.parent.resolve() == root
        except OSError:
            same_parent = False
        if same_parent:
            rest = [item for item in found if item[1].name != exclude.name]
            if len(rest) < len(found):
                found = rest
                kept_extra = 1
    issues: list[Issue] = []
    for _, child in found[max(keep - kept_extra, 0):]:
        try:
            shutil.rmtree(child)
        except OSError as e:
            issues.append(Issue(Severity.WARNING, "install.backup_prune_failed", f"Could not delete the old install backup {child.name}: {e.strerror or e}"))
    return issues


def _backup_folder(root: Path, library: str) -> Path:
    """installs/<timestamp>_<library>, with -2, -3 ... after the timestamp when the name is taken.

    The stamp is UTC, so a daylight-saving fall-back hour cannot rank a new folder below older ones;
    the exclude rule in prune_install_backups covers a clock that is set back by hand.
    """
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", library)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    installs = root / "installs"
    number = 1
    while True:
        suffix = "" if number == 1 else f"-{number}"
        folder = installs / f"{stamp}{suffix}_{safe}"
        if not folder.exists():
            return folder
        number += 1


def _name_taken(path: Path) -> bool:
    """True when path, or a name differing from it only by letter case, is in its parent folder (exact-case listing)."""
    try:
        names = os.listdir(path.parent)
    except OSError:
        return False
    wanted = path.name.casefold()
    return any(name.casefold() == wanted for name in names)


def _current_bytes(op: FileOp) -> bytes | Issue:
    """The bytes on disk at the spelling the plan was built from."""
    path = op.listed_path or op.path
    try:
        return path.read_bytes()
    except OSError as e:
        return _err("install.stale_plan", f"Could not read {path.name}: {e.strerror or e}; rebuild the plan")


def _gate(plan: InstallPlan, original_symbol_lib: bytes | None) -> list[Issue]:
    exe = plan.tools.kicad_cli
    if exe is None:
        return [Issue(Severity.INFO, "install.cli_not_found", "The KiCad command-line tool was not found, so the KiCad load check was skipped")]
    symbol_op = next((op for op in plan.ops if op.kind == "symbol_lib"), None)
    footprints = [(op.path.stem, op.data) for op in plan.ops if op.kind == "footprint" and op.data is not None]
    if symbol_op is None and not footprints:
        return []
    return kicad_cli.load_gate(
        exe,
        library=plan.library,
        symbol_lib=symbol_op.data if symbol_op is not None else None,
        footprints=footprints,
        original_symbol_lib=original_symbol_lib if symbol_op is not None and symbol_op.base_sha256 is not None else None,
        runner=plan.tools.cli_runner,
        timeout=plan.tools.cli_timeout,
    )


def run_load_gate(plan: InstallPlan) -> list[Issue]:
    """Ask kicad-cli whether KiCad can load the planned symbol library and footprints; writes nothing (D-03).

    Without kicad-cli the result is one INFO install.cli_not_found. Any ERROR means KiCad rejected the result.
    """
    original = None
    symbol_op = next((op for op in plan.ops if op.kind == "symbol_lib" and op.base_sha256 is not None), None)
    if symbol_op is not None and plan.tools.kicad_cli is not None:
        current = _current_bytes(symbol_op)
        original = current if isinstance(current, bytes) else None
    return _gate(plan, original)


def link_on_path(path: Path, custom_dir: Path) -> bool:
    """True when any folder from custom_dir down to path's own parent is a symlink or junction."""
    is_junction = getattr(os.path, "isjunction", lambda p: False)
    try:
        rel_parts = path.parent.relative_to(custom_dir).parts
    except ValueError:
        return False  # the containment check reports it
    current = custom_dir
    for part in rel_parts:
        current = current / part
        if current.is_symlink() or is_junction(current):
            return True
    return False


def _delete_refusals(custom_dir: Path, op: FileOp) -> list[Issue]:
    """Why a delete operation may not run: a `..` in its path, a link or junction on the way to it, or the file itself a link.

    A delete follows no link: the file that goes is the one the plan names, inside Custom and nowhere else.
    """
    is_junction = getattr(os.path, "isjunction", lambda p: False)
    for path in {op.path, op.listed_path or op.path}:
        try:
            inside = ".." not in path.parts and path.relative_to(custom_dir) is not None
        except ValueError:
            inside = False
        if not inside:
            return [_err("install.path_outside_custom", f"{path} is outside {custom_dir}")]
        if link_on_path(path, custom_dir) or path.is_symlink() or is_junction(path):
            return [_err("install.link_refused", f"{path.name} is reached through a link, so it is not deleted. Nothing was changed")]
    return []


def _preflight(
    layout: RepoLayout, ops: tuple[FileOp, ...]
) -> tuple[list[Issue], dict[int, bytes], dict[int, bytes | None]]:
    """Check containment, freshness and the staged sources; return the issues, source bytes and pre-images.

    Each pass reports every problem it finds, and a failing pass stops the next one, so the
    caller sees the cheapest explanation first and nothing has been written.
    """
    custom = layout.custom_dir.resolve()
    issues: list[Issue] = []
    for op in ops:
        for path in {op.path, op.listed_path or op.path}:
            if not path.resolve().is_relative_to(custom):
                issues.append(_err("install.path_outside_custom", f"{path} is outside {custom}"))
    if issues:
        return issues, {}, {}
    for op in ops:
        if op.kind == "delete":
            issues.extend(_delete_refusals(layout.custom_dir, op))
    if issues:
        return issues, {}, {}

    pre_images: dict[int, bytes | None] = {}
    for index, op in enumerate(ops):
        if op.base_sha256 is None:
            if _name_taken(op.path):
                issues.append(_err("install.stale_plan", f"{op.path.name} appeared after the preview was built; rebuild the plan"))
            pre_images[index] = None
            continue
        current = _current_bytes(op)
        if isinstance(current, Issue):
            issues.append(current)
        elif hashlib.sha256(current).hexdigest() != op.base_sha256:
            issues.append(_err("install.stale_plan", f"{op.path.name} changed on disk after the preview was built; rebuild the plan"))
        else:
            pre_images[index] = current
    if issues:
        return issues, {}, {}

    sources: dict[int, bytes] = {}
    for index, op in enumerate(ops):
        if op.source is None:
            continue
        try:
            data = op.source.path.read_bytes()
        except OSError as e:
            issues.append(_err("install.source_gone", f"Could not read {op.source.member}: {e.strerror or e}"))
            continue
        if hashlib.sha256(data).hexdigest() != op.source.sha256:
            issues.append(_err("install.source_changed", f"{op.source.member} changed after the package was opened"))
            continue
        sources[index] = data
    return issues, sources, pre_images


def apply_plan(
    plan: InstallPlan,
    *,
    backup_root: Path | None = None,
    progress: Callable | None = None,
) -> InstallResult:
    """Write the plan to disk; any failure restores every file the install touched.

    An Exception raised anywhere in the transaction is undone and reported as install.unexpected.
    An interrupt (KeyboardInterrupt, SystemExit) is undone and then propagates unchanged.
    """
    if plan.blocked:
        issues = [i for i in plan.issues if i.severity is Severity.ERROR]
        unresolved = plan.unresolved_conflicts
        if unresolved:
            keys = ", ".join(c.key for c in unresolved)
            issues.append(_err("install.conflict_unresolved", f"Unresolved conflicts: {keys}"))
        return _result(plan, False, issues)
    if plan.is_noop:
        return _result(plan, True, [*plan.issues, Issue(Severity.INFO, "install.nothing_to_do", "Everything is already installed")])

    return _transaction(plan, backup_root, progress)


def _ask_sole_use(plan: InstallPlan) -> Callable[[], Issue | None]:
    """The last question of a replace (T-22-61), asked before the backup folder is made.

    Every footprint and 3D model the replace deletes or overwrites in place (plan.sole_use) was decided on the
    ground that no other part uses it. The plan's hashes cover only the planned files, so a part in another library
    that began to use one of them since is seen only by asking again, against the disk, in the state the replace
    leaves: the planned bytes in place, the planned deletions gone. The rule is the plan's own (22-REVIEW CR-02): a
    file that is deleted must have no user at all, the replaced part included, and only a file that is overwritten
    in place leaves the replaced part out. A user, or anything that cannot be read, refuses with nothing written
    and no backup folder.
    """

    def ask() -> Issue | None:
        overrides: dict[Path, bytes | None] = {}
        for op in plan.ops:
            if op.kind == "delete":
                overrides[op.path] = None
            elif op.data is not None:
                overrides[op.path] = op.data
        skip = (plan.replace_skip[0], plan.replace_skip[1]) if len(plan.replace_skip) == 2 else None
        deleted = {op.path for op in plan.ops if op.kind == "delete"}
        found = usage.users_after(plan.layout, [path for path in plan.sole_use if path in deleted], overrides)
        found |= usage.users_after(plan.layout, [path for path in plan.sole_use if path not in deleted], overrides, skip=skip)
        for path in plan.sole_use:
            users = found[path]
            if users.in_use:
                return Issue(Severity.WARNING, "replace.in_use_now", usage.now_used_text(path.name, users))
        return None

    return ask


def _transaction(plan: InstallPlan, backup_root: Path | None, progress: Callable | None) -> InstallResult:
    """Run the plan's operations through run_ops with the KiCad load check before and the install's own verify after."""
    symbol_index = next((i for i, op in enumerate(plan.ops) if op.kind == "symbol_lib"), None)

    def load_check(pre_images: dict[int, bytes | None]) -> list[Issue]:
        # D-03: KiCad must be able to load the result before the first backup or write
        original = pre_images.get(symbol_index) if symbol_index is not None else None
        return _gate(plan, original)

    done = run_ops(
        plan.layout,
        plan.ops,
        library=plan.library,
        backup_root=backup_root,
        progress=progress,
        before_first_write=_ask_sole_use(plan) if plan.sole_use else None,
        load_check=load_check,
        check=lambda: verify.verify_install(plan),
        unexpected_text="The install stopped unexpectedly",
        failed_text="The install failed",
    )
    if not done.ok:
        return _result(plan, False, done.issues, backup_dir=done.backup_dir, kept=done.kept)
    issues = [*plan.issues]
    known = {i.code for i in issues}
    issues.extend(i for i in done.gate if i.code not in known)
    issues.extend(done.housekeeping)
    issues.extend(done.notes)
    issues.extend(done.warnings)
    issues.append(Issue(Severity.SUCCESS, "install.done", f"Installed {plan.symbol_name} into {plan.library}"))
    return _result(plan, True, issues, touched=done.touched, backup_dir=done.backup_dir, removed=done.removed)


def run_ops(
    layout: RepoLayout,
    ops: Iterable[FileOp],
    *,
    library: str,
    backup_root: Path | None = None,
    progress: Callable | None = None,
    before_first_write: Callable[[], Issue | None] | None = None,
    load_check: Callable[[dict[int, bytes | None]], list[Issue]] | None = None,
    check: Callable[[], list[Issue]] | None = None,
    txn: _Transaction | None = None,
    unexpected_text: str = "The change stopped unexpectedly",
    failed_text: str = "The change failed",
) -> OpsResult:
    """Carry out file operations as one transaction; any failure puts every file back.

    In this order: preflight (containment, links for a delete, freshness, staged sources), the optional
    `load_check(pre_images)` (every ERROR it returns refuses), `before_first_write()` (an Issue it returns
    refuses; it runs before the backup folder is made, so a refusal leaves no backup folder and no changed
    file), the backups of every existing file the operations change or delete, the writes in plan order, the
    deletes after every write, `check()` plus the proof that every deleted file is gone, and the undo.

    An Exception anywhere is undone and reported as install.unexpected. An interrupt (KeyboardInterrupt,
    SystemExit) is undone and then propagates unchanged. The caller may pass its own txn to look at what was done.
    """
    txn = txn if txn is not None else _Transaction()
    try:
        done = _run_ops(layout, tuple(ops), library, backup_root, progress, before_first_write, load_check, check, txn, failed_text)
    except BaseException as error:
        leftovers = _rollback_once(txn)
        if not isinstance(error, Exception):
            raise
        cause = _err("install.unexpected", f"{unexpected_text} ({type(error).__name__}: {error})")
        issues = [cause]
        if txn.undo:
            summary = "some files could not be restored" if leftovers else "every change was undone"
            issues.append(_err("install.rolled_back", f"{failed_text} ({cause.text}); {summary}"))
        issues.extend(leftovers)
        issues.extend(txn.notes)
        return OpsResult(False, tuple(issues), backup_dir=txn.backup_dir, kept=tuple(txn.kept))
    if done.ok and done.removed:
        _forget_in_git(layout, [*done.removed, *done.touched])
    return done


def _forget_in_git(layout: RepoLayout, files: Iterable[Path]) -> None:
    """Another program may have marked a file for a commit that is gone or undone now: the mark goes too (22-REVIEW-2 WR-02).

    Best effort and after the transaction: without it the files are as they should be, and Pull passes over such a mark.
    """
    custom = layout.custom_dir
    git = gitops.find_git(layout.repo_root) if os.path.lexists(custom / ".git") else None
    if git is not None and not isinstance(git, Issue):
        gitops.drop_empty_entries(gitops.GitContext(git), custom, [path.relative_to(custom).as_posix() for path in files])


def _run_ops(
    layout: RepoLayout,
    ops: tuple[FileOp, ...],
    library: str,
    backup_root: Path | None,
    progress: Callable | None,
    before_first_write: Callable[[], Issue | None] | None,
    load_check: Callable[[dict[int, bytes | None]], list[Issue]] | None,
    check: Callable[[], list[Issue]] | None,
    txn: _Transaction,
    failed_text: str,
) -> OpsResult:
    txn.progress = progress
    # Cheap preconditions first; nothing is written until every one of them holds
    problems, sources, pre_images = _preflight(layout, ops)
    if problems:
        return OpsResult(False, tuple(problems))

    gate: list[Issue] = []
    if load_check is not None:
        gate = list(load_check(pre_images))
        rejected = [i for i in gate if i.severity is Severity.ERROR]
        if rejected:
            return OpsResult(False, tuple(rejected))

    # The check can take minutes; a path that appeared meanwhile is refused before any backup or write
    for op in ops:
        if op.base_sha256 is None and _name_taken(op.path):
            return OpsResult(False, (_err("install.stale_plan", f"{op.path.name} appeared on disk while the install was being checked; rebuild the plan"),))

    # The caller asks its own last question here, before the backup folder exists
    if before_first_write is not None:
        refusal = before_first_write()
        if refusal is not None:
            return OpsResult(False, (refusal,))

    # D-19: every existing file the operations change or delete is backed up before the first write
    housekeeping: list[Issue] = []
    if any(op.base_sha256 is not None for op in ops):
        root = backup_root if backup_root is not None else fsutil.default_backup_dir()
        backup_dir = _backup_folder(root, library)
        txn.backup_dir = backup_dir
        for index, op in enumerate(ops):
            if op.base_sha256 is None:
                continue
            saved = fsutil.backup_file(op.listed_path or op.path, backup_dir)
            if isinstance(saved, Issue):
                return OpsResult(False, (saved,))
            # The backup copy is the authority: it must still be the file the plan was built from
            try:
                copy = saved.read_bytes()
            except OSError as e:
                return OpsResult(False, (_err("fs.backup_failed", f"Could not read back the backup of {op.path.name}: {e.strerror or e}"),), backup_dir=backup_dir)
            if hashlib.sha256(copy).hexdigest() != op.base_sha256:
                return OpsResult(
                    False,
                    (_err("install.stale_plan", f"{op.path.name} changed on disk while the install was being checked; rebuild the plan"),),
                    backup_dir=backup_dir,
                )
            pre_images[index] = copy
        housekeeping = prune_install_backups(backup_dir.parent, exclude=backup_dir)

    # Writes in plan order, then the deletes in plan order; an entry reaches the undo list only after its step succeeded
    failures: list[Issue] = []
    scope = _Scope(layout)
    order = [i for i, op in enumerate(ops) if op.kind != "delete"] + [i for i, op in enumerate(ops) if op.kind == "delete"]
    for position, index in enumerate(order):
        op = ops[index]
        _notify(txn, f"{'Deleting' if op.kind == 'delete' else 'Writing'} {op.path.name}", position, len(order))
        problem = _write(scope, op, sources.get(index), txn.undo, txn.touched, pre_images.get(index), txn.expected, txn.removed)
        if problem is not None:
            failures.append(problem)
            break
    warnings: list[Issue] = []
    if not failures:
        checked = check() if check is not None else []
        failures.extend(i for i in checked if i.severity is Severity.ERROR)
        warnings = [i for i in checked if i.severity is not Severity.ERROR]
        for path in verify.deleted_files_gone(ops):
            failures.append(_err("install.still_there", f"{path.name} is still there after it was deleted"))
    if failures:
        leftovers = _rollback_once(txn)
        cause = failures[0].text
        summary = "some files could not be restored" if leftovers else "every change was undone"
        return OpsResult(
            False,
            (*failures, _err("install.rolled_back", f"{failed_text} ({cause}); {summary}"), *leftovers, *housekeeping, *txn.notes),
            backup_dir=txn.backup_dir,
            kept=tuple(txn.kept),
        )
    return OpsResult(
        True,
        touched=tuple(txn.touched),
        removed=tuple(txn.removed),
        backup_dir=txn.backup_dir,
        gate=tuple(gate),
        housekeeping=tuple(housekeeping),
        notes=tuple(txn.notes),
        warnings=tuple(warnings),
    )


def _make_folders(plan: InstallPlan, op: FileOp, undo: list[_Undo]) -> Issue | None:
    """Create op.path and any missing parents below Custom/, recording each folder for the rollback."""
    try:
        custom = plan.layout.custom_dir.resolve()
    except OSError as e:
        return _err("fs.write_failed", f"Could not create {op.path.name}: {e.strerror or e}")
    missing: list[Path] = []
    folder = op.path
    while not folder.exists() and folder != folder.parent:
        missing.append(folder)
        folder = folder.parent
    for folder in reversed(missing):
        try:
            resolved = folder.resolve()
        except OSError as e:
            return _err("fs.write_failed", f"Could not create {folder.name}: {e.strerror or e}")
        if resolved == custom or not resolved.is_relative_to(custom):
            return _err("fs.write_failed", f"Could not create {op.path.name}: {custom} does not exist")
        try:
            folder.mkdir()
        except OSError as e:
            return _err("fs.write_failed", f"Could not create {folder.name}: {e.strerror or e}")
        undo.append(_Undo("mkdir", folder, folder, None))
    return None


def _still_fresh(op: FileOp, expected: dict[str, str | None]) -> Issue | None:
    """None when the target is still what this install expects: absent, or the hash it last saw or wrote."""
    key = str(op.listed_path or op.path).casefold()
    want = expected.get(key, op.base_sha256)
    if want is None:
        if _name_taken(op.path):
            return _err("install.stale_plan", f"{op.path.name} appeared on disk while the install was running; rebuild the plan")
        return None
    try:
        current = fsutil.read_now(op.listed_path or op.path)
    except OSError:
        current = None
    if current is None or hashlib.sha256(current).hexdigest() != want:
        return _changed_meanwhile(op.path)
    return None


def _guard_fresh(op: FileOp, expected: dict[str, str | None]) -> Issue | None:
    """_still_fresh for the moment before a replace: a file another program holds raises PermissionError, so the write waits."""
    path = op.listed_path or op.path
    want = expected.get(str(path).casefold(), op.base_sha256)
    if want is None:
        return _still_fresh(op, expected)
    return None if fsutil.file_state(path) == want else _changed_meanwhile(op.path)


def _changed_meanwhile(path: Path) -> Issue:
    return _err("install.stale_plan", f"{path.name} changed on disk while the install was running; rebuild the plan")


def _unlink_with_retry(path: Path) -> Issue | None:
    """Delete path; a file another program holds is retried for about a second before it is given up (D-05).

    A file that is already gone is a failure here: the freshness check just saw it, so something else removed it. The
    program that held it may have saved it: a file that changed during the wait is not deleted.
    """
    seen = fsutil.file_stamp(path)
    for delay in DELETE_RETRY_DELAYS:
        try:
            path.unlink()
            return None
        except PermissionError:
            time.sleep(delay)
        except OSError as e:
            return _err("install.delete_failed", f"{path.name} could not be deleted ({e.strerror or e})")
        if fsutil.file_stamp(path) != seen:
            return _changed_meanwhile(path)
    try:
        path.unlink()
        return None
    except PermissionError as e:
        return _err("install.in_use", f"{path.name} is in use and could not be deleted ({e.strerror or e})")
    except OSError as e:
        return _err("install.delete_failed", f"{path.name} could not be deleted ({e.strerror or e})")


def _delete(
    op: FileOp,
    undo: list[_Undo],
    removed: list[Path],
    pre_image: bytes | None,
    expected: dict[str, str | None],
) -> Issue | None:
    """Delete op's file: fresh first, then unlink; the undo entry puts the copy taken before the backup back."""
    stale = _still_fresh(op, expected)
    if stale is not None:
        return stale
    path = op.listed_path or op.path
    # A link that appeared since the preflight is never followed
    is_junction = getattr(os.path, "isjunction", lambda p: False)
    if path.is_symlink() or is_junction(path):
        return _err("install.link_refused", f"{path.name} is reached through a link, so it is not deleted. Nothing was changed")
    problem = _unlink_with_retry(path)
    if problem is not None:
        return problem
    expected[str(path).casefold()] = None
    undo.append(_Undo("file", path, op.path, pre_image))
    removed.append(op.path)
    return None


def _write(
    plan: _HasLayout,
    op: FileOp,
    source_bytes: bytes | None,
    undo: list[_Undo],
    touched: list[Path],
    pre_image: bytes | None,
    expected: dict[str, str | None],
    removed: list[Path] | None = None,
) -> Issue | None:
    """Perform one op and record how to undo it; return an Issue when it failed."""
    if op.kind == "mkdir":
        return _make_folders(plan, op, undo)
    if op.kind == "delete":
        return _delete(op, undo, removed if removed is not None else [], pre_image, expected)
    data = source_bytes if source_bytes is not None else op.data
    if data is None:
        return _err("fs.write_failed", f"Could not write {op.path.name}: the plan carries no content for it")
    # A refused write adds no undo entry, so the rollback never touches the other process's file.
    stale = _still_fresh(op, expected)
    if stale is not None:
        return stale
    # Asked again directly before each attempt: a program that held the file may have saved it during the wait.
    # The window left is the single os.replace inside fsutil.atomic_write_bytes.
    problem = fsutil.atomic_write_bytes(op.path, data, guard=lambda: _guard_fresh(op, expected))
    if problem is not None:
        return problem
    # What this install wrote is what a second write of the same path must find
    digest = hashlib.sha256(data).hexdigest()
    expected[str(op.listed_path or op.path).casefold()] = digest
    # The pre-image goes back under the spelling the file had on disk
    undo.append(_Undo("file", op.listed_path or op.path, op.path, pre_image, digest))
    touched.append(op.path)
    return None
