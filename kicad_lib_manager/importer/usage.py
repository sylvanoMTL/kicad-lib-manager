"""Who uses a footprint or a 3D model of Custom, read from the disk (Phase 22, GIT-01, PART-02; D-02, D-10, D-11, D-14).

Qt-free and git-free. One place answers "may this file go?" for the commit gate, Delete Part, Replace Part and the
import's own warnings. The answer is read from the library files at the moment of the question, never from a saved
scan (RESEARCH Pitfall 9), and it includes parts that take their footprint from a parent symbol (`extends`).

The safety rule that matters most: anything that cannot be read in full counts as a possible user of every file.
A symbol library or footprint file over the size or node cap, damaged or not readable, and a folder that cannot be
listed, are `unread` entries, and `users_after` reports every one of them for every file it is asked about. A
caller deletes, overwrites or commits away a file only when `FileUsers.in_use` is False, so when in doubt the file
is kept (T-22-55).

Every `*.kicad_sym` and every `*.kicad_mod` in a `.pretty` folder anywhere below Custom is read, as a scan of the
collection lists them (a walk of the whole folder, `.git` left out). A link or junction to a folder is never followed
out of Custom and counts as `unread`, and so does a folder reached twice, so a nested library is never ignored.

Links and model names compare with letter case folded, because KiCad on Windows finds the file either way. No path is
ever built from link text (Pitfall 10): a footprint link is compared with the names the folders list, and a model
name is compared with the names found in footprint files.

A footprint can name one 3D model in many ways, so a model path is read as text the way KiCad reads it (_ModelRule):
every form of a variable, `.` and `..` and both slashes. A path that is shown to lie elsewhere is no user. A path that
is not (a variable of the user's own, the project folder, an absolute or relative path) is a user when its last part
is the file's name: doubt keeps the file (plan 22-27).

`overrides` maps a path to the bytes it will hold (None: the file will be gone), so one function answers for a plan
that is not written yet, and for what a commit will hold.
"""

import hashlib
import os
import re
import threading
import unicodedata
from collections import OrderedDict
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .. import kicad_files
from ..atomic_check import CUSTOM_MODEL_PREFIX
from ..catalog.curated import CURATED
from ..catalog.manifest import load as load_catalog_record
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
    """The users of one file: the names to show (parts, or `the footprint X`) and what could not be read.

    refs are the parts behind the first names, in the same order, with their libraries.
    """

    parts: tuple[str, ...] = ()
    unread: tuple[str, ...] = ()
    refs: tuple[PartRef, ...] = field(default=(), compare=False)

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


def _folded(text: str) -> str:
    """A link or path for comparing: letter case, blanks around it and the way accents are stored do not matter."""
    return unicodedata.normalize("NFC", text).strip().casefold()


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
        (ref.name, frozenset(_folded(value) for value in _footprint_values(ref, index)))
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


# -- reading Custom --------------------------------------------------------------------------------------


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


def _folder_id(folder: Path) -> tuple[int, int] | None:
    """The identity of a folder on its volume, so a folder reached twice is noticed; None when the volume gives none."""
    try:
        found = os.stat(folder)
    except OSError:
        return None
    return (found.st_dev, found.st_ino) if found.st_ino else None


def _kind(entry: os.DirEntry) -> str:
    """folder, linked (a link or junction to a folder), file, or unknown (the entry cannot be told apart)."""
    try:
        linked = entry.is_symlink() or entry.is_junction()
        folder = entry.is_dir()
    except OSError:
        return "unknown"
    if folder:
        return "linked" if linked else "folder"
    return "file"


def _rel(layout: RepoLayout, path: Path) -> str:
    """The path relative to Custom in posix form; the file name alone for a path outside it."""
    try:
        return Path(path).relative_to(layout.custom_dir).as_posix()
    except ValueError:
        return Path(path).name


def _inside(layout: RepoLayout, path: Path) -> bool:
    return _key(path).startswith(_key(layout.custom_dir) + os.sep)


