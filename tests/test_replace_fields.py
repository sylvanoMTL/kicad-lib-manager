"""Replace Part keeps the fields the user added or corrected in KiCad (Phase 22, plan 11, PART-01; D-12, T-22-59, T-22-60).

A replace writes the whole symbol anew, so a field added by hand would be lost in silence if only the four named
fields (Datasheet, Description, Manufacturer, Keywords) were looked at. These tests install a part, change it the way
a hand edit in KiCad does, plan the replace with a corrected package and apply the plan with the real applier on a
scratch Custom/ (no git), then read the library back from disk. They cover both line endings, every place the hide
flag is written, a name and a value full of characters that break a naive writer, derived symbols, the numbering of
the fields of an old format, and a part whose only differences are fields the user keeps.
"""

import re

import pytest
from installfixtures import ATOMIC_PROPS, extends_pair, vendor_footprint, vendor_symbol_lib
from test_replace_plan import (
    DESCRIBED,
    LIB,
    LINK,
    PART,
    SHARED,
    V6,
    NEW_STEP,
    _fresh_cache,  # noqa: F401  (an autouse fixture of the module it is defined in)
    ops_of,
    rows,
    scene,  # noqa: F401  (the fixture)
)
from zipfixtures import STEP_BYTES

from kicad_lib_manager import fsutil, kicad_files
from kicad_lib_manager.importer.plan import InstallOptions, ToolContext
from kicad_lib_manager.importer.replace import build_replace_plan
from kicad_lib_manager.sexpr import apply_edits, quote

EOLS = pytest.mark.parametrize("eol", ["\n", "\r\n"], ids=["lf", "crlf"])
STYLES = ("bare", "yes", "direct", "visible")
SPECIAL_NAME = "R&D <note>"
SPECIAL_VALUE = 'say "hi" \\ path & <b>\nsecond line, 10 µF, 4.7 kΩ'


def set_eol(scene, eol: str) -> None:
    text = scene.library.read_bytes().decode("utf-8")
    scene.library.write_bytes(fsutil.normalize_eol(text, eol).encode("utf-8"))


def block_of(style: str, name: str, value: str, next_id: int | None) -> str:
    """One field in the way KiCad 6 (bare), 8 and 9 (yes in the effects), 10 (direct) or a visible field writes it."""
    ident = f" (id {next_id})" if next_id is not None and style == "bare" else ""
    font = "(effects (font (size 1.27 1.27))"
    at = "(at 0 0 0)"
    if style == "bare":
        return f"(property {quote(name)} {quote(value)}{ident} {at}\n  {font} hide)\n)"
    if style == "yes":
        return f"(property {quote(name)} {quote(value)} {at}\n  {font} (hide yes))\n)"
    if style == "direct":
        return f"(property {quote(name)} {quote(value)} {at} (show_name no) (do_not_autoplace no) (hide yes)\n  {font})\n)"
    return f"(property {quote(name)} {quote(value)}{ident} {at}\n  {font})\n)"


def add_field(scene, name: str, value: str, *, style: str = "bare", symbol: str = PART) -> None:
    """Add a field to an installed symbol, after its last field, in the library's own line endings."""
    loaded = kicad_files.parse_bytes(scene.library.read_bytes(), scene.library.name)
    node = kicad_files.find_symbol(loaded.root, symbol).node
    block = block_of(style, name, value, kicad_files.next_property_id(node))
    edit = kicad_files.property_insert_edit(loaded.source.text, node, block, loaded.source.eol)
    scene.library.write_bytes(fsutil.encode_source(apply_edits(loaded.source.text, [edit]), loaded.source.bom))


def written_field(scene, name: str, symbol: str = PART):
    loaded = kicad_files.parse_bytes(scene.library.read_bytes(), scene.library.name)
    return kicad_files.find_property(kicad_files.find_symbol(loaded.root, symbol).node, name)


def hidden_on_disk(scene, name: str, symbol: str = PART) -> bool:
    return kicad_files.field_is_hidden(written_field(scene, name, symbol))


