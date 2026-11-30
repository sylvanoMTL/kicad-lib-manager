"""Install a library of KiCad's add-on list the KiCad way: plan, stage, apply (Phase 17, D-38, D-43, D-46).

plan_install checks what can be checked without writing; stage_install fetches the package zip and unpacks its
library folders into a staging tree inside KiCad's add-on folder; apply_install moves them into place and
records the package in KiCad's installed_packages.json, last, so KiCad never finds a folder with no record.
No library-table row is written: KiCad adds its rows itself the next time it starts (D-46). A write in KiCad's
folders is refused while KiCad runs and when the app cannot tell whether it runs (D-43). Qt-free; Issues, never
exceptions; no process is started here.
"""

import json
import os
import shutil
import time
import uuid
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
_MB = 1024 * 1024
_SPACE_FLOOR_MB = 500  # the smallest safety margin, as the git side keeps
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
    """What an install will do, checked but not written. refusals empty means it may go on."""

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
    setup: kicad_pcm.KicadSetup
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


def _version_tuple(text: str) -> tuple[int, ...]:
    parts = []
    for token in str(text).split("."):
        parts.append(int(token) if token.isdigit() else 0)
    return tuple(parts)


def _chosen_version(package: dict, kicad_version: tuple[int, int]) -> dict | None:
    """The first stable version that needs no newer KiCad than this one (plan 17-32 replaces this with KiCad's full rules)."""
    for version in package.get("versions", []):
        if version.get("status") == "stable" and _version_tuple(version.get("kicad_version", "99")) <= kicad_version:
            return version
    return None


def _free_bytes(free_space: Callable, folder: Path) -> int | None:
    probe = folder
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        return int(free_space(probe).free)
    except (OSError, ValueError, AttributeError):
        return None


def plan_install(
    setup: kicad_pcm.KicadSetup,
    package: dict,
    installed: kicad_pcm.InstalledFile | Issue,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
    free_space: Callable = shutil.disk_usage,
    reinstall: bool = False,
) -> InstallPlan:
    """Check an install without writing anything; every reason it cannot go on is in refusals."""
    refusals: list[Issue] = []
    identifier = str(package.get("identifier", ""))
    name = str(package.get("name", identifier))
    if not kicad_pcm.IDENTIFIER_RE.fullmatch(identifier):
        refusals.append(Issue(Severity.ERROR, "catalog.bad_identifier", f"KiCad's add-on list gives {name} a name this app cannot use as a folder."))
    checked = kicad_pcm.kicad_package(package)
    if isinstance(checked, Issue):
        refusals.append(checked)
    version = _chosen_version(package, setup.version)
    if version is None:
        refusals.append(Issue(
            Severity.ERROR,
            "catalog.no_version",
            f"KiCad's add-on list has no stable version of {name} for KiCad {setup.version[0]}.{setup.version[1]}.",
        ))
        version = {}
    if isinstance(installed, Issue):
        refusals.append(installed)
    elif not reinstall and any(item.identifier == identifier for item in installed.packages):
        refusals.append(Issue(Severity.ERROR, "catalog.already_installed", f"{name} is already installed in KiCad."))
    install_size = int(version.get("install_size") or 0)
    download_size = int(version.get("download_size") or 0)
    free = _free_bytes(free_space, setup.third_party)
    needs = 2 * install_size + _SPACE_FLOOR_MB * _MB
    if free is not None and free < needs:
        refusals.append(Issue(
            Severity.ERROR,
            "catalog.no_space",
            f"There is not enough free space for {name}: it needs about {needs // _MB} MB and {free // _MB} MB are free. Free some space, then try again.",
        ))
    issue, open_names = _kicad_state(running)
    if issue is not None:
        refusals.append(issue)
    return InstallPlan(
        identifier=identifier,
        folder_id=kicad_pcm.folder_id(identifier),
        name=name,
        package_json=json.dumps(package, sort_keys=True),
        version=str(version.get("version", "")),
        version_status=str(version.get("status", "")),
        download_url=str(version.get("download_url", "")),
        download_sha256=str(version.get("download_sha256", "")),
        download_size=download_size,
        install_size=install_size,
        setup=setup,
        refusals=tuple(refusals),
        kicad_open=open_names,
        reinstall=reinstall,
    )