def _folder_label(layout: RepoLayout, folder: Path) -> str:
    """What the user calls a folder that could not be listed: the Symbols and Footprints folders by their names, else the path."""
    try:
        parts = Path(folder).relative_to(layout.custom_dir).parts
    except ValueError:
        parts = (Path(folder).name,)
    if not parts:
        return f"the {layout.custom_dir.name} folder"
    symbols, footprints = layout.symbols_dir.name.casefold(), layout.footprints_dir.name.casefold()
    if len(parts) == 1 and parts[0].casefold() == symbols:
        return _SYMBOLS_FOLDER
    if len(parts) == 1 and parts[0].casefold() == footprints:
        return _FOOTPRINTS_FOLDER
    if len(parts) == 2 and parts[0].casefold() == footprints and parts[1].casefold().endswith(_PRETTY_SUFFIX):
        return f"the footprint library {parts[1][: -len(_PRETTY_SUFFIX)]}"
    return f"the folder {'/'.join(parts)}"


@dataclass(frozen=True)
class _Tree:
    """Every symbol library and footprint file found below Custom, and what the walk could not enter."""

    symbols: tuple[Path, ...] = ()
    footprints: tuple[Path, ...] = ()
    unread: tuple[str, ...] = ()


def _walk(layout: RepoLayout) -> _Tree:
    """Walk Custom the way a scan of the collection does: every folder, only `.git` left out.

    A folder that cannot be listed, a folder reached a second time, a link or junction to a folder (it is never
    followed out of Custom) and an entry that cannot be told apart are `unread`, never skipped in silence. A Custom
    that does not exist has nothing in it.
    """
    root = layout.custom_dir
    symbols: list[Path] = []
    footprints: list[Path] = []
    unread: list[str] = []
    seen: set[tuple[int, int]] = set()
    stack = [root]
    while stack:
        folder = stack.pop()
        folder_id = _folder_id(folder)
        if folder_id is not None:
            if folder_id in seen:
                unread.append(_folder_label(layout, folder))
                continue
            seen.add(folder_id)
        try:
            with os.scandir(folder) as handle:
                entries = list(handle)
        except FileNotFoundError:
            if folder == root:
                return _Tree()
            unread.append(_folder_label(layout, folder))
            continue
        except OSError:
            unread.append(_folder_label(layout, folder))
            continue
        in_pretty = folder.name.casefold().endswith(_PRETTY_SUFFIX)
        for entry in entries:
            if entry.name == ".git":
                continue
            kind = _kind(entry)
            path = Path(entry.path)
            if kind == "folder":
                stack.append(path)
            elif kind == "file":
                lowered = entry.name.casefold()
                if lowered.endswith(_SYMBOL_SUFFIX):
                    symbols.append(path)
                elif in_pretty and lowered.endswith(_FOOTPRINT_SUFFIX):
                    footprints.append(path)
            else:
                unread.append(_folder_label(layout, path))
    return _Tree(tuple(symbols), tuple(footprints), tuple(dict.fromkeys(unread)))


Overrides = Mapping[Path, bytes | None]


def _normal(overrides: Overrides | None) -> dict[str, tuple[Path, bytes | None]]:
    return {_key(path): (Path(path), data) for path, data in (overrides or {}).items()}


@dataclass(frozen=True)
class _Library:
    stem: str
    rel: str  # path relative to Custom, posix
    direct: bool  # the file is directly in Custom/Symbols
    label: str  # the stem, or rel when another library has the same stem
    links: tuple[tuple[str, frozenset[str]], ...] | None  # None: could not be read


@dataclass(frozen=True)
class _Footprint:
    library: str  # the .pretty folder's stem
    name: str
    label: str  # the name, or the path relative to Custom when another footprint file has the same name
    models: tuple[str, ...] | None  # None: could not be read


def _merged(
    found: tuple[Path, ...], overrides: dict[str, tuple[Path, bytes | None]], layout: RepoLayout, wanted: Callable[[Path], bool]
) -> list[tuple[Path, bytes | None | str]]:
    """The files that will exist as (path, override bytes or "" when the disk is to be read), the overrides applied."""
    paths = {_key(p): p for p in found}
    for key, (path, data) in overrides.items():
        if not _inside(layout, path) or not wanted(path):
            continue
        if data is None:
            paths.pop(key, None)
        else:
            paths[key] = path
    return [
        (path, overrides[key][1] if key in overrides else "")
        for key, path in sorted(paths.items(), key=lambda item: (_rel(layout, item[1].parent).casefold(), item[1].stem.casefold(), item[1].name))
    ]


