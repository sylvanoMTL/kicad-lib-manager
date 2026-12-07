"""Who uses a footprint or a 3D model of Custom, read from the disk (Phase 22, GIT-01, PART-02; D-02, D-10, D-11, D-14).

Qt-free and git-free. One place answers "may this file go?" for the commit gate, Delete Part, Replace Part and the
import's own warnings. The answer is read from the library files at the moment of the question, never from a saved
scan (RESEARCH Pitfall 9), and it includes parts that take their footprint from a parent symbol (`extends`).

The safety rule that matters most: anything that cannot be read in full counts as a possible user of every file.
A symbol library or footprint file over the size or node cap, damaged or not readable, and a folder that cannot be
listed, are `unread` entries, and `users_after` reports every one of them for every file it is asked about. A
caller deletes, overwrites or commits away a file only when `FileUsers.in_use` is False, so when in doubt the file
is kept (T-22-55).

Links and model names compare with letter case folded, because KiCad on Windows finds the file either way. No path is
ever built from link text (Pitfall 10): a footprint link is compared with the names the folders list, and a model
name is compared with the names found in footprint files.

`overrides` maps a path to the bytes it will hold (None: the file will be gone), so one function answers for a plan
that is not written yet, and for what a commit will hold.
"""

import hashlib
import os
import threading
from collections import OrderedDict
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .. import kicad_files
from ..atomic_check import CUSTOM_MODEL_PREFIX
from ..models import Issue
from .commit_plan import sanitize_line
from .layout import RepoLayout
from .package import MAX_KICAD_TEXT_BYTES, MAX_KICAD_TEXT_NODES

_SYMBOL_SUFFIX = ".kicad_sym"
_FOOTPRINT_SUFFIX = ".kicad_mod"
_PRETTY_SUFFIX = ".pretty"
_SYMBOLS_FOLDER = "the Symbols folder"
_FOOTPRINTS_FOLDER = "the Footprints folder"
_NAMES_SHOWN = 3
_CACHE_SIZE = 512


@dataclass(frozen=True)
class PartRef:
    """A part (or, for a footprint that links a 3D model, a footprint) and the library that holds it."""

    library: str
    part: str


@dataclass(frozen=True)
class LinkScan:
    """What a search for the users of one link found, and everything it could not read."""

    found: tuple[PartRef, ...] = ()
    unread: tuple[str, ...] = ()


@dataclass(frozen=True)
class FileUsers:
    """The users of one file: the names to show (parts, or `the footprint X`) and what could not be read."""

    parts: tuple[str, ...] = ()
    unread: tuple[str, ...] = ()

    @property
    def in_use(self) -> bool:
        """True when a part uses the file or something that might could not be read: the file must stay."""
        return bool(self.parts or self.unread)


# -- what a symbol or footprint says about its links, cached by the content ------------------------------


_MISSING = object()
_cache: OrderedDict[tuple[str, str], object] = OrderedDict()
_cache_lock = threading.Lock()


def _cached(kind: str, data: bytes, build: Callable[[bytes], object]) -> object:
    """build(data), kept in a bounded cache by the SHA-256 of the bytes, so the same bytes are parsed once."""
    key = (kind, hashlib.sha256(data).hexdigest())
    with _cache_lock:
        hit = _cache.get(key, _MISSING)
        if hit is not _MISSING:
            _cache.move_to_end(key)
            return hit
    value = build(data)
    with _cache_lock:
        _cache[key] = value
        _cache.move_to_end(key)
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return value


def footprint_of(ref: kicad_files.SymbolRef, index: dict[str, kicad_files.SymbolRef]) -> str:
    """The Footprint value a symbol uses: its own, else the nearest extends ancestor that declares one."""
    seen = {ref.name}
    current: kicad_files.SymbolRef | None = ref
    while current is not None:
        prop = kicad_files.find_property(current.node, "Footprint")
        if prop is not None:
            return prop.value
        parent = kicad_files.extends_name(current.node)
        if parent is None or parent in seen:
            return ""
        seen.add(parent)
        current = index.get(parent)
    return ""


def _footprint_values(ref: kicad_files.SymbolRef, index: dict[str, kicad_files.SymbolRef]) -> list[str]:
    """Every Footprint value of the nearest symbol of the extends chain that declares one (a repeated field counts)."""
    seen = {ref.name}
    current: kicad_files.SymbolRef | None = ref
    while current is not None:
        values = [p.value for p in kicad_files.list_properties(current.node) if p.name == "Footprint"]
        if values:
            return values
        parent = kicad_files.extends_name(current.node)
        if parent is None or parent in seen:
            return []
        seen.add(parent)
        current = index.get(parent)
    return []


