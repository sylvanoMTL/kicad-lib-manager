"""Delete one part of Custom without Qt (Phase 22, PART-02; D-13 to D-16).

plan_delete decides, before anything is written, what goes and what stays: the symbol always, its footprint and
3D model only when no other part uses them (D-14), the library file itself when it was the last part (D-15).
apply_delete does it as one backed-up transaction through the importer's own applier (applier.run_ops): the
users are asked again right before the backup folder is made, every file that is changed or deleted is copied
to the backup first, and any failure puts every file back. delete_commit_plan hands the result to the existing
commit step with the message of the contract (D-16).

Safety rules held here:
- a footprint or 3D model is found only in the exact folder listing, never by a path built from link text;
- anything that cannot be read in full, and a model path that may name the file, counts as a user (usage.users_after),
  so the file stays;
- nothing outside Custom is touched, and no link or junction is followed (run_ops refuses them too);
- a part that other parts are built on (`extends`) is never deleted on its own.
"""

import hashlib
import os
from dataclasses import dataclass
from datetime import date
from functools import partial
from pathlib import Path

from .. import counts, fsutil, gitops, kicad_files
from ..gitops import GitContext
from ..models import Issue, Severity
from . import applier, usage
from .commit_plan import CommitFile, CommitPlan, file_sha256, kind_of, sanitize_line
from .layout import RepoLayout
from .package import MAX_KICAD_TEXT_BYTES, MAX_KICAD_TEXT_NODES
from .plan import MODEL_DIR_VAR, FileOp, KeptFile

_SYMBOL_SUFFIX = ".kicad_sym"
_FOOTPRINT_SUFFIX = ".kicad_mod"
_PRETTY_SUFFIX = ".pretty"
_NAMES_SHOWN = 3

# -- the sentences a window shows (UI-SPEC sections 4b, 8 and 10) -----------------------------------------

PLACED_PARTS_TEXT = "Parts already placed from this library in your KiCad projects will show a missing symbol."
BACKUP_NOTE = "The files are copied to a backup folder first."
# The app knows whether the part is in the last commit, so each case has its own sentence (plan 22-19)
COMMITTED_NOTE = (
    "The files are copied to a backup folder first. After you commit the delete, Git > History... can undo it."
)
# the same where the undo cannot be used (it needs a newer Git than a commit does)
COMMITTED_NO_UNDO_NOTE = "The files are copied to a backup folder first, and Git history keeps this part too."
NOT_COMMITTED_NOTE = "This part is not committed yet, so only the backup keeps it."
NOT_COMMITTED_LOG = (
    "Not committed yet: the deleted part stays as an uncommitted change in Custom. "
    "Use Git > Commit Changes... to commit it."
)
STATUS_DELETING = "Deleting {part}..."


def lead_text(part: str, library: str) -> str:
    return f"Delete {sanitize_line(part)} from {sanitize_line(library)}?"


def last_part_text(library: str) -> str:
    """The consequence line of a library's last part, in the question."""
    return (
        f"This is the last part of {sanitize_line(library)}, so the library file is deleted too. "
        "The next Generate Tables removes its row from the library lists of your KiCad project."
    )


def not_in_text(part: str, library: str) -> str:
    return f"{sanitize_line(part)} is no longer in {sanitize_line(library)}. Rescan the libraries, then try again."


def base_of_text(part: str, names: tuple[str, ...], action: str = "deleted") -> str:
    """Other parts are built on this one; action is `deleted` here and `replaced` for Replace Part."""
    return (
        f"{sanitize_line(part)} is the base of {counts.names([sanitize_line(n) for n in names], _NAMES_SHOWN)}, "
        f"so it cannot be {action} on its own. Delete those parts first, or keep it."
    )


def not_own_text(file: str) -> str:
    return f"{sanitize_line(file)} is not one of your own libraries in Custom, so a part cannot be deleted from it here. Select a part of one of your own libraries in Custom instead."


def link_text(file: str) -> str:
    return f"{sanitize_line(file)} is reached through a link, so it cannot be deleted from here. Nothing was changed. Replace the link with the real file, then try again."


def unreadable_text(part: str, library: str) -> str:
    return (
        f"{sanitize_line(library)} could not be read, so {sanitize_line(part)} cannot be deleted. "
        "Nothing was changed. Rescan the libraries, then try again."
    )