def holds_links(rel: str) -> bool:
    """True for a path relative to Custom that this module reads: a .kicad_sym anywhere, or a .kicad_mod in a .pretty folder."""
    lowered = rel.casefold()
    if lowered.endswith(_SYMBOL_SUFFIX):
        return True
    parent = lowered.rpartition("/")[0].rpartition("/")[2]
    return lowered.endswith(_FOOTPRINT_SUFFIX) and parent.endswith(_PRETTY_SUFFIX)


def _symbol_libraries(layout: RepoLayout, overrides: dict[str, tuple[Path, bytes | None]], tree: _Tree) -> list[_Library]:
    """Every .kicad_sym below Custom as it will be (the overrides applied), read and parsed under the caps."""
    wanted = lambda path: path.name.casefold().endswith(_SYMBOL_SUFFIX)  # noqa: E731
    files = _merged(tree.symbols, overrides, layout, wanted)
    stems = [path.name[: -len(_SYMBOL_SUFFIX)] for path, _ in files]
    libraries = []
    for (path, given), stem in zip(files, stems):
        data = _read(path) if given == "" else given
        links = _cached("symbols", data, _symbol_links) if data is not None else None
        rel = _rel(layout, path)
        shared = sum(1 for other in stems if other.casefold() == stem.casefold()) > 1
        libraries.append(_Library(stem, rel, _key(path.parent) == _key(layout.symbols_dir), rel if shared else stem, links))
    return libraries


def _footprint_files(layout: RepoLayout, overrides: dict[str, tuple[Path, bytes | None]], tree: _Tree) -> list[_Footprint]:
    """Every .kicad_mod in a .pretty folder below Custom as it will be (the overrides applied)."""
    wanted = lambda path: path.name.casefold().endswith(_FOOTPRINT_SUFFIX) and path.parent.name.casefold().endswith(_PRETTY_SUFFIX)  # noqa: E731
    files = _merged(tree.footprints, overrides, layout, wanted)
    names = [path.name[: -len(_FOOTPRINT_SUFFIX)].casefold() for path, _ in files]
    footprints = []
    for (path, given), folded in zip(files, names):
        data = _read(path) if given == "" else given
        models = _cached("footprints", data, _footprint_models) if data is not None else None
        name = path.name[: -len(_FOOTPRINT_SUFFIX)]
        label = _rel(layout, path) if names.count(folded) > 1 else name
        footprints.append(_Footprint(path.parent.name[: -len(_PRETTY_SUFFIX)], name, label, models))
    return footprints


# -- the questions ---------------------------------------------------------------------------------------


def _skipped(library: _Library, name: str, skip: tuple[str, str] | None) -> bool:
    """True when this part of this library file is the skip. skip names a library by its stem when the file is
    directly in Custom/Symbols, or by its path relative to Custom (exactly) for any other file."""
    return skip is not None and name == skip[1] and (skip[0] == library.rel or (library.direct and skip[0] == library.stem))


def _users_of_link(libraries: Iterable[_Library], link: str, skip: tuple[str, str] | None) -> list[PartRef]:
    folded = _folded(link)
    found: list[PartRef] = []
    for library in libraries:
        for name, links in library.links or ():
            ref = PartRef(library.label, name)
            if folded in links and not _skipped(library, name, skip) and ref not in found:
                found.append(ref)
    return found


def _unread_libraries(libraries: Iterable[_Library], tree: _Tree) -> tuple[str, ...]:
    return (*tree.unread, *(library.label for library in libraries if library.links is None))


