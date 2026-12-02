"""Carry out an InstallPlan as one transaction: back up, write in order, verify, undo on any failure (D-18, D-19).

fsutil and verify are called through their module attributes so tests can inject a failure
at any write (the same seam table_generator.write_project_tables uses).
"""

import hashlib
import os
import re
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from .. import fsutil
from ..models import Issue, Severity
from . import kicad_cli, verify
from .plan import FileOp, InstallPlan, InstallResult


def _err(code: str, text: str) -> Issue:
    return Issue(Severity.ERROR, code, text)


def _result(plan: InstallPlan, ok: bool, issues, touched=(), backup_dir=None) -> InstallResult:
    return InstallResult(
        ok=ok,
        library=plan.library,
        new_library=plan.new_library,
        touched=tuple(touched),
        issues=tuple(issues),
        backup_dir=backup_dir,
        vendor=plan.vendor,
        source=plan.source,
    )


INSTALL_BACKUPS_KEPT = 10
_BACKUP_FOLDER_RE = re.compile(r"(\d{8})-(\d{6})(?:-(\d+))?_.+")


class _Undo(NamedTuple):
    """How to reverse one step: restore is the on-disk spelling, written is what the install wrote."""

    kind: str  # "file" | "mkdir"
    restore: Path
    written: Path
    pre_image: bytes | None


def _rollback_failed(text: str) -> Issue:
    return _err("install.rollback_failed", text)


@dataclass
class _Transaction:
    """What one install has done so far, kept outside the writing code so the guard in apply_plan can undo it."""

    undo: list[_Undo] = field(default_factory=list)
    touched: list[Path] = field(default_factory=list)
    backup_dir: Path | None = None
    rolled_back: bool = False
    leftovers: list[Issue] = field(default_factory=list)
    notes: list[Issue] = field(default_factory=list)
    progress: Callable | None = None
    # casefolded on-disk spelling -> sha256 the file must have right now, or None when it must not exist
    expected: dict[str, str | None] = field(default_factory=dict)


def _drop_twin(step: _Undo) -> None:
    """After a restore, remove the file written under another spelling when both spellings now coexist."""
    if step.written.name == step.restore.name:
        return
    names = os.listdir(step.written.parent)
    if step.written.name in names and step.restore.name in names:
        step.written.unlink()


def _rollback(undo: list[_Undo], backup_dir: Path | None) -> list[Issue]:
    """Reverse the writes in reverse order; keep going past a failed step and report every leftover (INST-07)."""
    leftovers: list[Issue] = []
    where = f"; the original is in {backup_dir}" if backup_dir is not None else ""
    # Several writes to one path restore once, from the earliest pre-image
    first: dict[str, _Undo] = {}
    for step in undo:
        if step.kind == "file":
            first.setdefault(str(step.restore).casefold(), step)
    for step in reversed(undo):
        if step.kind == "file" and first[str(step.restore).casefold()] is not step:
            continue
        what = "restored" if step.pre_image is not None else "removed"
        try:
            if step.kind == "mkdir":
                step.written.rmdir()
            elif step.pre_image is None:
                step.written.unlink(missing_ok=True)
            else:
                problem = fsutil.atomic_write_bytes(step.restore, step.pre_image)
                if problem is not None:
                    leftovers.append(_rollback_failed(f"{step.restore} could not be restored ({problem.text}){where}"))
                _drop_twin(step)
        except FileNotFoundError:
            continue
        except OSError as e:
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
        txn.leftovers = _rollback(txn.undo, txn.backup_dir)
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


def _preflight(plan: InstallPlan) -> tuple[list[Issue], dict[int, bytes], dict[int, bytes | None]]:
    """Check containment, freshness and the staged sources; return the issues, source bytes and pre-images.

    Each pass reports every problem it finds, and a failing pass stops the next one, so the
    caller sees the cheapest explanation first and nothing has been written.
    """
    custom = plan.layout.custom_dir.resolve()
    issues: list[Issue] = []
    for op in plan.ops:
        for path in {op.path, op.listed_path or op.path}:
            if not path.resolve().is_relative_to(custom):
                issues.append(_err("install.path_outside_custom", f"{path} is outside {custom}"))
    if issues:
        return issues, {}, {}

    pre_images: dict[int, bytes | None] = {}
    for index, op in enumerate(plan.ops):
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
    for index, op in enumerate(plan.ops):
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

    txn = _Transaction()
    try:
        return _transaction(plan, txn, backup_root, progress)
    except BaseException as error:
        leftovers = _rollback_once(txn)
        if not isinstance(error, Exception):
            raise
        cause = _err("install.unexpected", f"The install stopped unexpectedly ({type(error).__name__}: {error})")
        issues = [cause]
        if txn.undo:
            summary = "some files could not be restored" if leftovers else "every change was undone"
            issues.append(_err("install.rolled_back", f"The install failed ({cause.text}); {summary}"))
        issues.extend(leftovers)
        issues.extend(txn.notes)
        return _result(plan, False, issues, backup_dir=txn.backup_dir)


