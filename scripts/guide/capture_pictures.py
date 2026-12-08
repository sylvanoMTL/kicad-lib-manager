#!/usr/bin/env python3
"""capture_pictures.py - the numbered pictures of the User Guide, drawn from the app's own widgets.

This is the engine of the owner's qt-doc-pictures method, set up for this repository: with no argument it makes all
pictures of scripts/guide/pictures.json from the windows of scripts/guide/surfaces.py into
kicad_lib_manager/resources/guide (and the README pictures into docs/images):

    env/Scripts/python.exe scripts/guide/capture_pictures.py

Run it after every change of a window the guide shows. It draws on the normal ``windows`` platform (the app's real
style and fonts); every window carries WA_DontShowOnScreen, so nothing reaches the desktop or takes the focus, and a
window that tries to open another one (a message box, a menu, a second top-level window) stops the run.

The method, from the skill:

The pictures are drawn from the app's own widgets, filled with made-up sample data, inside windows that
are never shown on the desktop (Qt's WA_DontShowOnScreen). Each picture is a ``.pic`` file (a
``QPicture`` recording of the painter commands), so its text stays text and it replays sharp at any
width and screen scale. Every numbered control gets a small accent circle with its number, placed
beside the control on its first line, never on another circle, never on another widget, and the run
fails if a number would have nothing under it or the numbers are not in reading order.

Usage:
    python capture_pictures.py --spec docs/pictures.json --surfaces myapp/doc_surfaces.py:SURFACES \\
        --out docs/images [--scale 2] [--theme light|dark|system] [--png] [--platform NAME]
    python capture_pictures.py --demo --out OUT_FOLDER [--png]     # a self-contained example
    python capture_pictures.py ... --dry                            # list what would be written

``--surfaces`` names a dict ``{surface_id: builder}``: either ``path/to/file.py:NAME`` or
``package.module:NAME``. A builder takes no argument and returns a top-level widget (or a QMenu) that is
NOT shown yet, already filled with sample data. The tool hides and shows it itself.

How it runs: the parent starts one child process (this file, mode ``capture-child``) with
``QT_SCALE_FACTOR`` set (default 2, so the recording is laid out as a 200 % screen draws it). The child
builds each surface once, records every picture of that surface and writes ``report.json``. The parent
copies the files into ``--out`` only when the child exited 0, its device pixel ratio is the one asked
for and every declared file exists. Exit codes: 0 done (or dry), 2 bad argument, 3 the capture failed.
"""

from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
for _folder in (str(HERE), str(REPO)):  # privacy.py beside this file, the app package at the repository root
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

DEFAULT_SPEC = HERE / "pictures.json"
DEFAULT_SURFACES = f"{HERE / 'surfaces.py'}:SURFACES"
DEFAULT_OUT = REPO / "kicad_lib_manager" / "resources" / "guide"
DEFAULT_README_OUT = REPO / "docs" / "images"

GROUP_MARGIN = 10  # logical px a picture shows around its group's own area
CALLOUT_DIAMETER = 16  # logical px of a numbered circle
CALLOUT_OFFSET = 3  # logical px a corner circle's centre sits above and left of the control's corner
CALLOUT_GAP = 2  # logical px between a circle and the control it stands beside or inside
CALLOUT_LINE = 11  # logical px from a control's top to the middle of its first line of text
CALLOUT_RING = 1.5  # logical px of the light ring round a circle
MENU_TEXT_INSET = 12  # logical px from a menu row's left edge to its label in the Windows style
CALLOUT_STEPS = 8  # how many times a circle may move right to clear an earlier one
READING_BAND = 6  # logical px two controls' tops may differ and still be "on the same line"
SETTLE_MS = 500  # wait after building a surface (check marks and focus frames animate in)
GROW_PASSES = 3  # how many times a window is grown until no scroll area cuts a widget
CHILD_TIMEOUT_S = 300

_KEEP: list[object] = []  # objects a builder needs alive until its pictures are recorded


def keep_alive(obj: object) -> object:
    """Keep ``obj`` (a controller, a model) alive until the capture ends; returns it."""
    _KEEP.append(obj)
    return obj


# --- the spec ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PictureSpec:
    name: str  # "<id>.pic"
    surface: str  # a key of the surfaces dict
    group: tuple[str, ...]  # references whose united area (plus GROUP_MARGIN) is recorded
    controls: tuple[str, ...] = ()  # numbered controls, in reading order
    show: str | None = None  # a tab page (objectName) to make current first
    margin: int = GROUP_MARGIN  # logical px the picture shows around its group
    margins: dict[str, int] | None = None  # a side of that margin (left, top, right, bottom) that differs: a neighbour must not show
    side: str = ""  # a menu entry's circle: "text" just after its label (a shortcut sits at the far end), "right" at the row's end
    guide: bool = True  # False: a picture for the README only; its .pic is not kept in the guide folder
    readme_png: str = ""  # the file name of its PNG in the README's folder (docs/images); empty: none
    labels: tuple[str, ...] = ()  # each numbered control's label as the guide's table names it; one for each control
    after: tuple[str, ...] = ()  # controls whose circle goes to their right first (a circle to the left would touch a text)


