"""The review pages of the library catalog window (Phase 17 plan 13; CAT-02, CAT-03, CAT-08, D-04, D-10, D-13, D-15, D-20, D-23).

Pure widgets with no service call and no worker: the window (catalog_dialog.py) hands each page the plan or the
staged download it shows and reads the answers back through signals. Every text is plain text (a name containing
< or & shows as typed); only the Repository link is rich text. The copy of the UI-SPEC lives here once, and
catalog_dialog imports what it shares. Pages: AddByUrlPage, LicencePage and AddPreviewPage (which also shows the
refusals after a download); ReviewPage is their common base and CollapsibleList the shared list of nicknames.
"""

import html
import math
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QProgressBar,
    QPushButton, QScrollArea, QSizePolicy, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ..catalog import kicad_pcm, licences, manifest, pcm_ops, status
from ..catalog.licences import LicenceClass
from ..models import Issue
from . import theme
from .import_result import ElidedLabel, ListToggle

# ── The copy (UI-SPEC "Copywriting Contract", "Add flow", "Add by URL", "Refusals") ────────────────────────

ERROR_GLYPH = "✖ "
WARNING_GLYPH = "⚠ "
SUCCESS_GLYPH = "✓ "

UNKNOWN_TEXT = "Unknown"
NOT_STATED_TEXT = "Not stated by the repository"
LICENCE_UNREADABLE_TEXT = "Could not be read from GitHub"

BACK_TEXT = "Back to List"
DISCARD_TEXT = "Discard Download"
DISCARD_TIP = "Delete the downloaded copy. Nothing is added."
TRY_AGAIN_TEXT = "Try Again"
DOWNLOAD_TEXT = "Download and Check"
CHECK_REPOSITORY_TEXT = "Check Repository"
ADD_LIBRARY_TEXT = "Add Library"
REINSTALL_LIBRARY_TEXT = "Reinstall Library"

URL_HEADING = "Add a library from GitHub"
URL_BODY = "Paste the web address of a public GitHub repository that holds KiCad symbol and footprint libraries."
URL_LABEL = "Web address"
URL_PLACEHOLDER = "https://github.com/owner/repository"
URL_EMPTY_TIP = "Paste a web address first."

ADD_HEADING = "Add {name}"
REINSTALL_HEADING = "Reinstall {name}"
# The opening line of the licence page (owner-approved 2026-11-27, 17-17 check): it names the buttons of the next
# page, which are Add Library for an Add and Reinstall Library for a Reinstall (both with Discard Download).
LICENCE_BODY_TEMPLATE = (
    "Step 1 of 2. {download} copies the library to a temporary folder and checks it. "
    "Nothing is added yet: on the next page you choose {confirm} or {discard}."
)
LICENCE_BODY = LICENCE_BODY_TEMPLATE.format(download=DOWNLOAD_TEXT, confirm=ADD_LIBRARY_TEXT, discard=DISCARD_TEXT)
LICENCE_BODY_REINSTALL = LICENCE_BODY_TEMPLATE.format(
    download=DOWNLOAD_TEXT, confirm=REINSTALL_LIBRARY_TEXT, discard=DISCARD_TEXT
)
LICENCE_LINK_TEXT = "Read the licence"
LICENCE_LINK_FALLBACK_TEXT = "Read the licence on the repository page"
REPOSITORY_LABEL = "Repository"
BRANCH_LABEL = "Branch"
LICENCE_LABEL = "Licence"
SIZE_LABEL = "Size"
INSTALLED_IN_LABEL = "Will be installed in"
TICK_TEXT = "I have read the licence terms"
TICK_TIP = "Tick the box to confirm you have read the licence terms."
CONFIRMED_ON_TEXT = "You confirmed the licence terms on {date}."
CONFIRMED_TEXT = "You confirmed the licence terms."
SHARE_ALIKE_NOTE = (
    "Share-alike licence: if you share changed copies of these files, you must share them under the same terms."
)
PROPRIETARY_NOTE = (
    "Proprietary licence: the owner sets the terms of use. Read them on the repository page before you continue."
)
NOT_STATED_NOTE = (
    "The repository does not state a licence. Its licence file, if it has one, is shown after the download, "
    "before the library is added."
)
OTHER_NOTE = (
    "The repository's licence is not one the app can name. Its licence file, if it has one, is shown after the "
    "download, before the library is added."
)
UNREADABLE_NOTE = "Could not read the licence and size from GitHub right now. They are shown after the download."
KICAD_OPEN_TEXT = "KiCad is open ({names}). Restart it after the library is added to see the changes."

DOWNLOADED_TEXT = "Downloaded and checked: {s} symbol libraries and {f} footprint libraries."
WHAT_HEADING = "What will be added"
FOLDER_ROW_TEXT = "{s} symbol libraries, {f} footprint libraries"
RECORD_ROW_TEXT = "records this library"
GITIGNORE_APPEND_TEXT = (
    "gets the line /ThirdParty/ so git does not treat the downloaded libraries as part of your collection"
)
GITIGNORE_CREATE_TEXT = (
    "is created with the line /ThirdParty/ so git does not treat the downloaded libraries as part of your collection"
)
VARS_HEADING = "Path variables"
VAR_TEXT = (
    "This library needs the KiCad path variable {var} to point to {folder}. After you press Add Library, the app "
    "asks before it changes KiCad's settings."
)
NAMES_HEADING = "Names in KiCad"
NAMES_ADDON_TEXT = (
    "These libraries get the names KiCad gives add-on libraries, such as {example}, so links between add-on libraries work."
)
NAMES_OWN_TEXT = (
    "These libraries keep their own names, such as {example}, because their symbols link their footprints by those names."
)
CLASH_HEADING = "Libraries with the same name"
NO_CLASH_TEXT = "No library has the same name as one you already have."
CLASH_ONE_TEXT = "1 library has the same name as a library you already have:"
CLASH_MANY_TEXT = "{n} libraries have the same name as a library you already have:"
CLASH_COLUMNS = ("Library", "Kind", "Same name as")
CLASH_NOTE = (
    "They start unticked, so Generate Tables will not list two libraries with one name. Tick one yourself if you "
    "want it. Names are never changed."
)
LICENCE_HEADING = "Licence"
LICENCE_LINE = "Licence: {name}"
LICENCE_LINE_CONFIRMED = "Licence: {name} (you confirmed you read the terms)"
NO_LICENCE_FILE_TEXT = "This repository has no licence file, so nothing says what you may do with it."
NOTHING_ADDED_TEXT = "Nothing was added. The downloaded copy was deleted."

# Update and Remove (UI-SPEC "Update flow", "Remove flow", "Refusals")
UPDATE_HEADING = "Update {name}"
KEEP_VERSION_TEXT = "Keep Current Version"
KEEP_VERSION_TIP = "Do not update. Nothing changes."
UPDATE_LIBRARY_TEXT = "Update Library"
VERSION_LABEL = "Version"
FILES_LABEL = "Files changed"
FILES_TEXT = "{n} files"
ADDED_TITLE = "Libraries added"
REMOVED_TITLE = "Libraries removed"
NONE_TEXT = "None"
REMOVED_NOTE = "Projects that use a removed library lose those parts."
UP_TO_DATE_TEXT = "{name} is already up to date."
MORE_TEXT = "and {n} more"
DIRTY_MAX_ROWS = 8
SHORT_ID = 7
KICAD_OPEN_UPDATED_TEXT = "KiCad is open ({names}). Restart it after the library is updated to see the changes."
KICAD_OPEN_REMOVED_TEXT = "KiCad is open ({names}). Restart it after the library is removed to see the changes."

REMOVE_HEADING = "Remove {name}?"
KEEP_LIBRARY_TEXT = "Keep Library"
REMOVE_LIBRARY_TEXT = "Remove Library"
REMOVE_LEAD_TEXT = "This deletes the folder"
REMOVE_TAIL_LISTED = "({size} on disk) and removes {name} from the catalog."
REMOVE_TAIL_UNLISTED = "({size} on disk)."
REMOVE_GONE_TEXT = "The folder is already gone, so only the catalog entry is removed."
LEAVE_TITLE = "Libraries that leave your scan"
LEAVE_NOTE = "The next Generate Tables drops them from your KiCad library tables."
LEAVE_LIBRARY_COLUMN = "Library"
LEAVE_KIND_COLUMN = "Kind"
KIND_SYMBOL_TEXT = "Symbol"
KIND_FOOTPRINT_TEXT = "Footprint"


def leave_counts(symbols: int, footprints: int) -> str:
    """'25 symbol and 29 footprint libraries', '1 symbol and 1 footprint library', '3 footprint libraries', '1 symbol library'."""

    def noun(n: int) -> str:
        return "library" if n == 1 else "libraries"

    if symbols and footprints:
        return f"{symbols} symbol and {footprints} footprint {noun(footprints)}"
    if symbols:
        return f"{symbols} symbol {noun(symbols)}"
    return f"{footprints} footprint {noun(footprints)}"