def _parse(data: bytes, name: str) -> kicad_files.Node | None:
    try:
        loaded = kicad_files.parse_bytes(data, name, max_nodes=MAX_KICAD_TEXT_NODES)
    except (MemoryError, RecursionError, ValueError):
        return None
    return None if isinstance(loaded, Issue) else loaded.root


def _symbol_links(data: bytes) -> tuple[tuple[str, frozenset[str]], ...] | None:
    """(part name, casefolded Footprint links) for every symbol of a library; None when it cannot be parsed."""
    root = _parse(data, "library.kicad_sym")
    if root is None:
        return None
    index: dict[str, kicad_files.SymbolRef] = {}
    for ref in kicad_files.find_symbols(root):
        index.setdefault(ref.name, ref)
    return tuple(
        (ref.name, frozenset(value.casefold() for value in _footprint_values(ref, index)))
        for ref in kicad_files.find_symbols(root)
    )


def _footprint_models(data: bytes) -> tuple[str, ...] | None:
    """The model path of every (model ...) of every top-level footprint; None when the file cannot be parsed."""
    root = _parse(data, "footprint.kicad_mod")
    if root is None:
        return None
    found: list[str] = []
    for node in root.children:
        if node.head in ("footprint", "module"):
            found.extend(model.path for model in kicad_files.find_models(node))
    return tuple(found)


# -- reading the folders ---------------------------------------------------------------------------------


def _key(path: Path | str) -> str:
    return os.path.normcase(os.path.abspath(path))


def _read(path: Path) -> bytes | None:
    """The bytes of a file; None when it cannot be read or is over the size cap (never a partial read)."""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_KICAD_TEXT_BYTES + 1)
    except (OSError, MemoryError):
        return None
    return None if len(data) > MAX_KICAD_TEXT_BYTES else data


def _is_dir(entry: os.DirEntry, default: bool) -> bool:
    try:
        return entry.is_dir()
    except OSError:
        return default


def _entries(folder: Path, suffix: str, *, folders: bool) -> tuple[list[Path], bool]:
    """The entries of a folder whose name ends with suffix (letter case ignored), as the folder lists them.

    folders=False wants the entries that are not folders (a failed check counts as a file, so it is read and
    fails there); folders=True wants the folders (a failed check counts as a folder, so listing it fails).
    A folder that does not exist has none and listed is True; any other failure is listed False.
    """
    found: list[Path] = []
    try:
        with os.scandir(folder) as handle:
            for entry in handle:
                if entry.name.casefold().endswith(suffix) and _is_dir(entry, folders) == folders:
                    found.append(Path(entry.path))
    except FileNotFoundError:
        return [], True
    except OSError:
        return [], False
    found.sort(key=lambda p: (p.name.casefold(), p.name))
    return found, True


Overrides = Mapping[Path, bytes | None]


def _normal(overrides: Overrides | None) -> dict[str, tuple[Path, bytes | None]]:
    return {_key(path): (Path(path), data) for path, data in (overrides or {}).items()}


@dataclass(frozen=True)
class _Library:
    stem: str
    links: tuple[tuple[str, frozenset[str]], ...] | None  # None: could not be read


@dataclass(frozen=True)
class _Footprint:
    library: str
    name: str
    models: tuple[str, ...] | None  # None: could not be read


def _symbol_libraries(layout: RepoLayout, overrides: dict[str, tuple[Path, bytes | None]]) -> tuple[list[_Library], list[str]]:
    """Every .kicad_sym of Custom/Symbols as it will be (the overrides applied), and what could not be read."""
    listed, ok = _entries(layout.symbols_dir, _SYMBOL_SUFFIX, folders=False)
    unread = [] if ok else [_SYMBOLS_FOLDER]
    folder = _key(layout.symbols_dir)
    paths = {_key(p): p for p in listed}
    for key, (path, data) in overrides.items():
        if _key(path.parent) != folder or not path.name.casefold().endswith(_SYMBOL_SUFFIX):
            continue
        if data is None:
            paths.pop(key, None)
        else:
            paths[key] = path
    libraries = []
    for key, path in sorted(paths.items(), key=lambda item: (item[1].name.casefold(), item[1].name)):
        data = overrides[key][1] if key in overrides else _read(path)
        links = _cached("symbols", data, _symbol_links) if data is not None else None
        libraries.append(_Library(path.name[: -len(_SYMBOL_SUFFIX)], links))
    return libraries, unread


