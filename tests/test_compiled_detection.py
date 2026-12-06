"""The compiled build is Nuitka's (Phase 21, D-06 changed 2026-12-05): a second freeze-tool detection must not come back.

Nuitka sets `__compiled__` as a global of every compiled module and nothing on `sys`: there is no `sys.frozen`
and no `sys._MEIPASS`, and `sys.executable` is a `python.exe` that does not exist in the install folder. The app
tells a compiled run from a source run in three modules only (the saved-scan signature, the selftest and the
strip of the app folder from PATH in procs), with `"__compiled__" in globals()`. These tests read the code of the package and of the entry file, so they fail the
day a PyInstaller attribute, `sys.executable` or a third place of detection is written again.
"""

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PACKAGE = REPO_ROOT / "kicad_lib_manager"
ENTRY = REPO_ROOT / "kicad_lib_manager.py"

SYS_ATTRIBUTES = {"frozen", "_MEIPASS", "executable"}
SYS_PROBES = {"frozen", "_MEIPASS"}
DETECTION_MODULES = {"scan_cache.py", "selftest.py", "procs.py"}


def _sources() -> dict[str, ast.AST]:
    """Every .py file of the package plus the entry, by path relative to the repository, parsed."""
    paths = sorted(PACKAGE.rglob("*.py")) + [ENTRY]
    return {path.relative_to(REPO_ROOT).as_posix(): ast.parse(path.read_text(encoding="utf-8")) for path in paths}


def _freeze_tool_uses(tree: ast.AST) -> list[str]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "sys":
            if node.attr in SYS_ATTRIBUTES:
                found.append(f"sys.{node.attr}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("getattr", "hasattr"):
            args = node.args
            if len(args) >= 2 and isinstance(args[0], ast.Name) and args[0].id == "sys":
                if isinstance(args[1], ast.Constant) and args[1].value in SYS_PROBES | {"executable"}:
                    found.append(f'{node.func.id}(sys, "{args[1].value}")')
        elif isinstance(node, ast.ImportFrom) and node.module == "sys":
            found.extend(f"from sys import {a.name}" for a in node.names if a.name in SYS_ATTRIBUTES)
        elif isinstance(node, ast.Constant) and node.value == "_MEIPASS":
            found.append('"_MEIPASS"')
    return found


def _compiled_checks(tree: ast.AST) -> int:
    """How many times the tree holds `"__compiled__" in globals()`."""
    count = 0
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Compare)
            and isinstance(node.left, ast.Constant)
            and node.left.value == "__compiled__"
            and len(node.ops) == 1
            and isinstance(node.ops[0], ast.In)
            and isinstance(node.comparators[0], ast.Call)
            and isinstance(node.comparators[0].func, ast.Name)
            and node.comparators[0].func.id == "globals"
        ):
            count += 1
    return count


def test_only_nuitka_detection_is_used():
    sources = _sources()
    assert len(sources) > 10
    offenders = {name: found for name, tree in sources.items() if (found := _freeze_tool_uses(tree))}
    assert not offenders, f"no PyInstaller attribute and no sys.executable in the app: {offenders}"


def test_compiled_check_lives_in_three_modules():
    holders = {name for name, tree in _sources().items() if _compiled_checks(tree)}
    assert holders == {f"kicad_lib_manager/{name}" for name in DETECTION_MODULES}


def test_entry_imports_only_the_path_strip_from_procs():
    found = []
    for node in ast.walk(ast.parse(ENTRY.read_text(encoding="ascii"))):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.endswith("procs"):
            found.append((node.module, [alias.name for alias in node.names]))
        elif isinstance(node, ast.Import):
            found.extend((alias.name, []) for alias in node.names if alias.name.endswith("procs"))
    assert found == [("kicad_lib_manager.procs", ["drop_app_dir_from_path"])]
