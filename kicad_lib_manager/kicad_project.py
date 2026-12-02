"""The KiCad project behind a library-lists write (Phase 18): what the Destination box means, and the one check.

The library lists (sym-lib-table, fp-lib-table) belong to a KiCad project: a folder that holds a .kicad_pro file.
`resolve` turns the box text into a ProjectState; `check_write` is the one shared check every table write runs
before it touches a file (the box, the folder, KiCad's global settings folder, the .kicad_pro, the ticks, and
whether KiCad has the project open). A refusal is an Issue, never an exception; the window that started the
write logs it and shows it in a dialog.
The lock rule is KiCad's own: a lock of this user and host with no KiCad running is stale (KiCad overrides it
itself), and a lock entry that is not a regular file (a folder, a symlink, a junction) is never followed and
counts as unreadable. The app never writes, renames or deletes a lock file.
Qt-free.
"""

import getpass
import json
import os
import socket
import stat
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from pathlib import Path

from . import kicad_files, kicad_process
from .models import Issue, ScanResult, Severity
from .table_generator import GLOBAL_LISTS_TEXT, KICAD_SETTINGS_FILE, MISSING_FOLDER_TEXT, capped_names

EMPTY = "empty"
MISSING = "missing"
GLOBAL = "global"
NOT_A_PROJECT = "not_a_project"
SEVERAL = "several"
PROJECT = "project"

PROJECT_SUFFIX = ".kicad_pro"
LOCK_PREFIX = "~"
LOCK_SUFFIX = ".kicad_pro.lck"
MAX_LOCK_BYTES = 4096  # KiCad's lock file holds two short names; anything longer is not one

_NAMES_SHOWN = 5

NO_PROJECT_TEXT = (
    "No KiCad project picked, so the library lists were not changed. Press Browse... and pick a project."
)
MISSING_TEXT = MISSING_FOLDER_TEXT
NOT_A_PROJECT_TEXT = "This folder is not a KiCad project (no .kicad_pro). Pick a project."
SEVERAL_TEXT = "This folder holds several KiCad projects: {names}. Press Browse... and pick the one you mean."
# The sentences of line A under the toolbar (TBL-04): the state of a folder before anything is pressed
MISSING_LINE_TEXT = "This folder does not exist. Press Browse... and pick a KiCad project."
SEVERAL_LINE_TEXT = "This folder holds several KiCad projects: {names}. Press Browse... and pick one."
# The notes of the migration Result view (TBL-04): the same states as line A, in the words of its Browse... button
EMPTY_NOTE_TEXT = "No KiCad project is picked. Press Browse... to pick the project the library lists go into."
GLOBAL_NOTE_TEXT = "KiCad's global library lists are not written. Press Browse... and pick a KiCad project."
NOT_A_PROJECT_NOTE_TEXT = "This folder is not a KiCad project (no .kicad_pro). Press Browse... and pick a project."
SEVERAL_NOTE_TEXT = "This folder holds several KiCad projects. Press Browse... and pick one."
NOTHING_SELECTED_TEXT = "No libraries selected."
# Generate pressed while the ticks come from another project than the one it would write (CR-01): nothing is written
TICKS_CHANGED_TEXT = "The ticks now come from the library lists of {name}. Check them, then press Generate Tables again."
# A typed .kicad_pro path whose file does not exist (IN-05): its own state, never another project of that folder
MISSING_FILE_TEXT = "The project file {file} does not exist. Press Browse... and pick a KiCad project."
PROJECT_OPEN_TEXT = "Close this project in KiCad first: KiCad reads its library lists when it opens the project."
KICAD_OPEN_UNKNOWN_TEXT = (
    "KiCad is open ({names}), and the app cannot tell whether it has this project open. "
    "Close KiCad, then try again."
)
CHECK_FAILED_TEXT = (
    "The app could not check whether KiCad has this project open. Close KiCad, then try again."
)
SHADOWED_TEXT = "KiCad's global lists also hold {count} of these libraries; this project uses its own {rows}: {names}."
SPLIT_TEXT = (
    "{count} footprint {libraries} {verb} listed in {name} without a symbol library that uses {them}: {names}. "
    "Symbol and footprint libraries belong on or off together."
)
GLOBAL_SYM_LIST = "sym-lib-table"
GLOBAL_FP_LIST = "fp-lib-table"

# The process list; a test replaces this module attribute, so a default `running` is looked up at call time
process_check: Callable[[], list[str] | None] = kicad_process.kicad_running_strict