def block_text(scene, symbol: str) -> str:
    loaded = kicad_files.parse_bytes(scene.library.read_bytes(), scene.library.name)
    return kicad_files.block_text(loaded.source.text, kicad_files.find_symbol(loaded.root, symbol).node)


def assert_one_line_ending(scene, eol: str) -> None:
    data = scene.library.read_bytes()
    if eol == "\n":
        assert b"\r" not in data
    else:
        assert data.count(b"\n") == data.count(b"\r\n") > 0


def field_ids(scene, symbol: str = PART) -> list[int]:
    loaded = kicad_files.parse_bytes(scene.library.read_bytes(), scene.library.name)
    node = kicad_files.find_symbol(loaded.root, symbol).node
    ids = []
    for prop in node.children:
        if prop.head == "property":
            ids.extend(int(part.children[1].text) for part in prop.children if part.head == "id")
    return ids


# -- a field added by hand ------------------------------------------------------------------------------------------


@EOLS
@pytest.mark.parametrize("style", STYLES)
def test_a_field_added_by_hand_survives_the_replace_by_default(scene, eol, style):
    scene.install()
    set_eol(scene, eol)
    add_field(scene, "House PN", "HP-1", style=style)
    neighbour = block_text(scene, "EXISTING_A")

    rp = scene.replace(units=2)

    row = rows(rp)["House PN"]
    assert (row.installed, row.new, row.kept, row.key, row.keepable) == ("HP-1", "none", True, "field:House PN", True)
    assert not rp.plan.blocked, rp.plan.issues
    assert any(c.field == "House PN" and c.reason == "kept" and c.new == "HP-1" for c in rp.plan.field_changes)
    assert scene.apply(rp).ok
    assert written_field(scene, "House PN").value == "HP-1"
    assert hidden_on_disk(scene, "House PN") is (style != "visible")
    assert "P3" in block_text(scene, PART)  # the package's drawing came in
    assert block_text(scene, "EXISTING_A") == neighbour
    assert_one_line_ending(scene, eol)


@EOLS
def test_taking_the_tick_off_removes_the_field_and_changes_nothing_else(scene, eol):
    scene.install()
    set_eol(scene, eol)
    before = set(scene.fields())
    add_field(scene, "House PN", "HP-1")
    neighbour = block_text(scene, "EXISTING_A")

    rp = scene.replace(units=2, keep={"field:House PN": False})

    assert rows(rp)["House PN"].kept is False
    assert scene.apply(rp).ok
    assert "House PN" not in scene.fields() and set(scene.fields()) == before
    assert not any(c.reason == "kept" for c in rp.plan.field_changes)
    assert block_text(scene, "EXISTING_A") == neighbour
    assert_one_line_ending(scene, eol)


@EOLS
def test_a_name_and_value_full_of_special_characters_are_written_exactly(scene, eol):
    scene.install()
    set_eol(scene, eol)
    add_field(scene, SPECIAL_NAME, SPECIAL_VALUE)
    raw_before = scene.library.read_bytes().decode("utf-8")
    assert quote(SPECIAL_VALUE) in raw_before

    rp = scene.replace(units=2)

    assert rows(rp)[SPECIAL_NAME].installed == SPECIAL_VALUE and rows(rp)[SPECIAL_NAME].key == f"field:{SPECIAL_NAME}"
    assert scene.apply(rp).ok
    assert scene.fields()[SPECIAL_NAME] == SPECIAL_VALUE
    after = scene.library.read_bytes().decode("utf-8")
    assert quote(SPECIAL_NAME) in after and quote(SPECIAL_VALUE) in after
    assert_one_line_ending(scene, eol)


def test_the_fields_of_an_old_format_keep_unique_numbers(scene):
    scene.install()
    add_field(scene, "House PN", "HP-1")
    add_field(scene, "Second", "2")

    rp = scene.replace(units=2)

    assert scene.apply(rp).ok
    ids = field_ids(scene)
    assert len(ids) == len(set(ids)) and len(ids) == len(scene.fields())


# -- a field both have ----------------------------------------------------------------------------------------------


