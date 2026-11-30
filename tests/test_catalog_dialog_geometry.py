"""Geometry of the library catalog window at its size limits (Phase 17 plan 11; UI-SPEC C2, C3, C4, C5 and C12 backstops).

Offscreen qtbot tests (the conftest forces the offscreen platform): the window is laid out at 760 x 520, 900 x 640
and 1100 x 720 and the pieces are checked against each other and against the window. Nothing is skipped.
"""

import threading
from dataclasses import replace
from pathlib import Path

import geometryfixtures as gf
import pytest
import test_catalog_dialog_kicad as tk  # the KiCad-way windows: World, build and the flows
from catalogfixtures import SAMPLE_CURATED, make_third_party, use_sample_curated
from collectionfixtures import make_collection
from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QPushButton, QScrollArea, QWidget

from kicad_lib_manager.catalog import addons, curated, gitnet, kicad_pcm, licences, manifest, ops, status, validate
from kicad_lib_manager.catalog.manifest import CatalogEntry, Manifest
from kicad_lib_manager.catalog.ops import NetStatus
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import catalog_dialog as cd
from kicad_lib_manager.widgets import catalog_pages as cp

SHA = "a" * 40
SPARKFUN = SAMPLE_CURATED
WURTH = curated.curated_by_id("WurthElektronik")
NET_OK = NetStatus(object(), (2, 50, 0), None, None)
SIZES = [(760, 520), (900, 640), (1100, 720)]
LIST_READ = lambda: addons.IndexRead((), None, False, "")  # noqa: E731 - a read of KiCad's add-on list that found nothing to add


@pytest.fixture(autouse=True)
def _sample_curated(monkeypatch):
    """D-44: SparkFun is no longer curated; the tests keep its old entry as their curated sample."""
    use_sample_curated(monkeypatch)


def entry(id, url):
    return CatalogEntry(id=id, url=url, branch="main", commit=SHA, licence_spdx="MIT", added_on="2026-11-20")


def services(**overrides):
    base = dict(
        curated=(SPARKFUN, WURTH),
        net_status=lambda root: NET_OK,
        clean_staging=lambda root: [],
        current_path_vars=lambda **kw: {},
        size_on_disk=lambda folder: 69_000_000,
    )
    base.update(overrides)
    return replace(cd.CatalogServices(), **base)


def make(qtbot, tmp_path, *, size=(900, 640), real_root=True, **overrides):
    root = make_collection(tmp_path / "col") if real_root else tmp_path / ("p" * 100) / ("q" * 90) / "col"
    if real_root:
        for id in ("SparkFun", "demo", "Stray"):
            make_third_party(root, id, {"a.kicad_sym": "(kicad_symbol_lib)"})
        entries = (
            entry("SparkFun", SPARKFUN.url),
            entry("demo", "https://github.com/acme/demo-lib.git"),
            entry("WurthElektronik", WURTH.url),
        )
        assert manifest.save(root, Manifest(entries)) is None
    dialog = cd.CatalogDialog(root, services=services(**overrides), show_guide=lambda topic: None)
    qtbot.addWidget(dialog)
    qtbot.waitUntil(lambda: dialog._net_status is not None and dialog._vars_read, timeout=10000)
    dialog.resize(*size)
    dialog.show()
    qtbot.wait(50)
    return dialog


def select(dialog, name):
    for index in range(dialog._tree.topLevelItemCount()):
        item = dialog._tree.topLevelItem(index)
        if item.text(0) == name:
            dialog._tree.setCurrentItem(item)
            item.setSelected(True)
            return item
    raise AssertionError(name)


def inside(widget: QWidget, window: QWidget) -> bool:
    """True when widget's whole rectangle lies inside window's rectangle."""
    top_left = widget.mapTo(window, widget.rect().topLeft())
    bottom_right = widget.mapTo(window, widget.rect().bottomRight())
    return window.rect().contains(top_left) and window.rect().contains(bottom_right)


def page_scroll(dialog):
    """The scroll of the page shown (each page scrolls its own data; the pane itself has no scroll)."""
    page = dialog._pages.currentWidget()
    if page is dialog._details_page:
        return dialog._details_scroll
    return getattr(page, "_content_scroll", None)


