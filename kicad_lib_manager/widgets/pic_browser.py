"""PictureBrowser: the QTextBrowser of the User Guide, which shows the guide's ``.pic`` pictures.

A page names a picture by its plain file name (``<img src="main-window.pic" width="560">``). The browser replays the
recording (a QPicture of vector commands, made by scripts/guide/capture_pictures.py) at the width the page asks for,
cut down to the pane, and at the screen's device pixel ratio, so the text of a picture stays sharp at 100, 150 and
200 percent. It loads pictures only from the guide folder of the app (kicad_lib_manager/resources/guide) and refuses
every other resource: no other file, no URL and nothing remote is ever opened from a page.

Links, anchors and the scroll position behave as in a plain QTextBrowser; ``setHtml`` is the only call a page needs.
"""

import re
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QImage, QPainter, QPicture, QResizeEvent, QShowEvent, QTextDocument
from PySide6.QtWidgets import QTextBrowser, QWidget

GUIDE_DIR = Path(__file__).resolve().parent.parent / "resources" / "guide"
PICTURE_NAME = r"[a-z0-9_-]+\.pic"

_NAME = re.compile(PICTURE_NAME)
_IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_IMG_SRC = re.compile(rf"""\bsrc\s*=\s*["'](?P<name>{PICTURE_NAME})["']""")
_IMG_WIDTH = re.compile(r"""(?P<head>\bwidth\s*=\s*["'])(?P<px>\d+)(?P<tail>["'])""")
_IMAGE_RESOURCE = QTextDocument.ResourceType.ImageResource.value
_MARGIN = 48  # logical px kept free beside a picture: the page's own body margin (16 px a side) and a little more
_REFIT_MS = 120


def render_picture(picture: QPicture, width: int | None, ratio: float) -> QImage | None:
    """The recording replayed as an image ``width`` logical px wide at device pixel ratio ``ratio``."""
    bounding = picture.boundingRect()
    if bounding.isEmpty():
        return None
    shown_w = max(1, width if width else bounding.width())
    shown_h = max(1, round(shown_w * bounding.height() / bounding.width()))
    image = QImage(round(shown_w * ratio), round(shown_h * ratio), QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHints(
        QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing | QPainter.RenderHint.SmoothPixmapTransform
    )
    painter.scale(image.width() / bounding.width(), image.height() / bounding.height())
    painter.translate(-bounding.topLeft())
    painter.drawPicture(0, 0, picture)
    painter.end()
    image.setDevicePixelRatio(ratio)
    return image


def load_picture(name: str, folder: Path = GUIDE_DIR) -> QPicture | None:
    """The recording ``name`` of the guide folder, or None when the name is not a plain picture name or no file reads."""
    if not _NAME.fullmatch(name):
        return None
    try:
        root = folder.resolve()
        path = (root / name).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            return None
    except OSError:
        return None
    picture = QPicture()
    return picture if picture.load(str(path)) else None


class PictureBrowser(QTextBrowser):
    def __init__(self, parent: QWidget | None = None, *, folder: Path = GUIDE_DIR) -> None:
        super().__init__(parent)
        self._folder = Path(folder)
        self._html = ""
        self._widths: dict[str, int] = {}
        self._fitted_for = 0  # the width the pictures of the page were fitted to
        self._refit = QTimer(self)
        self._refit.setSingleShot(True)
        self._refit.setInterval(_REFIT_MS)
        self._refit.timeout.connect(self._fit_again)

    def setHtml(self, html: str) -> None:  # noqa: N802 - Qt's name
        """Show a page; a picture is drawn at the width the page names, cut down to the pane."""
        self._html = html
        self._show_fitted(html)

    def picture_widths(self) -> dict[str, int]:
        """The logical width each picture of the page is drawn at now, by file name."""
        return dict(self._widths)

    def _available(self) -> int:
        return max(80, self.viewport().width() - 2 * int(self.document().documentMargin()) - _MARGIN)

    def _show_fitted(self, html: str) -> None:
        available = self._available()
        self._fitted_for = available
        widths: dict[str, int] = {}

        def fit(tag_match: re.Match[str]) -> str:
            tag = tag_match.group(0)
            src = _IMG_SRC.search(tag)
            width = _IMG_WIDTH.search(tag)
            if src is None or width is None:
                return tag
            px = min(int(width.group("px")), available)
            widths[src.group("name")] = px
            return _IMG_WIDTH.sub(lambda m: f"{m.group('head')}{px}{m.group('tail')}", tag, count=1)

        fitted = _IMG_TAG.sub(fit, html)
        self._widths = widths
        self.document().clear()  # drop cached images so the new widths are drawn
        super().setHtml(fitted)

    def _fit_again(self) -> None:
        bar = self.verticalScrollBar()
        position = bar.value()
        self._show_fitted(self._html)
        bar.setValue(position)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt's name
        super().showEvent(event)
        if self._widths and self._available() != self._fitted_for:  # the pane has its real size now: no flash of a wide page
            self._fit_again()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt's name
        super().resizeEvent(event)
        if self._widths and event.oldSize().width() != event.size().width():
            self._refit.start()

    def loadResource(self, type: int, name: QUrl | str) -> Any:  # noqa: A002, N802 - Qt's names
        if type != _IMAGE_RESOURCE:
            return None
        url = name if isinstance(name, QUrl) else QUrl(str(name))
        if url.scheme() or url.authority() or url.query() or url.fragment():
            return None
        picture = load_picture(url.path(), self._folder)
        if picture is None:
            return None
        return render_picture(picture, self._widths.get(url.path()), self.devicePixelRatioF())