def revision_candidate(scene, value: str, *, visible: bool):
    """A package whose symbol carries the field Rev, hidden as vendors write it or visible."""
    data = vendor_symbol_lib(PART, props={**DESCRIBED, "Rev": value}, units=2)
    if visible:
        text = data.decode("utf-8")
        text, count = re.subn(r'(\(property "Rev"[^\r\n]*\r\n\s*\(effects \(font \(size 1\.27 1\.27\)\)) hide\)', r"\1)", text)
        assert count == 1
        data = text.encode("utf-8")
    return scene.members_candidate(
        [("part.kicad_sym", data), ("FP.kicad_mod", vendor_footprint("FP", pads=("1", "2"))), ("part.step", STEP_BYTES)]
    )


def put_back_field(scene, name: str, value: str, style: str) -> None:
    """Replace an installed field by one written in another style, at the end of the symbol."""
    loaded = kicad_files.parse_bytes(scene.library.read_bytes(), scene.library.name)
    node = kicad_files.find_symbol(loaded.root, PART).node
    prop = kicad_files.find_property(node, name)
    text = apply_edits(loaded.source.text, [kicad_files.remove_property_edit(loaded.source.text, prop)])
    scene.library.write_bytes(fsutil.encode_source(text, loaded.source.bom))
    add_field(scene, name, value, style=style)


@pytest.mark.parametrize(
    "style,package_visible",
    [("bare", True), ("yes", True), ("direct", True), ("visible", False), ("visible", True)],
)
def test_a_kept_field_both_have_keeps_the_installed_value_and_visibility(scene, style, package_visible):
    scene.install(props={"Rev": "A"})
    put_back_field(scene, "Rev", "A", style)
    candidate = revision_candidate(scene, "B", visible=package_visible)

    plain = build_replace_plan(candidate, InstallOptions(library=LIB), scene.layout, ToolContext(), git=None)
    kept = build_replace_plan(candidate, InstallOptions(library=LIB), scene.layout, ToolContext(), git=None, keep={"field:Rev": True})

    assert (rows(plain)["Rev"].installed, rows(plain)["Rev"].new, rows(plain)["Rev"].kept) == ("A", "B", False)
    assert rows(kept)["Rev"].kept is True
    assert scene.apply(kept).ok
    assert written_field(scene, "Rev").value == "A"
    assert hidden_on_disk(scene, "Rev") is (style != "visible")


@pytest.mark.parametrize("package_visible", [False, True])
def test_a_field_both_have_that_is_not_kept_takes_the_package_value_and_visibility(scene, package_visible):
    scene.install(props={"Rev": "A"})
    put_back_field(scene, "Rev", "A", "direct")
    candidate = revision_candidate(scene, "B", visible=package_visible)

    rp = build_replace_plan(candidate, InstallOptions(library=LIB), scene.layout, ToolContext(), git=None)

    assert scene.apply(rp).ok
    assert written_field(scene, "Rev").value == "B"
    assert hidden_on_disk(scene, "Rev") is (not package_visible)


def test_a_field_only_the_new_package_has_is_written_and_has_no_row(scene):
    scene.install()

    rp = scene.replace(units=2, props={"Extra": "x"})

    assert "Extra" not in rows(rp)
    assert scene.apply(rp).ok and scene.fields()["Extra"] == "x"


# -- which fields are rows, and in which order ------------------------------------------------------------------------


def test_the_rows_follow_the_named_fields_in_the_order_of_the_installed_symbol(scene):
    scene.install()
    scene.set_fields(Description="mine", ki_fp_filters="OTHER", ki_locked="x")
    add_field(scene, "Zeta", "z")
    add_field(scene, "Alpha", "a")

    rp = scene.replace(units=2)

    assert [row.item for row in rp.info.differences if row.keepable] == ["Description", "Zeta", "Alpha"]
    for forbidden in ("MPN", "Value", "Footprint", "Reference", "ki_fp_filters", "ki_locked", "ki_keywords"):
        assert forbidden not in rows(rp)