VARS_USED_HEADING = "Path variables it used"
VARS_STAY_NOTE = "They stay set in KiCad. Projects that still use this library's 3D models lose them."
# Remove of a library installed the KiCad way (plan 17-36; D-39, D-43, D-46)
KICAD_REMOVE_LEAD_TEXT = (
    "This deletes the folders of {name} in KiCad's add-on folder ({size}) and its entry in KiCad's list of installed add-ons."
)
KICAD_REMOVE_GONE_TEXT = (
    "The folders of {name} are already gone from KiCad's add-on folder, so only its entry in KiCad's list of "
    "installed add-ons is removed."
)
LEAVE_KICAD_TITLE = "Libraries that leave KiCad"
KICAD_LEAVE_AUTO_TEXT = "KiCad drops them from its library lists the next time it starts."
KICAD_LEAVE_MANUAL_TEXT = "Your KiCad setting keeps their rows in KiCad's library lists; remove them there yourself."

# A library of KiCad's add-on list, added the KiCad way (plan 17-34; D-38, D-39, D-43, D-46, D-47)
KICAD_FOLDER_NOTE = "KiCad's add-on folder, where KiCad's Plugin and Content Manager installs add-ons too."
PACKAGE_DOWNLOADED_TEXT = "Downloaded and checked: {symbols} and {footprints}."
KICAD_RECORD_TEXT = "records {name} {version} as installed, so KiCad's Plugin and Content Manager lists it"
FOLDER_MODELS_TEXT = "3D models"
FOLDER_RESOURCES_TEXT = "the icon KiCad's Plugin and Content Manager shows"
NAMES_KICAD_TEXT = "KiCad adds these libraries to its library lists the next time it starts, named like {example}."
NAMES_TAKEN_TEXT = "{n} of these names are already used in KiCad's library lists, so KiCad adds a number to them: {names}."
NAMES_KICAD_OFF_TEXT = (
    "Your KiCad setting for adding add-on libraries automatically is off, so KiCad will not add them to its library "
    "lists. Add them in KiCad's library tables yourself."
)
KICAD_CLOSED_TEXT = "Keep KiCad closed until this ends: KiCad keeps its own list of installed add-ons."
# The package preview as the owner's mockup (plan 17-39, finding 11)
SUMMARY_TEXT = "Version {version} · Licence {licence} · {size}"
WHAT_ICON_TEXT = "Icon for KiCad"
WHAT_RECORD_TEXT = "KiCad's record"
SAME_NAMES_LABEL = "Same names"
SAME_NAMES_NONE_TEXT = "None"
LEFT_OUT_LABEL = "Left out"
LEFT_OUT_TEXT = "{names} (KiCad does not read it)"
PACKAGE_READY_TEXT = "Downloaded and checked. Keep KiCad closed until this ends."
NAMES_SHOWN = 6  # KiCad's names on the Names in KiCad row, then "and {n} more"
LEFT_OUT_SHOWN = 5
ZIP_IGNORED_CODE = "catalog.zip_ignored"  # the left-out files: a muted row of the preview, not a warning
# The git Add's CLASH_NOTE says the libraries start unticked; a KiCad add-on has no tick box (D-41)
KICAD_CLASH_NOTE = (
    "KiCad adds a number to a name its library lists already use, and Generate Tables keeps KiCad's row and leaves "
    "out your library of the same name, with a warning. The app never changes a name."
)


def kind_count(n: int, kind: str) -> str:
    """'1 symbol library', '3 footprint libraries': a count of one kind of library in the number's form (UI-SPEC)."""
    return f"{n} {kind} library" if n == 1 else f"{n} {kind} libraries"


def version_text(version: str, status_name: str) -> str:
    """'1.2', or '1.2 (testing version)' / '1.2 (development version)' for a version that is not stable (D-47)."""
    label = kicad_pcm.version_label(kicad_pcm.PackageVersion(version, status_name, ""))
    return f"{version} ({label})" if label else version


def _whole_mb(size_bytes: int | None) -> int | None:
    """Bytes as whole decimal MB, rounded up; None when the size is not known (0 or less)."""
    return math.ceil(size_bytes / 1_000_000) if size_bytes and size_bytes > 0 else None

# ── Sizes ───────────────────────────────────────────────────────────────────────────────────────────────

CONTROL_HEIGHT = 28
LIST_MAX_ROWS = 6
LICENCE_BOX_LINES = 8
SECTION_SPACING = theme.SP_MD
LABEL_WIDTH = 120  # the label column of a page's data rows
ROW_SPACING = theme.SP_XS  # between the data rows of a page: the Details grid's row spacing (owner layout 2026-11-30)
MESSAGE_MAX_LINES = 4  # the message area grows to this many lines of its font, then scrolls


# ── Small helpers (the window imports them, so each is written once) ────────────────────────────────────

def plain_label(text: str = "", *, wrap: bool = False) -> QLabel:
    """A plain-text label. A wrapped one ignores its text's width, so a long unbreakable path never widens the window.

    Qt breaks a line only at spaces, so such a path is cut off at the right edge; every text that can hold a path
    carries its full text as tooltip or sits in an ElidedLabel.
    """
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(wrap)
    if wrap:
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    return label


def heading_font(label: QLabel) -> None:
    font = label.font()
    font.setBold(True)
    font.setPointSize(theme.HEADING_PT)
    label.setFont(font)


def mono(widget: QWidget) -> None:
    widget.setFont(QFont(theme.MONO_FAMILY, theme.MONO_PT))


def muted(label: QLabel) -> None:
    label.setStyleSheet(f"color: {theme.MUTED};")


def status_line(glyph: str, text: str, token: str) -> QLabel:
    """A wrapped plain row with its glyph in the colour of its meaning; the accessible name is the whole row."""
    label = plain_label(glyph + text, wrap=True)
    label.setStyleSheet(f"color: {token};")
    label.setAccessibleName(label.text())
    return label


def destructive_button_qss() -> str:
    """The Remove Library button: ERROR fill, white bold text, the padding and height of PRIMARY_BUTTON_QSS (plan 17-15)."""
    return "\n".join([
        f"QPushButton {{ background-color: {theme.ERROR}; color: white; padding: 8px 16px; "
        "font-weight: bold; min-height: 12px; }",
        "QPushButton:disabled { background-color: #E1E1E1; color: #595959; }",
    ])


def size_phrase(size_mb: int | None) -> str:
    """The size as the licence page's Size row and its Download and Check button say it: `about 69 MB`, or `Unknown`."""
    return UNKNOWN_TEXT if size_mb is None else f"about {status.size_text(size_mb)}"


def download_text(size_mb: int | None) -> str:
    """`Download and Check (about 69 MB)` when the size is known, plain `Download and Check` when it is not."""
    return DOWNLOAD_TEXT if size_mb is None else f"{DOWNLOAD_TEXT} ({size_phrase(size_mb)})"


def licence_display(source) -> str:
    """The licence of an AddSource as the pages name it (the UI-SPEC table of licence labels, with its detail forms)."""
    cls = licences.licence_class(source.licence_spdx, proprietary=source.proprietary, known=source.licence_known)
    if cls is LicenceClass.NOT_STATED:
        return NOT_STATED_TEXT
    if cls is LicenceClass.UNKNOWN:
        return LICENCE_UNREADABLE_TEXT
    return licences.licence_label(source.licence_spdx, proprietary=source.proprietary, known=source.licence_known)


class LinkLabel(QLabel):
    """The Repository link: one rich-text line elided in the middle to its width; the whole address is the tooltip.

    A web address has no place a line may break, so it is elided instead of wrapped and never widens the window.
    Only an https address becomes a link (opens in the browser). set_url(url, text) shows the words text (such as
    "Read the licence") as the link instead of the address; the address stays the target and the tooltip.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("repositoryLink")
        self.setTextFormat(Qt.TextFormat.RichText)  # the one rich-text label of the window
        self.setOpenExternalLinks(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.LinksAccessibleByMouse)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        palette = self.palette()
        palette.setColor(palette.ColorRole.Link, QColor(theme.LINK))
        self.setPalette(palette)
        self._url = ""
        self._text = ""

    def set_url(self, url: str, text: str | None = None) -> None:
        self._url = url
        self._text = text or url
        self.setToolTip(url)
        self._refresh()

    def url(self) -> str:
        return self._url

    def link_text(self) -> str:
        """The text the link shows before it is elided: the address itself, or the words given to set_url."""
        return self._text

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._refresh()

    def _refresh(self) -> None:
        if not self._url:
            shown = ""
        else:
            width = self.contentsRect().width()
            text = self._text if width < 40 else self.fontMetrics().elidedText(self._text, Qt.TextElideMode.ElideMiddle, width)
            if self._url.startswith("https://"):
                shown = f'<a href="{html.escape(self._url, quote=True)}">{html.escape(text)}</a>'
            else:
                shown = html.escape(text)
        if self.text() != shown:
            self.setText(shown)


def clear_layout(layout) -> None:
    """Remove and delete every widget and nested layout of a layout."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


# ── The list of nicknames ───────────────────────────────────────────────────────────────────────────────

