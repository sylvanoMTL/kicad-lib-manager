"""The Delete Part question (Phase 22, plan 18; D-13 to D-15, UI-SPEC section 8): what it lists, and what answers it.

The plans come from real scratch folders (plan_delete) for the cases the disk decides, and from deletefixtures.synthetic_plan
for any name or count. Nothing here deletes a file: the question only answers, and every key test checks `deleted()`.
"""

from pathlib import Path

import pytest
from deletefixtures import (
    LIB, SHARED, committed_git, make_layout, part, plan_of, synthetic_plan, write_files, write_library,
)
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QPushButton

from kicad_lib_manager.importer.delete_part import DeleteRow
from kicad_lib_manager.importer.plan import KeptFile
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.delete_part_dialog import (
    DELETE_TEXT, KEEP_TEXT, KICAD_OPEN_TEXT, MIN_WIDTH, OPEN_WIDTH, DeletePartDialog,
)
from kicad_lib_manager.widgets.path_text import plain_tip

PLACED = "Parts already placed from this library in your KiCad projects will show a missing symbol."
LAST = (
    "This is the last part of {lib}, so the library file is deleted too. "
    "The next Generate Tables removes its row from the library lists of your KiCad project."
)
BACKUP = "The files are copied to a backup folder first."
COMMITTED = "The files are copied to a backup folder first. After you commit the delete, Git > History... can undo it."
NOT_COMMITTED = "⚠ This part is not committed yet, so only the backup keeps it."
KICAD_LINE = f"⚠ {KICAD_OPEN_TEXT}"


@pytest.fixture
def show(qtbot):
    """show(plan, **kwargs): the question built and shown (never exec'd), kept alive by qtbot."""

    def make(plan, **kwargs):
        dialog = DeletePartDialog(plan, **kwargs)
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        return dialog

    return make


def kept(kind="footprint", name="FP", users=("LM358N",), unread=()):
    return KeptFile(kind, name, Path("Collection/Custom/Footprints/Atomic_Footprints.pretty") / f"{name}.kicad_mod", users, unread=unread)


# -- the rows, in order and only when they apply ------------------------------------------------------------------------


def test_the_rows_of_a_part_with_its_own_files_are_the_symbol_the_footprint_and_the_model(show, tmp_path):
    layout = make_layout(tmp_path)
    library = write_library(layout, LIB, part("LM324N"), part("LM358N"))
    write_files(layout, "LM324N")
    dialog = show(plan_of(layout, library, "LM324N"))

    assert dialog.windowTitle() == "Delete Part?"
    assert dialog.lead_text() == f"Delete LM324N from {LIB}?"
    assert dialog.rows() == [
        ("Symbol", f"LM324N in Custom/Symbols/{LIB}.kicad_sym"),
        ("Footprint", f"Custom/Footprints/{SHARED}.pretty/LM324N.kicad_mod"),
        ("3D model", "Custom/3DModels/LM324N.step"),
    ]
    assert dialog.kept_lines() == []
    assert dialog._kept_heading is None  # no heading for files that stay when none stay
    assert dialog.consequence_texts() == [PLACED]


def test_a_footprint_another_part_uses_stays_and_is_not_a_row(show, tmp_path):
    layout = make_layout(tmp_path)
    library = write_library(layout, LIB, part("LM324N", footprint="SOIC-8"), part("LM358N", footprint="SOIC-8"))
    write_files(layout, "SOIC-8")
    dialog = show(plan_of(layout, library, "LM324N"))

    assert [what for what, _where in dialog.rows()] == ["Symbol"]
    assert dialog.kept_lines() == [
        "The footprint SOIC-8 stays: LM358N also uses it.",
        "The 3D model SOIC-8.step stays: LM358N also uses it.",
    ]
    assert dialog._kept_heading.text() == "Files that stay"