@dataclass(frozen=True)
class ProjectState:
    """What the Destination box text means: a kind, and for a project its name, folder and .kicad_pro file."""
    kind: str
    folder: Path | None = None
    name: str | None = None  # the .kicad_pro stem of a project
    file: Path | None = None  # the .kicad_pro file of a project, or the typed .kicad_pro of a MISSING state
    names: tuple[str, ...] = ()  # the stems of several projects in one folder

    @property
    def display(self) -> str:
        """'{Name} ({folder})' for a project, else an empty text."""
        if self.kind == PROJECT and self.name is not None and self.folder is not None:
            return f"{self.name} ({self.folder})"
        return ""


@dataclass(frozen=True)
class WriteCheck:
    """The answer of the shared check: the state of the box and the refusal, None when the write may go ahead."""
    state: ProjectState
    issue: Issue | None


def clean_text(text: str) -> str:
    """The box text without surrounding white space and one pair of double quotes (Explorer's Copy as path)."""
    cleaned = text.strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] == '"':
        cleaned = cleaned[1:-1].strip()
    return cleaned


def list_projects(folder: Path) -> list[Path]:
    """The .kicad_pro files directly in folder (real files only), sorted by name ignoring letter case."""
    found: list[Path] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.lower().endswith(PROJECT_SUFFIX) and entry.is_file():
                    found.append(Path(entry.path))
    except OSError:
        return []
    return sorted(found, key=lambda path: (path.name.casefold(), path.name))


def is_global_folder(folder: Path, global_folders: Collection[Path]) -> bool:
    """Whether folder is KiCad's global settings folder (D-02).

    A folder that holds kicad_common.json is one whatever its path; otherwise the folder is compared with every
    candidate by os.path.samefile, so a link, a short name or another letter case of it is found too. A
    candidate that cannot be read counts as not the same.
    """
    try:
        if (folder / KICAD_SETTINGS_FILE).is_file():
            return True
    except OSError:
        pass
    for candidate in global_folders:
        try:
            if os.path.samefile(folder, candidate):
                return True
        except (OSError, ValueError):
            continue
    return False


def resolve(text: str, global_folders: Collection[Path]) -> ProjectState:
    """The state of the Destination box text: empty, missing, KiCad's global folder, no project, several, or a project.

    The text is a folder or the path of a .kicad_pro file. A relative path is a missing folder: the working
    directory means nothing here. A .kicad_pro path whose file does not exist is MISSING with file set to it (IN-05):
    it never means another project of its folder.
    """
    cleaned = clean_text(text)
    if not cleaned:
        return ProjectState(EMPTY)
    path = Path(cleaned)
    if not path.is_absolute():
        return ProjectState(MISSING, folder=path)
    folder = path
    if cleaned.lower().endswith(PROJECT_SUFFIX):
        if not path.is_file():
            return ProjectState(MISSING, folder=path.parent, file=path)
        if is_global_folder(path.parent, global_folders):
            return ProjectState(GLOBAL, folder=path.parent)
        return ProjectState(PROJECT, folder=path.parent, name=path.name[: -len(PROJECT_SUFFIX)], file=path)
    if not folder.is_dir():
        return ProjectState(MISSING, folder=folder)
    if is_global_folder(folder, global_folders):
        return ProjectState(GLOBAL, folder=folder)
    projects = list_projects(folder)
    if not projects:
        return ProjectState(NOT_A_PROJECT, folder=folder)
    if len(projects) > 1:
        return ProjectState(
            SEVERAL, folder=folder, names=tuple(p.name[: -len(PROJECT_SUFFIX)] for p in projects),
        )
    only = projects[0]
    return ProjectState(PROJECT, folder=folder, name=only.name[: -len(PROJECT_SUFFIX)], file=only)


def state_line(state: ProjectState) -> str | None:
    """The sentence line A shows for a folder that is no project; None for an empty box and for a project (TBL-04)."""
    if state.kind == MISSING:
        if state.file is not None:
            return MISSING_FILE_TEXT.format(file=state.file.name)
        return MISSING_LINE_TEXT
    if state.kind == GLOBAL:
        return GLOBAL_LISTS_TEXT
    if state.kind == NOT_A_PROJECT:
        return NOT_A_PROJECT_TEXT
    if state.kind == SEVERAL:
        return SEVERAL_LINE_TEXT.format(names=capped_names(list(state.names), _NAMES_SHOWN))
    return None


