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


_KEEP: list = []  # objects a surface needs alive until the capture ends


def _wait_until(condition, what: str, seconds: float = 90.0) -> None:
    """Spin the event loop until condition() is true; the capture stops when it is not true in time."""
    import time

    from PySide6.QtTest import QTest

    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        QTest.qWait(50)
    if not condition():
        raise RuntimeError(f"{what} did not happen within {int(seconds)} s")


def git_collection() -> Path:
    """A collection whose Custom is a Git repository: two parts committed, three more parts and the starter files waiting."""
    import sample

    root = WORLD / "collections" / "Example_Parts_git"
    if not root.exists():
        custom = sample.write_collection(root, only=("LM324N", "TLV70033DDCR"))
        (custom / "README.md").write_text("# Example parts\n", encoding="utf-8", newline="\n")
        sample.make_repository(custom)
        sample.git(custom, "add", "Symbols", "Footprints", "3DModels")
        sample.commit_all_staged(custom, "Add LM324N and TLV70033DDCR", "2026-11-18T09:30:00")
        sample.write_collection(root, only=("LM324N", "TLV70033DDCR", "LM358N", "LM1117-3.3", "LM393DR"))
    return root


def _wait(window, seconds: float = 60.0) -> None:
    """Spin the event loop until the window's scan has ended."""
    import time

    from PySide6.QtTest import QTest

    end = time.monotonic() + seconds
    while (window._scan_running or window._worker is not None) and time.monotonic() < end:
        QTest.qWait(50)
    if window._scan_running or window._worker is not None:
        raise RuntimeError("the scan of the sample collection did not end")


def main_window(
    *, project: bool = True, waiting: int | None = 2, size: tuple[int, int] = (700, 560), remote: str | None = None,
    counts: tuple[int, int] | None = None,
):
    """The main window on the sample collection: a project in the box, the log empty, Commit Changes (n) shown.

    ``remote`` (a ``host/owner/repository`` text) and ``counts`` (ahead, behind) put the window in the state after a Check
    Remote, which is what the Git menu shows.
    """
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
    host = remote.split("/")[0] if remote else None
    answer = gitstate.GitState(
        True, (2, 47, 1), True, "main", False, waiting or 0, (1 if waiting else 0), remote, host,
    )
    ctx["main_window"].read_git_state = lambda repo_root, **kwargs: answer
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
    if counts is not None:
        window._sync_counts = gitstate.SyncCounts(host, "main", "0" * 40, counts[0], counts[1])
        window._sync_counts_remote = remote
    window._git_state = answer
    window._refresh_git_controls()
    _KEEP.append(window)
    return window


def commit_changes(*, untick: tuple[str, ...] = (), size: tuple[int, int] = (840, 400)):
    """The Commit Changes window: three parts added (one breaks the atomic rule) and the starter files waiting.

    ``untick`` names parts to untick, which is how the window gets a commit that Commit allows.
    """
    ctx = prepare()
    from PySide6.QtCore import Qt

    from kicad_lib_manager.widgets.commit_changes_dialog import CommitChangesDialog

    root = git_collection()
    dialog = CommitChangesDialog(root, ctx["scratch"] / "kicad-footprints")
    dialog.setMinimumSize(0, 0)  # shorter than the real window can be: the list holds three parts
    dialog.resize(*size)
    dialog.show()
    _wait_until(lambda: dialog._gate is not None, "the Commit Changes window reading Custom")
    for name in untick:
        item = next(item for item in dialog._items.values() if item.text(0) == name)
        item.setCheckState(0, Qt.CheckState.Unchecked)
    if untick:
        _wait_until(lambda: dialog._commit_button.isEnabled(), "the Commit Changes window checking the new ticks")
    _KEEP.append(dialog)
    return dialog


def commit_changes_ready():
    """The same window after the part that breaks the atomic rule was unticked: Commit is allowed."""
    return commit_changes(untick=("LM393DR",), size=(760, 330))


