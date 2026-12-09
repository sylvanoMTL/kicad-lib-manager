"""Whose content is in a file of Custom while a Pull works: the update's, the one from before, or the user's (22-REVIEW CR-01).

KiCad, an editor or a script can save a file at any moment, also while an update writes. Such a save exists nowhere
else, so one rule covers everything a Pull does to a file after Git has run:

    a file is changed or deleted only while it holds exactly what this update put there;
    content that is neither the old nor the new version belongs to the user and is never touched.

UpdateFiles knows both versions of every file of one update (by their Git ids, from `gitops.changed_files`) and reads the
disk to tell them apart. A file counts as a version in its stored form and with Windows line ends (git checks out either),
or in the form git's filters give it. put_back is the undo: each file is read again directly before it is replaced or
deleted, so what is left to chance is the one system call after that read (a fraction of a millisecond).

Two names that differ only by letter case are one file where the disk says so: a rename of that kind is one file with an
old and a new spelling (WR-04). Qt-free; imports only models, fsutil, gitops.

The undo of a commit (gitundo, plan 22-31) moves Custom forward in the same way and by the same rule. Its new commit is known
to nobody when the app is ended right then: no branch and no remote names it. So its id is noted in Git's own folder for as
long as the undo writes (note_undo), and the next Pull, commit or undo can tell a file Git had only begun from one of the user.
"""

import hashlib
import os
import re
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from . import fsutil, gitops
from .gitops import FileChange, GitContext
from .models import Issue, Severity

_LINK = "120000"
_SUBMODULE = "160000"  # git writes no content for one, so there is nothing to tell apart
_ATTRIBUTES = ".gitattributes"
_ALREADY_BACK = "pull.already_back"
_DELAYS = fsutil._RETRY_DELAYS


class State(Enum):
    OLD = "old"  # as it was before the update (also: not there, for a file the update adds)
    NEW = "new"  # what the update put there (also: not there, for a file the update deletes)
    GONE = "gone"  # both versions have the file and it is not there: no content is at risk
    OTHER = "other"  # neither version: somebody saved it
    UNREADABLE = "unreadable"  # another program holds it


@dataclass(eq=False)
class UpdateFile:
    """One file on disk and its version on either side of the update (None: that side has no such file)."""

    old: FileChange | None
    new: FileChange | None
    known_old: set[str] = field(default_factory=set)  # SHA-256 of further forms found to be a version (git's filters)
    known_new: set[str] = field(default_factory=set)
    size: int | None = None  # how long the file was before the update: it goes back with the line ends it had

    @property
    def path(self) -> str:
        """The path to name and to read: the new spelling, or the old one for a deleted file."""
        return (self.new or self.old).path

    @property
    def respelled(self) -> bool:
        return self.old is not None and self.new is not None and _name(self.old.path) != _name(self.new.path)


@dataclass(frozen=True)
class Arrived:
    """What UpdateFiles.arrived found: files an earlier try (or the user) already brought, which need no protection.

    free: the paths (casefolded) that are not in the way. entries: (mode, id, path) that Git's list needs first; the mode "0"
    takes a path out. redo: files a cut-off step left unfinished or missing; put_back gives them their old version again
    before anything else, so Git writes them anew. taken: files that hold the new version already (the undo leaves them).
    """

    free: frozenset[str] = frozenset()
    entries: tuple[tuple[str, str, str], ...] = ()
    redo: frozenset[str] = frozenset()
    taken: frozenset[str] = frozenset()


@dataclass(frozen=True)
class PutBack:
    """What the undo did: left names files that are still not as they were, kept the files with content of the user."""

    left: tuple[str, ...]
    kept: tuple[str, ...]


def _name(path: str) -> str:
    return path.rpartition("/")[2]


def _blob_id(data: bytes, like: str) -> str:
    """The id git gives these bytes, in the kind of id (SHA-1 or SHA-256) `like` is."""
    kind = hashlib.sha256 if len(like) == 64 else hashlib.sha1
    return kind(b"blob %d\0" % len(data) + data).hexdigest()


