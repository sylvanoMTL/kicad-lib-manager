"""The notice files that ship with the app (Phase 21, PKG-07): the Qt/PySide6 LGPL notice with its source pointer,
the LGPL and GPL texts and Python's licence are tracked files, complete and readable."""

import re

import pytest

from kicad_lib_manager import notices

# Built from pieces so this file never matches the pre-publish scan's own path rules
_PATH_FOLDERS = "|".join(("Users", "Git_Repo_Clones"))
_WORKSTATION_PATH = re.compile(r"(?i)\b[a-z]:[\\/]+(?:" + _PATH_FOLDERS + r")[\\/]")
_GIT_BASH_PATH = re.compile(r"(?i)(?<![\w.])/[a-z]/(?:" + _PATH_FOLDERS + r")/")
_AT_ADDRESS = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+")


def _text(name):
    return (notices.NOTICES_DIR / name).read_text(encoding="utf-8")


def _first_line(text):
    return next(line.strip() for line in text.splitlines() if line.strip())


@pytest.mark.parametrize("name", notices.TRACKED_NOTICES)
def test_every_tracked_notice_exists_and_is_not_empty(name):
    path = notices.NOTICES_DIR / name
    assert path.is_file(), name
    assert path.stat().st_size > 0, name


def test_lgpl_text_is_the_full_licence():
    path = notices.NOTICES_DIR / "LGPL-3.0.txt"
    text = _text("LGPL-3.0.txt")
    assert path.stat().st_size > 7000
    assert _first_line(text) == "GNU LESSER GENERAL PUBLIC LICENSE"
    assert "Version 3, 29 June 2007" in text


def test_gpl_text_is_the_full_licence():
    path = notices.NOTICES_DIR / "GPL-3.0.txt"
    text = _text("GPL-3.0.txt")
    assert path.stat().st_size > 30000
    assert _first_line(text) == "GNU GENERAL PUBLIC LICENSE"
    assert "Version 3, 29 June 2007" in text


def test_python_licence_is_the_psf_licence():
    assert "PYTHON SOFTWARE FOUNDATION LICENSE VERSION 2" in _text("PYTHON-LICENSE.txt")


def test_third_party_notice_names_qt_and_the_source():
    text = _text("THIRD-PARTY-NOTICES.txt")
    for needle in (
        "Qt 6.12.0",
        "PySide6",
        "Shiboken6",
        "GNU Lesser General Public License version 3",
        "https://download.qt.io/official_releases/qt/6.12/6.12.0/",
        "https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.0-src/",
        "Nuitka",
        "Nuitka Runtime Library Exception",
        "https://nuitka.net/",
        "qt6core.dll",
    ):
        assert needle in text, needle


def test_third_party_notice_names_no_pyinstaller_folder():
    for name in notices.TRACKED_NOTICES:
        text = _text(name)
        assert "PyInstaller" not in text, name
        assert "_internal" not in text, name


@pytest.mark.parametrize("name", notices.TRACKED_NOTICES)
def test_notice_files_hold_no_workstation_path(name):
    text = _text(name)
    assert not _WORKSTATION_PATH.search(text), name
    assert not _GIT_BASH_PATH.search(text), name


def test_notice_files_hold_no_address():
    # PYTHON-LICENSE.txt is Python's own text, copied unchanged except for the pre-publish scan's allow marker on
    # the one line that names a public author contact of bzip2
    for name in notices.TRACKED_NOTICES:
        if name == "PYTHON-LICENSE.txt":
            continue
        assert not _AT_ADDRESS.search(_text(name)), name


def test_read_notices_reads_every_file_from_source():
    pairs = notices.read_notices()
    assert [name for name, _ in pairs] == list(notices.NOTICE_FILES)
    for name, text in pairs:
        assert text and text.strip(), name
