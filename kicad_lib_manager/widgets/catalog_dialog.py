"""The library catalog window (Phase 17; CAT-01, CAT-06, CAT-07, D-02, D-05, D-06, D-11, D-16, D-29, D-32).

A parentless, non-modal window like the User Guide: it shows the collection the main window works on, with one
row per curated, added or stray library (status, licence, size), a search, the notice strips of the record and of
Git, a Details page for the selected row and a manual Check for Updates. This module is the browse slice; Add,
Update, Remove and Reinstall attach to it in the plans that follow (see CatalogServices for the functions they
call). Every library name, path, nickname and reason is shown as plain text; only the Repository link is rich
text. Nothing here touches the disk or the network on the GUI thread beyond reading catalog.json and listing
ThirdParty: the Git check, the staging clean-up, the KiCad variable read, the folder sizes and the update check
run on daemon threads (widgets/background.py), and a generation counter drops every result that arrives after the
window closed or the collection changed.
"""

import json
import math
import os
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QEvent, QModelIndex, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontDatabase, QFontMetrics, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSplitter, QStackedWidget, QStyle, QToolButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from .. import counts, kicad_process, library_scanner, settings
from ..collection import OWN_DIR, THIRD_PARTY_DIR
from ..catalog import curated as curated_list
from ..catalog import addons, githubapi, kicad_pcm, manifest, ops, pcm_download, pcm_ops, status
from ..catalog.licences import LicenceClass
from ..catalog.manifest import CatalogEntry
from ..catalog.status import Check, State
from ..models import Issue, Severity
from . import catalog_pages, notify, theme
from .object_names import named_widgets
from .background import BackgroundTask, run_in_background
from .catalog_pages import (
    AddByUrlPage, AddPreviewPage, LicencePage, PackagePreviewPage, RemovePage, ReviewPage, UpdatePreviewPage,
)
from .catalog_pages import LinkLabel as _LinkLabel
from .catalog_pages import heading_font as _heading_font
from .catalog_pages import mono as _mono
from .catalog_pages import muted as _muted
from .catalog_pages import plain_label as _plain_label
from .import_dialog import TaskWorker
from .import_result import ElidedLabel

# ── The copy (UI-SPEC "Copywriting Contract"; each text is written once, here) ──────────────────────

CATALOG_TITLE = "Library Catalog - KiCad Library Manager"
CATALOG_TOPIC = "catalog"  # the User Guide page key

HEADING_TEXT = "Library Catalog"
HELP_TEXT = "Help"
# the header line (finding 7): a library of KiCad's list goes into KiCad's add-on folder, any other into ThirdParty
INSTALLED_IN_TEXT = "Libraries from KiCad's add-on list go into KiCad's add-on folder; the others go into "
SEARCH_TEXT = "Search libraries"
CHECK_TEXT = "Check for Updates"
CHECKING_TEXT = "Checking..."
ADD_URL_TEXT = "Add by URL..."
CLOSE_TEXT = "Close"
LIST_NAME = "Libraries"
COLUMNS = ("Name", "Status", "Licence", "Size")
EMPTY_PANE_TEXT = "Select a library to see its details."
NO_MATCH_HEADING = "No library matches your search"
NO_MATCH_BODY = "Clear the search, or press Add by URL... to add a library from GitHub."

NOT_INSTALLED_TEXT = "Not installed"
INSTALLED_CURRENT_TEXT = "✓ Installed"
INSTALLED_TEXT = "Installed"
INSTALLED_TIP = "Updates have not been checked, or GitHub could not be reached."
UPDATE_AVAILABLE_TEXT = "⚠ Update available"
FOLDER_MISSING_TEXT = "✖ Problem: folder missing"
NOT_IN_CATALOG_TEXT = "⚠ Problem: not in the catalog"
UNKNOWN_TEXT = catalog_pages.UNKNOWN_TEXT
# The KiCad-way states (D-40, D-44): KiCad's own record of a library the app does not manage, an old clone, a pin
INSTALLED_IN_KICAD_TEXT = "Installed in KiCad"
INSTALLED_IN_KICAD_TIP = (
    "Installed with KiCad's Plugin and Content Manager from another list, or no longer in KiCad's list. Manage it in KiCad."
)
SECOND_COPY_TEXT = "⚠ Problem: second copy"
PINNED_TIP = "Pinned in KiCad: the app does not update it."
PINNED_TEXT = "Installed, pinned"  # the Status cell of a pinned package (finding 5), after the pin when a font draws it
PIN_GLYPH = "\U0001F4CC "  # the pushpin, drawn by Segoe UI Emoji or Segoe UI Symbol on Windows
_PIN_CODE = 0x1F4CC
_PIN_FONTS = ("Segoe UI Emoji", "Segoe UI Symbol")
_pin_shown: bool | None = None


def pin_glyph_shown() -> bool:
    """True when an installed font draws the pin (Segoe UI Emoji or Symbol, or the app's own font); read once.

    Without one the pinned cell reads the plain text, never an empty box.
    """
    global _pin_shown
    if _pin_shown is None:
        families = set(QFontDatabase.families())
        found = any(
            family in families and QFontMetrics(QFont(family)).inFontUcs4(_PIN_CODE) for family in _PIN_FONTS
        )
        if not found:
            app = QApplication.instance()
            found = QFontMetrics(app.font() if app is not None else QFont()).inFontUcs4(_PIN_CODE)
        _pin_shown = bool(found)
    return _pin_shown


def pinned_prefix() -> str:
    return PIN_GLYPH if pin_glyph_shown() else ""
CANNOT_ADD_TEXT = "Cannot be added yet"  # the status of a library of KiCad's list that the catalog cannot add; its reason is the tooltip

# The line under the strips about KiCad's add-on list (D-33, D-36); muted, never logged
INDEX_READING_TEXT = "Reading KiCad's add-on list..."
INDEX_FAILED_TEXT = "KiCad's add-on list could not be read right now, so only this app's own list is shown."
INDEX_COPY_TEXT = "Showing KiCad's add-on list from {date}. The current list could not be read right now."
# The Details row that says where a library is listed
LISTED_ADDON_TEXT = "KiCad's add-on list (reviewed by the KiCad team)"
LISTED_ADDON_COPY_TEXT = "KiCad's add-on list from {date} (reviewed by the KiCad team)"
LISTED_CURATED_TEXT = "This app's own list"
LISTED_URL_TEXT = "Added by its web address"
KICAD_UNREAD_TEXT = "KiCad's settings could not be read right now. Reopen the catalog to try again."

RECORD_STRIP_TEXT = (
    "✖ The catalog record of this collection cannot be read ({reason}). Nothing was changed. "
    "Fix or delete catalog.json in {collection}, then reopen the catalog."
)
ERROR_GLYPH = catalog_pages.ERROR_GLYPH
WARNING_GLYPH = catalog_pages.WARNING_GLYPH

RECORD_UNREADABLE_TIP = "The catalog record cannot be read."
GIT_MISSING_TIP = "Git was not found."
GIT_TOO_OLD_TIP = "Your Git is too old for the catalog."
GIT_CHECKING_TIP = "Looking for Git..."
FINISHING_TIP = "Finishing the last change..."
# After a job in KiCad's add-on folder the window carries on; this busy line shows while the main window re-reads its
# KiCad add-ons group (finding 4 of 17-38, D-18, D-41)
ADDON_REFRESH_TEXT = "Refreshing the KiCad add-ons list in the main window..."

GENERATE_TEXT = "Generate Tables"
MANIFEST_NOTE_TEXT = "catalog.json in {collection} changed. The app does not commit it for you."

# The Details page (UI-SPEC "Details page")
FIELDS = (
    ("repository", "Repository"),
    ("listed", "Listed in"),
    ("licence", "Licence"),
    ("size", "Size"),
    ("libraries", "Libraries"),
    ("vars", "Path variables"),
    ("version", "Installed version"),
    ("updates", "Updates"),
    ("folder", "Folder"),
)
LABEL_COLUMN_WIDTH = 120
NOT_STATED_TEXT = catalog_pages.NOT_STATED_TEXT
LICENCE_UNREADABLE_TEXT = catalog_pages.LICENCE_UNREADABLE_TEXT
SIZE_PENDING_TEXT = "Calculating..."
SIZE_UNKNOWN_TEXT = "Unknown"
SIZE_ON_DISK_TIP = "{size} on disk"
LIBRARIES_UNKNOWN_TEXT = "Known after it is added"
NO_VARS_TEXT = "This library needs none."
VARS_PENDING_TEXT = "Reading KiCad settings..."
VAR_SET_TEXT = "✓ set"
VAR_NOT_SET_TEXT = "⚠ not set"
VAR_DIFFERENT_TEXT = "⚠ set to a different folder"
VAR_NO_SETTINGS_TEXT = "KiCad settings were not found"
UPDATES_CHECKING_TEXT = "Checking for updates..."
UPDATES_NEVER_TEXT = "Not checked yet"
UPDATES_OFFLINE_TEXT = "Could not check for updates (GitHub could not be reached)"
UPDATES_BRANCH_GONE_TEXT = "Could not check for updates (the repository no longer has this branch)"
FOLDER_MISSING_STRIP = (
    "The folder {folder} is missing. It may have been deleted, or this collection was copied from another "
    "computer without it. Reinstall This Library downloads it again from {repository}."
)
NOT_IN_CATALOG_STRIP = (
    "This folder is in ThirdParty but is not in the catalog, so the app does not know where it came from. "
    "Its libraries are still scanned like any other. The app never deletes it by itself; Remove This Library "
    "deletes it after you confirm."
)
UPDATE_STRIP = "A newer version is available ({installed} -> {available})."
SECOND_COPY_STRIP = (
    "This folder is a copy of {name} that an earlier version of this app downloaded into ThirdParty. "
    "{name} now installs into KiCad's add-on folder, so this copy is a second one. Remove This Library deletes it "
    "after you confirm; then add {name} from its own row."
)
# The Details page of a library of KiCad's list installed the KiCad way (D-39, D-40)
KICAD_LIBRARIES_TEXT = "{symbols}, {footprints}"  # each filled with catalog_pages.kind_count, so one reads "1 symbol library"
KICAD_VARS_TEXT = "None needed: KiCad finds the 3D models of its add-ons itself."
KICAD_VERSION_TEXT = "{version} (added {date})"
KICAD_UPDATES_CURRENT_TEXT = "Up to date with KiCad's add-on list"
KICAD_UPDATES_COPY_TEXT = "KiCad's add-on list from {date}: up to date"
KICAD_UPDATES_NEWER_TEXT = "KiCad's add-on list has version {version}"
# KiCad's record still names a package whose folders are gone (removed in KiCad while its manager is open, or deleted
# by hand): its own state, never the collection's folder-missing wording, and only Remove (finding 9 of 17-38)
KICAD_GONE_TEXT = "⚠ Folders gone"
KICAD_GONE_STRIP = (
    "KiCad's list of installed add-ons still names {name}, but its folders are gone. If you removed it in KiCad, "
    "close KiCad's Plugin and Content Manager and this will read Not installed. If you deleted its folders yourself, "
    "Remove This Library takes {name} off KiCad's list."
)
# The installed version is in neither KiCad's record nor KiCad's list (finding 10a of 17-38, D-40)
KICAD_UPDATES_UNKNOWN_TEXT = (
    "Not known: version {version} is in neither KiCad's add-on list nor KiCad's list of installed add-ons, so the app "
    "cannot tell whether a newer version is an update."
)
KICAD_PINNED_TEXT = (
    "Pinned in KiCad, so the app does not update it. Unpin it in KiCad's Plugin and Content Manager to update it here."
)
INSTALLED_IN_KICAD_STRIP = (
    "This library was installed with KiCad's Plugin and Content Manager from {repository}. "
    "The catalog leaves it to KiCad: update or remove it there."
)
OTHER_LIST_TEXT = "another list"  # {repository} of INSTALLED_IN_KICAD_STRIP when KiCad's record names none
CHECK_OFFLINE_LINE = "Could not check for updates: GitHub could not be reached."
STEP_FAILED = "Library catalog step failed: {text}"

# The Add, Add by URL and Reinstall flows (UI-SPEC "Add flow", "Job strip", "Close rules", "Busy rules", "Log lines")
ADD_THIS_TEXT = "Add This Library"
REINSTALL_THIS_TEXT = "Reinstall This Library"
UPDATE_THIS_TEXT = "Update This Library"
REMOVE_THIS_TEXT = "Remove This Library"
SET_VARS_TEXT = "Set Path Variables..."
UPDATE_CURRENT_TIP = "Already up to date."
UPDATE_UNKNOWN_TIP = "No update is known. Press Check for Updates."
PAGE_OPEN_TIP = "Go back to the list first."
WAIT_TIP = "Wait for {job} to finish."
STOPPING_TEXT = "Stopping..."
CANCEL_TIP = "Stop {job} and delete what it downloaded. Nothing is changed."
REGISTER_CANCEL_TIP = "Adding cannot be stopped halfway. It ends in a moment."
REGISTER_CLOSE_TEXT = "Adding cannot be stopped halfway. Close this window after it ends."
CHECKING_REPOSITORY_TEXT = "Checking the repository..."
DOWNLOADING_TEXT = "Downloading {name}..."
DOWNLOADING_PERCENT_TEXT = "Downloading {name}... {percent}%"
DOWNLOADING_AGAIN_TEXT = "Downloading {name} again..."
DOWNLOADING_AGAIN_PERCENT_TEXT = "Downloading {name} again... {percent}%"
CHECKING_NAME_TEXT = "Checking {name}..."
CHECKING_FILES_TEXT = "Checking {name}... {percent}% ({done} of {total} files)"
ADDING_NAME_TEXT = "Adding {name}..."
CANCEL_CHECK_TEXT = "Cancel Check"
CANCEL_ADDING_TEXT = "Cancel Adding"
CANCEL_REINSTALLING_TEXT = "Cancel Reinstalling"
STOP_TITLE = "Stop the current job?"
STOP_TEXT = (
    "{job} is still running. If you close the catalog now, it is stopped and the partly downloaded files are "
    "deleted. {consequence}"
)
STOP_CLOSE_TEXT = "Stop and Close"
KEEP_WORKING_TEXT = "Keep Working"
CONSEQUENCE_ADD = "Nothing is added to your collection."
CONSEQUENCE_CHECK = "Nothing is changed."
RESULT_ADDED = "Added {name}: {libraries} in your scan."  # libraries is filled by in_your_scan
RESULT_REINSTALLED = "Reinstalled {name}: {libraries} in your scan."
RESULT_CLASHES = "{n} of them share a name with a library you already have and are unticked."
LOG_STOPPED_ADDING = "Stopped adding {name}. Nothing was added."
LOG_STOPPED_REINSTALLING = "Stopped reinstalling {name}. Nothing was added."
LOG_DISCARDED = "Discarded the download of {name}. Nothing was added."
LOG_DISCARD_FAILED = "Could not delete the downloaded copy of {name}: {text}"
LOG_COULD_NOT = "Could not {verb} {name}: {text}"
# the title of the dialog a refused or failed job shows over the window (A4, category D), by the kind of the flow
_ACTION_TITLES = {
    "add": "Add Library", "reinstall": "Reinstall Library", "update": "Update Library", "remove": "Remove Library",
    "url": "Add by URL",
}
LOOKING_TEXT = "Looking for changes in {name}..."
UPDATING_NAME_TEXT = "Updating {name}..."
REMOVING_NAME_TEXT = "Removing {name}..."
CANCEL_UPDATING_TEXT = "Cancel Updating"
CANCEL_REMOVING_TEXT = "Cancel Removing"
REMOVE_CANCEL_TIP = "Removing cannot be stopped halfway. It ends in a moment."
REMOVE_CLOSE_TEXT = "Removing cannot be stopped halfway. Close this window after it ends."
# Update Library of a library of KiCad's list: the new version is already downloaded, the write cannot be stopped (D-49)
UPDATE_CANCEL_TIP = "Updating cannot be stopped halfway. It ends in a moment."
UPDATE_CLOSE_TEXT = "Updating cannot be stopped halfway. Close this window after it ends."
CONSEQUENCE_UPDATE = "{name} stays on the version it has now."
RESULT_UPDATED = "Updated {name} to {commit}: {a} added, {r} removed."  # a is counted with counts.plural
RESULT_REMOVED = "Removed {name}. Press Generate Tables to drop its libraries from your KiCad library tables."
LOG_STOPPED_UPDATING = "Stopped updating {name}. It stays on its current version."
UPDATE_CRASHED_TEXT = "The update failed because something unexpected went wrong. See the log for details."
REMOVE_CRASHED_TEXT = "Removing failed because something unexpected went wrong. See the log for details."
CHECK_CRASHED_TEXT = "Something went wrong while checking the repository. See the log for details."
STAGE_CRASHED_TEXT = "The download failed because something unexpected went wrong. See the log for details."
REGISTER_CRASHED_TEXT = "Adding failed because something unexpected went wrong. See the log for details."
OWN_ATOMIC_TEXT = "your Atomic_ libraries"
OWN_CUSTOM_TEXT = "your Custom libraries"
JOB_BAR_WIDTH = 240
# a failed download may be tried again; a refusal after the download may not (the repository itself is the problem)
RETRY_CODES = frozenset({
    "git.clone_failed", "git.timeout", "git.unreachable", "git.not_started", "git.no_commit", "git.read_failed",
    "git.branch_missing", "catalog.step_failed",
    # a download of KiCad's list that could not reach the server, was too slow or got an HTTP error (D-38)
    "catalog.download_offline", "catalog.download_slow", "catalog.download_http",
})


def in_your_scan(symbols: int, footprints: int) -> str:
    """'1 symbol library is', '2 symbol libraries and 1 footprint library are': the libraries a job put in the scan, with their verb."""
    if symbols + footprints == 1:
        return f"{counts.library_counts(symbols, footprints)} is"
    return f"{counts.library_sentence(symbols, footprints)} are"


def job_label(flow: str, name: str) -> str:
    """How a job is named in a tooltip or a question: `the repository check`, `adding {name}`, `updating {name}`, ..."""
    if flow == "check":
        return "the repository check"
    verb = {"reinstall": "reinstalling", "update": "updating", "remove": "removing"}.get(flow, "adding")
    return f"{verb} {name}"


