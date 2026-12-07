"""Find the newest .zip in a folder that holds a part (the Downloads offer, UX-02); stdlib only, no Qt.

Read-only: a zip is judged by the names in its central directory (and in the zips inside it, read from memory),
nothing is unpacked, no file is written and a file that lives only in the cloud is never opened. Opening the
package stays an explicit user action.
"""

import io
import os
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .package import MAX_MEMBERS, hostile_reason, member_kind

# A zip inside the zip is read from memory only up to this size, at most this many of them; a zip inside that is not opened
MAX_NESTED_BYTES = 50 * 1024 * 1024
MAX_NESTED_ZIPS = 5
# Most zips of one folder that are looked into, newest first
MAX_ZIPS_LOOKED_AT = 1000
_KIND_ORDER = ("symbol", "footprint", "model")
# OneDrive and other cloud folders: opening such a file would download it (OFFLINE, RECALL_ON_OPEN, RECALL_ON_DATA_ACCESS)
_CLOUD_ONLY = 0x1000 | 0x40000 | 0x400000
_READ_CHUNK = 1024 * 1024


@dataclass(frozen=True)
class DownloadsOffer:
    """What the Downloads folder offers: the newest zip that holds a part (path None when no zip does)."""

    path: Path | None
    mtime: float
    kinds: tuple[str, ...]  # of symbol, footprint, model: what the zip holds
    any_zip: bool  # the folder holds at least one zip, a part or not


def _open_zip(source) -> zipfile.ZipFile:
    """The one place a zip is opened, so a test can see that a cloud-only file never is."""
    return zipfile.ZipFile(source)


def _read_capped(zf: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int) -> bytes | None:
    """The bytes of one member, counting the real bytes while they are read; None when they pass the limit."""
    chunks: list[bytes] = []
    total = 0
    with zf.open(info) as src:
        while True:
            chunk = src.read(_READ_CHUNK)
            if not chunk:
                return b"".join(chunks)
            total += len(chunk)
            if total > limit:
                return None
            chunks.append(chunk)


def _is_project(name: str) -> bool:
    """True for a KiCad project file; macOS resource-fork debris (__MACOSX/ or a ._ name) never counts."""
    parts = name.replace("\\", "/").split("/")
    if any(p.casefold() == "__macosx" for p in parts) or parts[-1].startswith("._"):
        return False
    return parts[-1].casefold().endswith(".kicad_pro")


def _judge(infos: list[zipfile.ZipInfo], kinds: set[str]) -> tuple[bool, list[zipfile.ZipInfo]] | None:
    """Add the kinds the names hold; return (a project is in it, the nested zips), or None when the zip is no part.

    A hostile name or an encrypted member is refused by the intake, so such a zip is never offered.
    """
    project = False
    nested: list[zipfile.ZipInfo] = []
    for info in infos:
        if info.is_dir():
            continue
        name = info.filename
        if hostile_reason(name, info) is not None or info.flag_bits & 0x1:
            return None
        kind = member_kind(name)
        if kind == "zip":
            nested.append(info)
        elif kind is not None:
            kinds.add(kind)
        elif _is_project(name):
            project = True
    return project, nested


def holds_part(path: Path, cancelled: Callable[[], bool] | None = None) -> tuple[str, ...]:
    """The kinds a zip holds (symbol, footprint, 3D model, in that order), or () when it is no part.

    A part needs a symbol and a footprint and no KiCad project (.kicad_pro), in the zip itself or in a zip one level
    down inside it. The names come from the central directory; a zip inside is read from memory (at most 5 of them,
    each at most 50 MB by its header and by the bytes really read, a zip inside that is not opened). Any doubt, a
    damaged, encrypted, oversized or vanished zip, more than package.MAX_MEMBERS entries (the intake refuses it as
    well), a nested zip over the limit, means "no part". Never raises, never writes.
    """
    try:
        kinds: set[str] = set()
        with _open_zip(path) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_MEMBERS:
                return ()
            judged = _judge(infos, kinds)
            if judged is None:
                return ()
            project, nested = judged
            if len(nested) > MAX_NESTED_ZIPS:
                return ()
            members = len(infos)
            for info in nested:
                if (cancelled is not None and cancelled()) or info.file_size > MAX_NESTED_BYTES:
                    return ()
                data = _read_capped(zf, info, MAX_NESTED_BYTES)
                if data is None:
                    return ()
                with _open_zip(io.BytesIO(data)) as inner:
                    inner_infos = inner.infolist()
                    members += len(inner_infos)
                    if members > MAX_MEMBERS:
                        return ()
                    inner_judged = _judge(inner_infos, kinds)
                if inner_judged is None:
                    return ()
                project = project or inner_judged[0]
        if project or "symbol" not in kinds or "footprint" not in kinds:
            return ()
        return tuple(kind for kind in _KIND_ORDER if kind in kinds)
    except Exception:  # noqa: BLE001  a damaged zip raises many kinds of error; every one of them means "no part"
        return ()


def _list_zips(folder: Path) -> list[tuple[float, str, Path, bool]] | None:
    """(mtime, name, path, cloud only) of every .zip file directly in folder; None for a missing or unreadable folder."""
    found: list[tuple[float, str, Path, bool]] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                try:
                    if not entry.name.casefold().endswith(".zip") or not entry.is_file():
                        continue
                    info = entry.stat()
                    cloud_only = bool(getattr(info, "st_file_attributes", 0) & _CLOUD_ONLY)
                    found.append((info.st_mtime, entry.name, Path(entry.path), cloud_only))
                except OSError:
                    continue
    except OSError:
        return None
    return found


def newest_zip(folder: Path) -> tuple[Path, float] | None:
    """The newest .zip directly in folder and its mtime (no part check); goes when the import window uses newest_part_zip."""
    zips = _list_zips(folder)
    if not zips:
        return None
    mtime, _name, path, _cloud = max(zips, key=lambda item: item[0])
    return path, mtime


def newest_part_zip(folder: Path, cancelled: Callable[[], bool] | None = None) -> DownloadsOffer:
    """The newest .zip directly in folder that holds a part (see holds_part), judged by its names alone.

    Not recursive; the extension match ignores case and folders named like a zip do not count. The newest zips are
    looked into first, two with one time in the order of their names, at most 1000 of them; a cloud-only file is
    never opened. A missing or unreadable folder, or no part, gives an offer with no path; cancelled ends the search.
    """
    zips = _list_zips(folder)
    if not zips:
        return DownloadsOffer(None, 0.0, (), False)
    zips.sort(key=lambda item: (-item[0], item[1]))
    for mtime, _name, path, cloud_only in zips[:MAX_ZIPS_LOOKED_AT]:
        if cancelled is not None and cancelled():
            break
        if cloud_only:
            continue
        kinds = holds_part(path, cancelled)
        if kinds:
            return DownloadsOffer(path, mtime, kinds, True)
    return DownloadsOffer(None, 0.0, (), True)


def _plural(count: int, unit: str) -> str:
    return f"{count} {unit} ago" if count == 1 else f"{count} {unit}s ago"


def age_text(seconds: float) -> str:
    """Describe an age in whole units: "just now" below a minute (or in the future), then minutes, hours, days."""
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return _plural(int(seconds // 60), "minute")
    if seconds < 86400:
        return _plural(int(seconds // 3600), "hour")
    return _plural(int(seconds // 86400), "day")