def state_note(state: ProjectState) -> str | None:
    """The amber note of the migration Result view for a box that holds no project; None for a project (TBL-04)."""
    if state.kind == EMPTY:
        return EMPTY_NOTE_TEXT
    if state.kind == MISSING:
        if state.file is not None:
            return MISSING_FILE_TEXT.format(file=state.file.name)
        return MISSING_LINE_TEXT
    if state.kind == GLOBAL:
        return GLOBAL_NOTE_TEXT
    if state.kind == NOT_A_PROJECT:
        return NOT_A_PROJECT_NOTE_TEXT
    if state.kind == SEVERAL:
        return SEVERAL_NOTE_TEXT
    return None


def current_user() -> str:
    """The name of the user running the app; blank when it cannot be told."""
    try:
        return getpass.getuser()
    except Exception:  # getpass raises several kinds of error when no user name can be found
        return ""


def current_hosts() -> frozenset[str]:
    """The names this computer goes by (the host name and the NetBIOS name), in lower case."""
    names = {socket.gethostname(), os.environ.get("COMPUTERNAME", "")}
    return frozenset(name.strip().casefold() for name in names if name and name.strip())


def lock_files(folder: Path) -> list[Path] | None:
    """Every entry of folder named like a KiCad project lock (~name.kicad_pro.lck), whatever its type.

    None when the folder cannot be listed. What an entry is (a file, a folder, a link) is judged later and an
    entry is never followed here.
    """
    try:
        with os.scandir(folder) as entries:
            return [
                Path(entry.path) for entry in entries
                if entry.name.startswith(LOCK_PREFIX) and entry.name.lower().endswith(LOCK_SUFFIX)
            ]
    except OSError:
        return None


