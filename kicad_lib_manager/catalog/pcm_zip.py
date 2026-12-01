"""Check and unpack the library folders of a KiCad add-on package zip into a staging tree (Phase 17; D-43, D-48).

inspect_zip judges every header of the zip before extract_checked writes a byte: hostile or odd names, links,
duplicates, encryption, entry count, sizes, the length of the longest target path. Library packages only: the
folders symbols, footprints, 3dmodels and resources are unpacked; a zip that also holds plugins, colors,
templates or scripts (D-48's code-carrying folders) is refused whole; every other top-level entry (metadata.json,
a readme, docs) is left out, never written, and named in one warning, as KiCad itself ignores it (D-43 as amended
2026-11-30). A zip with no symbols, footprints or 3D models is refused (WR-02). The header checks run on every
entry, left out or not. dest is removed on every refusal. Qt-free.
"""

import zipfile
from dataclasses import dataclass
from pathlib import Path

from .. import fsutil
from ..importer.package import hostile_reason, ratio_exceeded
from ..models import Issue, Severity
from . import kicad_pcm

MAX_MEMBERS = 20_000
MAX_MEMBER_BYTES = 400 * 1024 * 1024
MAX_TOTAL_BYTES = 1536 * 1024 * 1024
MAX_PATH = 259  # the longest path KiCad can open on Windows
_MB = 1024 * 1024
_CODE_FOLDERS = ("plugins", "colors", "templates", "scripts")  # D-48: these carry code or settings the catalog never installs
_DEVICE_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL", *(f"COM{n}" for n in range(1, 10)), *(f"LPT{n}" for n in range(1, 10))}
)
_SHOWN_MAX = 120
_WARN_NAMES = 5
_COPY_CHUNK = 64 * 1024

NOT_LIBRARY_TEXT = (
    "This package also holds plugins, colour themes, templates or scripts. "
    "The catalog installs library packages only, because plugins run code. "
    "Install it with KiCad's Plugin and Content Manager instead."
)
# The folders that make a package a library; resources alone (an icon) installs nothing usable (WR-02)
LIBRARY_CONTENT_KINDS = ("symbols", "footprints", "3dmodels")
NO_LIBRARY_TEXT = "This package holds no symbols, footprints or 3D models, so nothing was added."


@dataclass(frozen=True)
class ZipReport:
    """What the headers of a package zip say: the members to unpack, their kinds, sizes and the entries left out."""

    members: tuple[str, ...]  # zip names of the files to unpack, as they stand in the zip
    kinds: tuple[str, ...]
    declared_bytes: int  # the sum of every entry's declared size, left out or not
    longest_path: int  # the longest target path of an unpacked member (longest_base + len("kind/rest"))
    ignored: tuple[str, ...]  # one name per other top-level entry, sorted


@dataclass(frozen=True)
class Extracted:
    """What was unpacked: the library folders found, the number of files and their bytes, and non-fatal warnings."""

    kinds: tuple[str, ...]
    files: int
    bytes: int
    warnings: tuple[Issue, ...]
    ignored: tuple[str, ...] = ()  # the other top-level entries, left out (the preview's Left out row, finding 11)


def _refused(reason: str) -> Issue:
    return Issue(
        Severity.ERROR,
        "catalog.zip_refused",
        f"The downloaded package was refused ({reason}), so nothing was added.",
    )


def _named(name: str, reason: str) -> Issue:
    shown = repr(name) if len(repr(name)) <= _SHOWN_MAX else repr(name)[:_SHOWN_MAX] + "..."
    return Issue(
        Severity.ERROR,
        "catalog.zip_refused",
        f"This package holds a file named {shown}, which is {reason}, so nothing of it was unpacked.",
    )


def no_library() -> Issue:
    """The refusal of a package with no symbols, footprints or 3D models (WR-02)."""
    return Issue(Severity.ERROR, "catalog.zip_no_library", NO_LIBRARY_TEXT)


def _plain(text: str) -> Issue:
    return Issue(Severity.ERROR, "catalog.zip_refused", f"{text}, so nothing of it was unpacked.")


def _clean(dest: Path) -> None:
    fsutil.remove_tree(dest, inside=dest.parent)


