import copy
import fnmatch
import json
import math
import os
import re
import stat
import sys
import threading
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Callable

from . import fsutil, kicad_files, userdirs
from .atomic_check import check_libraries, is_atomic, summary_line
from .collection import MODELS_DIR, OWN_DIR, STAGING_DIR, THIRD_PARTY_DIR, source_of
from .changes import mark_changes
from .kicad_process import kicad_running
from .models import (
    AddonPackage,
    AddonScan,
    FootprintLibrary,
    FootprintRef,
    Issue,
    ScanResult,
    Severity,
    SymbolLibrary,
)

FOOTPRINT_RE = re.compile(r'\(property\s+"Footprint"\s+"([^"]*)"')
CUSTOM_MODEL_PREFIX = "${CUSTOM_3DMODEL_DIR}/"
# A model stored inside the footprint file itself: no file to find, not an absolute path
EMBEDDED_MODEL_PREFIX = "kicad-embed://"
_VAR_MODEL_RE = re.compile(r"\$\{([A-Za-z0-9_]+)\}/(.*)", re.DOTALL)

# downloaded_examples holds vendor packages kept for the importer; never a library source
SKIP_DIRS = {
    "env", "venv", ".venv", ".git", ".claude", "__pycache__", "tests",
    "downloaded_examples",
}


_VERSION_RE = re.compile(r"[0-9]+(?:\.[0-9]+)*")


def parse_version(name: str) -> tuple[int, ...] | None:
    """Parse a dotted-integer folder name such as "10.0"; anything else gives None."""
    if not _VERSION_RE.fullmatch(name):
        return None
    return tuple(int(part) for part in name.split("."))


def newest_version_dirs(parent: Path) -> list[Path]:
    """Version-named subfolders of parent, newest first by numeric order."""
    try:
        found = [
            (version, d.name, d)
            for d in parent.iterdir()
            if (version := parse_version(d.name)) is not None and d.is_dir()
        ]
    except OSError:
        return []
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [d for _, _, d in found]


def _config_base(base: Path | None) -> Path | None:
    """The folder that holds KiCad's version folders: base, else the scratch folder's, else the platform's own."""
    if base is None:
        base = userdirs.kicad_config_base()
    if base is None:
        if sys.platform == "win32":
            appdata = os.environ.get("APPDATA")
            if not appdata:
                return None
            base = Path(appdata) / "kicad"
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Preferences" / "kicad"
        else:
            base = Path.home() / ".config" / "kicad"
    return base


def find_kicad_config_dir(base: Path | None = None) -> Path | None:
    """Find the newest KiCad user config directory (numeric version order).

    Without a base, the scratch folder's kicad folder is read while the scratch switch is set (D-35): an empty
    one means KiCad's settings are not found, never that the real ones are used.
    """
    base = _config_base(base)
    if base is None:
        return None
    versions = newest_version_dirs(base)
    return versions[0] if versions else None


def kicad_global_folders(base: Path | None = None) -> list[Path]:
    """Every KiCad settings folder that holds KiCad's global library lists (D-02), newest first.

    All version folders of the base (the scratch folder's kicad folder while the switch is set, D-35), then the
    version folders of KICAD_CONFIG_HOME when that variable names another folder. A write of the app's
    library lists never goes into any of them.
    """
    found: list[Path] = []
    config_base = _config_base(base)
    if config_base is not None:
        found.extend(newest_version_dirs(config_base))
    home = os.environ.get("KICAD_CONFIG_HOME", "").strip()
    if home:
        home_path = Path(home)
        if config_base is None or os.path.normcase(str(home_path)) != os.path.normcase(str(config_base)):
            found.extend(newest_version_dirs(home_path))
    return found


_KICAD_COMMON_BACKUPS_KEPT = 10


def _only_vars_changed(before: dict, after: dict, desired: dict[str, str]) -> bool:
    """True when after equals before with just the desired variables set in environment.vars."""
    expected = copy.deepcopy(before)
    env = expected.setdefault("environment", {})
    env["vars"] = {**(env.get("vars") or {}), **desired}
    return after == expected


# Moved to fsutil so the add-on record writer can use it too; kicad_setup keeps importing this name
_prune_backups = fsutil.prune_backups


def _path_var_refusal(repo_root: Path, repo_str: str) -> Issue | None:
    """A WARNING when the library folder is a git worktree, else None.

    Another folder than KiCad's KICAD_LIB_GITHUB is no longer refused: the change is
    offered through the confirm like any other (owner decision 2026-11-23).
    """
    if (repo_root / ".git").is_file():
        return Issue(
            Severity.WARNING,
            "config.worktree_refused",
            f"This library folder ({repo_str}) is a second working copy of the library, "
            f"so the path variables were not changed. Open the main copy of the library "
            f"instead (Settings > Library Folder > Open Library Collection...).",
        )
    return None


_PATH_VAR_PASSES = 3  # how often the confirm may be asked again when the file keeps changing

# What the path-variable step says it did not do; the Pin step passes its own to _read_config
PATH_VARS_CONSEQUENCE = "the path variables were not changed"


def _dir_not_found_issue() -> Issue:
    """The refusal when KiCad's settings folder is missing (one definition for every caller)."""
    return Issue(
        Severity.WARNING,
        "config.dir_not_found",
        f"KiCad's settings were not found, so {PATH_VARS_CONSEQUENCE}. "
        f"Start KiCad once, close it, then try again.",
    )


def _config_not_found_issue(config_dir: Path) -> Issue:
    """The refusal when the newest KiCad settings folder holds no settings file."""
    return Issue(
        Severity.WARNING,
        "config.not_found",
        f"KiCad's settings file was not found, so {PATH_VARS_CONSEQUENCE}. "
        f"Start KiCad {config_dir.name} once, close it, then try again.",
    )


def _read_config(config_file: Path, consequence: str = PATH_VARS_CONSEQUENCE) -> tuple[fsutil.SourceText, dict, dict] | Issue:
    """Read kicad_common.json: (source, parsed config, environment.vars) or the reason it cannot be used.

    Every refusal sentence ends with the consequence its caller supplies: the path-variable step says
    the path variables were not changed, the Pin step that the Atomic libraries were not pinned.
    """
    src = fsutil.read_source(config_file)
    if isinstance(src, Issue):
        if src.code == "fs.read_failed":
            return Issue(
                src.severity,
                src.code,
                f"KiCad's settings file could not be read, so {consequence}. "
                f"Close any program that has it open, then try again.",
            )
        if src.code == "fs.bad_encoding":
            return Issue(
                src.severity,
                src.code,
                f"KiCad's settings file is not plain text (it may be damaged), so {consequence}.",
            )
        return src
    try:
        config = json.loads(src.text)
    except json.JSONDecodeError as e:
        return Issue(
            Severity.ERROR,
            "config.bad_json",
            f"KiCad's settings file cannot be read (it may be damaged near line {e.lineno}), "
            f"so {consequence}.",
        )

    # KiCad 7 and 8 write "vars": null, so None counts as an empty object
    bad_shape = not isinstance(config, dict)
    env = {} if bad_shape else config.get("environment", {})
    bad_shape = bad_shape or not isinstance(env, dict)
    old_vars = {} if bad_shape else env.get("vars")
    if old_vars is None:
        old_vars = {}
    bad_shape = bad_shape or not isinstance(old_vars, dict)
    if bad_shape:
        return Issue(
            Severity.ERROR,
            "config.bad_shape",
            f"KiCad's settings file has an unexpected layout, so {consequence}.",
        )
    return src, config, old_vars


def _plan_changes(
    old_vars: dict, desired: dict[str, str]
) -> tuple[list[tuple[str, str | None, str]], list[Issue], list[Issue]]:
    """The variables that would change, the 'already set' lines and the 'set' lines."""
    changes: list[tuple[str, str | None, str]] = []
    ok_issues: list[Issue] = []
    set_issues: list[Issue] = []
    for key, value in desired.items():
        old = old_vars.get(key)
        if old != value:
            changes.append((key, old, value))
        if old == value:
            ok_issues.append(Issue(
                Severity.INFO, "config.var_ok", f"KiCad path '{key}' already set correctly"
            ))
        elif old is None:
            set_issues.append(Issue(
                Severity.SUCCESS, "config.var_set", f"KiCad path '{key}' set to: {value}"
            ))
        else:
            set_issues.append(Issue(
                Severity.SUCCESS,
                "config.var_set",
                f"KiCad path '{key}' updated: {old} -> {value}",
            ))
    return changes, ok_issues, set_issues


class ConfirmAnswer(Enum):
    """The answer of the path-variable confirm; plain True/False still mean write/decline."""

    WRITE = "write"
    DECLINE = "decline"
    RETRY = "retry"


def _as_answer(value) -> ConfirmAnswer:
    if isinstance(value, ConfirmAnswer):
        return value
    return ConfirmAnswer.WRITE if value is True else ConfirmAnswer.DECLINE


def _desired_path_vars(repo_root: Path, extra_vars: Mapping[str, str] | None = None) -> dict[str, str]:
    """The KiCad path variables this library folder would give: the app's two, then the extras sorted by name.

    An extra named like one of the app's two never replaces it (CAT-06); a name or value that is not
    text, or an empty name or value, is left out.
    """
    repo_str = str(repo_root).replace("\\", "/")
    desired = {
        "KICAD_LIB_GITHUB": repo_str,
        "CUSTOM_3DMODEL_DIR": f"{repo_str}/{OWN_DIR}/{MODELS_DIR}",
    }
    for name in sorted(extra_vars or {}):
        value = extra_vars[name]
        if isinstance(name, str) and isinstance(value, str) and name and value and name not in desired:
            desired[name] = value
    return desired


def current_path_vars(*, config_base: Path | None = None) -> dict[str, str] | None:
    """environment.vars of the newest kicad_common.json, or None when KiCad's settings cannot be read.

    Read-only: nothing is written or logged. None means there is no KiCad config folder or file, or the
    file is not usable; an empty dict means the file has no variables. The catalog window shows set / not
    set / set to a different folder from this.
    """
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return None
    config_file = config_dir / "kicad_common.json"
    if not config_file.exists():
        return None
    read = _read_config(config_file)
    if isinstance(read, Issue):
        return None
    return dict(read[2])


def would_change_path_vars(repo_root: Path, *, config_base: Path | None = None,
                           extra_vars: Mapping[str, str] | None = None) -> bool:
    """True when the newest kicad_common.json differs from the values repo_root (and extra_vars) would give.

    Read-only: nothing is written, logged or asked. A missing KiCad config folder or
    file, or one that cannot be read, gives False.
    """
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return False
    config_file = config_dir / "kicad_common.json"
    if not config_file.exists():
        return False
    read = _read_config(config_file)
    if isinstance(read, Issue):
        return False
    _src, _config, old_vars = read
    return bool(_plan_changes(old_vars, _desired_path_vars(repo_root, extra_vars))[0])


@dataclass(frozen=True)
class PathVarRows:
    """The settings file and every path variable the step covers: (variable, current value or None, wanted value)."""

    config_file: Path
    rows: tuple[tuple[str, str | None, str], ...]

    @property
    def changes(self) -> list[tuple[str, str | None, str]]:
        """The rows whose current value differs from the wanted one, in row order (the shape confirm receives)."""
        return [row for row in self.rows if row[1] != row[2]]


