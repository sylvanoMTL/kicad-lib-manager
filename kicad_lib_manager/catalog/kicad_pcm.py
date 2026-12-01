"""KiCad's own add-on bookkeeping: its settings folder, its add-on folder and installed_packages.json (Phase 17, D-38 to D-49).

Reads KiCad's newest settings folder (kicad_common.json, kicad.json) and the list of installed add-ons
(installed_packages.json), and writes only that list, in KiCad's own layout, behind a backup. It never writes
KiCad's library tables, kicad_common.json or kicad.json: KiCad adds and removes its library-list rows itself the
next time it starts (D-46). It also holds KiCad's rules for choosing a version of a listed package: the order of
versions, which are compatible, which one is installed and which one an update goes to (D-47), and the plain reason
a listing cannot be installed. Qt-free; every function returns a value or an Issue and never raises for a file problem.
"""

import hashlib
import ipaddress
import json
import os
import re
import sys
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from urllib.parse import urlsplit

from .. import fsutil, kicad_files, library_scanner, userdirs
from ..models import Issue, Severity
from . import validate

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
# folder_id of an identifier that passes IDENTIFIER_RE: one plain folder name, no separator, drive or dot (WR-03)
_FOLDER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}")

_REQUIRED_PACKAGE = (
    "name", "description", "description_full", "identifier", "type", "author", "license", "resources", "versions",
)
_REQUIRED_AUTHOR = ("name", "contact")
_REQUIRED_VERSION = ("version", "status", "kicad_version")

UNKNOWN_LAYOUT_TEXT = "KiCad's list of installed add-ons has a layout this app does not know, so the app does not change it."

# Why a listed library cannot be installed (D-47)
NO_VERSION_TEXT = "KiCad's add-on list names no version of this library, so there is nothing to install."
NEEDS_KICAD_TEXT = "Every version of this library needs a newer KiCad than {version}."
NOT_FOR_KICAD_TEXT = "No version of this library works with KiCad {version}."
NOT_FOR_SYSTEM_TEXT = "No version of this library is made for this system."
NO_ADDRESS_TEXT = "KiCad's add-on list gives no safe download address for this library, so it cannot be installed."
NO_CHECK_TEXT = (
    "KiCad's add-on list gives no check value (SHA-256) for this library's download, so the app cannot be sure "
    "the file is the right one and does not install it."
)
MAX_TEXT = 300  # the longest text of a version field that is kept
_MAX_PLATFORMS = 20
_SHA_RE = re.compile(r"[0-9A-Fa-f]{64}")
_LEADING_DIGITS = re.compile(r"\s*(\d+)")


def _cleaned(text: str) -> str:
    """text with every control character dropped; a tab or line break becomes a space."""
    return "".join(" " if ch in "\t\n\r" else ch for ch in text if ch in "\t\n\r" or ch.isprintable()).strip()


def _text(value, *, required: bool) -> str | None:
    """The cleaned text of a field; None when it is no text, longer than MAX_TEXT or, if required, empty."""
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        return None
    text = _cleaned(value)
    if len(text) > MAX_TEXT or (required and not text):
        return None
    return text


