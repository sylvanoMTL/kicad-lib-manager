"""Replace one installed part without Qt (Phase 22, PART-01; D-09 to D-12, D-16).

build_replace_plan turns a package for a part that the target library already holds into one InstallPlan that
changes the symbol, the footprint and the 3D model, writes new files beside the ones other parts use, and deletes
the old files nobody uses any more. It does not change how build_plan decides: it plans once, derives the
resolutions of this part's three items from who uses the old files, and plans again until nothing new is open.
apply_plan then carries the plan out as one backed-up transaction (applier.run_ops), after asking once more who
uses every file it deletes or overwrites in place.

It also says what differs between the installed part and the package (ReplaceInfo.differences) and lets the user
keep what is theirs (D-12). A replace writes the whole symbol anew, so every field that differs is a row, and a field
only the installed part has starts kept; a kept value, with its visibility, reaches the written symbol exactly as it
was. A package that is not the same part (another MPN), a part other parts are built on and a part that cannot be read
are refused.

Safety rules held here:
- a footprint or 3D model that another part uses is never changed: the new one is written beside it under a free
  name and the new symbol links to the new one;
- anything that cannot be read in full counts as a user (usage.users_after), so the file stays and the new file is
  written beside it;
- a file is overwritten in place only when this part is its only user, and deleted only when no part at all uses it
  afterwards, the replaced part with its new footprint included; every such file is in InstallPlan.sole_use so the
  last question of apply_plan sees a user that appeared since;
- an item that is another part's (a new footprint name that clashes with a file this part does not use) stays an
  ordinary open conflict;
- a field the user added or corrected by hand is never dropped without a row that says so; a kept block is copied
  as it was written, and the edited library is parsed again before it enters the plan;
- names from links and parts are only compared with exact folder listings; no path is built from them.
"""

import dataclasses
import hashlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .. import counts, fsutil, kicad_files
from ..gitops import GitContext
from ..models import Issue, Severity
from ..sexpr import Edit, Node, apply_edits, parse, token_stream, unquote
from . import delete_part, planner, usage
from .candidate import ImportCandidate
from .commit_plan import file_sha256, sanitize_line
from .fieldrules import DESCRIPTION_FIELDS, MANUFACTURER_FIELDS, MPN_FIELDS, is_placeholder
from .layout import RepoLayout
from .package import MAX_KICAD_TEXT_NODES
from .plan import FieldChange, FileOp, InstallOptions, InstallPlan, KeptFile, Resolution, ToolContext
from .stems import SHARED_FOOTPRINT_LIBRARY
from .verify import natural_order

# The plan is built again while the derived resolutions change what is open (a renamed 3D model changes the footprint's
# text, which can open the footprint's conflict); this many rounds is far more than any real combination needs
_ROUNDS = 4
_PRETTY_SUFFIX = ".pretty"

# The four fields that have a name of their own in the table (D-12): key, the item shown, the property names the field
# goes by (the first one present counts). They are kept through the install options, then written as they were.
_NAMED = (
    ("datasheet", "Datasheet", ("Datasheet",)),
    ("description", "Description", DESCRIPTION_FIELDS),
    ("manufacturer", "Manufacturer", ("Manufacturer",)),
    ("keywords", "Keywords", ("ki_keywords",)),
)
_NAMED_NAMES = frozenset(name for _, _, names in _NAMED for name in names)
# They name the part, or hold the footprint, so a replace never keeps them: the MPN decides which part it is, Value
# always follows it, the footprint is replaced as a whole and the reference is KiCad's own
_NEVER_KEPT = frozenset({"MPN", "Value", "Footprint", "Reference"})
# Not offered as a row: the names above, KiCad's own fields and the other spellings of the MPN and the manufacturer,
# which the importer folds into those two
_NOT_OFFERED = _NEVER_KEPT | frozenset(MANUFACTURER_FIELDS) | frozenset(MPN_FIELDS)
_FIELD_KEY = "field:"
_NO_VALUE = "none"

MPN_DIFFERS_TEXT = "The MPN is different, so this package is not the same part. Choose another part name or library, or cancel."
MPN_DIFFERS_REASON = "The MPN differs from the installed part"
NOTHING_DIFFERS_TEXT = "Nothing differs from the installed part."
DETAILS_ONLY_TEXT = "The listed values are the same. The symbol's drawing or other details differ."
KEPT_TOOLTIP = "Not used: you kept the installed value."


def installed_heading(part: str, library: str) -> str:
    """The heading of the Already installed box."""
    return f"{sanitize_line(part)} is already installed in {sanitize_line(library)}."


def not_committed_text(part: str) -> str:
    """The amber line of the box when the installed part is not in the last commit."""
    return f"The installed {sanitize_line(part)} is not committed yet. After the replace, its old version is kept only in the backup."


def identical_text(part: str, library: str) -> str:
    """The strip when there is nothing to replace (an identical package, or only kept fields differ)."""
    return f"Nothing to replace: this package is identical to {sanitize_line(part)} in {sanitize_line(library)}."


def replaced_text(part: str, library: str) -> str:
    """The banner of the Result view, the status bar and the first log line of a replace that was done."""
    return f"Replaced {sanitize_line(part)} in {sanitize_line(library)}"


