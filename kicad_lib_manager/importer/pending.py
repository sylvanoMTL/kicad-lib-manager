"""What is not committed in Custom, by part (Phase 22, GIT-01; D-01, D-02, D-04).

Qt-free. `read_pending` reads `git status` of Custom once and turns it into parts: which parts are added,
changed or removed, which files belong to each, which parts share one library file, and what is left
over under "other files". `classify` is the pure half (status entries and two readers in, a result out), so
the rules are tested without git. `pending_commit_plan` builds the CommitPlan the existing commit step runs
and `pending_message` writes the proposed commit message (UI-SPEC section 3).

Part names compare exactly as KiCad stores them; file paths compare with letter case folded. A footprint or
3D model is found only by looking its name up among the paths git itself listed, never by joining text from
a symbol file onto a folder (RESEARCH Pitfall 10). The atomic rule is not judged here: the commit step's
gate does that (D-02).
"""

import os
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath

from .. import gitops, gittexts, kicad_files, sexpr
from ..atomic_check import CUSTOM_MODEL_PREFIX
from ..collection import OWN_DIR
from ..counts import names as _names
from ..counts import plural
from ..gitops import GitContext, StatusEntry
from ..models import Issue, Severity
from .commit_gate import CANCELLED, GateResult
from .commit_plan import CommitFile, CommitPlan, file_sha256, kind_of, sanitize_line
from .package import MAX_KICAD_TEXT_BYTES, MAX_KICAD_TEXT_NODES
from .usage import footprint_of

ADDED = "added"
CHANGED = "changed"
REMOVED = "removed"
_VERBS = {ADDED: "Add", CHANGED: "Update", REMOVED: "Remove"}
_ORDER = (ADDED, CHANGED, REMOVED)
_SUBJECT_LIMIT = 72  # the longest subject made of names; a longer one falls back to counts
_NAMES_IN_SUBJECT = 3
_NAMES_IN_OTHER_LINE = 3
_UNMERGED = frozenset({"DD", "AU", "UD", "UA", "DU", "AA", "UU"})

Reader = Callable[[str], bytes | None]
PartKey = tuple[str, str]  # (library file path relative to Custom, part name)


@dataclass(frozen=True)
class PendingFile:
    """One file that is not committed. rel is posix and relative to Custom; sha256 is its content now ("" when removed)."""

    rel: str
    display: str  # relative to the library folder, as the commit step shows it
    path: Path
    kind: str  # symbol_lib | footprint | model | doc
    status: str  # added | changed | removed
    sha256: str = ""


@dataclass(frozen=True)
class PendingPart:
    """One part that is not committed and the files its commit holds, the library file first."""

    library: str
    rel_path: str  # the .kicad_sym relative to Custom
    name: str
    status: str
    files: tuple[PendingFile, ...]

    @property
    def key(self) -> PartKey:
        return (self.rel_path, self.name)


