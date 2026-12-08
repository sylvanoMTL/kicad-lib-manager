"""The Already installed box and its three blocks (Phase 22, plan 21; D-09 to D-12; UI-SPEC section 7).

The box is drawn from a ReplaceInfo only, so these tests hand it made-up ones: no planner, no disk, no git. The window
that builds the plans and reacts to the ticks is tested in test_import_dialog_replace.py.
"""

from pathlib import Path

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QCheckBox, QHeaderView, QStyleOptionViewItem, QVBoxLayout, QWidget

from kicad_lib_manager.importer.plan import KeptFile
from kicad_lib_manager.importer.replace import KEPT_TOOLTIP, Difference, ReplaceInfo, kept_lines
from kicad_lib_manager.widgets.replace_box import (
    ITEM_COLUMN_MAX_PX, KEEP_COLUMN_PX, KICAD_OPEN_TEXT, MAX_VALUE_LINES, ROW_PX, TABLE_ROWS, ReplaceBox, plain_tip,
    wrap_text,
)

ROOT = Path("collection")
PART = "LM324N"
LIB = "Atomic_Amplifier_Operational"
FOOTPRINT_DIR = Path("collection/Custom/Footprints/Atomic_Footprints.pretty")  # made-up paths: nothing here reads a disk


def field(item, installed, new, *, key=None, kept=False):
    return Difference(item, installed, new, keepable=True, key=key or item.lower(), kept=kept)


def whole(item, installed, new, detail=""):
    return Difference(item, installed, new, detail)


def info(*, differences=(), removed=(), kept=(), **more):
    return ReplaceInfo(PART, LIB, removed=tuple(removed), kept=tuple(kept), differences=tuple(differences), **more)


@pytest.fixture
def box(qtbot):
    widget = ReplaceBox()
    qtbot.addWidget(widget)
    widget.show_installed(PART, LIB)
    widget.show()
    return widget


def ticked(box):
    box.tick().click()
    return box


def cells(box, column):
    table = box.table()
    return [table.item(row, column).text() for row in range(table.rowCount())]


def boxes(box):
    return {key: box.keep_box(key) for key in ("datasheet", "description", "manufacturer", "keywords", "field:House PN")}


# -- the blocks follow the tick ---------------------------------------------------------------------------------


def test_the_blocks_show_only_while_the_tick_is_on(box):
    box.show_info(info(differences=[field("Description", "old", "new", key="description")], removed=[FOOTPRINT_DIR / "A.kicad_mod"]))
    assert box._blocks.isHidden()
    ticked(box)
    assert not box._blocks.isHidden() and not box._diff_box.isHidden() and not box._removed_box.isHidden()
    box.tick().click()
    assert box._blocks.isHidden()


def test_a_plain_plan_shows_no_block_and_no_line(box):
    box.show_info(None)
    ticked(box)
    assert box._blocks.isHidden() and box._notes == []


# -- block 1: what differs --------------------------------------------------------------------------------------


def test_the_table_has_four_columns_of_the_contract(box):
    box.show_info(info(differences=[whole("Pins", "2 pins", "4 pins"), field("Description", "old", "new", key="description")]))
    ticked(box)
    table = box.table()
    assert [table.horizontalHeaderItem(c).text() for c in range(4)] == ["Item", "Installed", "New package", "Keep mine"]
    assert table.columnWidth(3) == KEEP_COLUMN_PX
    assert table.columnWidth(0) <= ITEM_COLUMN_MAX_PX
    header = table.horizontalHeader()
    assert header.sectionResizeMode(1) == QHeaderView.ResizeMode.Stretch and header.sectionResizeMode(2) == QHeaderView.ResizeMode.Stretch
    assert table.verticalHeader().defaultSectionSize() == ROW_PX == 28
    assert table.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert table.selectionMode().name == "NoSelection" and table.focusPolicy() == Qt.FocusPolicy.NoFocus


