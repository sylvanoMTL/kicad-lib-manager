"""Text checks of the build pins, the Nuitka options file and the ignore rules (Phase 21, PKG-01).

Nothing here runs Nuitka: the files are read as text, and a commented line never satisfies a check.
"""

import re

from runfixtures import REPO_ROOT

PIN = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9][A-Za-z0-9._+!-]*)")
HASHED = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9][A-Za-z0-9._+!-]*( --hash=sha256:[0-9a-f]{64})+")
OPTIONS = REPO_ROOT / "packaging" / "nuitka-options.txt"
EXPECTED_NAMES = {"pyside6-essentials", "shiboken6", "nuitka", "setuptools"}


def _pin_lines() -> list[str]:
    text = (REPO_ROOT / "requirements-build.txt").read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def _pins() -> dict[str, str]:
    pins = {}
    for line in _pin_lines():
        match = PIN.fullmatch(line.split()[0])
        pins[match.group(1).lower().replace("_", "-")] = match.group(2)
    return pins


def _options() -> list[str]:
    """The option lines of packaging/nuitka-options.txt (comment and blank lines left out)."""
    text = OPTIONS.read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def test_build_pins_are_exact_and_hashed():
    lines = _pin_lines()
    assert all(HASHED.fullmatch(line) for line in lines), lines
    assert set(_pins()) == EXPECTED_NAMES
    assert len(lines) == len(EXPECTED_NAMES) == 4
    text = (REPO_ROOT / "requirements-build.txt").read_text(encoding="utf-8")
    for forbidden in ("-e ", "--index-url", "git+", "http"):
        assert forbidden not in text
    assert not re.search(r"^pyside6==", text, re.IGNORECASE | re.MULTILINE)


def test_build_qt_matches_the_dev_pin():
    dev = re.search(r"^PySide6==(\S+)$", (REPO_ROOT / "requirements.txt").read_text(encoding="utf-8"), re.MULTILINE).group(1)
    pins = _pins()
    assert pins["pyside6-essentials"] == dev
    assert pins["shiboken6"] == dev


def test_nuitka_is_the_measured_archive():
    lines = [line for line in _pin_lines() if line.lower().startswith("nuitka==")]
    assert lines == ["Nuitka==4.4.1 --hash=sha256:217fe3dcf4c9a7a946286c48a3e539517674298af8d42975b47576b3adedbf17"]


def test_setuptools_builds_the_source_archive():
    assert _pins()["setuptools"] == "84.2.1"


def test_options_build_a_standalone_folder():
    options = _options()
    assert "--mode=standalone" in options
    assert not [line for line in options if line.startswith(("--mode=onefile", "--onefile"))]
    assert not [line for line in options if "assume-yes" in line]


def test_options_are_windowed_with_the_pyside6_plugin():
    options = _options()
    assert "--windows-console-mode=disable" in options
    assert "--enable-plugin=pyside6" in options
    # the default Qt plugin set is kept
    assert not [line for line in options if "qt-plugins" in line]


def test_options_ship_resources_notices_and_licence():
    options = _options()
    assert "--include-package=kicad_lib_manager" in options
    assert "--include-data-dir=kicad_lib_manager/resources=kicad_lib_manager/resources" in options
    assert "--include-data-files=LICENSE=kicad_lib_manager/resources/notices/LICENSE" in options


def test_options_name_the_exe_folder_and_compiler():
    options = _options()
    for wanted in (
        "--output-dir=build/nuitka", "--output-folder-name=KiCadLibraryManager", "--output-filename=KiCadLibraryManager.exe",
        "--msvc=latest", "--windows-icon-from-ico=kicad_lib_manager/resources/app_icon.ico", "--update-check=never",
        "--company-name=sylvanoMTL", "--product-name=KiCad Library Manager", "--file-description=KiCad Library Manager",
    ):
        assert wanted in options
    # one compiler choice only: Nuitka never falls back to downloading MinGW while --msvc is set
    assert len([line for line in options if line.startswith("--msvc=")]) == 1


def test_options_never_list_the_entry_or_the_version():
    options = _options()
    assert not [line for line in options if line.endswith(".py")]
    assert not [line for line in options if line.startswith(("--file-version", "--product-version"))]


def test_options_bundle_no_git():
    text = " ".join(_options()).lower()
    assert "git.exe" not in text
    assert "git\\cmd" not in text and "git/cmd" not in text


def test_no_spec_file():
    assert not (REPO_ROOT / "packaging" / "kicad_lib_manager.spec").exists()


def test_build_output_is_ignored():
    lines = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    for wanted in ("build/", "dist/", "build-env/", "kicad_lib_manager/_build_info.py", "nuitka-crash-report.xml", "*.build/", "*.dist/"):
        assert wanted in lines