def test_a_custom_field_called_description_has_its_own_row_and_key(scene):
    scene.install()
    scene.set_fields(Description="mine")
    add_field(scene, "description", "lower case")

    rp = scene.replace(units=2)

    assert (rows(rp)["Description"].key, rows(rp)["description"].key) == ("description", "field:description")
    kept = scene.replace(units=2, keep={"field:description": False, "description": True})
    assert scene.apply(kept).ok
    assert scene.fields()["Description"] == "mine" and "description" not in scene.fields()


def test_the_other_spellings_of_the_mpn_and_the_manufacturer_are_not_rows(scene):
    scene.install()
    add_field(scene, "MF", "Texas Instruments")
    add_field(scene, "Manufacturer_Part_Number", "PART")

    rp = scene.replace(units=2)

    assert "MF" not in rows(rp) and "Manufacturer_Part_Number" not in rows(rp)
    assert not rp.plan.blocked, rp.plan.issues


# -- derived symbols -------------------------------------------------------------------------------------------------


def derived_scene(scene):
    """A library with a parent PARENT_X holding House PN and a child CHILD_Y (own field Own PN) that extends it."""
    scene.library.write_bytes(extends_pair("PARENT_X", "CHILD_Y", version=V6, props=ATOMIC_PROPS))
    add_field(scene, "House PN", "HP-1", symbol="PARENT_X")
    add_field(scene, "Own PN", "OP-1", symbol="CHILD_Y")


def test_a_field_the_parent_holds_counts_as_the_installed_parts_and_is_written_into_the_replaced_symbol(scene):
    derived_scene(scene)
    parent_before = block_text(scene, "PARENT_X")

    rp = scene.replace(symbol="CHILD_Y", units=2)

    assert [row.item for row in rp.info.differences if row.key.startswith("field:")] == ["Own PN", "House PN"]
    assert rows(rp)["House PN"].installed == "HP-1" and rows(rp)["House PN"].kept
    assert not rp.plan.blocked, rp.plan.issues
    assert scene.apply(rp).ok
    assert scene.fields("CHILD_Y")["House PN"] == "HP-1" and scene.fields("CHILD_Y")["Own PN"] == "OP-1"
    assert block_text(scene, "PARENT_X") == parent_before


def test_a_parent_that_the_new_symbol_does_not_inherit_stays_byte_for_byte(scene):
    derived_scene(scene)
    snapshot_parent = block_text(scene, "PARENT_X")

    rp = scene.replace(symbol="CHILD_Y", units=2, keep={"field:House PN": False})

    assert scene.apply(rp).ok
    assert "House PN" not in scene.fields("CHILD_Y") and scene.fields("CHILD_Y")["Own PN"] == "OP-1"
    assert block_text(scene, "PARENT_X") == snapshot_parent


# -- a part that would not change -------------------------------------------------------------------------------------


def test_a_part_whose_only_difference_is_a_kept_field_is_identical_and_keeps_its_row(scene):
    scene.install()
    add_field(scene, "House PN", "HP-1")
    before = scene.snapshot()

    rp = scene.replace()

    assert rows(rp)["House PN"].kept and rp.info.identical and not rp.info.details_only
    assert rp.plan.ops == () and rp.plan.is_noop and rp.plan.field_changes == ()
    assert scene.snapshot() == before


def test_taking_the_tick_off_of_the_only_difference_gives_a_plan_that_writes_the_library(scene):
    scene.install()
    add_field(scene, "House PN", "HP-1")

    rp = scene.replace(keep={"field:House PN": False})

    assert not rp.info.identical and [op.kind for op in rp.plan.ops] == ["symbol_lib"]
    assert scene.apply(rp).ok and "House PN" not in scene.fields()


def test_keeping_the_one_field_that_differs_by_hand_is_identical_too(scene):
    scene.install()
    scene.set_fields(Description="mine")

    rp = scene.replace(keep={"description": True})

    assert rows(rp)["Description"].kept and rp.info.identical and rp.plan.is_noop


def test_a_kept_field_does_not_hide_another_footprint(scene):
    scene.install()
    scene.set_fields(Description="mine")

    rp = scene.replace(keep={"description": True}, fp="FP2")

    assert not rp.info.identical and ops_of(rp.plan, "footprint")


