import html
import re
from dataclasses import dataclass

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QSplitter, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout,
)
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QPalette

from ..settings import load_help_topic, save_help_topic
from .import_dialog import (
    ADD_MODEL_TEXT, CHANGE_PACKAGE_TEXT, FINISHING_TEXT, HELP_ACTION_TEXT, OFFICIAL_FOOTPRINT_TEXT,
    REMOVE_MODEL_TEXT, VENDOR_FOOTPRINT_TEXT, fit_window,
)
from .migration_dialog import (
    BROWSE_TEXT, CHOOSER_TEXT, DESTINATION_LABEL, FILES_TAB_TEXT, GENERATE_TEXT, GUESS_MARK, LEFTOVERS_TEXT,
    MOVE_FOOTPRINT_TEXT, OPEN_MAP_TEXT, RUN_TEXT, SUGGESTED_MARK,
)
from .pic_browser import PictureBrowser
from .theme import (
    ACCENT, AMBER, AMBER_TINT, BORDER, DISPLAY_PT, HEADING_PT, LINK, MONO_FAMILY, MONO_PT,
    SP_MD, SP_SM, SP_XS, SURFACE, SURFACE_BASE, SURFACE_HEADER,
)

# Every colour, size and gap comes from theme.py (UI-01); the body takes the application font and palette
CSS = "\n".join([
    f'body {{ font-family: "Segoe UI", Arial, sans-serif; margin: {SP_MD}px {SP_MD}px {SP_MD}px {SP_MD}px; '
    "line-height: 1.55; }",
    f"h2 {{ color: {LINK}; border-bottom: 2px solid {ACCENT}; padding-bottom: {SP_XS}px; "
    f"margin-top: {SP_SM}px; font-size: {DISPLAY_PT}pt; }}",
    f"h3 {{ margin-top: {SP_MD}px; font-size: {HEADING_PT}pt; }}",
    f"code {{ background: {SURFACE_HEADER}; padding: 0px {SP_XS}px; font-family: {MONO_FAMILY}; "
    f"font-size: {MONO_PT}pt; }}",
    f"pre {{ background: {SURFACE}; border-left: 3px solid {ACCENT}; padding: {SP_SM}px {SP_MD}px; "
    f"font-family: {MONO_FAMILY}; font-size: {MONO_PT}pt; }}",
    f"ul, ol {{ margin-left: {SP_SM}px; }}",
    f"li {{ margin-bottom: {SP_XS}px; }}",
    f"table {{ border-collapse: collapse; margin: {SP_SM}px 0px; }}",
    f"th, td {{ border: 1px solid {BORDER}; padding: {SP_XS}px {SP_SM}px; text-align: left; }}",
    f"th {{ background: {SURFACE_HEADER}; }}",
    f"a {{ color: {ACCENT}; }}",
    f".hint {{ background: {AMBER_TINT}; border-left: 3px solid {AMBER}; padding: {SP_SM}px {SP_MD}px; "
    f"margin: {SP_SM}px 0px; }}",
])


# In the Windows 11 style a selected row (a faint fill and a thin bar at the far left) looks like a row under the
# mouse. The row painter only paints inside the row's cell, so the expand arrows and the indentation stay with the
# tree and the style. The menu has no stylesheet, because Qt's stylesheet engine can redraw those.
class _MenuSelectionDelegate(QStyledItemDelegate):
    """Draws the selected menu row in the accent colour with white text, so it cannot be mistaken for a row under the mouse."""

    def paint(self, painter, option, index):
        if not option.state & QStyle.StateFlag.State_Selected:
            super().paint(painter, option, index)
            return
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        painter.fillRect(opt.rect, QColor(ACCENT))
        opt.state &= ~QStyle.StateFlag.State_Selected
        opt.state &= ~QStyle.StateFlag.State_MouseOver
        opt.palette.setColor(QPalette.ColorRole.Text, QColor(SURFACE_BASE))
        opt.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)


def _wrap(body: str) -> str:
    return f"<html><head><style>{CSS}</style></head><body>{body}</body></html>"


def _figure(picture: str, alt: str, width: int, rows: list[tuple[str, ...]]) -> str:
    """A picture of the guide folder (see pic_browser) and the table under it: one row for each numbered circle.

    A row is the control's own label, as the window shows it, and one plain sentence of what it does; a third text is a
    last column (the shortcut of a menu item). The numbers of the table are the numbers of the picture's circles, in the
    same order. `width` is the widest the picture is shown; the browser cuts it down to its pane.
    """
    cells = []
    for number, (name, text, *more) in enumerate(rows, 1):
        extra = f"<td>{more[0]}</td>" if more else ""
        cells.append(
            f'<tr><td width="26" align="center" bgcolor="{ACCENT}">'
            f'<span style="color:{SURFACE_BASE};font-weight:bold">{number}</span></td>'
            f"<td width=\"28%\"><b>{name}</b></td><td>{text}</td>{extra}</tr>"
        )
    return (
        f'<p style="line-height:100%"><img src="{picture}" width="{width}" alt="{html.escape(alt, quote=True)}"></p>'
        f'<table class="callouts" width="100%">{"".join(cells)}</table>'
    )


# ── Help pages ────────────────────────────────────────────────────────

HELP_PAGES: dict[str, str] = {}

HELP_PAGES["overview"] = _wrap(
    "<h2>Overview</h2>"
    "<p>KiCad uses <b>sym-lib-table</b> and <b>fp-lib-table</b> files to locate "
    "symbol and footprint libraries. When you maintain custom parts alongside "
    "third-party libraries (e.g.&nbsp;W&uuml;rth Elektronik), keeping those "
    "tables in sync manually is tedious and error-prone.</p>"
    "<p><b>KiCad Library Manager</b> automates the process:</p>"
    "<ul>"
    "<li>Scans your repository and discovers every library automatically</li>"
    "<li>Cross-references symbol&rarr;footprint links to detect broken references</li>"
    "<li>Checks 3D model paths for common issues</li>"
    "<li>Generates the table files in one click, with automatic backups</li>"
    "<li>Imports vendor parts into <code>Custom</code>, and corrects a part that was imported wrong "
    "(<b>Replace the installed part</b> or <b>Delete Part...</b>)</li>"
    "<li>Commits your changes and saves them on GitHub from the <b>Git</b> menu, without a terminal "
    "(see the Git page)</li>"
    "</ul>"
    "<p>No library paths are hard-coded &mdash; everything is discovered dynamically "
    "from the repository structure.</p>"
    "<h3>Messages</h3>"
    "<p>When an action you started is refused or fails, or is done with something important "
    "to know, a message box over the window you used says so. The log at the bottom keeps "
    "the same line. Checks that run by themselves, such as the scan at the start or the "
    "check for library updates, only write to the log.</p>"
)

HELP_PAGES["installing"] = _wrap(
    "<h2>Installing and Updating</h2>"
    "<p>On Windows the app comes as an installer. The installed app needs no Python and no other "
    "program; <b>Git for Windows</b> is needed only for the library catalog downloads, the <b>Git</b> "
    "menu and the Commit steps (see below).</p>"
    "<h3>Install</h3>"
    "<ol>"
    "<li>Download <code>KiCad-Library-Manager-&lt;version&gt;-setup.exe</code> and its "
    "<code>.sha256</code> file from the releases page: "
    '<a href="https://github.com/sylvanoMTL/kicad-lib-manager/releases">'
    "https://github.com/sylvanoMTL/kicad-lib-manager/releases</a>.</li>"
    "<li>Check the download (next section).</li>"
    "<li>Run the installer. It installs for your Windows account only, needs no administrator "
    "rights, and puts the app in <code>%LOCALAPPDATA%\\Programs\\KiCad Library Manager</code> with "
    "an entry in the Start menu. At the end it asks whether to start the app and whether to add a "
    "desktop shortcut.</li>"
    "</ol>"
    "<h3>Check the download</h3>"
    "<p>Open PowerShell in the folder that holds the download and run:</p>"
    "<pre>Get-FileHash .\\KiCad-Library-Manager-&lt;version&gt;-setup.exe -Algorithm SHA256</pre>"
    "<p>The hash it prints must be exactly the one in the <code>.sha256</code> file. If the two "
    "differ, do not run the installer: download it again.</p>"
    "<h3>Windows warnings</h3>"
    "<p>The installer and the app are not code-signed, so Windows may warn you. Check the hash "
    "first, as above.</p>"
    "<ul>"
    "<li><b>SmartScreen</b> may show &ldquo;Windows protected your PC&rdquo;. Choose "
    "<b>More info</b>, then <b>Run anyway</b>.</li>"
    "<li><b>Smart App Control</b> (Windows 11) blocks unsigned apps and offers no Run anyway. It "
    "has to be off for this app (Windows Security &gt; App &amp; browser control &gt; Smart App "
    "Control), or you run the app from source instead (see Requirements).</li>"
    "</ul>"
    "<h3>Git for Windows</h3>"
    "<p>The library catalog downloads, the <b>Git</b> menu (commits, saving to GitHub, history) and the "
    "Commit steps need Git, from "
    '<a href="https://git-scm.com/download/win">https://git-scm.com/download/win</a>. The '
    "installer says so when Git is missing, and the rest of the app works without it. When the "
    "app starts and finds no usable Git, the log shows one amber line that begins "
    "<b>Git was not found.</b> and names the download page; no message box opens. Install Git, "
    "then start the app again.</p>"
    "<h3>Updating</h3>"
    "<p>When a newer release exists, the log says so once and the Help menu shows "
    "<b>Download Version X.Y.Z...</b>, which opens that release's page in your browser. The Help "
    "item is not there when no newer release is known, and nothing is shown when GitHub cannot be "
    "reached. The app never downloads or installs anything itself: download the new installer, "
    "check it the same way and run it over the old one. It asks you to close the app first (Retry "
    "once it is closed), and it keeps your settings and your desktop shortcut.</p>"
    "<h3>Uninstalling</h3>"
    "<p>Use <b>Settings &gt; Apps &gt; Installed apps</b>. The uninstaller asks, with No as the "
    "default, before it removes your settings, saved scans and backups. It never removes a library "
    "collection or KiCad's own settings.</p>"
)

HELP_PAGES["requirements"] = _wrap(
    "<h2>Requirements</h2>"
    "<p>The installed app needs no Python. For the library catalog downloads and the Commit steps it "
    "needs <b>Git for Windows</b> (see Installing and Updating).</p>"
    "<p><b>From source</b> you need:</p>"
    "<ul>"
    "<li><b>Python 3.14</b> or newer (an older Python stops at start with one line that names the version it needs)</li>"
    "<li><b>PySide6</b> &mdash; install with: <code>pip install -r requirements.txt</code></li>"
    "</ul>"
    '<p class="hint"><b>Tip:</b> Use a virtual environment to keep dependencies '
    "isolated:<br>"
    "<code>py -3.14 -m venv env &amp;&amp; env\\Scripts\\activate &amp;&amp; "
    "pip install -r requirements.txt</code></p>"
)

HELP_PAGES["how_to_run"] = _wrap(
    "<h2>How to Run</h2>"
    "<p>With the installer, start <b>KiCad Library Manager</b> from the Start menu.</p>"
    "<p>From source, run this in the repository root directory:</p>"
    "<pre>python kicad_lib_manager.py</pre>"
    "<p>The main window opens and immediately starts scanning the repository.</p>"
)

HELP_PAGES["library_folder"] = _wrap(
    "<h2>Library Folder</h2>"
    "<p>The app works on one <b>library folder</b>: the folder that holds your "
    "<code>Custom</code> libraries. It is shown in the <b>Library collection</b> box at the "
    "top of the main window, and its name is in the window title.</p>"
    "<h3>Which folder is used at start</h3>"
    "<p>The app takes the first of these that passes the folder check:</p>"
    "<ol>"
    "<li><code>--library-root</code> on the command line</li>"
    "<li>the <code>KICAD_LIBMGR_ROOT</code> environment variable</li>"
    "<li>the folder you chose last time</li>"
    "<li>the folder KiCad names in <code>KICAD_LIB_GITHUB</code></li>"
    "<li>otherwise the setup window opens</li>"
    "</ol>"
    "<p>The box shows a grey line under the folder when it came from <code>--library-root</code> "
    "or <code>KICAD_LIBMGR_ROOT</code> (for this run only; your saved folder is not changed) or "
    "from KiCad's <code>KICAD_LIB_GITHUB</code>. For the folder you chose yourself it says "
    "nothing. Under the KiCad project box a bar holds the green "
    "<b>+ Import Part into Custom...</b> button and <b>Rescan</b> right after it; "
    "<b>Select All</b> and <b>Deselect All</b> sit beside the Symbols heading.</p>"
    "<p>A folder you chose earlier that has since been deleted is skipped, and the log "
    "says which folder is used instead. If <code>--library-root</code> or "
    "<code>KICAD_LIBMGR_ROOT</code> names a folder that cannot be used, the app does not "
    "start; it says why and stops, so it never works on the wrong folder by accident.</p>"
    "<h3>Changing the library folder</h3>"
    "<p>You change the library folder from the <b>Settings</b> menu, in its <b>Library Folder</b> "
    "submenu:</p>"
    "<ul>"
    "<li><b>Settings &rarr; Library Folder &rarr; Open Library Collection...</b> opens a window "
    "with a Folder field and a <b>Browse...</b> button. Rows below it "
    "show whether the folder exists, whether you can write to it and whether it is a "
    "library collection. Only a folder that already holds a collection opens. An empty "
    "folder offers <b>New Library Collection...</b>, and any other folder is refused with "
    "a line that points to New Library Collection... A path of more than 100 characters "
    "gets a warning, because KiCad and git can fail on long Windows paths; the warning "
    "does not block.</li>"
    "<li><b>Settings &rarr; Library Folder &rarr; New Library Collection...</b> creates a new, "
    "empty collection and switches to it (see New Library Collection below).</li>"
    "<li><b>Settings &rarr; Library Folder &rarr; Use KiCad's Folder</b> switches to the folder "
    "KiCad reads. It is greyed out when KiCad names no folder or when you already use it.</li>"
    "<li><b>Settings &rarr; Library Folder &rarr; Recent Library Collections</b> lists up to 10 "
    "folders you used before that still exist, and also a folder the app started on through "
    "<code>--library-root</code> or <code>KICAD_LIBMGR_ROOT</code> (that folder is not saved "
    "as your choice). Pick one to switch to it with no window.</li>"
    "<li><b>Settings &rarr; Library Folder &rarr; Show Library Folder in Explorer</b> opens the "
    "folder. It works while a scan runs.</li>"
    "</ul>"
    "<p>A switch is refused, with a message box, a line in the log and the status bar, while a scan runs, "
    "while the import window or the migration window is open, or while KiCad's settings "
    "are being checked. Nothing is deleted by a switch. Every switch scans the new folder "
    "and starts the selection fresh; each folder keeps its own saved scan. "
    "The KiCad project in the main window stays as it is when you switch the library folder.</p>"
    "<h3>The setup window</h3>"
    "<p>When no folder resolves, a <b>Set Up Your Library Folder</b> window opens before "
    "the main window, with these choices: <b>Use KiCad's Folder</b>, <b>Open Library "
    "Collection...</b> and <b>New Library Collection...</b>; <b>Quit</b>, the close box and "
    "<code>Esc</code> close the app without saving anything, and the window appears again "
    "at the next start.</p>"
    + _figure("first-run.pic", "The setup window, with its buttons numbered", 536, [
        ("Use KiCad's Folder", "Works on the folder KiCad's settings name as its library folder. It is off when KiCad "
         "names none."),
        ("Open Library Collection...", "Opens a folder that already holds a collection."),
        ("New Library Collection...", "Creates a new, empty collection."),
        ("Quit", "Closes the app and saves nothing."),
    ]) +
    "<h3>New Library Collection</h3>"
    "<p><b>New Library Collection...</b> asks for a <b>Parent folder</b> and a <b>Name</b>, shows "
    "what it will create and creates nothing until you click <b>Create Collection</b>. It "
    "makes a folder with a <code>Custom</code> folder inside it: <code>Symbols</code>, "
    "<code>Footprints/Atomic_Footprints.pretty</code>, <code>3DModels</code>, a "
    ".gitignore and a README. <code>Custom</code> is its own git repository on branch main. "
    "Empty folders get a <code>.gitkeep</code> file so git keeps them. Nothing is "
    "committed for you: after your first import and commit, the skeleton files show as "
    "other changes that stay uncommitted until you commit them yourself. Git must be "
    "installed.</p>"
    + _figure("new-collection.pic", "The New Library Collection window, with its controls numbered", 536, [
        ("Parent folder", "The folder the new collection is made in."),
        ("Browse...", "Opens a window to pick the parent folder."),
        ("Name", "The name of the collection, which is the name of its folder."),
        ("Will create", "The folder that will be made. Nothing is created until you click <b>Create Collection</b>."),
        ("Back to Open", "Goes back to the window that opened this one."),
        ("Create Collection", "Creates the collection. It is off while a field has a problem; a line says which."),
    ]) +
    "<h3>KiCad path variables after a switch</h3>"
    "<p>When KiCad's <code>KICAD_LIB_GITHUB</code> names another folder than the library "
    "folder, the Library collection box shows an amber <b>KiCad reads a different folder</b> line. After a "
    "switch, after Generate Tables or Install Part, and after the library catalog adds a library, "
    "when a variable would change, the app shows the <b>Change KiCad path variables?</b> dialog. It holds a "
    "table with a <b>Variable</b>, a <b>Now</b> and an <b>After</b> column, one row for each variable "
    "that would change (<code>KICAD_LIB_GITHUB</code>, <code>CUSTOM_3DMODEL_DIR</code> and the "
    "variable of a catalog library), and it names the KiCad settings file it writes. The question is "
    "separate from Install Part and Generate Tables: they do not need this change, and "
    "your answer does not undo anything they did. <b>Change Variables</b> makes all your KiCad projects use "
    "the libraries in that folder after KiCad restarts. <b>Keep Current Variables</b> is the default and "
    "the answer of <code>Esc</code>; nothing is written without Change Variables. When KiCad's settings "
    "cannot be read, or the library folder is a second working copy of the library, "
    "an offer that comes by itself asks nothing and only the log says so. The question opens over "
    "the window you used. "
    "If you close that window before it shows, it opens over the main window.</p>"
    + _figure("path-vars.pic", "The question about KiCad's path variables, with its controls numbered", 616, [
        ("Variable", "A table of the variables that would change: what each holds <b>Now</b> and what it would hold "
         "<b>After</b>. A variable that is not set reads <i>not set</i>."),
        ("KiCad settings file", "The file the change would be written to."),
        ("Change Variables", "Writes the change. It is never the default."),
        ("Keep Current Variables", "The default: it has the first focus and is the answer of Esc, so nothing is "
         "written without a click on Change Variables."),
    ]) +
    "<p><b>Settings &rarr; KiCad Path Variables...</b> opens the same dialog whenever you want, also when "
    "nothing needs to change: it then shows the table with Now equal to After, the line "
    "<b>KiCad already uses these folders.</b> and a <b>Close</b> button. When KiCad's settings cannot be "
    "read, or the library folder is a second working copy of the library, it says why in a dialog with the same sentence as the "
    "log line. The library catalog's <b>Set Path Variables...</b> button does the same.</p>"
    "<h3>For development and testing</h3>"
    "<p>Run with <code>--library-root &lt;folder&gt;</code> or set "
    "<code>KICAD_LIBMGR_ROOT</code> to work on another folder, for example a scratch "
    "collection, without touching your real one.</p>"
    "<p>To try the app out without touching your real settings, start it with "
    "<code>--scratch-root &lt;folder&gt;</code> (or set <code>KICAD_LIBMGR_SCRATCH_ROOT</code>; the command "
    "line wins). The app then keeps its settings, saved scans and backups, and KiCad's settings, in that separate "
    "folder for a trial, and your real ones are not read or written. The first line of the log says so. The "
    "folder must exist and be writable; otherwise the app does not start and says why.</p>"
)

