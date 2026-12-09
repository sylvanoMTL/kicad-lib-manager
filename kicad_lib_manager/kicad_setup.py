"""Pinning the Atomic_ libraries in KiCad (TBL-02): pins them at the top of KiCad's library
lists and sets the MPN/Manufacturer columns in KiCad's Symbol Chooser. Same config-write contract as sync_kicad_path_vars
(library_scanner.py): old -> new shown first, backup, verified atomic write, KiCad-open
aware, re-read merge. Qt-free.
"""

import copy
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from . import fsutil, kicad_files
from .collection import same_folder
from .kicad_process import kicad_running
from .library_scanner import (
    _KICAD_COMMON_BACKUPS_KEPT,
    _PATH_VAR_PASSES,
    ConfirmAnswer,
    _as_answer,
    _prune_backups,
    _read_config,
    find_kicad_config_dir,
)
from .models import Issue, Severity

# The action's user-facing name and the prefix of its refusals (owner wording 2026-11-12,
# gap G-13-1-c): menu, Result view button, guide and log lines all read from these.
PIN_ACTION_TEXT = "Pin Atomic Libraries in KiCad"
PIN_REFUSAL_TEXT = "Not pinning the Atomic_ libraries in KiCad"
# What the Pin step says it did not do when KiCad's settings file cannot be used (passed to _read_config)
PIN_CONSEQUENCE = "the Atomic libraries were not pinned in KiCad"
# The same two for the reverse step (D-12): a click on the ticked Pin item unpins the Atomic_ libraries
UNPIN_REFUSAL_TEXT = "Not unpinning the Atomic_ libraries in KiCad"
UNPIN_CONSEQUENCE = "the Atomic libraries were not unpinned in KiCad"

EESCHEMA_FILE = "eeschema.json"
COMMON_FILE = "kicad_common.json"
MPN_COLUMN_WIDTH = 200
STRAY_COLUMN = "MANUFACTURER"
ATOMIC_COLUMNS = ("MPN", "Manufacturer")


@dataclass(frozen=True)
class ChooserChange:
    """One old -> new line shown to the owner before any write."""

    file: str  # "common" or "eeschema"
    label: str
    old: str
    new: str


def _format_list(values: Sequence[str]) -> str:
    return ", ".join(values) if values else "(none)"


def _format_widths(widths: dict) -> str:
    return ", ".join(f"{k}: {v}" for k, v in widths.items()) if widths else "(none)"


def chooser_tables(dest_tables: Path) -> tuple[list[str], list[str], list[Issue]]:
    """Atomic_ symbol and footprint library nicknames listed in the Destination tables.

    Returns (symbol names, footprint names, issues). Footprint names holds
    ["Atomic_Footprints"] when fp-lib-table lists it, else []. An unreadable table
    is an Issue in the third element; INFO chooser.tables_read is always appended.
    """
    symbol_names: list[str] = []
    fp_names: list[str] = []
    issues: list[Issue] = []

    for filename, is_symbol_table in (("sym-lib-table", True), ("fp-lib-table", False)):
        path = dest_tables / filename
        if not path.exists():
            issues.append(Issue(
                Severity.WARNING,
                "chooser.no_tables",
                f"No {filename} found in {dest_tables}",
            ))
            continue
        loaded = kicad_files.load(path)
        if isinstance(loaded, Issue):
            issues.append(loaded)
            continue
        table = kicad_files.lib_table(loaded.root)
        if table is None:
            continue
        for entry in table.entries:
            if not entry.name:
                continue
            if is_symbol_table:
                if entry.name.startswith("Atomic_") and entry.name not in symbol_names:
                    symbol_names.append(entry.name)
            elif entry.name == "Atomic_Footprints" and "Atomic_Footprints" not in fp_names:
                fp_names.append("Atomic_Footprints")

    issues.append(Issue(
        Severity.INFO,
        "chooser.tables_read",
        f"Read the Atomic_ libraries from the tables in {dest_tables}",
    ))
    return symbol_names, fp_names, issues