def test_the_same_package_in_another_field_order_is_identical(scene):
    scene.install()
    loaded = kicad_files.parse_bytes(scene.library.read_bytes(), scene.library.name)
    node = kicad_files.find_symbol(loaded.root, PART).node
    first = kicad_files.find_property(node, "Manufacturer")
    last = kicad_files.find_property(node, "MPN")
    text = loaded.source.text
    swapped = (
        text[: first.node.start]
        + text[last.node.start : last.node.end]
        + text[first.node.end : last.node.start]
        + text[first.node.start : first.node.end]
        + text[last.node.end :]
    )
    scene.library.write_bytes(fsutil.encode_source(swapped, loaded.source.bom))

    rp = scene.replace()

    assert rp.info.identical and rp.plan.is_noop


def test_a_kept_field_of_a_package_with_a_new_model_still_replaces_the_model(scene):
    scene.install()
    add_field(scene, "House PN", "HP-1")

    rp = scene.replace(units=2, model=NEW_STEP)

    assert [op.kind for op in rp.plan.ops] == ["model", "symbol_lib"] or {op.kind for op in rp.plan.ops} == {"model", "symbol_lib"}
    assert scene.apply(rp).ok
    assert (scene.models / "PART.step").read_bytes() == NEW_STEP and scene.fields()["House PN"] == "HP-1"
    assert LINK == f"{SHARED}:FP"


# -- the four named fields, kept as they were -------------------------------------------------------------------------


@EOLS
def test_a_kept_description_full_of_special_characters_is_written_exactly(scene, eol):
    scene.install()
    set_eol(scene, eol)
    scene.set_fields(Description=SPECIAL_VALUE, ki_keywords='say "hi" \\ µ Ω')

    rp = scene.replace(units=2, keep={"description": True, "keywords": True})

    assert not rp.plan.blocked, rp.plan.issues
    assert scene.apply(rp).ok
    assert scene.fields()["Description"] == SPECIAL_VALUE and scene.fields()["ki_keywords"] == 'say "hi" \\ µ Ω'
    assert quote(SPECIAL_VALUE) in scene.library.read_bytes().decode("utf-8")
    assert_one_line_ending(scene, eol)


def test_a_kept_manufacturer_and_datasheet_are_written_as_they_were_and_the_part_still_passes(scene):
    scene.install()
    scene.set_fields(Manufacturer="Analog Devices", Datasheet="https://www.analog.com/media/en/x.pdf")

    rp = scene.replace(units=2, keep={"manufacturer": True, "datasheet": True})

    assert not rp.plan.blocked, rp.plan.issues
    assert scene.apply(rp).ok
    assert scene.fields()["Manufacturer"] == "Analog Devices"
    assert scene.fields()["Datasheet"] == "https://www.analog.com/media/en/x.pdf"


def test_a_kept_manufacturer_the_library_would_spell_otherwise_is_said_and_blocks_the_replace(scene):
    scene.install()
    scene.set_fields(Manufacturer="texas instruments")
    before = scene.snapshot()

    rp = scene.replace(units=2, keep={"manufacturer": True})

    assert rp.plan.blocked
    assert [i.code for i in rp.plan.issues if i.code == "replace.spelling"] == ["replace.spelling"]
    assert not scene.apply(rp).ok and scene.snapshot() == before
    # unticked, the package's spelling is written
    plain = scene.replace(units=2, keep={"manufacturer": False})
    assert not plain.plan.blocked and scene.apply(plain).ok and scene.fields()["Manufacturer"] == "Texas Instruments"


def test_a_kept_hidden_description_stays_hidden_and_a_visible_one_stays_visible(scene):
    scene.install()
    scene.set_fields(Description="mine")
    put_back_field(scene, "Description", "mine", "visible")

    rp = scene.replace(units=2, keep={"description": True})

    assert scene.apply(rp).ok
    assert scene.fields()["Description"] == "mine" and hidden_on_disk(scene, "Description") is False