def _type(field, text: str) -> None:
    """Type text into a field the way a person does (the windows check what is typed, not what code sets)."""
    from PySide6.QtTest import QTest

    field.clear()
    QTest.keyClicks(field, text)


def _dialog(dialog, ready, what: str):
    """Show a dialog hidden, wait until ``ready()`` and keep it alive."""
    dialog.show()
    _wait_until(ready, what)
    _KEEP.append(dialog)
    return dialog


def remote_dialog():
    """The Remote window of a collection with no remote yet, with a web address typed: Check Address and Save Remote are on."""
    import sample
    from PySide6.QtWidgets import QLineEdit

    prepare()
    from kicad_lib_manager.widgets.remote_dialog import RemoteCore, RemoteDialog

    root = git_collection()
    core = RemoteCore(check_online=lambda address, stop=None, root=None: None)  # offered, never pressed
    dialog = _dialog(RemoteDialog(root, core=core), lambda: True, "the Remote window")
    _wait_until(lambda: dialog._loaded, "the Remote window reading the remote")
    _type(dialog.findChild(QLineEdit, "webAddress"), sample.SHOWN_REMOTE)
    from PySide6.QtTest import QTest

    QTest.qWait(1500)
    return dialog


def step_dialog(action: str = "push"):
    """The step window of Push after it pushed two commits, with the lines Git said behind Show."""
    prepare()
    from kicad_lib_manager import gitsync, gittexts
    from kicad_lib_manager.models import Severity
    from kicad_lib_manager.widgets.git_step_dialog import GitStepDialog, SyncCore

    host = "github.com"
    outcome = gitsync.SyncOutcome(
        gitsync.PUSHED, Severity.SUCCESS, gittexts.pushed(host, "main", 2), host, "main", 0, 0, "0" * 40,
        output=(
            "To https://github.com/example/example-parts",
            "*\trefs/heads/main:refs/heads/main\t[new branch]",
            "Branch 'main' set up to track remote branch 'main' from 'origin'.",
        ),
    )

    def push(root, *, stop=None, on_step=None, on_count=None):
        if on_count is not None:
            on_count(2)
        return outcome

    dialog = GitStepDialog(git_collection(), action, host=host, count=2, core=SyncCore(push=push))
    dialog.show()
    dialog.start()
    _wait_until(lambda: not dialog.is_running(), "the step window ending")
    _KEEP.append(dialog)
    return dialog


def history_collection() -> Path:
    """A collection whose Custom holds five commits of sample parts, newest first in the History window."""
    import sample

    root = WORLD / "collections" / "Example_Parts_history"
    if root.exists():
        return root
    steps = (
        (("LM324N", "TLV70033DDCR"), "Add LM324N, TLV70033DDCR", "2026-11-18T09:30:00"),
        (("LM324N", "TLV70033DDCR", "LM358N", "NE555P"), "Add LM358N, NE555P", "2026-11-19T14:05:00"),
        (("LM324N", "TLV70033DDCR", "LM358N", "NE555P", "LM1117-3.3"), "Add LM1117-3.3", "2026-11-20T10:12:00"),
    )
    custom = None
    for parts, message, when in steps:
        custom = sample.write_collection(root, only=parts)
        if not (custom / ".git").exists():
            sample.make_repository(custom)
        sample.commit_all(custom, message, when)
    library = custom / "Symbols" / "Atomic_Amplifier_Operational.kicad_sym"
    library.write_text(
        library.read_text(encoding="utf-8").replace("Dual operational amplifier, DIP-8", "Dual operational amplifier, DIP-8, low power"),
        encoding="utf-8", newline="\r\n",
    )
    sample.commit_all(custom, "Replace LM358N in Atomic_Amplifier_Operational", "2026-11-24T16:40:00")
    sample.write_collection(root, only=("LM324N", "TLV70033DDCR", "LM358N", "NE555P"))
    library.write_text(
        library.read_text(encoding="utf-8").replace("Dual operational amplifier, DIP-8", "Dual operational amplifier, DIP-8, low power"),
        encoding="utf-8", newline="\r\n",
    )
    (custom / "Footprints" / "Atomic_Footprints.pretty" / "SOT-223-3_TabPin2.kicad_mod").unlink()
    (custom / "3DModels" / "LM1117-3.3.step").unlink()
    sample.commit_all(custom, "Remove LM1117-3.3 from Atomic_Regulator_Linear", "2026-12-02T11:20:00")
    return root


