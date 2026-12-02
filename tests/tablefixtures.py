"""Test shorthands over the project table writers (IN-02).

The app writes its library lists through `write_project_tables` (Generate Tables) and `add_project_entries`
(Install Part). Many tests only look at the Issues of a write, so these two helpers return just those; they
replace the old whole-table and one-library wrappers, which no production code called.
"""

from pathlib import Path

from kicad_lib_manager.models import FootprintLibrary, Issue, SymbolLibrary
from kicad_lib_manager.table_generator import add_project_entries, write_project_tables


def write_tables_issues(dest: Path, sym_libs: list[SymbolLibrary], fp_libs: list[FootprintLibrary],
                        *, stock=None) -> list[Issue]:
    """The Issues of write_project_tables for the folder `dest`, named after the folder."""
    return write_project_tables(dest, sym_libs, fp_libs, name=dest.name, stock=stock).issues


def add_entries_issues(dest: Path, **kwargs) -> list[Issue]:
    """The Issues of add_project_entries(dest, **kwargs)."""
    return add_project_entries(dest, **kwargs).issues