def _transaction(
    plan: InstallPlan,
    txn: _Transaction,
    backup_root: Path | None,
    progress: Callable | None,
) -> InstallResult:
    """Preflight, gate, back up, write, verify; record into txn so the caller can undo on any exit."""
    txn.progress = progress
    # Cheap preconditions first; nothing is written until every one of them holds
    problems, sources, pre_images = _preflight(plan)
    if problems:
        return _result(plan, False, problems)

    # D-03: KiCad must be able to load the result before the first backup or write
    symbol_index = next((i for i, op in enumerate(plan.ops) if op.kind == "symbol_lib"), None)
    original = pre_images.get(symbol_index) if symbol_index is not None else None
    gate = _gate(plan, original)
    rejected = [i for i in gate if i.severity is Severity.ERROR]
    if rejected:
        return _result(plan, False, rejected)

    # The gate can take minutes; a path that appeared meanwhile is refused before any backup or write
    for op in plan.ops:
        if op.base_sha256 is None and _name_taken(op.path):
            return _result(plan, False, [_err("install.stale_plan", f"{op.path.name} appeared on disk while the install was being checked; rebuild the plan")])

    # D-19: every existing file the install changes is backed up before the first write
    housekeeping: list[Issue] = []
    if any(op.base_sha256 is not None for op in plan.ops):
        root = backup_root if backup_root is not None else fsutil.default_backup_dir()
        backup_dir = _backup_folder(root, plan.library)
        txn.backup_dir = backup_dir
        for index, op in enumerate(plan.ops):
            if op.base_sha256 is None:
                continue
            saved = fsutil.backup_file(op.listed_path or op.path, backup_dir)
            if isinstance(saved, Issue):
                return _result(plan, False, [saved])
            # The backup copy is the authority: it must still be the file the plan was built from
            try:
                copy = saved.read_bytes()
            except OSError as e:
                return _result(plan, False, [_err("fs.backup_failed", f"Could not read back the backup of {op.path.name}: {e.strerror or e}")], backup_dir=backup_dir)
            if hashlib.sha256(copy).hexdigest() != op.base_sha256:
                return _result(
                    plan,
                    False,
                    [_err("install.stale_plan", f"{op.path.name} changed on disk while the install was being checked; rebuild the plan")],
                    backup_dir=backup_dir,
                )
            pre_images[index] = copy
        housekeeping = prune_install_backups(backup_dir.parent, exclude=backup_dir)

    # Writes in plan order; an entry reaches the undo list only after its write succeeded
    failures: list[Issue] = []
    total = len(plan.ops)
    for index, op in enumerate(plan.ops):
        _notify(txn, f"Writing {op.path.name}", index, total)
        problem = _write(plan, op, sources.get(index), txn.undo, txn.touched, pre_images.get(index), txn.expected)
        if problem is not None:
            failures.append(problem)
            break
    warnings: list[Issue] = []
    if not failures:
        checked = verify.verify_install(plan)
        failures.extend(i for i in checked if i.severity is Severity.ERROR)
        warnings = [i for i in checked if i.severity is not Severity.ERROR]
    if failures:
        leftovers = _rollback_once(txn)
        cause = failures[0].text
        summary = "some files could not be restored" if leftovers else "every change was undone"
        return _result(
            plan,
            False,
            [*failures, _err("install.rolled_back", f"The install failed ({cause}); {summary}"), *leftovers, *housekeeping, *txn.notes],
            backup_dir=txn.backup_dir,
        )

    issues = [*plan.issues]
    known = {i.code for i in issues}
    issues.extend(i for i in gate if i.code not in known)
    issues.extend(housekeeping)
    issues.extend(txn.notes)
    issues.extend(warnings)
    issues.append(Issue(Severity.SUCCESS, "install.done", f"Installed {plan.symbol_name} into {plan.library}"))
    return _result(plan, True, issues, touched=txn.touched, backup_dir=txn.backup_dir)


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
        current = (op.listed_path or op.path).read_bytes()
    except OSError:
        current = None
    if current is None or hashlib.sha256(current).hexdigest() != want:
        return _err("install.stale_plan", f"{op.path.name} changed on disk while the install was running; rebuild the plan")
    return None


def _write(
    plan: InstallPlan,
    op: FileOp,
    source_bytes: bytes | None,
    undo: list[_Undo],
    touched: list[Path],
    pre_image: bytes | None,
    expected: dict[str, str | None],
) -> Issue | None:
    """Perform one op and record how to undo it; return an Issue when it failed."""
    if op.kind == "mkdir":
        return _make_folders(plan, op, undo)
    data = source_bytes if source_bytes is not None else op.data
    if data is None:
        return _err("fs.write_failed", f"Could not write {op.path.name}: the plan carries no content for it")
    # A refused write adds no undo entry, so the rollback never touches the other process's file.
    # The window left is the single os.replace inside fsutil.atomic_write_bytes.
    stale = _still_fresh(op, expected)
    if stale is not None:
        return stale
    problem = fsutil.atomic_write_bytes(op.path, data)
    if problem is not None:
        return problem
    # What this install wrote is what a second write of the same path must find
    expected[str(op.listed_path or op.path).casefold()] = hashlib.sha256(data).hexdigest()
    # The pre-image goes back under the spelling the file had on disk
    undo.append(_Undo("file", op.listed_path or op.path, op.path, pre_image))
    touched.append(op.path)
    return None