def test_only_the_differing_items_in_the_order_given_and_a_tick_on_every_field_row_only(box):
    rows = [
        whole("Pins", "2 pins", "4 pins"),
        whole("Footprint", "Atomic_Footprints:SOIC-8", "Atomic_Footprints:SOIC-14"),
        whole("3D model", "LM324N.step", "none"),
        field("Datasheet", "a", "b", key="datasheet"),
        field("Description", "old", "new", key="description"),
        field("Manufacturer", "TI", "Texas Instruments", key="manufacturer"),
        field("Keywords", "k1", "k2", key="keywords"),
        field("House PN", "HP-1", "none", key="field:House PN", kept=True),
    ]
    box.show_info(info(differences=rows))
    ticked(box)
    assert cells(box, 0) == ["Pins", "Footprint", "3D model", "Datasheet", "Description", "Manufacturer", "Keywords", "House PN"]
    present = [box.keep_box(d.key) is not None for d in rows]
    assert present == [False, False, False, True, True, True, True, True]
    # a field only the installed part has starts ticked with `none` under New package; the others start unticked
    assert box.keep_box("field:House PN").isChecked() and cells(box, 2)[-1] == "none"
    assert [box.keep_box(k).isChecked() for k in ("datasheet", "description", "manufacturer", "keywords")] == [False] * 4
    # the footprint link shows without the library both share; the tooltip keeps the whole link
    assert cells(box, 1)[1] == "SOIC-8" and cells(box, 2)[1] == "SOIC-14"
    assert box.table().item(1, 1).toolTip() == "Atomic_Footprints:SOIC-8"


def test_filling_the_table_changes_no_tick_and_emits_nothing(qtbot, box):
    seen = []
    box.keep_changed.connect(lambda: seen.append("keep"))
    box.toggled.connect(lambda state: seen.append(state))
    box.show_info(info(differences=[field("House PN", "HP-1", "none", key="field:House PN", kept=True)]))
    box.show_info(info(differences=[field("House PN", "HP-1", "none", key="field:House PN", kept=False)]))
    assert seen == [] and box.kept_fields() == {}
    # the table shows what the plan says (the window sends the state the user's ticks produced)
    assert not box.keep_box("field:House PN").isChecked()


def test_a_click_on_a_keep_mine_tick_is_remembered_and_said_once(qtbot, box):
    box.show_info(info(differences=[field("Description", "old", "new", key="description")]))
    ticked(box)
    with qtbot.waitSignal(box.keep_changed, timeout=1000):
        box.keep_box("description").click()
    assert box.kept_fields() == {"description": True}
    with qtbot.waitSignal(box.keep_changed, timeout=1000):
        box.keep_box("description").click()
    assert box.kept_fields() == {"description": False}  # only the ticks the user changed, whichever way
    box.forget_kept()
    assert box.kept_fields() == {}


def test_a_ticked_box_mutes_the_new_package_cell_and_says_why(box):
    box.show_info(info(differences=[field("Description", "old", "new", key="description", kept=True)]))
    ticked(box)
    cell = box.table().item(0, 2)
    assert cell.toolTip().startswith(KEPT_TOOLTIP) and cell.foreground().color().name() == "#595959"
    box.keep_box("description").click()
    assert not cell.toolTip().startswith(KEPT_TOOLTIP)
    box.keep_box("description").click()
    assert cell.toolTip().startswith(KEPT_TOOLTIP)


def test_a_field_named_with_markup_shows_as_typed_everywhere(box):
    name, value = "R&D <note>", "<b>bold</b> & more"
    box.show_info(info(differences=[field(name, value, "none", key=f"field:{name}")]))
    ticked(box)
    table = box.table()
    assert table.item(0, 0).text() == name and table.item(0, 1).text() == value
    assert plain_tip(table.item(0, 0).toolTip()) == plain_tip(name)
    assert name in table.item(0, 0).toolTip() or "&lt;note&gt;" in table.item(0, 0).toolTip()
    assert box.keep_box(f"field:{name}").accessibleName() == f"Keep mine: {name}"


def test_at_most_six_rows_are_shown_then_the_table_scrolls(box):
    rows = [field(f"Field {n}", "a", "b", key=f"field:{n}") for n in range(9)]
    box.show_info(info(differences=rows))
    ticked(box)
    table = box.table()
    assert table.rowCount() == 9
    assert table.height() == ROW_PX * (1 + TABLE_ROWS) + 2 * table.frameWidth()
    assert table.verticalScrollBar().maximum() > 0
    assert not table.horizontalScrollBar().isVisible()
    box.show_info(info(differences=rows[:2]))
    assert table.height() == ROW_PX * 3 + 2 * table.frameWidth()


# -- plan 22-22, nit 5: the values wrap to three lines instead of being cut to ten characters -----------------------------