def failed_text(part: str, library: str, reason: str, folder: str = "") -> str:
    """The dialog and log sentence of a replace that failed and was put back from the backup.

    folder is the backup folder; a failure before any backup was made has none, and the last sentence is left out.
    """
    text = (
        f"{sanitize_line(part)} could not be replaced: {sanitize_line(reason).rstrip('.')}. "
        f"Nothing was changed and the old part is still in {sanitize_line(library)}. "
        "Close any program that has these files open, then press Replace Part again."
    )
    return f"{text} The backup is in {sanitize_line(folder)}." if folder else text


def not_restored_text(part: str, library: str, folder: str = "", kept: tuple[str, ...] = (), *, failed: bool = True) -> str:
    """The sentence of a replace that failed and left a file other than it was: it must not say nothing was changed.

    kept names the files another program changed while the replace ran (their version stays); failed says that some
    file could not be put back at all.
    """
    return (
        f"{sanitize_line(part)} could not be replaced{delete_part.left_changed(kept, failed=failed)} "
        f"Check {sanitize_line(library)} before you go on."
        + (f" The original files are in {sanitize_line(folder)}." if folder else "")
    )


def stopped_text(part: str, library: str, reason: str) -> str:
    """The sentence of a replace whose own step broke, so nobody knows which files are back (22-REVIEW WR-02)."""
    return (
        f"{sanitize_line(part)} could not be replaced: {sanitize_line(reason).rstrip('.')}. "
        f"The replace stopped unexpectedly, so some files may have changed. Check {sanitize_line(library)} before you go on."
    )


def unreadable_text(part: str, library: str) -> str:
    return (
        f"{sanitize_line(library)} could not be read, so {sanitize_line(part)} cannot be replaced. "
        "Nothing was changed. Rescan the libraries, then try again."
    )


def repeated_text(part: str, library: str) -> str:
    return (
        f"{sanitize_line(library)} holds {sanitize_line(part)} more than once, so it cannot be replaced from here. "
        "Repair the library, then try again."
    )


def link_text(file: str) -> str:
    return f"{sanitize_line(file)} is reached through a link, so it cannot be replaced from here. Nothing was changed. Replace the link with the real file, then try again."


_KIND_WORDS = {"footprint": "footprint", "model": "3D model"}
_USER_NAMES = 3  # parts named in a line before `and {k} more`


def kept_lines(item: KeptFile, shown: str) -> tuple[str, str]:
    """The two lines of one file that stays (UI-SPEC section 7, block 3): why it stays, then the file written beside it.

    shown is the file's path as the box shows it. The second line is empty when the replace writes no file beside this one.
    """
    path = sanitize_line(shown)
    users = [sanitize_line(name) for name in item.users]
    unread = [sanitize_line(name) for name in item.unread]
    reasons: list[str] = []
    if users:
        verb = "also uses" if len(users) == 1 else "also use"
        reasons.append(f"{counts.names(users, _USER_NAMES)} {verb} it.")
    if unread:
        reasons.append(f"{counts.names(unread, _USER_NAMES)} could not be read, so a part in it may use it.")
    first = f"{path} stays: {' '.join(reasons)}"
    second = ""
    if item.new_name:
        second = f"The new {_KIND_WORDS.get(item.kind, item.kind)} is added as {sanitize_line(item.new_name)}, beside it."
    return first, second


def kept_unwritable_text(part: str, library: str) -> str:
    return (
        f"The fields you kept could not be written into {sanitize_line(library)}, so {sanitize_line(part)} cannot be replaced. "
        "Nothing was changed. Untick Keep mine for the last field you changed, then try again."
    )


def spelling_text(part: str, value: str) -> str:
    return (
        f'The kept Manufacturer "{sanitize_line(value)}" is not spelled the way the library spells it, so '
        f"{sanitize_line(part)} would not pass the atomic rule. Untick Keep mine for Manufacturer, or correct the spelling first."
    )


@dataclass(frozen=True)
class Difference:
    """One row of the What differs table (UI-SPEC section 7, block 1).

    item is the label (`Pins`, `Footprint`, `3D model`, `Datasheet`, `Description`, `Manufacturer`, `Keywords`, then a
    field's own name); installed and new are the two cells (`none` for a field that has no value), detail the full text
    for a tooltip (the pin list). keepable is True for a field row, which carries the Keep mine tick; key is what
    build_replace_plan's `keep` takes for it (`datasheet`, `description`, `manufacturer`, `keywords`, or `field:` and
    the field's name) and is empty for the rows that are replaced as a whole. kept is the state of the tick: the
    caller's, else the default (ticked only for a field the package has no value for). new always shows the package's
    value, also when the row is kept.
    """

    item: str
    installed: str
    new: str
    detail: str = ""
    keepable: bool = False
    key: str = ""
    kept: bool = False