@dataclass(frozen=True)
class PendingChanges:
    repo_root: Path
    custom_dir: Path
    parts: tuple[PendingPart, ...]
    other_files: tuple[PendingFile, ...]
    problems: tuple[str, ...] = ()

    @property
    def count(self) -> int:
        """The number of parts (other files are not counted)."""
        return len(self.parts)

    @property
    def is_empty(self) -> bool:
        return not self.parts and not self.other_files

    def part(self, key: PartKey) -> PendingPart | None:
        return next((part for part in self.parts if part.key == key), None)

    def _group(self, rel_path: str) -> tuple[PendingPart, ...]:
        return tuple(part for part in self.parts if part.rel_path == rel_path)

    def ties(self) -> tuple[frozenset[PartKey], ...]:
        """Groups of two or more parts whose changes are in one library file: they are committed together."""
        seen: list[str] = []
        groups = []
        for part in self.parts:
            if part.rel_path in seen:
                continue
            seen.append(part.rel_path)
            group = self._group(part.rel_path)
            if len(group) >= 2:
                groups.append(frozenset(member.key for member in group))
        return tuple(groups)

    def tied_with(self, key: PartKey) -> tuple[PartKey, ...]:
        """The keys of the other parts tied to this one, in part order; empty for a part that is alone in its file."""
        return tuple(part.key for part in self._group(key[0]) if part.key != key)

    def shared_with(self, key: PartKey, rel: str) -> tuple[str, ...]:
        """The names of the other parts that also list the file rel (letter case ignored), in part order."""
        folded = rel.casefold()
        return tuple(
            part.name
            for part in self.parts
            if part.key != key and any(file.rel.casefold() == folded for file in part.files)
        )

    def tie_note(self, key: PartKey) -> str:
        """The one muted sentence that says why parts are committed together; "" for a part that is alone in its file."""
        group = self._group(key[0])
        if len(group) < 2:
            return ""
        shown = [sanitize_line(part.name) for part in group]
        where = PurePosixPath(key[0]).name
        listed = f"{shown[0]} and {shown[1]}" if len(shown) == 2 else f"{shown[0]}, {shown[1]} and {len(shown) - 2} more"
        return f"{listed} are in the same library file ({where}), so they are committed together."


def _joined(items: Sequence[str]) -> str:
    shown = [sanitize_line(item) for item in items]
    if len(shown) <= 2:
        return " and ".join(shown)
    return f"{shown[0]}, {shown[1]} and {len(shown) - 2} more"


def linked_toggle_note(name: str, others: Sequence[str], ticked: bool) -> str:
    """The live note after a click that also ticked or unticked the parts that share a library file."""
    if not others:
        return ""
    if ticked:
        return f"Ticking {sanitize_line(name)} also ticked {_joined(others)}: they share a library file."
    return f"Unticking {sanitize_line(name)} also unticked {_joined(others)}: they share a library file."


# -- classification ----------------------------------------------------------------------------


def _file_status(code: str) -> str | None:
    """added, changed or removed from a status code; None for a path that is in neither the last commit nor the folder."""
    in_last_commit = code != "??" and "A" not in code
    in_folder = "D" not in code
    if not in_last_commit and not in_folder:
        return None
    if not in_last_commit:
        return ADDED
    return CHANGED if in_folder else REMOVED


def _same_dir(a: Path, b: Path) -> bool:
    return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))


def _custom_rel(repo_root: Path, custom_dir: Path) -> str:
    try:
        return custom_dir.relative_to(repo_root).as_posix()
    except ValueError:
        return custom_dir.name or OWN_DIR


def _parse(data: bytes | None, name: str) -> tuple[kicad_files.Node | None, str]:
    """(root, "") for a file that parses; (None, why) otherwise. A file over the byte or node cap is listed, never parsed."""
    if data is None:
        return None, "it could not be read"
    if len(data) > MAX_KICAD_TEXT_BYTES:
        return None, "it is too large to read"
    loaded = kicad_files.parse_bytes(data, name, max_nodes=MAX_KICAD_TEXT_NODES)
    if isinstance(loaded, Issue):
        return None, loaded.text
    return loaded.root, ""


def _first_symbols(root: kicad_files.Node) -> dict[str, kicad_files.SymbolRef]:
    """The symbols of a library by exact name; the first of a repeated name wins."""
    found: dict[str, kicad_files.SymbolRef] = {}
    for ref in kicad_files.find_symbols(root):
        found.setdefault(ref.name, ref)
    return found


