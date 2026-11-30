"""KiCad's own add-on bookkeeping: its settings folder, its add-on folder and installed_packages.json (Phase 17, D-38 to D-49).

Reads KiCad's newest settings folder (kicad_common.json, kicad.json) and the list of installed add-ons
(installed_packages.json), and writes only that list, in KiCad's own layout, behind a backup. It never writes
KiCad's library tables, kicad_common.json or kicad.json: KiCad adds and removes its library-list rows itself the
next time it starts (D-46). Qt-free; every function returns a value or an Issue and never raises for a file problem.
"""

import hashlib
import json
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .. import fsutil, library_scanner
from ..models import Issue, Severity

OFFICIAL_URL = "https://repository.kicad.org/repository.json"
OFFICIAL_NAME = "KiCad official repository"
INSTALLED_FILE = "installed_packages.json"
SETTINGS_FILE = "kicad.json"
COMMON_FILE = "kicad_common.json"
# The eight folders KiCad's Plugin and Content Manager unpacks into, in its own order (pcm.h)
KINDS = ("plugins", "footprints", "3dmodels", "symbols", "resources", "colors", "templates", "scripts")
# The four this app unpacks (D-43 as amended 2026-11-30)
LIBRARY_KINDS = ("symbols", "footprints", "3dmodels", "resources")
STAGING_FOLDER = ".lib-manager-staging"
# The keys KiCad writes back to its list for a package and for each of its versions; others are dropped
PACKAGE_KEYS = (
    "name", "description", "description_full", "identifier", "type", "author", "license", "resources",
    "versions", "maintainer", "tags", "keep_on_update",
)
VERSION_KEYS = (
    "version", "status", "kicad_version", "version_epoch", "download_url", "download_sha256",
    "download_size", "install_size", "runtime", "platforms", "kicad_version_max", "keep_on_update",
)
# KiCad's enum order of a version's status (pcm_data.h)
STATUS_ORDER = {"stable": 1, "testing": 2, "development": 3, "deprecated": 4}
DEFAULT_PREFIX = "PCM_"
BACKUP_FOLDER = "installed_packages"
BACKUPS_KEPT = 10
# The identifier rule of the add-on list (the same as catalog.addons)
IDENTIFIER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")

_REQUIRED_PACKAGE = (
    "name", "description", "description_full", "identifier", "type", "author", "license", "resources", "versions",
)
_REQUIRED_AUTHOR = ("name", "contact")
_REQUIRED_VERSION = ("version", "status", "kicad_version")

UNKNOWN_LAYOUT_TEXT = "KiCad's list of installed add-ons has a layout this app does not know, so the app does not change it."


def folder_id(identifier: str) -> str:
    """The name of a package's folder below KiCad's add-on folders: the identifier with every dot as an underscore."""
    return identifier.replace(".", "_")


def repository_id(url: str) -> str:
    """KiCad's id of a repository: the first 16 hex characters of the SHA-256 of its address."""
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def _platform_name() -> str:
    if sys.platform == "win32":
        return "windows"
    return "macos" if sys.platform == "darwin" else "linux"


@dataclass(frozen=True)
class KicadSetup:
    """Where KiCad's settings and add-on folder are and what its add-on settings say."""

    config_dir: Path
    version: tuple[int, int]
    third_party: Path
    third_party_from: str
    lib_auto_add: bool
    lib_auto_remove: bool
    lib_prefix: str
    repository_id: str
    repository_name: str
    platform: str

    @property
    def var_name(self) -> str:
        return f"KICAD{self.version[0]}_3RD_PARTY"