def plan_pins(
    session: dict, symbol_libs: Sequence[str], fp_libs: Sequence[str]
) -> tuple[list[str], list[str]]:
    """New (pinned_symbol_libs, pinned_fp_libs): hand pins kept in order, stale Atomic_
    pins removed, wanted names not yet pinned appended sorted case-insensitively."""

    def _plan(existing: Sequence[str], wanted: Sequence[str]) -> list[str]:
        wanted_set = set(wanted)
        kept = [
            name for name in existing
            if not (name.startswith("Atomic_") and name not in wanted_set)
        ]
        kept_set = set(kept)
        additions = sorted(
            (name for name in wanted if name not in kept_set),
            key=str.casefold,
        )
        return kept + additions

    old_sym = session.get("pinned_symbol_libs")
    old_sym = old_sym if isinstance(old_sym, list) else []
    old_fp = session.get("pinned_fp_libs")
    old_fp = old_fp if isinstance(old_fp, list) else []
    return _plan(old_sym, symbol_libs), _plan(old_fp, fp_libs)


def plan_unpins(session: dict) -> tuple[list[str], list[str]]:
    """New (pinned_symbol_libs, pinned_fp_libs) for Unpin: every Atomic_ pin removed, every
    other entry kept where it was."""

    def _plan(existing: object) -> list:
        entries = existing if isinstance(existing, list) else []
        return [
            name for name in entries
            if not (isinstance(name, str) and name.startswith("Atomic_"))
        ]

    return _plan(session.get("pinned_symbol_libs")), _plan(session.get("pinned_fp_libs"))


def atomic_libraries_pinned(dest_tables: Path, *, config_base: Path | None = None) -> bool:
    """True when every Atomic_ library the tables in dest_tables name (the names Pin would pin)
    is already in pinned_symbol_libs / pinned_fp_libs of the newest kicad_common.json.

    The tick of the Pin menu item (D-12). Only reads: it writes, backs up and logs nothing and
    never applies the worktree or other-checkout gates of the step. No Atomic_ library named,
    unreadable or missing settings, or any OSError is False.
    """
    try:
        config_dir = find_kicad_config_dir(config_base)
        if not config_dir:
            return False
        common_path = config_dir / COMMON_FILE
        if not common_path.exists():
            return False
        read = _read_config(common_path, consequence=UNPIN_CONSEQUENCE)
        if isinstance(read, Issue):
            return False
        _src, common_config, _vars = read
        sym_names, fp_names, _issues = chooser_tables(dest_tables)
    except OSError:
        return False
    if not sym_names and not fp_names:
        return False
    session = common_config.get("session")
    session = session if isinstance(session, dict) else {}
    pinned_sym = session.get("pinned_symbol_libs")
    pinned_fp = session.get("pinned_fp_libs")
    pinned_sym = pinned_sym if isinstance(pinned_sym, list) else []
    pinned_fp = pinned_fp if isinstance(pinned_fp, list) else []
    return all(n in pinned_sym for n in sym_names) and all(n in pinned_fp for n in fp_names)


def plan_columns(lib_tree: dict) -> tuple[list[str], dict[str, int]]:
    """New (columns, column_widths): MPN and Manufacturer inserted right after
    Description (or Item, or at the front), the stray MANUFACTURER column removed,
    its width moved to Manufacturer when Manufacturer has none, MPN gets a default
    width when it has none. Other columns and their order are kept."""
    columns = lib_tree.get("columns")
    if not isinstance(columns, list) or not columns:
        columns = ["Item", "Description"]
    columns = [c for c in columns if isinstance(c, str)]

    widths_in = lib_tree.get("column_widths")
    widths_in = widths_in if isinstance(widths_in, dict) else {}

    def _valid_width(value: object) -> bool:
        return isinstance(value, int) and not isinstance(value, bool) and value > 0

    stray_width = widths_in.get(STRAY_COLUMN)
    stray_width = stray_width if _valid_width(stray_width) else None

    columns = [c for c in columns if c != STRAY_COLUMN]
    remainder = [c for c in columns if c not in ATOMIC_COLUMNS]

    if "Description" in remainder:
        idx = remainder.index("Description") + 1
    elif "Item" in remainder:
        idx = remainder.index("Item") + 1
    else:
        idx = 0
    new_columns = remainder[:idx] + list(ATOMIC_COLUMNS) + remainder[idx:]

    new_widths: dict[str, int] = {
        key: value for key, value in widths_in.items()
        if key != STRAY_COLUMN and _valid_width(value)
    }
    if "Manufacturer" not in new_widths and stray_width is not None:
        new_widths["Manufacturer"] = stray_width
    if "MPN" not in new_widths:
        new_widths["MPN"] = MPN_COLUMN_WIDTH

    return new_columns, new_widths