def repeated_text(part: str, library: str) -> str:
    return (
        f"{sanitize_line(library)} holds {sanitize_line(part)} more than once, so it cannot be deleted from here. "
        "Repair the library, then try again."
    )


def changed_text(file: str) -> str:
    return f"{sanitize_line(file)} changed since you were asked. Nothing was changed. Rescan the libraries, then try again."


def kept_text(item: KeptFile, repo_root: Path) -> str:
    """The line of a file that stays: which parts use it, or which library could not be read."""
    if item.users:
        what = f"The footprint {item.name}" if item.kind == "footprint" else f"The 3D model {item.name}"
        verb = "uses" if len(item.users) == 1 else "use"
        return f"{what} stays: {counts.names(list(item.users), _NAMES_SHOWN)} also {verb} it."
    return (
        f"{_shown(repo_root, item.path)} stays: {counts.names(list(item.unread), _NAMES_SHOWN)} "
        "could not be read, so a part in it may use it."
    )


def deleted_banner(part: str, library: str) -> str:
    return f"Deleted {sanitize_line(part)} from {sanitize_line(library)}"


def deleted_summary(deleted: int, kept: int, backup: Path | str) -> str:
    return f"{counts.plural(deleted, 'file')} deleted, {kept} kept for other parts. Backup: {backup}"


def library_status_text(plan: "DeletePlan") -> str:
    """The status row of the Part Deleted window: the library is gone, or says how many parts it holds."""
    library = sanitize_line(plan.library)
    if plan.last_part:
        return (
            f"{library} was deleted because this was its last part. "
            "Press Generate Tables to remove it from the library lists of your KiCad project."
        )
    return f"{library} now holds {counts.plural(plan.remaining, 'part')}."


def left_changed(kept: tuple[str, ...], *, failed: bool) -> str:
    """The end of `{part} could not be ...` when files are not as they were: what could not be put back, what was kept."""
    text = ", and some files could not be put back." if failed or not kept else "."
    if kept:
        text += f" Another program changed {counts.names(list(kept), _NAMES_SHOWN)} meanwhile, so that version was kept"
        text += "." if failed else "; every other file is back as it was."
    return text


def not_restored_text(
    part: str, library: str, folder: Path | str = "", kept: tuple[str, ...] = (), *, failed: bool = True
) -> str:
    """A delete that failed and left a file other than it was: it must not say nothing was changed (22-REVIEW WR-02).

    kept names the files another program changed while the delete ran (their version stays); failed says that some
    file could not be put back at all.
    """
    return (
        f"{sanitize_line(part)} could not be deleted{left_changed(kept, failed=failed)} "
        f"Check {sanitize_line(library)} before you go on."
        + (f" The original files are in {sanitize_line(str(folder))}." if folder else "")
    )


def delete_failed_text(plan: "DeletePlan", reason: str) -> str:
    return (
        f"{sanitize_line(plan.part)} could not be deleted: {sanitize_line(reason)}. Nothing was changed. "
        "Close any program that has these files open, then try Delete Part again."
    )


# -- the plan ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class DeleteRow:
    """One line of `What will be deleted`: what it is, where it is (relative to the library folder) and its path."""

    what: str
    where: str
    path: Path


@dataclass(frozen=True)
class DeletePlan:
    """Everything a delete will do, decided before anything is written.

    library is the library file's stem and rel_path its path relative to Custom (posix, as the disk spells it).
    ops are the operations for applier.run_ops. kept names the footprint and 3D models that stay and why.
    footprint is `Library:Name` when the footprint goes, else ""; model is the first 3D model file that goes
    (models holds all of them), else "". uncommitted is True when the part is not in the last commit (or Git
    cannot say), so only the backup keeps it. never_committed is True only when Git says that the last commit's copy
    of the library holds no part of this name: the library file then has nothing about this part to commit.
    """

    layout: RepoLayout
    library: str
    rel_path: str
    part: str
    ops: tuple[FileOp, ...]
    rows: tuple[DeleteRow, ...]
    kept: tuple[KeptFile, ...]
    last_part: bool
    remaining: int
    uncommitted: bool
    footprint: str
    model: str
    library_path: Path
    remaining_names: tuple[str, ...] = ()
    models: tuple[str, ...] = ()
    never_committed: bool = False

    @property
    def library_data(self) -> bytes | None:
        """The bytes the library file will hold; None when the file itself is deleted."""
        op = next(op for op in self.ops if op.path == self.library_path)
        return op.data


