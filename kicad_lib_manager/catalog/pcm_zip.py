"""Unpack the library folders of a KiCad add-on package zip into a staging tree (Phase 17, D-43).

Only the four library folders (symbols, footprints, 3dmodels, resources) are unpacked, each into
dest/<kind>/<rest>; folder entries, files in the zip's root (metadata.json) and every other top folder are left
out. A target that does not resolve inside dest refuses the whole package, and dest is removed on any failure.
Plan 17-30 adds the remaining checks (member and size limits, hostile names, duplicates, path length) behind
the same signature. Qt-free.
"""

import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .. import fsutil
from ..models import Issue, Severity
from . import kicad_pcm


@dataclass(frozen=True)
class Extracted:
    """What was unpacked: the library folders found, the number of files and their bytes, and non-fatal warnings."""

    kinds: tuple[str, ...]
    files: int
    bytes: int
    warnings: tuple[Issue, ...]


def _refused(reason: str) -> Issue:
    return Issue(
        Severity.ERROR,
        "catalog.zip_refused",
        f"The downloaded package was refused ({reason}), so nothing was added.",
    )


def _clean(dest: Path) -> None:
    fsutil.remove_tree(dest, inside=dest.parent)


def extract_checked(
    zip_path: Path,
    dest: Path,
    *,
    install_size: int | None = None,
    longest_base: int = 0,
) -> Extracted | Issue:
    """Unpack the library folders of zip_path into dest; an Issue (and no dest) when anything is wrong."""
    dest = Path(dest)
    try:
        base = dest.resolve()
        found: set[str] = set()
        files = total = 0
        with zipfile.ZipFile(zip_path) as archive:
            for info in archive.infolist():
                name = info.filename.replace("\\", "/")
                if name.endswith("/"):
                    continue
                parts = name.split("/")
                if len(parts) < 2 or parts[0] not in kicad_pcm.LIBRARY_KINDS:
                    continue
                if any(part in ("", ".", "..") for part in parts):
                    _clean(dest)
                    return _refused("a file name points outside the package")
                target = dest.joinpath(*parts)
                resolved = target.resolve()
                if base not in resolved.parents:
                    _clean(dest)
                    return _refused("a file would land outside the folder it belongs in")
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as source, open(target, "wb") as out:
                    shutil.copyfileobj(source, out)
                found.add(parts[0])
                files += 1
                total += info.file_size
    except (zipfile.BadZipFile, OSError) as e:
        _clean(dest)
        return _refused(getattr(e, "strerror", None) or "it is not a readable zip file")
    kinds = tuple(kind for kind in kicad_pcm.LIBRARY_KINDS if kind in found)
    return Extracted(kinds, files, total, ())