@dataclass(frozen=True)
class CatalogOutcome:
    """What a catalog job left behind, handed to the main window with job_finished.

    kind is "add", "reinstall", "update" or "remove"; ok is False for a stop, a refusal and a failure (the window logged it). The counts,
    collisions (validate.Collision rows), vars (path variable -> folder inside the clone), legacy_prefix (the old
    folder of a curated library, for the selection carry-over) and root_is_repo are filled when ok is True. where
    is "collection" for a library of the collection's ThirdParty folder and "kicad" for one installed the KiCad
    way (id is then KiCad's identifier and nothing in the collection changed).
    """

    kind: str
    id: str
    name: str
    ok: bool
    symbol_count: int = 0
    footprint_count: int = 0
    collisions: tuple = ()
    vars: dict = field(default_factory=dict)
    legacy_prefix: str | None = None
    root_is_repo: bool = False
    where: str = "collection"  # "kicad" for a library of KiCad's list installed in KiCad's add-on folder (D-38)


@dataclass
class _Job:
    """One job on a worker: phase is plan, check, stage, register, discard, look, apply or remove; flow is check, add, reinstall, update or remove."""

    phase: str
    flow: str
    name: str
    cancel: threading.Event
    gen: int
    on_done: Callable | None = None
    worker: object = None
    stopping: bool = False
    dropped: bool = False
    checking: bool = False  # a file count of the check was shown; a later git line never resets the strip
    final: bool = False  # a write in KiCad's folders that cannot be stopped halfway (the KiCad way's Update Library, D-49)


@dataclass
class _Flow:
    """The Add, Reinstall, Update, Remove or Add by URL in progress: kind is add, reinstall, update, remove or url (the address page)."""

    kind: str
    id: str = ""
    name: str = ""
    plan: object = None
    url: bool = False
    kicad: bool = False  # a library of KiCad's add-on list, installed in KiCad's add-on folder (D-38)
    row: object = None  # the row the flow started from (a KiCad-way flow reads its licence and page from it)


_STOPPED = object()  # what a stage job returns when the user pressed Cancel