def no_horizontal_scroll(dialog):
    assert not dialog._tree.horizontalScrollBar().isVisible()
    scroll = page_scroll(dialog)
    if scroll is not None:
        assert not scroll.horizontalScrollBar().isVisible()
        assert scroll.widget().width() <= scroll.viewport().width()
    assert dialog._pages.width() <= dialog._pane.width()


# -- the minimum size and the default -----------------------------------------------------------


@pytest.mark.parametrize("size", SIZES)
def test_minimum_size_keeps_everything_reachable(qtbot, tmp_path, size):
    dialog = make(qtbot, tmp_path, size=size)
    select(dialog, "SparkFun")
    dialog.show_result([("Added SparkFun.", "success"), ("A second line.", "warning")], generate=True, manifest_note=True)
    qtbot.wait(50)

    assert dialog.size() == QSize(*size)  # the window did not grow to fit its content
    for widget in (dialog._toolbar, dialog._search, dialog._check_btn, dialog._add_url_btn, dialog._help_btn, dialog._close_btn):
        assert widget.isVisible() and inside(widget, dialog), widget
    # the four column headers fit the list, in full
    header = dialog._tree.header()
    assert [header.sectionSize(i) > 0 for i in range(4)] == [True] * 4
    assert header.sectionViewportPosition(3) + header.sectionSize(3) <= dialog._tree.viewport().width() + 1
    # the Details rows and the page's visible buttons
    assert dialog._pages.currentWidget() is dialog._details_page
    for key, (label, value) in dialog._field_rows.items():
        if not label.isHidden():
            assert value.mapTo(dialog, value.rect().topRight()).x() <= dialog.width(), key
    assert inside(dialog._result_generate_btn, dialog) and dialog.message_area().isVisible()
    no_horizontal_scroll(dialog)
    assert gf.overlapping_children(dialog) == []
    assert gf.clipped_wrapped_labels(dialog) == []


@pytest.mark.parametrize("size", SIZES)
def test_list_and_pane_keep_their_minimums(qtbot, tmp_path, size):
    dialog = make(qtbot, tmp_path, size=size)
    assert dialog._list_stack.height() >= cd.LIST_MINIMUM_HEIGHT
    assert dialog._pane.height() >= cd.PANE_MINIMUM_HEIGHT - header_extra(dialog)


def header_extra(dialog) -> int:
    """The height the header sentence takes beyond one line: 0 on Windows (Segoe UI, one line at the window minimum),
    a line where it wraps (the offscreen test font is about 2.3 times as wide). The pane and the strips give it up."""
    label = dialog._installed_in
    return max(0, label.height() - label.fontMetrics().lineSpacing()) if label.wordWrap() else 0


def cut_labels(dialog, allowance: int) -> list[str]:
    """gf.clipped_wrapped_labels, with allowance px of give for each label."""
    found = []
    for label in dialog.findChildren(QLabel):
        if label.isVisibleTo(dialog) and label.wordWrap() and label.height() + allowance < label.heightForWidth(label.width()):
            found.append(f"{label.text()[:40]!r} is {label.height()} px, needs {label.heightForWidth(label.width())}")
    return found


def test_tall_details_scroll_inside_the_pane(qtbot, tmp_path):
    """A 14-line result scrolls inside the message area (at most MESSAGE_MAX_LINES lines tall); the buttons stay in view."""
    dialog = make(qtbot, tmp_path, size=(760, 520))
    select(dialog, "SparkFun")
    lines = [(f"Line {n}: a long enough result line to wrap in the narrow strip of the detail pane window.", "warning") for n in range(14)]
    dialog.show_result(lines, generate=True, manifest_note=True)
    qtbot.wait(100)
    assert dialog.size() == QSize(760, 520)
    whole_in_bar(dialog, dialog._result_generate_btn)
    for button in (dialog._remove_btn, dialog._update_btn):
        whole_in_bar(dialog, button)
    area = dialog.message_area()
    scroll = area.lines_scroll()
    assert scroll.height() <= message_cap(area) and scroll.verticalScrollBar().maximum() > 0  # the area scrolls
    assert area.isVisible() and inside(area, dialog)
    assert inside(dialog._close_btn, dialog) and inside(dialog._toolbar, dialog)
    assert dialog._list_stack.height() >= cd.LIST_MINIMUM_HEIGHT


# -- Rule B (owner layout 2026-11-30): the fixed bottom bar of every page stays in view -----------------

BAR_SIZES = [(760, 520), (900, 580)]  # the window minimum, and a 1920 x 1080 screen at 175 % less the title and task bars