@pytest.mark.parametrize(
    "users, expected",
    [
        (("LM358N",), "The footprint FP stays: LM358N also uses it."),
        (("LM358N", "LM358P"), "The footprint FP stays: LM358N, LM358P also use it."),
        (("A", "B", "C", "D"), "The footprint FP stays: A, B, C and 1 more also use it."),
    ],
)
def test_the_stays_line_names_one_two_or_four_users(show, users, expected):
    assert show(synthetic_plan(kept=[kept(users=users)])).kept_lines() == [expected]


def test_a_library_that_could_not_be_read_keeps_the_footprint_with_its_own_sentence(show):
    dialog = show(synthetic_plan(kept=[kept(users=(), unread=("Atomic_Broken",))]))
    assert dialog.kept_lines() == [
        "Custom/Footprints/Atomic_Footprints.pretty/FP.kicad_mod stays: Atomic_Broken could not be read, "
        "so a part in it may use it."
    ]


def test_at_most_three_files_that_stay_are_named_then_and_k_more(show):
    dialog = show(synthetic_plan(kept=[kept(name=f"FP_{n}") for n in range(5)]))
    lines = dialog.kept_lines()
    assert len(lines) == 4
    assert [line.split()[2] for line in lines[:3]] == ["FP_0", "FP_1", "FP_2"]
    assert lines[3] == "and 2 more"
    assert len(show(synthetic_plan(kept=[kept(name=f"FP_{n}") for n in range(3)])).kept_lines()) == 3


def test_the_last_part_adds_the_library_file_row_and_the_consequence_line(show, tmp_path):
    layout = make_layout(tmp_path)
    library = write_library(layout, LIB, part("LM324N"))
    write_files(layout, "LM324N")
    dialog = show(plan_of(layout, library, "LM324N"))

    assert [what for what, _where in dialog.rows()] == ["Symbol", "Footprint", "3D model", "Library file"]
    assert dialog.rows()[-1][1] == f"Custom/Symbols/{LIB}.kicad_sym"  # the path alone: no note behind it that could be cut off
    assert dialog.consequence_texts() == [PLACED, LAST.format(lib=LIB)]


def test_a_part_that_is_not_the_last_has_no_library_file_row_or_last_part_line(show):
    dialog = show(synthetic_plan())
    assert [what for what, _where in dialog.rows()] == ["Symbol"]
    assert dialog.consequence_texts() == [PLACED]


# -- the notes -----------------------------------------------------------------------------------------------------------


def test_a_committed_part_gets_the_committed_note_and_an_uncommitted_one_the_amber_line(show, tmp_path):
    layout = make_layout(tmp_path)
    library = write_library(layout, LIB, part("LM324N"), part("LM358N"))
    committed = show(plan_of(layout, library, "LM324N", git=committed_git(layout, library)))
    assert committed.plan().uncommitted is False
    assert committed.note_texts() == [COMMITTED]
    no_undo = show(plan_of(layout, library, "LM324N", git=committed_git(layout, library)), can_undo=False)
    assert no_undo.note_texts() == ["The files are copied to a backup folder first, and Git history keeps this part too."]

    uncommitted = show(plan_of(layout, library, "LM324N"))
    assert uncommitted.plan().uncommitted is True
    assert uncommitted.note_texts() == [BACKUP, NOT_COMMITTED]
    assert COMMITTED not in uncommitted.summary_text()
    amber, muted = uncommitted._notes[1], uncommitted._notes[0]
    assert theme.AMBER in amber.styleSheet() and theme.MUTED in muted.styleSheet()


def test_the_wrong_checkout_sentence_follows_the_notes_when_it_applies(show):
    sentence = "KiCad reads its libraries from one folder, but this app is working on another."
    with_it = show(synthetic_plan(uncommitted=True), checkout_text=sentence)
    assert with_it.note_texts()[-1] == f"⚠ {sentence}"
    assert len(with_it.note_texts()) == 3
    assert len(show(synthetic_plan(uncommitted=True)).note_texts()) == 2


