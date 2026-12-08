"""Text for buttons, tick boxes, menu items and tabs that must be drawn as written (Phase 22, plan 25).

Qt takes a single `&` in such a text as the mark of a shortcut key and does not draw it: "Preview & apply" reads
"Preview  apply". A literal `&` is written `&&`. Texts typed in the code write `&&` themselves; a name that comes
from the collection, a part, a source or a project goes through `literal` first, because it may hold an `&`.
"""


def literal(text: str) -> str:
    """text with every `&` doubled, so a button, tick box, menu item or tab draws it as it is."""
    return text.replace("&", "&&")