_CHOOSER_KEY_PATHS = {
    "common": (("session", "pinned_symbol_libs"), ("session", "pinned_fp_libs")),
    "eeschema": (("lib_tree", "columns"), ("lib_tree", "column_widths")),
}


def _get_path(obj: dict, path: tuple[str, ...]) -> object:
    for key in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def _only_chooser_keys_changed(before: dict, after: dict, file: str) -> bool:
    """True when after equals before with just this file's chooser keys set to after's values."""
    expected = copy.deepcopy(before)
    for path in _CHOOSER_KEY_PATHS[file]:
        node = expected
        for key in path[:-1]:
            node = node.setdefault(key, {})
        node[path[-1]] = _get_path(after, path)
    return after == expected


def _plan_chooser_changes(
    old_sym_pins: list[str],
    new_sym_pins: list[str],
    old_fp_pins: list[str],
    new_fp_pins: list[str],
    lib_tree: dict | None,
    new_columns: list[str] | None,
    new_widths: dict[str, int] | None,
) -> list[ChooserChange]:
    changes: list[ChooserChange] = []
    if new_sym_pins != old_sym_pins:
        changes.append(ChooserChange(
            "common", "Pinned symbol libraries",
            _format_list(old_sym_pins), _format_list(new_sym_pins),
        ))
    if new_fp_pins != old_fp_pins:
        changes.append(ChooserChange(
            "common", "Pinned footprint libraries",
            _format_list(old_fp_pins), _format_list(new_fp_pins),
        ))
    if lib_tree is not None:
        old_columns = lib_tree.get("columns")
        old_columns = old_columns if isinstance(old_columns, list) else []
        if new_columns != old_columns:
            changes.append(ChooserChange(
                "eeschema", "Symbol chooser columns",
                _format_list(old_columns), _format_list(new_columns or []),
            ))
        old_widths = lib_tree.get("column_widths")
        old_widths = old_widths if isinstance(old_widths, dict) else {}
        if new_widths != old_widths:
            changes.append(ChooserChange(
                "eeschema", "Symbol chooser column widths",
                _format_widths(old_widths), _format_widths(new_widths or {}),
            ))
    return changes


@dataclass(frozen=True)
class CheckoutMismatch:
    """The library folder the app works on and the folder KiCad's KICAD_LIB_GITHUB names,
    both as shown to the owner (forward slashes)."""

    library_folder: str
    kicad_folder: str


def wrong_checkout(repo_root: Path, configured: object) -> "CheckoutMismatch | None":
    """None when configured is not a non-blank string or names the same folder as
    repo_root, else the CheckoutMismatch (D-26)."""
    if not isinstance(configured, str) or not configured.strip():
        return None
    library_str = str(repo_root)
    if same_folder(library_str, configured):
        return None
    return CheckoutMismatch(
        library_folder=library_str.replace("\\", "/"),
        kicad_folder=configured.replace("\\", "/"),
    )


