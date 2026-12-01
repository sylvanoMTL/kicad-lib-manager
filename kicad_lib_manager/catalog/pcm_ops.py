"""Install a library of KiCad's add-on list the KiCad way: plan, stage, apply (Phase 17, D-38, D-43, D-46, D-47).

plan_install checks what can be checked without writing; stage_install fetches the package zip and unpacks its
library folders into a staging tree inside KiCad's add-on folder; apply_install moves them into place and
records the package in KiCad's installed_packages.json, last, so KiCad never finds a folder with no record.
No library-table row is written: KiCad adds its rows itself the next time it starts (D-46). A write in KiCad's
folders is refused while KiCad runs and when the app cannot tell whether it runs (D-43), at the plan and again at
the start of every apply. Qt-free; Issues, never exceptions; no process is started here.
"""

import functools
import json
import math
import os
import secrets
import shutil
import time
from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass
from pathlib import Path

from .. import fsutil, kicad_process
from ..models import Issue, Severity
from . import kicad_pcm, pcm_download, pcm_zip

# No process name: the owner reads "KiCad is open" (finding 10b); _kicad_state still returns the names for the log
KICAD_RUNNING_TEXT = (
    "KiCad is open. Close KiCad, then try again: it keeps its own list of installed add-ons and would undo this change."
)
KICAD_UNKNOWN_TEXT = (
    "The app could not check whether KiCad is open, so it changes nothing in KiCad's folders. "
    "Close KiCad if it is open, then try again."
)
NOT_LIBRARY_TEXT = "This package is not a library, so the catalog leaves it to KiCad's Plugin and Content Manager."
INSTALLED_TEXT = "{name} is already installed in KiCad."
FOLDER_EXISTS_TEXT = (
    "KiCad's add-on folder already has a folder for {name}, but KiCad has no record of it. "
    "Open KiCad's Plugin and Content Manager first, or delete the folder {folder}."
)
NOT_INSTALLED_TEXT = "{name} is not installed in KiCad, so there is nothing to {action}."
PRESENT_TEXT = "The folders of {name} are still in KiCad's add-on folder, so there is nothing to reinstall."
RECORD_CHANGED_TEXT = (
    "KiCad's record of {name} changed since the preview, so nothing was changed. Look at it again, then try again."
)
ADDED_TEXT = "Added {name} {version} to KiCad's add-on folder. {tail}"
REINSTALLED_TEXT = "Reinstalled {name} {version} in KiCad's add-on folder. {tail}"
UNDO_ADD_TEXT = (
    "Then these folders of {name} could not be taken back out of KiCad's add-on folder: {folders}. "
    "KiCad has no record of them. Close anything that uses them, delete them, then add {name} again."
)
UNDO_UPDATE_TEXT = (
    "Then the installed version of {name} could not all be put back: {folders} could not be moved back. "
    "The old version's folders that are not back in place are kept in {kept} (each old-<kind> folder belongs in "
    "{third}/<kind>/{folder_id}), and the app does not delete that folder. Close anything that uses these files, "
    "then move them back by hand, or reinstall {name}."
)
KEPT_TEXT = (
    "{folder} keeps part of an installed version that could not be put back, so the app leaves it alone. "
    "Move its old-<kind> folders back by hand, then delete it."
)
KEPT_MARKER = "KEPT-BY-THE-APP.txt"  # in a staged folder: clean_staging and discard leave it alone (WR-04)
AUTO_ADD_TEXT = "KiCad adds its libraries to its library lists the next time it starts."
NO_AUTO_ADD_TEXT = "Your KiCad setting leaves add-on libraries out of its library lists, so add them there yourself."

_MB = 1024 * 1024
_SPACE_FLOOR_MB = 500  # the smallest safety margin, as the git side keeps (ops.SPACE_FLOOR_MB)
_SPACE_MARGIN_PERCENT = 25  # the margin is the larger of the floor and this share of the space needed
_RENAME_TRIES = 10
_RENAME_DELAY = 0.1
DOWNLOAD_STEP = "download"  # the step name stage_install reports while the zip arrives
CHECK_STEP = "check"  # and while the zip is checked and unpacked


def _kicad_state(running: Callable[[], list[str] | None]) -> tuple[Issue | None, tuple[str, ...]]:
    """Ask once: the Issue that stops a write (None when KiCad is closed) and the names of the processes found."""
    names = running()
    if names is None:
        return Issue(Severity.ERROR, "catalog.kicad_unknown", KICAD_UNKNOWN_TEXT), ()
    if names:
        found = tuple(names)
        return Issue(Severity.ERROR, "catalog.kicad_running", KICAD_RUNNING_TEXT), found
    return None, ()


def closed_check(running: Callable[[], list[str] | None]) -> Issue | None:
    """The refusal for a write while KiCad runs, or while the app cannot tell (a check that failed is never "closed")."""
    return _kicad_state(running)[0]


@dataclass(frozen=True)
class InstallPlan:
    """What an install will do, checked but not written. refusals empty means it may go on.

    setup is None only when KiCad's settings were not found (then refusals holds that Issue).
    """

    identifier: str
    folder_id: str
    name: str
    package_json: str
    version: str
    version_status: str
    download_url: str
    download_sha256: str
    download_size: int
    install_size: int
    setup: kicad_pcm.KicadSetup | None
    refusals: tuple[Issue, ...]
    kicad_open: tuple[str, ...]
    reinstall: bool = False


@dataclass(frozen=True)
class Staged:
    """A checked package waiting in the staging folder for apply_install."""

    plan: InstallPlan
    folder: Path
    tree: Path
    kinds: tuple[str, ...]
    symbol_names: tuple[str, ...]  # library stems (file and .pretty folder names); KiCad's names are in names
    footprint_names: tuple[str, ...]
    warnings: tuple[Issue, ...]
    names: kicad_pcm.NamesPreview | None = None  # KiCad's names, the names taken in its tables, the clashes (D-39, CAT-08)
    left_out: tuple[str, ...] = ()  # the package's other top-level entries, never unpacked (KiCad does not read them)


# ── Space ────────────────────────────────────────────────────────────

def _format_mb(mb: int) -> str:
    if mb < 1000:
        return f"{mb} MB"
    text = f"{mb / 1000:.1f}".rstrip("0").rstrip(".")
    return f"{text} GB"