class _Classifier:
    """The state of one classify call: the status paths by folded spelling and the file readers."""

    def __init__(
        self,
        entries: Sequence[StatusEntry],
        work: Reader,
        head: Reader,
        custom_dir: Path,
        repo_root: Path,
        digest: Callable[[str], str] | None,
    ) -> None:
        self.work = work
        self.head = head
        self.custom_dir = custom_dir
        self.custom_rel = _custom_rel(repo_root, custom_dir)
        self.digest = digest
        self.problems: list[str] = []
        self.status: dict[str, tuple[str, str]] = {}  # folded path -> (path as git spells it, added|changed|removed)
        for entry in entries:
            if entry.path.endswith("/"):
                # a folder git lists with a slash holds a repository of its own: it is never committed from here
                self.problems.append(f"{entry.path} is a repository of its own, so it is not committed here.")
                continue
            state = _file_status(entry.code)
            if state is None:
                continue
            first = self.status.setdefault(entry.path.casefold(), (entry.path, state))
            if {first[1], state} == {REMOVED, ADDED}:
                # taken out of Git's list but still in the folder (`D ` and `??`): the last commit and the folder both
                # hold it, so it is a change, under the spelling of the last commit (22-REVIEW IN-03)
                known = entry.path if state == REMOVED else first[0]
                if entry.path == first[0] or self.work(known) is not None:
                    self.status[entry.path.casefold()] = (known, CHANGED)
        self.files: dict[str, PendingFile] = {}
        self._models: dict[tuple[str, str], tuple[str, ...]] = {}

    def file(self, rel: str) -> PendingFile:
        """The PendingFile of a path git listed (one object per path)."""
        found = self.files.get(rel)
        if found is None:
            state = self.status[rel.casefold()][1]
            sha = "" if state == REMOVED or self.digest is None else self.digest(rel)
            found = PendingFile(rel, f"{self.custom_rel}/{rel}", self.custom_dir / rel, kind_of(rel), state, sha)
            self.files[rel] = found
        return found

    def listed(self, text: str) -> str | None:
        """The path git listed that equals text (letter case ignored), or None. Text is only compared, never joined."""
        found = self.status.get(text.casefold())
        return found[0] if found is not None else None

    def footprint_target(self, link: str) -> str | None:
        library, colon, name = link.partition(":")
        if not colon or not library or not name:
            return None
        return self.listed(f"Footprints/{library}.pretty/{name}.kicad_mod")

    def models_of(self, rel: str, reader: Reader) -> tuple[str, ...]:
        """The listed 3D model paths a footprint file names with the ${CUSTOM_3DMODEL_DIR}/ prefix."""
        cache_key = (rel, "head" if reader is self.head else "work")
        found = self._models.get(cache_key)
        if found is None:
            root, _ = _parse(reader(rel), PurePosixPath(rel).name)
            named = kicad_files.footprint_name(root) if root is not None else None
            targets = []
            if named is not None:
                for model in kicad_files.find_models(named.node):
                    if model.path.startswith(CUSTOM_MODEL_PREFIX):
                        target = self.listed(f"3DModels/{model.path[len(CUSTOM_MODEL_PREFIX):]}")
                        if target is not None and target not in targets:
                            targets.append(target)
            found = tuple(targets)
            self._models[cache_key] = found
        return found

    def owned(self, link: str, reader: Reader, states: tuple[str, ...]) -> list[str]:
        """The footprint a Footprint link names and the model it names, when git listed them in one of states."""
        rel = self.footprint_target(link)
        if rel is None or self.status[rel.casefold()][1] not in states:
            return []
        found = [rel]
        for model in self.models_of(rel, reader):
            if self.status[model.casefold()][1] in states:
                found.append(model)
        return found

    def library(self, rel: str, state: str) -> tuple[list[PendingPart], bool]:
        """The parts of one listed library file, and whether the file belongs to them (False: it goes to other files)."""
        library = PurePosixPath(rel).stem
        name = PurePosixPath(rel).name
        if state == ADDED:
            before: dict[str, kicad_files.SymbolRef] | None = {}
            head_root = None
        else:
            head_root, why = _parse(self.head(rel), name)
            before = _first_symbols(head_root) if head_root is not None else None
            if state == REMOVED and before is None:
                self.problems.append(f"{rel} was removed, but the last commit's copy of it could not be read: {why}.")
                return [], False
        if state == REMOVED:
            after: dict[str, kicad_files.SymbolRef] = {}
            work_root = None
        else:
            work_root, why = _parse(self.work(rel), name)
            if work_root is None:
                self.problems.append(f"{rel} could not be read as a library, so it is listed with the other files: {why}.")
                return [], False
            after = _first_symbols(work_root)

        found: list[tuple[str, str]] = []  # (part name, status), file order then the removed ones
        for part_name, ref in after.items():
            if before is None:
                found.append((part_name, CHANGED))  # the last commit's copy cannot be compared: every part counts as changed
            elif part_name not in before:
                found.append((part_name, ADDED))
            elif sexpr.token_stream(before[part_name].node) != sexpr.token_stream(ref.node):
                found.append((part_name, CHANGED))
        if before is not None:
            found.extend((part_name, REMOVED) for part_name in before if part_name not in after)

        parts = []
        for part_name, part_state in found:
            owned = [rel]
            if part_state in (ADDED, CHANGED):
                link = footprint_of(after[part_name], after)
                owned.extend(self.owned(link, self.work, (ADDED, CHANGED)))
            if part_state in (CHANGED, REMOVED) and before is not None:
                link = footprint_of(before[part_name], before)
                owned.extend(self.owned(link, self.head, (REMOVED,)))
            unique: list[str] = []
            for path in owned:
                if path not in unique:
                    unique.append(path)
            parts.append(PendingPart(library, rel, part_name, part_state, tuple(self.file(path) for path in unique)))
        return parts, bool(parts)