def load_specs(path: Path) -> list[PictureSpec]:
    """The pictures of a ``pictures.json`` (``{"pictures": [...]}``), checked."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    specs: list[PictureSpec] = []
    seen: set[str] = set()
    for index, raw in enumerate(data.get("pictures", [])):
        name = str(raw.get("name", ""))
        if not name.endswith(".pic") or any(c in name for c in "/\\:") or name in seen:
            raise ValueError(f"picture {index}: bad or repeated name {name!r}")
        seen.add(name)
        group = tuple(str(x) for x in raw.get("group") or ())
        if not group or not raw.get("surface"):
            raise ValueError(f"{name}: needs a surface and a non-empty group")
        if raw.get("labels") is not None and len(raw["labels"]) != len(raw.get("controls") or ()):
            raise ValueError(f"{name}: {len(raw['labels'])} labels for {len(raw.get('controls') or ())} controls")
        stray = set(raw.get("after") or ()) - set(raw.get("controls") or ())
        if stray:
            raise ValueError(f"{name}: 'after' names no numbered control: {', '.join(sorted(stray))}")
        specs.append(
            PictureSpec(
                name=name,
                surface=str(raw["surface"]),
                group=group,
                controls=tuple(str(x) for x in raw.get("controls") or ()),
                show=raw.get("show"),
                margin=int(raw.get("margin", GROUP_MARGIN)),
                margins={str(k): int(v) for k, v in (raw.get("margins") or {}).items()} or None,
                labels=tuple(str(x) for x in raw.get("labels") or ()),
                after=tuple(str(x) for x in raw.get("after") or ()),
                side=str(raw.get("side", "")),
                guide=bool(raw.get("guide", True)),
                readme_png=str(raw.get("readme", "")),
            )
        )
    if not specs:
        raise ValueError("the spec declares no picture")
    return specs


def load_surfaces(reference: str) -> dict[str, Callable[[], Any]]:
    """``file.py:NAME`` or ``package.module:NAME`` -> the surfaces dict."""
    target, _, attr = reference.rpartition(":")
    if not target or not attr:
        raise ValueError(f"--surfaces must look like file.py:NAME or module:NAME, not {reference!r}")
    if target.endswith(".py"):
        path = Path(target).resolve()
        sys.path.insert(0, str(path.parent))
        spec = importlib.util.spec_from_file_location(path.stem, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[path.stem] = module
        spec.loader.exec_module(module)
    else:
        sys.path.insert(0, os.getcwd())
        module = importlib.import_module(target)
    surfaces = getattr(module, attr)
    if not isinstance(surfaces, dict):
        raise TypeError(f"{reference} is not a dict of surface builders")
    return surfaces


# --- finding things on a surface --------------------------------------------------------------------


class NotShown(LookupError):
    """The reference is on the surface but hidden in the sample."""


def hidden(widget: Any) -> Any:
    """Mark ``widget`` as never drawn on the desktop, then show it (a menu is only marked: a popped-up
    menu would grab the mouse and keyboard). Nothing is activated, raised or focused."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMenu

    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    if not isinstance(widget, QMenu):
        widget.show()
    else:
        _lay_out_menu_labels(widget)
    return widget


def _lay_out_menu_labels(menu: Any) -> None:
    """A menu that never pops up never places its QWidgetAction widgets: place them by hand."""
    from PySide6.QtWidgets import QWidgetAction

    menu.adjustSize()
    for action in menu.actions():
        if isinstance(action, QWidgetAction) and action.isVisible() and action.defaultWidget():
            label = action.defaultWidget()
            label.setGeometry(menu.actionGeometry(action))
            label.show()


def _owner_and_item(reference: str) -> tuple[str, str]:
    owner, _, item = reference.partition("#")
    return owner, item


def resolve_rect(top: Any, reference: str, picture: str = "") -> Any:
    """The area of ``reference`` on ``top``, in ``top``'s logical coordinates.

    A plain name is a widget (objectName), else a layout (objectName; its geometry), else on a QMenu an
    action (objectName) or the menu itself. ``owner#item`` is a part of a widget: a QTabWidget tab (item =
    the tab page's objectName), a QDialogButtonBox standard button (item = ``Ok``, ``Cancel``...), a
    QListWidget/QTreeWidget item (item = its Qt.UserRole data, else its text), a QTabBar tab (item = its
    index or text). Missing -> LookupError; present but hidden -> NotShown.
    """
    from PySide6.QtCore import QPoint, QRect, Qt
    from PySide6.QtWidgets import (
        QDialogButtonBox,
        QLayout,
        QListWidget,
        QMenu,
        QTabBar,
        QTabWidget,
        QTreeWidget,
        QTreeWidgetItemIterator,
        QWidget,
    )

    where = f"picture {picture}: " if picture else ""

    def missing(why: str) -> LookupError:
        cls = NotShown if why == "is not shown" else LookupError
        return cls(f"{where}{reference} {why}")

    def widget_rect(widget: Any) -> Any:
        if widget is top:
            return QRect(0, 0, top.width(), top.height())
        if not widget.isVisibleTo(top):
            raise missing("is not shown")
        return QRect(widget.mapTo(top, QPoint(0, 0)), widget.size())

    def moved(widget: Any, rect: Any) -> Any:
        return QRect(widget.mapTo(top, rect.topLeft()), rect.size())

    def matches(key: str, data: Any, text: str) -> bool:
        return (data is not None and str(data) == key) or text == key

    owner, item = _owner_and_item(reference)
    if isinstance(top, QMenu):
        if owner == top.objectName() and not item:
            return QRect(0, 0, top.width(), top.height())
        for action in top.actions():
            if action.objectName() == owner and not item:
                if not action.isVisible():
                    raise missing("is not shown")
                return top.actionGeometry(action)
        raise missing("is not an entry of the menu")
    widget = top if top.objectName() == owner else top.findChild(QWidget, owner)
    if widget is None:
        layout = top.findChild(QLayout, owner)
        if layout is None or item:
            raise missing("is not on the surface")
        parent = layout.parentWidget()
        if parent is None or not parent.isVisibleTo(top):
            raise missing("is not shown")
        return moved(parent, layout.geometry())
    if not item:
        return widget_rect(widget)
    widget_rect(widget)  # the owner itself must be shown
    if isinstance(widget, QTabWidget):
        page = widget.findChild(QWidget, item)
        index = widget.indexOf(page) if page is not None else -1
        if index < 0:
            raise missing("is not a tab of the widget")
        return moved(widget.tabBar(), widget.tabBar().tabRect(index))
    if isinstance(widget, QTabBar):
        for index in range(widget.count()):
            if item == str(index) or widget.tabText(index).replace("&", "") == item:
                return moved(widget, widget.tabRect(index))
        raise missing("is not a tab of the bar")
    if isinstance(widget, QDialogButtonBox):
        kind = getattr(QDialogButtonBox.StandardButton, item, None)
        button = widget.button(kind) if kind is not None else None
        if button is None:
            raise missing("is not a button of the box")
        return widget_rect(button)
    if isinstance(widget, QListWidget):
        for row in range(widget.count()):
            entry = widget.item(row)
            if matches(item, entry.data(Qt.ItemDataRole.UserRole), entry.text()):
                if entry.isHidden():
                    raise missing("is not shown")
                return moved(widget.viewport(), widget.visualItemRect(entry))
        raise missing("is not an entry of the list")
    if isinstance(widget, QTreeWidget):
        it = QTreeWidgetItemIterator(widget)
        while it.value():
            entry = it.value()
            if matches(item, entry.data(0, Qt.ItemDataRole.UserRole), entry.text(0)):
                rect = widget.visualItemRect(entry)
                if rect.isEmpty():
                    raise missing("is not shown")
                return moved(widget.viewport(), rect)
            it += 1
        raise missing("is not an item of the tree")
    raise missing("has no parts")


