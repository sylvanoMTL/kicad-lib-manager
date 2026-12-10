import os
import re
import sys
import threading
from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QComboBox, QLabel, QFileDialog, QMessageBox, QFrame, QToolButton, QMenu,
    QSizePolicy, QStackedLayout, QGroupBox,
)
from PySide6.QtCore import QThread, QTimer, QUrl, Signal, Qt, qVersion
from PySide6.QtGui import (
    QAction, QCloseEvent, QCursor, QDesktopServices, QFont, QFontMetrics, QGuiApplication, QKeySequence,
)
import PySide6
import shiboken6

from . import counts, gitstate, gitsync, gittexts, gitundo, kicad_project, release_check, scan_cache
from ._version import __version__
from .atomic_check import is_atomic
from .catalog import addons as catalog_addons
from .catalog import curated as catalog_curated
from .catalog import kicad_pcm
from .catalog import manifest as catalog_manifest
from .catalog import names as catalog_names
from .catalog import ops as catalog_ops
from .catalog import selection as catalog_selection
from .catalog import status as catalog_status
from .collection import (
    OWN_DIR, PATH_LENGTH_WARNING, THIRD_PARTY_DIR, Source, absolute_folder, check_folder, same_spelling,
)
from .gitstate import GitState, SyncCounts, read_git_state
from .importer import delete_part
from .importer.layout import RepoLayout
from .importer.migration.inventory import migration_reason
from .importer.replace import replaced_text
from .kicad_process import kicad_running
from .kicad_setup import (
    CHECKOUT_MISMATCH, PIN_ACTION_TEXT, atomic_libraries_pinned, checkout_mismatch, configured_library_folder,
    sync_kicad_chooser, wrong_checkout_delete_warning, wrong_checkout_undo_warning, wrong_checkout_warning,
)
from .library_scanner import (
    AddonReadCache, ConfirmAnswer, LibraryRescan, find_kicad_config_dir, find_kicad_footprint_dir,
    get_kicad_default_fp_nicknames,
    kicad_global_folders, path_var_rows, remove_source,
    rescan_library, scan_addons, scan_all, scan_own, scan_source, summarize_addon_lines,
    summarize_catalog_lines, sync_kicad_path_vars, would_change_path_vars,
)
from .table_generator import (
    AddResult, add_project_entries, capped_names, library_counts, write_project_tables, restore_backup_pair,
    stock_descriptions, table_info, TableInfo,
)
from .models import Issue, ScanResult, Severity
from .settings import (
    load_kicad_fp_dir, save_kicad_fp_dir,
    load_dest_history, add_dest_to_history,
    load_window_geometry, save_window_geometry, scan_cache_file,
    add_library_recent, clear_library_root, load_library_recent, save_library_root,
    addon_index_file, addon_read_store_file, scan_cache_folder,
)
from .widgets import notify
from .widgets.library_table import LibraryTableWidget
from .widgets.log_panel import LogPanel
from .widgets.object_names import named_widgets
from .widgets.refresh_overlay import RefreshOverlay
from .widgets.scan_progress import ScanProgressDialog
from .widgets.atomic_check_dialog import AtomicCheckDialog
from .widgets.catalog_dialog import STEP_FAILED, CatalogDialog, CatalogServices
from .widgets.choose_folder_dialog import ChooseLibraryFolderDialog
from .widgets.new_collection_dialog import NewCollectionDialog, child_is_creating
from .widgets.backup_dialog import BackupDialog
from .widgets.help_dialog import HelpDialog
from .widgets.licences_dialog import LicencesDialog
from .widgets.background import BackgroundTask, run_in_background
from .widgets.import_dialog import ImportCore, ImportDialog, TaskWorker, centre_window
from .widgets.migration_dialog import MigrationCore, MigrationDialog
from .widgets.delete_part_dialog import DeletePartDialog
from .widgets.part_deleted_dialog import DeleteCore, PartDeletedDialog
from .widgets.commit_changes_dialog import CommitChangesCore, CommitChangesDialog
from .widgets.git_identity_dialog import GitIdentityDialog, IdentityCore, open_identity_window
from .widgets.history_dialog import HistoryCore, HistoryDialog, open_history_window
from .widgets.undo_commit_page import UndoCore
from .widgets.remote_dialog import RemoteCore, RemoteDialog, open_remote_window
from .widgets.git_step_dialog import ACTIONS as STEP_NAMES
from .widgets.git_step_dialog import GitStepDialog, SyncCore, open_step_window
from .widgets.path_vars_dialog import ALREADY_RIGHT, ALREADY_RIGHT_TEXT, QUESTION, PathVarsDialog
from .widgets.project_picker import pick_project_file
from .widgets.import_result import ElidedLabel
from .widgets.path_text import plain_tip
from .widgets.theme import (
    ACCENT_BUTTON_QSS, AMBER, AMBER_TINT, HEADING_PT, MONO_FAMILY, MONO_PT, MUTED, PRIMARY_BUTTON_QSS, SP_MD, SP_SM,
    SP_XS,
)

APP_TITLE = "KiCad Library Manager"


def _recent_folder_exists(entry: str) -> bool:
    """Whether a saved recent folder exists; False when the drive answers with an error."""
    try:
        return Path(entry).is_dir()
    except (OSError, ValueError):
        return False


def _folder_name(path: Path) -> str:
    """The folder's own name for the window title; a drive root has none, so its path."""
    return path.name or str(path)


def _elide_middle(text: str, limit: int) -> str:
    """text unchanged when it fits in limit characters, else its head and tail around "..." (limit in all)."""
    if len(text) <= limit:
        return text
    keep = max(limit - 3, 0)
    head = (keep + 1) // 2
    tail = keep - head
    return text[:head] + "..." + (text[len(text) - tail:] if tail else "")


# Test seams: None means the real import core and backup folder
IMPORT_CORE: ImportCore | None = None
IMPORT_BACKUP_ROOT: Path | None = None
ATOMIC_BACKUP_ROOT: Path | None = None
# None means the real %APPDATA% KiCad config; tests point this at a tmp folder so the
# D-26 wrong-checkout check never reads the owner's real KiCad settings
CHECKOUT_CONFIG_BASE: Path | None = None
# None means the real MigrationCore; tests pass a fake core through the (patched)
# MigrationDialog class instead, so this seam mirrors IMPORT_CORE but usually stays None
MIGRATION_CORE: MigrationCore | None = None
# None means the real Commit Changes core (git, the probe and the commit); tests pass fakes or a real scratch collection
COMMIT_CHANGES_CORE: CommitChangesCore | None = None
# None means the real Git Name and Email functions (they read and write Git's settings); tests pass fakes
IDENTITY_CORE: IdentityCore | None = None
# None means the real History reads (git log and diff-tree of Custom); tests pass fakes
HISTORY_CORE: HistoryCore | None = None
# None means the real Remote functions (they read and write Custom's Git settings; only a press on Check Address
# reaches the network); tests pass fakes
REMOTE_CORE: RemoteCore | None = None
# None means the real network steps (Check Remote contacts the user's own remote, only after a press on it); tests pass fakes
SYNC_CORE: SyncCore | None = None
# None means the real catalog functions; tests pass a CatalogServices of fakes to the catalog window
CATALOG_SERVICES: CatalogServices | None = None
# None means the real Part Deleted window functions (the commit step: git, the probe and the commit); tests pass fakes
DELETE_CORE: DeleteCore | None = None
# None means the app's own backup folder for Delete Part; tests point this at a scratch folder
DELETE_BACKUP_ROOT: Path | None = None

# Menu text and the Destination-blank warning for the pin action (D-17, D-18; renamed by
# gap G-13-1-c, the name comes from kicad_setup.PIN_ACTION_TEXT)
SETUP_CHOOSER_TEXT = f"&{PIN_ACTION_TEXT}..."
_NO_DEST_CHOOSER_TEXT = (
    "No KiCad project picked, so the Atomic_ libraries were not pinned in KiCad. "
    "Press Browse... and pick a project."
)
# The title of every dialog of the pin step and of the path-variable step (A4)
_PIN_TITLE = "Pin Atomic Libraries in KiCad"
# The title of every dialog of the reverse step, a click on the ticked Pin item (D-12)
_UNPIN_TITLE = "Unpin Atomic Libraries in KiCad"
_PATH_VARS_TITLE = "KiCad Path Variables"
# What a pin step that only warned of these is said as a done-with-a-warning dialog
_PIN_DONE_WARNING_CODES = ("chooser.kicad_running", "chooser.no_tables")
# Menu text, the enabled tooltip, the disabled-tooltip reason and the help topic key for
# the migration action (D-13)
MIGRATE_TEXT = "&Migrate to Atomic Libraries..."
_MIGRATE_TOOLTIP = "Move every Custom part into Atomic_ libraries, previewed first"
_NOTHING_TO_MIGRATE = "Nothing to migrate: every library in Custom already uses the Atomic_ names"
_MIGRATION_TOPIC = "migrating"
# Libraries > Library Catalog... (D-17, D-19): its text and tip, plain and with the number of libraries that have an update
CATALOG_TEXT = "Library &Catalog..."
_CATALOG_TIP = "Add, update or remove third-party KiCad libraries from GitHub"
_CATALOG_UPDATE_TIP_ONE = "1 catalog library has an update. Open the catalog to see it."
_CATALOG_UPDATE_TIP_MANY = "{count} catalog libraries have updates. Open the catalog to see them."
# Settings > Library Folder items that create, open or switch the library collection (Phase 15, ROOT-03, ROOT-04,
# ROOT-11, ROOT-12; the New / Open wording is the owner's, 2026-11-23; moved from File in Phase 19, D-05)
NEW_COLLECTION_TEXT = "&New Library Collection..."
_NEW_TIP = "Create a new, empty library collection and switch to it"
OPEN_COLLECTION_TEXT = "&Open Library Collection..."
_OPEN_TIP = "Open a folder that already holds a library collection"
RECENT_COLLECTIONS_TEXT = "Recent &Library Collections"
_RECENT_TIP = "Switch to a collection you used before"
USE_KICAD_FOLDER_TEXT = "Use &KiCad's Folder"
SHOW_FOLDER_TEXT = (
    "S&how Library Folder in Explorer" if sys.platform == "win32"
    else "S&how Library Folder in File Manager"
)
# The tip of the Library Folder submenu's own menu entry (Phase 19, D-05)
_LIBRARY_FOLDER_TIP = "Open, create or switch the library collection the app works on"
# Libraries > Select All and Deselect All, enabled: a status tip only (the two buttons at the Symbols heading carry none);
# locked, they show the buttons' lock text from _refresh_tick_lock (Phase 19, D-03)
_SELECT_ALL_TIP = "Tick every symbol library and the footprint libraries they link to"
_DESELECT_ALL_TIP = "Untick every symbol and footprint library"
# Settings > KiCad Path Variables... (Phase 19, D-05, D-10): tooltip and status tip
_PATH_VARS_TIP = "Show the KiCad path variables for this library folder, and change them if KiCad points elsewhere"
_RECENT_LIMIT = 10
_RECENT_TEXT_CHARS = 64
_SAME_FOLDER_TEXT = "You are already using this library folder."
_KICAD_FOLDER_UNSET_TIP = (
    "KiCad has no library folder set (KICAD_LIB_GITHUB). "
    "Set it in KiCad Preferences > Configure Paths."
)
_KICAD_FOLDER_CURRENT_TIP = "You are already using KiCad's folder."
# Why a library folder switch is refused, per busy state (UI-SPEC "Busy refusals")
_BUSY_SCAN = "The library folder cannot change while a scan is running. Try again when it ends."
_BUSY_IMPORT = (
    "The library folder cannot change while an import is open. "
    "Finish or close the import window first."
)
_BUSY_MIGRATION = (
    "The library folder cannot change while the migration window is open. "
    "Close the migration window, then try again."
)
_BUSY_KICAD = (
    "The library folder cannot change while KiCad's settings are being checked. "
    "Try again in a moment."
)
_BUSY_ATOMIC = (
    "The library folder cannot change while Check Atomic Parts is open. "
    "Close that window first."
)
_BUSY_CATALOG = (
    "The library folder cannot change while the library catalog is working. "
    "Wait for it to finish, or stop it with the cancel button in the catalog window."
)
_BUSY_CATALOG_DOWNLOAD = (
    "The library folder cannot change while a downloaded library waits for your answer in the catalog window. "
    "Press Add Library or Discard Download there first."
)
# The status tip of the main window's controls while the catalog works, and why the catalog window's actions wait
_WAIT_FOR_CATALOG = "Wait for the library catalog to finish."
# The title of the dialog of a library-folder switch or of Show Library Folder in Explorer that did not happen (A4)
_FOLDER_TITLE = "Library Folder"
# The title of the dialog of an ignored drop (A4)
_IMPORT_TITLE = "Import Part"
# The titles of the dialogs of a scan the user started or an action refused while a scan runs (A4)
_RESCAN_TITLE = "Rescan"
_ATOMIC_TITLE = "Check Atomic Parts"
_MIGRATE_TITLE = "Migrate to Atomic Libraries"
_KICAD_PATH_TITLE = "Set KiCad Footprint Path"
# Git > Commit Changes... (Phase 22, GIT-01): the title of the dialog of a trigger that arrives while the item is disabled
# (its tips and the busy sentences come from gitstate.menu_states, the one rule list of the item and the button)
_COMMIT_TITLE = "Commit Changes"
# Git > Pull (plan 22-16): the title of the dialog of a trigger that arrives while the item is disabled
_PULL_TITLE = "Pull"
# Libraries > Delete Part... (plan 22-18): the title of every refusal, failure and stale trigger dialog of the action
_DELETE_TITLE = "Delete Part"
# The Libraries menu item's own busy sentence for a library-folder switch and for the catalog window while a delete runs
_BUSY_DELETE = (
    "The library folder cannot change while a part is being deleted. Try again when it ends."
)
_CATALOG_WAIT_DELETE = "Wait for the delete to finish."
# A folder switch while a window of the Git menu or of Delete Part works on the current Custom (22-REVIEW-UI WR-01)
_BUSY_WINDOW = "The library folder cannot change while {window} is open. Close that window first."
_BUSY_STEP = "The library folder cannot change while {step} is running. Try again when it ends."
# The drop of a package on the window while it cannot open the import window
_DROP_BUSY_TEXT = "Import is unavailable while a scan is running."
_DROP_DELETED_TEXT = "Close the Part Deleted window first."
# Libraries the project's lists name and the ticks could not know about (22-REVIEW-UI WR-04)
_TICKED_LISTED = "Ticked {names}: the library lists of {project} name {them}."
_TICKED_LINKED = " Also ticked what {they} use{s}: {names}."
_TICKED_NAMES_SHOWN = 5
# The log line of a scan request that arrives while a scan runs
_SCAN_RUNNING_TEXT = "A scan is already running; request ignored."
# The log line of an action that needs a scan result before the first scan ended
_NO_SCAN_RESULT_TEXT = "No scan result yet; rescan first."
# The KiCad project box: its placeholder, and the tooltip of Generate Tables while no project is picked (D-06)
_PICK_PROJECT_TEXT = "Pick a KiCad project"
# The tooltip of the tick column, Select All and Deselect All while the box holds no usable project (A8, A10)
_TICKS_LOCKED_TEXT = "Pick a KiCad project first: the ticks are the libraries of that project."
# Line A and line B under the toolbar (TBL-04, TBL-06)
_CHECKING_TEXT = "Checking the folder..."
# The status bar while a path-variable step asks whether KiCad is open (D-10)
_CHECKING_KICAD_TEXT = "Checking whether KiCad is open..."
# How long the status-bar message the check line replaced is shown again (it was most likely timed itself)
_STATUS_GIVEBACK_MS = 3000
_MODEL_LINE_TEXT = "Library lists are written into this KiCad project."
_MODEL_LINE_TIP = (
    "KiCad reads a project's own library lists before its global lists, so each project can use a different "
    "set of libraries."
)
_GENERATE_TIP = "Generate sym-lib-table and fp-lib-table from selected libraries"
# The title of every Generate Tables dialog, whichever window started it (A4)
_GENERATE_TITLE = "Generate Tables"
# What a Generate that wrote says in its done-with-a-warning dialog (the log keeps every other line too)
_DONE_WARNING_CODES = (
    "table.removed_gone", "table.path_clash", "table.external_clash", "generate.split_pair", "generate.shadowed",
)
_CATALOG_WAIT_SCAN = "Wait for the scan in the main window to end."
_CATALOG_WAIT_IMPORT = "Close the import window first."
_CATALOG_WAIT_MIGRATION = "Close the migration window first."
_NOT_SENT = object()  # no reason has been given to the catalog window yet
_MISMATCH_TAG = "⚠ KiCad reads a different folder"
# Where the folder came from, said only when that tells the user something (A1; your own choice says nothing)
_SOURCE_SENTENCES = {
    Source.CLI: "Opened with --library-root for this run only; your saved folder is not changed.",
    Source.ENV: "Opened with KICAD_LIBMGR_ROOT for this run only; your saved folder is not changed.",
    Source.KICAD: "This is the folder KiCad reads (KICAD_LIB_GITHUB).",
    Source.CHOSEN: "",
}
# The KiCad path-variable question (owner test 2026-11-23): it is not part of Install Part or Generate Tables
_PATH_VAR_SEPARATE = (
    "This is separate from Install Part and Generate Tables: they do not need this change, "
    "and your answer does not undo anything they did."
)
_PATH_VAR_EFFECT = "all your KiCad projects will then use the libraries in {folder}"
_PATH_VAR_WOULD_CHANGE = "These KiCad path variables in KiCad's settings file would change:"
_KICAD_MAY_UNDO = "KiCad may undo them when it exits. Close KiCad, then press Retry."
_EMPTY_HEADING = "No libraries in this collection yet"
_IMPORT_BAR_TEXT = "+ Import Part into Custom..."
_EMPTY_BODY = (
    "Press + Import Part into Custom... (Ctrl+I) to add your first part. It is saved in the {own} folder of {root}."
)


def catalog_model_vars(root: Path) -> dict[str, dict[str, str]]:
    """Catalog id -> {variable: folder in the clone} for the scan's check of ${VAR} 3D model paths (CAT-06, D-26).

    Read on a worker thread. A catalog.json that is missing or cannot be read means no rule: {} and no exception.
    """
    try:
        record = catalog_manifest.load(root)
    except Exception:
        return {}
    if isinstance(record, Issue):
        return {}
    return {entry.id: dict(entry.vars) for entry in record.libraries}


def catalog_prefixes(root: Path) -> dict[str, str]:
    """Catalog id -> the prefix the names of its libraries get (the name rule of catalog.json, D-33, D-34).

    Read on a worker thread. A catalog.json that is missing or cannot be read means no prefix: {} and no exception.
    """
    try:
        record = catalog_manifest.load(root)
    except Exception:
        return {}
    if isinstance(record, Issue):
        return {}
    return catalog_manifest.nickname_prefixes(record)


def catalog_source_names(root: Path) -> dict[str, str]:
    """Library source (folder under ThirdParty) -> the name the catalog gives it, for the trees and the log (CAT-01).

    Curated names alone when catalog.json is missing or cannot be read; other sources are not in the map and keep
    their folder name.
    """
    try:
        record = catalog_manifest.load(root)
    except Exception:
        record = None
    if record is None or isinstance(record, Issue):
        record = catalog_manifest.Manifest(())
    return catalog_names.source_names(record)


def _selected_count(result: ScanResult) -> int:
    return (
        sum(1 for lib in result.symbol_libs if lib.selected)
        + sum(1 for lib in result.footprint_libs if lib.selected)
    )


@dataclass
class _PostInstall:
    """What the next scan must select once an install has finished (POST-01)."""

    library: str
    symbol: str
    sym_rel_path: str
    new_symbol_lib: bool
    footprint_library: str | None
    fp_rel_path: str | None
    new_footprint_lib: bool
    scan_started: bool = False
    # The wrong-checkout warning of the install (D-26), one more line of the Install Part dialog
    checkout_text: str | None = None
    # Set by the table step when a table was written: the path variables are offered after the dialog
    sync_path_vars: bool = False
    # True for a replace of an installed part (Phase 22, plan 22-20): its step titles its dialog Replace Part and says
    # its warnings in the rows and the log only
    replaced: bool = False

    @property
    def new_library(self) -> bool:
        return self.new_symbol_lib or self.new_footprint_lib


# The catalog job kinds whose finish the main window follows up (an update and a remove come from plan 17-15)
_CATALOG_FOLLOWUP_KINDS = ("add", "reinstall", "update", "remove")
_CLASH_NAMES_SHOWN = 5  # names in a log line about clashes or dropped selections (UI-SPEC C14)
_MOVED_LINE = (
    "Moved {n} selected {noun} from {old} to {new}. Generate Tables rewrites their entries."
)


@dataclass
class _CatalogFollowup:
    """What the main window still owes a finished catalog job: the source rescan, the selection, the path variables."""

    kind: str
    id: str
    name: str
    folder: str
    legacy_prefix: str | None
    vars: dict
    previous: ScanResult | None = None
    scan_started: bool = False  # a full scan replaced the source rescan; _on_scan_finished applies the selection
    applied: bool = False       # the selection was applied (a failed scan leaves it False)
    waiting: bool = False       # another read runs: the source rescan starts when it ends (_start_waiting_read)


class ScanWorker(QThread):
    progress = Signal(str, int)  # message, percentage
    finished = Signal(object)    # ScanResult
    error = Signal(str)
    note = Signal(object)        # Issue about the saved scan
    checking = Signal(object)    # source whose 3D model paths are checked now, or None

    def __init__(self, repo_root: Path, kicad_fp_dir: Path | None = None, *,
                 cache_file: Path | None = None, reuse_cache: bool = False):
        super().__init__()
        self._repo_root = repo_root
        self._kicad_fp_dir = kicad_fp_dir
        self._cache_file = cache_file
        self._reuse_cache = reuse_cache
        # Sources whose 3D model path check the user asked to stop; written by the GUI
        # thread, read by this thread once per file
        self._skip_lock = threading.Lock()
        self._skip_sources: set[str] = set()

    @property
    def root(self) -> Path:
        """The library folder this worker reads."""
        return self._repo_root

    def request_skip(self, source: str):
        """GUI thread: the scan stops that source's 3D model path check."""
        with self._skip_lock:
            self._skip_sources.add(source)

    def _skip_requested(self, source: str) -> bool:
        with self._skip_lock:
            return source in self._skip_sources

    def run(self):
        try:
            def on_progress(msg: str, current: int, total: int):
                pct = int(current / max(total, 1) * 100)
                self.progress.emit(msg, pct)

            fingerprint = None
            if self._cache_file is not None:
                # Cache problems never stop the scan: this is the thread boundary (O-04)
                if self._reuse_cache:
                    self.progress.emit("Checking for library changes...", 0)
                    try:
                        check = scan_cache.load_fresh(
                            self._cache_file, self._repo_root, self._kicad_fp_dir
                        )
                    except Exception:
                        check = scan_cache.CacheCheck(None, Issue(
                            Severity.INFO, "cache.unreadable",
                            "The saved scan could not be read; scanning the whole repository.",
                        ))
                    self.note.emit(check.note)
                    if check.result is not None:
                        self.finished.emit(check.result)
                        return
                    fingerprint = check.fingerprint
                # Taken before scan_all reads any file, so an edit during the scan shows as stale
                if fingerprint is None:
                    try:
                        fingerprint = scan_cache.fingerprint(self._repo_root, self._kicad_fp_dir)
                    except Exception:
                        fingerprint = None

            # Read on this thread: an unreadable record means no rule, never an exception (CAT-06)
            result = scan_all(self._repo_root, progress=on_progress,
                              kicad_fp_dir=self._kicad_fp_dir,
                              skip=self._skip_requested, checking=self.checking.emit,
                              model_vars=catalog_model_vars(self._repo_root),
                              prefixes=catalog_prefixes(self._repo_root))

            if self._cache_file is not None:
                # Before finished: the GUI has not yet touched the selected flags
                try:
                    failure = scan_cache.save(
                        self._cache_file, self._repo_root, self._kicad_fp_dir, fingerprint, result
                    )
                except Exception as e:
                    failure = Issue(
                        Severity.WARNING, "cache.save_failed",
                        f"Could not save this scan for the next start: {e}",
                    )
                if failure is not None:
                    self.note.emit(failure)
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class LibraryRescanWorker(QThread):
    """Rescan one library off the GUI thread and refresh its part of the saved scan (O-07 to O-09)."""
    finished = Signal(object)  # LibraryRescan, or None when only a full scan is right
    note = Signal(object)      # Issue to log
    error = Signal(str)

    def __init__(self, repo_root: Path, kicad_fp_dir: Path | None, previous: ScanResult,
                 kind: str, rel_path: str, *, cache_file: Path | None = None):
        super().__init__()
        self._repo_root = repo_root
        self._kicad_fp_dir = kicad_fp_dir
        self._previous = previous
        self._kind = kind
        self._rel_path = rel_path
        self._cache_file = cache_file

    @property
    def root(self) -> Path:
        """The library folder this worker reads."""
        return self._repo_root

    def run(self):
        try:
            entries = None
            if self._cache_file is not None:
                # Stats first, before the library is read, so an edit during the rescan shows as stale
                try:
                    entries = scan_cache.library_entries(self._repo_root, self._kind, self._rel_path)
                except Exception:
                    entries = None
            outcome = rescan_library(
                self._repo_root, self._previous, self._kind, self._rel_path, self._kicad_fp_dir,
                model_vars=catalog_model_vars(self._repo_root), prefixes=catalog_prefixes(self._repo_root),
            )
            if isinstance(outcome, Issue):
                self.note.emit(outcome)
                self.finished.emit(None)
                return
            if self._cache_file is not None:
                try:
                    failure = scan_cache.update_library(
                        self._cache_file, self._repo_root, self._kicad_fp_dir, outcome.result,
                        self._kind, self._rel_path, entries,
                    )
                except Exception:
                    failure = Issue(
                        Severity.INFO, "cache.not_updated",
                        "The saved scan was not updated, so the next start scans the whole repository.",
                    )
                if failure is not None:
                    self.note.emit(failure)
            self.finished.emit(outcome)
        except Exception as e:
            self.error.emit(str(e))


class CatalogRescanWorker(QThread):
    """Read one catalog source again (or drop it, or read Custom again: kind "own") off the GUI thread and rewrite the saved scan.

    result carries (merged ScanResult, Issue about the saved scan or None), or an Issue when only a full scan is right.
    """
    result = Signal(object)
    failed = Signal(str)
    progress = Signal(int, int)  # files read so far, files in all; at most one per whole percent and the last

    def __init__(self, repo_root: Path, kicad_fp_dir: Path | None, previous: ScanResult | None,
                 kind: str, folder: str, *, cache_file: Path | None = None):
        super().__init__()
        self._repo_root = repo_root
        self._kicad_fp_dir = kicad_fp_dir
        self._previous = previous
        self._kind = kind
        self._folder = folder
        self._cache_file = cache_file
        self._last_percent = -1

    @property
    def root(self) -> Path:
        """The library folder this worker reads."""
        return self._repo_root

    def _report(self, done: int, total: int):
        """Send a count to the window when its whole percent changed, and always the last one."""
        percent = done * 100 // total if total > 0 else 0
        if percent != self._last_percent or done >= total:
            self._last_percent = percent
            self.progress.emit(done, total)

    def run(self):
        try:
            # Taken before the source is read, so a change during the read shows as stale at the next start
            try:
                fingerprint = scan_cache.fingerprint(self._repo_root, self._kicad_fp_dir)
            except Exception:
                fingerprint = None
            if self._kind == "remove" and self._previous is not None:
                merged = remove_source(self._previous, self._folder, self._kicad_fp_dir)
            elif self._kind == "own":
                # Custom only (a Pull, later a delete); an Issue means only a full scan is right
                merged = scan_own(
                    self._repo_root, self._previous, self._kicad_fp_dir,
                    model_vars=catalog_model_vars(self._repo_root), progress=self._report,
                    prefixes=catalog_prefixes(self._repo_root),
                )
            else:
                merged = scan_source(
                    self._repo_root, self._previous, self._folder, self._kicad_fp_dir,
                    model_vars=catalog_model_vars(self._repo_root), progress=self._report,
                    prefixes=catalog_prefixes(self._repo_root),
                )
            if isinstance(merged, Issue):
                self.result.emit(merged)
                return
            failure = None
            if self._cache_file is not None:
                try:
                    failure = scan_cache.update_source(
                        self._cache_file, self._repo_root, self._kicad_fp_dir, fingerprint, merged, self._folder
                    )
                except Exception as e:
                    failure = Issue(
                        Severity.WARNING, "cache.save_failed",
                        f"Could not save this scan for the next start: {e}",
                    )
            self.result.emit((merged, failure))
        except Exception as e:  # thread boundary only
            self.failed.emit(f"{type(e).__name__}: {e}")


