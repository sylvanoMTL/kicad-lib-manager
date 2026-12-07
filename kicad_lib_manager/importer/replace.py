"""Replace one installed part without Qt (Phase 22, PART-01; D-09 to D-11, D-16).

build_replace_plan turns a package for a part that the target library already holds into one InstallPlan that
changes the symbol, the footprint and the 3D model, writes new files beside the ones other parts use, and deletes
the old files nobody uses any more. It does not change how build_plan decides: it plans once, derives the
resolutions of this part's three items from who uses the old files, and plans again until nothing new is open.
apply_plan then carries the plan out as one backed-up transaction (applier.run_ops), after asking once more who
uses every file it deletes or overwrites in place.

Safety rules held here:
- a footprint or 3D model that another part uses is never changed: the new one is written beside it under a free
  name and the new symbol links to the new one;
- anything that cannot be read in full counts as a user (usage.users_after), so the file stays and the new file is
  written beside it;
- a file is overwritten in place or deleted only when this part is its only user, and every such file is in
  InstallPlan.sole_use so the last question of apply_plan sees a user that appeared in another library;
- an item that is another part's (a new footprint name that clashes with a file this part does not use) stays an
  ordinary open conflict;
- names from links and parts are only compared with exact folder listings; no path is built from them.
"""

import dataclasses
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .. import kicad_files
from ..gitops import GitContext
from ..models import Issue, Severity
from . import delete_part, planner, usage
from .candidate import ImportCandidate
from .commit_plan import file_sha256, sanitize_line
from .layout import RepoLayout
from .package import MAX_KICAD_TEXT_NODES
from .plan import FileOp, InstallOptions, InstallPlan, KeptFile, Resolution, ToolContext
from .stems import SHARED_FOOTPRINT_LIBRARY

# The plan is built again while the derived resolutions change what is open (a renamed 3D model changes the footprint's
# text, which can open the footprint's conflict); this many rounds is far more than any real combination needs
_ROUNDS = 4
_PRETTY_SUFFIX = ".pretty"


def unreadable_text(part: str, library: str) -> str:
    return (
        f"{sanitize_line(library)} could not be read, so {sanitize_line(part)} cannot be replaced. "
        "Nothing was changed. Rescan the libraries, then try again."
    )


def repeated_text(part: str, library: str) -> str:
    return (
        f"{sanitize_line(library)} holds {sanitize_line(part)} more than once, so it cannot be replaced from here. "
        "Repair the library, then try again."
    )


def link_text(file: str) -> str:
    return f"{sanitize_line(file)} is reached through a link, so it cannot be replaced from here. Nothing was changed."


@dataclass(frozen=True)
class ReplaceInfo:
    """What a replace does beyond the install plan: the files it removes, the files that stay, and the part's state.

    part is the default name of the replaced symbol and library its library; both are filled even when the part is not
    installed (then removed and kept are empty and the plan is a plain import). removed holds the files the plan deletes
    (the same paths as its delete operations, in that order, footprints first). kept names the footprints and 3D models
    that stay because another part uses them or because a library could not be read; new_name is the file the replace
    writes beside the old one, or "" when it writes none. uncommitted is True when the installed part is not in the last
    commit (or Git cannot say), so after the replace only the backup keeps the old version.
    """

    part: str
    library: str
    removed: tuple[Path, ...] = ()
    kept: tuple[KeptFile, ...] = ()
    uncommitted: bool = False


@dataclass(frozen=True)
class ReplacePlan:
    """The install plan of a replace and what the window needs to say about it."""

    plan: InstallPlan
    info: ReplaceInfo


@dataclass(frozen=True)
class _Old:
    """What the library and Custom hold about the installed part, read from the disk."""

    block: str
    dependants: tuple[str, ...]
    repeated: bool
    footprint: Path | None  # the old footprint file inside Custom/Footprints; None when the part links none of Custom's
    footprint_library: str
    footprint_name: str
    models: tuple[Path, ...]  # the 3D model files in Custom/3DModels that the old footprint links
    readable: bool  # False when the old footprint could not be read, so its models are not known


def _refusal(code: str, text: str) -> Issue:
    return Issue(Severity.ERROR, code, text)