def control_kind(top: Any, reference: str) -> str:
    """``"menu"`` for a menu entry (empty icon column), ``"list"`` for a list/tree row, else ``""``."""
    from PySide6.QtWidgets import QListWidget, QMenu, QTreeWidget, QWidget

    owner, item = _owner_and_item(reference)
    if isinstance(top, QMenu):
        return "menu" if owner != top.objectName() else ""
    if not item:
        return ""
    widget = top if top.objectName() == owner else top.findChild(QWidget, owner)
    return "list" if isinstance(widget, (QListWidget, QTreeWidget)) else ""


def group_area(top: Any, spec: PictureSpec) -> Any:
    """The union of the group's areas, grown by GROUP_MARGIN and cut to the window."""
    from PySide6.QtCore import QRect

    united = None
    for reference in spec.group:
        try:
            rect = resolve_rect(top, reference, spec.name)
        except NotShown:
            continue
        united = rect if united is None else united.united(rect)
    if united is None:
        raise LookupError(f"picture {spec.name}: nothing of its group is shown")
    # The margin may reach beyond the window: the window's own colour fills it, so a circle beside a control that sits at the
    # window's edge has room to stand
    side = {"left": spec.margin, "top": spec.margin, "right": spec.margin, "bottom": spec.margin, **(spec.margins or {})}
    area = united.adjusted(-side["left"], -side["top"], side["right"], side["bottom"])
    if area.isEmpty():
        raise LookupError(f"picture {spec.name} has an empty area")
    return area


def show_tab_page(top: Any, page_name: str, picture: str) -> None:
    from PySide6.QtWidgets import QTabWidget, QWidget

    page = top.findChild(QWidget, page_name)
    tabs = page.parentWidget() if page is not None else None
    while tabs is not None and not isinstance(tabs, QTabWidget):
        tabs = tabs.parentWidget()
    if page is None or tabs is None:
        raise LookupError(f"picture {picture}: {page_name} is not a tab page of the surface")
    tabs.setCurrentWidget(page)


def control_rects(top: Any, spec: PictureSpec, area: Any) -> list[Any]:
    """Each numbered control's rect in the picture's pixels. A control that is hidden, empty, or whose
    centre is outside the area stops the run: a number must always have something under it."""
    rects: list[Any] = []
    for reference in spec.controls:
        try:
            rect = resolve_rect(top, reference, spec.name)
        except NotShown as error:
            raise RuntimeError(f"{spec.name}: {reference} is not shown") from error
        if rect.isEmpty() or not area.contains(rect.center()):
            raise RuntimeError(f"{spec.name}: {reference} is not inside the picture")
        rects.append(rect.translated(-area.topLeft()))
    return rects


def menu_label_ends(top: Any, spec: PictureSpec, rects: Sequence[Any]) -> list[Any]:
    """The rows of a menu cut to what follows their label, so a circle lands just after the text (a shortcut is at the far end)."""
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QFontMetrics
    from PySide6.QtWidgets import QMenu

    if not isinstance(top, QMenu):
        raise RuntimeError(f"{spec.name}: side 'text' is for a menu")
    metrics = QFontMetrics(top.font())
    cut = []
    for reference, rect in zip(spec.controls, rects):
        action = next(a for a in top.actions() if a.objectName() == reference)
        end = rect.left() + MENU_TEXT_INSET + metrics.horizontalAdvance(action.text().replace("&", "")) + CALLOUT_GAP + 3
        cut.append(QRect(end, rect.top(), max(1, rect.right() - end), rect.height()))
    return cut


def check_reading_order(name: str, rects: Sequence[Any], references: Sequence[str] = ()) -> None:
    """Each next control starts lower, or on the same line (tops within READING_BAND) further right."""
    for index in range(1, len(rects)):
        before, after = rects[index - 1], rects[index]
        lower = after.top() > before.top() + READING_BAND
        same_line = abs(after.top() - before.top()) <= READING_BAND and after.left() > before.left()
        if not (lower or same_line):
            first = references[index - 1] if len(references) == len(rects) else str(index)
            second = references[index] if len(references) == len(rects) else str(index + 1)
            raise RuntimeError(f"{name}: {second} is not after {first} in reading order")