HELP_PAGES["kicad_detection"] = _wrap(
    "<h2>KiCad Detection</h2>"
    "<p>On startup the tool tries to <b>auto-detect</b> your KiCad installation "
    "to locate the default footprint libraries.</p>"
    "<h3>Why it matters</h3>"
    "<p>Many symbols reference KiCad's built-in footprints "
    "(e.g.&nbsp;<code>Resistor_SMD:R_0402_1005Metric</code>). Without knowing "
    "the install path, those perfectly valid references would show up as "
    "<b>false warnings</b>.</p>"
    "<h3>Auto-detection</h3>"
    "<p>The tool looks in standard locations:</p>"
    "<ul>"
    "<li><b>Windows:</b> <code>C:\\Program Files\\KiCad\\&lt;version&gt;"
    "\\share\\kicad\\footprints</code></li>"
    "<li><b>macOS:</b> <code>/Applications/KiCad/footprints</code></li>"
    "<li><b>Linux:</b> <code>/usr/share/kicad/footprints</code></li>"
    "</ul>"
    "<p>If multiple versions are installed, the latest is selected.</p>"
    "<h3>Manual selection</h3>"
    "<p>If auto-detection fails, a folder picker dialog appears. You can also "
    "change the path later via <b>Settings &rarr; Set KiCad Footprint Path...</b> "
    "(<code>Ctrl+K</code>), which triggers a rescan.</p>"
)

HELP_PAGES["repo_scan"] = _wrap(
    "<h2>Repository Scan</h2>"
    "<p>After KiCad detection, the tool scans the entire repository:</p>"
    "<ol>"
    "<li><b>Footprint libraries</b> &mdash; every <code>.pretty</code> folder</li>"
    "<li><b>Symbol libraries</b> &mdash; every <code>.kicad_sym</code> file; each "
    "symbol's <code>Footprint</code> property is parsed to extract references</li>"
    "<li><b>Cross-reference</b> &mdash; each footprint reference is checked against "
    "both the repository and KiCad defaults. Missing links become warnings</li>"
    "<li><b>3D model check</b> &mdash; <code>.kicad_mod</code> files are scanned "
    "for absolute or broken model paths (paths should use "
    "<code>${VARIABLE}</code> notation)</li>"
    "</ol>"
    "<p>Results appear in the library tree. Warnings are logged in the bottom panel "
    "and flagged with an orange icon in the tree.</p>"
    "<p>Every scan is saved. At start the tool shows the last saved scan when no "
    "library file changed since it was saved, and the log says so. <b>Rescan</b> "
    "always runs the whole scan. What the last read of KiCad's add-on folder found is "
    "saved too, so at the next start the <b>KiCad add-ons</b> group reads again only "
    "the add-ons whose files changed. Deleting the saved files is always safe: the "
    "next start then reads everything again.</p>"
    "<p>While the libraries load, the <b>Loading Libraries</b> window shows a "
    "<b>Skip</b> button as soon as the scan starts reading a library source: first "
    "while the symbols are read, then while the 3D model paths are checked. It names "
    "that source, for example <b>Skip WurthElektronik</b>. Skip stops checking the "
    "3D model paths of that source only, now or when the check reaches them. The "
    "symbols are read in full whatever you press, so its libraries are still listed "
    "and its symbols' footprint links are still read, and Generate Tables keeps them. "
    "The log says which source was skipped. The scan is saved with that note, and the "
    "next start says so until a Rescan checks everything again.</p>"
)

HELP_PAGES["library_tree"] = _wrap(
    "<h2>Library Tree</h2>"
    "<p>Everything you do with the libraries starts in the main window. The top of it holds the folder the app "
    "works on, the KiCad project, and the buttons that act on them:</p>"
    + _figure("main-window-top.pic", "The top of the main window, with its controls numbered", 690, [
        ("Library collection", "The folder the app works on: the folder that holds your <code>Custom</code> libraries. "
         "A grey line under it says where the folder came from, when that tells you something."),
        ("KiCad project", "The KiCad project that receives the library lists. Pick it from the list or paste its folder."),
        ("Browse...", "Opens a window to pick the project file of a KiCad project."),
        ("Generate Tables", "Writes the library lists of the ticked libraries into the picked project."),
        ("+ Import Part into Custom...", "Starts the import of a vendor package into <code>Custom</code>."),
        ("Rescan", "Reads the library folder again."),
        ("Commit Changes (2)", "Shows how many parts wait for a commit and opens the window that commits them. "
         "It appears only while something is waiting."),
    ]) +
    "<p>Below the buttons the main area is split into two side-by-side panels: the symbol libraries on the left, "
    "the footprint libraries on the right. The left panel looks like this:</p>"
    + _figure("main-window-trees.pic", "The symbol panel of the main window, with its controls numbered", 546, [
        ("Select All", "Ticks every symbol library, and the footprint libraries they link to."),
        ("Deselect All", "Removes every tick."),
        ("Symbols", "The symbol libraries, grouped by source. Tick the ones your project uses; the footprint panel "
         "follows your ticks, and you can still change it by hand."),
    ]) +
    "<p>Each panel groups libraries by <b>source</b> (Custom, then each catalog library, "
    "for example WurthElektronik). Source headers are bold and collapsible.</p>"
    "<p>The last group of both panels, <b>KiCad add-ons</b>, shows the libraries installed in KiCad's add-on "
    "folder, by this app's catalog or by KiCad's Plugin and Content Manager, one group for each add-on with "
    "the names KiCad gives them. It is there to look at: its libraries have no tick box, because KiCad adds them "
    "to its library lists itself. Their footprint links and 3D models are checked like your own, and the log "
    "sums up their warnings in one line for each add-on and kind. <b>Generate Tables</b> writes no row for them "
    "and keeps the rows KiCad wrote for them in your tables as they are.</p>"
    "<h3>Columns</h3>"
    "<ul>"
    "<li><b>Library Name</b> &mdash; the nickname used in the table file</li>"
    "<li><b>Source</b> &mdash; which top-level folder the library comes from</li>"
    "<li><b>Linked Footprints</b> (symbols only) &mdash; the footprint references "
    "found in the symbol file</li>"
    "<li><b>Status</b> &mdash; <i>OK</i>, <i>Missing FP</i> or <i>Collision</i> "
    "(same nickname as another library; only one can be selected)</li>"
    "</ul>"
    "<p>Libraries with missing footprint references are highlighted in "
    f"<span style='color:{AMBER};font-weight:bold'>amber</span>.</p>"
    "<h3>Atomic parts</h3>"
    "<p>Libraries whose name starts with <code>Atomic_</code> show one row for each part. "
    f"A part that breaks an atomic rule is shown in <span style='color:{AMBER};font-weight:bold'>"
    "amber</span> with a warning icon, and its Status counts the rules it breaks, "
    "for example <i>Changed &middot; 2 rules</i>. "
    "The library row counts the parts that fail, for example <i>1 of 3 fail</i>.</p>"
    "<p>Parts start collapsed. Expand a part to see one row for each problem, in "
    f"<span style='color:{AMBER};font-weight:bold'>amber</span> with a warning icon, and "
    "one row for each note, such as leftover price or stock data, in plain text with an "
    "information icon. The tooltip of the part lists the same lines.</p>"
    "<p>Parts added or edited since the last Custom commit are marked "
    f"<span style='color:{ACCENT};font-weight:bold'>New</span> or "
    f"<span style='color:{ACCENT};font-weight:bold'>Changed</span> in the Status column. "
    "This works for every library in Custom, not only the atomic ones.</p>"
    "<p>To fix a marked part, double-click the part or one of its problem rows, or press "
    "<code>Ctrl+Shift+A</code> or choose <b>Libraries &rarr; Check Atomic Parts...</b> from the menu. "
    "<b>Check Atomic Parts</b> lists every problem and offers the safe fixes as ticked rows. "
    "You can type in a missing datasheet or description, or pick a missing 3D model. "
    "You see the exact changes before anything is written, and the libraries are scanned "
    "again afterwards.</p>"
    + _figure("atomic-check.pic", "The Check Atomic Parts window with three problems, its controls numbered", 744, [
        ("3 problems in 3 symbols", "How many problems the last scan found, in how many parts."),
        ("Problem", "One row for each part with a problem, and a row under it for each rule it breaks. A safe fix "
         "has a tick and starts ticked, such as writing the MPN into the Value; a missing 3D model has a button, "
         "<b>Choose 3D model...</b>, to pick the file."),
        ("Select All", "Ticks every fix that can be applied."),
        ("Deselect All", "Unticks every fix."),
        ("Close", "Closes the window without changing anything."),
        ("Preview", "Shows the exact changes before anything is written. Its text counts the ticked fixes, and it "
         "is off while none is ticked."),
    ]) +
    "<h3>Deleting a part</h3>"
    "<p>To remove a part you do not want, right-click it in the <b>Symbols</b> list and choose "
    "<b>Delete Part...</b>, or select it and choose <b>Libraries &rarr; Delete Part...</b> instead. Only parts of "
    "<code>Custom</code> are offered: the libraries of the catalog, of W&uuml;rth Elektronik and of KiCad's "
    "add-ons are not yours to edit. One part at a time, and it never needs Git. Like Import Part, it waits "
    "while a scan runs or another window of the app is busy, and its tip says why.</p>"
    "<p>The app always asks first. The question lists <b>What will be deleted</b>: the symbol, and its "
    "footprint and its 3D model when no other part uses them. A footprint or a 3D model that another part "
    "still uses stays, and the question names it under <b>Files that stay</b>, with the parts that use it. When "
    "the app cannot be sure, the file stays too: for example, when the footprint of another part names a 3D model "
    "of the same name through a path variable of your own. A "
    "part that other parts are built on cannot be deleted until those parts are gone.</p>"
    + _figure("delete-question.pic", "The question of Delete Part, with its controls numbered", 616, [
        ("Delete LM324N", "The part and the library it is in."),
        ("What will be deleted", "A table of what goes and where it is: the symbol, and the footprint and 3D model "
         "that no other part uses."),
        ("Delete Part", "Only a click on <b>Delete Part</b> deletes anything: no key does."),
        ("Keep Part", "<b>Keep Part</b> is the safe answer. It has the focus, and Enter, Esc and the close box all choose it."),
    ]) +
    "<p>The files are copied to a backup folder first, and if anything goes wrong while they are deleted, every "
    "file is put back and one message says why. If a file cannot be put back, for example because another program "
    "holds it, the message says so and names the backup folder that holds the files as they were. A file that "
    "another program saved meanwhile (KiCad, for example) keeps that version, and the message names it.</p>"
    "<p>Parts you already placed from this library in your KiCad projects will show a missing symbol: the "
    "part is gone from the library they point at. If KiCad is open, close its Symbol Editor first, or it can "
    "write the old part back. If KiCad reads another folder than the one this app works on, the question and "
    "the result say so and name both folders: the part stays visible in KiCad until it is deleted there too.</p>"
    "<p>When the part was the last one of its library, the library file is deleted too. The next <b>Generate "
    "Tables</b> then removes the library's row from the library lists of your KiCad project and says so in "
    "its report; no other row is touched.</p>"
    "<p>The <b>Part Deleted</b> window shows what was deleted, what was kept for other parts and the backup "
    "folder, and offers the same Commit step as an import, with the message <i>Remove LM324N from "
    "Atomic_Amplifier_Operational</i>. Nothing is committed until you click <b>Commit</b>. If you close the "
    "window without committing, the deletion stays as a change in <code>Custom</code>: the log says so once, "
    "<b>Commit Changes (n)</b> counts it, and <b>Git &rarr; Commit Changes...</b> lists the part as "
    "<i>Removed</i> whenever you want to commit it. Deleting a part that was never "
    "committed leaves nothing about it to commit: <b>Commit</b> is off and the Commit step says <i>Nothing to "
    "commit</i>; the backup is then the only copy.</p>"
    "<p>To get a deleted part back after you committed the delete, open <b>Git &rarr; History...</b>, select that "
    "commit and press <b>Undo This Commit...</b></p>"
    + _figure("part-deleted-result.pic", "The result of Delete Part, with its controls numbered", 430, [
        ("Deleted NE555P", "What was deleted, and a count of warnings next to it."),
        ("Files deleted", "The files that went. A library's last part takes its library file with it."),
        ("Files kept", "The files another part uses, with the parts that use them."),
        ("Open folder", "Opens the backup folder, which holds the files before they were deleted."),
    ]) +
    _figure("part-deleted-commit.pic", "The Commit step of the Part Deleted window, with its controls numbered", 430, [
        ("Files to commit", "Exactly the files the delete changed, each marked <i>deleted</i> when it went."),
        ("Message", "Proposed from the part and its library, and yours to change."),
        ("Commit", "Commits the files. Nothing is committed without a click on it."),
        ("Close", "Closes the window. The deletion then stays as a change in <code>Custom</code>."),
    ])
)

HELP_PAGES["selecting"] = _wrap(
    "<h2>Selecting Libraries</h2>"
    "<p>Checkboxes control which libraries are included when generating tables.</p>"
    "<ul>"
    "<li><b>Source group checkbox</b> &mdash; toggles all libraries in that source "
    "(tri-state: checked, unchecked, partial)</li>"
    "<li><b>Individual checkbox</b> &mdash; toggles a single library</li>"
    "<li><b>Select All / Deselect All</b> &mdash; buttons beside the <b>Symbols</b> heading "
    "that affect everything; <b>Rescan</b>, right after the green <b>+ Import Part into Custom...</b> button in the bar above the lists, reads the library folder again</li>"
    "</ul>"
    "<p><b>Libraries &rarr; Select All</b> and <b>Deselect All</b> in the menu bar do what the two "
    "buttons do and are greyed out in the same cases; <b>Libraries &rarr; Rescan Libraries</b> "
    "(<code>Ctrl+Shift+R</code>) is the Rescan button.</p>"
    "<p>When something in <code>Custom</code> is not committed, a <b>Commit Changes (n)</b> button appears right "
    "after <b>Rescan</b>, where n is the number of parts that wait (with no number when only other files wait). "
    "It opens the same window as <b>Git &rarr; Commit Changes...</b>, is greyed out in the same cases and goes "
    "away once everything is committed. It counts again when a scan ends, when a window of the app closes "
    "and when you come back to the app from another program, so a part you corrected in KiCad shows up "
    "without a Rescan. The number is the only reminder: nothing pops up and nothing is "
    "committed by itself.</p>"
    "<p>Until a KiCad project is picked in the box above, the ticks cannot be changed and "
    "<b>Select All</b> and <b>Deselect All</b> are greyed out: "
    "the ticks are the libraries of that project. "
    "Meanwhile the tick boxes look greyed; the library names and their status stay as they are. "
    "Picking a project reads its ticks and makes them editable.</p>"
    "<h3>Right-click menu</h3>"
    "<p>Right-click on either tree for <b>Expand All</b> / <b>Collapse All</b>. On a library row there is also "
    "<b>Rescan this library</b>:</p>"
    + _figure("tree-menu.pic", "The right-click menu of a library row, with its entries numbered", 143, [
        ("Expand All", "Opens every group and library of that tree."),
        ("Collapse All", "Closes them again."),
        ("Rescan this library", "Reads just that library again (and, for a footprint library, the symbol libraries that "
         "link to it) and keeps your ticks."),
    ]) +
    "<p>On a part of <code>Custom</code> in the <b>Symbols</b> list the menu has <b>Delete Part...</b> instead:</p>"
    + _figure("tree-menu-part.pic", "The right-click menu of a part of Custom, with its entries numbered", 143, [
        ("Expand All", "Opens every group and library of that tree."),
        ("Collapse All", "Closes them again."),
        ("Delete Part...", "Asks first, then deletes the part and the files no other part uses (see Deleting a part). "
         "It is off while a scan runs or another window of the app is busy."),
    ]) +
    '<p class="hint"><b>Note:</b> Footprint checkboxes are managed automatically '
    "by the footprint filter (see <i>Footprint Filter</i> section). You can still "
    "override them manually after the filter runs.</p>"
)