def locate(*, config_base: Path | None = None, environ: Mapping[str, str] | None = None, platform: str | None = None) -> KicadSetup | Issue:
    """Find KiCad's newest settings folder and its add-on folder, or the Issue that says KiCad's settings were not found."""
    config_dir = library_scanner.find_kicad_config_dir(config_base)
    parsed = library_scanner.parse_version(config_dir.name) if config_dir is not None else None
    if config_dir is None or parsed is None:
        return Issue(
            Severity.ERROR,
            "kicad.not_found",
            "KiCad's settings were not found. Start KiCad once, then reopen the catalog.",
        )
    version = (parsed[0], parsed[1] if len(parsed) > 1 else 0)
    setup = KicadSetup(
        config_dir=config_dir,
        version=version,
        third_party=Path(),
        third_party_from="settings",
        lib_auto_add=True,
        lib_auto_remove=True,
        lib_prefix=DEFAULT_PREFIX,
        repository_id=repository_id(OFFICIAL_URL),
        repository_name=OFFICIAL_NAME,
        platform=platform or _platform_name(),
    )
    configured = (library_scanner.current_path_vars(config_base=config_base) or {}).get(setup.var_name, "")
    if not configured or not Path(configured).is_absolute():
        return Issue(
            Severity.ERROR,
            "kicad.no_addon_folder",
            "KiCad's add-on folder is not set in its settings, so the app cannot tell where its add-ons go.",
        )
    return replace(setup, third_party=Path(configured))


@dataclass(frozen=True)
class InstalledPackage:
    """One entry of KiCad's list of installed add-ons, as the catalog reads it."""

    identifier: str
    name: str
    package_type: str
    version: str
    pinned: bool
    repository_id: str
    repository_name: str
    install_timestamp: int
    official: bool
    present: bool


@dataclass(frozen=True)
class InstalledFile:
    """installed_packages.json as read: its path, its source text (None when the file is missing), its data and entries."""

    path: Path
    source: fsutil.SourceText | None
    data: dict = field(compare=False)
    packages: tuple[InstalledPackage, ...]


def _present(setup: KicadSetup, identifier: str) -> bool:
    name = folder_id(identifier)
    return any((setup.third_party / kind / name).exists() for kind in KINDS)


def _unknown_layout() -> Issue:
    return Issue(Severity.ERROR, "kicad.installed_unknown", UNKNOWN_LAYOUT_TEXT)


def _entry_package(entry) -> InstalledPackage | None:
    """The fields of one raw entry, or None when it lacks package.identifier or current_version."""
    if not isinstance(entry, dict):
        return None
    package = entry.get("package")
    if not isinstance(package, dict):
        return None
    identifier, version = package.get("identifier"), entry.get("current_version")
    if not isinstance(identifier, str) or not identifier or not isinstance(version, str) or not version:
        return None
    return InstalledPackage(
        identifier=identifier,
        name=str(package.get("name", identifier)),
        package_type=str(package.get("type", "")),
        version=version,
        pinned=entry.get("pinned") is True,
        repository_id=str(entry.get("repository_id", "")),
        repository_name=str(entry.get("repository_name", "")),
        install_timestamp=entry["install_timestamp"] if isinstance(entry.get("install_timestamp"), int) else 0,
        official=False,
        present=False,
    )


def read_installed(setup: KicadSetup) -> InstalledFile | Issue:
    """Read KiCad's list of installed add-ons; a missing file is an empty list, an unknown layout is an Issue (D-43)."""
    path = setup.config_dir / INSTALLED_FILE
    if not path.exists():
        return InstalledFile(path, None, {"packages": []}, ())
    source = fsutil.read_source(path)
    if isinstance(source, Issue):
        return source
    try:
        data = json.loads(source.text)
    except json.JSONDecodeError:
        return _unknown_layout()
    if not isinstance(data, dict) or not isinstance(data.get("packages"), list):
        return _unknown_layout()
    found: list[InstalledPackage] = []
    for entry in data["packages"]:
        item = _entry_package(entry)
        if item is None:
            return _unknown_layout()
        found.append(replace(item, official=item.repository_id == setup.repository_id, present=_present(setup, item.identifier)))
    return InstalledFile(path, source, data, tuple(found))