def test_the_item_and_the_keep_mine_columns_are_narrow_so_the_two_values_get_the_room():
    assert KEEP_COLUMN_PX <= 80 and ITEM_COLUMN_MAX_PX <= 96 and MAX_VALUE_LINES == 3


def test_wrap_text_gives_at_most_three_lines_and_cuts_only_the_end(qapp):
    font = qapp.font()
    lines, cut = wrap_text(font, "word " * 60, 120)
    assert len(lines) == 3 and cut and lines[-1].endswith("…")
    assert wrap_text(font, "Quad op amp", 600) == (["Quad op amp"], False)
    assert wrap_text(font, "", 100) == ([""], False)
    lines, cut = wrap_text(font, "X" * 150, 100)  # no space to break at: it breaks anywhere, still three lines
    assert len(lines) == 3 and cut
    lines, cut = wrap_text(font, "alpha beta gamma delta", 10_000)
    assert lines == ["alpha beta gamma delta"] and not cut
    first, _ = wrap_text(font, "alpha beta gamma delta epsilon zeta eta theta iota kappa", 100)
    assert first[0].startswith("alpha")  # the words keep their order


def test_a_long_value_makes_its_row_taller_up_to_three_lines_and_a_short_one_stays_one_row(qtbot, box):
    long_text = "Quad operational amplifier, 3 V to 32 V (my note) " * 3
    box.show_info(info(differences=[
        whole("Pins", "a", "b"),
        field("Description", long_text, long_text + "x", key="description"),
    ]))
    ticked(box)
    box.resize(420, 600)
    qtbot.wait(50)
    table = box.table()
    assert table.rowHeight(0) == ROW_PX
    assert ROW_PX < table.rowHeight(1) <= ROW_PX + 2 * table.fontMetrics().lineSpacing() + 12
    assert table.cellWidget(1, 3) is not None  # the tick stays in its row, which is now taller


def test_the_table_keeps_its_height_of_six_ordinary_rows_when_the_rows_grow(qtbot, box):
    long_text = "word " * 40
    rows = [field(f"Field {n}", long_text, long_text + "x", key=f"field:{n}") for n in range(9)]
    box.show_info(info(differences=rows))
    ticked(box)
    box.resize(420, 900)
    qtbot.wait(50)
    table = box.table()
    assert table.height() == ROW_PX * (1 + TABLE_ROWS) + 2 * table.frameWidth()
    assert table.verticalScrollBar().maximum() > 0 and not table.horizontalScrollBar().isVisible()
    assert box.keep_box("field:8") is not None  # the form below is still reachable: the table scrolls on its own


def test_the_table_is_hidden_when_nothing_differs_and_the_line_says_so(box):
    box.show_info(info(differences=[], identical=True))
    ticked(box)
    assert box._diff_box.isHidden()
    assert [note.text() for note in box._notes] == ["Nothing differs from the installed part."]


def test_only_kept_fields_differ_keeps_the_table_and_hides_the_line(box):
    box.show_info(info(differences=[field("Description", "mine", "theirs", key="description", kept=True)], identical=True))
    ticked(box)
    assert not box._diff_box.isHidden() and box._notes == []


def test_the_notes_of_the_plan(box):
    ticked(box)
    box.show_info(info(mpn_differs=True))
    assert [n.text() for n in box._notes] == ["⚠ The MPN is different, so this package is not the same part. Choose another part name or library, or cancel."]
    box.show_info(info(base_of=("LM324N_B", "LM324N_C")))
    assert box._notes[0].text().startswith("⚠ LM324N is the base of LM324N_B, LM324N_C, so it cannot be replaced on its own.")
    box.show_info(info(details_only=True))
    assert box._notes[0].text() == "The listed values are the same. The symbol's drawing or other details differ."


def test_the_not_committed_line_and_the_kicad_open_line(box):
    box.show_info(info(differences=[], uncommitted=True))
    assert not box._uncommitted.isHidden()
    assert box._uncommitted.text() == "⚠ The installed LM324N is not committed yet. After the replace, its old version is kept only in the backup."
    box.show_info(info(differences=[], uncommitted=False))
    assert box._uncommitted.isHidden()
    ticked(box)
    box.set_kicad_open(True)
    assert not box._kicad_line.isHidden() and box._kicad_line.text() == KICAD_OPEN_TEXT
    assert KICAD_OPEN_TEXT == (
        "⚠ KiCad is open and may hold an old copy of this library. Close its Symbol Editor first, or it can write the old part back."
    )
    box.tick().click()  # unticked: the warning is about the replace, so it goes
    assert box._kicad_line.isHidden()
    box.tick().click()
    assert not box._kicad_line.isHidden()
    box.set_kicad_open(False)
    assert box._kicad_line.isHidden()