@dataclass(frozen=True)
class ReplaceInfo:
    """What a replace does beyond the install plan: the files it removes, the files that stay, and the part's state.

    part is the default name of the replaced symbol and library its library; both are filled even when the part is not
    installed (then removed and kept are empty and the plan is a plain import). removed holds the files the plan deletes
    (the same paths as its delete operations, in that order, footprints first). kept names the footprints and 3D models
    that stay because another part uses them or because a library could not be read; new_name is the file the replace
    writes beside the old one, or "" when it writes none. uncommitted is True when the installed part is not in the last
    commit (or Git cannot say), so after the replace only the backup keeps the old version.

    differences are the rows of the What differs table, only what differs, in the table's order. identical is True when
    the plan has nothing to write (an identical package, or one whose only differences are fields kept with Keep mine);
    the rows stay. details_only is True when no row differs but the symbol still does (its drawing or other details), so
    the window says DETAILS_ONLY_TEXT. mpn_differs is True when the package has another MPN than the installed part (the
    plan is refused). base_of names the parts built on this one (the plan is refused). settled holds the keys of the
    conflicts the replace settled itself (this part's symbol, footprint and 3D model): the plan carries them with their
    resolution, and the window does not show them as rows to choose from.
    """

    part: str
    library: str
    removed: tuple[Path, ...] = ()
    kept: tuple[KeptFile, ...] = ()
    uncommitted: bool = False
    differences: tuple[Difference, ...] = ()
    identical: bool = False
    details_only: bool = False
    mpn_differs: bool = False
    base_of: tuple[str, ...] = ()
    settled: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReplacePlan:
    """The install plan of a replace and what the window needs to say about it."""

    plan: InstallPlan
    info: ReplaceInfo


@dataclass(frozen=True)
class _Field:
    """One field of a symbol as the file holds it: its decoded and raw value, whether it is hidden and its whole block."""

    name: str
    value: str
    raw: str
    hidden: bool
    block: str
    own: bool  # declared by the symbol itself, not taken from a parent it extends


@dataclass(frozen=True)
class _View:
    """One symbol of a library as the replace compares it: its fields (own, then inherited) and its pins by number."""

    loaded: kicad_files.LoadedFile
    ref: kicad_files.SymbolRef
    fields: tuple[_Field, ...]
    pins: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class _Row:
    """A field row with what the replace needs to keep it: the installed field and the one the package would write."""

    difference: Difference
    installed: _Field | None
    planned: _Field | None
    names: tuple[str, ...]


@dataclass(frozen=True)
class _Old:
    """What the library and Custom hold about the installed part, read from the disk."""

    block: str
    dependants: tuple[str, ...]
    repeated: bool
    footprint: Path | None  # the old footprint file inside Custom/Footprints; None when the part links none of Custom's
    footprint_library: str
    footprint_name: str
    models: tuple[Path, ...]  # the 3D model files in Custom/3DModels that the old footprint links
    readable: bool  # False when the old footprint could not be read, so its models are not known
    view: _View | None = None


def _refusal(code: str, text: str) -> Issue:
    return Issue(Severity.ERROR, code, text)


# -- reading a symbol --------------------------------------------------------------------------------------------


def _is_token(node: Node) -> bool:
    return node.kind in ("str", "atom")


def _collect_pins(node: Node, found: dict[str, set[str]]) -> None:
    """Add the number and name of every pin below node, in any unit or body style."""
    stack = [node]
    while stack:
        item = stack.pop()
        if item.head == "pin":
            number, name = "", ""
            for child in item.children:
                if len(child.children) < 2 or not _is_token(child.children[1]):
                    continue
                if child.head == "number":
                    number = unquote(child.children[1].text)
                elif child.head == "name":
                    name = unquote(child.children[1].text)
            if number:
                found.setdefault(number, set()).add(name)
        stack.extend(child for child in item.children if child.kind == "list")


def _view(loaded: kicad_files.LoadedFile, name: str) -> _View | None:
    """The named symbol with its fields (own first, then each parent's that it does not override) and its pins."""
    ref = kicad_files.find_symbol(loaded.root, name)
    if ref is None:
        return None
    unit = kicad_files.symbol_unit(loaded.root, name) or [ref]
    text = loaded.source.text
    fields: list[_Field] = []
    seen: set[str] = set()
    pins: dict[str, set[str]] = {}
    for index, member in enumerate(reversed(unit)):
        for prop in kicad_files.list_properties(member.node):
            if prop.name in seen:
                continue
            seen.add(prop.name)
            fields.append(
                _Field(
                    prop.name,
                    prop.value,
                    text[prop.value_node.start:prop.value_node.end],
                    kicad_files.field_is_hidden(prop),
                    text[prop.node.start:prop.node.end],
                    own=index == 0,
                )
            )
        _collect_pins(member.node, pins)
    return _View(loaded, ref, tuple(fields), {number: tuple(sorted(names)) for number, names in pins.items()})


def _first(fields: Sequence[_Field], names: Sequence[str]) -> _Field | None:
    for name in names:
        for item in fields:
            if item.name == name:
                return item
    return None


def _canonical(ref: kicad_files.SymbolRef) -> tuple:
    """The symbol's tokens with whitespace, the order of its fields and the field numbers left out."""
    rest: list[tuple] = []
    props: list[tuple] = []
    for child in ref.node.children:
        if child.head == "property" and len(child.children) >= 3 and _is_token(child.children[1]):
            body = tuple(token_stream(part) for part in child.children[2:] if part.head != "id")
            props.append((unquote(child.children[1].text), body))
        else:
            rest.append(token_stream(child))
    return tuple(rest), tuple(sorted(props))