def _footprint_files(layout: RepoLayout, overrides: dict[str, tuple[Path, bytes | None]]) -> tuple[list[_Footprint], list[str]]:
    """Every .kicad_mod of every .pretty folder of Custom/Footprints as it will be, and what could not be read."""
    prettys, ok = _entries(layout.footprints_dir, _PRETTY_SUFFIX, folders=True)
    unread = [] if ok else [_FOOTPRINTS_FOLDER]
    footprints_key = _key(layout.footprints_dir)
    files: dict[str, Path] = {}
    for pretty in prettys:
        names, listed = _entries(pretty, _FOOTPRINT_SUFFIX, folders=False)
        if not listed:
            unread.append(f"the footprint library {pretty.name[: -len(_PRETTY_SUFFIX)]}")
        files.update({_key(p): p for p in names})
    for key, (path, data) in overrides.items():
        folder = path.parent
        if (
            _key(folder.parent) != footprints_key
            or not folder.name.casefold().endswith(_PRETTY_SUFFIX)
            or not path.name.casefold().endswith(_FOOTPRINT_SUFFIX)
        ):
            continue
        if data is None:
            files.pop(key, None)
        else:
            files[key] = path
    footprints = []
    for key, path in sorted(files.items(), key=lambda item: (item[1].parent.name.casefold(), item[1].stem.casefold(), item[1].name)):
        data = overrides[key][1] if key in overrides else _read(path)
        models = _cached("footprints", data, _footprint_models) if data is not None else None
        footprints.append(_Footprint(path.parent.name[: -len(_PRETTY_SUFFIX)], path.name[: -len(_FOOTPRINT_SUFFIX)], models))
    return footprints, unread


# -- the questions ---------------------------------------------------------------------------------------


def _users_of_link(libraries: Iterable[_Library], link: str, skip: tuple[str, str] | None) -> list[PartRef]:
    folded = link.casefold()
    found: list[PartRef] = []
    for library in libraries:
        for name, links in library.links or ():
            ref = PartRef(library.stem, name)
            if folded in links and (library.stem, name) != skip and ref not in found:
                found.append(ref)
    return found


def _unread_libraries(libraries: Iterable[_Library], folder: list[str]) -> tuple[str, ...]:
    return (*folder, *(library.stem for library in libraries if library.links is None))


def _model_matches(text: str, folded_model: str) -> bool:
    """True when a footprint's model path names the 3D model (letter case and slash direction ignored)."""
    path = text.replace("\\", "/").casefold()
    prefix = CUSTOM_MODEL_PREFIX.casefold()
    if path.startswith(prefix):
        return path[len(prefix):] == folded_model
    return path.endswith("/3dmodels/" + folded_model)


def symbols_linking(
    layout: RepoLayout,
    link: str,
    *,
    skip: tuple[str, str] | None = None,
    overrides: Overrides | None = None,
) -> LinkScan:
    """Every symbol of Custom/Symbols whose own or inherited Footprint is link (letter case ignored).

    skip is (library, symbol) of a part to leave out; overrides give the bytes a library will hold (None: gone)
    instead of the disk. unread names every library that is over the byte or node cap, damaged or not readable
    (also one that does not mention the link), and the folder when it cannot be listed.
    """
    libraries, folder = _symbol_libraries(layout, _normal(overrides))
    return LinkScan(tuple(_users_of_link(libraries, link, skip)), _unread_libraries(libraries, folder))


def footprints_linking_model(layout: RepoLayout, model: str, *, overrides: Overrides | None = None) -> LinkScan:
    """Every footprint of Custom/Footprints that names the 3D model (a path relative to 3DModels, letter case ignored).

    found holds PartRef(footprint library, footprint name); unread names every footprint file or folder that could
    not be read in full.
    """
    footprints, folder = _footprint_files(layout, _normal(overrides))
    folded = model.replace("\\", "/").casefold()
    found = tuple(
        PartRef(fp.library, fp.name)
        for fp in footprints
        if fp.models is not None and any(_model_matches(text, folded) for text in fp.models)
    )
    unread = (*folder, *(f"the footprint {fp.name}" for fp in footprints if fp.models is None))
    return LinkScan(found, unread)


def _display(refs: Iterable[PartRef]) -> list[str]:
    """The names to show: the part name, with its library when two found parts share a name."""
    refs = list(refs)
    counts: dict[str, int] = {}
    for ref in refs:
        counts[ref.part] = counts.get(ref.part, 0) + 1
    return [
        sanitize_line(f"{ref.part} ({ref.library})" if counts[ref.part] > 1 else ref.part)
        for ref in refs
    ]


