"""Install a library of KiCad's add-on list the KiCad way: plan, stage, apply (Phase 17, D-38, D-43, D-46, D-47).

plan_install checks what can be checked without writing; stage_install fetches the package zip and unpacks its
library folders into a staging tree inside KiCad's add-on folder; apply_install moves them into place and
records the package in KiCad's installed_packages.json, last, so KiCad never finds a folder with no record.
No library-table row is written: KiCad adds its rows itself the next time it starts (D-46). A write in KiCad's
folders is refused while KiCad runs and when the app cannot tell whether it runs (D-43), at the plan and again at
the start of every apply. Qt-free; Issues, never exceptions; no process is started here.
"""

import json
import math
import os
import secrets
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import fsutil, kicad_process
from ..models import Issue, Severity
from . import kicad_pcm, pcm_download, pcm_zip

KICAD_RUNNING_TEXT = (
    "Close KiCad first ({names}): it keeps its own list of installed add-ons and would undo this change. "
    "Then try again."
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
        return Issue(Severity.ERROR, "catalog.kicad_running", KICAD_RUNNING_TEXT.format(names=", ".join(found))), found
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
    symbol_names: tuple[str, ...]
    footprint_names: tuple[str, ...]
    warnings: tuple[Issue, ...]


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


def stage_install(
    plan: InstallPlan,
    *,
    fetch: Callable | None = None,
    progress: Callable | None = None,
    cancel=None,
) -> Staged | Issue:
    """Download the package zip and unpack its library folders into the staging folder; an Issue leaves nothing behind.

    A plan with refusals is returned as its first refusal without fetching anything. fetch(url, dest, *, sha256,
    max_bytes, progress, cancel) -> Issue | None defaults to pcm_download.download_package. progress(step, done,
    total) is called with DOWNLOAD_STEP while the zip arrives (total 0 when unknown) and once with CHECK_STEP, 0, 0
    before the unpack.
    """
    if plan.refusals:
        return plan.refusals[0]
    fetch = fetch or pcm_download.download_package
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
    return Staged(plan, folder, tree, extracted.kinds, symbols, footprints, extracted.warnings)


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


def _undo(moves: list[tuple[Path, Path]]) -> None:
    """Move every (source, target) done so far back, newest first, so a failed step leaves KiCad's folder as it was."""
    for source, target in reversed(moves):
        _try_move(target, source)


def _move_all(pairs: list[tuple[Path, Path]], done: list[tuple[Path, Path]]) -> Issue | None:
    """Move each source to its target, recording every move in done; the Issue of the first failure."""
    for source, target in pairs:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            return _move_failed(e)
        error = _try_move(source, target)
        if error is not None:
            return _move_failed(error)
        done.append((source, target))
    return None


def _inside_kind(third: Path, kind: str, target: Path) -> bool:
    try:
        return (third / kind).resolve() in target.resolve().parents
    except (OSError, RuntimeError):
        return False


def _success_tail(setup: kicad_pcm.KicadSetup) -> str:
    return AUTO_ADD_TEXT if setup.lib_auto_add else NO_AUTO_ADD_TEXT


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
        _undo(moved)
        return [failed]
    written = kicad_pcm.write_installed(installed, entries)
    if written is not None:
        _undo(moved)
        return [written]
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
    failed = _move_all(olds, done) or _move_all(news, done)
    if failed is not None:
        _undo(done)
        return [failed]
    written = kicad_pcm.write_installed(installed, entries)
    if written is not None:
        _undo(done)
        return [written]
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