HELP_PAGES["generating"] = _wrap(
    "<h2>Generating Tables</h2>"
    "<ol>"
    "<li>Select the libraries you want to include</li>"
    "<li>Pick the KiCad project: press <b>Browse...</b> and pick its <code>.kicad_pro</code> "
    "file, or paste its folder. The box shows the project's <b>name</b> (two projects with the same name "
    "show the end of their folder in brackets), and at the next start "
    "it shows the last project you used that still exists</li>"
    "<li>Click <b>Generate Tables</b> (blue button), choose <b>KiCad &rarr; Generate Tables</b> or press "
    "<code>Ctrl+G</code></li>"
    "</ol>"
    "<h3>Project library lists</h3>"
    "<p>The two files <code>sym-lib-table</code> (symbols) and <code>fp-lib-table</code> "
    "(footprints) are KiCad's <b>library lists</b>. In this guide <i>library lists</i> and "
    "<i>tables</i> mean the same two files. Generate Tables writes them into a KiCad project, "
    "next to its <code>.kicad_pro</code> file.</p>"
    "<p><b>Why the lists are per project.</b> KiCad reads a project's own library lists, in the "
    "project folder, when it opens the project, before it reads its global lists. So each "
    "project has its own set of libraries. A project copied to another computer still finds "
    "its libraries, because each computer sets <code>KICAD_LIB_GITHUB</code> to its own copy "
    "of the collection. And changing the collection never changes another project by "
    "itself.</p>"
    "<p><b>Picking a project.</b> Press <b>Browse...</b> and pick the project's "
    "<code>.kicad_pro</code> file, or paste its folder (or the path of the file) into the box. "
    "The box shows the project's name; two projects with the same name show the end of "
    "their folder in brackets (the folder's name, or more of the folder when that name is shared too), "
    "so you can tell them apart. The last project you used is back at the next start, and up to 10 recent "
    "projects are kept in the drop-down list. A folder that is not a KiCad project, or that "
    "holds several, is refused with the reason, and Generate Tables is "
    "greyed out until the box holds a usable KiCad project, and its tooltip says why (the "
    "same sentence as the line under the box). Until then the ticks cannot be changed either. "
    "A line under the project box shows the project's "
    "folder, or says why the "
    "folder is refused, and a grey line below it says that the library lists are written into "
    "the project.</p>"
    "<p><b>The ticks follow the project.</b> When you pick a project, the ticks in the two "
    "lists of libraries are read from the project's own library lists, without a question, "
    "and the log says how many libraries are ticked. A project without library lists starts "
    "with your Atomic_ libraries ticked, and so do the footprint libraries they use. If a "
    "scan is running, the ticks are read when it ends. Reading never writes anything: the "
    "library lists change only when you press <b>Generate Tables</b>. If the ticks still come "
    "from another project when you press <b>Generate Tables</b> (for example after typing a "
    "folder and pressing <code>Ctrl+G</code> at once), the app "
    "reads the ticks of the project in the box first, writes nothing and asks you to check "
    "them and press <b>Generate Tables</b> again. A typed path to a <code>.kicad_pro</code> file that does not exist is "
    "refused; the app never uses another project of that folder instead.</p>"
    "<p><b>What Generate Tables does.</b> It backs up the project's library lists (the "
    "numbered backup files sit in the project folder, and <b>Restore Backup</b> lists them), "
    "then writes the libraries you ticked. It keeps every row it did not write: rows made by "
    "KiCad and rows you added yourself. It removes the rows of libraries you unticked and of "
    "libraries that are no longer in the collection, and the log names each one and says why. "
    "A library that is not in this computer's collection therefore leaves the lists of a "
    "project copied here. The log also warns when a footprint library stays listed without a "
    "symbol library that uses it: symbol and footprint libraries belong on or off "
    "together.</p>"
    "<p><b>The old rows in KiCad's global lists.</b> The app no longer writes KiCad's global "
    "lists. The rows it wrote there earlier stay, so your older projects keep working. When a "
    "project's own row has the same name as a row in KiCad's global lists, KiCad uses the "
    "project's row: it <b>shadows</b> the global one. After Generate Tables an amber line "
    "names the libraries just written that KiCad's global lists also hold, in every KiCad "
    "version the app finds. Nothing is blocked and nothing in the global lists is changed. "
    "<b>Restore Backup</b> still works in KiCad's global settings folder, to undo an earlier "
    "write of this app.</p>"
    "<p><b>Moving an old project over.</b> Close the project in KiCad, pick its "
    "<code>.kicad_pro</code> file here, tick the libraries it uses, press <b>Generate "
    "Tables</b>, then open the project in KiCad again.</p>"
    "<p><b>KiCad's add-ons stay in KiCad's global lists.</b> Libraries from KiCad's add-on "
    "list (their names start with <code>PCM_</code>) are added by KiCad itself. The app writes "
    "no row for them, and a project list that already holds such rows keeps them.</p>"
    "<h3>What happens</h3>"
    "<ul>"
    "<li>Existing <code>sym-lib-table</code> and <code>fp-lib-table</code> are "
    "automatically backed up (e.g.&nbsp;<code>sym-lib-table_backup_1</code>)</li>"
    "<li>New table files are written with only the selected libraries</li>"
    "<li>Backup numbers increment automatically "
    "(<code>_backup_1</code>, <code>_backup_2</code>, ...)</li>"
    "<li>If <code>KICAD_LIB_GITHUB</code> or <code>CUSTOM_3DMODEL_DIR</code> in KiCad's "
    "settings needs to change, the app first checks whether KiCad is open, then shows the "
    "old and new values and asks. When KiCad is open, the question names the open KiCad "
    "programs and offers <b>Retry</b> (close KiCad first, then press it), "
    "<b>Change anyway</b> or <b>Not now</b>. After you answer, the app reads KiCad's "
    "settings again and changes only these two paths, so anything KiCad saved in the "
    "meantime is kept. Answering No or <b>Not now</b> leaves KiCad's settings unchanged "
    "while the tables are still written. "
    "When the library folder is a second working copy of the library the app never changes them, and the log "
    "says why. When <code>KICAD_LIB_GITHUB</code> names another folder, the change is "
    "offered the same way, with No as the default</li>"
    "<li>The lists are written only into the KiCad project picked in the main window, never into "
    "KiCad's own global lists. With no KiCad project picked, a folder that is not a KiCad "
    "project, a folder that holds several projects or KiCad's own settings folder, nothing "
    "is written, and a message and the log say why</li>"
    "<li>A project that is open in KiCad is refused: close it in KiCad first, then press "
    "<b>Generate Tables</b> again. A lock that KiCad left behind after a crash does not block "
    "once KiCad is closed</li>"
    "<li>When KiCad reads its libraries from a different folder than this one "
    "(<code>KICAD_LIB_GITHUB</code>), an amber notice in the Library collection box names "
    "both folders. The tables are still written; nothing is blocked. KiCad will see "
    "them once they exist in the folder it reads: switch with <b>Settings &rarr; Library "
    "Folder &rarr; Use KiCad's Folder</b>, or let the app point KiCad at this folder when Generate "
    "Tables offers to. The notice stays until the next Generate, can be dismissed, "
    "and clears by itself once the two folders match</li>"
    "</ul>"
    "<p>The log panel at the bottom confirms what was written.</p>"
    "<h3>Pin Atomic libraries in KiCad</h3>"
    "<p><b>Settings &rarr; " + CHOOSER_TEXT + "</b> (<code>Ctrl+Shift+K</code>) pins every "
    "<code>Atomic_</code> library listed in the library lists of the project, and "
    "<code>Atomic_Footprints</code>, at the top of KiCad's library lists (KiCad's Symbol "
    "Chooser and Footprint Chooser). A pin you "
    "added yourself is kept, and a pin of an <code>Atomic_</code> library that no longer "
    "exists is removed. The Symbol Chooser's <b>MPN</b> and <b>Manufacturer</b> columns are "
    "shown right after Description, and the old Manufacturer column some KiCad versions show "
    "on its own is removed.</p>"
    "<p>The menu item shows a tick when every <code>Atomic_</code> library of the picked project is "
    "pinned in KiCad; it looks again each time you open the <b>Settings</b> menu. When only some "
    "are pinned there is no tick, and a click pins the rest. A click on the ticked item, or "
    "<code>Ctrl+Shift+K</code>, unpins them: only the <code>Atomic_</code> pins leave KiCad's "
    "lists, while your own pins and the <b>MPN</b> and <b>Manufacturer</b> columns stay. "
    "Unpinning goes through the same checks, the same Retry when KiCad is open, the same "
    "question before anything changes and the same backup as pinning.</p>"
    "<p>The app shows every old and new value first and asks before changing anything, and "
    "backs up KiCad's settings the same way as the path variables above. When KiCad is open "
    "it offers <b>Retry</b> (close KiCad first, then press it), <b>Change anyway</b> or "
    "<b>Not now</b>, the same choice as the path-variable change. It never runs on a "
    "library folder that is a second working copy of the library or that is not the folder your KiCad settings "
    "point at, and changes nothing when they are already pinned. With no KiCad project "
    "picked, or a folder that is not one, nothing is pinned and a message says why, because it "
    "reads the <code>Atomic_</code> names from the library lists of the picked project. A "
    "message also says when a step ends with a warning or an error.</p>"
)