def path_var_rows(repo_root: Path, *, config_base: Path | None = None,
                  extra_vars: Mapping[str, str] | None = None) -> PathVarRows | Issue:
    """Every covered variable with its current and wanted value, or the Issue that blocks reading the file.

    Read-only: nothing is written, backed up, logged or asked. The Settings item shows its Already-right
    variant from this (D-10). The refusals are the very Issues sync_kicad_path_vars returns for the same
    file. The worktree check is not applied: reading is never refused.
    """
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return _dir_not_found_issue()
    config_file = config_dir / "kicad_common.json"
    if not config_file.exists():
        return _config_not_found_issue(config_dir)
    read = _read_config(config_file)
    if isinstance(read, Issue):
        return read
    old_vars = read[2]
    desired = _desired_path_vars(repo_root, extra_vars)
    return PathVarRows(config_file, tuple((name, old_vars.get(name), value) for name, value in desired.items()))


def sync_kicad_path_vars(
    repo_root: Path,
    *,
    config_base: Path | None = None,
    backup_root: Path | None = None,
    running: Callable[[], list[str]] | None = None,
    confirm: Callable[[list[tuple[str, str | None, str]]], bool | ConfirmAnswer] | None = None,
    extra_vars: Mapping[str, str] | None = None,
) -> list[Issue]:
    """Set KICAD_LIB_GITHUB and CUSTOM_3DMODEL_DIR, and the catalog libraries' variables, in the newest kicad_common.json.

    extra_vars (variable -> value, CAT-06) are the catalog libraries' variables: they join the app's two
    in one confirmation after one backup, listed after them sorted by name; one named like an app variable
    never replaces it. Nothing is written unless the values would change and confirm(changes) answers
    True or ConfirmAnswer.WRITE. changes lists only the variables that would change,
    as (variable, old value or None, new value). A missing confirm writes nothing.
    running() is called once, right before confirm, so the confirm can tell the owner
    that KiCad is open; ConfirmAnswer.RETRY returns a config.retry note and writes nothing.

    After a yes the file is read again and only these variables are set on top of its
    current content, so settings KiCad saved while the owner was asked survive. A different
    change list asks again (at most _PATH_VAR_PASSES times). The file is backed up first,
    re-parsed to prove only environment.vars changed, then replaced atomically. Older KiCad
    versions are never touched.
    """
    config_dir = find_kicad_config_dir(config_base)
    if not config_dir:
        return [_dir_not_found_issue()]

    config_file = config_dir / "kicad_common.json"
    if not config_file.exists():
        return [_config_not_found_issue(config_dir)]

    read = _read_config(config_file)
    if isinstance(read, Issue):
        return [read]
    src, config, old_vars = read

    repo_str = str(repo_root).replace("\\", "/")
    desired = _desired_path_vars(repo_root, extra_vars)

    changes, issues, set_issues = _plan_changes(old_vars, desired)
    if not set_issues:
        return issues

    refusal = _path_var_refusal(repo_root, repo_str)
    if refusal is not None:
        return issues + [refusal]
    if confirm is None:
        return issues + [Issue(
            Severity.WARNING,
            "config.confirm_required",
            "Not changing KiCad path variables: no confirmation step was provided",
        )]

    names = (running or kicad_running)()
    for _ in range(_PATH_VAR_PASSES):
        answer = _as_answer(confirm(changes))
        if answer is ConfirmAnswer.RETRY:
            return issues + [Issue(
                Severity.INFO, "config.retry", "Checking again whether KiCad is still open..."
            )]
        if answer is not ConfirmAnswer.WRITE:
            return issues + [Issue(
                Severity.INFO,
                "config.declined",
                "KiCad path variables left unchanged (change declined)",
            )]

        # KiCad may have saved while the owner read the dialog: the write starts from the
        # file as it is now, never from the copy read before the question (D-11)
        read = _read_config(config_file)
        if isinstance(read, Issue):
            return [read]
        src, config, old_vars = read
        fresh_changes, issues, set_issues = _plan_changes(old_vars, desired)
        if not fresh_changes:
            return issues
        refusal = _path_var_refusal(repo_root, repo_str)
        if refusal is not None:
            return issues + [refusal]
        if fresh_changes == changes:
            break
        changes = fresh_changes
    else:
        return [Issue(
            Severity.WARNING,
            "config.keeps_changing",
            "KiCad's settings file kept changing while you were asked; nothing was written. "
            "Press Generate Tables to try again.",
        )]

    new_config = copy.deepcopy(config)
    new_config.setdefault("environment", {})["vars"] = {**old_vars, **desired}
    new_text = json.dumps(new_config, indent=2, ensure_ascii=False) + "\n"
    if not _only_vars_changed(config, json.loads(new_text), desired):
        return issues + [Issue(
            Severity.ERROR,
            "config.verify_failed",
            "Did not write KiCad's settings file: the new content would change "
            "more than the path variables",
        )]
    new_text = fsutil.normalize_eol(new_text, src.eol)

    if names:
        issues.append(Issue(
            Severity.WARNING,
            "config.kicad_running",
            f"KiCad is open ({', '.join(names)}); it may undo these paths when it exits. "
            f"If they revert, close KiCad and press Generate Tables.",
        ))

    backup_dir = (backup_root or fsutil.default_backup_dir()) / "kicad_common" / config_dir.name
    backup = fsutil.backup_file(config_file, backup_dir)
    if isinstance(backup, Issue):
        return issues + [backup]
    issues.append(Issue(
        Severity.INFO, "config.backed_up", f"Backed up KiCad's settings file to {backup}"
    ))

    failure = fsutil.atomic_write_text(config_file, new_text, bom=src.bom)
    if failure is not None:
        return issues + [failure]

    issues.extend(set_issues)
    issues.append(Issue(
        Severity.SUCCESS, "config.written", f"Updated {config_file} (restart KiCad to apply)"
    ))
    issues.extend(_prune_backups(
        backup_dir, config_file.name, keep=_KICAD_COMMON_BACKUPS_KEPT
    ))
    return issues


def find_kicad_footprint_dir(base: Path | None = None, *,
                             platform: str | None = None) -> Path | None:
    """Auto-detect KiCad's default footprint library directory."""
    platform = sys.platform if platform is None else platform
    if base is None:
        if platform == "win32":
            base = Path("C:/Program Files/KiCad")
        elif platform == "darwin":
            base = Path("/Applications/KiCad")
        else:
            base = Path("/usr/share/kicad")

    if not base.exists():
        return None

    # Newest version first (e.g., 10.0 before 9.0)
    if platform == "win32":
        for v in newest_version_dirs(base):
            fp_dir = v / "share" / "kicad" / "footprints"
            if fp_dir.is_dir():
                return fp_dir
    else:
        fp_dir = base / "footprints"
        if fp_dir.is_dir():
            return fp_dir

    return None


def get_kicad_default_fp_nicknames(kicad_fp_dir: Path | None = None) -> set[str]:
    """Return the set of footprint library nicknames from KiCad's default install."""
    fp_dir = kicad_fp_dir or find_kicad_footprint_dir()
    if not fp_dir or not fp_dir.is_dir():
        return set()
    return {
        d.stem for d in fp_dir.iterdir()
        if d.is_dir() and d.suffix == ".pretty"
    }


def get_kicad_default_sym_nicknames(kicad_fp_dir: Path | None = None) -> set[str]:
    """The stems of KiCad's stock symbol libraries, found in the symbols folder beside its footprints."""
    fp_dir = kicad_fp_dir or find_kicad_footprint_dir()
    if not fp_dir:
        return set()
    try:
        return {
            f.stem for f in (fp_dir.parent / "symbols").iterdir()
            if f.suffix == ".kicad_sym" and f.is_file()
        }
    except OSError:
        return set()


def _determine_source(rel_path: str) -> str:
    return source_of(rel_path)


def _walk_matches(root: Path, pattern: str, *, dirs: bool = False, skip_top: bool = True) -> list[Path]:
    """Sorted files (or folders, dirs=True) under root whose name matches pattern.

    Top-level SKIP_DIRS (when skip_top), the download folder ThirdParty/.staging and a ".git"
    folder at any depth are never entered, so a collection's own repository internals and a running
    or leftover download are never read. Symlinked folders are not followed, and the name match
    follows the platform case rule, as rglob did. skip_top is False when root is a library
    source's own folder, where a folder named like a SKIP_DIRS entry is part of the clone.
    """
    found: list[Path] = []
    third_party = root / THIRD_PARTY_DIR
    for current, dirnames, filenames in os.walk(root):
        here = Path(current)
        at_top = skip_top and here == root
        dirnames[:] = [
            d for d in dirnames
            if d != ".git" and not (at_top and d in SKIP_DIRS)
            and not (d == STAGING_DIR and here == third_party)
        ]
        names = dirnames if dirs else filenames
        found.extend(Path(current, n) for n in names if fnmatch.fnmatch(n, pattern))
    return sorted(found)


def _collect_files(root: Path, pattern: str) -> list[Path]:
    return _walk_matches(root, pattern)


def _name_prefix(rel_path: str, prefixes: Mapping[str, str] | None) -> str:
    """The prefix the library names under ThirdParty/<id>/ get (the catalog's name rule, D-34); '' for any other path."""
    if not prefixes:
        return ""
    catalog_id = _catalog_id(rel_path)
    return prefixes.get(catalog_id, "") if catalog_id is not None else ""


def find_symbol_libs(root: Path, progress: Callable | None = None, *,
                     checking: Callable[[str | None], None] | None = None,
                     prefixes: Mapping[str, str] | None = None) -> list[SymbolLibrary]:
    """Every symbol library with its footprint links.

    checking is told each source as its first file is reached. It only reports: every file is still
    parsed, so a skip requested meanwhile never drops a library or a link. prefixes maps a catalog id to
    the prefix its library names get.
    """
    return _symbol_libs_from(root, _collect_files(root, "*.kicad_sym"), progress, checking, prefixes)


def _symbol_libs_from(root: Path, sym_files: list[Path], progress: Callable | None = None,
                      checking: Callable[[str | None], None] | None = None,
                      prefixes: Mapping[str, str] | None = None) -> list[SymbolLibrary]:
    """The symbol libraries of the given files, each with its rel_path taken against root."""
    libs = []
    previous: str | None = None
    for i, f in enumerate(sym_files):
        if progress:
            progress(f"Parsing symbol: {f.stem}", i, len(sym_files))
        rel = f.relative_to(root).as_posix()
        source = _determine_source(rel)
        if checking is not None and source != previous:
            checking(source)
        previous = source
        fp_refs, holds_symbol = _symbol_file_facts(f)
        libs.append(SymbolLibrary(
            nickname=_name_prefix(rel, prefixes) + f.stem,
            rel_path=rel,
            source=source,
            footprint_refs=fp_refs,
            empty=not holds_symbol,
        ))
    return libs


def find_footprint_libs(root: Path, progress: Callable | None = None, *,
                        prefixes: Mapping[str, str] | None = None) -> list[FootprintLibrary]:
    return _footprint_libs_from(root, _walk_matches(root, "*.pretty", dirs=True), progress, prefixes)


def _footprint_libs_from(root: Path, pretty_dirs: list[Path],
                         progress: Callable | None = None,
                         prefixes: Mapping[str, str] | None = None) -> list[FootprintLibrary]:
    """The footprint libraries of the given .pretty folders, each with its rel_path taken against root."""
    libs = []
    for i, d in enumerate(pretty_dirs):
        if progress:
            progress(f"Scanning footprint: {d.stem}", i, len(pretty_dirs))
        rel = d.relative_to(root).as_posix()
        source = _determine_source(rel)
        libs.append(FootprintLibrary(
            nickname=_name_prefix(rel, prefixes) + d.stem,
            rel_path=rel,
            source=source,
            empty=not _pretty_holds_footprint(d),
        ))
    return libs