def scroll_ancestor(widget: QWidget) -> QScrollArea | None:
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, QScrollArea):
            return parent
        parent = parent.parentWidget()
    return None


def whole_in_bar(dialog, button) -> None:
    """The button is shown, outside every scroll area, fully inside the window, unclipped and at least its size hint wide."""
    assert button.isVisible(), button.text()
    assert scroll_ancestor(button) is None, f"{button.text()} sits in a scroll area"
    assert inside(button, dialog), button.text()
    assert button.visibleRegion().boundingRect().size() == button.size(), f"{button.text()} is clipped"
    assert button.width() >= button.sizeHint().width(), button.text()


def message_cap(area) -> int:
    """The tallest the lines of a message area get before they scroll: MESSAGE_MAX_LINES lines of its font."""
    metrics = area.fontMetrics()
    return cp.MESSAGE_MAX_LINES * metrics.lineSpacing() + (cp.MESSAGE_MAX_LINES - 1) * 4 + 2


@pytest.mark.parametrize("size", BAR_SIZES)
def test_details_bottom_bar_stays_in_view(qtbot, tmp_path, size):
    name = "K" * 60
    row = _kicad_way_row(tmp_path, name)

    def rows(root, mf, *, curated=(), updates=None, listings=(), kicad=None):
        return [row]

    missing = Issue(Severity.ERROR, "kicad.not_found", "KiCad's settings were not found.")
    dialog = make(qtbot, tmp_path, size=size, row_statuses=rows, read_index=LIST_READ, kicad_setup=lambda: missing)
    select(dialog, name)
    qtbot.wait(100)
    for button in (dialog._remove_btn, dialog._update_btn):
        whole_in_bar(dialog, button)
    assert dialog._update_btn.mapTo(dialog, QPoint(0, 0)).x() > dialog._remove_btn.mapTo(dialog, QPoint(0, 0)).x()
    area = dialog.message_area()
    assert area.isVisible() and inside(area, dialog) and scroll_ancestor(area) is None
    assert area.lines() == ["⚠ A newer version is available (1.0 -> 1.1)."]
    assert gf.clipped_wrapped_labels(dialog) == []
    assert dialog.size() == QSize(*size)

    # a library of the collection with a two-line result, the catalog.json note and Generate Tables
    git = make(qtbot, tmp_path / "git", size=size)
    (git._root / ".git").mkdir()
    select(git, "SparkFun")
    git.show_result([("Added SparkFun.", "success"), ("A second line.", "warning")], generate=True, manifest_note=True)
    qtbot.wait(100)
    area = git.message_area()
    assert area.lines() == ["✓ Added SparkFun.", "⚠ A second line."]
    assert area.note_text() == cd.MANIFEST_NOTE_TEXT.format(collection=git._root.as_posix())
    assert area.isVisible() and inside(area, git) and scroll_ancestor(area) is None
    shown = [b for b in (git._result_generate_btn, git._vars_btn, git._remove_btn, git._update_btn) if b.isVisible()]
    assert git._result_generate_btn in shown and git._remove_btn in shown
    for button in shown:
        whole_in_bar(git, button)
    assert gf.clipped_wrapped_labels(git) == []
    assert git.size() == QSize(*size)


# -- long text -----------------------------------------------------------------------------------


def _long_row(root: Path, name: str) -> status.Row:
    folder = root / "ThirdParty" / ("f" * 120)
    known = SAMPLE_CURATED
    return status.Row(
        id="f" * 120,
        name=name,
        state=status.State.INSTALLED,
        licence_label="MIT",
        licence_class=status.LicenceClass.OPEN,
        size_mb=69,
        size_text="69 MB",
        entry=CatalogEntry(id="f" * 120, url="https://github.com/" + "o" * 39 + "/" + "r" * 90, branch="main", commit=SHA, added_on="2026-11-20"),
        curated=known,
        folder=folder,
        update=None,
    )


