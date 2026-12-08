"""Hard post-write checks of an install, read back from disk (D-18).

Directory comparisons use exact-case os.listdir results, never an existence probe: Windows
ignores letter case there, so an exists() call would pass a link that is wrong on Linux.
Every check re-reads its files; nothing is taken from the bytes the plan carries.
"""

import os
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

from ..collection import STAGING_DIR, THIRD_PARTY_DIR
from ..kicad_files import (
    LoadedFile,
    footprint_name,
    find_models,
    find_property,
    find_symbols,
    load,
)
from ..models import Issue, Severity
from ..sexpr import Node, quote, unquote
from .layout import RepoLayout
from .plan import MODEL_DIR_VAR, FileOp, InstallPlan, ToolContext

_DIGITS = re.compile(r"(\d+)")
_WURTH_PREFIX = "WurthElektronik:"  # the legacy submodule folder, searched while it exists
_FLAT_LABELS = ("", "KiCad:")  # own, extra and stock folders are flat; third-party layouts nest


def _err(code: str, text: str) -> Issue:
    return Issue(Severity.ERROR, code, text)


def _listing(folder) -> set[str]:
    try:
        return set(os.listdir(folder))
    except OSError:
        return set()


def _listed_file(base: Path, relative: str) -> bool:
    """True when every segment of the posix path relative is in an exact-case listing below base."""
    folder = base
    parts = [p for p in relative.split("/") if p]
    if not parts:
        return False
    for part in parts:
        if part not in _listing(folder):
            return False
        folder = folder / part
    return True


def _linked_footprint(plan: InstallPlan, library: LoadedFile) -> tuple[LoadedFile | None, list[Issue]]:
    """Resolve the symbol's Footprint field to a footprint file on disk."""
    symbol = next(s for s in find_symbols(library.root) if s.name == plan.symbol_name)
    prop = find_property(symbol.node, "Footprint")
    value = prop.value if prop is not None else ""
    expected = plan.footprint_link or ""
    if value != expected:
        return None, [_err("verify.link_unresolved", f"The Footprint field of {plan.symbol_name} is {value!r}, expected {expected!r}")]
    lib, _, name = value.partition(":")
    pretty = f"{lib}.pretty"
    if plan.footprint_library != plan.pretty_path.stem:
        # D-16: an official link points into KiCad's own footprints; the exact-case listing is the only proof
        official = plan.tools.kicad_footprints_dir
        if official is None or pretty not in _listing(official) or f"{name}.kicad_mod" not in _listing(official / pretty):
            return None, [_err("verify.link_unresolved", f"{value} is not in KiCad's footprints")]
        pretty_dir = official / pretty
    else:
        if pretty not in _listing(plan.layout.footprints_dir):
            return None, [_err("verify.link_unresolved", f"{value} points to {pretty}, which is not in Custom/Footprints")]
        pretty_dir = plan.layout.footprints_dir / pretty
        if f"{name}.kicad_mod" not in _listing(pretty_dir):
            return None, [_err("verify.link_unresolved", f"{value} points to {name}.kicad_mod, which is not in {pretty}")]
    loaded = load(pretty_dir / f"{name}.kicad_mod")
    if isinstance(loaded, Issue):
        return None, [_err("verify.parse_failed", loaded.text)]
    ref = footprint_name(loaded.root)
    if ref is None or ref.name != name:
        found = ref.name if ref is not None else None
        return None, [_err("verify.link_unresolved", f"{name}.kicad_mod holds a footprint named {found!r}, not {name!r}")]
    return loaded, []


def _model_issues(plan: InstallPlan, footprint: LoadedFile) -> list[Issue]:
    """The model the package brought is linked first, and every model file of Custom the footprint names is there.

    The second part also holds for a footprint the plan keeps (plan.model_file is None then): what the part links
    after the install must be complete, whoever wrote it (22-REVIEW CR-02).
    """
    ref = footprint_name(footprint.root)
    models = find_models(ref.node) if ref is not None else []
    if plan.model_file is not None:
        expected = f"{MODEL_DIR_VAR}/{plan.model_file}"
        if not models or models[0].path != expected:
            found = models[0].path if models else None
            return [_err("verify.model_missing", f"The footprint links the model {found!r}, expected {expected!r}")]
    prefix = f"{MODEL_DIR_VAR}/"
    names = dict.fromkeys(model.path[len(prefix):] for model in models if model.path.startswith(prefix))
    return [
        _err("verify.model_missing", f"{name} is not in Custom/3DModels")
        for name in names
        if not _listed_file(plan.layout.models_dir, name)
    ]