class CollapsibleList(QWidget):
    """A heading with the row count, a Show toggle above 3 rows and a list at most 6 rows tall (it scrolls beyond).

    collapse=False keeps the list always shown (the name clashes of the Add preview). counted=False leaves the
    row count off the heading (the title says it already). Extra columns come from columns; a single column
    has no header. Names elide at the column width and carry their text as tooltip.
    """

    def __init__(
        self, title: str, columns: tuple[str, ...] = (), *, collapse: bool = True, counted: bool = True, parent=None
    ):
        super().__init__(parent)
        self._title = title
        self._collapse = collapse
        self._counted = counted
        self._columns = tuple(columns) or ("",)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.SP_XS)
        head = QHBoxLayout()
        head.setSpacing(theme.SP_SM)
        self._heading = plain_label(title)
        head.addWidget(self._heading)
        self._tree = QTreeWidget()
        self._tree.setObjectName("nicknameList")
        self._tree.setColumnCount(len(self._columns))
        self._tree.setRootIsDecorated(False)
        self._tree.setUniformRowHeights(True)
        self._tree.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._tree.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._tree.setAccessibleName(title or "Libraries")
        if len(self._columns) > 1:
            self._tree.setHeaderLabels(list(self._columns))
        else:
            self._tree.setHeaderHidden(True)
        self._toggle = ListToggle(self._tree, title or "list")
        head.addWidget(self._toggle)
        head.addStretch(1)
        layout.addLayout(head)
        layout.addWidget(self._tree)
        self._rows = 0

    def set_title(self, title: str) -> None:
        self._title = title
        self._refresh_heading()

    def set_rows(self, rows, *, token: str | None = None) -> None:
        """Show these rows (tuples of texts, one per column); token colours the first column's text."""
        self._tree.clear()
        rows = [tuple(row) if isinstance(row, (tuple, list)) else (row,) for row in rows]
        for row in rows:
            texts = list(row) + [""] * (len(self._columns) - len(row))
            item = QTreeWidgetItem(texts[: len(self._columns)])
            for column, text in enumerate(texts[: len(self._columns)]):
                item.setToolTip(column, text)
            if token is not None:
                item.setForeground(0, QColor(token))
            self._tree.addTopLevelItem(item)
        self._rows = len(rows)
        self._refresh_heading()
        shown = min(self._rows, LIST_MAX_ROWS)
        row_height = self._tree.sizeHintForRow(0) if self._rows else 0
        header = 0 if self._tree.isHeaderHidden() else self._tree.header().sizeHint().height()
        self._tree.setFixedHeight(2 * self._tree.frameWidth() + header + shown * max(row_height, 0) + 2)
        if self._collapse:
            self._toggle.set_rows(self._rows)
        else:
            self._toggle.hide()
            self._tree.setVisible(self._rows > 0)

    def _refresh_heading(self) -> None:
        text = self._title if not self._counted else f"{self._title} ({self._rows})"
        self._heading.setText(text if self._title else "")
        self._heading.setVisible(bool(self._title))

    def row_count(self) -> int:
        return self._rows

    def is_expanded(self) -> bool:
        """True when the rows are shown (a short list, a list that opted out of collapsing, or a toggle that is open)."""
        return not self._tree.isHidden()

    def toggle(self) -> ListToggle:
        return self._toggle

    def tree(self) -> QTreeWidget:
        return self._tree

    def heading_text(self) -> str:
        return self._heading.text()


# ── The fixed bottom bar of every page: one message area above the buttons (owner layout 2026-11-30) ─────────

# level -> (glyph, colour) of a message line; "info" has no glyph and reads muted
MESSAGE_LEVELS = {
    "error": (ERROR_GLYPH, theme.ERROR),
    "warning": (WARNING_GLYPH, theme.AMBER),
    "success": (SUCCESS_GLYPH, theme.SUCCESS),
    "info": ("", theme.MUTED),
}
BUSY_BAR_WIDTH = 160


class _MessageScroll(QScrollArea):
    """The scroll of a message area's lines: as tall as the lines need for its width, up to MESSAGE_MAX_LINES lines."""

    def cap(self) -> int:
        metrics = self.fontMetrics()
        return MESSAGE_MAX_LINES * metrics.lineSpacing() + (MESSAGE_MAX_LINES - 1) * theme.SP_XS

    def _content_height(self) -> int:
        content = self.widget()
        if content is None:
            return 0
        layout = content.layout()
        width = max(1, self.width() - 2 * self.frameWidth())
        if layout is not None and layout.hasHeightForWidth():
            return layout.totalHeightForWidth(width)
        return content.sizeHint().height()

    def sizeHint(self) -> QSize:
        return QSize(0, min(self._content_height(), self.cap()) + 2 * self.frameWidth())

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            # the lines wrap differently: the height follows, up to the page, so the bar is laid out again whole
            widget = self
            while widget is not None and not widget.isWindow():
                widget.updateGeometry()
                widget = widget.parentWidget()


class MessageArea(QWidget):
    """The one message area of a page, just above its buttons: the newest message replaces the older one.

    set_message(lines, note=...) shows (text, level) lines, level "error", "warning", "success" or "info"; the area
    adds the glyph and colour of the level. The note is one muted line under them (the catalog.json line). set_busy
    shows a muted waiting line with an indeterminate bar under the lines. The lines scroll inside the area once
    they are taller than MESSAGE_MAX_LINES lines; the area hides itself when it shows nothing.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("messageArea")
        self._lines: list[QLabel] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.SP_XS)
        self._scroll = _MessageScroll()
        self._scroll.setObjectName("messageScroll")
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.viewport().setAutoFillBackground(False)
        content = QWidget()
        self._column = QVBoxLayout(content)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(theme.SP_XS)
        self._note = plain_label(wrap=True)
        self._note.setObjectName("messageNote")
        muted(self._note)
        self._note.hide()
        self._column.addWidget(self._note)
        self._column.addStretch(1)
        self._scroll.setWidget(content)
        content.setAutoFillBackground(False)  # QScrollArea.setWidget turns it on
        layout.addWidget(self._scroll)

        self._busy_row = QWidget()
        busy = QHBoxLayout(self._busy_row)
        busy.setContentsMargins(0, 0, 0, 0)
        busy.setSpacing(theme.SP_SM)
        self._busy_label = plain_label(wrap=True)
        self._busy_label.setObjectName("busyLine")
        muted(self._busy_label)
        self._busy_bar = QProgressBar()
        self._busy_bar.setObjectName("busyBar")
        self._busy_bar.setRange(0, 0)  # indeterminate: nothing here can count
        self._busy_bar.setTextVisible(False)
        self._busy_bar.setFixedWidth(BUSY_BAR_WIDTH)
        self._busy_bar.setStyleSheet(
            f"QProgressBar {{ border: 1px solid {theme.BORDER}; background-color: {theme.SURFACE_BASE}; height: 10px; }}"
            f"QProgressBar::chunk {{ background-color: {theme.ACCENT}; }}"
        )
        busy.addWidget(self._busy_label, 1)
        busy.addWidget(self._busy_bar, 0, Qt.AlignmentFlag.AlignVCenter)
        self._busy_row.hide()
        layout.addWidget(self._busy_row)
        self._sync()

    def set_message(self, lines, *, note: str = "") -> None:
        """Show these (text, level) lines and the note, replacing whatever the area showed."""
        for label in self._lines:
            self._column.removeWidget(label)
            label.setParent(None)
            label.deleteLater()
        self._lines = []
        for index, (text, level) in enumerate(lines):
            glyph, token = MESSAGE_LEVELS.get(level, MESSAGE_LEVELS["warning"])
            label = plain_label(glyph + text, wrap=True)
            label.setObjectName("messageLine")
            label.setStyleSheet(f"color: {token};")
            label.setAccessibleName(label.text())
            self._column.insertWidget(index, label)
            label.setVisible(True)  # shown now, not at the next turn of the event loop, so the height is right at once
            self._lines.append(label)
        self._note.setText(note)
        self._note.setAccessibleName(note)
        self._note.setVisible(bool(note))
        self._sync()

    def clear(self) -> None:
        self.set_message([])

    def lines(self) -> list[str]:
        """The shown lines, each with its glyph."""
        return [label.text() for label in self._lines]

    def note_text(self) -> str:
        return self._note.text() if not self._note.isHidden() else ""

    def set_busy(self, text: str | None) -> None:
        """Show a waiting line with an indeterminate bar (None or '' takes it away)."""
        self._busy_label.setText(text or "")
        self._busy_label.setAccessibleName(text or "")
        self._busy_row.setVisible(bool(text))
        self._sync()

    def busy_text(self) -> str:
        return self._busy_label.text() if not self._busy_row.isHidden() else ""

    def busy_bar(self) -> QProgressBar:
        return self._busy_bar

    def is_empty(self) -> bool:
        return not self._lines and self._note.isHidden() and self._busy_row.isHidden()

    def lines_scroll(self) -> QScrollArea:
        return self._scroll

    def _sync(self) -> None:
        self._scroll.setVisible(bool(self._lines) or not self._note.isHidden())
        self.setVisible(not self.is_empty())
        self._scroll.updateGeometry()
        self.updateGeometry()


class BottomBar(QWidget):
    """The fixed bottom of a page, outside its scroll: a thin line, the message area, then the buttons (right-aligned)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pageBottomBar")
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)  # never squeezed: the data scrolls
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(theme.SP_SM)
        line = QFrame()
        line.setObjectName("bottomBarLine")
        line.setFixedHeight(1)
        line.setStyleSheet(f"QFrame#bottomBarLine {{ background-color: {theme.BORDER}; border: none; }}")
        layout.addWidget(line)
        self._message = MessageArea()
        layout.addWidget(self._message)
        self._buttons = QHBoxLayout()
        self._buttons.setSpacing(theme.SP_SM)
        self._buttons.addStretch(1)
        layout.addLayout(self._buttons)

    def message_area(self) -> MessageArea:
        return self._message

    def button_row(self) -> QHBoxLayout:
        return self._buttons


