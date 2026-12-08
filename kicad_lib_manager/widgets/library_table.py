import html
from collections.abc import Mapping

from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QVBoxLayout, QTreeWidget, QTreeWidgetItem,
    QLabel, QMenu, QHeaderView, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
)
from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPalette, QRegion

from ..collection import OWN_DIR
from ..models import (
    STATUS_CHANGED, STATUS_NEW, AddonScan, ChangedFootprint, Finding, ScanResult, SymbolEntry,
    SymbolLibrary, FootprintLibrary, Violation,
)
from .theme import ACCENT, AMBER, HEADING_PT

# The source key of a group header (its text is the name shown, which a catalog source takes from the catalog)
_SOURCE_ROLE = Qt.ItemDataRole.UserRole + 1
# True on every item of the read-only KiCad add-ons group (the group, its packages and their libraries)
_ADDON_ROLE = Qt.ItemDataRole.UserRole + 2
# A row's own column-0 tooltip, kept here while the tick lock shows its sentence in that place (A8, A10)
_TIP_ROLE = Qt.ItemDataRole.UserRole + 3

# The last top-level group of both trees (D-41): the libraries in KiCad's add-on folder, shown and never ticked
ADDONS_GROUP_TEXT = "KiCad add-ons"
_ADDON_TIP = (
    "Installed in KiCad's add-on folder. KiCad adds these libraries to its library lists itself, "
    "so they have no tick box."
)

_STATUS_WORD = {STATUS_NEW: "New", STATUS_CHANGED: "Changed"}
_STATUS_TIP = {
    STATUS_NEW: "New since the last Custom commit",
    STATUS_CHANGED: "Changed since the last Custom commit",
}


def _rich_tip(lines: list[str]) -> str:
    """Tooltip with one escaped line per entry, so vendor text is never read as markup."""
    return "<qt>" + "<br>".join(html.escape(line) for line in lines) + "</qt>"


class _LockedTickDelegate(QStyledItemDelegate):
    """Draws the tick box of a locked row greyed and the rest of the row as it is (A12).

    The lock is read from the widget at paint time and the delegate keeps no per-item state, so a populate, a lock
    or an unlock needs no bookkeeping here. Only the pixels inside the tick box differ from an unlocked tree.
    """

    def __init__(self, owner, parent=None):
        super().__init__(parent)
        self._owner = owner

    def greyed(self, index) -> bool:
        """True for a tick box (column 0, a row with a check state, not in the add-ons group) while the ticks are locked."""
        return bool(
            self._owner.ticks_locked()
            and index.column() == 0
            and index.data(Qt.ItemDataRole.CheckStateRole) is not None
            and not index.data(_ADDON_ROLE)
        )

    def indicator_rect(self, option: QStyleOptionViewItem, index) -> QRect:
        """The rectangle of the tick box of this row, in the coordinates of option.rect."""
        copy = QStyleOptionViewItem(option)
        self.initStyleOption(copy, index)
        widget = option.widget
        style = widget.style() if widget is not None else QApplication.style()
        return style.subElementRect(QStyle.SubElement.SE_ItemViewItemCheckIndicator, copy, widget)

    def paint(self, painter, option, index):
        if not self.greyed(index):
            super().paint(painter, option, index)
            return
        rect = self.indicator_rect(option, index)
        # Pass one: the cell as it is, except the tick box. Pass two: the cell again with the disabled look, only in the tick box.
        # (Copying the palette alone does not grey the box in the Fusion style, so the box is painted from a disabled option.)
        painter.save()
        painter.setClipRegion(QRegion(option.rect).subtracted(QRegion(rect)), Qt.ClipOperation.IntersectClip)
        super().paint(painter, option, index)
        painter.restore()
        painter.save()
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        disabled = QStyleOptionViewItem(option)
        disabled.state &= ~QStyle.StateFlag.State_Enabled
        disabled.palette.setCurrentColorGroup(QPalette.ColorGroup.Disabled)
        super().paint(painter, disabled, index)
        painter.restore()


