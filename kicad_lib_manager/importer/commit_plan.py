"""What the commit step will commit and say (Phase 6): the file list and the commit messages.

Pure: no git, no Qt. The plan is derived from the install that just happened (D-08, D-11a) and the
messages follow the D-18 layout, so the panel and the tests share one source of truth.
"""

import hashlib
import re
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path, PurePosixPath

from ..models import Issue, Severity
from .plan import InstallPlan, InstallResult

NOTE_CHANGED = "changed"  # the file changed after the install; Check again took its new content (D-08)
NOTE_ADDED = "added"  # a file a fix added to the commit after the install (D-10)
NEW_PLACEHOLDER = "<new commit>"  # stands for the Custom commit that does not exist yet (RESEARCH Pattern 5)
# Controls (C0, DEL, C1) plus the Unicode line and paragraph separators, which str.splitlines treats as breaks
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\N{LINE SEPARATOR}\N{PARAGRAPH SEPARATOR}]")


@dataclass(frozen=True)
class CommitFile:
    """One file of the commit: the install wrote exactly expected_sha256 into it (D-11)."""

    rel: str  # posix path relative to custom_dir: the string handed to git
    display: str  # posix path relative to repo_root, shown in the panel
    path: Path
    kind: str
    expected_sha256: str
    base_sha256: str | None  # the content before the install; None when the install created the file
    note: str = ""  # NOTE_CHANGED or NOTE_ADDED once Check again has seen the file differ (D-08, D-10)
    installed: bytes | None = None  # the bytes the install wrote, for the "changed since install" diff; None for a model
    deleted: bool = False  # the commit removes this tracked file; expected_sha256 is "" and the file is fresh while absent
    tracked_as: str = ""  # git's own spelling of the path, set once git was asked (commit_step.settled); "" for a file git does not have

    @property
    def git_rel(self) -> str:
        """The path to hand to git: its own spelling, which can differ from the disk's by letter case (22-REVIEW WR-09)."""
        return self.tracked_as or self.rel


@dataclass(frozen=True)
class CommitPlan:
    repo_root: Path
    custom_dir: Path
    custom_rel: str  # custom_dir relative to repo_root, posix ("Custom"): the parent pathspec (D-17)
    files: tuple[CommitFile, ...]
    library: str
    new_library: bool
    symbol: str
    footprint: str | None  # "{library}:{footprint}"
    model: str | None
    vendor: str  # display label
    package: str | None  # base name of the package, never its full path
    date: str  # YYYY-MM-DD
    overwrite: bool
    backup_dir: Path | None
    issues: tuple[Issue, ...]
    message: str | None = None  # a plan-supplied commit message; default_message returns it as-is when set (MIG-04)
    pending: bool = False  # built from `git status` (Commit Changes): every file already differs from HEAD, so no per-file HEAD reads
    replaced: bool = False  # the install replaced an installed part (Phase 22, D-16): the subject says Replace
    removed: tuple[str, ...] = ()  # the names of the footprint and 3D model files a replace deleted, for the Removed: line
    never_committed: tuple[str, ...] = ()  # deleted paths the last commit does not hold: without_untracked took them out
    # for a plan with its own message: the message when these paths (relative to Custom) are not part of the commit
    message_without: Callable[[frozenset[str]], str] | None = field(default=None, compare=False, repr=False)


def without_untracked(cplan: CommitPlan, gone: Collection[str]) -> CommitPlan:
    """The plan without the deleted files (rel) git never committed: the list, the Removed: line and the message agree.

    Such a file is in neither the last commit nor the folder, so there is nothing to record about it (22-REVIEW WR-01).
    """
    if not gone:
        return cplan
    files = tuple(f for f in cplan.files if f.rel not in gone)
    names = {PurePosixPath(f.rel).name.casefold() for f in files if f.deleted}
    everything = (*cplan.never_committed, *(f.rel for f in cplan.files if f.rel in gone))
    return replace(
        cplan,
        files=files,
        removed=tuple(name for name in cplan.removed if name.casefold() in names),
        never_committed=everything,
        message=cplan.message_without(frozenset(everything)) if cplan.message_without is not None else cplan.message,
    )


def sanitize_line(text: str) -> str:
    """One line of plain text: control characters become spaces, runs of spaces collapse."""
    return re.sub(r" +", " ", _CONTROL_RE.sub(" ", text)).strip()