def _read_old(layout: RepoLayout, library_path: Path, part: str) -> _Old | Issue:
    """The installed part as the library holds it, with its footprint and 3D models; an ERROR Issue when it cannot be read."""
    library = library_path.name.rsplit(".", 1)[0]
    data = delete_part.read_capped(library_path)
    loaded = kicad_files.parse_bytes(data, library_path.name, max_nodes=MAX_KICAD_TEXT_NODES) if data is not None else None
    if not isinstance(loaded, kicad_files.LoadedFile):
        return _refusal("replace.unreadable", unreadable_text(part, library))
    symbols = kicad_files.find_symbols(loaded.root)
    matching = [ref for ref in symbols if ref.name == part]
    if not matching:
        return _refusal("replace.unreadable", unreadable_text(part, library))
    ref = matching[0]
    dependants = tuple(other.name for other in symbols if other is not ref and kicad_files.extends_name(other.node) == part)
    link = usage.footprint_of(ref, {symbol.name: symbol for symbol in symbols})
    located = delete_part.footprint_file(layout, link) if link else None
    if isinstance(located, Issue):
        return _refusal("replace.link", link_text(link))
    block = kicad_files.block_text(loaded.source.text, ref.node)
    view = _view(loaded, part)
    if located is None:
        return _Old(block, dependants, len(matching) > 1, None, "", "", (), True, view)
    footprint, footprint_library, footprint_name = located
    models = delete_part.model_files(layout, footprint)
    if isinstance(models, Issue):
        return _refusal("replace.link", link_text(footprint.name))
    paths, readable = models
    return _Old(block, dependants, len(matching) > 1, footprint, footprint_library, footprint_name, tuple(paths), readable, view)


def _planned_view(plan: InstallPlan) -> _View | None:
    """The replaced symbol as the plan would write it, or None when the plan writes no symbol library."""
    op = next((item for item in plan.ops if item.kind == "symbol_lib" and item.data is not None), None)
    if op is None or not plan.symbol_name:
        return None
    loaded = kicad_files.parse_bytes(op.data, op.path.name, max_nodes=MAX_KICAD_TEXT_NODES)
    if isinstance(loaded, Issue):
        return None
    return _view(loaded, plan.symbol_name)


# -- the differences ---------------------------------------------------------------------------------------------


def _checked_keep(keep: Mapping[str, bool] | None) -> dict[str, bool]:
    """The ticks the caller changed; a field that names the part or belongs to KiCad has no tick, so asking for one is an error."""
    ticks: dict[str, bool] = {}
    for key, ticked in (keep or {}).items():
        name = key[len(_FIELD_KEY):] if key.startswith(_FIELD_KEY) else key
        if key in ("mpn", "value") or (
            key.startswith(_FIELD_KEY) and (name in _NEVER_KEPT or name.casefold().startswith("ki_"))
        ):
            raise ValueError(f"{key} cannot be kept: it names the part or belongs to KiCad")
        ticks[key] = bool(ticked)
    return ticks


def _has_value(value: str) -> bool:
    return not is_placeholder(value) and value.strip() != "~"


def _shown(value: str) -> str:
    return value if value.strip() not in ("", "~") else _NO_VALUE


def _field_row(
    key: str, label: str, names: tuple[str, ...], installed: _Field | None, planned: _Field | None, ticks: Mapping[str, bool], *, named: bool
) -> _Row | None:
    """The row for one field, or None when nothing differs or the package only adds the field (no row, D-12)."""
    before = installed.value if installed is not None else ""
    after = planned.value if planned is not None else ""
    if before == after or (not _has_value(before) and not _has_value(after)):
        return None
    if installed is None and not named:
        return None
    default = _has_value(before) and not _has_value(after)
    difference = Difference(label, _shown(before), _shown(after), keepable=True, key=key, kept=ticks.get(key, default))
    return _Row(difference, installed, planned, names)


def _field_rows(old: _View, new: _View, ticks: Mapping[str, bool]) -> list[_Row]:
    rows: list[_Row] = []
    for key, label, names in _NAMED:
        row = _field_row(key, label, names, _first(old.fields, names), _first(new.fields, names), ticks, named=True)
        if row is not None:
            rows.append(row)
    for item in old.fields:
        if item.name in _NAMED_NAMES or item.name in _NOT_OFFERED or item.name.casefold().startswith("ki_"):
            continue
        row = _field_row(
            _FIELD_KEY + item.name, item.name, (item.name,), item, _first(new.fields, (item.name,)), ticks, named=False
        )
        if row is not None:
            rows.append(row)
    return rows


def _pin_text(number: str, names: tuple[str, ...] | None) -> str:
    if names is None:
        return f"pin {number}: {_NO_VALUE}"
    label = ", ".join(name for name in names if name)
    return f"pin {number}: {label}" if label else f"pin {number}"


def _pin_row(old: _View, new: _View) -> Difference | None:
    if old.pins == new.pins:
        return None
    lines = [
        f"{_pin_text(number, old.pins.get(number))}  ->  {_pin_text(number, new.pins.get(number))}"
        for number in natural_order(set(old.pins) | set(new.pins))
        if old.pins.get(number) != new.pins.get(number)
    ]
    detail = "\n".join(lines)
    if len(old.pins) != len(new.pins):
        return Difference("Pins", counts.plural(len(old.pins), "pin"), counts.plural(len(new.pins), "pin"), detail)
    differing = f"{counts.plural(len(lines), 'pin')} {'differs' if len(lines) == 1 else 'differ'}"
    return Difference("Pins", counts.plural(len(old.pins), "pin"), differing, detail)