def _stored_form(data: bytes) -> bytes | None:
    """data with Unix line ends when every line end in it is a Windows one, else None (it has no other form)."""
    stored = data.replace(b"\r\n", b"\n")
    return stored if len(stored) != len(data) and stored.count(b"\n") == data.count(b"\r\n") else None


def one_file_for_both_cases(folder: Path) -> bool:
    """True when the disk takes two names that differ only by letter case as one file (Windows, usually macOS)."""
    return os.path.lexists(folder / ".git") and os.path.lexists(folder / ".GIT")


def sort_key(text: str) -> str:
    return text.casefold()


class UpdateFiles:
    """The files one update changes in Custom, from the commit `before` to the commit `target`."""

    def __init__(self, ctx: GitContext, custom: Path, before: str, target: str, changes):
        self._ctx, self._custom = ctx, custom
        self._before, self._target = before, target
        self.changes = tuple(changes)
        self.taken: frozenset[str] = frozenset()  # files that held the new version before this update began
        fold = one_file_for_both_cases(custom)
        by_key: dict[str, UpdateFile] = {}
        for change in self.changes:
            if _SUBMODULE in (change.old_mode, change.new_mode):
                continue
            key = change.path.casefold() if fold else change.path
            item = by_key.setdefault(key, UpdateFile(None, None))
            if change.letter != "A":
                item.old = change
            if change.letter != "D":
                item.new = change
        self.files = list(by_key.values())
        for item in self.files:
            if item.old is not None:
                try:
                    item.size = os.stat(custom / item.old.path).st_size
                except OSError:
                    pass
        added = [item.new.path for item in self.files if item.new is not None and item.old is not item.new]
        # folders the update has to make: empty ones go again with the undo
        self._new_folders = sorted(
            {folder for path in added for folder in ancestors(path) if not self._has_folder(folder)}, key=len, reverse=True
        )

    def _has_folder(self, folder: str) -> bool:
        target = self._custom / folder
        return target.is_dir() and _name(folder) in _listed(target.parent)

    # -- telling the versions apart ------------------------------------------------------------------------------

    def _read(self, item: UpdateFile) -> bytes | None:
        """What is on the disk now: the bytes, the target of a link, None for no file (a folder is no file); OSError passes."""
        target = self._custom / item.path
        if os.path.islink(target):
            return os.fsencode(os.readlink(target))
        try:
            if target.is_dir():
                return None
            return fsutil.read_now(target)
        except NotADirectoryError:
            return None  # a file stands where its folder would be

    def _judge(self, item: UpdateFile, data: bytes | None) -> State:
        if data is None:
            if item.new is None:
                return State.NEW
            return State.OLD if item.old is None else State.GONE
        stored = _stored_form(data)
        digest = hashlib.sha256(data).hexdigest() if item.known_old or item.known_new else ""
        old_id = item.old.old_id if item.old is not None else ""
        new_id = item.new.new_id if item.new is not None else ""
        raw = _blob_id(data, old_id or new_id)
        exact = (raw == old_id, raw == new_id)
        if any(exact):
            is_old, is_new = exact
        else:
            unix = _blob_id(stored, old_id or new_id) if stored is not None else ""
            is_old = bool(unix) and unix == old_id or digest in item.known_old
            is_new = bool(unix) and unix == new_id or digest in item.known_new
        if item.respelled and (is_old or is_new):
            spelled_new = _name(item.new.path) in _listed((self._custom / item.new.path).parent)
            if spelled_new:
                return State.NEW  # the content is known either way, and the name is the update's
            return State.OLD if is_old else State.NEW
        if is_old:
            return State.OLD
        return State.NEW if is_new else State.OTHER

    def look(self, item: UpdateFile, *, unfinished: bool = False) -> State:
        """What the file holds now. Content that is neither version is compared with git's own forms before it counts as OTHER.

        unfinished says the update was ended, or could not write, in the middle: a file that holds only the beginning
        of the new version is then the update's own unfinished write.
        """
        try:
            data = self._read(item)
            state = self._judge(item, data)
            if state is not State.OTHER:
                return state
            digest = hashlib.sha256(data).hexdigest()
            if item.new is not None:
                for form in gitops.committed_forms(self._ctx, self._custom, item.new.path, self._target):
                    if form == data or (unfinished and form.startswith(data)):
                        item.known_new.add(digest)
            if item.old is not None and digest not in item.known_new:
                if any(form == data for form in gitops.committed_forms(self._ctx, self._custom, item.old.path, self._before)):
                    item.known_old.add(digest)
            return self._judge(item, data)
        except OSError:
            return State.UNREADABLE

    def not_the_update(self, touched: set[str] | None = None) -> list[str]:
        """After a finished update: the files that do not hold its version, so somebody changed or deleted them since.

        touched limits the question to these paths (casefolded), for example the ones `git status` lists.
        """
        return sorted(
            (item.path for item in self.files
             if (touched is None or self._keys(item) & touched) and self.look(item) is not State.NEW),
            key=sort_key,
        )

    def arrived(self, status, *, cut_off: bool) -> Arrived:
        """Which files of the update are already here, told by their content alone (22-REVIEW-2 CR-01, WR-01, WR-02).

        `git merge --ff-only` leaves a file as it is when Git's list holds the new version for it, whatever is on the disk,
        and refuses a file that is only on the disk. So a file that holds the new version gets the new entry and is kept as
        it is; one that holds the old version (or that nobody has) gets the old entry and is written as usual, also when it
        has that entry already and only its line ends are others (_same_for_git): Git reads the file once the entry is new.
        Content that is neither version stays in the way, unless Git's list already holds the new version: then the update has
        nothing to write there and the content stays as a change on top of it. An entry that is neither version is somebody's own
        mark for a commit and is left alone, unless the file itself is as it was before the update (the mark was undone).
        cut_off says a step of Git was ended while it wrote (it left its lock): only then a file that is missing or holds
        only the beginning of the new version is that step's own unfinished write.
        """
        listed = {entry.path.casefold() for entry in status}
        found = [
            item for item in self.files
            if self._keys(item) & listed or (item.old is None and os.path.lexists(self._custom / item.path))
        ]
        ids = gitops.index_ids(self._ctx, self._custom) if found else {}
        if isinstance(ids, Issue):
            return Arrived()  # nothing is known: every file is in the way, as it is
        free, redo, taken, entries = set(), set(), set(), []
        same = self._same_for_git(found, {entry.path for entry in status if entry.code in (" M", "MM")})
        for item in found:
            before = {} if item.old is None else {item.old.path: (item.old.old_mode, item.old.old_id)}
            after = {} if item.new is None else {item.new.path: (item.new.new_mode, item.new.new_id)}
            paths = sorted({*before, *after})
            here = {path: ids[path] for path in paths if path in ids}
            has_old, has_new = ({path: side[path][1] for path in side} == here for side in (before, after))
            state = self.look(item)
            if state is not State.OLD and not set(here.values()) <= {side[1] for side in (*before.values(), *after.values())}:
                continue
            if state is State.OTHER and cut_off and not has_new and self.look(item, unfinished=True) is State.NEW:
                redo.add(item.path)
                wanted = before
            elif state is State.OTHER and has_new and after:
                free |= self._keys(item)
                continue
            elif state is State.GONE and (cut_off or (has_new and not has_old)):
                redo.add(item.path)
                wanted = before
            elif state is State.NEW:
                taken.add(item.path)
                wanted = after
            elif state is State.OLD and not has_old:
                wanted = before
            elif state is State.OLD and item.old is not None and item.old.path in same:
                wanted = before
                entries.append((*before[item.old.path], item.old.path))
            else:
                continue
            free |= self._keys(item)
            for path in paths:
                if path in wanted and ids.get(path) != wanted[path][1]:
                    entries.append((*wanted[path], path))
                elif path not in wanted and path in ids:
                    entries.append(("0", "0" * len(ids[path]), path))
        entries.sort(key=lambda entry: entry[0] != "0")  # first what goes: a file can become a folder
        return Arrived(frozenset(free), tuple(entries), frozenset(redo), frozenset(taken))

    def _same_for_git(self, items: list[UpdateFile], changed: set[str]) -> set[str]:
        """The old paths among changed whose file Git itself calls the old version (gitops.same_as_last_commit: other line ends).

        That content counts as the old version from here on. The file is read before and after Git is asked, so a save in
        between is never taken for what Git judged.
        """

        def digest(item: UpdateFile) -> str | None:
            try:
                data = self._read(item)
            except OSError:
                return None
            return None if data is None else hashlib.sha256(data).hexdigest()

        asked = {item.old.path: (item, digest(item)) for item in items if item.old is not None and item.old.path in changed}
        same = gitops.same_as_last_commit(self._ctx, self._custom, list(asked))
        found = set()
        for path, (item, seen) in asked.items():
            if path.casefold() in same and seen is not None and digest(item) == seen:
                item.known_old.add(seen)
                found.add(path)
        return found

    @staticmethod
    def _keys(item: UpdateFile) -> set[str]:
        return {side.path.casefold() for side in (item.old, item.new) if side is not None}

    # -- the undo ------------------------------------------------------------------------------------------------

    def put_back(self, *, unfinished: bool = False, only: frozenset[str] | None = None) -> PutBack:
        """Give every file its old version again, but only a file that holds what the update put there (or none at all).

        Added files go first (and the folders made for them), then the .gitattributes files (they say with which line
        ends the others are written), then the rest. One file that cannot be written never stops the others. only limits
        the undo to these paths; a file that held the new version before this update began (taken) stays as it is. The
        index is the caller's.
        """
        kept: list[str] = []
        todo: list[UpdateFile] = []
        for item in self.files:
            if item.path in self.taken or (only is not None and item.path not in only):
                continue
            state = self.look(item, unfinished=unfinished)
            if state is State.OTHER:
                kept.append(item.path)
            elif state is not State.OLD:
                todo.append(item)
        for item in todo:
            if item.old is None:
                self._remove(item)
        for folder in self._new_folders:
            try:
                os.rmdir(self._custom / folder)  # only an empty folder the update itself made
            except OSError:
                pass
        rest = [item for item in todo if item.old is not None]
        rest.sort(key=lambda item: (_name(item.old.path) != _ATTRIBUTES, item.old.path.count("/"), item.old.path))
        for item in rest:
            self._restore(item)
        left = []
        for item in todo:
            state = self.look(item)
            if state is State.OTHER:
                kept.append(item.path)  # saved while the undo ran: it was left alone
            elif state is not State.OLD:
                left.append(item.path)
        return PutBack(tuple(sorted(left, key=sort_key)), tuple(sorted(kept, key=sort_key)))

    def redo(self, paths: frozenset[str]) -> PutBack:
        """Give files a cut-off step had begun (or replaced) their old version again: put_back for a step of an earlier run.

        The disk does not tell any more with which line ends each file was there, and Git takes another length for a change,
        so the length comes from Git's list: the app writes Unix line ends where Git checks out Windows ones.
        """
        known = gitops.listed_sizes(self._ctx, self._custom)
        for item in self.files:
            if item.old is not None:
                blob, size = known.get(item.old.path, ("", 0))
                item.size = size if blob == item.old.old_id else None
        return self.put_back(unfinished=True, only=paths)

    def clear_entries(self, paths) -> None:
        """Give these paths the entry of the last commit in Git's list again where the file holds nothing else; best effort."""
        named = {side.path for item in self.files if item.path in paths for side in (item.old, item.new) if side is not None}
        gitops.drop_empty_entries(self._ctx, self._custom, named)

    def _remove(self, item: UpdateFile) -> None:
        """Delete a file the update added, read again directly before; a held file is tried again for about a second."""
        target = self._custom / item.path
        for delay in (*_DELAYS, None):
            try:
                if self._judge(item, self._read(item)) is not State.NEW:
                    return
                os.unlink(target)
                return
            except FileNotFoundError:
                return
            except OSError:
                if delay is None:
                    return
                time.sleep(delay)

    def _old_form(self, item: UpdateFile) -> bytes | None:
        """The old version with the line ends the file had: git checks out either form, and takes another length for a change."""
        forms = list(gitops.committed_forms(self._ctx, self._custom, item.old.path, self._before))
        if not any(len(form) == item.size for form in forms):
            stored = gitops.stored_blob(self._ctx, self._custom, item.old.path, self._before)
            if stored is not None:
                forms += [stored, stored.replace(b"\n", b"\r\n")]
        same = next((form for form in forms if len(form) == item.size), None)
        return same if same is not None else (forms[0] if forms else None)

    def _restore(self, item: UpdateFile) -> None:
        """Write the old version of one file through a temp file; the disk is read again directly before each attempt."""
        target = self._custom / item.old.path
        data = self._old_form(item)
        if data is None:
            return  # git cannot give it: the file is named as not put back
        item.known_old.add(hashlib.sha256(data).hexdigest())

        def still_the_update() -> Issue | None:
            state = self._judge(item, self._read(item))
            if state in (State.NEW, State.GONE):
                return None
            code = _ALREADY_BACK if state is State.OLD else fsutil.CHANGED_MEANWHILE
            return Issue(Severity.ERROR, code, f"{item.path} changed meanwhile")

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            if item.old.old_mode == _LINK and sys.platform != "win32":
                if still_the_update() is None:
                    target.unlink(missing_ok=True)
                    os.symlink(os.fsdecode(data), target)
                return
            problem = fsutil.atomic_write_bytes(target, data, guard=still_the_update)
            if problem is None and item.old.old_mode == "100755" and sys.platform != "win32":
                target.chmod(target.stat().st_mode | 0o111)
        except OSError:
            pass  # the look after the undo names the file