def history_dialog():
    """The History window on five commits, the newest one selected with its files."""
    prepare()
    from kicad_lib_manager.widgets.history_dialog import HistoryDialog

    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel

    dialog = HistoryDialog(history_collection())
    dialog.resize(760, 440)
    dialog.show()
    heading = dialog.findChild(QLabel, "filesHeading")
    _wait_until(lambda: heading.isVisible() and "(3)" in heading.text(), "the History window reading the newest commit", 60.0)
    QTest.qWait(500)
    _KEEP.append(dialog)
    return dialog


def identity_dialog():
    """The Git Name and Email window on a Custom that has no name and email yet, with the sample person typed."""
    import sample
    from PySide6.QtWidgets import QLineEdit

    prepare()
    from kicad_lib_manager.widgets.git_identity_dialog import GitIdentityDialog

    root = WORLD / "collections" / "Example_Parts_unsigned"
    if not root.exists():
        custom = sample.write_collection(root, only=("LM324N",))
        sample.make_repository(custom, name="", email="")
    from kicad_lib_manager import userdirs

    scratch = userdirs.scratch_root()
    userdirs.set_scratch_root(None)  # in a rehearsal the all-repositories tick is off; Git's account settings are the scratch files
    dialog = GitIdentityDialog(root)
    dialog.show()
    from PySide6.QtTest import QTest

    QTest.qWait(1500)
    _type(dialog.findChild(QLineEdit, "nameField"), sample.PERSON)
    _type(dialog.findChild(QLineEdit, "emailField"), sample.PERSON_EMAIL)
    QTest.qWait(400)
    userdirs.set_scratch_root(scratch)
    _KEEP.append(dialog)
    return dialog


def replace_box():
    """The Already installed box of the import window for LM324N, ticked: what differs, what goes and what stays."""
    import sample
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    prepare()
    from kicad_lib_manager.importer.plan import KeptFile
    from kicad_lib_manager.importer.replace import Difference, ReplaceInfo
    from kicad_lib_manager.widgets.replace_box import ReplaceBox

    root = WORLD / "collections" / "Example_Parts"
    if not root.exists():
        sample.write_collection(root)
    custom = root / "Custom"
    pretty = custom / "Footprints" / "Atomic_Footprints.pretty"
    info = ReplaceInfo(
        "LM324N", "Atomic_Amplifier_Operational",
        removed=(pretty / "DIP-14_W7.62mm.kicad_mod", custom / "3DModels" / "LM324N.step"),
        kept=(KeptFile("footprint", "DIP-8_W7.62mm", pretty / "DIP-8_W7.62mm.kicad_mod", ("LM358N", "NE555P")),),
        differences=(
            Difference("Footprint", "DIP-14_W7.62mm", "DIP-14_W7.62mm_Socket"),
            Difference("3D model", "LM324N.step", "DIP-14_W7.62mm_Socket.step"),
            Difference("Datasheet", "ti.com/lit/ds/symlink/lm324.pdf", "ti.com/lit/ds/symlink/lm324b.pdf", keepable=True, key="datasheet"),
            Difference(
                "Description", "Quad operational amplifier, DIP-14", "Quad op amp, 3 MHz, DIP-14", keepable=True,
                key="description",
            ),
        ),
        settled=("symbol", "footprint", "model"),
    )
    window = QWidget()
    window.setObjectName("replaceSurface")
    layout = QVBoxLayout(window)
    box = ReplaceBox()
    layout.addWidget(box)
    layout.addStretch(1)
    box.show_installed("LM324N", "Atomic_Amplifier_Operational")
    box.show_info(info, root)
    window.resize(620, 560)
    window.show()
    box.press_tick()
    box.set_keep("description", True)
    from PySide6.QtTest import QTest

    QTest.qWait(600)
    window.resize(620, window.sizeHint().height())
    QTest.qWait(300)
    _KEEP.append(window)
    return window