HELP_PAGES["importing"] = _wrap(
    "<h2>Importing Parts</h2>"
    "<p>Import a vendor package (Ultra Librarian, SnapEDA, SamacSys) into a "
    "<code>Custom/</code> library without editing any KiCad file by hand.</p>"
    "<h3>Start</h3>"
    "<p>Open <b>File &rarr; Import Part...</b> (<code>Ctrl+I</code>) or click the "
    "green <b>+ Import Part into Custom...</b> button in the bar above the library lists (it is there "
    "also while the collection has no library yet). You can also drop one <b>.zip</b> file or "
    "one <b>folder</b> onto the main window; the dialog then opens with that package "
    "loaded. The newest zip in your Downloads folder that holds a symbol and a footprint is offered, with "
    "what it holds; other zips are passed over, and the offered one is never opened by itself. "
    "<b>Browse zip...</b> takes any zip.</p>"
    + _figure("import-start.pic", "The start page of the import window, with its controls numbered", 600, [
        ("Newest part in Downloads", "The newest zip in your Downloads folder that holds a symbol and a footprint, with its age "
         "and what it holds. It is only offered: nothing is opened until you press Open."),
        ("Open", "Opens the offered zip."),
        ("Browse zip...", "Takes any zip."),
        ("Browse folder...", "Takes a folder of KiCad files."),
        ("Cancel", "Closes the import window without importing anything."),
    ]) +
    "<p><b>Cancel</b>, next to <b>Browse zip...</b> and <b>Browse folder...</b>, closes the import window "
    "without importing anything, and nothing is written. On the editing step <b>Cancel</b> sits at the "
    "bottom right, to the right of <b>Install Part</b>.</p>"
    "<p>The import window opens small for this step and grows to show the part once a package is open. "
    "It is sized to fit your screen and stays above the taskbar.</p>"
    "<p>Once a package is open, the button <b>" + CHANGE_PACKAGE_TEXT + "</b> at the top right "
    "closes it and goes back to this start step so you can pick another package. "
    "Your edits to the open package are dropped and nothing has been written.</p>"
    "<p>The import window has <b>" + HELP_ACTION_TEXT + "</b> at the top right at every step: on its toolbar "
    "while you choose a package and edit the part, and at the right end of the result line after the install. "
    "Click it, or press <code>F1</code>, at every step (choosing a package, editing the part, the result) to "
    "open this page of the User Guide. The User Guide is its own window. It stays open beside the main window and the "
    "import window, so you can use either one while you read it, and it stays open when the import "
    "window closes.</p>"
    "<h3>Items</h3>"
    "<p>Pick the symbol, one footprint and the 3D model to import. When the package "
    "holds several footprints, only the one you pick is installed; the others are "
    "listed under <b>Not used</b> in the preview.</p>"
    + _figure("import-items.pic", "The Items and Target library boxes of the import window, with their controls numbered", 400, [
        ("Items", "The symbol, the footprint and the 3D model the package holds. A package with several footprints "
         "lets you pick one."),
        ("Add 3D model...", "Adds the 3D model for a package that came without one: a .step, .stp or .wrl file, or a "
         "zip that holds it."),
        ("Target library", "The library the part goes into. Type a name or pick one from the list; your own Atomic_ "
         "libraries come first."),
        ("existing", "Says the library is already in your collection. A library that is new says so, and the import "
         "creates its file."),
    ]) +
    "<p>SnapEDA ships the 3D model as a separate download. Click <b>" + ADD_MODEL_TEXT + "</b> "
    "on the 3D model row and pick the <code>.step</code>, <code>.stp</code> or "
    "<code>.wrl</code> file, or the <code>.zip</code> that holds it. The added model is "
    "checked like a package, and it shows in the preview before anything is written. "
    "If the file is not a usable 3D model, or a <code>.zip</code> holds any file that is not, "
    "nothing from it is added: the 3D model row shows why in red and <b>Install Part</b> "
    "stays blocked. Click <b>" + REMOVE_MODEL_TEXT + "</b> to clear it, or <b>" + ADD_MODEL_TEXT
    + "</b> to pick another file.</p>"
    "<h3>Target library</h3>"
    "<p>Every part goes into a library named <code>Atomic_</code> followed by the name of "
    "a KiCad library, for example <code>Atomic_Transistor_FET</code>. The name says what "
    "kind of part it is, so a part is easy to find next to KiCad's own.</p>"
    "<p>The app suggests a name. It looks first at similar parts in your own "
    "<code>Atomic_</code> libraries, then at similar parts in KiCad's libraries, and then "
    "at the vendor's category and the part's description. Hover the field: the tooltip "
    "says which of these gave the suggestion. Similar parts decide only when they agree: "
    "when they are spread over several libraries, or only the first letters match, the "
    "part's description decides if it names the kind of part. When nothing fits, the "
    "field starts empty and waits for you.</p>"
    "<ul>"
    "<li>The list shows your <code>Atomic_</code> libraries first, then every other name "
    "that is allowed. Typing filters it.</li>"
    "<li>A KiCad library name on its own, such as <code>Transistor_FET</code>, is refused. "
    "So is a name that holds a maker, such as <code>Atomic_TI</code>, and so are the old "
    "library names. The strip under the field gives the reason and, where it can, the "
    "name to use instead.</li>"
    "<li>A wrong letter case is corrected when you leave the field, and a grey note "
    "says so.</li>"
    "<li>A new library creates only its <code>.kicad_sym</code> file. Its footprints go "
    "into the shared library described below.</li>"
    "</ul>"
    "<h3>Footprint</h3>"
    "<p>By default the vendor's footprint is installed into one shared library, "
    "<code>Atomic_Footprints</code>, and the symbol links to it as "
    "<code>Atomic_Footprints:</code> followed by the footprint name.</p>"
    + _figure("import-footprint.pic", "The Footprint box of the import window, with its controls numbered", 400, [
        (VENDOR_FOOTPRINT_TEXT, "Installs the footprint of the package into the shared library. This is the default."),
        (OFFICIAL_FOOTPRINT_TEXT, "Links the part to a footprint that KiCad ships instead. It is off when KiCad's "
         "footprints were not found."),
        ("Name", "The name of the footprint. It starts as the vendor's name, and the small button at its right puts "
         "that name back."),
    ]) +
    "<p>To use a footprint that KiCad already ships, choose <b>" + OFFICIAL_FOOTPRINT_TEXT
    + "</b>. A list of KiCad's footprints appears, with the best matches for this part "
    "first, and typing filters it. The symbol then links to that official footprint. "
    "The vendor footprint and the vendor 3D model are not installed (the preview lists "
    "them under <b>Not used</b>), and KiCad's own 3D model is used. KiCad's own "
    "footprints are never changed. If the pads of the official footprint differ from the "
    "vendor's, a warning says so. Choose <b>" + VENDOR_FOOTPRINT_TEXT + "</b> to go back. "
    "When the official choice is greyed out, KiCad's footprints were not found; "
    "<b>Set KiCad Footprint Path...</b> in the Settings menu fixes that.</p>"
    "<p>When <code>Atomic_Footprints</code> already holds a footprint of the same name:</p>"
    "<ul>"
    "<li>If the content is the same, it is reused and nothing is written.</li>"
    "<li>If the content differs, the <b>Conflicts</b> section asks you to choose "
    "<b>Overwrite</b>, <b>Rename</b> or <b>Skip</b> (see below). <b>Rename</b> suggests "
    "the footprint name followed by the MPN. <b>Overwrite</b> names the other parts that "
    "use that footprint, so you see what changes for them.</li>"
    "</ul>"
    "<h3>Fields</h3>"
    "<p>Edit the footprint name and the Datasheet, Description, Manufacturer "
    "and MPN fields. The Datasheet, Description and Manufacturer are required: while "
    "one is empty, its box says what to type and <b>Install Part</b> stays blocked "
    "(see Atomic check). The MPN cannot "
    "be empty. Value always equals the MPN, so it is shown but cannot be "
    "edited.</p>"
    + _figure("import-fields.pic", "The Fields box of the import window, with its fields numbered", 392, [
        ("Footprint", "The link the symbol gets to its footprint. It is shown for reading and cannot be edited."),
        ("Value", "Always the same as the MPN, so it cannot be edited either."),
        ("Datasheet", "The link to the part's datasheet. It is required."),
        ("Description", "What the part is, in one line. It is required: while it is empty, its box is outlined in "
         "amber and says what to type."),
        ("Manufacturer", "The maker, in its standard spelling. When the package gives none, it is taken from the "
         "datasheet link if the company is known."),
        ("MPN", "The manufacturer's part number. It names the 3D model file and cannot be empty."),
        ("Keywords", "A text filled in for you, as are the Footprint description and the Footprint tags below it. "
         "KiCad's choosers search them. Edit one, or press the small button at its right to write it again."),
    ]) +
    "<p>The Manufacturer is written in its standard spelling: <i>TI</i> becomes "
    "<i>Texas Instruments</i>, and the preview lists the correction under the field "
    "changes. When the vendor gave no Manufacturer, it is taken from the Datasheet link "
    "if the company is known.</p>"
    "<p>Three texts are filled in for you: <b>Keywords</b>, <b>Footprint description</b> "
    "and <b>Footprint tags</b>. They are what KiCad's symbol and footprint choosers "
    "search and show. You can edit each one. The small button next to it, whose tooltip "
    "starts with <i>Regenerate</i>, writes it again from the part's details and drops "
    "your edit.</p>"
    "<h3>Atomic check</h3>"
    "<p><b>Install Part</b> stays blocked until the part passes the atomic check. The part "
    "needs an MPN, a Manufacturer, a footprint that exists, a Value equal to the MPN, a "
    "Datasheet link, a Description and a 3D model.</p>"
    + _figure("import-atomic.pic", "The bottom bar of the import window while the part fails the atomic check, with its controls numbered", 820, [
        ("Install is blocked", "The amber strip lists what is missing, one problem each. Click a problem to jump to the "
         "field that fixes it."),
        ("Install Part", "Stays off while the strip lists a problem."),
        ("Cancel", "Closes the window without installing. Nothing is written."),
    ]) +
    "<p>The amber strip lists each problem on its own line. Click a problem to jump to the "
    "field that fixes it. A problem clears as soon as you type a valid value. "
    "A missing 3D model is fixed with <b>" + ADD_MODEL_TEXT + "</b> or by choosing <b>"
    + OFFICIAL_FOOTPRINT_TEXT + "</b>, which brings KiCad's own 3D model.</p>"
    "<h3>Conflicts</h3>"
    "<p>When an item already exists in the library, each conflict is its own row in "
    "the <b>Conflicts</b> section, with <b>Overwrite</b>, <b>Rename</b> and "
    "<b>Skip</b>. None is chosen at first, and <b>Install Part</b> stays blocked "
    "until every row has a choice. There is no overwrite-all.</p>"
    "<ul>"
    "<li><b>Overwrite</b> replaces the existing item and keeps a backup of the "
    "replaced file.</li>"
    "<li><b>Rename</b> installs the new item under the name you type in the row.</li>"
    "<li><b>Skip</b> keeps the existing item and links it instead.</li>"
    "</ul>"
    "<p>Double-click a conflict row to compare the existing file with the incoming "
    "one. While that comparison is being prepared, <b>Install Part</b> waits, and it "
    "becomes available again when the comparison is ready.</p>"
    "<h3>Replacing a part that is already installed</h3>"
    "<p>When the package holds a part that your library already has, a box opens at the top of the left "
    "column and says <i>LM358N is already installed in Atomic_Amplifier_Operational.</i> This is how a part that "
    "was imported wrong is corrected: import the corrected package again instead of editing files. The box holds "
    "one tick, <b>Replace the installed part</b>. The app never ticks it for you.</p>"
    "<p>Until you tick it, the import works as before, and the strip at the bottom says <i>LM358N is already "
    "installed. Tick Replace the installed part to replace it, or choose Rename below to keep both.</i> Click "
    "that sentence to go to the tick. Choose <b>Rename</b> in the Conflicts section when you want a second part "
    "beside the first. <b>Overwrite</b> for the part's own symbol, footprint or 3D model is the same as ticking "
    "the box, so there is one way to replace a part, and it always shows you what changes first.</p>"
    "<p>Once it is ticked, the box shows what the replace does before anything is written:</p>"
    + _figure("replace-box.pic", "The Already installed box with the replace ticked, its parts numbered", 606, [
        ("Replace the installed part", "The tick is yours: the app never sets it. It is cleared when you change the "
         "part, the target library or the package."),
        ("What differs", "A table of what is not the same in the installed part and in the package: the "
         "pins, the footprint, the 3D model, and then every field by its own name (Datasheet, Description, "
         "Manufacturer, Keywords, and fields you added yourself, such as House PN). Only differences are listed. "
         "A long value wraps over up to three lines, so you can read the installed value and the package's side by "
         "side; the whole text is in its tooltip, and the table scrolls on its own when many rows differ. "
         "The MPN and the Value name the part, so they are never listed; a package with another MPN is another part, "
         "and <b>Replace Part</b> stays off. <b>Keep mine</b> is a tick on every field row: tick it to keep the value "
         "of the installed part, with its visibility in KiCad, instead of the package's. A field that only the "
         "installed part has, such as one you added yourself, starts ticked, so it is still there after the "
         "replace; take the tick off to remove it. Every other field starts unticked, so the package's value is "
         "used. The preview on the right shows the values that will be written."),
        ("Files that will be removed", "The old footprint and 3D model files that no part uses after the replace. "
         "If you keep a footprint that names the old 3D model, the model stays. "
         "They are backed up first; if they were committed, Git still has them."),
        ("Files kept for other parts", "The files another part uses, with the parts that use them and the new file "
         "that is added beside each. The files of other parts are never changed."),
    ]) +
    "<p>If KiCad is open, an amber line asks you to close its Symbol Editor first, or it can write the old part "
    "back. If the installed part was not committed yet, another amber line says that after the replace only the "
    "backup keeps its old version.</p>"
    "<p>When the package is the same as the installed part, or differs only in fields you kept, there is "
    "nothing to replace and <b>Replace Part</b> stays off. Otherwise press <b>Replace Part</b>, the button that "
    "was <b>Install Part</b>: the app makes a backup, replaces the part in one step, and the result says "
    "<i>Replaced LM358N in Atomic_Amplifier_Operational</i> with a <b>Files removed</b> list. The Commit step "
    "proposes the message <i>Replace LM358N in Atomic_Amplifier_Operational</i>, with a <i>Removed</i> line when "
    "committed files went. It works the same when the wrong part was never committed: the commit then simply holds the "
    "corrected part. If anything goes wrong, one message says why and the old part is still in the library; if a file "
    "cannot be put back, or another program saved it meanwhile (that version stays), the message says so and names "
    "the backup folder.</p>"
    "<h3>Install and result</h3>"
    "<p>The preview on the right shows what the install will do, and it is built again each time you change "
    "something. When the part is ready, a green line under the left column counts the files that are new, "
    "modified and unchanged, and <b>Install Part</b> is on.</p>"
    + _figure("import-preview.pic", "The preview of the import window, with its groups numbered", 616, [
        ("Files", "The files the install writes: new files in green, and changed files marked as modified."),
        ("Path rewrites", "How the footprint link, the 3D model path and the footprint filter are changed to the "
         "names of your library."),
        ("Field changes", "Every field the app sets or corrects, with its value before and after, for example "
         "the Manufacturer in its standard spelling."),
        ("Format", "Whether the symbol file is brought to the format of the library it joins. Here it already is."),
    ]) +
    "<p>Nothing is written until you click <b>Install Part</b>. <b>Cancel</b>, to its "
    "right, closes the dialog without installing anything, the same as the window's "
    "close button. While it installs, your choices are locked, a progress bar shows "
    "each step, <b>Cancel</b> is greyed out, and the dialog cannot be closed or "
    "cancelled.</p>"
    "<p>The preview is rebuilt in the background when you edit a field. If you press "
    "<b>" + CHANGE_PACKAGE_TEXT + "</b>, pick another package or close the dialog while it is still being "
    "built, the dialog greys out and a strip at the bottom reads <b>" + FINISHING_TEXT
    + "</b> The window stays live. The dialog then carries on by itself once the preview "
    "is ready: it returns to the start page, opens the other package, or closes. Press "
    "<b>Cancel</b> to stay where you are. After 10 seconds the strip adds that "
    "the KiCad command-line tool is slow to respond; it gives up after 60 seconds.</p>"
    "<p>If the install fails, the dialog returns to the preview with a red banner "
    "that lists the reasons. Every file is restored; if a restore itself fails, or another "
    "program saved a file meanwhile (that version stays), the "
    "banner names the file and the backup folder that holds the original files. Fix the problem "
    "and click <b>Install Part</b> again.</p>"
    "<p>A successful install shows the result in two columns under one line. That line says "
    "what was installed, sums up the warnings (<i>No warnings.</i>, or how many, with the "
    "<b>Warnings</b> list then at the top of the left column) and has the <b>Help</b> button. "
    "The left column lists <b>Files written</b> (double-click a file to view it), the "
    "<b>Library list</b> and <b>Library tables</b> rows, and the "
    "<b>Backup folder</b> with an <b>Open folder</b> button. "
    "When KiCad is running, a notice there asks you to reopen KiCad's "
    "Symbol and Footprint editors to see the library. The right column holds the "
    "Commit step. The window keeps its width and becomes only as tall as the result needs, never taller "
    "than it was; once you resize it, it keeps your size.</p>"
    + _figure("import-result.pic", "The left column of the result of an install, with its rows numbered", 560, [
        ("Installed NE5532P into Atomic_Amplifier_Operational", "What was installed. At its right the line counts the "
         "warnings; here there are none."),
        ("Files written", "The files the install wrote. Double-click one to read it."),
        ("Library list", "Says that the library list was read again and the library is ticked."),
        ("Library tables", "Says whether a row had to be written into the library lists of your KiCad project. Here "
         "the library was in them already, so none was."),
        ("Backup folder", "Where the old versions of the files the install changed were kept before anything was "
         "written. It is in the app's own folder, outside your collection."),
        ("Open folder", "Opens the backup folder in Windows Explorer."),
    ]) +
    "<p>When KiCad reads its libraries from a different folder than this one "
    "(<code>KICAD_LIB_GITHUB</code>), an amber line in the result names both "
    "folders. The installed part is still written; nothing is blocked. KiCad will "
    "see it once it exists in the folder it reads: switch with <b>Settings &rarr; Library "
    "Folder &rarr; Use KiCad's Folder</b>, or let the app point KiCad at this folder when it "
    "offers to.</p>"
    "<h3>Commit</h3>"
    "<p>After a successful install, the result also shows a Commit step. It names the "
    "Custom branch, the parent repo and its branch, and lists <b>Files to commit</b>: "
    "exactly the files the install wrote. None can be left out. The commit message is "
    "editable and already records the vendor, the package file name and the date. "
    "<b>Commit</b> sits beside <b>Close</b> at the bottom of the window, so it is visible "
    "without scrolling, and the message box opens on its first line. A list of more than "
    "three files starts collapsed (press <b>Show</b>), and Files to commit opens by itself "
    "when a file is marked.</p>"
    + _figure("import-commit.pic", "The Commit step of the result of an install, with its controls numbered", 560, [
        ("Files to commit", "Exactly the files the install wrote. None can be left out."),
        ("Message", "Already says what was added and where the package came from. Edit it if you like."),
        ("Commit", "Commits the files in Custom. Nothing is committed before you press it."),
        ("Close", "Closes the window. A part you did not commit waits under Git &rarr; Commit Changes and is counted "
         "on the Commit Changes (n) button."),
    ]) +
    "<ul>"
    "<li><b>Also record this version of Custom in the parent repository</b> is ticked by "
    "default. The message for the parent commit is generated and shown.</li>"
    "<li>Amber files also contain uncommitted changes made before this import. They are "
    "committed too. Double-click one to see what it held.</li>"
    "<li>Other changes in Custom stay uncommitted.</li>"
    "<li>Close the window without a commit and the part is not forgotten: the <b>Commit Changes (n)</b> "
    "button after <b>Rescan</b> counts it, and <b>Git &rarr; Commit Changes...</b> commits it later.</li>"
    "<li>In a new collection, where Custom has no parent repository, no parent option "
    "is shown.</li>"
    "<li>A part that breaks the atomic rule stops the commit. The panel names the part "
    "and the rule, and <b>Commit</b> stays off. <b>Open Check Atomic Parts…</b> opens the "
    "check on that part so you can fix it. <b>Check again</b> then takes the files as they "
    "are now: a file changed after the install is marked \"changed since install\", and a "
    "footprint or 3D model that a committed part links but that is not committed yet is "
    "added and marked \"added: linked by a committed part\". Parts "
    "that already failed before the import are listed but do not stop the commit. Check "
    "again never commits; you still click <b>Commit</b>.</li>"
    "<li>When Custom is not on a branch but on an old commit that is part of main, "
    "<b>Switch to main</b> is offered. An old commit that main does not contain is refused, "
    "and so is a main that is behind the remote's main: the panel says nothing was "
    "switched and what to do next.</li>"
    "<li>When the commit in Custom works and the one in the parent repository does not, the step shows the "
    "command that finishes it by hand. Copy it from its box and paste it into PowerShell.</li>"
    "<li>The hooks of both repos always run.</li>"
    "<li>Your work is never pushed by this step. The result names how many commits wait "
    "to be pushed, and <b>Git &rarr; Push</b> sends them.</li>"
    "</ul>"
    "<p>Click <b>Commit</b> to commit. While Commit or Switch to main runs, the dialog "
    "and the main window cannot be closed; they can be closed while the first check "
    "runs. If you close the dialog without committing, the files stay "
    "uncommitted and the log says so.</p>"
    "<h3>Library tables</h3>"
    "<p>After installing, the library list rescans and selects the library. A new "
    "library is added to <code>sym-lib-table</code> and <code>fp-lib-table</code> "
    "without changing any other entry. An existing library that is missing from the "
    "tables shows a hint to press <b>Generate Tables</b>.</p>"
    "<p>If an entry the app added earlier under the same name points at a library that "
    "no longer exists, it is pointed at the installed library, after a backup of the "
    "table. A name that already points at another library that exists, or at an entry "
    "you added by hand, is left alone and a warning says so. The install writes into the "
    "<code>sym-lib-table</code> and <code>fp-lib-table</code> of the KiCad project picked in "
    "the KiCad project box. An install into a library the project's lists already hold writes nothing and needs no project, "
    "even while the project is open in KiCad. When a row must be added or pointed at the installed library and there is "
    "no KiCad project picked, the folder is not one, or the project is open in KiCad, no list is written and a message, "
    "the Library tables row and the log say why.</p>"
    "<p>When KiCad's global lists also hold a library this install wrote or pointed at the "
    "installed library, the Library tables row and the log add an amber note naming it: the "
    "project uses its own row, which wins over the global one. The install never changes a "
    "global list. After a write the project moves to the top of the recent list in the KiCad "
    "project box.</p>"
    "<p>A package that is refused or cannot be read, an install that fails, and a switch to main or a "
    "commit that is refused or fails are also shown in a message box over this window; the window's own "
    "line and the log keep the same sentence. Hints that appear by themselves, such as the note that "
    "KiCad is running, only write to the window and the log.</p>"
    "<p>The Library tables step shows its own message box after an install: when it could not write a list, "
    "and, as a note that the install is done, when KiCad's global lists also hold a library of the install, "
    "when a name is already used by another row, when a library is left out of the lists "
    "(press <b>Generate Tables</b> to add it) or when KiCad reads another library folder.</p>"
)