# -- what a step that was cut off left unfinished ---------------------------------------------------------------------------

_UNDO_NOTE = "kicad-library-manager-undo"  # in Git's folder of Custom: the full id of the new commit of a running undo
_UNDO_TIME = 900.0  # seconds: an undo writes in two steps of Git of at most 300 each
_NOTE_RE = re.compile(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?\n")


@dataclass(frozen=True)
class CutOff:
    """One Pull or undo that was cut off, and the files that have to go back before its lock goes (never content of the user).

    A Pull: the files it left unfinished or missing; the next Pull recognises the others. An undo: also the files it had
    already replaced or deleted, because the next step need not be the same undo, and half an undo leaves parts without their
    footprint. Whole files it brought back stay: they replace nothing, and a part may use them by now.
    """

    files: UpdateFiles
    redo: frozenset[str]
    undo: bool = False

    def put_back(self) -> tuple[str, ...]:
        """Give those files their old version again; the ones that could not be written. Do it before the lock goes."""
        left = self.files.redo(self.redo).left
        if self.undo:
            self.files.clear_entries(self.redo)
        return left


def _undo_note(ctx: GitContext, custom: Path) -> Path | None:
    found = gitops.run_git(ctx, custom, "rev-parse", "--git-path", _UNDO_NOTE)
    ok = isinstance(found, gitops.GitRun) and found.returncode == 0 and found.stdout.strip()
    return custom / found.stdout.strip() if ok else None  # an absolute answer stays as it is


def note_undo(ctx: GitContext, custom: Path, commit: str) -> Issue | None:
    """Write down the commit an undo is about to move Custom to; an Issue when that is not possible."""
    note = _undo_note(ctx, custom)
    if note is None:
        return Issue(Severity.ERROR, "git.failed", "Git did not say where its folder is")
    return fsutil.atomic_write_bytes(note, commit.encode("ascii") + b"\n")


def forget_undo(ctx: GitContext, custom: Path) -> None:
    """The undo has ended, one way or the other. Best effort: a note that stays says nothing once Custom moved on."""
    note = _undo_note(ctx, custom)
    if note is not None:
        try:
            note.unlink(missing_ok=True)
        except OSError:
            pass


def cut_off_undo(ctx: GitContext, custom: Path, locks: gitops.Locks) -> CutOff | None:
    """What an undo that was cut off left unfinished; None when there is none, or nothing is unfinished.

    Call it only when Git left its lock behind (locks.state is LEFT_OVER). The note counts only while Custom is on the commit
    the noted one was made from, so an undo that came to its end and any later commit make it worthless. And a lock much
    younger than the note belongs to a later step: what the files hold by then can be the user's own work.
    """
    note = _undo_note(ctx, custom)
    try:
        if note is None or min((stamp for _path, stamp in locks.stamps), default=0) / 1e9 > note.stat().st_mtime + _UNDO_TIME:
            return None
        data = note.read_bytes()
    except OSError:
        return None
    head = gitops.head_commit(ctx, custom)
    if head is None or not _NOTE_RE.fullmatch(data):
        return None
    commit = data.decode("ascii").strip()
    run = gitops.run_git(ctx, custom, "rev-list", "--parents", "-n", "1", commit)  # fails when the commit is gone
    if not isinstance(run, gitops.GitRun) or run.returncode != 0 or run.stdout.split() != [commit, head]:
        return None
    found = _unfinished(ctx, custom, head, commit, gitops.changed_files(ctx, custom, head, commit))
    if found is None:
        return None
    files = found.files
    replaced = {
        item.path for item in files.files
        if item.old is not None and files.look(item, unfinished=True) in (State.NEW, State.GONE)
    }
    redo = found.redo | replaced
    return CutOff(files, redo, undo=True) if redo else None


def cut_off_pull(ctx: GitContext, custom: Path) -> CutOff | None:
    """The same for a Pull: the update is the one to the newest commit of the remote known here (the tracking branch)."""
    branch, head = gitops.current_branch(ctx, custom), gitops.head_commit(ctx, custom)
    tip = f"refs/remotes/origin/{branch}"
    if branch is None or head is None or not gitops.has_ref(ctx, custom, tip):
        return None
    base = gitops.merge_base(ctx, custom, head, tip)
    changes = gitops.changed_files(ctx, custom, base, tip) if isinstance(base, str) else []
    found = _unfinished(ctx, custom, head, tip, changes)
    return found if found is not None and found.redo else None


def cut_off_steps(ctx: GitContext, custom: Path, locks: gitops.Locks) -> list[CutOff]:
    """Both of them, for a step that comes before the next Pull. The lock does not say whose it was, so both are asked."""
    return [found for found in (cut_off_undo(ctx, custom, locks), cut_off_pull(ctx, custom)) if found is not None]


def _unfinished(ctx: GitContext, custom: Path, head: str, target: str, changes) -> CutOff | None:
    status = gitops.status_changes(ctx, custom)
    if not changes or isinstance(changes, Issue) or isinstance(status, Issue):
        return None
    files = UpdateFiles(ctx, custom, head, target, changes)
    return CutOff(files, files.arrived(status, cut_off=True).redo)


def ancestors(path: str) -> list[str]:
    """The folders a path lies in, shortest first: `a/b/c.txt` gives `a` and `a/b`."""
    parts = path.split("/")
    return ["/".join(parts[:end]) for end in range(1, len(parts))]


def _listed(folder: Path) -> list[str]:
    try:
        return os.listdir(folder)
    except OSError:
        return []