class DataGrid(QWidget):
    """One block of a page's data rows: the label in a 120 px column, the value right of it, ROW_SPACING apart.

    add_under puts a line in the value column with no label (the licence link, its note and the tick under Licence).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dataGrid")
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(theme.SP_SM)
        self._grid.setVerticalSpacing(ROW_SPACING)
        self._grid.setColumnMinimumWidth(0, LABEL_WIDTH)
        self._grid.setColumnStretch(1, 1)
        self._rows = 0

    def add_row(self, title: str, value: QWidget) -> QWidget:
        label = plain_label(title)
        label.setMinimumWidth(LABEL_WIDTH)
        label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self._grid.addWidget(label, self._rows, 0, Qt.AlignmentFlag.AlignTop)
        self._grid.addWidget(value, self._rows, 1)
        self._rows += 1
        return value

    def add_under(self, widget: QWidget) -> QWidget:
        self._grid.addWidget(widget, self._rows, 1)
        self._rows += 1
        return widget

    def grid(self) -> QGridLayout:
        return self._grid


def page_scroll(name: str) -> QScrollArea:
    """The scroll of a page's data: no frame, no horizontal bar, see-through; it may shrink to one control's height."""
    scroll = QScrollArea()
    scroll.setObjectName(name)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.viewport().setAutoFillBackground(False)
    scroll.setMinimumHeight(CONTROL_HEIGHT)
    return scroll


# ── The common page ─────────────────────────────────────────────────────────────────────────────────────

class ReviewPage(QWidget):
    """A page of the detail pane: a wrapped heading, sections, and a bottom row with a plain back button and one primary.

    primary_pressed and back_pressed are the only ways out. set_blocked(reason) disables the primary with the reason
    as tooltip (a scan, the import or migration window, another job); set_busy(True) disables both buttons and the
    page's inputs while the page's own job runs. A subclass adds its own rule through _own_primary_rule().
    """

    primary_pressed = Signal()
    back_pressed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._blocked: str | None = None
        self._busy = False
        self._primary_shown = True
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(theme.SP_SM)
        # Rule A (owner layout 2026-11-30): the heading and the data scroll on their own; the bottom bar (a line, the
        # one message area, the buttons) stays fixed under them however short the pane is
        self._content_scroll = page_scroll("reviewContentScroll")
        content = QWidget()
        content.setAutoFillBackground(False)
        column = QVBoxLayout(content)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(SECTION_SPACING)
        self._heading = plain_label(wrap=True)
        heading_font(self._heading)
        column.addWidget(self._heading)
        column.addSpacing(theme.SP_LG - SECTION_SPACING)  # 24 px between the heading and the first section
        self._body = QVBoxLayout()
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(SECTION_SPACING)
        column.addLayout(self._body)
        column.addStretch(1)
        self._content_scroll.setWidget(content)
        content.setAutoFillBackground(False)  # QScrollArea.setWidget turns it on
        root.addWidget(self._content_scroll, 1)
        self._bar = BottomBar()
        buttons = self._bar.button_row()
        self._back = QPushButton(BACK_TEXT)
        self._primary = QPushButton()
        self._primary.setStyleSheet(theme.PRIMARY_BUTTON_QSS)
        for button in (self._back, self._primary):
            button.setAutoDefault(False)
            button.setDefault(False)
            button.setMinimumHeight(CONTROL_HEIGHT)
        self._back.clicked.connect(self.back_pressed)
        self._primary.clicked.connect(self.primary_pressed)
        buttons.addWidget(self._back)
        buttons.addWidget(self._primary)  # the primary sits rightmost
        root.addWidget(self._bar)

    # -- the bottom bar --

    def bottom_bar(self) -> BottomBar:
        return self._bar

    def message_area(self) -> MessageArea:
        return self._bar.message_area()

    def show_message(self, lines, *, note: str = "") -> None:
        """Replace the page's message (the newest wins): (text, level) lines, see MessageArea."""
        self._bar.message_area().set_message(lines, note=note)

    def clear_message(self) -> None:
        self._bar.message_area().clear()

    # -- buttons --

    def back_button(self) -> QPushButton:
        return self._back

    def primary_button(self) -> QPushButton:
        return self._primary

    def set_heading(self, text: str) -> None:
        self._heading.setText(text)
        self._heading.setAccessibleName(text)

    def heading_text(self) -> str:
        return self._heading.text()

    def set_primary(self, text: str) -> None:
        self._primary.setText(text)

    def set_back(self, text: str, tooltip: str = "") -> None:
        self._back.setText(text)
        self._back.setToolTip(tooltip)

    def set_primary_shown(self, shown: bool) -> None:
        """A refusal page keeps only its back button (the primary is hidden, not disabled)."""
        self._primary_shown = bool(shown)
        self._primary.setVisible(self._primary_shown)

    def set_primary_enabled(self, enabled: bool, tooltip: str = "") -> None:
        self._primary.setEnabled(bool(enabled))
        self._primary.setToolTip(tooltip)

    def set_blocked(self, reason: str | None) -> None:
        self._blocked = reason or None
        self.refresh_buttons()

    def set_busy(self, busy: bool) -> None:
        self._busy = bool(busy)
        self._set_inputs_enabled(not self._busy)
        self.refresh_buttons()

    def _set_inputs_enabled(self, enabled: bool) -> None:
        """A page with inputs (the web address, the tick) disables them while its job runs."""

    def _own_primary_rule(self) -> str | None:
        """The reason the page's own rules keep the primary disabled (the missing tick), or None."""
        return None

    def primary_accepts_ctrl_return(self) -> bool:
        """False on the Remove page: Ctrl+Return never confirms a deletion (D-21)."""
        return True

    def refresh_buttons(self) -> None:
        reason = self._own_primary_rule()
        if self._busy:
            self.set_primary_enabled(False, "")
        elif self._blocked:
            self.set_primary_enabled(False, self._blocked)
        elif reason:
            self.set_primary_enabled(False, reason)
        else:
            self.set_primary_enabled(True, "")
        self._back.setEnabled(not self._busy)

    # -- sections --

    def _clear_body(self) -> None:
        clear_layout(self._body)

    def _add(self, widget: QWidget) -> QWidget:
        self._body.addWidget(widget)
        return widget

    def _data_grid(self) -> DataGrid:
        """A new block of data rows at the end of the page's data (one per run of consecutive rows)."""
        return self._add(DataGrid())

    def focus_first(self) -> None:
        """Focus the page's first input: the field, else the tick, else the primary when enabled, else back."""
        target = self._first_input()
        if target is not None and target.isEnabled() and target.isVisibleTo(self):
            target.setFocus()
        elif self._primary.isEnabled() and self._primary.isVisibleTo(self):
            self._primary.setFocus()
        else:
            self._back.setFocus()

    def _first_input(self) -> QWidget | None:
        return None


def _issue_text(issue) -> str:
    return issue.text if isinstance(issue, Issue) else str(issue)


def _kicad_open(template: str, names) -> tuple[str, str]:
    """The git flows' KiCad-open line as a warning of the message area (D-14: a warning, never a refusal)."""
    return template.format(names=", ".join(names)), "warning"


def _package_messages(staged) -> list[tuple[str, str]]:
    """The message of a checked package: its warnings (not the left-out files, a row of their own), then the ready line."""
    lines = [(issue.text, "warning") for issue in staged.warnings if issue.code != ZIP_IGNORED_CODE]
    return [*lines, (PACKAGE_READY_TEXT, "success")]


def _left_out_text(names) -> str:
    names = list(names)
    shown = ", ".join(names[:LEFT_OUT_SHOWN])
    if len(names) > LEFT_OUT_SHOWN:
        shown += " " + MORE_TEXT.format(n=len(names) - LEFT_OUT_SHOWN)
    return LEFT_OUT_TEXT.format(names=shown)


def _left_out_row(grid: DataGrid, staged) -> None:
    """The Left out row: the package's top-level files KiCad does not read, as a plain muted line (finding 11)."""
    left_out = getattr(staged, "left_out", ())
    if left_out:
        label = plain_label(_left_out_text(left_out), wrap=True)
        muted(label)
        grid.add_row(LEFT_OUT_LABEL, label)


# ── Add by URL ──────────────────────────────────────────────────────────────────────────────────────────