# The four ways KiCad reads a variable in a path: ${X}, $(X), %X% (Windows) and $X
_VARIABLE = r"\$\{([^}]*)\}|\$\(([^)]*)\)|%([^%/]+)%|\$(\w+)"
_LEADING_VARIABLE_RE = re.compile(rf"(?:{_VARIABLE})(?=/|$)")
_ANY_VARIABLE_RE = re.compile(r"\$\{[^}]*\}|\$\([^)]*\)|%[^%/]+%|\$\w+")
_CUSTOM_VARIABLE = CUSTOM_MODEL_PREFIX[2:-2].casefold()
_COLLECTION_VARIABLE = "kicad_lib_github"
# The folders KiCad itself installs or downloads into. KIPRJMOD is not one of them: a project can be anywhere.
_KICAD_FOLDER_RE = re.compile(r"kicad\d+_(?:3dmodel|footprint|symbol|template|design_block)_dir|kicad\d+_3rd_party|kisys3dmod|kisysmod")
_EMBEDDED_PREFIX = "kicad-embed://"  # the model is inside the footprint file


def _segments(path: str, base: tuple[str, ...] = ()) -> tuple[str, ...] | None:
    """base plus the folders and the name of path, `.` and `..` followed; None when path climbs above base's start."""
    found = list(base)
    for piece in path.split("/"):
        if piece == "..":
            if not found:
                return None
            found.pop()
            continue
        piece = piece.rstrip(" .")  # Windows drops blanks and dots at the end of a name; `.` is the folder itself
        if piece:
            found.append(piece)
    return tuple(found)


def _may_be(piece: str, name: str) -> bool:
    """True when one part of a model path is name, or holds a variable that can make it name."""
    if piece == name:
        return True
    fixed = _ANY_VARIABLE_RE.split(piece)
    return len(fixed) > 1 and re.fullmatch(".*".join(re.escape(text) for text in fixed), name, re.DOTALL) is not None


class _ModelRule:
    """Whether the model path a footprint holds names a file below Custom/3DModels (T-22-67).

    Text only: a path from a footprint file can name a share on the network, so it is never looked up. The collection's
    own two variables are followed as the app sets them. A path below a folder of KiCad or of a library the catalog
    installed lies outside Custom. Everything else is in doubt and counts when its last part is the file's name.
    """

    def __init__(self, layout: RepoLayout):
        try:
            parts = layout.models_dir.relative_to(layout.repo_root).parts
        except ValueError:
            parts = layout.models_dir.parts[-2:]
        self._models = tuple(_folded(part) for part in parts)
        recorded = load_catalog_record(layout.repo_root)  # a record that cannot be read proves nothing about a variable
        entries = (*CURATED, *(() if isinstance(recorded, Issue) else recorded.libraries))
        self._catalog = frozenset(name.casefold() for entry in entries for name in entry.vars)

    def names(self, text: str, model: str) -> bool:
        """True when the model path text names, or may name, the file model (a path relative to 3DModels)."""
        path = _folded(text.replace("\\", "/"))
        wanted = _segments(_folded(model.replace("\\", "/")))
        if not path or not wanted or path.startswith(_EMBEDDED_PREFIX):
            return False
        lead = _LEADING_VARIABLE_RE.match(path)
        if lead is not None:
            name = next(group for group in lead.groups() if group is not None).strip()
            rest = path[lead.end():]
            where = None
            if not _ANY_VARIABLE_RE.search(rest):  # a second variable can lead anywhere
                where = _segments(rest, self._models if name == _CUSTOM_VARIABLE else ())
            if where is not None and name in (_CUSTOM_VARIABLE, _COLLECTION_VARIABLE):
                return where == (*self._models, *wanted)
            if where is not None and (_KICAD_FOLDER_RE.fullmatch(name) or name in self._catalog):
                return False
        last = re.split(r"[/:]", path)[-1].rstrip(" .")  # `:` ends the search path names of older KiCad versions
        return _may_be(last, wanted[-1])