def test_long_names_elide_without_widening(qtbot, tmp_path):
    name = "N" * 60

    def rows(root, mf, *, curated=(), updates=None, listings=(), kicad=None):
        return [_long_row(root, name)]

    dialog = make(qtbot, tmp_path, real_root=False, row_statuses=rows)
    select(dialog, name)
    qtbot.wait(100)
    assert dialog.width() <= 900
    # the 200-character collection path is elided in the header and complete in the tooltip
    path = dialog._path_label
    assert len(path.full_text()) >= 200 and "…" in path.text() and path.toolTip() == path.full_text()
    # the 60-character name wraps or fits, and the folder path elides
    assert dialog._detail_heading.full_text() == name
    folder = dialog._field_rows["folder"][1]
    assert len(folder.full_text()) > 150 and "…" in folder.text() and folder.toolTip() == folder.full_text()
    no_horizontal_scroll(dialog)
    for widget in (dialog._toolbar, dialog._check_btn, dialog._add_url_btn, dialog._close_btn):
        assert inside(widget, dialog)
    assert dialog._check_btn.width() >= dialog._check_btn.sizeHint().width()
    assert gf.clipped_wrapped_labels(dialog) == []
    assert dialog.width() <= 900


def _kicad_way_row(tmp_path: Path, name: str) -> status.Row:
    """An installed library of KiCad's list with an update, a 60-character name and a long add-on folder (D-40)."""
    stem = tmp_path / "addons"
    folder = stem / ("k" * max(1, 151 - len(stem.as_posix())))
    identifier = "com.github.acme." + "x" * 40
    listing = addons.Listing(identifier, name, "A library of KiCad's list.", "MIT", "", "https://github.com/acme/lib", 3, True, "")
    record = kicad_pcm.InstalledPackage(
        identifier, name, "library", "1.0", False, "official", "KiCad official repository", 1792608291, True, True, "MIT", 3_000_000,
    )
    newer = kicad_pcm.PackageVersion("1.1", "stable", "6.0")
    return status.Row(
        id=identifier, name=name, state=status.State.UPDATE_AVAILABLE, licence_label="MIT",
        licence_class=status.LicenceClass.OPEN, size_mb=3, size_text="3 MB", entry=None, curated=None, folder=folder,
        update=None, listing=listing, description=listing.description, origin="addon", kicad=record,
        offer=kicad_pcm.Offer(newer, ""),
    )


def test_kicad_way_details_at_their_limits(qtbot, tmp_path):
    """Backstop (D-40): a 60-character name and a 150-character add-on folder wrap or elide; the buttons stay whole."""
    name = "K" * 60
    row = _kicad_way_row(tmp_path, name)
    assert len(row.folder.as_posix()) >= 150

    def rows(root, mf, *, curated=(), updates=None, listings=(), kicad=None):
        return [row]

    missing = Issue(Severity.ERROR, "kicad.not_found", "KiCad's settings were not found.")
    for size in ((760, 520), (900, 640)):
        dialog = make(
            qtbot, tmp_path / f"{size[0]}", size=size, row_statuses=rows, read_index=LIST_READ, kicad_setup=lambda: missing,
        )
        select(dialog, name)
        qtbot.wait(100)
        assert dialog.width() <= 900 and dialog.size() == QSize(*size)
        assert dialog._detail_heading.full_text() == name
        folder = dialog._field_rows["folder"][1]
        assert folder.full_text() == row.folder.as_posix() and "…" in folder.text() and folder.toolTip() == folder.full_text()
        assert dialog.message_area().lines() == ["⚠ A newer version is available (1.0 -> 1.1)."]
        for button in (dialog._update_btn, dialog._remove_btn):
            assert button.isVisibleTo(dialog._details_page), button.text()
            assert button.width() >= button.sizeHint().width(), button.text()
            assert button.mapTo(dialog, button.rect().topRight()).x() <= dialog.width(), button.text()
        no_horizontal_scroll(dialog)
        assert gf.clipped_wrapped_labels(dialog) == []


def test_markup_names_show_as_typed(qtbot, tmp_path):
    name = "R&D <Parts>"
    dialog = make(qtbot, tmp_path, curated=(replace(SPARKFUN, name=name), WURTH))
    select(dialog, name)
    item = dialog._tree.currentItem()
    assert item.text(0) == name and item.toolTip(0) == name
    # a mnemonic would drop the ampersand and markup would swallow the angle brackets in the shown text
    assert dialog._detail_heading.text() == name
    assert dialog._detail_heading.textFormat() == Qt.TextFormat.PlainText


# -- the toolbar and the strips --------------------------------------------------------------------