def _read_old(layout: RepoLayout, library_path: Path, part: str) -> _Old | Issue:
    """The installed part as the library holds it, with its footprint and 3D models; an ERROR Issue when it cannot be read."""
    library = library_path.name.rsplit(".", 1)[0]
    data = delete_part.read_capped(library_path)
    loaded = kicad_files.parse_bytes(data, library_path.name, max_nodes=MAX_KICAD_TEXT_NODES) if data is not None else None
    if not isinstance(loaded, kicad_files.LoadedFile):
        return _refusal("replace.unreadable", unreadable_text(part, library))
    symbols = kicad_files.find_symbols(loaded.root)
    matching = [ref for ref in symbols if ref.name == part]
    if not matching:
        return _refusal("replace.unreadable", unreadable_text(part, library))
    ref = matching[0]
    dependants = tuple(other.name for other in symbols if other is not ref and kicad_files.extends_name(other.node) == part)
    link = usage.footprint_of(ref, {symbol.name: symbol for symbol in symbols})
    located = delete_part.footprint_file(layout, link) if link else None
    if isinstance(located, Issue):
        return _refusal("replace.link", link_text(link))
    block = kicad_files.block_text(loaded.source.text, ref.node)
    if located is None:
        return _Old(block, dependants, len(matching) > 1, None, "", "", (), True)
    footprint, footprint_library, footprint_name = located
    models = delete_part.model_files(layout, footprint)
    if isinstance(models, Issue):
        return _refusal("replace.link", link_text(footprint.name))
    paths, readable = models
    return _Old(block, dependants, len(matching) > 1, footprint, footprint_library, footprint_name, tuple(paths), readable)


def _in_shared_library(old: _Old) -> bool:
    return old.footprint is not None and old.footprint.parent.name.casefold() == (SHARED_FOOTPRINT_LIBRARY + _PRETTY_SUFFIX).casefold()


def _derive(
    plan: InstallPlan, old: _Old, library: str, part: str, layout: RepoLayout, skip: tuple[str, str]
) -> tuple[dict[str, Resolution], dict[str, str]]:
    """The resolutions of this part's own open items (D-09, D-10) and the kind of each (symbol, footprint, model).

    The symbol is overwritten. A footprint or 3D model that this part already uses is overwritten in place when no
    other part uses it (usage.users_after in_use is False, so an unreadable library counts as a user) and renamed to
    the planner's own free name otherwise. An item that this part does not use, a clash with another part's file, is
    left out: it stays an ordinary conflict.
    """
    wanted: dict[str, Resolution] = {}
    kinds: dict[str, str] = {}
    model_names = {path.name.casefold(): path for path in old.models}
    for conflict in plan.conflicts:
        if conflict.kind == "symbol" and conflict.key == f"symbol:{library}:{part}":
            wanted[conflict.key], kinds[conflict.key] = Resolution("overwrite"), "symbol"
            continue
        target: Path | None = None
        if conflict.kind == "footprint" and old.footprint is not None and _in_shared_library(old):
            if conflict.name.casefold() == old.footprint_name.casefold():
                target = old.footprint
        elif conflict.kind == "model":
            target = model_names.get(conflict.name.casefold())
        if target is None:
            continue
        users = usage.users_after(layout, [target], {}, skip=skip)[target]
        wanted[conflict.key] = Resolution("rename") if users.in_use else Resolution("overwrite")
        kinds[conflict.key] = conflict.kind
    return wanted, kinds


def _settle(
    plan: InstallPlan, old: _Old, layout: RepoLayout, skip: tuple[str, str]
) -> tuple[list[FileOp], list[KeptFile]] | Issue:
    """The old files the replace leaves behind: a delete operation for each that no part uses after it, a KeptFile for the rest.

    The state asked about is the one the replace leaves: the planned symbol library and footprint bytes in place, the
    footprint deletion decided first so a 3D model only that footprint linked is judged without it. The old part is
    the skip, so its own footprint is no user of its model. A file whose users could not all be read stays (D-11).
    """
    overrides: dict[Path, bytes | None] = {}
    for op in plan.ops:
        if op.kind in ("symbol_lib", "footprint") and op.data is not None:
            overrides[op.path] = op.data
    new_footprint = next((op for op in plan.ops if op.kind == "footprint" and op.base_sha256 is None), None)
    new_model = next((op for op in plan.ops if op.kind == "model" and op.base_sha256 is None), None)
    footprint_added = (plan.linked_footprint or "") if new_footprint is not None else ""
    model_added = (plan.model_file or "") if new_model is not None else ""
    deletes: list[FileOp] = []
    kept: list[KeptFile] = []

    def decide(kind: str, name: str, path: Path, added: str, readable: bool = True) -> Issue | None:
        users = usage.users_after(layout, [path], overrides, skip=skip)[path]
        if not users.in_use and not readable:
            users = usage.FileUsers((), (f"the footprint {name}",))
        if users.in_use:
            kept.append(KeptFile(kind, name, path, users.parts, new_name=added, unread=users.unread))
            return None
        sha = file_sha256(path)
        if sha is None:
            return _refusal("replace.unreadable", unreadable_text(plan.symbol_name, plan.library))
        deletes.append(FileOp("delete", path, base_sha256=sha))
        overrides[path] = None
        return None

    old_link = f"{old.footprint_library}:{old.footprint_name}".casefold()
    if old.footprint is not None and (plan.footprint_link or "").casefold() != old_link:
        problem = decide("footprint", old.footprint_name, old.footprint, footprint_added, old.readable)
        if problem is not None:
            return problem
    for model in old.models:
        if plan.model_file and model.name.casefold() == plan.model_file.casefold():
            continue  # the same file: it is overwritten in place or reused, never left behind
        problem = decide("model", model.name, model, model_added)
        if problem is not None:
            return problem
    return deletes, kept


