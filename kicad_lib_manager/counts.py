"""The one counting helper: every count the app prints is in the number's form (Phase 22, UI contract section 9).

`1 part`, `2 parts`, `0 parts`; `1 symbol library`, `2 footprint libraries`. Stdlib only, pure text.
"""

from collections.abc import Sequence


def plural(count: int, one: str, many: str | None = None) -> str:
    """'0 parts', '1 part', '2 parts'; many names the plural when it is not one plus 's' ('library', 'libraries')."""
    return f"{count} {one}" if count == 1 else f"{count} {many if many is not None else one + 's'}"


def library_count(count: int, kind: str) -> str:
    """'1 symbol library', '3 footprint libraries': one kind of library in the number's form."""
    return f"{count} {kind} library" if count == 1 else f"{count} {kind} libraries"


def library_list(symbols: int, footprints: int) -> str:
    """The list form: '1 symbol library, 1 footprint library', '2 symbol libraries, 3 footprint libraries'."""
    return f"{library_count(symbols, 'symbol')}, {library_count(footprints, 'footprint')}"


def library_sentence(symbols: int, footprints: int) -> str:
    """The sentence form: '1 symbol library and 1 footprint library'."""
    return f"{library_count(symbols, 'symbol')} and {library_count(footprints, 'footprint')}"


def library_counts(symbols: int, footprints: int) -> str:
    """The combined form: '14 symbol and 3 footprint libraries'; the plural follows the number it stands after.

    One kind only reads '14 symbol libraries' or '1 footprint library'; both zero reads '0 symbol and 0 footprint
    libraries'.
    """
    if symbols and not footprints:
        return library_count(symbols, "symbol")
    if footprints and not symbols:
        return library_count(footprints, "footprint")
    return f"{symbols} symbol and {footprints} footprint {'library' if footprints == 1 else 'libraries'}"


def names(items: Sequence[str], limit: int) -> str:
    """The first `limit` names, then 'and {k} more': 'A, B and 2 more'."""
    shown = ", ".join(items[:limit])
    if len(items) > limit:
        shown += f" and {len(items) - limit} more"
    return shown
