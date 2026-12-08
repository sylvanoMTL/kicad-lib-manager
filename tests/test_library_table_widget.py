import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QStyleFactory, QStyleOptionViewItem

from kicad_lib_manager.models import (
    AddonPackage, AddonScan, FootprintLibrary, FootprintRef, ScanResult, SymbolLibrary,
)
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.library_table import ADDONS_GROUP_TEXT, LibraryTableWidget

SYM_C = "Custom/Symbols/Sym_C.kicad_sym"
SYM_W = "WurthElektronik/KiCad-Library/symbols/Sym_W.kicad_sym"
FP_C = "Custom/Footprints/FP_C.pretty"
FP_W = "WurthElektronik/KiCad-Library/footprints/FP_W.pretty"
SAME_FP_C = "Custom/Footprints/Same.pretty"
SAME_FP_W = "WurthElektronik/KiCad-Library/footprints/Same.pretty"


@pytest.fixture
def scan():
    return ScanResult(
        symbol_libs=[
            SymbolLibrary(
                "Sym_C", SYM_C, "Custom",
                footprint_refs=[FootprintRef("FP_C", "A", True)],
            ),
            SymbolLibrary(
                "Sym_W", SYM_W, "WurthElektronik",
                footprint_refs=[FootprintRef("FP_W", "B", True)],
            ),
        ],
        footprint_libs=[
            FootprintLibrary("FP_C", FP_C, "Custom"),
            FootprintLibrary("FP_W", FP_W, "WurthElektronik"),
        ],
    )


# Private widget access lives in these two helpers so a change of keying adapts one place
def _sym_item(widget, rel_path):
    return widget._sym_items[rel_path]


def _fp_item(widget, rel_path):
    return widget._fp_items[rel_path]


@pytest.fixture
def widget(qtbot, scan):
    w = LibraryTableWidget()
    qtbot.addWidget(w)
    w.populate(scan)
    return w


def _make_widget(qtbot, scan):
    w = LibraryTableWidget()
    qtbot.addWidget(w)
    w.populate(scan)
    return w


def test_focus_symbols_makes_the_first_row_current(widget):
    widget.focus_symbols()
    tree = widget._sym_tree
    assert tree.currentItem() is tree.topLevelItem(0)
    assert widget.focusWidget() is tree


def test_focus_symbols_on_empty_trees_is_harmless(qtbot):
    w = LibraryTableWidget()
    qtbot.addWidget(w)
    w.populate(ScanResult())
    w.focus_symbols()
    assert w._sym_tree.currentItem() is None


def test_platform_is_offscreen(qapp):
    assert QGuiApplication.platformName() == "offscreen"


def test_toggle_symbol_selects_and_deselects_its_footprint(widget, scan):
    fp_c = scan.footprint_libs[0]
    _sym_item(widget, SYM_C).setCheckState(0, Qt.CheckState.Checked)
    assert fp_c.selected is True
    assert _fp_item(widget, FP_C).checkState(0) == Qt.CheckState.Checked

    _sym_item(widget, SYM_C).setCheckState(0, Qt.CheckState.Unchecked)
    assert fp_c.selected is False
    assert _fp_item(widget, FP_C).checkState(0) == Qt.CheckState.Unchecked


def test_toggle_is_scoped_per_source(widget, scan):
    sym_c, sym_w = scan.symbol_libs
    fp_c, fp_w = scan.footprint_libs

    # Wurth symbol on
    _sym_item(widget, SYM_W).setCheckState(0, Qt.CheckState.Checked)
    assert (sym_w.selected, fp_w.selected, fp_c.selected) == (True, True, False)

    # Custom symbol on
    _sym_item(widget, SYM_C).setCheckState(0, Qt.CheckState.Checked)
    assert (fp_c.selected, fp_w.selected) == (True, True)

    # Custom symbol off leaves the Wurth footprint alone
    _sym_item(widget, SYM_C).setCheckState(0, Qt.CheckState.Unchecked)
    assert (fp_c.selected, fp_w.selected) == (False, True)
    assert _fp_item(widget, FP_W).checkState(0) == Qt.CheckState.Checked


def test_group_header_selects_only_its_source(widget, scan):
    sym_c, sym_w = scan.symbol_libs
    fp_c, fp_w = scan.footprint_libs

    widget._sym_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)

    assert (sym_c.selected, fp_c.selected) == (True, True)
    assert (sym_w.selected, fp_w.selected) == (False, False)


def test_select_all_then_deselect_all(widget, scan):
    libs = [*scan.symbol_libs, *scan.footprint_libs]

    widget.select_all()
    assert all(lib.selected for lib in libs)

    widget.deselect_all()
    assert not any(lib.selected for lib in libs)


# ── rel_path keying, populate without re-sync, source-scoped sync (D-02, HARD-07) ──


def _same_fp_scan():
    """Footprint 'Same' exists in both sources; each source also has an own footprint."""
    return ScanResult(
        symbol_libs=[
            SymbolLibrary(
                "Sym_C", SYM_C, "Custom",
                footprint_refs=[FootprintRef("Same", "A", True)],
            ),
            SymbolLibrary(
                "Sym_W", SYM_W, "WurthElektronik",
                footprint_refs=[FootprintRef("FP_W", "B", True)],
            ),
        ],
        footprint_libs=[
            FootprintLibrary("Same", SAME_FP_C, "Custom"),
            FootprintLibrary("FP_W", FP_W, "WurthElektronik"),
            FootprintLibrary("Same", SAME_FP_W, "WurthElektronik"),
        ],
    )


def test_same_nickname_footprints_get_separate_items(qtbot):
    scan = _same_fp_scan()
    w = _make_widget(qtbot, scan)

    assert len(w._fp_items) == 3
    assert _fp_item(w, SAME_FP_C).text(0) == "Same"
    assert _fp_item(w, SAME_FP_W).text(0) == "Same"
    assert _fp_item(w, SAME_FP_C) is not _fp_item(w, SAME_FP_W)
    # One child under each source group
    assert _fp_item(w, SAME_FP_C).parent().text(0) == "Custom"
    assert _fp_item(w, SAME_FP_W).parent().text(0) == "WurthElektronik"


def test_same_nickname_symbols_get_separate_items(qtbot):
    scan = ScanResult(symbol_libs=[
        SymbolLibrary("Same", "Custom/Symbols/Same.kicad_sym", "Custom"),
        SymbolLibrary("Same", "WurthElektronik/KiCad-Library/symbols/Same.kicad_sym",
                      "WurthElektronik"),
    ])
    w = _make_widget(qtbot, scan)

    assert len(w._sym_items) == 2
    assert _sym_item(w, "Custom/Symbols/Same.kicad_sym").text(0) == "Same"
    assert _sym_item(w, "WurthElektronik/KiCad-Library/symbols/Same.kicad_sym").text(0) == "Same"


