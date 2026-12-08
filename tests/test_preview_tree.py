"""PreviewTree rendering (plan 05-06, D-07): colours, glyphs, Heading headers, stable rebuilds, copy, activation."""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QFontMetrics, QGuiApplication, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QHeaderView

from kicad_lib_manager.importer.preview import PreviewRow, PreviewSection
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.preview_tree import ITEM_SHARE, MIN_COLUMN_WIDTH, PreviewTree


def _file(text, detail, glyph, tone):
    return PreviewRow(text=text, detail=detail, glyph=glyph, tone=tone, kind="file")


def _sections():
    files = PreviewSection("Files", (
        _file("+ Custom/3DModels/A.stp", "new, 1.0 KiB", "+", "success"),
        _file("~ Custom/Symbols/L.kicad_sym", "modified", "~", "default"),
        _file("= Custom/Footprints/L.pretty/FP.kicad_mod", "unchanged", "=", "muted"),
    ))
    issues = PreviewSection("Issues", (
        PreviewRow(text="✖ bad", glyph="✖", tone="error", kind="issue"),
        PreviewRow(text="⚠ careful", glyph="⚠", tone="warning", kind="issue"),
    ))
    return (files, issues)


def _many(name, count):
    return PreviewSection(name, tuple(
        PreviewRow(text=f"+ row {i}", detail="new", glyph="+", tone="success", kind="file") for i in range(count)
    ))


@pytest.fixture
def tree(qtbot):
    widget = PreviewTree()
    qtbot.addWidget(widget)
    return widget


def _child(tree, section, index):
    return tree.topLevelItem(section).child(index)


def _color(item, column=0):
    return item.foreground(column).color().name().upper()


def test_render_headers_and_tones(tree):
    tree.render(_sections())
    assert [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())] == ["Files (3)", "Issues (2)"]

    for i in range(tree.topLevelItemCount()):
        header = tree.topLevelItem(i)
        for column in (0, 1):
            assert header.background(column).color().name().upper() == QColor(theme.SURFACE_HEADER).name().upper()
        assert header.font(0).bold()
        assert header.font(0).pointSize() == theme.HEADING_PT

    new, modified, same = (_child(tree, 0, i) for i in range(3))
    assert _color(new) == theme.SUCCESS and new.font(0).bold()
    assert modified.font(0).bold()
    assert _color(same) == theme.MUTED and not same.font(0).bold()
    error, warning = (_child(tree, 1, i) for i in range(2))
    assert _color(error) == theme.ERROR
    assert _color(warning) == theme.AMBER
    # Plain text: markup in a vendor name is never interpreted
    assert new.text(0) == "+ Custom/3DModels/A.stp" and new.text(1) == "new, 1.0 KiB"


def test_conflict_choice_is_amber_bold_in_the_detail_column(tree):
    conflicts = PreviewSection("Conflicts", (
        PreviewRow(text="footprint FP", detail="Needs a choice", tone="warning", kind="conflict", key="k"),
        PreviewRow(text="symbol S", detail="Overwrite", kind="conflict", key="s"),
    ))
    tree.render((conflicts,))
    open_row, settled = _child(tree, 0, 0), _child(tree, 0, 1)
    assert _color(open_row, 1) == theme.AMBER and open_row.font(1).bold()
    assert not settled.font(1).bold()


def test_rewrite_detail_is_monospace(tree):
    rewrites = PreviewSection("Path rewrites", (
        PreviewRow(text="Footprint", detail="(none) → L:FP", kind="rewrite"),
    ))
    tree.render((rewrites,))
    item = _child(tree, 0, 0)
    assert item.font(1).family() == theme.MONO_FAMILY
    assert item.font(0).family() != theme.MONO_FAMILY


def test_render_restores_expand_and_scroll(qtbot, tree):
    tree.resize(520, 240)
    tree.show()
    qtbot.waitExposed(tree)
    tree.render((_many("Files", 120), _many("Issues", 40)))
    tree.topLevelItem(1).setExpanded(False)
    bar = tree.verticalScrollBar()
    assert bar.maximum() > 60
    bar.setValue(60)

    tree.render((_many("Files", 120), _many("Conflicts", 3), _many("Issues", 40)))
    assert tree.topLevelItem(0).isExpanded()
    assert tree.topLevelItem(1).text(0) == "Conflicts (3)" and tree.topLevelItem(1).isExpanded()
    assert not tree.topLevelItem(2).isExpanded()
    assert bar.value() == 60

    # A shorter tree clamps the restored value to the new maximum
    tree.render((_many("Files", 2),))
    assert bar.value() <= bar.maximum()