def kind_of(rel: str) -> str:
    """The CommitFile.kind for a path relative to Custom: symbol_lib, footprint, model or doc."""
    if rel.startswith("Symbols/") and rel.endswith(".kicad_sym"):
        return "symbol_lib"
    if ".pretty/" in rel and rel.endswith(".kicad_mod"):
        return "footprint"
    if rel.startswith("3DModels/"):
        return "model"
    return "doc"


def _posix_relative(path: Path, base: Path) -> str | None:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return None


def _listed_name(folder: Path, name: str) -> str:
    """The spelling of `name` inside `folder` as the folder lists it: exact match, else case-insensitive, else `name`."""
    try:
        names = sorted(entry.name for entry in folder.iterdir())
    except OSError:
        return name
    if name in names:
        return name
    folded = name.casefold()
    return next((candidate for candidate in names if candidate.casefold() == folded), name)


def _disk_spelling(path: Path, custom_dir: Path) -> Path:
    """The path under its on-disk spelling (RESEARCH Pitfall 2).

    A case-insensitive volume keeps whatever case the file was first written with, and git matches
    a pathspec exactly, so every component below custom_dir is looked up in its folder.
    """
    try:
        parts = path.relative_to(custom_dir).parts
    except ValueError:
        return path.parent / _listed_name(path.parent, path.name)
    current = custom_dir
    for part in parts:
        current = current / _listed_name(current, part)
    return current


def build_commit_plan(
    result: InstallResult, plan: InstallPlan, *, vendor_label: str, today: date | None = None
) -> CommitPlan:
    """The files the install wrote (never folders) and the facts the messages need."""
    repo_root, custom_dir = Path(plan.layout.repo_root), Path(plan.layout.custom_dir)
    custom_rel = _posix_relative(custom_dir, repo_root) or custom_dir.name
    custom_real = custom_dir.resolve()
    ops = {op.path: op for op in plan.ops}
    files: list[CommitFile] = []
    issues: list[Issue] = []
    seen: set[Path] = set()
    seen_rel: set[str] = set()
    for path in result.touched:
        path = Path(path)
        if path in seen:
            continue
        seen.add(path)
        op = ops.get(path)
        if (op is not None and op.kind == "mkdir") or path.is_dir():
            continue
        shown = _posix_relative(path, repo_root) or path.as_posix()
        if op is None:
            issues.append(Issue(Severity.ERROR, "commit.unknown_file", f"{shown} was written but is not part of the install plan"))
            continue
        spelled = _disk_spelling(op.listed_path if op.listed_path is not None else path, custom_dir)
        resolved = spelled.resolve()
        if not resolved.is_relative_to(custom_real):
            issues.append(Issue(Severity.ERROR, "commit.outside_custom", f"{shown} is outside {custom_rel}; it is not committed"))
            continue
        if op.data is not None:
            expected = hashlib.sha256(op.data).hexdigest()
        elif op.source is not None:
            expected = op.source.sha256
        else:
            issues.append(Issue(Severity.ERROR, "commit.unknown_file", f"{shown} has no recorded content"))
            continue
        rel = _posix_relative(spelled, custom_dir) or resolved.relative_to(custom_real).as_posix()
        if rel in seen_rel:
            continue
        seen_rel.add(rel)
        display = _posix_relative(spelled, repo_root) or spelled.as_posix()
        files.append(CommitFile(rel, display, path, op.kind, expected, op.base_sha256, installed=op.data))
    # The files a `delete` operation took away: the commit removes them (deleted), each with the hash it had before
    seen_removed: set[Path] = set()
    for path in result.removed:
        path = Path(path)
        if path in seen_removed:
            continue
        seen_removed.add(path)
        op = ops.get(path)
        shown = _posix_relative(path, repo_root) or path.as_posix()
        if op is None or op.kind != "delete" or op.base_sha256 is None:
            issues.append(Issue(Severity.ERROR, "commit.unknown_file", f"{shown} was deleted but is not part of the install plan"))
            continue
        spelled = _disk_spelling(op.listed_path if op.listed_path is not None else path, custom_dir)
        resolved = spelled.resolve()
        if not resolved.is_relative_to(custom_real):
            issues.append(Issue(Severity.ERROR, "commit.outside_custom", f"{shown} is outside {custom_rel}; it is not committed"))
            continue
        rel = _posix_relative(spelled, custom_dir) or resolved.relative_to(custom_real).as_posix()
        if rel in seen_rel:
            continue
        seen_rel.add(rel)
        display = _posix_relative(spelled, repo_root) or spelled.as_posix()
        files.append(CommitFile(rel, display, path, kind_of(rel), "", op.base_sha256, deleted=True))
    files.sort(key=lambda f: (f.display.casefold(), f.display))
    overwrite = any(
        c.kind == "symbol" and c.resolution is not None and c.resolution.action == "overwrite"
        for c in plan.conflicts
    )
    return CommitPlan(
        repo_root=repo_root,
        custom_dir=custom_dir,
        custom_rel=custom_rel,
        files=tuple(files),
        library=result.library,
        new_library=result.new_library,
        symbol=plan.symbol_name,
        footprint=plan.footprint_link,
        model=plan.model_file,
        vendor=vendor_label or "Unknown vendor",
        package=result.source.name if result.source is not None else None,
        date=(today or date.today()).isoformat(),
        overwrite=overwrite,
        backup_dir=result.backup_dir,
        issues=tuple(issues),
        replaced=plan.is_replace,
        removed=tuple(Path(path).name for path in result.removed) if plan.is_replace else (),
    )