def test_the_kicad_line_arrives_later_and_refuses_nothing(show):
    dialog = show(synthetic_plan())
    assert KICAD_LINE not in dialog.note_texts()
    dialog.set_kicad_open()
    dialog.set_kicad_open()  # a second answer adds nothing
    assert dialog.note_texts()[-1] == KICAD_LINE and dialog.note_texts().count(KICAD_LINE) == 1
    assert dialog.isVisible() and dialog.delete_button().isEnabled() and dialog.keep_button().isEnabled()
    assert not dialog.deleted()
    # the window grew to hold the new line: the buttons are still inside it
    assert dialog.rect().contains(dialog.delete_button().geometry())


# -- the safe default ---------------------------------------------------------------------------------------------------


def test_keep_part_is_the_default_button_and_has_the_first_focus(show):
    dialog = show(synthetic_plan())
    assert (dialog.delete_button().text(), dialog.keep_button().text()) == (DELETE_TEXT, KEEP_TEXT) == ("Delete Part", "Keep Part")
    assert dialog.keep_button().isDefault() and not dialog.delete_button().isDefault()
    assert not dialog.delete_button().autoDefault() and dialog.keep_button().autoDefault()
    assert dialog.focusWidget() is dialog.keep_button()
    assert [b.text() for b in dialog.findChildren(QPushButton)] == ["Delete Part", "Keep Part"]


def test_the_buttons_are_never_squeezed_below_what_their_text_needs(show):
    # The red button has 8 px of padding; at 28 px a window that adds up minimum heights cut the bottom of its label
    dialog = show(synthetic_plan())
    delete, keep = dialog.delete_button(), dialog.keep_button()

    assert delete.height() >= delete.sizeHint().height()
    assert keep.height() >= keep.sizeHint().height()
    assert delete.height() == keep.height() >= 28
    assert dialog.height() >= dialog.layout().minimumSize().height()


def test_enter_esc_and_the_close_box_answer_keep_part(qtbot, show):
    for press in (
        lambda d: qtbot.keyClick(d, Qt.Key.Key_Return),
        lambda d: qtbot.keyClick(d, Qt.Key.Key_Enter),
        lambda d: qtbot.keyClick(d, Qt.Key.Key_Escape),
        lambda d: d.close(),
    ):
        dialog = show(synthetic_plan())
        press(dialog)
        assert dialog.result() == QDialog.DialogCode.Rejected and not dialog.deleted()
        assert not dialog.isVisible()