def _footprint_row(old: _Old, new: _View | None, plan: InstallPlan) -> Difference | None:
    before = _first(old.view.fields, ("Footprint",)) if old.view is not None else None
    old_link = before.value if before is not None else ""
    planned = _first(new.fields, ("Footprint",)) if new is not None else None
    new_link = plan.footprint_link or (planned.value if planned is not None else old_link)
    if old_link.casefold() != new_link.casefold():
        return Difference("Footprint", _shown(old_link), _shown(new_link))
    wanted = (plan.linked_footprint or "").casefold()
    if wanted and any(op.kind == "footprint" and op.base_sha256 is not None and op.path.stem.casefold() == wanted for op in plan.ops):
        return Difference("Footprint", _shown(old_link), f"{new_link} (changed)")
    return None


def _models_afterwards(plan: InstallPlan) -> str:
    """The 3D model files the part has after the replace, for the table: the package's, else those its footprint names.

    A kept footprint (or a package whose footprint names a model it does not bring) has no model_file in the plan.
    """
    if plan.model_file:
        return plan.model_file
    data = next((op.data for op in plan.ops if op.kind == "footprint" and op.path.stem == plan.linked_footprint), None)
    if data is None:
        located = delete_part.footprint_file(plan.layout, plan.footprint_link or "")
        data = delete_part.read_capped(located[0]) if isinstance(located, tuple) else None
    loaded = kicad_files.parse_bytes(data, "footprint", max_nodes=MAX_KICAD_TEXT_NODES) if data is not None else None
    ref = kicad_files.footprint_name(loaded.root) if isinstance(loaded, kicad_files.LoadedFile) else None
    names = [model.path.replace("\\", "/").rpartition("/")[2] for model in kicad_files.find_models(ref.node)] if ref else []
    return ", ".join(dict.fromkeys(name for name in names if name)) or _NO_VALUE


def _model_row(old: _Old, plan: InstallPlan) -> Difference | None:
    before = ", ".join(path.name for path in old.models) or _NO_VALUE
    after = _models_afterwards(plan)
    if before.casefold() != after.casefold():
        return Difference("3D model", before, after)
    if any(op.kind == "model" and op.base_sha256 is not None and op.path.name.casefold() == after.casefold() for op in plan.ops):
        return Difference("3D model", before, f"{after} (changed)")
    return None


def _field_part(old: _Old, new: _View | None, ticks: Mapping[str, bool]) -> tuple[list[_Row], bool]:
    """The field rows with what keeping them needs, and whether the package has another MPN than the installed part."""
    if old.view is None or new is None:
        return [], False
    before, after = _first(old.view.fields, ("MPN",)), _first(new.fields, ("MPN",))
    mpn_differs = before is not None and after is not None and bool(before.value.strip()) and before.value.strip() != after.value.strip()
    return _field_rows(old.view, new, ticks), mpn_differs


def _table(old: _Old, plan: InstallPlan, rows: Sequence[_Row]) -> tuple[Difference, ...]:
    """The What differs table in its order: pins, footprint, 3D model, then the field rows."""
    new = _planned_view(plan)
    shown: list[Difference] = []
    if old.view is not None and new is not None:
        pins = _pin_row(old.view, new)
        if pins is not None:
            shown.append(pins)
    for extra in (_footprint_row(old, new, plan), _model_row(old, plan)):
        if extra is not None:
            shown.append(extra)
    shown.extend(row.difference for row in rows)
    return tuple(shown)


# -- keeping what is the user's ----------------------------------------------------------------------------------


def _kept_options(options: InstallOptions, rows: Sequence[_Row]) -> InstallOptions:
    """The options with every kept named field set to the installed value; an installed blank goes through `cleared`."""
    texts: dict[str, str] = {}
    cleared = set(options.cleared)
    for row in rows:
        key = row.difference.key
        if key not in {named for named, _, _ in _NAMED}:
            continue
        value = row.installed.value if row.installed is not None else ""
        texts[key] = value
        if key != "keywords":
            if value.strip():
                cleared.discard(key)
            else:
                cleared.add(key)
    return dataclasses.replace(options, cleared=frozenset(cleared), **texts)


def _field_block(item: _Field, next_id: int | None) -> str:
    """The installed field as a block for the new symbol: its own text, with a number from the new symbol where the format has them."""
    block = item.block
    node = parse(block).children[0]
    edits: list[Edit] = []
    for part in node.children:
        if part.head == "id" and len(part.children) >= 2:
            if next_id is not None:
                edits.append(Edit(part.children[1].start, part.children[1].end, str(next_id)))
            else:
                start = part.start
                while start > 0 and block[start - 1] in " \t\r\n":
                    start -= 1
                edits.append(Edit(start, part.end, ""))
    return apply_edits(block, edits)