def delete_question():
    """The question of Delete Part for LM324N: its symbol, its footprint and its 3D model go."""
    prepare()
    from kicad_lib_manager.importer import delete_part
    from kicad_lib_manager.importer.layout import RepoLayout
    from kicad_lib_manager.widgets.delete_part_dialog import DeletePartDialog

    root = history_collection()
    plan = delete_part.plan_delete(RepoLayout.for_repo(root), "Symbols/Atomic_Amplifier_Operational.kicad_sym", "LM324N")
    if not hasattr(plan, "rows"):
        raise RuntimeError(f"the delete plan was refused: {plan}")
    dialog = DeletePartDialog(plan)
    dialog.show()
    from PySide6.QtTest import QTest

    QTest.qWait(500)
    _KEEP.append(dialog)
    return dialog


def part_deleted():
    """The Part Deleted window after NE555P, the last part of Atomic_Timer, went: what was deleted and kept, the backup folder, the Commit step."""
    import shutil

    import sample
    from PySide6.QtTest import QTest

    ctx = prepare()
    from kicad_lib_manager.importer import delete_part
    from kicad_lib_manager.importer.layout import RepoLayout
    from kicad_lib_manager.widgets.import_result import ElidedLabel
    from kicad_lib_manager.widgets.part_deleted_dialog import PartDeletedDialog

    source = history_collection()
    root = WORLD / "collections" / "Example_Parts_deleted"
    if not root.exists():
        shutil.copytree(source, root)
    layout = RepoLayout.for_repo(root)
    plan = delete_part.plan_delete(layout, "Symbols/Atomic_Timer.kicad_sym", "NE555P")
    if not hasattr(plan, "rows"):
        raise RuntimeError(f"the delete plan was refused: {plan}")
    result = delete_part.apply_delete(plan, backup_root=WORLD / "backups")
    dialog = PartDeletedDialog(result, ctx["scratch"] / "kicad-footprints")
    dialog.resize(900, 620)
    dialog.show()
    from kicad_lib_manager.widgets.commit_panel import CommitPanel

    panel = dialog.findChild(CommitPanel, "commitPanel")
    _wait_until(lambda: panel._state != "probing", "the Part Deleted window checking Custom")
    QTest.qWait(500)
    backup = dialog.findChild(ElidedLabel, "backupFolder")
    if backup is not None:  # the real folder is a temporary one of this run: the picture shows a neutral sample
        backup.set_full_text(sample.SHOWN_COLLECTION + chr(92) + "backups" + chr(92) + "2026-12-02_11-25-40")
    _KEEP.append(dialog)
    return dialog


def _mask(top) -> None:
    """Show a neutral sample folder wherever a window of this run shows one of its own temporary folders."""
    import sample
    from PySide6.QtWidgets import QLabel, QLineEdit, QWidget

    prepare()
    from kicad_lib_manager.widgets.import_result import ElidedLabel

    BS = chr(92)
    pairs = (
        (WORLD / "collections" / "Example_Parts", sample.SHOWN_COLLECTION),
        (WORLD / "projects" / "Example_Board", sample.SHOWN_PROJECT),
        (WORLD / "collections", sample.SHOWN_COLLECTION.rsplit(BS, 1)[0]),
        (WORLD / "projects", sample.SHOWN_PROJECT.rsplit(BS, 1)[0]),
        (WORLD, "C:" + BS + "KiCad" + BS + "Sample"),
    )

    def masked(text: str) -> str:
        for real, shown in pairs:
            for form in (str(real), str(real).replace(BS, "/"), str(real).lower()):
                text = text.replace(form, shown)
        return text

    for widget in [top, *top.findChildren(QWidget)]:
        if isinstance(widget, ElidedLabel):
            widget.set_full_text(masked(widget.full_text()))
        elif isinstance(widget, QLabel) and widget.text():
            widget.setText(masked(widget.text()))
        elif isinstance(widget, QLineEdit) and widget.text():
            widget.blockSignals(True)  # only what is drawn changes: the window's own checks keep the real folder
            widget.setText(masked(widget.text()))
            widget.blockSignals(False)