HELP_PAGES["catalog"] = _wrap(
    "<h2>Library Catalog</h2>"
    "<p>Add libraries made by other people, such as W&uuml;rth Elektronik or SparkFun, and keep them up to date, "
    "without copying files by hand. Open the catalog with "
    "<b>Libraries &rarr; Library Catalog...</b> (<code>Ctrl+Shift+L</code>). When the last check found newer versions, "
    "the menu entry says how many, for example <b>Library Catalog... (2 updates)</b>.</p>"
    + _figure("catalog.pic", "The Library Catalog window with libraries in different states, its controls numbered", 740, [
        ("Search libraries", "Type to narrow the list."),
        ("Check for Updates", "Asks GitHub and KiCad's add-on list whether newer versions exist."),
        ("Add by URL...", "Adds a public GitHub repository by its web address."),
        ("Example Connectors", "Update available: KiCad's add-on list has a newer version than the one installed. It is "
         "the selected row, so its details are below."),
        ("Example Passives", "Installed, with a tick: it is current."),
        ("Example Power Parts", "Installed and pinned in KiCad's Plugin and Content Manager, so the app does not "
         "update it."),
        ("Example Sensors", "Not installed: select it and press Add This Library to add it."),
        ("Update This Library", "The button of the selected row's status. Other rows offer Add This Library, Remove "
         "This Library or Reinstall This Library."),
        ("Close", "Closes the window. It is not remembered between runs."),
    ]) +
    "<h3>What the catalog is</h3>"
    "<p>The catalog lists two kinds of libraries together, each one once: the libraries of this app's own list "
    "(W&uuml;rth Elektronik) and the libraries of <b>KiCad's add-on list</b>, the list that KiCad's Plugin and "
    "Content Manager offers, reviewed by the KiCad team. SparkFun and most other libraries come from KiCad's list.</p>"
    "<p>A library of the app's own list, or one you add by its web address, is a plain download of a public GitHub "
    "repository. It is kept in its own folder under <code>ThirdParty</code> in your collection, and the file "
    "<code>catalog.json</code> in the collection folder records what you added. Your own libraries in "
    "<code>Custom</code> are never part of it. When your collection is a git repository, the app adds the line "
    "<code>/ThirdParty/</code> to its <code>.gitignore</code> so that git does not treat the downloaded libraries as "
    "yours. The app does not commit <code>catalog.json</code> for you.</p>"
    "<p>The libraries of <b>KiCad's add-on list</b> are different: the catalog installs, updates and removes them the "
    "way KiCad's own Plugin and Content Manager does. They go into <b>KiCad's add-on folder</b>, not into your "
    "collection, and are written into KiCad's list of installed add-ons, so KiCad's Plugin and Content Manager shows "
    "them as installed. If you stop using this app, you carry on with KiCad's manager as if you had installed them "
    "there. The catalog handles libraries only: plugins, colour themes and add-ons from other lists stay with "
    "KiCad.</p>"
    "<p>The app reads KiCad's list from the internet when the window opens; the line <i>Reading KiCad's add-on "
    "list...</i> shows while it does. The <b>Listed in</b> row of a library's details says which list it comes "
    "from. When the list cannot be read, for example when you are offline, the window shows the last list the app "
    "kept, with its date (<i>Showing KiCad's add-on list from ...</i>). When there is none, it shows only the app's "
    "own list and the libraries you installed, and says so in a line above the toolbar. The window stays usable and "
    "nothing is logged; the app tries again the next time you open it.</p>"
    "<p>The window stays open beside the main window. Its list has the columns Name, Status, Licence and Size, and "
    "<b>Search libraries</b> narrows it. Select a library to see its details on the right. The status is one of "
    "<i>Not installed</i>, <i>Installed</i> (with a tick when the last check found it current), "
    "<i>Update available</i>, <i>Problem: folder missing</i>, <i>Problem: not in the catalog</i>, "
    "<i>Problem: second copy</i>, <i>Installed in KiCad</i>, <i>Installed, pinned</i> (with a pin), <i>Folders "
    "gone</i> or <i>Cannot be added yet</i>. For an installed "
    "library of <code>ThirdParty</code> the Size column shows the size on disk; the window measures one folder "
    "after another and shows <i>Calculating...</i> until a folder is done. For a library of KiCad's list it shows "
    "the install size KiCad's list gives. <b>Help</b> and <code>F1</code> in the window open this page.</p>"
    "<p>The line under the heading says where libraries go: those of KiCad's add-on list go into KiCad's add-on "
    "folder, the others go into the <code>ThirdParty</code> folder of your collection.</p>"
    "<p>Every page on the right ends in a fixed bar under a thin line: one message area, then the buttons, which stay "
    "in view however small the window is; only the facts above it scroll. Refusals, warnings and the result of a "
    "step always appear in that message area, the newest in place of the older one. The result of a job stays "
    "there until you select another library, the library's state changes (for example when KiCad's list has a "
    "newer version), or you close the window.</p>"
    "<p>The catalog downloads the libraries of <code>ThirdParty</code> with Git, so it needs Git 2.32 or newer. When "
    "Git is missing or too old, a note at the top says so and the buttons that download from GitHub stay off. A "
    "Git older than 2.49.1 still works, with a note that asks you to update it. The libraries of KiCad's list do "
    "not need Git.</p>"
    "<p>A library can point at a few 3D models that its own repository does not have. The scan shows each one as an "
    "amber warning, the same as for your own libraries, and the library stays <i>Installed</i>. A missing 3D model "
    "is never counted as a problem of the library.</p>"
    "<p>The catalog waits while the main window scans and while the import window or the migration window is "
    "open. The library folder cannot be changed while a catalog job runs or "
    "while a downloaded library waits for your answer. If you close the window during a job, it asks "
    "<b>Stop the current job?</b>.</p>"
    "<h3>Adding a library</h3>"
    "<p>Select a library that is <i>Not installed</i> and press <b>Add This Library</b>. The first page is step 1 "
    "of 2. It shows the repository, the licence with a <b>Read the licence</b> link that opens the licence terms "
    "in your browser, the size and the folder it will be installed in. When the licence asks for it, "
    "the tick <b>I have read the licence terms</b> sits right under that link.</p>"
    "<p>Press <b>Download and Check</b>; the button shows the size when it is known, for example "
    "<b>Download and Check (about 69 MB)</b>. It copies the library to a temporary folder and checks it. Nothing "
    "is added yet: on the next page you choose <b>Add Library</b> or <b>Discard Download</b>. When you reinstall a "
    "library whose folder is missing, the page names <b>Reinstall Library</b> in place of <b>Add Library</b>.</p>"
    "<p>The download goes to a temporary folder, with its progress on the strip at the bottom. "
    "<b>Cancel Adding</b> stops it and the downloaded copy is deleted. When the download is complete, the app checks "
    "that it holds KiCad libraries it can use (symbols or footprints for KiCad 6 and newer). A large library "
    "takes a while, so the strip counts the footprint files while it checks, for example <i>Checking W&uuml;rth "
    "Elektronik... 38% (4,210 of 11,050 files)</i>. Then it shows the Add preview:</p>"
    "<ul>"
    "<li><b>What will be added</b> &mdash; the folder under <code>ThirdParty</code>, the record in "
    "<code>catalog.json</code> and the <code>.gitignore</code> line, with the number of symbol and footprint "
    "libraries.</li>"
    "<li><b>Libraries with the same name</b> &mdash; any library that has the same name as one you already have, "
    "including KiCad's own. Names are never changed. These libraries start unticked in the main window, so "
    "Generate Tables never lists two libraries with one name; tick one yourself if you want it.</li>"
    "<li><b>Path variables</b> &mdash; a KiCad path variable the library's 3D models need (see below).</li>"
    "</ul>"
    + _figure("catalog-add-preview.pic", "The Add preview of the catalog, with its parts numbered", 740, [
        ("What will be added", "The folder under ThirdParty, the record in catalog.json and how many symbol and "
         "footprint libraries the download holds."),
        ("Path variables", "The KiCad path variable the library's 3D models need and the folder it will point to."),
        ("Libraries with the same name", "A warning and a table of the libraries that share a name with one you "
         "already have, KiCad's own included. They start unticked in the main window."),
        ("Discard Download", "Deletes the downloaded copy and leaves your collection as it was."),
        ("Add Library", "The one step that writes into your collection."),
    ]) +
    "<p>Press <b>Add Library</b> to add it, or <b>Discard Download</b> to delete the copy and leave your "
    "collection as it was. Nothing is written to your collection before <b>Add Library</b>. Its last step, the "
    "move into place and the record, takes a moment and cannot be stopped halfway: the strip says so, and "
    "closing the window does nothing until it ends.</p>"
    "<p>After that the app reads only the new library again and ticks its symbol and footprint libraries, except "
    "the ones with the same name as yours. A line in the log says what was added. Press <b>Generate Tables</b> "
    "(on the result line of the window, or <code>Ctrl+G</code>) to write the new libraries into your KiCad library tables. "
    "If KiCad is open, a note asks you to restart it to see the change.</p>"
    "<p>After an add, a reinstall, an update or a removal, the main window shows that it is working: a large "
    "spinning wheel covers the two library lists with the text <i>Refreshing the library list after adding</i> "
    "and the library's name, a progress bar and the count of files read. The two lists, <b>Select All</b> and "
    "<b>Deselect All</b> are off until it ends. A large library can take a minute. The lists then name the "
    "library by its catalog name, for example <i>W&uuml;rth Elektronik</i>.</p>"
    "<p>The log does not list every 3D model or footprint problem of a large library. It sums up a catalog "
    "library's 3D model and footprint warnings in one line for each library, with a count and a few examples; "
    "your own libraries keep their lines.</p>"
    "<p>If your collection used the old W&uuml;rth Elektronik folder (<code>WurthElektronik/KiCad-Library</code>), "
    "the W&uuml;rth libraries you had ticked stay ticked after you add it from the catalog: they carry over to "
    "<code>ThirdParty/WurthElektronik</code>, and the log says how many moved. Press <b>Generate Tables</b> so the "
    "tables point at the new folder.</p>"
    "<p>An Add is refused, before or after the download and with the reason on the page, when there is not enough "
    "free disk space, when the folder is already there, when the repository holds no usable library, only the old "
    "KiCad 5 format, or only a Plugin and Content Manager package, or when its 3D models are kept in a way the "
    "catalog does not support. Nothing is added then.</p>"
    "<p>A step you started that is refused or fails, whether an add, a reinstall, an update, a removal or "
    "an address you pasted, is also shown in a message box over this window, and so are a licence page that "
    "opens with a refusal and a downloaded copy that cannot be deleted; the message area under the "
    "buttons and the log keep the same sentence. The checks for updates and the reading of KiCad's list "
    "run by themselves and only write to the log.</p>"
    "<p>A library from KiCad's add-on list is added with the same buttons, but KiCad's way: its pages show KiCad's "
    "version and the section <b>Names in KiCad</b>, and KiCad adds its libraries to its library lists the next time "
    "it starts. The next section explains it.</p>"
    "<h3>Adding by web address</h3>"
    "<p>For a library that is not in the list, press <b>Add by URL...</b> and paste the address of its repository "
    "page, for example <code>https://github.com/owner/repository</code>. Press <b>Check Repository</b>. Only "
    "public repositories on github.com can be added. An address that is not from GitHub, a repository that is "
    "private or does not exist, and one the catalog already lists are refused with the reason. A repository that "
    "is on KiCad's add-on list is not downloaded a second time: the page points you to its row in the list, where "
    "you add it the way KiCad does, or says it is already installed.</p>"
    "<p>After the check, the licence page, the download, the preview and <b>Add Library</b> work as above. "
    "The app does not know a page for the licence of such a library, so its <b>Read the licence on the repository "
    "page</b> link opens the repository page. The library is listed under its owner and repository name.</p>"
    "<p>Such a library usually keeps its own names. When its symbols link their footprints by the names KiCad gives "
    "add-on libraries, which start with <code>PCM_</code>, for example <code>PCM_Espressif</code>, its libraries get "
    "those names instead, so the links work; otherwise they keep their own names. The preview says which in "
    "<b>Names in KiCad</b>; the app decides it once and the names never change afterwards. If a library of the same "
    "name is also installed with KiCad's Plugin and Content Manager, Generate Tables keeps KiCad's own entry for it "
    "and leaves KiCad's copy as it is.</p>"
    "<h3>Libraries from KiCad's add-on list</h3>"
    "<p>A library of KiCad's list is installed the way KiCad's own Plugin and Content Manager installs it. Its "
    "files go into KiCad's add-on folder, and the library is written into KiCad's list of installed add-ons, so "
    "KiCad's manager shows it as installed. You can update or remove it here or in KiCad's manager, as both read "
    "the same list, and if you stop using this app you carry on with KiCad's Plugin and Content Manager. Libraries you installed with KiCad's manager "
    "from KiCad's list already show as <i>Installed</i>. The app works with the settings of the newest KiCad on "
    "this computer only.</p>"
    "<p><b>Close KiCad first.</b> KiCad keeps its own list of installed add-ons while it runs and would undo the "
    "change, so every add, update or removal is refused while KiCad is open (<i>KiCad is open. Close KiCad, then try "
    "again</i>), and also when the app cannot check whether it is. The app checks when you start and again just "
    "before it writes. Before every write it keeps a backup of KiCad's list of installed add-ons in its own backups "
    "folder.</p>"
    "<p><b>Add This Library</b> opens the licence page with KiCad's name of the library, its licence, its "
    "<b>Version</b>, the size KiCad's list gives and the folder <b>Will be installed in</b>. The app takes the newest "
    "version of the library that works with your KiCad; when there is only a testing version, the page says "
    "<i>testing version</i> next to it. <b>Download and Check</b> downloads the package from the address KiCad's "
    "list gives, with a percentage on the strip, and checks it against the check value the list publishes. The "
    "next page starts with the version, the licence and the size on one line, then <b>What will be added</b> as a "
    "table of what lands where in KiCad's add-on folder, and KiCad's record of it; then the rows <b>Names in "
    "KiCad</b>, <b>Same names</b> (any library that has the same name as one you already have) and <b>Left out</b> "
    "(files of the package KiCad does not read, such as its description file). Nothing reaches KiCad before <b>Add "
    "Library</b>, and its last step cannot be stopped halfway.</p>"
    "<p>After an add, an update or a removal of such a library the window does not wait: its buttons stay on, and "
    "while the main window reads its <b>KiCad add-ons</b> group again, the message area shows <i>Refreshing the "
    "KiCad add-ons list in the main window...</i> with a waiting bar.</p>"
    "<p>The app writes no row into your library tables for these libraries. KiCad adds them to its library lists "
    "itself, the next time it starts, as your KiCad settings for add-ons say: <b>Names in KiCad</b> shows the names "
    "they get, for example names that start with <code>PCM_</code>, and warns when KiCad already uses a name or when "
    "your KiCad setting leaves add-on libraries out. Their 3D models need no path variable.</p>"
    "<p>An installed library of KiCad's list has <b>Update This Library</b> and <b>Remove This Library</b>. Its "
    "details show the installed version with the date it was added and whether KiCad's list has a newer one. When "
    "the installed version is in neither KiCad's list nor KiCad's list of installed add-ons, the Updates row says "
    "the update state is not known. A library you pinned in KiCad reads <i>Installed, pinned</i> with a pin, its "
    "Updates row says <i>Pinned in KiCad</i>, and the app never updates it; unpin it in KiCad's Plugin and Content "
    "Manager to update it here. A library that KiCad's manager installed from another list, or that KiCad's list no "
    "longer holds, reads <i>Installed in KiCad</i>: it has no button, and you update or remove it in KiCad.</p>"
    "<p><i>Folders gone</i> means KiCad's list of installed add-ons still names the library but its folders are "
    "gone. That happens while KiCad's Plugin and Content Manager is still open after you removed the library there: "
    "close it and the row reads <i>Not installed</i>. If you deleted the folders yourself, <b>Remove This Library</b> "
    "takes the library off KiCad's list; it is refused while KiCad is open. Such a row has no other button.</p>"
    "<p>The main window shows these libraries too, in the group <b>KiCad add-ons</b> of both lists (see Library "
    "Tree).</p>"
    "<h3>If a library cannot be added yet</h3>"
    "<p>Some libraries of KiCad's add-on list show <i>Cannot be added yet</i> in the Status column. Such a "
    "library has no Add This Library button; select it, or hold the pointer over the status, to read why. "
    "KiCad's list names no version of it; every version needs a newer KiCad than yours, or none works with your "
    "KiCad or your system; the list gives no safe download address or no check value for the download, so the app "
    "cannot be sure the file is the right one; or KiCad's settings were not found (start KiCad once, then reopen "
    "the catalog).</p>"
    "<h3>Licences</h3>"
    "<p>Every library keeps its own licence. The catalog does not change it and does not decide whether you may "
    "use the library: nothing is refused for its licence. The Licence column and the licence page show what the "
    "repository or KiCad's list says.</p>"
    "<p>For an open licence, such as MIT or BSD, there is nothing to tick. For a share-alike licence (if you share "
    "changed copies, you must share them under the same terms) or a proprietary one (the owner sets the terms), "
    "the page asks you to tick <b>I have read the licence terms</b> before <b>Download and Check</b>. When the "
    "repository states no licence, or one the app cannot name, the licence file is shown after the download, "
    "before <b>Add Library</b>, and the tick is there. The tick only records that you read the terms, with the "
    "date. A reinstall does not ask again.</p>"
    "<h3>Updating</h3>"
    "<p><b>Check for Updates</b> asks GitHub whether the installed libraries of <code>ThirdParty</code> have a newer "
    "version, and reads KiCad's add-on list again for the libraries of KiCad's list. It downloads nothing. A "
    "library with a newer version shows <i>Update available</i> and a note with the old and the new version.</p>"
    "<p>Press <b>Update This Library</b>. The app first shows <i>Looking for changes</i>, then a preview: the "
    "old and the new version, the number of files that changed, the <b>Libraries added</b> and the "
    "<b>Libraries removed</b>. Projects that use a removed library lose those parts. Press <b>Update Library</b> to "
    "update, or <b>Keep Current Version</b> to leave the library as it is. <b>Cancel Updating</b> stops the work, "
    "and the library then stays on its current version.</p>"
    "<p>The libraries of <code>ThirdParty</code> are managed copies. When you changed a file inside a library's "
    "folder, the update is refused and the changed files are listed, because an update would overwrite your "
    "changes. Keep your own changes in <code>Custom</code> instead.</p>"
    "<p>After an update the app reads only that library again. The libraries the update added are ticked unless "
    "they have the same name as one you have; a selection of a library that is gone is dropped, and the log says "
    "so.</p>"
    "<p>For a library of KiCad's list, the preview shows the version change and KiCad's names of the libraries added "
    "and removed. Keep KiCad closed: <b>Update Library</b> sets the installed version aside, puts the new one in "
    "place, writes KiCad's list of installed add-ons and only then deletes the old version, so a failure puts "
    "everything back. This last step cannot be stopped halfway. KiCad sees the new version the next time it "
    "starts. A pinned library is never updated, and a library that asks KiCad to keep some of your files when it "
    "updates is left to KiCad's Plugin and Content Manager.</p>"
    "<h3>Removing</h3>"
    "<p>Press <b>Remove This Library</b>. The page asks <i>Remove &lt;name&gt;?</i> and says which folder is "
    "deleted, how much space it uses, which libraries leave your scan, and which path variables the library used. "
    "It counts symbol libraries and footprint libraries apart, for example 25 symbol and 29 footprint libraries, "
    "and lists each library with its kind, so a symbol and a footprint library of one name are two rows. "
    "<b>Keep Library</b> is the button that is chosen when the page opens, and <code>Esc</code> presses it. "
    "<b>Remove Library</b> only deletes when you press it yourself; <code>Ctrl+Return</code> never "
    "does.</p>"
    "<p>Removing cannot be stopped halfway, and if it fails the library stays in the catalog. The path variables stay set in KiCad, and "
    "projects that still use this library's 3D models lose them. The next <b>Generate Tables</b> drops the removed "
    "libraries from your KiCad library tables.</p>"
    "<p>For a library of KiCad's list, the page names its folders in KiCad's add-on folder and their size, and lists "
    "the <i>Libraries that leave KiCad</i>. Keep KiCad closed. <b>Remove Library</b> deletes those folders and the "
    "library's entry in KiCad's list of installed add-ons, and KiCad drops the libraries from its library lists the "
    "next time it starts, unless your KiCad setting keeps them; then remove them there yourself. If the removal "
    "fails, KiCad's entry is kept.</p>"
    "<h3>If a library shows a problem</h3>"
    "<p><b>Problem: folder missing</b> means the catalog lists the library but its folder is gone: it was deleted, "
    "or the collection was copied from another computer without it. <b>Reinstall This Library</b> downloads it "
    "again from the recorded address. <b>Remove This Library</b> drops the entry instead. (A library of KiCad's list "
    "whose folders are gone reads <i>Folders gone</i> instead, see above.)</p>"
    "<p><b>Problem: not in the catalog</b> means a folder under <code>ThirdParty</code> that the record does not "
    "list, so the app does not know where it came from. Its libraries are still scanned like any other. The app "
    "never deletes it by itself; <b>Remove This Library</b> deletes it after you confirm.</p>"
    "<p><b>Problem: second copy</b> means a folder under <code>ThirdParty</code> that an earlier version of this app "
    "downloaded for a library of KiCad's list. That library now installs into KiCad's add-on folder, so this folder "
    "is a second copy. The app never moves or deletes it by itself: <b>Remove This Library</b> deletes it after you "
    "confirm, and then you add the library from its own row.</p>"
    "<p>If <code>catalog.json</code> itself cannot be read, a red note at the top says so and nothing is changed. "
    "Fix or delete the file, then open the catalog again.</p>"
    "<h3>Update checks</h3>"
    "<p>The app also looks for updates by itself at every start and after you switch to another library folder. "
    "It runs in the background and never holds up the window. It asks GitHub for the newest version of each "
    "installed library of <code>ThirdParty</code>, downloads nothing and writes no file in your collection, so a "
    "check never makes your repository dirty. It is skipped when nothing is installed or Git is missing.</p>"
    "<p>At every start the app also reads KiCad's add-on list, when KiCad has a library of that list installed, and "
    "compares it with the versions KiCad recorded. It needs no Git, uses the last list it kept when you are "
    "offline, and changes nothing in KiCad's folders.</p>"
    "<p>When GitHub or KiCad's list cannot be reached, the start check gives no message. A row then stays "
    "<i>Installed</i>, and its tooltip says that updates have not been checked. When updates are found, one line in "
    "the log names the libraries and the menu entry shows the count of both kinds together. <b>Check for "
    "Updates</b> in the window does the same on request, and it does say in the log when GitHub could not be "
    "reached.</p>"
    "<h3>Path variables</h3>"
    "<p>The 3D models of some libraries are found through a KiCad path variable, for example "
    "<code>WE_3DMODEL_DIR</code> for W&uuml;rth Elektronik. The <i>Path variables</i> row of the details says "
    "whether it is set, not set or set to a different folder. KiCad's own variables are never changed. The "
    "libraries of KiCad's add-on list need no path variable: KiCad finds the 3D models of its add-ons itself.</p>"
    "<p>After an add, the app shows the <b>Change KiCad path variables?</b> dialog when KiCad needs a new or "
    "different value: a table with the Now and After value of each variable, the library named. "
    "<b>Keep Current Variables</b> is the default, and nothing is written to KiCad without "
    "<b>Change Variables</b>. <b>Set Path Variables...</b> in the "
    "details asks again later; it shows only for a library whose variable is not set or points elsewhere. "
    "<b>Settings &rarr; KiCad Path Variables...</b> shows every variable at once. After "
    "a change, restart KiCad so that all your projects see it.</p>"
)