def _is_link(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def _name_reason(parts: list[str]) -> str | None:
    """KiCad's own rules for one entry name, as parts: an empty part, a part ending in '.' or ' ', a device name."""
    for part in parts:
        if part == "":
            return "a name with an empty part"
        if part.endswith((".", " ")):
            return "a name with a part ending in a dot or a space"
        if part.split(".")[0].upper() in _DEVICE_NAMES:
            return "a Windows device name"
    return None


def _total_limit(install_size: int | None) -> int:
    """The most bytes the whole package may declare: 1.1 x the list's install size + 1 MB, never above the hard cap."""
    if not install_size or install_size < 0:
        return MAX_TOTAL_BYTES
    return min(install_size * 11 // 10 + _MB, MAX_TOTAL_BYTES)


def _ignored_text(names: tuple[str, ...]) -> str:
    shown = ", ".join(names[:_WARN_NAMES])
    rest = len(names) - _WARN_NAMES
    tail = f" and {rest} more" if rest > 0 else ""
    return f"Left out of the package because KiCad does not read it: {shown}{tail}."


def inspect_zip(
    zip_path: Path,
    *,
    install_size: int | None = None,
    longest_base: int = 0,
) -> ZipReport | Issue:
    """Judge every header of zip_path before anything is written; an Issue for the first reason to refuse it.

    install_size is the size on disk the add-on list gives (None when unknown); longest_base is the length of
    the path in front of "kind/rest" in the place the files will land.
    """
    try:
        with zipfile.ZipFile(zip_path) as archive:
            infos = archive.infolist()
    except (zipfile.BadZipFile, OSError) as e:
        return _refused(getattr(e, "strerror", None) or "it is not a readable zip file")
    if len(infos) > MAX_MEMBERS:
        return _plain(f"This package holds more than {MAX_MEMBERS:,} entries")
    limit = _total_limit(install_size)
    seen: set[str] = set()
    members: list[str] = []
    found: set[str] = set()
    ignored: set[str] = set()
    declared = longest = 0
    for info in infos:
        name = info.filename
        reason = hostile_reason(name, info)
        normal = name.replace("\\", "/")
        parts = normal[:-1].split("/") if normal.endswith("/") else normal.split("/")
        reason = reason or _name_reason(parts)
        if reason is not None:
            return _named(name, reason)
        if info.flag_bits & 0x1:
            return _named(name, "encrypted")
        if not info.is_dir():
            key = "/".join(parts).casefold()
            if key in seen:
                return _named(name, "in the package more than once (letters compared without case)")
            seen.add(key)
            if info.file_size > MAX_MEMBER_BYTES:
                return _plain(f"This package holds a file larger than {MAX_MEMBER_BYTES // _MB} MB")
            declared += info.file_size
            if declared > limit:
                return _plain("This package is larger than KiCad's list says it should be")
            if ratio_exceeded(info.file_size, info.compress_size):
                return _named(name, "packed far smaller than it is, which is how a zip bomb looks")
        top = parts[0]
        if top.casefold() in _CODE_FOLDERS:
            return Issue(Severity.ERROR, "catalog.zip_not_library", NOT_LIBRARY_TEXT)
        if top in kicad_pcm.LIBRARY_KINDS and len(parts) >= 2:
            if info.is_dir():
                continue
            length = longest_base + len("/".join(parts))
            if length > MAX_PATH:
                return Issue(
                    Severity.ERROR,
                    "catalog.zip_refused",
                    f"A file of this package would get a path of {length} characters, more than the {MAX_PATH} "
                    "KiCad can open on Windows, so nothing of it was unpacked. "
                    "Moving KiCad's add-on folder closer to the drive root would let it fit.",
                )
            longest = max(longest, length)
            members.append(name)
            found.add(top)
        elif len(parts) == 1 and top in kicad_pcm.LIBRARY_KINDS and info.is_dir():
            continue  # the library folder's own entry
        else:
            ignored.add(top)  # a root file, another folder, or a file named like a library folder
    kinds = tuple(kind for kind in kicad_pcm.LIBRARY_KINDS if kind in found)
    if not any(kind in LIBRARY_CONTENT_KINDS for kind in kinds):
        return no_library()  # nothing to install: refused before a byte is unpacked (WR-02)
    return ZipReport(tuple(members), kinds, declared, longest, tuple(sorted(ignored)))


def _copy_counted(source, out, allowed: int) -> int | None:
    """Copy source to out; the bytes written, or None when more than allowed arrived."""
    written = 0
    while True:
        chunk = source.read(_COPY_CHUNK)
        if not chunk:
            return written
        written += len(chunk)
        if written > allowed:
            return None
        out.write(chunk)


def extract_checked(
    zip_path: Path,
    dest: Path,
    *,
    install_size: int | None = None,
    longest_base: int = 0,
) -> Extracted | Issue:
    """Unpack the library folders of zip_path into dest; an Issue (and no dest) when anything is wrong."""
    dest = Path(dest)
    report = inspect_zip(zip_path, install_size=install_size, longest_base=longest_base)
    if isinstance(report, Issue):
        _clean(dest)
        return report
    limit = _total_limit(install_size)
    files = total = 0
    try:
        base = dest.resolve()
        with zipfile.ZipFile(zip_path) as archive:
            for name in report.members:
                info = archive.getinfo(name)
                parts = name.replace("\\", "/").split("/")
                target = dest.joinpath(*parts)
                if base not in target.resolve().parents:
                    _clean(dest)
                    return _named(name, "a place outside the folder it belongs in")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, open(target, "wb") as out:
                    written = _copy_counted(source, out, min(info.file_size, limit - total))
                if written is None:
                    _clean(dest)
                    return _named(name, "bigger than its header says")
                files += 1
                total += written
    except (zipfile.BadZipFile, OSError) as e:
        _clean(dest)
        return _refused(getattr(e, "strerror", None) or "it is not a readable zip file")
    if dest.exists() and any(_is_link(p) for p in dest.rglob("*")):
        _clean(dest)
        return _plain("This package unpacked a link to another place")
    warnings: tuple[Issue, ...] = ()
    if report.ignored:
        warnings = (Issue(Severity.WARNING, "catalog.zip_ignored", _ignored_text(report.ignored)),)
    return Extracted(report.kinds, files, total, warnings, tuple(report.ignored))