def _drive(folder: Path) -> str:
    return Path(folder).resolve().anchor.rstrip("\\/") or "/"


def _free_mb(free_space: Callable, folder: Path) -> int | None:
    """Free space in whole MB where folder is, or its nearest existing parent; None when the system cannot say."""
    probe = Path(folder)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        return int(free_space(probe).free) // _MB
    except (OSError, ValueError, AttributeError):
        return None


def _margin_mb(needs_mb: int) -> int:
    return max(_SPACE_FLOOR_MB, math.ceil(needs_mb * _SPACE_MARGIN_PERCENT / 100))


def _no_space(folder: Path, name: str, needs_mb: int, margin_mb: int, free_mb: int) -> Issue:
    drive = _drive(folder)
    return Issue(
        Severity.ERROR,
        "catalog.no_space",
        f"There is not enough free space on {drive} for {name}. It needs about {_format_mb(needs_mb)} plus a "
        f"safety margin of {_format_mb(margin_mb)}, and {drive} has {_format_mb(free_mb)} free. "
        "Free some space, then try again.",
    )


def _space_refusal(third_party: Path, name: str, version: kicad_pcm.PackageVersion, free_space: Callable) -> Issue | None:
    """The download, the unpacked copy and the set-aside old copy must fit on the add-on folder's drive, plus a margin."""
    needs_mb = math.ceil(((version.download_size or 0) + 2 * (version.install_size or 0)) / _MB)
    margin = _margin_mb(needs_mb)
    free = _free_mb(free_space, third_party)
    if free is not None and free < needs_mb + margin:
        return _no_space(third_party, name, needs_mb, margin, free)
    return None


# ── Checks ───────────────────────────────────────────────────────────

def _refuse(code: str, text: str) -> Issue:
    return Issue(Severity.ERROR, code, text)


def _record(installed: kicad_pcm.InstalledFile, identifier: str) -> kicad_pcm.InstalledPackage | None:
    return next((item for item in installed.packages if item.identifier == identifier), None)


def _raw_entry(installed: kicad_pcm.InstalledFile, identifier: str) -> dict | None:
    return next((raw for raw in installed.data["packages"] if raw["package"]["identifier"] == identifier), None)


def _package_folder(third_party: Path, folder_id: str) -> Path | None:
    """The first folder of this package in any of KiCad's eight folders, its name compared without letter case."""
    wanted = folder_id.casefold()
    for kind in kicad_pcm.KINDS:
        try:
            children = list((Path(third_party) / kind).iterdir())
        except OSError:
            continue
        for child in children:
            if child.name.casefold() == wanted:
                return child
    return None


def _folder_exists(name: str, folder: Path) -> Issue:
    return _refuse("catalog.kicad_folder_exists", FOLDER_EXISTS_TEXT.format(name=name, folder=folder.as_posix()))


def _version_refusal(versions, setup: kicad_pcm.KicadSetup, installed) -> Issue | None:
    """KiCad's rules (D-47): no installable version, or a chosen version without a check value."""
    reason = kicad_pcm.install_reason(versions, setup, installed)
    if not reason:
        return None
    if reason == kicad_pcm.NO_CHECK_TEXT:
        return _refuse("catalog.kicad_no_check", reason)
    return _refuse("catalog.kicad_not_installable", reason)


def _package_refusals(package: dict, identifier: str, name: str) -> list[Issue]:
    refusals: list[Issue] = []
    if str(package.get("type", "")) != "library":
        refusals.append(_refuse("catalog.kicad_not_library", NOT_LIBRARY_TEXT))
    if not kicad_pcm.IDENTIFIER_RE.fullmatch(identifier):
        refusals.append(_refuse("catalog.bad_identifier", f"KiCad's add-on list gives {name} a name this app cannot use as a folder."))
    checked = kicad_pcm.kicad_package(package)
    if isinstance(checked, Issue):
        refusals.append(checked)
    return refusals


def _make_plan(
    package: dict,
    setup: kicad_pcm.KicadSetup | None,
    version: kicad_pcm.PackageVersion | None,
    refusals: list[Issue],
    open_names: tuple[str, ...],
    *,
    reinstall: bool = False,
) -> InstallPlan:
    identifier = str(package.get("identifier", ""))
    return InstallPlan(
        identifier=identifier,
        folder_id=kicad_pcm.folder_id(identifier),
        name=str(package.get("name") or identifier),
        package_json=json.dumps(package, sort_keys=True),
        version=version.version if version is not None else "",
        version_status=version.status if version is not None else "",
        download_url=version.download_url if version is not None else "",
        download_sha256=version.download_sha256 if version is not None else "",
        download_size=(version.download_size or 0) if version is not None else 0,
        install_size=(version.install_size or 0) if version is not None else 0,
        setup=setup,
        refusals=tuple(refusals),
        kicad_open=open_names,
        reinstall=reinstall,
    )


def plan_install(
    setup: kicad_pcm.KicadSetup | Issue,
    package: dict,
    installed: kicad_pcm.InstalledFile | Issue,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
    free_space: Callable = shutil.disk_usage,
    reinstall: bool = False,
) -> InstallPlan:
    """Check an install without writing anything; every reason it cannot go on is in refusals (D-43, D-47).

    The version is KiCad's preferred one (kicad_pcm.preferred_version). Refusals, in this order: KiCad running or
    its state unknown, KiCad's settings or record unreadable, no installable version, no check value, not a
    library, a package already recorded (for reinstall: not recorded, of another repository, or its folders still
    there), a folder of the package with no record, not enough space on the add-on folder's drive.
    """
    identifier = str(package.get("identifier", ""))
    name = str(package.get("name") or identifier)
    refusals: list[Issue] = []
    issue, open_names = _kicad_state(running)
    if issue is not None:
        refusals.append(issue)
    if isinstance(setup, Issue):
        refusals.append(setup)
        refusals.extend(_package_refusals(package, identifier, name))
        return _make_plan(package, None, None, refusals, open_names, reinstall=reinstall)
    versions = kicad_pcm.parse_versions(package.get("versions"))
    version = kicad_pcm.preferred_version(versions, (setup.version[0], setup.version[1], 0), setup.platform)
    if isinstance(installed, Issue):
        refusals.append(installed)
    else:
        found = _version_refusal(versions, setup, installed)
        if found is not None:
            refusals.append(found)
    refusals.extend(_package_refusals(package, identifier, name))
    if not isinstance(installed, Issue):
        record = _record(installed, identifier)
        folder = _package_folder(setup.third_party, kicad_pcm.folder_id(identifier))
        if reinstall:
            if record is None:
                refusals.append(_refuse("catalog.kicad_not_installed", NOT_INSTALLED_TEXT.format(name=name, action="reinstall")))
            elif not record.official:
                refusals.append(_other_repository(name, record, "Reinstall"))
            elif folder is not None:
                refusals.append(_refuse("catalog.kicad_present", PRESENT_TEXT.format(name=name)))
        elif record is not None:
            refusals.append(_refuse("catalog.kicad_installed", INSTALLED_TEXT.format(name=name)))
        elif folder is not None:
            refusals.append(_folder_exists(name, folder))
    if version is not None:
        space = _space_refusal(setup.third_party, name, version, free_space)
        if space is not None:
            refusals.append(space)
    return _make_plan(package, setup, version, refusals, open_names, reinstall=reinstall)


