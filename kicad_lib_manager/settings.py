"""Persistent application settings stored in the platform's standard location.

Windows: %APPDATA%/KiCadExtLibManager/settings.ini
Linux:   ~/.config/KiCadExtLibManager/settings.ini
macOS:   ~/Library/Preferences/KiCadExtLibManager/settings.ini
"""

import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from . import userdirs

_MAX_DEST_HISTORY = 10
_MAX_LIBRARY_RECENT = 10

APP_ORG = "KiCadExtLibManager"
APP_NAME = "settings"


def use_scratch_settings(folder: Path) -> None:
    """Point every QSettings the app builds from now on at <folder>/settings (D-35); call it before the first read."""
    base = Path(folder) / userdirs.SETTINGS_FOLDER
    base.mkdir(parents=True, exist_ok=True)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(base))


def get_settings() -> QSettings:
    return QSettings(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        APP_ORG,
        APP_NAME,
    )


# ── KiCad footprint directory ────────────────────────────────────────

def load_kicad_fp_dir() -> Path | None:
    s = get_settings()
    val = s.value("kicad_fp_dir", "")
    if val:
        p = Path(val)
        if p.is_dir():
            return p
    return None


def save_kicad_fp_dir(path: Path) -> None:
    s = get_settings()
    s.setValue("kicad_fp_dir", str(path))


# ── Scan cache ───────────────────────────────────────────────────────

def scan_cache_folder() -> Path:
    """The folder of the saved scans: scan_cache beside settings.ini (it follows the scratch switch)."""
    return Path(get_settings().fileName()).parent / "scan_cache"


def scan_cache_file(repo_root: Path) -> Path:
    """The saved scan of one repository folder: scan_cache/<hash>.json beside settings.ini, never in the repo."""
    key = hashlib.sha256(os.path.normcase(str(Path(repo_root).resolve())).encode("utf-8")).hexdigest()[:16]
    return scan_cache_folder() / f"{key}.json"


def addon_read_store_file(folder: Path, third_party: Path) -> Path:
    """The kept read of one add-on folder: addons-<hash>.json in folder (the scan_cache folder), never in KiCad's folders."""
    key = hashlib.sha256(os.path.normcase(str(Path(third_party).resolve())).encode("utf-8")).hexdigest()[:16]
    return Path(folder) / f"addons-{key}.json"


# ── Add-on list ──────────────────────────────────────────────────────

def addon_index_file() -> Path:
    """The last copy of KiCad's add-on list: addon_index/packages-v1.json beside settings.ini, never in a collection."""
    return Path(get_settings().fileName()).parent / "addon_index" / "packages-v1.json"


# ── Migration draft ──────────────────────────────────────────────────

def migration_draft_file(repo_root: Path) -> Path:
    """The saved migration draft of one repository: migration_draft/<hash>.json beside settings.ini, never in the repo."""
    key = hashlib.sha256(os.path.normcase(str(Path(repo_root).resolve())).encode("utf-8")).hexdigest()[:16]
    return Path(get_settings().fileName()).parent / "migration_draft" / f"{key}.json"


# ── Import folder ────────────────────────────────────────────────────

def load_import_dir() -> Path | None:
    """The folder the last import was picked from; the stored value is untrusted, so re-check it."""
    s = get_settings()
    val = s.value("import/last_dir", "")
    if val:
        p = Path(str(val))
        if p.is_dir():
            return p
    return None


def save_import_dir(path: Path) -> None:
    s = get_settings()
    s.setValue("import/last_dir", str(path))


# ── Library folder ───────────────────────────────────────────────────

def _text_values(val) -> list[str]:
    """The non-blank text entries of a stored value; QSettings returns a one-item list as a bare str and an empty one as []."""
    if isinstance(val, str):
        val = [val]
    if not isinstance(val, (list, tuple)):
        return []
    return [v for v in val if isinstance(v, str) and v.strip()]


def load_library_root() -> Path | None:
    """The library folder the owner chose; the stored text is untrusted and may name a folder that is gone, so every use goes through check_folder."""
    values = _text_values(get_settings().value("library/root", ""))
    return Path(values[0]) if values else None


def save_library_root(path: Path) -> None:
    get_settings().setValue("library/root", str(path))


def clear_library_root() -> None:
    get_settings().remove("library/root")


def load_library_recent() -> list[str]:
    """The recent library folders, newest first; deleted folders stay in the list, the menu filters them for display."""
    return _text_values(get_settings().value("library/recent", []))


def add_library_recent(path: Path) -> list[str]:
    text = str(path)
    key = os.path.normcase(os.path.normpath(text))
    recent = [r for r in load_library_recent() if os.path.normcase(os.path.normpath(r)) != key]
    recent.insert(0, text)
    recent = recent[:_MAX_LIBRARY_RECENT]
    get_settings().setValue("library/recent", recent)
    return recent


# ── User Guide ───────────────────────────────────────────────────────

def load_help_topic() -> str | None:
    """The page or section the owner last chose in the User Guide; anything but a non-empty text reads as None."""
    val = get_settings().value("help/last_topic", "")
    return val if isinstance(val, str) and val else None


def save_help_topic(key: str) -> None:
    get_settings().setValue("help/last_topic", key)


# ── Destination folder history ────────────────────────────────────────

def load_dest_history() -> list[str]:
    s = get_settings()
    val = s.value("dest_history", [])
    if isinstance(val, str):
        return [val] if val else []
    return list(val) if val else []


def add_dest_to_history(path: str) -> list[str]:
    history = load_dest_history()
    # Move to front if already present, otherwise prepend
    if path in history:
        history.remove(path)
    history.insert(0, path)
    history = history[:_MAX_DEST_HISTORY]
    s = get_settings()
    s.setValue("dest_history", history)
    return history


# ── Window geometry ───────────────────────────────────────────────────

def load_window_geometry() -> QByteArray | None:
    s = get_settings()
    val = s.value("window/geometry")
    if isinstance(val, QByteArray) and not val.isEmpty():
        return val
    return None


def save_window_geometry(geometry: QByteArray) -> None:
    s = get_settings()
    s.setValue("window/geometry", geometry)