def _remove(folder: Path, inside: Path) -> None:
    fsutil.remove_tree(folder, inside=inside)


def stage_install(
    plan: InstallPlan,
    *,
    fetch: Callable | None = None,
    progress: Callable | None = None,
    cancel=None,
) -> Staged | Issue:
    """Download the package zip and unpack its library folders into the staging folder; an Issue leaves nothing behind.

    fetch(url, dest, *, sha256, max_bytes, progress, cancel) -> Issue | None defaults to
    pcm_download.download_package. progress(step, done, total) is called with DOWNLOAD_STEP while the zip arrives
    (total 0 when unknown) and once with CHECK_STEP, 0, 0 before the unpack.
    """
    fetch = fetch or pcm_download.download_package
    staging = plan.setup.third_party / kicad_pcm.STAGING_FOLDER
    folder = staging / f"{plan.folder_id}.{uuid.uuid4().hex[:8]}"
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


def apply_install(
    staged: Staged,
    *,
    running: Callable[[], list[str] | None] = kicad_process.kicad_running_strict,
    backup_root: Path | None = None,
    now: Callable[[], float] = time.time,
) -> list[Issue]:
    """Move the checked folders into KiCad's add-on folder and record the package, last; KiCad's rows are not touched (D-46)."""
    plan = staged.plan
    setup = plan.setup
    third = setup.third_party
    refusal = closed_check(running)
    if refusal is not None:
        return [refusal]
    installed = kicad_pcm.read_installed(setup)
    if isinstance(installed, Issue):
        return [installed]
    targets = [(kind, third / kind / plan.folder_id) for kind in staged.kinds]
    for kind, target in targets:
        parent = (third / kind).resolve()
        if parent not in target.resolve().parents:
            return [Issue(Severity.ERROR, "catalog.bad_target", "A folder of this package would land outside KiCad's add-on folder, so nothing was changed.")]
        if target.exists():
            return [Issue(
                Severity.ERROR,
                "catalog.folder_exists",
                f"KiCad's add-on folder already has a folder for {plan.name} but KiCad has no record of it. "
                "Open KiCad's Plugin and Content Manager first, or remove that folder.",
            )]
    package = json.loads(plan.package_json)
    entry = kicad_pcm.record_entry(package, plan.version, setup, now=int(now()))
    if isinstance(entry, Issue):
        return [entry]
    entries = [raw for raw in installed.data["packages"] if raw["package"]["identifier"] != plan.identifier] + [entry]
    backup = kicad_pcm.backup_installed(installed, backup_root=backup_root, version=setup.version)
    if isinstance(backup, Issue):
        return [backup]
    moved: list[tuple[str, Path]] = []
    for kind, target in targets:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            _undo(moved, staged)
            return [Issue(Severity.ERROR, "catalog.move_failed", f"Could not move the download into place: {e.strerror or e}")]
        error = _try_move(staged.tree / kind, target)
        if error is not None:
            _undo(moved, staged)
            return [Issue(Severity.ERROR, "catalog.move_failed", f"Could not move the download into place: {error.strerror or error}")]
        moved.append((kind, target))
    written = kicad_pcm.write_installed(installed, entries)
    if written is not None:
        _undo(moved, staged)
        return [written]
    _remove(staged.folder, third / kicad_pcm.STAGING_FOLDER)
    return [Issue(
        Severity.SUCCESS,
        "catalog.kicad_added",
        f"Added {plan.name} {plan.version} to KiCad's add-on folder. KiCad adds its libraries to its library lists the next time it starts.",
    )]


def _undo(moved: list[tuple[str, Path]], staged: Staged) -> None:
    """Move the folders placed so far back into the staged tree, newest first, so a failed add leaves KiCad's folder as it was."""
    for kind, target in reversed(moved):
        _try_move(target, staged.tree / kind)