def _other_repository(name: str, record: kicad_pcm.InstalledPackage, verb: str) -> Issue:
    repository = record.repository_name or "another repository"
    return _refuse(
        "catalog.kicad_other_repository",
        f"{name} was installed from {repository}. {verb} it with KiCad's Plugin and Content Manager.",
    )


# ── Stage ────────────────────────────────────────────────────────────

def _remove(folder: Path, inside: Path) -> Issue | None:
    return fsutil.remove_tree(folder, inside=inside)


def drop_empty_staging(third_party: Path | None) -> None:
    """Remove the app's own staging folder in KiCad's add-on folder when it is empty (finding 8 of 17-38, D-43).

    Only <third_party>/STAGING_FOLDER, only with os.rmdir (never recursive, so a folder that holds anything, such
    as a younger download of another copy of the app, stays), never when it is a link or a junction; any error
    (not empty, in use, gone) leaves it as it is. Nothing else in KiCad's add-on folder is ever removed here.
    """
    if third_party is None:
        return
    staging = Path(third_party) / kicad_pcm.STAGING_FOLDER
    try:
        if os.path.islink(staging) or os.path.isjunction(staging) or not staging.is_dir():
            return
        os.rmdir(staging)
    except OSError:
        pass


def _drops_empty_staging(third_party_of: Callable) -> Callable:
    """Run drop_empty_staging on the add-on folder third_party_of(*args) names, after the job on every return path."""

    def wrap(job: Callable) -> Callable:
        @functools.wraps(job)
        def run(*args, **kwargs):
            try:
                return job(*args, **kwargs)
            finally:
                try:
                    third = third_party_of(*args, **kwargs)
                except AttributeError:  # a plan without KiCad's settings has no add-on folder
                    third = None
                drop_empty_staging(third)

        return run

    return wrap


def _third_of_plan(plan, *_args, **_kwargs) -> Path | None:
    return plan.setup.third_party if plan.setup is not None else None


def _third_of_staged(staged, *_args, **_kwargs) -> Path | None:
    return staged.plan.setup.third_party if staged.plan.setup is not None else None