def file_sha256(path: Path) -> str | None:
    """Hex digest of a file read in 1 MiB chunks; None when it cannot be read."""
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
    except OSError:
        return None
    return digest.hexdigest()


def changed_since_install(cplan: CommitPlan) -> tuple[str, ...]:
    """Display paths, in plan order, of the planned files that are missing or no longer hold what the install wrote (D-11).

    A deleted file is fresh while it is absent from disk: it is listed only once it reappears (RESEARCH P-05),
    because a reappeared file carries unknown content and must be checked before it is committed.
    """
    result = []
    for f in cplan.files:
        current = file_sha256(f.path)
        if f.deleted:
            if current is not None:
                result.append(f.display)
        elif current != f.expected_sha256:
            result.append(f.display)
    return tuple(result)


def rebaseline(cplan: CommitPlan) -> CommitPlan:
    """A new plan in which every file whose bytes now differ from expected_sha256 takes its current hash (D-08).

    The changed file is noted "changed" (a file already noted "added" keeps that note). A file that cannot
    be read keeps its old hash, so the stale refusal still stops a commit of a missing file. The install-time
    bytes stay in `installed`. A deleted file's entry is left exactly as it is: a reappeared deleted file
    stays stale until the plan itself is rebuilt (RESEARCH P-05). Nothing is mutated.
    """
    files = []
    for cfile in cplan.files:
        if cfile.deleted:
            files.append(cfile)
            continue
        current = file_sha256(cfile.path)
        if current is None or current == cfile.expected_sha256:
            files.append(cfile)
            continue
        note = NOTE_ADDED if cfile.note == NOTE_ADDED else NOTE_CHANGED
        files.append(replace(cfile, expected_sha256=current, note=note))
    return replace(cplan, files=tuple(files))


def with_added_files(cplan: CommitPlan, added: Sequence[tuple[str, str, str | None]]) -> CommitPlan:
    """A new plan with extra Custom files a fix produced, each noted "added" (D-10).

    Each item is (rel under Custom, kind, base_sha256). A path that resolves outside Custom adds an ERROR
    commit.outside_custom issue and is not added; a file already planned (any case) or unreadable is skipped.
    """
    custom_dir = cplan.custom_dir
    custom_real = custom_dir.resolve()
    files = list(cplan.files)
    issues = list(cplan.issues)
    known = {cfile.rel.casefold() for cfile in files}
    for rel, kind, base in added:
        path = custom_dir / rel
        resolved = path.resolve()
        if not resolved.is_relative_to(custom_real):
            text = f"{cplan.custom_rel}/{rel} is outside {cplan.custom_rel}; it is not committed"
            issues.append(Issue(Severity.ERROR, "commit.outside_custom", text))
            continue
        spelled = _disk_spelling(path, custom_dir)
        spelled_rel = _posix_relative(spelled, custom_dir)
        if spelled_rel is None or ".." in Path(spelled_rel).parts:
            spelled_rel = resolved.relative_to(custom_real).as_posix()
        if spelled_rel.casefold() in known or rel.casefold() in known:
            continue
        sha = file_sha256(path)
        if sha is None:
            continue
        known.add(spelled_rel.casefold())
        files.append(CommitFile(spelled_rel, f"{cplan.custom_rel}/{spelled_rel}", path, kind, sha, base, note=NOTE_ADDED))
    files.sort(key=lambda f: (f.display.casefold(), f.display))
    return replace(cplan, files=tuple(files), issues=tuple(issues))