def _finish_symbol(plan: InstallPlan, old: _Old, kept_rows: Sequence[_Row], part: str, library: str) -> InstallPlan:
    """Put the kept fields into the planned symbol, then drop the symbol write when nothing is left to change.

    A field the new symbol has gets the installed value (the value token as it was written) and the installed
    visibility; a field it does not have gets its installed block back. The library text is parsed again before it
    enters the plan, and a symbol that then equals the installed one, ignoring whitespace, the order and the numbers
    of the fields, is replaced by the installed block, so a part whose only differences are kept fields has no write.
    """
    index = next((i for i, op in enumerate(plan.ops) if op.kind == "symbol_lib" and op.data is not None), None)
    if index is None or old.view is None:
        return plan
    op = plan.ops[index]
    loaded = kicad_files.parse_bytes(op.data, op.path.name, max_nodes=MAX_KICAD_TEXT_NODES)
    planned = _view(loaded, plan.symbol_name) if isinstance(loaded, kicad_files.LoadedFile) else None
    if planned is None:
        return plan
    text, eol, bom = loaded.source.text, loaded.source.eol, loaded.source.bom
    version = kicad_files.file_version(loaded.root)
    node = planned.ref.node
    edits: list[Edit] = []
    inserts: list[Edit] = []
    next_id = kicad_files.next_property_id(node)
    changes: list[FieldChange] = []
    replaced_names: set[str] = set()
    for row in kept_rows:
        before = row.installed
        package_value = row.planned.value if row.planned is not None else ""
        replaced_names.update(row.names)
        shown_name = before.name if before is not None else (row.planned.name if row.planned is not None else row.difference.item)
        changes.append(
            FieldChange(plan.symbol_name, "set", shown_name, package_value, before.value if before is not None else "", "kept")
        )
        if before is None:
            continue
        current = _first(planned.fields, row.names)
        if row.difference.key == "manufacturer" and current is not None and current.value != before.value:
            # The importer spells a manufacturer as the library does; a value written otherwise would fail the atomic rule
            issue = _refusal("replace.spelling", spelling_text(part, before.value))
            return dataclasses.replace(plan, issues=(*plan.issues, issue))
        if current is not None and current.raw == before.raw and current.hidden == before.hidden:
            continue
        if current is not None and current.own:
            prop = kicad_files.find_property(node, current.name)
            if current.raw != before.raw:
                edits.append(Edit(prop.value_node.start, prop.value_node.end, before.raw))
            if current.hidden != before.hidden:
                hide = kicad_files.set_hidden_edit(text, prop, before.hidden, version=version)
                if hide is not None:
                    edits.append(hide)
        else:
            block = _field_block(before, next_id)
            inserts.append(kicad_files.property_insert_edit(text, node, block, eol))
            if next_id is not None:
                next_id += 1
    new_text = apply_edits(text, [*edits, *inserts])
    checked = kicad_files.parse_bytes(fsutil.encode_source(new_text, bom), op.path.name, max_nodes=MAX_KICAD_TEXT_NODES)
    placed = kicad_files.find_symbol(checked.root, plan.symbol_name) if isinstance(checked, kicad_files.LoadedFile) else None
    if placed is None:
        issue = _refusal("replace.kept", kept_unwritable_text(part, library))
        return dataclasses.replace(plan, issues=(*plan.issues, issue), ops=())
    identical = _canonical(placed) == _canonical(old.view.ref)
    if identical:
        # The installed block goes back in as it was written
        new_text = apply_edits(
            checked.source.text, [Edit(placed.node.start, placed.node.end, fsutil.normalize_eol(old.block, checked.source.eol))]
        )
    data = fsutil.encode_source(new_text, bom)
    ops = list(plan.ops)
    if identical and op.base_sha256 is not None and hashlib.sha256(data).hexdigest() == op.base_sha256:
        del ops[index]
        field_changes = tuple(
            change for change in plan.field_changes if change.scope != "symbol" or change.symbol != plan.symbol_name
        )
        return dataclasses.replace(plan, ops=tuple(ops), field_changes=field_changes)
    ops[index] = dataclasses.replace(op, data=data)
    # The row of a kept field says what stays; what the importer would have done to the same field is not listed
    symbol_scope = [
        change
        for change in plan.field_changes
        if change.scope == "symbol" and not (change.symbol == plan.symbol_name and change.field in replaced_names and change.action in ("set", "clean"))
    ]
    other_scope = [change for change in plan.field_changes if change.scope != "symbol"]
    return dataclasses.replace(plan, ops=tuple(ops), field_changes=(*symbol_scope, *changes, *other_scope))


# -- the old files -----------------------------------------------------------------------------------------------


def _derive(
    plan: InstallPlan, old: _Old, library: str, part: str, layout: RepoLayout, skip: tuple[str, str]
) -> tuple[dict[str, Resolution], dict[str, str]]:
    """The resolutions of this part's own open items (D-09, D-10) and the kind of each (symbol, footprint, model).

    The symbol is overwritten. A footprint or 3D model that this part already uses is overwritten in place when no
    other part uses it (usage.users_after in_use is False, so an unreadable library counts as a user) and renamed to
    the planner's own free name otherwise. An item that this part does not use, a clash with another part's file, is
    left out: it stays an ordinary conflict.
    """
    wanted: dict[str, Resolution] = {}
    kinds: dict[str, str] = {}
    model_names = {path.name.casefold(): path for path in old.models}
    for conflict in plan.conflicts:
        if conflict.kind == "symbol" and conflict.key == f"symbol:{library}:{part}":
            wanted[conflict.key], kinds[conflict.key] = Resolution("overwrite"), "symbol"
            continue
        target: Path | None = None
        if conflict.kind == "footprint" and old.footprint is not None and _in_shared_library(old):
            if conflict.name.casefold() == old.footprint_name.casefold():
                target = old.footprint
        elif conflict.kind == "model":
            target = model_names.get(conflict.name.casefold())
        if target is None:
            continue
        users = usage.users_after(layout, [target], {}, skip=skip)[target]
        wanted[conflict.key] = Resolution("rename") if users.in_use else Resolution("overwrite")
        kinds[conflict.key] = conflict.kind
    return wanted, kinds