def classify(
    entries: Sequence[StatusEntry],
    work: Reader,
    head: Reader,
    custom_dir: Path,
    repo_root: Path | None = None,
    digest: Callable[[str], str] | None = None,
) -> PendingChanges:
    """Parts and other files from status entries; nothing here starts git or reads a file by itself.

    work(rel) and head(rel) return the bytes of a library, footprint file or symbol file as the folder
    and the last commit hold them (None when absent); digest(rel) gives the content hash of a file in the
    folder. A symbol whose tokens equal the last commit is not a change, so a library that differs only in
    layout, line endings or its header goes to other files.
    """
    custom_dir = Path(custom_dir)
    repo_root = Path(repo_root) if repo_root is not None else custom_dir.parent
    state = _Classifier(entries, work, head, custom_dir, repo_root, digest)
    parts: list[PendingPart] = []
    claimed: set[str] = set()
    for folded, (rel, file_state) in list(state.status.items()):
        if kind_of(rel) != "symbol_lib":
            continue
        found, owns = state.library(rel, file_state)
        if owns:
            parts.extend(found)
            claimed.add(folded)
    for part in parts:
        claimed.update(file.rel.casefold() for file in part.files)
    others = [state.file(rel) for folded, (rel, _) in state.status.items() if folded not in claimed]
    parts.sort(key=lambda p: (p.library.casefold(), p.name.casefold(), p.library, p.name, p.rel_path))
    others.sort(key=lambda f: (f.display.casefold(), f.display))
    return PendingChanges(repo_root, custom_dir, tuple(parts), tuple(others), tuple(state.problems))


# -- reading ------------------------------------------------------------------------------------


def _work_reader(custom_dir: Path) -> Reader:
    def read(rel: str) -> bytes | None:
        try:
            with open(custom_dir / rel, "rb") as handle:
                return handle.read(MAX_KICAD_TEXT_BYTES + 1)  # one byte over the cap says "too large" without reading a giant file
        except OSError:
            return None

    return read


def _without_unchanged(ctx: GitContext, custom_dir: Path, entries: list[StatusEntry]) -> list[StatusEntry]:
    """The entries without a file that was only taken out of Git's list: it holds what the last commit holds, so nothing differs."""
    codes: dict[str, list[StatusEntry]] = {}
    for entry in entries:
        codes.setdefault(entry.path.casefold(), []).append(entry)
    same: set[str] = set()
    for folded, found in codes.items():
        known = next((entry.path for entry in found if _file_status(entry.code) == REMOVED), None)
        if known is None or not any(entry.code == "??" for entry in found):
            continue
        digest = file_sha256(custom_dir / known)
        if digest is not None and gitops.head_matches_digest(ctx, custom_dir, known, digest):
            same.add(folded)
    return [entry for entry in entries if entry.path.casefold() not in same] if same else entries