def first_run():
    """The Set Up Your Library Folder window that opens when no folder resolves."""
    import sample

    prepare()
    from kicad_lib_manager.widgets.first_run_dialog import FirstRunDialog

    root = WORLD / "collections" / "Example_Parts"
    if not root.exists():
        sample.write_collection(root)
    dialog = FirstRunDialog(str(root))
    dialog.show()
    _mask(dialog)
    _KEEP.append(dialog)
    return dialog


def new_collection():
    """The New Library Collection window with a parent folder and a name, and its check rows."""
    import sample

    prepare()
    from kicad_lib_manager.widgets.new_collection_dialog import NewCollectionDialog

    parent = WORLD / "collections"
    parent.mkdir(parents=True, exist_ok=True)
    from PySide6.QtWidgets import QLineEdit

    dialog = NewCollectionDialog(parent_folder=parent, name="")
    dialog.show()
    from PySide6.QtTest import QTest

    QTest.qWait(500)
    _type(dialog.findChild(QLineEdit, "collectionName"), "My_Parts")
    _wait_until(lambda: dialog._create_btn.isEnabled(), "the New Library Collection window checking the name", 40.0)
    QTest.qWait(300)
    _mask(dialog)
    _KEEP.append(dialog)
    return dialog


def path_vars():
    """The Change KiCad path variables? question: two variables that would change."""
    import sample

    prepare()
    from kicad_lib_manager.widgets.path_vars_dialog import QUESTION, PathVarsDialog

    BS = chr(92)
    old = "C:" + BS + "KiCad" + BS + "Old_Parts"
    new = sample.SHOWN_COLLECTION
    rows = [
        ("KICAD_LIB_GITHUB", old, new),
        ("CUSTOM_3DMODEL_DIR", None, new + BS + "Custom" + BS + "3DModels"),
    ]
    settings = "C:" + BS + "KiCad" + BS + "Config" + BS + "10.0" + BS + "kicad_common.json"
    dialog = PathVarsDialog(rows, variant=QUESTION, folder=new, settings_file=settings)
    dialog.show()
    _KEEP.append(dialog)
    return dialog


def restore_backup():
    """The Restore Backup window on a project folder that holds two backups of its library lists."""
    import sample

    prepare()
    from kicad_lib_manager.widgets.backup_dialog import BackupDialog

    pro = sample.write_project(WORLD / "projects")
    folder = pro.parent
    for number in (1, 2):
        for name in ("sym-lib-table", "fp-lib-table"):
            (folder / f"{name}_backup_{number}").write_text("(" + name + ")", encoding="utf-8")
    dialog = BackupDialog(str(folder))
    dialog.show()
    from PySide6.QtTest import QTest

    QTest.qWait(600)
    _mask(dialog)
    _KEEP.append(dialog)
    return dialog


def atomic_check():
    """The Check Atomic Parts window on the sample collection: LM393DR breaks the rule, its fix is offered."""
    import sample

    ctx = prepare()
    from kicad_lib_manager import library_scanner
    from kicad_lib_manager.widgets.atomic_check_dialog import AtomicCheckDialog

    root = WORLD / "collections" / "Example_Parts"
    if not root.exists():
        sample.write_collection(root)
    result = library_scanner.scan_all(root, None, ctx["scratch"] / "kicad-footprints")
    dialog = AtomicCheckDialog(result, root, focus=("Custom/Symbols/Atomic_Comparator.kicad_sym", "LM393DR"))
    dialog.resize(760, 300)
    dialog.show()
    from PySide6.QtTest import QTest

    QTest.qWait(800)
    _mask(dialog)
    _KEEP.append(dialog)
    return dialog