def _refused(plan: InstallPlan, issue: Issue, skip: tuple[str, str]) -> InstallPlan:
    """The plan blocked by one more ERROR, with no operation left to apply."""
    return dataclasses.replace(plan, ops=(), issues=(*plan.issues, issue), replace_skip=skip)


def build_replace_plan(
    candidate: ImportCandidate,
    options: InstallOptions,
    layout: RepoLayout,
    tools: ToolContext = ToolContext(),
    *,
    package_issues: Sequence[Issue] = (),
    build: Callable[..., InstallPlan] = planner.build_plan,
    git: GitContext | None = None,
    progress: Callable | None = None,
) -> ReplacePlan:
    """Plan replacing the part the package holds in options.library; reads the disk, writes nothing.

    The arguments before `build` are build_plan's. With a part that the library does not hold the result is
    build_plan's own plan and an empty ReplaceInfo: a replace is only ever asked for an installed part. For an
    installed one the plan changes the symbol, the footprint and the 3D model, writes a new file beside one another
    part uses (named by the importer's rename rule, `<footprint>_<MPN>` or the next free number, and the next free
    name for a 3D model), and carries a delete operation for every old footprint and 3D model that no part uses
    after the replace (D-11). The plan is refused (blocked, no operations) when other parts are built on the part
    (`extends`). git, a GitContext, is only asked whether the installed part is in the last commit.
    """
    library = options.library

    def make(resolutions: dict[str, Resolution]) -> InstallPlan:
        return build(
            candidate,
            dataclasses.replace(options, resolutions=resolutions),
            layout,
            tools,
            package_issues=package_issues,
            progress=progress,
        )

    resolutions = dict(options.resolutions)
    plan = make(resolutions)
    part = planner.default_symbol_name(candidate, options) or ""
    if not part or part not in plan.installed_symbols:
        return ReplacePlan(plan, ReplaceInfo(part, library))

    skip = (library, part)
    old = _read_old(layout, plan.symbol_lib_path, part)
    if isinstance(old, Issue):
        return ReplacePlan(_refused(plan, old, skip), ReplaceInfo(part, library))
    rel = plan.symbol_lib_path.relative_to(layout.custom_dir).as_posix()
    uncommitted = not delete_part.is_committed(delete_part.git_context(layout, git), layout, rel, part, old.block)
    if old.repeated:
        return ReplacePlan(_refused(plan, _refusal("replace.repeated", repeated_text(part, library)), skip), ReplaceInfo(part, library, uncommitted=uncommitted))
    if old.dependants:
        text = delete_part.base_of_text(part, old.dependants, "replaced")
        return ReplacePlan(_refused(plan, _refusal("replace.base", text), skip), ReplaceInfo(part, library, uncommitted=uncommitted))

    own: dict[str, str] = {}
    for _ in range(_ROUNDS):
        wanted, kinds = _derive(plan, old, library, part, layout, skip)
        own.update(kinds)
        changed = {key: res for key, res in wanted.items() if resolutions.get(key) != res}
        if not changed:
            break
        resolutions.update(changed)
        plan = make(resolutions)

    if plan.blocked:
        # An item that is another part's is still open, or the package is refused: nothing is decided about old files yet
        return ReplacePlan(dataclasses.replace(plan, replace_skip=skip), ReplaceInfo(part, library, uncommitted=uncommitted))
    settled = _settle(plan, old, layout, skip)
    if isinstance(settled, Issue):
        return ReplacePlan(_refused(plan, settled, skip), ReplaceInfo(part, library, uncommitted=uncommitted))
    deletes, kept = settled
    in_place = {own[key] for key, res in resolutions.items() if key in own and res.action == "overwrite"} - {"symbol"}
    # Footprints first, then 3D models, then the deletions: the refusal names the first file that gained a user
    sole = [op.path for kind in ("footprint", "model") for op in plan.ops if op.kind == kind and kind in in_place and op.base_sha256 is not None]
    sole.extend(op.path for op in deletes)
    final = dataclasses.replace(plan, ops=(*plan.ops, *deletes), sole_use=tuple(sole), replace_skip=skip)
    info = ReplaceInfo(part, library, removed=tuple(op.path for op in deletes), kept=tuple(kept), uncommitted=uncommitted)
    return ReplacePlan(final, info)