def _relative_to_models(layout: RepoLayout, path: Path) -> str | None:
    base = _key(layout.models_dir) + os.sep
    key = _key(path)
    if not key.startswith(base):
        return None
    return os.path.abspath(path)[len(base):].replace(os.sep, "/")


def _footprint_link(layout: RepoLayout, path: Path) -> str | None:
    """`Library:Name` of a footprint file directly in a .pretty folder of Custom/Footprints; None for any other path."""
    folder = path.parent
    if (
        _key(folder.parent) != _key(layout.footprints_dir)
        or not folder.name.casefold().endswith(_PRETTY_SUFFIX)
        or not path.name.casefold().endswith(_FOOTPRINT_SUFFIX)
    ):
        return None
    return f"{folder.name[: -len(_PRETTY_SUFFIX)]}:{path.name[: -len(_FOOTPRINT_SUFFIX)]}"


def users_after(
    layout: RepoLayout,
    files: Collection[Path],
    overrides: Overrides | None,
    *,
    skip: tuple[str, str] | None = None,
) -> dict[Path, FileUsers]:
    """Who uses each footprint or 3D model of files, in the state the overrides describe.

    overrides maps a path to the bytes it will hold (None: gone), so the same call answers for a replace or a
    delete that is not written yet, and for what a commit will hold. skip = (library, symbol) is the part being
    replaced or deleted: it is no user, and a footprint whose only part is skip is no user of a 3D model. A
    footprint no part links is a user of its 3D model (`the footprint X`). Every entry that could not be read is in
    `unread` of every file asked about, so FileUsers.in_use is the one thing to test. A path that is neither a
    footprint file nor a file below 3DModels has no users.
    """
    normal = _normal(overrides)
    libraries, folder = _symbol_libraries(layout, normal)
    symbol_unread = _unread_libraries(libraries, folder)
    footprints: tuple[list[_Footprint], list[str]] | None = None
    result: dict[Path, FileUsers] = {}
    for path in files:
        link = _footprint_link(layout, path)
        if link is not None:
            result[path] = FileUsers(tuple(_display(_users_of_link(libraries, link, skip))), symbol_unread)
            continue
        model = _relative_to_models(layout, path)
        if model is None:
            result[path] = FileUsers()
            continue
        if footprints is None:
            footprints = _footprint_files(layout, normal)
        folded = model.casefold()
        refs: list[PartRef] = []
        bare: list[str] = []
        for fp in footprints[0]:
            if fp.models is None or not any(_model_matches(text, folded) for text in fp.models):
                continue
            linked = _users_of_link(libraries, f"{fp.library}:{fp.name}", None)
            if not linked:
                bare.append(sanitize_line(f"the footprint {fp.name}"))
            refs.extend(ref for ref in linked if (ref.library, ref.part) != skip and ref not in refs)
        unread = (*symbol_unread, *footprints[1], *(f"the footprint {fp.name}" for fp in footprints[0] if fp.models is None))
        result[path] = FileUsers((*_display(refs), *bare), unread)
    return result


# -- the sentences ---------------------------------------------------------------------------------------


def _list(items: Iterable[str]) -> str:
    shown = [sanitize_line(item) for item in items]
    if len(shown) <= _NAMES_SHOWN:
        return shown[0] if len(shown) == 1 else f"{', '.join(shown[:-1])} and {shown[-1]}"
    return f"{', '.join(shown[:_NAMES_SHOWN])} and {len(shown) - _NAMES_SHOWN} more"


def still_used_text(file: str, users: FileUsers) -> str:
    """The reason a ticked deletion of file cannot be committed (UI-SPEC section 4b): a part still uses it, or a library could not be read."""
    name = sanitize_line(file)
    if users.parts:
        verb = "uses" if len(users.parts) == 1 else "use"
        return f"{name} was deleted, but {_list(users.parts)} still {verb} it."
    where = _list(users.unread)
    pronoun = "it" if len(users.unread) == 1 else "them"
    return f"{name} was deleted, but {where} could not be read, so a part in {pronoun} may still use it. Repair {where} or untick this row."


def now_used_text(file: str, users: FileUsers) -> str:
    """The refusal at the click of Delete Part or Replace Part when file gained a user, or a library became unreadable, since the question."""
    name = sanitize_line(file)
    if users.parts:
        return f"Another part now uses {name}. Nothing was changed. Rescan the libraries, then try again."
    return f"{_list(users.unread)} could not be read, so {name} may still be in use. Nothing was changed. Rescan the libraries, then try again."