@dataclass(frozen=True)
class DeleteResult:
    ok: bool
    plan: DeletePlan
    removed: tuple[Path, ...] = ()
    issues: tuple[Issue, ...] = ()
    backup_dir: Path | None = None
    written: tuple[Path, ...] = ()


def _shown(repo_root: Path, path: Path) -> str:
    """A path as a window shows it: relative to the library folder, in posix form."""
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return path.as_posix()


def _refuse(code: str, text: str, severity: Severity = Severity.WARNING) -> Issue:
    return Issue(severity, code, text)


def is_link(path: Path) -> bool:
    is_junction = getattr(os.path, "isjunction", lambda p: False)
    try:
        return path.is_symlink() or is_junction(path)
    except OSError:
        return True


def _listing(folder: Path) -> list[str] | None:
    try:
        return os.listdir(folder)
    except OSError:
        return None


def find_entry(folder: Path, name: str) -> Path | None:
    """The entry of folder called name: the exact spelling first, else letter case ignored.

    None when it is absent, when two entries differ only by case and none is exact, or when the folder cannot be
    listed. The name comes from a link or a part and is only ever compared with what the folder lists.
    """
    names = _listing(folder)
    if names is None:
        return None
    if name in names:
        return folder / name
    folded = [entry for entry in names if entry.casefold() == name.casefold()]
    return folder / folded[0] if len(folded) == 1 else None