class AddByUrlPage(ReviewPage):
    """`Add a library from GitHub`: the Web address field, Check Repository and the refusal rows under the field."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_heading(URL_HEADING)
        self.set_primary(CHECK_REPOSITORY_TEXT)
        body = plain_label(URL_BODY, wrap=True)
        muted(body)
        self._add(body)
        self._field = QLineEdit()
        self._field.setPlaceholderText(URL_PLACEHOLDER)
        self._field.setAccessibleName(URL_LABEL)
        self._field.setMinimumHeight(CONTROL_HEIGHT)
        self._field.textChanged.connect(self._on_text)
        self._field.returnPressed.connect(self._on_return)
        self._data_grid().add_row(URL_LABEL, self._field)
        self._checking = False
        self.refresh_buttons()

    def address(self) -> str:
        """The typed address without the spaces around it; '' when blank."""
        return self._field.text().strip()

    def field(self) -> QLineEdit:
        return self._field

    def reset(self) -> None:
        """A fresh page: an empty field and no refusal row."""
        self._field.clear()
        self.show_refusals([])
        self.set_checking(False)

    def show_refusals(self, issues) -> None:
        """One ✖ line in the message area for each issue (an Issue or a plain text); the field stays editable."""
        self.show_message([(_issue_text(issue), "error") for issue in issues])

    def refusal_texts(self) -> list[str]:
        return self.message_area().lines()

    def set_checking(self, on: bool) -> None:
        """While the check runs the field and Check Repository are disabled (the job strip shows the step)."""
        self._checking = bool(on)
        self.set_busy(self._checking)

    def _set_inputs_enabled(self, enabled: bool) -> None:
        self._field.setEnabled(enabled)

    def _own_primary_rule(self) -> str | None:
        return None if self.address() else URL_EMPTY_TIP

    def _on_text(self, _text: str) -> None:
        self.refresh_buttons()

    def _on_return(self) -> None:
        if self._primary.isEnabled():
            self.primary_pressed.emit()

    def _first_input(self) -> QWidget | None:
        return self._field


# ── The licence page ────────────────────────────────────────────────────────────────────────────────────

class LicencePage(ReviewPage):
    """The page before anything is downloaded (step 1 of 2).

    It shows the opening line, the repository, the licence with its link, note and tick directly under it, the size,
    the install folder, and the refusals. The primary button shows the size when it is known.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_primary(DOWNLOAD_TEXT)
        self._tick: QCheckBox | None = None
        self._refused = False
        self._reinstall = False

    def show_plan(self, plan, *, reinstall: bool = False, acknowledged_on: str = "", name: str | None = None,
                  address: str | None = None) -> None:
        """Fill the page from an ops.AddPlan. name and address override the plan's (an Add by URL shows owner/repo and the cleaned address)."""
        self._clear_body()
        self._tick = None
        self._reinstall = bool(reinstall)
        source = plan.source
        shown_name = name or plan.name
        self.set_heading((REINSTALL_HEADING if reinstall else ADD_HEADING).format(name=shown_name))
        self.set_primary(download_text(plan.size_mb))
        body = plain_label(LICENCE_BODY_REINSTALL if reinstall else LICENCE_BODY, wrap=True)
        muted(body)
        self._add(body)

        repository = address or source.url.removesuffix(".git").rstrip("/")
        grid = self._data_grid()  # every fact of the page is one compact grid (owner layout 2026-11-30)
        link = LinkLabel()
        mono(link)
        link.set_url(repository)
        grid.add_row(REPOSITORY_LABEL, link)
        if reinstall:
            branch = plain_label(source.branch)
            mono(branch)
            grid.add_row(BRANCH_LABEL, branch)
        licence = plain_label(licence_display(source), wrap=True)
        grid.add_row(LICENCE_LABEL, licence)

        # The licence link, the note and the tick sit together right under the Licence row, so the tick is under the link
        licence_link = LinkLabel()
        licence_link.setObjectName("licenceLink")
        if source.licence_url:
            link_text, link_target = LICENCE_LINK_TEXT, source.licence_url
        else:  # an Add by URL, or a library with no licence page of its own
            link_text, link_target = LICENCE_LINK_FALLBACK_TEXT, repository
        licence_link.set_url(link_target, link_text)
        licence_link.setAccessibleName(link_text)
        grid.add_under(licence_link)

        cls = plan.licence
        note = {
            LicenceClass.SHARE_ALIKE: SHARE_ALIKE_NOTE,
            LicenceClass.PROPRIETARY: PROPRIETARY_NOTE,
            LicenceClass.NOT_STATED: NOT_STATED_NOTE,
            LicenceClass.OTHER: OTHER_NOTE,
            LicenceClass.UNKNOWN: UNREADABLE_NOTE,
        }.get(cls)
        if note:
            grid.add_under(status_line(WARNING_GLYPH, note, theme.AMBER))

        confirmed = reinstall and plan.acknowledged
        if confirmed:
            date = acknowledged_on or plan.acknowledged_on
            grid.add_under(plain_label(CONFIRMED_ON_TEXT.format(date=date) if date else CONFIRMED_TEXT, wrap=True))
        elif cls in (LicenceClass.SHARE_ALIKE, LicenceClass.PROPRIETARY):
            self._tick = QCheckBox(TICK_TEXT)
            self._tick.setAccessibleName(TICK_TEXT)
            self._tick.toggled.connect(lambda _on: self.refresh_buttons())
            grid.add_under(self._tick)

        grid.add_row(SIZE_LABEL, plain_label(size_phrase(plan.size_mb)))
        where = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
        mono(where)
        where.set_full_text(plan.folder.as_posix())
        grid.add_row(INSTALLED_IN_LABEL, where)

        messages = [(issue.text, "error") for issue in plan.refusals]
        if plan.kicad_open:
            messages.append(_kicad_open(KICAD_OPEN_TEXT, plan.kicad_open))
        self.show_message(messages)
        self._refused = bool(plan.refusals)
        self.set_primary_shown(not self._refused)  # a refusal leaves only Back to List
        self.refresh_buttons()

    def show_package_plan(
        self, plan, *, name: str, licence_label: str, licence_class, page_url: str = "", reinstall: bool = False
    ) -> None:
        """Fill the page from a pcm_ops.InstallPlan: a library of KiCad's add-on list, added the KiCad way (D-38, D-47).

        licence_label is KiCad's licence as the row names it and licence_class its class (the tick for share-alike
        and proprietary licences); page_url is the library's own page from KiCad's list ('' leaves the Repository row
        and the licence link out). The install folder is KiCad's add-on folder. A refusal leaves Back to List only.
        """
        self._clear_body()
        self._tick = None
        self._reinstall = bool(reinstall)
        self.set_heading((REINSTALL_HEADING if reinstall else ADD_HEADING).format(name=name))
        self.set_primary(download_text(_whole_mb(plan.download_size)))
        body = plain_label(LICENCE_BODY_REINSTALL if reinstall else LICENCE_BODY, wrap=True)
        muted(body)
        self._add(body)

        grid = self._data_grid()
        if page_url:
            link = LinkLabel()
            mono(link)
            link.set_url(page_url)
            grid.add_row(REPOSITORY_LABEL, link)
        grid.add_row(LICENCE_LABEL, plain_label(licence_label, wrap=True))
        if page_url:
            licence_link = LinkLabel()
            licence_link.setObjectName("licenceLink")
            licence_link.set_url(page_url, LICENCE_LINK_FALLBACK_TEXT)
            licence_link.setAccessibleName(LICENCE_LINK_FALLBACK_TEXT)
            grid.add_under(licence_link)
        note = {LicenceClass.SHARE_ALIKE: SHARE_ALIKE_NOTE, LicenceClass.PROPRIETARY: PROPRIETARY_NOTE}.get(licence_class)
        if note:
            grid.add_under(status_line(WARNING_GLYPH, note, theme.AMBER))
            self._tick = QCheckBox(TICK_TEXT)
            self._tick.setAccessibleName(TICK_TEXT)
            self._tick.toggled.connect(lambda _on: self.refresh_buttons())
            grid.add_under(self._tick)

        if plan.version:
            grid.add_row(VERSION_LABEL, plain_label(version_text(plan.version, plan.version_status)))
        grid.add_row(SIZE_LABEL, plain_label(size_phrase(_whole_mb(plan.install_size))))
        if plan.setup is not None:
            where = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
            mono(where)
            where.set_full_text(plan.setup.third_party.as_posix())
            grid.add_row(INSTALLED_IN_LABEL, where)
            folder_note = plain_label(KICAD_FOLDER_NOTE, wrap=True)
            muted(folder_note)
            grid.add_under(folder_note)

        self.show_message([(issue.text, "error") for issue in plan.refusals])
        self._refused = bool(plan.refusals)
        self.set_primary_shown(not self._refused)  # a refusal leaves only Back to List
        self.refresh_buttons()

    def show_refusal(self, issue, *, name: str) -> None:
        """The check of the repository was refused (or failed) before the page could be filled: the reason and Back to List only."""
        self._clear_body()
        self._tick = None
        self._reinstall = False
        self.set_heading(ADD_HEADING.format(name=name))
        self.set_primary(DOWNLOAD_TEXT)
        self.show_message([(_issue_text(issue), "error")])
        self._refused = True
        self.set_primary_shown(False)
        self.refresh_buttons()

    def acknowledged(self) -> bool:
        """True when the tick on this page is ticked (False when it is not shown)."""
        return self._tick is not None and self._tick.isChecked()

    def tick(self) -> QCheckBox | None:
        return self._tick

    def is_refused(self) -> bool:
        return self._refused

    def _set_inputs_enabled(self, enabled: bool) -> None:
        if self._tick is not None:
            self._tick.setEnabled(enabled)

    def _own_primary_rule(self) -> str | None:
        if self._tick is not None and not self._tick.isChecked():
            return TICK_TIP
        return None

    def _first_input(self) -> QWidget | None:
        return self._tick


# ── The Add preview and the refusals after a download ───────────────────────────────────────────────────