class LibraryTableWidget(QWidget):
    # (library rel_path, symbol name) of a marked symbol row the user double-clicked
    symbol_activated = Signal(str, str)
    # (kind, library rel_path) of a library row the user asked to rescan; kind is "symbol" or "footprint"
    library_rescan_requested = Signal(str, str)
    # (library rel_path, part name) of a part row of Custom the user asked to delete from the right-click menu (D-13)
    delete_part_requested = Signal(str, str)
    # The selection of the Symbols tree changed (the main window decides Libraries > Delete Part... from it)
    part_selection_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._library_rescan_enabled = True
        # The state of the Delete Part... entry of the right-click menu: the one of the menu item (rules 4 to 7)
        self._delete_part_enabled = True
        self._delete_part_tip = ""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Left: Symbols
        sym_col = QVBoxLayout()
        # The heading row: the label first, then whatever the window adds beside it (Select All, Deselect All)
        self._sym_heading = QHBoxLayout()
        self._sym_heading.setContentsMargins(0, 0, 0, 0)
        sym_label = QLabel("Symbols")
        sym_label.setObjectName("symbolsHeading")
        sym_label.setFont(self._heading_font())
        self._sym_heading.addWidget(sym_label)
        self._sym_heading.addStretch()
        sym_col.addLayout(self._sym_heading)
        self._sym_tree = QTreeWidget()
        self._sym_tree.setObjectName("symbolTree")
        self._sym_tree.setHeaderLabels(["Library Name", "Source", "Linked Footprints", "Status"])
        sym_header = self._sym_tree.header()
        sym_header.setStretchLastSection(False)
        sym_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        sym_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        sym_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        sym_header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._sym_tree.setColumnWidth(0, 240)
        self._sym_tree.setColumnWidth(1, 100)
        self._sym_tree.setAlternatingRowColors(True)
        self._sym_tree.setRootIsDecorated(True)
        self._sym_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._sym_tree.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self._sym_tree, pos)
        )
        sym_col.addWidget(self._sym_tree)
        layout.addLayout(sym_col, stretch=1)

        # Right: Footprints
        fp_col = QVBoxLayout()
        self._fp_label = QLabel("Footprints")
        self._fp_label.setObjectName("footprintsHeading")
        self._fp_label.setFont(self._heading_font())
        fp_col.addWidget(self._fp_label)
        self._fp_tree = QTreeWidget()
        self._fp_tree.setObjectName("footprintTree")
        self._fp_tree.setHeaderLabels(["Library Name", "Source", "Status"])
        fp_header = self._fp_tree.header()
        fp_header.setStretchLastSection(False)
        fp_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        fp_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        fp_header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._fp_tree.setColumnWidth(0, 240)
        self._fp_tree.setColumnWidth(1, 100)
        self._fp_tree.setAlternatingRowColors(True)
        self._fp_tree.setRootIsDecorated(True)
        self._fp_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._fp_tree.customContextMenuRequested.connect(
            lambda pos: self._show_context_menu(self._fp_tree, pos)
        )
        fp_col.addWidget(self._fp_tree)
        layout.addLayout(fp_col, stretch=1)

        self._sym_libs: list[SymbolLibrary] = []
        self._fp_libs: list[FootprintLibrary] = []
        self._sym_items: dict[str, QTreeWidgetItem] = {}  # rel_path -> item
        self._fp_items: dict[str, QTreeWidgetItem] = {}  # rel_path -> item
        self._updating = False
        self._addons: AddonScan | None = None  # the read-only group, kept across populate
        # The tick lock (A8): while set, no tick can be changed by the user; the sentence is the tooltip of the tick column
        self._ticks_locked = False
        self._ticks_tip = ""

        # The tick column of each tree draws its tick boxes greyed while the ticks are locked (A12)
        self._sym_tick_delegate = _LockedTickDelegate(self, self._sym_tree)
        self._fp_tick_delegate = _LockedTickDelegate(self, self._fp_tree)
        self._sym_tree.setItemDelegateForColumn(0, self._sym_tick_delegate)
        self._fp_tree.setItemDelegateForColumn(0, self._fp_tick_delegate)

        self._sym_tree.itemChanged.connect(self._on_sym_item_changed)
        self._sym_tree.itemSelectionChanged.connect(self.part_selection_changed)
        self._sym_tree.itemDoubleClicked.connect(self._on_sym_item_double_clicked)
        self._fp_tree.itemChanged.connect(self._on_fp_item_changed)

    def add_symbols_heading_widget(self, widget: QWidget) -> None:
        """Put a widget on the Symbols heading row, after the label and the widgets added before it."""
        self._sym_heading.insertWidget(self._sym_heading.count() - 1, widget)
        # Keep the two trees level: the Footprints heading is as tall as the Symbols row
        self._fp_label.setMinimumHeight(max(self._fp_label.minimumHeight(), widget.sizeHint().height()))

    def set_ticks_locked(self, locked: bool, tip: str = "") -> None:
        """Lock the tick boxes of both trees, or give them back (A8).

        A locked group or library row loses ItemIsUserCheckable, which Qt reads for mouse clicks, the Space key and
        double-clicks alike; the rows stay enabled, so the trees still scroll, expand, select and keep their menu, and
        the tick-column delegate draws the tick boxes greyed (A12) while names, sources and status keep their
        colours. Code still sets ticks (a read-back, Select All of the window, a rescan), and
        neither locking nor unlocking changes a tick or runs the footprint sync. tip is the tooltip of the tick
        column (the header and every group and library row) while locked.
        """
        if (locked, tip) == (self._ticks_locked, self._ticks_tip):
            return  # the window asks on every keystroke of the project box
        self._ticks_locked = locked
        self._ticks_tip = tip
        self._apply_tick_lock()

    def ticks_locked(self) -> bool:
        return self._ticks_locked

    def _apply_tick_lock(self) -> None:
        """Bring every group and library row of both trees to the stored lock state (the add-on group is never touched).

        Both viewports are repainted so the tick boxes turn greyed or normal at once.
        """
        locked = self._ticks_locked
        previous = self._updating
        self._updating = True  # a flag or tooltip change must not run the item-changed handlers
        try:
            for tree in (self._sym_tree, self._fp_tree):
                tree.headerItem().setToolTip(0, self._ticks_tip if locked else "")
                for index in range(tree.topLevelItemCount()):
                    group = tree.topLevelItem(index)
                    if group.data(0, _ADDON_ROLE):
                        continue
                    self._lock_row(group, locked)
                    for child_index in range(group.childCount()):
                        child = group.child(child_index)
                        if isinstance(child.data(0, Qt.ItemDataRole.UserRole), (SymbolLibrary, FootprintLibrary)):
                            self._lock_row(child, locked)
                tree.viewport().update()  # the tick-column delegate reads the lock when it paints
        finally:
            self._updating = previous

    def _lock_row(self, item: QTreeWidgetItem, locked: bool) -> None:
        if locked:
            if item.data(0, _TIP_ROLE) is None:
                item.setData(0, _TIP_ROLE, item.toolTip(0))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
            item.setToolTip(0, self._ticks_tip)
            return
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        kept = item.data(0, _TIP_ROLE)
        if kept is not None:
            item.setToolTip(0, kept)
            item.setData(0, _TIP_ROLE, None)

    @staticmethod
    def _heading_font() -> QFont:
        font = QFont()
        font.setPointSize(HEADING_PT)
        font.setBold(True)
        return font

    def focus_symbols(self):
        """Give the Symbols tree the keyboard focus with its first row current, so selecting can start at once."""
        first = self._sym_tree.topLevelItem(0)
        if first is not None:
            self._sym_tree.setCurrentItem(first)
        self._sym_tree.setFocus()

    def populate(self, scan_result: ScanResult, source_names: Mapping[str, str] | None = None):
        """Fill both trees; source_names maps a source to the name shown for it (the source itself when absent)."""
        previous = self._updating
        self._updating = True
        try:
            self._populate_trees(scan_result, source_names or {})
        finally:
            self._updating = previous

    def _populate_trees(self, scan_result: ScanResult, source_names: Mapping[str, str]):
        self._sym_tree.clear()
        self._fp_tree.clear()
        self._sym_items.clear()
        self._fp_items.clear()
        self._sym_libs = scan_result.symbol_libs
        self._fp_libs = scan_result.footprint_libs

        sources = sorted(set(
            [lib.source for lib in self._sym_libs] +
            [lib.source for lib in self._fp_libs]
        ))

        warn_icon = self.style().standardIcon(
            self.style().StandardPixmap.SP_MessageBoxWarning
        )
        info_icon = self.style().standardIcon(
            self.style().StandardPixmap.SP_MessageBoxInformation
        )

        bold_font = self._sym_tree.font()
        bold_font.setBold(True)

        # Populate symbols
        for source in sources:
            shown = source_names.get(source, source)
            group = QTreeWidgetItem([shown])
            group.setData(0, _SOURCE_ROLE, source)
            group.setFlags(group.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
            group.setCheckState(0, Qt.CheckState.Unchecked)
            group.setFont(0, bold_font)
            self._sym_tree.addTopLevelItem(group)

            for lib in self._sym_libs:
                if lib.source != source:
                    continue
                fp_text = ", ".join(
                    f"{r.library_name}:{r.footprint_name}" for r in lib.footprint_refs
                )
                has_missing = any(not r.found_in_repo for r in lib.footprint_refs)
                state = Qt.CheckState.Checked if lib.selected else Qt.CheckState.Unchecked
                failing = sum(1 for e in lib.symbols if e.failing) if lib.atomic else 0
                count_text = f"{failing} of {len(lib.symbols)} fail"
                count_tip = f"{failing} of {len(lib.symbols)} symbols fail the atomic check"
                if lib.collision_peers:
                    status = "Collision"
                elif lib.check_problem:
                    status = "Could not check"
                elif failing:
                    status = count_text
                elif has_missing:
                    status = "Missing FP"
                elif lib.atomic and not lib.symbols:
                    status = "No symbols"
                else:
                    status = "OK"

                item = QTreeWidgetItem([lib.nickname, shown, fp_text, status])
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, state)
                item.setData(0, Qt.ItemDataRole.UserRole, lib)
                if lib.collision_peers or has_missing or failing or lib.check_problem:
                    item.setIcon(3, warn_icon)
                    orange = QBrush(QColor(AMBER))
                    for col in range(item.columnCount()):
                        item.setForeground(col, orange)
                if lib.collision_peers:
                    tip = self._collision_tip(lib)
                    if has_missing:
                        tip += "; Missing FP"
                    if failing:
                        tip += "; " + count_tip
                    item.setToolTip(0, tip)
                    item.setToolTip(3, tip)
                elif lib.check_problem:
                    item.setToolTip(3, _rich_tip([lib.check_problem]))
                elif failing:
                    item.setToolTip(3, count_tip)
                else:
                    item.setToolTip(3, status)
                for entry in lib.symbols:
                    item.addChild(self._make_symbol_row(entry, warn_icon, info_icon))
                group.addChild(item)
                # Spanning only takes effect once the row is in the tree
                self._span_problem_rows(item)
                self._sym_items[lib.rel_path] = item
                # Open only libraries that have something to look at (the item must be in the tree first);
                # symbol rows stay collapsed so the library shows its component list
                if any(e.failing or e.status for e in lib.symbols):
                    item.setExpanded(True)

            group.setExpanded(True)

        # Populate footprints
        for source in sources:
            shown = source_names.get(source, source)
            group = QTreeWidgetItem([shown])
            group.setData(0, _SOURCE_ROLE, source)
            group.setFlags(group.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
            group.setCheckState(0, Qt.CheckState.Unchecked)
            group.setFont(0, bold_font)
            self._fp_tree.addTopLevelItem(group)

            for lib in self._fp_libs:
                if lib.source != source:
                    continue
                state = Qt.CheckState.Checked if lib.selected else Qt.CheckState.Unchecked
                item = QTreeWidgetItem([
                    lib.nickname, shown, "Collision" if lib.collision_peers else "OK"
                ])
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(0, state)
                item.setData(0, Qt.ItemDataRole.UserRole, lib)
                if lib.collision_peers:
                    item.setIcon(2, warn_icon)
                    orange = QBrush(QColor(AMBER))
                    for col in range(item.columnCount()):
                        item.setForeground(col, orange)
                    tip = self._collision_tip(lib)
                    item.setToolTip(0, tip)
                    item.setToolTip(2, tip)
                else:
                    item.setToolTip(2, "OK")
                for fp in lib.changed:
                    item.addChild(self._make_footprint_row(fp))
                group.addChild(item)
                self._fp_items[lib.rel_path] = item
                if lib.changed:
                    item.setExpanded(True)

            group.setExpanded(True)

        # Render the selected flags as given; footprint selection is never recomputed here
        self._append_addons()
        # The rows above are made checkable; a scan that ends while the ticks are locked leaves them locked
        if self._ticks_locked:
            self._apply_tick_lock()

    def set_addons(self, scan: AddonScan | None):
        """Show the libraries of KiCad's add-on folder as the last group of both trees, or take the group away.

        Only that group is rebuilt; the rows of the scan result, their check boxes and the selection stay as they
        are. The group is read-only (D-41): no item of it can be ticked and no selection code reads it.
        """
        self._addons = scan
        previous = self._updating
        self._updating = True
        try:
            for tree in (self._sym_tree, self._fp_tree):
                for index in reversed(range(tree.topLevelItemCount())):
                    if tree.topLevelItem(index).data(0, _ADDON_ROLE):
                        tree.takeTopLevelItem(index)
            self._append_addons()
        finally:
            self._updating = previous

    def _append_addons(self):
        """Append the stored add-on group to both trees (a tree gets it only when a package holds a library of its kind)."""
        scan = self._addons
        if scan is None:
            return
        warn_icon = self.style().standardIcon(self.style().StandardPixmap.SP_MessageBoxWarning)
        bold_font = self._sym_tree.font()
        bold_font.setBold(True)
        for tree, kind in ((self._sym_tree, "symbol"), (self._fp_tree, "footprint")):
            packages = [
                (package, package.symbol_libs if kind == "symbol" else package.footprint_libs)
                for package in scan.packages
            ]
            packages = [(package, libs) for package, libs in packages if libs]
            packages.sort(key=lambda pair: pair[0].name.casefold())
            if not packages:
                continue
            group = self._addon_item([ADDONS_GROUP_TEXT], bold_font)
            tree.addTopLevelItem(group)
            for package, libs in packages:
                package_item = self._addon_item([package.name], bold_font)
                group.addChild(package_item)
                for lib in libs:
                    package_item.addChild(self._addon_library_row(lib, package.name, kind, warn_icon))
                package_item.setExpanded(True)
            group.setExpanded(True)

    @staticmethod
    def _addon_item(texts: list[str], font: QFont | None = None) -> QTreeWidgetItem:
        """An item of the add-on group: marked as such, with no check box and no check state."""
        item = QTreeWidgetItem(texts)
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable & ~Qt.ItemFlag.ItemIsAutoTristate)
        item.setData(0, _ADDON_ROLE, True)
        item.setToolTip(0, _ADDON_TIP)
        if font is not None:
            item.setFont(0, font)
        return item

    @staticmethod
    def _addon_library_row(lib, package_name: str, kind: str, warn_icon) -> QTreeWidgetItem:
        """One library of the add-on group, shown like a normal row: its links and its status, amber when a link is broken."""
        if kind == "symbol":
            fp_text = ", ".join(f"{r.library_name}:{r.footprint_name}" for r in lib.footprint_refs)
            has_missing = any(not r.found_in_repo for r in lib.footprint_refs)
            status = "Missing FP" if has_missing else "OK"
            item = LibraryTableWidget._addon_item([lib.nickname, package_name, fp_text, status])
            status_column = 3
        else:
            has_missing = False
            status = "OK"
            item = LibraryTableWidget._addon_item([lib.nickname, package_name, status])
            status_column = 2
        item.setData(0, Qt.ItemDataRole.UserRole, lib)
        item.setToolTip(status_column, status)
        if has_missing:
            item.setIcon(status_column, warn_icon)
            LibraryTableWidget._colour_row(item, AMBER)
        return item

    @staticmethod
    def _make_symbol_row(entry: SymbolEntry, warn_icon, info_icon) -> QTreeWidgetItem:
        """Child row for one symbol: inert for selection, marked when new, changed or failing."""
        count = len(entry.violations)
        parts = []
        if entry.status in _STATUS_WORD:
            parts.append(_STATUS_WORD[entry.status])
        if count:
            parts.append("1 rule" if count == 1 else f"{count} rules")
        child = QTreeWidgetItem([entry.name, "", "", " · ".join(parts) or "OK"])
        child.setFlags(child.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        child.setData(0, Qt.ItemDataRole.UserRole, entry)
        # A failing symbol keeps the warning styling even when it is also new or changed
        if entry.failing:
            child.setIcon(3, warn_icon)
            LibraryTableWidget._colour_row(child, AMBER)
        elif entry.status in _STATUS_WORD:
            LibraryTableWidget._colour_row(child, ACCENT)
        lines = [v.text for v in entry.violations] + [f.text for f in entry.findings]
        if entry.status in _STATUS_TIP:
            lines.append(_STATUS_TIP[entry.status])
        if lines:
            tip = _rich_tip(lines)
            child.setToolTip(0, tip)
            child.setToolTip(3, tip)
        # One display-only row per broken rule, texts unchanged (G-09-1, D-01)
        for violation in entry.violations:
            child.addChild(LibraryTableWidget._make_problem_row(
                violation.text, violation, warn_icon, AMBER))
        # Then one plain row per note (leftover data, unknown manufacturer, ...)
        for finding in entry.findings:
            child.addChild(LibraryTableWidget._make_problem_row(
                finding.text, finding, info_icon, None))
        return child

    @staticmethod
    def _span_problem_rows(lib_item: QTreeWidgetItem) -> None:
        """Let problem and note rows use the full row width instead of the name column."""
        for i in range(lib_item.childCount()):
            symbol_row = lib_item.child(i)
            for j in range(symbol_row.childCount()):
                symbol_row.child(j).setFirstColumnSpanned(True)

    @staticmethod
    def _make_problem_row(text: str, data, icon, colour: str | None) -> QTreeWidgetItem:
        """Row for one broken rule or note under a symbol: display only, never checkable."""
        row = QTreeWidgetItem([text])
        row.setFlags(row.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        row.setData(0, Qt.ItemDataRole.UserRole, data)
        row.setIcon(0, icon)
        if colour is not None:
            LibraryTableWidget._colour_row(row, colour)
        row.setToolTip(0, _rich_tip([text]))
        return row

    @staticmethod
    def _make_footprint_row(fp: ChangedFootprint) -> QTreeWidgetItem:
        """Child row for one new or changed footprint: highlighted, inert for selection."""
        child = QTreeWidgetItem([fp.name, "", _STATUS_WORD.get(fp.status, "")])
        child.setFlags(child.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        child.setData(0, Qt.ItemDataRole.UserRole, fp)
        LibraryTableWidget._colour_row(child, ACCENT)
        if fp.status in _STATUS_TIP:
            tip = _rich_tip([_STATUS_TIP[fp.status]])
            child.setToolTip(0, tip)
            child.setToolTip(2, tip)
        return child

    @staticmethod
    def _colour_row(item: QTreeWidgetItem, colour: str) -> None:
        brush = QBrush(QColor(colour))
        for col in range(item.columnCount()):
            item.setForeground(col, brush)

    def reveal(self, sym_rel_path: str | None, fp_rel_path: str | None) -> None:
        """Expand, make current and scroll to the rows of one library in both trees; check states are not touched (D-16)"""
        previous = self._updating
        self._updating = True
        try:
            for tree, items, rel_path in (
                (self._sym_tree, self._sym_items, sym_rel_path),
                (self._fp_tree, self._fp_items, fp_rel_path),
            ):
                item = items.get(rel_path) if rel_path is not None else None
                if item is None:
                    continue
                parent = item.parent()
                if parent is not None:
                    parent.setExpanded(True)
                tree.setCurrentItem(item)
                tree.scrollToItem(item)
        finally:
            self._updating = previous

    def _on_sym_item_changed(self, item: QTreeWidgetItem, column: int):
        if self._updating or column != 0 or item.data(0, _ADDON_ROLE):
            return

        # Update selected state for the changed item (and children if group)
        lib = item.data(0, Qt.ItemDataRole.UserRole)
        # Symbol rows and their problem and note rows are display only; only library
        # rows and top-level group headers may change what gets selected
        if not isinstance(lib, SymbolLibrary) and item.parent() is not None:
            return
        checked_libs: list[SymbolLibrary] = []
        if isinstance(lib, SymbolLibrary):
            lib.selected = item.checkState(0) == Qt.CheckState.Checked
            source = lib.source
            checked_libs = [lib] if lib.selected else []
        else:
            # Group header changed — update all children
            source = item.data(0, _SOURCE_ROLE)  # the header shows a name; its source key is in the role
            for i in range(item.childCount()):
                child = item.child(i)
                child_lib = child.data(0, Qt.ItemDataRole.UserRole)
                if isinstance(child_lib, SymbolLibrary):
                    child_lib.selected = child.checkState(0) == Qt.CheckState.Checked
                    if child_lib.selected:
                        checked_libs.append(child_lib)

        # A checked library displaces every same-nickname peer (an earlier
        # library of this change may already have displaced a later one)
        peer_sources: set[str] = set()
        for checked in checked_libs:
            if checked.selected:
                peer_sources |= self._uncheck_peers(checked, self._sym_items)

        # Recalculate footprints for the changed source and for sources that lost a
        # peer; the displaced sources go first so the footprints the new library
        # wants are no longer held back by a peer that is about to be released
        for peer_source in sorted(peer_sources - {source}):
            self._sync_footprint_selection(peer_source)
        self._sync_footprint_selection(source)

    def _on_sym_item_double_clicked(self, item: QTreeWidgetItem, column: int):
        """Hand a symbol row, or one of its problem and note rows, to the check dialog."""
        entry = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(entry, (Violation, Finding)):
            # A problem or note row stands for its parent symbol (D-12)
            item = item.parent()
            if item is None:
                return
            entry = item.data(0, Qt.ItemDataRole.UserRole)
        parent = item.parent()
        if not isinstance(entry, SymbolEntry) or parent is None:
            return
        lib = parent.data(0, Qt.ItemDataRole.UserRole)
        if not isinstance(lib, SymbolLibrary):
            return
        if entry.violations or entry.findings:
            self.symbol_activated.emit(lib.rel_path, entry.name)

    def _collision_tip(self, lib) -> str:
        return f"Same nickname as {', '.join(lib.collision_peers)}; only one can be selected"

    def _peer_selected(self, lib, items: dict[str, QTreeWidgetItem]) -> bool:
        """True when any same-nickname peer of lib is currently selected."""
        for peer_path in lib.collision_peers:
            peer_item = items.get(peer_path)
            if peer_item is None:
                continue
            peer_lib = peer_item.data(0, Qt.ItemDataRole.UserRole)
            if peer_lib is not None and peer_lib.selected:
                return True
        return False

    def _uncheck_peers(self, lib, items: dict[str, QTreeWidgetItem]) -> set[str]:
        """Uncheck every selected peer of lib (item and model flag).

        Returns the sources of the peers that were unchecked.
        """
        sources: set[str] = set()
        previous = self._updating
        self._updating = True
        try:
            for peer_path in lib.collision_peers:
                peer_item = items.get(peer_path)
                if peer_item is None:
                    continue
                peer_lib = peer_item.data(0, Qt.ItemDataRole.UserRole)
                if peer_lib is None:
                    continue
                if peer_lib.selected or peer_item.checkState(0) != Qt.CheckState.Unchecked:
                    peer_item.setCheckState(0, Qt.CheckState.Unchecked)
                    peer_lib.selected = False
                    sources.add(peer_lib.source)
        finally:
            self._updating = previous
        return sources

    def _sync_footprint_selection(self, source: str):
        """Recalculate footprint check states for a given source.

        Only footprints belonging to the affected source are updated.
        A footprint is selected if at least one selected symbol of the same
        source references it and no same-nickname peer footprint is selected.
        """
        needed = set()
        for lib in self._sym_libs:
            if lib.source == source and lib.selected:
                for ref in lib.footprint_refs:
                    needed.add(ref.library_name)

        previous = self._updating
        self._updating = True
        try:
            for fp_item in self._fp_items.values():
                fp_lib = fp_item.data(0, Qt.ItemDataRole.UserRole)
                if not fp_lib or fp_lib.source != source:
                    continue  # Only manage footprints from the affected source
                should_check = (
                    fp_lib.nickname in needed
                    and not self._peer_selected(fp_lib, self._fp_items)
                )
                state = Qt.CheckState.Checked if should_check else Qt.CheckState.Unchecked
                fp_item.setCheckState(0, state)
                fp_lib.selected = should_check
        finally:
            self._updating = previous

    def _on_fp_item_changed(self, item: QTreeWidgetItem, column: int):
        if self._updating or column != 0 or item.data(0, _ADDON_ROLE):
            return
        lib = item.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(lib, FootprintLibrary):
            lib.selected = item.checkState(0) == Qt.CheckState.Checked
            if lib.selected:
                self._uncheck_peers(lib, self._fp_items)

    def set_library_rescan_enabled(self, enabled: bool):
        """Enable or disable "Rescan this library" (off while a scan runs)."""
        self._library_rescan_enabled = enabled

    def set_delete_part_state(self, enabled: bool, tip: str = ""):
        """Set the Delete Part... entry of the right-click menu to the state of Libraries > Delete Part... (rules 4 to 7)."""
        self._delete_part_enabled = enabled
        self._delete_part_tip = tip

    @staticmethod
    def _custom_part(item: QTreeWidgetItem | None) -> tuple[str, str] | None:
        """(library rel_path, part name) when the item is a part row of a library of Custom, else None.

        Only a part row qualifies (its data is a SymbolEntry under a symbol library of the own folder): source
        groups, library rows, problem rows, Wurth, ThirdParty and the read-only KiCad add-ons never do (D-13).
        """
        if item is None or item.data(0, _ADDON_ROLE):
            return None
        entry = item.data(0, Qt.ItemDataRole.UserRole)
        parent = item.parent()
        lib = parent.data(0, Qt.ItemDataRole.UserRole) if parent is not None else None
        if not isinstance(entry, SymbolEntry) or not isinstance(lib, SymbolLibrary):
            return None
        if parent.data(0, _ADDON_ROLE) or lib.source != OWN_DIR:
            return None
        return lib.rel_path, entry.name

    def selected_part(self) -> tuple[str, str] | None:
        """(library rel_path, part name) of the one selected part row of Custom in the Symbols tree; None for anything else."""
        selected = self._sym_tree.selectedItems()
        if len(selected) != 1:
            return None
        return self._custom_part(selected[0])

    def _build_context_menu(self, tree: QTreeWidget, item: QTreeWidgetItem | None) -> QMenu:
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        menu.addAction("Expand All", tree.expandAll).setObjectName("actExpandAll")
        menu.addAction("Collapse All", tree.collapseAll).setObjectName("actCollapseAll")
        lib = item.data(0, Qt.ItemDataRole.UserRole) if item is not None else None
        part = self._custom_part(item) if tree is self._sym_tree else None
        if part is not None:
            menu.addSeparator()
            delete = menu.addAction("Delete Part...")
            delete.setObjectName("actDeletePart")
            delete.setEnabled(self._delete_part_enabled)
            if self._delete_part_tip:
                delete.setToolTip(self._delete_part_tip)
                delete.setStatusTip(self._delete_part_tip)
            delete.triggered.connect(lambda _checked=False, p=part: self.delete_part_requested.emit(*p))
        # Library rows only: source group rows, symbol rows and problem rows hold other data; the add-on
        # group is read-only, so its libraries are never rescanned from here
        if isinstance(lib, (SymbolLibrary, FootprintLibrary)) and not item.data(0, _ADDON_ROLE):
            kind = "symbol" if isinstance(lib, SymbolLibrary) else "footprint"
            rel_path = lib.rel_path
            menu.addSeparator()
            action = menu.addAction("Rescan this library")
            action.setObjectName("actRescanLibrary")
            action.setEnabled(self._library_rescan_enabled)
            action.triggered.connect(
                lambda _checked=False: self.library_rescan_requested.emit(kind, rel_path)
            )
        return menu

    def _show_context_menu(self, tree: QTreeWidget, pos):
        menu = self._build_context_menu(tree, tree.itemAt(pos))
        menu.exec(tree.viewport().mapToGlobal(pos))

    def select_all(self):
        self._set_all_check_state(Qt.CheckState.Checked)

    def deselect_all(self):
        self._set_all_check_state(Qt.CheckState.Unchecked)

    def _set_all_check_state(self, state: Qt.CheckState):
        selected = state == Qt.CheckState.Checked

        # Block signals to prevent stray itemChanged
        self._sym_tree.blockSignals(True)
        self._fp_tree.blockSignals(True)

        try:
            # Start from a clean slate so the outcome never depends on the old selection
            for i in range(self._sym_tree.topLevelItemCount()):
                group = self._sym_tree.topLevelItem(i)
                if group.data(0, _ADDON_ROLE):
                    continue
                group.setCheckState(0, Qt.CheckState.Unchecked)
                for j in range(group.childCount()):
                    child = group.child(j)
                    child.setCheckState(0, Qt.CheckState.Unchecked)
                    lib = child.data(0, Qt.ItemDataRole.UserRole)
                    if lib:
                        lib.selected = False
            for fp_item in self._fp_items.values():
                fp_item.setCheckState(0, Qt.CheckState.Unchecked)
                fp_lib = fp_item.data(0, Qt.ItemDataRole.UserRole)
                if fp_lib:
                    fp_lib.selected = False

            # Check symbols in tree order (sources sorted, Custom first); a collided
            # library is only checked while none of its peers is selected
            if selected:
                for i in range(self._sym_tree.topLevelItemCount()):
                    group = self._sym_tree.topLevelItem(i)
                    if group.data(0, _ADDON_ROLE):
                        continue
                    for j in range(group.childCount()):
                        child = group.child(j)
                        lib = child.data(0, Qt.ItemDataRole.UserRole)
                        if lib and not self._peer_selected(lib, self._sym_items):
                            child.setCheckState(0, Qt.CheckState.Checked)
                            lib.selected = True
        finally:
            self._sym_tree.blockSignals(False)
            self._fp_tree.blockSignals(False)

        # Footprints are driven by the symbol filter
        sources = sorted(set(lib.source for lib in self._fp_libs))
        for source in sources:
            self._sync_footprint_selection(source)