def symbols_linking(
    layout: RepoLayout,
    link: str,
    *,
    skip: tuple[str, str] | None = None,
    overrides: Overrides | None = None,
) -> LinkScan:
    """Every symbol of every .kicad_sym below Custom whose own or inherited Footprint is link (letter case ignored).

    skip is (library, symbol) of a part to leave out: the library is its stem when the file is directly in
    Custom/Symbols, else its path relative to Custom; a library of the same stem in another folder is no skip.
    overrides give the bytes a library will hold (None: gone) instead of the disk. The library of a found part is
    its stem, or its path relative to Custom when two libraries share a stem. unread names every library that is
    over the byte or node cap, damaged or not readable (also one that does not mention the link), and every folder
    of Custom that could not be listed or is a link.
    """
    tree = _walk(layout)
    libraries = _symbol_libraries(layout, _normal(overrides), tree)
    return LinkScan(tuple(_users_of_link(libraries, link, skip)), _unread_libraries(libraries, tree))


def _model_users(footprints: Iterable[_Footprint], model: str, rule: _ModelRule) -> list[_Footprint]:
    return [fp for fp in footprints if fp.models is not None and any(rule.names(text, model) for text in fp.models)]


def _unread_footprints(footprints: Iterable[_Footprint], tree: _Tree) -> tuple[str, ...]:
    return (*tree.unread, *(f"the footprint {fp.label}" for fp in footprints if fp.models is None))


def footprints_linking_model(layout: RepoLayout, model: str, *, overrides: Overrides | None = None) -> LinkScan:
    """Every footprint below Custom (in any .pretty folder) that names the 3D model (a path relative to 3DModels, letter case ignored).

    found holds PartRef(footprint library, footprint name); unread names every footprint file that could not be
    read in full and every folder of Custom that could not be listed or is a link.
    """
    tree = _walk(layout)
    footprints = _footprint_files(layout, _normal(overrides), tree)
    return LinkScan(
        tuple(PartRef(fp.library, fp.label) for fp in _model_users(footprints, model, _ModelRule(layout))),
        _unread_footprints(footprints, tree),
    )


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
    """`Library:Name` of a footprint file in a .pretty folder anywhere below Custom; None for any other path."""
    folder = path.parent
    if (
        not _inside(layout, path)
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

    The users are read from every symbol library and footprint file below Custom, in any subfolder, the way a scan
    of the collection lists them. overrides maps a path to the bytes it will hold (None: gone), so the same call
    answers for a replace or a delete that is not written yet, and for what a commit will hold. skip = (library,
    symbol) is a part to leave out (see symbols_linking for how the library is named): it is no user, and a
    footprint whose only part is skip is no user of a 3D model. skip answers "does anyone else use it", which is
    what a file overwritten in place needs. A file that is to be DELETED is always asked about without skip: the
    overrides already hold the part as it will be, and the replaced part is a user of what it links then (T-22-67).
    A model path that cannot be shown to name another file counts (_ModelRule). A footprint no part links is a user of
    its 3D model (`the footprint X`). Every entry that could not be read is in `unread` of every file asked
    about, so FileUsers.in_use is the one thing to test. A path that is neither a footprint file nor a file below
    3DModels has no users.
    """
    normal = _normal(overrides)
    tree = _walk(layout)
    libraries = _symbol_libraries(layout, normal, tree)
    symbol_unread = _unread_libraries(libraries, tree)
    footprints: list[_Footprint] | None = None
    rule: _ModelRule | None = None
    result: dict[Path, FileUsers] = {}
    for path in files:
        link = _footprint_link(layout, path)
        if link is not None:
            found = _users_of_link(libraries, link, skip)
            result[path] = FileUsers(tuple(_display(found)), symbol_unread, tuple(found))
            continue
        model = _relative_to_models(layout, path)
        if model is None:
            result[path] = FileUsers()
            continue
        if footprints is None or rule is None:
            footprints, rule = _footprint_files(layout, normal, tree), _ModelRule(layout)
        refs: list[PartRef] = []
        bare: list[str] = []
        for fp in _model_users(footprints, model, rule):
            link = f"{fp.library}:{fp.name}"
            if not _users_of_link(libraries, link, None):
                bare.append(sanitize_line(f"the footprint {fp.label}"))
            refs.extend(ref for ref in _users_of_link(libraries, link, skip) if ref not in refs)
        unread = tuple(dict.fromkeys((*symbol_unread, *_unread_footprints(footprints, tree))))
        result[path] = FileUsers((*_display(refs), *bare), unread, tuple(refs))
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