def read_capped(path: Path) -> bytes | None:
    """The bytes of a file; None when it cannot be read or is over the size cap."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_KICAD_TEXT_BYTES + 1)
    except (OSError, MemoryError):
        return None
    return None if len(data) > MAX_KICAD_TEXT_BYTES else data


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _locate_library(layout: RepoLayout, rel_path: str, part: str) -> tuple[Path, str] | Issue:
    """The library file below Custom/Symbols as the disk spells it, and its path relative to Custom."""
    rel = rel_path.replace("\\", "/")
    parts = rel.split("/")
    name = parts[-1]
    if (
        not rel
        or rel.startswith("/")
        or ".." in parts
        or "" in parts
        or ":" in parts[0]
        or len(parts) < 2
        or parts[0].casefold() != layout.symbols_dir.name.casefold()
        or not name.casefold().endswith(_SYMBOL_SUFFIX)
    ):
        return _refuse("delete.not_own", not_own_text(name or rel_path))
    current = layout.custom_dir
    for piece in parts:
        found = find_entry(current, piece)
        if found is None:
            return _refuse("delete.not_found", not_in_text(part, name[: -len(_SYMBOL_SUFFIX)]))
        current = found
    if is_link(current) or applier.link_on_path(current, layout.custom_dir) or not current.is_file():
        return _refuse("delete.link", link_text(name))
    return current, current.relative_to(layout.custom_dir).as_posix()


def footprint_file(layout: RepoLayout, link: str) -> tuple[Path, str, str] | Issue | None:
    """The footprint file a Footprint link names inside Custom/Footprints, with its library and name; None when there is none.

    Only a `.pretty` folder directly in Custom/Footprints is looked at, and the file only in its exact listing.
    A link to one of KiCad's own footprints finds nothing here, so it is never in the rows.
    """
    library, colon, name = link.partition(":")
    if not colon or not library or not name:
        return None
    pretty = find_entry(layout.footprints_dir, library + _PRETTY_SUFFIX)
    if pretty is None or not pretty.is_dir():
        return None
    found = find_entry(pretty, name + _FOOTPRINT_SUFFIX)
    if found is None or not found.is_file():
        return None
    if is_link(pretty) or is_link(found) or is_link(layout.footprints_dir):
        return _refuse("delete.link", link_text(found.name))
    return found, library, name


def model_files(layout: RepoLayout, footprint: Path) -> tuple[list[Path], bool] | Issue:
    """The 3D model files in Custom/3DModels that the footprint links, and whether the footprint could be read.

    Only a link of the form ${CUSTOM_3DMODEL_DIR}/<file name> is followed, and the file is found in the exact listing
    of the folder; any other path (KiCad's own models, a project path, a sub folder) is left alone.
    """
    data = read_capped(footprint)
    loaded = kicad_files.parse_bytes(data, footprint.name, max_nodes=MAX_KICAD_TEXT_NODES) if data is not None else None
    ref = kicad_files.footprint_name(loaded.root) if isinstance(loaded, kicad_files.LoadedFile) else None
    if ref is None:
        return [], False
    prefix = (MODEL_DIR_VAR + "/").casefold()
    found: list[Path] = []
    for model in kicad_files.find_models(ref.node):
        text = model.path.replace("\\", "/")
        if not text.casefold().startswith(prefix):
            continue
        wanted = text[len(prefix):]
        if not wanted or "/" in wanted:
            continue
        path = find_entry(layout.models_dir, wanted)
        if path is None or not path.is_file():
            continue
        if is_link(path) or is_link(layout.models_dir):
            return _refuse("delete.link", link_text(path.name))
        if path not in found:
            found.append(path)
    return found, True


def _own_repository(ctx: GitContext | None, layout: RepoLayout) -> bool:
    """True when Custom is the top folder of a git repository."""
    if ctx is None:
        return False
    top = gitops.show_toplevel(ctx, layout.custom_dir)
    try:
        return top is not None and top.resolve() == layout.custom_dir.resolve()
    except OSError:
        return False


def is_never_committed(ctx: GitContext | None, layout: RepoLayout, rel: str, part: str, remaining=()) -> bool:
    """True when Git says the last commit holds nothing of this part in this library; False when it does or Git cannot say.

    The last commit may hold the part under another name (renamed in KiCad since): then a part of the committed library is
    missing among the `remaining` ones, and the library file belongs in the commit (22-REVIEW-2 WR-05).
    """
    if not _own_repository(ctx, layout):
        return False
    held = gitops.head_paths(ctx, layout.custom_dir)
    if isinstance(held, Issue):
        return False
    spelled = next((path for path in held if path.casefold() == rel.casefold()), None)
    if spelled is None:
        return True
    data = gitops.head_blob(ctx, layout.custom_dir, spelled)
    loaded = kicad_files.parse_bytes(data, rel, max_nodes=MAX_KICAD_TEXT_NODES) if data is not None else None
    if not isinstance(loaded, kicad_files.LoadedFile):
        return False
    committed = {ref.name for ref in kicad_files.find_symbols(loaded.root)}
    return part not in committed and committed <= set(remaining)


def is_committed(ctx: GitContext | None, layout: RepoLayout, rel: str, part: str, block: str) -> bool:
    """True when the last commit of Custom holds this very part (the same text); False when it does not or Git cannot say."""
    if not _own_repository(ctx, layout):
        return False
    custom = layout.custom_dir
    # every form the committed file can have on disk: the one git would check out (CRLF under autocrlf) and the one
    # it stores (LF, which is what the app writes); the second costs a git process only when the first does not match
    for old in gitops.committed_forms(ctx, custom, rel):
        loaded = kicad_files.parse_bytes(old, rel, max_nodes=MAX_KICAD_TEXT_NODES)
        if isinstance(loaded, Issue):
            continue
        ref = kicad_files.find_symbol(loaded.root, part)
        if ref is not None and kicad_files.block_text(loaded.source.text, ref.node) == block:
            return True
    return False


def git_context(layout: RepoLayout, git: GitContext | None) -> GitContext | None:
    if git is not None:
        return git
    found = gitops.find_git(layout.repo_root)
    return None if isinstance(found, Issue) else GitContext(found)


def _without_part(loaded: kicad_files.LoadedFile, part: str, others: list[kicad_files.SymbolRef]) -> bytes | Issue:
    """The library bytes without the part: one text edit, every other byte kept, BOM and line endings as they were."""
    try:
        text = kicad_files.unit_library_text(loaded, {ref.name for ref in others})
    except (ValueError, IndexError) as e:
        return Issue(Severity.ERROR, "delete.edit_failed", f"{part} could not be removed from the library text ({e})")
    data = fsutil.encode_source(text, loaded.source.bom)
    # What is planned is checked before anything is written: it parses, and every other part is the same text
    again = kicad_files.parse_bytes(data, "library", max_nodes=MAX_KICAD_TEXT_NODES)
    if isinstance(again, Issue):
        return Issue(Severity.ERROR, "delete.edit_failed", f"{part} could not be removed from the library text ({again.text})")
    after = kicad_files.find_symbols(again.root)
    old_blocks = [kicad_files.block_text(loaded.source.text, ref.node) for ref in others]
    new_blocks = [kicad_files.block_text(again.source.text, ref.node) for ref in after]
    if [ref.name for ref in after] != [ref.name for ref in others] or old_blocks != new_blocks:
        return Issue(Severity.ERROR, "delete.edit_failed", f"{part} could not be removed from the library text without changing other parts")
    return data


def plan_delete(layout: RepoLayout, rel_path: str, part: str, *, git: GitContext | None = None) -> DeletePlan | Issue:
    """What deleting `part` from the library file `rel_path` (relative to Custom, under Symbols) will do; reads only.

    A library in a subfolder of Symbols is found by its exact path, so the part of that file is the one deleted and
    never a part of the same name in another file. An Issue is a refusal in plain words with the next step; nothing
    is changed. Git is only asked whether the part is in the last commit; without it the part counts as not committed.
    """
    found = _locate_library(layout, rel_path, part)
    if isinstance(found, Issue):
        return found
    lib_path, rel = found
    library = lib_path.name[: -len(_SYMBOL_SUFFIX)]
    data = read_capped(lib_path)
    loaded = kicad_files.parse_bytes(data, lib_path.name, max_nodes=MAX_KICAD_TEXT_NODES) if data is not None else None
    if data is None or isinstance(loaded, Issue) or loaded is None:
        return _refuse("delete.unreadable", unreadable_text(part, library), Severity.ERROR)
    symbols = kicad_files.find_symbols(loaded.root)
    matching = [ref for ref in symbols if ref.name == part]
    if not matching:
        return _refuse("delete.not_found", not_in_text(part, library))
    if len(matching) > 1:
        return _refuse("delete.repeated", repeated_text(part, library))
    ref = matching[0]
    dependants = tuple(other.name for other in symbols if other is not ref and kicad_files.extends_name(other.node) == part)
    if dependants:
        return _refuse("delete.base", base_of_text(part, dependants))
    others = [other for other in symbols if other is not ref]
    last_part = not others
    base_sha = sha256_of(data)

    new_data: bytes | None = None
    if not last_part:
        edited = _without_part(loaded, part, others)
        if isinstance(edited, Issue):
            return edited
        new_data = edited
    lib_op = (
        FileOp("delete", lib_path, base_sha256=base_sha)
        if new_data is None
        else FileOp("symbol_lib", lib_path, data=new_data, base_sha256=base_sha)
    )
    overrides: dict[Path, bytes | None] = {lib_path: new_data}

    index = {symbol.name: symbol for symbol in symbols}
    link = usage.footprint_of(ref, index)
    located = footprint_file(layout, link) if link else None
    if isinstance(located, Issue):
        return located

    ops = [lib_op]
    rows = [DeleteRow("Symbol", f"{sanitize_line(part)} in {_shown(layout.repo_root, lib_path)}", lib_path)]
    kept: list[KeptFile] = []
    footprint_link = ""
    models_gone: list[str] = []

    if located is not None:
        fp_path, fp_library, fp_name = located
        # asked without a skip: the override already holds the library without the part (usage.users_after)
        fp_users = usage.users_after(layout, [fp_path], overrides)[fp_path]
        fp_goes = not fp_users.in_use
        models = model_files(layout, fp_path)
        if isinstance(models, Issue):
            return models
        model_paths, readable = models
        if fp_goes and not readable:
            # The footprint cannot be read in full, so the models it names are not known: it stays, with them
            fp_goes = False
            fp_users = usage.FileUsers((), (f"the footprint {fp_name}",))
        if fp_goes:
            fp_sha = file_sha256(fp_path)
            if fp_sha is None:
                return _refuse("delete.unreadable", unreadable_text(part, library), Severity.ERROR)
            ops.append(FileOp("delete", fp_path, base_sha256=fp_sha))
            rows.append(DeleteRow("Footprint", _shown(layout.repo_root, fp_path), fp_path))
            footprint_link = f"{fp_library}:{fp_name}"
            overrides[fp_path] = None
        else:
            kept.append(KeptFile("footprint", fp_path.name[: -len(_FOOTPRINT_SUFFIX)], fp_path, fp_users.parts, unread=fp_users.unread))
        if model_paths:
            model_users = usage.users_after(layout, model_paths, overrides)
            for model in model_paths:
                users = model_users[model]
                if users.in_use:
                    kept.append(KeptFile("model", model.name, model, users.parts, unread=users.unread))
                    continue
                model_sha = file_sha256(model)
                if model_sha is None:
                    return _refuse("delete.unreadable", unreadable_text(part, library), Severity.ERROR)
                ops.append(FileOp("delete", model, base_sha256=model_sha))
                rows.append(DeleteRow("3D model", _shown(layout.repo_root, model), model))
                models_gone.append(model.name)
    if last_part:
        # only the path: the sentence under the table says that the library file goes with its last part
        rows.append(DeleteRow("Library file", _shown(layout.repo_root, lib_path), lib_path))

    block = kicad_files.block_text(loaded.source.text, ref.node)
    ctx = git_context(layout, git)
    uncommitted = not is_committed(ctx, layout, rel, part, block)
    return DeletePlan(
        layout=layout,
        library=library,
        rel_path=rel,
        part=part,
        ops=tuple(ops),
        rows=tuple(rows),
        kept=tuple(kept),
        last_part=last_part,
        remaining=len(others),
        uncommitted=uncommitted,
        footprint=footprint_link,
        model=models_gone[0] if models_gone else "",
        library_path=lib_path,
        remaining_names=tuple(other.name for other in others),
        models=tuple(models_gone),
        never_committed=uncommitted and is_never_committed(ctx, layout, rel, part, [other.name for other in others]),
    )


# -- doing it ---------------------------------------------------------------------------------------------


def _recheck(plan: DeletePlan):
    """The question asked again right before the backup folder is made: has a file that is about to go gained a user?

    The state asked about is the one the delete leaves: the library without the part, the deleted files gone. The
    second answer decides: a user, or anything that cannot be read, stops the delete with nothing written.
    """

    def ask() -> Issue | None:
        overrides: dict[Path, bytes | None] = {}
        for op in plan.ops:
            overrides[op.path] = None if op.kind == "delete" else op.data
        files = [op.path for op in plan.ops if op.kind == "delete" and op.path != plan.library_path]
        if not files:
            return None
        found = usage.users_after(plan.layout, files, overrides)
        for path in files:
            users = found[path]
            if users.in_use:
                return Issue(Severity.WARNING, "delete.in_use_now", usage.now_used_text(path.name, users))
        return None

    return ask


def _check_written(plan: DeletePlan):
    """After the writes: the library file holds exactly what was planned and parses with the other parts in order."""

    def check() -> list[Issue]:
        if plan.last_part:
            return []  # run_ops proves the library file is gone
        wanted = plan.library_data
        try:
            now = plan.library_path.read_bytes()
        except OSError as e:
            return [Issue(Severity.ERROR, "delete.verify_failed", f"{plan.library_path.name} could not be read back ({e.strerror or e})")]
        loaded = kicad_files.parse_bytes(now, plan.library_path.name, max_nodes=MAX_KICAD_TEXT_NODES)
        if now != wanted or isinstance(loaded, Issue):
            return [Issue(Severity.ERROR, "delete.verify_failed", f"{plan.library_path.name} does not hold what was planned")]
        names = tuple(ref.name for ref in kicad_files.find_symbols(loaded.root))
        if names != plan.remaining_names:
            return [Issue(Severity.ERROR, "delete.verify_failed", f"{plan.library_path.name} does not hold the parts that should stay")]
        return []

    return check


def apply_delete(plan: DeletePlan, *, backup_root: Path | None = None, progress=None) -> DeleteResult:
    """Carry out the plan as one transaction; a failure puts every file back and says why in plain words.

    The result's first issue is the one to show: a refusal (a file gained a user, a file changed since the question),
    the failure sentence, or the success line. A failure that could not put every file back has the code
    delete.not_restored and names the backup folder: only a failure with every file back says nothing was changed. No KiCad tool is started: the written library is parsed again.
    """
    done = applier.run_ops(
        plan.layout,
        plan.ops,
        library=plan.library,
        backup_root=backup_root,
        progress=progress,
        before_first_write=_recheck(plan),
        check=_check_written(plan),
        unexpected_text="The delete stopped unexpectedly",
        failed_text="The delete failed",
    )
    if not done.ok:
        first = done.issues[0] if done.issues else Issue(Severity.ERROR, "delete.failed", "no reason was given")
        if first.code == "delete.in_use_now":
            return DeleteResult(False, plan, issues=done.issues, backup_dir=done.backup_dir)
        if applier.not_all_back(done.issues):
            # whatever the first problem was, the files are not as they were
            failed = any(issue.code == applier.ROLLBACK_FAILED for issue in done.issues)
            kept = tuple(sanitize_line(path.name) for path in done.kept)
            text = not_restored_text(plan.part, plan.library, done.backup_dir or "", kept, failed=failed)
            lead = Issue(Severity.ERROR, "delete.not_restored", text)
        elif first.code == "install.stale_plan":
            # the applier's sentence starts with the name of the file that changed
            changed = next((op.path.name for op in plan.ops if first.text.startswith(op.path.name)), plan.library_path.name)
            lead = Issue(Severity.WARNING, "delete.stale", changed_text(changed))
        else:
            lead = Issue(Severity.ERROR, "delete.failed", delete_failed_text(plan, first.text))
        return DeleteResult(False, plan, issues=(lead, *done.issues), backup_dir=done.backup_dir)
    issues = [
        Issue(Severity.SUCCESS, "delete.done", deleted_banner(plan.part, plan.library)),
        *done.housekeeping,
        *done.notes,
        *done.warnings,
    ]
    return DeleteResult(
        True, plan, removed=done.removed, issues=tuple(issues), backup_dir=done.backup_dir, written=done.touched
    )


# -- the commit ---------------------------------------------------------------------------------------------


def delete_message(plan: DeletePlan, without: frozenset[str] = frozenset()) -> str:
    """The proposed commit message (UI-SPEC section 8): the subject, then what went.

    without holds the deleted paths (relative to Custom) that the commit does not remove because Git never had them.
    """
    part, library = sanitize_line(plan.part), sanitize_line(plan.library)
    left_out = {rel.casefold() for rel in without}
    # the names of the files the commit removes: a footprint and a 3D model never share one, so the name is enough
    gone = [op.path for op in plan.ops if op.kind == "delete"]
    names = {path.name for path in gone if path.relative_to(plan.layout.custom_dir).as_posix().casefold() not in left_out}
    body = [f"Symbol: {part}"]
    if plan.footprint and any(name.casefold().endswith(_FOOTPRINT_SUFFIX) for name in names):
        body.append(f"Footprint: {sanitize_line(plan.footprint)}")
    models = [sanitize_line(name) for name in plan.models if name in names]
    if models:
        body.append(f"3D model: {', '.join(models)}")
    if plan.last_part and plan.library_path.name in names:
        body.append(f"Library: {library} (deleted)")
    return f"Remove {part} from {library}\n\n" + "\n".join(body)


def delete_commit_plan(result: DeleteResult, *, today: date | None = None) -> CommitPlan:
    """The files the delete changed, as the commit step takes them: the library file changed (or deleted when it was the
    last part) and every other deleted file marked deleted, with the message of the contract (D-16).

    A part the last commit never held, under no name (never_committed), leaves the library file out: what still differs in it is another
    part's change, which Git > Commit Changes... commits under its own name. The commit step then takes out the files
    Git never had, so a part that was never committed leaves nothing to commit (22-REVIEW WR-01)."""
    plan = result.plan
    layout = plan.layout
    removed = set(result.removed)
    files: list[CommitFile] = []
    left_out: list[str] = []
    for op in plan.ops:
        rel = op.path.relative_to(layout.custom_dir).as_posix()
        display = f"{layout.custom_dir.name}/{rel}"
        if plan.never_committed and op.path == plan.library_path:
            left_out.append(rel)
            continue
        if op.kind == "delete":
            if op.path in removed:
                files.append(CommitFile(rel, display, op.path, kind_of(rel), "", op.base_sha256, deleted=True))
        elif op.data is not None and op.path in result.written:
            files.append(CommitFile(rel, display, op.path, "symbol_lib", sha256_of(op.data), op.base_sha256, installed=op.data))
    files.sort(key=lambda f: (f.display.casefold(), f.display))
    return CommitPlan(
        repo_root=layout.repo_root,
        custom_dir=layout.custom_dir,
        custom_rel=layout.custom_dir.name,
        files=tuple(files),
        library=plan.library,
        new_library=False,
        symbol=plan.part,
        footprint=plan.footprint or None,
        model=plan.model or None,
        vendor=layout.custom_dir.name,
        package=None,
        date=(today or date.today()).isoformat(),
        overwrite=False,
        backup_dir=result.backup_dir,
        issues=(),
        message=delete_message(plan),
        never_committed=tuple(left_out),
        message_without=partial(delete_message, plan),
    )