def test_tree_no_horizontal_scroll_and_elide(tree):
    tree.render(_sections())
    assert tree.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert tree.textElideMode() == Qt.TextElideMode.ElideMiddle
    assert tree.alternatingRowColors()
    assert tree.wordWrap()
    assert [tree.headerItem().text(i) for i in range(2)] == ["Item", "Detail"]
    for section in range(tree.topLevelItemCount()):
        for index in range(tree.topLevelItem(section).childCount()):
            row = _child(tree, section, index)
            assert row.toolTip(0) == row.text(0)
            assert row.toolTip(1) == row.text(1)


def test_ctrl_c_copies_row(tree):
    tree.render(_sections())
    tree.show()
    row = _child(tree, 0, 0)
    tree.setCurrentItem(row)
    QGuiApplication.clipboard().setText("")
    QTest.keySequence(tree, QKeySequence(QKeySequence.StandardKey.Copy))
    assert QGuiApplication.clipboard().text() == "+ Custom/3DModels/A.stp\tnew, 1.0 KiB"


def test_row_activated_on_double_click_and_enter(tree):
    tree.render(_sections())
    tree.show()
    seen = []
    tree.row_activated.connect(seen.append)

    row = _child(tree, 0, 1)
    tree.itemDoubleClicked.emit(row, 0)
    assert len(seen) == 1 and seen[0].text == "~ Custom/Symbols/L.kicad_sym"

    tree.itemDoubleClicked.emit(tree.topLevelItem(0), 0)
    assert len(seen) == 1

    seen.clear()
    tree.setCurrentItem(_child(tree, 1, 0))
    QTest.keyClick(tree, Qt.Key.Key_Return)
    assert [r.text for r in seen] == ["✖ bad"]

    seen.clear()
    tree.setCurrentItem(tree.topLevelItem(1))
    QTest.keyClick(tree, Qt.Key.Key_Return)
    assert seen == []


def test_tree_rows_are_not_editable(tree):
    tree.render(_sections())
    assert tree.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers


# -- Columns (plan 07-11, G-07-7): Item is draggable, Detail fills the rest ------------------------------


def _wide(length=300):
    return PreviewSection("Field changes", (
        PreviewRow(text="Check_prices", detail="x" * length, kind="rewrite"),
        PreviewRow(text="Value", detail="short", kind="rewrite"),
    ))


def drag_divider(header, dx):
    """Press on the Item|Detail divider, move by dx and release, like a user drag."""
    y = header.height() // 2
    x = header.sectionViewportPosition(0) + header.sectionSize(0) - 1
    viewport = header.viewport()
    no_modifier = Qt.KeyboardModifier.NoModifier
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, no_modifier, QPoint(x, y))
    QTest.mouseMove(viewport, QPoint(x + dx, y))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, no_modifier, QPoint(x + dx, y))


def _shown(qtbot, tree, width, height=300):
    tree.resize(width, height)
    tree.show()
    qtbot.waitExposed(tree)


def test_columns_interactive_and_detail_stretches(tree):
    header = tree.header()
    assert header.sectionResizeMode(0) == QHeaderView.ResizeMode.Interactive
    assert header.sectionResizeMode(1) == QHeaderView.ResizeMode.Interactive
    assert header.stretchLastSection()
    assert header.minimumSectionSize() == MIN_COLUMN_WIDTH
    assert tree.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def test_initial_item_width_once(qtbot, tree):
    _shown(qtbot, tree, 600)
    tree.render((_wide(),))
    viewport = tree.viewport().width()
    assert abs(tree.columnWidth(0) - round(viewport * ITEM_SHARE)) <= 1
    assert abs(tree.columnWidth(0) + tree.columnWidth(1) - viewport) <= 1

    tree.header().resizeSection(0, 200)
    tree.hide()
    tree.show()
    tree.render(_sections())
    tree.resize(700, 300)
    qtbot.waitUntil(lambda: tree.viewport().width() > viewport)
    assert tree.columnWidth(0) == 200


def test_divider_drag_moves_item_and_survives_render(qtbot, tree):
    _shown(qtbot, tree, 600)
    tree.render(_sections())
    before = tree.columnWidth(0)
    drag_divider(tree.header(), -80)
    dragged = tree.columnWidth(0)
    assert abs(dragged - (before - 80)) <= 2, (before, dragged)

    tree.render(_sections())
    assert tree.columnWidth(0) == dragged
    tree.render(())
    assert tree.columnWidth(0) == dragged


def test_item_clamped_when_tree_narrows(qtbot, tree):
    _shown(qtbot, tree, 700)
    tree.render((_wide(),))
    tree.header().resizeSection(0, 500)
    assert tree.columnWidth(0) == 500
    wide_viewport = tree.viewport().width()

    tree.resize(400, 300)
    qtbot.waitUntil(lambda: tree.viewport().width() < 500)
    viewport = tree.viewport().width()
    assert MIN_COLUMN_WIDTH <= tree.columnWidth(0) <= viewport - MIN_COLUMN_WIDTH
    assert tree.columnWidth(1) >= MIN_COLUMN_WIDTH
    assert tree.columnWidth(0) + tree.columnWidth(1) <= viewport + 1
    clamped, detail = tree.columnWidth(0), tree.columnWidth(1)

    tree.resize(700, 300)
    qtbot.waitUntil(lambda: tree.viewport().width() >= wide_viewport)
    assert tree.columnWidth(0) == clamped
    assert tree.columnWidth(1) > detail


