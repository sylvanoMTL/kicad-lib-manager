"""KiCad's own add-on bookkeeping: its settings folder, its add-on folder and installed_packages.json (Phase 17, D-38 to D-49).

Reads KiCad's newest settings folder (kicad_common.json, kicad.json) and the list of installed add-ons
(installed_packages.json), and writes only that list, in KiCad's own layout, behind a backup. It never writes
KiCad's library tables, kicad_common.json or kicad.json: KiCad adds and removes its library-list rows itself the
next time it starts (D-46). Qt-free; every function returns a value or an Issue and never raises for a file problem.
"""

import hashlib
import json
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

from .. import fsutil, library_scanner, userdirs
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


def _platform_name(platform: str | None = None) -> str:
    """KiCad's name of a platform (windows, macos or linux) from a sys.platform value."""
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return "windows"
    return "macos" if platform == "darwin" else "linux"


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


_VAR_RE = re.compile(r"KICAD(\d+)_3RD_PARTY")


def _known_documents_folder() -> Path | None:
    """The user's Documents folder as Windows knows it (it can be redirected); None when the lookup fails."""
    try:
        import ctypes

        class _Guid(ctypes.Structure):
            _fields_ = [
                ("Data1", ctypes.c_ulong),
                ("Data2", ctypes.c_ushort),
                ("Data3", ctypes.c_ushort),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
        folder_id = _Guid(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
        path = ctypes.c_void_p()
        shell32, ole32 = ctypes.windll.shell32, ctypes.windll.ole32
        shell32.SHGetKnownFolderPath.argtypes = [
            ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
        ]
        if shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(path)) != 0 or not path.value:
            return None
        try:
            return Path(ctypes.wstring_at(path.value))
        finally:
            ole32.CoTaskMemFree(path)
    except (OSError, AttributeError, ValueError):
        return None


def documents_folder(*, environ: Mapping[str, str] | None = None, platform: str | None = None) -> Path | None:
    """The folder KiCad calls Documents, where its default add-on folder lives (KiCad's own rule, D-42, D-49).

    While the scratch switch is set it is the scratch folder's documents folder, whatever else is set. Otherwise
    KICAD_DOCUMENTS_HOME, else Windows' known Documents folder (the home folder's Documents when that fails),
    ~/Documents on macOS, and XDG_DATA_HOME or ~/.local/share elsewhere.
    """
    scratch = userdirs.documents_base()
    if scratch is not None:
        return scratch
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    override = environ.get("KICAD_DOCUMENTS_HOME")
    if override:
        return Path(override)
    try:
        home = Path.home()
    except (RuntimeError, OSError):
        home = None
    if platform == "win32":
        return _known_documents_folder() or (home / "Documents" if home is not None else None)
    if platform == "darwin":
        return home / "Documents" if home is not None else None
    data = environ.get("XDG_DATA_HOME")
    if data:
        return Path(data)
    return home / ".local" / "share" if home is not None else None


def _inside(path: Path, folder: Path) -> bool:
    try:
        resolved, base = path.resolve(), folder.resolve()
    except (OSError, RuntimeError):
        return False
    return resolved == base or base in resolved.parents


def _addon_folder(
    config_vars: Mapping[str, object], major: int, minor: int, environ: Mapping[str, str], platform: str
) -> tuple[Path, str] | None:
    """The add-on folder and where it came from: KiCad's settings, a settings entry of another version, the environment, the default."""
    scratch = userdirs.scratch_root()
    exact = f"KICAD{major}_3RD_PARTY"

    def usable(value) -> Path | None:
        if not isinstance(value, str) or not value or not Path(value).is_absolute():
            return None
        path = Path(value)
        # While the scratch switch is set a folder outside it is ignored: a copied real settings file could name one (D-49)
        return path if scratch is None or _inside(path, scratch) else None

    found = usable(config_vars.get(exact))
    if found is not None:
        return found, "settings"
    others = sorted(
        (int(m.group(1)), key) for key in config_vars if (m := _VAR_RE.fullmatch(key)) is not None and key != exact
    )
    for _, key in reversed(others):
        found = usable(config_vars.get(key))
        if found is not None:
            return found, "settings-other-version"
    found = usable(environ.get(exact))
    if found is not None:
        return found, "environment"
    documents = documents_folder(environ=environ, platform=platform)
    if documents is None:
        return None
    return documents / "KiCad" / f"{major}.{minor}" / "3rdparty", "default"


def _pcm_settings(config_dir: Path) -> tuple[bool, bool, str, str]:
    """(lib_auto_add, lib_auto_remove, lib_prefix, repository name) from kicad.json; KiCad's defaults for anything missing."""
    auto_add, auto_remove, prefix, name = True, True, DEFAULT_PREFIX, OFFICIAL_NAME
    source = fsutil.read_source(config_dir / SETTINGS_FILE)
    if isinstance(source, Issue):
        return auto_add, auto_remove, prefix, name
    try:
        data = json.loads(source.text)
    except json.JSONDecodeError:
        return auto_add, auto_remove, prefix, name
    section = data.get("pcm") if isinstance(data, dict) else None
    if not isinstance(section, dict):
        return auto_add, auto_remove, prefix, name
    if isinstance(section.get("lib_auto_add"), bool):
        auto_add = section["lib_auto_add"]
    if isinstance(section.get("lib_auto_remove"), bool):
        auto_remove = section["lib_auto_remove"]
    if isinstance(section.get("lib_prefix"), str):
        prefix = section["lib_prefix"]
    repositories = section.get("repositories")
    for item in repositories if isinstance(repositories, list) else ():
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            item_name, item_url = item[0], item[1]
        elif isinstance(item, dict):
            item_name, item_url = item.get("name"), item.get("url")
        else:
            continue
        if item_url == OFFICIAL_URL and isinstance(item_name, str) and item_name:
            name = item_name
            break
    return auto_add, auto_remove, prefix, name


def locate(*, config_base: Path | None = None, environ: Mapping[str, str] | None = None, platform: str | None = None) -> KicadSetup | Issue:
    """Find KiCad's newest settings folder and its add-on folder, or the Issue that says what was not found (D-42).

    Only the newest settings folder is used. The add-on folder is, in this order, KICAD<major>_3RD_PARTY in
    kicad_common.json, any other KICAD<digits>_3RD_PARTY there, the same-named environment variable, else
    <Documents>/KiCad/<major.minor>/3rdparty. Nothing is written or created.
    """
    environ = os.environ if environ is None else environ
    config_dir = library_scanner.find_kicad_config_dir(config_base)
    parsed = library_scanner.parse_version(config_dir.name) if config_dir is not None else None
    if config_dir is None or parsed is None:
        return Issue(
            Severity.ERROR,
            "kicad.not_found",
            "KiCad's settings were not found. Start KiCad once, then reopen the catalog.",
        )
    major, minor = parsed[0], parsed[1] if len(parsed) > 1 else 0
    config_vars = library_scanner.current_path_vars(config_base=config_base) or {}
    placed = _addon_folder(config_vars, major, minor, environ, sys.platform if platform is None else platform)
    if placed is None:
        return Issue(
            Severity.ERROR,
            "kicad.no_addon_folder",
            "KiCad's add-on folder could not be found, so the app cannot tell where its add-ons go.",
        )
    auto_add, auto_remove, prefix, repository_name = _pcm_settings(config_dir)
    return KicadSetup(
        config_dir=config_dir,
        version=(major, minor),
        third_party=placed[0],
        third_party_from=placed[1],
        lib_auto_add=auto_add,
        lib_auto_remove=auto_remove,
        lib_prefix=prefix,
        repository_id=repository_id(OFFICIAL_URL),
        repository_name=repository_name,
        platform=_platform_name(platform),
    )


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
    """Copy the existing file into the app's backups folder (installed_packages/<major.minor>); None when there is no file.

    After a good copy only the newest BACKUPS_KEPT are kept; an old backup that cannot be deleted is left (a warning
    at most, never a failure of this backup).
    """
    if installed.source is None:
        return None
    folder = (backup_root if backup_root is not None else fsutil.default_backup_dir()) / BACKUP_FOLDER / f"{version[0]}.{version[1]}"
    made = fsutil.backup_file(installed.path, folder)
    if not isinstance(made, Issue):
        fsutil.prune_backups(folder, INSTALLED_FILE, BACKUPS_KEPT)
    return made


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
