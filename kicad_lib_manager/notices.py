"""The licence and notice files that ship with the app, shown by Help > About > Licences...

Standard library only. A source run reads the tracked files under resources/notices and the repository's
LICENSE; a compiled build holds all five files in the notices folder (the build's Nuitka options copy LICENSE there).
"""

from pathlib import Path

NOTICES_DIR = Path(__file__).resolve().parent / "resources" / "notices"
# The source-run fallback for LICENSE: the file at the top of the repository
REPO_LICENSE = Path(__file__).resolve().parent.parent / "LICENSE"
NOTICE_FILES = ("LICENSE", "THIRD-PARTY-NOTICES.txt", "LGPL-3.0.txt", "GPL-3.0.txt", "PYTHON-LICENSE.txt")
# The files git holds under NOTICES_DIR
TRACKED_NOTICES = NOTICE_FILES[1:]


def notice_path(name: str) -> Path | None:
    """The file of a notice, or None when this installation does not hold it."""
    candidate = NOTICES_DIR / name
    try:
        if candidate.is_file():
            return candidate
        if name == "LICENSE" and REPO_LICENSE.is_file():
            return REPO_LICENSE
    except OSError:
        return None
    return None


def read_notices() -> list[tuple[str, str | None]]:
    """(name, text) for every notice file in order; the text is None for a file that is missing or unreadable."""
    notices = []
    for name in NOTICE_FILES:
        path = notice_path(name)
        text = None
        if path is not None:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = None
        notices.append((name, text))
    return notices