HELP_PAGES["git"] = _wrap(
    "<h2>Git</h2>"
    "<p>The <b>Git</b> menu looks after the commits of <code>Custom</code>, the folder that holds your own "
    "libraries. Git is the program that keeps a history of your files. The app asks it to save a version of what "
    "you choose and never saves anything by itself.</p>"
    "<h3>The Git menu</h3>"
    "<p>The menu sits between <b>Libraries</b> and <b>KiCad</b>. The menu itself is never greyed out, so you can "
    "always read the tip of each item; an item that has to wait says why in its tip.</p>"
    + _figure("git-menu.pic", "The Git menu after a Check Remote, with its items numbered", 320, [
        ("Commit Changes...", "Shows everything in Custom that is not committed, part by part, "
         "and commits the parts you tick.", "<code>Ctrl+Shift+C</code>"),
        ("Check Remote", "Asks the repository Custom is linked to what is waiting: how many commits "
         "you could send and how many it holds that you do not have. Nothing is sent or changed.", "none"),
        ("Push", "Sends the commits of Custom's current branch to the repository it is linked to, "
         "all the missing ones in one step, or nothing. After Check Remote its name says how many, for example "
         "<i>Push (2 commits)</i>. Parts that are not committed are not sent.", "none"),
        ("Pull", "Brings the commits the repository holds and you do not into Custom, only when that is "
         "clean: it moves Custom forward, or combines your commits and theirs in one new commit when you changed "
         "different files. It changes nothing, and names the files, when you and the repository changed the same file "
         "or when a file with changes that are not committed is in the way. After Check Remote its name says how many, "
         "for example <i>Pull (1 commit)</i>; without a number, as here, a press asks the repository first.", "none"),
        ("Remote...", "Links Custom to a copy of it on GitHub by its web address, and changes or "
         "removes the link. Nothing is sent.", "none"),
        ("History...", "Lists the commits of Custom, newest first, and shows the message and the "
         "files of the one you select. A commit can be undone there.", "none"),
        ("Git Name and Email...", "Shows the name and email Git puts on your commits and lets "
         "you change them.", "none"),
    ]) +
    "<p>Commit Changes... waits the way Import Part does: while a scan runs, while the import window or the "
    "migration window is open and while the library catalog works on the collection. Git Name and Email... "
    "never waits: it only reads and writes settings. History... never waits either; only its button <b>Undo This "
    "Commit...</b> waits, for the same things as Pull. Remote... "
    "never waits: it only writes a setting of Custom and contacts nobody. Check Remote never waits either, and it "
    "contacts GitHub only when you press it. Push never waits either: it sends commits only when you press "
    "it. Pull waits like Commit Changes... and also while another pull runs and while the Commit Changes window "
    "is open, because it writes files of Custom; it contacts GitHub only when you press it. While it runs, the "
    "library catalog waits too.</p>"
    "<p>From a new collection to a collection that is committed, saved on GitHub and corrected, in this order:</p>"
    "<ol>"
    "<li>Import your parts (<b>File &rarr; Import Part...</b>); nothing is committed for you.</li>"
    "<li>Commit them (<b>Git &rarr; Commit Changes...</b>).</li>"
    "<li>Once: create an empty repository on GitHub and link it (<b>Git &rarr; Remote...</b>).</li>"
    "<li>Save your commits there with <b>Git &rarr; Push</b>. The first time, Git opens a browser window to sign you in.</li>"
    "<li>A part that was imported wrong: import the corrected package again and tick <b>Replace the installed "
    "part</b>, or remove the part (<b>Delete Part...</b>). Then commit and push again.</li>"
    "</ol>"
    "<h3>Committing your changes</h3>"
    "<p>Open <b>Git &rarr; Commit Changes...</b> (<code>Ctrl+Shift+C</code>) after you imported parts without "
    "committing them, or at any time you want to see what is waiting. The window opens at once, reads Custom in "
    "the background and says <i>Checking Custom and the parent repo...</i> while it looks.</p>"
    "<p>The list on the left has one row for each part that was added, changed or removed, with its library and "
    "its status. Open a row to see the files that belong to it. Every row starts ticked. Untick what you want to "
    "keep for later; only the ticked parts and files are committed.</p>"
    + _figure("commit-changes-list.pic", "The list of the Commit Changes window, with its controls numbered", 463, [
        ("Select All", "Ticks every row."),
        ("Deselect All", "Unticks every row."),
        ("Changes", "One row for each part, with its library and its status. A part that breaks the atomic rule "
         "is amber, and the row under it says why."),
        ("LM393DR", "A part whose footprint has no 3D model. It is ticked like the others, but it keeps "
         "<b>Commit</b> switched off until you untick it or fix it."),
        ("Other files", "The files that belong to no part: the README, <code>.gitignore</code> and the starter "
         "files of a new collection."),
    ]) +
    "<p>Parts whose changes are in the same library file are committed together: ticking one ticks the others, "
    "and the window says why. A footprint or a 3D model that two parts share does not tie them.</p>"
    "<p>The message on the right is built from the ticked parts, for example <code>Add LM324N, "
    "MCP1703T-1202E_CB</code>. It follows your ticks until you type in it; after that it is yours. If your "
    "collection has a parent repository, the option <b>Also record this version of Custom in the parent "
    "repository</b> works as in the Commit step of an import.</p>"
    "<p>The same check as in an import's Commit step runs before anything is committed: a ticked part that "
    "breaks the atomic rule keeps <b>Commit</b> switched off until you untick it or fix it. A file outside "
    "Custom is never committed.</p>"
    + _figure("commit-changes-commit.pic", "The right side of the Commit Changes window, with its controls numbered", 340, [
        ("Message", "Built from the ticked parts. It follows your ticks until you type in it; after that it is yours."),
        ("Open Check Atomic Parts…", "Opens the check on the part that breaks the rule, so you can fix it."),
        ("Check again", "Takes the files as they are now and checks the rule again. It never commits."),
        ("Commit", "Commits the ticked parts. It is off while a ticked part breaks the rule."),
        ("Close", "Closes the window. It is the default button."),
    ]) +
    "<p>Nothing is committed until you click <b>Commit</b>. No key does it for you: Enter does not commit, and "
    "neither does <code>Ctrl+Return</code>. <b>Close</b> is the default button, and Esc closes the window, "
    "except while a commit or <b>Switch to main</b> runs. The ticks cannot be changed then, so the commit holds "
    "what you see ticked. After a commit the committed parts leave the list, the parts you left unticked "
    "stay, and the window says what was committed. When nothing is left it shows <i>Nothing to commit</i>. "
    "While Custom is not on a branch the window opens also with nothing to commit, because it offers "
    "<b>Switch to main</b>, which Push, Pull and an undo need first. "
    "A file that changes after the window read it (edited in KiCad, for example) is marked "
    "<i>changed since this window read it</i> and keeps <b>Commit</b> off until you press <b>Check again</b>. "
    "<b>Help</b> (<code>F1</code>) opens this page.</p>"
    "<h3>Remote, push and pull</h3>"
    "<p>A <b>remote</b> is a copy of <code>Custom</code> kept on GitHub, so your parts are saved off this "
    "computer. Open <b>Git &rarr; Remote...</b> to link Custom to one. Saving and removing the link are local and "
    "instant, and nothing in that window contacts GitHub by itself. The app never creates, renames or deletes "
    "anything on GitHub.</p>"
    "<p>First create an empty repository on GitHub; the window has a link to GitHub's page for a new repository. "
    "Create it empty: no README, no <code>.gitignore</code>, no licence. Choose Private there if only you should "
    "see your parts. Then paste its web address into <b>Web "
    "address</b>, for example <code>https://github.com/owner/repository</code>, and press <b>Save Remote</b>. "
    "Until a remote is set, the window shows <i>None set yet</i>.</p>"
    + _figure("remote.pic", "The Remote window with an address typed, its controls numbered", 640, [
        ("Current remote", "The address Custom is linked to now, or <i>None set yet</i>."),
        ("Web address", "Where you paste the address of the empty repository. A line under the box says whether it "
         "is an https address; it is checked as you type, and nothing is sent."),
        ("Create an empty repository on GitHub", "Opens GitHub's page for a new repository in your browser."),
        ("Check Address", "Asks the repository at the typed address whether it exists and whether it is empty. "
         "It saves nothing."),
        ("Save Remote", "Links Custom to the address. It is available only when pressing it would change something. "
         "Nothing is sent."),
        ("Close", "Closes the window."),
    ]) +
    "<p>The window says by itself whether there is something to do. With no remote it names the next step; with "
    "the remote already saved it says there is nothing to change and you can close it. <b>Save Remote</b> is "
    "available only when pressing it would change something. To use another repository, paste its address and "
    "press <b>Save Remote</b> again. <b>Remove Remote</b> asks first: <b>Keep Remote</b> is the default, and Esc "
    "keeps it. Removing unlinks Custom; your commits stay in Custom and nothing on GitHub is deleted.</p>"
    "<p>Only https addresses are accepted. An address with a user name or a password, or one that holds an "
    "access key, is refused and never stored, shown or written to the log: Git asks you to sign in when you "
    "push, in a browser window, and this app never asks for, sees or stores your password. A line under the box "
    "says what is wrong with any other kind of address (an ssh address, <code>ssh://</code>, a folder) or "
    "with an address that has spaces or other characters a web address cannot hold. If another program stored "
    "an address with a user name or a password, the window shows it without them and offers to save it that "
    "way.</p>"
    "<p>Before you save an address you can test it: <b>Check Address</b> asks the repository at that address "
    "whether it exists and whether it is empty, and saves nothing. It says so on one line: the repository exists "
    "and is empty (what you want), it already holds commits (that works only when it holds nothing but commits "
    "from Custom), it asked for a sign-in, it does not exist or you may not use it, or GitHub could not be "
    "reached. <b>Cancel Check</b> stops it.</p>"
    "<p>Open <b>Git &rarr; Check Remote</b> to see what is waiting once Custom is linked: a small window asks "
    "the repository and says, for example, <i>github.com: you have 2 commits to push and 1 commit to pull.</i> It "
    "changes no file of Custom. Nothing contacts GitHub by itself: not the start of the app, not a menu, not a "
    "window; only a press on <b>Check Remote</b> or <b>Check Address</b> does.</p>"
    "<p>Open <b>Git &rarr; Push</b> to send your commits to the repository Custom is linked to. It sends the "
    "commits of the branch Custom is on (normally <code>main</code>): all the missing ones in one step, or "
    "nothing. It never overwrites anything on GitHub, never deletes anything there, and sends no other branch, "
    "no tag and not the parent repository. The first push to an empty repository creates the branch there and "
    "links it, so from then on the menu knows what is waiting. The small window says which repository the "
    "commits go to, and the result reads, for example, <i>Pushed 2 commits to github.com (branch main).</i> "
    "After <b>Check Remote</b> the item reads <i>Push (2 commits)</i>; a commit you make in the app updates that "
    "number without asking GitHub, and the item is greyed out with <i>Nothing to push</i> when GitHub already has "
    "everything. Push does nothing by itself: not after a commit and not after an import.</p>"
    + _figure("git-step.pic", "The small window of a finished push, with its controls numbered", 456, [
        ("Pushed 2 commits", "The result, in one sentence, in a block tinted by what happened: green for done, "
         "amber for something to know, red for something that failed."),
        ("Hide", "The button that reads <b>Show</b> while the lines are folded away. Open, as here, it lists in at "
         "most eight lines what Git said: the address the commits went to and the branch it set up."),
        ("Close", "Closes the window. While the step runs the window has <b>Cancel</b> instead."),
    ]) +
    "<p>Push sends only what is committed. Parts that are not committed yet stay in Custom: use <b>Git &rarr; "
    "Commit Changes...</b> first.</p>"
    "<p>When GitHub does not accept the push, the window says so in one sentence and nothing is sent. GitHub may "
    "hold commits you do not have: use <b>Git &rarr; Pull</b> first, then push again. It may refuse because your "
    "newest commit carries a private email address: open <b>Git &rarr; Git Name and Email...</b>, use the private "
    "address GitHub shows in Settings &rarr; Emails (it ends in <code>@users.noreply.github.com</code>), make a "
    "new commit, then push again. It may not let you push straight to a protected branch, or refuse a file of "
    "more than 100 MB; the window says which. For any other refusal, <b>Show</b> lists what GitHub said.</p>"
    "<p>If you press <b>Cancel</b>, or the connection is lost, before your commits began to be sent, the window "
    "says that nothing was sent. If it happens while they are being sent, the app does not know whether they "
    "arrived, and it says so instead of guessing: press <b>Git &rarr; Check Remote</b> to see what GitHub has, "
    "then push again if commits are still waiting.</p>"
    "<p>Open <b>Git &rarr; Pull</b> to bring into Custom the commits GitHub has and you do not. It applies only "
    "clean updates, and it contacts GitHub only when you press it. When only GitHub has news, Custom moves forward "
    "to what GitHub holds: nothing is committed, and your own changes that are not committed stay as they are. "
    "The result reads, for example, <i>Pulled 1 commit from github.com. 3 files changed in Custom.</i> After "
    "<b>Check Remote</b> the item reads <i>Pull (1 commit)</i>. You can press it at any time: it asks GitHub anew, and "
    "says <i>Nothing to pull: Custom already has everything from github.com.</i> when there is nothing new.</p>"
    "<p><b>Pull does not bring back what you deleted.</b> It only brings what is new on GitHub, and your deletion is "
    "newer than what GitHub holds. To get a deleted part back after you committed the delete, use <b>Git &rarr; "
    "History...</b> and <b>Undo This Commit...</b> (see History below).</p>"
    "<p>When you and GitHub both have new commits and changed different files, the app combines them in one new "
    "commit named <i>Combine changes from github.com</i>. That commit needs your name and email: open <b>Git "
    "&rarr; Git Name and Email...</b> first, or the pull says so and changes nothing. Your own commits are never "
    "rewritten, and <b>Git &rarr; Push</b> sends yours afterwards.</p>"
    "<p>When you and GitHub both changed the same file, nothing is changed: the app never mixes two versions of a "
    "KiCad library file, so no library file ever holds conflict marks. The window names the files; combine them "
    "with a Git tool outside this app (for example GitHub Desktop), then press <b>Check Remote</b>. Two files "
    "whose names differ only by capital letters, a file and a folder of the same name, and a file one side "
    "deleted that the other side changed count as the same file.</p>"
    "<p>A file with changes that are not committed stops a pull before anything is written when the update would "
    "overwrite it: the window names it and says to commit first (<b>Git &rarr; Commit Changes...</b>). A file that a "
    "<code>.gitignore</code> rule hides cannot be committed, so move or rename that one. A file "
    "that another program has open (KiCad, for example) stops it too: close that program, then pull again.</p>"
    "<p>What you save is kept, also when you save a file in KiCad while the pull works. If you save it before the update reaches it, nothing is changed and the window names the file, as above. If "
    "you save it after the update has written it, the update stays and so does your version, as a change that is "
    "not committed yet: a second line names the file, because your version may miss what came from GitHub, so "
    "check it before you commit it.</p>"
    "<p>If something goes wrong after the first file was written, the app puts back every file that still holds "
    "what the update wrote, and says so; a file you saved meanwhile stays as you saved it and is named, and your "
    "own files that are not committed or not tracked are never touched. If a file cannot be put back, the window "
    "names it and says what to do. <b>Cancel</b> works until the files are written; from then on it is greyed "
    "out, because an update cannot be stopped halfway. A script of yours that never ends is stopped after five "
    "minutes, with everything it started.</p>"
    "<p>If a pull is cut off (the app or the computer stops while it works), press <b>Git &rarr; Pull</b> again: it "
    "goes on with what is already there. If it says that another program is using Custom, wait a few minutes first, "
    "because the app cannot know at once whether Git still works.</p>"
    "<p>An update that holds files kept in Git LFS (Git's storage for large files) is refused before anything is "
    "written, because this app cannot download them: pull with a Git tool outside this app (for example GitHub "
    "Desktop), then press <b>Check Remote</b>.</p>"
    "<p>After a pull that changed files, Custom is read again and your ticks stay. A library that is new and that "
    "your KiCad project's library lists already name is ticked for you, with the footprint libraries it uses, and "
    "the log says so; that way <b>Generate Tables</b> keeps it. If a part no longer passes the "
    "atomic rule (the other side deleted a footprint or a 3D model that the part uses, for example) the window and "
    "the log say which parts; nothing is undone for them. If KiCad reads another folder than the one this app "
    "works on, the result also says so, naming both folders.</p>"
    "<p>If GitHub asks you to sign in, the program Git for Windows installs for that opens a browser window. Sign "
    "in there; Git remembers it. This app never asks for, sees or stores your password. <b>Cancel</b> in the "
    "small window stops the step and changes nothing; after 15 seconds without an answer the window says it is "
    "still waiting, in case a browser window is waiting for you. When it cannot finish, the window says in one "
    "sentence what went wrong and what to do next: it could not reach GitHub, GitHub did not accept the sign-in, "
    "the repository does not exist, or the repository was not made from Custom (for example it was created with "
    "a README: create a new empty one). If Git has no sign-in helper, reinstall Git for Windows and keep that "
    "option ticked. If a Git setting on this computer sends the address another way than https (some developers "
    "set that for GitHub), the window says so: remove that line from your Git settings.</p>"
    "<p>After you commit, the Commit step says whether anything waits to be sent: <i>Not pushed: Custom has no "
    "remote yet</i>, or how many commits wait. Right after you set or changed the remote the app does not know yet "
    "what the repository holds, so it gives no number: press <b>Check Remote</b>, or just push.</p>"
    "<h3>History</h3>"
    "<p>Open <b>Git &rarr; History...</b> to look at what was committed in <code>Custom</code>, without a "
    "terminal. The window opens at once and reads the commits in the background; it says <i>Reading the history "
    "of Custom...</i> while it looks.</p>"
    "<p>The list shows the newest commits first, as Git lists them, each with its date and time, the first line "
    "of its message and a 7-character id. Only the newest 500 commits are read; when there are more, a line under "
    "the list says <i>Showing the newest 500 commits.</i> The newest commit is selected when the window "
    "opens.</p>"
    + _figure("history.pic", "The History window, with its controls numbered", 736, [
        ("Date", "The commits, newest first: date and time, the first line of the message and the 7-character id."),
        ("Files changed", "Every file the selected commit added, changed or removed, with its path starting at "
         "<code>Custom</code>. This is how you see which parts a commit held. An imported part brings its symbol "
         "library, its footprint and its 3D model, so the commit of one part lists those files and nothing of the "
         "parts you imported later. A commit with more than 200 files shows the first 200 and says how many more "
         "there are. For a commit that joined two lines of work the list shows what it brought in."),
        ("Undo This Commit...", "Gives the files of the selected commit their earlier version again. You are asked "
         "first. It is greyed out, and its tip says why, for the oldest commit, for a commit that combined your "
         "changes with those of another computer, and while the app is busy."),
        ("Close", "Closes the window."),
    ]) +
    "<p>Above <b>Files changed</b> the window shows the whole message of the selected commit.</p>"
    "<p>A new collection has no commit yet. The window then says <i>No commits yet.</i> and tells you to commit "
    "your parts with Git &rarr; Commit Changes... first. If the history cannot be read, one red line says why and "
    "what to do next.</p>"
    "<p>To take back what a commit changed, for example to get a deleted part back, select the commit and press "
    "<b>Undo This Commit...</b> The app first checks what would change and then asks.</p>"
    + _figure("undo-commit.pic", "The question of Undo This Commit, with its controls numbered", 736, [
        ("What", "Each part the undo brings back, changes or removes, with its library. A part that only uses a footprint "
         "or a 3D model that goes back to its earlier version is named too: check it afterwards. Files that belong to no "
         "part follow with their path."),
        ("Undo Commit", "Only a click on <b>Undo Commit</b> changes anything: Enter does not."),
        ("Keep Commit", "Goes back to the list and changes nothing. It has the focus, and Enter, Esc and the close box "
         "all choose it."),
    ]) +
    "<p>The undo is a new commit, named for example <i>Undo \"Remove LM324N from Atomic_Amplifier_Operational\"</i>. "
    "No commit is removed from the history, so you can undo the undo in the same way, and <b>Git &rarr; Push</b> sends "
    "it like any other commit. It works without a remote too. Afterwards the new commit is selected, Custom is read "
    "again and your ticks stay. A library that comes back, and that your KiCad project's library lists still name, is "
    "ticked for you.</p>"
    "<p>An undo works on whole files, and a library file holds all its parts. So it works only while no later commit "
    "changed the same files; the window names them. If you deleted LM324N and then imported another part into the same "
    "library, the way that loses nothing is to import LM324N again (<b>File &rarr; Import Part...</b>). You can also undo "
    "that later import first and then the delete, but the part it added goes away too, and you have to import it again. "
    "To take an imported part out, use <b>Libraries &rarr; Delete Part...</b>: it needs no undo.</p>"
    "<p>The app also says no, and changes nothing, when "
    "one of the files has changes that are not committed, when another program has it open, and when a footprint or a "
    "3D model would go that another part uses now. What you save while the undo runs is kept.</p>"
    "<p>If an undo is cut off (the app or the computer stops while it works), undo the same commit again. If it answers "
    "<i>Nothing to undo</i>, the undo was already complete. If the window "
    "says that another program is using Custom, wait a few minutes first.</p>"
    "<p>Nothing else in this window changes anything, and it has no right-click menu. Names, messages and file names "
    "are shown exactly as they were written, whatever characters they hold. <b>Close</b> (or Esc) closes the window; "
    "<b>Help</b> (<code>F1</code>) opens this page.</p>"
    "<h3>Git name and email</h3>"
    "<p>Git puts a name and an email on every commit. If it does not know yours, a commit cannot be made: the "
    "Commit step says so and offers <b>Git Name and Email...</b> beside <b>Check again</b>. You can also open "
    "<b>Git &rarr; Git Name and Email...</b> at any time to see who signs your commits.</p>"
    "<p>The window shows the name and email Git uses for <code>Custom</code> and where they come from: "
    "<i>Custom only</i>, <i>all your repositories</i>, <i>Git's own settings outside this app (your Windows "
    "account or the computer)</i> or <i>not set</i>. Nothing is guessed from your Windows account or from "
    "GitHub.</p>"
    + _figure("git-identity.pic", "The Git Name and Email window with a name and an email typed, its controls numbered", 536, [
        ("Set for:", "Where the name and email Git uses now come from, here <i>not set</i>."),
        ("Name", "Type the name that goes on your commits."),
        ("Email", "Type the email that goes on your commits."),
        ("Use these for all my repositories on this Windows account", "Never ticked for you. Ticked, the button reads "
         "<b>Save for All Repositories</b>."),
        ("Save for Custom", "Writes the name and email for <code>Custom</code> only."),
        ("Close", "Closes the window."),
    ]) +
    "<p>When Git already has a name and an email, the fields start with them and the window says <i>Git "
    "already has your name and email, so you can close this window</i>: nothing needs doing. <b>Save</b> is "
    "available only when pressing it would change something; with the fields as they are, its tip reads "
    "<i>Nothing to save: Git already uses this name and email.</i></p>"
    "<p>To use the same name and email for all your repositories on this Windows account, tick <b>Use these "
    "for all my repositories on this Windows account</b>; the button then reads <b>Save for All "
    "Repositories</b>. The line under the box says what your choice reaches: only <code>Custom</code>, or every "
    "Git repository on this Windows account, <code>Custom</code> included and also in other programs, while "
    "repositories with their own name and email keep them. If Git already holds a different account-wide name or email, the button reads "
    "<b>Replace for All Repositories</b> and an amber line names what it replaces: your account-wide settings "
    "are never replaced without that tick. If <code>Custom</code> had its own name and email, saving for all "
    "repositories removes them, so <code>Custom</code> uses the ones you just saved.</p>"
    "<p>The name cannot contain &lt; or &gt; or a line break, and the email needs one @ with text on both sides "
    "and no space. The email appears in every commit you push to GitHub; GitHub offers a private address "
    "ending in <code>@users.noreply.github.com</code> if you prefer. When the window was opened from a Commit "
    "step, closing it checks again, so the commit can go on without reopening anything.</p>"
    "<h3>Correcting a part</h3>"
    "<p>A part that was added by mistake can be corrected here, without a terminal. To remove it, right-click "
    "the part in the Symbols list and choose <b>Delete Part...</b> (the Library Tree page says what the question "
    "lists and why <b>Keep Part</b> is the safe answer).</p>"
    "<p>What happens next depends on whether the part was committed. A part that was never committed leaves "
    "nothing about it to commit once it is deleted. A part that was committed is recorded as removed: the "
    "<b>Part Deleted</b> window offers the Commit step with the message <i>Remove LM324N from "
    "Atomic_Amplifier_Operational</i>, and if you close it without committing, <b>Commit Changes (n)</b> keeps "
    "counting the part and <b>Git &rarr; Commit Changes...</b> lists it as <i>Removed</i>. Commit it there "
    "whenever you are ready.</p>"
    "<p>The earlier versions stay in the history of <code>Custom</code>: <b>Git &rarr; History...</b> still lists the "
    "commit that added the part and the commit that removed it, and the commit that removed it names the files "
    "that went. If you already sent your commits with <b>Git &rarr; Push</b>, push again to send the removal "
    "too.</p>"
    "<p>If the delete was the mistake, select its commit there and press <b>Undo This Commit...</b>: the part comes "
    "back with its footprint, its 3D model and every field as it was. The commit of an import or a replace is undone "
    "in the same way (see History above).</p>"
    "<p>A part that was imported wrong, or from a package that lacked something, is corrected the other way: "
    "import the corrected package again. The import window sees that the part is already in the library and "
    "offers <b>Replace the installed part</b> (the Importing Parts page, <b>Replacing a part that is already "
    "installed</b>, explains the table and <b>Keep mine</b>). A value you corrected by hand is shown beside the "
    "package's and is kept when you tick <b>Keep mine</b>, and a field you added yourself stays unless you take "
    "its tick off.</p>"
    "<p>A replace is committed like an import: the result proposes <i>Replace LM358N in "
    "Atomic_Amplifier_Operational</i>, and if you close the window first, <b>Commit Changes (n)</b> counts it. "
    "The earlier version stays in <b>Git &rarr; History...</b> and in the backup folder.</p>"
)