class AddPreviewPage(ReviewPage):
    """The Add (and Reinstall) preview after the download, or, in refusal mode, the ✖ row of a refused download."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tick: QCheckBox | None = None
        self._what_rows: list[tuple[str, str]] = []
        self._clashes: CollapsibleList | None = None
        self._licence_box: QPlainTextEdit | None = None
        self._refusal = False

    def show_staged(self, staged, plan, *, root_is_repo: bool, name: str | None = None, licence_confirmed: bool = False) -> None:
        """Fill the preview from an ops.Staged and its AddPlan.

        name overrides the plan's (an Add by URL shows owner/repo); licence_confirmed is True when the tick was
        already given on the licence page (the licence section is then one line).
        """
        self._clear_body()
        self._tick = None
        self._clashes = None
        self._licence_box = None
        self._what_rows = []
        self._refusal = False
        reinstall = bool(plan.reinstall)
        shown_name = name or plan.name
        self.set_heading((REINSTALL_HEADING if reinstall else ADD_HEADING).format(name=shown_name))
        self.set_primary(REINSTALL_LIBRARY_TEXT if reinstall else ADD_LIBRARY_TEXT)
        self.set_back(DISCARD_TEXT, DISCARD_TIP)
        self.set_primary_shown(True)
        report = staged.report
        symbols = len(report.symbol_libs) if report is not None else 0
        footprints = len(report.footprint_libs) if report is not None else 0
        messages = [(DOWNLOADED_TEXT.format(s=symbols, f=footprints), "success")]
        if plan.kicad_open:
            messages.append(_kicad_open(KICAD_OPEN_TEXT, plan.kicad_open))
        self.show_message(messages)

        # What will be added
        collection = plan.folder.parent.parent.as_posix()
        rows = [(plan.folder.as_posix() + "/", FOLDER_ROW_TEXT.format(s=symbols, f=footprints))]
        if not reinstall:
            rows.append((f"{collection}/catalog.json", RECORD_ROW_TEXT))
            if root_is_repo and plan.gitignore in ("append", "create"):
                rows.append((
                    f"{collection}/.gitignore",
                    GITIGNORE_CREATE_TEXT if plan.gitignore == "create" else GITIGNORE_APPEND_TEXT,
                ))
        self._what_rows = rows
        section = QWidget()
        lay = QVBoxLayout(section)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_XS)
        lay.addWidget(plain_label(WHAT_HEADING))
        for path, text in rows:
            line = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
            mono(line)
            line.set_full_text(path)
            lay.addWidget(line)
            detail = plain_label(text, wrap=True)
            muted(detail)
            lay.addWidget(detail)
        self._add(section)

        # Path variables
        variables = staged.vars if staged.vars is not None else dict(plan.source.vars)
        if variables:
            section = QWidget()
            lay = QVBoxLayout(section)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(theme.SP_XS)
            lay.addWidget(plain_label(VARS_HEADING))
            for var in sorted(variables):
                sub = str(variables[var]).strip("/")
                folder = plan.folder.as_posix() + (f"/{sub}" if sub else "")
                row = plain_label(VAR_TEXT.format(var=var, folder=folder), wrap=True)
                row.setAccessibleName(row.text())
                lay.addWidget(row)
            self._add(section)

        # Names in KiCad: only for a library that gets KiCad's add-on names, or one of KiCad's list that keeps its own
        names_text = self._names_text(report, plan.source)
        if names_text:
            section, lay = _section()
            lay.addWidget(plain_label(NAMES_HEADING))
            lay.addWidget(plain_label(names_text, wrap=True))
            self._add(section)

        # Libraries with the same name
        collisions = list(report.collisions) if report is not None else []
        section = QWidget()
        lay = QVBoxLayout(section)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_XS)
        lay.addWidget(plain_label(CLASH_HEADING))
        if not collisions:
            lay.addWidget(status_line(SUCCESS_GLYPH, NO_CLASH_TEXT, theme.SUCCESS))
        else:
            sentence = CLASH_ONE_TEXT if len(collisions) == 1 else CLASH_MANY_TEXT.format(n=len(collisions))
            lay.addWidget(status_line(WARNING_GLYPH, sentence, theme.AMBER))
            self._clashes = CollapsibleList("", CLASH_COLUMNS, collapse=False)
            self._clashes.set_rows([(c.nickname, c.kind, c.clashes_with) for c in collisions])
            lay.addWidget(self._clashes)
            note = plain_label(CLASH_NOTE, wrap=True)
            muted(note)
            lay.addWidget(note)
        self._add(section)

        # Licence
        source = plan.source
        label = licences.licence_label(source.licence_spdx, proprietary=source.proprietary, known=source.licence_known)
        section = QWidget()
        lay = QVBoxLayout(section)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.SP_XS)
        confirmed_before = reinstall and plan.acknowledged
        if plan.licence_text_known or confirmed_before:
            text = LICENCE_LINE_CONFIRMED if (licence_confirmed or confirmed_before) and plan.licence is not LicenceClass.OPEN else LICENCE_LINE
            lay.addWidget(plain_label(text.format(name=label), wrap=True))
        else:
            lay.addWidget(plain_label(LICENCE_HEADING))
            licence_text = report.licence_text if report is not None else None
            if licence_text:
                self._licence_box = QPlainTextEdit()
                self._licence_box.setReadOnly(True)
                self._licence_box.setPlainText(licence_text)
                self._licence_box.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
                self._licence_box.setAccessibleName("Licence file")
                mono(self._licence_box)
                metrics = self._licence_box.fontMetrics()
                self._licence_box.setFixedHeight(
                    LICENCE_BOX_LINES * metrics.lineSpacing() + 2 * self._licence_box.frameWidth() + 2 * theme.SP_SM
                )
                lay.addWidget(self._licence_box)
            else:
                lay.addWidget(status_line(WARNING_GLYPH, NO_LICENCE_FILE_TEXT, theme.AMBER))
            self._tick = QCheckBox(TICK_TEXT)
            self._tick.setAccessibleName(TICK_TEXT)
            self._tick.toggled.connect(lambda _on: self.refresh_buttons())
            lay.addWidget(self._tick)
        self._add(section)
        self.refresh_buttons()

    @staticmethod
    def _names_text(report, source) -> str:
        """The Names in KiCad sentence, or '' when the library keeps its own names and does not come from KiCad's list (D-33, D-34)."""
        if report is None:
            return ""
        if report.nickname_prefix == manifest.PCM_PREFIX:
            template = NAMES_ADDON_TEXT
        elif source.addon_id:
            template = NAMES_OWN_TEXT
        else:
            return ""
        example = (report.footprint_libs or report.symbol_libs or ("",))[0]
        return template.format(example=example) if example else ""

    def show_refusal(self, issue, *, can_retry: bool, heading: str = "") -> None:
        """A download that was refused or failed: the ✖ row, the line saying nothing was added, Back to List (and Try Again)."""
        self._clear_body()
        self._tick = None
        self._clashes = None
        self._licence_box = None
        self._what_rows = []
        self._refusal = True
        if heading:
            self.set_heading(heading)
        self.show_message([(_issue_text(issue), "error"), (NOTHING_ADDED_TEXT, "info")])
        self.set_back(BACK_TEXT)
        self.set_primary(TRY_AGAIN_TEXT)
        self.set_primary_shown(can_retry)
        self.refresh_buttons()

    def show_notice(self, text: str) -> None:
        """An Add that failed after the download (which is still waiting): one ✖ line replaces the page's message."""
        self.show_message([(text, "error")])

    def acknowledged(self) -> bool:
        """True when the tick on the preview is ticked (False when it is not shown)."""
        return self._tick is not None and self._tick.isChecked()

    def tick(self) -> QCheckBox | None:
        return self._tick

    def clash_list(self) -> CollapsibleList | None:
        return self._clashes

    def what_rows(self) -> list[tuple[str, str]]:
        """The (path, description) rows of What will be added."""
        return list(self._what_rows)

    def licence_box(self) -> QPlainTextEdit | None:
        return self._licence_box

    def is_refusal(self) -> bool:
        return self._refusal

    def _set_inputs_enabled(self, enabled: bool) -> None:
        if self._tick is not None:
            self._tick.setEnabled(enabled)

    def _own_primary_rule(self) -> str | None:
        if self._tick is not None and not self._tick.isChecked():
            return TICK_TIP
        return None

    def _first_input(self) -> QWidget | None:
        return self._tick


# ── The package preview (a library of KiCad's add-on list, added the KiCad way) ─────────────────────────

