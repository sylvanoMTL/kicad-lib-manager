"""Fitting a file path into a cell: the folders give way, the file name stays whole (Phase 22).

History solved this for its file rows, the import window's preview tree and replace box need the same, so the rule
lives here once, with the tooltip rule that every text typed by someone else is shown as typed. No other module of the
app is imported, so any widget may use it.
"""

import html

from PySide6 import QtGui
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics


def plain_tip(text: str) -> str:
    """A tooltip that shows text as typed.

    Qt draws a tooltip as rich text when its first line holds a tag such as `<b>` or a written `&lt;`, not only when it
    starts with one, so Qt's own test decides: a text it would read as markup is escaped and wrapped, and any other text
    is returned as it is. Every tooltip built from a part, library, file or commit text goes through here; a fixed
    sentence does not need it.
    """
    return f"<p>{html.escape(text)}</p>" if QtGui.Qt.mightBeRichText(text) else text


def elide_path(metrics: QFontMetrics, path: str, width: int) -> str:
    """path fitted into width pixels, the file name kept whole when there is room: `Custom/Sy.../Atomic_Amplifier.kicad_sym`.

    The folders in front give way first (elided in the middle); only a file name that is too long for the row on its
    own is elided itself, in the middle. The whole path is the tooltip.
    """
    if width <= 0 or metrics.horizontalAdvance(path) <= width:
        return path
    head, slash, name = path.rpartition("/")
    if slash:
        room = width - metrics.horizontalAdvance(name) - metrics.horizontalAdvance("/")
        if room >= metrics.horizontalAdvance("Cu…"):
            return metrics.elidedText(head, Qt.TextElideMode.ElideMiddle, room) + "/" + name
    return metrics.elidedText(name or path, Qt.TextElideMode.ElideMiddle, width)