def drawn_rects(top: Any, area: Any) -> list[Any]:
    """Rects (picture pixels) of every shown leaf widget inside ``area``: what a circle must not cover."""
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QAbstractButton, QAbstractScrollArea, QAbstractSpinBox, QComboBox, QScrollArea, QWidget

    found: list[Any] = []
    for widget in top.findChildren(QWidget):
        if widget.isWindow() or not widget.isVisibleTo(top):
            continue
        # A plain scroll area only carries other widgets (they are the obstacles); a list, a tree or a text box draws itself whole
        container = type(widget) is QScrollArea
        whole = isinstance(widget, (QComboBox, QAbstractSpinBox, QAbstractScrollArea, QAbstractButton)) and not container
        if not whole and any(  # a widget that draws itself whole (a combo box) is one obstacle, whatever it holds
            isinstance(child, QWidget) and not child.isWindow() and child.isVisibleTo(top)
            for child in widget.children()
        ):
            continue
        rect = QRect(widget.mapTo(top, QPoint(0, 0)), widget.size()).intersected(area)
        if not rect.isEmpty():
            found.append(rect.translated(-area.topLeft()))
    return found


def trim_to_content(top: Any, area: Any, margin: int = GROUP_MARGIN) -> Any:
    """Bring the bottom up to GROUP_MARGIN below the lowest drawn widget (tab pages share the tallest
    page's height, so a short page would carry empty space)."""
    drawn = drawn_rects(top, area)
    if not drawn:
        return area
    lowest = max(rect.bottom() for rect in drawn) + area.top() + margin
    if lowest >= area.bottom():
        return area
    trimmed = type(area)(area)
    trimmed.setBottom(lowest)
    return trimmed


def grow_to_fit_scroll_areas(shown: Any, settle: Callable[[], None]) -> None:
    """Grow the window until no QScrollArea cuts a widget (a group box's style clip replaces the
    viewport's clip in a recording, so a cut group box would bleed past the scroll edge)."""
    from PySide6.QtWidgets import QScrollArea

    for _ in range(GROW_PASSES):
        extra = sum(
            max(0, area.verticalScrollBar().maximum())
            for area in shown.findChildren(QScrollArea)
            if area.isVisible()
        )
        if extra <= 0:
            return
        top = shown.window()
        top.resize(top.width(), top.height() + extra)
        settle()


# --- numbered circles -------------------------------------------------------------------------------


def place_callouts(
    rects: Sequence[Any],
    bounds: Any,
    picture: str = "",
    kinds: Sequence[str] = (),
    obstacles: Sequence[Any] = (),
    after_first: Sequence[bool] = (),
) -> list[Any]:
    """The centre (QPointF, picture pixels) of each control's circle, level with its first line:
    a menu entry -> inside its empty icon column; a list row -> inside its right end; anything else ->
    just left of it if free (inside bounds, off every other widget and circle), else just right, else on
    its top-left corner. A circle too close to an earlier one moves right (at most CALLOUT_STEPS)."""
    from math import hypot

    from PySide6.QtCore import QPointF, QRectF

    radius = CALLOUT_DIAMETER / 2
    gap = CALLOUT_DIAMETER + 2
    low_x, high_x = bounds.left() + radius, bounds.left() + bounds.width() - radius
    low_y, high_y = bounds.top() + radius, bounds.top() + bounds.height() - radius

    def clamp(value: float, low: float, high: float) -> float:
        return min(max(value, low), max(low, high))

    centres: list[Any] = []

    def free(x: float, y: float) -> bool:
        return all(hypot(x - c.x(), y - c.y()) >= gap for c in centres)

    def clear_beside(x: float, y: float) -> bool:
        if not (low_x <= x <= high_x and low_y <= y <= high_y) or not free(x, y):
            return False
        box = QRectF(x - radius, y - radius, CALLOUT_DIAMETER, CALLOUT_DIAMETER)
        return not any(box.intersects(QRectF(other)) for other in obstacles)

    for number, rect in enumerate(rects, 1):
        strip = rect.width() < 2 * CALLOUT_DIAMETER and rect.height() > 4 * CALLOUT_DIAMETER
        line = rect.top() + (rect.height() / 2 if strip else min(rect.height() / 2, CALLOUT_LINE))
        kind = kinds[number - 1] if number <= len(kinds) else ""
        beside = rect.left() - CALLOUT_GAP - radius
        after = rect.left() + rect.width() + CALLOUT_GAP + radius
        wants_after = number <= len(after_first) and after_first[number - 1]
        if wants_after and clear_beside(after, line):
            x, y = after, line
        elif kind == "list":
            x, y = clamp(rect.right() - CALLOUT_GAP - radius, low_x, high_x), clamp(line, low_y, high_y)
        elif kind == "menu":
            x, y = clamp(rect.left() + CALLOUT_GAP + radius, low_x, high_x), clamp(line, low_y, high_y)
        elif clear_beside(beside, line):
            x, y = beside, line
        elif clear_beside(after, line):
            x, y = after, line
        else:
            x = clamp(rect.left() - CALLOUT_OFFSET, low_x, high_x)
            y = clamp(rect.top() - CALLOUT_OFFSET, low_y, high_y)
        for _ in range(CALLOUT_STEPS):
            if free(x, y):
                break
            x = clamp(x + gap, low_x, high_x)
        if not free(x, y):
            raise RuntimeError(f"{picture}: circle {number} has no free place")
        centres.append(QPointF(x, y))
    return centres