_SYMBOL_RE = re.compile(r'\(\s*symbol\s+"')


def _pretty_holds_footprint(folder: Path) -> bool:
    """True when the .pretty folder holds a .kicad_mod file (also when it cannot be read: not empty)."""
    try:
        return any(
            child.suffix.lower() == ".kicad_mod" and child.is_file() for child in folder.iterdir()
        )
    except OSError:
        return True


def footprint_refs_of(sym_file: Path) -> list[FootprintRef]:
    """The footprint links (library name and footprint name) of one symbol file; none when it cannot be read."""
    return _symbol_file_facts(sym_file)[0]


def _symbol_file_facts(sym_file: Path) -> tuple[list[FootprintRef], bool]:
    """The footprint links of a symbol file and whether it holds a symbol, from one read.

    A file that cannot be read gives no links and counts as holding a symbol (not empty).
    """
    try:
        text = sym_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [], True
    return _footprint_refs_in(text), _SYMBOL_RE.search(text) is not None


def _footprint_refs_in(text: str) -> list[FootprintRef]:
    refs = []
    seen = set()
    for match in FOOTPRINT_RE.finditer(text):
        value = match.group(1).strip()
        if not value or ":" not in value:
            continue
        lib_name, fp_name = value.split(":", 1)
        key = (lib_name, fp_name)
        if key not in seen:
            seen.add(key)
            refs.append(FootprintRef(library_name=lib_name, footprint_name=fp_name))
    return refs


def _collide(libs: list, kind: str) -> list[Issue]:
    """Fill collision_peers for one library kind and return one Issue per shared nickname."""
    for lib in libs:
        lib.collision_peers = []
    groups: dict[str, list] = {}
    for lib in libs:
        groups.setdefault(lib.nickname, []).append(lib)

    issues = []
    for nickname, group in groups.items():
        if len(group) < 2:
            continue
        rel_paths = sorted(lib.rel_path for lib in group)
        for lib in group:
            lib.collision_peers = [p for p in rel_paths if p != lib.rel_path]
        issues.append(Issue(
            Severity.WARNING,
            "scan.nickname_collision",
            f"[{nickname}] {kind} library nickname is used by "
            f"{', '.join(rel_paths)}; only one of them can be selected",
        ))
    return issues


def find_nickname_collisions(sym_libs: list[SymbolLibrary],
                             fp_libs: list[FootprintLibrary]) -> list[Issue]:
    """Report nicknames shared within symbols or within footprints and record peers.

    Symbols and footprints are checked separately. Nicknames are never changed.
    """
    return _collide(sym_libs, "Symbol") + _collide(fp_libs, "Footprint")


def cross_reference(sym_libs: list[SymbolLibrary],
                    fp_libs: list[FootprintLibrary],
                    kicad_fp_dir: Path | None = None) -> list[Issue]:
    fp_nicknames = {lib.nickname for lib in fp_libs}
    kicad_defaults = get_kicad_default_fp_nicknames(kicad_fp_dir)
    issues = []

    for sym in sym_libs:
        for ref in sym.footprint_refs:
            if ref.library_name in fp_nicknames:
                ref.found_in_repo = True
            elif ref.library_name in kicad_defaults:
                ref.found_in_repo = True  # Available in KiCad's default libraries
            else:
                ref.found_in_repo = False
                issues.append(Issue(
                    Severity.WARNING,
                    "scan.footprint_lib_missing",
                    f"[{sym.nickname}] Footprint library '{ref.library_name}' "
                    f"not found in repo or KiCad defaults "
                    f"(referenced by {ref.footprint_name})",
                ))
    return issues


def _custom_model_names(root: Path) -> set[str]:
    """Exact relative names of every file under Custom/3DModels, case included."""
    # Compare against a set of names: a filesystem existence probe ignores case on Windows
    model_dir = root / OWN_DIR / MODELS_DIR
    return {
        p.relative_to(model_dir).as_posix()
        for p in model_dir.rglob("*") if p.is_file()
    }


def _exact_names(folder: Path) -> set[str]:
    """Exact relative names of every file under folder (forward slashes, case included, .git left out)."""
    names: set[str] = set()
    for current, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        base = Path(current).relative_to(folder)
        names.update((base / n).as_posix() for n in filenames)
    return names


def _usable_folder(folder: str) -> bool:
    """True for a clone-relative folder with no way out of the clone (the manifest already checks this)."""
    return (
        isinstance(folder, str) and not folder.startswith("/") and "\\" not in folder and ":" not in folder
        and ".." not in folder.split("/")
    )


def _var_model_missing(path: str, var_folders: Mapping[str, str], clone_dir: Path,
                       names: dict[str, set[str]]) -> bool | None:
    """True when a mapped ${VAR}/rest model is not in the folder VAR names; None when the rule does not apply.

    names caches the exact file names per folder of the clone, so each folder is walked once.
    """
    match = _VAR_MODEL_RE.match(path)
    if match is None:
        return None
    folder = var_folders.get(match.group(1))
    if folder is None or not _usable_folder(folder):
        return None
    if folder not in names:
        names[folder] = _exact_names(clone_dir / folder if folder else clone_dir)
    return match.group(2) not in names[folder]


def unresolved_var_models(clone_dir: Path, footprint_files: list[Path],
                          var_folders: Mapping[str, str]) -> list[str]:
    """The sorted 3D model paths of the footprint files that a mapped ${VAR} points at and that are not there.

    var_folders maps a variable to a folder of the clone ('' is the clone itself). File names are
    compared exactly, case included. Variables the map does not name are not checked.
    """
    names: dict[str, set[str]] = {}
    missing: set[str] = set()
    for mod_file in footprint_files:
        loaded = kicad_files.load(mod_file)
        if isinstance(loaded, Issue):
            continue
        name = kicad_files.footprint_name(loaded.root)
        if name is None:
            continue
        for model in kicad_files.find_models(name.node):
            if _var_model_missing(model.path, var_folders, clone_dir, names):
                missing.add(model.path)
    return sorted(missing)


def _check_model_files(root: Path, mod_files: list[Path], custom_names: set[str],
                       progress: Callable | None = None, *,
                       skip: Callable[[str], bool] | None = None,
                       checking: Callable[[str | None], None] | None = None,
                       skipped: set[str] | None = None,
                       model_vars: Mapping[str, Mapping[str, str]] | None = None) -> list[Issue]:
    """The 3D model path lines for the given footprint files.

    skip is asked for a file's source before the file is read; once it answers True the source goes
    into skipped, none of its files is read again and none of its lines is returned, even those found
    before the answer. checking is told each source as its first file is reached, then None at the end.
    model_vars maps a catalog id to {variable: clone folder}: a model path ${VAR}/rest in a footprint under
    ThirdParty/<id>/ is looked up by exact name in that folder (RESEARCH C2). Other variables are not checked.
    """
    found: list[tuple[str, Issue]] = []
    var_names: dict[str, dict[str, set[str]]] = {}
    skipped = skipped if skipped is not None else set()
    previous: str | None = None
    for i, mod_file in enumerate(mod_files):
        if progress:
            progress(f"Checking 3D paths: {mod_file.stem}", i, len(mod_files))
        rel = mod_file.relative_to(root).as_posix()
        source = _determine_source(rel)
        if checking is not None and source != previous:
            checking(source)
        previous = source
        if source in skipped:
            continue
        if skip is not None and skip(source):
            skipped.add(source)
            continue

        loaded = kicad_files.load(mod_file)
        if isinstance(loaded, Issue):
            found.append((source, Issue(Severity.WARNING, "scan.unreadable", f"[{rel}] {loaded.text}")))
            continue
        name = kicad_files.footprint_name(loaded.root)
        if name is None:
            continue

        is_custom = source == OWN_DIR
        parts = rel.split("/")
        catalog_id = parts[1] if len(parts) > 2 and parts[0] == THIRD_PARTY_DIR else None
        var_folders = model_vars.get(catalog_id) if model_vars and catalog_id else None
        for model in kicad_files.find_models(name.node):
            path = model.path
            if is_custom:
                if not path.startswith(CUSTOM_MODEL_PREFIX):
                    found.append((source, Issue(
                        Severity.WARNING,
                        "scan.model_var",
                        f"[{rel}] 3D model path does not use {CUSTOM_MODEL_PREFIX}: {path}",
                    )))
                elif path[len(CUSTOM_MODEL_PREFIX):] not in custom_names:
                    found.append((source, Issue(
                        Severity.WARNING,
                        "scan.model_missing",
                        f"[{rel}] 3D model not found in Custom/3DModels "
                        f"(names are case-sensitive): {path}",
                    )))
            elif path.startswith(EMBEDDED_MODEL_PREFIX):
                continue
            elif var_folders and path.startswith("${") and (missing := _var_model_missing(
                path, var_folders, root / THIRD_PARTY_DIR / catalog_id,
                var_names.setdefault(catalog_id, {}),
            )) is not None:
                if missing:
                    folder = var_folders[_VAR_MODEL_RE.match(path).group(1)]
                    where = "/".join(p for p in (THIRD_PARTY_DIR, catalog_id, folder) if p)
                    found.append((source, Issue(
                        Severity.WARNING,
                        "scan.model_missing",
                        f"[{rel}] 3D model not found in {where} (names are case-sensitive): {path}",
                    )))
            elif not path.startswith("${") and ("/" in path or "\\" in path):
                found.append((source, Issue(
                    Severity.WARNING,
                    "scan.model_absolute",
                    f"[{rel}] Absolute/non-variable 3D model path: {path}",
                )))
    if checking is not None:
        checking(None)
    return [issue for source, issue in found if source not in skipped]


_SKIP_CODE = "scan.models_skipped"


def models_skipped_issue(sources: Sequence[str], rechecked: Sequence[str] = ()) -> Issue:
    """The plain line saying which sources' 3D model paths were not checked.

    rechecked names the footprint libraries of those sources that were read again since.
    """
    names = " and ".join(sorted(sources))
    if rechecked:
        libs = ", ".join(sorted(rechecked))
        text = (f"3D model paths of {names} were not checked, except {libs} (rescanned since): "
                "skipped while the libraries loaded. Rescan checks them.")
    else:
        text = f"3D model paths of {names} were not checked: skipped while the libraries loaded. Rescan checks them."
    return Issue(Severity.INFO, _SKIP_CODE, text)


def models_rechecked(result: ScanResult) -> list[str]:
    """Sorted nicknames of the footprint libraries of a skipped source that were checked since.

    Counted only for skipped sources that still have an unchecked entry in models_unchecked; a
    result with skipped sources and an empty record reads as wholly unchecked.
    """
    active = {
        source for source in result.skipped_sources
        if any(_determine_source(path) == source for path in result.models_unchecked)
    }
    return sorted(
        lib.nickname for lib in result.footprint_libs
        if lib.source in active and lib.rel_path not in result.models_unchecked
    )