def pre_install_bytes(cfile: CommitFile, backup_dir: Path | None) -> bytes | None:
    """The bytes the file held before the install, from the Phase 4 backup copy whose hash is base_sha256 (D-09).

    Backups are named '{name}_backup_{N}'; same-named files of different folders share the
    folder, so a copy is accepted only when its content matches. None when there is no match.
    """
    if cfile.base_sha256 is None or backup_dir is None:
        return None
    pattern = re.compile(re.escape(cfile.path.name) + r"_backup_(\d+)$")
    try:
        candidates = [(int(m.group(1)), entry) for entry in backup_dir.iterdir() if (m := pattern.fullmatch(entry.name))]
    except OSError:
        return None
    for _, entry in sorted(candidates):
        try:
            data = entry.read_bytes()
        except OSError:
            continue
        if hashlib.sha256(data).hexdigest() == cfile.base_sha256:
            return data
    return None


def default_message(cplan: CommitPlan) -> str:
    """The Custom commit message of D-18: subject, what was installed, then the Import-* trailers.

    A plan-supplied message (MIG-04) replaces this one entirely: it is returned as-is, with no
    sanitising or trailers added, so the caller is free to write its own subject and body.
    """
    if cplan.message is not None:
        return cplan.message
    symbol, library = sanitize_line(cplan.symbol), sanitize_line(cplan.library)
    footprint = sanitize_line(cplan.footprint or "")
    model = sanitize_line(cplan.model or "")
    package = sanitize_line(cplan.package or "")  # the base name only: never a path (T-06-18)
    if cplan.replaced:
        subject = f"Replace {symbol} in {library}"
    elif cplan.overwrite:
        subject = f"Update {symbol} in {library}"
    elif cplan.new_library:
        subject = f"Add {symbol} to new library {library}"
    else:
        subject = f"Add {symbol} to {library}"
    body = []
    if symbol:
        body.append(f"Symbol: {symbol}")
    if footprint:
        body.append(f"Footprint: {footprint}")
    if model:
        body.append(f"3D model: {model}")
    if cplan.removed:
        body.append(f"Removed: {', '.join(sanitize_line(name) for name in cplan.removed)}")
    trailers = [f"Import-Vendor: {sanitize_line(cplan.vendor) or 'Unknown vendor'}"]
    if package:
        trailers.append(f"Import-Package: {package}")
    trailers.append(f"Import-Date: {sanitize_line(cplan.date)}")
    paragraphs = [subject, *(["\n".join(body)] if body else []), "\n".join(trailers)]
    return "\n\n".join(paragraphs)


def subject_of(message: str) -> str:
    """The first non-blank line of a message, stripped; "" for a blank message."""
    for line in message.splitlines():
        if line.strip():
            return line.strip()
    return ""


def _short(sha: str | None) -> str:
    if not sha:
        return ""
    return sha if sha == NEW_PLACEHOLDER else sha[:7]


def parent_message(
    subject: str,
    custom_rel: str,
    old: str | None,
    new_short: str,
    commits,
    *,
    listed: bool = True,
) -> str:
    """The parent repo's message for the Custom bump (D-18): the subject, the range and the commits it covers.

    The one builder behind the preview and the committed text (D-15). new_short is shown as given: the
    placeholder in the preview, git's own abbreviation in the commit. Without an old gitlink there is
    nothing earlier that could fail to list, so the commit lines are always printed.
    """
    lines = [f"Update {custom_rel}: {sanitize_line(subject)}", ""]
    lines.append(f"{custom_rel} {_short(old)}..{new_short}" if old else f"{custom_rel} {new_short}")
    if not old or listed:
        lines.extend(f"- {short} {sanitize_line(text)}" for short, text in commits)
    else:
        lines.append(f"(the {custom_rel} commits since {_short(old)} could not be listed)")
    return "\n".join(lines)


def parent_preview(subject: str, custom_rel: str, old: str | None, earlier, *, listed: bool = True) -> str:
    """The D-19 preview: the parent message with a placeholder for the Custom commit that is not made yet."""
    commits = [*earlier, (NEW_PLACEHOLDER, subject)]
    return parent_message(subject, custom_rel, old, NEW_PLACEHOLDER, commits, listed=listed)


def parent_only_preview(
    subject: str, custom_rel: str, old: str | None, head: str, earlier, *, listed: bool = True
) -> str:
    """The preview of a bump with no new Custom commit (D-14): the earlier commits, each under its own subject."""
    pairs = list(earlier)
    new_short = pairs[-1][0] if old and listed and pairs else head[:7]
    return parent_message(subject, custom_rel, old, new_short, pairs, listed=listed)
