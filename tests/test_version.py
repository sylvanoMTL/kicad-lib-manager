"""The app's version has one hand-edited source: kicad_lib_manager/_version.py (Phase 21, PKG-07)."""

import ast
import re
import tomllib
from pathlib import Path

from kicad_lib_manager import _version

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_version_matches_pyproject():
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["version"] == _version.__version__


def test_version_is_three_numbers():
    assert re.fullmatch(r"\d+\.\d+\.\d+", _version.__version__)


def test_version_module_is_a_stdlib_leaf():
    tree = ast.parse(Path(_version.__file__).read_text(encoding="utf-8"))
    imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert imports == []