def check_3d_model_paths(root: Path, progress: Callable | None = None, *,
                         model_vars: Mapping[str, Mapping[str, str]] | None = None) -> list[Issue]:
    """Check footprint model paths: Custom/ must use ${CUSTOM_3DMODEL_DIR} and point at a real file.

    model_vars (catalog id -> {variable: clone folder}) adds the check of catalog libraries' ${VAR} paths.
    """
    return _check_model_files(
        root, _collect_files(root, "*.kicad_mod"), _custom_model_names(root), progress,
        model_vars=model_vars,
    )


def _unchecked_models(mod_files: list[Path], root: Path, fp_libs: list[FootprintLibrary],
                      skipped: set[str]) -> list[str]:
    """Footprint libraries of skipped sources, plus loose footprint files of theirs in no library."""
    unchecked = {lib.rel_path for lib in fp_libs if lib.source in skipped}
    for mod_file in mod_files:
        rel = mod_file.relative_to(root).as_posix()
        if _determine_source(rel) in skipped and not any(rel.startswith(f"{lib.rel_path}/") for lib in fp_libs):
            unchecked.add(rel)
    return sorted(unchecked)


def scan_all(repo_root: Path, progress: Callable | None = None,
             kicad_fp_dir: Path | None = None, *,
             skip: Callable[[str], bool] | None = None,
             checking: Callable[[str | None], None] | None = None,
             model_vars: Mapping[str, Mapping[str, str]] | None = None,
             prefixes: Mapping[str, str] | None = None) -> ScanResult:
    """Scan the whole repo.

    checking(source) is called as the symbol parse and then the 3D model path check reach each
    source's first file, then checking(None) at the end of the 3D model path check. skip(source) is
    asked only by the 3D model path check, before each file of a source not yet skipped; True stops
    that source's check at once and drops its lines (the result records the source in skipped_sources
    and what is left unchecked in models_unchecked). A skip requested while the symbols are read takes
    effect when that source's check starts. Both are plain callables, called from the scanning thread.
    The symbols are always read in full: a skip never drops a library or a footprint link.
    model_vars maps a catalog id to {variable: clone folder}; it feeds the 3D model check of catalog libraries.
    prefixes maps a catalog id to the prefix its library names get (the catalog's name rule, D-34).
    """
    # One 0-100 scale for the whole scan. Measured on the full repo (about 70 s): listing 0.25 s,
    # symbol links 6 s, the 3D model path check 63 s, so that check gets most of the bar
    def report(text: str, value: int) -> None:
        if progress:
            progress(text, value, 100)

    def banded(low: int, high: int) -> Callable | None:
        if not progress:
            return None

        def inner(text: str, i: int, n: int) -> None:
            progress(text, low + (high - low) * i // max(n, 1), 100)
        return inner

    report("Discovering files...", 0)

    fp_libs = find_footprint_libs(repo_root, banded(0, 1), prefixes=prefixes)
    sym_libs = find_symbol_libs(repo_root, banded(1, 10), checking=checking, prefixes=prefixes)

    report("Cross-referencing...", 10)
    issues = find_nickname_collisions(sym_libs, fp_libs)
    issues.extend(cross_reference(sym_libs, fp_libs, kicad_fp_dir))
    mod_files = _collect_files(repo_root, "*.kicad_mod")
    skipped: set[str] = set()
    issues.extend(_check_model_files(
        repo_root, mod_files, _custom_model_names(repo_root), banded(10, 92),
        skip=skip, checking=checking, skipped=skipped, model_vars=model_vars,
    ))
    models_unchecked: list[str] = []
    if skipped:
        issues.append(models_skipped_issue(sorted(skipped)))
        models_unchecked = _unchecked_models(mod_files, repo_root, fp_libs, skipped)

    report("Checking atomic parts...", 92)
    # The same KiCad libraries the cross-reference sees, so both agree on what exists (D-20)
    kicad_fp_dir = kicad_fp_dir if kicad_fp_dir is not None else find_kicad_footprint_dir()
    issues.extend(check_libraries(repo_root, sym_libs, fp_libs, kicad_fp_dir))

    report("Looking for changed parts...", 96)
    issues.extend(mark_changes(repo_root, sym_libs, fp_libs))

    report("Done", 100)

    return ScanResult(
        symbol_libs=sym_libs,
        footprint_libs=fp_libs,
        issues=issues,
        skipped_sources=sorted(skipped),
        models_unchecked=models_unchecked,
    )


# ── Rescan one library ───────────────────────────────────────────────

_MODEL_CODES = frozenset({"scan.unreadable", "scan.model_var", "scan.model_missing", "scan.model_absolute"})
_GLOBAL_CODES = frozenset({"scan.nickname_collision", "scan.footprint_lib_missing", "atomic.summary"})
_CHANGE_CODES = frozenset({
    "scan.symbol_new", "scan.symbol_changed", "scan.footprint_new", "scan.footprint_changed",
    "scan.changes_skipped",
})
# The start of the per-file skip line of changes.py; a test pins it against changes.py
_SKIP_FOR = "Change highlight skipped for "

_KIND_SYMBOL = "symbol"
_KIND_FOOTPRINT = "footprint"


@dataclass
class LibraryRescan:
    """The merged result of rescanning one library.

    issues are that library's own lines (for the one-line warning count); rechecked names the
    Atomic_ symbol libraries that were read again because they link to a rescanned footprint library.
    """
    result: ScanResult
    issues: list[Issue]
    rechecked: list[str]


def _full_needed(text: str) -> Issue:
    return Issue(Severity.INFO, "rescan.full_needed", text)


def _refresh_symbol_library(repo_root: Path, merged: ScanResult, index: int,
                            kicad_fp_dir: Path | None,
                            nickname: str | None = None) -> tuple[SymbolLibrary, list[Issue]]:
    """Read one symbol library again in place; returns it and its own lines (never the atomic summary).

    nickname is the name to give it (default: the one it had).
    """
    old = merged.symbol_libs[index]
    refs, holds_symbol = _symbol_file_facts(repo_root / old.rel_path)
    fresh = SymbolLibrary(
        nickname=nickname if nickname is not None else old.nickname,
        rel_path=old.rel_path,
        source=old.source,
        footprint_refs=refs,
        selected=old.selected,
        empty=not holds_symbol,
    )
    lines = [
        issue for issue in check_libraries(repo_root, [fresh], merged.footprint_libs, kicad_fp_dir)
        if issue.code != "atomic.summary"
    ]
    lines.extend(mark_changes(repo_root, [fresh], []))
    merged.symbol_libs[index] = fresh
    return fresh, lines


def _owns_symbol_issue(lib: SymbolLibrary, issue: Issue) -> bool:
    nickname = lib.nickname
    if issue.code.startswith("atomic.") and issue.code != "atomic.summary":
        return issue.text.startswith((f"{nickname} / ", f"{nickname}: "))
    if issue.code in ("scan.symbol_new", "scan.symbol_changed"):
        return issue.text.startswith(f"Symbol {nickname} / ")
    if issue.code == "scan.changes_skipped":
        return issue.text.startswith(f"{_SKIP_FOR}{Path(lib.rel_path).name}: ")
    return False


def _skip_line_file(issue: Issue) -> str | None:
    """The file name of a per-file change skip line, else None."""
    if issue.code != "scan.changes_skipped" or not issue.text.startswith(_SKIP_FOR):
        return None
    name, colon, _ = issue.text[len(_SKIP_FOR):].partition(": ")
    return name if colon else None


def _rank(issue: Issue) -> int:
    """scan_all's order: 3D path lines and the skip line, atomic lines, the atomic summary, then change lines."""
    if issue.code in _MODEL_CODES or issue.code == _SKIP_CODE:
        return 0
    if issue.code == "atomic.summary":
        return 2
    if issue.code.startswith("atomic."):
        return 1
    if issue.code in _CHANGE_CODES:
        return 3
    return 4


def rescan_library(
    repo_root: Path,
    previous: ScanResult,
    kind: str,
    rel_path: str,
    kicad_fp_dir: Path | None = None,
    *,
    model_vars: Mapping[str, Mapping[str, str]] | None = None,
    prefixes: Mapping[str, str] | None = None,
) -> LibraryRescan | Issue:
    """Read one library again and merge it into a copy of the last scan.

    kind is "symbol" or "footprint". The result has the libraries and lines a full scan would give
    (line order within a kind of line may differ). A footprint library also re-checks the Atomic_
    symbol libraries that link to it, because their footprint and 3D model verdicts read its files.
    previous is never mutated; the selected flags of the result are a snapshot the GUI re-applies.
    prefixes maps a catalog id to the prefix its library names get; given, the rescanned library takes
    the name its source's rule says, otherwise it keeps the name it had.

    Returns a rescan.full_needed Issue instead when only a full scan is right: the library is not
    in the last scan, was deleted or renamed, shares its nickname with another library, or its
    change lines cannot be told apart from another library's.
    """
    repo_root = Path(repo_root)
    merged = copy.deepcopy(previous)
    if kicad_fp_dir is None:
        kicad_fp_dir = find_kicad_footprint_dir()

    if kind == _KIND_SYMBOL:
        libs = merged.symbol_libs
    elif kind == _KIND_FOOTPRINT:
        libs = merged.footprint_libs
    else:
        libs = []
    index = next((i for i, lib in enumerate(libs) if lib.rel_path == rel_path), None)
    if index is None:
        return _full_needed(f"{rel_path} is not in the last scan; running a full rescan instead.")
    target = libs[index]
    nickname = target.nickname if prefixes is None else _name_prefix(rel_path, prefixes) + Path(rel_path).stem
    on_disk = (repo_root / rel_path).is_file() if kind == _KIND_SYMBOL else (repo_root / rel_path).is_dir()
    if not on_disk:
        return _full_needed(
            f"{target.nickname} is no longer at {rel_path} (deleted or renamed); running a full rescan instead."
        )
    if target.collision_peers:
        return _full_needed(
            f"{target.nickname} shares its name with another library; running a full rescan instead."
        )

    # The Atomic_ symbol libraries whose Footprint links name a rescanned footprint library
    recheck = [
        i for i, lib in enumerate(merged.symbol_libs)
        if kind == _KIND_FOOTPRINT and lib.atomic
        and any(ref.library_name in (target.nickname, nickname) for ref in lib.footprint_refs)
    ]
    for i in recheck:
        lib = merged.symbol_libs[i]
        if lib.collision_peers:
            return _full_needed(
                f"{lib.nickname} shares its name with another library; running a full rescan instead."
            )
        if not (repo_root / lib.rel_path).is_file():
            return _full_needed(
                f"{lib.nickname} is no longer at {lib.rel_path} (deleted or renamed); "
                "running a full rescan instead."
            )

    refreshed_symbols: list[SymbolLibrary] = []
    refreshed_footprint: FootprintLibrary | None = None
    if kind == _KIND_SYMBOL:
        fresh, own_lines = _refresh_symbol_library(repo_root, merged, index, kicad_fp_dir, nickname)
        refreshed_symbols.append(fresh)
        fresh_lines = list(own_lines)
    else:
        refreshed_footprint = FootprintLibrary(
            nickname=nickname, rel_path=target.rel_path, source=target.source,
            selected=target.selected, empty=not _pretty_holds_footprint(repo_root / rel_path),
        )
        merged.footprint_libs[index] = refreshed_footprint
        own_lines = _check_model_files(
            repo_root, sorted((repo_root / rel_path).rglob("*.kicad_mod")), _custom_model_names(repo_root),
            model_vars=model_vars,
        )
        own_lines.extend(mark_changes(repo_root, [], [refreshed_footprint]))
        fresh_lines = list(own_lines)
        for i in recheck:
            fresh, extra = _refresh_symbol_library(repo_root, merged, i, kicad_fp_dir)
            refreshed_symbols.append(fresh)
            fresh_lines.extend(extra)

    other_custom_folders = [
        repo_root / lib.rel_path for lib in merged.footprint_libs
        if lib.source == OWN_DIR and lib.rel_path != rel_path
    ]

    def footprint_owns(issue: Issue) -> bool | Issue:
        """True when the old line belongs to the rescanned footprint library; an Issue when it is ambiguous."""
        if issue.code in _MODEL_CODES:
            return issue.text.startswith(f"[{rel_path}/")
        if issue.code in ("scan.footprint_new", "scan.footprint_changed"):
            return issue.text.startswith((f"Footprint {target.nickname} / ", f"Footprint {nickname} / "))
        name = _skip_line_file(issue)
        if name is None or not name.lower().endswith(".kicad_mod"):
            return False
        if not any((folder / name).exists() for folder in other_custom_folders):
            return True
        if (repo_root / rel_path / name).exists():
            return _full_needed(
                f"The change check for {name} cannot be matched to one library; "
                "running a full rescan instead."
            )
        return False

    # The skip line is taken out and put back after the 3D path lines, so it stays beside them
    skip_line: Issue | None = None
    kept: list[Issue] = []
    for issue in previous.issues:
        if issue.code == _SKIP_CODE:
            skip_line = issue
            continue
        if issue.code in _GLOBAL_CODES:
            continue
        if any(_owns_symbol_issue(lib, issue) for lib in refreshed_symbols):
            continue
        if refreshed_footprint is not None:
            verdict = footprint_owns(issue)
            if isinstance(verdict, Issue):
                return verdict
            if verdict:
                continue
        kept.append(issue)

    # A line about the whole change check (no file name) is kept once, not added again
    for issue in fresh_lines:
        if issue.code == "scan.changes_skipped" and _skip_line_file(issue) is None and issue in kept:
            continue
        kept.append(issue)

    # A footprint library that a skip left unchecked was just checked: update the record and the line
    if refreshed_footprint is not None and rel_path in merged.models_unchecked:
        merged.models_unchecked.remove(rel_path)
        merged.skipped_sources = [
            source for source in merged.skipped_sources
            if any(_determine_source(path) == source for path in merged.models_unchecked)
        ]
        skip_line = (
            models_skipped_issue(merged.skipped_sources, models_rechecked(merged))
            if merged.skipped_sources else None
        )
    if skip_line is not None:
        kept.append(skip_line)

    collisions = find_nickname_collisions(merged.symbol_libs, merged.footprint_libs)
    cross = cross_reference(merged.symbol_libs, merged.footprint_libs, kicad_fp_dir)
    summary = summary_line(merged.symbol_libs)
    if summary is not None:
        kept.append(summary)
    kept.sort(key=_rank)
    merged.issues = collisions + cross + kept

    # The line about the whole change check belongs to no library
    own_lines = [
        issue for issue in own_lines
        if issue.code != "scan.changes_skipped" or _skip_line_file(issue) is not None
    ]
    if kind == _KIND_SYMBOL:
        own_lines.extend(issue for issue in cross if issue.text.startswith(f"[{nickname}] "))
    return LibraryRescan(
        result=merged,
        issues=own_lines,
        rechecked=[lib.nickname for lib in refreshed_symbols if lib.rel_path != rel_path],
    )


# ── One log line per catalog library and kind ────────────────────────

_CATALOG_SUMMARY_CODE = "scan.catalog_summary"
_CATALOG_MODEL_CODES = frozenset({"scan.model_missing", "scan.model_absolute", "scan.unreadable"})
_MISSING_LINK_RE = re.compile(r"^\[(?P<nickname>[^\]]*)\] Footprint library '(?P<library>.*)' not found in repo ")


def _catalog_id(rel_path: str) -> str | None:
    """The catalog id of a path under ThirdParty/<id>/ (never the staging folder), else None."""
    parts = rel_path.split("/")
    if len(parts) > 2 and parts[0] == THIRD_PARTY_DIR and parts[1] and parts[1] != STAGING_DIR:
        return parts[1]
    return None


def _catalog_group(issue: Issue, owner: Mapping[str, set[str | None]]) -> tuple[str, str] | None:
    """(catalog id, code) of a line that belongs to one catalog library and is summarized, else None."""
    if issue.code in _CATALOG_MODEL_CODES:
        if not issue.text.startswith("[") or "]" not in issue.text:
            return None
        found = _catalog_id(issue.text[1:issue.text.index("]")])
        return (found, issue.code) if found else None
    if issue.code == "scan.footprint_lib_missing":
        match = _MISSING_LINK_RE.match(issue.text)
        ids = owner.get(match.group("nickname")) if match else None
        # A nickname that symbol libraries outside the source also use cannot be told apart: its lines stay
        if ids is not None and len(ids) == 1 and None not in ids:
            return (next(iter(ids)), issue.code)
    return None


def _examples(items: Sequence[str], examples: int) -> str:
    """The first distinct items, then 'and {m} more' for the distinct ones left out."""
    distinct = list(dict.fromkeys(items))
    text = ", ".join(distinct[:examples])
    if len(distinct) > examples:
        text += f" and {len(distinct) - examples:,} more"
    return text


def _catalog_summary_text(name: str, code: str, items: list[str], count: int, examples: int) -> str:
    n = f"{count:,}"
    if code == "scan.model_absolute":
        if count == 1:
            return f"{name}: 1 footprint points its 3D model at a fixed folder instead of a path variable: {items[0]}."
        return (
            f"{name}: {n} footprints point their 3D model at a fixed folder instead of a path variable, "
            f"for example {_examples(items, examples)}."
        )
    if code == "scan.model_missing":
        if count == 1:
            return f"{name}: 1 3D model was not found (names are case-sensitive): {items[0]}."
        return f"{name}: {n} 3D models were not found (names are case-sensitive), for example {_examples(items, examples)}."
    if code == "scan.unreadable":
        if count == 1:
            return f"{name}: 1 footprint file could not be read: {items[0]}."
        return f"{name}: {n} footprint files could not be read, for example {_examples(items, examples)}."
    where = "KiCad's own libraries"
    if count == 1:
        return (
            f"{name}: 1 footprint link points to a footprint library that is not in your collection "
            f"or in {where}: {items[0]}."
        )
    return (
        f"{name}: {n} footprint links point to footprint libraries that are not in your collection "
        f"or in {where}: {_examples(items, examples)}."
    )


def _catalog_items(code: str, catalog_id: str, issues: list[Issue]) -> list[str]:
    """What each line of a group is about: a model path, a file inside the library folder, or a library name."""
    items = []
    for issue in issues:
        if code == "scan.unreadable":
            rel = issue.text[1:issue.text.index("]")]
            items.append(rel.removeprefix(f"{THIRD_PARTY_DIR}/{catalog_id}/"))
        elif code == "scan.footprint_lib_missing":
            items.append(_MISSING_LINK_RE.match(issue.text).group("library"))
        else:
            items.append(issue.text.rsplit(": ", 1)[-1])
    return items


def summarize_catalog_lines(issues: Sequence[Issue], scan: ScanResult, names: Mapping[str, str] | None = None,
                            *, examples: int = 5) -> list[Issue]:
    """The lines to write to the log: one warning per catalog library and kind instead of one per file.

    The 3D model lines (not found, fixed folder instead of a path variable, unreadable footprint file) of a
    ThirdParty/<id> library, and the missing footprint library links of its symbols, become one
    scan.catalog_summary warning each, with the count and the first few examples, placed where the first line of
    the group was. Every other line (Custom, collisions, notes) keeps its text and its place. names maps an id to
    its catalog name, the id when absent. A new list comes back; issues itself (and the ScanResult) are never
    changed, so only what is written to the log is shortened.
    """
    names = names or {}
    owner: dict[str, set[str | None]] = {}
    for lib in scan.symbol_libs:
        owner.setdefault(lib.nickname, set()).add(_catalog_id(lib.rel_path))
    keys = [_catalog_group(issue, owner) for issue in issues]
    groups: dict[tuple[str, str], list[Issue]] = {}
    for issue, key in zip(issues, keys):
        if key is not None:
            groups.setdefault(key, []).append(issue)
    result: list[Issue] = []
    written: set[tuple[str, str]] = set()
    for issue, key in zip(issues, keys):
        if key is None:
            result.append(issue)
        elif key not in written:
            written.add(key)
            catalog_id, code = key
            lines = groups[key]
            text = _catalog_summary_text(
                names.get(catalog_id, catalog_id), code, _catalog_items(code, catalog_id, lines), len(lines), examples,
            )
            result.append(Issue(Severity.WARNING, _CATALOG_SUMMARY_CODE, text))
    return result


# ── Rescan or drop one library source ────────────────────────────────

def _source_prefix(source_dir: str) -> str | None:
    """'ThirdParty/<id>/' for exactly one catalog source folder (never the staging folder), else None."""
    parts = source_dir.split("/") if isinstance(source_dir, str) else []
    if len(parts) != 2 or parts[0] != THIRD_PARTY_DIR or not parts[1] or parts[1] == STAGING_DIR:
        return None
    return f"{source_dir}/"


def _path_order(lib) -> Path:
    """The order a full scan lists libraries in (sorted paths)."""
    return Path(lib.rel_path)


def _replace_source(merged: ScanResult, source_dir: str, fresh_sym: list[SymbolLibrary],
                    fresh_fp: list[FootprintLibrary], fresh_lines: list[Issue],
                    kicad_fp_dir: Path | None, repo_root: Path | None) -> None:
    """Swap one source's libraries and lines in merged for the fresh ones and recompute what spans sources.

    The one helper scan_source and remove_source share. merged is changed in place (it is the caller's copy).
    Nickname collisions, footprint links and the atomic summary are recomputed over every library; the
    atomic and change lines of the other sources are kept as they were (they concern Custom).
    """
    prefix = f"{source_dir}/"
    source_id = source_dir.split("/", 1)[1]
    kept_names = {lib.nickname for lib in merged.symbol_libs if not lib.rel_path.startswith(prefix)}
    # An Atomic_ library of the source whose name another library shares: its lines cannot be told apart
    owned = [
        lib for lib in merged.symbol_libs
        if lib.rel_path.startswith(prefix) and lib.atomic and lib.nickname not in kept_names
    ]
    merged.symbol_libs = sorted(
        [lib for lib in merged.symbol_libs if not lib.rel_path.startswith(prefix)] + fresh_sym, key=_path_order
    )
    merged.footprint_libs = sorted(
        [lib for lib in merged.footprint_libs if not lib.rel_path.startswith(prefix)] + fresh_fp, key=_path_order
    )

    lines = list(fresh_lines)
    if repo_root is not None and any(is_atomic(lib.nickname) for lib in fresh_sym):
        lines.extend(
            issue for issue in check_libraries(repo_root, fresh_sym, merged.footprint_libs, kicad_fp_dir)
            if issue.code != "atomic.summary"
        )

    skip_line: Issue | None = None
    kept: list[Issue] = []
    for issue in merged.issues:
        if issue.code == _SKIP_CODE:
            skip_line = issue
            continue
        if issue.code in _GLOBAL_CODES:
            continue
        if issue.code in _MODEL_CODES and issue.text.startswith(f"[{prefix}"):
            continue
        if any(_owns_symbol_issue(lib, issue) for lib in owned):
            continue
        kept.append(issue)
    kept.extend(lines)

    # The source is read again with its 3D paths checked, so it no longer counts as skipped
    if source_id in merged.skipped_sources:
        merged.models_unchecked = [path for path in merged.models_unchecked if not path.startswith(prefix)]
        if not any(_determine_source(path) == source_id for path in merged.models_unchecked):
            merged.skipped_sources.remove(source_id)
        skip_line = (
            models_skipped_issue(merged.skipped_sources, models_rechecked(merged))
            if merged.skipped_sources else None
        )
    if skip_line is not None:
        kept.append(skip_line)

    collisions = find_nickname_collisions(merged.symbol_libs, merged.footprint_libs)
    cross = cross_reference(merged.symbol_libs, merged.footprint_libs, kicad_fp_dir)
    summary = summary_line(merged.symbol_libs)
    if summary is not None:
        kept.append(summary)
    kept.sort(key=_rank)
    merged.issues = collisions + cross + kept


def scan_source(
    repo_root: Path,
    previous: ScanResult | None,
    source_dir: str,
    kicad_fp_dir: Path | None = None,
    *,
    model_vars: Mapping[str, Mapping[str, str]] | None = None,
    progress: Callable[[int, int], None] | None = None,
    prefixes: Mapping[str, str] | None = None,
) -> ScanResult | Issue:
    """Read one catalog source (ThirdParty/<id>) again and merge it into a copy of the last scan (D-18).

    The result has the libraries and lines a full scan_all of the same tree would give (line order
    aside), without reading any other source. previous is never mutated; the selected flags of the
    result are a snapshot the GUI re-applies. model_vars maps a catalog id to {variable: clone folder};
    prefixes maps a catalog id to the prefix its library names get.
    progress(done, total) counts the symbol files read and the footprint files checked (total is both together);
    it never goes down and ends with (total, total).

    Returns a rescan.full_needed Issue instead when only a full scan is right: there is no earlier scan,
    source_dir is not exactly one ThirdParty/<id> folder, or that folder is not on disk.
    """
    if _source_prefix(source_dir) is None:
        return _full_needed(
            f"{source_dir or 'That folder'} is not one library source folder; running a full rescan instead."
        )
    if previous is None:
        return _full_needed("There is no earlier scan to update; running a full rescan instead.")
    repo_root = Path(repo_root)
    folder = repo_root / source_dir
    if not folder.is_dir():
        return _full_needed(f"{source_dir} is not on disk; running a full rescan instead.")
    if kicad_fp_dir is None:
        kicad_fp_dir = find_kicad_footprint_dir()

    merged = copy.deepcopy(previous)
    sym_files = _walk_matches(folder, "*.kicad_sym", skip_top=False)
    pretty_dirs = _walk_matches(folder, "*.pretty", dirs=True, skip_top=False)
    mod_files = _walk_matches(folder, "*.kicad_mod", skip_top=False)
    total = len(sym_files) + len(mod_files)
    sym_progress = mod_progress = None
    if progress is not None:
        def sym_progress(_text, done, _count):
            progress(done, total)

        def mod_progress(_text, done, _count):
            progress(len(sym_files) + done, total)
    # The symbols first, then the footprints, so the count only goes up
    fresh_sym = _symbol_libs_from(repo_root, sym_files, sym_progress, None, prefixes)
    # The custom model names are only read for a Custom footprint, never for a catalog source
    lines = _check_model_files(repo_root, mod_files, set(), mod_progress, model_vars=model_vars)
    if progress is not None and total:
        progress(total, total)
    _replace_source(
        merged, source_dir, fresh_sym,
        _footprint_libs_from(repo_root, pretty_dirs, None, prefixes), lines, kicad_fp_dir, repo_root,
    )
    return merged


def remove_source(previous: ScanResult, source_dir: str, kicad_fp_dir: Path | None = None) -> ScanResult:
    """The last scan without one catalog source (D-21): what scan_all gives once ThirdParty/<id> is deleted.

    Its libraries and lines leave; nickname collisions and footprint links are recomputed for the rest.
    Nothing is read from disk. previous is never mutated. A source_dir that is not exactly one
    ThirdParty/<id> folder drops nothing: a copy of previous comes back.
    """
    merged = copy.deepcopy(previous)
    if _source_prefix(source_dir) is None:
        return merged
    if kicad_fp_dir is None:
        kicad_fp_dir = find_kicad_footprint_dir()
    _replace_source(merged, source_dir, [], [], [], kicad_fp_dir, None)
    return merged


def scan_own(
    repo_root: Path,
    previous: ScanResult | None,
    kicad_fp_dir: Path | None = None,
    *,
    model_vars: Mapping[str, Mapping[str, str]] | None = None,
    prefixes: Mapping[str, str] | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> ScanResult | Issue:
    """Read Custom again and merge it into a copy of the last scan (Phase 22: after a Pull, later after a delete).

    The result has the libraries and lines a full scan_all of the same tree would give (line order aside), without
    reading another source: Custom's libraries, its 3D model lines, the atomic check of its libraries, the change marks
    and every line that spans sources (name clashes, footprint links, the atomic summary) are fresh, everything else is
    kept as it was. The atomic check reads, besides Custom, only the footprint folders its parts link to. previous is
    never mutated; the selected flags of the result are a snapshot the GUI re-applies. progress(done, total) counts the
    files read and ends with (total, total).

    Returns a rescan.full_needed Issue instead when only a full scan is right: there is no earlier scan, Custom is not
    on disk, an Atomic_ library of Custom shares its name with a library of another source (their lines cannot be told
    apart), or an Atomic_ library of another source links to a footprint library of Custom (its verdict reads Custom).
    """
    if previous is None:
        return _full_needed("There is no earlier scan to update; running a full rescan instead.")
    repo_root = Path(repo_root)
    folder = repo_root / OWN_DIR
    if not folder.is_dir():
        return _full_needed(f"{OWN_DIR} is not on disk; running a full rescan instead.")
    if kicad_fp_dir is None:
        kicad_fp_dir = find_kicad_footprint_dir()

    prefix = f"{OWN_DIR}/"
    merged = copy.deepcopy(previous)
    old_own = [lib for lib in merged.symbol_libs if lib.rel_path.startswith(prefix)]
    old_own_fp = [lib for lib in merged.footprint_libs if lib.rel_path.startswith(prefix)]
    others = [lib for lib in merged.symbol_libs if not lib.rel_path.startswith(prefix)]

    sym_files = _walk_matches(folder, "*.kicad_sym", skip_top=False)
    pretty_dirs = _walk_matches(folder, "*.pretty", dirs=True, skip_top=False)
    mod_files = _walk_matches(folder, "*.kicad_mod", skip_top=False)
    total = len(sym_files) + len(mod_files)
    sym_progress = mod_progress = None
    if progress is not None:
        def sym_progress(_text, done, _count):
            progress(done, total)

        def mod_progress(_text, done, _count):
            progress(len(sym_files) + done, total)
    # The symbols first, then the footprints, so the count only goes up
    fresh_sym = _symbol_libs_from(repo_root, sym_files, sym_progress, None, prefixes)
    fresh_fp = _footprint_libs_from(repo_root, pretty_dirs, None, prefixes)

    # Lines of an Atomic_ library are matched by its name: another source's library of that name makes them ambiguous
    other_names = {lib.nickname for lib in others}
    if any(lib.nickname in other_names for lib in (*old_own, *fresh_sym) if is_atomic(lib.nickname)):
        return _full_needed(
            "An Atomic_ library of Custom shares its name with a library of another source; running a full rescan instead."
        )
    own_footprint_names = {lib.nickname for lib in (*old_own_fp, *fresh_fp)}
    if any(
        lib.atomic and any(ref.library_name in own_footprint_names for ref in lib.footprint_refs) for lib in others
    ):
        return _full_needed(
            "An Atomic_ library of another source links to a footprint library of Custom; running a full rescan instead."
        )

    model_lines = _check_model_files(repo_root, mod_files, _custom_model_names(repo_root), mod_progress, model_vars=model_vars)
    if progress is not None and total:
        progress(total, total)
    merged.symbol_libs = sorted(others + fresh_sym, key=_path_order)
    merged.footprint_libs = sorted(
        [lib for lib in merged.footprint_libs if not lib.rel_path.startswith(prefix)] + fresh_fp, key=_path_order
    )
    lines = list(model_lines)
    lines.extend(
        issue for issue in check_libraries(repo_root, fresh_sym, merged.footprint_libs, kicad_fp_dir)
        if issue.code != "atomic.summary"
    )
    lines.extend(mark_changes(repo_root, fresh_sym, fresh_fp))

    owned = [lib for lib in old_own if is_atomic(lib.nickname)]
    skip_line: Issue | None = None
    kept: list[Issue] = []
    for issue in merged.issues:
        if issue.code == _SKIP_CODE:
            skip_line = issue
            continue
        if issue.code in _GLOBAL_CODES or issue.code in _CHANGE_CODES:
            continue  # recomputed over every library, or about Custom only
        if issue.code in _MODEL_CODES and issue.text.startswith(f"[{prefix}"):
            continue
        if any(_owns_symbol_issue(lib, issue) for lib in owned):
            continue
        kept.append(issue)
    kept.extend(lines)

    # Custom is read again with its 3D paths checked, so it no longer counts as skipped
    if OWN_DIR in merged.skipped_sources:
        merged.models_unchecked = [path for path in merged.models_unchecked if not path.startswith(prefix)]
        if not any(_determine_source(path) == OWN_DIR for path in merged.models_unchecked):
            merged.skipped_sources.remove(OWN_DIR)
        skip_line = (
            models_skipped_issue(merged.skipped_sources, models_rechecked(merged))
            if merged.skipped_sources else None
        )
    if skip_line is not None:
        kept.append(skip_line)

    collisions = find_nickname_collisions(merged.symbol_libs, merged.footprint_libs)
    cross = cross_reference(merged.symbol_libs, merged.footprint_libs, kicad_fp_dir)
    summary = summary_line(merged.symbol_libs)
    if summary is not None:
        kept.append(summary)
    kept.sort(key=_rank)
    merged.issues = collisions + cross + kept
    return merged


# ── KiCad's add-on folder (D-41) ─────────────────────────────────────

_ADDON_SYMBOLS = "symbols"
_ADDON_FOOTPRINTS = "footprints"
# A model path into a package: any KiCad version's variable (a KiCad 9 package's ${KICAD9_3RD_PARTY} works under KiCad 10)
_ADDON_VAR_RE = re.compile(r"\$\{KICAD\d+_3RD_PARTY\}/(.+)", re.DOTALL)
# The folders of a model path that name its place: 3dmodels/<package>
_ADDON_MODEL_FOLDER_PARTS = 2
_ADDON_SUMMARY_CODE = "scan.addon_summary"
_ADDON_LINK_RE = re.compile(r"^\[(?P<nickname>[^\]]*)\] Footprint library '(?P<library>.*)' not found in ")


def _addon_package_folders(third_party: Path, kind: str) -> list[str]:
    """The names of the package folders under <third_party>/<kind>: no dot folder (the staging folder), no link."""
    try:
        return sorted(
            d.name for d in (third_party / kind).iterdir()
            if d.is_dir() and not d.is_symlink() and not d.name.startswith(".")
        )
    except OSError:
        return []


def _top_file_names(folder: Path) -> set[str]:
    """Exact names of the files directly in folder."""
    try:
        return {child.name for child in folder.iterdir() if child.is_file()}
    except OSError:
        return set()


def _addon_model_missing(rest: str, third_party: Path, cache: dict[str, set[str]]) -> bool:
    """True when a ${KICAD<n>_3RD_PARTY}/rest model is not in the add-on folder (exact names, case included).

    The names are read once per folder named by the first two parts of rest (3dmodels/<package>). A path that
    climbs out of the add-on folder, or names a drive, is not found without anything being read.
    """
    parts = [part for part in rest.replace("\\", "/").split("/") if part not in ("", ".")]
    if not parts or ".." in parts or any(":" in part for part in parts):
        return True
    folders, name = parts[:-1], parts[-1]
    key_parts = folders[:_ADDON_MODEL_FOLDER_PARTS]
    key = "/".join(key_parts)
    if key not in cache:
        cache[key] = _exact_names(third_party.joinpath(*key_parts)) if key_parts else _top_file_names(third_party)
    return "/".join(folders[_ADDON_MODEL_FOLDER_PARTS:] + [name]) not in cache[key]


@dataclass(frozen=True)
class _AddonSymbolFacts:
    """What one symbol file of an add-on package gave: its place, name, footprint links and whether it holds a symbol."""
    rel_path: str
    stem: str
    refs: tuple[tuple[str, str], ...]
    holds_symbol: bool


@dataclass(frozen=True)
class _AddonPrettyFacts:
    rel_path: str
    stem: str
    holds_footprint: bool


@dataclass(frozen=True)
class _AddonModelFacts:
    """What one footprint file gave: its place and either the scan.unreadable line or its 3D model paths."""
    rel: str
    unreadable: str | None
    paths: tuple[str, ...]


@dataclass(frozen=True)
class _AddonPackageFacts:
    """Everything read from one add-on package's files, with the fingerprint of the folders it was read from."""
    fingerprint: tuple | None
    symbols: tuple[_AddonSymbolFacts, ...]
    pretties: tuple[_AddonPrettyFacts, ...]
    models: tuple[_AddonModelFacts, ...]


class AddonReadCache:
    """The facts read from KiCad's add-on packages, kept between reads while a package's folders are unchanged.

    The store is also kept on disk between app starts (scan_cache.save_addon_store and load_addon_store); a
    change count and a saved count per add-on folder say whether the file still holds what the store holds.
    """

    def __init__(self) -> None:
        # A cancelled read keeps running beside the next one, so two reads can use the store at once
        self._lock = threading.Lock()
        self._packages: dict[tuple[str, str], _AddonPackageFacts] = {}
        self._changes: dict[str, int] = {}
        self._saved: dict[str, int] = {}
        # load_once: a read arriving while the kept file is loaded waits for the load, then reuses it
        self._load_lock = threading.Lock()
        self._loaded: set[str] = set()

    def get(self, third_party: Path, folder_id: str) -> _AddonPackageFacts | None:
        with self._lock:
            return self._packages.get((str(third_party), folder_id))

    def put(self, third_party: Path, folder_id: str, facts: _AddonPackageFacts) -> None:
        key = str(third_party)
        with self._lock:
            self._packages[(key, folder_id)] = facts
            self._changes[key] = self._changes.get(key, 0) + 1

    def retain(self, third_party: Path, folder_ids: Collection[str]) -> None:
        """Drop the packages of third_party that are not in folder_ids (their folders are gone)."""
        key = str(third_party)
        with self._lock:
            stale = [k for k in self._packages if k[0] == key and k[1] not in folder_ids]
            for k in stale:
                del self._packages[k]
            if stale:
                self._changes[key] = self._changes.get(key, 0) + 1

    def unsaved(self, third_party: Path) -> tuple[int, list] | None:
        """(change count, the folder's packages as JSON types by folder id) when the kept file is behind, else None."""
        key = str(third_party)
        with self._lock:
            count = self._changes.get(key, 0)
            if self._saved.get(key, 0) == count:
                return None
            held = sorted(((k[1], v) for k, v in self._packages.items() if k[0] == key), key=lambda pair: pair[0])
        # The facts are immutable, so they are encoded outside the lock
        return count, [_addon_facts_json(folder_id, facts) for folder_id, facts in held]

    def mark_saved(self, third_party: Path, count: int) -> None:
        """Record that the kept file holds the store as it was at change count count."""
        with self._lock:
            self._saved[str(third_party)] = count

    def restore(self, third_party: Path, packages) -> bool:
        """Take the packages of a kept read (JSON types) for third_party; all or nothing, False for anything odd."""
        try:
            if type(packages) is not list:
                return False
            decoded: dict[str, _AddonPackageFacts] = {}
            for item in packages:
                folder_id, facts = _addon_facts_from_json(item)
                if folder_id in decoded:
                    return False
                decoded[folder_id] = facts
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
            return False
        key = str(third_party)
        with self._lock:
            held = any(k[0] == key for k in self._packages)
            for folder_id, facts in decoded.items():
                self._packages.setdefault((key, folder_id), facts)
            if not held:
                # The store was empty for this folder: it now holds exactly what the file holds
                self._saved[key] = self._changes.get(key, 0)
        return True

    def load_once(self, third_party: Path, load: Callable[[], object]) -> None:
        """Run load() the first time it is asked for this add-on folder in the store's life; a later call waits for it."""
        key = str(third_party)
        with self._load_lock:
            if key in self._loaded:
                return
            try:
                load()
            finally:
                self._loaded.add(key)


_ADDON_ABSENT = ("absent",)


# One package as JSON types: [folder_id, [symbols_part, footprints_part], symbols, pretties, models]. A fingerprint
# part is ["absent"] or a list of ["d", name] and ["f", name, size, mtime_ns, born]. The kept file is untrusted when
# read back, so the decoder checks every length and type and raises ValueError for anything else.

def _addon_facts_json(folder_id: str, facts: _AddonPackageFacts) -> list:
    """One package's facts as JSON types (ValueError for a package with no fingerprint: it is never kept)."""
    if facts.fingerprint is None:
        raise ValueError("a package without a fingerprint is not kept")
    parts = [["absent"] if part == _ADDON_ABSENT else [list(entry) for entry in part] for part in facts.fingerprint]
    return [
        folder_id,
        parts,
        [[s.rel_path, s.stem, [list(ref) for ref in s.refs], s.holds_symbol] for s in facts.symbols],
        [[p.rel_path, p.stem, p.holds_footprint] for p in facts.pretties],
        [[m.rel, m.unreadable, list(m.paths)] for m in facts.models],
    ]


def _json_list(value, length: int | None = None) -> list:
    if type(value) is not list or (length is not None and len(value) != length):
        raise ValueError("a list of the right length was expected")
    return value


def _json_text(value) -> str:
    if type(value) is not str:
        raise ValueError("text was expected")
    return value


def _json_flag(value) -> bool:
    if type(value) is not bool:
        raise ValueError("true or false was expected")
    return value


def _json_int(value) -> int:
    # bool is an int in Python and is not one here
    if type(value) is not int:
        raise ValueError("a whole number was expected")
    return value


def _addon_part_from_json(part) -> tuple:
    part = _json_list(part)
    if part == ["absent"]:
        return _ADDON_ABSENT
    entries = []
    for entry in part:
        entry = _json_list(entry)
        kind = _json_text(entry[0])
        if kind == "d" and len(entry) == 2:
            entries.append(("d", _json_text(entry[1])))
        elif kind == "f" and len(entry) == 5:
            size = _json_int(entry[2])
            born = entry[4]
            if size < 0 or not (born is None or type(born) is int or (type(born) is float and math.isfinite(born))):
                raise ValueError("a file's size or birth time is not valid")
            entries.append(("f", _json_text(entry[1]), size, _json_int(entry[3]), born))
        else:
            raise ValueError("a fingerprint entry is not valid")
    return tuple(entries)


def _addon_facts_from_json(item) -> tuple[str, _AddonPackageFacts]:
    """(folder id, facts) rebuilt from one package's JSON types; the facts equal those the read builds."""
    item = _json_list(item, 5)
    folder_id = _json_text(item[0])
    if not folder_id or "/" in folder_id or "\\" in folder_id or folder_id.startswith("."):
        raise ValueError("not a package folder name")
    fingerprint = tuple(_addon_part_from_json(part) for part in _json_list(item[1], 2))
    symbols_prefix = f"{_ADDON_SYMBOLS}/{folder_id}/"
    footprints_prefix = f"{_ADDON_FOOTPRINTS}/{folder_id}/"
    symbols = []
    for entry in _json_list(item[2]):
        entry = _json_list(entry, 4)
        rel_path = _json_text(entry[0])
        if not rel_path.startswith(symbols_prefix):
            raise ValueError("a symbol file outside its package")
        refs = []
        for ref in _json_list(entry[2]):
            ref = _json_list(ref, 2)
            refs.append((_json_text(ref[0]), _json_text(ref[1])))
        symbols.append(_AddonSymbolFacts(rel_path, _json_text(entry[1]), tuple(refs), _json_flag(entry[3])))
    pretties = []
    for entry in _json_list(item[3]):
        entry = _json_list(entry, 3)
        rel_path = _json_text(entry[0])
        if not rel_path.startswith(footprints_prefix):
            raise ValueError("a footprint folder outside its package")
        pretties.append(_AddonPrettyFacts(rel_path, _json_text(entry[1]), _json_flag(entry[2])))
    models = []
    for entry in _json_list(item[4]):
        entry = _json_list(entry, 3)
        rel = _json_text(entry[0])
        if not rel.startswith(footprints_prefix):
            raise ValueError("a footprint file outside its package")
        paths = tuple(_json_text(path) for path in _json_list(entry[2]))
        unreadable = None if entry[1] is None else _json_text(entry[1])
        if unreadable is not None and (paths or not unreadable.startswith(f"[{rel}] ")):
            raise ValueError("an unreadable footprint file with model paths, or with a line that is not its own")
        models.append(_AddonModelFacts(rel, unreadable, paths))
    return folder_id, _AddonPackageFacts(fingerprint, tuple(symbols), tuple(pretties), tuple(models))


def _is_link_stat(st: os.stat_result) -> bool:
    """True for a symbolic link or a Windows junction (a mount point)."""
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT


def _addon_folder_entries(top: Path) -> tuple | None:
    """The sorted entries (folders by name, files by name, size and times) under top, or None when they cannot be trusted.

    Only names and stat data are read, never file content. A link or junction anywhere, or any error, gives
    None: the folder is then read again every time, so the fingerprint always sees what the walks read.
    """
    try:
        top_stat = os.lstat(top)
    except (FileNotFoundError, NotADirectoryError):
        return _ADDON_ABSENT
    except OSError:
        return None
    if _is_link_stat(top_stat) or not stat.S_ISDIR(top_stat.st_mode):
        return None
    entries: list[tuple] = []
    stack = [(top, "")]
    try:
        while stack:
            folder, rel = stack.pop()
            with os.scandir(folder) as scanned:
                for entry in scanned:
                    entry_stat = entry.stat(follow_symlinks=False)
                    if _is_link_stat(entry_stat):
                        return None
                    name = rel + entry.name
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name == ".git":
                            continue
                        entries.append(("d", name))
                        stack.append((entry.path, name + "/"))
                    else:
                        born = getattr(entry_stat, "st_birthtime_ns", None)
                        if born is None:
                            born = getattr(entry_stat, "st_birthtime", None)
                        entries.append(("f", name, entry_stat.st_size, entry_stat.st_mtime_ns, born))
    except OSError:
        return None
    entries.sort()
    return tuple(entries)


def _addon_fingerprint(third_party: Path, folder_id: str) -> tuple | None:
    """A stat-only fingerprint of a package's symbols/ and footprints/ folders, or None when it cannot be trusted.

    3dmodels/ is not part of it: the 3D model lines are worked out from a fresh listing at every read.
    """
    parts = []
    for kind in (_ADDON_SYMBOLS, _ADDON_FOOTPRINTS):
        entries = _addon_folder_entries(third_party / kind / folder_id)
        if entries is None:
            return None
        parts.append(entries)
    return tuple(parts)


def _addon_package_files(third_party: Path, folder_id: str) -> tuple[list[Path], list[Path], list[Path]]:
    """The symbol files, .pretty folders and footprint files of a package; nothing to read when it has no library."""
    sym_files = _walk_matches(third_party / _ADDON_SYMBOLS / folder_id, "*.kicad_sym", skip_top=False)
    pretty_dirs = _walk_matches(third_party / _ADDON_FOOTPRINTS / folder_id, "*.pretty", dirs=True, skip_top=False)
    if not (sym_files or pretty_dirs):
        return [], [], []
    mod_files = _walk_matches(third_party / _ADDON_FOOTPRINTS / folder_id, "*.kicad_mod", skip_top=False)
    return sym_files, pretty_dirs, mod_files


def _read_addon_package(third_party: Path, fingerprint: tuple | None, files: tuple[list[Path], list[Path], list[Path]],
                        progress: Callable | None, done: int, total: int) -> tuple[_AddonPackageFacts, int]:
    """Read one package's files into facts; returns them with the files counted so far."""
    sym_files, pretty_dirs, mod_files = files
    symbols = []
    for sym_file in sym_files:
        if progress:
            progress(f"Parsing symbol: {sym_file.stem}", done, total)
        done += 1
        refs, holds_symbol = _symbol_file_facts(sym_file)
        symbols.append(_AddonSymbolFacts(
            rel_path=sym_file.relative_to(third_party).as_posix(),
            stem=sym_file.stem,
            refs=tuple((ref.library_name, ref.footprint_name) for ref in refs),
            holds_symbol=holds_symbol,
        ))
    pretties = tuple(
        _AddonPrettyFacts(pretty.relative_to(third_party).as_posix(), pretty.stem, _pretty_holds_footprint(pretty))
        for pretty in pretty_dirs
    )
    models = []
    for mod_file in mod_files:
        if progress:
            progress(f"Checking 3D paths: {mod_file.stem}", done, total)
        done += 1
        rel = mod_file.relative_to(third_party).as_posix()
        read = kicad_files.read_footprint_models(mod_file)
        if isinstance(read, Issue):
            models.append(_AddonModelFacts(rel, f"[{rel}] {read.text}", ()))
        else:
            models.append(_AddonModelFacts(rel, None, read.paths))
    return _AddonPackageFacts(fingerprint, tuple(symbols), pretties, tuple(models)), done


def _check_addon_models(third_party: Path, models: Sequence[_AddonModelFacts], scan: AddonScan,
                        cache: dict[str, set[str]]) -> None:
    """The 3D model lines of one package's footprint files, added to scan.issues."""
    for model_facts in models:
        rel = model_facts.rel
        if model_facts.unreadable is not None:
            scan.issues.append(Issue(Severity.WARNING, "scan.unreadable", model_facts.unreadable))
            continue
        for path in model_facts.paths:
            if path.startswith(EMBEDDED_MODEL_PREFIX):
                continue
            match = _ADDON_VAR_RE.match(path)
            if match is not None:
                if _addon_model_missing(match.group(1), third_party, cache):
                    scan.issues.append(Issue(
                        Severity.WARNING,
                        "scan.model_missing",
                        f"[{rel}] 3D model not found in KiCad's add-on folder (names are case-sensitive): {path}",
                    ))
            elif not path.startswith("${") and ("/" in path or "\\" in path):
                scan.issues.append(Issue(
                    Severity.WARNING, "scan.model_absolute", f"[{rel}] Absolute/non-variable 3D model path: {path}",
                ))


def scan_addons(third_party: Path, *, prefix: str, names: Mapping[str, str] | None = None,
                known_fp: Collection[str] = (), progress: Callable | None = None,
                cache: AddonReadCache | None = None) -> AddonScan:
    """The libraries KiCad's manager put in its add-on folder, with KiCad's names for them and the two checks (D-41).

    One package per folder name under third_party/symbols or third_party/footprints; a folder with no library is
    no package, and a name that is only under 3dmodels is none either. Dot folders (the staging folder) are never
    entered, and neither are the plugins, colors, templates and scripts folders. A library is named prefix + the
    file or folder stem, as KiCad names it. names maps a folder name to KiCad's name of the package.

    The footprint-link check finds a link in the add-on folder's own footprint libraries, in known_fp (KiCad's
    stock nicknames and the collection's) or not at all (found_in_repo False and one scan.footprint_lib_missing
    line). The 3D model check looks a ${KICAD<n>_3RD_PARTY}/... path up by exact name in the add-on folder;
    KiCad's other variables are not checked. The result stays beside a ScanResult, never inside it: these
    libraries are read-only for the app.

    With a cache, a package whose symbols/ and footprints/ folders are unchanged since the cache last read it is
    not read again; the link and 3D model checks run from the kept facts at every read, so they always see the
    current names, known_fp and 3dmodels/ files. Without a cache every file is read.
    """
    names = names or {}
    third_party = Path(third_party)
    scan = AddonScan(third_party=third_party, prefix=prefix)
    folder_ids = sorted(set(
        _addon_package_folders(third_party, _ADDON_SYMBOLS) + _addon_package_folders(third_party, _ADDON_FOOTPRINTS)
    ))
    facts: dict[str, _AddonPackageFacts] = {}
    pending = []
    for folder_id in folder_ids:
        # Taken before the read: a file that changes during it shows as changed at the next read
        fingerprint = _addon_fingerprint(third_party, folder_id) if cache is not None else None
        kept = cache.get(third_party, folder_id) if cache is not None and fingerprint is not None else None
        if kept is not None and kept.fingerprint == fingerprint:
            facts[folder_id] = kept
        else:
            pending.append((folder_id, fingerprint, _addon_package_files(third_party, folder_id)))
    total = sum(len(sym_files) + len(mod_files) for _id, _fingerprint, (sym_files, _pretty, mod_files) in pending)
    done = 0
    for folder_id, fingerprint, files in pending:
        read, done = _read_addon_package(third_party, fingerprint, files, progress, done, total)
        facts[folder_id] = read
        if cache is not None and fingerprint is not None:
            cache.put(third_party, folder_id, read)
    if cache is not None:
        cache.retain(third_party, folder_ids)

    found: list[_AddonPackageFacts] = []
    for folder_id in folder_ids:
        package_facts = facts[folder_id]
        if not (package_facts.symbols or package_facts.pretties):
            continue
        found.append(package_facts)
        package = AddonPackage(folder_id=folder_id, name=names.get(folder_id) or folder_id)
        for symbol in package_facts.symbols:
            package.symbol_libs.append(SymbolLibrary(
                nickname=prefix + symbol.stem,
                rel_path=symbol.rel_path,
                source=folder_id,
                footprint_refs=[FootprintRef(library_name=lib, footprint_name=fp) for lib, fp in symbol.refs],
                empty=not symbol.holds_symbol,
            ))
        for pretty in package_facts.pretties:
            package.footprint_libs.append(FootprintLibrary(
                nickname=prefix + pretty.stem,
                rel_path=pretty.rel_path,
                source=folder_id,
                empty=not pretty.holds_footprint,
            ))
        scan.packages.append(package)

    available = {lib.nickname for package in scan.packages for lib in package.footprint_libs} | set(known_fp)
    for package in scan.packages:
        for lib in package.symbol_libs:
            for ref in lib.footprint_refs:
                ref.found_in_repo = ref.library_name in available
                if not ref.found_in_repo:
                    scan.issues.append(Issue(
                        Severity.WARNING,
                        "scan.footprint_lib_missing",
                        f"[{lib.nickname}] Footprint library '{ref.library_name}' not found in KiCad's add-on "
                        f"folder, the collection or KiCad defaults (referenced by {ref.footprint_name})",
                    ))
    listings: dict[str, set[str]] = {}
    for package_facts in found:
        _check_addon_models(third_party, package_facts.models, scan, listings)
    return scan


def _addon_group(issue: Issue, owner: Mapping[str, str]) -> tuple[str, str] | None:
    """(package folder, code) of a line that belongs to one add-on package and is summarized, else None."""
    if issue.code in _CATALOG_MODEL_CODES:
        if not issue.text.startswith("[") or "]" not in issue.text:
            return None
        parts = issue.text[1:issue.text.index("]")].split("/")
        if len(parts) > 2 and parts[0] == _ADDON_FOOTPRINTS and parts[1]:
            return parts[1], issue.code
        return None
    if issue.code == "scan.footprint_lib_missing":
        match = _ADDON_LINK_RE.match(issue.text)
        found = owner.get(match.group("nickname")) if match else None
        return (found, issue.code) if found else None
    return None


def _addon_items(code: str, folder_id: str, lines: list[Issue]) -> list[str]:
    """What each line of a group is about: a model path, a file inside the package folder, or a library name."""
    items = []
    for issue in lines:
        if code == "scan.unreadable":
            rel = issue.text[1:issue.text.index("]")]
            items.append(rel.removeprefix(f"{_ADDON_FOOTPRINTS}/{folder_id}/"))
        elif code == "scan.footprint_lib_missing":
            items.append(_ADDON_LINK_RE.match(issue.text).group("library"))
        else:
            items.append(issue.text.rsplit(": ", 1)[-1])
    return items


def summarize_addon_lines(scan: AddonScan, *, examples: int = 5) -> list[Issue]:
    """The lines to write to the log: one warning per add-on package and kind instead of one per file.

    The 3D model lines and the missing footprint library links of a package become one scan.addon_summary
    warning each, worded like the catalog's summary lines with the package's name, a count and the first few
    examples, placed where the first line of the group was. A new list comes back; scan.issues is never changed.
    A footprint link is told to its package by the library's name: two packages with the same library name
    share the first one's line.
    """
    owner: dict[str, str] = {}
    for package in scan.packages:
        for lib in package.symbol_libs:
            owner.setdefault(lib.nickname, package.folder_id)
    package_names = {package.folder_id: package.name for package in scan.packages}
    keys = [_addon_group(issue, owner) for issue in scan.issues]
    groups: dict[tuple[str, str], list[Issue]] = {}
    for issue, key in zip(scan.issues, keys):
        if key is not None:
            groups.setdefault(key, []).append(issue)
    result: list[Issue] = []
    written: set[tuple[str, str]] = set()
    for issue, key in zip(scan.issues, keys):
        if key is None:
            result.append(issue)
        elif key not in written:
            written.add(key)
            folder_id, code = key
            lines = groups[key]
            text = _catalog_summary_text(
                package_names.get(folder_id, folder_id), code, _addon_items(code, folder_id, lines), len(lines), examples,
            )
            result.append(Issue(Severity.WARNING, _ADDON_SUMMARY_CODE, text))
    return result