def test_search_shrinks_first(qtbot, tmp_path):
    dialog = make(qtbot, tmp_path, size=(760, 520))
    for button in (dialog._check_btn, dialog._add_url_btn):
        assert button.width() >= button.sizeHint().width()
    # squeeze the toolbar row: the search field gives way, the two buttons keep their full text
    full_search = dialog._search.width()
    buttons = dialog._check_btn.sizeHint().width() + dialog._add_url_btn.sizeHint().width()
    dialog._toolbar.setFixedWidth(buttons + 2 * 8 + dialog._search.minimumWidth() + 40)
    dialog._toolbar.layout().activate()
    qtbot.wait(30)
    assert dialog._search.width() < full_search
    for button in (dialog._check_btn, dialog._add_url_btn):
        metrics = button.fontMetrics()
        assert button.width() >= button.sizeHint().width()
        assert button.width() >= metrics.horizontalAdvance(button.text())
    assert dialog._search.width() >= dialog._search.minimumWidth()


def test_all_strips_at_minimum_height(qtbot, tmp_path):
    reason = "The library list is damaged. " * 10
    issue = Issue(Severity.ERROR, "catalog.unreadable", reason.strip())
    refusal, _ = gitnet.version_issues((2, 30, 0))
    dialog = make(
        qtbot,
        tmp_path,
        size=(760, 520),
        load_manifest=lambda root: issue,
        net_status=lambda root: NetStatus(None, (2, 30, 0), refusal, None),
        read_index=LIST_READ,  # the list of KiCad's add-ons is read: its line is hidden (the next test shows it)
    )
    qtbot.waitUntil(lambda: dialog._index_state == "ok", timeout=10000)
    assert dialog._index_line.isHidden()
    assert not dialog._record_strip.isHidden() and not dialog._git_too_old_strip.isHidden()
    assert dialog.size() == QSize(760, 520)
    assert dialog._list_stack.height() >= cd.LIST_MINIMUM_HEIGHT
    assert dialog._toolbar.isVisible() and inside(dialog._toolbar, dialog)
    assert inside(dialog._close_btn, dialog)
    assert gf.overlapping_children(dialog) == []
    assert cut_labels(dialog, header_extra(dialog)) == []  # exact when the header is one line
    # with the amber strip instead of the refusal the same holds
    _, warning = gitnet.version_issues((2, 40, 0))
    other = make(
        qtbot,
        tmp_path / "amber",
        size=(760, 520),
        load_manifest=lambda root: issue,
        net_status=lambda root: NetStatus(object(), (2, 40, 0), None, warning),
        read_index=LIST_READ,
    )
    assert not other._git_old_strip.isHidden()
    assert other._list_stack.height() >= cd.LIST_MINIMUM_HEIGHT and inside(other._toolbar, other)


def test_all_strips_and_the_reading_line_at_minimum_height(qtbot, tmp_path):
    """The line under the strips ('Reading KiCad's add-on list...') takes room too: the list keeps 120 px, the toolbar stays."""
    gate = threading.Event()
    reason = "The library list is damaged. " * 10
    issue = Issue(Severity.ERROR, "catalog.unreadable", reason.strip())
    refusal, _ = gitnet.version_issues((2, 30, 0))
    try:
        dialog = make(
            qtbot,
            tmp_path,
            size=(760, 520),
            load_manifest=lambda root: issue,
            net_status=lambda root: NetStatus(None, (2, 30, 0), refusal, None),
            read_index=lambda: (gate.wait(10), None)[1],
        )
        assert dialog._index_state == "reading" and not dialog._index_line.isHidden()
        assert dialog._index_line.text() == "Reading KiCad's add-on list..."
        assert not dialog._record_strip.isHidden() and not dialog._git_too_old_strip.isHidden()
        assert dialog.size() == QSize(760, 520)
        assert dialog._list_stack.height() >= cd.LIST_MINIMUM_HEIGHT
        assert dialog._toolbar.isVisible() and inside(dialog._toolbar, dialog)
        assert inside(dialog._close_btn, dialog)
        assert gf.overlapping_children(dialog) == []
        # with the line added the two long strips may be cut at 760 x 520: the list and the toolbar are what must stay
    finally:
        gate.set()


# -- Rule A and Rule B on every page of the detail pane (owner layout 2026-11-30) ---------------------------

LONG_REASON = (
    "Only web addresses that start with https://github.com/ can be added, and this one points somewhere else "
    "entirely, so nothing was checked and nothing was downloaded."
)
CLASHES = (
    validate.Collision("Device", "Symbol", "a KiCad library"),
    validate.Collision("Atomic_R", "Footprint", "your Atomic_ libraries"),
    validate.Collision("Other", "Symbol", "SparkFun"),
)


