"""The name the user sees is KiCad Library Manager everywhere; the internal identifiers keep their old names
(Phase 21, D-01 and D-02): the settings, the backups and the taskbar identity of a user who has the app already."""

import tomllib
from pathlib import Path

from kicad_lib_manager import _pyversion, app_icon, fsutil, main_window, settings
from kicad_lib_manager.widgets import catalog_dialog

REPO_ROOT = Path(__file__).resolve().parent.parent
# Built from two pieces so this file never holds the old displayed name whole
OLD = "KiCad " + "External Lib Manager"


def _checked_files():
    files = sorted((REPO_ROOT / "kicad_lib_manager").rglob("*.py")) + sorted((REPO_ROOT / "tests").rglob("*.py"))
    return files + [REPO_ROOT / "README.md", REPO_ROOT / "CLAUDE.md"]


def test_old_display_name_is_gone():
    holding = [
        str(path.relative_to(REPO_ROOT)) for path in _checked_files() if OLD in path.read_text(encoding="utf-8")
    ]
    assert holding == []


def test_app_title_is_the_new_name():
    assert main_window.APP_TITLE == "KiCad Library Manager"
    assert catalog_dialog.CATALOG_TITLE == "Library Catalog - KiCad Library Manager"
    assert _pyversion.TITLE == main_window.APP_TITLE


def test_internal_identifiers_are_unchanged(tmp_path):
    assert settings.APP_ORG == "KiCadExtLibManager"
    assert app_icon.APP_USER_MODEL_ID == "KiCadExtLibManager.App"
    backups = fsutil.default_backup_dir(platform="win32", environ={"LOCALAPPDATA": str(tmp_path)})
    assert backups == tmp_path / "KiCadExtLibManager" / "backups"
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["name"] == "kicad-lib-manager"