def kicad_package(raw: Mapping) -> dict | Issue:
    """The package as KiCad saves it: the key filter over the list's package, after the required keys are checked (D-43)."""
    def missing(key: str) -> Issue:
        return Issue(
            Severity.ERROR,
            "kicad.package_incomplete",
            f"KiCad's add-on list gives this library without its {key}, so the app cannot record it the way KiCad needs.",
        )

    for key in _REQUIRED_PACKAGE:
        if key not in raw or raw[key] is None:
            return missing(key)
    author = raw["author"]
    if not isinstance(author, dict):
        return missing("author")
    for key in _REQUIRED_AUTHOR:
        if key not in author or author[key] is None:
            return missing(f"author {key}")
    versions = raw["versions"]
    if not isinstance(versions, list):
        return missing("versions")
    cleaned = []
    for version in versions:
        if not isinstance(version, dict):
            return missing("versions")
        for key in _REQUIRED_VERSION:
            if key not in version or version[key] is None:
                return missing(f"version {key}")
        cleaned.append({key: version[key] for key in version if key in VERSION_KEYS})
    package = {key: raw[key] for key in raw if key in PACKAGE_KEYS}
    package["versions"] = cleaned
    return package


def record_entry(package: Mapping, version: str, setup: KicadSetup, *, now: int) -> dict | Issue:
    """The entry KiCad keeps for an installed package: six keys, the install time in whole seconds."""
    filtered = kicad_package(package)
    if isinstance(filtered, Issue):
        return filtered
    return {
        "current_version": version,
        "install_timestamp": int(now),
        "package": filtered,
        "pinned": False,
        "repository_id": setup.repository_id,
        "repository_name": setup.repository_name,
    }


def render(installed: InstalledFile, entries: list[dict]) -> str:
    """The text of installed_packages.json in KiCad's own layout, in the file's own line ending."""
    data = dict(installed.data)
    data["packages"] = sorted(entries, key=lambda entry: entry["package"]["identifier"])
    text = json.dumps(data, indent=4, ensure_ascii=False, sort_keys=True) + "\n"
    if installed.source is not None:
        eol = installed.source.eol
    else:
        eol = "\r\n" if sys.platform == "win32" else "\n"
    return fsutil.normalize_eol(text, eol)


def backup_installed(installed: InstalledFile, *, backup_root: Path | None = None, version: tuple[int, int]) -> Path | Issue | None:
    """Copy the existing file into the app's backups folder (installed_packages/<major.minor>); None when there is no file."""
    if installed.source is None:
        return None
    folder = (backup_root if backup_root is not None else fsutil.default_backup_dir()) / BACKUP_FOLDER / f"{version[0]}.{version[1]}"
    return fsutil.backup_file(installed.path, folder)


def write_installed(installed: InstalledFile, entries: list[dict]) -> Issue | None:
    """Write the list atomically in KiCad's layout, then read it back to see it parses with the same entries."""
    text = render(installed, entries)
    issue = fsutil.atomic_write_text(installed.path, text, bom=installed.source.bom if installed.source is not None else False)
    if issue is not None:
        return issue
    check = fsutil.read_source(installed.path)
    try:
        again = None if isinstance(check, Issue) else json.loads(check.text)
    except json.JSONDecodeError:
        again = None
    if not isinstance(again, dict) or not isinstance(again.get("packages"), list) or len(again["packages"]) != len(entries):
        return Issue(
            Severity.ERROR,
            "kicad.installed_unreadable",
            "KiCad's list of installed add-ons could not be read back after writing it.",
        )
    return None


@dataclass(frozen=True)
class KicadView:
    """What the catalog status reads about KiCad: its setup, the Issue that stopped reading it, the installed entries by identifier."""

    setup: KicadSetup | None
    issue: Issue | None
    installed: Mapping[str, InstalledPackage]


def kicad_view(setup: KicadSetup | Issue, installed: InstalledFile | Issue) -> KicadView:
    """Combine a located setup and a read record into the view the status reads; an Issue in either gives an empty view."""
    if isinstance(setup, Issue):
        return KicadView(None, setup, {})
    if isinstance(installed, Issue):
        return KicadView(setup, installed, {})
    return KicadView(
        setup,
        None,
        {item.identifier: replace(item, present=_present(setup, item.identifier)) for item in installed.packages},
    )