@_drops_empty_staging(_third_of_plan)
def stage_install(
    plan: InstallPlan,
    *,
    fetch: Callable | None = None,
    progress: Callable | None = None,
    cancel=None,
    stock_sym: Collection[str] = frozenset(),
    stock_fp: Collection[str] = frozenset(),
    own: Mapping[str, str] | None = None,
    other_catalog: Mapping[str, str] | None = None,
) -> Staged | Issue:
    """Download the package zip and unpack its library folders into the staging folder; an Issue leaves nothing behind.

    A plan with refusals is returned as its first refusal without fetching anything. Leftovers older than an hour
    in the staging folder are deleted first (clean_staging). fetch(url, dest, *, sha256, max_bytes, progress,
    cancel) -> Issue | None defaults to pcm_download.download_package. progress(step, done, total) is called with
    DOWNLOAD_STEP while the zip arrives (total 0 when unknown) and once with CHECK_STEP, 0, 0 before the unpack.
    stock_sym, stock_fp, own and other_catalog are passed to kicad_pcm.names_preview, as ops.stage_add passes them
    to its check (CAT-08, D-20): the clashes are listed in staged.names, nothing is renamed or refused.
    """
    if plan.refusals:
        return plan.refusals[0]
    fetch = fetch or pcm_download.download_package
    cleaned = clean_staging(plan.setup.third_party)
    staging = plan.setup.third_party / kicad_pcm.STAGING_FOLDER
    folder = staging / f"{plan.folder_id}.{secrets.token_hex(4)}"
    try:
        folder.mkdir(parents=True)
    except OSError as e:
        return Issue(Severity.ERROR, "catalog.stage_failed", f"Could not prepare a folder for the download: {e.strerror or e}")
    max_bytes = pcm_download.MAX_BYTES
    if plan.download_size > 0:
        max_bytes = min(plan.download_size * 105 // 100 + 64 * 1024, pcm_download.MAX_BYTES)

    def downloading(done: int, total: int) -> None:
        if progress is not None:
            progress(DOWNLOAD_STEP, done, total)

    issue = fetch(plan.download_url, folder / "package.zip", sha256=plan.download_sha256, max_bytes=max_bytes, progress=downloading, cancel=cancel)
    if issue is not None:
        _remove(folder, staging)
        return issue
    if progress is not None:
        progress(CHECK_STEP, 0, 0)
    tree = folder / "tree"
    # The paths must fit where the files are unpacked now and where they end up (<3rdparty>/<kind>/<id>/<rest>).
    base = max(len(str(tree)) + 1, len(str(plan.setup.third_party)) + len(plan.folder_id) + 2)
    extracted = pcm_zip.extract_checked(folder / "package.zip", tree, install_size=plan.install_size, longest_base=base)
    if isinstance(extracted, Issue):
        _remove(folder, staging)
        return extracted
    try:
        (folder / "package.zip").unlink()
    except OSError:
        pass
    symbols = tuple(sorted(p.stem for p in (tree / "symbols").rglob("*.kicad_sym"))) if (tree / "symbols").is_dir() else ()
    footprints = tuple(sorted(p.stem for p in (tree / "footprints").rglob("*.pretty") if p.is_dir())) if (tree / "footprints").is_dir() else ()
    names = kicad_pcm.names_preview(
        plan.setup,
        symbols,
        footprints,
        stock_sym=stock_sym,
        stock_fp=stock_fp,
        own=own,
        other_catalog=other_catalog,
        folder=plan.folder_id,
    )
    return Staged(
        plan, folder, tree, extracted.kinds, symbols, footprints, (*extracted.warnings, *cleaned), names,
        left_out=extracted.ignored,
    )


# ── Apply ────────────────────────────────────────────────────────────

def _try_move(source: Path, target: Path) -> OSError | None:
    """os.replace, retried while another program holds a file; the last error, or None on success."""
    error: OSError | None = None
    for _ in range(_RENAME_TRIES):
        try:
            os.replace(source, target)
            return None
        except PermissionError as e:
            error = e
            time.sleep(_RENAME_DELAY)
        except OSError as e:
            error = e
            break
    return error


def _move_failed(error: OSError) -> Issue:
    return Issue(Severity.ERROR, "catalog.move_failed", f"Could not move the download into place: {error.strerror or error}")


def _undo(moves: list[tuple[Path, Path]]) -> list[tuple[Path, Path]]:
    """Move every (source, target) done so far back, newest first, so a failed step leaves KiCad's folder as it was.

    Returns the moves that could not be reversed, newest first: their content is still at target (WR-04).
    """
    failed: list[tuple[Path, Path]] = []
    for source, target in reversed(moves):
        if _try_move(target, source) is not None:
            failed.append((source, target))
    return failed


def _shown(paths) -> str:
    return ", ".join(Path(path).as_posix() for path in paths)


def _undo_failed(cause: Issue, text: str) -> list[Issue]:
    """The cause first, then what could not be undone, in one Issue the page shows; the cause stays second."""
    return [Issue(Severity.ERROR, "catalog.undo_failed", f"{cause.text} {text}"), cause]


def _undo_install(staged: "Staged", moved: list[tuple[Path, Path]], cause: Issue) -> list[Issue]:
    """Undo an Add's moves; the cause alone, or with the folders left in KiCad's add-on folder named."""
    failed = _undo(moved)
    if not failed:
        return [cause]
    return _undo_failed(cause, UNDO_ADD_TEXT.format(name=staged.plan.name, folders=_shown(t for _, t in failed)))


def _keep(folder: Path) -> None:
    """Mark a staged folder that holds part of an installed version, so nothing of the app deletes it."""
    try:
        (Path(folder) / KEPT_MARKER).write_text(
            "This folder keeps part of a KiCad add-on that could not be put back. Move its old-<kind> folders "
            "back into KiCad's add-on folder by hand, then delete this folder.\n",
            encoding="utf-8",
        )
    except OSError:
        pass


def _kept(folder: Path) -> bool:
    return (Path(folder) / KEPT_MARKER).exists()


def _kept_refusal(folder: Path) -> Issue:
    return Issue(Severity.ERROR, "catalog.kicad_kept", KEPT_TEXT.format(folder=Path(folder).as_posix()))


def _undo_update(staged: "Staged", plan, done: list[tuple[Path, Path]], cause: Issue) -> list[Issue]:
    """Undo an Update's moves; on a failed move back the staged folder is kept and the folders are named."""
    failed = _undo(done)
    if not failed:
        return [cause]
    third = plan.install.setup.third_party
    stuck = []
    for source, target in failed:
        # a set-aside old folder belongs at source; a new folder moved in is stuck at target in KiCad's folder
        stuck.append(source if Path(target).parent == Path(staged.folder) else target)
    _keep(staged.folder)
    text = UNDO_UPDATE_TEXT.format(
        name=plan.name,
        folders=_shown(dict.fromkeys(stuck)),
        kept=Path(staged.folder).as_posix(),
        third=Path(third).as_posix(),
        folder_id=plan.folder_id,
    )
    return _undo_failed(cause, text)


def _move_all(pairs: list[tuple[Path, Path]], done: list[tuple[Path, Path]]) -> OSError | None:
    """Move each source to its target, recording every move in done; the error of the first failure."""
    for source, target in pairs:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return e
        error = _try_move(source, target)
        if error is not None:
            return error
        done.append((source, target))
    return None


def _inside_kind(third: Path, kind: str, target: Path) -> bool:
    try:
        return (third / kind).resolve() in target.resolve().parents
    except (OSError, RuntimeError):
        return False


def _has_library(staged: Staged) -> bool:
    """True when the staged download holds a symbol, footprint or 3D model folder (pcm_zip refuses it otherwise)."""
    return any(kind in pcm_zip.LIBRARY_CONTENT_KINDS for kind in staged.kinds)


def _success_tail(setup: kicad_pcm.KicadSetup) -> str:
    return AUTO_ADD_TEXT if setup.lib_auto_add else NO_AUTO_ADD_TEXT


@_drops_empty_staging(_third_of_staged)
def apply_install(
    staged: Staged,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
    backup_root: Path | None = None,
    now: Callable[[], float] = time.time,
) -> list[Issue]:
    """Move the checked folders into KiCad's add-on folder and record the package, last; KiCad's rows are not touched (D-46).

    KiCad's state is asked again first (it may have started while the preview was open); the record is read again
    and the package's folders are checked again. Any failure moves every placed folder back into the staged tree
    and leaves the record as it was; a refused apply keeps the staged download so the preview can offer it again.
    A reinstall replaces the entry and keeps its pinned, repository_id and repository_name (KiCad's rule).
    """
    plan = staged.plan
    if plan.refusals:
        return [plan.refusals[0]]
    setup = plan.setup
    third = setup.third_party
    refusal = closed_check(running)
    if refusal is not None:
        return [refusal]
    installed = kicad_pcm.read_installed(setup)
    if isinstance(installed, Issue):
        return [installed]
    record = _record(installed, plan.identifier)
    if plan.reinstall:
        if record is None or not record.official:
            return [_refuse("catalog.kicad_record_changed", RECORD_CHANGED_TEXT.format(name=plan.name))]
    elif record is not None:
        return [_refuse("catalog.kicad_installed", INSTALLED_TEXT.format(name=plan.name))]
    if not _has_library(staged):
        return [pcm_zip.no_library()]
    if _kept(staged.folder):
        return [_kept_refusal(staged.folder)]
    existing = _package_folder(third, plan.folder_id)
    if existing is not None:
        if plan.reinstall:
            return [_refuse("catalog.kicad_present", PRESENT_TEXT.format(name=plan.name))]
        return [_folder_exists(plan.name, existing)]
    pairs = [(staged.tree / kind, third / kind / plan.folder_id) for kind in staged.kinds]
    for kind, (_, target) in zip(staged.kinds, pairs):
        if not _inside_kind(third, kind, target):
            return [Issue(Severity.ERROR, "catalog.bad_target", "A folder of this package would land outside KiCad's add-on folder, so nothing was changed.")]
    entry = kicad_pcm.record_entry(json.loads(plan.package_json), plan.version, setup, now=int(now()))
    if isinstance(entry, Issue):
        return [entry]
    old = _raw_entry(installed, plan.identifier)
    if plan.reinstall and old is not None:
        entry.update({key: old[key] for key in ("pinned", "repository_id", "repository_name") if key in old})
    entries = [raw for raw in installed.data["packages"] if raw["package"]["identifier"] != plan.identifier] + [entry]
    backup = kicad_pcm.backup_installed(installed, backup_root=backup_root, version=setup.version)
    if isinstance(backup, Issue):
        return [backup]
    moved: list[tuple[Path, Path]] = []
    failed = _move_all(pairs, moved)
    if failed is not None:
        return _undo_install(staged, moved, _move_failed(failed))
    written = kicad_pcm.write_installed(installed, entries)
    if written is not None:
        return _undo_install(staged, moved, written)
    _remove(staged.folder, third / kicad_pcm.STAGING_FOLDER)  # a leftover is deleted at the start of a later job
    text = REINSTALLED_TEXT if plan.reinstall else ADDED_TEXT
    code = "catalog.kicad_reinstalled" if plan.reinstall else "catalog.kicad_added"
    return [Issue(Severity.SUCCESS, code, text.format(name=plan.name, version=plan.version, tail=_success_tail(setup)))]


# ── Update (D-49) ────────────────────────────────────────────────────

PINNED_TEXT = (
    "{name} is pinned in KiCad, so the app does not update it. "
    "Unpin it in KiCad's Plugin and Content Manager to update it here."
)
CURRENT_TEXT = "{name} {version} is the newest version on KiCad's add-on list for this KiCad, so there is nothing to update."
KEEPS_FILES_TEXT = (
    "This library asks KiCad to keep some of your files when it updates, which the app does not do. "
    "Update it with KiCad's Plugin and Content Manager."
)
LINK_TEXT = (
    "KiCad's add-on folder has a shortcut in place of a folder of {name} ({folder}), so the app leaves it alone. "
    "Use KiCad's Plugin and Content Manager for this library."
)
UPDATED_TEXT = "Updated {name} to {version}: {added} added, {removed} removed. KiCad sees the new version the next time it starts."
SET_ASIDE_TEXT = (
    "Could not set the installed version of {name} aside: {reason}. Close anything that uses its files, then try again."
)
LEFTOVER_TEXT = (
    "Part of the old version of {name} could not be deleted yet ({reason}). "
    "It is deleted the next time the catalog starts a job."
)


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _is_link(path: Path) -> bool:
    return os.path.islink(path) or os.path.isjunction(path)


@dataclass(frozen=True)
class UpdatePlan:
    """What an update will do, checked but not written; install is the plan of the new version (its refusals are these).

    installed is KiCad's record of the package (None when it has none); old_symbols and old_footprints are the
    library stems of the installed version in the add-on folder.
    """

    identifier: str
    folder_id: str
    name: str
    installed: kicad_pcm.InstalledPackage | None
    install: InstallPlan
    old_symbols: tuple[str, ...]
    old_footprints: tuple[str, ...]
    refusals: tuple[Issue, ...]
    kicad_open: tuple[str, ...]


@dataclass(frozen=True)
class LibraryChanges:
    """The KiCad names (lib_prefix + stem) an update adds and removes, by kind; added and removed join the two kinds."""

    added_symbols: tuple[str, ...]
    added_footprints: tuple[str, ...]
    removed_symbols: tuple[str, ...]
    removed_footprints: tuple[str, ...]

    @property
    def added(self) -> tuple[str, ...]:
        return _sorted_names({*self.added_symbols, *self.added_footprints})

    @property
    def removed(self) -> tuple[str, ...]:
        return _sorted_names({*self.removed_symbols, *self.removed_footprints})


def _sorted_names(names) -> tuple[str, ...]:
    return tuple(sorted(set(names), key=lambda name: (name.casefold(), name)))


def update_changes(plan: UpdatePlan, staged: Staged) -> LibraryChanges:
    """The libraries the staged new version adds and removes against the installed one, with KiCad's names."""
    prefix = plan.install.setup.lib_prefix if plan.install.setup is not None else ""

    def named(stems) -> set[str]:
        return {prefix + stem for stem in stems}

    old_sym, old_fp = named(plan.old_symbols), named(plan.old_footprints)
    new_sym, new_fp = named(staged.symbol_names), named(staged.footprint_names)
    return LibraryChanges(
        added_symbols=_sorted_names(new_sym - old_sym),
        added_footprints=_sorted_names(new_fp - old_fp),
        removed_symbols=_sorted_names(old_sym - new_sym),
        removed_footprints=_sorted_names(old_fp - new_fp),
    )


def _keeps_files(package: dict, *versions: kicad_pcm.PackageVersion | None) -> bool:
    keep = package.get("keep_on_update")
    if keep is True or (isinstance(keep, (list, dict)) and bool(keep)):
        return True
    return any(version is not None and version.keep_on_update for version in versions)


def plan_update(
    setup: kicad_pcm.KicadSetup | Issue,
    package: dict,
    installed: kicad_pcm.InstalledFile | Issue,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
    free_space: Callable = shutil.disk_usage,
) -> UpdatePlan:
    """Check an update without writing anything (D-40, D-43, D-47, D-49).

    The new version is kicad_pcm.update_version over the list's versions, the installed one found in the record's
    own versions first. Refusals: KiCad running or its state unknown, KiCad's settings or record unreadable, not
    recorded, pinned, installed from another repository, no newer version, a package or version that asks KiCad to
    keep files on update, no check value or no safe address, not a library, not enough space.
    """
    identifier = str(package.get("identifier", ""))
    name = str(package.get("name") or identifier)
    folder = kicad_pcm.folder_id(identifier)
    refusals: list[Issue] = []
    issue, open_names = _kicad_state(running)
    if issue is not None:
        refusals.append(issue)
    if isinstance(setup, Issue):
        refusals.append(setup)
        plan = _make_plan(package, None, None, refusals, open_names)
        return UpdatePlan(identifier, folder, name, None, plan, (), (), plan.refusals, open_names)
    record = None
    new = None
    if isinstance(installed, Issue):
        refusals.append(installed)
    else:
        record = _record(installed, identifier)
        versions = kicad_pcm.parse_versions(package.get("versions"))
        if record is None:
            refusals.append(_refuse("catalog.kicad_not_installed", NOT_INSTALLED_TEXT.format(name=name, action="update")))
        elif record.pinned:
            refusals.append(_refuse("catalog.kicad_pinned", PINNED_TEXT.format(name=name)))
        elif not record.official:
            refusals.append(_other_repository(name, record, "Update"))
        else:
            own = kicad_pcm.find_version(record.version, record.versions, versions)
            new = kicad_pcm.update_version(
                own.status if own is not None else None,
                record.version,
                versions,
                (setup.version[0], setup.version[1], 0),
                setup.platform,
                epoch=own.version_epoch if own is not None else 0,
            )
            if new is None:
                refusals.append(_refuse("catalog.kicad_current", CURRENT_TEXT.format(name=name, version=record.version)))
            elif _keeps_files(package, own, new):
                refusals.append(_refuse("catalog.kicad_keeps_files", KEEPS_FILES_TEXT))
            else:
                found = _version_refusal((new,), setup, installed)
                if found is not None:
                    refusals.append(found)
    refusals.extend(_package_refusals(package, identifier, name))
    if new is not None:
        space = _space_refusal(setup.third_party, name, new, free_space)
        if space is not None:
            refusals.append(space)
    old_symbols, old_footprints = kicad_pcm.library_names(setup.third_party, folder)
    plan = _make_plan(package, setup, new, refusals, open_names)
    return UpdatePlan(identifier, folder, name, record, plan, old_symbols, old_footprints, plan.refusals, open_names)


def stage_update(plan: UpdatePlan, **stage) -> Staged | Issue:
    """Download and unpack the new version into the staging folder, exactly as stage_install does for an install."""
    return stage_install(plan.install, **stage)


@_drops_empty_staging(_third_of_staged)
def apply_update(
    staged: Staged,
    plan: UpdatePlan,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
    backup_root: Path | None = None,
    now: Callable[[], float] = time.time,
) -> list[Issue]:
    """Put the staged new version in place of the installed one, never deleting first (D-49).

    KiCad's state is asked again, the record is read again and must still hold the planned version, the record
    is backed up, each old <kind>/<id_> folder is set aside into the staged download's folder, each new one is
    moved in, the record is written (pinned, repository_id and repository_name of the old entry kept) and only
    then are the old folders deleted. Any failure undoes every step in reverse and keeps the staged download.
    """
    if plan.refusals:
        return [plan.refusals[0]]
    setup = plan.install.setup
    third = setup.third_party
    refusal = closed_check(running)
    if refusal is not None:
        return [refusal]
    installed = kicad_pcm.read_installed(setup)
    if isinstance(installed, Issue):
        return [installed]
    record = _record(installed, plan.identifier)
    if (
        record is None
        or plan.installed is None
        or record.version != plan.installed.version
        or record.pinned
        or not record.official
    ):
        return [_refuse("catalog.kicad_record_changed", RECORD_CHANGED_TEXT.format(name=plan.name))]
    if not _has_library(staged):
        return [pcm_zip.no_library()]  # never set the installed version aside for nothing (WR-02)
    if _kept(staged.folder):
        return [_kept_refusal(staged.folder)]  # it holds part of the installed version (WR-04)
    olds: list[tuple[Path, Path]] = []
    for kind in kicad_pcm.KINDS:
        current = third / kind / plan.folder_id
        if _is_link(current):
            return [_refuse("catalog.kicad_link", LINK_TEXT.format(name=plan.name, folder=current.as_posix()))]
        if current.is_dir():
            olds.append((current, staged.folder / f"old-{kind}"))
    news = [(staged.tree / kind, third / kind / plan.folder_id) for kind in staged.kinds]
    for kind in staged.kinds:
        if not _inside_kind(third, kind, third / kind / plan.folder_id):
            return [Issue(Severity.ERROR, "catalog.bad_target", "A folder of this package would land outside KiCad's add-on folder, so nothing was changed.")]
    entry = kicad_pcm.record_entry(json.loads(plan.install.package_json), plan.install.version, setup, now=int(now()))
    if isinstance(entry, Issue):
        return [entry]
    old = _raw_entry(installed, plan.identifier)
    entry.update({key: old[key] for key in ("pinned", "repository_id", "repository_name") if key in old})
    entries = [raw for raw in installed.data["packages"] if raw["package"]["identifier"] != plan.identifier] + [entry]
    backup = kicad_pcm.backup_installed(installed, backup_root=backup_root, version=setup.version)
    if isinstance(backup, Issue):
        return [backup]
    done: list[tuple[Path, Path]] = []
    failed = _move_all(olds, done)
    if failed is not None:
        cause = _refuse("catalog.move_failed", SET_ASIDE_TEXT.format(name=plan.name, reason=failed.strerror or failed))
        return _undo_update(staged, plan, done, cause)
    failed = _move_all(news, done)
    if failed is not None:
        return _undo_update(staged, plan, done, _move_failed(failed))
    written = kicad_pcm.write_installed(installed, entries)
    if written is not None:
        return _undo_update(staged, plan, done, written)
    changes = update_changes(plan, staged)
    issues = [
        Issue(
            Severity.SUCCESS,
            "catalog.kicad_updated",
            UPDATED_TEXT.format(
                name=plan.name,
                version=plan.install.version,
                added=_plural(len(changes.added), "library", "libraries"),
                removed=len(changes.removed),
            ),
        )
    ]
    leftover = _remove(staged.folder, third / kicad_pcm.STAGING_FOLDER)
    if leftover is not None:
        issues.append(Issue(Severity.WARNING, "catalog.kicad_leftover", LEFTOVER_TEXT.format(name=plan.name, reason=leftover.text)))
    return issues


# ── Remove (D-43) ────────────────────────────────────────────────────

REMOVED_TEXT = "Removed {name} from KiCad's add-on folder. {tail}"
AUTO_REMOVE_TEXT = "KiCad drops its libraries from its library lists the next time it starts."
NO_AUTO_REMOVE_TEXT = "Your KiCad setting keeps their rows in its library lists, so remove them there yourself."
REMOVE_FAILED_TEXT = (
    "Could not remove {name}: {reason}. Close anything that uses files in {folder}, then try again. "
    "KiCad's record of it was kept."
)
REMOVE_UNWRITTEN_TEXT = (
    "Could not remove {name}: KiCad's list of installed add-ons could not be written, so its folders were put back. "
    "KiCad's record of it was kept."
)
NOT_PUT_BACK_TEXT = (
    "Some folders of {name} could not be put back in KiCad's add-on folder. Reinstall {name} to download it again."
)
REMOVE_LEFTOVER_TEXT = (
    "Part of {name} could not be deleted yet ({reason}). It is deleted the next time the catalog starts a job."
)
BAD_RECORD_TEXT = (
    "KiCad's record of {name} gives it a name that is not a plain folder name, so nothing was removed. "
    "Remove it with KiCad's Plugin and Content Manager."
)
OUTSIDE_TEXT = (
    "A folder of {name} leads outside KiCad's add-on folder ({folder}), so nothing was removed. "
    "Remove it with KiCad's Plugin and Content Manager."
)


@dataclass(frozen=True)
class RemovePlan:
    """What a Remove will do, checked but not written (D-43).

    folders are the package's own <3rdparty>/<kind>/<folder_id> folders of KiCad's eight kinds that exist (links
    never); symbol_names and footprint_names are KiCad's names (lib_prefix + stem) of the libraries that leave
    KiCad's lists; auto_remove is KiCad's setting that drops their rows. setup is None only when KiCad's settings
    were not found.
    """

    identifier: str
    folder_id: str
    name: str
    version: str
    folders: tuple[Path, ...]
    symbol_names: tuple[str, ...]
    footprint_names: tuple[str, ...]
    size_bytes: int
    auto_remove: bool
    refusals: tuple[Issue, ...]
    kicad_open: tuple[str, ...]
    setup: kicad_pcm.KicadSetup | None = None


def _size_of(folders) -> int:
    total = 0
    for folder in folders:
        for current, _dirs, files in os.walk(folder, followlinks=False):
            for leaf in files:
                try:
                    total += os.lstat(os.path.join(current, leaf)).st_size
                except OSError:
                    continue
    return total


def _bad_record(identifier: str, name: str) -> Issue | None:
    """The refusal of a record identifier that is no plain folder name (an absolute path, a separator, '..')."""
    if kicad_pcm.valid_identifier(identifier):
        return None
    return _refuse("catalog.bad_identifier", BAD_RECORD_TEXT.format(name=name))


def _package_folders(third: Path, folder_id: str, name: str) -> tuple[list[Path], Issue | None]:
    """The package's own folders of KiCad's eight kinds that exist; the refusal of a link in place of one.

    Every folder must resolve straight inside <third>/<kind> (kicad_pcm.package_folder): a bad folder name or a
    kind folder that is a link or junction to another place refuses the whole Remove (WR-03).
    """
    found: list[Path] = []
    if not kicad_pcm.valid_folder_id(folder_id):
        return found, _refuse("catalog.bad_identifier", BAD_RECORD_TEXT.format(name=name))
    for kind in kicad_pcm.KINDS:
        folder = third / kind / folder_id  # one plain folder name below the kind folder
        if _is_link(folder):
            return found, _refuse("catalog.kicad_link", LINK_TEXT.format(name=name, folder=folder.as_posix()))
        if not os.path.lexists(folder):
            continue
        if kicad_pcm.package_folder(third, kind, folder_id) is None:
            shown = (third / kind).as_posix()
            return found, _refuse("catalog.kicad_outside", OUTSIDE_TEXT.format(name=name, folder=shown))
        if folder.is_dir():
            found.append(folder)
    return found, None


def _removable(record: kicad_pcm.InstalledPackage | None, identifier: str, name: str) -> Issue | None:
    if record is None:
        return _refuse("catalog.kicad_not_installed", NOT_INSTALLED_TEXT.format(name=name, action="remove"))
    if record.package_type != "library":
        return _refuse("catalog.kicad_not_library", NOT_LIBRARY_TEXT)
    if not record.official:
        return _other_repository(name, record, "Remove")
    return None


def plan_remove(
    setup: kicad_pcm.KicadSetup | Issue,
    identifier: str,
    installed: kicad_pcm.InstalledFile | Issue,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
) -> RemovePlan:
    """Check a Remove without writing anything (D-43): only a library record of KiCad's official repository.

    Refusals: KiCad running or its state unknown, KiCad's settings or record unreadable, not recorded, not a
    library, of another repository, a record identifier that is no plain folder name, a link in place of one of
    the package's folders, a kind folder that leads outside KiCad's add-on folder (WR-03).
    """
    refusals: list[Issue] = []
    issue, open_names = _kicad_state(running)
    if issue is not None:
        refusals.append(issue)
    folder_id = kicad_pcm.folder_id(identifier)
    if isinstance(setup, Issue):
        refusals.append(setup)
        return RemovePlan(identifier, folder_id, identifier, "", (), (), (), 0, True, tuple(refusals), open_names, None)
    record = None
    if isinstance(installed, Issue):
        refusals.append(installed)
    else:
        record = _record(installed, identifier)
    name = record.name if record is not None else identifier
    folders: list[Path] = []
    symbols: tuple[str, ...] = ()
    footprints: tuple[str, ...] = ()
    if not isinstance(installed, Issue):
        refusal = _removable(record, identifier, name) or _bad_record(identifier, name)
        if refusal is not None:
            refusals.append(refusal)
        else:
            folders, link = _package_folders(setup.third_party, folder_id, name)
            if link is not None:
                refusals.append(link)
            stems = kicad_pcm.library_names(setup.third_party, folder_id)
            symbols = tuple(setup.lib_prefix + stem for stem in stems[0])
            footprints = tuple(setup.lib_prefix + stem for stem in stems[1])
    return RemovePlan(
        identifier=identifier,
        folder_id=folder_id,
        name=name,
        version=record.version if record is not None else "",
        folders=tuple(folders),
        symbol_names=symbols,
        footprint_names=footprints,
        size_bytes=_size_of(folders),
        auto_remove=setup.lib_auto_remove,
        refusals=tuple(refusals),
        kicad_open=open_names,
        setup=setup,
    )


@_drops_empty_staging(_third_of_plan)
def apply_remove(
    plan: RemovePlan,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
    backup_root: Path | None = None,
) -> list[Issue]:
    """Delete the package's own folders and its record entry, restorable until the record is written (D-43, D-46).

    KiCad's state is asked again; the record is read again and must still hold the library; the folders are found
    again on disk (only <3rdparty>/<kind>/<folder_id>, never a link). The record is backed up, every folder is set
    aside into the staging folder first, the record is written without the entry, then the set-aside folders are
    deleted with fsutil.remove_tree inside the staging folder. A failure before the write puts every folder back.
    No other package, plugin, theme or record of another repository is touched; no table row is written.
    """
    if plan.refusals:
        return [plan.refusals[0]]
    setup = plan.setup
    third = setup.third_party
    refusal = closed_check(running)
    if refusal is not None:
        return [refusal]
    installed = kicad_pcm.read_installed(setup)
    if isinstance(installed, Issue):
        return [installed]
    bad = _bad_record(plan.identifier, plan.name)
    if bad is not None or not kicad_pcm.valid_folder_id(plan.folder_id):
        return [bad or _refuse("catalog.bad_identifier", BAD_RECORD_TEXT.format(name=plan.name))]
    if _removable(_record(installed, plan.identifier), plan.identifier, plan.name) is not None:
        return [_refuse("catalog.kicad_record_changed", RECORD_CHANGED_TEXT.format(name=plan.name))]
    folders, link = _package_folders(third, plan.folder_id, plan.name)
    if link is not None:
        return [link]
    entries = [raw for raw in installed.data["packages"] if raw["package"]["identifier"] != plan.identifier]
    backup = kicad_pcm.backup_installed(installed, backup_root=backup_root, version=setup.version)
    if isinstance(backup, Issue):
        return [backup]
    staging = third / kicad_pcm.STAGING_FOLDER
    aside = staging / f"{plan.folder_id}.removing.{secrets.token_hex(4)}"
    pairs = [(folder, aside / folder.parent.name) for folder in folders]
    done: list[tuple[Path, Path]] = []
    failed = _move_all(pairs, done)
    if failed is not None:
        not_back = _undo(done)
        reason = failed.strerror or str(failed)
        issues = [_refuse("catalog.kicad_remove_failed", REMOVE_FAILED_TEXT.format(name=plan.name, reason=reason, folder=third.as_posix()))]
        if not_back:  # WR-04: never a silent failed move back
            issues.append(Issue(Severity.WARNING, "catalog.kicad_leftover", NOT_PUT_BACK_TEXT.format(name=plan.name)))
        return issues
    written = kicad_pcm.write_installed(installed, entries)
    if written is not None:
        _undo(done)
        issues = [_refuse("catalog.kicad_remove_failed", REMOVE_UNWRITTEN_TEXT.format(name=plan.name)), written]
        if any(os.path.lexists(target) for _, target in done):
            issues.append(Issue(Severity.WARNING, "catalog.kicad_leftover", NOT_PUT_BACK_TEXT.format(name=plan.name)))
        return issues
    tail = AUTO_REMOVE_TEXT if plan.auto_remove else NO_AUTO_REMOVE_TEXT
    issues = [Issue(Severity.SUCCESS, "catalog.kicad_removed", REMOVED_TEXT.format(name=plan.name, tail=tail))]
    leftover = _remove(aside, staging)
    if leftover is not None:
        issues.append(Issue(Severity.WARNING, "catalog.kicad_leftover", REMOVE_LEFTOVER_TEXT.format(name=plan.name, reason=leftover.text)))
    return issues


# ── Staging folder ───────────────────────────────────────────────────

@_drops_empty_staging(_third_of_staged)
def discard(staged: Staged) -> Issue | None:
    """Delete a download that was not applied (or left by an undone apply); a folder outside the staging folder is left alone."""
    folder = Path(staged.folder)
    setup = staged.plan.setup
    staging = setup.third_party / kicad_pcm.STAGING_FOLDER if setup is not None else None
    if staging is None or folder.parent != staging:
        return Issue(Severity.ERROR, "fs.remove_outside", f"{folder.name} is not a download folder of the catalog, so it was left alone.")
    if _kept(folder):
        return Issue(Severity.WARNING, "catalog.kicad_kept", KEPT_TEXT.format(folder=folder.as_posix()))
    return _remove(folder, staging)


def clean_staging(third_party: Path, *, older_than_s: float = 3600.0, now: Callable[[], float] = time.time) -> list[Issue]:
    """Delete leftovers in <3rdparty>/.lib-manager-staging older than older_than_s, silently.

    A younger folder may belong to another running copy of the app and is left alone. Only a deletion that failed
    gives an Issue; the next job tries again.
    """
    staging = Path(third_party) / kicad_pcm.STAGING_FOLDER
    try:
        children = list(staging.iterdir())
    except OSError:
        return []
    limit = now() - older_than_s
    issues: list[Issue] = []
    for child in children:
        try:
            if not child.is_dir() or child.stat().st_mtime > limit or _kept(child):
                continue  # a kept folder holds part of an installed version (WR-04)
        except OSError:
            continue
        failure = _remove(child, staging)
        if failure is not None:
            issues.append(failure)
    drop_empty_staging(third_party)
    return issues