HELP_PAGES["migrating"] = _wrap(
    "<h2>Migrating to Atomic Libraries</h2>"
    "<p>Move every part still in an old-style Custom library into the "
    "<code>Atomic_</code> libraries, in one preview-then-run window.</p>"
    "<h3>Before you start</h3>"
    "<p>Open <b>Libraries &rarr; Migrate to Atomic Libraries...</b> (<code>Ctrl+Shift+M</code>). "
    "It is offered only while <code>Custom/</code> still has a library that is not named "
    "<code>Atomic_...</code>, or a leftover <code>.bak</code> file; once everything is "
    "already <code>Atomic_</code>, the menu item is greyed out and says so.</p>"
    "<p>Custom must hold no uncommitted files when the window opens. If it does, the "
    "window lists them and asks you to commit them first (<b>Git &rarr; Commit Changes...</b>), then open the "
    "migration again.</p>"
    "<p>Close KiCad before you run the migration: a locked file stops it. The migration "
    "window checks for KiCad again right before it writes anything.</p>"
    "<p>A check that refuses to start the migration, a run that is refused or fails, and a switch to "
    "main or a commit that is refused or fails are also shown in a message box over this window; the "
    "window's own pages and the log keep the same lines.</p>"
    "<p>Before the first write, the app tags the current commit "
    "<code>pre-atomic</code>, so the state before the migration is always recoverable "
    "from that tag, even after the migration commits its own changes.</p>"
    "<h3>The preview</h3>"
    "<p>Parts are grouped by the <code>Atomic_</code> library they would move into. Each "
    "group header shows a pass mark when every part in it is ready, or the number of "
    "problems otherwise. A <b>failure strip</b> above the list names every blocking "
    "problem across all groups; click a line in the failure strip to jump straight to "
    "the part and field it is about.</p>"
    "<p>A library the app only guessed (similar part numbers spread over several KiCad "
    "libraries, or matching only on the first letters, with nothing in the description to "
    "confirm it) is marked <b>" + GUESS_MARK + "</b> in the part list and gets a line in "
    "the failure strip. Pick that library, or another one, from the <b>Library</b> list, "
    "or type one, to confirm it, and the line goes away. A library suggested with "
    "confidence is marked <b>" + SUGGESTED_MARK + "</b> and does not block the run. The "
    "<b>Library</b> list also offers the other libraries that hold similar parts, and the "
    "reason for the suggestion is shown under the field.</p>"
    + _figure("migration.pic", "The migration window with one problem in the failure strip, its controls numbered", 1000, [
        ("NE555P: no Description", "The failure strip: one line for each problem that blocks the run. Click a line to "
         "jump to the part and the field."),
        ("Atomic_Amplifier_Operational", "A group of the part list: the library its parts would move into. Each part "
         "shows a pass mark or its number of problems, and where its library came from."),
        ("Library", "The library the selected part moves into, with the app's suggestion and its reason under the "
         "field. Pick another or type a name to change it."),
        ("Description", "A required field. While it is empty the strip names it; type the text and the line goes "
         "away."),
    ]) +
    "<p>Selecting a part shows its detail pane: the <b>Library</b> field with the app's "
    "suggestion, the <b>Symbol name</b> taken from the MPN, and the MPN, Manufacturer, "
    "Datasheet and Description fields, the same as importing a part. The footprint row "
    "offers <b>" + MOVE_FOOTPRINT_TEXT + "</b> or, for a part that can use one of KiCad's "
    "own footprints, " + OFFICIAL_FOOTPRINT_TEXT + ". The 3D model row shows the current "
    "model or lets you add one with <b>" + ADD_MODEL_TEXT + "</b>, exactly as importing "
    "does. Parts that are otherwise identical can be turned into a derived symbol of one "
    "another, so only the one real difference between them is kept. The Keywords and "
    "footprint description and tags are filled in for you; the small button whose "
    "tooltip starts with <i>Regenerate</i> writes each one again from the part's "
    "details.</p>"
    "<p>The <b>" + FILES_TAB_TEXT + "</b> tab lists every file the migration would "
    "write, move, rename or delete, and the <b>" + LEFTOVERS_TEXT + "</b> section lists "
    "the leftover files the migration found but does not need; tick or untick each one "
    "to decide whether it is deleted too.</p>"
    "<p>Your edits are saved as you go, so closing the window and reopening it later "
    "brings the preview back where you left it. If a part changed on disk while the "
    "window was closed, it is marked so you notice before you run.</p>"
    "<h3>Run and result</h3>"
    "<p><b>" + RUN_TEXT + "</b> is enabled only once the failure strip is empty: every "
    "part in every group must be ready first. The whole move runs as one transaction; if "
    "any step fails, every file is restored and the window shows every reason, with the "
    "backup folder named if a restore itself could not be completed.</p>"
    "<p>A successful run shows the old and new name of every part, with a <b>Copy</b> "
    "button and a <b>" + OPEN_MAP_TEXT + "</b> link; the same map is saved as "
    "<code>MIGRATION-ATOMIC.md</code> in <code>Custom/</code>, so it stays available "
    "after the window closes.</p>"
    "<h3>Afterwards</h3>"
    "<p>The result shows the KiCad project the library lists go into (<b>" + DESTINATION_LABEL + "</b>), "
    "written as the project's name and folder, with <b>" + BROWSE_TEXT + "</b> to pick the "
    "<code>.kicad_pro</code> file of another project; the KiCad project of the main window "
    "changes with it. A missing project, a folder that is not a KiCad project and a folder "
    "that holds several are pointed out there, in the same words as under the main window's "
    "project box. The outcome of <b>" + GENERATE_TEXT + "</b> is shown under the buttons.</p>"
    "<p>From the result, click <b>" + GENERATE_TEXT + "</b> first, so the library lists "
    "of the project list the new <code>Atomic_</code> libraries and drop the old names. Then commit in "
    "the panel below the result: one commit in <code>Custom</code>, plus the usual commit "
    "that records this version of Custom in the parent repository. What you leave uncommitted there can be "
    "committed later: use <b>Git &rarr; Commit Changes...</b> for that. Then click <b>" + CHOOSER_TEXT + "</b> to pin the new "
    "libraries at the top of KiCad's library lists.</p>"
    "<p>Any KiCad project that already used the old library names needs relinking once: "
    "open it, then run <b>Tools &rarr; Edit Symbol Library Links...</b>, then "
    "<b>Update Symbols from Library...</b>, then <b>Update PCB from Schematic...</b> to finish. "
    "<code>MIGRATION-ATOMIC.md</code> lists the old and new names to match up.</p>"
)