def git_source(spdx="MIT", *, known=True):
    return ops.AddSource("Acme", "Acme", "https://github.com/acme/parts.git", "main", {"ACME_3D": "models"}, spdx, licence_known=known)


def git_plan(root, src=None, **kw):
    src = src or git_source()
    cls = licences.licence_class(src.licence_spdx, proprietary=src.proprietary, known=src.licence_known)
    base = dict(refusals=(), kicad_open=(), gitignore="append", reinstall=False, acknowledged_on="", acknowledged=False)
    base.update(kw)
    return ops.AddPlan(src, src.name, root / "ThirdParty" / src.id, cls, True, 68, 400, 500, 100000, **base)


def git_staged(plan, *, collisions=(), licence_text=None):
    report = validate.StagingReport(("Acme_A", "Acme_B"), ("Acme_F",), tuple(collisions), {}, 0, licence_text, ())
    return ops.Staged(plan.source, plan.folder, SHA, report, (), plan, {"ACME_3D": "models"})


def git_update_plan(root, **kw):
    base = dict(
        entry=entry("Acme", "https://github.com/acme/parts.git"), name="Acme", folder=root / "ThirdParty" / "Acme",
        old=SHA, new="b" * 40, files_changed=12, added=tuple(f"Acme_New{n}" for n in range(5)), removed=("Acme_Old",),
        dirty=(), current=False, kicad_open=("kicad.exe",), refusal=None,
    )
    base.update(kw)
    return ops.UpdatePlan(**base)


def git_remove_plan(root, **kw):
    names = tuple(f"Acme_{n}" for n in range(9))
    base = dict(
        id="Acme", name="Acme", folder=root / "ThirdParty" / "Acme", exists=True, size_bytes=68_000_000, nicknames=names,
        vars=("ACME_3D",), listed=True, kicad_open=("kicad.exe",), symbol_nicknames=names, footprint_nicknames=names[:4],
    )
    base.update(kw)
    return ops.RemovePlan(**base)


def bar_in_view(dialog, size, what):
    """Rule B: every visible button of the shown page's bar is whole, inside the window and outside any scroll; the
    message area (when it shows something) is visible and unclipped; the window kept its size."""
    page = dialog._pages.currentWidget()
    bar = dialog._page_bar(page)
    assert bar is not None and bar.isVisible(), what
    buttons = [b for b in bar.findChildren(QPushButton) if b.isVisible()]
    assert buttons, what
    for button in buttons:
        whole_in_bar(dialog, button)
    area = dialog.message_area()
    if not area.is_empty():
        assert area.isVisible() and inside(area, dialog) and scroll_ancestor(area) is None, what
        assert area.visibleRegion().boundingRect().size() == area.size(), f"{what}: the message area is clipped"
    assert gf.clipped_wrapped_labels(bar) == [], what
    assert dialog.size() == QSize(*size), what


def enter(qtbot, dialog, kind):
    dialog._enter_page(kind)
    qtbot.wait(60)