def wrong_checkout_refusal(m: CheckoutMismatch, action: str, *, generate_advice: bool = True) -> str:
    """The plain-language refusal naming both folders (D-26). generate_advice=False drops the
    Generate Tables remedy, which only fits an action that writes into the library folder."""
    remedy = (
        "Settings > Library Folder > Use KiCad's Folder, or press Generate Tables to "
        "point KiCad at this folder"
        if generate_advice
        else "Settings > Library Folder > Use KiCad's Folder"
    )
    return (
        f"{action}: this app is working on {m.library_folder}, but KiCad reads its "
        f"libraries from {m.kicad_folder} (KICAD_LIB_GITHUB). Switch with "
        f"{remedy}, then try again."
    )


def wrong_checkout_warning(m: CheckoutMismatch) -> str:
    """The plain-language non-blocking warning naming both folders (D-26)."""
    return (
        f"KiCad reads its libraries from {m.kicad_folder}, but this app is working on "
        f"{m.library_folder}. KiCad will not see new libraries or parts until they "
        f"exist in {m.kicad_folder}. Switch with "
        f"Settings > Library Folder > Use KiCad's Folder, or let the app point KiCad at "
        f"this folder when Generate Tables offers to."
    )


def wrong_checkout_delete_warning(m: CheckoutMismatch) -> str:
    """The same warning for Delete Part (D-26): a delete in the app's folder does not reach the folder KiCad reads,
    so the part stays visible in KiCad until it is deleted there too."""
    return (
        f"KiCad reads its libraries from {m.kicad_folder}, but this app is working on "
        f"{m.library_folder}. KiCad still shows this part until it is deleted from "
        f"{m.kicad_folder} too. Switch with "
        f"Settings > Library Folder > Use KiCad's Folder, or let the app point KiCad at "
        f"this folder when Generate Tables offers to."
    )


def wrong_checkout_undo_warning(m: CheckoutMismatch) -> str:
    """The same for Undo This Commit (D-26, plan 22-31): parts can come back, change or go, so it speaks of the undo."""
    return (
        f"KiCad reads its libraries from {m.kicad_folder}, but this app is working on "
        f"{m.library_folder}. KiCad does not see this undo until {m.kicad_folder} holds it too. Switch with "
        f"Settings > Library Folder > Use KiCad's Folder, or let the app point KiCad at "
        f"this folder when Generate Tables offers to."
    )


CHECKOUT_MISMATCH = "checkout.mismatch"


def checkout_mismatch(repo_root: Path, *, config_base: Path | None = None) -> "CheckoutMismatch | None":
    """Compare repo_root with the KICAD_LIB_GITHUB folder named in the newest
    kicad_common.json (D-26). None when there is no config folder or file, when
    KICAD_LIB_GITHUB is absent/blank/non-string, or when the file cannot be read
    (never a warning -- that is the existing path-variable sync's job). Qt-free and
    takes an injectable config_base so tests never read the owner's real config.
    """
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return None
    common_path = config_dir / COMMON_FILE
    if not common_path.exists():
        return None
    read = _read_config(common_path)
    if isinstance(read, Issue):
        return None
    _src, _config, old_vars = read
    return wrong_checkout(repo_root, old_vars.get("KICAD_LIB_GITHUB"))


def configured_library_folder(*, config_base: Path | None = None) -> str | None:
    """KiCad's KICAD_LIB_GITHUB text from the newest kicad_common.json, as written. None when
    it is unset, blank or not text, or when the config folder or file is missing or
    unreadable. The value is untrusted: callers check the folder before using it."""
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return None
    common_path = config_dir / COMMON_FILE
    if not common_path.exists():
        return None
    read = _read_config(common_path)
    if isinstance(read, Issue):
        return None
    _src, _config, old_vars = read
    value = old_vars.get("KICAD_LIB_GITHUB")
    if isinstance(value, str) and value.strip():
        return value
    return None