@named_widgets(
    "mainWindow",
    {
        "_collection_box": "collectionBox",
        "_root_path": "libraryFolder",
        "_project_box": "projectBox",
        "_dest_combo": "projectCombo",
        "_browse_btn": "browseProjectButton",
        "_generate_btn": "generateTablesButton",
        "_project_folder": "projectFolder",
        "_project_state": "projectState",
        "_model_line": "projectNote",
        "_action_bar": "actionBar",
        "_import_bar_button": "importPartButton",
        "_rescan_btn": "rescanButton",
        "_select_all_btn": "selectAllButton",
        "_deselect_all_btn": "deselectAllButton",
        "_tree": "libraryTree",
        "_log": "logPanel",
    },
)
class MainWindow(QMainWindow):
    def __init__(
        self,
        library_root: Path,
        source: Source = Source.CHOSEN,
        startup_notes: Sequence[Issue] = (),
        switched: bool = False,
    ):
        super().__init__()
        # The one library folder this window works on; set first, _build_ui needs it
        self._root = absolute_folder(library_root)
        self._source = source
        # Notes produced before the window existed, logged first (in order)
        self._startup_notes = list(startup_notes)
        self.resize(1100, 750)

        # Restore saved window geometry
        geometry = load_window_geometry()
        if geometry:
            self.restoreGeometry(geometry)

        self._scan_result: ScanResult | None = None
        self._worker: QThread | None = None
        # (kind, nickname) of the library rescan in flight, for its one log line
        self._rescan_label: tuple[str, str] | None = None
        # The dialog title of a scan the user started (Rescan, Rescan this library, Set KiCad Footprint Path): a
        # failure of that scan shows a dialog (A4). None for every automatic scan; _finish_scan clears it.
        self._scan_title: str | None = None
        # Armed once here; _finish_scan consumes it after the first scan ends,
        # however that scan ended. Only that scan pre-selects from the tables.
        self._startup_pending = True
        self._kicad_fp_dir: Path | None = None
        # Cache of stock_descriptions(), keyed by the footprints folder it was read for (D-20)
        self._stock_cache: tuple[Path | None, dict[str, str]] = (None, {})
        self._progress: ScanProgressDialog | None = None
        self._import_dialog: ImportDialog | None = None
        # The one User Guide window: parentless, so no window-modal dialog of this app blocks it (G-12-22)
        self._guide: HelpDialog | None = None
        # The Licences window opened from About (window-modal, opened with open(), never exec())
        self._licences_dialog: LicencesDialog | None = None
        self._atomic_dialog: AtomicCheckDialog | None = None
        self._migration_dialog: MigrationDialog | None = None
        self._commit_changes_dialog: CommitChangesDialog | None = None
        self._git_identity_dialog: GitIdentityDialog | None = None
        self._history_dialog: HistoryDialog | None = None
        self._remote_dialog: RemoteDialog | None = None
        # The step window of Check Remote (Push and Pull follow in later plans) and what the last check found (D-08: kept
        # only until the remote or the folder changes, never invented): the counts and the remote text they belong to
        self._sync_dialog: GitStepDialog | None = None
        self._sync_counts: SyncCounts | None = None
        self._sync_counts_remote: str | None = None
        # A change of Custom from outside (a Pull) wants Custom read again (_rescan_own): what waits for the running scan,
        # and what runs when the read ends (the callbacks are called once, in order)
        self._own_rescan_waiting = False
        self._own_rescan_started = False
        self._own_rescan_done: list = []
        self._own_worker: CatalogRescanWorker | None = None
        # The read of one catalog library after its job; _reading() is the one answer about the three kinds of reads
        self._catalog_reader: CatalogRescanWorker | None = None
        self._full_scan_waiting = False  # a full scan was wanted while a read ran (_scan_when_free): it starts when that ends
        # Delete Part (plan 22-18): None, "planning" (the plan is read), "question" (the question is open) or "running"
        # (the delete runs; it cannot be stopped halfway and the window cannot close). While it is set the actions are
        # locked as during a scan
        self._delete_phase: str | None = None
        self._delete_task: BackgroundTask | None = None
        self._delete_dialog: DeletePartDialog | None = None
        self._delete_kicad_check: BackgroundTask | None = None
        self._deleted_dialog: PartDeletedDialog | None = None
        self._close_after_delete = False
        # Set by _on_migrated; consumed by _on_scan_finished once the rescan it starts ends
        # (migration_scan_started distinguishes that rescan from one already running, same
        # two-flag shape as _PostInstall.scan_started above)
        self._pending_migration = False
        self._migration_scan_started = False
        self._migration_scan_failed = False  # that rescan failed: Generate Tables in the migration window starts a new one
        # The migration Result view's Generate Tables was clicked while a scan ran (or one
        # was still pending); _on_scan_finished runs it once that scan ends (D-24)
        self._generate_after_scan = False
        self._pending_post_install: _PostInstall | None = None
        # The KiCad-open check runs on a worker before the path-variable confirm (REV-05):
        # one check at a time, and a close during it waits for it instead of blocking
        self._path_var_busy = False
        # The window the running step started from (the catalog or the migration window; None: this window),
        # whether the user asked for the step (the catalog's Set Path Variables... button), whether it asked
        # its question, and the window that question opens over while it is open (WR-02, WR-03)
        self._path_var_origin = None
        self._path_var_requested = False
        self._path_var_asked = False
        self._question_parent = None
        # The status-bar message the KiCad-open check replaced; it comes back when the check answers
        self._status_before_check = ""
        self._path_var_check: TaskWorker | None = None
        self._path_var_workers: list[TaskWorker] = []
        self._close_after_check = False
        # The chooser setup's KiCad-open check runs the same way (D-17): one check at a
        # time, off the GUI thread, and a close during it waits instead of blocking
        self._chooser_busy = False
        self._chooser_folder: Path | None = None  # the project folder Pin resolved from the box at the press
        self._chooser_unpin = False  # the press decided Unpin (every Atomic_ pin was set) for the running step
        self._chooser_check: TaskWorker | None = None
        self._chooser_workers: list[TaskWorker] = []
        self._close_after_chooser = False
        self._close_after_dialog = False  # the import dialog is finishing: close this window after it
        self._close_after_migration = False  # same, for the migration window (D-17)
        self._close_after_commit_changes = False  # same, for the Commit Changes window
        self._close_after_undo = False  # same, for the undo of a commit (the History window)
        # Folder checks of the one-click switches run off the GUI thread; only the newest request may
        # switch (T-15-24). The checks run on daemon threads (widgets/background), never on a QThread: a
        # check blocked on a dead drive is abandoned at exit instead of aborting the process. closeEvent
        # cancels them and never waits. Done ones are dropped at the next request.
        self._root_check_seq = 0
        self._root_checks: list[BackgroundTask] = []
        self._closing = False  # set once the window is going away: a late folder check must not switch
        # Which saved recent folders exist, as last checked off the GUI thread (unknown counts as existing)
        self._recent_exists: dict[str, bool] = {}
        self._recent_check: BackgroundTask | None = None
        # The check of the recent list of the KiCad project box (which projects still exist), run off the GUI thread
        # after a Browse pick, a Generate or an Install Part; a newer one replaces it (_project_list_seq)
        self._project_list_check: BackgroundTask | None = None
        self._project_list_seq = 0
        # The project the box resolves to (line A) and the check that is finding it out off the GUI thread; only the
        # newest answer may show (_project_seq). _ticks_for is the .kicad_pro (normalised) the ticks were last read
        # from or written to, _ticks_pending says a picked project waits for the running scan to end (D-07).
        # _project_text is the box text the shown state was resolved for (Generate Tables follows it, A2)
        self._project = kicad_project.ProjectState(kicad_project.EMPTY)
        self._project_text = ""
        self._project_check: BackgroundTask | None = None
        self._project_seq = 0
        self._ticks_for: str | None = None
        self._ticks_pending = False
        # What the ticks could not hold because it was not there (_tick_listed, 22-REVIEW-UI WR-04): the libraries the lists
        # of _ticks_for named when the ticks were read or written, and the ticked ones that went away since. _pull_brought
        # says that the read of Custom after a Pull has not ended yet
        self._ticks_absent: frozenset[str] = frozenset()
        self._pull_brought = False
        # The KiCad path-variable question after a switch (ROOT-10): armed by a switch (or by a first-run
        # start, switched=True), asked once when that scan has ended
        self._offer_vars_after_scan = switched
        self._offer_from_switch = False
        # The Open Library Collection window and the New Collection window while they are open (window-modal
        # over this one)
        self._choose_dialog: ChooseLibraryFolderDialog | None = None
        self._new_dialog: NewCollectionDialog | None = None
        # Keyboard focus goes to the next step once the first scan of a folder (and the path-variable
        # question after it) is over; later rescans never move focus (ROOT-03 step 7)
        self._focus_after_scan = True
        # The library catalog (Phase 17): the one window, the startup update check (CAT-07) and its answers. The check
        # runs on a daemon thread (widgets/background) with its own cancel event; only the newest one may answer
        # (_catalog_check_seq). The states live in memory only (D-32).
        self._catalog: CatalogDialog | None = None
        self._catalog_states: dict[str, catalog_status.UpdateState] = {}
        self._catalog_cancel = threading.Event()
        self._catalog_check: BackgroundTask | None = None
        self._catalog_check_seq = 0
        self._catalog_check_due = True  # armed by a start and by a folder switch, consumed after that folder's scan
        # The start-time Git check of D-04: once per start, a log line only, never a dialog
        self._git_check: BackgroundTask | None = None
        self._git_check_seq = 0
        # What the Git menu and the Commit Changes (n) button know of Custom (Phase 22, D-03): None until the first
        # answer; a newer read replaces it, an older answer is dropped by the sequence number
        self._git_state: GitState | None = None
        self._git_state_task: BackgroundTask | None = None
        self._git_state_seq = 0
        # Coming back to the app from another program counts again (an edit of Custom made there): armed once a read
        # was asked for, remembers that the app was left, and keeps at most one more read waiting behind a running one
        self._git_state_asked = False
        self._git_state_again = False
        self._app_was_left = False
        # The start-time release check of D-03: once per start, a log line and a Help item, never a dialog
        self._release_check: BackgroundTask | None = None
        self._release_check_seq = 0
        self._newer_release: release_check.Release | None = None
        self._close_after_catalog = False  # the catalog keeps a job running: close this window when it ends
        self._scan_running = False  # set by _set_scan_running
        self._catalog_block_sent = _NOT_SENT  # the reason last given to the catalog window's set_blocked
        # After a finished catalog job (D-18): the one follow-up in progress, its worker, and whether the catalog
        # window keeps its finishing state until the path-variable question ends
        self._catalog_followup: _CatalogFollowup | None = None
        self._catalog_workers: list[CatalogRescanWorker] = []
        self._catalog_finish_after_vars = False
        self._refreshing = False  # the refreshing overlay covers the trees while a catalog change is read again
        # KiCad's add-on folder (D-41): read on a daemon thread after every full scan and shown read-only; only the
        # newest read may answer (_addon_seq)
        self._addon_read: BackgroundTask | None = None
        self._addon_seq = 0
        # The add-on folder's packages, reused between reads and between starts while their folders are unchanged;
        # the kept read lies beside the saved scans
        self._addon_cache = AddonReadCache()
        self._addon_then: list = []  # what waits for the newest read (the end of a KiCad-way catalog job's follow-up)
        # The update check of KiCad's add-on list (D-49): the libraries KiCad installed that have a newer version on
        # the list, by KiCad's name; read on a daemon thread, only the newest check may answer (_addon_check_seq)
        self._addon_check: BackgroundTask | None = None
        self._addon_check_seq = 0
        self._addon_update_names: list[str] = []
        self._saved_tips: dict = {}  # control -> (tooltip, status tip) while the catalog replaces them
        self.setAcceptDrops(True)
        self._build_menu()
        self._name_actions()
        self._build_ui()
        self.statusBar()  # Enable status bar for menu hints

        # Notes from before the window existed come first, in the order they happened
        self._log_issues(self._startup_notes)
        self._log_root()
        # D-26 at the start: a warning line and the amber tag, never a dialog
        mismatch = checkout_mismatch(self._root, config_base=CHECKOUT_CONFIG_BASE)
        if mismatch is not None:
            self._log_issues([Issue(Severity.WARNING, CHECKOUT_MISMATCH, wrong_checkout_warning(mismatch))])

        # Detect KiCad installation, then start scan
        self._detect_kicad()
        # Reuse the saved scan when no library file changed (O-01)
        self._start_scan(reuse_cache=True)
        self._start_git_check()
        self._start_release_check()
        # Back from another program: count again what Custom holds (an edit made there is then seen without a Rescan)
        QGuiApplication.instance().applicationStateChanged.connect(self._on_application_state_changed)
        self._app_state_connected = True

    @contextmanager
    def _busy_cursor(self):
        """A wait cursor over the whole app while the synchronous project check runs; always given back."""
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            yield
        finally:
            QApplication.restoreOverrideCursor()

    def _log_root(self):
        """Log the library folder and where it came from, and a warning when its path is long."""
        sentence = _SOURCE_SENTENCES[self._source]
        self._log.log(f"Library folder: {self._root}" + (f". {sentence}" if sentence else ""), "info")
        path_length = len(str(self._root))
        if path_length > PATH_LENGTH_WARNING:
            self._log.log(
                f"The library folder path is {path_length} characters long. "
                "Long paths can break KiCad and git on Windows.",
                "warning",
            )

    def _name_actions(self):
        """Give every menu item its object name (`_act_commit_changes` is `actCommitChanges`): a picture of a menu finds it by that."""
        for attribute, value in vars(self).items():
            if isinstance(value, QAction) and attribute.startswith("_act_") and not value.objectName():
                value.setObjectName("act" + "".join(word.capitalize() for word in attribute[5:].split("_")))

        def walk(menu):
            for action in menu.actions():
                if action.isSeparator():
                    continue
                if not action.objectName():  # Exit, User Guide, About and the submenus have no attribute: named from their text
                    words = re.sub(r"[^A-Za-z0-9]+", " ", action.text().replace("&", "")).split()
                    action.setObjectName("act" + "".join(word[:1].upper() + word[1:] for word in words))
                submenu = action.menu()
                if submenu is not None and submenu.objectName() != "menuRecentCollections":
                    walk(submenu)

        for bar_action in self.menuBar().actions():
            walk(bar_action.menu())

    def _build_menu(self):
        """The menu bar: File / Libraries / Git / KiCad / Settings / Help (Phase 19, D-01 to D-08; Git is Phase 22).

        Every action is created once and added to the menu it lives in; its tips, shortcut, connection and the
        enabled rules of _refresh_busy_controls and _refresh_library_actions go with the object.
        """
        menubar = self.menuBar()

        file_menu = menubar.addMenu("&File")
        self._file_menu = file_menu
        libraries_menu = menubar.addMenu("&Libraries")
        self._libraries_menu = libraries_menu
        git_menu = menubar.addMenu("&Git")
        self._git_menu = git_menu
        kicad_menu = menubar.addMenu("&KiCad")
        self._kicad_menu = kicad_menu
        settings_menu = menubar.addMenu("&Settings")
        self._settings_menu = settings_menu
        help_menu = menubar.addMenu("&Help")
        self._help_menu = help_menu
        for menu, name in (
            (file_menu, "menuFile"), (libraries_menu, "menuLibraries"), (git_menu, "menuGit"),
            (kicad_menu, "menuKiCad"), (settings_menu, "menuSettings"), (help_menu, "menuHelp"),
        ):
            menu.setObjectName(name)
            menu.setToolTipsVisible(True)
        # Wide enough that Migrate to Atomic Libraries..., Library Catalog... (2 updates) and Pin Atomic Libraries in
        # KiCad... never clip beside their shortcuts; File, KiCad and Help keep Qt's natural width
        libraries_menu.setMinimumWidth(352)
        settings_menu.setMinimumWidth(352)
        git_menu.setMinimumWidth(320)  # Commit Changes...  Ctrl+Shift+C never clips

        # File (D-02): Import Part..., a separator, Exit
        # Kept as attributes: _set_scan_running toggles them while a scan runs
        self._act_import = QAction("&Import Part...", self)
        self._act_import.setShortcut(QKeySequence("Ctrl+I"))
        self._act_import.setToolTip("Import a vendor package (.zip or folder) into Custom/")
        self._act_import.setStatusTip("Import a vendor package (.zip or folder) into Custom/")
        self._act_import.triggered.connect(lambda: self._open_import())
        file_menu.addAction(self._act_import)
        file_menu.addSeparator()

        exit_action = QAction("E&xit", self)
        exit_action.setShortcut(QKeySequence("Ctrl+Q"))
        exit_action.setToolTip("Close the application")
        exit_action.setStatusTip("Close the application")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # Libraries (D-03): Rescan Libraries, Select All, Deselect All, Check Atomic Parts..., Migrate..., the catalog
        self._act_rescan = QAction("&Rescan Libraries", self)
        self._act_rescan.setShortcut(QKeySequence("Ctrl+Shift+R"))
        self._act_rescan.setToolTip("Rescan the repository for symbol and footprint libraries")
        self._act_rescan.setStatusTip("Rescan the repository for symbol and footprint libraries")
        self._act_rescan.triggered.connect(self._on_rescan)
        libraries_menu.addAction(self._act_rescan)

        # No shortcut (D-07; never Ctrl+A, which text widgets use). Enabled and tipped by _refresh_tick_lock together
        # with the two buttons at the Symbols heading, so the menu and the buttons cannot disagree (D-03)
        self._act_select_all = QAction("&Select All", self)
        self._act_select_all.setStatusTip(_SELECT_ALL_TIP)
        self._act_select_all.triggered.connect(self._on_select_all)
        libraries_menu.addAction(self._act_select_all)

        self._act_deselect_all = QAction("&Deselect All", self)
        self._act_deselect_all.setStatusTip(_DESELECT_ALL_TIP)
        self._act_deselect_all.triggered.connect(self._on_deselect_all)
        libraries_menu.addAction(self._act_deselect_all)
        libraries_menu.addSeparator()

        self._act_check_atomic = QAction("Check &Atomic Parts...", self)
        self._act_check_atomic.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self._act_check_atomic.setToolTip(
            "List the atomic rule problems found by the last scan and fix the safe ones"
        )
        self._act_check_atomic.setStatusTip(
            "List the atomic rule problems found by the last scan and fix the safe ones"
        )
        self._act_check_atomic.triggered.connect(lambda: self._open_atomic_check())
        libraries_menu.addAction(self._act_check_atomic)

        self._act_migrate = QAction(MIGRATE_TEXT, self)
        self._act_migrate.setShortcut(QKeySequence("Ctrl+Shift+M"))
        self._act_migrate.setToolTip(_MIGRATE_TOOLTIP)
        self._act_migrate.setStatusTip(_MIGRATE_TOOLTIP)
        self._act_migrate.triggered.connect(self._open_migration)
        libraries_menu.addAction(self._act_migrate)

        # No shortcut (it deletes files, UI-SPEC section 1). Text, state and tip come from one rule list
        # (_refresh_git_controls): the busy rules 4 to 7 and the selection in the Symbols tree; no Git is needed
        self._act_delete_part = QAction(gitstate.DELETE_PART_ITEM_TEXT, self)
        self._act_delete_part.setToolTip(gitstate.SELECT_PART_TIP)
        self._act_delete_part.setStatusTip(gitstate.SELECT_PART_TIP)
        self._act_delete_part.setEnabled(False)
        self._act_delete_part.triggered.connect(lambda: self._open_delete_part())
        libraries_menu.addAction(self._act_delete_part)
        libraries_menu.addSeparator()

        # Always enabled: the window can be opened to browse while a scan runs (its actions wait, D-17)
        self._act_catalog = QAction(CATALOG_TEXT, self)
        self._act_catalog.setShortcut(QKeySequence("Ctrl+Shift+L"))
        self._act_catalog.setToolTip(_CATALOG_TIP)
        self._act_catalog.setStatusTip(_CATALOG_TIP)
        self._act_catalog.triggered.connect(lambda: self._open_catalog())
        libraries_menu.addAction(self._act_catalog)

        # Git (Phase 22): Commit Changes... is its first item; the other Git items are added by the plans that build them
        self._act_commit_changes = QAction("&Commit Changes...", self)
        self._act_commit_changes.setShortcut(QKeySequence("Ctrl+Shift+C"))
        # the tip before the first answer; _refresh_git_controls is the one place that sets the text, state and tips
        self._act_commit_changes.setToolTip(gitstate.NOT_KNOWN_TIP)
        self._act_commit_changes.setStatusTip(gitstate.NOT_KNOWN_TIP)
        self._act_commit_changes.triggered.connect(lambda: self._open_commit_changes())
        git_menu.addAction(self._act_commit_changes)
        git_menu.addSeparator()
        # Check Remote asks the user's own remote what is waiting, only after a press on it (D-08): rules 1 to 3 and 9,
        # no busy rule, no shortcut. Push and Pull (plans 22-15 to 22-17) join it in this block
        self._act_check_remote = QAction(gitstate.CHECK_REMOTE_ITEM_TEXT, self)
        self._act_check_remote.setToolTip(gitstate.CHECK_REMOTE_TIP.format(host="the remote"))
        self._act_check_remote.setStatusTip(gitstate.CHECK_REMOTE_TIP.format(host="the remote"))
        self._act_check_remote.triggered.connect(lambda: self._open_check_remote())
        git_menu.addAction(self._act_check_remote)
        # Push sends the commits of Custom's current branch to the remote, only after a press on it (D-08): rules 1 to 3, 9
        # to 11, no busy rule, no shortcut; its text and tip follow the last Check Remote (_refresh_git_controls)
        self._act_push = QAction(gitstate.PUSH_ITEM_TEXT, self)
        self._act_push.setToolTip(gitstate.PUSH_TIP.format(host="the remote"))
        self._act_push.setStatusTip(gitstate.PUSH_TIP.format(host="the remote"))
        self._act_push.triggered.connect(lambda: self._open_push())
        git_menu.addAction(self._act_push)
        # Pull brings the remote's commits into Custom when only the remote has news, only after a press on it (D-08); it
        # writes files of Custom, so it follows the busy rules 4 to 7 as Commit Changes does (plans 22-16 and 22-17)
        self._act_pull = QAction(gitstate.PULL_ITEM_TEXT, self)
        self._act_pull.setToolTip(gitstate.PULL_TIP.format(host="the remote"))
        self._act_pull.setStatusTip(gitstate.PULL_TIP.format(host="the remote"))
        self._act_pull.triggered.connect(lambda: self._open_pull())
        git_menu.addAction(self._act_pull)
        # Remote... links Custom to a copy on GitHub: local and instant, rules 1 to 3 only, no busy rule, no shortcut
        self._act_remote = QAction(gitstate.REMOTE_ITEM_TEXT, self)
        self._act_remote.setToolTip(gitstate.REMOTE_NONE_TIP)
        self._act_remote.setStatusTip(gitstate.REMOTE_NONE_TIP)
        self._act_remote.triggered.connect(lambda: self._open_remote())
        git_menu.addAction(self._act_remote)
        git_menu.addSeparator()
        # History reads the commits of Custom and writes nothing: rules 1 to 3 only, no busy rule, no shortcut
        self._act_history = QAction(gitstate.HISTORY_ITEM_TEXT, self)
        self._act_history.setToolTip(gitstate.HISTORY_TIP)
        self._act_history.setStatusTip(gitstate.HISTORY_TIP)
        self._act_history.triggered.connect(lambda: self._open_history())
        git_menu.addAction(self._act_history)
        # Git Name and Email follows rules 1 to 3 only (it reads and writes settings, never files of Custom); no shortcut
        self._act_git_identity = QAction(gitstate.IDENTITY_ITEM_TEXT, self)
        self._act_git_identity.setToolTip(gitstate.IDENTITY_TIP)
        self._act_git_identity.setStatusTip(gitstate.IDENTITY_TIP)
        self._act_git_identity.triggered.connect(lambda: self._open_git_identity())
        git_menu.addAction(self._act_git_identity)
        # Opening the menu refreshes the items from the answer already kept: no Git process, no network call
        git_menu.aboutToShow.connect(self._refresh_git_controls)

        # KiCad (D-04): Generate Tables, Restore Backup...
        self._act_generate = QAction("&Generate Tables", self)
        self._act_generate.setShortcut(QKeySequence("Ctrl+G"))
        self._act_generate.setToolTip(_GENERATE_TIP)
        self._act_generate.setStatusTip(_GENERATE_TIP)
        self._act_generate.triggered.connect(lambda: self._on_generate())
        kicad_menu.addAction(self._act_generate)

        self._act_restore = QAction("&Restore Backup...", self)
        self._act_restore.setShortcut(QKeySequence("Ctrl+R"))
        self._act_restore.setToolTip("Restore a previous sym-lib-table / fp-lib-table backup pair")
        self._act_restore.setStatusTip("Restore a previous sym-lib-table / fp-lib-table backup pair")
        self._act_restore.triggered.connect(self._on_restore_backup)
        kicad_menu.addAction(self._act_restore)

        # Settings (D-05): the Library Folder submenu, a separator, then the three KiCad items
        settings_menu.addMenu(self._build_library_folder_menu())
        settings_menu.addSeparator()

        self._act_set_kicad_path = QAction("Set KiCad &Footprint Path...", self)
        self._act_set_kicad_path.setShortcut(QKeySequence("Ctrl+K"))
        self._act_set_kicad_path.setToolTip("Set KiCad default footprint library folder for cross-referencing")
        self._act_set_kicad_path.setStatusTip("Set KiCad default footprint library folder for cross-referencing")
        self._act_set_kicad_path.triggered.connect(self._on_set_kicad_path)
        settings_menu.addAction(self._act_set_kicad_path)

        # No shortcut (D-07). Enabled from _library_actions_busy like Open Library Collection... (D-05, D-10)
        self._act_path_vars = QAction("KiCad Path &Variables...", self)
        self._act_path_vars.setToolTip(_PATH_VARS_TIP)
        self._act_path_vars.setStatusTip(_PATH_VARS_TIP)
        self._act_path_vars.triggered.connect(lambda: self._on_path_vars_requested())
        settings_menu.addAction(self._act_path_vars)

        self._act_setup_chooser = QAction(SETUP_CHOOSER_TEXT, self)
        self._act_setup_chooser.setShortcut(QKeySequence("Ctrl+Shift+K"))
        pin_tip = (
            "Pin the Atomic_ libraries at the top of KiCad's library lists and show the "
            "MPN and Manufacturer columns when you place a symbol"
        )
        self._act_setup_chooser.setToolTip(pin_tip)
        self._act_setup_chooser.setStatusTip(pin_tip)
        # Checkable (D-12): ticked when every Atomic_ library of the picked project is pinned, and a click on
        # the ticked item unpins them. The press decides from a fresh read (_on_pin_item)
        self._act_setup_chooser.setCheckable(True)
        self._act_setup_chooser.triggered.connect(self._on_pin_item)
        settings_menu.addAction(self._act_setup_chooser)

        # The Library Folder submenu and the Settings menu refresh the library folder actions when they open
        settings_menu.aboutToShow.connect(self._refresh_library_actions)
        settings_menu.aboutToShow.connect(self._refresh_pin_tick)
        # Last, once every action _refresh_library_actions sets exists
        self._rebuild_recent_menu()

        help_action = QAction("&User Guide", self)
        help_action.setShortcut(QKeySequence("F1"))
        help_action.setToolTip(f"How to use the {APP_TITLE}")
        help_action.setStatusTip(f"How to use the {APP_TITLE}")
        help_action.triggered.connect(self._on_help)
        help_menu.addAction(help_action)

        # D-03: exists from the start, so the layout and the mnemonics list it; shown only once a newer release is found
        self._act_download_version = QAction("Download &Version...", self)
        tip = f"Open the GitHub page of the newer version of {APP_TITLE} in your browser"
        self._act_download_version.setToolTip(tip)
        self._act_download_version.setStatusTip(tip)
        self._act_download_version.setVisible(False)
        self._act_download_version.triggered.connect(self._on_download_version)
        help_menu.addAction(self._act_download_version)

        help_menu.addSeparator()

        about_action = QAction("&About", self)
        about_action.setToolTip(f"About {APP_TITLE}")
        about_action.setStatusTip(f"About {APP_TITLE}")
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)

    def _build_library_folder_menu(self) -> QMenu:
        """Settings > Library Folder: Open, New, Use KiCad's Folder, Recent, a separator, Show (D-05)."""
        self._library_folder_menu = QMenu("&Library Folder", self)
        self._library_folder_menu.setObjectName("menuLibraryFolder")
        self._library_folder_menu.setToolTipsVisible(True)
        folder_action = self._library_folder_menu.menuAction()
        folder_action.setToolTip(_LIBRARY_FOLDER_TIP)
        folder_action.setStatusTip(_LIBRARY_FOLDER_TIP)

        # No shortcuts: the CLAUDE.md shortcut table stays as it is. The tips are set by
        # _refresh_library_actions, which knows the folders.
        self._act_choose_folder = QAction(OPEN_COLLECTION_TEXT, self)
        self._act_choose_folder.setToolTip(_OPEN_TIP)
        self._act_choose_folder.setStatusTip(_OPEN_TIP)
        self._act_choose_folder.triggered.connect(self._open_choose_folder)
        self._library_folder_menu.addAction(self._act_choose_folder)

        self._act_new_collection = QAction(NEW_COLLECTION_TEXT, self)
        self._act_new_collection.setToolTip(_NEW_TIP)
        self._act_new_collection.setStatusTip(_NEW_TIP)
        self._act_new_collection.triggered.connect(self._open_new_collection)
        self._library_folder_menu.addAction(self._act_new_collection)

        self._act_use_kicad = QAction(USE_KICAD_FOLDER_TEXT, self)
        self._act_use_kicad.triggered.connect(self._on_use_kicad_folder)
        self._library_folder_menu.addAction(self._act_use_kicad)

        self._recent_menu = QMenu(RECENT_COLLECTIONS_TEXT, self)
        self._recent_menu.setObjectName("menuRecentCollections")
        self._recent_menu.setToolTipsVisible(True)
        self._library_folder_menu.addMenu(self._recent_menu)
        recent_action = self._recent_menu.menuAction()
        recent_action.setToolTip(_RECENT_TIP)
        recent_action.setStatusTip(_RECENT_TIP)
        self._library_folder_menu.addSeparator()

        # Read-only, so _set_scan_running leaves it enabled
        self._act_open_folder = QAction(SHOW_FOLDER_TEXT, self)
        self._act_open_folder.triggered.connect(self._open_library_folder)
        self._library_folder_menu.addAction(self._act_open_folder)
        # Rebuilt from the saved settings every time Library Folder opens, so a folder another window added,
        # or one deleted since, appears or disappears without a restart (ROOT-11)
        self._library_folder_menu.aboutToShow.connect(self._rebuild_recent_menu)
        self._library_folder_menu.aboutToShow.connect(self._refresh_library_actions)
        return self._library_folder_menu

    def _recent_folders(self) -> list[str]:
        """The saved recent folders not known to be gone, newest first, at most _RECENT_LIMIT; the saved list is not touched.

        No disk access here: existence is checked on a worker (_refresh_recent_existence) because a
        folder on a disconnected drive would freeze the window every time Library Folder opens.
        """
        found = self._recent_exists
        return [entry for entry in load_library_recent() if found.get(entry, True)][:_RECENT_LIMIT]

    def _refresh_recent_existence(self):
        """Check off the GUI thread which saved recent folders still exist; one check at a time."""
        running = self._recent_check
        if self._closing or (running is not None and not running.is_done()):
            return
        entries = list(load_library_recent())
        if not entries:
            return

        def work():
            # Looked up at call time so tests can replace it
            return {entry: _recent_folder_exists(entry) for entry in entries}

        self._root_checks = [t for t in self._root_checks if not t.is_done()]
        # On failure the menu keeps its last known list
        task = run_in_background(work, self._on_recent_existence, lambda _text: None, name="recent-folder-check")
        self._root_checks.append(task)
        self._recent_check = task

    def _on_recent_existence(self, found: dict):
        if self._closing:
            return
        before = self._recent_folders()
        self._recent_exists.update(found)
        if self._recent_folders() != before:
            self._rebuild_recent_menu(check=False)

    def _rebuild_recent_menu(self, check: bool = True):
        self._recent_menu.clear()
        for number, entry in enumerate(self._recent_folders(), start=1):
            shown = _elide_middle(entry, _RECENT_TEXT_CHARS).replace("&", "&&")
            text = f"&{number} {shown}" if number < 10 else f"{number} {shown}"
            action = QAction(text, self._recent_menu)
            action.setData(entry)
            action.setToolTip(entry)
            action.setStatusTip(entry)
            action.setCheckable(True)
            action.setChecked(same_spelling(entry, self._root))
            action.triggered.connect(lambda _checked=False, folder=entry: self._on_recent_chosen(folder))
            self._recent_menu.addAction(action)
        self._refresh_library_actions()
        if check:
            self._refresh_recent_existence()

    def _on_recent_chosen(self, folder: str):
        if same_spelling(folder, self._root):
            self.statusBar().showMessage(_SAME_FOLDER_TEXT, 3000)
            # A checkable action flips itself on a click; the current folder stays checked
            self._rebuild_recent_menu()
            return
        self._request_switch(Path(folder), Source.CHOSEN)

    def _refresh_library_actions(self, running: bool | None = None):
        """Enable the library folder actions: the Recent submenu needs an entry and no running scan.

        running is passed by _set_scan_running, which runs before the worker is set or cleared.
        """
        busy = self._library_actions_busy(running)
        self._act_new_collection.setEnabled(not busy)
        self._act_choose_folder.setEnabled(not busy)
        # The dialog must not open while the folder or the catalog's variables can change under it;
        # _library_actions_busy already counts the path-variable step itself
        self._act_path_vars.setEnabled(not busy)
        self._recent_menu.menuAction().setEnabled(bool(self._recent_menu.actions()) and not busy)

        configured = configured_library_folder(config_base=CHECKOUT_CONFIG_BASE)
        try:
            kicad_is_current = configured is not None and same_spelling(configured, self._root)
        except (OSError, ValueError):
            kicad_is_current = False
        if configured is None:
            enabled, tip = False, _KICAD_FOLDER_UNSET_TIP
        elif kicad_is_current:
            enabled, tip = False, _KICAD_FOLDER_CURRENT_TIP
        else:
            enabled, tip = not busy, f"Switch to the library folder KiCad reads: {configured}"
        self._act_use_kicad.setEnabled(enabled)
        self._act_use_kicad.setToolTip(tip)
        self._act_use_kicad.setStatusTip(tip)

        where = "Explorer" if sys.platform == "win32" else "the file manager"
        open_tip = f"Open {self._root} in {where}"
        self._act_open_folder.setToolTip(open_tip)
        self._act_open_folder.setStatusTip(open_tip)
        # The import, migration and Commit Changes windows open and close through here: the Git item follows them
        self._refresh_git_controls()

    def _on_use_kicad_folder(self):
        """Settings > Library Folder > Use KiCad's Folder: switch to the folder KICAD_LIB_GITHUB names (no path-variable offer)."""
        configured = configured_library_folder(config_base=CHECKOUT_CONFIG_BASE)
        if configured is None:
            self._refresh_library_actions()
            return
        self._request_switch(Path(configured), Source.KICAD)

    def _open_library_folder(self):
        """Settings > Library Folder > Show Library Folder in Explorer: hand the existing folder to the desktop, nothing else."""
        if not self._root.is_dir():
            text = f"Cannot open {self._root}: the folder no longer exists. Choose another library folder."
            self._log.log(text, "error")
            self._notify(_FOLDER_TITLE, [text], "error")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._root))):
            text = (
                f"Could not open {self._root} in Explorer. "
                "Check that a file manager is installed, then try again."
            )
            self._log.log(text, "warning")
            self._notify(_FOLDER_TITLE, [text], "warning")

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # The Library collection box (A1, A7): the folder this window works on, where it came from and the
        # wrong-checkout notice (D-26); it holds no button, so with no sentence and no warning it is the folder line
        self._collection_box = QGroupBox("Library collection")
        collection_layout = QVBoxLayout(self._collection_box)
        collection_layout.setSpacing(SP_XS)
        self._root_path = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self._root_path.setFont(QFont(MONO_FAMILY, MONO_PT))
        self._root_path.setAccessibleName("Library folder")
        collection_layout.addWidget(self._root_path)
        self._root_source = QLabel()
        self._root_source.setTextFormat(Qt.TextFormat.PlainText)
        self._root_source.setWordWrap(True)
        self._root_source.setStyleSheet(f"color: {MUTED};")
        collection_layout.addWidget(self._root_source)
        self._root_tag = QLabel()
        self._root_tag.setTextFormat(Qt.TextFormat.PlainText)
        self._root_tag.setWordWrap(True)
        collection_layout.addWidget(self._root_tag)
        self._show_root()

        # D-26: the wrong-checkout notice, hidden until _check_checkout finds a mismatch
        self._checkout_banner = QFrame()
        self._checkout_banner.setObjectName("checkoutBanner")
        self._checkout_banner.setStyleSheet(
            f"QFrame#checkoutBanner {{ background-color: {AMBER_TINT}; border-left: 2px solid {AMBER}; }}"
        )
        checkout_layout = QHBoxLayout(self._checkout_banner)
        checkout_layout.setContentsMargins(SP_MD, SP_SM, SP_SM, SP_SM)
        checkout_layout.setSpacing(SP_SM)
        self._checkout_label = QLabel()
        self._checkout_label.setTextFormat(Qt.TextFormat.PlainText)
        self._checkout_label.setWordWrap(True)
        checkout_layout.addWidget(self._checkout_label, stretch=1)
        checkout_dismiss = QToolButton()
        checkout_dismiss.setText("✕")
        checkout_dismiss.setAccessibleName("Dismiss checkout warning")
        checkout_dismiss.setToolTip("Dismiss")
        checkout_dismiss.setAutoRaise(True)
        checkout_dismiss.clicked.connect(self._checkout_banner.hide)
        checkout_layout.addWidget(checkout_dismiss, alignment=Qt.AlignmentFlag.AlignTop)
        self._checkout_banner.hide()
        collection_layout.addWidget(self._checkout_banner)
        layout.addWidget(self._collection_box)

        # The KiCad project box (A1): the project box with Browse... and Generate Tables beside it, line A right under
        # it and line B
        self._project_box = QGroupBox("KiCad project")
        project_layout = QVBoxLayout(self._project_box)
        project_layout.setSpacing(SP_XS)
        toolbar = QHBoxLayout()
        self._dest_combo = QComboBox()
        self._dest_combo.setEditable(True)
        self._dest_combo.setMinimumWidth(300)
        # A long "Name (folder)" item never widens the toolbar
        self._dest_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._dest_combo.setMinimumContentsLength(30)
        self._dest_combo.setAccessibleName("KiCad project")
        self._dest_combo.setToolTip(
            "The KiCad project the library lists are written into. Press Browse... or paste the project's folder."
        )
        self._dest_combo.lineEdit().setPlaceholderText(_PICK_PROJECT_TEXT)
        self._populate_dest_combo()
        # Not currentTextChanged: that fires on every keystroke of a typed path
        self._dest_combo.textActivated.connect(self._on_dest_changed)
        self._dest_combo.lineEdit().editingFinished.connect(self._keep_typed_destination)
        self._dest_combo.lineEdit().editingFinished.connect(self._on_dest_changed)
        toolbar.addWidget(self._dest_combo, stretch=1)

        self._browse_btn = QPushButton("Browse...")
        self._browse_btn.setToolTip("Pick the KiCad project the library lists go into")
        self._browse_btn.setAccessibleName("Browse for a KiCad project")
        self._browse_btn.clicked.connect(self._on_browse_dest)
        toolbar.addWidget(self._browse_btn)

        self._generate_btn = QPushButton("Generate Tables")
        self._generate_btn.setStyleSheet(PRIMARY_BUTTON_QSS)
        self._generate_btn.clicked.connect(lambda: self._on_generate())
        toolbar.addWidget(self._generate_btn)
        # Generate waits for a project; typing a folder enables it again (no disk access, no log per keystroke)
        self._dest_combo.currentTextChanged.connect(self._refresh_generate_controls)
        self._refresh_generate_controls()

        project_layout.addLayout(toolbar)

        # Line A says which folder the project is in or what is wrong with the box, line B says that the library lists
        # are written into the project (TBL-04, TBL-06). Line A keeps its height when its labels are hidden, so the
        # trees below never move.
        self._project_row = QWidget()
        project_row = QHBoxLayout(self._project_row)
        project_row.setContentsMargins(0, 0, 0, 0)
        project_row.setSpacing(SP_SM)
        mono = QFont(MONO_FAMILY, MONO_PT)
        self._project_folder = ElidedLabel(mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self._project_folder.setFont(mono)
        project_row.addWidget(self._project_folder, stretch=1)
        self._project_state = ElidedLabel(full_tooltip=True)
        project_row.addWidget(self._project_state, stretch=1)
        self._project_row.setFixedHeight(max(self.fontMetrics().height(), QFontMetrics(mono).height()) + 4)
        project_layout.addWidget(self._project_row)
        self._model_line = QLabel(_MODEL_LINE_TEXT)
        self._model_line.setTextFormat(Qt.TextFormat.PlainText)
        self._model_line.setStyleSheet(f"color: {MUTED};")
        self._model_line.setToolTip(_MODEL_LINE_TIP)
        project_layout.addWidget(self._model_line)
        layout.addWidget(self._project_box)
        self._show_project(self._project)

        # The action bar (A11, A14): one slim row between the KiCad project box and the trees, always shown (also above
        # the empty page): the green Import Part button with Rescan right after it at the same height, then empty
        # space. The action is the one source of Import Part's state; the bar button only mirrors it.
        # Two Import Part actions exist on purpose: the File menu's _act_import (menu text, Ctrl+I, the long tooltip
        # and status tip) and this one (the short tooltip and no status tip, which the bar button mirrors) carry
        # different tips. _refresh_busy_controls gates both from its one list, so they never disagree.
        self._import_part_action = QAction("Import Part...", self)
        self._import_part_action.setToolTip("Import a vendor package (Ctrl+I)")
        self._import_part_action.triggered.connect(lambda: self._open_import())
        self._import_bar_button = QPushButton(_IMPORT_BAR_TEXT)
        self._import_bar_button.setStyleSheet(ACCENT_BUTTON_QSS)
        self._import_bar_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._import_bar_button.clicked.connect(lambda: self._import_part_action.trigger())
        self._import_part_action.changed.connect(self._sync_import_bar_button)
        self._sync_import_bar_button()
        self._rescan_btn = QPushButton("Rescan")
        self._rescan_btn.setToolTip("Rescan repository for libraries (Ctrl+Shift+R)")
        self._rescan_btn.clicked.connect(self._on_rescan)
        # Rescan as tall as the green button (A14); no style sheet, so its look stays the native one
        self._rescan_btn.setMinimumHeight(self._import_bar_button.sizeHint().height())
        # Commit Changes (n) (Phase 22, D-03): a plain button right after Rescan that reminds of every part not
        # committed. Hidden until a read of Custom found something waiting; the stretch absorbs it, so the two
        # buttons to its left never move. It opens the window of the Git menu item and is gated with that item.
        self._commit_changes_btn = QPushButton(gitstate.BUTTON_TEXT)
        self._commit_changes_btn.setObjectName("commitChangesButton")
        self._commit_changes_btn.setAccessibleName(gitstate.BUTTON_TEXT)
        self._commit_changes_btn.setMinimumHeight(self._import_bar_button.sizeHint().height())
        self._commit_changes_btn.clicked.connect(lambda: self._open_commit_changes())
        self._commit_changes_btn.hide()
        self._action_bar = QWidget()
        action_bar_layout = QHBoxLayout(self._action_bar)
        action_bar_layout.setContentsMargins(0, 0, 0, 0)
        action_bar_layout.setSpacing(SP_SM)  # 8 px between the buttons (UI-SPEC section 2), not the style's 6
        action_bar_layout.addWidget(self._import_bar_button)
        action_bar_layout.addWidget(self._rescan_btn)
        action_bar_layout.addWidget(self._commit_changes_btn)
        action_bar_layout.addStretch(1)
        layout.addWidget(self._action_bar)

        # Library tree, with Select All and Deselect All beside the Symbols heading (A11)
        self._tree = LibraryTableWidget()
        self._select_all_btn = QPushButton("Select All")
        self._select_all_btn.clicked.connect(self._on_select_all)
        self._tree.add_symbols_heading_widget(self._select_all_btn)
        self._deselect_all_btn = QPushButton("Deselect All")
        self._deselect_all_btn.clicked.connect(self._on_deselect_all)
        self._tree.add_symbols_heading_widget(self._deselect_all_btn)
        self._tree.symbol_activated.connect(self._on_symbol_activated)
        self._tree.library_rescan_requested.connect(self._on_library_rescan_requested)
        self._tree.delete_part_requested.connect(self._on_delete_part_requested)
        self._tree.part_selection_changed.connect(self._refresh_delete_part_action)

        # Page 0 holds the two trees; page 1 says what to do next in a collection without libraries
        self._empty_page = QWidget()
        empty_layout = QVBoxLayout(self._empty_page)
        empty_layout.addStretch(1)
        self._empty_heading = QLabel(_EMPTY_HEADING)
        heading_font = self._empty_heading.font()
        heading_font.setPointSize(HEADING_PT)
        heading_font.setBold(True)
        self._empty_heading.setFont(heading_font)
        self._empty_heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self._empty_heading)
        self._empty_body = QLabel()
        self._empty_body.setTextFormat(Qt.TextFormat.PlainText)
        self._empty_body.setWordWrap(True)
        # Ignored: a long folder path with no break point must never widen the window (the row elides it)
        self._empty_body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._empty_body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_body.setStyleSheet(f"color: {MUTED};")
        empty_layout.addWidget(self._empty_body)
        empty_layout.addStretch(1)
        list_area = QWidget()
        self._list_stack = QStackedLayout(list_area)
        self._list_stack.setContentsMargins(0, 0, 0, 0)
        self._list_stack.addWidget(self._tree)
        self._list_stack.addWidget(self._empty_page)
        self._refresh_overlay = RefreshOverlay(list_area)
        layout.addWidget(list_area, stretch=1)

        # Log panel
        self._log = LogPanel()
        layout.addWidget(self._log)

        # The trees exist now: the box may start empty, so the tick lock applies at once (A8)
        self._refresh_generate_controls()

    def _show_root(self):
        """Show the library folder in the title and the Library folder row."""
        self.setWindowTitle(f"{_folder_name(self._root)} - {APP_TITLE}")
        self._root_path.set_full_text(str(self._root))
        self._refresh_root_tag()

    def _refresh_root_tag(self):
        """The source sentence, and the amber line when KICAD_LIB_GITHUB names another folder (D-26).

        Nothing is added when the variable is unset or KiCad's config cannot be read.
        """
        sentence = _SOURCE_SENTENCES[self._source]
        self._root_source.setText(sentence)
        self._root_source.setVisible(bool(sentence))
        mismatch = checkout_mismatch(self._root, config_base=CHECKOUT_CONFIG_BASE)
        if mismatch is None:
            self._root_tag.setText("")
            self._root_tag.setToolTip("")
            self._root_tag.hide()
        else:
            self._root_tag.setText(_MISMATCH_TAG)
            self._root_tag.setStyleSheet(f"color: {AMBER};")
            self._root_tag.setToolTip(f"KiCad reads {mismatch.kicad_folder}.")
            self._root_tag.show()

    def _library_actions_busy(self, running: bool | None = None) -> bool:
        """True while the library folder actions must be disabled (the states of _switch_refusal).

        running is passed by _set_scan_running, which runs before the worker is set or cleared.
        """
        if running is None:
            return self._switch_refusal() is not None
        return running or self._switch_refusal(ignore_scan=True) is not None

    def _switch_refusal(self, ignore_scan: bool = False) -> str | None:
        """Why the library folder cannot change right now (UI-SPEC "Busy refusals"), or None."""
        if self._delete_phase is not None:
            return _BUSY_DELETE
        reading = self._reading()
        if reading == "scan" and not ignore_scan:
            return _BUSY_SCAN
        if self._import_dialog is not None or self._pending_post_install is not None:
            return _BUSY_IMPORT
        if self._migration_dialog is not None or self._pending_migration:
            return _BUSY_MIGRATION
        if self._path_var_busy or self._chooser_busy:
            return _BUSY_KICAD
        if self._atomic_dialog is not None:
            return _BUSY_ATOMIC
        # An idle catalog window never blocks a switch (D-16)
        catalog = self._catalog
        if reading == "catalog":
            return _BUSY_CATALOG
        if catalog is not None:
            if catalog.is_job_running() or catalog.is_finishing():
                return _BUSY_CATALOG
            if catalog.holds_download():
                return _BUSY_CATALOG_DOWNLOAD
        # The windows that work on Custom of the folder they were opened for: they cover the menus, but a folder check that
        # was started before can answer while one is open (22-REVIEW-UI WR-01)
        sync = self._sync_dialog
        if sync is not None:
            name = STEP_NAMES[sync.action]
            return _BUSY_STEP.format(step=name) if sync.is_running() else _BUSY_WINDOW.format(window=name)
        for dialog, name in (
            (self._commit_changes_dialog, "Commit Changes"), (self._deleted_dialog, "Part Deleted"),
            (self._remote_dialog, "Remote"), (self._git_identity_dialog, "Git Name and Email"),
            (self._history_dialog, "History"),
        ):
            if dialog is not None:
                return _BUSY_WINDOW.format(window=name)
        return None

    def _refuse_switch(self, text: str):
        self._log.log(text, "warning")
        self.statusBar().showMessage(text, 5000)
        self._notify(_FOLDER_TITLE, [text], "warning")

    def _request_switch(self, path: Path, source: Source):
        """Switch to a folder after checking it off the GUI thread (Recent, Use KiCad's Folder).

        A refusal or a failed check changes nothing. Every request bumps a counter and only the
        newest request's result can switch, so a slow check never overrides a later choice.
        """
        if self._closing:
            return
        self._root_check_seq += 1
        seq = self._root_check_seq
        refusal = self._switch_refusal()
        if refusal is not None:
            self._refuse_switch(refusal)
            return
        # Spelling only: the worker's check_folder decides the same-folder case by the real path
        if same_spelling(path, self._root):
            self.statusBar().showMessage(_SAME_FOLDER_TEXT, 3000)
            return
        current = self._root
        self._root_checks = [t for t in self._root_checks if not t.is_done()]
        # check_folder is looked up at call time so tests can replace the module attribute
        task = run_in_background(
            lambda: check_folder(path, current=current),
            lambda check: self._on_root_checked(seq, path, source, check),
            self._on_root_check_failed,
        )
        self._root_checks.append(task)

    def _on_root_check_failed(self, text: str):
        line = f"Library folder step failed: {text}"
        self._log.log(line, "error")
        self._notify(_FOLDER_TITLE, [line], "error")

    def _on_root_checked(self, seq: int, path: Path, source: Source, check):
        if seq != self._root_check_seq or self._closing:
            return
        if check.state == "current":
            self.statusBar().showMessage(_SAME_FOLDER_TEXT, 3000)
        elif check.usable:
            self._switch_root(path, source)
        else:
            text = f"Not using {path}: {check.reason}"
            self._log.log(text, "error")
            self.statusBar().showMessage(text, 5000)
            self._notify(_FOLDER_TITLE, [text], "error")

    def _switch_root(self, path: Path, source: Source) -> bool:
        """Make path the library folder and rescan it in full; False when the window is busy (nothing changes).

        The folder must have passed check_folder already. Nothing is deleted: the previous folder's
        files, its saved scan and its recent-list entry all stay.
        """
        refusal = self._switch_refusal()
        if refusal is not None:
            self._refuse_switch(refusal)
            return False
        path = absolute_folder(path)
        # The KiCad project box and its recent list are untouched by a switch (D-06): the project is not the
        # library folder, and the scan's start-up read below reads the current project's lists.
        if source is Source.KICAD:
            # The next start resolves to KiCad's folder again
            clear_library_root()
        else:
            save_library_root(path)
            add_library_recent(path)
            self._recent_exists[str(path)] = True
        self._root = path
        self._source = source
        self._show_root()
        self._rebuild_recent_menu()
        self._checkout_banner.hide()
        # Blank trees and no selection: the new folder starts as the app did, with the libraries
        # of the project's library lists pre-selected by its first scan (D-05)
        self._populate_tree(ScanResult())
        self._show_list_page(None)
        self._scan_result = None
        # The ticks of the old folder's scan are gone, so no project is the source of any tick now (IN-02)
        self._ticks_for = None
        self._ticks_absent = frozenset()
        self._ticks_pending = False
        self._reset_catalog_for_switch()
        self._forget_git_state()  # the count belongs to the old folder; the scan below reads the new one at its end
        self._startup_pending = True
        self._focus_after_scan = True
        self._offer_vars_after_scan = source is not Source.KICAD
        self._log_root()
        self._start_scan()
        return True

    def _open_choose_folder(self):
        """Settings > Library Folder > Open Library Collection...: open the Open window over this one."""
        refusal = self._switch_refusal()
        if refusal is not None:
            self._refuse_switch(refusal)
            return
        if self._choose_dialog is not None:
            self._choose_dialog.raise_()
            self._choose_dialog.activateWindow()
            return
        # Looked up through the module so tests can replace the class
        dialog = ChooseLibraryFolderDialog(self._root, origin="main", parent=self)
        dialog.finished.connect(self._on_choose_folder_finished)
        self._choose_dialog = dialog
        # open(), not exec(): window-modal, and the GUI thread stays free for the folder checks
        dialog.open()

    def _open_new_collection(self):
        """Settings > Library Folder > New Library Collection...: open the New Collection window directly over this one."""
        refusal = self._switch_refusal()
        if refusal is not None:
            self._refuse_switch(refusal)
            return
        if self._new_dialog is not None:
            self._new_dialog.raise_()
            self._new_dialog.activateWindow()
            return
        # Looked up through the module so tests can replace the class
        dialog = NewCollectionDialog(origin="main", parent=self)
        dialog.finished.connect(self._on_new_collection_finished)
        self._new_dialog = dialog
        # open(), not exec(): window-modal, and the GUI thread stays free while it checks
        dialog.open()

    def _on_new_collection_finished(self, result: int):
        dialog, self._new_dialog = self._new_dialog, None
        if dialog is None:
            return
        folder = dialog.created_folder()
        dialog.deleteLater()
        if not result or folder is None:
            return
        self._log.log(f"Created a new collection in {folder}", "success")
        # The same re-checked switch as the Open window's created folder (T-15-29)
        self._request_switch(Path(folder), Source.CHOSEN)

    def _on_choose_folder_finished(self, result: int):
        dialog, self._choose_dialog = self._choose_dialog, None
        if dialog is None:
            return
        folder, created = dialog.chosen_folder(), dialog.created()
        dialog.deleteLater()
        if not result or folder is None:
            return
        if created:
            self._log.log(f"Created a new collection in {folder}", "success")
        # Re-checked off the GUI thread before anything changes (T-15-29)
        self._request_switch(Path(folder), Source.CHOSEN)

    def _show_list_page(self, result: ScanResult | None):
        """The empty-collection message after a completed scan that found no library holding a part, else the two trees."""
        empty = result is not None and result.holds_nothing
        if empty:
            self._empty_body.setText(_EMPTY_BODY.format(own=OWN_DIR, root=self._root))
        self._list_stack.setCurrentWidget(self._empty_page if empty else self._tree)

    def _apply_focus(self):
        """Focus the next step: the Symbols tree when a library holds a part, else the bar's Import Part button."""
        result = self._scan_result
        if result is not None and not result.holds_nothing:
            self._tree.focus_symbols()
        else:
            self._import_bar_button.setFocus()

    def _sync_import_bar_button(self):
        """The bar button shows the one action's state: enabled, tooltip and status tip (A11)."""
        action = self._import_part_action
        self._import_bar_button.setEnabled(action.isEnabled())
        self._import_bar_button.setToolTip(action.toolTip())
        self._import_bar_button.setStatusTip(action.statusTip())

    def _populate_dest_combo(self):
        """Fill the box at construction; the project it then shows is already resolved, so line A has no wait."""
        states = self._set_dest_items(load_dest_history())
        self._project = states[0] if states else kicad_project.ProjectState(kicad_project.EMPTY)
        self._project_text = self._dest_text()
        self._refresh_generate_controls()

    def _set_dest_items(self, history: list[str]) -> list[kicad_project.ProjectState]:
        """Refill the KiCad project box with the newest remembered project current; no project means an empty box.

        Returns the projects now in the box, newest first.

        Display only. An entry is a .kicad_pro path (a folder from an older version is read through the folder
        rules); the box shows one item per remembered project, "Name (folder)", with the project file as its data
        and the folder as its tooltip. Entries that are not projects (blank, gone, KiCad's global settings folder,
        no project or several) are dropped silently, and the library folder is never put in (D-06). The saved
        history itself is never rewritten.
        """
        states = kicad_project.remembered_projects(history, self._global_folders())
        self._fill_dest_items(states)
        return states

    def _fill_dest_items(self, states: list[kicad_project.ProjectState]):
        """Fill the KiCad project box from project states, the first one current; no disk access.

        An item reads the project's name (or "Name (parent folder name)" when two share a name, see
        kicad_project.box_labels), its data is the project's .kicad_pro path and its tooltip the folder. No state
        means an empty box.
        """
        combo = self._dest_combo
        combo.blockSignals(True)
        combo.clear()
        labels = kicad_project.box_labels([state.file for state in states])
        for state, label in zip(states, labels):
            combo.addItem(label, str(state.file))
            combo.setItemData(combo.count() - 1, str(state.folder), Qt.ItemDataRole.ToolTipRole)
        combo.setCurrentIndex(0 if combo.count() else -1)
        if not combo.count():
            combo.setEditText("")
        combo.blockSignals(False)
        self._refresh_generate_controls()

    def _remember_project(self, state: kicad_project.ProjectState):
        """Put a written or picked project at the top of the recent list and show it (its .kicad_pro path is stored).

        The box is refilled at once from the project and the projects it already holds, without disk access; which of
        them still exist is checked afterwards off the GUI thread (WR-02).
        """
        history = add_dest_to_history(str(state.file))
        states = [state]
        seen = {os.path.normcase(str(state.file))}
        combo = self._dest_combo
        for index in range(combo.count()):
            data = combo.itemData(index, Qt.ItemDataRole.UserRole)
            if not data or os.path.normcase(str(data)) in seen:
                continue
            seen.add(os.path.normcase(str(data)))
            states.append(kicad_project.project_from_file(Path(str(data))))
        self._fill_dest_items(states[: kicad_project.MAX_REMEMBERED])
        self._project = state
        self._project_text = self._dest_text()
        self._show_project(state)
        self._check_project_list(history)

    def _check_project_list(self, history: list[str]):
        """Find out off the GUI thread which remembered projects still exist; the newest answer refills the box.

        The settings folder of KiCad is listed on the task too, so nothing here touches the disk on the GUI thread.
        """
        self._project_list_seq += 1
        seq = self._project_list_seq
        if self._project_list_check is not None:
            self._project_list_check.cancel()
            self._project_list_check = None
        config_base = CHECKOUT_CONFIG_BASE
        entries = list(history)

        def work():
            return kicad_project.remembered_projects(entries, kicad_global_folders(config_base))

        # On failure the box keeps its items
        self._project_list_check = run_in_background(
            work,
            lambda states: self._on_project_list_checked(seq, states),
            lambda _text: None,
            name="project-list-check",
        )

    def _on_project_list_checked(self, seq: int, states: list[kicad_project.ProjectState]):
        """Drop the projects the check found gone; what the owner sees stays: the current project or the typed text.

        The previous current item stays current when its project is still listed; a typed text (an item without a
        project) stays as the edit text; when the current project is gone the first item takes its place and line A
        follows it.
        """
        if self._closing or seq != self._project_list_seq:
            return
        self._project_list_check = None
        combo = self._dest_combo
        files = [str(state.file) for state in states]
        listed = [
            str(data) for data in (combo.itemData(i, Qt.ItemDataRole.UserRole) for i in range(combo.count())) if data
        ]
        if listed == files:
            return
        current = combo.currentText()
        index = combo.currentIndex()
        current_file = combo.itemData(index, Qt.ItemDataRole.UserRole) if index >= 0 else None
        if current_file and current != combo.itemText(index):
            current_file = None  # an edited text is typed text
        self._fill_dest_items(states)
        keys = [os.path.normcase(file) for file in files]
        if current_file and os.path.normcase(str(current_file)) in keys:
            combo.blockSignals(True)
            combo.setCurrentIndex(keys.index(os.path.normcase(str(current_file))))
            combo.blockSignals(False)
            return
        if not current_file and current.strip():
            combo.blockSignals(True)
            combo.setCurrentIndex(-1)
            combo.setEditText(current)
            combo.blockSignals(False)
            self._refresh_generate_controls()
            return
        self._resolve_project()  # the current project is gone: line A follows the first item or the empty box

    # ── The project line (line A, TBL-04) ────────────────────────────────────────────────────

    def _set_project_line(self, text: str, color: str):
        """Line A as one sentence in one colour, with the project's name and folder hidden."""
        self._project_folder.hide()
        self._project_state.set_full_text(text)
        self._project_state.setStyleSheet(f"color: {color};")
        self._project_state.show()

    def _show_project(self, state: kicad_project.ProjectState):
        """Show a state on line A and in the migration Result view, so both follow the newest answer."""
        self._paint_project(state)
        self._mirror_destination()
        self._refresh_generate_controls()

    def _paint_project(self, state: kicad_project.ProjectState):
        """Fill line A from a state: the project's folder (its name is in the box), an amber sentence, or nothing.

        The height of the line stays in every case.
        """
        if state.kind == kicad_project.PROJECT and state.name is not None and state.folder is not None:
            self._project_folder.set_full_text(str(state.folder))
            self._project_state.hide()
            self._project_state.set_full_text("")
            self._project_folder.show()
            return
        sentence = kicad_project.state_line(state)
        if sentence is None:
            self._project_folder.hide()
            self._project_state.hide()
            self._project_state.set_full_text("")
            return
        self._set_project_line(f"⚠ {sentence}", AMBER)

    def _resolve_project(self, *, remember: bool = False):
        """Find out off the GUI thread what the box holds and show it on line A; the newest answer wins (TBL-04).

        A blank box shows nothing at once. Otherwise line A reads "Checking the folder..." until the answer comes;
        a folder on a dead network drive never freezes the window, and an older answer arriving late is dropped.
        remember is set by a Browse pick: a project answer then goes to the top of the recent list (IN-03).
        """
        self._project_seq += 1
        seq = self._project_seq
        if self._project_check is not None:
            self._project_check.cancel()
            self._project_check = None
        text = self._dest_text()
        if not kicad_project.clean_text(text):
            self._ticks_pending = False
            self._project = kicad_project.ProjectState(kicad_project.EMPTY)
            self._project_text = ""
            self._show_project(self._project)
            return
        self._set_project_line(_CHECKING_TEXT, MUTED)
        config_base = CHECKOUT_CONFIG_BASE

        def work():
            return kicad_project.resolve(text, kicad_global_folders(config_base))

        self._project_check = run_in_background(
            work,
            lambda state: self._on_project_resolved(seq, text, state, remember),
            lambda _text: self._on_project_failed(seq),
            name="project-check",
        )
        self._refresh_generate_controls()  # the check disables Generate Tables at once (A2)

    def _on_project_failed(self, seq: int):
        """The folder check itself failed: line A shows nothing; Generate Tables states the problem when pressed."""
        if self._closing or seq != self._project_seq:
            return
        self._project_check = None
        self._ticks_pending = False
        self._project = kicad_project.ProjectState(kicad_project.EMPTY)
        self._project_text = ""
        self._show_project(self._project)

    def _on_project_resolved(self, seq: int, text: str, state: kicad_project.ProjectState, remember: bool = False):
        """Show the newest answer; a project typed into the box becomes its item, and its ticks are read (D-07).

        A project that a Browse pick resolved (remember) is stored and goes to the top of the recent list instead,
        while the box still holds what was picked.
        """
        if self._closing or seq != self._project_seq:
            return
        self._project_check = None
        self._project = state
        self._project_text = text
        self._show_project(state)
        if state.kind != kicad_project.PROJECT:
            self._ticks_pending = False  # the box moved away from the project that waited for a scan (WR-01)
            return
        if remember and self._dest_text() == text:
            self._remember_project(state)
        else:
            self._adopt_project_item(text, state)
        self._read_ticks_for(state)

    def _adopt_project_item(self, text: str, state: kicad_project.ProjectState):
        """A typed project folder confirmed in the box becomes the current item "Name" (never saved).

        Only while the box still holds exactly the text the answer is for. An item of that project already in the
        list is used instead of a second one.
        """
        combo = self._dest_combo
        index = combo.currentIndex()
        if index < 0 or self._dest_text() != text or combo.itemText(index) != combo.currentText():
            return
        if combo.itemData(index, Qt.ItemDataRole.UserRole):
            return
        file = str(state.file)
        combo.blockSignals(True)
        same = next(
            (i for i in range(combo.count()) if i != index and combo.itemData(i, Qt.ItemDataRole.UserRole) == file),
            None,
        )
        if same is not None:
            combo.removeItem(index)
            combo.setCurrentIndex(same - 1 if same > index else same)
        else:
            combo.setItemData(index, file, Qt.ItemDataRole.UserRole)
            combo.setItemData(index, str(state.folder), Qt.ItemDataRole.ToolTipRole)
            # The labels depend on the whole list: another item of the same name gets its bracketed label too
            held = [i for i in range(combo.count()) if combo.itemData(i, Qt.ItemDataRole.UserRole)]
            labels = kicad_project.box_labels([Path(str(combo.itemData(i, Qt.ItemDataRole.UserRole))) for i in held])
            for i, label in zip(held, labels):
                combo.setItemText(i, label)
            combo.setEditText(combo.itemText(index))
        combo.blockSignals(False)
        self._project_text = self._dest_text()
        self._refresh_generate_controls()

    def _keep_typed_destination(self):
        """A typed folder that is none of the entries becomes the box's current entry when editing ends (finding 12).

        Display only: it is never written to the history (that still changes only through Generate Tables,
        Browse... and the switch rule), so a later refill of the box does not lose it either.
        """
        text = self._dest_combo.currentText()
        if not text.strip():
            return
        items = [self._dest_combo.itemText(i) for i in range(self._dest_combo.count())]
        if text in items:
            return
        self._dest_combo.blockSignals(True)
        self._dest_combo.insertItem(0, text)
        self._dest_combo.setCurrentIndex(0)
        self._dest_combo.blockSignals(False)

    def _detect_kicad(self):
        # Try saved path first
        saved = load_kicad_fp_dir()
        if saved:
            self._kicad_fp_dir = saved
            self._log.log(
                f"KiCad footprints (saved): {self._kicad_fp_dir}", "success"
            )
            return

        # Try auto-detection
        self._kicad_fp_dir = find_kicad_footprint_dir()
        if self._kicad_fp_dir:
            save_kicad_fp_dir(self._kicad_fp_dir)
            self._log.log(
                f"KiCad footprints detected: {self._kicad_fp_dir}",
                "success",
            )
        else:
            self._log.log(
                "KiCad installation not found automatically.", "warning"
            )
            folder = QFileDialog.getExistingDirectory(
                self,
                "Select KiCad footprints folder "
                "(e.g. C:/Program Files/KiCad/9.0/share/kicad/footprints)",
                "C:/Program Files",
            )
            if folder:
                self._kicad_fp_dir = Path(folder)
                save_kicad_fp_dir(self._kicad_fp_dir)
                self._log.log(
                    f"KiCad footprints set to: {self._kicad_fp_dir}",
                    "success",
                )
            else:
                self._log.log(
                    "No KiCad footprint path selected. "
                    "Default library cross-references will show as warnings.",
                    "warning",
                )

    def _dest_text(self) -> str:
        """What the KiCad project box holds: a listed item's .kicad_pro path, else the typed text as it is.

        The display text "Name (folder)" is not a path. The item's data is used only while the text is exactly
        the current item's text; an edited text is typed text (Pitfall 11).
        """
        combo = self._dest_combo
        text = combo.currentText()
        index = combo.currentIndex()
        if index >= 0 and text == combo.itemText(index):
            data = combo.itemData(index, Qt.ItemDataRole.UserRole)
            if data:
                return str(data)
        return text

    def _dest_path(self) -> Path | None:
        """The folder of what the KiCad project box holds; None when it is blank or not an absolute path.

        A .kicad_pro path means its folder. No disk access: the working directory means nothing here.
        """
        text = kicad_project.clean_text(self._dest_text())
        if not text:
            return None
        path = Path(text)
        if not path.is_absolute():
            return None
        if text.lower().endswith(kicad_project.PROJECT_SUFFIX):
            return path.parent
        return path

    def _reading(self) -> str | None:
        """The one answer to "is the library being read" (22-REVIEW-UI WR-01 to WR-03).

        "scan" while a scan, the rescan of one library or the read of Custom after a Pull or a delete runs, "catalog" while
        one library of the catalog is read after its job, None otherwise. A read counts from its start until its answer is
        taken (the worker, not the state of its thread), and two never run at once: each starts from the last scan result
        and replaces it whole, so the second waits (_start_waiting_read).
        """
        if self._worker is not None or self._own_worker is not None:
            return "scan"
        return "catalog" if self._catalog_reader is not None else None

    def _pull_running(self) -> bool:
        """True while a Pull or the undo of a commit runs: the files of Custom can change at any moment."""
        return self._moving_custom() is not None

    def _moving_custom(self) -> str | None:
        """The busy sentence of a running Pull (from its press) or undo of a commit (from its answer), or None."""
        sync, history = self._sync_dialog, self._history_dialog
        if sync is not None and sync.action == gittexts.STEP_PULL and sync.is_running():
            return gitstate.BUSY_PULL
        return gitstate.BUSY_UNDO if history is not None and history.is_undoing() else None

    def _read_refusal(self) -> str | None:
        """Why an action that a running scan blocks is refused right now, for the log and its dialog; None when it may run.

        The controls are disabled in these states; this is for what does not go through a control (a double click, a
        button of the catalog window, a trigger that still arrives).
        """
        if self._delete_phase is not None:
            return _CATALOG_WAIT_DELETE
        reading = self._reading()
        if reading is not None:
            return _SCAN_RUNNING_TEXT if reading == "scan" else _WAIT_FOR_CATALOG
        return self._moving_custom()

    def _refuse_while_reading(self, title: str) -> bool:
        """Say why the action named `title` cannot run now (the log and one dialog); False when it can."""
        refusal = self._read_refusal()
        if refusal is None:
            return False
        self._log.log(refusal, "info")
        self._notify(title, [refusal], "info")
        return True

    def _set_scan_running(self, running: bool):
        """Disable the controls that must not act while a scan is in flight."""
        self._scan_running = running
        self._refresh_busy_controls()
        self._refresh_library_actions(running)
        self._refresh_catalog_block()

    def _refresh_after_step(self):
        """A step of the Git menu or the undo of a commit started or ended: a Pull and an undo block what a running scan
        blocks, the catalog window included."""
        self._refresh_busy_controls()
        self._refresh_library_actions()
        self._refresh_catalog_block()

    def _refresh_busy_controls(self):
        """Enable the controls that must not act while a scan runs or the catalog works on the collection.

        The one list: a scan (or a running Pull, which changes the files a scan reads) disables all of them, a catalog job
        (or its finishing) only Rescan, Generate Tables, Import Part and Migrate, with the status tip "Wait for the
        library catalog to finish." (RESEARCH Pitfall 10).
        """
        scan = self._scan_running or self._pull_running()
        catalog = self._catalog_busy()
        catalog_gated = (
            self._rescan_btn, self._act_rescan, self._act_generate, self._generate_btn,
            self._act_import, self._import_part_action,
        )
        for control in (
            self._rescan_btn, self._act_rescan, self._act_set_kicad_path,
            self._act_generate, self._generate_btn, self._act_import,
            self._import_part_action, self._act_check_atomic, self._act_setup_chooser,
        ):
            waiting = catalog and any(control is gated for gated in catalog_gated)
            control.setEnabled(not scan and not waiting)
        # Select All and Deselect All are decided by _refresh_tick_lock, reached last through _refresh_generate_controls
        self._tree.setEnabled(not self._refreshing)
        self._tree.set_library_rescan_enabled(not scan and not catalog)
        for control in catalog_gated:
            if catalog:
                self._saved_tips.setdefault(control, (control.toolTip(), control.statusTip()))
                control.setToolTip(_WAIT_FOR_CATALOG)
                control.setStatusTip(_WAIT_FOR_CATALOG)
            else:
                saved = self._saved_tips.pop(control, None)
                if saved is not None:
                    control.setToolTip(saved[0])
                    control.setStatusTip(saved[1])
        # The Git item and the Commit Changes (n) button are decided by one rule list (a scan and the catalog included)
        self._refresh_git_controls()
        # Last, so the project term applies to every busy refresh
        self._refresh_generate_controls()
        # Migrate's enabled state also depends on migration_reason(), not just the scan
        # state, so it is refreshed rather than blanket-enabled (D-13)
        if catalog or not scan:
            self._refresh_migrate_action()
        if scan:
            self._act_migrate.setEnabled(False)

    def _refresh_generate_controls(self, *_args):
        """Generate Tables (button and Ctrl+G) follow what the KiCad project box resolved to (D-06, A2).

        Touches only these two controls and reads no disk, so it can run on every change of the box text. A scan,
        or the catalog working on the collection, disables them as well; the catalog's wait text is set by
        _refresh_busy_controls and wins while it applies. Otherwise the first that applies gives the tip of a
        disabled control: a blank box (Pick a KiCad project), a folder being checked (Checking the folder...), a
        resolved folder that is no project (line A's sentence without the warning sign; only while the box still
        holds the text it was resolved for, so text typed and not yet confirmed counts as no state and keeps
        Generate enabled, the press being checked by check_write); else enabled with the normal tips.
        """
        if getattr(self, "_generate_btn", None) is None:
            return  # the toolbar is still being built
        catalog = self._catalog_busy()
        reason = self._project_box_reason()
        scan = self._scan_running or self._pull_running()
        for control, normal in ((self._act_generate, _GENERATE_TIP), (self._generate_btn, "")):
            control.setEnabled(not scan and not catalog and not reason)
            if catalog:
                continue
            tip = reason or normal
            control.setToolTip(tip)
            control.setStatusTip(tip)
        self._refresh_tick_lock(reason)

    def _project_box_reason(self) -> str:
        """Why the KiCad project box holds no usable project right now, or "" when it does (A2, shared with A8).

        The first that applies: a blank box (Pick a KiCad project), a folder being checked (Checking the folder...),
        a resolved folder that is no project (line A's sentence without the warning sign; only while the box still
        holds the text it was resolved for, so text typed and not yet confirmed counts as no state).
        """
        if not kicad_project.clean_text(self._dest_text()):
            return _PICK_PROJECT_TEXT
        if self._project_check is not None:
            return _CHECKING_TEXT
        if self._project.kind not in (kicad_project.PROJECT, kicad_project.EMPTY) and (
            kicad_project.clean_text(self._dest_text()) == kicad_project.clean_text(self._project_text)
        ):
            return kicad_project.state_line(self._project) or ""
        return ""

    def _refresh_tick_lock(self, reason: str):
        """Lock the ticks while the box holds no usable project, and decide Select All and Deselect All (A8, A10).

        The two buttons at the Symbols heading and the two Libraries menu items are set here together, from the one
        list below, so they cannot disagree (Phase 19, D-03).

        The ticks are the libraries of a project, so they can be changed only once a project is picked: the same
        reason that greys out Generate Tables locks both trees. A running scan or the catalog refresh disables the
        two buttons with no tip of their own; the lock's tip comes back when that ends while the box still holds no
        project. Locking or unlocking never changes a tick.
        """
        if getattr(self, "_select_all_btn", None) is None or getattr(self, "_tree", None) is None:
            return  # the trees are still being built
        locked = bool(reason)
        tip = _CHECKING_TEXT if reason == _CHECKING_TEXT else _TICKS_LOCKED_TEXT
        self._tree.set_ticks_locked(locked, tip if locked else "")
        busy = self._scan_running or self._refreshing or self._pull_running()
        shown = tip if locked and not busy else ""
        for button, action, enabled_tip in (
            (self._select_all_btn, self._act_select_all, _SELECT_ALL_TIP),
            (self._deselect_all_btn, self._act_deselect_all, _DESELECT_ALL_TIP),
        ):
            enabled = not busy and not locked
            button.setEnabled(enabled)
            button.setToolTip(shown)
            button.setStatusTip(shown)
            # The menu item follows the same list (D-03): the lock text as tooltip and status tip while locked, only
            # its status tip while enabled, nothing while a scan or the refresh covers the trees
            action.setEnabled(enabled)
            action.setToolTip(shown)
            action.setStatusTip(shown or (enabled_tip if enabled else ""))

    def _refresh_migrate_action(self):
        """Enable Migrate exactly when Custom still has something to migrate (D-13).

        Called whenever a scan ends (_set_scan_running(False), and again at the very end
        of _finish_scan in case that start a fresh scan for a reason of its own) so the
        menu always reflects the Custom folder as it stands after the last scan.
        """
        if self._catalog_busy():
            self._act_migrate.setEnabled(False)
            self._act_migrate.setToolTip(_WAIT_FOR_CATALOG)
            self._act_migrate.setStatusTip(_WAIT_FOR_CATALOG)
            return
        reason = migration_reason(RepoLayout.for_repo(self._root))
        if reason is None:
            self._act_migrate.setEnabled(False)
            self._act_migrate.setToolTip(_NOTHING_TO_MIGRATE)
            self._act_migrate.setStatusTip(_NOTHING_TO_MIGRATE)
        else:
            self._act_migrate.setEnabled(True)
            self._act_migrate.setToolTip(_MIGRATE_TOOLTIP)
            self._act_migrate.setStatusTip(_MIGRATE_TOOLTIP)

    def _start_scan(self, show_progress: bool = True, reuse_cache: bool = False):
        """Start a scan; every scan request must go through here.

        show_progress=False runs the scan quietly (no Loading Libraries window); only the
        post-install rescan uses it, so the trees update behind the import dialog.
        reuse_cache=True (app start only) shows the saved scan when no library file
        changed; every other scan is a full scan, and every full scan saves its result.

        Refuses while a read of any kind runs (_reading), because a disabled control does not stop a
        programmatic caller (the post-import rescan included). The guard keys on
        the worker reference, not on the thread's running state: the custom
        finished signal fires while run() has not returned yet.
        """
        if self._closing:
            return  # nobody would wait for the thread (22-REVIEW-UI WR-05)
        if self._delete_phase is not None:
            self._log.log(_CATALOG_WAIT_DELETE, "info")  # no scan starts while a part is being deleted
            return
        if self._reading() is not None:
            self._log.log(_SCAN_RUNNING_TEXT, "info")
            return
        self._full_scan_waiting = False

        self._set_scan_running(True)
        self._show_list_page(None)
        if show_progress:
            self._progress = ScanProgressDialog(parent=self)
            self._progress.skip_requested.connect(self._on_skip_requested)
            self._progress.set_progress("Scanning libraries...", 0)
            self._progress.show()
        else:
            self._progress = None
        if self._pending_post_install is not None:
            self._pending_post_install.scan_started = True
        if self._pending_migration:
            self._migration_scan_started = True

        self._log.log(
            "Checking for library changes since the saved scan..." if reuse_cache
            else "Scanning repository...",
            "info",
        )

        worker = ScanWorker(
            self._root, self._kicad_fp_dir,
            cache_file=scan_cache_file(self._root), reuse_cache=reuse_cache,
        )
        self._worker = worker
        worker.progress.connect(self._on_scan_progress)
        worker.checking.connect(self._on_scan_checking)
        worker.note.connect(self._log.log_issue)
        worker.finished.connect(lambda result, w=worker: self._on_scan_finished(result, w))
        worker.error.connect(lambda text, w=worker: self._on_scan_error(text, w))
        worker.start()

    def _takes_scan_answer(self, worker) -> bool:
        """Whether the answer of a scan or a library rescan is shown: never an older worker's, another folder's or after close.

        worker is None for a direct call (a test). A switch waits for every read, so an answer about another folder is
        only a safeguard: the read ends and the folder the window shows is read instead.
        """
        if worker is not None and worker is not self._worker:
            return False
        if self._closing:
            if self._progress is not None:
                self._progress.finish()  # the Loading Libraries window never outlives this one
            return False
        if worker is None or worker.root == self._root:
            return True
        self._finish_scan()
        self._start_scan()
        return False

    def _rescan_own(self, on_done=None):
        """Custom changed on disk without the import, migration or catalog steps (a Pull; later a delete): read it again.

        Reads Custom only, on the worker of the catalog's one-source rescan (kind "own"): the libraries of other sources
        and their lines are kept, the saved scan is rewritten, the ticks are kept and no Loading Libraries window opens.
        The window is held like a running scan meanwhile. When only a full scan is right (no earlier scan, a name
        shared with another source) or the worker fails, the quiet full scan the migration uses runs instead. While a
        scan is running the read starts when it ends. on_done is called once, after the read ended, whatever its
        result; every end of this read counts again what Custom holds that is not committed (_finish_scan).
        """
        if self._closing:
            return  # the files are as they are; the next start reads them (22-REVIEW-UI WR-05)
        if on_done is not None:
            self._own_rescan_done.append(on_done)
        if self._reading() is not None:
            self._own_rescan_waiting = True  # _start_waiting_read starts it when the running read ends
            return
        self._own_rescan_started = True
        self._start_own_rescan()

    def _start_waiting_read(self):
        """Start what waited for the read that just ended, one read at a time; the next one starts when this one ends.

        An import, a migration or atomic fixes that were written while a read ran want the quiet full scan; a Pull or a
        delete the read of Custom; a finished catalog job the read of its library (22-REVIEW-UI WR-03: two reads that start
        from the same scan result would each lose what the other found).
        """
        if self._closing or self._reading() is not None:
            return
        pending, followup = self._pending_post_install, self._catalog_followup
        if (
            self._full_scan_waiting or (pending is not None and not pending.scan_started)
            or (self._pending_migration and not self._migration_scan_started)
        ):
            self._start_scan(show_progress=False)
        elif self._own_rescan_waiting:
            self._own_rescan_waiting = False
            self._own_rescan_started = True
            self._start_own_rescan()
        elif followup is not None and followup.waiting:
            followup.waiting = False
            self._start_catalog_rescan(followup)

    def _start_own_rescan(self):
        self._set_scan_running(True)
        worker = CatalogRescanWorker(
            self._root, self._kicad_fp_dir, self._scan_result, "own", OWN_DIR, cache_file=scan_cache_file(self._root),
        )
        worker.setParent(self)
        # Finished threads are never deleteLater'd, same rule as the catalog's rescan workers
        self._catalog_workers.append(worker)
        self._own_worker = worker
        worker.result.connect(lambda value, w=worker: self._on_own_rescanned(value, w))
        worker.failed.connect(lambda text, w=worker: self._on_own_rescan_failed(text, w))
        worker.finished.connect(self._on_catalog_worker_finished)
        worker.start()

    def _takes_own_answer(self, worker: CatalogRescanWorker) -> bool:
        """Whether the answer of the read of Custom is used; see _takes_scan_answer for the three that are not."""
        if worker is not self._own_worker:
            return False
        self._own_worker = None
        if self._closing:
            return False
        if worker.root == self._root:
            return True
        self._own_full_scan()
        return False

    def _on_own_rescanned(self, value, worker: CatalogRescanWorker):
        if not self._takes_own_answer(worker):
            return
        if isinstance(value, Issue):
            self._log.log_issue(value)  # "... running a full rescan instead."
            self._own_full_scan()
            return
        try:
            merged, failure = value
            if failure is not None:
                self._log.log_issue(failure)
            previous = self._scan_result
            # the user's ticks stay; a library that is new starts unticked, unless the project's lists name it
            self._copy_selection(previous, merged)
            self._tick_listed(previous, merged)
            self._log_issues(self._trim_collided_selection(merged))
            self._scan_result = merged
            self._share_scan_with_catalog()
            self._populate_tree(merged)
            self._show_list_page(merged)
            self._log_own_rescanned(merged, previous)
        except Exception as e:  # a GUI step that raises is logged and the window is still given back
            self._log.log(STEP_FAILED.format(text=f"{type(e).__name__}: {e}"), "error")
        finally:
            self._finish_scan()

    def _on_own_rescan_failed(self, text: str, worker: CatalogRescanWorker):
        if not self._takes_own_answer(worker):
            return
        self._log.log(STEP_FAILED.format(text=text), "error")
        self._own_full_scan()

    def _own_full_scan(self):
        """The read of Custom alone cannot do it: the quiet full scan runs, and its end gives the window back."""
        self._set_scan_running(False)
        self._start_scan(show_progress=False)

    def _log_own_rescanned(self, merged: ScanResult, previous: ScanResult | None):
        """One line about Custom read again: the lines it brought, then the warning count."""
        old = set(previous.issues) if previous is not None else set()
        new = [issue for issue in merged.issues if issue not in old]
        self._log_scan_issues(new, merged)
        warnings = sum(1 for issue in new if issue.severity in (Severity.WARNING, Severity.ERROR))
        if warnings == 0:
            self._log.log(f"Rescanned {OWN_DIR}: no warnings", "success")
        else:
            self._log.log(f"Rescanned {OWN_DIR}: {warnings} warning{'' if warnings == 1 else 's'}", "warning")

    def _on_scan_progress(self, message: str, percentage: int):
        if self._progress is not None:
            self._progress.set_progress(message, min(percentage, 99))

    def _on_scan_checking(self, source: str | None):
        if self._progress is not None:
            self._progress.set_skippable(source)

    def _on_skip_requested(self, source: str):
        """Forward the Skip click to the running scan.

        Writes no log line: the click can arrive after the scan asked about that source's last
        file, so the one skip line comes from the finished scan's own result.
        """
        if isinstance(self._worker, ScanWorker):
            self._worker.request_skip(source)

    def _on_library_rescan_requested(self, kind: str, rel_path: str):
        """Rescan one library from the right-click menu; same busy guard as _start_scan (O-09)."""
        if self._closing or self._refuse_while_reading(_RESCAN_TITLE):
            return
        if self._scan_result is None:
            self._log.log(_NO_SCAN_RESULT_TEXT, "info")
            self._notify(_RESCAN_TITLE, [_NO_SCAN_RESULT_TEXT], "info")
            return
        libs = self._scan_result.symbol_libs if kind == "symbol" else self._scan_result.footprint_libs
        nickname = next((lib.nickname for lib in libs if lib.rel_path == rel_path), rel_path)
        self._scan_title = _RESCAN_TITLE
        self._set_scan_running(True)
        self._progress = None
        self._rescan_label = (kind, nickname)
        self.statusBar().showMessage(f"Rescanning {nickname}...")

        worker = LibraryRescanWorker(
            self._root, self._kicad_fp_dir, self._scan_result, kind, rel_path,
            cache_file=scan_cache_file(self._root),
        )
        self._worker = worker
        worker.note.connect(self._log.log_issue)
        worker.finished.connect(lambda outcome, w=worker: self._on_library_rescanned(outcome, w))
        worker.error.connect(lambda text, w=worker: self._on_scan_error(text, w))
        worker.start()

    def _on_library_rescanned(self, outcome: LibraryRescan | None, worker=None):
        if not self._takes_scan_answer(worker):
            return
        try:
            self.statusBar().clearMessage()
            if outcome is not None:
                # The live check boxes win over the worker's snapshot of them (O-08)
                self._copy_selection(self._scan_result, outcome.result)
                self._tick_listed(self._scan_result, outcome.result)
                self._log_issues(self._trim_collided_selection(outcome.result))
                self._scan_result = outcome.result
                self._share_scan_with_catalog()
                self._populate_tree(outcome.result)
                self._show_list_page(outcome.result)
                self._log_library_rescanned(outcome)
        finally:
            self._finish_scan()
            if outcome is None and self._reading() is None:
                # Only a full scan is right here (O-10); the reason was logged already
                self._start_scan()

    def _log_library_rescanned(self, outcome: LibraryRescan):
        kind, nickname = self._rescan_label or ("symbol", "library")
        text = f"Rescanned {kind} library {nickname}"
        count = len(outcome.rechecked)
        if count:
            text += (
                f" (and re-checked {count} linked atomic symbol "
                f"{'library' if count == 1 else 'libraries'})"
            )
        warnings = sum(
            1 for issue in outcome.issues if issue.severity in (Severity.WARNING, Severity.ERROR)
        )
        if warnings == 0:
            self._log.log(f"{text}: no warnings", "success")
        else:
            self._log.log(f"{text}: {warnings} warning{'' if warnings == 1 else 's'}", "warning")

    def _finish_scan(self):
        """Release the worker and re-enable the controls; always runs after a scan."""
        # A scan started afterwards by a follow-up rule is automatic and never inherits the title
        self._scan_title = None
        self._startup_pending = False
        if self._worker is not None:
            self._worker.wait()
            self._worker = None
        self._set_scan_running(False)
        if self._ticks_pending:
            # A project was picked while a scan ran and no full scan consumed the flag (a library rescan, a scan that
            # failed): its ticks are read now; a box that no longer holds a project drops the wait (WR-01)
            if self._project.kind == kicad_project.PROJECT and self._scan_result is not None:
                self._apply_project_ticks(self._scan_result, self._project)
                self._populate_tree(self._scan_result)
            else:
                self._ticks_pending = False
        self._start_waiting_read()
        if self._reading() is None:
            # Only when nothing above started a fresh scan; otherwise _set_scan_running(True)
            # already disabled the action again and this would wrongly re-enable it
            self._refresh_migrate_action()
            self._offer_path_vars_after_switch()
            self._check_catalog_when_due()
            if self._catalog_followup is not None and self._catalog_followup.scan_started:
                self._finish_catalog_followup()
            # After the offer step: while its question is pending the focus waits (_on_path_var_check)
            if self._focus_after_scan and self._reading() is None and not self._offer_from_switch:
                self._focus_after_scan = False
                self._apply_focus()
        # Every scan end counts again what Custom holds that is not committed (a library rescan, a scan that failed
        # and the scan after a folder switch, an import or a migration included); a scan that started above counts
        # at its own end. A catalog library that is read next holds nothing of Custom, so it delays neither
        if self._reading() != "scan":
            self._refresh_git_state()
            self._own_rescan_started = self._pull_brought = False
            done, self._own_rescan_done = self._own_rescan_done, []
            for callback in done:
                callback()
        if self._generate_after_scan and not self._pending_migration and self._reading() is None:
            # Generate Tables was pressed in the migration window while another read than the migration's own ran
            self._generate_after_scan = False
            if self._migration_dialog is not None:
                self._run_migration_generate()

    def _offer_path_vars_after_switch(self):
        """Ask the existing path-variable question once the scan of a switch has ended (ROOT-10).

        Only when KiCad's settings differ from the values this folder would give; the question is
        the existing confirm (default No, KiCad-open variant), so nothing is written without Yes.
        The Loading Libraries window is closed by now.
        """
        if not self._offer_vars_after_scan or self._reading() is not None:
            return
        self._offer_vars_after_scan = False
        if self._path_var_busy:
            return
        if would_change_path_vars(
            self._root, config_base=CHECKOUT_CONFIG_BASE, extra_vars=self._catalog_vars()
        ):
            self._offer_from_switch = True
            self._sync_path_vars()

    def _on_scan_finished(self, result: ScanResult, worker=None):
        if not self._takes_scan_answer(worker):
            return
        try:
            if self._progress is not None:
                self._progress.finish()
            startup = self._startup_pending
            previous = self._scan_result
            self._scan_result = result
            self._share_scan_with_catalog()

            sym_count = len(result.symbol_libs)
            fp_count = len(result.footprint_libs)
            self._log.log(
                f"Found {counts.library_list(sym_count, fp_count)}.",
                "success",
            )

            if startup:
                # The first scan of a folder reads the ticks from the project's own lists (D-07)
                self._apply_project_ticks(result, self._project)
            elif self._ticks_pending and self._project.kind == kicad_project.PROJECT:
                # A project was picked while this scan ran: its ticks replace the old ones now
                self._apply_project_ticks(result, self._project)
            else:
                self._reapply_selection(previous, result)
                self._tick_listed(previous, result)
            followup = self._catalog_followup
            if followup is not None and followup.scan_started and not followup.applied:
                # The ticks were carried over above; the finished catalog job's libraries are ticked now
                self._select_catalog_source(result, previous, followup, copy_ticks=False)
                followup.applied = True
            self._log_issues(self._trim_collided_selection(result))
            pending = self._pending_post_install
            if pending is not None and pending.scan_started:
                self._apply_post_install_selection(result, pending)
            migrating = self._pending_migration and self._migration_scan_started
            if migrating:
                n = self._select_atomic_libraries(result)
                self._log.log(f"Selected {n} Atomic_ libraries for Generate Tables", "info")

            self._populate_tree(result)
            self._show_list_page(result)
            if pending is not None and pending.scan_started:
                self._finish_post_install(result)
            if migrating:
                self._pending_migration = False
                self._migration_scan_started = False
                if self._generate_after_scan:
                    self._generate_after_scan = False
                    self._run_migration_generate()

            self._log_scan_issues(result.issues, result)

            if not any(
                i.severity in (Severity.WARNING, Severity.ERROR) for i in result.issues
            ):
                self._log.log(
                    "No warnings in the checks that ran." if result.skipped_sources
                    else "No warnings.",
                    "success",
                )
            self._start_addon_read()
        finally:
            self._finish_scan()

    @staticmethod
    def _copy_selection(previous: ScanResult | None, result: ScanResult) -> set[str]:
        """Copy the selected flags of previous onto result by rel_path; return the rel_paths that vanished.

        New libraries start unchecked. Without a previous result nothing is kept.
        """
        keep_sym: set[str] = set()
        keep_fp: set[str] = set()
        if previous is not None:
            keep_sym = {lib.rel_path for lib in previous.symbol_libs if lib.selected}
            keep_fp = {lib.rel_path for lib in previous.footprint_libs if lib.selected}

        for lib in result.symbol_libs:
            lib.selected = lib.rel_path in keep_sym
        for lib in result.footprint_libs:
            lib.selected = lib.rel_path in keep_fp

        return (
            (keep_sym - {lib.rel_path for lib in result.symbol_libs})
            | (keep_fp - {lib.rel_path for lib in result.footprint_libs})
        )

    def _reapply_selection(self, previous: ScanResult | None, result: ScanResult):
        """Carry the user's selection over to a fresh scan, keyed by rel_path.

        New libraries start unchecked and vanished ones drop out. Without a
        previous result (rescan after a failed startup scan) nothing is kept.
        """
        missing = self._copy_selection(previous, result)
        kept = _selected_count(result)
        self._log.log(f"Kept {kept} selections after rescan", "info")
        if missing:
            self._log.log(
                f"Dropped {len(missing)} selections for libraries no longer found: "
                f"{', '.join(sorted(missing))}",
                "info",
            )

    def _trim_collided_selection(self, result: ScanResult) -> list[Issue]:
        """Keep at most one selected library per nickname (D-01).

        The selected peer whose rel_path sorts first stays, the others are
        unchecked. Never changes a nickname and never selects anything.
        """
        issues: list[Issue] = []
        for kind, libs in (
            ("Symbol", result.symbol_libs), ("Footprint", result.footprint_libs),
        ):
            by_path = {lib.rel_path: lib for lib in libs}
            ordered = sorted(libs, key=lambda item: item.rel_path)
            was_selected: dict[str, list[str]] = {}
            for lib in ordered:
                if lib.selected and lib.collision_peers:
                    was_selected.setdefault(lib.nickname, []).append(lib.rel_path)
            for lib in ordered:
                if lib.selected and any(
                    by_path[peer].selected and peer < lib.rel_path
                    for peer in lib.collision_peers if peer in by_path
                ):
                    lib.selected = False
            for nickname, paths in sorted(was_selected.items()):
                if len(paths) > 1:
                    issues.append(Issue(
                        Severity.WARNING,
                        "selection.collision_trimmed",
                        f"[{nickname}] {kind} libraries {', '.join(paths)} were all "
                        f"selected; kept {paths[0]} and unchecked the rest "
                        "(only one library per nickname can be selected)",
                    ))
        return issues

    def _tick_listed(self, previous: ScanResult | None, result: ScanResult):
        """Tick the libraries the project's lists name and nobody could tick before, because they were not there
        (22-REVIEW-UI WR-04).

        The ticks count as the project's once its lists were read or written, so Generate Tables would remove the row of a
        library that came into the collection after that, as if the user had unticked it. Ticked are, when the lists name
        them now: a library whose row was in the lists when the ticks were read (a Rescan after another Git program brought
        it), a library that was ticked and went away (another version of Custom, and back), and after a Pull every library
        that is new. The footprint libraries they link to are ticked too; every other tick stays, and a row that came into
        the lists later ticks nothing at a Rescan (the ticks, not the lists, decide then). The lists are those of the project
        the ticks belong to, whatever the box holds now; they are only read. One info line names what was ticked.
        """
        here = {lib.rel_path for lib in (*result.symbol_libs, *result.footprint_libs)}
        before = [*previous.symbol_libs, *previous.footprint_libs] if previous is not None else []
        wanted = self._ticks_absent & here
        if self._pull_brought and previous is not None:
            wanted |= here - {lib.rel_path for lib in before}
        self._ticks_absent = (self._ticks_absent - here) | {lib.rel_path for lib in before if lib.selected} - here
        if not wanted or self._ticks_for is None:
            return
        file, shown = Path(self._ticks_for), self._project.file
        # _ticks_for is folded to one letter case: the box spells the name as the user does
        project = shown.stem if shown is not None and os.path.normcase(str(shown)) == self._ticks_for else file.stem
        fresh = wanted & self._listed_rows(file.parent)
        ticked: dict[str, list] = {"symbol": [], "footprint": []}
        for kind, libs in (("symbol", result.symbol_libs), ("footprint", result.footprint_libs)):
            by_path = {lib.rel_path: lib for lib in libs}
            for lib in sorted(libs, key=lambda item: item.rel_path):
                if lib.rel_path not in fresh or lib.selected:
                    continue
                if any(by_path[peer].selected for peer in lib.collision_peers if peer in by_path):
                    continue  # one library per name: the one that is ticked stays
                lib.selected = True
                ticked[kind].append(lib)
        named = [lib.nickname for libs in ticked.values() for lib in libs]
        if not named:
            return
        had = {lib.rel_path for lib in result.footprint_libs if lib.selected}
        self._select_linked_footprints(result, log=False, symbols=ticked["symbol"])
        linked = [lib.nickname for lib in result.footprint_libs if lib.selected and lib.rel_path not in had]
        named = list(dict.fromkeys(named))  # a symbol and a footprint library of one name are named once
        one = len(named) == 1
        text = _TICKED_LISTED.format(
            names=capped_names(named, _TICKED_NAMES_SHOWN), project=project, them="it" if one else "them",
        )
        if linked:
            text += _TICKED_LINKED.format(
                they="it" if one else "they", s="s" if one else "", names=capped_names(linked, _TICKED_NAMES_SHOWN),
            )
        self._log.log(text, "info")

    @staticmethod
    def _listed_rows(folder: Path) -> frozenset[str]:
        """The libraries (paths below the library folder) the managed rows of a project's two lists name; none for a
        list that is missing or cannot be read."""
        rows: frozenset[str] = frozenset()
        for list_name in ("sym-lib-table", "fp-lib-table"):
            info = table_info(folder / list_name)
            if isinstance(info, TableInfo):
                rows |= info.managed
        return rows

    def _note_absent(self, result: ScanResult, rows: frozenset[str]):
        """The ticks were just read from lists with these rows, or written to them: the rows whose library is not here wait."""
        self._ticks_absent = rows - {lib.rel_path for lib in (*result.symbol_libs, *result.footprint_libs)}

    def _select_linked_footprints(self, result: ScanResult, log: bool = True, symbols: list | None = None) -> int:
        """Select the footprint libraries referenced by selected symbols, per source.

        Additive: a footprint the project's lists hold stays selected. log=False leaves the line about the added
        ones out (the read of a project's ticks says what it did in its own line). symbols limits it to the links of
        these symbol libraries.
        """
        fp_by_path = {lib.rel_path: lib for lib in result.footprint_libs}
        added = 0
        for source in sorted({lib.source for lib in result.symbol_libs}):
            needed = {
                ref.library_name
                for sym in (result.symbol_libs if symbols is None else symbols)
                if sym.source == source and sym.selected
                for ref in sym.footprint_refs
            }
            for fp in sorted(result.footprint_libs, key=lambda item: item.rel_path):
                if fp.source != source or fp.selected or fp.nickname not in needed:
                    continue
                if any(
                    fp_by_path[peer].selected
                    for peer in fp.collision_peers if peer in fp_by_path
                ):
                    continue
                fp.selected = True
                added += 1
        if added and log:
            self._log.log(
                f"Selected {counts.library_count(added, 'footprint')} linked to the pre-selected symbols",
                "info",
            )
        return added

    def _apply_project_ticks(self, result: ScanResult, state: kicad_project.ProjectState):
        """Replace the ticks by what the project's own library lists hold (D-07, D-08); nothing for a non-project.

        The order: clear every tick; read the project's two lists (a list that cannot be read is logged as it
        always was); with no list at all tick the collection's Atomic_ libraries, else the libraries whose
        rel_path a managed row names; log the collisions it trimmed; tick the footprint libraries the ticked symbol
        libraries link to; log one line; then the amber split warning when it applies. Only reads: no list is
        written or backed up here.
        """
        if state.kind != kicad_project.PROJECT or state.folder is None or state.file is None:
            return
        self._ticks_pending = False
        self._ticks_for = os.path.normcase(str(state.file))
        name = state.name or ""
        for lib in result.symbol_libs:
            lib.selected = False
        for lib in result.footprint_libs:
            lib.selected = False

        # Identity is rel_path: the managed rows name the libraries by their path under the library folder
        managed: dict[str, frozenset[str]] = {}
        found_any = False
        for list_name in ("sym-lib-table", "fp-lib-table"):
            info = table_info(state.folder / list_name)
            if info is None:
                continue
            found_any = True
            if isinstance(info, Issue):
                self._log.log_issue(info)
            elif isinstance(info, TableInfo):
                managed[list_name] = info.managed
        if found_any:
            sym_paths = managed.get("sym-lib-table", frozenset())
            fp_paths = managed.get("fp-lib-table", frozenset())
            for lib in result.symbol_libs:
                lib.selected = lib.rel_path in sym_paths
            for lib in result.footprint_libs:
                lib.selected = lib.rel_path in fp_paths
        else:
            self._select_atomic_libraries(result)
        self._note_absent(result, frozenset().union(*managed.values()))
        self._log_issues(self._trim_collided_selection(result))
        self._select_linked_footprints(result, log=False)

        sym_ticked = [lib.rel_path for lib in result.symbol_libs if lib.selected]
        fp_ticked = [lib.rel_path for lib in result.footprint_libs if lib.selected]
        if found_any:
            total = len(sym_ticked) + len(fp_ticked)
            self._log.log(
                f"Read the ticks from the library lists of {name}: "
                f"{library_counts(len(sym_ticked), len(fp_ticked))} {'is' if total == 1 else 'are'} ticked.",
                "info",
            )
        else:
            self._log.log(
                f"{name} has no library lists yet. Your Atomic_ libraries are ticked. "
                "Press Generate Tables to write them.",
                "info",
            )
        split = kicad_project.split_issue(name, kicad_project.split_footprints(result, sym_ticked, fp_ticked))
        if split is not None:
            self._log_issues([split])

    def _read_ticks_for(self, state: kicad_project.ProjectState):
        """A project was picked or typed: read its ticks now, or when the running scan ends (D-07).

        The project the ticks already come from (read, or just written by Generate Tables) is not read again.
        """
        if state.file is None:
            return
        if os.path.normcase(str(state.file)) == self._ticks_for:
            self._ticks_pending = False
            return
        if self._reading() == "scan" or self._scan_result is None:
            self._ticks_pending = True
            return
        self._apply_project_ticks(self._scan_result, state)
        self._populate_tree(self._scan_result)

    def _on_scan_error(self, error_msg: str, worker=None):
        if not self._takes_scan_answer(worker):
            return
        try:
            if self._progress is not None:
                self._progress.finish()
            line = f"Scan error: {error_msg}"
            self._log.log(line, "error")
            # Only a scan the user started shows a dialog; the start scan and the follow-up scans stay log-only
            if self._scan_title is not None:
                self._notify(self._scan_title, [line], "error")
            if self._startup_pending:
                self._log.log(
                    "Startup scan failed, so the ticks were not read from the project's library lists; "
                    "a Rescan starts with every library unticked "
                    "(restart the app to read them).",
                    "info",
                )
            pending = self._pending_post_install
            if pending is not None and pending.scan_started:
                self._finish_post_install(None)
            if self._pending_migration and self._migration_scan_started:
                # The wait for this scan ends here too: nothing stays locked for a window that may be closed, and a later
                # Rescan writes no library lists. Generate Tables in the migration window scans again first
                self._pending_migration = self._migration_scan_started = self._generate_after_scan = False
                self._migration_scan_failed = True
                text = (
                    f"The scan after the migration failed ({error_msg}), so the new libraries are not listed yet. "
                    "Press Generate Tables to scan again."
                )
                if self._migration_dialog is not None:
                    self._log.log(text, "error")
                    self._set_migration_status(text, Severity.ERROR)
        finally:
            self._finish_scan()

    def _apply_post_install_selection(self, result: ScanResult, pending: _PostInstall):
        """Check the freshly installed library in the new scan result (POST-01, D-16).

        Matches by rel_path only. A selected same-nickname peer elsewhere is unchecked so
        one library per nickname stays selected. A library the scan does not list is skipped.
        """
        for libs, rel_path in (
            (result.symbol_libs, pending.sym_rel_path),
            (result.footprint_libs, pending.fp_rel_path),
        ):
            if rel_path is None:
                continue
            by_path = {lib.rel_path: lib for lib in libs}
            lib = by_path.get(rel_path)
            if lib is None:
                continue
            lib.selected = True
            for peer_path in lib.collision_peers:
                peer = by_path.get(peer_path)
                if peer is not None and peer.selected:
                    peer.selected = False
                    self._log.log(
                        f"Unchecked {peer.rel_path}: {pending.library} was just installed "
                        "and has the same nickname",
                        "info",
                    )

    def _finish_post_install(self, result: ScanResult | None):
        """Last post-install step: reveal the library, then tables or a Generate hint.

        Runs after the selection step, whether the rescan succeeded (result) or failed
        (None): the table entries come from the install plan, not from the scan. Only the
        installed library's own entries are written, never the tree's ungenerated
        selection (D-17), so write_project_tables is deliberately not used here.
        """
        pending, self._pending_post_install = self._pending_post_install, None
        self._refresh_library_actions()
        self._refresh_catalog_block()
        if pending is None:
            return
        library = pending.library

        # The Result view's rows follow each step (D-16); the dialog may already be closed
        if result is None:
            self._set_import_status("library_list", "Rescan failed - see the log", Severity.ERROR)
        else:
            self._tree.reveal(pending.sym_rel_path, pending.fp_rel_path)
            if any(lib.rel_path == pending.sym_rel_path for lib in result.symbol_libs):
                self._set_import_status("library_list", f"Updated; {library} is selected", Severity.SUCCESS)
            else:
                self._set_import_status(
                    "library_list", f"Updated; {library} was not found in the scan", Severity.WARNING
                )

        problems, warnings = self._install_tables(pending)
        if pending.checkout_text is not None:
            warnings.append(pending.checkout_text)
        # One dialog for the whole table step (A4): a refusal or a failed write at its level, else the
        # done-with-a-warning sentences; the rows and the log lines are already set. A replace titles the dialog of a
        # real problem Replace Part and opens none for a warning: its rows and the log carry those lines (UI-SPEC section 10)
        title = "Replace Part" if pending.replaced else "Install Part"
        if problems:
            self._notify(title, [issue.text for issue in problems] + warnings, notify.level_for(problems))
        elif warnings and not pending.replaced:
            self._notify(title, warnings, "warning", done=True)
        if pending.replaced:
            # the replace changed Custom (and may have deleted files): the Commit Changes count is read again, also while
            # the import window is still open
            self._refresh_git_state()
        # The path variables are offered after the dialog, like Generate: after every table write, never silently
        if pending.sync_path_vars:
            self._sync_path_vars()

    def _install_tables(self, pending: _PostInstall) -> tuple[list[Issue], list[str]]:
        """The table step of Install Part: set the Library tables row and the Generate hint, write what must be written.

        Returns the refusal or ERROR Issues of the step and the sentences of a step that is done with a warning
        (the shadowing line, a name clash, the library left out of the lists), in that order. Every row update and
        log line is made here. The shared project check (Phase 18, D-02, D-04, D-05) runs only before a write that
        adds or repoints a row (WR-04): a refusal writes nothing, makes no backup and asks nothing; the part stays
        installed and the row says why no list was written.
        """
        library = pending.library
        footprint = (
            (pending.footprint_library, pending.fp_rel_path)
            if pending.footprint_library and pending.fp_rel_path
            else None
        )
        warnings: list[str] = []

        if pending.new_library:
            with self._busy_cursor():
                check = kicad_project.check_write(
                    self._dest_text(), global_folders=self._global_folders(),
                )
            if check.issue is not None:
                self._log_issues([check.issue])
                self._set_import_status("tables", check.issue.text, check.issue.severity)
                return [check.issue], warnings
            # The footprint library's entry is offered whenever it is a folder of this repo, new or not,
            # so a shared Atomic_Footprints missing from fp-lib-table is added (WR-05); add_project_entries
            # leaves a table that already lists it unchanged
            added = add_project_entries(
                check.state.folder,
                symbol=(library, pending.sym_rel_path) if pending.new_symbol_lib else None,
                footprint=footprint,
                repo_root=self._root,
                stock=self._stock_descriptions(),
            )
            issues = added.issues
            self._log_issues(issues)
            text, severity = self._tables_outcome(issues)
            text, severity, shadow = self._after_install_write(check.state, added, text, severity)
            self._set_import_status("tables", text, severity)
            if shadow is not None:
                warnings.append(shadow.text)
            warnings.extend(self._clash_texts(issues))
            pending.sync_path_vars = True
            return [issue for issue in issues if issue.severity is Severity.ERROR], warnings

        # An existing library is never added here (D-04): a stale entry is repointed, a clash is warned about,
        # and a library the tables lack keeps the Generate hint. The libraries the tables must list are the
        # symbol library and the footprint library when it is a folder of this repo (one outside the repo is
        # never in fp-lib-table, D-16). With no project in the box there are no lists to look at: nothing is
        # written, nothing is refused and the row keeps "Not needed: existing libraries".
        state = kicad_project.resolve(self._dest_text(), self._global_folders())
        if state.kind != kicad_project.PROJECT:
            return [], warnings
        entries = dict(
            symbol=(library, pending.sym_rel_path), footprint=footprint, repo_root=self._root,
            add_missing=False, stock=self._stock_descriptions(),
        )
        # A dry run reads the two small lists once, at the end of an install the user started, like the install's
        # own write (an accepted user-initiated exception to WR-02, which is about the box handlers): it writes,
        # backs up and creates nothing, and names the rows a real call would repoint
        looked = add_project_entries(state.folder, dry_run=True, **entries)
        result = looked
        project = state
        if looked.sym_written or looked.fp_written:
            with self._busy_cursor():
                check = kicad_project.check_write(self._dest_text(), global_folders=self._global_folders())
            if check.issue is not None:
                self._log_issues([check.issue])
                self._set_import_status("tables", check.issue.text, check.issue.severity)
                return [check.issue], warnings
            project = check.state
            result = add_project_entries(project.folder, **entries)
        issues = result.issues
        not_listed = {issue.text for issue in issues if issue.code == "table.not_listed"}
        missing = [
            name for name, table in (
                (library, "sym-lib-table"), (pending.footprint_library, "fp-lib-table"),
            )
            if f"{table} does not list {name}" in not_listed
        ]
        self._log_issues([issue for issue in issues if issue.code != "table.not_listed"])
        if any(
            issue.severity is Severity.ERROR
            or issue.code in ("table.entry_updated", "table.path_clash", "table.external_clash")
            for issue in issues
        ):
            text, severity = self._tables_outcome(issues)
            text, severity, shadow = self._after_install_write(project, result, text, severity)
            self._set_import_status("tables", text, severity)
            if shadow is not None:
                warnings.append(shadow.text)
        warnings.extend(self._clash_texts(issues))
        if any(issue.code == "table.entry_updated" for issue in issues):
            pending.sync_path_vars = True
        if missing:
            names = " and ".join(dict.fromkeys(missing))
            two = len(set(missing)) > 1
            hint = (
                f"{names} {'are' if two else 'is'} not in the library tables. "
                f"Press Generate Tables to add {'them' if two else 'it'}."
            )
            self._log_issues([Issue(Severity.WARNING, "import.not_in_tables", hint)])
            self._set_import_status("generate_hint", f"⚠ {hint}", Severity.WARNING)
            warnings.append(hint)
        return [issue for issue in issues if issue.severity is Severity.ERROR], warnings

    @staticmethod
    def _clash_texts(issues: list[Issue]) -> list[str]:
        """The sentences of the name clashes among the Issues of a table write (a row left out of the lists)."""
        return [issue.text for issue in issues if issue.code in ("table.path_clash", "table.external_clash")]

    def _after_install_write(self, project: kicad_project.ProjectState, added: AddResult,
                             text: str, severity: Severity) -> tuple[str, Severity, Issue | None]:
        """After Install Part wrote or repointed a row: remember the project and name a shadowed global library.

        Nothing happens when no row changed. The shadowing line (D-12, TBL-07) is logged as a warning and appended
        to the Library tables row after a space, which raises the row to a warning. Returns the row's text and
        severity, and the shadowing Issue (None when there is none).
        """
        if not (added.sym_written or added.fp_written):
            return text, severity, None
        self._remember_project(project)
        shadow = kicad_project.shadow_issue(kicad_project.shadowed_names(
            added.sym_written, added.fp_written, self._global_folders(),
        ))
        if shadow is None:
            return text, severity, None
        self._log_issues([shadow])
        return f"{text} {shadow.text}", Severity.WARNING, shadow

    def _set_import_status(self, row: str, text: str, severity: Severity):
        """Update a status row of the Result view; nothing happens once the dialog is closed."""
        dialog = self._import_dialog
        if dialog is not None:
            dialog.set_post_install_status(row, text, severity)

    @staticmethod
    def _tables_outcome(issues: list[Issue]) -> tuple[str, Severity]:
        """The Library tables row of the Result view, from the Issues of add_project_entries (D-17).

        Used for a new library and, when a table was repointed or a name clashed, for an
        existing one. A clash makes the row a warning; a repoint makes it a success.
        """
        errors = [issue for issue in issues if issue.severity is Severity.ERROR]
        if errors:
            return errors[0].text, Severity.ERROR
        for issue in issues:
            if issue.code == "table.entries_added":
                return issue.text, Severity.SUCCESS
        warned = any(issue.severity is Severity.WARNING for issue in issues)
        parts = [
            issue.text for issue in issues
            if issue.code in (
                "table.entry_added", "table.entry_updated", "table.already_listed",
                "table.path_clash", "table.external_clash",
            )
        ]
        text = "; ".join(parts) or "Library tables checked"
        if warned:
            return text, Severity.WARNING
        if any(issue.code == "table.entry_updated" for issue in issues):
            return text, Severity.SUCCESS
        return text, Severity.INFO

    def _import_refusal(self) -> str | None:
        """Why a drop cannot open the import window now, or None (D-19, T-13-40).

        A read of the library, a delete, the import or migration window, a running Pull, and the two windows with a Commit
        step of their own for the same Custom (22-REVIEW-UI WR-02). The catalog's work is said by _open_import.
        """
        if (
            self._reading() == "scan" or self._import_dialog is not None or self._migration_dialog is not None
            or self._delete_phase is not None
        ):
            return _DROP_BUSY_TEXT
        if self._pull_running():
            return self._moving_custom()
        if self._commit_changes_dialog is not None:
            return gitstate.BUSY_COMMIT
        return _DROP_DELETED_TEXT if self._deleted_dialog is not None else None

    def _import_busy(self) -> bool:
        return self._import_refusal() is not None

    def _refuse_busy_drag(self, event) -> bool:
        """Ignore a drag or drop while busy and say why; True when refused."""
        refusal = self._import_refusal()
        if refusal is None:
            return False
        event.ignore()
        self.statusBar().showMessage(refusal, 3000)
        return True

    def dragEnterEvent(self, event):
        if self._refuse_busy_drag(event):
            return
        # Accept any URL drag so dropEvent can explain a refusal
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._import_busy() or not event.mimeData().hasUrls():
            event.ignore()
        else:
            event.acceptProposedAction()

    def dropEvent(self, event):
        # A scan can start between dragEnterEvent and the drop
        if self._refuse_busy_drag(event):
            return
        urls = event.mimeData().urls()
        if len(urls) != 1:
            self._drop_ignored("Drop ignored: drop one .zip file or one folder at a time.")
            event.ignore()
            return
        url = urls[0]
        if not url.isLocalFile():
            self._drop_ignored(f"Drop ignored: '{url.fileName()}' is not a .zip file or a folder.")
            event.ignore()
            return
        path = Path(url.toLocalFile())
        if path.is_dir() or (path.is_file() and path.suffix.casefold() == ".zip"):
            event.acceptProposedAction()
            # The import window (or the information box it can show instead) comes once the drop has
            # ended, so the drag source is never held by a modal loop inside dropEvent (WR-01)
            QTimer.singleShot(0, self, lambda p=path: self._open_import(p))
            return
        self._drop_ignored(f"Drop ignored: '{path.name}' is not a .zip file or a folder.")
        event.ignore()

    def _drop_ignored(self, text: str):
        """A drop that opens nothing: its line in the log at once and one Import Part dialog (A4) after the drop.

        The dialog comes on the next turn of the event loop: a modal box inside dropEvent would hold the
        drag source (Explorer) until it is closed (WR-01). The caller ignores the event right after.
        """
        self._log.log(text, "warning")
        QTimer.singleShot(0, self, lambda: self._notify(_IMPORT_TITLE, [text], "warning"))

    def _open_import(self, path: Path | None = None):
        """Open the Import Part dialog, optionally with a package already chosen."""
        if self._closing:
            return  # a drop opens the window on the next turn of the event loop
        if self._migration_dialog is not None:
            text = "Close the migration window before importing."
            self._log.log(text, "info")
            self._notify(_IMPORT_TITLE, [text], "info")
            return
        refusal = self._import_refusal()
        if refusal is not None:
            self.statusBar().showMessage(refusal, 3000)
            return
        if self._catalog_busy():
            self._log.log(_WAIT_FOR_CATALOG, "info")
            self._notify(_IMPORT_TITLE, [_WAIT_FOR_CATALOG], "info")
            return
        dialog = ImportDialog(
            self._root,
            RepoLayout.for_repo(self._root),
            kicad_fp_dir=self._kicad_fp_dir,
            package_path=path,
            core=IMPORT_CORE,
            backup_root=IMPORT_BACKUP_ROOT,
            atomic_backup_root=ATOMIC_BACKUP_ROOT,
            show_guide=self.show_guide,
            identity_core=IDENTITY_CORE,
            parent=self,
        )
        dialog.installed.connect(self._on_import_installed)
        dialog.issues_logged.connect(self._log_issues)
        dialog.atomic_fixes_applied.connect(self._on_atomic_fixes_applied)
        dialog.finished.connect(self._on_import_dialog_finished)
        dialog.leave_cancelled.connect(self._on_dialog_leave_cancelled)
        self._import_dialog = dialog
        self._refresh_library_actions()
        self._refresh_catalog_block()
        dialog.open()

    def _on_dialog_leave_cancelled(self):
        """Cancel in the dialog's Finishing strip: this window forgets its own pending close too."""
        self._close_after_dialog = False

    def _on_import_dialog_finished(self, _result: int):
        dialog, self._import_dialog = self._import_dialog, None
        if dialog is not None:
            dialog.deleteLater()
        self._refresh_library_actions()
        self._refresh_catalog_block()
        # A part imported and not committed (the window closed without Commit) is counted by the button (D-03)
        self._refresh_git_state()
        if self._close_after_dialog:
            self._close_after_dialog = False
            QTimer.singleShot(0, self.close)
        elif dialog is not None and dialog.files_unsure():
            self._rescan_own()  # a failed install could not put every file back: show what Custom holds now

    def _open_atomic_check(self, focus: tuple[str, str] | None = None):
        """Open Check Atomic Parts on the last scan; it never scans or checks on the GUI thread (D-12)."""
        if self._closing or self._refuse_while_reading(_ATOMIC_TITLE):
            return
        if self._atomic_dialog is not None:
            self._atomic_dialog.raise_()
            self._atomic_dialog.activateWindow()
            return
        if self._scan_result is None:
            self._log.log(_NO_SCAN_RESULT_TEXT, "info")
            self._notify(_ATOMIC_TITLE, [_NO_SCAN_RESULT_TEXT], "info")
            return
        dialog = AtomicCheckDialog(
            self._scan_result,
            self._root,
            focus=focus,
            backup_root=ATOMIC_BACKUP_ROOT,
            parent=self,
        )
        dialog.applied.connect(self._on_atomic_fixes_applied)
        dialog.issues_logged.connect(self._log_issues)
        dialog.finished.connect(self._on_atomic_dialog_finished)
        self._atomic_dialog = dialog
        self._refresh_library_actions()
        dialog.open()

    def _on_symbol_activated(self, rel_path: str, name: str):
        """A marked symbol row was double-clicked in the tree: open the check on that symbol."""
        self._open_atomic_check(focus=(rel_path, name))

    def _on_atomic_fixes_applied(self, issues: list[Issue]):
        """Fixes were written: log them, then rescan so the fixed problems are gone (after the read that runs, if one does)."""
        self._log_issues(issues)
        self._scan_when_free()

    def _scan_when_free(self):
        """A full scan that must not be lost: now, or (quietly) when the read that runs has ended. That read started before
        the change the scan is for, so it can miss it."""
        if self._reading() is None:
            self._start_scan()
        else:
            self._full_scan_waiting = True

    def _on_atomic_dialog_finished(self, _result: int):
        dialog, self._atomic_dialog = self._atomic_dialog, None
        if dialog is not None:
            dialog.deleteLater()
        self._refresh_library_actions()

    # -- Delete Part (plan 22-18, D-13 to D-16) -------------------------------------------------------------------
    #
    # Phases of self._delete_phase: "planning" (plan_delete reads Custom off the GUI thread), "question" (the question is
    # open, nothing is written), "running" (apply_delete runs off the GUI thread: it cannot be stopped halfway, the close
    # of the window waits for it). In every phase the actions are locked as during a scan (_set_scan_running) and the
    # busy sentence of the Git rules is BUSY_DELETE, so no scan, import, migration, commit, pull or catalog job can start.

    def _open_delete_part(self):
        """Libraries > Delete Part...: the one selected part row of Custom."""
        self._request_delete_part(self._tree.selected_part())

    def _on_delete_part_requested(self, rel_path: str, name: str):
        """Delete Part... of the right-click menu on a part row of Custom."""
        self._request_delete_part((rel_path, name))

    def _delete_refusal(self, picked) -> str | None:
        """The tip the item has when it is disabled for this pick (a stale trigger is refused with it), or None."""
        item = gitstate.menu_states(self._git_state, busy=self._git_busy_reason(), part_selected=picked is not None)[
            gitstate.DELETE_PART
        ]
        return None if item.enabled else item.tip

    def _set_delete_phase(self, phase: str | None):
        """Move to a phase of the delete: the actions are locked like during a scan while it is set, free again at None."""
        self._delete_phase = phase
        self._set_scan_running(phase is not None)

    def _request_delete_part(self, picked: tuple[str, str] | None):
        refusal = self._delete_refusal(picked)
        if refusal is not None:
            self._log.log(refusal, "info")
            self._notify(_DELETE_TITLE, [refusal], "info")
            return
        rel_path, name = picked
        # The tree holds paths relative to the library folder (Custom/Symbols/...); the delete takes them relative to Custom
        custom_rel = rel_path.split("/", 1)[1] if "/" in rel_path else rel_path
        layout = RepoLayout.for_repo(self._root)
        root, config_base = self._root, CHECKOUT_CONFIG_BASE
        self._set_delete_phase("planning")

        def work():
            plan = delete_part.plan_delete(layout, custom_rel, name)
            checkout = None
            if not isinstance(plan, Issue):
                mismatch = checkout_mismatch(root, config_base=config_base)
                checkout = wrong_checkout_delete_warning(mismatch) if mismatch is not None else None
            return plan, checkout

        self._delete_task = run_in_background(
            work, self._on_delete_planned, lambda text, n=name: self._on_delete_crashed(n, text, planning=True),
            name="delete-plan",
        )

    def _on_delete_planned(self, value):
        self._delete_task = None
        if self._closing:
            return
        if self._close_after_delete:
            self._finish_delete_step()  # the window was asked to close while the plan was read: no question, nothing written
            return
        plan, checkout = value
        if isinstance(plan, Issue):
            # A refusal in plain words with its next step: one dialog, the same sentence in the log, nothing written
            self._log_issues([plan])
            self._notify(_DELETE_TITLE, [plan.text], notify.level_for([plan]))
            self._finish_delete_step()
            return
        self._set_delete_phase("question")
        can_undo = gitstate.undo_refusal(self._git_state) is None
        dialog = DeletePartDialog(plan, checkout_text=checkout, can_undo=can_undo, parent=self)
        self._delete_dialog = dialog
        dialog.finished.connect(lambda _result, d=dialog: self._on_delete_answered(d))
        centre_window(dialog, self)
        dialog.open()
        # KiCad open is an amber line that arrives when the check answers; nothing is refused for it (research D4)
        self._delete_kicad_check = run_in_background(
            lambda: kicad_running(), lambda names, d=dialog: self._on_delete_kicad_checked(d, names), lambda text: None,
            name="delete-kicad-check",
        )

    def _on_delete_kicad_checked(self, dialog: DeletePartDialog, names):
        self._delete_kicad_check = None
        if names and self._delete_dialog is dialog and shiboken6.isValid(dialog):
            dialog.set_kicad_open()

    def _on_delete_answered(self, dialog: DeletePartDialog):
        """The question was answered: only a click on Delete Part deletes; every other answer writes nothing and logs nothing."""
        if self._delete_dialog is dialog:
            self._delete_dialog = None
        if self._delete_kicad_check is not None:
            self._delete_kicad_check.cancel()
            self._delete_kicad_check = None
        plan, deleted = dialog.plan(), dialog.deleted()
        dialog.deleteLater()
        if not deleted:
            self._finish_delete_step()
            return
        self._set_delete_phase("running")
        self.statusBar().showMessage(delete_part.STATUS_DELETING.format(part=plan.part))
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        backup_root = DELETE_BACKUP_ROOT
        self._delete_task = run_in_background(
            lambda: delete_part.apply_delete(plan, backup_root=backup_root),
            lambda result: self._on_delete_done(result),
            lambda text, n=plan.part: self._on_delete_crashed(n, text, planning=False),
            name="delete-apply",
        )

    def _end_delete_run(self):
        """The delete job ended: the busy cursor and the status-bar message go."""
        self._delete_task = None
        QApplication.restoreOverrideCursor()
        self.statusBar().clearMessage()

    def _finish_delete_step(self):
        """The delete ended with nothing more to do here: the actions are free again, and a close that waited goes on."""
        self._set_delete_phase(None)
        self._close_if_asked_after_delete()

    def _close_if_asked_after_delete(self):
        if self._close_after_delete and self._delete_phase is None and self._deleted_dialog is None:
            self._close_after_delete = False
            QTimer.singleShot(0, self.close)

    def _on_delete_crashed(self, part: str, text: str, *, planning: bool):
        """The delete job itself broke (not a refusal): one error dialog and the same line in the log."""
        if not planning:
            self._end_delete_run()
        self._delete_task = None
        sentence = f"{part} could not be deleted: the delete stopped unexpectedly ({text}). Try Delete Part again after a Rescan."
        issue = Issue(Severity.ERROR, "delete.step_crashed", sentence)
        self._log_issues([issue])
        self._notify(_DELETE_TITLE, [sentence], "error")
        self._set_delete_phase(None)
        if not planning:
            self._rescan_own(on_done=self._close_if_asked_after_delete)  # what is on disk is not known: read Custom again
        else:
            self._close_if_asked_after_delete()

    def _on_delete_done(self, result):
        self._end_delete_run()
        if not result.ok:
            # Every file is back, or the first sentence says that some are not: one dialog with it, the same in the log
            first = result.issues[0]
            self._log_issues(list(result.issues))
            self._notify(_DELETE_TITLE, [first.text], notify.level_for([first]))
            self._set_delete_phase(None)
            if first.code == "delete.not_restored":
                # the trees would still show what was there before: Custom is read again (22-REVIEW WR-02)
                self._rescan_own(on_done=self._close_if_asked_after_delete)
                return
            self._refresh_git_state()
            self._close_if_asked_after_delete()
            return
        plan = result.plan
        issues = list(result.issues)
        if result.backup_dir is not None:  # the log keeps where the copy is after the Part Deleted window has closed (T-22-58)
            text = delete_part.deleted_summary(len(result.removed), len(plan.kept), result.backup_dir)
            issues.append(Issue(Severity.INFO, "delete.backup", text))
        if plan.last_part:
            issues.append(Issue(Severity.WARNING, "delete.library_gone", delete_part.library_status_text(plan)))
        self._log_issues(issues)
        self._set_delete_phase(None)
        # Custom is read again quietly (no Loading Libraries window, the ticks kept); its end counts the commit again
        self._rescan_own(on_done=lambda: self._after_delete_rescan(result))

    def _after_delete_rescan(self, result):
        """Custom was read again: the Part Deleted window opens, unless the window is closing."""
        if self._closing:
            return
        if self._close_after_delete:
            self._close_after_delete = False
            QTimer.singleShot(0, self.close)
            return
        text = self._check_checkout("delete")  # D-26: logs the sentence itself; the result shows it too
        dialog = PartDeletedDialog(
            result, self._kicad_fp_dir, core=DELETE_CORE, identity_core=IDENTITY_CORE, show_guide=self.show_guide,
            checkout_text=text, parent=self,
        )
        dialog.issues_logged.connect(self._log_issues)
        dialog.atomic_check_requested.connect(lambda rel, name: self._open_atomic_check((rel, name)))
        dialog.finished.connect(lambda _result, d=dialog: self._on_part_deleted_closed(d))
        self._deleted_dialog = dialog
        centre_window(dialog, self)
        dialog.open()

    def _on_part_deleted_closed(self, dialog: PartDeletedDialog):
        if self._deleted_dialog is dialog:
            self._deleted_dialog = None
        dialog.deleteLater()
        self._refresh_git_state()  # a commit (or none) changed the count
        self._close_if_asked_after_delete()

    def _git_busy_reason(self) -> str | None:
        """The first of the four busy sentences that applies (UI-SPEC section 1, rules 4 to 7): scan, import window,
        migration window, catalog work; None when the window is idle. A delete in any phase comes first (plan 22-18)."""
        if self._delete_phase is not None:
            return gitstate.BUSY_DELETE
        reading = self._reading()
        if self._scan_running or reading == "scan":
            return gitstate.BUSY_SCAN
        if self._import_dialog is not None or self._pending_post_install is not None:
            return gitstate.BUSY_IMPORT
        if self._migration_dialog is not None or self._pending_migration:
            return gitstate.BUSY_MIGRATION
        if reading == "catalog" or self._catalog_busy():
            return gitstate.BUSY_CATALOG
        return self._moving_custom()  # the files of Custom are being brought to another version

    def _pull_busy_reason(self) -> str | None:
        """Why Pull must wait: the four busy sentences, a running pull, or the Commit Changes window being open."""
        reason = self._git_busy_reason()
        if reason is None and self._commit_changes_dialog is not None:
            return gitstate.BUSY_COMMIT
        return reason

    def _commit_changes_refusal(self) -> str | None:
        """Why Commit Changes cannot open right now: the tip the rule list gives its item when it is disabled, or None."""
        state = gitstate.menu_states(self._git_state, busy=self._git_busy_reason())[gitstate.COMMIT_CHANGES]
        return None if state.enabled else state.tip

    def _open_commit_changes(self):
        """Open the Commit Changes window, refusing like Import Part while busy; one window at a time."""
        refusal = self._commit_changes_refusal()
        if refusal is not None:
            self._log.log(refusal, "info")
            self._notify(_COMMIT_TITLE, [refusal], "info")
            return
        if self._commit_changes_dialog is not None:
            self._commit_changes_dialog.raise_()
            self._commit_changes_dialog.activateWindow()
            return
        dialog = CommitChangesDialog(
            self._root,
            self._kicad_fp_dir,
            core=COMMIT_CHANGES_CORE,
            show_guide=self.show_guide,
            atomic_backup_root=ATOMIC_BACKUP_ROOT,
            identity_core=IDENTITY_CORE,
            parent=self,
        )
        dialog.issues_logged.connect(self._log_issues)
        dialog.atomic_fixes_applied.connect(self._on_atomic_fixes_applied)
        dialog.finished.connect(self._on_commit_changes_finished)
        dialog.committed.connect(lambda _outcome: self._refresh_git_state())
        self._commit_changes_dialog = dialog
        centre_window(dialog, self)
        dialog.open()

    def _on_commit_changes_finished(self, _result: int):
        dialog, self._commit_changes_dialog = self._commit_changes_dialog, None
        if dialog is not None:
            dialog.deleteLater()
        self._refresh_git_state()  # a commit (or a part left out of it) changed the count
        if self._close_after_commit_changes:
            self._close_after_commit_changes = False
            QTimer.singleShot(0, self.close)

    def _open_git_identity(self):
        """Open the Git Name and Email window (rules 1 to 3 only); one window at a time. A refused trigger is ignored silently."""
        item = gitstate.menu_states(self._git_state, busy=self._git_busy_reason())[gitstate.GIT_IDENTITY]
        if not item.enabled:
            return
        if self._git_identity_dialog is not None:
            self._git_identity_dialog.raise_()
            self._git_identity_dialog.activateWindow()
            return
        self._git_identity_dialog = open_identity_window(
            self._root, self, core=IDENTITY_CORE, show_guide=self.show_guide,
            on_log=self._log_issues, on_closed=self._on_git_identity_closed,
        )

    def _on_git_identity_closed(self):
        self._git_identity_dialog = None
        self._refresh_git_state()  # a commit that could not be signed before may be possible now

    def _open_remote(self):
        """Open the Remote window (rules 1 to 3 only); one window at a time. A refused trigger is ignored silently."""
        item = gitstate.menu_states(self._git_state, busy=self._git_busy_reason())[gitstate.REMOTE]
        if not item.enabled:
            return
        if self._remote_dialog is not None:
            self._remote_dialog.raise_()
            self._remote_dialog.activateWindow()
            return
        # Check Address is the one network function of this window; it runs only after a press on that button (D-08)
        core = REMOTE_CORE if REMOTE_CORE is not None else RemoteCore(check_online=gitsync.check_address_online)
        self._remote_dialog = open_remote_window(
            self._root, self, core=core, show_guide=self.show_guide,
            on_log=self._log_issues, on_closed=self._on_remote_closed,
        )
        self._remote_dialog.remote_changed.connect(self._drop_sync_counts)

    def _on_remote_closed(self):
        self._remote_dialog = None
        self._refresh_git_state()  # the menu tip names the remote: read it again (local settings only, no network)

    def _drop_sync_counts(self):
        """The remote or the folder changed: what the last Check Remote found says nothing about the new one."""
        self._sync_counts = None
        self._sync_counts_remote = None
        self._refresh_git_controls()  # Push goes back to its plain text

    def _open_check_remote(self):
        """Open the Check Remote step window and ask the remote (D-08: only here). A refused trigger is ignored silently."""
        self._open_sync_step(gitstate.CHECK_REMOTE, "check", count=None)

    def _open_push(self):
        """Open the Push step window and send the commits (D-08: only here). A refused trigger is ignored silently.

        The window's heading names the number of commits when the last Check Remote (and the commits since) gave one; the
        push counts them again itself and tells the window, so a count is never guessed here.
        """
        counts = self._sync_counts
        self._open_sync_step(gitstate.PUSH, "push", count=counts.ahead if counts is not None and counts.ahead > 0 else None)

    def _open_pull(self):
        """Open the Pull step window and bring the remote's commits into Custom (D-08: only here).

        A press while the item is disabled (a test, a stale trigger) is refused with an information dialog titled Pull
        whose sentence is the item's tip and the log line (UI-SPEC section 1).
        """
        self._open_sync_step(gitstate.PULL, "pull", count=None)

    def _open_sync_step(self, key: str, action: str, *, count: int | None):
        item = gitstate.menu_states(self._git_state, busy=self._pull_busy_reason(), counts=self._sync_counts)[key]
        if not item.enabled:
            if key == gitstate.PULL and self._sync_dialog is not None:
                self._sync_dialog.raise_()  # a step window is already open (the running pull makes the item wait): show it
                self._sync_dialog.activateWindow()
            elif key == gitstate.PULL:
                self._log.log(item.tip, "info")
                self._notify(_PULL_TITLE, [item.tip], "info")
            return
        if self._sync_dialog is not None:
            self._sync_dialog.raise_()
            self._sync_dialog.activateWindow()
            return
        state = self._git_state
        host = (state.remote_host if state is not None else None) or "the remote"
        scope = ""
        if action == "push" and state is not None and state.remote and state.branch:
            scope = gittexts.push_scope(state.remote, state.branch)  # what is sent and where, for a user new to Git
        self._sync_dialog = open_step_window(
            self._root, self, action, host=host, count=count, scope=scope, core=SYNC_CORE,
            on_outcome=self._on_sync_outcome, on_closed=self._on_sync_closed,
        )
        self._refresh_after_step()

    def _on_sync_outcome(self, outcome):
        """One step ended: the sentence goes to the log at its level; what the step learned about the two sides is kept.

        A good answer (and a push the remote refused because it has news) is kept as the counts. A push that ended after
        its commits began to be sent says it does not know what the remote holds, so what was kept is forgotten: Push
        goes back to its plain text until the next Check Remote.
        """
        if self._closing:
            return  # the window closed over a step that was just ending (close_now drops it too)
        self._refresh_after_step()  # the step has ended: what a running Pull blocked is free (a read below locks it again)
        if outcome.level == Severity.ERROR:
            level = "error"
        elif outcome.level == Severity.WARNING:
            level = "warning"
        elif outcome.level == Severity.SUCCESS:
            level = "success"
        else:
            level = "info"
        self._log.log(outcome.text, level)
        # the second line of a Pull (the window shows it too): a file somebody saved meanwhile, an update Git did not end well
        if outcome.note and outcome.kind in gitsync.PULL_KINDS:
            self._log.log(outcome.note, "warning")
        sync = self._sync_dialog
        is_pull = outcome.kind in gitsync.PULL_KINDS or (sync is not None and sync.action == gittexts.STEP_PULL)
        if getattr(outcome, "uncertain", False):
            self._drop_sync_counts()
            self._refresh_git_controls()
            return
        # An answer that learned both counts (a check, a good push or pull, a refusal that asked the remote) keeps them
        has_counts = outcome.ahead is not None and outcome.behind is not None
        if has_counts:
            self._sync_counts = SyncCounts(outcome.host, outcome.branch, outcome.tip, outcome.ahead, outcome.behind)
            state = self._git_state
            self._sync_counts_remote = state.remote if state is not None else None
            self._refresh_git_controls()
            if outcome.ok:
                self.statusBar().showMessage(outcome.text, 5000)
        if is_pull:
            self._after_pull(outcome, sync)

    def _after_pull(self, outcome, dialog):
        """A Pull (or the undo of a commit) ended, whatever its outcome (UI-SPEC section 2): read again what Custom holds
        that is not committed. dialog is the window that shows the result.

        When files of Custom changed (a good update, or one that stopped halfway with files it could not put back) Custom is
        read again quietly first, so the trees show the new parts with the ticks kept; its end counts again, and then the
        lines that follow an update are added (the parts that no longer pass the atomic rule, the wrong checkout). Nothing
        is read again for a refusal, a failure that was undone or an update that wrote nothing, but the count is read
        again for every one of them, and nothing here contacts the remote.
        """
        if outcome.kind == gitsync.UPDATE_HALFWAY or (outcome.kind in (gitsync.PULLED, gitsync.UNDONE) and outcome.files):
            before = self._failing_parts()
            self._pull_brought = True  # until this read has ended, a new library the project's lists name is ticked
            self._rescan_own(on_done=lambda: self._add_lines_after_pull(outcome, before, dialog))
        else:
            self._refresh_git_state()

    def _failing_parts(self) -> dict[tuple[str, str], str]:
        """{(library path, part name): part name} of every part of an atomic library that fails the rule, in the last scan."""
        result = self._scan_result
        if result is None:
            return {}
        return {
            (lib.rel_path, entry.name): entry.name
            for lib in result.symbol_libs if lib.atomic for entry in lib.symbols if entry.failing
        }

    def _add_lines_after_pull(self, outcome, before, dialog):
        """After the read of Custom that follows an update: the parts that fail the atomic rule now and did not before (a
        footprint or 3D model the other side deleted while a part still uses it), then the wrong-checkout sentence (D-26).

        Nothing is undone for them. The lines go to the log and, while the window of this Pull or undo is still open, under
        its result; a window that was closed gets the log only.
        """
        after = self._failing_parts()
        names = sorted({name for key, name in after.items() if key not in before}, key=str.casefold)
        undo = outcome.kind == gitsync.UNDONE
        shown = dialog if dialog is not None and dialog in (self._sync_dialog, self._history_dialog) else None
        if names:
            text = gittexts.parts_no_longer_pass(len(names), names, after="undo" if undo else "update")
            self._log.log(text, "warning")
            if shown is not None:
                shown.add_result_line(text, Severity.WARNING)
        if undo or outcome.kind == gitsync.PULLED:
            text = self._check_checkout("undo" if undo else "install")  # logs the sentence itself
            if text and shown is not None:
                shown.add_result_line(text, Severity.WARNING)

    def _on_sync_closed(self):
        self._sync_dialog = None
        if not self._closing:
            self._refresh_after_step()

    def _open_history(self):
        """Open the History window (rules 1 to 3 only); one window at a time. A refused trigger is ignored silently."""
        item = gitstate.menu_states(self._git_state, busy=self._git_busy_reason())[gitstate.HISTORY]
        if not item.enabled:
            return
        if self._history_dialog is not None:
            self._history_dialog.raise_()
            self._history_dialog.activateWindow()
            return
        root, config_base = self._root, CHECKOUT_CONFIG_BASE

        def checkout_text() -> str | None:
            mismatch = checkout_mismatch(root, config_base=config_base)
            return wrong_checkout_undo_warning(mismatch) if mismatch is not None else None

        undo = UndoCore(
            plan=lambda folder, commit: gitundo.plan_undo(folder, commit),
            undo=lambda folder, commit: gitundo.undo_commit(folder, commit),
            refusal=lambda: gitstate.undo_refusal(self._git_state, self._pull_busy_reason()),
            has_remote=lambda: self._git_state is not None and bool(self._git_state.remote),
            checkout_text=checkout_text,
            kicad_running=lambda: kicad_running(),
        )
        self._history_dialog = open_history_window(
            self._root, self, core=HISTORY_CORE, undo=undo, show_guide=self.show_guide,
            on_log=self._log_issues, on_closed=self._on_history_closed,
        )
        self._history_dialog.undo_started.connect(self._refresh_after_step)  # the app is locked as for a Pull
        self._history_dialog.undo_ended.connect(self._on_undo_ended)

    def _on_undo_ended(self, outcome):
        """The undo of a commit ended (plan 22-31): the window shows the result; the log, the trees and the counts follow.

        What comes after a Pull that changed files comes here too, by the same code. outcome is None when the step broke: what
        it did is not known, so Custom is read again (the window has logged its sentence).
        """
        if self._closing:
            return
        self._refresh_after_step()
        if outcome is not None:
            self._log_issues([Issue(outcome.level, "git.undo", outcome.text)])
            if outcome.note:
                self._log_issues([Issue(Severity.WARNING, "git.undo_note", outcome.note)])
        if self._close_after_undo:  # the window was asked to close meanwhile: the next start reads the files
            self._close_after_undo = False
            QTimer.singleShot(0, self.close)
        elif outcome is None:
            self._rescan_own()
        else:
            self._after_pull(outcome, self._history_dialog)

    def _on_history_closed(self):
        self._history_dialog = None  # an undo has had its counts read again when it ended

    def _open_migration(self):
        """Open the migration window, refusing while busy or with nothing to migrate (D-13)."""
        if self._closing or self._refuse_while_reading(_MIGRATE_TITLE):
            return
        if self._import_dialog is not None:
            text = "Close the import window before migrating."
            self._log.log(text, "info")
            self._notify(_MIGRATE_TITLE, [text], "info")
            return
        if self._catalog_busy():
            self._log.log(_WAIT_FOR_CATALOG, "info")
            self._notify(_MIGRATE_TITLE, [_WAIT_FOR_CATALOG], "info")
            return
        if self._migration_dialog is not None:
            self._migration_dialog.raise_()
            self._migration_dialog.activateWindow()
            return
        reason = migration_reason(RepoLayout.for_repo(self._root))
        if reason is None:
            self._log.log(_NOTHING_TO_MIGRATE, "info")
            self._notify(_MIGRATE_TITLE, [_NOTHING_TO_MIGRATE], "info")
            return
        dialog = MigrationDialog(
            self._root, self._kicad_fp_dir, core=MIGRATION_CORE, identity_core=IDENTITY_CORE,
            show_guide=self.show_guide, parent=self,
        )
        dialog.issues_logged.connect(self._log_issues)
        dialog.help_requested.connect(lambda: self.show_guide(_MIGRATION_TOPIC))
        dialog.migrated.connect(self._on_migrated)
        dialog.generate_requested.connect(self._on_migration_generate)
        dialog.setup_chooser_requested.connect(self._on_setup_chooser)
        dialog.destination_changed.connect(self._on_migration_destination_changed)
        dialog.atomic_check_requested.connect(lambda rel, name: self._open_atomic_check((rel, name)))
        dialog.finished.connect(self._on_migration_dialog_finished)
        self._migration_dialog = dialog
        self._refresh_library_actions()
        self._refresh_catalog_block()
        self._mirror_destination()
        dialog.open()

    def _mirror_destination(self):
        """Show the KiCad project of the box in the migration Result view (it never owns one, TBL-04).

        A project gives "Name (folder)" and no note; any other state gives what the box holds and the note of that
        state, from the same resolved state as line A. While the box is being checked the view shows what the box
        holds and no note, never the answer for an older text.
        """
        dialog = self._migration_dialog
        if dialog is None:
            return
        state = self._project
        folder = str(state.folder) if state.folder is not None else ""
        if self._project_check is not None:
            dialog.set_destination(self._dest_combo.currentText(), None, folder=str(self._dest_path() or ""))
        elif state.kind == kicad_project.PROJECT:
            dialog.set_destination(state.display, None, folder=folder)
        elif state.kind == kicad_project.EMPTY:
            dialog.set_destination("", kicad_project.state_note(state))
        else:
            dialog.set_destination(self._dest_combo.currentText(), kicad_project.state_note(state), folder=folder)

    def _set_migration_status(self, text: str, severity: Severity):
        """Show an outcome under the Result view's buttons; nothing happens with no migration window."""
        dialog = self._migration_dialog
        if dialog is not None:
            dialog.set_result_status(text, severity)

    def _on_migration_destination_changed(self, folder: str):
        """Browse... in the Result view: the main window takes the project; the view shows it as soon as it is
        resolved (a project picked by file is known at once)."""
        self._use_destination(folder)

    def _on_migration_dialog_finished(self, _result: int):
        dialog, self._migration_dialog = self._migration_dialog, None
        if dialog is not None:
            dialog.deleteLater()
        self._refresh_migrate_action()
        self._refresh_library_actions()
        self._refresh_catalog_block()
        self._refresh_git_state()  # the migration (and its commit, if made) changed Custom
        if self._close_after_migration:
            self._close_after_migration = False
            QTimer.singleShot(0, self.close)

    def _on_migrated(self, result):
        """A migration committed: rescan quietly, then select the new Atomic_ libraries (D-24)."""
        self._pending_migration = True
        self._migration_scan_started = self._migration_scan_failed = False
        if self._reading() is None:
            self._start_scan(show_progress=False)
        # else: _start_waiting_read starts a fresh scan once the current read ends (post-install pattern)

    def _select_atomic_libraries(self, result: ScanResult) -> int:
        """Select every Atomic_ library of Custom so Generate Tables keeps them (D-24, P-01).

        Plural of _apply_post_install_selection: matches by source and nickname (the
        footprint library Atomic_Footprints is caught by the same is_atomic check), and
        unchecks a selected same-nickname peer so one library per nickname stays selected.
        """
        selected = 0
        for libs in (result.symbol_libs, result.footprint_libs):
            by_path = {lib.rel_path: lib for lib in libs}
            for lib in libs:
                if lib.source != OWN_DIR or not is_atomic(lib.nickname) or lib.selected:
                    continue
                lib.selected = True
                selected += 1
                for peer_path in lib.collision_peers:
                    peer = by_path.get(peer_path)
                    if peer is not None and peer.selected:
                        peer.selected = False
                        self._log.log(
                            f"Unchecked {peer.rel_path}: {lib.rel_path} is the Atomic_ "
                            "library kept selected",
                            "info",
                        )
        return selected

    def _on_import_installed(self, result, plan):
        """An install finished: rescan quietly and select the installed library."""
        text = self._check_checkout("install")
        if text is not None:
            self._set_import_status("checkout_hint", f"⚠ {text}", Severity.WARNING)
        root = plan.layout.repo_root
        # The footprint library is a repo folder only when it is the .pretty the plan writes; one
        # outside the repo (an official KiCad library) is never added to fp-lib-table (D-16)
        in_repo = plan.footprint_library is not None and plan.footprint_library == plan.pretty_path.stem
        self._pending_post_install = _PostInstall(
            library=plan.library,
            symbol=plan.symbol_name,
            sym_rel_path=plan.symbol_lib_path.relative_to(root).as_posix(),
            new_symbol_lib=plan.new_symbol_lib,
            footprint_library=plan.footprint_library if in_repo else None,
            fp_rel_path=plan.pretty_path.relative_to(root).as_posix() if in_repo else None,
            new_footprint_lib=plan.new_footprint_lib and in_repo,
            checkout_text=text,
            replaced=bool(getattr(plan, "is_replace", False)),
        )
        if self._pending_post_install.replaced:
            self.statusBar().showMessage(replaced_text(plan.symbol_name, result.library), 5000)
        else:
            self.statusBar().showMessage(f"Installed {plan.symbol_name} into {result.library}", 5000)
        self._set_import_status("library_list", "Rescanning...", Severity.INFO)
        if self._pending_post_install.new_library:
            self._set_import_status("tables", "Updating...", Severity.INFO)
        else:
            self._set_import_status("tables", "Not needed: existing libraries", Severity.INFO)
        if self._reading() is None:
            self._start_scan(show_progress=False)
        # else: _start_waiting_read starts the post-install scan when the running read ends

    def _log_issues(self, issues: list[Issue]):
        for issue in issues:
            self._log.log_issue(issue)

    def _log_scan_issues(self, issues: list[Issue], scan: ScanResult):
        """Write a scan's lines to the log, one line per catalog library and kind instead of one per file.

        Only the log is shortened: the scan result keeps every issue, and the warning counts read the raw lines.
        """
        self._log_issues(summarize_catalog_lines(issues, scan, catalog_source_names(self._root)))

    def _populate_tree(self, result: ScanResult):
        """Fill both library trees, naming a catalog source by its catalog name (CAT-01)."""
        self._tree.populate(result, source_names=catalog_source_names(self._root))

    def _start_addon_read(self, then=None):
        """Read KiCad's add-on folder off the GUI thread and show its libraries read-only (D-41).

        The group is not part of the scan result: it never reaches the saved scan, the selection or Generate
        Tables. With no KiCad settings folder there is no group and nothing is logged. Only the newest read
        answers; a late answer, and any answer after close, is dropped. then runs once the newest read has
        answered (or failed); a read started meanwhile carries it over.
        """
        if self._closing:
            return
        if then is not None:
            self._addon_then.append(then)
        self._stop_addon_read()
        seq = self._addon_seq
        # What a footprint link may name besides the add-on folder's own libraries: the collection's (read in memory
        # here) and KiCad's stock ones (a folder read, so inside the task)
        collection_fp = {lib.nickname for lib in self._scan_result.footprint_libs} if self._scan_result else set()
        kicad_fp_dir = self._kicad_fp_dir
        cache = self._addon_cache
        # Asked on the GUI thread: a read that outlives its window must not ask QSettings for a path later
        store_folder = scan_cache_folder()

        def work():
            # Looked up at call time so tests can replace them; every folder read happens here, off the GUI thread
            setup = kicad_pcm.locate()
            if isinstance(setup, Issue):
                return None
            installed = kicad_pcm.read_installed(setup)
            names = {} if isinstance(installed, Issue) else {
                kicad_pcm.folder_id(item.identifier): item.name
                for item in installed.packages if item.package_type == "library"
            }
            known_fp = collection_fp | get_kicad_default_fp_nicknames(kicad_fp_dir)
            # The kept read of the last start is loaded once per add-on folder; neither it nor its saving is ever logged
            store = addon_read_store_file(store_folder, setup.third_party)
            cache.load_once(setup.third_party, lambda: scan_cache.load_addon_store(store, setup.third_party, cache))
            scan = scan_addons(setup.third_party, prefix=setup.lib_prefix, names=names, known_fp=known_fp, cache=cache)
            scan_cache.save_addon_store(store, setup.third_party, cache)
            return scan

        self._addon_read = run_in_background(
            work,
            lambda scan: self._on_addons_read(seq, scan),
            lambda text: self._on_addons_failed(seq, text),
            name="addon-folder-read",
        )

    def _stop_addon_read(self):
        """Drop the answer of a read that is still running and number the next one."""
        self._addon_seq += 1
        if self._addon_read is not None:
            self._addon_read.cancel()
            self._addon_read = None

    def _on_addons_read(self, seq: int, scan):
        if seq != self._addon_seq or self._closing:
            return
        self._addon_read = None
        self._tree.set_addons(scan)
        if scan is not None:
            # One line per package and kind, like a catalog library; the scan keeps every line
            self._log_issues(summarize_addon_lines(scan))
        self._run_addon_then()

    def _on_addons_failed(self, seq: int, text: str):
        if seq != self._addon_seq or self._closing:
            return
        self._addon_read = None
        # A bug in the read itself, not a missing folder (that gives no group): say so once
        self._log.log(f"Reading KiCad's add-on folder failed: {text}", "warning")
        self._run_addon_then()

    def _run_addon_then(self):
        """What waited for the add-on folder read (the end of a KiCad-way job's follow-up)."""
        waiting, self._addon_then = self._addon_then, []
        for step in waiting:
            step()

    def _check_checkout(self, after: str) -> str | None:
        """D-26: compare the library folder with the folder KiCad's KICAD_LIB_GITHUB names.

        `after` is "generate", "install", "delete" or "undo"; a mismatch never blocks any of them --
        the write already happened. Returns the warning text, or None when there is
        nothing to compare (no variable, no config, or an unreadable config). Logged
        once as a WARNING either way; only "generate" shows or hides the banner above
        the library tree, since Install Part and Delete Part have their own result rows
        for it. "delete" has its own sentence: a delete here does not reach the folder
        KiCad reads, so the part stays visible in KiCad. So has "undo" (the undo of a commit).
        """
        mismatch = checkout_mismatch(self._root, config_base=CHECKOUT_CONFIG_BASE)
        if mismatch is None:
            if after == "generate":
                self._checkout_banner.hide()
            return None
        sentences = {"delete": wrong_checkout_delete_warning, "undo": wrong_checkout_undo_warning}
        text = sentences.get(after, wrong_checkout_warning)(mismatch)
        self._log_issues([Issue(Severity.WARNING, CHECKOUT_MISMATCH, text)])
        if after == "generate":
            self._checkout_label.setText(text)
            self._checkout_banner.show()
        return text

    def _question(self, title, text, buttons, default) -> QMessageBox.StandardButton:
        """A Yes/No question that blocks only the main window, so the User Guide stays usable."""
        box = QMessageBox(QMessageBox.Icon.Question, title, text, buttons, self._question_parent or self)
        box.setDefaultButton(default)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.exec()
        clicked = box.clickedButton()
        if clicked is None:
            return default
        return box.standardButton(clicked)

    # QMessageBox is used for About, for the sanctioned confirms below and, through _notify
    # (notify.show_outcome), for the outcome dialogs of actions the user started.
    # The confirm below is an intentional exception to the convention that messages go to the log:
    # the owner requires an explicit confirmation before KiCad's global settings change
    # (PROJECT.md Safety constraint: no write without a preview first). With KiCad closed it is the
    # Now / After dialog (PathVarsDialog, D-09); with KiCad open it is a three-button box (Retry, Change
    # anyway, Not now). Both are window-modal, so only the window they open over waits and the User
    # Guide stays usable (G-12-22).
    # The chooser setup's confirm (_confirm_chooser_changes, below) is the same sanctioned
    # exception for the pinned libraries and columns in KiCad's settings (D-17).
    def _confirm_path_var_changes(self, changes, names=()):
        # The step asks: a warning or an error after the answer is said in a dialog (WR-03). The question opens
        # over the window the step started from; its signature stays (the tests replace _exec_path_var_dialog)
        self._path_var_asked = True
        self._question_parent = self._live_origin()
        try:
            return self._ask_path_var_changes(changes, names)
        finally:
            self._question_parent = None

    def _ask_path_var_changes(self, changes, names):
        if names:
            return self._ask_kicad_open(changes, names)
        # KiCad is closed: the Now / After dialog (D-09), over the window the step started from. `changes` holds
        # only the rows that would change
        dialog = PathVarsDialog(
            changes,
            variant=QUESTION,
            folder=self._root_posix(),
            settings_file=self._kicad_settings_file_text(),
            libraries=self._catalog_var_owners(),
            parent=self._question_parent or self,
        )
        try:
            return self._exec_path_var_dialog(dialog)
        finally:
            dialog.deleteLater()

    def _root_posix(self) -> str:
        """The library folder with forward slashes, the form of the table's After values."""
        return str(self._root).replace("\\", "/")

    def _kicad_settings_file_text(self) -> str:
        """The kicad_common.json the step would write (the newest KiCad settings folder), or '' when none is found."""
        config_dir = find_kicad_config_dir(CHECKOUT_CONFIG_BASE)
        return str(config_dir / "kicad_common.json") if config_dir else ""

    def _catalog_var_owners(self) -> dict[str, tuple[str, str]]:
        """Each catalog path variable mapped to (its library's catalog name, that library's folder)."""
        record = catalog_manifest.load(self._root)
        if isinstance(record, Issue):
            return {}
        return catalog_names.path_var_owners(self._root, record)

    def _exec_path_var_dialog(self, dialog) -> bool:
        """Run the path-variables dialog over its parent and say whether Change Variables was clicked.

        The one seam the tests replace (tests/path_var_seam.py): window-modal, so only the window it opened
        over waits and the User Guide stays usable. True only after a click on Change Variables.
        """
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.exec()
        return dialog.changed()

    def _kicad_open_box(
        self, changes, names, *, intro: str | None = None, lines: list[str] | None = None,
        outro: str | None = None,
    ) -> tuple[QMessageBox, dict]:
        """The dialog for a change while KiCad is open, and the answer each button gives.

        `intro`/`lines`/`outro` default to the path-variable text (it says the change is separate
        from Install Part and Generate Tables, and what Change anyway does), so a caller that
        still passes only `changes`/`names` sees that dialog. A caller that already has formatted
        lines (the chooser confirm) passes `lines`, `intro` and `outro` itself and `changes` is unused.
        """
        if lines is None:
            lines = [
                f"{var}: {old if old else '(not set)'} -> {new}" for var, old, new in changes
            ]
        if intro is None:
            intro = f"{_PATH_VAR_SEPARATE} {_PATH_VAR_WOULD_CHANGE}"
        if outro is None:
            effect = _PATH_VAR_EFFECT.format(folder=self._root)
            outro = f"Change anyway changes them, and {effect}. {_KICAD_MAY_UNDO}"
        box = QMessageBox(self._question_parent or self)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("KiCad is open")
        box.setText(
            f"KiCad is open ({', '.join(names)}). {intro}\n\n"
            + "\n".join(lines)
            + f"\n\n{outro}"
        )
        retry = box.addButton("Retry", QMessageBox.ButtonRole.AcceptRole)
        anyway = box.addButton("Change anyway", QMessageBox.ButtonRole.DestructiveRole)
        not_now = box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(retry)
        box.setEscapeButton(not_now)
        return box, {
            retry: ConfirmAnswer.RETRY,
            anyway: ConfirmAnswer.WRITE,
            not_now: ConfirmAnswer.DECLINE,
        }

    def _ask_kicad_open(self, changes, names) -> ConfirmAnswer:
        box, answers = self._kicad_open_box(changes, names)
        box.exec()
        return answers.get(box.clickedButton(), ConfirmAnswer.DECLINE)

    def _sync_path_vars(self, origin=None, requested=False):
        """Offer the KiCad path variable change: check for a running KiCad first, off the GUI thread.

        `origin` is the window the step started from: the question and the dialog open over it. `requested`
        is the user-started flag (the catalog's Set Path Variables... and Settings > KiCad Path Variables...):
        such a step shows the Already-right variant when nothing would change and says every warning and error
        in a dialog; an offer that comes by itself asks only when a row would change and says only what follows
        its question.
        """
        if self._path_var_busy or self._closing:
            return
        self._path_var_busy = True
        self._path_var_origin = origin
        self._path_var_requested = requested
        self._path_var_asked = False
        self._refresh_library_actions()
        if requested and self._show_path_vars_already_right():
            return
        self._start_path_var_check()

    def _show_path_vars_already_right(self) -> bool:
        """The on-demand short cut of D-10: every covered row already matches, so say so and end the step.

        Reads KiCad's settings only (path_var_rows): no process check, no sync_kicad_path_vars call, no write,
        no backup. A settings file that cannot be read, or a row that would change, returns False and the
        normal step follows (the KiCad check, then the question or the logged refusal and its dialog). The step
        always ends, also when the dialog raises (WR-01), and the exception is raised again.
        """
        rows = path_var_rows(self._root, config_base=CHECKOUT_CONFIG_BASE, extra_vars=self._catalog_vars())
        if isinstance(rows, Issue) or rows.changes:
            return False
        dialog = PathVarsDialog(
            rows.rows,
            variant=ALREADY_RIGHT,
            folder=self._root_posix(),
            settings_file=str(rows.config_file),
            libraries=self._catalog_var_owners(),
            parent=self._live_origin() or self,
        )
        self._log.log(ALREADY_RIGHT_TEXT, "info")
        try:
            self._exec_path_var_dialog(dialog)
        finally:
            dialog.deleteLater()
            self._end_path_var_step()
            self._refresh_root_tag()
            self._refresh_library_actions()
            if self._catalog_finish_after_vars:
                self._end_catalog_finishing()
        return True

    def _live_origin(self):
        """The window the step started from while its Qt object still exists, else None.

        Qt is never handed a deleted window as a parent (WR-01): the migration or catalog window can be closed
        while the step's check runs, and a box built on it would raise inside the slot.
        """
        origin = self._path_var_origin
        if origin is not None and shiboken6.isValid(origin):
            return origin
        return None

    def _start_path_var_check(self):
        shown = self.statusBar().currentMessage()
        if shown != _CHECKING_KICAD_TEXT:  # a Retry looks again: keep the message the first look replaced
            self._status_before_check = shown
        self.statusBar().showMessage(_CHECKING_KICAD_TEXT)
        # kicad_running is looked up at call time so tests can replace the module attribute
        worker = TaskWorker(lambda progress: kicad_running(), parent=self)
        # Finished threads are never deleteLater'd, same rule as the import dialog's _reap
        self._path_var_workers.append(worker)
        self._path_var_check = worker
        worker.result.connect(self._on_path_var_check)
        worker.failed.connect(self._on_path_var_check_failed)
        worker.finished.connect(lambda w=worker: self._on_path_var_check_finished(w))
        worker.start()

    def _on_path_var_check_failed(self, text):
        # A failed check counts as KiCad closed, like kicad_running itself
        self._on_path_var_check([])

    def _on_path_var_check(self, names):
        # The check answered: its status-bar line goes and the message it replaced (if any) comes back; another
        # message set meanwhile stays
        if self.statusBar().currentMessage() == _CHECKING_KICAD_TEXT:
            if self._status_before_check:
                self.statusBar().showMessage(self._status_before_check, _STATUS_GIVEBACK_MS)
            else:
                self.statusBar().clearMessage()
            self._status_before_check = ""
        if self._close_after_check:
            self._end_path_var_step()
            if self._catalog_finish_after_vars:
                self._end_catalog_finishing()
            return
        try:
            names = list(names)
            issues = sync_kicad_path_vars(
                self._root,
                running=lambda: names,
                confirm=lambda changes: self._confirm_path_var_changes(changes, names),
                extra_vars=self._catalog_vars(),
            )
            self._log_issues(issues)
            if any(issue.code == "config.retry" for issue in issues):
                # Retry: look again; with KiCad closed the normal Yes/No question follows, so
                # nothing is written without a confirm. _path_var_busy stays set meanwhile.
                self._start_path_var_check()
                return
            # A4: a warning or an error of the step is also said in one dialog (the log lines above stay); the
            # user's own answers (Retry, No) say nothing, and KiCad being open is the only warning of a step that
            # is done. WR-03: an offer that came by itself and never asked anything stays in the log (a machine
            # without KiCad settings would otherwise get a second box after every Generate Tables); only a step
            # the user asked for, or one that asked its question, says its warnings and errors
            if self._path_var_requested or self._path_var_asked:
                self._notify_issues(
                    _PATH_VARS_TITLE, issues, ("config.kicad_running",), ("config.retry", "config.declined"),
                    origin=self._live_origin(),
                )
            if self._offer_from_switch:
                self._offer_from_switch = False
                if any(issue.code == "config.declined" for issue in issues):
                    kicad_folder = configured_library_folder(config_base=CHECKOUT_CONFIG_BASE)
                    where = (f"KiCad still points at {kicad_folder}." if kicad_folder
                             else "KiCad's KICAD_LIB_GITHUB is not set.")
                    self._log.log(
                        f"{where} Generate Tables and Install Part will offer the change again.",
                        "info",
                    )
            self._end_path_var_step()
            # KiCad's settings may have changed: the amber note and Use KiCad's Folder follow them
            self._refresh_root_tag()
            self._refresh_library_actions()
            if self._catalog_finish_after_vars:
                self._end_catalog_finishing()
            if self._focus_after_scan and self._reading() is None and not self._offer_from_switch:
                self._focus_after_scan = False
                self._apply_focus()
        except BaseException:
            # WR-01: a box that cannot open (or any other failure of the step) must not leave the step busy for
            # the rest of the session: every folder switch would be refused and every later offer skipped
            self._offer_from_switch = False
            self._end_path_var_step()
            self._refresh_library_actions()
            if self._catalog_finish_after_vars:
                self._end_catalog_finishing()
            raise

    def _end_path_var_step(self):
        """The step is over: another can start, and nothing of this one's window or answers carries on."""
        self._path_var_busy = False
        self._path_var_origin = None
        self._path_var_requested = False
        self._path_var_asked = False
        self._question_parent = None

    def _on_path_var_check_finished(self, worker):
        # QThread.finished arrives just before the thread ends, so this only joins a thread
        # whose work has returned
        worker.wait(2000)
        if self._path_var_check is worker:
            self._path_var_check = None
        if self._close_after_check and self._path_var_check is None:
            self.close()

    @staticmethod
    def _chooser_lines(changes) -> list[str]:
        return [f"{c.label}: {c.old} -> {c.new}" for c in changes]

    def _ask_chooser_kicad_open(self, lines, names, *, unpin=False) -> ConfirmAnswer:
        """Chooser-specific KiCad-open dialog (Retry / Change anyway / Not now)."""
        if unpin:
            intro = "These KiCad settings would change to unpin the Atomic_ libraries:"
        else:
            intro = "These KiCad settings would change to pin the Atomic_ libraries:"
        box, answers = self._kicad_open_box(None, names, intro=intro, lines=lines, outro=_KICAD_MAY_UNDO)
        box.exec()
        return answers.get(box.clickedButton(), ConfirmAnswer.DECLINE)

    # Sanctioned exception, same as _confirm_path_var_changes above (D-17).
    def _confirm_chooser_changes(self, changes, names=(), unpin=False):
        lines = self._chooser_lines(changes)
        if names:
            if unpin:
                return self._ask_chooser_kicad_open(lines, names, unpin=True)
            return self._ask_chooser_kicad_open(lines, names)
        if unpin:
            title = "Unpin Atomic libraries in KiCad?"
            text = (
                "These KiCad settings would change to unpin the Atomic_ libraries:\n\n"
                + "\n".join(lines)
                + "\n\nKiCad shows them after a restart. Change them?"
            )
        else:
            title = "Pin Atomic libraries in KiCad?"
            text = (
                "These KiCad settings would change to pin the Atomic_ libraries:\n\n"
                + "\n".join(lines)
                + "\n\nKiCad shows them after a restart. Change them?"
            )
        answer = self._question(
            title,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _pins_all_atomic(self, *, fresh: bool = False) -> bool:
        """True when every Atomic_ library the picked project's lists name is pinned in KiCad.

        The menu's tick (fresh=False) never probes the project folder: opening a menu is not an action the
        user started, and a project on a dead drive must not freeze the window. It follows the state the
        off-thread project check already holds, and only while that state belongs to the text in the box
        and no check is still running; then it reads the two small settings files, local files like the
        press's own read. The press (fresh=True) resolves the box itself. Reads only: no write, no backup,
        no log line, no dialog.
        """
        if fresh:
            state = kicad_project.resolve(self._dest_text(), self._global_folders())
        elif (
            self._project_check is None
            and kicad_project.clean_text(self._dest_text()) == kicad_project.clean_text(self._project_text)
        ):
            state = self._project
        else:
            return False
        if state.kind != kicad_project.PROJECT:
            return False
        return atomic_libraries_pinned(state.folder)

    def _refresh_pin_tick(self):
        """Show the real state on the Pin item; never while the step runs (D-12)."""
        if self._chooser_busy:
            return
        self._act_setup_chooser.setChecked(self._pins_all_atomic())

    def _on_pin_item(self, checked=False):
        """A press on the Pin item: Unpin when every Atomic_ library is pinned (a fresh read), else Pin."""
        if self._chooser_busy:
            # Qt flipped the mark; put back what it showed. No read while the step runs
            self._act_setup_chooser.setChecked(not checked)
            return
        unpin = self._pins_all_atomic(fresh=True)
        # Undo Qt's automatic toggle: the step's end shows the real state
        self._act_setup_chooser.setChecked(unpin)
        self._start_pin_step(unpin=unpin)

    def _on_setup_chooser(self):
        """The migration window's Pin button: it only pins, never the tick's Pin-or-Unpin decision."""
        self._start_pin_step(unpin=False)

    def _start_pin_step(self, *, unpin: bool):
        """Offer to pin (or unpin) the Atomic_ libraries in KiCad: check for a running KiCad first, off the GUI thread."""
        if self._chooser_busy or self._closing:
            return
        # The box is resolved at the press (IN-04, A6): Pin needs a real KiCad project, and its Atomic_ names are
        # read from that project's lists. One stat and one scandir, user-initiated, like the pin action's own read
        state = kicad_project.resolve(self._dest_text(), self._global_folders())
        if state.kind != kicad_project.PROJECT:
            sentence = _NO_DEST_CHOOSER_TEXT if state.kind == kicad_project.EMPTY else kicad_project.state_line(state)
            self._log.log(sentence, "warning")
            self._set_migration_status(sentence, Severity.WARNING)
            self._notify(_PIN_TITLE, [sentence], "warning")
            self._refresh_pin_tick()
            return
        self._chooser_folder = state.folder
        self._chooser_unpin = unpin
        self._chooser_busy = True
        self._refresh_library_actions()
        self._start_chooser_check()

    def _start_chooser_check(self):
        # kicad_running is looked up at call time so tests can replace the module attribute
        worker = TaskWorker(lambda progress: kicad_running(), parent=self)
        # Finished threads are never deleteLater'd, same rule as the import dialog's _reap
        self._chooser_workers.append(worker)
        self._chooser_check = worker
        worker.result.connect(self._on_chooser_check)
        worker.failed.connect(self._on_chooser_check_failed)
        worker.finished.connect(lambda w=worker: self._on_chooser_check_finished(w))
        worker.start()

    def _on_chooser_check_failed(self, text):
        # A failed check counts as KiCad closed, like kicad_running itself
        self._on_chooser_check([])

    def _on_chooser_check(self, names):
        if self._close_after_chooser:
            self._chooser_busy = False
            return
        retry = False
        try:
            names = list(names)
            unpin = self._chooser_unpin
            if unpin:
                issues = sync_kicad_chooser(
                    self._root, self._chooser_folder,
                    running=lambda: names,
                    confirm=lambda changes: self._confirm_chooser_changes(changes, names, unpin=True),
                    unpin=True,
                )
            else:
                issues = sync_kicad_chooser(
                    self._root, self._chooser_folder,
                    running=lambda: names,
                    confirm=lambda changes: self._confirm_chooser_changes(changes, names),
                )
            self._log_issues(issues)
            if any(issue.code == "chooser.retry" for issue in issues):
                # Retry: look again; with KiCad closed the normal Yes/No question follows, so
                # nothing is written without a confirm. _chooser_busy stays set meanwhile.
                self._start_chooser_check()
                retry = True
                return
            self._notify_issues(
                _UNPIN_TITLE if unpin else _PIN_TITLE, issues, _PIN_DONE_WARNING_CODES,
                ("chooser.retry", "chooser.declined", "chooser.unpin_declined"),
            )
        finally:
            # WR-04: whatever happened (a box that cannot open, a write that raised), the step ends: it
            # must not stay busy for the rest of the session (every folder switch refused, the Pin item
            # dead). The error itself is not swallowed. Only a Retry keeps the step going
            if not retry:
                self._chooser_busy = False
                self._refresh_library_actions()
                self._refresh_pin_tick()

    def _on_chooser_check_finished(self, worker):
        # QThread.finished arrives just before the thread ends, so this only joins a thread
        # whose work has returned
        worker.wait(2000)
        if self._chooser_check is worker:
            self._chooser_check = None
        if self._close_after_chooser and self._chooser_check is None:
            self.close()

    def _stock_descriptions(self) -> dict[str, str]:
        """KiCad's own per-stem descriptions, cached per footprints folder (D-20).

        Never hard-codes a KiCad install path (RESEARCH F-01): the stock table is found
        relative to the detected/saved footprints folder.
        """
        cached_dir, cached = self._stock_cache
        if cached_dir == self._kicad_fp_dir:
            return cached
        stock = (
            stock_descriptions(self._kicad_fp_dir.parent / "template" / "sym-lib-table")
            if self._kicad_fp_dir is not None else {}
        )
        self._stock_cache = (self._kicad_fp_dir, stock)
        return stock

    def _on_migration_generate(self):
        """Generate Tables from the migration Result view keeps the new libraries (D-24).

        Deferred (not run here) while a scan runs or a migration rescan is still pending:
        running it against the old self._scan_result would drop the new Atomic_ libraries
        right back out (P-01). _on_scan_finished calls _run_migration_generate once the
        scan that matters has ended (_finish_scan after any other read). When the rescan failed,
        the press starts a new one, so the old scan is never written either.
        """
        if self._migration_scan_failed:
            self._on_migrated(None)
        if self._reading() is not None or self._pending_migration:
            self._generate_after_scan = True
            self._log.log("Generate Tables runs when the rescan finishes", "info")
            self._set_migration_status("Generate Tables runs when the rescan finishes", Severity.INFO)
            return
        self._run_migration_generate()

    @staticmethod
    def _generate_outcome(issues: list[Issue]) -> tuple[str, Severity]:
        """The line the migration Result view shows for a Generate Tables run, from its Issues.

        The first error, else the first refusal as a warning, else the success or up-to-date line; a split or
        shadowing line is appended after a space and raises a success or info line to a warning.
        """
        for issue in issues:
            if issue.severity is Severity.ERROR:
                return issue.text, Severity.ERROR
        for issue in issues:
            if issue.code in (
                "generate.no_destination", "generate.nothing_selected",
                "generate.project_open", "generate.project_open_unknown", "generate.ticks_changed",
            ):
                return issue.text, Severity.WARNING
        text, severity = "Library tables checked", Severity.INFO
        for issue in issues:
            if issue.code == "generate.written":
                text, severity = issue.text, Severity.SUCCESS
                break
            if issue.code == "generate.unchanged":
                text, severity = issue.text, Severity.INFO
                break
        for issue in issues:
            if issue.code in ("generate.split_pair", "generate.shadowed"):
                text = f"{text} {issue.text}"
                severity = Severity.WARNING
        return text, severity

    def _run_migration_generate(self):
        """Select the Atomic_ libraries, then run the normal Generate path (D-24)."""
        if self._scan_result is not None:
            self._select_atomic_libraries(self._scan_result)
            self._populate_tree(self._scan_result)
        issues = self._generate(self._migration_dialog)  # _on_migration_generate waited for every read
        # The write moved the Destination to the top of the history; show it first, because a
        # changed folder clears the status line
        self._mirror_destination()
        text, severity = self._generate_outcome(issues)
        self._set_migration_status(text, severity)
        if any(issue.code == "table.removed_gone" for issue in issues):
            self._log.log(
                "The old library names were removed from the library lists; KiCad projects that "
                "used them need the relink steps in MIGRATION-ATOMIC.md",
                "info",
            )

    def _dialog_parent(self, origin=None):
        """The window an outcome dialog opens over: the window the action started from.

        `origin` when given and its Qt object still exists (a deleted window counts as none); else the open migration window, else the open import window (both are
        window-modal, so an action of the main window that runs while one is open came from it); else
        the main window.
        """
        if origin is not None and shiboken6.isValid(origin):
            return origin
        if self._migration_dialog is not None:
            return self._migration_dialog
        if self._import_dialog is not None:
            return self._import_dialog
        return self

    def _notify(self, title: str, lines, level: str, *, done: bool = False, origin=None) -> None:
        """The one dialog call of this module: an outcome of an action the user started, over its window.

        The caller has logged the same lines; background messages (the start, the automatic scans, the
        update checks, the add-on folder read) never come here. Nothing opens once the window has closed.
        """
        if self._closing:
            return
        notify.show_outcome(self._dialog_parent(origin), title, lines, level, done=done)

    def _notify_issues(self, title: str, issues, done_codes, quiet_codes, *, origin=None) -> None:
        """One dialog for the warnings and errors of a step the user started; the user's own answers say nothing.

        `quiet_codes` are the issues that are the user's own answer (Retry, No): never shown. An error makes it an
        error dialog; when every shown issue is one of `done_codes` the step did its work and only warns, so the
        dialog is a done-with-a-warning one. The caller has logged every issue.
        """
        shown = [
            issue for issue in issues
            if issue.severity in (Severity.WARNING, Severity.ERROR) and issue.code not in quiet_codes
        ]
        if not shown:
            return
        texts = [issue.text for issue in shown]
        if any(issue.severity is Severity.ERROR for issue in shown):
            self._notify(title, texts, "error", origin=origin)
        else:
            self._notify(
                title, texts, "warning", done=all(issue.code in done_codes for issue in shown), origin=origin,
            )

    def _on_generate(self, *, origin=None) -> list[Issue]:
        """Generate Tables (the button, Ctrl+G, the catalog's result line); refused while the library is read or a Pull runs."""
        refusal = self._read_refusal() if self._scan_result else None
        if refusal is not None:
            return self._generate_stop(Issue(Severity.INFO, "generate.busy", refusal), origin)
        return self._generate(origin)

    def _generate(self, origin=None) -> list[Issue]:
        if not self._scan_result:
            return self._generate_stop(
                Issue(Severity.ERROR, "generate.no_scan", "No scan results available. Please wait for scan."),
                origin,
            )

        sym_selected = [lib for lib in self._scan_result.symbol_libs if lib.selected]
        fp_selected = [lib for lib in self._scan_result.footprint_libs if lib.selected]

        # The one shared check (Phase 18): a refusal writes nothing, makes no backup and asks nothing
        with self._busy_cursor():
            check = kicad_project.check_write(
                self._dest_text(), global_folders=self._global_folders(),
                ticked=bool(sym_selected or fp_selected),
            )
        if check.issue is not None:
            return self._generate_stop(check.issue, origin)
        project = check.state

        # Ctrl+G and a click can arrive before the box is confirmed, so the ticks are made to belong to the project
        # written: when they come from another project (or from none) they are read now and nothing is written (CR-01)
        if project.file is not None and self._ticks_for != os.path.normcase(str(project.file)):
            self._apply_project_ticks(self._scan_result, project)
            self._populate_tree(self._scan_result)
            return self._generate_stop(Issue(
                Severity.WARNING, "generate.ticks_changed",
                kicad_project.TICKS_CHANGED_TEXT.format(name=project.name),
            ), origin)

        self._log.log(
            f"Generating the library lists of {project.name} "
            f"({library_counts(len(sym_selected), len(fp_selected))})...",
            "info",
        )

        written = write_project_tables(
            project.folder, self._scan_result.symbol_libs, self._scan_result.footprint_libs,
            name=check.state.name, stock=self._stock_descriptions(),
        )
        issues = list(written.issues)
        written_counts = library_counts(len(written.sym_written), len(written.fp_written))
        if not written.failed:
            # D-08: a footprint library the list keeps without any symbol library that uses it
            split = kicad_project.split_issue(project.name, kicad_project.split_footprints(
                self._scan_result, [lib.rel_path for lib in sym_selected], [lib.rel_path for lib in fp_selected],
            ))
            if split is not None:
                issues.append(split)
            if written.changed:
                issues.append(Issue(
                    Severity.SUCCESS, "generate.written",
                    f"Wrote the library lists of {project.name}: {written_counts}.",
                ))
            else:
                issues.append(Issue(
                    Severity.INFO, "generate.unchanged",
                    f"The library lists of {project.name} are already up to date: {written_counts}.",
                ))
            # D-12: the project's own rows win over KiCad's global rows of the same name; advice only, read-only
            shadow = kicad_project.shadow_issue(kicad_project.shadowed_names(
                written.sym_written, written.fp_written, self._global_folders(),
            ))
            if shadow is not None:
                issues.append(shadow)
        self._log_issues(issues)

        # The written project goes to the top of the recent list, before the path-variable question; a write that
        # failed remembers nothing (IN-01). The ticks now match its lists, so a later pick of the same project does
        # not read them again
        if not written.failed:
            self._remember_project(project)
            if project.file is not None:
                self._ticks_for = os.path.normcase(str(project.file))
                self._note_absent(self._scan_result, self._listed_rows(project.folder))

        # D-26: warn, never block -- the tables above are already written
        checkout = self._check_checkout("generate")

        # A4: a failed write, or a write with something important to know, is also said in one dialog; it comes
        # before the path-variable question, and the log lines above stay as they are
        errors = [issue.text for issue in issues if issue.severity is Severity.ERROR]
        warnings = [issue.text for issue in issues if issue.code in _DONE_WARNING_CODES]
        if checkout is not None:
            warnings.append(checkout)
        if errors:
            self._notify(_GENERATE_TITLE, errors + warnings, "error", origin=origin)
        elif warnings:
            self._notify(_GENERATE_TITLE, warnings, "warning", done=True, origin=origin)

        # Offer KiCad path variable changes (never written silently), independent of how the table writes went.
        # It asks only when a variable would change, and says nothing in a dialog until it has asked (WR-03);
        # the question and the dialog open over the window Generate Tables was pressed in (WR-02)
        self._sync_path_vars(origin=origin)
        return issues

    def _global_folders(self) -> list[Path]:
        """KiCad's global settings folders: the ones no table write may go into (D-02, scratch-aware)."""
        return kicad_global_folders(CHECKOUT_CONFIG_BASE)

    def _generate_stop(self, issue: Issue, origin=None) -> list[Issue]:
        """An early stop of Generate Tables: logged at its own level, shown in one dialog, returned for the caller."""
        self._log_issues([issue])
        self._notify(_GENERATE_TITLE, [issue.text], notify.level_for([issue]), origin=origin)
        return [issue]

    def _on_rescan(self):
        if self._refuse_while_reading(_RESCAN_TITLE):
            return
        self._log.log("Rescanning repository...", "info")
        self._scan_title = _RESCAN_TITLE
        self._start_scan()

    def _on_restore_backup(self):
        dest = self._dest_path()
        dialog = BackupDialog(
            str(dest) if dest is not None else "", parent=self, global_folders=self._global_folders(),
        )
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        if dialog.exec() and dialog.selected_backup_num is not None:
            issues = restore_backup_pair(dialog.selected_folder, dialog.selected_backup_num)
            self._log_issues(issues)
            errors = [issue.text for issue in issues if issue.severity is Severity.ERROR]
            if errors:
                self._notify("Restore Backup", [*errors], "error")

    def _on_set_kicad_path(self):
        if self._refuse_while_reading(_KICAD_PATH_TITLE):
            return
        current = str(self._kicad_fp_dir) if self._kicad_fp_dir else "C:/Program Files"
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select KiCad footprints folder",
            current,
        )
        if folder:
            self._kicad_fp_dir = Path(folder)
            save_kicad_fp_dir(self._kicad_fp_dir)
            self._log.log(
                f"KiCad footprints set to: {self._kicad_fp_dir}", "success"
            )
            if self._catalog is not None:
                self._catalog.set_kicad_fp_dir(self._kicad_fp_dir)
            self._log.log("Rescanning with updated KiCad path...", "info")
            if self._reading() is None:
                self._scan_title = _KICAD_PATH_TITLE
            self._scan_when_free()  # a catalog job can end and start its read while the folder is picked

    def _on_path_vars_requested(self):
        """Settings > KiCad Path Variables...: run the path-variable step on demand over this window (D-05, D-10).

        The item is disabled in every state of _library_actions_busy, so a trigger that still arrives (a test, a
        stale shortcut) is refused: while a scan runs it says so, as Set KiCad Footprint Path... does; in any
        other busy state it does nothing.
        """
        if self._refuse_while_reading(_PATH_VARS_TITLE):
            return
        if self._library_actions_busy():
            return
        self._sync_path_vars(requested=True)

    def _on_browse_dest(self):
        """Browse...: pick a .kicad_pro file, starting in the current project's folder, else the home folder (D-03)."""
        folder = self._dest_path()
        picked = pick_project_file(self, str(folder) if folder is not None else str(Path.home()))
        if picked:
            self._use_destination(picked)

    def _use_destination(self, folder: str):
        """Put a chosen project into the box; the off-thread project check resolves it and then remembers it.

        folder is the path of a .kicad_pro file or the folder of one project. It shows as typed text with line A
        reading "Checking the folder..." until the check answers (no disk access here: a pick on a dead drive never
        freezes the window). A project answer is stored by its file and goes to the top of the recent list; a pick
        that is no project stays as typed text with its line A state and is never stored (IN-03).
        """
        combo = self._dest_combo
        combo.blockSignals(True)
        combo.setEditText(folder)
        combo.blockSignals(False)
        self._keep_typed_destination()
        self._resolve_project(remember=True)

    def _on_dest_changed(self, *_args):
        """A project picked or a folder typed: resolve what the box holds off the GUI thread (nothing is logged)."""
        self._resolve_project()

    def _on_select_all(self):
        self._tree.select_all()

    def _on_deselect_all(self):
        self._tree.deselect_all()

    # ── Library catalog (Phase 17) ───────────────────────────────────────────────────────────

    def _catalog_window(self) -> CatalogDialog:
        """The one catalog window: built on first use, parentless, centred over this window before its first show."""
        if self._catalog is None:
            # No parent: a parent would let a window-modal question of this window block it (like the User Guide)
            dialog = CatalogDialog(self._root, services=CATALOG_SERVICES, show_guide=self.show_guide)
            dialog.log_line.connect(self._log.log)
            dialog.update_states_changed.connect(self._on_catalog_manual_check)
            dialog.job_finished.connect(self._on_catalog_job_finished)
            dialog.busy_changed.connect(self._on_catalog_busy_changed)
            dialog.generate_requested.connect(lambda: self._on_generate(origin=self._catalog))
            dialog.path_vars_requested.connect(
                lambda _id, d=dialog: self._sync_path_vars(origin=d, requested=True)
            )
            self._catalog = dialog
            centre_window(dialog, self)
            dialog.set_kicad_fp_dir(self._kicad_fp_dir)
            if self._scan_result is not None:
                dialog.set_scan(self._scan_result)
            if self._catalog_states:
                dialog.apply_update_states(self._catalog_states)
            if self._catalog_check is not None:
                dialog.set_check_running(True)
            self._catalog_block_sent = _NOT_SENT
            self._refresh_catalog_block()
        return self._catalog

    def _open_catalog(self):
        """Libraries > Library Catalog...: show the one window, or raise and focus it when it is already open (D-17)."""
        self._close_after_catalog = False  # the owner is using the catalog again
        first = self._catalog is None
        dialog = self._catalog_window()
        dialog.show()
        if first:
            # The frame is only known once shown, so centre again (inside the free area)
            centre_window(dialog, self)
        dialog.raise_()
        dialog.activateWindow()

    def _share_scan_with_catalog(self):
        """The Details page of the catalog counts an installed library's libraries from the last scan."""
        if self._catalog is not None:
            self._catalog.set_scan(self._scan_result)

    def _reset_catalog_for_switch(self):
        """A new library folder: stop the update check, forget its states and hand the folder to the catalog window."""
        self._stop_catalog_check()
        self._catalog_states = {}
        self._catalog_check_due = True  # asked again after the new folder's scan
        self._refresh_catalog_action()
        if self._catalog is not None:
            self._catalog.set_root(self._root)

    def _stop_catalog_check(self):
        """End the running update check: its git process stops through the cancel event and its answer is dropped."""
        self._catalog_check_seq += 1
        self._catalog_cancel.set()
        if self._catalog_check is not None:
            self._catalog_check.cancel()
            self._catalog_check = None
        if self._catalog is not None:
            self._catalog.set_check_running(False)

    def _check_catalog_when_due(self):
        if self._catalog_check_due:
            self._catalog_check_due = False
            self._start_catalog_check()
            self._start_addon_check()

    def _start_addon_check(self, *, log: bool = True):
        """The update check of KiCad's add-on list for the libraries KiCad installed (CAT-07, D-49); never blocking.

        It reads KiCad's settings and record, then KiCad's list through addons.read_index with the copy kept beside
        settings.ini (reused while its published SHA-256 is unchanged; that copy is the only file it may write), and
        takes the updates of KiCad's view: official, not pinned library packages only. Nothing is read from the
        network when KiCad has no library installed; the list that cannot be read with no copy kept gives nothing.
        log is False for the quiet recount after a KiCad-way job and a Check for Updates.
        """
        if self._closing:
            return
        self._stop_addon_check()
        seq = self._addon_check_seq

        def work():
            # Looked up at call time so tests can replace them; every read happens here, off the GUI thread
            setup = kicad_pcm.locate()
            if isinstance(setup, Issue):
                return None
            installed = kicad_pcm.read_installed(setup)
            if isinstance(installed, Issue) or not any(item.package_type == "library" for item in installed.packages):
                return None
            index = catalog_addons.read_index(cache_file=addon_index_file())
            if not index.listings:
                return None  # KiCad's list could not be read and no copy is kept: silent
            view = kicad_pcm.kicad_view(setup, installed, index.listings)
            names = [view.installed[identifier].name for identifier in view.updates if identifier in view.installed]
            return sorted(names, key=lambda name: (name.casefold(), name))

        self._addon_check = run_in_background(
            work,
            lambda names: self._on_addon_check_done(seq, names, log=log),
            lambda text: self._on_addon_check_failed(seq, text),
            name="addon-update-check",
        )

    def _stop_addon_check(self):
        """Drop the answer of a check of KiCad's list that is still running and number the next one."""
        self._addon_check_seq += 1
        if self._addon_check is not None:
            self._addon_check.cancel()
            self._addon_check = None

    def _on_addon_check_done(self, seq: int, names, *, log: bool = True):
        if seq != self._addon_check_seq or self._closing:
            return
        self._addon_check = None
        if names is None:  # no KiCad settings, no library installed, or no list: nothing to say
            names = []
        self._addon_update_names = list(names)
        line = kicad_pcm.addon_updates_line(self._addon_update_names)
        if log and line is not None:
            self._log.log(line, "info")
        self._refresh_catalog_action()

    def _on_addon_check_failed(self, seq: int, text: str):
        if seq != self._addon_check_seq or self._closing:
            return
        self._addon_check = None
        # A list that cannot be read is not a failure (it gives no listings); this is a bug in the check itself
        self._log.log(STEP_FAILED.format(text=text), "warning")

    def _start_catalog_check(self):
        """The background update check of every start (CAT-07, D-12): never blocking, silent when GitHub is out of reach.

        Skipped when nothing is installed, when the record cannot be read, when Git is missing or too old, and while
        another check runs. It asks each remote for its branch head and writes nothing anywhere (D-32).
        """
        running = self._catalog_check
        if self._closing or (running is not None and not running.is_done()):
            return
        root = self._root
        mf = catalog_manifest.load(root)
        if isinstance(mf, Issue):
            return
        if not any(catalog_manifest.entry_folder(root, e).is_dir() for e in mf.libraries):
            return
        self._catalog_check_seq += 1
        seq = self._catalog_check_seq
        cancel = threading.Event()
        self._catalog_cancel = cancel

        def work():
            # Looked up at call time so tests can replace them; git is found off the GUI thread
            net = catalog_ops.net_status(root)
            if net.net is None:
                return None
            return catalog_status.check_updates(root, mf, net.net, cancel=cancel)

        self._catalog_check = run_in_background(
            work,
            lambda states: self._on_catalog_check_done(seq, states),
            lambda text: self._on_catalog_check_failed(seq, text),
            name="catalog-startup-check",
        )
        if self._catalog is not None:
            self._catalog.set_check_running(True)

    def _on_catalog_check_done(self, seq: int, states):
        if seq != self._catalog_check_seq or self._closing:
            return
        self._catalog_check = None
        if self._catalog is not None:
            self._catalog.set_check_running(False)
        if states is None:  # no usable Git: silent
            return
        self._apply_catalog_states(states)
        line = catalog_status.updates_line(self._catalog_update_names(states))
        if line is not None:
            self._log.log(line, "info")

    def _on_catalog_check_failed(self, seq: int, text: str):
        if seq != self._catalog_check_seq or self._closing:
            return
        self._catalog_check = None
        if self._catalog is not None:
            self._catalog.set_check_running(False)
        # An unreachable GitHub is not a failure (it gives UNKNOWN states); this is a bug in the check itself
        self._log.log(STEP_FAILED.format(text=text), "warning")

    def _start_git_check(self):
        """D-04: once per start, find out off the GUI thread whether Git can do the catalog's work."""
        if self._closing:
            return
        self._git_check_seq += 1
        seq = self._git_check_seq
        root = self._root

        def work():
            # Looked up at call time so tests can replace it; git is found and asked off the GUI thread
            return catalog_ops.git_start_line(root)

        self._git_check = run_in_background(
            work,
            lambda line: self._on_git_check_done(seq, line),
            lambda text: self._on_git_check_failed(seq, text),
            name="git-start-check",
        )

    def _on_git_check_done(self, seq: int, line):
        if seq != self._git_check_seq or self._closing:
            return
        self._git_check = None
        if line is not None:
            self._log.log(line, "warning")

    def _on_git_check_failed(self, seq: int, text: str):
        # A background message never opens a dialog, and the line is about Git only: a failed check logs nothing
        if seq != self._git_check_seq or self._closing:
            return
        self._git_check = None

    def _stop_git_check(self):
        self._git_check_seq += 1
        if self._git_check is not None:
            self._git_check.cancel()
            self._git_check = None

    # -- what Custom holds that is not committed (Phase 22, D-03) -----------------------------------------------

    def _refresh_git_state(self):
        """Read what Git says about Custom off the GUI thread (about ten Git processes, never on the GUI thread).

        The last answer stays on show until the new one arrives, so the Commit Changes (n) button never flickers; an
        older read that answers after a newer one was started is dropped (the sequence number), and nothing here
        contacts a remote. Called at the end of every scan, after a commit, after the import, migration and Commit
        Changes windows close and after a folder switch; there is no timer.
        """
        if self._closing:
            return
        self._git_state_asked = True
        self._git_state_again = False  # this read answers any wish for one more
        self._git_state_seq += 1
        seq = self._git_state_seq
        root = self._root
        if self._git_state_task is not None:
            self._git_state_task.cancel()
        # With a Check Remote answer kept, the read also counts the commits Custom has that the remote's newest commit does
        # not (from Custom's own history, no network), so Push's count follows a commit made since (D-08)
        counts = self._sync_counts
        tip = counts.tip if counts is not None else None

        def work():
            # Looked up at call time so tests can replace it
            return read_git_state(root) if tip is None else read_git_state(root, tip=tip)

        self._git_state_task = run_in_background(
            work,
            lambda state: self._on_git_state(seq, state, tip),
            lambda text: self._on_git_state_failed(seq),
            name="git-state",
        )

    def _on_git_state(self, seq: int, state, tip: str | None = None):
        if seq != self._git_state_seq or self._closing:
            return
        state = gitstate.keep_known(self._git_state, state)
        if state is None:
            self._on_git_state_failed(seq)  # nothing could be read: the button, the counts and the menu stay (WR-06)
            return
        self._git_state_task = None
        self._git_state = state
        if self._sync_counts is not None and state.remote != self._sync_counts_remote:
            self._drop_sync_counts()  # the remote changed (or was removed): the last check says nothing about the new one
        counts = self._sync_counts
        ahead = getattr(state, "ahead_of_tip", None)
        if counts is not None and tip is not None and counts.tip == tip and ahead is not None and ahead != counts.ahead:
            # a commit was made since the last answer: the same remote answer, the new count of what Custom has more
            self._sync_counts = replace(counts, ahead=ahead)
        self._refresh_git_controls()
        self._read_again_if_asked()

    def _on_git_state_failed(self, seq: int):
        # A failed read keeps the last value and says nothing: a reminder is never a reason for a message
        if seq != self._git_state_seq or self._closing:
            return
        self._git_state_task = None
        self._read_again_if_asked()

    def _on_application_state_changed(self, state):
        """The app was left for another program and is active again: read Custom once more (never a timer).

        Moving between this app's own windows and dialogs never changes the application's state, so it reads nothing.
        """
        if state != Qt.ApplicationState.ApplicationActive:
            self._app_was_left = True
            return
        if not self._app_was_left:
            return
        self._app_was_left = False
        self._refresh_git_state_on_return()

    def _git_return_blocked(self) -> bool:
        """True while a scan, the import, migration or Commit Changes window or a catalog job runs: their end counts."""
        return (
            self._closing or not self._git_state_asked or self._git_busy_reason() is not None
            or self._commit_changes_dialog is not None
        )

    def _refresh_git_state_on_return(self):
        if self._git_return_blocked():
            return
        if self._git_state_task is not None:
            self._git_state_again = True  # one more after the running read, not a queue
            return
        self._refresh_git_state()

    def _read_again_if_asked(self):
        if self._git_state_again:
            self._git_state_again = False
            if not self._git_return_blocked():
                self._refresh_git_state()

    def _forget_git_state(self):
        """The folder changed: the old answer says nothing about the new one, and an older read must not return."""
        self._git_state_seq += 1
        self._git_state_again = False
        if self._git_state_task is not None:
            self._git_state_task.cancel()
            self._git_state_task = None
        self._git_state = None
        self._drop_sync_counts()  # another folder: what the last Check Remote found belongs to the old one
        self._refresh_git_controls()

    def _stop_git_state(self):
        # Disconnect only while connected: a second close step would make PySide warn about a signal not connected
        if getattr(self, "_app_state_connected", False):
            self._app_state_connected = False
            try:
                QGuiApplication.instance().applicationStateChanged.disconnect(self._on_application_state_changed)
            except (RuntimeError, TypeError):
                pass  # the application is already gone
        self._git_state_seq += 1
        self._git_state_again = False
        if self._git_state_task is not None:
            self._git_state_task.cancel()
            self._git_state_task = None

    def _refresh_git_controls(self):
        """Show the Commit Changes (n) button for what the last read found; it follows its menu item."""
        button = getattr(self, "_commit_changes_btn", None)
        if button is None:
            return
        state = self._git_state
        items = gitstate.menu_states(state, busy=self._git_busy_reason(), counts=self._sync_counts)
        items[gitstate.PULL] = gitstate.pull_state(state, self._pull_busy_reason(), self._sync_counts)
        for key, action in (
            (gitstate.COMMIT_CHANGES, self._act_commit_changes), (gitstate.GIT_IDENTITY, self._act_git_identity),
            (gitstate.REMOTE, self._act_remote), (gitstate.CHECK_REMOTE, self._act_check_remote),
            (gitstate.PUSH, self._act_push), (gitstate.PULL, self._act_pull), (gitstate.HISTORY, self._act_history),
        ):
            self._show_git_item(action, items[key])
        # The button is hidden by rules 1 and 3 (and by nothing waiting), shown but disabled by rules 4 to 7
        self._show_git_item(button, items[gitstate.COMMIT_CHANGES])
        button.setText(gitstate.commit_button_text(state))
        button.setVisible(gitstate.commit_button_shown(state))
        self._refresh_delete_part_action()
        if self._history_dialog is not None:
            self._history_dialog.refresh_undo()  # Undo This Commit waits for what Pull waits for

    @staticmethod
    def _show_git_item(control, item: gitstate.ItemState):
        """Put one item of the rule list on its action or button.

        A tip can name the address stored in Custom's Git settings, which a collection can bring along: the tooltip shows
        it as typed, never as markup (22-REVIEW-UI IN-01); the status bar draws plain text anyway.
        """
        control.setText(item.text)
        control.setEnabled(item.enabled)
        control.setToolTip(plain_tip(item.tip))
        control.setStatusTip(item.tip)

    def _refresh_delete_part_action(self, *_args):
        """Libraries > Delete Part... and the entry of the right-click menu: the busy rules 4 to 7, then the selection.

        It needs no Git (rules 1 to 3 never apply). The entry of the tree's menu is judged for the part that was
        right-clicked, so it follows the busy rules only; the item also needs exactly one part of Custom selected.
        """
        action = getattr(self, "_act_delete_part", None)
        tree = getattr(self, "_tree", None)
        if action is None or tree is None:
            return
        busy = self._git_busy_reason()
        item = gitstate.menu_states(self._git_state, busy=busy, part_selected=tree.selected_part() is not None)[
            gitstate.DELETE_PART
        ]
        self._show_git_item(action, item)
        entry = gitstate.delete_part_state(busy, True)
        tree.set_delete_part_state(entry.enabled, entry.tip)

    def _start_release_check(self):
        """D-03: once per start, ask GitHub off the GUI thread whether a newer stable release exists."""
        if self._closing:
            return
        self._release_check_seq += 1
        seq = self._release_check_seq

        def work():
            # Looked up at call time so tests can replace them; the one request is made off the GUI thread
            return release_check.newer_than(__version__, release_check.latest_release())

        self._release_check = run_in_background(
            work,
            lambda release: self._on_release_check_done(seq, release),
            lambda text: self._on_release_check_failed(seq, text),
            name="release-check",
        )

    def _on_release_check_done(self, seq: int, release):
        if seq != self._release_check_seq or self._closing:
            return
        self._release_check = None
        if release is None:
            return
        self._newer_release = release
        self._log.log(release_check.available_line(release), "info")
        self._act_download_version.setText(release_check.menu_text(release))
        self._act_download_version.setVisible(True)

    def _on_release_check_failed(self, seq: int, text: str):
        # D-03: silent. A background message never opens a dialog, and a failed lookup says nothing
        if seq != self._release_check_seq or self._closing:
            return
        self._release_check = None

    def _stop_release_check(self):
        self._release_check_seq += 1
        if self._release_check is not None:
            self._release_check.cancel()
            self._release_check = None

    def _on_download_version(self):
        """Open the release page of the newer version in the browser; nothing is downloaded here."""
        if self._newer_release is not None:
            QDesktopServices.openUrl(QUrl(self._newer_release.page))

    def _on_catalog_manual_check(self, states):
        """The catalog window's own Check for Updates ended: the window already shows the states."""
        self._apply_catalog_states(states, forward=False)
        self._start_addon_check(log=False)  # the window read KiCad's list again: the menu count follows (D-49)

    def _apply_catalog_states(self, states, *, forward: bool = True):
        self._catalog_states = dict(states)
        if forward and self._catalog is not None:
            self._catalog.apply_update_states(self._catalog_states)
        self._refresh_catalog_action()

    def _catalog_update_names(self, states) -> list[str]:
        """The display names of the libraries the states say have an update, in list order."""
        mf = catalog_manifest.load(self._root)
        if isinstance(mf, Issue):
            return []
        rows = catalog_status.row_statuses(self._root, mf, updates=states)
        return [row.name for row in rows if row.state is catalog_status.State.UPDATE_AVAILABLE]

    def _refresh_catalog_action(self):
        """The menu text and tip from the number of libraries confirmed to have an update (D-19); never a popup.

        The count joins the catalog libraries a git check found an update for and the libraries KiCad installed
        that have a newer version on KiCad's add-on list (D-49).
        """
        count = 0
        if self._catalog_states:
            mf = catalog_manifest.load(self._root)
            if not isinstance(mf, Issue):
                count = catalog_status.update_count(self._catalog_states, mf)
        count += len(self._addon_update_names)
        if count == 0:
            text, tip = CATALOG_TEXT, _CATALOG_TIP
        elif count == 1:
            text, tip = f"{CATALOG_TEXT} (1 update)", _CATALOG_UPDATE_TIP_ONE
        else:
            text, tip = f"{CATALOG_TEXT} ({count} updates)", _CATALOG_UPDATE_TIP_MANY.format(count=count)
        self._act_catalog.setText(text)
        self._act_catalog.setToolTip(tip)
        self._act_catalog.setStatusTip(tip)

    def _catalog_vars(self) -> dict[str, str]:
        """The catalog libraries' KiCad path variables (VAR -> folder) for the path-variable question (CAT-06)."""
        record = catalog_manifest.load(self._root)
        if isinstance(record, Issue):
            return {}
        return catalog_manifest.path_vars(self._root, record.libraries) or {}

    def _refresh_catalog_block(self):
        """Tell the catalog window why its actions wait: a scan, the import or migration window (D-16) or a running Pull."""
        dialog = self._catalog
        if dialog is None:
            return
        if self._delete_phase is not None:
            reason = _CATALOG_WAIT_DELETE
        elif self._scan_running:
            reason = _CATALOG_WAIT_SCAN
        elif self._import_dialog is not None or self._pending_post_install is not None:
            reason = _CATALOG_WAIT_IMPORT
        elif self._migration_dialog is not None or self._pending_migration:
            reason = _CATALOG_WAIT_MIGRATION
        else:
            reason = self._moving_custom()  # the step window does not cover the catalog window (22-REVIEW-UI WR-03)
        if reason != self._catalog_block_sent:
            self._catalog_block_sent = reason
            dialog.set_blocked(reason)

    def _catalog_busy(self) -> bool:
        """True while a catalog job runs or its last change is being finished (the folder is not stable)."""
        dialog = self._catalog
        return dialog is not None and (dialog.is_job_running() or dialog.is_finishing())

    def _on_catalog_job_finished(self, outcome):
        """An Add, Update, Remove or Reinstall ended: recount the updates, then follow up a change (D-18).

        A failed job (a stop, a refusal, an error) only recounts: the catalog window logged it and nothing on disk
        changed. A change rescans just its source, ticks the new libraries, offers the path variables and leaves
        Generate Tables to the owner; the catalog window shows its finishing state meanwhile.
        """
        self._refresh_catalog_action()
        self._refresh_busy_controls()
        self._refresh_library_actions()
        if self._begin_catalog_followup(outcome):
            return
        self._maybe_close_after_catalog()

    def _begin_catalog_followup(self, outcome) -> bool:
        kind = getattr(outcome, "kind", None)
        if getattr(outcome, "where", "collection") == "kicad":
            # A library of KiCad's list was added, updated, reinstalled or removed in KiCad's add-on folder (D-38,
            # D-46): nothing in the collection changed, so there is no source to rescan, no path variable to offer
            # and no overlay; KiCad adds and drops the rows itself. The read-only KiCad add-ons group is read again
            # in the background; the catalog window is not held (finding 4 of 17-38) and shows a busy line meanwhile
            if not getattr(outcome, "ok", False) or self._closing or self._catalog is None:
                return False
            self._catalog.set_addon_refresh(True)
            self._start_addon_read(then=self._end_addon_refresh)
            self._start_addon_check(log=False)  # the menu's count follows KiCad's record (D-49)
            return False  # nothing waits: a close asked during the job goes on at once
        if (
            not getattr(outcome, "ok", False) or kind not in _CATALOG_FOLLOWUP_KINDS or self._catalog is None
            or self._catalog_followup is not None or self._closing
        ):
            return False
        legacy = None
        if kind in ("add", "reinstall"):
            legacy = outcome.legacy_prefix
            if not legacy:
                known = catalog_curated.curated_by_id(outcome.id)
                legacy = known.legacy_prefix if known is not None else None
        followup = _CatalogFollowup(
            kind, outcome.id, outcome.name, f"{THIRD_PARTY_DIR}/{outcome.id}", legacy, dict(outcome.vars or {}),
        )
        self._catalog_followup = followup
        self._catalog.set_finishing(True)
        if self._reading() is None:
            self._start_catalog_rescan(followup)
        else:
            followup.waiting = True  # _start_waiting_read starts it from the result of the read that runs now
        self._begin_refreshing(followup)
        return True

    def _begin_refreshing(self, followup: _CatalogFollowup):
        """Cover both trees with the refreshing state until the source is read again (owner finding 2 of 17-17)."""
        self._refreshing = True
        self._refresh_overlay.show_for(followup.kind, followup.name)
        self._refresh_busy_controls()

    def _end_refreshing(self):
        """Uncover the trees and give the controls back (a running scan keeps its own rules)."""
        self._refresh_overlay.finish()
        if self._refreshing:
            self._refreshing = False
            self._refresh_busy_controls()

    def _start_catalog_rescan(self, followup: _CatalogFollowup):
        """Read just the changed source on a worker and rewrite the saved scan; no Loading Libraries window."""
        followup.previous = self._scan_result
        worker = CatalogRescanWorker(
            self._root, self._kicad_fp_dir, followup.previous, followup.kind, followup.folder,
            cache_file=scan_cache_file(self._root),
        )
        worker.setParent(self)
        # Finished threads are never deleteLater'd, same rule as the path-variable workers
        self._catalog_workers.append(worker)
        self._catalog_reader = worker
        worker.result.connect(lambda value, w=worker: self._on_catalog_rescanned(value, w))
        worker.failed.connect(lambda text, w=worker: self._on_catalog_rescan_failed(text, w))
        worker.progress.connect(self._refresh_overlay.set_progress)
        worker.finished.connect(self._on_catalog_worker_finished)
        worker.start()

    def _on_catalog_worker_finished(self):
        worker = self.sender()
        if isinstance(worker, CatalogRescanWorker):
            worker.wait(2000)
            if worker in self._catalog_workers and worker.isFinished():
                self._catalog_workers.remove(worker)

    def _takes_catalog_answer(self, worker: CatalogRescanWorker) -> bool:
        """Whether the answer of the read of one catalog library is used; see _takes_scan_answer for the three that are not."""
        if worker is not self._catalog_reader:
            return False
        self._catalog_reader = None
        if self._closing:
            return False
        if self._catalog_followup is None:
            self._start_waiting_read()
            return False
        if worker.root == self._root:
            return True
        self._catalog_full_scan(self._catalog_followup)
        return False

    def _on_catalog_rescanned(self, value, worker: CatalogRescanWorker):
        if not self._takes_catalog_answer(worker):
            return
        followup = self._catalog_followup
        if isinstance(value, Issue):
            # Only a full scan is right (no earlier scan, or the folder is not as expected); the reason says so
            self._log.log_issue(value)
            self._catalog_full_scan(followup)
            return
        # WR-07: a GUI step that raises is logged and the follow-up still ends, so the window never stays
        # "finishing" (busy controls, a refused folder switch, a close that waits forever)
        try:
            merged, failure = value
            if failure is not None:
                self._log.log_issue(failure)
            previous = self._scan_result
            try:
                self._select_catalog_source(merged, previous, followup, copy_ticks=True)
                self._scan_result = merged
                self._share_scan_with_catalog()
                self._populate_tree(merged)
                self._show_list_page(merged)
            finally:
                self._end_refreshing()
            self._log_catalog_rescanned(followup, merged, previous)
            followup.applied = True
        except Exception as e:
            line = STEP_FAILED.format(text=f"{type(e).__name__}: {e}")
            self._log.log(line, "error")
            self._notify("Library Catalog", [line], "error", origin=self._catalog)
            followup.applied = False
        finally:
            self._end_refreshing()
        try:
            self._finish_catalog_followup()
        except Exception as e:
            line = STEP_FAILED.format(text=f"{type(e).__name__}: {e}")
            self._log.log(line, "error")
            self._notify("Library Catalog", [line], "error", origin=self._catalog)
            self._catalog_followup = None
            self._end_catalog_finishing()
        self._start_waiting_read()  # a Pull or a delete changed Custom meanwhile: it is read from this new result

    def _on_catalog_rescan_failed(self, text: str, worker: CatalogRescanWorker):
        if not self._takes_catalog_answer(worker):
            return
        followup = self._catalog_followup
        line = STEP_FAILED.format(text=text)
        self._log.log(line, "error")
        self._notify("Library Catalog", [line], "error", origin=self._catalog)
        self._catalog_full_scan(followup)

    def _catalog_full_scan(self, followup: _CatalogFollowup):
        """The one-source rescan cannot do it: run the full scan; its finish applies the same selection rules."""
        self._end_refreshing()  # the Loading Libraries window takes over
        followup.scan_started = True
        self._start_scan(show_progress=True, reuse_cache=False)

    def _select_catalog_source(self, result: ScanResult, previous: ScanResult | None, followup: _CatalogFollowup,
                               *, copy_ticks: bool):
        """The selection after a catalog job (D-18, D-20, D-28): keep the owner's ticks, tick the new libraries.

        copy_ticks is False when a full scan already carried the ticks over. A library that shares its nickname with
        another starts unticked and is never renamed; the Wurth twins hand their ticks to the new folder.
        """
        missing: set[str] = set()
        if copy_ticks:
            missing = self._copy_selection(previous, result)
        if followup.kind != "remove":
            only = None
            if followup.kind == "update":
                had = {lib.rel_path for lib in (*previous.symbol_libs, *previous.footprint_libs)} if previous else set()
                only = {lib.rel_path for lib in (*result.symbol_libs, *result.footprint_libs)} - had
            change = catalog_selection.preselect_source(
                result, followup.folder, legacy_prefix=followup.legacy_prefix, only=only,
            )
            if change.moved:
                self._log.log(
                    _MOVED_LINE.format(
                        n=change.moved, noun="library" if change.moved == 1 else "libraries",
                        old=followup.legacy_prefix.rstrip("/"), new=followup.folder,
                    ),
                    "info",
                )
            if followup.kind == "update" and change.unticked:
                # An Add reports its clashes through the catalog window (ops writes the line once)
                self._log.log(
                    catalog_ops.clash_sentence(
                        len(change.unticked), followup.name,
                        capped_names(list(change.unticked), _CLASH_NAMES_SHOWN),
                    ),
                    "warning",
                )
        if copy_ticks:
            self._tick_listed(previous, result)
        self._log_issues(self._trim_collided_selection(result))
        if followup.kind == "update" and missing:
            self._log.log(
                f"Dropped {len(missing)} selections for libraries no longer found: "
                f"{capped_names(sorted(missing), _CLASH_NAMES_SHOWN)}",
                "info",
            )

    def _log_catalog_rescanned(self, followup: _CatalogFollowup, merged: ScanResult, previous: ScanResult | None):
        """One line about the source that was read again: the lines it brought, then the warning count."""
        if followup.kind == "remove":
            return
        old = set(previous.issues) if previous is not None else set()
        new = [issue for issue in merged.issues if issue not in old]
        self._log_scan_issues(new, merged)
        warnings = sum(1 for issue in new if issue.severity in (Severity.WARNING, Severity.ERROR))
        text = f"Rescanned {followup.name}"
        if warnings == 0:
            self._log.log(f"{text}: no warnings", "success")
        else:
            self._log.log(f"{text}: {warnings} warning{'' if warnings == 1 else 's'}", "warning")

    def _finish_catalog_followup(self):
        """The selection is done (or the scan failed): offer the path variables, then lift the finishing state."""
        followup = self._catalog_followup
        if followup is None:
            return
        self._catalog_followup = None
        if not (followup.applied and self._offer_catalog_path_vars(followup)):
            self._end_catalog_finishing()

    def _offer_catalog_path_vars(self, followup: _CatalogFollowup) -> bool:
        """Ask the existing path-variable question for an added or reinstalled library (CAT-06, D-18).

        Only when the library needs a variable and KiCad's settings differ from what it would give; the question
        is the existing confirm (No by default, the KiCad-open variant), so nothing is written without Yes.
        Returns True while the question is pending; the finishing state then ends with it.
        """
        if followup.kind not in ("add", "reinstall") or not followup.vars or self._path_var_busy:
            return False
        if not would_change_path_vars(
            self._root, config_base=CHECKOUT_CONFIG_BASE, extra_vars=self._catalog_vars()
        ):
            return False
        self._offer_from_switch = True  # a No logs the existing line
        self._catalog_finish_after_vars = True
        self._sync_path_vars(origin=self._catalog)
        return True

    def _end_addon_refresh(self):
        """The KiCad add-ons group answered (or its read failed): the catalog window's busy line goes."""
        if self._catalog is not None:
            self._catalog.set_addon_refresh(False)

    def _end_catalog_finishing(self):
        self._catalog_finish_after_vars = False
        if self._catalog is not None:
            self._catalog.set_finishing(False)
        self._refresh_busy_controls()
        self._refresh_library_actions()
        self._maybe_close_after_catalog()

    def _on_catalog_busy_changed(self):
        self._refresh_busy_controls()
        self._refresh_library_actions()
        self._maybe_close_after_catalog()

    def _maybe_close_after_catalog(self):
        """The window was closed while the catalog kept a job: close it by itself once the job has ended."""
        if self._close_after_catalog and not self._catalog_busy():
            self._close_after_catalog = False
            QTimer.singleShot(0, self.close)

    def _guide_window(self) -> HelpDialog:
        """The one User Guide window, built on first use and centred over this window before its first show."""
        if self._guide is None:
            self._guide = HelpDialog()  # no parent: a parent would let a window-modal dialog block it
            centre_window(self._guide, self)
        return self._guide

    def show_guide(self, topic: str | None = None):
        """Show the shared User Guide; the same window every time.

        With a topic it opens there, and the owner's remembered place is left alone. With none, the guide goes
        back to the page or section the owner last chose when it is hidden or still shows a topic a caller asked
        for (a new one restores itself). A visible guide already on the owner's own place is only raised, so a
        page the owner is reading is never pulled away.
        """
        first = self._guide is None
        guide = self._guide_window()
        if topic is not None:
            guide.show_topic(topic)
        elif not first and (not guide.isVisible() or guide.shows_asked_topic()):
            guide.show_remembered()
        guide.show()
        if first:
            # The frame is only known once shown, so centre again (inside the free area)
            centre_window(self._guide, self)
        guide.raise_()
        guide.activateWindow()

    def _on_help(self):
        self.show_guide()

    def _on_about(self):
        about = QMessageBox(self)
        about.setWindowModality(Qt.WindowModality.WindowModal)
        about.setWindowTitle(f"About {APP_TITLE}")
        about.setTextFormat(Qt.TextFormat.RichText)
        about.setText(
            f"<h3>{APP_TITLE} {__version__}</h3>"
            "<p>Scan and manage KiCad symbol and footprint libraries.<br>"
            "Generate library tables for use in KiCad projects.</p>"
            '<p>Repository: <a href="https://github.com/sylvanoMTL/kicad-lib-manager">'
            "github.com/sylvanoMTL/kicad-lib-manager</a><br>"
            "Licence: MIT</p>"
            f"<p>Built with Qt {qVersion()} and Qt for Python (PySide6 {PySide6.__version__}), used under the "
            "GNU LGPL version 3. Qt is shipped as separate files you can replace; Licences... shows the "
            "notices.</p>"
        )
        about.setStandardButtons(QMessageBox.StandardButton.Ok)
        about.setEscapeButton(QMessageBox.StandardButton.Ok)
        licences = about.addButton("&Licences...", QMessageBox.ButtonRole.ActionRole)
        about.exec()
        if about.clickedButton() is licences:
            self._show_licences()

    def _show_licences(self):
        """The notices window: window-modal over this window, opened with open() so the User Guide stays usable."""
        self._licences_dialog = LicencesDialog(self)
        self._licences_dialog.open()

    def closeEvent(self, event: QCloseEvent):
        # The catalog keeps a job or is finishing its change: it closes through its own rules (its question, Keep
        # Working or Stop and Close); this window stays until the job has ended, then closes by itself (D-16)
        catalog = self._catalog
        if catalog is not None and (catalog.is_job_running() or catalog.is_finishing()):
            catalog.close()
            if catalog.isVisible() or catalog.is_job_running() or catalog.is_finishing():
                self._close_after_catalog = True
                event.ignore()
                return
        # A delete that runs cannot be stopped halfway (T-22-47): the window stays until it ends, then closes by itself. An
        # open question is answered Keep Part (the close box), a plan being read is waited for
        if self._delete_phase == "question" and self._delete_dialog is not None:
            self._delete_dialog.reject()
        if self._delete_phase is not None:
            self._close_after_delete = True
            event.ignore()
            return
        # The Part Deleted window: its commit cannot be interrupted; a read in flight is waited for
        deleted = self._deleted_dialog
        if deleted is not None:
            if deleted.is_committing():
                event.ignore()
                return
            deleted.reject()
            if deleted.is_busy():
                self._close_after_delete = True
                event.ignore()
                return
        # An install or a git job cannot be interrupted: the window stays until it ends
        # (D-07, D-10, T-05-33, T-06-24)
        dialog = self._import_dialog
        if dialog is not None:
            if dialog.is_installing() or dialog.is_committing():
                event.ignore()
                return
            # The dialog closes at once when idle, otherwise after its workers end (it shows it is
            # finishing); this window then closes by itself (D-06)
            dialog.reject()
            if dialog.is_finishing():
                self._close_after_dialog = True
                event.ignore()
                return
        # A Commit Changes commit cannot be interrupted either: the window stays until it ends (T-22-09)
        commit_changes = self._commit_changes_dialog
        if commit_changes is not None:
            if commit_changes.is_committing():
                event.ignore()
                return
            commit_changes.reject()
            if commit_changes.is_busy():  # a read still ends: this window waits for it, then closes
                self._close_after_commit_changes = True
                event.ignore()
                return
        # A save in the Git Name and Email window is a moment long and cannot be stopped halfway
        identity = self._git_identity_dialog
        if identity is not None:
            if identity.is_busy():
                event.ignore()
                return
            identity.reject()
        # A save in the Remote window is a moment long and cannot be stopped halfway; nothing there reaches the network
        remote = self._remote_dialog
        if remote is not None:
            if remote.is_busy():
                event.ignore()
                return
            remote.reject()
        # A network step in flight is cancelled (the Git process tree this app started ends) and waited for: no process is
        # left running when the window closes
        sync = self._sync_dialog
        if sync is not None:
            if sync.is_running():
                sync.request_cancel()
                sync.wait_for_end()
            sync.close_now()
        # The undo of a commit cannot be stopped halfway: this window closes when it has ended. Otherwise the History window
        # only reads: it closes with the main window and drops its reads and its question
        history = self._history_dialog
        if history is not None:
            if history.is_undoing():
                self._close_after_undo = True
                event.ignore()
                return
            history.close_now()
        # A migration run or commit cannot be interrupted either (MIG-01, MIG-04)
        migration = self._migration_dialog
        if migration is not None:
            if migration.is_running() or migration.is_committing():
                event.ignore()
                return
            # Same closes-at-once-or-defers shape as the import dialog above
            migration.reject()
            if migration.is_busy():
                self._close_after_migration = True
                event.ignore()
                return
        # The KiCad-open check runs on a worker: the window never waits for it here. The
        # finished handler closes the window once the check is over (T-12-16)
        if self._path_var_check is not None:
            self._close_after_check = True
            event.ignore()
            return
        # Same deferral for the chooser setup's KiCad-open check (D-17)
        if self._chooser_check is not None:
            self._close_after_chooser = True
            event.ignore()
            return
        # A New Collection being created (inside the Open window or on its own) writes files: the window stays until it ends
        if child_is_creating(self._choose_dialog) or child_is_creating(self._new_dialog):
            event.ignore()
            return
        # From here the window closes: a folder check that answers late must not save or switch anything
        self._closing = True
        self._refresh_overlay.finish()  # the wheel's timer never outlives the window
        # The check dialog only holds the last scan result, so closing it loses nothing
        if self._atomic_dialog is not None:
            self._atomic_dialog.reject()
        if self._choose_dialog is not None:
            self._choose_dialog.reject()
        if self._new_dialog is not None:
            self._new_dialog.reject()
        # Never destroy a running QThread
        if self._worker is not None:
            self._worker.wait()
        for worker in self._catalog_workers:
            worker.wait()
        # A check still blocked on a dead drive is abandoned on its daemon thread, never waited for
        for task in self._root_checks:
            task.cancel()
        if self._project_check is not None:
            self._project_check.cancel()
        if self._project_list_check is not None:
            self._project_list_check.cancel()
        # An update check still asking GitHub is ended through its cancel event (its git process with it), never
        # waited for (T-17-34); the catalog window is closed like the User Guide
        self._stop_catalog_check()
        self._stop_git_check()
        self._stop_git_state()
        self._stop_release_check()
        self._stop_addon_read()
        self._stop_addon_check()
        if self._catalog is not None:
            self._catalog.close()
        # A visible parentless window would keep the app running after this one closes
        if self._guide is not None:
            self._guide.close()
        save_window_geometry(self.saveGeometry())
        super().closeEvent(event)