class PackagePreviewPage(ReviewPage):
    """The preview after a library of KiCad's list was downloaded and checked (D-39, D-43, D-46, CAT-08).

    It says what lands in KiCad's add-on folder and in KiCad's record of installed add-ons, the version, the names
    KiCad gives the libraries (and those its lists already use), the libraries with the same name as one you
    already have (listed, never renamed, never blocking), the licence and the line to keep KiCad closed. Buttons:
    Discard Download and Add Library (Reinstall Library for a Reinstall). A refused or failed download is shown by
    AddPreviewPage.show_refusal, like the git Add's.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._what_rows: list[tuple[str, str]] = []
        self._clashes: CollapsibleList | None = None

    def show_package(self, staged, *, name: str, reinstall: bool = False, licence_label: str) -> None:
        """Fill the preview from a pcm_ops.Staged as the owner's mockup (finding 11); licence_label names the licence.

        A muted first line (version, licence, size); What will be added as a what | where table; Names in KiCad,
        Same names and Left out as one grid of rows; the message area says the download was checked and to keep
        KiCad closed.
        """
        self._clear_body()
        self._clashes = None
        self._what_rows = []
        plan = staged.plan
        self.set_heading((REINSTALL_HEADING if reinstall else ADD_HEADING).format(name=name))
        self.set_primary(REINSTALL_LIBRARY_TEXT if reinstall else ADD_LIBRARY_TEXT)
        self.set_back(DISCARD_TEXT, DISCARD_TIP)
        self.set_primary_shown(True)
        summary = plain_label(
            SUMMARY_TEXT.format(
                version=version_text(plan.version, plan.version_status), licence=licence_label,
                size=size_phrase(_whole_mb(plan.install_size)),
            ),
            wrap=True,
        )
        muted(summary)
        self._add(summary)

        # What will be added: one folder per kind the package has, then KiCad's record of installed add-ons
        third = plan.setup.third_party
        whats = {
            "symbols": kind_count(len(staged.symbol_names), "symbol"),
            "footprints": kind_count(len(staged.footprint_names), "footprint"),
            "3dmodels": FOLDER_MODELS_TEXT,
            "resources": WHAT_ICON_TEXT,
        }
        rows = [((third / kind / plan.folder_id).as_posix() + "/", whats.get(kind, kind)) for kind in staged.kinds]
        record = (plan.setup.config_dir / kicad_pcm.INSTALLED_FILE).as_posix()
        rows.append((record, WHAT_RECORD_TEXT))
        self._what_rows = rows
        section, lay = _section()
        lay.addWidget(plain_label(WHAT_HEADING))
        table = QWidget()
        grid = QGridLayout(table)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(theme.SP_MD)
        grid.setVerticalSpacing(ROW_SPACING)
        grid.setColumnStretch(1, 1)
        for index, (path, what) in enumerate(rows):
            what_label = plain_label(what)
            if path == record:
                what_label.setToolTip(KICAD_RECORD_TEXT.format(name=name, version=plan.version))
            where = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
            mono(where)
            where.set_full_text(path)
            grid.addWidget(what_label, index, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(where, index, 1)
        lay.addWidget(table)
        self._add(section)

        rows_grid = self._data_grid()
        # Names in KiCad: lib_prefix + stem, added by KiCad itself when its setting says so (D-39, D-46)
        names = staged.names
        if names is not None:
            every = sorted(set(names.symbols) | set(names.footprints), key=lambda n: (n.casefold(), n))
            shown = ", ".join(every[:NAMES_SHOWN])
            if len(every) > NAMES_SHOWN:
                shown += " " + MORE_TEXT.format(n=len(every) - NAMES_SHOWN)
            example = (names.footprints or names.symbols or ("",))[0]
            value = plain_label(shown, wrap=True)
            value.setToolTip(NAMES_KICAD_TEXT.format(example=example))
            rows_grid.add_row(NAMES_HEADING, value)
            if not names.auto_add:
                rows_grid.add_under(status_line(WARNING_GLYPH, NAMES_KICAD_OFF_TEXT, theme.AMBER))
            elif names.taken:
                taken = NAMES_TAKEN_TEXT.format(n=len(names.taken), names=", ".join(names.taken))
                rows_grid.add_under(status_line(WARNING_GLYPH, taken, theme.AMBER))

        # Same names (CAT-08, D-20): listed, never renamed, Add Library not blocked
        collisions = list(names.collisions) if names is not None else []
        if not collisions:
            rows_grid.add_row(SAME_NAMES_LABEL, status_line(SUCCESS_GLYPH, SAME_NAMES_NONE_TEXT, theme.SUCCESS))
        else:
            box, lay = _section()
            sentence = CLASH_ONE_TEXT if len(collisions) == 1 else CLASH_MANY_TEXT.format(n=len(collisions))
            lay.addWidget(status_line(WARNING_GLYPH, sentence, theme.AMBER))
            self._clashes = CollapsibleList("", CLASH_COLUMNS, collapse=False)
            self._clashes.set_rows([(c.nickname, c.kind, c.clashes_with) for c in collisions])
            lay.addWidget(self._clashes)
            note = plain_label(KICAD_CLASH_NOTE, wrap=True)
            muted(note)
            lay.addWidget(note)
            rows_grid.add_row(SAME_NAMES_LABEL, box)

        _left_out_row(rows_grid, staged)  # a plain muted row, never an amber warning (finding 11)
        self.show_message(_package_messages(staged))
        self.refresh_buttons()

    def show_notice(self, text: str) -> None:
        """Add Library was refused or failed (the download still waits): one ✖ line replaces the page's message."""
        self.show_message([(text, "error")])

    def notice_text(self) -> str:
        """The ✖ line of the message area, or ''."""
        return next((line for line in self.message_area().lines() if line.startswith(ERROR_GLYPH)), "")

    def clash_list(self) -> CollapsibleList | None:
        return self._clashes

    def what_rows(self) -> list[tuple[str, str]]:
        """The (path, description) rows of What will be added."""
        return list(self._what_rows)

    def is_refusal(self) -> bool:
        return False


# ── The Update preview ──────────────────────────────────────────────────────────────────────────────────

def _section() -> tuple[QWidget, QVBoxLayout]:
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(theme.SP_XS)
    return box, lay