def _chooser_refusal(
    repo_root: Path, repo_str: str, old_vars: dict, refusal_text: str = PIN_REFUSAL_TEXT,
    *, generate_advice: bool = True,
) -> Issue | None:
    """A WARNING when the chooser setup must not run here, else None (D-17, D-26)."""
    if (repo_root / ".git").is_file():
        return Issue(
            Severity.WARNING,
            "chooser.worktree_refused",
            f"{refusal_text}: the library folder {repo_str} is a second working copy of the "
            f"library. Open the main copy of the library instead "
            f"(Settings > Library Folder > Open Library Collection...).",
        )
    mismatch = wrong_checkout(repo_root, old_vars.get("KICAD_LIB_GITHUB"))
    if mismatch is not None:
        return Issue(
            Severity.WARNING,
            "chooser.other_checkout_refused",
            wrong_checkout_refusal(mismatch, refusal_text, generate_advice=generate_advice),
        )
    return None


def _restore_common(common_path: Path, original_bytes: bytes) -> Issue:
    """Restore kicad_common.json after the second file could not be backed up or
    written; INFO chooser.restored, or ERROR chooser.restore_failed naming the file."""
    failure = fsutil.atomic_write_bytes(common_path, original_bytes)
    if failure is not None:
        return Issue(
            Severity.ERROR,
            "chooser.restore_failed",
            "Could not restore KiCad's settings file after the schematic editor "
            f"settings could not be written: {failure.text}",
        )
    return Issue(
        Severity.INFO,
        "chooser.restored",
        "Restored KiCad's settings file after the schematic editor settings could "
        "not be written",
    )


def _plan_pins_from_common(
    common_config: dict, sym_names: Sequence[str], fp_names: Sequence[str]
) -> tuple[list[str], list[str], list[str], list[str]]:
    """(old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins) from a parsed
    kicad_common.json and the wanted Atomic_ names."""
    session = common_config.get("session")
    session = session if isinstance(session, dict) else {}
    new_sym_pins, new_fp_pins = plan_pins(session, sym_names, fp_names)
    old_sym_pins = session.get("pinned_symbol_libs")
    old_sym_pins = old_sym_pins if isinstance(old_sym_pins, list) else []
    old_fp_pins = session.get("pinned_fp_libs")
    old_fp_pins = old_fp_pins if isinstance(old_fp_pins, list) else []
    return old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins


def _plan_unpins_from_common(common_config: dict) -> tuple[list[str], list[str], list[str], list[str]]:
    """(old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins) for Unpin from a parsed kicad_common.json."""
    session = common_config.get("session")
    session = session if isinstance(session, dict) else {}
    new_sym_pins, new_fp_pins = plan_unpins(session)
    old_sym_pins = session.get("pinned_symbol_libs")
    old_sym_pins = old_sym_pins if isinstance(old_sym_pins, list) else []
    old_fp_pins = session.get("pinned_fp_libs")
    old_fp_pins = old_fp_pins if isinstance(old_fp_pins, list) else []
    return old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins


@dataclass(frozen=True)
class _StepWords:
    """The texts and codes that differ between the Pin step and its reverse."""

    consequence: str
    refusal_text: str
    dir_not_found: str
    not_found: str  # takes {version}
    running: str  # takes {names}
    ok_code: str
    ok_text: str
    declined_code: str
    declined_text: str
    retry_hint: str  # the menu text to press again
    generate_advice: bool  # whether a wrong-checkout refusal may advise Generate Tables


_PIN_WORDS = _StepWords(
    consequence=PIN_CONSEQUENCE,
    refusal_text=PIN_REFUSAL_TEXT,
    dir_not_found="Could not find KiCad config directory; the Atomic_ libraries were not pinned in KiCad",
    not_found="KiCad's settings file was not found (start and close KiCad {version} once, then try again)",
    running=(
        "KiCad is open ({names}); it may undo the pins and columns when it exits. "
        "If it does, close KiCad and pin the Atomic_ libraries again."
    ),
    ok_code="chooser.ok",
    ok_text="The Atomic_ libraries are already pinned in KiCad; nothing to change",
    declined_code="chooser.declined",
    declined_text="The Atomic_ libraries were not pinned in KiCad (change declined)",
    retry_hint=PIN_ACTION_TEXT,
    generate_advice=True,
)
_UNPIN_WORDS = _StepWords(
    consequence=UNPIN_CONSEQUENCE,
    refusal_text=UNPIN_REFUSAL_TEXT,
    dir_not_found=(
        f"KiCad's settings were not found, so {UNPIN_CONSEQUENCE}. "
        "Start KiCad once, close it, then try again."
    ),
    not_found=(
        f"KiCad's settings file was not found, so {UNPIN_CONSEQUENCE}. "
        "Start KiCad {version} once, close it, then try again."
    ),
    running=(
        "KiCad is open ({names}); it may pin them again when it exits. "
        "If it does, close KiCad and unpin the Atomic_ libraries again."
    ),
    ok_code="chooser.unpin_ok",
    ok_text="The Atomic_ libraries are not pinned in KiCad; nothing to change",
    declined_code="chooser.unpin_declined",
    declined_text="The Atomic_ libraries were not unpinned in KiCad (change declined)",
    retry_hint="Unpin Atomic Libraries in KiCad",
    generate_advice=False,
)