# -- blocks 2 and 3: the files ----------------------------------------------------------------------------------


def removed(n):
    return [FOOTPRINT_DIR / f"SOIC-{n}_old{i}.kicad_mod" for i in range(n)]


def test_files_that_will_be_removed_with_the_show_rule(box):
    box.show_info(info(removed=removed(2)), ROOT)
    ticked(box)
    assert box._removed_title.text() == "Files that will be removed (2)"
    assert box._removed_toggle.isHidden() and not box._removed_list.isHidden()
    assert box._removed_list.item(0).text() == "Custom/Footprints/Atomic_Footprints.pretty/SOIC-2_old0.kicad_mod"
    assert box._removed_list.item(0).toolTip() == box._removed_list.item(0).text()
    box.show_info(info(removed=removed(5)), ROOT)
    assert box._removed_title.text() == "Files that will be removed (5)"
    assert not box._removed_toggle.isHidden() and box._removed_list.isHidden()  # more than 3 starts collapsed
    box._removed_toggle.click()
    assert not box._removed_list.isHidden()
    box.show_info(info(removed=[]), ROOT)
    assert box._removed_box.isHidden()


def test_the_removed_list_keeps_the_file_name_whole_and_the_note_is_there(box):
    box.show_info(info(removed=[FOOTPRINT_DIR / "SOIC-8_V2.kicad_mod"]), ROOT)
    ticked(box)
    box.resize(330, box.sizeHint().height())
    listing = box._removed_list
    option = QStyleOptionViewItem()
    option.rect = QRect(0, 0, listing.viewport().width(), 20)
    delegate = listing.itemDelegate()
    index = listing.model().index(0, 0)
    delegate.initStyleOption(option, index)
    assert option.text.endswith("/SOIC-8_V2.kicad_mod") and len(option.text) < len(listing.item(0).text())
    assert box._removed_box.findChildren(type(box._explain))[0].text() == (
        "No other part uses them after the replace. They are backed up first; if they were committed, Git still has them."
    )


def kept_file(name, users, *, new="", unread=(), kind="footprint"):
    return KeptFile(kind, name, FOOTPRINT_DIR / name, tuple(users), new_name=new, unread=tuple(unread))


def kept_texts(box):
    return [label.text() for label in box._kept_rows.findChildren(type(box._explain))]


def test_files_kept_for_other_parts_one_two_and_four_users(box):
    items = [
        kept_file("SOIC-8.kicad_mod", ["LM358N"], new="SOIC-8_LM324N"),
        kept_file("SOIC-14.kicad_mod", ["LM358N", "LM2904"]),
        kept_file("DIP-8.kicad_mod", ["A", "B", "C", "D"], new="DIP-8_2"),
    ]
    box.show_info(info(kept=items), ROOT)
    ticked(box)
    assert box._kept_title.text() == "Files kept for other parts (3)"
    assert kept_texts(box) == [
        "Custom/Footprints/Atomic_Footprints.pretty/SOIC-8.kicad_mod stays: LM358N also uses it.",
        "The new footprint is added as SOIC-8_LM324N, beside it.",
        "Custom/Footprints/Atomic_Footprints.pretty/SOIC-14.kicad_mod stays: LM358N, LM2904 also use it.",
        "Custom/Footprints/Atomic_Footprints.pretty/DIP-8.kicad_mod stays: A, B, C and 1 more also use it.",
        "The new footprint is added as DIP-8_2, beside it.",
    ]
    assert box._kept_toggle.isHidden()  # three entries are shown
    box.show_info(info(kept=[kept_file(f"F{n}.kicad_mod", ["A"]) for n in range(4)]), ROOT)
    assert not box._kept_toggle.isHidden() and box._kept_rows.isHidden()
    box.show_info(info(kept=[]), ROOT)
    assert box._kept_box.isHidden()


