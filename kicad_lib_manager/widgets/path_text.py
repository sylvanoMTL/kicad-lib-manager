"""Fitting a file path into a cell: the folders give way, the file name stays whole (Phase 22).

History solved this for its file rows, the import window's preview tree and replace box need the same, so the rule
lives here once. No other module is imported, so any widget may use it.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics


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