def test_ctrl_return_and_return_in_the_table_do_nothing(qtbot, show):
    dialog = show(synthetic_plan(last_part=True))
    qtbot.keyClick(dialog, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClick(dialog.keep_button(), Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    qtbot.keyClick(dialog.delete_button(), Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    # the table never takes the focus, so Return there cannot reach anything but the dialog's default (Keep Part)
    assert dialog.table().focusPolicy() == Qt.FocusPolicy.NoFocus
    qtbot.keyClick(dialog.table(), Qt.Key.Key_Return)
    qtbot.keyClick(dialog.table(), Qt.Key.Key_Space)
    qtbot.keyClick(dialog.table().viewport(), Qt.Key.Key_Return)
    assert not dialog.deleted()
    assert dialog.result() != QDialog.DialogCode.Accepted


def test_space_on_keep_part_keeps_and_a_double_click_on_a_row_deletes_nothing(qtbot, show):
    dialog = show(synthetic_plan())
    qtbot.mouseDClick(dialog.table().viewport(), Qt.MouseButton.LeftButton)
    assert not dialog.deleted() and dialog.isVisible()
    qtbot.keyClick(dialog.keep_button(), Qt.Key.Key_Space)
    assert dialog.result() == QDialog.DialogCode.Rejected and not dialog.deleted()


def test_only_a_click_on_delete_part_deletes(qtbot, show):
    dialog = show(synthetic_plan())
    qtbot.mouseClick(dialog.delete_button(), Qt.MouseButton.LeftButton)
    assert dialog.deleted() and dialog.result() == QDialog.DialogCode.Accepted


def test_tab_to_delete_part_and_space_deletes(qtbot, show):
    dialog = show(synthetic_plan())
    dialog.delete_button().setFocus()
    qtbot.keyClick(dialog.delete_button(), Qt.Key.Key_Space)
    assert dialog.deleted()


def test_the_one_coloured_element_is_the_delete_button(show):
    dialog = show(synthetic_plan(last_part=True, uncommitted=True), checkout_text="Another folder.")
    assert theme.ERROR in dialog.delete_button().styleSheet() and "white" in dialog.delete_button().styleSheet()
    assert dialog.keep_button().styleSheet() == ""
    # the lead and the table carry no colour of their own
    assert dialog._lead.styleSheet() == "" and dialog.table().styleSheet() == ""


# -- long names (backstop) ------------------------------------------------------------------------------------------------


def test_long_names_elide_in_the_middle_widen_nothing_and_keep_their_full_text(show):
    part_name = "P&Q<b>_" + "X" * 143  # 150 characters, with markup characters
    library = "Atomic_" + "L" * 143
    long_path = "Custom/Footprints/" + "F" * 150 + ".kicad_mod"
    plan = synthetic_plan(
        part=part_name, library=library, uncommitted=True,
        rows=[DeleteRow("Symbol", f"{part_name} in Custom/Symbols/{library}.kicad_sym", Path("x")),
              DeleteRow("Footprint", long_path, Path("x"))],
        kept=[kept(name="F" * 150, users=("A" * 150, "B" * 150))],
    )
    dialog = show(plan, checkout_text="W" * 400)

    assert dialog.width() == OPEN_WIDTH
    assert dialog.minimumWidth() == MIN_WIDTH
    assert dialog.table().horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert not dialog.table().horizontalScrollBar().isVisible()
    # nothing is wider than the window, and the layout did not ask for more than the opening width
    assert dialog.minimumSizeHint().width() <= OPEN_WIDTH
    for label in (dialog._lead, *dialog._kept_labels, *dialog._consequences, *dialog._notes):
        assert label.geometry().right() <= dialog.width()
    # the lead and the cells are elided here and whole in the tooltip; the markup characters are shown as typed
    assert dialog._lead.text() != dialog.lead_text() and dialog._lead.toolTip() == plain_tip(dialog.lead_text())
    assert dialog.lead_text() == f"Delete {part_name} from {library}?"
    assert dialog._lead.textFormat() == Qt.TextFormat.PlainText
    assert dialog.table().item(1, 1).toolTip() == long_path
    assert "…" in dialog.table().item(1, 1).data(Qt.ItemDataRole.DisplayRole) or dialog.table().textElideMode() == Qt.TextElideMode.ElideMiddle
    assert all(label.textFormat() == Qt.TextFormat.PlainText for label in dialog._consequences)


def test_a_list_of_more_than_six_rows_scrolls_vertically_and_never_horizontally(show):
    rows = [DeleteRow("3D model", f"Custom/3DModels/M{n}.step", Path("x")) for n in range(9)]
    dialog = show(synthetic_plan(rows=rows))
    assert dialog.table().height() == 28 + 6 * 28 + 2 * dialog.table().frameWidth()
    assert dialog.table().verticalScrollBar().maximum() > 0
    assert dialog.table().horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff


def test_the_question_says_nothing_that_makes_deleting_look_recommended(show):
    text = show(synthetic_plan(last_part=True, uncommitted=True, kept=[kept()])).summary_text().casefold()
    for word in ("recommend", "should", "best", "clean up", "safe to"):
        assert word not in text
    # and no jargon of Git in a question for a KiCad user
    for word in ("head", "staged", "index", "origin", "ref", "merge", "upstream"):
        assert word not in text.replace("reference", "").split(), word
