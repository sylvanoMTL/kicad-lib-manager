"""Text checks of the build pins, the PyInstaller spec and the ignore rules (Phase 21, PKG-01).

Nothing here runs PyInstaller: the files are read as text, and a commented line never satisfies a check.
"""

import re

from runfixtures import REPO_ROOT

PIN = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)")
SPEC = REPO_ROOT / "packaging" / "kicad_lib_manager.spec"
EXPECTED_NAMES = {
    "pyside6-essentials", "shiboken6", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile",
    "pywin32-ctypes", "packaging", "setuptools",
}


def _pin_lines() -> list[str]:
    text = (REPO_ROOT / "requirements-build.txt").read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def _pins() -> dict[str, str]:
    return {PIN.fullmatch(line).group(1).lower().replace("_", "-"): PIN.fullmatch(line).group(2) for line in _pin_lines()}


def _spec_code() -> str:
    """The spec without its comment lines."""
    lines = SPEC.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def test_build_pins_are_exact():
    lines = _pin_lines()
    assert all(PIN.fullmatch(line) for line in lines), lines
    assert {PIN.fullmatch(line).group(1).lower().replace("_", "-") for line in lines} == EXPECTED_NAMES
    assert len(lines) == len(EXPECTED_NAMES)
    text = (REPO_ROOT / "requirements-build.txt").read_text(encoding="utf-8")
    for forbidden in ("-e ", "--index-url", "git+", "http"):
        assert forbidden not in text
    assert not re.search(r"^pyside6==", text, re.IGNORECASE | re.MULTILINE)


def test_build_qt_matches_the_dev_pin():
    dev = re.search(r"^PySide6==(\S+)$", (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8"), re.MULTILINE).group(1)
    pins = _pins()
    assert pins["pyside6-essentials"] == dev
    assert pins["shiboken6"] == dev


def test_pyinstaller_is_the_measured_version():
    assert _pins()["pyinstaller"] == "6.22.3"


def test_spec_builds_onedir_without_upx():
    code = _spec_code()
    assert "exclude_binaries=True" in code
    assert "COLLECT(" in code
    assert "upx=True" not in code
    assert code.count("upx=False") >= 2
    assert "onefile" not in code.lower()


def test_spec_is_windowed():
    assert "console=False" in _spec_code()


def test_spec_hidden_import_is_the_build_info():
    assert 'hiddenimports=["kicad_lib_manager._build_info"]' in _spec_code()


def test_spec_ships_resources_notices_and_licence():
    code = _spec_code()
    assert '(res, "kicad_lib_manager/resources")' in code
    assert '"LICENSE"' in code
    assert '"kicad_lib_manager/resources/notices"' in code


def test_spec_trims_software_opengl_and_translations():
    code = _spec_code()
    assert "opengl32sw.dll" in code
    assert "translations" in code


def test_spec_entry_icon_and_version():
    code = _spec_code()
    assert "kicad_lib_manager.py" in code
    assert "app_icon.ico" in code
    assert "version_info.txt" in code
    assert 'name="KiCadLibraryManager"' in code


def test_spec_bundles_no_git():
    code = _spec_code().lower()
    assert "git.exe" not in code
    assert "git\\cmd" not in code and "git/cmd" not in code


def test_build_output_is_ignored():
    lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for wanted in ("build/", "dist/", "build-env/", "kicad_lib_manager/_build_info.py"):
        assert wanted in lines