def own_conflict_keys(plan: InstallPlan, layout: RepoLayout, part: str) -> frozenset[str]:
    """The keys of the conflicts of an ordinary import plan that are this part's own symbol, footprint and 3D model.

    The window uses it while Replace the installed part is not ticked: those three are the installed part itself, so the
    strip leads to the tick instead of asking for a choice for each. A conflict with another part's file is not in the
    answer. Reads the library and the files the part uses; writes nothing and asks no git.
    """
    library = plan.library
    old = _read_old(layout, plan.symbol_lib_path, part)
    if isinstance(old, Issue):
        return frozenset(c.key for c in plan.conflicts if c.kind == "symbol" and c.key == f"symbol:{library}:{part}")
    _, kinds = _derive(plan, old, library, part, layout, (library, part))
    return frozenset(kinds)


def _in_shared_library(old: _Old) -> bool:
    return old.footprint is not None and old.footprint.parent.name.casefold() == (SHARED_FOOTPRINT_LIBRARY + _PRETTY_SUFFIX).casefold()


def _settle(
    plan: InstallPlan, old: _Old, layout: RepoLayout, skip: tuple[str, str]
) -> tuple[list[FileOp], list[KeptFile]] | Issue:
    """The old files the replace leaves behind: a delete operation for each that no part uses after it, a KeptFile for the rest.

    The state asked about is the one the replace leaves: the planned symbol library and footprint bytes in place, the
    footprint deletion decided first so a 3D model only that footprint linked is judged without it. The replaced part
    is a user like any other (22-REVIEW CR-02): its library holds the new symbol in that state, so a 3D model of the
    footprint it links afterwards stays. Such a file is still the part's own and is in neither list. A file whose
    users could not all be read stays (D-11).
    """
    overrides: dict[Path, bytes | None] = {}
    for op in plan.ops:
        if op.kind in ("symbol_lib", "footprint") and op.data is not None:
            overrides[op.path] = op.data
    new_footprint = next((op for op in plan.ops if op.kind == "footprint" and op.base_sha256 is None), None)
    new_model = next((op for op in plan.ops if op.kind == "model" and op.base_sha256 is None), None)
    footprint_added = (plan.linked_footprint or "") if new_footprint is not None else ""
    model_added = (plan.model_file or "") if new_model is not None else ""
    deletes: list[FileOp] = []
    kept: list[KeptFile] = []

    def decide(kind: str, name: str, path: Path, added: str, readable: bool = True) -> Issue | None:
        users = usage.users_after(layout, [path], overrides)[path]
        if not users.in_use and not readable:
            users = usage.FileUsers((), (f"the footprint {name}",))
        elif users.in_use:
            users = usage.users_after(layout, [path], overrides, skip=skip)[path]
            if not users.in_use:
                return None  # only the replaced part itself uses it: nothing is left behind
        if users.in_use:
            kept.append(KeptFile(kind, name, path, users.parts, new_name=added, unread=users.unread))
            return None
        sha = file_sha256(path)
        if sha is None:
            return _refusal("replace.unreadable", unreadable_text(plan.symbol_name, plan.library))
        deletes.append(FileOp("delete", path, base_sha256=sha))
        overrides[path] = None
        return None

    old_link = f"{old.footprint_library}:{old.footprint_name}".casefold()
    if old.footprint is not None and (plan.footprint_link or "").casefold() != old_link:
        problem = decide("footprint", old.footprint_name, old.footprint, footprint_added, old.readable)
        if problem is not None:
            return problem
    for model in old.models:
        if plan.model_file and model.name.casefold() == plan.model_file.casefold():
            continue  # the same file: it is overwritten in place or reused, never left behind
        problem = decide("model", model.name, model, model_added)
        if problem is not None:
            return problem
    return deletes, kept


def _refused(plan: InstallPlan, issue: Issue, skip: tuple[str, str]) -> InstallPlan:
    """The plan blocked by one more ERROR, with no operation left to apply."""
    return dataclasses.replace(plan, ops=(), issues=(*plan.issues, issue), replace_skip=skip)