@pytest.mark.parametrize("size", BAR_SIZES)
def test_every_page_keeps_its_bottom_bar_in_view(qtbot, tmp_path, size):
    dialog = make(qtbot, tmp_path, size=size)
    root = dialog._root
    select(dialog, "SparkFun")
    cases = []

    def url_refused():
        url = dialog._url_page
        url.reset()
        url.field().setText("https://example.com/" + "x" * 80)
        url.show_refusals([LONG_REASON])

    cases.append(("url", "the address page with a refusal", url_refused))
    # the git licence page with the KiCad-open line, and refused
    cases.append(("licence", "the licence page with KiCad open", lambda: dialog._licence_page.show_plan(
        git_plan(root, git_source("CC-BY-SA-4.0"), kicad_open=("kicad.exe", "pcbnew.exe")))))
    refusals = (Issue(Severity.ERROR, "catalog.no_space", "There is not enough free space on D: for Acme. " * 3),)
    cases.append(("licence", "the refused licence page", lambda: dialog._licence_page.show_plan(git_plan(root, refusals=refusals))))
    # the git Add preview with a clash list and the licence box, then its refusal mode with Try Again
    plan = git_plan(root, git_source(None, known=True), kicad_open=("kicad.exe",))
    cases.append(("preview", "the Add preview", lambda: dialog._preview_page.show_staged(
        git_staged(plan, collisions=CLASHES, licence_text="Permission is granted.\n" * 30), plan, root_is_repo=True)))
    offline = Issue(Severity.ERROR, "git.clone_failed", "The download failed: GitHub could not be reached. " * 2)
    cases.append(("preview", "the refused download", lambda: dialog._preview_page.show_refusal(offline, can_retry=True, heading="Add Acme")))
    # the git update preview, already current, changed files, and the Remove page and its refusal
    cases.append(("update", "the update preview", lambda: dialog._update_page.show_plan(git_update_plan(root))))
    cases.append(("update", "already up to date", lambda: dialog._update_page.show_current("Acme")))
    dirty = Issue(Severity.ERROR, "catalog.dirty", "Files changed inside Acme's folder, so it cannot be updated. " * 2)
    files = tuple(f"symbols/Acme_{n}.kicad_sym" for n in range(12))
    cases.append(("update", "changed files", lambda: dialog._update_page.show_dirty(git_update_plan(root, dirty=files, refusal=dirty))))
    cases.append(("remove", "the Remove page", lambda: dialog._remove_page.show_plan(git_remove_plan(root))))
    failed = Issue(Severity.ERROR, "catalog.remove_failed", "Could not delete the folder: a file is in use. The entry was kept. " * 2)
    cases.append(("remove", "a failed Remove", lambda: dialog._remove_page.show_refusal(failed)))

    for kind, what, fill in cases:
        fill()
        enter(qtbot, dialog, kind)
        assert not dialog.message_area().is_empty(), what
        bar_in_view(dialog, size, what)
        dialog._leave_pages()

    # the empty page with the result of a row that left the list
    dialog._tree.clearSelection()
    dialog.show_result([("Removed Stray. Press Generate Tables to drop its libraries from your KiCad library tables.", "success")],
                       generate=True, manifest_note=False)
    qtbot.wait(60)
    assert dialog._pages.currentWidget() is dialog._empty_page
    bar_in_view(dialog, size, "the empty page with a result")
    # the Details page with a busy line set through its message area
    select(dialog, "SparkFun")
    dialog.message_area().set_busy("Refreshing the KiCad add-ons list in the main window...")
    qtbot.wait(60)
    assert dialog.message_area().busy_text() and dialog.message_area().busy_bar().isVisible()
    bar_in_view(dialog, size, "the Details page with a busy line")

    # the KiCad-way pages: the licence page with a share-alike tick, refused while KiCad runs, the package preview
    # with a clash list and a notice, the update preview and the Remove page
    world = tk.World(tmp_path / "kicad", license="CC-BY-SA-4.0")
    kicad = tk.build(qtbot, tmp_path / "kicad", world, stock_sym=lambda fp_dir=None: frozenset({"PCM_Demo"}))
    kicad.resize(*size)
    qtbot.wait(60)
    licence = tk.open_licence(qtbot, kicad)
    assert licence.tick() is not None
    qtbot.wait(60)
    bar_in_view(kicad, size, "the KiCad-way licence page")
    package = tk.to_package(qtbot, kicad)
    assert package.clash_list() is not None
    package.show_notice("KiCad is open. Close KiCad, then try again: it keeps its own list of installed add-ons and would undo this change.")
    qtbot.wait(60)
    bar_in_view(kicad, size, "the package preview")
    package.back_button().click()
    qtbot.waitUntil(lambda: bool(kicad._page_kind is None and tk.idle(kicad)), timeout=10000)
    world.answers = [["kicad"]]
    licence = tk.open_licence(qtbot, kicad)
    qtbot.wait(60)
    assert licence.primary_button().isHidden()
    bar_in_view(kicad, size, "the KiCad-way licence page refused")

    update = tk.update_world(tmp_path / "update")
    window = tk.build(qtbot, tmp_path / "update", update, read_index=tk.index_of(update))
    window.resize(*size)
    qtbot.waitUntil(lambda: tk.by_name(window)[tk.NAME].text(1) == "⚠ Update available", timeout=10000)
    tk.start_update(qtbot, window)
    qtbot.wait(60)
    bar_in_view(window, size, "the KiCad-way update preview")
    window._update_page.back_button().click()
    qtbot.waitUntil(lambda: bool(window._page_kind is None and tk.idle(window)), timeout=10000)
    tk.open_remove(qtbot, window)
    qtbot.wait(60)
    bar_in_view(window, size, "the KiCad-way Remove page")