def _on_accent(colour: Any) -> Any:
    """Black or white, whichever reads better on ``colour`` (WCAG relative luminance)."""
    from PySide6.QtGui import QColor

    def channel(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    lum = 0.2126 * channel(colour.redF()) + 0.7152 * channel(colour.greenF()) + 0.0722 * channel(colour.blueF())
    return QColor("#000000") if (lum + 0.05) / 0.05 > 1.05 / (lum + 0.05) else QColor("#ffffff")


def draw_callouts(painter: Any, centres: Sequence[Any], palette: Any) -> None:
    """Circles 1..n: palette Highlight fill, palette Base ring, the readable ink for the number."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QFont, QPainter, QPalette, QPen

    group = QPalette.ColorGroup.Active
    fill = palette.color(group, QPalette.ColorRole.Highlight)
    ring = palette.color(group, QPalette.ColorRole.Base)
    ink = _on_accent(fill)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    half = CALLOUT_DIAMETER / 2
    inset = CALLOUT_RING / 2
    side = CALLOUT_DIAMETER - CALLOUT_RING
    for number, centre in enumerate(centres, 1):
        painter.setPen(QPen(ring, CALLOUT_RING))
        painter.setBrush(fill)
        painter.drawEllipse(QRectF(centre.x() - half + inset, centre.y() - half + inset, side, side))
        font = QFont(painter.font())
        font.setBold(True)
        font.setPixelSize(10 if number < 10 else 9)
        painter.setFont(font)
        painter.setPen(ink)
        box = QRectF(centre.x() - half, centre.y() - half, CALLOUT_DIAMETER, CALLOUT_DIAMETER)
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, str(number))
    painter.restore()


# --- recording --------------------------------------------------------------------------------------


def record_picture(top: Any, area: Any = None, centres: Sequence[Any] = ()) -> Any:
    """A QPicture of ``top`` and its visible children, painted one widget at a time (each without its
    children, into its own clip cut by its parent's), so a child scrolled out of view stays out. With
    ``area`` only that part is recorded, moved to (0, 0); ``centres`` get their circles on top."""
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtGui import QPainter, QPicture, QRegion
    from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

    window = QRect(0, 0, top.width(), top.height())
    part = window if area is None else area
    picture = QPicture()
    painter = QPainter(picture)

    def walk(widget: Any, origin: Any, clip: Any) -> None:
        rect = QRect(origin, widget.size()).intersected(clip)
        if rect.isEmpty():
            return
        background = widget is top or widget.autoFillBackground()
        flags = QWidget.RenderFlag.DrawWindowBackground if background else QWidget.RenderFlag(0)
        # A plain scroll area only frames the widgets it carries; rendered part by part it paints a white band over them
        if type(widget) is not QScrollArea:
            painter.save()
            painter.setClipRect(rect)
            # The class's own render, no DrawChildren (a widget may define a render of its own, as the preview tree does)
            QWidget.render(widget, painter, origin, QRegion(rect.translated(-origin)), flags)
            painter.restore()
        for child in widget.children():
            if isinstance(child, QWidget) and not child.isWindow() and child.isVisibleTo(top):
                walk(child, origin + child.pos(), rect)

    # The window's own colour under everything: a plain container (a layout's host widget) paints none of its own
    painter.fillRect(QRect(0, 0, part.width(), part.height()), top.palette().color(top.backgroundRole()))
    walk(top, QPoint(0, 0) - part.topLeft(), QRect(0, 0, part.width(), part.height()))
    if centres:
        draw_callouts(painter, centres, QApplication.palette())
    # Must be set BEFORE end(): only then does the saved file keep it. Set after, the file holds the
    # extent of everything drawn (clipped away or not) and a viewer scales by the wrong size.
    picture.setBoundingRect(QRect(0, 0, part.width(), part.height()))
    painter.end()
    return picture


def render_picture(picture: Any, width: int | None = None, ratio: float = 2.0) -> Any:
    """The recording replayed as a QImage ``width`` logical px wide at device pixel ratio ``ratio`` (the guide's own code)."""
    from kicad_lib_manager.widgets.pic_browser import render_picture as replay

    return replay(picture, width, ratio)


# --- what a picture may show --------------------------------------------------------------------------


def widget_texts(top: Any, area: Any) -> list[str]:
    """Every text a widget inside ``area`` draws or holds: labels, buttons, fields, list and tree and table cells, menus."""
    from PySide6.QtCore import QAbstractListModel, QModelIndex, QPoint, QRect, Qt
    from PySide6.QtWidgets import (
        QAbstractButton, QAbstractItemView, QComboBox, QGroupBox, QLabel, QLineEdit, QMenu, QPlainTextEdit,
        QTabBar, QTextEdit, QTreeWidget, QTreeWidgetItemIterator, QWidget,
    )

    found: list[str] = [top.windowTitle()]
    for widget in [top, *top.findChildren(QWidget)]:
        if widget is not top and (widget.isWindow() or not widget.isVisibleTo(top)):
            continue
        rect = QRect(widget.mapTo(top, QPoint(0, 0)) if widget is not top else QPoint(0, 0), widget.size())
        if not rect.intersects(area):
            continue
        if isinstance(widget, QLabel):
            found.append(widget.text())
            if "<" in widget.text():  # a link label holds markup: what a reader sees is the text without it
                found.append(re.sub(r"<[^>]+>", "", widget.text()))
        elif isinstance(widget, QAbstractButton):
            found.append(widget.text())
        elif isinstance(widget, QGroupBox):
            found.append(widget.title())
        elif isinstance(widget, QLineEdit):
            found.extend([widget.text(), widget.placeholderText()])
        elif isinstance(widget, (QTextEdit, QPlainTextEdit)):
            found.append(widget.toPlainText())
        elif isinstance(widget, QComboBox):
            found.extend(widget.itemText(i) for i in range(widget.count()))
            found.append(widget.currentText())
        elif isinstance(widget, QTabBar):
            found.extend(widget.tabText(i) for i in range(widget.count()))
        elif isinstance(widget, QMenu):
            found.extend(action.text() for action in widget.actions())
        if isinstance(widget, QAbstractItemView):
            model = widget.model()
            if model is not None:
                nothing = QModelIndex()
                columns = 1 if isinstance(model, QAbstractListModel) else model.columnCount(nothing)
                stack = [model.index(r, 0, nothing) for r in range(model.rowCount(nothing))]
                while stack:
                    index = stack.pop()
                    for column in range(columns):
                        found.append(str(model.index(index.row(), column, index.parent()).data(Qt.ItemDataRole.DisplayRole) or ""))
                    stack.extend(model.index(r, 0, index) for r in range(model.rowCount(index)))
                found.extend(
                    str(model.headerData(c, Qt.Orientation.Horizontal, Qt.ItemDataRole.DisplayRole) or "") for c in range(columns)
                )
        if hasattr(widget, "cellWidget") and hasattr(widget, "rowCount"):  # a table with widgets in its cells
            for row in range(widget.rowCount()):
                for column in range(widget.columnCount()):
                    cell = widget.cellWidget(row, column)
                    if cell is not None:
                        for part in cell.findChildren(QLabel):
                            found.append(part.text())
    return [text for text in found if text]


def check_labels(spec: PictureSpec, texts: Sequence[str]) -> None:
    """Each label the guide's table names for a control must be a text the picture shows, or the start of one (`&` aside)."""
    shown = {" ".join(text.replace("&", "").split()) for text in texts}
    shown |= {text.lstrip(" ⚠✖✓ℹ") for text in shown}  # a warning, error, tick or info mark starts some lines
    for control, label in zip(spec.controls, spec.labels):
        if label not in shown and not any(text.startswith(label) for text in shown):
            raise RuntimeError(f"{spec.name}: the label {label!r} of {control} is no text of the window")


def refuse_texts(name: str, texts: Sequence[str]) -> None:
    """Stop the run with the text a picture must not show (a real folder, an address or a name of this PC)."""
    import privacy

    for text in texts:
        why = privacy.refused(text)
        if why:
            raise RuntimeError(f"{name}: a text of the picture is refused ({why}): {text!r}")


def forbid_second_windows() -> None:
    """Make every way of opening a window of its own raise, and every top-level window that is shown hidden first."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QColorDialog, QDialog, QFileDialog, QFontDialog, QInputDialog, QMenu, QMessageBox, QWidget

    def refuse(what: str) -> Callable[..., Any]:
        def stop(*args: Any, **kwargs: Any) -> Any:
            raise RuntimeError(f"a picture may not open a window of its own: {what}")

        return stop

    for owner, names in (
        (QDialog, ("exec", "open")),
        (QMenu, ("exec", "popup")),
        (QMessageBox, ("exec", "open", "information", "warning", "critical", "question", "about")),
        (QFileDialog, ("getOpenFileName", "getSaveFileName", "getExistingDirectory", "getOpenFileNames")),
        (QInputDialog, ("getText", "getInt", "getItem")),
        (QColorDialog, ("getColor",)),
        (QFontDialog, ("getFont",)),
    ):
        for method in names:
            if hasattr(owner, method):
                setattr(owner, method, refuse(f"{owner.__name__}.{method}"))

    def hide_on_screen(original: Callable[..., Any]) -> Callable[..., Any]:
        def shown(self: Any, *args: Any, **kwargs: Any) -> Any:
            if self.isWindow():
                self.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
            return original(self, *args, **kwargs)

        return shown

    for method in ("show", "setVisible", "showNormal", "showMaximized", "showMinimized", "showFullScreen"):
        setattr(QWidget, method, hide_on_screen(getattr(QWidget, method)))


def check_no_second_window(shown: Any, known: set[int]) -> None:
    """A surface is one window: another visible top-level widget (a dialog, a message box, a popup) stops the run."""
    from PySide6.QtWidgets import QApplication

    for widget in QApplication.topLevelWidgets():
        if id(widget) in known or widget is shown.window() or not widget.isVisible():
            continue
        raise RuntimeError(f"a surface may be one window only: {type(widget).__name__} {widget.windowTitle()!r} is shown too")


# --- text that scales -------------------------------------------------------------------------------


def unhinted_app_font(app: Any) -> None:
    """Make every font of the recording unhinted, before any window is built.

    A recording is laid out at one scale (200 percent) and replayed at another (100, 150 or 200 percent, and every width a page
    asks for). A hinted font rounds each glyph's advance to whole pixels of the size it is drawn at, so a text that just fits
    when it is recorded is a few pixels wider when it is drawn smaller and runs into the next text. Unhinted text scales
    linearly: the recording and every replay measure the same.
    """
    from PySide6.QtGui import QFont

    font = QFont(app.font())
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)


def unhint_widget_fonts(top: Any) -> None:
    """Give the widgets of a built window the unhinted preference too (a style sets its own font for a menu or a header)."""
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QWidget

    for widget in [top, *top.findChildren(QWidget)]:
        font = QFont(widget.font())
        if font.hintingPreference() != QFont.HintingPreference.PreferNoHinting:
            font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
            widget.setFont(font)


# --- the child --------------------------------------------------------------------------------------


def capture_child(
    folder: Path, spec_path: Path, surfaces_ref: str, ratio_wanted: float, theme: str
) -> dict[str, Any]:
    from PySide6.QtCore import QCoreApplication, QEvent, QRect, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    specs = load_specs(spec_path)
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication([])
    family = os.environ.get("DOC_PICTURES_FONT")
    if family:  # the offscreen platform has no system font of its own
        from PySide6.QtGui import QFont

        font = QFont(family)
        font.setPointSizeF(app.font().pointSizeF() if app.font().pointSizeF() > 0 else 9.0)
        app.setFont(font)
    unhinted_app_font(app)
    forbid_second_windows()
    surfaces = _demo_surfaces() if surfaces_ref == "@demo" else load_surfaces(surfaces_ref)
    unknown = {spec.surface for spec in specs} - set(surfaces)
    if unknown:
        raise ValueError(f"no builder for surface(s): {', '.join(sorted(unknown))}")
    ratio = float(app.devicePixelRatio())
    if abs(ratio - ratio_wanted) > 1e-6:
        raise RuntimeError(f"device pixel ratio {ratio:g}, expected {ratio_wanted:g}")

    def settle(wait_ms: int = 30) -> None:
        for _ in range(3):
            QApplication.processEvents()
            QTest.qWait(wait_ms)

    hints = QGuiApplication.styleHints()
    scheme = {"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(theme)
    can_scheme = scheme is not None and hasattr(hints, "setColorScheme")  # Qt 6.8+
    if can_scheme:
        hints.setColorScheme(scheme)
    folder.mkdir(parents=True, exist_ok=True)
    sizes: dict[str, dict[str, int]] = {}
    callouts: dict[str, list[list[float]]] = {}
    try:
        settle()
        for surface_id in dict.fromkeys(spec.surface for spec in specs):
            known = {id(w) for w in QApplication.topLevelWidgets()}
            shown = hidden(surfaces[surface_id]())
            unhint_widget_fonts(shown)
            settle()
            QTest.qWait(SETTLE_MS)
            grow_to_fit_scroll_areas(shown, settle)
            check_no_second_window(shown, known)
            for spec in (s for s in specs if s.surface == surface_id):
                if spec.show is not None:
                    show_tab_page(shown, spec.show, spec.name)
                    settle()
                    top = shown.window()
                    top.resize(top.width(), top.sizeHint().height())
                    settle()
                    grow_to_fit_scroll_areas(shown, settle)
                area = group_area(shown, spec)
                if spec.show is not None:
                    area = trim_to_content(shown, area, spec.margin)
                rects = control_rects(shown, spec, area)
                check_reading_order(spec.name, rects, spec.controls)
                texts = widget_texts(shown, area)
                refuse_texts(spec.name, texts)
                check_labels(spec, texts)
                if spec.side == "text":
                    rects = menu_label_ends(shown, spec, rects)
                centres = place_callouts(
                    rects,
                    QRect(0, 0, area.width(), area.height()),
                    spec.name,
                    kinds=["list" if spec.side == "right" and kind == "menu" else kind
                           for kind in (control_kind(shown, r) for r in spec.controls)],
                    obstacles=drawn_rects(shown, area),
                    after_first=[reference in spec.after for reference in spec.controls],
                )
                picture = record_picture(shown, area, centres)
                if not picture.save(str(folder / spec.name)):
                    raise OSError(f"could not write {spec.name}")
                render_picture(picture, None, ratio).save(str(folder / (spec.name[:-4] + ".png")))
                bounds = picture.boundingRect()
                sizes[spec.name] = {"width": bounds.width(), "height": bounds.height()}
                callouts[spec.name] = [[c.x(), c.y()] for c in centres]
            top = shown.window()
            top.close()
            top.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
            settle()
    finally:
        if can_scheme:
            hints.unsetColorScheme()
        _KEEP.clear()
    report = {
        "platform": QGuiApplication.platformName(),
        "style": app.style().objectName(),
        "device_pixel_ratio": ratio,
        "files": [s.name for s in specs],
        "sizes": sizes,
        "callouts": callouts,
    }
    (folder / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


# --- the demo ---------------------------------------------------------------------------------------

DEMO_SPEC = {
    "pictures": [
        {
            "name": "demo-form.pic",
            "surface": "demo",
            "group": ["detailsBox"],
            "controls": ["nameEdit", "layoutCombo", "rememberCheck", "buttons#Ok", "buttons#Cancel"],
        },
        {
            "name": "demo-tabs.pic",
            "surface": "demo",
            "group": ["optionsTabs"],
            "show": "advancedPage",
            "controls": ["optionsTabs#generalPage", "optionsTabs#advancedPage", "speedSpin", "logList#errors"],
        },
    ]
}


def _demo_surfaces() -> dict[str, Callable[[], Any]]:
    """One sample window built in code (a real app loads its .ui forms instead)."""

    def build() -> Any:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import (
            QCheckBox,
            QComboBox,
            QDialogButtonBox,
            QFormLayout,
            QGroupBox,
            QLineEdit,
            QListWidget,
            QListWidgetItem,
            QSpinBox,
            QTabWidget,
            QVBoxLayout,
            QWidget,
        )

        window = QWidget()
        window.setObjectName("demoWindow")
        window.resize(420, 420)
        outer = QVBoxLayout(window)
        box = QGroupBox("Details")
        box.setObjectName("detailsBox")
        form = QFormLayout(box)
        name = QLineEdit("Sample name")
        name.setObjectName("nameEdit")
        combo = QComboBox()
        combo.setObjectName("layoutCombo")
        combo.addItems(["English (UK)", "English (US)"])
        check = QCheckBox("Remember this choice")
        check.setObjectName("rememberCheck")
        check.setChecked(True)
        form.addRow("Name", name)
        form.addRow("Layout", combo)
        form.addRow("", check)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.setObjectName("buttons")
        form.addRow(buttons)
        outer.addWidget(box)
        tabs = QTabWidget()
        tabs.setObjectName("optionsTabs")
        general = QWidget()
        general.setObjectName("generalPage")
        tabs.addTab(general, "General")
        advanced = QWidget()
        advanced.setObjectName("advancedPage")
        adv = QFormLayout(advanced)
        speed = QSpinBox()
        speed.setObjectName("speedSpin")
        speed.setValue(40)
        adv.addRow("Speed", speed)
        log = QListWidget()
        log.setObjectName("logList")
        for key, text in (("info", "Connected"), ("errors", "Show errors only")):
            entry = QListWidgetItem(text)
            entry.setData(Qt.ItemDataRole.UserRole, key)
            log.addItem(entry)
        log.setMaximumHeight(60)
        adv.addRow("Log", log)
        tabs.addTab(advanced, "Advanced")
        outer.addWidget(tabs)
        return window

    return {"demo": build}


# --- the parent -------------------------------------------------------------------------------------


def _last_json(text: str) -> dict[str, Any] | None:
    for line in reversed([ln for ln in text.strip().splitlines() if ln.strip()]):
        try:
            value = json.loads(line)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None
    return None


def run_capture(args: argparse.Namespace, spec_path: Path, surfaces_ref: str) -> tuple[int, str]:
    specs = load_specs(spec_path)
    env = {**os.environ, "QT_SCALE_FACTOR": str(args.scale)}
    if args.platform:
        env["QT_QPA_PLATFORM"] = args.platform
    if args.font:
        env["DOC_PICTURES_FONT"] = args.font
        if args.platform == "offscreen" and sys.platform == "win32":
            env.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))
    with tempfile.TemporaryDirectory(prefix="doc-pictures-") as scratch:
        folder = Path(scratch)
        command = [
            sys.executable, str(Path(__file__).resolve()), "capture-child", str(folder),
            str(spec_path.resolve()), surfaces_ref, str(args.scale), args.theme,
        ]
        result = subprocess.run(
            command, env=env, capture_output=True, text=True, timeout=CHILD_TIMEOUT_S, check=False,
            cwd=os.getcwd(),
        )
        if result.returncode != 0:
            tail = (result.stderr or result.stdout).strip().splitlines()[-1:] or [""]
            return 3, f"error: the capture failed (exit {result.returncode}): {tail[0]}"
        report = _last_json(result.stdout)
        if report is None:
            return 3, "error: the capture printed no readable report"
        if abs(float(report.get("device_pixel_ratio", 0)) - float(args.scale)) > 1e-6:
            return 3, f"error: device pixel ratio {report.get('device_pixel_ratio')}, not {args.scale}"
        names = [s.name for s in specs] + [s.name[:-4] + ".png" for s in specs]
        missing = [n for n in names if not (folder / n).is_file() or (folder / n).stat().st_size == 0]
        if missing:
            return 3, f"error: the capture is missing {', '.join(missing)}"
        out: Path = args.out
        out.mkdir(parents=True, exist_ok=True)
        guide_specs = [s for s in specs if s.guide]
        wanted = {s.name for s in guide_specs}
        for stale in out.glob("*.pic"):  # a picture the spec no longer names does not stay behind
            if stale.name not in wanted and not getattr(args, "partial", False):
                stale.unlink()
        for spec in guide_specs:
            shutil.copyfile(folder / spec.name, out / spec.name)
        if args.png_out is not None:
            args.png_out.mkdir(parents=True, exist_ok=True)
            for spec in specs:
                shutil.copyfile(folder / (spec.name[:-4] + ".png"), args.png_out / (spec.name[:-4] + ".png"))
        if args.readme_out is not None and any(s.readme_png for s in specs):
            args.readme_out.mkdir(parents=True, exist_ok=True)
            for spec in specs:
                if spec.readme_png:
                    shutil.copyfile(folder / (spec.name[:-4] + ".png"), args.readme_out / spec.readme_png)
    total = sum((out / s.name).stat().st_size for s in specs if s.guide)
    lines = [
        f"pictures: {len([s for s in specs if s.guide])} written into {out} ({total:,} bytes; style {report.get('style')}, "
        f"platform {report.get('platform')})"
    ]
    for name, size in report.get("sizes", {}).items():
        lines.append(f"  {name}: {size['width']} x {size['height']} logical px")
    return 0, "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["capture-child"]:
        folder, spec, surfaces, scale, theme = raw[1:6]
        print(json.dumps(capture_child(Path(folder), Path(spec), surfaces, float(scale), theme)))
        return 0
    parser = argparse.ArgumentParser(description="The numbered pictures of the User Guide, from hidden sample-data windows.")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC, help="pictures.json (default: scripts/guide/pictures.json)")
    parser.add_argument("--surfaces", default=DEFAULT_SURFACES, help="file.py:NAME or module:NAME (a dict of surface builders)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder for the .pic files (default: resources/guide)")
    parser.add_argument("--readme-out", type=Path, default=DEFAULT_README_OUT, help="folder for the README PNGs (default: docs/images)")
    parser.add_argument("--png-out", type=Path, default=None, help="also write a PNG render of every picture into this folder")
    parser.add_argument("--scale", type=float, default=2.0, help="QT_SCALE_FACTOR for the child (default 2)")
    parser.add_argument("--theme", choices=("light", "dark", "system"), default="light")
    parser.add_argument("--platform", default="windows" if sys.platform == "win32" else None,
                        help="QT_QPA_PLATFORM for the child (default windows on Windows; offscreen needs --font)")
    parser.add_argument("--font", default=None, help="app font family for the child (needed with offscreen)")
    parser.add_argument("--only", default=None, help="make only the pictures whose name starts with one of these (comma separated); keeps the other files")
    parser.add_argument("--demo", action="store_true", help="run the built-in example")
    parser.add_argument("--dry", action="store_true", help="list the pictures, write nothing")
    try:
        args = parser.parse_args(raw)
    except SystemExit as stop:
        return int(stop.code) if isinstance(stop.code, int) else 2
    if args.demo:
        demo_dir = Path(tempfile.mkdtemp(prefix="doc-pictures-demo-"))
        spec_path = demo_dir / "pictures.json"
        spec_path.write_text(json.dumps(DEMO_SPEC, indent=2), encoding="utf-8")
        surfaces_ref = "@demo"
    else:
        spec_path, surfaces_ref = args.spec, args.surfaces
    if args.only:
        wanted = tuple(part.strip() for part in args.only.split(",") if part.strip())
        data = json.loads(Path(spec_path).read_text(encoding="utf-8"))
        data["pictures"] = [p for p in data["pictures"] if p["name"].startswith(wanted)]
        if not data["pictures"]:
            print(f"error: no picture starts with {args.only}", file=sys.stderr)
            return 2
        spec_path = Path(tempfile.mkdtemp(prefix="doc-pictures-only-")) / "pictures.json"
        spec_path.write_text(json.dumps(data), encoding="utf-8")
    args.partial = bool(args.only)
    if args.dry:
        for spec in load_specs(spec_path):
            print(f"dry: {spec.name} (surface {spec.surface}, {len(spec.controls)} numbers)")
        print(f"dry: would write into {args.out}; wrote nothing")
        return 0
    code, line = run_capture(args, spec_path, surfaces_ref)
    print(line, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