def test_populate_keeps_selected_footprint_that_no_symbol_references(qtbot):
    solo = FootprintLibrary("Solo", "Custom/Footprints/Solo.pretty", "Custom", selected=True)
    scan = ScanResult(
        symbol_libs=[
            SymbolLibrary(
                "Sym_C", SYM_C, "Custom", selected=True,
                footprint_refs=[FootprintRef("FP_C", "A", True)],
            ),
        ],
        footprint_libs=[FootprintLibrary("FP_C", FP_C, "Custom"), solo],
    )
    w = _make_widget(qtbot, scan)

    assert _fp_item(w, "Custom/Footprints/Solo.pretty").checkState(0) == Qt.CheckState.Checked
    assert solo.selected is True
    # populate renders flags, it does not derive them: FP_C is referenced by a selected
    # symbol but its own flag was False, so it stays unchecked
    assert _fp_item(w, FP_C).checkState(0) == Qt.CheckState.Unchecked
    assert scan.footprint_libs[0].selected is False


def test_populate_renders_selected_flags_for_symbols(qtbot):
    sym = SymbolLibrary("Sym_C", SYM_C, "Custom", selected=True)
    w = _make_widget(qtbot, ScanResult(symbol_libs=[sym]))

    assert _sym_item(w, SYM_C).checkState(0) == Qt.CheckState.Checked
    assert sym.selected is True


def test_custom_symbol_drives_only_the_custom_footprint_of_the_same_nickname(qtbot):
    scan = _same_fp_scan()
    w = _make_widget(qtbot, scan)
    fp_same_c, _, fp_same_w = scan.footprint_libs

    _sym_item(w, SYM_C).setCheckState(0, Qt.CheckState.Checked)

    assert fp_same_c.selected is True
    assert _fp_item(w, SAME_FP_C).checkState(0) == Qt.CheckState.Checked
    assert fp_same_w.selected is False
    assert _fp_item(w, SAME_FP_W).checkState(0) == Qt.CheckState.Unchecked


def test_wurth_symbol_never_changes_custom_footprints(qtbot):
    scan = _same_fp_scan()
    w = _make_widget(qtbot, scan)
    fp_same_c, fp_w, _ = scan.footprint_libs

    _sym_item(w, SYM_C).setCheckState(0, Qt.CheckState.Checked)
    _sym_item(w, SYM_W).setCheckState(0, Qt.CheckState.Checked)

    assert fp_w.selected is True
    assert fp_same_c.selected is True
    assert _fp_item(w, SAME_FP_C).checkState(0) == Qt.CheckState.Checked


def test_toggling_a_symbol_recomputes_its_source_and_unchecks_standalone_footprint(qtbot):
    # Pins CURRENT behaviour (CONCERNS.md "Footprint checkboxes are overwritten by symbol
    # state"): a symbol toggle recomputes every footprint of its source from the selected
    # symbols, so a footprint selected without any referencing symbol is dropped.
    solo = FootprintLibrary("Solo", "Custom/Footprints/Solo.pretty", "Custom", selected=True)
    scan = ScanResult(
        symbol_libs=[
            SymbolLibrary(
                "Sym_C", SYM_C, "Custom",
                footprint_refs=[FootprintRef("FP_C", "A", True)],
            ),
        ],
        footprint_libs=[FootprintLibrary("FP_C", FP_C, "Custom"), solo],
    )
    w = _make_widget(qtbot, scan)
    assert solo.selected is True

    _sym_item(w, SYM_C).setCheckState(0, Qt.CheckState.Checked)

    assert solo.selected is False
    assert _fp_item(w, "Custom/Footprints/Solo.pretty").checkState(0) == Qt.CheckState.Unchecked
    assert scan.footprint_libs[0].selected is True


def test_updating_flag_is_clear_after_operations(qtbot):
    scan = _same_fp_scan()
    w = _make_widget(qtbot, scan)

    _sym_item(w, SYM_C).setCheckState(0, Qt.CheckState.Checked)
    w.select_all()
    w.deselect_all()

    assert w._updating is False


# ── collision mark and mutual exclusion (D-01, HARD-08) ──

SAME_SYM_C = "Custom/Symbols/Same.kicad_sym"
SAME_SYM_W = "WurthElektronik/KiCad-Library/symbols/Same.kicad_sym"
OWN_SYM_C = "Custom/Symbols/Own_C.kicad_sym"
OWN_SYM_W = "WurthElektronik/KiCad-Library/symbols/Own_W.kicad_sym"
OWN_FP_C = "Custom/Footprints/Own_C.pretty"
OWN_FP_W = "WurthElektronik/KiCad-Library/footprints/Own_W.pretty"


def _collision_scan():
    """Symbols and footprints named 'Same' collide between Custom and WurthElektronik.

    The Wurth 'Own_W' symbol references both its own footprint and 'Same', so the Wurth
    'Same' footprint is wanted by a selected symbol and only the peer rule can hold it back.
    """
    return ScanResult(
        symbol_libs=[
            SymbolLibrary(
                "Same", SAME_SYM_C, "Custom",
                footprint_refs=[FootprintRef("Same", "A", True)],
                collision_peers=[SAME_SYM_W],
            ),
            SymbolLibrary(
                "Own_C", OWN_SYM_C, "Custom",
                footprint_refs=[FootprintRef("Own_C", "A", True)],
            ),
            SymbolLibrary(
                "Same", SAME_SYM_W, "WurthElektronik",
                footprint_refs=[FootprintRef("Same", "A", True)],
                collision_peers=[SAME_SYM_C],
            ),
            SymbolLibrary(
                "Own_W", OWN_SYM_W, "WurthElektronik",
                footprint_refs=[FootprintRef("Own_W", "A", True), FootprintRef("Same", "B", True)],
            ),
        ],
        footprint_libs=[
            FootprintLibrary("Same", SAME_FP_C, "Custom", collision_peers=[SAME_FP_W]),
            FootprintLibrary("Own_C", OWN_FP_C, "Custom"),
            FootprintLibrary("Same", SAME_FP_W, "WurthElektronik", collision_peers=[SAME_FP_C]),
            FootprintLibrary("Own_W", OWN_FP_W, "WurthElektronik"),
        ],
    )


def _lib(scan, rel_path):
    for lib in [*scan.symbol_libs, *scan.footprint_libs]:
        if lib.rel_path == rel_path:
            return lib
    raise KeyError(rel_path)


def _assert_invariants(w, scan):
    """At most one selected per collided pair, no stuck guard, nicknames untouched."""
    assert w._updating is False
    for libs, items in ((scan.symbol_libs, w._sym_items), (scan.footprint_libs, w._fp_items)):
        for lib in libs:
            assert items[lib.rel_path].text(0) == lib.nickname
            for peer in lib.collision_peers:
                assert not (lib.selected and _lib(scan, peer).selected)
            # item state mirrors the model flag
            expected = Qt.CheckState.Checked if lib.selected else Qt.CheckState.Unchecked
            assert items[lib.rel_path].checkState(0) == expected