def read_pending(
    repo_root: Path,
    *,
    git: GitContext | None = None,
    cancelled: Callable[[], bool] | None = None,
) -> PendingChanges | Issue:
    """What Custom holds that its last commit does not, by part. Reads only; one git status call plus one read per changed library.

    An Issue (never an exception) says why it cannot be read: Git is missing, Custom is not a repository of
    its own, or an earlier Git step in it was not finished.
    """
    repo_root = Path(repo_root)
    if git is None:
        found = gitops.find_git(repo_root)
        if isinstance(found, Issue):
            return Issue(Severity.ERROR, found.code, gittexts.GIT_NOT_FOUND) if found.code == "git.not_found" else found
        ctx = GitContext(found)
    else:
        ctx = git
    custom_dir = repo_root / OWN_DIR
    top = gitops.show_toplevel(ctx, custom_dir)
    if top is None or not _same_dir(top, custom_dir):
        return Issue(Severity.ERROR, "pending.not_repository", gittexts.NOT_A_REPOSITORY)
    if cancelled is not None and cancelled():
        return Issue(Severity.INFO, "pending.cancelled", CANCELLED)
    if gitops.busy_operation(ctx, custom_dir):
        return Issue(Severity.ERROR, "pending.unfinished_step", gittexts.UNFINISHED_STEP)
    entries = gitops.status_changes(ctx, custom_dir)
    if isinstance(entries, Issue):
        return entries
    if any("U" in entry.code or entry.code in _UNMERGED for entry in entries):
        return Issue(Severity.ERROR, "pending.unfinished_step", gittexts.UNFINISHED_STEP)
    entries = _without_unchanged(ctx, custom_dir, entries)
    if cancelled is not None and cancelled():
        return Issue(Severity.INFO, "pending.cancelled", CANCELLED)

    def head(rel: str) -> bytes | None:
        return gitops.head_blob(ctx, custom_dir, rel)

    def digest(rel: str) -> str:
        return file_sha256(custom_dir / rel) or ""

    return classify(entries, _work_reader(custom_dir), head, custom_dir, repo_root, digest)


# -- where the gate's sentences are shown ---------------------------------------------------------------------

OTHER: PartKey = ("", "")  # the key of the Other files group in reason_rows (a real key never has an empty library file)


def _below_custom(changes: PendingChanges, rel_path: str) -> str:
    """A repository-relative path of the gate ("Custom/Symbols/X.kicad_sym") as a path relative to Custom."""
    prefix = _custom_rel(changes.repo_root, changes.custom_dir) + "/"
    return rel_path[len(prefix):] if rel_path.casefold().startswith(prefix.casefold()) else rel_path


def _owner(changes: PendingChanges, rel: str) -> PartKey | None:
    """The row that owns a file of Custom: the first part that lists it, else OTHER when it is an other file, else None."""
    folded = rel.casefold()
    for part in changes.parts:
        if any(file.rel.casefold() == folded for file in part.files):
            return part.key
    return OTHER if any(file.rel.casefold() == folded for file in changes.other_files) else None


def _part_row(changes: PendingChanges, rel: str, name: str) -> PartKey | None:
    folded = rel.casefold()
    return next((part.key for part in changes.parts if part.rel_path.casefold() == folded and part.name == name), None)


def _problem_library(changes: PendingChanges, problem: str) -> str | None:
    """The library of a part row that a "could not be checked" line starts with (`{library}: ...`), else None."""
    return next((part.library for part in changes.parts if problem.startswith(f"{part.library}: ")), None)


