"""Mechanical layering checks: foundation modules are Qt-free and import only downward."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE = REPO_ROOT / "kicad_lib_manager"

# Allowed package-internal imports per foundation module (T-01-20)
ALLOWED = {
    "models": set(),
    "sexpr": set(),
    # the Python version check the entry runs before anything else (Phase 20); stdlib only
    "_pyversion": set(),
    # the app's version, the one source the build and the release read (Phase 21)
    "_version": set(),
    # the licence and notice files shown by About (Phase 21); stdlib only
    "notices": set(),
    # the running-app marker the installer checks (Phase 21); stdlib only
    "running_marker": set(),
    # the GitHub release lookup of D-03 (Phase 21); stdlib only, Qt-free
    "release_check": set(),
    # the Git sentences the commit step, the precheck and the Git windows share (Phase 22); pure text
    "gittexts": {"counts"},
    # the one counting helper (Phase 22); stdlib only
    "counts": set(),
    # what the Git menu and the Commit Changes (n) button need to know (Phase 22): local Git only, never the catalog
    "gitstate": {"collection", "counts", "gitaddress", "gitconfig", "gitops", "gittexts", "importer", "models"},
    # the only module that reads and writes Git settings (Phase 22): its own runner over gitops' environment; Qt-free
    "gitconfig": {"gitaddress", "gitops", "models", "procs", "userdirs"},
    # the strict https address of Custom's remote and the removal of secrets from any text (Phase 22-13): imports nothing
    "gitaddress": set(),
    # the only module that lets Git talk to the user's own remote (Phase 22-14): a network module, Qt-free; the commit
    # path never imports it (tests/test_catalog_layering.py NETWORK_MODULES), and gitstate keeps no import of it
    "gitsync": {"collection", "counts", "gitaddress", "gitconfig", "gitops", "gittexts", "models", "procs", "pullfiles"},
    # Phase 22-28: whose content a file holds during a Pull, and the undo; reads Git and the disk, no network
    "pullfiles": {"fsutil", "gitops", "models"},
    # Phase 22-31: the undo of a commit; it uses gitsync's move forward, so the commit path never imports it either
    "gitundo": {"collection", "counts", "gitops", "gitsync", "gittexts", "importer", "models", "pullfiles"},
    # the scratch folder for owner checks (Phase 17, D-35); a stdlib-only leaf
    "userdirs": set(),
    "fsutil": {"models", "userdirs"},
    "kicad_files": {"sexpr", "fsutil", "models"},
    # collection: library_description keys a catalog library by its id (Phase 17)
    "table_generator": {"collection", "counts", "fsutil", "kicad_files", "models", "sexpr"},
    # kicad_files is used from plan 02-05 on
    "library_scanner": {
        "atomic_check", "changes", "collection", "fsutil", "kicad_files", "kicad_process", "models", "userdirs",
    },
    "kicad_process": {"procs"},
    # the KiCad project behind a library-lists write (Phase 18): the shared check and the lock judgement
    "kicad_project": {"kicad_files", "kicad_process", "models", "table_generator"},
    # the only module that starts a child process (Phase 15)
    "procs": set(),
    # the only module that starts git (Phase 6)
    "gitops": {"models", "procs"},
    # the canonical manufacturer table (Phase 9); a stdlib-only leaf
    "manufacturers": set(),
    # the library collection contract (Phase 15): folder names, sources, check, resolve, create
    "collection": {"models", "fsutil", "gitops"},
    # the one atomic rule check (Phase 9); reads the importer's field rules and size caps
    "atomic_check": {"models", "fsutil", "kicad_files", "sexpr", "manufacturers", "importer", "collection"},
    # what changed in Custom/ since its last commit (Phase 9); read-only git through gitops
    "changes": {"models", "gitops", "kicad_files", "sexpr", "importer", "collection"},
    # the fix engine behind the check dialog (Phase 9); writes only through fsutil
    "atomic_fixes": {
        "models", "fsutil", "kicad_files", "sexpr", "atomic_check", "kicad_process", "importer", "collection",
    },
    # the saved scan reused at startup (quick 261027-gg7); plain JSON beside the settings
    "scan_cache": {"models", "fsutil", "library_scanner", "collection"},
    # the chooser setup of TBL-02 (Phase 13); same config-write contract as library_scanner
    "kicad_setup": {"fsutil", "kicad_files", "kicad_process", "library_scanner", "models", "collection"},
}

_CODE = """
import sys
sys.path.insert(0, sys.argv[1])
import kicad_lib_manager.models, kicad_lib_manager.sexpr
import kicad_lib_manager.fsutil, kicad_lib_manager.kicad_files
import kicad_lib_manager.table_generator, kicad_lib_manager.library_scanner, kicad_lib_manager.kicad_process
import kicad_lib_manager.gitops, kicad_lib_manager.manufacturers, kicad_lib_manager.atomic_check
import kicad_lib_manager.changes, kicad_lib_manager.atomic_fixes, kicad_lib_manager.scan_cache
import kicad_lib_manager.kicad_setup, kicad_lib_manager.procs, kicad_lib_manager.collection
import kicad_lib_manager.userdirs, kicad_lib_manager.kicad_project
import kicad_lib_manager._version, kicad_lib_manager.notices, kicad_lib_manager.running_marker
import kicad_lib_manager.release_check, kicad_lib_manager.gittexts, kicad_lib_manager.counts
import kicad_lib_manager.gitstate, kicad_lib_manager.gitconfig, kicad_lib_manager.gitaddress
import kicad_lib_manager.gitsync, kicad_lib_manager.gitundo
for name in sorted(sys.modules):
    if name.split(".")[0] in ("PySide6", "shiboken6"):
        print(name)
"""


def test_foundation_modules_load_no_qt():
    result = subprocess.run(
        [sys.executable, "-I", "-c", _CODE, str(REPO_ROOT)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


def _imports(module: str) -> tuple[set[str], set[str]]:
    """Return (relative package-internal module names, absolute top-level module names)."""
    tree = ast.parse((PACKAGE / f"{module}.py").read_text(encoding="utf-8"))
    relative: set[str] = set()
    absolute: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                # `from .x import y` -> x ; `from . import x` -> x
                if node.module:
                    relative.add(node.module.split(".")[0])
                else:
                    relative.update(a.name for a in node.names)
            elif node.module:
                absolute.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            absolute.update(a.name.split(".")[0] for a in node.names)
    return relative, absolute


@pytest.mark.parametrize("module", sorted(ALLOWED))
def test_imports_point_only_downward(module):
    relative, absolute = _imports(module)
    assert relative <= ALLOWED[module], f"{module} imports upward: {relative - ALLOWED[module]}"
    assert "PySide6" not in absolute and "shiboken6" not in absolute
    assert "kicad_lib_manager" not in absolute


def test_package_init_holds_no_code():
    tree = ast.parse((PACKAGE / "__init__.py").read_text(encoding="utf-8"))
    # A module docstring is allowed; anything else is code
    body = [
        n for n in tree.body
        if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
                and isinstance(n.value.value, str))
    ]
    assert body == []