class UpdatePreviewPage(ReviewPage):
    """`Update {name}`: the version change, the files changed and the libraries added and removed; also its refusals.

    Variants: show_plan (the preview), show_current (already up to date), show_dirty (changed files block the
    update, D-07) and show_refusal (any other refusal or failure). Only the preview keeps a primary button.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._added: CollapsibleList | None = None
        self._removed: CollapsibleList | None = None
        self._dirty: CollapsibleList | None = None

    def _begin(self, heading: str) -> None:
        self._clear_body()
        self.clear_message()
        self._added = self._removed = self._dirty = None
        self.set_heading(heading)
        self.set_back(BACK_TEXT)
        self.set_primary(UPDATE_LIBRARY_TEXT)
        self.set_primary_shown(False)

    def show_plan(self, plan, *, name: str | None = None) -> None:
        """Fill the preview from an ops.UpdatePlan that has no refusal and is not current (name overrides the plan's)."""
        self._begin(UPDATE_HEADING.format(name=name or plan.name))
        self.set_back(KEEP_VERSION_TEXT, KEEP_VERSION_TIP)
        self.set_primary_shown(True)
        version = plain_label(f"{plan.old[:SHORT_ID]}  ->  {plan.new[:SHORT_ID]}")
        mono(version)
        grid = self._data_grid()
        grid.add_row(VERSION_LABEL, version)
        grid.add_row(FILES_LABEL, plain_label(FILES_TEXT.format(n=plan.files_changed)))
        self._added = self._name_section(ADDED_TITLE, plan.added, removed=False)
        self._removed = self._name_section(REMOVED_TITLE, plan.removed, removed=True)
        if plan.kicad_open:
            self.show_message([_kicad_open(KICAD_OPEN_UPDATED_TEXT, plan.kicad_open)])
        self.refresh_buttons()

    def show_package_plan(self, plan, staged, *, name: str | None = None) -> None:
        """The preview of an update of a library of KiCad's list (D-40, D-49): the new version is downloaded and checked.

        plan is a pcm_ops.UpdatePlan without refusals, staged the pcm_ops.Staged new version. The Version row shows
        KiCad's versions (not commits); the added and removed libraries carry KiCad's names (lib_prefix + stem).
        There is no Files changed row: KiCad replaces the package's folders whole. Nothing in KiCad's folders or
        record has changed yet.
        """
        self._begin(UPDATE_HEADING.format(name=name or plan.name))
        self.set_back(KEEP_VERSION_TEXT, KEEP_VERSION_TIP)
        self.set_primary_shown(True)
        old = plan.installed.version if plan.installed is not None else ""
        version = plain_label(f"{old}  ->  {version_text(plan.install.version, plan.install.version_status)}")
        mono(version)
        grid = self._data_grid()
        grid.add_row(VERSION_LABEL, version)
        _left_out_row(grid, staged)
        changes = pcm_ops.update_changes(plan, staged)  # KiCad's names, one per name across both kinds
        self._added = self._name_section(ADDED_TITLE, changes.added, removed=False)
        self._removed = self._name_section(REMOVED_TITLE, changes.removed, removed=True)
        self.show_message(_package_messages(staged))
        self.refresh_buttons()

    def _name_section(self, title: str, names, *, removed: bool) -> CollapsibleList | None:
        """A list of library names (collapsed above 3, at most 6 rows tall); `None` under a `(0)` heading when there are none."""
        box, lay = _section()
        listing = None
        if names:
            listing = CollapsibleList(title)
            listing.set_rows([(f"{WARNING_GLYPH}{n}" if removed else n,) for n in names], token=theme.AMBER if removed else None)
            lay.addWidget(listing)
            if removed:
                note = plain_label(REMOVED_NOTE, wrap=True)
                muted(note)
                lay.addWidget(note)
        else:
            lay.addWidget(plain_label(f"{title} (0)"))
            none = plain_label(NONE_TEXT)
            muted(none)
            lay.addWidget(none)
        self._add(box)
        return listing

    def show_current(self, name: str) -> None:
        """The fetched version is the one installed: `✓ {name} is already up to date.` and Back to List."""
        self._begin(UPDATE_HEADING.format(name=name))
        self.show_message([(UP_TO_DATE_TEXT.format(name=name), "success")])
        self.refresh_buttons()

    def show_dirty(self, plan, *, name: str | None = None) -> None:
        """Changed files block the update: the refusal, then the changed files in Mono (8 rows, then `and {n} more`)."""
        self._begin(UPDATE_HEADING.format(name=name or plan.name))
        if plan.refusal is not None:
            self.show_message([(plan.refusal.text, "error")])
        files = list(plan.dirty)
        if files:
            self._dirty = CollapsibleList("", collapse=False)
            mono(self._dirty.tree())
            self._dirty.set_rows([(path,) for path in files[:DIRTY_MAX_ROWS]])
            self._add(self._dirty)
            if len(files) > DIRTY_MAX_ROWS:
                more = plain_label(MORE_TEXT.format(n=len(files) - DIRTY_MAX_ROWS))
                muted(more)
                self._add(more)
        self.refresh_buttons()

    def show_refusal(self, issue, *, heading: str = "") -> None:
        """Any other refusal or failure (GitHub unreachable, Git LFS in the new version, a missing folder): ✖ row, Back to List."""
        self._begin(heading or self.heading_text())
        self.show_message([(_issue_text(issue), "error")])
        self.refresh_buttons()

    def show_notice(self, text: str) -> None:
        """An update that failed after the preview (which stays open): one ✖ line replaces the page's message."""
        self.show_message([(text, "error")])

    def notice_text(self) -> str:
        """The ✖ line of the message area, or ''."""
        return next((line for line in self.message_area().lines() if line.startswith(ERROR_GLYPH)), "")

    def added_list(self) -> CollapsibleList | None:
        return self._added

    def removed_list(self) -> CollapsibleList | None:
        return self._removed

    def dirty_list(self) -> CollapsibleList | None:
        return self._dirty


# ── The Remove confirmation ─────────────────────────────────────────────────────────────────────────────

class RemovePage(ReviewPage):
    """`Remove {name}?`: what the delete takes with it, Keep Library (the default and the Esc button) and Remove Library.

    Remove Library is the destructive button: ERROR fill, never the default button, never on Ctrl+Return, and it
    never takes the first focus (D-21). There is no accent button on this page.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._primary.setStyleSheet(destructive_button_qss())
        self.set_primary(REMOVE_LIBRARY_TEXT)
        self._line = ""
        self._folder: ElidedLabel | None = None
        self._leave: CollapsibleList | None = None
        self._make_back_default(True)

    def _make_back_default(self, on: bool) -> None:
        self._back.setAutoDefault(on)
        self._back.setDefault(on)

    def primary_accepts_ctrl_return(self) -> bool:
        return False

    def show_plan(self, plan, *, name: str | None = None) -> None:
        """Fill the confirmation from an ops.RemovePlan (name overrides the plan's: an address-added library shows owner/repo)."""
        self._clear_body()
        self._folder = self._leave = None
        shown_name = name or plan.name
        self.set_heading(REMOVE_HEADING.format(name=shown_name))
        self.set_back(KEEP_LIBRARY_TEXT)
        self.set_primary(REMOVE_LIBRARY_TEXT)
        self.set_primary_shown(True)
        self._make_back_default(True)
        folder = plan.folder.as_posix()
        if plan.exists:
            size = status.size_text(math.ceil(plan.size_bytes / 1_000_000))
            tail = (REMOVE_TAIL_LISTED if plan.listed else REMOVE_TAIL_UNLISTED).format(size=size, name=shown_name)
            self._line = f"{REMOVE_LEAD_TEXT} {folder} {tail}"
            box, lay = _section()
            box.setObjectName("removeLine")
            box.setAccessibleName(self._line)
            lay.addWidget(plain_label(REMOVE_LEAD_TEXT, wrap=True))
            self._folder = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
            mono(self._folder)
            self._folder.set_full_text(folder)
            lay.addWidget(self._folder)
            lay.addWidget(plain_label(tail, wrap=True))
            self._add(box)
        else:
            self._line = REMOVE_GONE_TEXT
            self._add(plain_label(REMOVE_GONE_TEXT, wrap=True))
        if plan.symbol_nicknames or plan.footprint_nicknames:
            box, lay = _section()
            self._leave = CollapsibleList(
                f"{LEAVE_TITLE}: {leave_counts(len(plan.symbol_nicknames), len(plan.footprint_nicknames))}",
                (LEAVE_LIBRARY_COLUMN, LEAVE_KIND_COLUMN),
                counted=False,
            )
            rows = [(name, KIND_SYMBOL_TEXT) for name in plan.symbol_nicknames]
            rows += [(name, KIND_FOOTPRINT_TEXT) for name in plan.footprint_nicknames]
            self._leave.set_rows(sorted(rows, key=lambda row: (row[0].casefold(), row[0], row[1])))
            lay.addWidget(self._leave)
            note = plain_label(LEAVE_NOTE, wrap=True)
            muted(note)
            lay.addWidget(note)
            self._add(box)
        if plan.vars:
            box, lay = _section()
            lay.addWidget(plain_label(VARS_USED_HEADING))
            for var in plan.vars:
                label = plain_label(var)
                mono(label)
                lay.addWidget(label)
            note = plain_label(VARS_STAY_NOTE, wrap=True)
            muted(note)
            lay.addWidget(note)
            self._add(box)
        self.show_message([_kicad_open(KICAD_OPEN_REMOVED_TEXT, plan.kicad_open)] if plan.kicad_open else [])
        self.refresh_buttons()

    def show_package_plan(self, plan, *, name: str | None = None) -> None:
        """Fill the confirmation from a pcm_ops.RemovePlan: a library installed the KiCad way (D-39, D-43, D-46).

        The page names the package's folders in KiCad's add-on folder and their size, the libraries that leave
        KiCad (Kind column, the count in the number's form) and what KiCad does with their rows (lib_auto_remove).
        A plan with a refusal (KiCad open, another repository, a link) shows it with Back to List only.
        """
        self._clear_body()
        self._folder = self._leave = None
        shown_name = name or plan.name
        self.set_heading(REMOVE_HEADING.format(name=shown_name))
        self.set_back(KEEP_LIBRARY_TEXT)
        self.set_primary(REMOVE_LIBRARY_TEXT)
        self._make_back_default(True)
        if plan.refusals:
            self.show_refusal(plan.refusals[0])
            return
        self.set_primary_shown(True)
        if plan.folders:
            size = status.size_text(math.ceil(plan.size_bytes / 1_000_000))
            self._line = KICAD_REMOVE_LEAD_TEXT.format(name=shown_name, size=size)
            box, lay = _section()
            box.setObjectName("removeLine")
            box.setAccessibleName(self._line)
            lay.addWidget(plain_label(self._line, wrap=True))
            for folder in plan.folders:
                line = ElidedLabel("", mode=Qt.TextElideMode.ElideMiddle, full_tooltip=True)
                mono(line)
                line.set_full_text(Path(folder).as_posix())
                lay.addWidget(line)
            self._add(box)
        else:
            self._line = KICAD_REMOVE_GONE_TEXT.format(name=shown_name)
            self._add(plain_label(self._line, wrap=True))
        if plan.symbol_names or plan.footprint_names:
            box, lay = _section()
            self._leave = CollapsibleList(
                f"{LEAVE_KICAD_TITLE}: {leave_counts(len(plan.symbol_names), len(plan.footprint_names))}",
                (LEAVE_LIBRARY_COLUMN, LEAVE_KIND_COLUMN),
                counted=False,
            )
            rows = [(lib, KIND_SYMBOL_TEXT) for lib in plan.symbol_names]
            rows += [(lib, KIND_FOOTPRINT_TEXT) for lib in plan.footprint_names]
            self._leave.set_rows(sorted(rows, key=lambda row: (row[0].casefold(), row[0], row[1])))
            lay.addWidget(self._leave)
            note = plain_label(KICAD_LEAVE_AUTO_TEXT if plan.auto_remove else KICAD_LEAVE_MANUAL_TEXT, wrap=True)
            muted(note)
            lay.addWidget(note)
            self._add(box)
        self.show_message([(KICAD_CLOSED_TEXT, "warning")])
        self.refresh_buttons()

    def show_refusal(self, issue) -> None:
        """A delete that failed: the ✖ row (the catalog entry was kept) and Back to List."""
        self._clear_body()
        self._folder = self._leave = None
        self._line = ""
        self.show_message([(_issue_text(issue), "error")])
        self.set_back(BACK_TEXT)
        self.set_primary_shown(False)
        self.refresh_buttons()

    def line_text(self) -> str:
        """The first sentence of the page as one text (`This deletes the folder ...` or the entry-only line)."""
        return self._line

    def folder_label(self) -> ElidedLabel | None:
        return self._folder

    def nickname_list(self) -> CollapsibleList | None:
        return self._leave

    def focus_first(self) -> None:
        """Focus never lands on Remove Library: Keep Library takes it."""
        self._back.setFocus()
