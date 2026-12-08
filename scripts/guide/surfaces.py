"""The windows of the User Guide pictures (Phase 22, plan 22-24): each one built from the app's real classes, filled with sample data.

``SURFACES`` maps a surface id to a builder that takes no argument and returns one top-level widget (or a QMenu), not shown.
scripts/guide/capture_pictures.py shows it hidden (WA_DontShowOnScreen), records the pictures of pictures.json and closes it.

Nothing of this PC is read. At import, before the app is imported, the whole process is moved into a scratch folder: the
user folders (APPDATA, LOCALAPPDATA, USERPROFILE, HOME, XDG_*), KiCad's config folder, Git's global and system settings and the
KiCad path variables point at empty files and folders of it, and ``prepare()`` then puts the app's settings, backups and
KiCad folder there with the app's own scratch switch, and replaces every way out of the process (the network, the process
list, a message box) by one that raises or answers "nothing". The sample data is in sample.py: well-known parts, the collection
``Example_Parts``, the person ``Alex Example`` and the domain example.com.
"""

import atexit
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
for _folder in (str(HERE), str(REPO)):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

WORLD = Path(tempfile.mkdtemp(prefix="guide-pictures-"))
atexit.register(shutil.rmtree, WORLD, ignore_errors=True)

_CLEARED = (
    "KICAD_LIBMGR_ROOT", "KICAD_LIBMGR_SCRATCH_ROOT", "KICAD_LIB_GITHUB", "CUSTOM_3DMODEL_DIR", "WE_3DMODEL_DIR",
    "KICAD_DOCUMENTS_HOME", "KICAD_CONFIG_HOME",
)


def _isolate_environment() -> None:
    """Point every user folder and every setting of Git and KiCad at an empty place of the scratch folder."""
    home = WORLD / "home"
    for name, sub in (
        ("APPDATA", "AppData/Roaming"), ("LOCALAPPDATA", "AppData/Local"), ("XDG_CONFIG_HOME", ".config"),
        ("XDG_DATA_HOME", ".local/share"),
    ):
        (home / sub).mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(home / sub)
    os.environ["USERPROFILE"] = os.environ["HOME"] = str(home)
    os.environ["HOMEDRIVE"], os.environ["HOMEPATH"] = os.path.splitdrive(str(home))
    for name in _CLEARED:
        os.environ.pop(name, None)
    for name in list(os.environ):
        if re.fullmatch(r"KICAD\d+_3RD_PARTY", name):
            os.environ.pop(name)
    config = WORLD / "gitconfig"
    config.mkdir(exist_ok=True)
    for name, file in (("GIT_CONFIG_GLOBAL", "global"), ("GIT_CONFIG_SYSTEM", "system")):
        (config / file).write_text("", encoding="utf-8")
        os.environ[name] = str(config / file)
    os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    os.environ["GCM_INTERACTIVE"] = "never"


_isolate_environment()

_PREPARED: dict = {}


def _offline(*args, **kwargs):
    import urllib.error

    raise urllib.error.URLError("the guide pictures use no network")


def _no_network_git(*args, **kwargs):
    raise RuntimeError("the guide pictures start no network Git process")


def prepare() -> dict:
    """Import the app and put its state into the scratch folder, once; returns the places the builders use."""
    if _PREPARED:
        return _PREPARED
    from PySide6.QtCore import QStandardPaths

    from kicad_lib_manager import (
        gitops, gitsync, kicad_project, main_window, release_check, running_marker, settings, startup,
    )
    from kicad_lib_manager.catalog import addons, kicad_pcm, ops, pcm_download
    from kicad_lib_manager.widgets import notify

    scratch = WORLD / "scratch"
    scratch.mkdir(exist_ok=True)
    startup.apply_scratch_root(scratch)
    footprints = scratch / "kicad-footprints"
    footprints.mkdir(exist_ok=True)
    settings.save_kicad_fp_dir(footprints)
    # Every way out of the process answers "nothing" or raises
    addons._default_opener = _offline
    pcm_download._default_opener = _offline
    release_check._default_opener = _offline
    gitsync._start_process = _no_network_git
    ops.git_start_line = lambda root, **kwargs: None
    running_marker.create = lambda platform=None: False
    kicad_project.process_check = lambda: []
    kicad_pcm._known_documents_folder = lambda: WORLD / "home" / "Documents"
    gitops.installed_git = lambda *args, **kwargs: None
    notify.show_outcome = lambda *args, **kwargs: None
    real_locations = QStandardPaths.standardLocations

    def locations(location):
        if location == QStandardPaths.StandardLocation.DownloadLocation:
            return []
        return real_locations(location)

    QStandardPaths.standardLocations = staticmethod(locations)
    _PREPARED.update(scratch=scratch, main_window=main_window)
    return _PREPARED


def _wait(window, seconds: float = 60.0) -> None:
    """Spin the event loop until the window's scan has ended."""
    import time

    from PySide6.QtTest import QTest

    end = time.monotonic() + seconds
    while (window._scan_running or window._worker is not None) and time.monotonic() < end:
        QTest.qWait(50)
    if window._scan_running or window._worker is not None:
        raise RuntimeError("the scan of the sample collection did not end")


def main_window(*, project: bool = True, waiting: int | None = 2, size: tuple[int, int] = (700, 560)):
    """The main window on the sample collection: a project in the box, the log empty, Commit Changes (n) shown."""
    import sample
    from PySide6.QtWidgets import QApplication

    ctx = prepare()
    from kicad_lib_manager import gitstate, settings, startup

    root = WORLD / "collections" / "Example_Parts"
    if not root.exists():
        sample.write_collection(root)
    if project:
        pro = sample.write_project(WORLD / "projects")
        settings.add_dest_to_history(str(pro))
    ctx["main_window"].read_git_state = lambda repo_root, **kwargs: gitstate.GitState(
        True, (2, 47, 1), True, "main", False, waiting, 1 if waiting else 0,
    ) if waiting else gitstate.GitState(True, (2, 47, 1), True, "main", False, 0, 0)
    window = startup.start_window(["guide", "--library-root", str(root), "--scratch-root", str(ctx["scratch"])], {})
    if isinstance(window, int):
        raise RuntimeError(f"the main window did not start (exit code {window})")
    window.resize(*size)
    window.show()
    _wait(window)
    QApplication.processEvents()
    # A neutral folder where the window would show the folder of this run
    window._root_path.set_full_text(sample.SHOWN_COLLECTION)
    if project:
        window._project_folder.set_full_text(sample.SHOWN_PROJECT)
    window._log.clear()
    window._log.hide()  # the pictures show the trees, not the log
    for tree in (window._tree._sym_tree, window._tree._fp_tree):  # no row looks picked
        tree.clearSelection()
        tree.setCurrentItem(None)
    return window


def main_window_wide():
    """The same window wide enough for every column of the trees, with every part opened."""
    window = main_window(size=(1100, 600))
    window._tree._sym_tree.expandAll()
    return window


SURFACES = {
    "main-window": main_window,
    "main-window-wide": main_window_wide,
}