def _size(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


@dataclass(frozen=True)
class PackageVersion:
    """One version of a package of KiCad's add-on list, with the fields the install and update rules read (D-47)."""

    version: str
    status: str  # stable, testing, development or deprecated
    kicad_version: str  # the oldest KiCad it works with
    kicad_version_max: str = ""  # the newest KiCad it works with, '' for no limit
    platforms: tuple[str, ...] = ()  # lower case; empty for every system
    download_url: str = ""
    download_sha256: str = ""  # lower case, '' when the list gives none (or one that is not 64 hex characters)
    download_size: int | None = None
    install_size: int | None = None
    version_epoch: int = 0
    keep_on_update: bool = False


def _parse_version(item) -> PackageVersion | None:
    if not isinstance(item, Mapping):
        return None
    version = _text(item.get("version"), required=True)
    status = _text(item.get("status"), required=True)
    minimum = _text(item.get("kicad_version"), required=True)
    maximum = _text(item.get("kicad_version_max"), required=False)
    if version is None or status is None or minimum is None or maximum is None or status not in STATUS_ORDER:
        return None
    platforms = item.get("platforms")
    if platforms is None:
        platforms = ()
    if not isinstance(platforms, (list, tuple)) or len(platforms) > _MAX_PLATFORMS:
        return None
    if not all(isinstance(entry, str) and len(entry) <= 30 for entry in platforms):
        return None  # a restriction that cannot be read is never read as "every system"
    url = _text(item.get("download_url"), required=False)
    if url is None or " " in url:
        url = ""
    sha = item.get("download_sha256")
    sha = sha.lower() if isinstance(sha, str) and _SHA_RE.fullmatch(sha) else ""
    epoch = _size(item.get("version_epoch")) or 0
    keep = item.get("keep_on_update")
    return PackageVersion(
        version=version,
        status=status,
        kicad_version=minimum,
        kicad_version_max=maximum,
        platforms=tuple(_cleaned(entry).casefold() for entry in platforms),
        download_url=url,
        download_sha256=sha,
        download_size=_size(item.get("download_size")),
        install_size=_size(item.get("install_size")),
        version_epoch=epoch,
        keep_on_update=keep is True or (isinstance(keep, (list, dict)) and bool(keep)),
    )


def parse_versions(raw) -> tuple[PackageVersion, ...]:
    """The versions of a package as read from the list or from KiCad's record, in their order.

    A version without a text version, status or kicad_version, with a status KiCad does not know or with a
    platform list that cannot be read is skipped; sizes must be whole numbers of at least 0; texts are cleaned
    and kept to MAX_TEXT characters (a download address or check value that is too long or odd reads as missing).
    """
    if not isinstance(raw, (list, tuple)):
        return ()
    return tuple(found for found in (_parse_version(item) for item in raw) if found is not None)


def _dotted(text: str, fill: int) -> tuple[int, int, int]:
    """major, minor and patch of a dotted version, each read like wxAtoi (leading digits, else 0); a missing part is fill."""
    parts = str(text).split(".")
    numbers = []
    for index in range(3):
        if index < len(parts):
            found = _LEADING_DIGITS.match(parts[index])
            numbers.append(int(found.group(1)) if found else 0)
        else:
            numbers.append(fill)
    return numbers[0], numbers[1], numbers[2]


def version_key(version: str, epoch: int = 0) -> tuple[int, int, int, int]:
    """KiCad's order of versions: (epoch, major, minor, patch), a part that is not a number counting as 0."""
    return (epoch, *_dotted(version, 0))


def _sort_key(version: PackageVersion) -> tuple[int, int, int, int]:
    return version_key(version.version, version.version_epoch)


def _newest_first(versions: Iterable[PackageVersion]) -> list[PackageVersion]:
    return sorted(versions, key=_sort_key, reverse=True)


def _fits_kicad(version: PackageVersion, kicad: tuple[int, int, int]) -> bool:
    if _dotted(version.kicad_version, 0) > tuple(kicad):
        return False  # needs a newer KiCad (a missing minor or patch of the minimum counts as 0)
    return not version.kicad_version_max or _dotted(version.kicad_version_max, 999) >= tuple(kicad)


def _fits_system(version: PackageVersion, platform: str) -> bool:
    return not version.platforms or platform.casefold() in {entry.casefold() for entry in version.platforms}


def compatible(version: PackageVersion, kicad: tuple[int, int, int], platform: str) -> bool:
    """KiCad's compatibility rule: the KiCad version is inside the version's range and the system is one it lists (or none)."""
    return _fits_kicad(version, kicad) and _fits_system(version, platform)


def preferred_version(versions: Iterable[PackageVersion], kicad: tuple[int, int, int], platform: str) -> PackageVersion | None:
    """The version to install (D-47): the newest compatible stable one, else the newest compatible testing or development one.

    A deprecated version is never chosen (stricter than KiCad). None when no version is usable.
    """
    usable = [v for v in _newest_first(versions) if v.status != "deprecated" and compatible(v, kicad, platform)]
    return next((v for v in usable if v.status == "stable"), usable[0] if usable else None)


def find_version(current: str, *version_sets: Iterable[PackageVersion]) -> PackageVersion | None:
    """The version called current in the first of version_sets that holds it (the record's own versions come first)."""
    for versions in version_sets:
        found = next((v for v in versions if v.version == current), None)
        if found is not None:
            return found
    return None


def update_version(
    installed_status: str | None,
    current: str,
    versions: Iterable[PackageVersion],
    kicad: tuple[int, int, int],
    platform: str,
    *,
    epoch: int = 0,
) -> PackageVersion | None:
    """The version an update goes to (KiCad's rule), or None for no update.

    The first version, newest first, that is compatible, not deprecated, at least as stable as the installed one
    (installed_status) and newer than current (read with its epoch). None when installed_status is None: the
    installed version is in neither the record nor the list, so nothing is known (D-40).
    """
    if installed_status not in STATUS_ORDER:
        return None
    installed_key = version_key(current, epoch)
    for candidate in _newest_first(versions):
        if (
            candidate.status != "deprecated"
            and STATUS_ORDER[candidate.status] <= STATUS_ORDER[installed_status]
            and compatible(candidate, kicad, platform)
            and _sort_key(candidate) > installed_key
        ):
            return candidate
    return None


def version_label(version: PackageVersion) -> str:
    """'' for a stable version, else what to say next to it: 'testing version' or 'development version'."""
    return "" if version.status == "stable" else f"{version.status} version"


def _safe_https(url: str) -> bool:
    """True for an https address with a DNS host name and no user name, port or odd character (pcm_download checks it again)."""
    if not isinstance(url, str) or any(ord(ch) <= 32 or ord(ch) == 127 or ch == "\\" for ch in url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname
    if parts.scheme != "https" or not host or "@" in parts.netloc or port is not None or "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return True


@dataclass(frozen=True)
class Offer:
    """What the catalog can do with a listed library: the version it would install and why it cannot ('' when it can)."""

    version: PackageVersion | None
    reason: str


def install_reason(versions: Iterable[PackageVersion], setup, installed) -> str:
    """The plain reason a listed library cannot be installed, or '' when it can (D-38, D-47).

    setup and installed are what locate and read_installed gave: an Issue in either is the reason (its text).
    """
    if isinstance(setup, Issue):
        return setup.text
    if isinstance(installed, Issue):
        return installed.text
    kicad = (setup.version[0], setup.version[1], 0)
    shown = f"{setup.version[0]}.{setup.version[1]}"
    usable = [v for v in versions if v.status != "deprecated"]
    if not usable:
        return NO_VERSION_TEXT
    fitting = [v for v in usable if _fits_kicad(v, kicad)]
    if not fitting:
        newer = all(_dotted(v.kicad_version, 0) > kicad for v in usable)
        return (NEEDS_KICAD_TEXT if newer else NOT_FOR_KICAD_TEXT).format(version=shown)
    chosen = preferred_version(fitting, kicad, setup.platform)
    if chosen is None:
        return NOT_FOR_SYSTEM_TEXT
    if not _safe_https(chosen.download_url):
        return NO_ADDRESS_TEXT
    if not chosen.download_sha256:
        return NO_CHECK_TEXT
    return ""


def folder_id(identifier: str) -> str:
    """The name of a package's folder below KiCad's add-on folders: the identifier with every dot as an underscore."""
    return identifier.replace(".", "_")


def valid_identifier(identifier) -> bool:
    """True when identifier follows the add-on list's rule, so its folder_id is one plain folder name (WR-03)."""
    return isinstance(identifier, str) and IDENTIFIER_RE.fullmatch(identifier) is not None


def valid_folder_id(folder) -> bool:
    """True when folder is a folder_id of a valid identifier: one plain folder name (WR-03)."""
    return isinstance(folder, str) and _FOLDER_RE.fullmatch(folder) is not None


def package_folder(third_party: Path, kind: str, folder: str) -> Path | None:
    """<third_party>/<kind>/<folder> when it may be acted on; None otherwise (WR-03).

    folder must be a folder_id of a valid identifier (no separator, drive letter, '..' or empty name), kind one
    of KINDS, and the path must resolve straight inside <third_party>/<kind>: a link or junction on the way (the
    kind folder or the package folder) leads elsewhere and gives None. The folder need not exist.
    """
    if not valid_folder_id(folder) or kind not in KINDS:
        return None
    base = Path(third_party)
    path = base / kind / folder
    try:
        if path.resolve().parent != base.resolve() / kind:
            return None
    except (OSError, RuntimeError, ValueError):
        return None
    return path


def library_names(third_party: Path, folder: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(symbol library stems, footprint library stems) of a package in the add-on folder, each sorted without letter case.

    The symbol libraries are the .kicad_sym files below symbols/<folder>, the footprint libraries the .pretty
    folders below footprints/<folder>, the two KiCad adds rows for (D-39). A folder that is not there, or that
    package_folder refuses (a bad folder name, a path leading outside the add-on folder), gives ().
    """
    def stems(base: Path | None, pattern: str, want_dir: bool) -> tuple[str, ...]:
        if base is None or not base.is_dir():
            return ()
        found = {p.stem for p in base.rglob(pattern) if p.is_dir() == want_dir}
        return tuple(sorted(found, key=lambda name: (name.casefold(), name)))

    third_party = Path(third_party)
    return (
        stems(package_folder(third_party, "symbols", folder), "*.kicad_sym", False),
        stems(package_folder(third_party, "footprints", folder), "*.pretty", True),
    )


SYMBOL_TABLE = "sym-lib-table"
FOOTPRINT_TABLE = "fp-lib-table"


def _table_rows(path: Path) -> list[tuple[str, str]]:
    """(name, uri) of every row of a global library table, read only; an unreadable or missing table gives []."""
    loaded = kicad_files.load(path)
    if isinstance(loaded, Issue):
        return []
    return [(entry.name, entry.uri or "") for entry in kicad_files.lib_table_entries(loaded.root) if entry.name]


def taken_names(setup: KicadSetup) -> frozenset[str]:
    """The row names of KiCad's global sym-lib-table and fp-lib-table in its settings folder (read only, D-46)."""
    return frozenset(
        name for table in (SYMBOL_TABLE, FOOTPRINT_TABLE) for name, _ in _table_rows(setup.config_dir / table)
    )


@dataclass(frozen=True)
class NamesPreview:
    """The names KiCad gives a package's libraries in its lists (D-39), and what the preview says about them.

    symbols and footprints are KiCad's names (prefix + stem); taken are those a row of KiCad's tables already
    uses (KiCad adds a number to them); auto_add is KiCad's setting that adds the rows; collisions are the names
    also used by a KiCad stock library, an Atomic_ or Custom library or another catalog library (CAT-08, D-20).
    """

    prefix: str
    symbols: tuple[str, ...]
    footprints: tuple[str, ...]
    taken: tuple[str, ...]
    auto_add: bool
    collisions: tuple = ()


def _by_name(names) -> tuple[str, ...]:
    return tuple(sorted(set(names), key=lambda name: (name.casefold(), name)))


def names_preview(
    setup: KicadSetup,
    symbols: Iterable[str],
    footprints: Iterable[str],
    *,
    stock_sym: Collection[str] = frozenset(),
    stock_fp: Collection[str] = frozenset(),
    own: Mapping[str, str] | None = None,
    other_catalog: Mapping[str, str] | None = None,
    folder: str = "",
) -> NamesPreview:
    """KiCad's names of the library stems given (lib_prefix + stem) and the names they share with others.

    A symbol name is taken when a row of sym-lib-table has it, a footprint name when a row of fp-lib-table has
    it; with folder (the package's folder name) a row that already points into that package's own folder is not
    counted, because KiCad keeps it. Clashes go through validate.find_collisions; nothing is renamed or refused.
    """
    prefix = setup.lib_prefix
    sym_names = _by_name(prefix + stem for stem in symbols)
    fp_names = _by_name(prefix + stem for stem in footprints)
    taken: set[str] = set()
    for names, table, kind in ((sym_names, SYMBOL_TABLE, "symbols"), (fp_names, FOOTPRINT_TABLE, "footprints")):
        own_part = f"/{kind}/{folder}/" if folder else None
        used = {name for name, uri in _table_rows(setup.config_dir / table) if own_part is None or own_part not in uri}
        taken.update(name for name in names if name in used)
    collisions = validate.find_collisions(
        sym_names,
        fp_names,
        stock_fp=stock_fp,
        stock_sym=stock_sym,
        own=own or {},
        other_catalog=other_catalog or {},
    )
    return NamesPreview(prefix, sym_names, fp_names, _by_name(taken), setup.lib_auto_add, tuple(collisions))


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
    license: str = ""  # the package's licence as KiCad recorded it
    install_size: int | None = None  # the installed version's size on disk in bytes, when the record says
    versions: tuple[PackageVersion, ...] = field(default=(), compare=False)  # the versions the record itself holds


@dataclass(frozen=True)
class InstalledFile:
    """installed_packages.json as read: its path, its source text (None when the file is missing), its data and entries."""

    path: Path
    source: fsutil.SourceText | None
    data: dict = field(compare=False)
    packages: tuple[InstalledPackage, ...]


def _present(setup: KicadSetup, identifier: str) -> bool:
    if not valid_identifier(identifier):
        return False  # never look at a path built from a name that is no folder name (WR-03)
    name = folder_id(identifier)
    return any(
        (folder := package_folder(setup.third_party, kind, name)) is not None and folder.exists() for kind in KINDS
    )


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
    versions = parse_versions(package.get("versions"))
    own = find_version(version, versions)
    licence = package.get("license")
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
        license=_cleaned(licence)[:64] if isinstance(licence, str) else "",
        install_size=own.install_size if own is not None else None,
        versions=versions,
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
    """What the catalog status reads about KiCad.

    setup is where KiCad's settings are (None when they were not found), issue the Issue that stopped reading them,
    installed the entries of KiCad's record by identifier, offers what can be installed of each listed library
    (by identifier), updates the version each installed, listed library can be updated to (by identifier) and
    libraries the (symbol libraries, footprint libraries) count of each installed library package whose folders
    are in the add-on folder (by identifier; D-40). unknown_updates holds the installed, listed, official, unpinned
    library packages whose installed version neither KiCad's record nor KiCad's list knows: no update is known for
    them, and neither is that they are current.
    """

    setup: KicadSetup | None
    issue: Issue | None
    installed: Mapping[str, InstalledPackage]
    offers: Mapping[str, Offer] = field(default_factory=dict)
    updates: Mapping[str, PackageVersion] = field(default_factory=dict)
    libraries: Mapping[str, tuple[int, int]] = field(default_factory=dict)
    # installed, listed, official, unpinned library packages whose installed version is in neither KiCad's record nor
    # KiCad's list: whether a newer version is an update cannot be told (finding 10a of 17-38)
    unknown_updates: frozenset[str] = frozenset()


def kicad_view(setup: KicadSetup | Issue, installed: InstalledFile | Issue, listings: Iterable = ()) -> KicadView:
    """Combine a located setup and a read record, and the listings of KiCad's add-on list, into the view the status reads.

    An Issue in either gives an empty installed mapping; every listing then has an offer whose reason is that
    Issue's text. An update is known for an installed library package of KiCad's official repository that is not
    pinned and whose installed version is in the record or in the list (D-40); when it is in neither, the package
    is in unknown_updates. The libraries of every installed
    library package whose folders exist are counted with library_names (read only). listings are read by
    attribute (identifier, versions), so any object with the fields of addons.Listing will do.
    """
    listings = tuple(listings)
    if isinstance(setup, Issue):
        return KicadView(None, setup, {}, {item.identifier: Offer(None, setup.text) for item in listings}, {})
    kicad = (setup.version[0], setup.version[1], 0)
    offers = {
        item.identifier: Offer(
            preferred_version(getattr(item, "versions", ()), kicad, setup.platform),
            install_reason(getattr(item, "versions", ()), setup, installed),
        )
        for item in listings
    }
    if isinstance(installed, Issue):
        return KicadView(setup, installed, {}, offers, {})
    records = {item.identifier: replace(item, present=_present(setup, item.identifier)) for item in installed.packages}
    listed = {item.identifier: getattr(item, "versions", ()) for item in listings}
    updates: dict[str, PackageVersion] = {}
    unknown: set[str] = set()
    for identifier, record in records.items():
        if identifier not in listed or not record.official or record.pinned or record.package_type != "library":
            continue
        own = find_version(record.version, record.versions, listed[identifier])  # the record's versions are searched first
        if own is None:
            unknown.add(identifier)  # the installed version is in neither: no update is known, nor that it is current
            continue
        found = update_version(own.status, own.version, listed[identifier], kicad, setup.platform, epoch=own.version_epoch)
        if found is not None:
            updates[identifier] = found
    libraries: dict[str, tuple[int, int]] = {}
    for identifier, record in records.items():
        if record.package_type == "library" and record.present:
            symbols, footprints = library_names(setup.third_party, folder_id(identifier))
            libraries[identifier] = (len(symbols), len(footprints))
    return KicadView(setup, None, records, offers, updates, libraries, frozenset(unknown))


_UPDATE_LINE_NAMES = 4  # the names the update line shows before "and {n} more" (as status.updates_line)


def addon_updates_line(names) -> str | None:
    """The one log line of the startup check of KiCad's add-on list (D-49), or None when no library has an update.

    names are KiCad's names of the installed libraries with a newer version on KiCad's list: the first 4, then
    "and {n} more".
    """
    names = list(names)
    if not names:
        return None
    if len(names) == 1:
        return f"1 library from KiCad's add-on list has an update: {names[0]}"
    shown = ", ".join(names[:_UPDATE_LINE_NAMES])
    if len(names) > _UPDATE_LINE_NAMES:
        shown += f" and {len(names) - _UPDATE_LINE_NAMES} more"
    return f"{len(names)} libraries from KiCad's add-on list have updates: {shown}"