def grid_of(label):
    """The QGridLayout that holds label (its parent widget's own layout or one nested in it), or None."""
    parent = label.parentWidget()
    if parent is None:
        return None
    grids = [parent.layout()] if isinstance(parent.layout(), QGridLayout) else []
    grids += parent.findChildren(QGridLayout)
    return next((grid for grid in grids if grid.indexOf(label) >= 0), None)


def grid_rows(page, titles):
    """The one QGridLayout holding the row labels titled titles, and its rows with a visible widget, as (top, bottom)."""
    labels = []
    for title in titles:
        found = [label for label in page.findChildren(QLabel) if label.text() == title and label.isVisibleTo(page) and grid_of(label)]
        assert found, f"{title} is not a row of a grid"
        labels.append(found[0])
    grids = {id(grid_of(label)) for label in labels}
    assert len(grids) == 1, f"{titles} are not one grid"
    grid = grid_of(labels[0])
    assert grid.verticalSpacing() == cp.ROW_SPACING
    rows = []
    for row in range(grid.rowCount()):
        widgets = []
        for column in range(grid.columnCount()):
            item = grid.itemAtPosition(row, column)
            if item is not None and item.widget() is not None and item.widget().isVisibleTo(page):
                widgets.append(item.widget())
        if widgets:
            rows.append((min(w.geometry().top() for w in widgets), max(w.geometry().top() + w.height() for w in widgets)))
    return rows


def compact(page, titles, what):
    rows = grid_rows(page, titles)
    assert len(rows) >= len(titles), what
    for (_top, bottom), (top, _bottom) in zip(rows, rows[1:]):
        assert top - bottom <= cp.ROW_SPACING + 1, f"{what}: {top - bottom} px between two rows"


def test_data_rows_are_one_compact_grid(qtbot, tmp_path):
    dialog = make(qtbot, tmp_path, size=(900, 580))
    root = dialog._root
    select(dialog, "SparkFun")
    qtbot.wait(60)
    compact(dialog._details_page, [title for _key, title in cd.FIELDS], "the Details page")

    page = dialog._licence_page
    plan = git_plan(root, git_source("CC-BY-SA-4.0"), reinstall=True, acknowledged=True, acknowledged_on="2026-11-20")
    page.show_plan(plan, reinstall=True, acknowledged_on="2026-11-20")
    enter(qtbot, dialog, "licence")
    compact(page, [cp.REPOSITORY_LABEL, cp.BRANCH_LABEL, cp.LICENCE_LABEL, cp.SIZE_LABEL, cp.INSTALLED_IN_LABEL], "the git licence page")
    assert page._body.spacing() == cp.SECTION_SPACING
    dialog._leave_pages()
    dialog._update_page.show_plan(git_update_plan(root))
    enter(qtbot, dialog, "update")
    compact(dialog._update_page, [cp.VERSION_LABEL, cp.FILES_LABEL], "the git update preview")
    assert dialog._update_page._body.spacing() == cp.SECTION_SPACING
    dialog._leave_pages()

    world = tk.World(tmp_path / "kicad")
    kicad = tk.build(qtbot, tmp_path / "kicad", world)
    kicad.resize(900, 580)
    licence = tk.open_licence(qtbot, kicad)
    qtbot.wait(60)
    compact(licence, [cp.REPOSITORY_LABEL, cp.LICENCE_LABEL, cp.VERSION_LABEL, cp.SIZE_LABEL, cp.INSTALLED_IN_LABEL],
            "the KiCad-way licence page")
    package = tk.to_package(qtbot, kicad)
    qtbot.wait(60)
    compact(package, [cp.NAMES_HEADING, cp.SAME_NAMES_LABEL, cp.LEFT_OUT_LABEL], "the package preview")

    update = tk.update_world(tmp_path / "update")
    window = tk.build(qtbot, tmp_path / "update", update, read_index=tk.index_of(update))
    window.resize(900, 580)
    qtbot.waitUntil(lambda: tk.by_name(window)[tk.NAME].text(1) == "⚠ Update available", timeout=10000)
    preview = tk.start_update(qtbot, window)
    qtbot.wait(60)
    compact(preview, [cp.VERSION_LABEL, cp.LEFT_OUT_LABEL], "the KiCad-way update preview")