def reason_rows(changes: PendingChanges, gate: GateResult) -> dict[PartKey, tuple[str, ...]]:
    """The sentences of the commit gate, each on exactly one row of the Commit Changes tree (D-02: no second rule).

    A failure goes to its part's row without the `{library} / {part}:` words the row already gives. A failure of a
    part that has no row goes to the row that owns the committed file that brought it in (else the row that owns
    its library file), with the part's name in front, and with the library too when no row owns anything. A line
    about a library that could not be checked goes to the first part row of that library, else to OTHER. A deleted
    file that a part still uses goes to the row that owns the deleted file, else to OTHER. OTHER may therefore
    hold sentences when the plan has no Other files group; the window shows those in its strip.
    """
    rows: dict[PartKey, list[str]] = {}
    for failure in gate.blocking:
        rel = _below_custom(changes, failure.rel_path)
        own = _part_row(changes, rel, failure.part)
        if own is not None:
            rows.setdefault(own, []).append(failure.text)
            continue
        owner = (_owner(changes, failure.via) if failure.via else None) or _owner(changes, rel)
        if owner is not None:
            rows.setdefault(owner, []).append(f"{sanitize_line(failure.part)}: {failure.text}")
        else:
            rows.setdefault(OTHER, []).append(f"{sanitize_line(failure.library)} / {sanitize_line(failure.part)}: {failure.text}")
    for problem in gate.problems:
        library = _problem_library(changes, problem)
        first = next((part.key for part in changes.parts if part.library == library), OTHER) if library is not None else OTHER
        rows.setdefault(first, []).append(problem)
    for broken in gate.broken:
        rows.setdefault(_owner(changes, broken.rel) or OTHER, []).append(broken.text)
    return {key: tuple(lines) for key, lines in rows.items()}


def not_checked(changes: PendingChanges, gate: GateResult) -> frozenset[PartKey]:
    """The part rows whose library the gate could not read: the window marks them `not checked`."""
    libraries = {library for problem in gate.problems if (library := _problem_library(changes, problem)) is not None}
    return frozenset(part.key for part in changes.parts if part.library in libraries)


def old_failure_notes(gate: GateResult) -> list[str]:
    """The muted lines under the tree about parts that fail the rule and are not in this commit; they never stop it.

    One line per library (`Atomic_X also holds 1 part that fails the atomic rule and is not in this commit.`), then
    the gate's lines about linked parts that could not be checked.
    """
    counts: dict[str, set[str]] = {}
    for failure in gate.old:
        counts.setdefault(failure.library, set()).add(failure.part)
    notes = []
    for library, parts in counts.items():
        one = len(parts) == 1
        verb, be = ("fails", "is") if one else ("fail", "are")
        notes.append(
            f"{sanitize_line(library)} also holds {plural(len(parts), 'part')} that {verb} the atomic rule and {be} not in this commit."
        )
    return [*notes, *gate.unchecked]


# -- the commit plan and its message ---------------------------------------------------------------


def _other_names(files: Sequence[PendingFile]) -> list[str]:
    """File names for the message: README first, then by name; a name two files share is shown with its folder."""

    def order(file: PendingFile) -> tuple[bool, str]:
        name = PurePosixPath(file.rel).name
        return (not name.casefold().startswith("readme"), name.casefold())

    ordered = sorted(files, key=order)
    plain = [PurePosixPath(file.rel).name for file in ordered]
    return [file.rel if plain.count(name) > 1 else name for file, name in zip(ordered, plain)]


def _part_sentence(part: PendingPart) -> str:
    name, library = sanitize_line(part.name), sanitize_line(part.library)
    if part.status == ADDED:
        return f"Add {name} to {library}"
    if part.status == CHANGED:
        return f"Update {name} in {library}"
    return f"Remove {name} from {library}"


def _other_verb(files: Sequence[PendingFile]) -> str | None:
    states = {file.status for file in files}
    return _VERBS[next(iter(states))] if len(states) == 1 else None