def _read_eeschema(eeschema_path: Path) -> "tuple[object, dict, dict, list[str] | None, dict[str, int] | None] | Issue":
    """Read and parse eeschema.json, planning the new columns/widths.

    Returns (source, config, lib_tree, new_columns, new_widths) or the Issue that
    means nothing can be written (fsutil failure, bad JSON, bad shape).
    """
    src = fsutil.read_source(eeschema_path)
    if isinstance(src, Issue):
        return src
    try:
        config = json.loads(src.text)
    except json.JSONDecodeError:
        return Issue(
            Severity.ERROR,
            "chooser.bad_json",
            "Could not read KiCad's schematic editor settings: invalid JSON; "
            "nothing was written",
        )
    bad_shape = not isinstance(config, dict)
    lib_tree = {} if bad_shape else config.get("lib_tree", {})
    bad_shape = bad_shape or not isinstance(lib_tree, dict)
    if not bad_shape:
        columns_in = lib_tree.get("columns")
        widths_in = lib_tree.get("column_widths")
        bad_shape = (
            not (columns_in is None or isinstance(columns_in, list))
            or not (widths_in is None or isinstance(widths_in, dict))
        )
    if bad_shape:
        return Issue(
            Severity.ERROR,
            "chooser.bad_shape",
            "KiCad's schematic editor settings have an unexpected structure "
            "(its Symbol Chooser columns cannot be read); nothing was written",
        )
    new_columns, new_widths = plan_columns(lib_tree)
    return src, config, lib_tree, new_columns, new_widths