def build_replace_plan(
    candidate: ImportCandidate,
    options: InstallOptions,
    layout: RepoLayout,
    tools: ToolContext = ToolContext(),
    *,
    package_issues: Sequence[Issue] = (),
    build: Callable[..., InstallPlan] = planner.build_plan,
    git: GitContext | None = None,
    progress: Callable | None = None,
    keep: Mapping[str, bool] | None = None,
) -> ReplacePlan:
    """Plan replacing the part the package holds in options.library; reads the disk, writes nothing.

    The arguments before `build` are build_plan's. With a part that the library does not hold the result is
    build_plan's own plan and an empty ReplaceInfo: a replace is only ever asked for an installed part. For an
    installed one the plan changes the symbol, the footprint and the 3D model, writes a new file beside one another
    part uses (named by the importer's rename rule, `<footprint>_<MPN>` or the next free number, and the next free
    name for a 3D model), and carries a delete operation for every old footprint and 3D model that no part uses
    after the replace (D-11). The plan is refused (blocked, no operations) when other parts are built on the part
    (`extends`) or when the package has another MPN. git, a GitContext, is only asked whether the installed part is
    in the last commit.

    keep holds the Keep mine ticks the user changed, from the key of a row of ReplaceInfo.differences to ticked or not;
    a key without a row is ignored, and `mpn`, `value` and the fields that name the part or belong to KiCad raise
    ValueError. A field that is not in keep has its default: kept when only the installed part has a value for it
    (D-12), else not kept (the package's value is written). A kept field is written as it was, with its visibility.
    """
    ticks = _checked_keep(keep)
    library = options.library

    def make(base: InstallOptions, resolutions: dict[str, Resolution]) -> InstallPlan:
        return build(
            candidate,
            dataclasses.replace(base, resolutions=resolutions),
            layout,
            tools,
            package_issues=package_issues,
            progress=progress,
        )

    resolutions = dict(options.resolutions)
    plan = make(options, resolutions)
    part = planner.default_symbol_name(candidate, options) or ""
    if not part or part not in plan.installed_symbols:
        return ReplacePlan(plan, ReplaceInfo(part, library))

    skip = (library, part)
    old = _read_old(layout, plan.symbol_lib_path, part)
    if isinstance(old, Issue):
        return ReplacePlan(_refused(plan, old, skip), ReplaceInfo(part, library))
    rel = plan.symbol_lib_path.relative_to(layout.custom_dir).as_posix()
    uncommitted = not delete_part.is_committed(delete_part.git_context(layout, git), layout, rel, part, old.block)
    if old.repeated:
        return ReplacePlan(_refused(plan, _refusal("replace.repeated", repeated_text(part, library)), skip), ReplaceInfo(part, library, uncommitted=uncommitted))
    if old.dependants:
        text = delete_part.base_of_text(part, old.dependants, "replaced")
        info = ReplaceInfo(part, library, uncommitted=uncommitted, base_of=old.dependants)
        return ReplacePlan(_refused(plan, _refusal("replace.base", text), skip), info)

    own: dict[str, str] = {}

    def settle_items(base: InstallOptions, current: InstallPlan) -> InstallPlan:
        """Plan again until the derived resolutions of this part's own items leave nothing new open."""
        for _ in range(_ROUNDS):
            wanted, kinds = _derive(current, old, library, part, layout, skip)
            own.update(kinds)
            changed = {key: res for key, res in wanted.items() if resolutions.get(key) != res}
            if not changed:
                break
            resolutions.update(changed)
            current = make(base, resolutions)
        return current

    plan = settle_items(options, plan)

    # D-12: the field rows come from the plan as the package alone would write it, so they show what the package brings
    rows, mpn_differs = _field_part(old, _planned_view(plan), ticks)

    def info(at: InstallPlan, **more) -> ReplaceInfo:
        return ReplaceInfo(
            part, library, uncommitted=uncommitted, differences=_table(old, at, rows), mpn_differs=mpn_differs,
            settled=tuple(own), **more,
        )

    if mpn_differs:
        refused = _refused(plan, _refusal("replace.mpn", MPN_DIFFERS_TEXT), skip)
        return ReplacePlan(refused, info(plan))

    # D-12: a kept named field goes through the install options, so the atomic check judges the part as it will be
    kept_rows = [row for row in rows if row.difference.kept]
    named_keys = {key for key, _, _ in _NAMED}
    if any(row.difference.key in named_keys for row in kept_rows):
        # A kept manufacturer or datasheet changes the texts generated for the footprint, so its own items are settled again
        kept_options = _kept_options(options, kept_rows)
        plan = settle_items(kept_options, make(kept_options, resolutions))
    plan = _finish_symbol(plan, old, kept_rows, part, library)

    if plan.blocked:
        # An item that is another part's is still open, or the package is refused: nothing is decided about old files yet
        return ReplacePlan(dataclasses.replace(plan, replace_skip=skip), info(plan))
    settled = _settle(plan, old, layout, skip)
    if isinstance(settled, Issue):
        return ReplacePlan(_refused(plan, settled, skip), info(plan))
    deletes, kept = settled
    in_place = {own[key] for key, res in resolutions.items() if key in own and res.action == "overwrite"} - {"symbol"}
    # Footprints first, then 3D models, then the deletions: the refusal names the first file that gained a user
    sole = [op.path for kind in ("footprint", "model") for op in plan.ops if op.kind == kind and kind in in_place and op.base_sha256 is not None]
    sole.extend(op.path for op in deletes)
    final = dataclasses.replace(plan, ops=(*plan.ops, *deletes), sole_use=tuple(sole), replace_skip=skip)
    result = info(plan, removed=tuple(op.path for op in deletes), kept=tuple(kept))
    identical = not final.ops
    result = dataclasses.replace(result, identical=identical, details_only=not identical and not result.differences)
    return ReplacePlan(final, result)