def _other_line(files: Sequence[PendingFile], *, subject: bool) -> str:
    verb = _other_verb(files)
    count = len(files)
    if verb is None:
        return f"Update {plural(count, 'collection file')}"
    if subject and count > _NAMES_IN_OTHER_LINE:
        return f"{verb} {plural(count, 'collection file')}"
    return f"{verb} {_names(_other_names(files), _NAMES_IN_OTHER_LINE)}"


def _count_subject(parts: Sequence[PendingPart]) -> str:
    pieces = []
    for state in _ORDER:
        count = sum(1 for part in parts if part.status == state)
        if count:
            verb = _VERBS[state] if not pieces else _VERBS[state].lower()
            pieces.append(f"{verb} {plural(count, 'part')}" if not pieces else f"{verb} {count}")
    return ", ".join(pieces)


def pending_message(changes: PendingChanges, keys: Iterable[PartKey], other: bool) -> str:
    """The proposed commit message for the ticked parts (and the other files when other is True); "" when nothing is ticked.

    One part alone gives its sentence and no body. Up to 3 parts of one kind give `Add A, B` when that is at
    most 72 characters; anything else gives counts (`Add 2 parts, update 1`). Then a blank line, one line
    per part (adds first, then updates, then removals) and one line for the other files (UI-SPEC section 3).
    """
    wanted = set(keys)
    ticked = [part for part in changes.parts if part.key in wanted]
    ticked.sort(key=lambda part: _ORDER.index(part.status))  # stable: sorted order is kept inside a status
    others = list(changes.other_files) if other else []
    if not ticked and not others:
        return ""
    if not ticked:
        return _other_line(others, subject=True)
    if len(ticked) == 1 and not others:
        return _part_sentence(ticked[0])
    kinds = {part.status for part in ticked}
    subject = ""
    if len(kinds) == 1 and len(ticked) <= _NAMES_IN_SUBJECT:
        verb = _VERBS[ticked[0].status]
        subject = f"{verb} {', '.join(sanitize_line(part.name) for part in ticked)}"
    if not subject or len(subject) > _SUBJECT_LIMIT:
        subject = _count_subject(ticked)
    lines = [_part_sentence(part) for part in ticked]
    if others:
        lines.append(_other_line(others, subject=False))
    return subject + "\n\n" + "\n".join(lines)


def _commit_file(file: PendingFile) -> CommitFile:
    removed = file.status == REMOVED
    return CommitFile(file.rel, file.display, file.path, file.kind, "" if removed else file.sha256, None, deleted=removed)


def pending_commit_plan(
    changes: PendingChanges,
    keys: Iterable[PartKey],
    other: bool,
    *,
    message: str | None = None,
) -> CommitPlan | None:
    """The CommitPlan of the ticked parts' files plus the other files when other is True; None when nothing is ticked.

    Each path is listed once, a removed file is marked deleted, and the plan is `pending`: the commit step
    then reads git status once instead of asking Git about every file. The message is the proposed one unless given.
    """
    wanted = set(keys)
    ticked = [part for part in changes.parts if part.key in wanted]
    if not ticked and not (other and changes.other_files):
        return None
    chosen: dict[str, PendingFile] = {}
    for part in ticked:
        for file in part.files:
            chosen.setdefault(file.rel.casefold(), file)
    if other:
        for file in changes.other_files:
            chosen.setdefault(file.rel.casefold(), file)
    files = sorted((_commit_file(file) for file in chosen.values()), key=lambda f: (f.display.casefold(), f.display))
    libraries = {part.library for part in ticked}
    return CommitPlan(
        repo_root=changes.repo_root,
        custom_dir=changes.custom_dir,
        custom_rel=_custom_rel(changes.repo_root, changes.custom_dir),
        files=tuple(files),
        library=next(iter(libraries)) if len(libraries) == 1 else OWN_DIR,
        new_library=False,
        symbol="",
        footprint=None,
        model=None,
        vendor=OWN_DIR,
        package=None,
        date=date.today().isoformat(),
        overwrite=False,
        backup_dir=None,
        issues=(),
        message=message if message is not None else pending_message(changes, wanted, other),
        pending=True,
    )