def test_a_model_that_stays_says_3d_model(box):
    item = kept_file("LM324N.step", ["LM358N"], new="LM324N_2.step", kind="model")
    assert kept_lines(item, "Custom/3DModels/LM324N.step") == (
        "Custom/3DModels/LM324N.step stays: LM358N also uses it.",
        "The new 3D model is added as LM324N_2.step, beside it.",
    )


def test_a_library_that_could_not_be_read_keeps_the_file_with_its_own_sentence(box):
    item = kept_file("SOIC-8.kicad_mod", [], unread=["Atomic_Sensor"])
    first, second = kept_lines(item, "Custom/Footprints/Atomic_Footprints.pretty/SOIC-8.kicad_mod")
    assert first == (
        "Custom/Footprints/Atomic_Footprints.pretty/SOIC-8.kicad_mod stays: Atomic_Sensor could not be read, so a part in it may use it."
    )
    assert second == ""


# -- long and odd text ------------------------------------------------------------------------------------------


def test_a_150_character_everything_does_not_widen_the_box(qtbot):
    host = QWidget()
    lay = QVBoxLayout(host)
    box = ReplaceBox()
    lay.addWidget(box)
    qtbot.addWidget(host)
    long_part, long_lib = "P&R<" + "X" * 146, "Atomic_" + "Library_" * 18
    long_field = "F" * 150
    long_path = FOOTPRINT_DIR / ("N" * 150 + ".kicad_mod")
    box.show_installed(long_part, long_lib, uncommitted=True)
    box.show_info(
        ReplaceInfo(
            long_part, long_lib, removed=(long_path,),
            kept=(KeptFile("footprint", "N", long_path, ("U" * 150, "V" * 150), new_name="W" * 150),),
            differences=(
                whole("Footprint", "L" * 150 + ":" + "A" * 150, "L" * 150 + ":" + "B" * 150),
                field(long_field, "i" * 150, "n" * 150, key=f"field:{long_field}"),
                field("Description", "<d>" * 60, "&" * 150, key="description"),
            ),
            uncommitted=True,
        ),
        ROOT,
    )
    host.setFixedWidth(430)
    host.show()
    box.tick().click()
    box.set_kicad_open(True)
    qtbot.waitUntil(lambda: box.table().rowCount() == 3)
    host.resize(430, 900)
    qtbot.wait(50)
    assert box.minimumSizeHint().width() <= 430 and host.minimumSizeHint().width() <= 430
    assert box.width() <= 430 and not box.table().horizontalScrollBar().isVisible()
    assert not box._removed_list.horizontalScrollBar().isVisible()
    assert box.heading_text() == f"{long_part} is already installed in {long_lib}."  # text() holds the whole name


def test_the_tab_chain_is_the_tick_then_the_keep_mine_ticks_in_row_order(box):
    rows = [field("Datasheet", "a", "b", key="datasheet"), whole("Pins", "1", "2"), field("Keywords", "k", "j", key="keywords")]
    box.show_info(info(differences=rows))
    assert box.focus_chain() == [box.tick()]  # unticked: only the tick
    ticked(box)
    chain = box.focus_chain()
    assert chain[0] is box.tick() and chain[1:] == [box.keep_box("datasheet"), box.keep_box("keywords")]
    assert all(isinstance(widget, QCheckBox) and widget.focusPolicy() == Qt.FocusPolicy.StrongFocus for widget in chain)


def test_a_rebuild_keeps_the_focused_tick(qtbot, box):
    rows = [field("Datasheet", "a", "b", key="datasheet"), field("Keywords", "k", "j", key="keywords")]
    box.show_info(info(differences=rows))
    ticked(box)
    box.show()
    box.keep_box("keywords").setFocus()
    box.show_info(info(differences=rows))
    qtbot.wait(20)
    assert box.keep_box("keywords") is not None
    assert box.window().focusWidget() is box.keep_box("keywords") or not box.window().isActiveWindow()


def test_clear_unticks_hides_and_forgets_without_a_signal(qtbot, box):
    box.show_info(info(differences=[field("Description", "o", "n", key="description")]))
    ticked(box)
    box.keep_box("description").click()
    box.set_kicad_open(True)
    seen = []
    box.toggled.connect(seen.append)
    box.clear()
    assert seen == [] and box.isHidden() and not box.is_active() and not box.is_replacing()
    assert box.kept_fields() == {} and box._blocks.isHidden() and box._kicad_line.isHidden()