def test_collided_symbol_is_marked_with_collision_status_and_tooltip(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    for rel_path, peer in ((SAME_SYM_C, SAME_SYM_W), (SAME_SYM_W, SAME_SYM_C)):
        item = _sym_item(w, rel_path)
        assert item.text(0) == "Same"
        assert item.text(3) == "Collision"
        assert not item.icon(3).isNull()
        assert peer in item.toolTip(0)
        for col in range(item.columnCount()):
            assert item.foreground(col).color().name().upper() == theme.AMBER.upper()

    # A non-collided symbol keeps the normal status
    assert _sym_item(w, OWN_SYM_C).text(3) == "OK"


def test_collided_footprint_is_marked_with_collision_status_and_tooltip(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    for rel_path, peer in ((SAME_FP_C, SAME_FP_W), (SAME_FP_W, SAME_FP_C)):
        item = _fp_item(w, rel_path)
        assert item.text(0) == "Same"
        assert item.text(2) == "Collision"
        assert not item.icon(2).isNull()
        assert peer in item.toolTip(0)
        for col in range(item.columnCount()):
            assert item.foreground(col).color().name().upper() == theme.AMBER.upper()

    assert _fp_item(w, OWN_FP_C).text(2) == "OK"


def test_collision_tooltip_also_mentions_missing_footprints(qtbot):
    scan = ScanResult(symbol_libs=[
        SymbolLibrary(
            "Same", SAME_SYM_C, "Custom",
            footprint_refs=[FootprintRef("Gone", "A", False)],
            collision_peers=[SAME_SYM_W],
        ),
        SymbolLibrary("Same", SAME_SYM_W, "WurthElektronik", collision_peers=[SAME_SYM_C]),
    ])
    w = _make_widget(qtbot, scan)

    item = _sym_item(w, SAME_SYM_C)
    assert item.text(3) == "Collision"
    assert "Missing FP" in item.toolTip(0)


def test_checking_a_collided_symbol_unchecks_its_peer(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)
    same_c, same_w = _lib(scan, SAME_SYM_C), _lib(scan, SAME_SYM_W)

    _sym_item(w, SAME_SYM_W).setCheckState(0, Qt.CheckState.Checked)
    assert (same_c.selected, same_w.selected) == (False, True)
    _assert_invariants(w, scan)

    _sym_item(w, SAME_SYM_C).setCheckState(0, Qt.CheckState.Checked)
    assert (same_c.selected, same_w.selected) == (True, False)
    assert _sym_item(w, SAME_SYM_W).checkState(0) == Qt.CheckState.Unchecked
    _assert_invariants(w, scan)

    # and the reverse
    _sym_item(w, SAME_SYM_W).setCheckState(0, Qt.CheckState.Checked)
    assert (same_c.selected, same_w.selected) == (False, True)
    _assert_invariants(w, scan)


def test_checking_a_collided_footprint_unchecks_its_peer(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)
    same_c, same_w = _lib(scan, SAME_FP_C), _lib(scan, SAME_FP_W)

    _fp_item(w, SAME_FP_W).setCheckState(0, Qt.CheckState.Checked)
    _fp_item(w, SAME_FP_C).setCheckState(0, Qt.CheckState.Checked)
    assert (same_c.selected, same_w.selected) == (True, False)
    _assert_invariants(w, scan)

    _fp_item(w, SAME_FP_W).setCheckState(0, Qt.CheckState.Checked)
    assert (same_c.selected, same_w.selected) == (False, True)
    _assert_invariants(w, scan)


def test_checking_group_header_selects_custom_same_and_unchecks_wurth_same(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)
    same_c, same_w = _lib(scan, SAME_SYM_C), _lib(scan, SAME_SYM_W)

    _sym_item(w, SAME_SYM_W).setCheckState(0, Qt.CheckState.Checked)
    w._sym_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)

    assert (same_c.selected, same_w.selected) == (True, False)
    _assert_invariants(w, scan)


def test_group_header_with_two_same_source_peers_selects_at_most_one(qtbot):
    a, b = "Custom/A/Same.kicad_sym", "Custom/B/Same.kicad_sym"
    scan = ScanResult(symbol_libs=[
        SymbolLibrary("Same", a, "Custom", collision_peers=[b]),
        SymbolLibrary("Same", b, "Custom", collision_peers=[a]),
    ])
    w = _make_widget(qtbot, scan)

    w._sym_tree.topLevelItem(0).setCheckState(0, Qt.CheckState.Checked)

    assert sum(lib.selected for lib in scan.symbol_libs) == 1
    _assert_invariants(w, scan)


def test_unchecking_a_symbol_leaves_a_collided_peer_alone(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    _sym_item(w, SAME_SYM_C).setCheckState(0, Qt.CheckState.Checked)
    _sym_item(w, SAME_SYM_C).setCheckState(0, Qt.CheckState.Unchecked)

    assert not _lib(scan, SAME_SYM_C).selected
    assert not _lib(scan, SAME_SYM_W).selected
    _assert_invariants(w, scan)


def test_select_all_prefers_custom_for_collided_pairs(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    w.select_all()

    assert _lib(scan, SAME_SYM_C).selected is True
    assert _lib(scan, SAME_SYM_W).selected is False
    assert _lib(scan, SAME_FP_C).selected is True
    assert _lib(scan, SAME_FP_W).selected is False
    # every non-collided library is selected
    for rel_path in (OWN_SYM_C, OWN_SYM_W, OWN_FP_C, OWN_FP_W):
        assert _lib(scan, rel_path).selected is True
    _assert_invariants(w, scan)


def test_select_all_group_headers_reflect_the_collision_choice(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    w.select_all()

    for tree in (w._sym_tree, w._fp_tree):
        assert tree.topLevelItem(0).checkState(0) == Qt.CheckState.Checked
        assert tree.topLevelItem(1).checkState(0) == Qt.CheckState.PartiallyChecked


def test_select_all_twice_gives_the_same_selection(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    w.select_all()
    first = [lib.selected for lib in [*scan.symbol_libs, *scan.footprint_libs]]
    w.select_all()
    second = [lib.selected for lib in [*scan.symbol_libs, *scan.footprint_libs]]

    assert first == second
    _assert_invariants(w, scan)


def test_select_all_ignores_a_previously_selected_wurth_peer(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    _sym_item(w, SAME_SYM_W).setCheckState(0, Qt.CheckState.Checked)
    w.select_all()

    assert _lib(scan, SAME_SYM_C).selected is True
    assert _lib(scan, SAME_SYM_W).selected is False
    _assert_invariants(w, scan)


def test_deselect_all_clears_everything_after_select_all(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    w.select_all()
    w.deselect_all()

    assert not any(lib.selected for lib in [*scan.symbol_libs, *scan.footprint_libs])
    _assert_invariants(w, scan)


def test_selected_wurth_symbol_does_not_check_wurth_footprint_when_custom_peer_selected(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    # Custom 'Same' footprint is selected, then a Wurth symbol that references 'Same' is checked
    _fp_item(w, SAME_FP_C).setCheckState(0, Qt.CheckState.Checked)
    _sym_item(w, OWN_SYM_W).setCheckState(0, Qt.CheckState.Checked)

    assert _lib(scan, SAME_FP_C).selected is True
    assert _lib(scan, SAME_FP_W).selected is False
    assert _lib(scan, OWN_FP_W).selected is True
    _assert_invariants(w, scan)


def test_switching_collided_symbol_moves_its_footprint_too(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    _sym_item(w, SAME_SYM_W).setCheckState(0, Qt.CheckState.Checked)
    assert _lib(scan, SAME_FP_W).selected is True
    _sym_item(w, SAME_SYM_C).setCheckState(0, Qt.CheckState.Checked)

    # Wurth symbol dropped, so the Wurth footprint is released and the Custom one taken
    assert _lib(scan, SAME_FP_W).selected is False
    assert _lib(scan, SAME_FP_C).selected is True
    _assert_invariants(w, scan)


def test_collision_handling_never_renames_a_library(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)

    w.select_all()
    w.deselect_all()
    _sym_item(w, SAME_SYM_W).setCheckState(0, Qt.CheckState.Checked)

    assert [lib.nickname for lib in scan.symbol_libs] == ["Same", "Own_C", "Same", "Own_W"]
    assert [lib.nickname for lib in scan.footprint_libs] == ["Same", "Own_C", "Same", "Own_W"]
    _assert_invariants(w, scan)


# ── Phase 5 shared theme (UI-SPEC "Shared theme module") ──


def test_theme_constants_match_ui_spec():
    from kicad_lib_manager.widgets import theme

    expected = {
        "AMBER": "#8A5200",
        "AMBER_TINT": "#FFF8E1",
        "ERROR": "#CC0000",
        "ERROR_TINT": "#FDECEA",
        "SUCCESS": "#007700",
        "SUCCESS_TINT": "#E6F4EA",
        "ACCENT": "#0078D4",
        "LINK": "#0057A0",
        "MUTED": "#595959",
        "SURFACE": "#F5F7FA",
        "SURFACE_HEADER": "#EEF1F5",
        "BORDER": "#C8C8C8",
    }
    for name, value in expected.items():
        assert getattr(theme, name) == value, name
    assert (theme.SP_XS, theme.SP_SM, theme.SP_MD, theme.SP_LG, theme.SP_XL) == (4, 8, 16, 24, 32)
    assert (theme.HEADING_PT, theme.DISPLAY_PT) == (10, 12)
    assert (theme.MONO_FAMILY, theme.MONO_PT) == ("Consolas", 9)
    assert theme.PRIMARY_BUTTON_QSS == (
        "QPushButton { background-color: #0078D4; color: white; padding: 8px 16px; "
        "font-weight: bold; min-height: 12px; }\n"
        "QPushButton:disabled { background-color: #E1E1E1; color: #595959; }"
    )
    assert "padding: 8px 16px" in theme.PRIMARY_BUTTON_QSS
    assert "QPushButton:disabled" in theme.PRIMARY_BUTTON_QSS
    assert 'QFrame#fieldFrame[blocked="true"]' in theme.FIELD_FRAME_QSS
    assert "QFrame#fieldFrame {" in theme.FIELD_FRAME_QSS
    assert "#8A5200" in theme.FIELD_FRAME_QSS


def test_theme_imports_no_qt():
    code = (
        "import sys, importlib.util\n"
        "spec = importlib.util.spec_from_file_location('theme_probe', sys.argv[1])\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "print([n for n in sorted(sys.modules) if n.split('.')[0] in ('PySide6', 'shiboken6')])\n"
    )
    theme_file = Path(__file__).resolve().parent.parent / "kicad_lib_manager" / "widgets" / "theme.py"
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(theme_file)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


def test_log_panel_warning_is_amber(qtbot):
    from kicad_lib_manager.models import Issue, Severity
    from kicad_lib_manager.widgets import theme
    from kicad_lib_manager.widgets.log_panel import COLORS, LogPanel

    assert COLORS["warning"] == theme.AMBER == "#8A5200"
    assert COLORS["info"] == "#000000"
    assert COLORS["error"] == "#CC0000"
    assert COLORS["success"] == "#007700"

    panel = LogPanel()
    qtbot.addWidget(panel)
    panel.log_issue(Issue(Severity.WARNING, "x.y", "careful"))
    assert "#8a5200" in panel._text.toHtml().lower()


# ── Robust populate, visible Status column, reveal() (02-UI-REVIEW fixes 1-2, D-16) ──


def test_populate_resets_updating_after_error(qtbot, monkeypatch, scan):
    w = LibraryTableWidget()
    qtbot.addWidget(w)

    def boom(self, lib):
        raise RuntimeError("tip failed")

    monkeypatch.setattr(LibraryTableWidget, "_collision_tip", boom)
    with pytest.raises(RuntimeError):
        w.populate(_collision_scan())
    assert w._updating is False

    monkeypatch.undo()
    w.populate(scan)
    assert w._updating is False

    _sym_item(w, SYM_C).setCheckState(0, Qt.CheckState.Checked)
    assert scan.symbol_libs[0].selected is True


def test_symbol_tree_columns_fit(qtbot, scan):
    from PySide6.QtWidgets import QHeaderView

    w = _make_widget(qtbot, scan)
    sym_header = w._sym_tree.header()
    fp_header = w._fp_tree.header()
    mode = QHeaderView.ResizeMode

    assert [sym_header.sectionResizeMode(i) for i in range(4)] == [
        mode.Interactive, mode.Interactive, mode.Stretch, mode.ResizeToContents,
    ]
    assert [fp_header.sectionResizeMode(i) for i in range(3)] == [
        mode.Interactive, mode.Interactive, mode.ResizeToContents,
    ]
    for header in (sym_header, fp_header):
        assert (header.sectionSize(0), header.sectionSize(1)) == (240, 100)

    w.resize(1100, 500)
    w.show()
    qtbot.waitExposed(w)
    viewport_width = w._sym_tree.viewport().width()
    assert sym_header.sectionPosition(3) < viewport_width
    assert sym_header.sectionPosition(3) + sym_header.sectionSize(3) <= viewport_width


def test_status_cell_tooltip(qtbot):
    scan = ScanResult(
        symbol_libs=[
            SymbolLibrary(
                "Gone_Sym", "Custom/Symbols/Gone_Sym.kicad_sym", "Custom",
                footprint_refs=[FootprintRef("Gone", "A", False)],
            ),
            SymbolLibrary("Fine", "Custom/Symbols/Fine.kicad_sym", "Custom"),
            SymbolLibrary(
                "Same", SAME_SYM_C, "Custom",
                footprint_refs=[FootprintRef("Gone", "A", False)],
                collision_peers=[SAME_SYM_W],
            ),
            SymbolLibrary("Same", SAME_SYM_W, "WurthElektronik", collision_peers=[SAME_SYM_C]),
        ],
        footprint_libs=[
            FootprintLibrary("Same", SAME_FP_C, "Custom", collision_peers=[SAME_FP_W]),
            FootprintLibrary("Same", SAME_FP_W, "WurthElektronik", collision_peers=[SAME_FP_C]),
            FootprintLibrary("Own_C", OWN_FP_C, "Custom"),
        ],
    )
    w = _make_widget(qtbot, scan)

    assert _sym_item(w, "Custom/Symbols/Gone_Sym.kicad_sym").toolTip(3) == "Missing FP"
    assert _sym_item(w, "Custom/Symbols/Fine.kicad_sym").toolTip(3) == "OK"

    collided_sym = _sym_item(w, SAME_SYM_C)
    assert SAME_SYM_W in collided_sym.toolTip(3)
    assert collided_sym.toolTip(3).endswith("; Missing FP")
    assert SAME_SYM_C in _sym_item(w, SAME_SYM_W).toolTip(3)

    collided_fp = _fp_item(w, SAME_FP_C)
    assert SAME_FP_W in collided_fp.toolTip(2)
    assert _fp_item(w, OWN_FP_C).toolTip(2) == "OK"


def test_reveal_makes_rows_current_and_visible(qtbot, scan):
    w = _make_widget(qtbot, scan)
    w._sym_tree.collapseAll()
    w._fp_tree.collapseAll()
    scan.symbol_libs[1].selected = True
    states_before = {
        key: item.checkState(0)
        for items in (w._sym_items, w._fp_items) for key, item in items.items()
    }
    selected_before = [lib.selected for lib in [*scan.symbol_libs, *scan.footprint_libs]]

    w.reveal(SYM_C, FP_C)

    sym_item, fp_item = _sym_item(w, SYM_C), _fp_item(w, FP_C)
    assert w._sym_tree.currentItem() is sym_item
    assert w._fp_tree.currentItem() is fp_item
    assert sym_item.parent().isExpanded()
    assert fp_item.parent().isExpanded()
    # only the revealed source opens; the other group stays collapsed
    assert not _sym_item(w, SYM_W).parent().isExpanded()
    assert not _fp_item(w, FP_W).parent().isExpanded()
    assert states_before == {
        key: item.checkState(0)
        for items in (w._sym_items, w._fp_items) for key, item in items.items()
    }
    assert selected_before == [lib.selected for lib in [*scan.symbol_libs, *scan.footprint_libs]]
    assert w._updating is False

    # unknown or absent paths are skipped silently
    w.reveal("missing", None)
    w.reveal(None, "missing")
    w.reveal(None, None)


# ── Rescan this library (quick 261027-gg7) ────────────────────────────────

def _menu_texts(menu):
    return [a.text() for a in menu.actions() if not a.isSeparator()]


def test_library_row_menu_offers_rescan_and_emits_kind_and_path(widget, qtbot):
    for tree, item, kind, rel_path in (
        (widget._sym_tree, _sym_item(widget, SYM_C), "symbol", SYM_C),
        (widget._fp_tree, _fp_item(widget, FP_W), "footprint", FP_W),
    ):
        menu = widget._build_context_menu(tree, item)
        assert _menu_texts(menu) == ["Expand All", "Collapse All", "Rescan this library"]
        action = menu.actions()[-1]
        assert action.isEnabled()
        with qtbot.waitSignal(widget.library_rescan_requested) as blocker:
            action.trigger()
        assert blocker.args == [kind, rel_path]


def test_other_rows_and_empty_spots_have_no_rescan_entry(qtbot):
    from kicad_lib_manager.models import SymbolEntry

    scan = ScanResult(
        symbol_libs=[SymbolLibrary("Sym_C", SYM_C, "Custom", symbols=[SymbolEntry("PART", status="new")])],
        footprint_libs=[FootprintLibrary("FP_C", FP_C, "Custom")],
    )
    w = _make_widget(qtbot, scan)
    group = w._sym_tree.topLevelItem(0)
    child = _sym_item(w, SYM_C).child(0)
    assert child is not None

    # the part row of Custom is the one row that gains an entry (Delete Part..., plan 22-18); no row has Rescan this library
    for item in (group, None):
        menu = w._build_context_menu(w._sym_tree, item)
        assert _menu_texts(menu) == ["Expand All", "Collapse All"]
    assert _menu_texts(w._build_context_menu(w._sym_tree, child)) == ["Expand All", "Collapse All", "Delete Part..."]


# ── Delete Part... (plan 22-18, D-13) ──────────────────────────────────────────────────────────────

def _part_scan():
    """Parts in Custom (a library directly in Symbols and one in a subfolder), Wurth, a third-party library and an add-on."""
    from kicad_lib_manager.models import SymbolEntry, Violation

    return ScanResult(
        symbol_libs=[
            SymbolLibrary("Atomic_A", "Custom/Symbols/Atomic_A.kicad_sym", "Custom", atomic=True,
                          symbols=[SymbolEntry("LM324N"), SymbolEntry("BAD", violations=[Violation("footprint", "No footprint")])]),
            SymbolLibrary("Atomic_B", "Custom/Symbols/Sub/Atomic_B.kicad_sym", "Custom", atomic=True,
                          symbols=[SymbolEntry("LM324N")]),
            SymbolLibrary("Sym_W", SYM_W, "WurthElektronik", symbols=[SymbolEntry("W1", status="new")]),
            SymbolLibrary("Sym_T", "ThirdParty/x/Sym_T.kicad_sym", "ThirdParty", symbols=[SymbolEntry("T1", status="new")]),
        ],
        footprint_libs=[FootprintLibrary("FP_C", FP_C, "Custom")],
    )


def _row(widget, rel_path, index=0):
    return widget._sym_items[rel_path].child(index)


def test_delete_part_is_offered_on_a_part_row_of_custom_only(qtbot):
    w = _make_widget(qtbot, _part_scan())
    for rel_path in ("Custom/Symbols/Atomic_A.kicad_sym", "Custom/Symbols/Sub/Atomic_B.kicad_sym"):
        menu = w._build_context_menu(w._sym_tree, _row(w, rel_path))
        assert _menu_texts(menu) == ["Expand All", "Collapse All", "Delete Part..."]
        assert [a.isSeparator() for a in menu.actions()] == [False, False, True, False]
    # library rows, source groups, Wurth and ThirdParty parts, the problem rows of a failing part and a footprint row: no entry
    bad_row = _row(w, "Custom/Symbols/Atomic_A.kicad_sym", 1)
    assert bad_row.childCount() >= 1
    others = [
        w._sym_items["Custom/Symbols/Atomic_A.kicad_sym"], w._sym_tree.topLevelItem(0),
        _row(w, SYM_W), _row(w, "ThirdParty/x/Sym_T.kicad_sym"), bad_row.child(0),
    ]
    for item in others:
        assert "Delete Part..." not in _menu_texts(w._build_context_menu(w._sym_tree, item))
    assert "Delete Part..." not in _menu_texts(w._build_context_menu(w._fp_tree, _fp_item(w, FP_C)))


def test_delete_part_entry_emits_the_library_path_and_the_part_name(qtbot):
    w = _make_widget(qtbot, _part_scan())
    menu = w._build_context_menu(w._sym_tree, _row(w, "Custom/Symbols/Sub/Atomic_B.kicad_sym"))
    with qtbot.waitSignal(w.delete_part_requested) as blocker:
        menu.actions()[-1].trigger()
    assert blocker.args == ["Custom/Symbols/Sub/Atomic_B.kicad_sym", "LM324N"]


def test_delete_part_entry_follows_the_state_the_window_gives_it(qtbot):
    w = _make_widget(qtbot, _part_scan())
    item = _row(w, "Custom/Symbols/Atomic_A.kicad_sym")
    assert w._build_context_menu(w._sym_tree, item).actions()[-1].isEnabled()
    w.set_delete_part_state(False, "Wait for the scan to finish.")
    action = w._build_context_menu(w._sym_tree, item).actions()[-1]
    assert not action.isEnabled()
    assert action.toolTip() == action.statusTip() == "Wait for the scan to finish."
    w.set_delete_part_state(True, "")
    assert w._build_context_menu(w._sym_tree, item).actions()[-1].isEnabled()


def test_selected_part_is_the_one_selected_part_row_of_custom(qtbot):
    w = _make_widget(qtbot, _part_scan())
    changes = []
    w.part_selection_changed.connect(lambda: changes.append(1))
    assert w.selected_part() is None
    for item, expected in (
        (_row(w, "Custom/Symbols/Atomic_A.kicad_sym"), ("Custom/Symbols/Atomic_A.kicad_sym", "LM324N")),
        (_row(w, "Custom/Symbols/Sub/Atomic_B.kicad_sym"), ("Custom/Symbols/Sub/Atomic_B.kicad_sym", "LM324N")),
        (w._sym_items["Custom/Symbols/Atomic_A.kicad_sym"], None),
        (_row(w, SYM_W), None),
        (_row(w, "ThirdParty/x/Sym_T.kicad_sym"), None),
        (_row(w, "Custom/Symbols/Atomic_A.kicad_sym", 1).child(0), None),
    ):
        w._sym_tree.clearSelection()
        w._sym_tree.setCurrentItem(item)
        assert w.selected_part() == expected
    assert changes  # the window is told when the selection moves
    # two part rows selected is not one part
    w._sym_tree.setSelectionMode(w._sym_tree.SelectionMode.ExtendedSelection)
    w._sym_tree.clearSelection()
    _row(w, "Custom/Symbols/Atomic_A.kicad_sym").setSelected(True)
    _row(w, "Custom/Symbols/Sub/Atomic_B.kicad_sym").setSelected(True)
    assert w.selected_part() is None


def test_an_addon_row_never_offers_delete_part(qtbot):
    from kicad_lib_manager.models import SymbolEntry

    w = _make_widget(qtbot, _part_scan())
    scan = _addon_scan()
    scan.packages[0].symbol_libs[0].source = "Custom"  # even a library that claims the own source stays read-only here
    scan.packages[0].symbol_libs[0].symbols = [SymbolEntry("ADDON_PART")]
    w.set_addons(scan)
    group = _addon_group(w._sym_tree)
    for item in _addon_items(group):
        assert w.selected_part() is None
        assert "Delete Part..." not in _menu_texts(w._build_context_menu(w._sym_tree, item))


def test_rescan_entry_is_disabled_while_a_scan_runs(widget):
    widget.set_library_rescan_enabled(False)
    action = widget._build_context_menu(widget._sym_tree, _sym_item(widget, SYM_C)).actions()[-1]
    assert action.text() == "Rescan this library"
    assert not action.isEnabled()

    widget.set_library_rescan_enabled(True)
    assert widget._build_context_menu(widget._sym_tree, _sym_item(widget, SYM_C)).actions()[-1].isEnabled()


# ── The read-only KiCad add-ons group (Phase 17 plan 31, D-41) ────────────

ADDON_SYM = "symbols/com_github_acme_demo-lib/Demo.kicad_sym"
ADDON_FP = "footprints/com_github_acme_demo-lib/Demo.pretty"


def _addon_scan(missing_link=False):
    package = AddonPackage(
        "com_github_acme_demo-lib", "Demo Library",
        symbol_libs=[SymbolLibrary(
            "PCM_Demo", ADDON_SYM, "com_github_acme_demo-lib",
            footprint_refs=[FootprintRef("PCM_Demo", "R_0603", not missing_link)],
        )],
        footprint_libs=[FootprintLibrary("PCM_Demo", ADDON_FP, "com_github_acme_demo-lib")],
    )
    return AddonScan(Path("3rdparty"), "PCM_", [package])


def _addon_group(tree):
    for index in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(index)
        if item.text(0) == ADDONS_GROUP_TEXT:
            return item
    return None


def _addon_items(group):
    stack = [group]
    while stack:
        item = stack.pop()
        yield item
        stack.extend(item.child(i) for i in range(item.childCount()))


def _addon_snapshot(w):
    """The check state of every item of the group in both trees (None where there is no check state)."""
    return [
        item.data(0, Qt.ItemDataRole.CheckStateRole)
        for tree in (w._sym_tree, w._fp_tree)
        for item in _addon_items(_addon_group(tree))
    ]


def test_add_ons_group_is_read_only(widget, scan, qtbot):
    widget.set_addons(_addon_scan())
    sym_group, fp_group = _addon_group(widget._sym_tree), _addon_group(widget._fp_tree)
    assert sym_group is not None and fp_group is not None
    assert widget._sym_tree.topLevelItem(widget._sym_tree.topLevelItemCount() - 1) is sym_group
    assert widget._fp_tree.topLevelItem(widget._fp_tree.topLevelItemCount() - 1) is fp_group
    assert sym_group.child(0).text(0) == "Demo Library" and sym_group.child(0).child(0).text(0) == "PCM_Demo"
    assert _addon_snapshot(widget) == [None] * 6
    for tree in (widget._sym_tree, widget._fp_tree):
        assert not any(item.flags() & Qt.ItemFlag.ItemIsUserCheckable for item in _addon_items(_addon_group(tree)))

    # Select All and Deselect All never touch the group, and the libraries in it never become selected
    addon_libs = [
        item.data(0, Qt.ItemDataRole.UserRole)
        for tree in (widget._sym_tree, widget._fp_tree) for item in _addon_items(_addon_group(tree))
        if item.parent() is not None and item.parent().parent() is not None
    ]
    assert len(addon_libs) == 2
    widget.select_all()
    assert _addon_snapshot(widget) == [None] * 6
    assert not any(lib.selected for lib in addon_libs)
    assert all(lib.selected for lib in scan.symbol_libs + scan.footprint_libs)
    widget.deselect_all()
    assert _addon_snapshot(widget) == [None] * 6
    assert not any(lib.selected for lib in scan.symbol_libs + scan.footprint_libs)

    # A click on a row of the group changes nothing
    widget.resize(900, 500)
    widget.show()
    qtbot.waitExposed(widget)
    for tree in (widget._sym_tree, widget._fp_tree):
        for item in _addon_items(_addon_group(tree)):
            rect = tree.visualItemRect(item)
            with qtbot.assertNotEmitted(tree.itemChanged):
                qtbot.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
            with qtbot.assertNotEmitted(tree.itemChanged):
                qtbot.mouseClick(tree.viewport(), Qt.MouseButton.LeftButton, pos=rect.topLeft() + QPoint(3, 3))
    assert _addon_snapshot(widget) == [None] * 6
    assert not any(lib.selected for lib in addon_libs)
    assert not any(lib.selected for lib in scan.symbol_libs + scan.footprint_libs)

    # The group survives a populate with a new scan result; set_addons(None) takes it away
    widget.populate(ScanResult(symbol_libs=[SymbolLibrary("Sym_C", SYM_C, "Custom")]))
    assert _addon_group(widget._sym_tree) is not None and _addon_group(widget._fp_tree) is not None
    assert widget._sym_tree.topLevelItemCount() == 2
    widget.set_addons(None)
    assert _addon_group(widget._sym_tree) is None and _addon_group(widget._fp_tree) is None
    assert widget._sym_tree.topLevelItemCount() == 1


def test_add_ons_group_context_menu_has_no_rescan(widget):
    widget.set_addons(_addon_scan())
    for tree in (widget._sym_tree, widget._fp_tree):
        for item in _addon_items(_addon_group(tree)):
            assert _menu_texts(widget._build_context_menu(tree, item)) == ["Expand All", "Collapse All"]
    # a row of the app's own scan keeps its Rescan entry beside the group
    assert "Rescan this library" in _menu_texts(widget._build_context_menu(widget._sym_tree, _sym_item(widget, SYM_C)))


def test_own_rows_still_drive_each_other_beside_the_group(widget, scan):
    widget.set_addons(_addon_scan())
    _sym_item(widget, SYM_C).setCheckState(0, Qt.CheckState.Checked)
    assert scan.footprint_libs[0].selected and not scan.footprint_libs[1].selected
    assert _addon_snapshot(widget) == [None] * 6


def test_a_broken_link_in_the_group_is_amber_missing_fp(widget):
    widget.set_addons(_addon_scan(missing_link=True))
    row = _addon_group(widget._sym_tree).child(0).child(0)
    assert row.text(3) == "Missing FP"
    assert row.foreground(0).color().name().lower() == theme.AMBER.lower()
    ok = _addon_group(widget._fp_tree).child(0).child(0)
    assert ok.text(2) == "OK"


def test_symbols_heading_holds_added_widgets(qtbot, widget):
    from PySide6.QtWidgets import QLabel, QPushButton

    first, second = QPushButton("One"), QPushButton("Two")
    widget.add_symbols_heading_widget(first)
    widget.add_symbols_heading_widget(second)
    widget.resize(900, 400)
    widget.show()
    qtbot.waitExposed(widget)

    label = next(item for item in widget.findChildren(QLabel) if item.text() == "Symbols")
    assert label.font().bold()
    assert first.parent() is widget and second.parent() is widget

    def top_left(item):
        return item.mapTo(widget, QPoint(0, 0))

    # one row: the label first, then the buttons in the order they were added, all above the symbol tree
    centres = [top_left(item).y() + item.height() // 2 for item in (label, first, second)]
    assert max(centres) - min(centres) <= 6
    assert top_left(label).x() < top_left(first).x() < top_left(second).x()
    tree_top = widget._sym_tree.mapTo(widget, QPoint(0, 0)).y()
    assert all(top_left(item).y() + item.height() <= tree_top for item in (label, first, second))
    # the buttons stay in the left half, beside the Symbols heading, never over the Footprints column
    assert top_left(second).x() + second.width() < widget._fp_tree.mapTo(widget, QPoint(0, 0)).x()


def test_the_trees_carry_no_import_button(qtbot, scan):
    """A11: Import Part sits in the window's action bar, so the trees hold no button and no item widget."""
    from PySide6.QtWidgets import QToolButton

    w = LibraryTableWidget()
    qtbot.addWidget(w)
    for result in (scan, ScanResult()):
        w.populate(result)
        for tree in (w._sym_tree, w._fp_tree):
            for index in range(tree.topLevelItemCount()):
                item = tree.topLevelItem(index)
                assert all(tree.itemWidget(item, column) is None for column in range(tree.columnCount()))
        assert w.findChildren(QToolButton) == []
    assert not hasattr(w, "set_import_action")
    assert not hasattr(w, "import_button")


# -- the tick lock (A8, A10): no project in the box, so no tick can be changed ----------------------------------

LOCK_TIP = "Pick a KiCad project first: the ticks are the libraries of that project."


def _tick_rows(widget):
    """Every group row and library row of both trees (the add-on group and symbol rows excluded)."""
    rows = []
    for tree in (widget._sym_tree, widget._fp_tree):
        for index in range(tree.topLevelItemCount()):
            group = tree.topLevelItem(index)
            if group.data(0, Qt.ItemDataRole.UserRole + 2):
                continue
            rows.append(group)
            rows.extend(group.child(child) for child in range(group.childCount()))
    return rows


def _check_states(widget):
    return [(row.text(0), row.checkState(0)) for row in _tick_rows(widget)]


def _press_space(qtbot, tree, item):
    tree.setCurrentItem(item)
    qtbot.keyClick(tree, Qt.Key.Key_Space)


def test_locked_ticks_cannot_be_changed_and_stay_visible(qtbot, widget, scan):
    widget.show()
    qtbot.waitExposed(widget)
    tree = widget._sym_tree
    row = _sym_item(widget, SYM_C)

    # control: unlocked, the Space key toggles the tick of the current row
    _press_space(qtbot, tree, row)
    assert row.checkState(0) == Qt.CheckState.Checked
    assert scan.symbol_libs[0].selected is True
    _press_space(qtbot, tree, row)
    assert row.checkState(0) == Qt.CheckState.Unchecked

    row.setCheckState(0, Qt.CheckState.Checked)
    states = _check_states(widget)
    rows = _tick_rows(widget)
    own_tips = {id(each): each.toolTip(0) for each in rows}

    widget.set_ticks_locked(True, LOCK_TIP)

    assert widget.ticks_locked() is True
    for each in rows:
        assert not each.flags() & Qt.ItemFlag.ItemIsUserCheckable
        assert each.toolTip(0) == LOCK_TIP
    assert tree.headerItem().toolTip(0) == LOCK_TIP
    assert widget._fp_tree.headerItem().toolTip(0) == LOCK_TIP
    assert _check_states(widget) == states
    assert row.checkState(0) == Qt.CheckState.Checked

    # a locked row ignores the Space key and a double-click on its tick
    _press_space(qtbot, tree, row)
    assert row.checkState(0) == Qt.CheckState.Checked
    assert scan.symbol_libs[0].selected is True
    group = tree.topLevelItem(0)
    _press_space(qtbot, tree, group)
    assert _check_states(widget) == states

    widget.set_ticks_locked(False, "")

    assert widget.ticks_locked() is False
    for each in rows:
        assert each.flags() & Qt.ItemFlag.ItemIsUserCheckable
        assert each.toolTip(0) == own_tips[id(each)]
    assert tree.headerItem().toolTip(0) == ""
    assert _check_states(widget) == states


def test_unlocking_gives_a_collision_row_its_own_tip_back(qtbot):
    scan = _collision_scan()
    w = _make_widget(qtbot, scan)
    row = _sym_item(w, SAME_SYM_C)
    own = row.toolTip(0)
    assert own

    w.set_ticks_locked(True, LOCK_TIP)
    assert row.toolTip(0) == LOCK_TIP
    w.set_ticks_locked(False, "")
    assert row.toolTip(0) == own


def test_tick_lock_survives_populate(qtbot, widget, scan):
    widget.set_ticks_locked(True, LOCK_TIP)
    scan.symbol_libs[0].selected = True
    widget.populate(scan)

    assert widget.ticks_locked() is True
    for each in _tick_rows(widget):
        assert not each.flags() & Qt.ItemFlag.ItemIsUserCheckable
        assert each.toolTip(0) == LOCK_TIP
    assert _sym_item(widget, SYM_C).checkState(0) == Qt.CheckState.Checked

    # a programmatic tick (Select All of the window, a read-back) still works and the rows stay locked
    widget.select_all()
    assert all(lib.selected for lib in scan.symbol_libs)
    assert _sym_item(widget, SYM_W).checkState(0) == Qt.CheckState.Checked
    for each in _tick_rows(widget):
        assert not each.flags() & Qt.ItemFlag.ItemIsUserCheckable
    widget.deselect_all()
    assert not any(lib.selected for lib in scan.symbol_libs)


def test_tick_lock_changes_no_selection(qtbot, scan):
    # a footprint library ticked while its symbol library is not (the split a project may hold)
    scan.footprint_libs[0].selected = True
    w = _make_widget(qtbot, scan)
    before = [(lib.rel_path, lib.selected) for lib in scan.symbol_libs + scan.footprint_libs]
    states = _check_states(w)

    w.set_ticks_locked(True, LOCK_TIP)
    assert [(lib.rel_path, lib.selected) for lib in scan.symbol_libs + scan.footprint_libs] == before
    assert _check_states(w) == states
    w.set_ticks_locked(False, "")
    assert [(lib.rel_path, lib.selected) for lib in scan.symbol_libs + scan.footprint_libs] == before
    assert _check_states(w) == states
    assert _fp_item(w, FP_C).checkState(0) == Qt.CheckState.Checked


def test_tick_lock_keeps_the_addon_group_and_the_menu(qtbot, widget):
    widget.set_addons(_addon_scan())
    addon_rows = []
    for tree in (widget._sym_tree, widget._fp_tree):
        stack = [tree.topLevelItem(index) for index in range(tree.topLevelItemCount())]
        while stack:
            each = stack.pop()
            stack.extend(each.child(child) for child in range(each.childCount()))
            if each.data(0, Qt.ItemDataRole.UserRole + 2):
                addon_rows.append(each)
    assert addon_rows
    before = [(each.flags(), each.toolTip(0)) for each in addon_rows]

    widget.set_ticks_locked(True, LOCK_TIP)

    assert [(each.flags(), each.toolTip(0)) for each in addon_rows] == before
    tree = widget._sym_tree
    assert tree.isEnabled() and widget._fp_tree.isEnabled()
    row = _sym_item(widget, SYM_C)
    menu = widget._build_context_menu(tree, row)
    actions = {action.text(): action for action in menu.actions() if action.text()}
    assert set(actions) == {"Expand All", "Collapse All", "Rescan this library"}
    assert actions["Rescan this library"].isEnabled()

    # rows can be made current, collapsed and expanded
    group = tree.topLevelItem(0)
    tree.setCurrentItem(row)
    assert tree.currentItem() is row
    group.setExpanded(False)
    assert not group.isExpanded()
    group.setExpanded(True)
    assert group.isExpanded()
    tree.collapseAll()
    tree.expandAll()

    # the same call again changes nothing
    widget.set_ticks_locked(True, LOCK_TIP)
    assert widget.ticks_locked() is True


# -- the greyed look of a locked tick (A12): only the pixels of the tick boxes change -----------------------------

def _greyed_scan(scan):
    # Two Custom symbol libraries, one ticked, so the tree holds a checked row, an unchecked row and a partly checked group
    scan.symbol_libs.append(SymbolLibrary("Sym_C2", "Custom/Symbols/Sym_C2.kicad_sym", "Custom"))
    scan.symbol_libs[0].selected = True
    return scan


def _own_rows(tree):
    rows = []
    for index in range(tree.topLevelItemCount()):
        group = tree.topLevelItem(index)
        if group.data(0, Qt.ItemDataRole.UserRole + 2):
            continue
        rows.append(group)
        rows.extend(group.child(child) for child in range(group.childCount()))
    return rows


def _indicator_rects(tree):
    delegate = tree.itemDelegateForColumn(0)
    rects = []
    for row in _own_rows(tree):
        index = tree.indexFromItem(row, 0)
        option = QStyleOptionViewItem()
        tree.initViewItemOption(option)
        option.rect = tree.visualRect(index)
        rects.append(delegate.indicator_rect(option, index))
    return rects


def _masked(image, rects):
    copy = image.copy()
    painter = QPainter(copy)
    for rect in rects:
        painter.fillRect(rect, QColor(255, 0, 255))
    painter.end()
    return copy


def test_locked_ticks_are_drawn_greyed(qtbot, scan):
    w = _make_widget(qtbot, _greyed_scan(scan))
    w.resize(900, 400)  # never shown: grab() paints a hidden widget, and the Windows themes cannot open on a shown offscreen one
    wanted = {"fusion", "windows11", "windowsvista"}
    names = [key for key in QStyleFactory.keys() if key.lower() in wanted]
    assert any(name.lower() == "fusion" for name in names)
    styles = []  # the trees do not own a style set on them
    checked = []
    for name in names:
        style = QStyleFactory.create(name)
        styles.append(style)
        for tree in (w._sym_tree, w._fp_tree):
            tree.setStyle(style)
            tree.expandAll()
        QApplication.processEvents()
        if any(rect.isEmpty() for tree in (w._sym_tree, w._fp_tree) for rect in _indicator_rects(tree)):
            continue  # a style that cannot draw here (the offscreen platform has no Windows theme): no box to compare
        checked.append(name.lower())

        grabs = {}
        for tree in (w._sym_tree, w._fp_tree):
            rects = _indicator_rects(tree)
            unlocked = tree.viewport().grab().toImage()
            w.set_ticks_locked(True, LOCK_TIP)
            QApplication.processEvents()
            locked = tree.viewport().grab().toImage()
            w.set_ticks_locked(False, "")
            QApplication.processEvents()
            again = tree.viewport().grab().toImage()
            grabs[tree] = (rects, unlocked, locked, again)

        for tree, (rects, unlocked, locked, again) in grabs.items():
            for rect in rects:
                assert unlocked.copy(rect) != locked.copy(rect), f"{name}: a tick of {tree} is not greyed"
            assert _masked(unlocked, rects) == _masked(locked, rects), f"{name}: more than the ticks changed"
            assert again == unlocked, f"{name}: unlocking did not bring the normal look back"
    assert "fusion" in checked  # Fusion draws on every platform, so the test never passes without a comparison


def test_greyed_ticks_follow_the_lock(qtbot, widget):
    from kicad_lib_manager.widgets.library_table import _LockedTickDelegate

    rows = {}
    for tree in (widget._sym_tree, widget._fp_tree):
        delegate = tree.itemDelegateForColumn(0)
        assert isinstance(delegate, _LockedTickDelegate)
        assert tree.itemDelegateForColumn(1) is None
        assert tree.itemDelegateForColumn(2) is None
        rows[tree] = [tree.indexFromItem(row, 0) for row in _own_rows(tree)]
        assert rows[tree]
        assert not any(delegate.greyed(index) for index in rows[tree])

    widget.set_addons(_addon_scan())
    before = [
        (row.flags(), row.checkState(0), row.font(0).toString())
        for row in _tick_rows(widget)
    ]
    widget.set_ticks_locked(True, LOCK_TIP)
    for tree in (widget._sym_tree, widget._fp_tree):
        delegate = tree.itemDelegateForColumn(0)
        assert all(delegate.greyed(index) for index in rows[tree])
        # the add-on group, its packages and libraries (no tick box) are never greyed
        stack = [tree.topLevelItem(index) for index in range(tree.topLevelItemCount())]
        seen = 0
        while stack:
            each = stack.pop()
            stack.extend(each.child(child) for child in range(each.childCount()))
            if each.data(0, Qt.ItemDataRole.UserRole + 2):
                seen += 1
                assert not delegate.greyed(tree.indexFromItem(each, 0))
        assert seen
    after = [
        (row.flags(), row.checkState(0), row.font(0).toString())
        for row in _tick_rows(widget)
    ]
    # only ItemIsUserCheckable changes, no check state and no font
    for (flags_before, state_before, font_before), (flags_after, state_after, font_after) in zip(before, after):
        assert flags_before & ~Qt.ItemFlag.ItemIsUserCheckable == flags_after
        assert state_before == state_after and font_before == font_after

    widget.set_ticks_locked(False, "")
    for tree in (widget._sym_tree, widget._fp_tree):
        delegate = tree.itemDelegateForColumn(0)
        assert not any(delegate.greyed(index) for index in rows[tree])