def read_lock(path: Path) -> tuple[str, str] | None:
    """(username, hostname) of a KiCad lock file; None when it cannot be read as one. Never raises, never writes.

    An entry that is not a regular file (a folder, a symlink, a junction) is never opened or followed. At most
    MAX_LOCK_BYTES are read, the content must be JSON, and both fields must be text.
    """
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        with open(path, "rb") as handle:
            raw = handle.read(MAX_LOCK_BYTES + 1)
        if len(raw) > MAX_LOCK_BYTES:
            return None
        data = json.loads(raw.decode("utf-8"))
        username, hostname = data["username"], data["hostname"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(username, str) and isinstance(hostname, str):
        return username, hostname
    return None


def _undecided(running: Callable[[], list[str] | None]) -> Issue | None:
    """The answer when a lock file cannot be judged: the process list decides (D-05), and a list that cannot be read refuses."""
    names = running()
    if names is None:
        return Issue(Severity.WARNING, "generate.project_open_unknown", CHECK_FAILED_TEXT)
    if names:
        return Issue(
            Severity.WARNING, "generate.project_open_unknown",
            KICAD_OPEN_UNKNOWN_TEXT.format(names=", ".join(names)),
        )
    return None


def judge_lock(folder: Path, *,
               running: Callable[[], list[str] | None] | None = None,
               user: str | None = None,
               hosts: Collection[str] | None = None) -> Issue | None:
    """None when the project may be written, else the Issue that says why not (D-05).

    KiCad marks an open project with ~<name>.kicad_pro.lck in the project folder (no process id, no time stamp:
    the file holds the user and host name). The decision, one case per row of the research table:
    - no lock file: go ahead, and the process list is not read;
    - a lock file of another user or host: refuse, the project is open somewhere else;
    - a lock file of this user and host: refuse while KiCad runs, go ahead when it does not (a stale lock left
      by a crash, which KiCad itself overrides at its next open), refuse when the process list cannot be read;
    - a lock entry that cannot be read as a lock (unreadable, over 4 KiB, malformed, or not a regular file: a
      folder, a symlink or a junction is never opened or followed): the process list decides, with the same
      refusals.
    The app never deletes, renames or writes a lock file, stale or not. Several projects in one folder share
    the lists, so a lock of any project in the folder counts.
    """
    running = process_check if running is None else running
    locks = lock_files(folder)
    if locks is None:
        return _undecided(running)
    if not locks:
        return None
    owners = [read_lock(path) for path in locks]
    user = current_user() if user is None else user
    hosts = current_hosts() if hosts is None else hosts
    my_hosts = {host.casefold() for host in hosts}
    readable = [owner for owner in owners if owner is not None]
    for username, hostname in readable:
        if username.casefold() != user.casefold() or hostname.casefold() not in my_hosts:
            return Issue(Severity.WARNING, "generate.project_open", PROJECT_OPEN_TEXT)
    if len(readable) != len(owners):
        return _undecided(running)
    names = running()
    if names is None:
        return Issue(Severity.WARNING, "generate.project_open_unknown", CHECK_FAILED_TEXT)
    if names:
        return Issue(Severity.WARNING, "generate.project_open", PROJECT_OPEN_TEXT)
    return None


def check_write(text: str, *, global_folders: Collection[Path], ticked: bool = True,
                running: Callable[[], list[str] | None] | None = None,
                user: str | None = None,
                hosts: Collection[str] | None = None) -> WriteCheck:
    """The one check before a write of library lists, in this order, stopping at the first that fails.

    The box is not empty, the folder (or the typed .kicad_pro) exists, it is not KiCad's global folder, it holds exactly one .kicad_pro,
    something is ticked (only when ticked is false), and KiCad does not have the project open. Nothing is
    written or changed here.
    """
    state = resolve(text, global_folders)
    if state.kind == EMPTY:
        return WriteCheck(state, Issue(Severity.WARNING, "generate.no_destination", NO_PROJECT_TEXT))
    if state.kind == MISSING and state.file is not None:
        return WriteCheck(state, Issue(
            Severity.ERROR, "generate.project_file_missing", MISSING_FILE_TEXT.format(file=state.file.name),
        ))
    if state.kind == MISSING:
        return WriteCheck(state, Issue(
            Severity.ERROR, "generate.destination_missing", MISSING_TEXT.format(folder=state.folder),
        ))
    if state.kind == GLOBAL:
        return WriteCheck(state, Issue(Severity.ERROR, "generate.global_folder", GLOBAL_LISTS_TEXT))
    if state.kind == NOT_A_PROJECT:
        return WriteCheck(state, Issue(Severity.ERROR, "generate.not_a_project", NOT_A_PROJECT_TEXT))
    if state.kind == SEVERAL:
        return WriteCheck(state, Issue(
            Severity.ERROR, "generate.several_projects",
            SEVERAL_TEXT.format(names=capped_names(list(state.names), _NAMES_SHOWN)),
        ))
    if not ticked:
        return WriteCheck(state, Issue(Severity.WARNING, "generate.nothing_selected", NOTHING_SELECTED_TEXT))
    return WriteCheck(state, judge_lock(state.folder, running=running, user=user, hosts=hosts))


# -- what a write leaves in the lists: shadowing of KiCad's global rows and a split pair (Phase 18) -----------------


def global_nicknames(table_path: Path) -> set[str]:
    """Every library name a KiCad lib table holds, enabled or disabled; an empty set for a table that cannot be read.

    Never raises: a missing, empty, unparseable or unreadable table must not stop a Generate (D-12).
    """
    try:
        loaded = kicad_files.load(table_path)
        if isinstance(loaded, Issue):
            return set()
        table = kicad_files.lib_table(loaded.root)
        if table is None:
            return set()
        return {entry.name for entry in table.entries if entry.name}
    except (OSError, ValueError, RecursionError):  # the check is advice only: a list that cannot be read counts as empty
        return set()


def shadowed_names(sym_names: Collection[str], fp_names: Collection[str], config_dirs: Collection[Path]) -> list[str]:
    """The names this write put in a project's lists that KiCad's global lists also hold (D-12, TBL-07).

    For every KiCad settings folder of config_dirs the symbol names are matched against its sym-lib-table and the
    footprint names against its fp-lib-table, exactly as KiCad compares nicknames (letter case counts), whoever
    wrote the global row and whether or not it is disabled. The union over all folders is returned once per name,
    sorted without regard to letter case. A list that cannot be read counts as empty.
    """
    found: set[str] = set()
    for folder in config_dirs:
        found.update(set(sym_names) & global_nicknames(Path(folder) / GLOBAL_SYM_LIST))
        found.update(set(fp_names) & global_nicknames(Path(folder) / GLOBAL_FP_LIST))
    return sorted(found, key=lambda name: (name.casefold(), name))


def shadow_issue(names: list[str]) -> Issue | None:
    """The one amber line that names the libraries a project's rows shadow in KiCad's global lists; None for none."""
    if not names:
        return None
    return Issue(
        Severity.WARNING, "generate.shadowed",
        SHADOWED_TEXT.format(
            count=len(names), rows="row" if len(names) == 1 else "rows", names=capped_names(list(names), _NAMES_SHOWN),
        ),
    )


def split_footprints(result: ScanResult, sym_paths: Collection[str], fp_paths: Collection[str]) -> list[str]:
    """The footprint libraries a project lists without any symbol library that uses them (D-08, assumption A5).

    sym_paths and fp_paths are the rel_paths of the libraries the project lists. A listed footprint library is a
    split when at least one symbol library of its own source links to it (by nickname) and none of those symbol
    libraries is listed; a footprint library no symbol library links to is never one. Sorted without regard to
    letter case, each name once.
    """
    listed_symbols = set(sym_paths)
    listed_footprints = set(fp_paths)
    found: set[str] = set()
    for footprint in result.footprint_libs:
        if footprint.rel_path not in listed_footprints:
            continue
        linking = [
            symbol for symbol in result.symbol_libs
            if symbol.source == footprint.source
            and any(ref.library_name == footprint.nickname for ref in symbol.footprint_refs)
        ]
        if linking and not any(symbol.rel_path in listed_symbols for symbol in linking):
            found.add(footprint.nickname)
    return sorted(found, key=lambda name: (name.casefold(), name))


def split_issue(name: str, footprints: list[str]) -> Issue | None:
    """The amber line for a split pair in the lists of project name; None for none."""
    if not footprints:
        return None
    one = len(footprints) == 1
    return Issue(
        Severity.WARNING, "generate.split_pair",
        SPLIT_TEXT.format(
            count=len(footprints), libraries="library" if one else "libraries", verb="is" if one else "are",
            name=name, them="it" if one else "them", names=capped_names(list(footprints), _NAMES_SHOWN),
        ),
    )


# -- the recent list of the KiCad project box (Phase 18, D-06) ---------------------------------------------------

MAX_REMEMBERED = 10


def project_from_file(file: Path) -> ProjectState:
    """The PROJECT state a stored .kicad_pro path stands for, from the path alone: no disk access (WR-02).

    The name follows the rule of resolve: the file name without the suffix, whatever its letter case. Whether the
    file still exists is for remembered_projects to find out, off the GUI thread.
    """
    return ProjectState(PROJECT, folder=file.parent, name=file.name[: -len(PROJECT_SUFFIX)], file=file)


def box_labels(files: Sequence[Path]) -> list[str]:
    """The item texts of the KiCad project box for these .kicad_pro files: no disk access.

    An item reads the project's name (the file name without the suffix, the rule of resolve). When two or more files
    share a name, letter case ignored, each of them reads "Name (end)", where end is the shortest trailing part of its
    parent folder, counted in folder names, that no other item of that name shares at the same length (folder names
    compared without letter case): the parent folder's name first, then the last two names, and so on. When no
    trailing part is unique (one folder holds nothing more to show, or a drive root), end is the whole parent folder.
    The full folder is each item's tooltip and the item's data is the file: a label is never read as a path.
    """
    names = [file.name[: -len(PROJECT_SUFFIX)] if file.name.lower().endswith(PROJECT_SUFFIX) else file.stem
             for file in files]
    groups: dict[str, list[int]] = {}
    for index, name in enumerate(names):
        groups.setdefault(name.casefold(), []).append(index)
    labels = list(names)
    for members in groups.values():
        if len(members) < 2:
            continue
        parts = {index: files[index].parent.parts for index in members}
        for index in members:
            own = parts[index]
            for depth in range(1, len(own) + 1):
                tail = tuple(part.casefold() for part in own[-depth:])
                if not any(
                    other != index and tuple(part.casefold() for part in parts[other][-depth:]) == tail
                    for other in members
                ):
                    end = str(Path(*own[-depth:]))
                    break
            else:
                end = str(files[index].parent)
            labels[index] = f"{names[index]} ({end})"
    return labels


def remembered_projects(entries: Collection[str], global_folders: Collection[Path]) -> list[ProjectState]:
    """The projects the stored recent entries stand for, newest first, at most MAX_REMEMBERED (D-06).

    An entry is a .kicad_pro path (what the app stores) or, from an older version, a folder; each goes through the
    folder rules of resolve. Only PROJECT states are kept: blank entries, folders that are gone, KiCad's global
    settings folder, folders with no project or several are dropped silently. A project listed twice (its file and
    its folder) counts once, compared by os.path.normcase of its file.
    """
    found: list[ProjectState] = []
    seen: set[str] = set()
    for entry in entries:
        state = resolve(entry, global_folders)
        if state.kind != PROJECT or state.file is None:
            continue
        key = os.path.normcase(str(state.file))
        if key in seen:
            continue
        seen.add(key)
        found.append(state)
        if len(found) == MAX_REMEMBERED:
            break
    return found