def catalog():
    """The Library Catalog window on the sample collection: the app's own curated entry, selected, with no network."""
    import sample
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QTreeWidget

    prepare()
    from kicad_lib_manager.widgets.catalog_dialog import CatalogDialog

    root = WORLD / "collections" / "Example_Parts"
    if not root.exists():
        sample.write_collection(root)
    dialog = CatalogDialog(root)
    dialog.resize(740, 560)
    dialog.show()
    QTest.qWait(3000)
    tree = dialog.findChild(QTreeWidget)
    if tree is not None and tree.topLevelItemCount():
        tree.setCurrentItem(tree.topLevelItem(0))
    QTest.qWait(1500)
    from PySide6.QtWidgets import QPushButton

    for button in dialog.findChildren(QPushButton):  # the buttons of the details page are built by the page, unnamed
        if button.text() == "Add This Library":
            button.setObjectName("addLibraryButton")
    _mask(dialog)
    _KEEP.append(dialog)
    return dialog


def import_start():
    """The import window at its start page: nothing chosen yet."""
    import sample
    from PySide6.QtTest import QTest

    ctx = prepare()
    from kicad_lib_manager.importer.layout import RepoLayout
    from kicad_lib_manager.widgets.import_dialog import ImportDialog

    root = WORLD / "collections" / "Example_Parts"
    if not root.exists():
        sample.write_collection(root)
    dialog = ImportDialog(root, RepoLayout.for_repo(root), kicad_fp_dir=ctx["scratch"] / "kicad-footprints")
    dialog.show()
    QTest.qWait(1500)
    _mask(dialog)
    _KEEP.append(dialog)
    return dialog


def tree_menu():
    """The right-click menu of a library row of the symbol tree."""
    window = main_window()
    tree = window._tree
    item = next(i for rel, i in tree._sym_items.items() if rel.endswith("Atomic_Amplifier_Operational.kicad_sym"))
    window.hide()  # the menu is the surface; the window behind it is no second picture
    menu = tree._build_context_menu(tree._sym_tree, item)
    menu.setToolTipsVisible(False)
    menu.setMinimumWidth(menu.sizeHint().width() + 30)  # room after the longest label for its circle
    _KEEP.append(menu)
    return menu


def main_window_wide():
    """The same window wide enough for every column of the trees, with every part opened."""
    window = main_window(size=(1100, 600))
    window._tree._sym_tree.expandAll()
    return window


def git_menu():
    """The Git menu after a Check Remote that found two commits to push and nothing to pull."""
    import sample

    window = main_window(remote=sample.SHOWN_REMOTE.removeprefix("https://"), counts=(2, 0))
    window.hide()  # the menu is the surface; the window behind it is no second picture
    menu = window._git_menu
    menu.setToolTipsVisible(False)
    return menu


SURFACES = {
    "main-window": main_window,
    "main-window-wide": main_window_wide,
    "git-menu": git_menu,
    "commit-changes": commit_changes,
    "commit-changes-ready": commit_changes_ready,
    "remote": remote_dialog,
    "step-push": step_dialog,
    "history": history_dialog,
    "identity": identity_dialog,
    "replace-box": replace_box,
    "delete-question": delete_question,
    "part-deleted": part_deleted,
    "first-run": first_run,
    "new-collection": new_collection,
    "path-vars": path_vars,
    "restore-backup": restore_backup,
    "atomic-check": atomic_check,
    "catalog": catalog,
    "import-start": import_start,
    "tree-menu": tree_menu,
}
