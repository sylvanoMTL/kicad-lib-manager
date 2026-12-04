"""The one name of a library in the catalog (Phase 17 plan 21; CAT-01).

A curated library keeps its friendly name ("SparkFun"), a library added by web address is "{owner}/{repo}"
("4ms/4ms-kicad-lib", never its folder name "4ms-4ms-kicad-lib"), and a folder the record does not list keeps its
folder name. The list, the Details heading, every catalog page and every line the catalog writes take the name
from here. Qt-free.
"""

from collections.abc import Collection
from pathlib import Path

from ..models import Issue
from . import urls
from . import curated as curated_list
from .curated import CuratedEntry
from .manifest import THIRD_PARTY_DIR, CatalogEntry, Manifest, path_vars


def display_name(
    id: str,
    entry: CatalogEntry | None = None,
    *,
    url: str | None = None,
    curated: Collection[CuratedEntry] | None = None,
) -> str:
    """The name to show for a library id: the name recorded when it was added, else the curated name (letter case of
    the id ignored), else owner/repo, else the id.

    The recorded name keeps one name for the library in the window, the trees and the log, also offline (D-33).
    owner/repo comes from the web address of the catalog entry, or from url when a repository is only checked and
    has no entry yet. An address that is not a GitHub repository (a file:// address of a test) and an id with
    nothing known about it give the id. curated None means the list as it is when the function runs (D-44).
    """
    if curated is None:
        curated = curated_list.CURATED
    if entry is not None and entry.name:
        return entry.name
    key = id.casefold()
    for known in curated:
        if known.id.casefold() == key:
            return known.name
    address = url if url is not None else (entry.url if entry is not None else "")
    if address:
        ref = urls.parse_github_url(address, allow_file=True)
        if not isinstance(ref, Issue) and ref.owner:
            return f"{ref.owner}/{ref.repo}"
    return id


def source_names(mf: Manifest, *, curated: Collection[CuratedEntry] | None = None) -> dict[str, str]:
    """Every curated id and every listed entry id mapped to its display name (curated None: the list as it is now)."""
    if curated is None:
        curated = curated_list.CURATED
    mapping = {known.id: known.name for known in curated}
    for entry in mf.libraries:
        mapping[entry.id] = display_name(entry.id, entry, curated=curated)
    return mapping


def path_var_owners(
    root: Path, mf: Manifest, *, curated: Collection[CuratedEntry] | None = None
) -> dict[str, tuple[str, str]]:
    """Every path variable the catalog gives to KiCad mapped to (the catalog name of its library, that library's folder).

    The keys are exactly the variables manifest.path_vars gives for the record: it is called per entry, so a
    name or folder its rules refuse is left out, and a variable two libraries both set belongs to the one
    path_vars lets win (entries in id order). The folder is root/ThirdParty/<id> with forward slashes. The
    path-variables dialog reads the name and the folder from here; nothing is read from disk. Qt-free.
    """
    base = str(root).replace("\\", "/")
    owners: dict[str, tuple[str, str]] = {}
    for entry in sorted(mf.libraries, key=lambda e: e.id.casefold()):
        label = display_name(entry.id, entry, curated=curated)
        folder = f"{base}/{THIRD_PARTY_DIR}/{entry.id}"
        for name in path_vars(root, [entry]):
            owners[name] = (label, folder)
    return owners
