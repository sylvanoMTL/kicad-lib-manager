"""Object names for the controls of the windows (Phase 22, plan 22-22): the hooks a picture of a window finds them by.

The pictures of the User Guide are drawn from the real widgets, numbered by their object names, so every control and
every line of text that a picture may point at has one. A window lists them once, above its class, as a map from the
attribute that holds the widget (a dotted path reaches into a panel the window owns) to its object name:

    @named_widgets("commitChangesDialog", {"_tree": "changesTree", "_panel._message": "commitMessage"})
    class CommitChangesDialog(QDialog): ...

The names are applied when the window has been built. An attribute that is missing is a mistake and raises at once, so a
rename of an attribute cannot silently drop a name; an attribute that holds None (an optional widget) is skipped, and a
widget that already has a name keeps it. The names of the visible controls of one window are unique (tests keep it so).
"""

import functools

from PySide6.QtCore import QObject


def name_widgets(window: QObject, window_name: str, names: dict[str, str]) -> None:
    """Give the window and the widgets that `names` reaches their object names (an existing name is kept)."""
    if not window.objectName():
        window.setObjectName(window_name)
    for path, name in names.items():
        target = window
        for part in path.split("."):
            target = getattr(target, part)
        if target is not None and not target.objectName():
            target.setObjectName(name)


def named_widgets(window_name: str, names: dict[str, str]):
    """Class decorator: after __init__ ran, name the window and the widgets of `names` (attribute path -> object name)."""

    def apply(cls):
        original = cls.__init__

        @functools.wraps(original)
        def init(self, *args, **kwargs):
            original(self, *args, **kwargs)
            if type(self) is cls:  # a subclass that names its own widgets runs this once, for its own map
                name_widgets(self, window_name, names)

        cls.__init__ = init
        return cls

    return apply