HELP_PAGES["restoring"] = _wrap(
    "<h2>Restoring Backups</h2>"
    "<p>Open via <b>KiCad &rarr; Restore Backup...</b> or <code>Ctrl+R</code>.</p>"
    "<p>The restore dialog shows all available backup pairs. Each entry restores "
    "<b>both</b> the sym-lib-table and fp-lib-table together to ensure consistency.</p>"
    "<h3>Restore process</h3>"
    "<ol>"
    "<li>Select the folder containing your tables (it starts in the folder of the picked KiCad "
    "project, and is blank when none is picked)</li>"
    "<li>The dialog lists all backup pairs found (e.g.&nbsp;<i>Backup #1</i>, "
    "<i>Backup #2</i>)</li>"
    "<li>Select a backup and click <b>Restore</b></li>"
    "<li>The current tables are backed up first, then the selected backup is "
    "restored</li>"
    "</ol>"
    + _figure("restore-backup.pic", "The Restore Backup window, with its controls numbered", 500, [
        ("Select folder to scan for backups", "The folder that holds the tables. It starts in the folder of the "
         "picked KiCad project; you can type or paste another."),
        ("Browse...", "Opens a window to pick the folder."),
        ("Scan for backups", "Looks for backups in that folder."),
        ("Backup #", "One entry for each backup pair, newest first."),
        ("Restore", "Restores the selected pair. It stays off until you select one."),
        ("Cancel", "Closes the window and changes nothing."),
    ]) +
    "<p>Restore Backup still works in KiCad's global settings folder, to undo an earlier write "
    "there. The dialog says so with a grey line when the folder you chose is that folder; "
    "nothing is refused.</p>"
)

HELP_PAGES["filter"] = _wrap(
    "<h2>Footprint Filter</h2>"
    "<p>Footprint selection is <b>driven by symbols</b> &mdash; you don't need to "
    "manually check footprint libraries.</p>"
    "<h3>How it works</h3>"
    "<ol>"
    "<li>When you select or deselect symbols, the tool reads their footprint "
    "references</li>"
    "<li>It checks which footprint libraries are needed and automatically "
    "checks/unchecks them</li>"
    "<li>A footprint stays selected if <b>any</b> selected symbol from <b>any</b> "
    "source references it</li>"
    "</ol>"
    "<h3>Per-source scoping</h3>"
    "<p>The filter is <b>scoped per source</b>:</p>"
    "<ul>"
    "<li>Deselecting all <i>Custom</i> symbols only affects <i>Custom</i> "
    "footprints</li>"
    "<li>W&uuml;rth footprints remain untouched (and vice versa)</li>"
    "<li>This prevents cross-source interference</li>"
    "</ul>"
    '<p class="hint"><b>Tip:</b> You can manually override any footprint checkbox '
    "after the automatic filter runs. The override persists until the next symbol "
    "change triggers a re-filter.</p>"
)

HELP_PAGES["shortcuts"] = _wrap(
    "<h2>Keyboard Shortcuts</h2>"
    "<p>The menu bar has six menus: <b>File</b> holds Import Part and Exit; <b>Libraries</b> holds the "
    "libraries and their ticks (Rescan, Select All, Deselect All, Check Atomic Parts, Migrate and the Library "
    "Catalog); <b>Git</b> holds the commits of Custom (Commit Changes); <b>KiCad</b> holds the library lists of the project (Generate Tables and Restore Backup); "
    "<b>Settings</b> holds the library folder, KiCad's paths and the pins; <b>Help</b> holds the User Guide "
    "and About.</p>"
    "<table>"
    "<tr><th>Shortcut</th><th>Action</th><th>Menu</th></tr>"
    "<tr><td><code>Ctrl+I</code></td><td>Import Part</td><td>File</td></tr>"
    "<tr><td><code>Ctrl+Q</code></td><td>Exit</td><td>File</td></tr>"
    "<tr><td><code>Ctrl+Shift+R</code></td><td>Rescan Libraries</td><td>Libraries</td></tr>"
    "<tr><td><code>Ctrl+Shift+A</code></td><td>Check Atomic Parts</td><td>Libraries</td></tr>"
    "<tr><td><code>Ctrl+Shift+M</code></td><td>Migrate to Atomic Libraries</td><td>Libraries</td></tr>"
    "<tr><td><code>Ctrl+Shift+L</code></td><td>Library Catalog...</td><td>Libraries</td></tr>"
    "<tr><td><code>Ctrl+Shift+C</code></td><td>Commit Changes...</td><td>Git</td></tr>"
    "<tr><td><code>Ctrl+G</code></td><td>Generate Tables</td><td>KiCad</td></tr>"
    "<tr><td><code>Ctrl+R</code></td><td>Restore Backup</td><td>KiCad</td></tr>"
    "<tr><td><code>Ctrl+K</code></td><td>Set KiCad Footprint Path</td><td>Settings</td></tr>"
    "<tr><td><code>Ctrl+Shift+K</code></td><td>Pin Atomic Libraries in KiCad</td><td>Settings</td></tr>"
    "<tr><td><code>F1</code></td><td>Open the User Guide in its own window, which stays open beside the other windows. "
    "In the import window it opens on Importing Parts, the same as <b>" + HELP_ACTION_TEXT
    + "</b> on that window's toolbar. From the main window it goes back to the page or section you last chose, "
    "scrolled to that heading; if the guide is already open there, it is only brought to the front.</td>"
    "<td>Help</td></tr>"
    "</table>"
)

HELP_PAGES["roadmap"] = _wrap(
    "<h2>Roadmap</h2>"
    "<ul>"
    "<li><b>Grow the library collection</b> &mdash; continue adding custom symbols "
    "and footprints for new components</li>"
    "<li><b>KiCad plugin</b> &mdash; explore an Action Plugin launcher for "
    "seamless integration inside the KiCad PCB editor</li>"
    "</ul>"
    '<p>Contributions welcome on '
    '<a href="https://github.com/sylvanoMTL/kicad-lib-manager">'
    "GitHub</a>.</p>"
)


# ── TOC structure ─────────────────────────────────────────────────────

TOC_STRUCTURE: list[tuple[str, str, list[tuple[str, str]]]] = [
    # (key, label, children)
    ("overview", "Overview", []),
    ("_getting_started", "Getting Started", [
        ("installing", "Installing and Updating"),
        ("requirements", "Requirements"),
        ("how_to_run", "How to Run"),
    ]),
    ("_on_launch", "On Launch", [
        ("library_folder", "Library Folder"),
        ("kicad_detection", "KiCad Detection"),
        ("repo_scan", "Repository Scan"),
    ]),
    ("_how_to_use", "How to Use", [
        ("library_tree", "Library Tree"),
        ("selecting", "Selecting Libraries"),
        ("generating", "Generating Tables"),
        ("importing", "Importing Parts"),
        ("catalog", "Library Catalog"),
        ("git", "Git"),
        ("migrating", "Migrating to Atomic Libraries"),
        ("restoring", "Restoring Backups"),
    ]),
    ("filter", "Footprint Filter", []),
    ("shortcuts", "Keyboard Shortcuts", []),
    ("roadmap", "Roadmap", []),
]


# ── Menu outline ──────────────────────────────────────────────────────

_H2_RE = re.compile(r"<h2>")
_H3_RE = re.compile(r"<h3>(.*?)</h3>", re.DOTALL)


@dataclass(frozen=True)
class HelpEntry:
    """One row of the User Guide menu: a group, a page, or a section of a page."""

    key: str
    number: str
    label: str
    parent: str | None  # the parent entry's key, None at top level
    page: str | None  # the HELP_PAGES key this entry shows, None for a group
    anchor: str | None = None  # set for sections only

    @property
    def text(self) -> str:
        return f"{self.number} {self.label}"


def section_anchor(label: str) -> str:
    """The anchor name of a heading: lower case, every run of other characters one hyphen, ends trimmed."""
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


def page_sections(key: str) -> list[tuple[str, str]]:
    """The (anchor, label) pairs of a page's <h3> headings, in page order. The page text is the only source."""
    sections = []
    for inner in _H3_RE.findall(HELP_PAGES[key]):
        label = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", inner))).strip()
        sections.append((section_anchor(label), label))
    return sections


def help_outline() -> list[HelpEntry]:
    """Every menu row in menu order, numbered from its place: 1, 4.4, 4.4.7."""
    outline: list[HelpEntry] = []

    def add(key: str, number: str, label: str, parent: str | None, is_page: bool) -> None:
        outline.append(HelpEntry(key, number, label, parent, key if is_page else None))
        if is_page:
            for n, (anchor, section) in enumerate(page_sections(key), 1):
                outline.append(HelpEntry(f"{key}#{anchor}", f"{number}.{n}", section, key, key, anchor))

    for i, (key, label, children) in enumerate(TOC_STRUCTURE, 1):
        add(key, str(i), label, None, key in HELP_PAGES)
        for j, (child_key, child_label) in enumerate(children, 1):
            add(child_key, f"{i}.{j}", child_label, key, child_key in HELP_PAGES)
    return outline


def render_page(key: str) -> str:
    """A page's HTML with its menu number before the title and each section heading, and an anchor per section.

    The anchor is an empty named anchor before the heading text, never a wrapper around it: a wrapper would
    take the stylesheet's link colour. HELP_PAGES itself stays unnumbered.
    """
    numbers = {entry.key: entry.number for entry in help_outline()}
    page = HELP_PAGES[key]
    page = _H2_RE.sub(f"<h2>{numbers[key]} ", page, count=1)
    sections = iter(enumerate(page_sections(key), 1))

    def number_section(match: re.Match) -> str:
        n, (anchor, _label) = next(sections)
        return f'<h3><a name="{anchor}"></a>{numbers[key]}.{n} {match.group(1)}</h3>'

    return _H3_RE.sub(number_section, page)


class HelpDialog(QDialog):
    def __init__(self, parent=None, *, topic: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("User Guide — KiCad Library Manager")
        self.resize(860, 620)
        self._page_key: str | None = None  # the page the browser shows
        self._quiet = 0  # above 0 while the code, not the owner, moves the selection; such moves are not saved
        self._on_asked_topic = False  # True while a caller's topic is shown and the owner has not chosen since
        self._entries = {entry.key: entry for entry in help_outline()}

        layout = QVBoxLayout(self)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: TOC tree
        self._toc = QTreeWidget()
        self._toc.setHeaderHidden(True)
        self._toc.setMinimumWidth(200)
        self._toc.setMaximumWidth(300)
        self._menu_delegate = _MenuSelectionDelegate(self._toc)  # kept on the dialog so the Python object stays alive
        self._toc.setItemDelegate(self._menu_delegate)
        # A left press on the menu holds it: pages fold and open only after the release (see _on_topic_selected)
        self._menu_held = False
        self._fold_after_release = False
        self._menu_viewport = self._toc.viewport()  # kept so the event filter compares the same Python wrapper
        self._menu_viewport.installEventFilter(self)  # mouse events go to the viewport
        self._toc.installEventFilter(self)  # key events go to the menu itself
        self._build_toc()
        self._toc.currentItemChanged.connect(self._on_topic_selected)
        self._toc.itemClicked.connect(self._on_item_clicked)
        splitter.addWidget(self._toc)

        # Right: content browser
        self._browser = PictureBrowser()
        self._browser.setObjectName("guideBrowser")
        self._browser.setOpenExternalLinks(True)
        splitter.addWidget(self._browser)

        splitter.setSizes([240, 600])
        layout.addWidget(splitter)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)

        # Open on the asked topic, else where the owner left off; the first topic when neither is known
        if topic is None:
            self.show_remembered()
        else:
            self._quiet += 1
            try:
                if not self.show_topic(topic):
                    self._toc.setCurrentItem(self._toc.topLevelItem(0))
            finally:
                self._quiet -= 1

    def showEvent(self, event):
        super().showEvent(event)
        # Bounded by the screen's free area and moved fully inside it, however the guide is opened
        fit_window(self, self.size())
        # The browser applies a pending anchor in its own show, before this showEvent, and fit_window can then
        # narrow the guide and reflow the page under that scroll; a reused guide also keeps its old scroll.
        # A spontaneous show (restored from the taskbar) is skipped, so a page being read does not jump.
        if not event.spontaneous():
            self._show_current_heading()
            QTimer.singleShot(0, self, self._show_current_heading)

    def hideEvent(self, event):
        super().hideEvent(event)
        # A release lost while the guide closes must not leave the menu waiting. Qt still reports a button that
        # was down when the window hid, so the live button check in _on_topic_selected does not cover this path.
        self._menu_held = False
        if self._fold_after_release:
            self._fold_after_release = False
            self._sync_expansion()

    def eventFilter(self, watched, event):
        kind = event.type()
        if watched is self._menu_viewport:
            if kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick):
                # Only the left button drag-selects, so only it holds the menu
                if event.button() == Qt.MouseButton.LeftButton:
                    self._menu_held = True
            elif kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                self._menu_held = False
                if self._fold_after_release:
                    self._fold_after_release = False
                    # After the view has handled the release, so it still sees the rows where they were pressed
                    QTimer.singleShot(0, self, self._sync_expansion)
        elif watched is self._toc and kind == QEvent.Type.KeyPress:
            # A key press means the owner is using the keyboard, so a press whose release never arrived (a popup
            # or modal opened during it) must not keep the menu waiting
            self._menu_held = False
            if self._fold_after_release:
                self._fold_after_release = False
                QTimer.singleShot(0, self, self._sync_expansion)
        return super().eventFilter(watched, event)

    def show_remembered(self) -> None:
        """Show the place the owner last chose, quietly: the saved key, else its page, else the first menu item."""
        saved = load_help_topic()
        self._quiet += 1
        try:
            if saved is None or not (self.show_topic(saved) or self.show_topic(saved.partition("#")[0])):
                self._toc.setCurrentItem(self._toc.topLevelItem(0))
        finally:
            self._quiet -= 1
        self._on_asked_topic = False

    def shows_asked_topic(self) -> bool:
        """True while the guide shows a topic a caller asked for and the owner has not chosen a place since."""
        return self._on_asked_topic

    def _show_current_heading(self) -> None:
        """Bring the current menu entry's heading into view: a section to its anchor, a page to its title."""
        current = self._toc.currentItem()
        if current is None:
            return
        entry = self._entries.get(current.data(0, Qt.ItemDataRole.UserRole))
        if entry is None or entry.page is None:
            return
        if entry.anchor is not None:
            self._browser.scrollToAnchor(entry.anchor)
        else:
            self._browser.verticalScrollBar().setValue(0)

    def show_topic(self, key: str) -> bool:
        """Select the topic with this key and show its page; False (nothing changes) when there is none.

        A topic shown this way is not remembered; only the owner's own moves in the menu are.
        """
        self._quiet += 1
        try:
            stack = [self._toc.topLevelItem(i) for i in range(self._toc.topLevelItemCount())]
            while stack:
                item = stack.pop(0)
                if item.data(0, Qt.ItemDataRole.UserRole) == key:
                    self._toc.setCurrentItem(item)
                    self._sync_expansion()
                    self._toc.scrollToItem(item)
                    # The item may already be current, so no currentItemChanged runs _on_topic_selected; this is
                    # the path of show_remembered on a reused guide
                    self._show_current_heading()
                    self._on_asked_topic = True
                    return True
                stack.extend(item.child(i) for i in range(item.childCount()))
            return False
        finally:
            self._quiet -= 1

    def _build_toc(self):
        bold_font = self._toc.font()
        bold_font.setBold(True)

        items = self._items = {}
        for entry in self._entries.values():
            item = QTreeWidgetItem([entry.text])
            item.setData(0, Qt.ItemDataRole.UserRole, entry.key)
            items[entry.key] = item
            if entry.parent is None:
                item.setFont(0, bold_font)
                self._toc.addTopLevelItem(item)
            else:
                items[entry.parent].addChild(item)
        for entry in self._entries.values():
            if entry.page is None:
                items[entry.key].setExpanded(True)

    def _on_topic_selected(self, current: QTreeWidgetItem | None, _previous):
        if current is None:
            return
        entry = self._entries.get(current.data(0, Qt.ItemDataRole.UserRole))
        if entry is None:
            return
        if entry.page is None:
            # Group header without own page: show its first child
            if current.childCount() > 0:
                self._toc.setCurrentItem(current.child(0))
            return
        if entry.anchor is None or entry.page != self._page_key:
            self._browser.setHtml(render_page(entry.page))
            self._page_key = entry.page
        if entry.anchor is not None:
            self._browser.scrollToAnchor(entry.anchor)
        # Saved on every owner move, not on close: Escape and a deleted parent fire no close event
        if not self._quiet:
            save_help_topic(entry.key)
            self._on_asked_topic = False
        # Folding or opening pages moves the rows. With the left button still down, Qt's drag-select picks the row
        # now under the cursor and the wrong place is saved, so the menu waits for the release. A hold whose
        # release was lost ends here when Qt reports the button up, so keyboard moves and instant clicks fold at once.
        if self._menu_held and QGuiApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            self._fold_after_release = True
        else:
            self._menu_held = False
            self._fold_after_release = False
            QTimer.singleShot(0, self, self._sync_expansion)

    def _sync_expansion(self):
        """Open the sections of the page shown and fold the other pages' sections, so the menu stays short.

        Groups keep their state.
        """
        for entry in self._entries.values():
            if entry.page == entry.key and self._items[entry.key].childCount() > 0:
                self._items[entry.key].setExpanded(entry.key == self._page_key)

    def _on_item_clicked(self, item: QTreeWidgetItem, _column: int):
        # A click on the current item emits no currentItemChanged, so scroll back to the section here
        entry = self._entries.get(item.data(0, Qt.ItemDataRole.UserRole))
        if entry is not None and entry.anchor is not None and item is self._toc.currentItem():
            self._browser.scrollToAnchor(entry.anchor)