def deleted_files_gone(ops: Iterable[FileOp]) -> list[Path]:
    """The files of the `delete` operations that are still on disk, under the spelling the plan named.

    The folder listing (exact spelling) and a link-blind existence probe (the volume's own letter-case rule) must
    both say the file is absent. An empty list is the proof that every deleted file is gone.
    """
    back: list[Path] = []
    for op in ops:
        if op.kind != "delete":
            continue
        path = op.listed_path or op.path
        try:
            listed = path.name in os.listdir(path.parent)
        except FileNotFoundError:
            listed = False
        except OSError:
            back.append(path)  # the folder cannot be listed, so nothing proves the file is gone
            continue
        if listed or os.path.lexists(path):
            back.append(path)
    return back


def verify_install(plan: InstallPlan) -> list[Issue]:
    """Re-read what the install wrote and return an ERROR Issue for every broken promise."""
    issues: list[Issue] = []

    # Every written file must re-parse; the symbol library is always checked
    paths = [op.path for op in plan.ops if op.kind in ("symbol_lib", "footprint")]
    if plan.symbol_lib_path not in paths:
        paths.append(plan.symbol_lib_path)
    loaded: dict[Path, LoadedFile] = {}
    for path in paths:
        result = load(path)
        if isinstance(result, Issue):
            issues.append(_err("verify.parse_failed", result.text))
        else:
            loaded[path] = result

    library = loaded.get(plan.symbol_lib_path)
    if library is None:
        return _unique(issues)

    names = [s.name for s in find_symbols(library.root)]
    for name in plan.symbol_names:
        count = names.count(name)
        if count == 1:
            continue
        code = "verify.symbol_missing" if count == 0 else "verify.symbol_duplicated"
        issues.append(_err(code, f"{plan.symbol_lib_path.name} holds {count} symbols named {name}, expected 1"))

    # A symbol that is missing or duplicated has no single Footprint field to follow
    if plan.linked_footprint is not None and names.count(plan.symbol_name) == 1:
        footprint, problems = _linked_footprint(plan, library)
        issues.extend(problems)
        if footprint is not None:
            issues.extend(_model_issues(plan, footprint))
        # Soft check: against the footprint the written Footprint field really resolves to (D-09)
        ref = footprint_name(footprint.root) if footprint is not None else None
        if ref is not None:
            issues.extend(
                pin_pad_issues(
                    plan.symbol_name,
                    plan.footprint_link or "",
                    symbol_pin_numbers(library.root, plan.symbol_name),
                    footprint_pad_numbers(ref.node),
                )
            )
    issues.extend(find_name_elsewhere(plan.symbol_names, plan.layout, exclude_library=plan.library, tools=plan.tools))
    return _unique(issues)


# -- pin/pad comparison (POST-04, D-20) -------------------------------------------


def _token_text(node: Node) -> str | None:
    """The unquoted text of a string or atom node, None for a list."""
    return unquote(node.text) if node.kind in ("str", "atom") else None


def _extends_parent(symbol_node: Node) -> str | None:
    for child in symbol_node.children:
        if child.head == "extends" and len(child.children) >= 2:
            return _token_text(child.children[1])
    return None


def _collect_pin_numbers(symbol_node: Node, found: set[str]) -> None:
    """Add the number of every pin below symbol_node, in any unit or body style."""
    stack = [symbol_node]
    while stack:
        node = stack.pop()
        if node.head == "pin":
            for child in node.children:
                if child.head == "number" and len(child.children) >= 2:
                    number = _token_text(child.children[1])
                    if number:
                        found.add(number)
        stack.extend(c for c in node.children if c.kind == "list")


def symbol_pin_numbers(root: Node, name: str) -> set[str]:
    """Pin numbers of the named top-level symbol, plus those of every extends ancestor in the same library."""
    by_name: dict[str, Node] = {}
    for ref in find_symbols(root):
        by_name.setdefault(ref.name, ref.node)
    pins: set[str] = set()
    seen: set[str] = set()
    current: str | None = name
    while current is not None and current in by_name and current not in seen:
        seen.add(current)
        _collect_pin_numbers(by_name[current], pins)
        current = _extends_parent(by_name[current])
    return pins


def footprint_pad_numbers(footprint_node: Node) -> set[str]:
    """Numbers of the footprint's direct pad children.

    Pads with an empty number and non-plated holes (np_thru_hole) are ignored, because a mounting
    hole carries no net; a plated pad that is named "None" still counts.
    """
    found = set()
    for child in footprint_node.children:
        if child.head == "pad" and len(child.children) >= 2:
            if len(child.children) >= 3 and _token_text(child.children[2]) == "np_thru_hole":
                continue
            number = _token_text(child.children[1])
            if number:
                found.add(number)
    return found


def _natural(value: str) -> list[tuple[int, int, str]]:
    """Sort key that puts 2 before 10 and A2 before A10."""
    return [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in _DIGITS.split(value) if p]


def natural_order(numbers: Iterable[str]) -> list[str]:
    """The pin or pad numbers in natural order: 2 before 10, A2 before A10."""
    return sorted(numbers, key=_natural)