def sync_kicad_chooser(
    repo_root: Path,
    dest_tables: Path,
    *,
    config_base: Path | None = None,
    backup_root: Path | None = None,
    running: Callable[[], list[str]] | None = None,
    confirm: Callable[[list[ChooserChange]], bool | ConfirmAnswer] | None = None,
    unpin: bool = False,
) -> list[Issue]:
    """Pin every Atomic_ library from dest_tables and set the MPN/Manufacturer columns
    in the newest kicad_common.json and eeschema.json.

    With unpin=True the same step runs in reverse (D-12): every Atomic_ pin leaves the pinned
    lists of kicad_common.json, hand pins stay in order, and dest_tables, eeschema.json and the
    columns are not touched. Every gate, the confirm protocol, the backup, the write and the
    re-read are the same code.

    Nothing is written unless confirm(changes) answers True or ConfirmAnswer.WRITE.
    changes lists every old -> new line for both files. A missing confirm writes
    nothing. Refuses from a git worktree or a checkout other than the configured
    KICAD_LIB_GITHUB (D-26), before asking and again after the re-read. After a
    WRITE both files are re-read and the change recomputed on their current content
    (up to _PATH_VAR_PASSES times); the new texts are built from that fresh content.
    """
    words = _UNPIN_WORDS if unpin else _PIN_WORDS
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return [Issue(Severity.WARNING, "chooser.dir_not_found", words.dir_not_found)]

    common_path = config_dir / COMMON_FILE
    if not common_path.exists():
        return [Issue(
            Severity.WARNING, "chooser.not_found", words.not_found.format(version=config_dir.name),
        )]

    read =_read_config(common_path, consequence=words.consequence)
    if isinstance(read, Issue):
        return [read]
    common_src, common_config, old_vars = read

    issues: list[Issue] = []
    sym_names: list[str] = []
    fp_names: list[str] = []
    if not unpin:
        sym_names, fp_names, table_issues = chooser_tables(dest_tables)
        issues.extend(table_issues)

    def _plan_pin_lists(config: dict) -> tuple[list[str], list[str], list[str], list[str]]:
        if unpin:
            return _plan_unpins_from_common(config)
        return _plan_pins_from_common(config, sym_names, fp_names)

    old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins = _plan_pin_lists(common_config)

    eeschema_path = config_dir / EESCHEMA_FILE
    # Unpin never looks at eeschema.json: the columns stay
    eeschema_missing = unpin or not eeschema_path.exists()
    eeschema_src = None
    eeschema_config: dict | None = None
    lib_tree: dict | None = None
    new_columns: list[str] | None = None
    new_widths: dict[str, int] | None = None

    if unpin:
        pass
    elif eeschema_missing:
        issues.append(Issue(
            Severity.WARNING,
            "chooser.not_found",
            "KiCad's schematic editor settings were not found; start and close the "
            "Schematic Editor once to add the MPN and Manufacturer columns",
        ))
    else:
        read_eeschema = _read_eeschema(eeschema_path)
        if isinstance(read_eeschema, Issue):
            return issues + [read_eeschema]
        eeschema_src, eeschema_config, lib_tree, new_columns, new_widths = read_eeschema

    changes = _plan_chooser_changes(
        old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins,
        lib_tree, new_columns, new_widths,
    )
    if not changes:
        return issues + [Issue(Severity.INFO, words.ok_code, words.ok_text)]

    repo_str = str(repo_root).replace("\\", "/")
    refusal = _chooser_refusal(
        repo_root, repo_str, old_vars, words.refusal_text, generate_advice=words.generate_advice,
    )
    if refusal is not None:
        return issues + [refusal]

    if confirm is None:
        return issues + [Issue(
            Severity.WARNING,
            "chooser.confirm_required",
            f"{words.refusal_text}: no confirmation step was provided",
        )]

    names = (running or kicad_running)()
    for _ in range(_PATH_VAR_PASSES):
        answer = _as_answer(confirm(changes))
        if answer is ConfirmAnswer.RETRY:
            return issues + [Issue(
                Severity.INFO,
                "chooser.retry",
                "Checking again whether KiCad is still open...",
            )]
        if answer is not ConfirmAnswer.WRITE:
            return issues + [Issue(Severity.INFO, words.declined_code, words.declined_text)]

        # KiCad may have saved while the owner read the dialog: the write starts
        # from the files as they are now, never from the copy read before the
        # question (D-11)
        read = _read_config(common_path, consequence=words.consequence)
        if isinstance(read, Issue):
            return [read]
        common_src, common_config, old_vars = read

        if not eeschema_missing:
            read_eeschema = _read_eeschema(eeschema_path)
            if isinstance(read_eeschema, Issue):
                return [read_eeschema]
            eeschema_src, eeschema_config, lib_tree, new_columns, new_widths = read_eeschema

        old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins = _plan_pin_lists(common_config)

        fresh_changes =_plan_chooser_changes(
            old_sym_pins, new_sym_pins, old_fp_pins, new_fp_pins,
            lib_tree, new_columns, new_widths,
        )

        repo_str = str(repo_root).replace("\\", "/")
        refusal = _chooser_refusal(
            repo_root, repo_str, old_vars, words.refusal_text, generate_advice=words.generate_advice,
        )
        if refusal is not None:
            return issues + [refusal]

        if not fresh_changes:
            return issues + [Issue(Severity.INFO, words.ok_code, words.ok_text)]
        if fresh_changes == changes:
            break
        changes = fresh_changes
    else:
        return [Issue(
            Severity.WARNING,
            "chooser.keeps_changing",
            "KiCad's settings kept changing while you were asked; nothing "
            f"was written. Try {words.retry_hint} again.",
        )]

    if names:
        issues.append(Issue(
            Severity.WARNING, "chooser.kicad_running", words.running.format(names=", ".join(names)),
        ))

    common_changed = any(c.file == "common" for c in changes)
    eeschema_changed = any(c.file == "eeschema" for c in changes)

    new_common_text = None
    if common_changed:
        new_common = copy.deepcopy(common_config)
        new_session = new_common.setdefault("session", {})
        new_session["pinned_symbol_libs"] = new_sym_pins
        new_session["pinned_fp_libs"] = new_fp_pins
        new_common_text = json.dumps(new_common, indent=2, ensure_ascii=False) + "\n"
        if not _only_chooser_keys_changed(common_config, json.loads(new_common_text), "common"):
            return issues + [Issue(
                Severity.ERROR,
                "chooser.verify_failed",
                "Did not write KiCad's settings file: the new content would change "
                "more than the pinned libraries",
            )]
        new_common_text = fsutil.normalize_eol(new_common_text, common_src.eol)

    new_eeschema_text = None
    if eeschema_changed:
        new_eeschema = copy.deepcopy(eeschema_config)
        new_lib_tree = new_eeschema.setdefault("lib_tree", {})
        new_lib_tree["columns"] = new_columns
        new_lib_tree["column_widths"] = new_widths
        new_eeschema_text = json.dumps(new_eeschema, indent=2, ensure_ascii=False) + "\n"
        if not _only_chooser_keys_changed(eeschema_config, json.loads(new_eeschema_text), "eeschema"):
            return issues + [Issue(
                Severity.ERROR,
                "chooser.verify_failed",
                "Did not write KiCad's schematic editor settings: the new content "
                "would change more than the Symbol Chooser columns",
            )]
        new_eeschema_text = fsutil.normalize_eol(new_eeschema_text, eeschema_src.eol)

    original_common_bytes = common_path.read_bytes() if common_changed else None

    if common_changed:
        common_backup_dir = (backup_root or fsutil.default_backup_dir()) / "kicad_common" / config_dir.name
        backup = fsutil.backup_file(common_path, common_backup_dir)
        if isinstance(backup, Issue):
            return issues + [backup]
        issues.append(Issue(
            Severity.INFO, "chooser.backed_up", f"Backed up KiCad's settings file to {backup}"
        ))
        failure = fsutil.atomic_write_text(common_path, new_common_text, bom=common_src.bom)
        if failure is not None:
            return issues + [failure]
        issues.append(Issue(
            Severity.SUCCESS, "chooser.written",
            "Updated KiCad's settings file (restart KiCad to apply)",
        ))
        issues.extend(_prune_backups(common_backup_dir, common_path.name, keep=_KICAD_COMMON_BACKUPS_KEPT))

    if eeschema_changed:
        eeschema_backup_dir = (backup_root or fsutil.default_backup_dir()) / "eeschema" / config_dir.name
        backup2 = fsutil.backup_file(eeschema_path, eeschema_backup_dir)
        if isinstance(backup2, Issue):
            if common_changed:
                issues.append(_restore_common(common_path, original_common_bytes))
            return issues + [backup2]
        issues.append(Issue(
            Severity.INFO, "chooser.backed_up",
            f"Backed up KiCad's schematic editor settings to {backup2}",
        ))
        failure2 = fsutil.atomic_write_text(eeschema_path, new_eeschema_text, bom=eeschema_src.bom)
        if failure2 is not None:
            if common_changed:
                issues.append(_restore_common(common_path, original_common_bytes))
            return issues + [failure2]
        issues.append(Issue(
            Severity.SUCCESS, "chooser.written",
            "Updated KiCad's schematic editor settings (restart KiCad to apply)",
        ))
        issues.extend(_prune_backups(eeschema_backup_dir, eeschema_path.name, keep=_KICAD_COMMON_BACKUPS_KEPT))

    return issues
