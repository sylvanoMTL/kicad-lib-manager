"""The counting helper: zero, one, many (Phase 22 UI contract, section 9 item 1)."""

import pytest

from kicad_lib_manager import counts
from kicad_lib_manager.table_generator import capped_names, library_counts as old_library_counts


def test_plural_follows_the_number():
    assert counts.plural(0, "part") == "0 parts"
    assert counts.plural(1, "part") == "1 part"
    assert counts.plural(2, "part") == "2 parts"
    assert counts.plural(1, "library", "libraries") == "1 library"
    assert counts.plural(2, "library", "libraries") == "2 libraries"
    assert counts.plural(0, "library", "libraries") == "0 libraries"


def test_library_count_names_one_kind():
    assert counts.library_count(1, "symbol") == "1 symbol library"
    assert counts.library_count(3, "footprint") == "3 footprint libraries"
    assert counts.library_count(0, "symbol") == "0 symbol libraries"


@pytest.mark.parametrize(
    ("symbols", "footprints", "listed", "sentence"),
    [
        (1, 1, "1 symbol library, 1 footprint library", "1 symbol library and 1 footprint library"),
        (2, 3, "2 symbol libraries, 3 footprint libraries", "2 symbol libraries and 3 footprint libraries"),
        (0, 0, "0 symbol libraries, 0 footprint libraries", "0 symbol libraries and 0 footprint libraries"),
        (1, 3, "1 symbol library, 3 footprint libraries", "1 symbol library and 3 footprint libraries"),
    ],
)
def test_library_list_and_sentence(symbols, footprints, listed, sentence):
    assert counts.library_list(symbols, footprints) == listed
    assert counts.library_sentence(symbols, footprints) == sentence


def test_library_counts_gives_the_combined_form():
    assert counts.library_counts(14, 3) == "14 symbol and 3 footprint libraries"
    assert counts.library_counts(1, 1) == "1 symbol and 1 footprint library"
    assert counts.library_counts(1, 3) == "1 symbol and 3 footprint libraries"
    assert counts.library_counts(14, 1) == "14 symbol and 1 footprint library"
    assert counts.library_counts(14, 0) == "14 symbol libraries"
    assert counts.library_counts(0, 1) == "1 footprint library"
    assert counts.library_counts(1, 0) == "1 symbol library"
    assert counts.library_counts(0, 0) == "0 symbol and 0 footprint libraries"


@pytest.mark.parametrize("symbols", [0, 1, 2, 14])
@pytest.mark.parametrize("footprints", [0, 1, 2, 3])
def test_library_counts_equals_the_table_generator_form(symbols, footprints):
    """The three existing helpers delegate to this one in plan 22-03; until then the two must agree."""
    assert counts.library_counts(symbols, footprints) == old_library_counts(symbols, footprints)


def test_names_gives_the_first_names_then_the_rest_as_a_count():
    assert counts.names([], 3) == ""
    assert counts.names(["A"], 3) == "A"
    assert counts.names(["A", "B", "C"], 3) == "A, B, C"
    assert counts.names(["A", "B", "C", "D", "E"], 3) == "A, B, C and 2 more"
    assert counts.names(("A", "B", "C", "D"), 2) == "A, B and 2 more"
    assert counts.names(["A", "B", "C", "D", "E"], 3) == capped_names(["A", "B", "C", "D", "E"], 3)