def _package_reporter(progress: Callable) -> Callable:
    """pcm_ops' (step, done, total) as the job's progress: the download as a whole per cent (no value when its size
    is not known, at most 99), then 100 for the check of the downloaded package; each value is sent once."""
    sent = [object()]

    def report(step, done, total):
        if step == pcm_ops.DOWNLOAD_STEP:
            value = None if total <= 0 else min(99, done * 100 // total)
        else:
            value = 100  # the job strip reads Checking {name}...
        if value != sent[0]:
            sent[0] = value
            progress("", value)

    return report
_FILES_STEP = "check-files"  # the text of a progress emission that carries the check's file count: (marker, files done, files in all)
_STOPPABLE = ("check", "stage", "look", "apply")  # the phases a Cancel button or a close question can stop

# ── Sizes (UI-SPEC "Spacing Scale"; px at 96 DPI) ───────────────────────────────────────────────────

WINDOW_SIZE = (900, 640)
WINDOW_MINIMUM = (760, 520)
LIST_MINIMUM_HEIGHT = 120
PANE_MINIMUM_HEIGHT = 200  # kept while the window has room; strips may squeeze the pane (it scrolls), never the list
STATUS_WIDTH, LICENCE_WIDTH, SIZE_WIDTH = 200, 120, 80
CONTROL_HEIGHT = 28
HEADER_PATH_MINIMUM = 160  # the collection path in the header keeps this much room; the sentence wraps first
_NO_LIMIT = 16777215  # QWIDGETSIZE_MAX
_LIST_SHARE = 0.45

_ROW_ID = Qt.ItemDataRole.UserRole


def _read_addon_list():
    """KiCad's add-on list, with the copy kept beside the app's settings (D-33, D-36); runs off the GUI thread."""
    return addons.read_index(cache_file=settings.addon_index_file())


@dataclass(frozen=True)
class CatalogServices:
    """The catalog functions the window calls; tests replace single fields with fakes (like ImportCore).

    Plans 17-13 and 17-15 call the Add, Update, Remove and Reinstall functions through these fields.
    """

    load_manifest: Callable = manifest.load
    curated: tuple | None = None  # None: the curated list as it is when the window asks (D-44)
    row_statuses: Callable = status.row_statuses
    check_updates: Callable = status.check_updates
    net_status: Callable = ops.net_status
    clean_staging: Callable = ops.clean_staging
    current_path_vars: Callable = library_scanner.current_path_vars
    path_vars: Callable = manifest.path_vars
    size_on_disk: Callable = ops.size_on_disk
    plan_add: Callable = ops.plan_add
    stage_add: Callable = ops.stage_add
    register_add: Callable = ops.register_add
    discard_staging: Callable = ops.discard_staging
    plan_reinstall: Callable = ops.plan_reinstall
    check_repository: Callable = ops.check_repository
    plan_update: Callable = ops.plan_update
    apply_update: Callable = ops.apply_update
    plan_remove: Callable = ops.plan_remove
    apply_remove: Callable = ops.apply_remove
    kicad_running: Callable = kicad_process.kicad_running
    repo_info: Callable = githubapi.repo_info
    free_space: Callable = shutil.disk_usage
    stock_fp: Callable = library_scanner.get_kicad_default_fp_nicknames
    stock_sym: Callable = library_scanner.get_kicad_default_sym_nicknames
    read_index: Callable = _read_addon_list
    # The KiCad way (D-38, D-43): KiCad's settings and record, the plan -> stage -> apply of pcm_ops, the download
    kicad_setup: Callable = kicad_pcm.locate
    read_installed: Callable = kicad_pcm.read_installed
    kicad_view: Callable = kicad_pcm.kicad_view
    pcm_plan_install: Callable = pcm_ops.plan_install
    pcm_stage_install: Callable = pcm_ops.stage_install
    pcm_apply_install: Callable = pcm_ops.apply_install
    pcm_plan_update: Callable = pcm_ops.plan_update
    pcm_stage_update: Callable = pcm_ops.stage_update
    pcm_apply_update: Callable = pcm_ops.apply_update
    pcm_plan_remove: Callable = pcm_ops.plan_remove
    pcm_apply_remove: Callable = pcm_ops.apply_remove
    pcm_discard: Callable = pcm_ops.discard
    pcm_fetch: Callable = pcm_download.download_package
    # The KiCad way's fail-closed check (D-43): None (the process list could not be read) counts as KiCad open;
    # kicad_running above stays the git flows' warn-and-allow check (D-14)
    kicad_running_strict: Callable = kicad_process.kicad_running_strict


def _status_cell(
    row: status.Row, *, list_read: bool = False, unknown: frozenset = frozenset(),
) -> tuple[str, str | None, str]:
    """(text, colour token or None for the default text colour, tooltip) of a row's Status cell.

    list_read is True once KiCad's add-on list was read (live or the kept copy): a library KiCad's record holds is
    then known to be current when no update is known for it, unless its installed version is one neither KiCad's
    record nor its list knows (unknown, finding 10a).
    """
    state = row.state
    if state is State.NOT_INSTALLED:
        if not row.addable:
            return CANNOT_ADD_TEXT, theme.MUTED, row.reason
        return NOT_INSTALLED_TEXT, theme.MUTED, NOT_INSTALLED_TEXT
    if state is State.INSTALLED:
        if row.kicad is not None:  # a library of KiCad's list, installed in KiCad's add-on folder
            if getattr(row.kicad, "pinned", False):  # D-40: KiCad keeps a pinned library at its version (finding 5)
                return pinned_prefix() + PINNED_TEXT, theme.MUTED, PINNED_TIP
            if row.id in unknown:  # finding 10a: never "up to date" for a version the app cannot place
                return INSTALLED_TEXT, theme.MUTED, KICAD_UPDATES_UNKNOWN_TEXT.format(version=row.kicad.version)
            if list_read:
                return INSTALLED_CURRENT_TEXT, theme.SUCCESS, INSTALLED_CURRENT_TEXT
            return INSTALLED_TEXT, theme.MUTED, INSTALLED_TIP
        if row.update is not None and row.update.check is Check.CURRENT:
            return INSTALLED_CURRENT_TEXT, theme.SUCCESS, INSTALLED_CURRENT_TEXT
        return INSTALLED_TEXT, theme.MUTED, INSTALLED_TIP
    if state is State.UPDATE_AVAILABLE:
        return UPDATE_AVAILABLE_TEXT, theme.AMBER, UPDATE_AVAILABLE_TEXT
    if state is State.FOLDER_MISSING:
        if row.kicad is not None and row.entry is None:  # KiCad's record without its folders (finding 9)
            return KICAD_GONE_TEXT, theme.AMBER, KICAD_GONE_STRIP.format(name=row.name)
        return FOLDER_MISSING_TEXT, theme.ERROR, FOLDER_MISSING_TEXT
    if state is State.NOT_IN_CATALOG:
        return NOT_IN_CATALOG_TEXT, theme.AMBER, NOT_IN_CATALOG_TEXT
    if state is State.INSTALLED_IN_KICAD:
        return INSTALLED_IN_KICAD_TEXT, theme.MUTED, INSTALLED_IN_KICAD_TIP
    if state is State.SECOND_COPY:
        return SECOND_COPY_TEXT, theme.AMBER, SECOND_COPY_TEXT
    return UNKNOWN_TEXT, theme.MUTED, UNKNOWN_TEXT


@named_widgets(
    "catalogDialog",
    {
        "_help_btn": "helpButton", "_search": "searchField", "_check_btn": "checkUpdatesButton",
        "_add_url_btn": "addByUrlButton", "_close_btn": "closeButton", "_tree": "libraryList",
    },
)
class CatalogDialog(QDialog):
    """The catalog window; shows one collection (the main window's library folder) at a time.

    Signals: log_line(text, level) for the log panel; update_states_changed(states) after a manual check;
    generate_requested() from the result strip; path_vars_requested(id) for the path variable question;
    job_finished(outcome) once for every catalog job that ends; busy_changed() whenever is_job_running,
    holds_download or is_finishing changes.
    """

    log_line = Signal(str, str)
    update_states_changed = Signal(object)
    generate_requested = Signal()
    path_vars_requested = Signal(str)
    job_finished = Signal(object)
    busy_changed = Signal()

    def __init__(
        self,
        root: Path,
        *,
        services: CatalogServices | None = None,
        show_guide: Callable[[str], None] | None = None,
        clock: Callable[[], datetime] = datetime.now,
    ):
        super().__init__(None)  # no parent: a parent would let a window-modal question of the main window block it
        self._root = Path(root)
        self._services = services or CatalogServices()
        self._show_guide = show_guide
        self._help_dialog: QDialog | None = None
        self._clock = clock

        self._gen = 0  # bumped on close and on a root change; a result of an older one is dropped
        self._background: list[BackgroundTask] = []
        self._check_cancel = threading.Event()
        self._fresh = False  # True from a load until the window closes
        self._mf = None  # Manifest, or the Issue catalog.json gave (D-02)
        self._rows: list[status.Row] = []
        self._listings: tuple = ()  # the libraries of KiCad's add-on list (live, or the kept copy shown offline)
        self._index_state = "idle"  # reading, ok, copy (the kept copy is shown), failed (no list) or idle
        self._index_ok = False  # a live list was read: it is kept for the window's life and never read again
        self._index_issue: Issue | None = None
        self._copy_date = ""
        self._updates: dict[str, status.UpdateState] = {}
        self._net_status = None  # ops.NetStatus once the Git check answered
        self._kicad_vars: dict[str, str] | None = None
        self._vars_read = False
        self._scan = None
        self._blocked: str | None = None
        self._finishing = False
        self._external_check = False
        self._manual_check = False
        self._shown_id: str | None = None
        self._split_user = False
        self._size_cache: dict[Path, int | None] = {}  # folder -> bytes on disk, None when it could not be measured
        self._size_queue: list[Path] = []  # folders waiting to be measured, the next one first; one is measured at a time
        self._size_running: Path | None = None
        self._size_stale: set[Path] = set()  # folders whose running measurement is out of date (the folder changed under it)
        self._size_task: BackgroundTask | None = None
        self._kicad_fp_dir: Path | None = None
        self._job: _Job | None = None  # the one job on a worker; plan, check, stage, register or discard
        self._flow: _Flow | None = None  # the Add, Reinstall or Add by URL in progress
        self._staged: ops.Staged | pcm_ops.Staged | None = None  # a checked download waiting on the preview
        self._kicad_view = None  # kicad_pcm.KicadView: KiCad's settings and record, read off the GUI thread (D-38)
        self._view_seq = 0  # only the newest read of KiCad's view answers
        self._page_kind: str | None = None  # None (the list), url, licence or preview
        self._workers: list[TaskWorker] = []
        self._pending_close: int | None = None  # a close waits for the job to end
        self._asking = False
        self._busy_sent = (False, False)
        self._vars_differ = False  # the shown row has a path variable that is not set or set to another folder

        self.setWindowTitle(CATALOG_TITLE)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.resize(*WINDOW_SIZE)
        self.setMinimumSize(*WINDOW_MINIMUM)

        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.setInterval(0)
        self._fit_timer.timeout.connect(self._fit_detail)
        self._focus_timer = QTimer(self)
        self._focus_timer.setSingleShot(True)
        self._focus_timer.setInterval(0)
        self._focus_timer.timeout.connect(self._focus_page)

        self._build_ui()
        self._fit_header()
        self._reload(reset=True)

    # ── Layout ────────────────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        outer.setSpacing(theme.SP_SM)

        header = QHBoxLayout()
        header.setSpacing(theme.SP_SM)
        self._heading = _plain_label(HEADING_TEXT)
        _heading_font(self._heading)
        header.addWidget(self._heading)
        header.addStretch(1)
        self._help_btn = QToolButton()
        self._help_btn.setText(HELP_TEXT)
        self._help_btn.setAccessibleName(HELP_TEXT)
        self._help_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogHelpButton))
        self._help_btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._help_btn.setAutoRaise(True)
        self._help_btn.setShortcut(QKeySequence("F1"))
        self._help_btn.clicked.connect(self._on_help)
        header.addWidget(self._help_btn)
        outer.addLayout(header)

        where = QHBoxLayout()
        where.setSpacing(theme.SP_XS)
        self._installed_in = _plain_label(INSTALLED_IN_TEXT)
        self._path_label = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        self._path_label.setMinimumWidth(HEADER_PATH_MINIMUM)
        _mono(self._path_label)
        where.addWidget(self._installed_in, 0, Qt.AlignmentFlag.AlignTop)
        where.addWidget(self._path_label, 1, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(where)

        # The notice strips, in the fixed order of UI-SPEC "Notice strips"; each is hidden when it does not apply
        self._record_strip, self._record_label = self._make_strip("recordStrip", amber=False)
        self._git_missing_strip, self._git_missing_label = self._make_strip("gitMissingStrip", amber=False)
        self._git_too_old_strip, self._git_too_old_label = self._make_strip("gitTooOldStrip", amber=False)
        self._git_old_strip, self._git_old_label = self._make_strip("gitOldStrip", amber=True)
        for strip in (self._record_strip, self._git_missing_strip, self._git_too_old_strip, self._git_old_strip):
            outer.addWidget(strip)
        self._index_line = _plain_label(wrap=True)  # KiCad's add-on list: reading, kept copy or unread (D-33, D-36)
        self._index_line.setObjectName("indexLine")
        _muted(self._index_line)
        self._index_line.hide()
        outer.addWidget(self._index_line)

        self._toolbar = QWidget()
        toolbar = QHBoxLayout(self._toolbar)
        toolbar.setContentsMargins(0, 0, 0, 0)
        toolbar.setSpacing(theme.SP_SM)
        self._search = QLineEdit()
        self._search.setPlaceholderText(SEARCH_TEXT)
        self._search.setAccessibleName(SEARCH_TEXT)
        self._search.setClearButtonEnabled(True)
        self._search.setMinimumHeight(CONTROL_HEIGHT)
        self._search.setMinimumWidth(theme.SP_XL * 2)  # the search field shrinks first
        self._search.textChanged.connect(self._apply_filter)
        self._search.installEventFilter(self)
        self._check_btn = QPushButton(CHECK_TEXT)
        self._add_url_btn = QPushButton(ADD_URL_TEXT)
        for button in (self._check_btn, self._add_url_btn):
            button.setAutoDefault(False)
            button.setDefault(False)
            button.setMinimumHeight(CONTROL_HEIGHT)
        # one width for both labels of the check button, so it does not jump while it reads Checking...
        metrics = self._check_btn.fontMetrics()
        widest = max(metrics.horizontalAdvance(CHECK_TEXT), metrics.horizontalAdvance(CHECKING_TEXT))
        self._check_btn.setMinimumWidth(max(self._check_btn.sizeHint().width(), widest + 2 * theme.SP_MD))
        self._check_btn.clicked.connect(self._on_check_clicked)
        self._add_url_btn.clicked.connect(self._on_add_url)
        toolbar.addWidget(self._search, 1)
        toolbar.addWidget(self._check_btn)
        toolbar.addWidget(self._add_url_btn)
        outer.addWidget(self._toolbar)

        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.setChildrenCollapsible(False)
        self._splitter.setHandleWidth(theme.SP_SM)
        self._splitter.addWidget(self._build_list())
        self._splitter.addWidget(self._build_pane())
        self._splitter.setStretchFactor(0, 45)
        self._splitter.setStretchFactor(1, 55)
        self._splitter.splitterMoved.connect(self._on_splitter_moved)
        outer.addWidget(self._splitter, 1)
        outer.addWidget(self._build_job_strip())

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self._close_btn = QPushButton(CLOSE_TEXT)
        self._close_btn.setMinimumHeight(CONTROL_HEIGHT)
        self._close_btn.setAutoDefault(True)
        self._close_btn.setDefault(True)  # on the idle list view only; a review page takes the default away
        self._close_btn.clicked.connect(self.reject)
        bottom.addWidget(self._close_btn)
        outer.addLayout(bottom)

        self.setTabOrder(self._search, self._check_btn)
        self.setTabOrder(self._check_btn, self._add_url_btn)
        self.setTabOrder(self._add_url_btn, self._tree)
        self.setTabOrder(self._tree, self._help_btn)
        self.setTabOrder(self._help_btn, self._close_btn)

    def _make_strip(self, name: str, *, amber: bool) -> tuple[QFrame, QLabel]:
        """A hidden notice strip: the amber form (tint and a 2px left bar, like checkoutBanner) or the framed error form."""
        frame = QFrame()
        frame.setObjectName(name)
        if amber:
            frame.setStyleSheet(
                f"QFrame#{name} {{ background-color: {theme.AMBER_TINT}; border-left: 2px solid {theme.AMBER}; }}"
            )
        else:
            frame.setStyleSheet(f"QFrame#{name} {{ border: 1px solid {theme.BORDER}; }}")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(theme.SP_SM, theme.SP_SM, theme.SP_SM, theme.SP_SM)
        layout.setSpacing(theme.SP_XS)
        label = _plain_label(wrap=True)
        label.setObjectName(f"{name}Label")
        label.setStyleSheet(f"color: {theme.AMBER if amber else theme.ERROR};")
        layout.addWidget(label, 1)
        frame.hide()
        return frame, label

    def _build_list(self) -> QWidget:
        self._list_stack = QStackedWidget()
        self._list_stack.setMinimumHeight(LIST_MINIMUM_HEIGHT)

        tree = QTreeWidget()
        self._tree = tree
        tree.setColumnCount(len(COLUMNS))
        tree.setHeaderLabels(list(COLUMNS))
        tree.setAccessibleName(LIST_NAME)
        tree.setRootIsDecorated(False)
        tree.setUniformRowHeights(True)
        tree.setSortingEnabled(False)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        header = tree.header()
        header.setStretchLastSection(False)
        header.setSectionsClickable(False)  # header clicks do nothing: rows stay in name order
        header.setSectionsMovable(False)
        header.setHighlightSections(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in ((1, STATUS_WIDTH), (2, LICENCE_WIDTH), (3, SIZE_WIDTH)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(column, width)
        tree.headerItem().setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        tree.itemSelectionChanged.connect(self._on_selection_changed)
        self._list_stack.addWidget(tree)

        self._empty_list = QWidget()
        empty = QVBoxLayout(self._empty_list)
        empty.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        empty.setSpacing(theme.SP_XS)
        self._empty_heading = _plain_label(NO_MATCH_HEADING)
        _heading_font(self._empty_heading)
        self._empty_body = _plain_label(NO_MATCH_BODY, wrap=True)
        _muted(self._empty_body)
        empty.addWidget(self._empty_heading)
        empty.addWidget(self._empty_body)
        empty.addStretch(1)
        self._list_stack.addWidget(self._empty_list)
        return self._list_stack

    def _build_pane(self) -> QWidget:
        pane = QFrame()
        pane.setObjectName("detailPane")
        pane.setStyleSheet(
            f"QFrame#detailPane {{ background-color: {theme.SURFACE}; border: 1px solid {theme.BORDER}; }}"
        )
        # No height of its own to insist on: when the strips take the room the pane shrinks and scrolls, the list does not
        pane.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Ignored)
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(theme.SP_MD, theme.SP_MD, theme.SP_MD, theme.SP_MD)
        layout.setSpacing(theme.SP_SM)
        self._pane = pane

        # Rule A (owner layout 2026-11-30): no scroll around the pages; each page scrolls its own data above its fixed
        # bottom bar (a line, the one message area, the buttons)
        self._pages = QStackedWidget()

        self._empty_page = QWidget()
        empty = QVBoxLayout(self._empty_page)
        empty.setContentsMargins(0, 0, 0, 0)
        empty.setSpacing(theme.SP_SM)
        self._empty_scroll = catalog_pages.page_scroll("emptyScroll")
        self._empty_scroll.setMinimumHeight(1)  # (0 would mean "unset"): the strips may squeeze the empty pane; its line scrolls
        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        self._empty_label = _plain_label(EMPTY_PANE_TEXT, wrap=True)
        _muted(self._empty_label)
        column.addWidget(self._empty_label)
        column.addStretch(1)
        self._empty_scroll.setWidget(content)
        content.setAutoFillBackground(False)  # QScrollArea.setWidget turns it on
        empty.addWidget(self._empty_scroll, 1)
        # the result of a Remove whose row left the list has no Details page to sit on: it shows in this bar
        self._empty_bar = catalog_pages.BottomBar()
        self._empty_message = self._empty_bar.message_area()
        self._empty_generate_btn = self._generate_button()
        self._empty_bar.button_row().addWidget(self._empty_generate_btn)
        empty.addWidget(self._empty_bar)
        self._empty_bar.hide()
        self._pages.addWidget(self._empty_page)

        self._details_page = self._build_details()
        self._pages.addWidget(self._details_page)
        self._url_page = AddByUrlPage()
        self._licence_page = LicencePage()
        self._preview_page = AddPreviewPage()
        self._package_page = PackagePreviewPage()
        self._update_page = UpdatePreviewPage()
        self._remove_page = RemovePage()
        for page in self._all_review_pages():
            self._pages.addWidget(page)
        self._url_page.primary_pressed.connect(self._on_url_primary)
        self._url_page.back_pressed.connect(self._on_page_back)
        self._licence_page.primary_pressed.connect(self._start_download)
        self._licence_page.back_pressed.connect(self._on_page_back)
        self._preview_page.primary_pressed.connect(self._on_preview_primary)
        self._preview_page.back_pressed.connect(self._on_preview_back)
        self._package_page.primary_pressed.connect(self._on_package_primary)
        self._package_page.back_pressed.connect(self._on_package_back)
        self._update_page.primary_pressed.connect(self._on_update_primary)
        self._update_page.back_pressed.connect(self._on_update_back)
        self._remove_page.primary_pressed.connect(self._on_remove_primary)
        self._remove_page.back_pressed.connect(self._on_page_back)
        self._show_page(self._empty_page)
        layout.addWidget(self._pages, 1)
        return pane

    def _build_details(self) -> QWidget:
        """The Details page: heading, description and the labelled rows scroll above a fixed bar (message, buttons)."""
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(theme.SP_SM)
        self._details_scroll = catalog_pages.page_scroll("detailsScroll")
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.SP_SM)
        self._detail_heading = ElidedLabel("", mode=Qt.TextElideMode.ElideRight, full_tooltip=True)
        _heading_font(self._detail_heading)
        layout.addWidget(self._detail_heading)
        self._detail_description = _plain_label(wrap=True)
        _muted(self._detail_description)
        layout.addWidget(self._detail_description)
        # The result of the last job: shown in the message area until another row is selected, the window closes or
        # the row's state moves on (D-03, D-18, finding 6)
        self._result: tuple[list[tuple[str, str]], bool, bool] | None = None
        self._result_expect: State | None = None  # the state the job leaves its row in
        self._result_from: State | None = None  # the row's state when the result was shown
        self._result_settled = False  # the row reached the expected state: any later change drops the result

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(theme.SP_SM)
        grid.setVerticalSpacing(catalog_pages.ROW_SPACING)
        grid.setColumnMinimumWidth(0, LABEL_COLUMN_WIDTH)
        grid.setColumnStretch(1, 1)
        self._field_rows: dict[str, tuple[QLabel, QWidget]] = {}
        for index, (key, title) in enumerate(FIELDS):
            label = _plain_label(title)
            label.setMinimumWidth(LABEL_COLUMN_WIDTH)
            value = self._make_value(key)
            grid.addWidget(label, index, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(value, index, 1)
            self._field_rows[key] = (label, value)
        layout.addLayout(grid)
        layout.addStretch(1)
        self._details_scroll.setWidget(content)
        content.setAutoFillBackground(False)  # QScrollArea.setWidget turns it on
        root.addWidget(self._details_scroll, 1)

        # The fixed bar: the row's message (or the last job's result), then the buttons, left to right: Generate
        # Tables, the plain ones, then the one primary of the row's status, rightmost
        self._details_bar = catalog_pages.BottomBar()
        self._detail_message = self._details_bar.message_area()
        self._button_row = self._details_bar.button_row()
        self._result_generate_btn = self._generate_button()
        self._button_row.addWidget(self._result_generate_btn)
        self._vars_btn = self._details_plain_button(SET_VARS_TEXT, self._on_vars_clicked)
        self._remove_btn = self._details_plain_button(REMOVE_THIS_TEXT, self._on_remove_clicked)
        self._update_btn = self._details_plain_button(UPDATE_THIS_TEXT, self._on_update_clicked)
        self._add_btn = self._details_primary_button(ADD_THIS_TEXT, self._on_add_clicked)
        self._reinstall_btn = self._details_primary_button(REINSTALL_THIS_TEXT, self._on_reinstall_clicked)
        root.addWidget(self._details_bar)
        return page

    def _all_review_pages(self) -> tuple[ReviewPage, ...]:
        return (
            self._url_page, self._licence_page, self._preview_page, self._package_page, self._update_page,
            self._remove_page,
        )

    def _generate_button(self) -> QPushButton:
        """A hidden plain Generate Tables button of a bottom bar, shown with a result that asks for it."""
        button = QPushButton(GENERATE_TEXT)
        button.setAutoDefault(False)
        button.setDefault(False)
        button.setMinimumHeight(CONTROL_HEIGHT)
        button.clicked.connect(self.generate_requested)
        button.hide()
        return button

    def message_area(self) -> catalog_pages.MessageArea:
        """The message area of the page shown: the Details page's, the empty page's or the open review page's."""
        current = self._pages.currentWidget()
        if current is self._details_page:
            return self._detail_message
        if current is self._empty_page:
            return self._empty_message
        return current.message_area()

    def _details_plain_button(self, text: str, slot) -> QPushButton:
        """A plain button of the Details page (Remove This Library, Set Path Variables..., a disabled Update This Library)."""
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setDefault(False)
        button.setMinimumHeight(CONTROL_HEIGHT)
        button.clicked.connect(slot)
        button.hide()
        self._button_row.addWidget(button)
        return button

    def _details_primary_button(self, text: str, slot) -> QPushButton:
        """A primary (accent) button of the Details page; only one is visible for a row, and none without a row."""
        button = QPushButton(text)
        button.setStyleSheet(theme.PRIMARY_BUTTON_QSS)
        button.setAutoDefault(False)
        button.setDefault(False)
        button.setMinimumHeight(CONTROL_HEIGHT)
        button.clicked.connect(slot)
        button.hide()
        self._button_row.addWidget(button)
        return button

    def _make_value(self, key: str) -> QWidget:
        if key == "repository":
            return _LinkLabel()
        if key == "folder":
            folder = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
            _mono(folder)
            return folder
        if key in ("vars", "version"):
            box = QWidget()
            lay = QVBoxLayout(box) if key == "vars" else QHBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(theme.SP_XS if key == "version" else 0)
            return box
        return _plain_label(wrap=True)

    def _show_page(self, page: QWidget) -> None:
        """Make page the current page; the other pages stop asking for height, so the pane fits the page shown."""
        for index in range(self._pages.count()):
            other = self._pages.widget(index)
            other.setSizePolicy(
                QSizePolicy.Policy.Preferred if other is page else QSizePolicy.Policy.Ignored,
                QSizePolicy.Policy.Preferred if other is page else QSizePolicy.Policy.Ignored,
            )
        self._pages.setCurrentWidget(page)
        self._fit_timer.start()

    def _page_bar(self, page: QWidget) -> QWidget | None:
        if page is self._details_page:
            return self._details_bar
        if page is self._empty_page:
            return self._empty_bar
        return page.bottom_bar() if isinstance(page, ReviewPage) else None

    def _fit_detail(self) -> None:
        """Keep the shown page's bottom bar whole: the pane never gets shorter than its margins, the bar and one control.

        The data above the bar scrolls instead (Rule B, owner layout 2026-11-30).
        """
        self._pages.updateGeometry()
        bar = self._page_bar(self._pages.currentWidget())
        minimum = 0  # no bar shown (the empty page without a result): the strips may squeeze the pane as before
        if bar is not None and not bar.isHidden():
            bar.layout().activate()
            bar_height = max(bar.sizeHint().height(), bar.minimumSizeHint().height()) + theme.SP_SM
            margins = self._pane.layout().contentsMargins()
            minimum = margins.top() + margins.bottom() + bar_height + CONTROL_HEIGHT
        if self._pane.minimumHeight() != minimum:
            self._pane.setMinimumHeight(minimum)

    # ── The splitter ──────────────────────────────────────────────────────────────────────────

    def _on_splitter_moved(self, *_args) -> None:
        self._split_user = True

    def _apply_split(self) -> None:
        """About 45 % list and 55 % pane; the list keeps 120 px and the pane 200 px while the window has room for both."""
        if self._split_user:
            return
        total = self._splitter.height() - self._splitter.handleWidth()
        if total <= 0:
            return
        list_height = round(total * _LIST_SHARE)
        pane_height = total - list_height
        if pane_height < PANE_MINIMUM_HEIGHT:  # short of room: the list keeps its 120 px, the pane (and its bar) the rest
            pane_height = min(PANE_MINIMUM_HEIGHT, max(0, total - LIST_MINIMUM_HEIGHT))
        list_height = max(LIST_MINIMUM_HEIGHT, total - pane_height)
        self._splitter.setSizes([list_height, max(0, total - list_height)])

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_header()
        self._apply_split()

    def _fit_header(self) -> None:
        """The header sentence stays one whole line while the path keeps its room beside it; else it takes two lines.

        Wrapped, it is about half its one-line width (never so wide that the path gets less than its room), so the path
        beside it keeps as much of its text as the row allows.
        """
        label = self._installed_in
        metrics = label.fontMetrics()
        margins = self.layout().contentsMargins()
        row = self.width() - margins.left() - margins.right() - theme.SP_XS
        one_line = metrics.horizontalAdvance(INSTALLED_IN_TEXT) + 2 * label.margin()
        wrap = one_line > row - HEADER_PATH_MINIMUM
        if wrap:
            width = max(1, min(row - HEADER_PATH_MINIMUM, math.ceil(one_line / 2) + 4 * metrics.averageCharWidth()))
            if label.width() != width or label.minimumWidth() != width:
                label.setFixedWidth(width)
        elif label.maximumWidth() != _NO_LIMIT:
            label.setMinimumWidth(0)
            label.setMaximumWidth(_NO_LIMIT)
        if wrap != label.wordWrap():
            label.setWordWrap(wrap)
            label.updateGeometry()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if event.spontaneous():
            return
        if not self._fresh:  # reopened after a close: an empty search, and the record and Git are read again
            self._search.clear()
            self._reload(reset=False)
        self._apply_split()
        self._search.setFocus()

    # ── Loading ───────────────────────────────────────────────────────────────────────────────

    def _reload(self, *, reset: bool) -> None:
        """Read the record, build the rows and strips at once, then start the background checks."""
        self._load()
        self._start_background(reset=reset)
        self._fresh = True

    def _load(self) -> None:
        self._path_label.set_full_text(f"{self._root.as_posix()}/ThirdParty")
        self._mf = self._services.load_manifest(self._root)
        self._rebuild_rows()
        self._update_strips()
        self._refresh_actions()

    def _start_background(self, *, reset: bool) -> None:
        """The Git check, the staging clean-up and the KiCad variable read, each on its own daemon thread."""
        for task in self._background:
            task.cancel()
        self._background = []
        if reset:
            self._net_status = None
            self._kicad_vars = None
            self._vars_read = False
            self._refresh_actions()
        gen, root, services = self._gen, self._root, self._services
        self._background = [
            run_in_background(
                lambda: services.net_status(root),
                lambda result, g=gen: self._on_net(g, result),
                lambda text, g=gen: self._on_net_failed(g, text),
                name="catalog-git-check",
            ),
            run_in_background(
                lambda: services.clean_staging(root),
                lambda result, g=gen: self._on_cleaned(g, result),
                lambda text, g=gen: self._on_step_failed(g, text),
                name="catalog-clean-staging",
            ),
            run_in_background(
                lambda: services.current_path_vars(),
                lambda result, g=gen: self._on_vars(g, result),
                lambda text, g=gen: self._on_vars(g, None),
                name="catalog-kicad-variables",
            ),
        ]
        self._start_index_read(gen)
        self._start_view_read()

    def _start_view_read(self) -> None:
        """Read KiCad's settings and record of installed add-ons off the GUI thread and combine them with the listings (D-38).

        Run at every load, after KiCad's add-on list was read and after a KiCad-way job; only the newest read
        answers. Until the first answer every row of KiCad's list waits (status.READING_KICAD_TEXT).
        """
        self._view_seq += 1
        seq, gen, services, listings = self._view_seq, self._gen, self._services, self._listings

        def read():
            setup = services.kicad_setup()
            installed = setup if isinstance(setup, Issue) else services.read_installed(setup)
            return services.kicad_view(setup, installed, listings)

        self._track(
            run_in_background(
                read,
                lambda view, g=gen, q=seq: self._on_view(g, q, view),
                lambda text, g=gen, q=seq: self._on_view_failed(g, q, text),
                name="catalog-kicad-view",
            )
        )

    def _on_view(self, gen: int, seq: int, view) -> None:
        if gen != self._gen or seq != self._view_seq:
            return
        old, self._kicad_view = self._kicad_view, view
        # The rows read the view only for the listings and KiCad's records: with neither, or with the same view,
        # nothing changes, and the list is not rebuilt under a folder size that is being measured
        records = bool(getattr(view, "installed", None)) or bool(getattr(old, "installed", None))
        if view == old or not (self._listings or records):
            return
        self._rebuild_rows()
        self._refresh_actions()

    def _on_view_failed(self, gen: int, seq: int, text: str) -> None:
        if gen != self._gen or seq != self._view_seq:
            return
        self.log_line.emit(STEP_FAILED.format(text=text), "error")
        issue = Issue(Severity.ERROR, "kicad.not_read", KICAD_UNREAD_TEXT)
        self._on_view(gen, seq, self._services.kicad_view(issue, issue, self._listings))

    def _start_index_read(self, gen: int) -> None:
        """Read KiCad's add-on list on a daemon thread unless a live one was read already (a failed read is tried again)."""
        if self._index_ok:
            return
        self._index_state = "reading"
        self._update_index_line()
        services = self._services
        self._background.append(
            run_in_background(
                lambda: services.read_index(),
                lambda result, g=gen: self._on_index(g, result),
                lambda text, g=gen: self._on_index_failed(g, text),
                name="catalog-addon-list",
            )
        )

    def _on_index(self, gen: int, result) -> None:
        if gen != self._gen:
            return
        if not isinstance(result, addons.IndexRead):
            result = addons.IndexRead((), Issue(Severity.ERROR, "addons.unreadable", addons.ODD_TEXT), False, "")
        self._listings = tuple(result.listings)
        self._index_issue = result.issue
        self._copy_date = result.copy_date if result.issue is not None else ""
        if result.issue is None:
            self._index_state, self._index_ok = "ok", True
        else:
            self._index_state = "copy" if self._listings else "failed"
        self._update_index_line()
        self._rebuild_rows()
        self._refresh_actions()
        self._start_view_read()  # the offers follow the listings

    def _update_index_line(self) -> None:
        """The muted line about KiCad's add-on list: shown while it is read and when only a kept copy or nothing is there.

        A review page (Add, Update, Remove) has the room instead: the line is hidden while one is open, so its
        buttons stay in view in the shortest window.
        """
        state, issue = self._index_state, self._index_issue
        text, tip = "", ""
        if state == "reading":
            text = INDEX_READING_TEXT
        elif state == "copy":
            text, tip = INDEX_COPY_TEXT.format(date=self._copy_date), issue.text if issue is not None else ""
        elif state == "failed":
            text, tip = INDEX_FAILED_TEXT, issue.text if issue is not None else ""
        show = bool(text) and self._page_kind is None
        line = self._index_line
        if line.text() != text:
            line.setText(text)
            line.setAccessibleName(text)
        if line.toolTip() != tip:
            line.setToolTip(tip)
        if line.isHidden() == show:
            line.setVisible(show)
            self.layout().activate()  # the splitter has its new height before the split is worked out
            self._apply_split()

    def _on_index_failed(self, gen: int, text: str) -> None:
        if gen != self._gen:
            return
        self.log_line.emit(STEP_FAILED.format(text=text), "error")
        self._on_index(gen, addons.IndexRead((), Issue(Severity.ERROR, "addons.unreadable", addons.ODD_TEXT), False, ""))

    def _stop_background(self) -> None:
        """Drop every outstanding result: the window closed or the collection changed."""
        self._gen += 1
        self._check_cancel.set()
        self._check_cancel = threading.Event()
        for task in self._background:
            task.cancel()
        self._background = []
        self._fit_timer.stop()
        self._focus_timer.stop()
        self._manual_check = False
        self._size_cache.clear()
        self._size_queue.clear()
        self._size_stale.clear()
        self._size_running = None
        if self._size_task is not None:
            self._size_task.cancel()
            self._size_task = None

    def _track(self, task: BackgroundTask) -> BackgroundTask:
        """Remember a background task so a close or a root change can drop its result."""
        self._background = [t for t in self._background if not t.is_done()]
        self._background.append(task)
        return task

    def _on_net(self, gen: int, result) -> None:
        if gen != self._gen:
            return
        self._net_status = result
        self._update_strips()
        self._refresh_actions()

    def _on_net_failed(self, gen: int, text: str) -> None:
        if gen != self._gen:
            return
        self.log_line.emit(STEP_FAILED.format(text=text), "error")
        refusal = Issue(
            Severity.ERROR,
            "catalog.git_check_failed",
            "Git could not be checked. Reopen the catalog to try again.",
        )
        self._on_net(gen, ops.NetStatus(None, None, refusal, None))

    def _on_cleaned(self, gen: int, issues) -> None:
        if gen != self._gen:
            return
        for issue in issues or ():
            self.log_line.emit(issue.text, "warning")

    def _on_step_failed(self, gen: int, text: str) -> None:
        if gen != self._gen:
            return
        self.log_line.emit(STEP_FAILED.format(text=text), "error")

    def _on_vars(self, gen: int, result) -> None:
        if gen != self._gen:
            return
        self._kicad_vars = dict(result) if isinstance(result, dict) else None
        self._vars_read = True
        self._refresh_details()

    # ── The list ──────────────────────────────────────────────────────────────────────────────

    def _make_item(self, row: status.Row) -> QTreeWidgetItem:
        text, token, tip = _status_cell(
            row, list_read=self._index_state in ("ok", "copy"), unknown=self._unknown_updates(),
        )
        item = QTreeWidgetItem([row.name, text, row.licence_label, ""])
        item.setData(0, _ROW_ID, row.id)
        item.setToolTip(0, row.name)
        item.setToolTip(1, tip)
        item.setToolTip(2, row.licence_label)
        if token is not None:
            item.setForeground(1, QBrush(QColor(token)))
        if row.licence_class is LicenceClass.UNKNOWN:
            item.setForeground(2, QBrush(QColor(theme.MUTED)))
        self._set_size_cell(item, row)
        item.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return item

    def _unknown_updates(self) -> frozenset:
        return getattr(self._kicad_view, "unknown_updates", frozenset()) or frozenset()

    @staticmethod
    def _kicad_gone(row: status.Row) -> bool:
        """KiCad's record names this package but its folders are gone (finding 9): Folders gone, Remove only."""
        return row.state is State.FOLDER_MISSING and row.kicad is not None and row.entry is None

    @staticmethod
    def _on_disk(row: status.Row) -> bool:
        """True for a row whose own folder exists in ThirdParty, so its size is the size on disk.

        A library installed the KiCad way has no folder of its own there (its folder is KiCad's whole add-on folder):
        its size is the one KiCad's record or list gives. A second copy is the old clone's own folder (D-44).
        """
        return row.kicad is None and row.state in (
            State.INSTALLED, State.UPDATE_AVAILABLE, State.NOT_IN_CATALOG, State.SECOND_COPY,
        )

    def _set_size_cell(self, item: QTreeWidgetItem, row: status.Row) -> None:
        """The Size cell: the size on disk of an installed folder (Calculating... until measured), else the listed size."""
        if not self._on_disk(row):
            text, tip, muted = row.size_text, row.size_text, row.size_mb is None
        elif row.folder not in self._size_cache:
            text, tip, muted = SIZE_PENDING_TEXT, SIZE_PENDING_TEXT, True
        elif self._size_cache[row.folder] is None:
            text, tip, muted = SIZE_UNKNOWN_TEXT, SIZE_UNKNOWN_TEXT, True
        else:
            text = status.size_text(math.ceil(self._size_cache[row.folder] / 1_000_000))
            tip, muted = SIZE_ON_DISK_TIP.format(size=text), False
        item.setText(3, text)
        item.setToolTip(3, tip)
        item.setForeground(3, QBrush(QColor(theme.MUTED)) if muted else QBrush())

    def _rebuild_rows(self) -> None:
        keep = self.selected_id()
        known = self._services.curated if self._services.curated is not None else curated_list.CURATED
        self._rows = list(
            self._services.row_statuses(
                self._root, self._mf, curated=known, updates=self._updates, listings=self._listings,
                kicad=self._kicad_view,
            )
        )
        tree = self._tree
        tree.blockSignals(True)
        try:
            tree.clear()
            for row in self._rows:
                item = self._make_item(row)
                tree.addTopLevelItem(item)
                if row.id == keep:
                    tree.setCurrentItem(item)
                    item.setSelected(True)
        finally:
            tree.blockSignals(False)
        self._apply_filter()
        for row in sorted(self._rows, key=lambda r: r.id != keep):  # the selected row's folder first
            if self._on_disk(row):
                self._request_size(row.folder)
        self._pump_sizes()

    def _row_text(self, row: status.Row) -> list[str]:
        repository = self._repository_url(row)
        return [row.name, self._description(row), repository]

    def _apply_filter(self, *_args) -> None:
        needle = self._search.text().strip().casefold()
        by_id = {row.id: row for row in self._rows}
        shown = 0
        for index in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(index)
            row = by_id[item.data(0, _ROW_ID)]
            match = not needle or any(needle in text.casefold() for text in self._row_text(row))
            item.setHidden(not match)
            shown += 1 if match else 0
        current = self._tree.currentItem()
        if current is not None and current.isHidden():
            self._tree.clearSelection()
            self._tree.setCurrentIndex(QModelIndex())
        self._list_stack.setCurrentWidget(self._tree if shown else self._empty_list)
        self._on_selection_changed()

    def selected_id(self) -> str | None:
        """The id of the selected row, or None."""
        selected = self._tree.selectedItems()
        return selected[0].data(0, _ROW_ID) if selected else None

    def current_row(self) -> status.Row | None:
        """The selected row, or None."""
        wanted = self.selected_id()
        return next((row for row in self._rows if row.id == wanted), None)

    def eventFilter(self, watched, event):
        if watched is self._search and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Down:
            self._focus_list()
            return True
        return super().eventFilter(watched, event)

    def _focus_list(self) -> None:
        if self._list_stack.currentWidget() is not self._tree:
            return
        self._tree.setFocus()
        if self._tree.currentItem() is None:
            for index in range(self._tree.topLevelItemCount()):
                item = self._tree.topLevelItem(index)
                if not item.isHidden():
                    self._tree.setCurrentItem(item)
                    item.setSelected(True)
                    break

    # ── The detail pane ───────────────────────────────────────────────────────────────────────

    def _on_selection_changed(self) -> None:
        selected = self.selected_id()
        if selected != self._shown_id:
            self._result = None  # another row: the result of the last job goes
        self._shown_id = selected
        self._refresh_details()

    def _refresh_details(self) -> None:
        if self._page_kind is not None:  # a review page is open: a late result never pulls it away
            return
        row = self.current_row()
        if row is None:
            self._render_result(self._result, self._empty_message, self._empty_generate_btn)
            self._empty_bar.setVisible(self._result is not None or not self._empty_message.is_empty())
            self._show_page(self._empty_page)
            return
        self._render_result(None, self._empty_message, self._empty_generate_btn)  # a row is shown: the empty page's result goes
        self._empty_bar.hide()
        self._fill_details(row)
        self._show_page(self._details_page)

    def _fill_details(self, row: status.Row) -> None:
        """Set every Details row for this row; a row that does not apply is hidden, none is ever blank."""
        installed = row.state in (State.INSTALLED, State.UPDATE_AVAILABLE)
        on_disk = self._on_disk(row)  # never KiCad's add-on folder: a KiCad-way size is KiCad's install size (D-40)
        problem = row.state in (State.FOLDER_MISSING, State.NOT_IN_CATALOG, State.SECOND_COPY)
        in_kicad = row.state is State.INSTALLED_IN_KICAD  # read-only: KiCad's manager installed it from another list
        kicad_way = self._is_kicad_row(row)
        self._detail_heading.set_full_text(row.name)
        description = self._description(row)
        self._detail_description.setText(description)
        self._detail_description.setVisible(bool(description))

        url = self._repository_url(row)
        self._set_repository(url)
        listed = self._listed_text(row)
        self._set_value("listed", listed)
        self._set_value("licence", self._licence_text(row))
        self._set_value("size", self._size_text(row) if on_disk else self._size_estimate(row))
        self._set_value("libraries", self._libraries_text(row, on_disk))
        self._fill_vars(row)
        self._fill_version(row)
        self._set_value("updates", self._updates_text(row))
        folder = self._field_rows["folder"][1]
        gone = self._kicad_gone(row)  # no folder, libraries or version to show: only the message and Remove
        folder.set_full_text("" if gone else row.folder.as_posix())  # never KiCad's whole add-on folder (finding 9)

        self._show_field("repository", bool(url))
        self._show_field("listed", bool(listed))
        for key in ("licence", "size", "libraries", "vars"):
            self._show_field(key, True)
        self._show_field("libraries", not gone)
        self._show_field("version", installed or in_kicad)
        self._show_field("updates", installed)
        self._show_field("folder", (installed or problem or in_kicad) and not gone)
        addable = row.curated is not None or (row.listing is not None and row.addable)
        self._add_btn.setVisible(row.state is State.NOT_INSTALLED and addable)
        # Reinstall is the collection's (D-05): never for a library of KiCad's list whose folders are gone (finding 9)
        self._reinstall_btn.setVisible(row.state is State.FOLDER_MISSING and row.entry is not None)
        # the app manages a library its catalog.json lists, or one of KiCad's list that KiCad's record holds (D-40);
        # an Installed in KiCad row is KiCad's alone: no button at all
        managed = row.entry is not None or (kicad_way and row.kicad is not None and row.listing is not None)
        self._update_btn.setVisible(installed and managed)
        self._update_btn.setStyleSheet(theme.PRIMARY_BUTTON_QSS if row.state is State.UPDATE_AVAILABLE else "")
        self._remove_btn.setVisible(
            ((installed or row.state is State.FOLDER_MISSING) and managed) or row.state in (State.NOT_IN_CATALOG, State.SECOND_COPY)
        )
        self._vars_btn.setVisible(installed and self._vars_differ)
        self._fill_message(row)
        self._refresh_detail_buttons()

    # -- the rows --

    def _show_field(self, key: str, visible: bool) -> None:
        label, value = self._field_rows[key]
        label.setVisible(visible)
        value.setVisible(visible)

    def _set_value(self, key: str, text: str) -> None:
        self._field_rows[key][1].setText(text)

    @staticmethod
    def _description(row: status.Row) -> str:
        """The one-line description: the row's own (the curated one, or the one KiCad's list gives)."""
        return row.description or (row.curated.description if row.curated is not None else "")

    def _listed_text(self, row: status.Row) -> str:
        """Where the library is listed (the Listed in row); '' for a folder the record does not list."""
        if row.origin == "curated":
            return LISTED_CURATED_TEXT
        if row.origin == "addon":
            if row.listing is not None and self._index_state == "copy" and self._copy_date:
                return LISTED_ADDON_COPY_TEXT.format(date=self._copy_date)
            return LISTED_ADDON_TEXT
        return LISTED_URL_TEXT if row.origin == "url" else ""

    @staticmethod
    def _repository_url(row: status.Row) -> str:
        """The repository page of a row without the .git ending (a listing's own page when nothing else is known); '' for a folder the record does not list."""
        if row.entry is not None:
            url = row.entry.url
        elif row.curated is not None:
            url = row.curated.url
        else:
            url = row.listing.page if row.listing is not None else ""
        return url.removesuffix(".git").rstrip("/")

    def _set_repository(self, url: str) -> None:
        self._field_rows["repository"][1].set_url(url)

    @staticmethod
    def _licence_text(row: status.Row) -> str:
        if row.licence_class is LicenceClass.NOT_STATED:
            text = NOT_STATED_TEXT
        elif row.licence_class is LicenceClass.UNKNOWN:
            text = LICENCE_UNREADABLE_TEXT
        else:
            text = row.licence_label
        entry = row.entry
        if entry is not None and entry.acknowledged:
            when = f" on {entry.acknowledged_on}" if entry.acknowledged_on else ""
            text += f" (you confirmed you read the terms{when})"
        return text

    @staticmethod
    def _size_estimate(row: status.Row) -> str:
        return "Unknown" if row.size_mb is None else f"about {row.size_text}"

    def _size_text(self, row: status.Row) -> str:
        """The folder's size on disk for the Details page; measured off the GUI thread, so it reads Calculating... first."""
        folder = row.folder
        if folder in self._size_cache:
            size = self._size_cache[folder]
            return SIZE_UNKNOWN_TEXT if size is None else SIZE_ON_DISK_TIP.format(size=status.size_text(math.ceil(size / 1_000_000)))
        self._request_size(folder, first=True)
        self._pump_sizes()
        return SIZE_PENDING_TEXT

    def _request_size(self, folder: Path, *, first: bool = False) -> None:
        """Queue a folder for measuring (first puts it next); a measured, queued or running folder is not queued twice."""
        if folder in self._size_cache or (folder == self._size_running and folder not in self._size_stale):
            return
        if folder in self._size_queue:
            if first:
                self._size_queue.remove(folder)
                self._size_queue.insert(0, folder)
            return
        if first:
            self._size_queue.insert(0, folder)
        else:
            self._size_queue.append(folder)

    def _pump_sizes(self) -> None:
        """Start the next measurement when none runs: the folders are measured one after another, never in parallel."""
        if self._size_running is not None or not self._size_queue:
            return
        folder = self._size_queue.pop(0)
        self._size_running = folder
        services, gen = self._services, self._gen
        self._size_task = run_in_background(
            lambda: int(services.size_on_disk(folder)),
            lambda result, g=gen: self._on_size(g, folder, result),
            lambda text, g=gen: self._on_size(g, folder, None),
            name="catalog-folder-size",
        )

    def _on_size(self, gen: int, folder: Path, size: int | None) -> None:
        if gen != self._gen:
            return
        self._size_running = None
        self._size_task = None
        if folder in self._size_stale:  # the folder changed while it was measured: the value is dropped
            self._size_stale.discard(folder)
        else:
            self._size_cache[folder] = size
            self._update_size_cells(folder)
        self._pump_sizes()

    def _update_size_cells(self, folder: Path) -> None:
        """Write a measured size into its list cell and the Details page, in place: selection and search stay."""
        by_id = {row.id: row for row in self._rows}
        for index in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(index)
            row = by_id.get(item.data(0, _ROW_ID))
            if row is not None and row.folder == folder and self._on_disk(row):
                self._set_size_cell(item, row)
        current = self.current_row()
        if current is not None and current.folder == folder:
            self._refresh_details()

    def _forget_size(self, id: str) -> None:
        """A finished Add, Update or Reinstall changed this library's folder: it is measured again."""
        for row in self._rows:
            if row.id == id:
                folder = row.folder
                self._size_cache.pop(folder, None)
                if folder in self._size_queue:
                    self._size_queue.remove(folder)
                if folder == self._size_running:
                    self._size_stale.add(folder)

    def _libraries_text(self, row: status.Row, on_disk: bool) -> str:
        if self._is_kicad_row(row):  # counted in KiCad's add-on folder when KiCad's record holds it (D-40)
            kept = (getattr(self._kicad_view, "libraries", None) or {}).get(row.id) if row.kicad is not None else None
            if kept is None:
                return LIBRARIES_UNKNOWN_TEXT
            return KICAD_LIBRARIES_TEXT.format(
                symbols=catalog_pages.kind_count(kept[0], "symbol"),
                footprints=catalog_pages.kind_count(kept[1], "footprint"),
            )
        if on_disk and self._scan is not None:
            prefix = f"ThirdParty/{row.folder.name}/".casefold()

            def count(libraries) -> int:
                return sum(1 for lib in libraries if lib.rel_path.replace("\\", "/").casefold().startswith(prefix))

            return counts.library_list(count(self._scan.symbol_libs), count(self._scan.footprint_libs))
        known = row.curated
        if known is not None and (known.symbol_libs or known.footprint_libs):
            return counts.library_list(known.symbol_libs, known.footprint_libs)
        return LIBRARIES_UNKNOWN_TEXT

    def _fill_vars(self, row: status.Row) -> None:
        """One line per path variable: its name in Mono and whether KiCad has it set to this library's folder (CAT-06)."""
        box = self._field_rows["vars"][1]
        self._clear_layout(box.layout())
        self._vars_differ = False
        if self._is_kicad_row(row):  # D-39: KiCad finds the 3D models of its add-ons itself; no path variable is offered
            box.layout().addWidget(_plain_label(KICAD_VARS_TEXT, wrap=True))
            return
        names = row.entry.vars if row.entry is not None else (row.curated.vars if row.curated is not None else {})
        wanted = self._services.path_vars(self._root, [CatalogEntry(row.id, "", "", vars=dict(names))])
        if not wanted:
            box.layout().addWidget(_plain_label(NO_VARS_TEXT, wrap=True))
            return
        for name in sorted(wanted):
            text, token = self._var_state(name, wanted[name])
            self._vars_differ = self._vars_differ or text in (VAR_NOT_SET_TEXT, VAR_DIFFERENT_TEXT)
            line = QWidget()
            lay = QHBoxLayout(line)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(theme.SP_SM)
            title = _plain_label(name)
            _mono(title)
            state = _plain_label(text, wrap=True)
            state.setStyleSheet(f"color: {token};")
            lay.addWidget(title)
            lay.addWidget(state, 1)
            box.layout().addWidget(line)

    def _var_state(self, name: str, expected: str) -> tuple[str, str]:
        if not self._vars_read:
            return VARS_PENDING_TEXT, theme.MUTED
        current = self._kicad_vars
        if current is None:
            return VAR_NO_SETTINGS_TEXT, theme.MUTED
        if name not in current:
            return VAR_NOT_SET_TEXT, theme.AMBER
        if _same_path(current[name], expected):
            return VAR_SET_TEXT, theme.SUCCESS
        return VAR_DIFFERENT_TEXT, theme.AMBER

    def _fill_version(self, row: status.Row) -> None:
        box = self._field_rows["version"][1]
        self._clear_layout(box.layout())
        entry = row.entry
        if entry is None:
            if row.kicad is not None:  # the version KiCad's record holds, and the day KiCad installed it
                box.layout().addWidget(_plain_label(self._kicad_version_text(row.kicad)))
                box.layout().addStretch(1)
            return
        commit = _plain_label(entry.commit[:7] if entry.commit else UNKNOWN_TEXT)
        if entry.commit:
            _mono(commit)
        box.layout().addWidget(commit)
        if entry.added_on:
            box.layout().addWidget(_plain_label(f"(added {entry.added_on})"))
        box.layout().addStretch(1)

    @staticmethod
    def _kicad_version_text(record) -> str:
        """`{version} (added {date})` from KiCad's record; the version alone when the record has no install time."""
        version = getattr(record, "version", "") or UNKNOWN_TEXT
        stamp = getattr(record, "install_timestamp", 0)
        if not stamp:
            return version
        try:
            date = datetime.fromtimestamp(stamp).strftime("%Y-%m-%d")
        except (OverflowError, OSError, ValueError):
            return version
        return KICAD_VERSION_TEXT.format(version=version, date=date)

    def _kicad_updates_text(self, row: status.Row) -> str:
        """The Updates row of a library installed the KiCad way: what KiCad's list says, or why the app leaves it (D-40)."""
        if getattr(row.kicad, "pinned", False):
            return pinned_prefix() + KICAD_PINNED_TEXT
        if row.id in self._unknown_updates() and row.state is not State.UPDATE_AVAILABLE:
            return KICAD_UPDATES_UNKNOWN_TEXT.format(version=getattr(row.kicad, "version", "") or UNKNOWN_TEXT)
        if row.state is State.UPDATE_AVAILABLE:
            version = getattr(getattr(row.offer, "version", None), "version", "")
            return KICAD_UPDATES_NEWER_TEXT.format(version=version or UNKNOWN_TEXT)
        if self._index_state == "copy" and self._copy_date:
            return KICAD_UPDATES_COPY_TEXT.format(date=self._copy_date)
        if self._index_state in ("ok", "copy"):
            return KICAD_UPDATES_CURRENT_TEXT
        return UPDATES_NEVER_TEXT

    def _updates_text(self, row: status.Row) -> str:
        if self._is_kicad_row(row) and row.kicad is not None:
            return self._kicad_updates_text(row)
        if self._checking():
            return UPDATES_CHECKING_TEXT
        update = row.update
        if update is None or update.check is Check.NOT_CHECKED:
            return UPDATES_NEVER_TEXT
        if update.check is Check.UNKNOWN:
            return UPDATES_OFFLINE_TEXT
        if update.check is Check.BRANCH_GONE:
            return UPDATES_BRANCH_GONE_TEXT
        when = f" {time_wording(update.checked_at, self._clock())}" if update.checked_at is not None else ""
        outcome = "an update is available" if update.check is Check.AVAILABLE else "up to date"
        return f"Checked{when}: {outcome}"

    def _state_message(self, row: status.Row) -> list[tuple[str, str]]:
        """The row's own message for the Details message area, as (text, level) lines; [] when its state needs none."""
        if self._kicad_gone(row):  # never the collection's wording, never KiCad's whole add-on folder (finding 9)
            return [(KICAD_GONE_STRIP.format(name=row.name), "warning")]
        if row.state is State.FOLDER_MISSING:
            return [(FOLDER_MISSING_STRIP.format(folder=row.folder.as_posix(), repository=self._repository_url(row)), "error")]
        if row.state is State.NOT_IN_CATALOG:
            return [(NOT_IN_CATALOG_STRIP, "warning")]
        if row.state is State.SECOND_COPY:  # D-44: an old clone of a library of KiCad's list; only Remove applies
            name = row.listing.name if row.listing is not None else row.name
            return [(SECOND_COPY_STRIP.format(name=name), "warning")]
        if row.state is State.UPDATE_AVAILABLE and row.entry is not None and row.update is not None:
            text = UPDATE_STRIP.format(installed=row.entry.commit[:7], available=(row.update.remote_sha or "")[:7])
            return [(text, "warning")]
        if row.state is State.UPDATE_AVAILABLE and row.kicad is not None:  # the versions of KiCad's record and list
            available = getattr(getattr(row.offer, "version", None), "version", "") or UNKNOWN_TEXT
            text = UPDATE_STRIP.format(installed=getattr(row.kicad, "version", "") or UNKNOWN_TEXT, available=available)
            return [(text, "warning")]
        if row.state is State.INSTALLED_IN_KICAD:  # D-40: the catalog leaves it to KiCad
            repository = getattr(row.kicad, "repository_name", "") or OTHER_LIST_TEXT
            return [(INSTALLED_IN_KICAD_STRIP.format(repository=repository), "info")]
        if not row.addable and row.reason:  # why a library of KiCad's list cannot be added yet
            return [(row.reason, "info")]
        return []

    def _result_holds(self, row: status.Row) -> bool:
        """True while the result still describes the row: its state is the one at the result, or the one the job left.

        Once the row has reached the expected state (the job's own re-read answered) any other state drops it.
        """
        expect = self._result_expect
        if expect is None:  # a result without an expected state follows the selection and close rules only
            return True
        if self._result_settled:
            return row.state is expect
        if row.state is expect:
            self._result_settled = True
            return True
        return row.state is self._result_from

    def _fill_message(self, row: status.Row) -> None:
        """The Details message area: the last job's result while it stands (newest wins), else the row's own message."""
        if self._result is not None and not self._result_holds(row):
            self._result = None
        if self._result is not None:
            self._render_result(self._result, self._detail_message, self._result_generate_btn)
        else:
            self._detail_message.set_message(self._state_message(row))
            self._result_generate_btn.hide()
        self._fit_timer.start()

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

    # -- the result strip --

    def show_result(
        self, lines: list[tuple[str, str]], *, generate: bool, manifest_note: bool, expect: State | None = None,
    ) -> None:
        """Show what a job did on the selected row's page, until another row is selected or another action starts.

        lines are (text, level) with level "success" or "warning"; the window adds the glyph. generate adds the
        Generate Tables button; manifest_note adds the catalog.json line (only when the root is a git repository, D-03).
        expect is the state the job leaves its row in: the result leaves when the row's state moves on from it
        (finding 6); every job passes it, a direct call without it keeps the selection and close rules only.
        """
        self._result = (list(lines), bool(generate), bool(manifest_note))
        self._shown_id = self.selected_id()
        row = self.current_row()
        self._result_expect = expect
        self._result_from = row.state if row is not None else None
        self._result_settled = expect is not None and self._result_from is expect
        self._fill_result()

    def _fill_result(self) -> None:
        row = self.current_row()
        if row is not None and self._page_kind is None:
            self._fill_message(row)
        else:
            self._refresh_details()

    def _render_result(self, result, area: catalog_pages.MessageArea, button: QPushButton) -> None:
        """Show a result in a message area (the Details page's, or the empty page's for a row that left the list)."""
        if result is None:
            area.clear()
            button.hide()
            return
        lines, generate, note = result
        is_git = (self._root / ".git").exists()
        shown = [(text, "success" if level == "success" else "warning") for text, level in lines]
        area.set_message(shown, note=MANIFEST_NOTE_TEXT.format(collection=self._root.as_posix()) if note and is_git else "")
        button.setVisible(generate)
        self._fit_timer.start()

    # ── Strips and actions ────────────────────────────────────────────────────────────────────

    def _update_strips(self) -> None:
        mf = self._mf
        if isinstance(mf, Issue):
            text = RECORD_STRIP_TEXT.format(reason=mf.text, collection=self._root.as_posix())
            self._record_label.setText(text)
            self._record_label.setToolTip(text)
            self._record_label.setAccessibleName(text)
            self._record_strip.show()
        else:
            self._record_strip.hide()
        missing = too_old = old = False
        net = self._net_status
        if net is not None and net.refusal is not None:
            text = ERROR_GLYPH + net.refusal.text
            if net.refusal.code == "git.too_old":
                too_old = True
                self._git_too_old_label.setText(text)
                self._git_too_old_label.setAccessibleName(text)
            else:
                missing = True
                self._git_missing_label.setText(text)
                self._git_missing_label.setAccessibleName(text)
        elif net is not None and net.warning is not None:
            old = True
            text = WARNING_GLYPH + net.warning.text
            self._git_old_label.setText(text)
            self._git_old_label.setAccessibleName(text)
        self._git_missing_strip.setVisible(missing)
        self._git_too_old_strip.setVisible(too_old)
        self._git_old_strip.setVisible(old)
        self._apply_split()

    def _external_block(self, *, kicad: bool = False) -> str | None:
        """Why the actions cannot run for a reason outside this window's own job, or None.

        kicad is True for the KiCad way (D-38): it needs no Git and writes nothing in catalog.json, so only a
        finishing change and an outside block (a scan, the import or migration window) stop it.
        """
        if self._finishing:
            return FINISHING_TIP
        if self._blocked:
            return self._blocked
        if kicad:
            return None
        if isinstance(self._mf, Issue):
            return RECORD_UNREADABLE_TIP
        net = self._net_status
        if net is None:
            return GIT_CHECKING_TIP
        if net.refusal is not None:
            if net.refusal.code == "git.too_old":
                return GIT_TOO_OLD_TIP
            return GIT_MISSING_TIP if net.refusal.code == "git.not_found" else net.refusal.text
        return None

    def _action_block(self, *, kicad: bool = False) -> str | None:
        """Why the network actions cannot run right now, or None when they can (kicad: the KiCad way, no Git checks)."""
        job = self._job
        if job is not None:
            return WAIT_TIP.format(job=job_label(job.flow, job.name))
        return self._external_block(kicad=kicad)

    @staticmethod
    def _is_kicad_row(row: status.Row | None) -> bool:
        """True for a row of KiCad's add-on list (or KiCad's record) that the KiCad way adds or reinstalls (D-38)."""
        return row is not None and row.curated is None and row.entry is None and (row.listing is not None or row.kicad is not None)

    def _checking(self) -> bool:
        return self._manual_check or self._external_check

    def _refresh_actions(self) -> None:
        self._update_index_line()
        reason = self._action_block()
        checking = self._checking()
        page_open = self._flow is not None
        tip = reason or (PAGE_OPEN_TIP if page_open else "")
        self._check_btn.setText(CHECKING_TEXT if checking else CHECK_TEXT)
        self._check_btn.setEnabled(reason is None and not checking and not page_open)
        self._check_btn.setToolTip(tip)
        self._add_url_btn.setEnabled(reason is None and not page_open)
        self._add_url_btn.setToolTip(tip)
        self._refresh_detail_buttons()
        external, busy = self._external_block(kicad=bool(page_open and self._flow.kicad)), self._job is not None
        for page in self._all_review_pages():
            page.set_blocked(external)
            page.set_busy(busy)

    def _refresh_detail_buttons(self) -> None:
        """Enable the Details buttons: every one waits for a job or an outside reason, Update also needs an update to apply."""
        reason = self._action_block()
        row = self.current_row()
        kicad_way = self._is_kicad_row(row)
        kicad_reason = self._action_block(kicad=True) if kicad_way else reason  # the KiCad way never waits for Git (D-38)
        for button in (self._add_btn, self._reinstall_btn, self._remove_btn):
            button.setEnabled(kicad_reason is None)
            button.setToolTip(kicad_reason or "")
        self._vars_btn.setEnabled(reason is None)
        self._vars_btn.setToolTip(reason or "")
        update = row is not None and row.state is State.UPDATE_AVAILABLE
        self._update_btn.setEnabled(kicad_reason is None and update)
        if kicad_reason:
            tip = kicad_reason
        elif update or row is None:
            tip = ""
        elif kicad_way and row.kicad is not None:  # KiCad's list has no newer version, or KiCad keeps it pinned (D-40)
            if getattr(row.kicad, "pinned", False):
                tip = PINNED_TIP
            elif row.id in self._unknown_updates():  # finding 10a: the state is not known, so not "up to date"
                tip = KICAD_UPDATES_UNKNOWN_TEXT.format(version=getattr(row.kicad, "version", "") or UNKNOWN_TEXT)
            else:
                tip = UPDATE_CURRENT_TIP
        elif row.update is not None and row.update.check is Check.CURRENT:
            tip = UPDATE_CURRENT_TIP
        else:
            tip = UPDATE_UNKNOWN_TIP
        self._update_btn.setToolTip(tip)

    def _on_check_clicked(self) -> None:
        """Check for Updates on a daemon thread; the result is dropped when the window closed or the collection changed."""
        if self._checking() or self._action_block() is not None or isinstance(self._mf, Issue):
            return
        services, root, mf, net = self._services, self._root, self._mf, self._net_status.net
        cancel, gen = self._check_cancel, self._gen
        self._manual_check = True
        # KiCad's add-on list is read again too (a live list read earlier is not kept over a check), and KiCad's view
        # with it, so the rows of KiCad's list follow the new answer (D-40, D-49)
        self._index_ok = False
        self._start_index_read(gen)
        self._refresh_actions()
        self._refresh_details()
        self._track(
            run_in_background(
                lambda: services.check_updates(root, mf, net, cancel=cancel),
                lambda states: self._on_check_done(gen, states),
                lambda text: self._on_check_failed(gen, text),
                name="catalog-update-check",
            )
        )

    def _on_check_done(self, gen: int, states) -> None:
        if gen != self._gen:
            return
        self._manual_check = False
        self._updates = dict(states)
        self._rebuild_rows()
        self._refresh_actions()
        self._refresh_details()
        self.update_states_changed.emit(self._updates)
        names = [row.name for row in self._rows if row.state is State.UPDATE_AVAILABLE]
        line = status.updates_line(names)
        if line is not None:
            self.log_line.emit(line, "info")
            return
        checks = [state.check for state in self._updates.values()]
        if checks and all(check is Check.UNKNOWN for check in checks):
            self.log_line.emit(CHECK_OFFLINE_LINE, "warning")
            return
        current = sum(1 for check in checks if check is Check.CURRENT)
        noun = "library" if current == 1 else "libraries"
        self.log_line.emit(f"Checked {current} catalog {noun}: all up to date.", "info")

    def _on_check_failed(self, gen: int, text: str) -> None:
        if gen != self._gen:
            return
        self._manual_check = False
        self._refresh_actions()
        self._refresh_details()
        self.log_line.emit(STEP_FAILED.format(text=text), "error")

    # ── The API the main window and the next plans use ────────────────────────────────────────

    def set_root(self, root: Path) -> None:
        """Show another collection: header, list, strips and statuses reload in one step, any open page is dropped."""
        self._stop_background()
        self._release_download()
        self._abandon_flow()
        self._root = Path(root)
        self._updates = {}
        self._scan = None
        self._tree.clearSelection()
        self._tree.setCurrentIndex(QModelIndex())
        self._reload(reset=True)

    def set_scan(self, result) -> None:
        """The main window's last scan; the Details page counts the libraries of an installed library from it."""
        self._scan = result
        self._refresh_details()

    def set_blocked(self, reason: str | None) -> None:
        """Disable the actions with this reason as tooltip (a scan, the import or migration window); None lifts it."""
        self._blocked = reason or None
        self._refresh_actions()

    def apply_update_states(self, states) -> None:
        """The result of the startup check (or any check): show it in the rows."""
        self._updates = dict(states)
        self._rebuild_rows()

    def set_check_running(self, running: bool) -> None:
        """The main window's startup check runs: the button reads Checking... and the Updates row follows."""
        self._external_check = bool(running)
        self._refresh_actions()
        self._refresh_details()

    def refresh(self) -> None:
        """Read the record and the folders again and rebuild the rows; the background checks are not restarted."""
        self._load()

    def is_job_running(self) -> bool:
        """True while a catalog job runs: planning, a repository check, a download, the final Add or a discard."""
        return self._job is not None

    def holds_download(self) -> bool:
        """True while a downloaded copy waits for the user's answer on a review page (or is being deleted)."""
        return self._staged is not None

    def set_kicad_fp_dir(self, path: Path | None) -> None:
        """KiCad's footprint folder, where the stock library names are read from (inside the download job)."""
        self._kicad_fp_dir = Path(path) if path else None

    def is_finishing(self) -> bool:
        return self._finishing

    def set_addon_refresh(self, on: bool) -> None:
        """While the main window re-reads its KiCad add-ons group after a KiCad-way job: a busy line with a waiting bar
        in the message area of every page (the shown one carries it); no button is held (finding 4 of 17-38)."""
        text = ADDON_REFRESH_TEXT if on else None
        for area in (self._detail_message, self._empty_message, *(page.message_area() for page in self._all_review_pages())):
            area.set_busy(text)
        if on and self._pages.currentWidget() is self._empty_page:
            self._empty_bar.show()
        elif not on and self._result is None and self._pages.currentWidget() is self._empty_page:
            self._empty_bar.setVisible(not self._empty_message.is_empty())
        self._fit_timer.start()

    def set_finishing(self, on: bool) -> None:
        """The main window rescans and asks about path variables after a change; every action waits (D-18)."""
        on = bool(on)
        if on == self._finishing:
            return
        self._finishing = on
        self._refresh_actions()
        self.busy_changed.emit()

    # ── The Add, Add by URL and Reinstall flows ───────────────────────────────────────────────

    # -- the job strip and the runner --

    def _build_job_strip(self) -> QWidget:
        """The job strip: a step label, a progress bar and a cancel button named for the job; shown only while one runs."""
        strip = QWidget()
        layout = QHBoxLayout(strip)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.SP_SM)
        self._job_label = ElidedLabel("", mode=Qt.TextElideMode.ElideRight, full_tooltip=True)
        self._job_bar = QProgressBar()
        self._job_bar.setFixedWidth(JOB_BAR_WIDTH)
        self._job_bar.setTextVisible(False)
        self._job_bar.setRange(0, 0)
        self._job_bar.setStyleSheet(
            f"QProgressBar {{ border: 1px solid {theme.BORDER}; background-color: {theme.SURFACE_BASE}; height: 12px; }}"
            f"QProgressBar::chunk {{ background-color: {theme.ACCENT}; }}"
        )
        self._job_cancel = QPushButton()
        self._job_cancel.setAutoDefault(False)
        self._job_cancel.setMinimumHeight(CONTROL_HEIGHT)
        self._job_cancel.clicked.connect(self._on_cancel_clicked)
        layout.addWidget(self._job_label, 1)
        layout.addWidget(self._job_bar)
        layout.addWidget(self._job_cancel)
        strip.hide()
        self._job_strip = strip
        return strip

    def _spawn(self, fn: Callable, tag=None) -> TaskWorker:
        """Create a worker owned by the window; it stays referenced until the window goes (a finished one is never deleted early)."""
        worker = TaskWorker(fn, parent=self, tag=tag)
        self._workers.append(worker)
        worker.finished.connect(lambda w=worker: self._reap(w))
        return worker

    def _reap(self, worker: TaskWorker) -> None:
        """Join a finished worker; QThread.finished arrives just before the thread ends, so the bounded wait is short."""
        worker.wait(2000)

    def _start_job(self, phase: str, flow: str, name: str, fn: Callable, on_done: Callable, *, final: bool = False) -> _Job:
        """Run fn(progress, cancel) on a worker as the one job; on_done(job, value) runs on the GUI thread when it ends.

        final marks a write that cannot be stopped halfway: its cancel button is disabled and a close waits for it.
        """
        job = _Job(phase, flow, name, threading.Event(), self._gen, on_done, final=final)

        def run(emit):
            def progress(text, percent, total=0):
                emit(text, -1 if percent is None else int(percent), int(total))

            return fn(progress, job.cancel)

        worker = self._spawn(run, tag=job)
        job.worker = worker
        worker.progress.connect(lambda text, percent, total, j=job: self._on_job_progress(j, percent, total, text))
        worker.result.connect(lambda value, j=job: self._on_job_result(j, value))
        worker.failed.connect(lambda text, j=job: self._on_job_failed(j, text))
        self._job = job
        self._show_job(job)
        self._refresh_actions()
        self._emit_busy()
        worker.start()
        return job

    def _show_job(self, job: _Job) -> None:
        label = job_label(job.flow, job.name)
        self._job_bar.setAccessibleName(f"Progress of {label}")
        self._job_bar.setRange(0, 0)
        if job.phase in ("plan", "discard"):
            self._job_strip.hide()
            return
        again = job.flow == "reinstall"
        stoppable, unstoppable_tip = True, REGISTER_CANCEL_TIP
        if job.phase == "check":
            text, cancel = CHECKING_REPOSITORY_TEXT, CANCEL_CHECK_TEXT
        elif job.phase == "look":
            text, cancel = LOOKING_TEXT.format(name=job.name), CANCEL_UPDATING_TEXT
        elif job.phase == "apply":
            text, cancel = UPDATING_NAME_TEXT.format(name=job.name), CANCEL_UPDATING_TEXT
            if job.final:
                stoppable, unstoppable_tip = False, UPDATE_CANCEL_TIP
        elif job.phase == "remove":
            text, cancel = REMOVING_NAME_TEXT.format(name=job.name), CANCEL_REMOVING_TEXT
            stoppable, unstoppable_tip = False, REMOVE_CANCEL_TIP
        else:
            cancel = CANCEL_REINSTALLING_TEXT if again else CANCEL_ADDING_TEXT
            if job.phase == "stage":
                text = (DOWNLOADING_AGAIN_TEXT if again else DOWNLOADING_TEXT).format(name=job.name)
            else:
                text = ADDING_NAME_TEXT.format(name=job.name)
                stoppable = False
        self._set_job_text(text)
        self._job_cancel.setText(cancel)
        self._job_cancel.setEnabled(stoppable)
        self._job_cancel.setToolTip(CANCEL_TIP.format(job=label) if stoppable else unstoppable_tip)
        self._job_strip.show()

    def _set_job_text(self, text: str) -> None:
        self._job_label.set_full_text(text)

    def _on_job_progress(self, job: _Job, percent: int, total: int = 0, text: str = "") -> None:
        if job is self._job and job.phase == "look" and not job.stopping:
            # the look for changes of a library of KiCad's list downloads the new version: the bar follows the
            # download, the text stays Looking for changes in {name}...
            if 0 <= percent < 100:
                self._job_bar.setRange(0, 100)
                self._job_bar.setValue(percent)
            else:
                self._job_bar.setRange(0, 0)
            return
        if job is not self._job or job.phase != "stage" or job.stopping:
            return
        if text == _FILES_STEP:  # the check of the downloaded files: percent carries the files done
            if total <= 0:
                return
            job.checking = True
            whole = min(100, percent * 100 // total)
            self._job_bar.setRange(0, 100)
            self._job_bar.setValue(whole)
            self._set_job_text(CHECKING_FILES_TEXT.format(name=job.name, percent=whole, done=f"{percent:,}", total=f"{total:,}"))
            return
        if job.checking:
            return
        again = job.flow == "reinstall"
        if percent < 0:
            self._job_bar.setRange(0, 0)
            text = (DOWNLOADING_AGAIN_TEXT if again else DOWNLOADING_TEXT).format(name=job.name)
        elif percent >= 100:  # the download is complete; what follows is the check of its files
            self._job_bar.setRange(0, 0)
            text = CHECKING_NAME_TEXT.format(name=job.name)
        else:
            self._job_bar.setRange(0, 100)
            self._job_bar.setValue(percent)
            template = DOWNLOADING_AGAIN_PERCENT_TEXT if again else DOWNLOADING_PERCENT_TEXT
            text = template.format(name=job.name, percent=percent)
        self._set_job_text(text)

    def _on_cancel_clicked(self) -> None:
        job = self._job
        if job is not None and job.phase in _STOPPABLE and not job.stopping and not job.final:
            self._cancel_job(job)

    def _cancel_job(self, job: _Job) -> None:
        """Ask the job to stop; the job ends by itself (git's process tree is ended through the cancel event)."""
        job.stopping = True
        job.cancel.set()
        self._job_bar.setRange(0, 0)
        self._set_job_text(STOPPING_TEXT)
        self._job_cancel.setEnabled(False)

    def _end_job(self) -> None:
        self._job = None
        self._job_strip.hide()
        self._refresh_actions()

    def _emit_busy(self) -> None:
        state = (self.is_job_running(), self.holds_download())
        if state != self._busy_sent:
            self._busy_sent = state
            self.busy_changed.emit()

    def _on_job_result(self, job: _Job, value) -> None:
        if job is not self._job:  # an abandoned job: its answer is dropped
            return
        self._end_job()
        closing = self._pending_close is not None
        if job.on_done is not None and not (closing and job.phase in ("plan", "check")):
            job.on_done(job, value)
        self._emit_busy()
        self._complete_pending_close()

    def _on_job_failed(self, job: _Job, text: str) -> None:
        if job is not self._job:
            return
        self._end_job()
        self.log_line.emit(STEP_FAILED.format(text=text), "error")
        if self._pending_close is None:
            phase = job.phase
            if phase == "plan":
                self._notify_failure(self._failure_kind(), STEP_FAILED.format(text=text), Severity.ERROR)
                self._leave_pages(clear_selection=bool(self._flow and self._flow.url))
            elif phase == "check":
                self._url_page.show_refusals([Issue(Severity.ERROR, "catalog.step_failed", CHECK_CRASHED_TEXT)])
                self._notify_failure("url", CHECK_CRASHED_TEXT, Severity.ERROR)
            elif phase == "stage":
                self._show_refusal(Issue(Severity.ERROR, "catalog.step_failed", STAGE_CRASHED_TEXT))
            elif phase == "register":
                if self._flow is not None and self._flow.kicad:
                    self._log_could_not(
                        "reinstall" if self._flow.kind == "reinstall" else "add",
                        Issue(Severity.ERROR, "catalog.step_failed", REGISTER_CRASHED_TEXT),
                    )
                    self._package_page.show_notice(REGISTER_CRASHED_TEXT)
                else:
                    self._preview_page.show_notice(REGISTER_CRASHED_TEXT)
                    self._notify_failure(self._failure_kind(), REGISTER_CRASHED_TEXT, Severity.ERROR)
            elif phase == "look":
                self._show_update_refusal(Issue(Severity.ERROR, "catalog.step_failed", UPDATE_CRASHED_TEXT))
            elif phase == "apply":
                self._log_could_not("update", Issue(Severity.ERROR, "catalog.step_failed", UPDATE_CRASHED_TEXT))
                self._update_page.show_notice(UPDATE_CRASHED_TEXT)
            elif phase == "remove":
                issue = Issue(Severity.ERROR, "catalog.step_failed", REMOVE_CRASHED_TEXT)
                self._log_could_not("remove", issue)
                self._remove_page.show_refusal(issue)
                flow = self._flow
                if flow is not None:
                    self._emit_outcome(flow, ok=False)
                    if flow.kicad:
                        self._start_view_read()  # KiCad's folders may have changed before the worker failed
                self.refresh()  # the disk may have changed before the worker failed
            else:  # discard
                self._notify_failure(self._failure_kind(), STEP_FAILED.format(text=text), Severity.ERROR)
                self._staged = None
                self._leave_pages(clear_selection=bool(self._flow and self._flow.url))
        self._emit_busy()
        self._complete_pending_close()

    def _complete_pending_close(self) -> None:
        if self._pending_close is not None and self._job is None:
            r, self._pending_close = self._pending_close, None
            self._complete_close(r)

    # -- the pages --

    def _review_page(self) -> ReviewPage | None:
        pages = {
            "url": self._url_page, "licence": self._licence_page, "preview": self._preview_page,
            "package": self._package_page, "update": self._update_page, "remove": self._remove_page,
        }
        return pages.get(self._page_kind)

    def _enter_page(self, kind: str) -> None:
        """Show a review page: the list locks to the chosen library, Close gives up its default, focus follows."""
        self._page_kind = kind
        self._lock_list(True)
        self._show_page(self._review_page())
        self._update_default_button()
        self._refresh_actions()
        self._focus_timer.start()

    def _leave_pages(self, *, clear_selection: bool = False) -> None:
        """Back to the list: its row's Details (or the empty pane), the list unlocked and focused."""
        self._page_kind = None
        self._flow = None
        self._lock_list(False)
        if clear_selection:
            self._tree.clearSelection()
            self._tree.setCurrentIndex(QModelIndex())
        self._refresh_details()
        self._update_default_button()
        self._refresh_actions()
        self._tree.setFocus()

    def _lock_list(self, locked: bool) -> None:
        """While a page is open the list stays on the chosen library (no other row, no search that could hide it)."""
        self._tree.setEnabled(not locked)
        self._search.setEnabled(not locked)

    def _update_default_button(self) -> None:
        """Close is the default button on the idle list view only; never on a review page, so Enter cannot dismiss a preview."""
        idle = self._page_kind is None
        self._close_btn.setAutoDefault(idle)
        self._close_btn.setDefault(idle)
        # the Remove page's Keep Library is the default button while that page is open (Enter keeps the library)
        self._remove_page.back_button().setDefault(self._page_kind == "remove")

    def _focus_page(self) -> None:
        page = self._review_page()
        if page is not None:
            page.focus_first()

    def _on_page_back(self) -> None:
        flow = self._flow
        self._leave_pages(clear_selection=bool(flow is not None and (flow.url or flow.kind == "url")))

    def _details_primary(self) -> QPushButton | None:
        if self._pages.currentWidget() is not self._details_page or self._flow is not None:
            return None
        for button in (self._add_btn, self._reinstall_btn, self._update_btn):
            if button.isVisibleTo(self._details_page) and button.isEnabled():
                return button
        return None

    def keyPressEvent(self, event) -> None:
        """Esc presses a review page's back button (never a confirm); Ctrl+Return presses the enabled primary."""
        page = self._review_page()
        key = event.key()
        if key == Qt.Key.Key_Escape and page is not None:
            if page.back_button().isEnabled():
                page.back_button().click()
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            button = page.primary_button() if page is not None else self._details_primary()
            if page is not None and not page.primary_accepts_ctrl_return():
                button = None  # Ctrl+Return never confirms a deletion
            if button is not None and button.isEnabled() and button.isVisibleTo(self):
                button.click()
            event.accept()
            return
        super().keyPressEvent(event)

    # -- Add and Reinstall from the Details page --

    def _on_add_clicked(self) -> None:
        row = self.current_row()
        if row is None or row.state is not State.NOT_INSTALLED:
            return
        if row.curated is not None:
            self._begin_flow("add", row)
        elif self._is_kicad_row(row) and row.listing is not None and row.addable:
            self._begin_kicad_flow("add", row)  # D-38: a library of KiCad's list is installed the KiCad way, never cloned

    def _on_reinstall_clicked(self) -> None:
        row = self.current_row()
        if row is None or row.state is not State.FOLDER_MISSING:
            return
        if row.entry is not None:  # a library of KiCad's list is never reinstalled from here (finding 9: Remove only)
            self._begin_flow("reinstall", row)

    def _begin_flow(self, kind: str, row: status.Row) -> None:
        """Plan the Add or Reinstall off the GUI thread (free space and running KiCad are read there), then open the licence page."""
        mf = self._mf
        if self._action_block() is not None or self._flow is not None or isinstance(mf, Issue):
            return
        services, root = self._services, self._root
        self._flow = _Flow(kind, row.id, row.name)
        self._lock_list(True)
        known, entry = row.curated, row.entry

        def plan(progress, cancel):
            if kind == "add":
                return services.plan_add(root, known, mf, free_space=services.free_space, running=services.kicad_running)
            return services.plan_reinstall(root, entry, mf, free_space=services.free_space, running=services.kicad_running)

        self._start_job("plan", kind, row.name, plan, self._on_planned)

    def _on_planned(self, job: _Job, plan) -> None:
        flow = self._flow
        if flow is None:
            return
        flow.plan = plan
        self._licence_page.show_plan(plan, reinstall=plan.reinstall, acknowledged_on=plan.acknowledged_on, name=flow.name)
        self._enter_page("licence")
        self._notify_plan_refusals(plan)

    def _notify_plan_refusals(self, plan) -> None:
        """A licence page that opens with refusals also shows them in one dialog titled after the job (A9b).

        The page behind the box already holds the same sentences; the git flow's KiCad-open line is advice (D-14), not a
        refusal, and a plan without refusals shows nothing. The sentences are the page's, in the plan's order.
        """
        refusals = plan.refusals
        if not refusals:
            return
        severity = Severity.ERROR if any(issue.severity is Severity.ERROR for issue in refusals) else Severity.WARNING
        self._notify_failure(self._failure_kind(), "\n\n".join(issue.text for issue in refusals), severity)

    # -- the KiCad way: a library of KiCad's add-on list (D-38, D-39, D-43, D-46, D-47) --

    def _begin_kicad_flow(self, kind: str, row: status.Row) -> None:
        """Plan the install of a library of KiCad's list off the GUI thread, then open the licence page.

        The plan asks KiCad's state with the strict check (a process list that cannot be read counts as KiCad open,
        D-43), reads KiCad's record again and checks the free space; nothing is written.
        """
        view = self._kicad_view
        if self._action_block(kicad=True) is not None or self._flow is not None or view is None:
            return
        if kind == "remove":  # needs only KiCad's identifier, never the list
            self._begin_kicad_remove(row)
            return
        if row.listing is None:
            return
        try:
            package = json.loads(row.listing.package_json)
        except ValueError:
            return
        if not isinstance(package, dict):
            return
        if kind == "update":
            self._begin_kicad_update(row, package)
            return
        services = self._services
        setup = view.setup if view.setup is not None else view.issue
        self._flow = _Flow(kind, row.id, row.name, kicad=True, row=row)
        self._lock_list(True)

        def plan(progress, cancel):
            target = setup if setup is not None else services.kicad_setup()
            installed = target if isinstance(target, Issue) else services.read_installed(target)
            return services.pcm_plan_install(
                target, package, installed, running=services.kicad_running_strict, free_space=services.free_space,
            )

        self._start_job("plan", kind, row.name, plan, self._on_kicad_planned)

    def _on_kicad_planned(self, job: _Job, plan) -> None:
        flow = self._flow
        if flow is None or not flow.kicad:
            return
        flow.plan = plan
        row = flow.row
        self._licence_page.show_package_plan(
            plan, name=flow.name, licence_label=self._licence_text(row), licence_class=row.licence_class,
            page_url=self._repository_url(row), reinstall=flow.kind == "reinstall",
        )
        self._enter_page("licence")
        self._notify_plan_refusals(plan)

    def _start_kicad_download(self) -> None:
        """Download and Check of a library of KiCad's list: the package zip is fetched, checked and unpacked in staging.

        Nothing reaches KiCad's folders or record before Add Library (D-43). The clash maps are the git Add's
        (CAT-08, D-20): the last scan's Atomic_, Custom and other catalog names, and KiCad's stock names read inside
        the job.
        """
        flow = self._flow
        if flow is None or not flow.kicad or flow.plan is None or self._action_block(kicad=True) is not None:
            return
        own, other = self._nickname_maps(flow.id)
        services, fp_dir, plan = self._services, self._kicad_fp_dir, flow.plan

        def stage(progress, cancel):
            stock_fp = frozenset(services.stock_fp(fp_dir))
            stock_sym = frozenset(services.stock_sym(fp_dir))
            result = services.pcm_stage_install(
                plan, fetch=services.pcm_fetch, progress=_package_reporter(progress), cancel=cancel, stock_sym=stock_sym,
                stock_fp=stock_fp, own=own, other_catalog=other,
            )
            if cancel.is_set():  # a download that finished as the user pressed Cancel is deleted, never shown
                if isinstance(result, pcm_ops.Staged):
                    services.pcm_discard(result)
                return _STOPPED
            return result

        self._start_job("stage", flow.kind, flow.name, stage, self._on_kicad_staged)

    def _on_kicad_staged(self, job: _Job, value) -> None:
        flow = self._flow
        if flow is None or not flow.kicad:
            return
        if value is _STOPPED or job.stopping:
            line = LOG_STOPPED_REINSTALLING if flow.kind == "reinstall" else LOG_STOPPED_ADDING
            self.log_line.emit(line.format(name=flow.name), "info")
            self._emit_outcome(flow, ok=False)
            self._leave_pages()
            return
        if isinstance(value, Issue):
            self._show_refusal(value)
            return
        self._staged = value
        self._package_page.show_package(
            value, name=flow.name, reinstall=flow.kind == "reinstall", licence_label=self._licence_text(flow.row),
        )
        self._enter_page("package")

    def _on_package_primary(self) -> None:
        """Add Library (or Reinstall Library) on the package preview: the one place pcm_apply_install is called from (D-43)."""
        flow, staged = self._flow, self._staged
        if flow is None or not flow.kicad or not isinstance(staged, pcm_ops.Staged) or self._action_block(kicad=True) is not None:
            return
        services = self._services

        def register(progress, cancel):
            return services.pcm_apply_install(staged, running=services.kicad_running_strict)

        self._start_job("register", flow.kind, flow.name, register, self._on_kicad_registered)

    def _on_kicad_registered(self, job: _Job, issues) -> None:
        flow, staged = self._flow, self._staged
        if flow is None or not flow.kicad or staged is None:
            return
        errors = [issue for issue in issues if issue.severity is Severity.ERROR]
        verb = "reinstall" if flow.kind == "reinstall" else "add"
        if errors:  # KiCad started, its record changed, a move failed: the download waits, Add Library stays
            self._log_could_not(verb, errors[0])
            self._package_page.show_notice(errors[0].text)
            return
        for issue in issues:
            self.log_line.emit(issue.text, issue.severity.value)
        self._staged = None
        self._flow = None
        self._page_kind = None
        self._lock_list(False)
        self._start_view_read()  # KiCad's record changed: the row follows when the view is read again
        self.refresh()
        self._select_row(flow.id)
        lines = [(issue.text, "success" if issue.severity is Severity.SUCCESS else "warning") for issue in issues]
        # nothing in the collection changed (D-46); the result stays until the row moves on from Installed
        self.show_result(lines, generate=False, manifest_note=False, expect=State.INSTALLED)
        self._refresh_details()
        self._update_default_button()
        self._refresh_actions()
        self._tree.setFocus()
        self._emit_busy()
        self._emit_outcome(flow, ok=True)

    def _on_package_back(self) -> None:
        """Discard Download: the waiting download is deleted on a worker; nothing was added."""
        flow, staged = self._flow, self._staged
        if flow is None or staged is None:
            self._leave_pages()
            return
        services = self._services

        def discard(progress, cancel):
            return services.pcm_discard(staged)

        self._start_job("discard", flow.kind, flow.name, discard, self._on_discarded)

    def _check_function(self, text: str) -> Callable:
        """The job of the repository check and the plan that follows it, for a typed address (one of KiCad's list is refused, D-44)."""
        mf, net, services, root = self._mf, self._net_status, self._services, self._root
        git, listings = net.net, self._listings
        installed = frozenset(getattr(self._kicad_view, "installed", None) or ())  # KiCad's record (empty before it is read)

        def check(progress, cancel):
            checked = services.check_repository(
                root, text, mf, git, repo_info=services.repo_info, cancel=cancel, listings=listings, installed=installed,
            )
            if isinstance(checked, Issue) or cancel.is_set():
                return checked
            plan = services.plan_add(root, checked, mf, free_space=services.free_space, running=services.kicad_running)
            return checked, plan

        return check

    # -- Add by URL --

    def _on_add_url(self) -> None:
        if self._flow is not None or self._action_block() is not None:
            return
        self._tree.clearSelection()
        self._tree.setCurrentIndex(QModelIndex())
        self._flow = _Flow("url")
        self._url_page.reset()
        self._enter_page("url")

    def _on_url_primary(self) -> None:
        text = self._url_page.address()
        mf, net = self._mf, self._net_status
        if not text or self._action_block() is not None or isinstance(mf, Issue) or net is None or net.net is None:
            return
        self._url_page.show_refusals([])
        self._start_job("check", "check", "", self._check_function(text), self._on_checked)

    def _on_checked(self, job: _Job, value) -> None:
        flow = self._flow
        if job.stopping or flow is None:
            return  # stopped: the address page stays as it was, the field editable
        if isinstance(value, Issue):
            self._url_page.show_refusals([value])
            self._notify_failure("url", value.text, value.severity)
            return
        checked, plan = value
        ref = checked.ref
        display = plan.name  # owner/repo: the plan names the library the way the list does
        self._flow = _Flow("add", plan.source.id, display, plan, url=True)
        self._licence_page.show_plan(plan, reinstall=False, acknowledged_on="", name=display, address=ref.https_url)
        self._enter_page("licence")

    # -- the download --

    def _nickname_maps(self, id: str) -> tuple[dict[str, str], dict[str, str]]:
        """The nicknames the download may clash with, from the last scan: your own libraries and the other catalog libraries."""
        own: dict[str, str] = {}
        other: dict[str, str] = {}
        scan = self._scan
        if scan is None:
            return own, other
        names = {row.id.casefold(): row.name for row in self._rows}
        for lib in (*scan.symbol_libs, *scan.footprint_libs):
            rel = lib.rel_path.replace("\\", "/")
            if rel.startswith(f"{THIRD_PARTY_DIR}/"):
                if lib.source.casefold() != id.casefold():
                    other.setdefault(lib.nickname, names.get(lib.source.casefold(), lib.source))
            elif lib.source == OWN_DIR:
                own.setdefault(lib.nickname, OWN_ATOMIC_TEXT if lib.nickname.startswith("Atomic_") else OWN_CUSTOM_TEXT)
        return own, other

    def _start_download(self) -> None:
        flow, net = self._flow, self._net_status
        if flow is not None and flow.kicad:
            self._start_kicad_download()
            return
        if flow is None or flow.plan is None or self._action_block() is not None or net is None or net.net is None:
            return
        own, other = self._nickname_maps(flow.id)
        services, root, fp_dir, plan, git = self._services, self._root, self._kicad_fp_dir, flow.plan, net.net

        def stage(progress, cancel):
            stock_fp = frozenset(services.stock_fp(fp_dir))
            stock_sym = frozenset(services.stock_sym(fp_dir))
            sent = [-1]

            def check_progress(done: int, total: int) -> None:
                """Forward one count per whole percent, and the last: a large library has over ten thousand files."""
                whole = done * 100 // total if total > 0 else 0
                if whole != sent[0] or done >= total:
                    sent[0] = whole
                    progress(_FILES_STEP, done, total)

            result = services.stage_add(
                root, plan, git, progress=progress, cancel=cancel, stock_fp=stock_fp, stock_sym=stock_sym,
                own=own, other_catalog=other, free_space=services.free_space, check_progress=check_progress,
            )
            if cancel.is_set():  # a download that finished as the user pressed Cancel is deleted, never shown
                if isinstance(result, ops.Staged):
                    services.discard_staging(result)
                return _STOPPED
            return result

        self._start_job("stage", flow.kind, flow.name, stage, self._on_staged)

    def _on_staged(self, job: _Job, value) -> None:
        flow = self._flow
        if flow is None:
            return
        if value is _STOPPED or job.stopping:
            line = LOG_STOPPED_REINSTALLING if flow.kind == "reinstall" else LOG_STOPPED_ADDING
            self.log_line.emit(line.format(name=flow.name), "info")
            self._emit_outcome(flow, ok=False)
            self._leave_pages(clear_selection=flow.url)
            return
        if isinstance(value, Issue):
            self._show_refusal(value)
            return
        self._staged = value
        self._preview_page.show_staged(
            value, flow.plan, root_is_repo=(self._root / ".git").exists(),
            name=flow.name if flow.url else None, licence_confirmed=self._licence_page.acknowledged(),
        )
        self._enter_page("preview")

    def _show_refusal(self, issue: Issue) -> None:
        """A refused or failed download: the ✖ row with Back to List (and Try Again for a failed download); nothing was added."""
        flow = self._flow
        if flow is None:
            return
        verb = "reinstall" if flow.kind == "reinstall" else "add"
        logged = LOG_COULD_NOT.format(verb=verb, name=flow.name, text=issue.text)
        self.log_line.emit(logged, "error")
        heading = (catalog_pages.REINSTALL_HEADING if flow.kind == "reinstall" else catalog_pages.ADD_HEADING).format(name=flow.name)
        self._preview_page.show_refusal(issue, can_retry=issue.code in RETRY_CODES, heading=heading)
        self._enter_page("preview")
        self._emit_outcome(flow, ok=False)
        self._notify_failure(self._failure_kind(), logged, issue.severity)

    def _emit_outcome(self, flow: _Flow, *, ok: bool, **fields) -> None:
        kind = flow.kind if flow.kind in ("reinstall", "update", "remove") else "add"
        if flow.kicad:
            fields.setdefault("where", "kicad")
        self.job_finished.emit(CatalogOutcome(kind, flow.id, flow.name, ok, **fields))

    # -- the preview: Add Library, Discard Download, Try Again --

    def _on_preview_primary(self) -> None:
        if self._preview_page.is_refusal():  # Try Again
            self._start_download()
            return
        flow, staged, net = self._flow, self._staged, self._net_status
        if flow is None or staged is None or self._action_block() is not None:
            return
        acknowledged = self._licence_page.acknowledged() or self._preview_page.acknowledged()
        today = self._clock().date().isoformat()
        services, root = self._services, self._root

        def register(progress, cancel):
            return services.register_add(root, staged, acknowledged=acknowledged, today=today)

        self._start_job("register", flow.kind, flow.name, register, self._on_registered)

    def _on_registered(self, job: _Job, issues) -> None:
        flow, staged = self._flow, self._staged
        if flow is None or staged is None:
            return
        errors = [issue for issue in issues if issue.severity is Severity.ERROR]
        verb = "reinstall" if flow.kind == "reinstall" else "add"
        if errors:  # the download is still waiting: the preview shows why, and Add Library or Discard Download remain
            text = errors[0].text
            logged = LOG_COULD_NOT.format(verb=verb, name=flow.name, text=text)
            self.log_line.emit(logged, "error")
            self._preview_page.show_notice(text)
            self._notify_failure(self._failure_kind(), logged, errors[0].severity)
            return
        for issue in issues:
            self.log_line.emit(issue.text, issue.severity.value)
        report = staged.report
        symbols = len(report.symbol_libs) if report is not None else 0
        footprints = len(report.footprint_libs) if report is not None else 0
        collisions = tuple(report.collisions) if report is not None else ()
        variables = dict(staged.vars) if staged.vars is not None else dict(staged.source.vars)
        plan = flow.plan
        outcome = CatalogOutcome(
            "reinstall" if flow.kind == "reinstall" else "add", flow.id, flow.name, True, symbols, footprints,
            collisions, variables, plan.legacy_prefix if plan is not None else None, (self._root / ".git").exists(),
        )
        self._staged = None
        self._flow = None
        self._page_kind = None
        self._lock_list(False)
        self._forget_size(flow.id)
        # the library was just downloaded at its recorded commit, so its row reads installed and current
        self._updates[flow.id] = status.UpdateState(flow.id, Check.CURRENT, staged.commit, self._clock())
        self.refresh()
        self._select_row(flow.id)
        template = RESULT_REINSTALLED if outcome.kind == "reinstall" else RESULT_ADDED
        lines = [(template.format(name=flow.name, libraries=in_your_scan(symbols, footprints)), "success")]
        if collisions:
            lines.append((RESULT_CLASHES.format(n=len(collisions)), "warning"))
        self.show_result(lines, generate=True, manifest_note=True, expect=State.INSTALLED)
        self._refresh_details()
        self._update_default_button()
        self._refresh_actions()
        self._tree.setFocus()
        self._emit_busy()
        self.job_finished.emit(outcome)

    def _select_row(self, id: str) -> None:
        for index in range(self._tree.topLevelItemCount()):
            item = self._tree.topLevelItem(index)
            if item.data(0, _ROW_ID) == id and not item.isHidden():
                self._tree.setCurrentItem(item)
                item.setSelected(True)
                return

    def _on_preview_back(self) -> None:
        flow = self._flow
        if self._preview_page.is_refusal() or self._staged is None or flow is None:  # Back to List
            self._leave_pages(clear_selection=bool(flow is not None and flow.url))
            return
        staged, services = self._staged, self._services

        def discard(progress, cancel):
            return services.discard_staging(staged)

        self._start_job("discard", flow.kind, flow.name, discard, self._on_discarded)

    def _on_discarded(self, job: _Job, issue) -> None:
        flow = self._flow
        name = flow.name if flow is not None else ""
        if isinstance(issue, Issue):  # the leftover is cleaned up at the next start
            text = LOG_DISCARD_FAILED.format(name=name, text=issue.text)
            self.log_line.emit(text, "error")
            self._notify_failure(self._failure_kind(), text, Severity.ERROR)  # before _leave_pages clears the flow (WR-04)
        else:
            self.log_line.emit(LOG_DISCARDED.format(name=name), "info")
        self._staged = None
        if flow is not None:
            self._emit_outcome(flow, ok=False)
        self._leave_pages(clear_selection=bool(flow is not None and flow.url))

    def _release_download(self) -> None:
        """Delete a waiting download now, on the GUI thread (the window is closing or the collection changed)."""
        staged = self._staged
        if staged is None:
            return
        if isinstance(staged, pcm_ops.Staged):  # a download of KiCad's list, in the staging folder of KiCad's add-on folder
            name = self._flow.name if self._flow is not None else staged.plan.name
            issue = self._services.pcm_discard(staged)
        else:
            name = self._flow.name if self._flow is not None else (staged.plan.name if staged.plan is not None else staged.source.name)
            issue = self._services.discard_staging(staged)
        self._staged = None
        updating = self._flow is not None and self._flow.kind == "update"  # the new version of a library of KiCad's list
        if isinstance(issue, Issue):
            self.log_line.emit(LOG_DISCARD_FAILED.format(name=name, text=issue.text), "error")
        else:
            self.log_line.emit((LOG_STOPPED_UPDATING if updating else LOG_DISCARDED).format(name=name), "info")

    def _abandon_flow(self) -> None:
        """Drop the job, the page and the flow without asking: the window closed or the collection changed."""
        job = self._job
        if job is not None:
            job.cancel.set()
            job.dropped = True
            self._job = None
            self._job_strip.hide()
        self._flow = None
        self._page_kind = None
        self._lock_list(False)
        self._update_default_button()
        self._refresh_actions()
        self._emit_busy()

    # ── Update, Remove and Set Path Variables... ──────────────────────────────────────────────

    def _log_could_not(self, verb: str, issue: Issue) -> None:
        """The error line of a refused or failed job: `Could not {verb} {name}: {text}` (a text that says so already is kept as it is)."""
        flow = self._flow
        name = flow.name if flow is not None else ""
        text = issue.text if issue.text.startswith(f"Could not {verb} ") else LOG_COULD_NOT.format(verb=verb, name=name, text=issue.text)
        self.log_line.emit(text, "error")
        self._notify_failure(self._failure_kind(verb), text, issue.severity)

    def _failure_kind(self, kind: str | None = None) -> str:
        """The kind of the flow in progress for the title of its dialog: url for Add by URL, else the verb or the flow's own kind."""
        flow = self._flow
        if flow is not None and (flow.url or flow.kind == "url"):
            return "url"
        return kind or (flow.kind if flow is not None else "")

    def _notify_failure(self, kind: str, text: str, severity: Severity) -> None:
        """One dialog over the window for a refused or failed job the user started; its page and the log keep the line (A4).

        Called once per branch and never from a helper another notifying helper calls, so one job never shows two boxes.
        Nothing is shown with no flow in progress or while a close waits for the job.
        """
        if self._flow is None or self._pending_close is not None:
            return
        notify.show_outcome(self, _ACTION_TITLES.get(kind, "Library Catalog"), [text], "error" if severity is Severity.ERROR else "warning")

    def _on_vars_clicked(self) -> None:
        row = self.current_row()
        if row is not None and self._action_block() is None:
            self.path_vars_requested.emit(row.id)

    # -- Update --

    def _on_update_clicked(self) -> None:
        """Update This Library: look for changes first (the folder is not touched); the preview is the next stop."""
        row, net = self.current_row(), self._net_status
        if row is not None and row.entry is None and self._is_kicad_row(row) and row.kicad is not None:
            if row.state is State.UPDATE_AVAILABLE:
                self._begin_kicad_flow("update", row)  # D-40, D-49: KiCad's list and add-on folder, never a git fetch
            return
        if (
            row is None or row.entry is None or row.state is not State.UPDATE_AVAILABLE or self._flow is not None
            or self._action_block() is not None or net is None or net.net is None or isinstance(self._mf, Issue)
        ):
            return
        self._flow = _Flow("update", row.id, row.name)
        self._lock_list(True)
        services, root, entry, git = self._services, self._root, row.entry, net.net

        def look(progress, cancel):
            return services.plan_update(root, entry, git, progress=progress, cancel=cancel, running=services.kicad_running)

        self._start_job("look", "update", row.name, look, self._on_looked)

    def _on_looked(self, job: _Job, value) -> None:
        flow = self._flow
        if flow is None or flow.kind != "update":
            return
        if job.stopping:
            self._stopped_update(flow)
            return
        if isinstance(value, Issue):
            self._show_update_refusal(value)
            return
        flow.plan = value
        page, name = self._update_page, flow.name
        if value.refusal is not None:
            self._log_could_not("update", value.refusal)
            if value.dirty:
                page.show_dirty(value, name=name)
            else:
                page.show_refusal(value.refusal, heading=catalog_pages.UPDATE_HEADING.format(name=name))
            self._emit_outcome(flow, ok=False)
        elif value.current:
            page.show_current(name)
            # the check said a newer version exists, but this folder already is at the fetched commit
            self._updates[flow.id] = status.UpdateState(flow.id, Check.CURRENT, value.new, self._clock())
            self._rebuild_rows()
            self.update_states_changed.emit(self._updates)
        else:
            page.show_plan(value, name=name)
        self._enter_page("update")

    def _begin_kicad_update(self, row: status.Row, package: dict) -> None:
        """Look for changes in a library of KiCad's list (D-40, D-43, D-49) on a worker.

        The plan asks KiCad's state with the strict check, reads KiCad's record again and applies its refusals
        (pinned, another repository, keep files on update, no newer version, space); without a refusal the new
        version is downloaded and checked into the staging folder. Nothing in KiCad's folders or record changes
        before Update Library; Cancel Updating stops the download and deletes it.
        """
        view, services = self._kicad_view, self._services
        setup = view.setup if view.setup is not None else view.issue
        self._flow = _Flow("update", row.id, row.name, kicad=True, row=row)
        self._lock_list(True)

        def look(progress, cancel):
            target = setup if setup is not None else services.kicad_setup()
            installed = target if isinstance(target, Issue) else services.read_installed(target)
            plan = services.pcm_plan_update(
                target, package, installed, running=services.kicad_running_strict, free_space=services.free_space,
            )
            if cancel.is_set():
                return _STOPPED
            if plan.refusals:
                return plan
            staged = services.pcm_stage_update(plan, fetch=services.pcm_fetch, progress=_package_reporter(progress), cancel=cancel)
            if cancel.is_set():  # a download that finished as the user pressed Cancel is deleted, never shown
                if isinstance(staged, pcm_ops.Staged):
                    services.pcm_discard(staged)
                return _STOPPED
            return staged if isinstance(staged, Issue) else (plan, staged)

        self._start_job("look", "update", row.name, look, self._on_kicad_looked)

    def _on_kicad_looked(self, job: _Job, value) -> None:
        flow = self._flow
        if flow is None or flow.kind != "update" or not flow.kicad:
            return
        if value is _STOPPED or job.stopping:
            if isinstance(value, tuple) and isinstance(value[1], pcm_ops.Staged):
                self._services.pcm_discard(value[1])
            self._stopped_update(flow)
            return
        if isinstance(value, Issue):  # the download or its check failed
            self._show_update_refusal(value)
            return
        if isinstance(value, pcm_ops.UpdatePlan):  # pinned, another repository, keep files, KiCad open, ... (D-40, D-43)
            flow.plan = value
            self._show_update_refusal(value.refusals[0])
            return
        plan, staged = value
        flow.plan = plan
        self._staged = staged
        self._update_page.show_package_plan(plan, staged, name=flow.name)
        self._enter_page("update")
        self._emit_busy()

    def _apply_kicad_update(self) -> None:
        """Update Library of a library of KiCad's list: the one place pcm_apply_update is called from (D-49).

        KiCad's state is asked again with the strict check; the write cannot be stopped halfway.
        """
        flow, staged = self._flow, self._staged
        plan = flow.plan if flow is not None else None
        if (
            flow is None or flow.kind != "update" or not isinstance(plan, pcm_ops.UpdatePlan) or plan.refusals
            or not isinstance(staged, pcm_ops.Staged) or self._action_block(kicad=True) is not None
        ):
            return
        services = self._services

        def apply(progress, cancel):
            return services.pcm_apply_update(staged, plan, running=services.kicad_running_strict)

        self._start_job("apply", "update", flow.name, apply, self._on_kicad_applied, final=True)

    def _on_kicad_applied(self, job: _Job, issues) -> None:
        flow, staged = self._flow, self._staged
        if flow is None or not flow.kicad or flow.kind != "update" or staged is None:
            return
        errors = [issue for issue in issues if issue.severity is Severity.ERROR]
        if errors:  # KiCad started, its record changed, a move failed: the download waits, Update Library stays
            self._log_could_not("update", errors[0])
            self._update_page.show_notice(errors[0].text)
            return
        for issue in issues:
            self.log_line.emit(issue.text, issue.severity.value)
        self._staged = None
        self._start_view_read()  # KiCad's record changed: the row follows when the view is read again
        lines = [(issue.text, "success" if issue.severity is Severity.SUCCESS else "warning") for issue in issues]
        outcome = CatalogOutcome("update", flow.id, flow.name, True, where="kicad")
        # nothing in the collection changed and KiCad adds the rows itself (D-46): no Generate Tables, no catalog.json note
        self._finish_change(flow, lines, manifest_note=False, outcome=outcome, generate=False, expect=State.INSTALLED)

    def _on_update_back(self) -> None:
        """Keep Current Version (or Back to List): a waiting new version of a library of KiCad's list is deleted first."""
        flow, staged = self._flow, self._staged
        if flow is not None and flow.kicad and isinstance(staged, pcm_ops.Staged):
            services = self._services

            def discard(progress, cancel):
                return services.pcm_discard(staged)

            self._start_job("discard", "update", flow.name, discard, self._on_update_discarded)
            return
        self._on_page_back()

    def _on_update_discarded(self, job: _Job, issue) -> None:
        flow = self._flow
        if isinstance(issue, Issue):  # the leftover is cleaned up at the next start
            text = LOG_DISCARD_FAILED.format(name=flow.name if flow is not None else "", text=issue.text)
            self.log_line.emit(text, "error")
            self._notify_failure(self._failure_kind(), text, Severity.ERROR)  # before _leave_pages clears the flow (WR-04)
        self._staged = None
        self._leave_pages()

    def _stopped_update(self, flow: _Flow) -> None:
        self.log_line.emit(LOG_STOPPED_UPDATING.format(name=flow.name), "info")
        self._emit_outcome(flow, ok=False)
        self._leave_pages()

    def _show_update_refusal(self, issue: Issue) -> None:
        """A failed or refused look for changes: the ✖ row with Back to List; nothing was changed."""
        flow = self._flow
        if flow is None:
            return
        self._log_could_not("update", issue)
        self._update_page.show_refusal(issue, heading=catalog_pages.UPDATE_HEADING.format(name=flow.name))
        self._enter_page("update")
        self._emit_outcome(flow, ok=False)

    def _on_update_primary(self) -> None:
        """Update Library on the preview: the one place apply_update is called from, and only for the previewed commit."""
        flow, net = self._flow, self._net_status
        if flow is not None and flow.kicad:
            self._apply_kicad_update()
            return
        plan = flow.plan if flow is not None else None
        if (
            flow is None or flow.kind != "update" or not isinstance(plan, ops.UpdatePlan) or plan.refusal is not None
            or plan.current or self._action_block() is not None or net is None or net.net is None
        ):
            return
        services, root, git = self._services, self._root, net.net

        def apply(progress, cancel):
            return services.apply_update(root, plan, git, cancel=cancel)

        self._start_job("apply", "update", flow.name, apply, self._on_applied)

    def _on_applied(self, job: _Job, issues) -> None:
        flow = self._flow
        plan = flow.plan if flow is not None else None
        if flow is None or not isinstance(plan, ops.UpdatePlan):
            return
        if any(issue.code == "git.cancelled" for issue in issues):
            self._stopped_update(flow)
            return
        errors = [issue for issue in issues if issue.severity is Severity.ERROR]
        if errors:  # the preview stays: it says why, and Update Library or Keep Current Version remain
            self._log_could_not("update", errors[0])
            self._update_page.show_notice(errors[0].text)
            return
        for issue in issues:
            self.log_line.emit(issue.text, issue.severity.value)
        self._updates[flow.id] = status.UpdateState(flow.id, Check.CURRENT, plan.new, self._clock())
        text = RESULT_UPDATED.format(
            name=flow.name, commit=plan.new[:7], a=counts.plural(len(plan.added), "library", "libraries"),
            r=len(plan.removed),
        )
        outcome = CatalogOutcome("update", flow.id, flow.name, True, root_is_repo=(self._root / ".git").exists())
        self._finish_change(flow, [(text, "success")], manifest_note=True, outcome=outcome, expect=State.INSTALLED)
        self.update_states_changed.emit(self._updates)

    def _finish_change(
        self, flow: _Flow, lines, *, manifest_note: bool, outcome: CatalogOutcome, generate: bool = True,
        expect: State | None = None,
    ) -> None:
        """An Update or Remove ended: the page closes, the rows are read again, the result strip shows, the main window follows up.

        generate is False for a library of KiCad's list (KiCad adds and drops its rows itself, D-46).
        """
        self._flow = None
        self._page_kind = None
        self._lock_list(False)
        self._forget_size(flow.id)
        self.refresh()
        self._select_row(flow.id)
        self.show_result(lines, generate=generate, manifest_note=manifest_note, expect=expect)
        self._refresh_details()
        self._update_default_button()
        self._refresh_actions()
        self._tree.setFocus()
        self._emit_busy()
        self.job_finished.emit(outcome)

    # -- Remove --

    def _on_remove_clicked(self) -> None:
        """Remove This Library: plan on a worker (size and the libraries that leave the scan), then the confirmation page."""
        row, mf = self.current_row(), self._mf
        if row is not None and row.entry is None and self._is_kicad_row(row) and row.kicad is not None:
            # D-43: a library installed the KiCad way; KiCad's own record decides, Git and catalog.json play no part
            if row.state in (State.INSTALLED, State.UPDATE_AVAILABLE, State.FOLDER_MISSING):
                self._begin_kicad_flow("remove", row)
            return
        if row is None or self._flow is not None or self._action_block() is not None or isinstance(mf, Issue):
            return
        # a second copy is an old clone with its catalog.json entry: the same Remove deletes both, nothing is moved (D-44)
        listed = row.entry is not None and row.state in (
            State.INSTALLED, State.UPDATE_AVAILABLE, State.FOLDER_MISSING, State.SECOND_COPY,
        )
        if not (listed or row.state is State.NOT_IN_CATALOG):
            return
        self._flow = _Flow("remove", row.id, row.name)
        self._lock_list(True)
        services, root, scan, target = self._services, self._root, self._scan, row.id

        def plan(progress, cancel):
            return services.plan_remove(root, target, mf, scan=scan, running=services.kicad_running)

        self._start_job("plan", "remove", row.name, plan, self._on_remove_planned)

    def _on_remove_planned(self, job: _Job, plan) -> None:
        flow = self._flow
        if flow is None or flow.kind != "remove":
            return
        flow.plan = plan
        self._remove_page.show_plan(plan, name=flow.name)
        self._enter_page("remove")

    def _on_remove_primary(self) -> None:
        """Remove Library, pressed by hand on the confirmation page: the one place apply_remove is called from (D-21)."""
        flow = self._flow
        plan = flow.plan if flow is not None else None
        if flow is not None and flow.kicad:
            self._apply_kicad_remove()
            return
        if flow is None or flow.kind != "remove" or not isinstance(plan, ops.RemovePlan) or self._action_block() is not None:
            return
        services, root = self._services, self._root

        def remove(progress, cancel):
            return services.apply_remove(root, plan)

        self._start_job("remove", "remove", flow.name, remove, self._on_removed)

    def _on_removed(self, job: _Job, issues) -> None:
        flow = self._flow
        plan = flow.plan if flow is not None else None
        if flow is None or not isinstance(plan, ops.RemovePlan):
            return
        errors = [issue for issue in issues if issue.severity is Severity.ERROR]
        if errors:  # a failed Remove changes nothing the window shows: the entry and the row stay as they were
            for issue in issues:
                self.log_line.emit(issue.text, issue.severity.value)
            self._remove_page.show_refusal(errors[0])
            self._emit_outcome(flow, ok=False)
            self._notify_failure("remove", errors[0].text, errors[0].severity)
            return
        for issue in issues:
            self.log_line.emit(issue.text, issue.severity.value)
        self._updates.pop(flow.id, None)
        outcome = CatalogOutcome("remove", flow.id, flow.name, True, root_is_repo=(self._root / ".git").exists())
        self._finish_change(
            flow, [(RESULT_REMOVED.format(name=flow.name), "success")], manifest_note=plan.listed, outcome=outcome,
            expect=State.NOT_INSTALLED,
        )

    # -- Remove the KiCad way (D-43, D-46) --

    def _begin_kicad_remove(self, row: status.Row) -> None:
        """Plan the Remove of a library installed the KiCad way on a worker: KiCad's state (strict), its record and folders."""
        view, services = self._kicad_view, self._services
        setup = view.setup if view.setup is not None else view.issue
        self._flow = _Flow("remove", row.id, row.name, kicad=True, row=row)
        self._lock_list(True)
        identifier = row.id

        def plan(progress, cancel):
            target = setup if setup is not None else services.kicad_setup()
            installed = target if isinstance(target, Issue) else services.read_installed(target)
            return services.pcm_plan_remove(target, identifier, installed, running=services.kicad_running_strict)

        self._start_job("plan", "remove", row.name, plan, self._on_kicad_remove_planned)

    def _on_kicad_remove_planned(self, job: _Job, plan) -> None:
        flow = self._flow
        if flow is None or flow.kind != "remove" or not flow.kicad:
            return
        flow.plan = plan
        self._remove_page.show_package_plan(plan, name=flow.name)
        if plan.refusals:  # KiCad open or its state unknown, another repository, a link: nothing can be removed
            self._log_could_not("remove", plan.refusals[0])
            self._emit_outcome(flow, ok=False)
        self._enter_page("remove")

    def _apply_kicad_remove(self) -> None:
        """Remove Library of a library installed the KiCad way: the one place pcm_apply_remove is called from (D-43)."""
        flow = self._flow
        plan = flow.plan if flow is not None else None
        if (
            flow is None or flow.kind != "remove" or not isinstance(plan, pcm_ops.RemovePlan) or plan.refusals
            or self._action_block(kicad=True) is not None
        ):
            return
        services = self._services

        def remove(progress, cancel):
            return services.pcm_apply_remove(plan, running=services.kicad_running_strict)

        self._start_job("remove", "remove", flow.name, remove, self._on_kicad_removed)

    def _on_kicad_removed(self, job: _Job, issues) -> None:
        flow = self._flow
        if flow is None or not flow.kicad or flow.kind != "remove":
            return
        errors = [issue for issue in issues if issue.severity is Severity.ERROR]
        if errors:  # KiCad's record and the row stay as they were; the page says why, with Back to List
            self._log_could_not("remove", errors[0])
            for issue in issues:
                if issue is not errors[0]:
                    self.log_line.emit(issue.text, issue.severity.value)
            self._remove_page.show_refusal(errors[0])
            self._start_view_read()  # a folder may not have been put back
            self._emit_outcome(flow, ok=False)
            return
        for issue in issues:
            self.log_line.emit(issue.text, issue.severity.value)
        self._start_view_read()  # KiCad's record changed: the row follows when the view is read again
        lines = [(issue.text, "success" if issue.severity is Severity.SUCCESS else "warning") for issue in issues]
        outcome = CatalogOutcome("remove", flow.id, flow.name, True, where="kicad")
        # nothing in the collection changed and KiCad drops the rows itself (D-46): no Generate Tables, no catalog.json note
        self._finish_change(flow, lines, manifest_note=False, outcome=outcome, generate=False, expect=State.NOT_INSTALLED)

    # ── Closing ───────────────────────────────────────────────────────────────────────────────

    def closeEvent(self, event) -> None:
        """A visible window closes through done() and its rules; a hidden one drops everything at once (it may be deleted)."""
        if self.isVisible():
            super().closeEvent(event)  # QDialog calls reject(), which ends in done(); the event is ignored if the window stays
            return
        self._release_download()
        self._abandon_flow()
        self._stop_background()
        self._fresh = False
        super().closeEvent(event)

    def _stop_question(self, job: _Job) -> tuple[QMessageBox, object]:
        """The window-modal question `Stop the current job?`; Keep Working is the default and the Esc button."""
        label = job_label(job.flow, job.name)
        if job.flow == "check":
            consequence = CONSEQUENCE_CHECK
        elif job.flow == "update":
            consequence = CONSEQUENCE_UPDATE.format(name=job.name)
        else:
            consequence = CONSEQUENCE_ADD
        text = STOP_TEXT.format(job=label[:1].upper() + label[1:], consequence=consequence)
        box = QMessageBox(QMessageBox.Icon.Question, STOP_TITLE, text, QMessageBox.StandardButton.NoButton, self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        stop = box.addButton(STOP_CLOSE_TEXT, QMessageBox.ButtonRole.DestructiveRole)
        keep = box.addButton(KEEP_WORKING_TEXT, QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        return box, stop

    def _ask_stop(self, job: _Job) -> bool:
        """True when the user chose Stop and Close."""
        box, _stop = self._stop_question(job)
        box.exec()
        clicked = box.clickedButton()
        return clicked is not None and box.buttonRole(clicked) == QMessageBox.ButtonRole.DestructiveRole

    def done(self, r: int) -> None:
        """Hide the window (it is reused), after the job rules: a job is stopped first, a Remove-like step is waited for.

        A repository check, a download or an update asks `Stop the current job?` (Stop and Close ends the job and
        closes the window when it has ended); the final Add and a Remove cannot be stopped halfway, so the close is
        ignored and the strip says so; a download waiting on a preview is deleted without asking.
        """
        if self._asking:
            return
        job = self._job
        if job is not None:
            if job.phase in ("register", "remove") or job.final:
                close_text = {"register": REGISTER_CLOSE_TEXT, "remove": REMOVE_CLOSE_TEXT}.get(job.phase, UPDATE_CLOSE_TEXT)
                self._set_job_text(close_text)
                return
            if job.phase in _STOPPABLE and not job.stopping and self.isVisible():
                self._asking = True
                try:
                    stop = self._ask_stop(job)
                finally:
                    self._asking = False
                if not stop:
                    return
                job = self._job  # it may have ended while the question was open
            if job is not None:
                self._pending_close = r
                if job.phase in _STOPPABLE and not job.stopping:
                    self._cancel_job(job)
                else:
                    job.cancel.set()
                return
        self._complete_close(r)

    def _complete_close(self, r: int) -> None:
        """No job is left: delete a waiting download, drop the page, join the workers and hide the window."""
        self._pending_close = None
        self._release_download()
        self._abandon_flow()
        for worker in self._workers:
            if worker.isRunning():
                worker.wait(2000)  # bounded: a worker that has answered is about to end
        self._emit_busy()
        self._result = None  # a reopened window shows no old result (finding 6)
        self._refresh_details()  # before the background tasks are dropped: it may start a folder size read
        self._stop_background()
        self._fresh = False
        super().done(r)

    def _on_help(self) -> None:
        """Open the User Guide on Library Catalog without changing its saved place (the shared guide does that)."""
        if self._show_guide is not None:
            self._show_guide(CATALOG_TOPIC)
            return
        from .help_dialog import HelpDialog  # a module-level import would be circular

        if self._help_dialog is None:
            self._help_dialog = HelpDialog(topic=CATALOG_TOPIC)
        else:
            self._help_dialog.show_topic(CATALOG_TOPIC)
        self._help_dialog.show()
        self._help_dialog.raise_()
        self._help_dialog.activateWindow()


def _same_path(first: str, second: str) -> bool:
    """True when two folder texts name the same place (slashes, trailing slash and, on Windows, letter case ignored)."""
    def norm(text: str) -> str:
        return os.path.normcase(os.path.normpath(text.strip()))

    return norm(first) == norm(second)


def time_wording(when: datetime, now: datetime) -> str:
    """`today at HH:MM`, `yesterday at HH:MM`, otherwise `YYYY-MM-DD HH:MM` (D-32)."""
    clock = when.strftime("%H:%M")
    if when.date() == now.date():
        return f"today at {clock}"
    if when.date() == (now - timedelta(days=1)).date():
        return f"yesterday at {clock}"
    return f"{when.strftime('%Y-%m-%d')} {clock}"