# -- plan 22-21: a Files row shows its file name whole; the folders give way ----------------------------------------------

LONG_PATH = "Custom/Footprints/Atomic_Footprints.pretty/SOIC-14_LM324N.kicad_mod"


def _drawn(tree, item, width=None):
    """The text the Item cell of a row draws at the tree's present width (or at `width`)."""
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QStyleOptionViewItem

    option = QStyleOptionViewItem()
    option.font = item.font(0)
    option.rect = QRect(0, 0, width if width is not None else tree.columnWidth(0) - tree.indentation(), 20)
    tree.itemDelegateForColumn(0).initStyleOption(option, tree.indexFromItem(item, 0))
    return option.text


def test_a_files_row_keeps_the_file_name_and_the_glyph_and_the_folders_give_way(qtbot, tree):
    rows = tuple(
        PreviewRow(text=f"{glyph} {LONG_PATH}", detail=word, glyph=glyph, tone=tone, kind="file")
        for glyph, word, tone in (("+", "new", "success"), ("~", "modified", "default"), ("-", "removed", "warning"))
    )
    tree.render((PreviewSection("Files", rows),))
    tree.resize(520, 260)
    tree.show()
    qtbot.waitExposed(tree)
    for index, glyph in enumerate("+~-"):
        item = _child(tree, 0, index)
        fits = QFontMetrics(item.font(0)).horizontalAdvance(f"{glyph} SOIC-14_LM324N.kicad_mod") + 12
        for width in (fits + 140, fits + 60, fits + 4):  # the name fits, the folders give way
            drawn = _drawn(tree, item, width)
            assert drawn.startswith(f"{glyph} ") and drawn.endswith("SOIC-14_LM324N.kicad_mod"), (width, drawn)
        assert _drawn(tree, item, fits + 140) != f"{glyph} {LONG_PATH}"  # the path did not fit: the folders are cut
        assert item.toolTip(0) == item.text(0)  # the whole path stays in the tooltip
        assert item.text(0) == f"{glyph} {LONG_PATH}"  # and the row's own text is untouched (copy gives the whole path)
    # a path that fits is drawn as it is, and so is one that fits only with the folders cut as far as `Cu...`
    assert _drawn(tree, _child(tree, 0, 0), 2000) == f"+ {LONG_PATH}"


def test_only_a_file_name_that_is_too_long_on_its_own_is_cut_itself(qtbot, tree):
    name = "N" * 80 + ".kicad_mod"
    tree.render((PreviewSection("Files", (_file(f"+ Custom/Footprints/X.pretty/{name}", "new", "+", "success"),)),))
    tree.resize(520, 260)
    tree.show()
    qtbot.waitExposed(tree)
    drawn = _drawn(tree, _child(tree, 0, 0), 200)
    assert drawn.startswith("+ ") and "/" not in drawn and "…" in drawn and len(drawn) < len(name)


def test_other_rows_are_drawn_as_the_tree_draws_them(qtbot, tree):
    tree.render((
        PreviewSection("Path rewrites", (PreviewRow(text="Footprint " + "F" * 90, detail="a → b", kind="rewrite"),)),
        PreviewSection("Files", (_file("+ Custom/A.stp", "new", "+", "success"),)),
    ))
    tree.resize(520, 260)
    tree.show()
    qtbot.waitExposed(tree)
    assert _drawn(tree, _child(tree, 0, 0), 120) == "Footprint " + "F" * 90  # Qt's own elision cuts it, the delegate does not
    assert _drawn(tree, _child(tree, 1, 0), 400) == "+ Custom/A.stp"


def test_the_item_column_follows_the_real_width_until_somebody_sets_it(qtbot, tree):
    tree.render(_sections())
    tree.resize(300, 260)
    tree.show()
    qtbot.waitExposed(tree)
    narrow = tree.columnWidth(0)
    tree.resize(900, 260)  # the window settled at its real size after the first show
    qtbot.waitUntil(lambda: tree.viewport().width() > 600)
    assert tree.columnWidth(0) > narrow and abs(tree.columnWidth(0) - round(tree.viewport().width() * ITEM_SHARE)) <= 1
    tree.header().resizeSection(0, 222)  # a width set by hand (a drag does the same) is never reset
    tree.resize(1000, 260)
    qtbot.waitUntil(lambda: tree.viewport().width() > 700)
    assert tree.columnWidth(0) == 222