def pin_pad_issues(symbol_name: str, footprint: str, pins: set[str], pads: set[str]) -> list[Issue]:
    """One WARNING when the symbol's pin numbers and the footprint's pad numbers differ in either direction."""
    no_pad = natural_order(pins - pads)
    no_pin = natural_order(pads - pins)
    if not no_pad and not no_pin:
        return []
    parts = []
    if no_pad:
        parts.append(f"pins with no pad: {', '.join(no_pad)}")
    if no_pin:
        parts.append(f"pads with no pin: {', '.join(no_pin)}")
    return [Issue(Severity.WARNING, "verify.pin_pad_mismatch", f"{symbol_name} does not match {footprint}; " + "; ".join(parts))]


# -- the same part name in another library (POST-03, D-21) ------------------------


def _third_party_dirs(repo_root: Path) -> list[Path]:
    """The ThirdParty/<id> clones, sorted by id without case; the staging and dot folders are not libraries."""
    try:
        names = os.listdir(repo_root / THIRD_PARTY_DIR)
    except OSError:
        return []
    folders = [
        repo_root / THIRD_PARTY_DIR / n
        for n in names
        if n != STAGING_DIR and not n.startswith(".") and (repo_root / THIRD_PARTY_DIR / n).is_dir()
    ]
    return sorted(folders, key=lambda p: p.name.casefold())


def symbol_search_dirs(layout: RepoLayout, tools: ToolContext) -> list[tuple[str, Path]]:
    """(label prefix, folder) pairs searched for an existing part name, most local first."""
    dirs: list[tuple[str, Path]] = [("", layout.symbols_dir)]
    dirs.extend((f"{d.name}:", d) for d in _third_party_dirs(layout.repo_root))
    wurth = layout.repo_root / "WurthElektronik"
    if wurth.is_dir():
        dirs.append((_WURTH_PREFIX, wurth))
    if tools.kicad_symbols_dir is not None and tools.kicad_symbols_dir.is_dir():
        dirs.append(("KiCad:", tools.kicad_symbols_dir))
    dirs.extend(("", d) for d in tools.extra_symbol_dirs)
    return dirs


def _symbol_files(prefix: str, folder: Path) -> list[Path]:
    """The .kicad_sym files of one search folder; every third-party label is searched recursively, the rest are flat."""
    found: list[Path] = []
    try:
        if prefix in _FLAT_LABELS:
            found.extend(folder / f for f in os.listdir(folder) if f.casefold().endswith(".kicad_sym"))
        else:
            for here, _, files in os.walk(folder):
                found.extend(Path(here) / f for f in files if f.casefold().endswith(".kicad_sym"))
    except OSError:
        pass
    return sorted(found)


def _declaration_pattern(needle: bytes) -> re.Pattern:
    """Match needle as a top-level symbol: one tab or one to two spaces of indent, or right after a one-line header."""
    return re.compile(
        rb"(?:^(?:\t| {1,2})|\(kicad_symbol_lib\b[^\n]*?[ \t)])" + re.escape(needle) + rb"(?=[\s)]|\Z)",
        re.MULTILINE,
    )


def find_name_elsewhere(
    names: Sequence[str], layout: RepoLayout, *, exclude_library: str, tools: ToolContext
) -> list[Issue]:
    """One WARNING per name that another library already declares; never blocks.

    A bytes-substring prefilter rejects almost every file, and a depth-1 regex confirms the
    rest. Libraries are never parsed: parsing KiCad's stock symbols costs about a minute.
    """
    wanted: dict[str, bytes] = {}
    for name in names:
        wanted.setdefault(name, ("(symbol " + quote(name)).encode("utf-8"))
    if not wanted:
        return []
    patterns: dict[str, re.Pattern] = {}
    labels: dict[str, list[str]] = {name: [] for name in wanted}
    for prefix, folder in symbol_search_dirs(layout, tools):
        for path in _symbol_files(prefix, folder):
            if not prefix and folder == layout.symbols_dir and path.stem == exclude_library:
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            label = f"{prefix}{path.stem}"
            for name, needle in wanted.items():
                if needle not in data or label in labels[name]:
                    continue
                pattern = patterns.get(name) or patterns.setdefault(name, _declaration_pattern(needle))
                if pattern.search(data):
                    labels[name].append(label)
    return [
        Issue(
            Severity.WARNING,
            "verify.name_elsewhere",
            f"{name} already exists in: {', '.join(found)}; KiCad allows this, check it is intended",
        )
        for name, found in labels.items()
        if found
    ]


def _unique(issues: list[Issue]) -> list[Issue]:
    """Drop repeats: one broken file can be reported by both the re-parse and the link walk."""
    seen: set[tuple[str, str]] = set()
    found = []
    for issue in issues:
        key = (issue.code, issue.text)
        if key not in seen:
            seen.add(key)
            found.append(issue)
    return found
