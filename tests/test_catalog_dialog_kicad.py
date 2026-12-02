"""The catalog window adds a library of KiCad's add-on list the KiCad way (Phase 17 plan 34; CAT-01, CAT-02, CAT-08, CAT-09, CAT-10, D-38, D-39, D-43, D-46, D-47).

Every test builds the window on a tmp KiCad settings folder (pcmfixtures.make_kicad_config) whose add-on folder is a
tmp folder, with the real pcm_ops functions, a fetch that copies a package zip built in the test and a stand-in for
the check whether KiCad runs. No git, no network, no window on the desktop, and KiCad's real folders are never read.
"""

import json
import threading
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pcmfixtures
import pytest
from catalogfixtures import make_third_party
from collectionfixtures import make_collection
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QMessageBox

from kicad_lib_manager.catalog import addons, kicad_pcm, manifest, pcm_ops
from kicad_lib_manager.catalog import curated as curated_list
from kicad_lib_manager.catalog.manifest import CatalogEntry, Manifest
from kicad_lib_manager.catalog.ops import NetStatus
from kicad_lib_manager.models import FootprintLibrary, Issue, ScanResult, Severity
from kicad_lib_manager.widgets import catalog_dialog as cd
from kicad_lib_manager.widgets import catalog_pages as cp
from kicad_lib_manager.widgets import theme

IDENTIFIER = "com.github.acme.demo-lib"
FOLDER_ID = "com_github_acme_demo-lib"
NAME = "Demo Library"
NOW = datetime(2026, 11, 30, 12, 0, 0)
GIT_MISSING = NetStatus(None, None, Issue(Severity.ERROR, "git.not_found", "Git was not found."), None)


class World:
    """A KiCad settings folder, its add-on folder, one package of KiCad's list and the zip its version points at."""

    def __init__(self, tmp_path: Path, *, version="1.0", status="stable", license="CC-BY-4.0", files=None, pcm=None,
                 installed=None, name=NAME, **package_kw):
        self.tmp = tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.base = tmp_path / "kicad"
        self.third = tmp_path / "addons"
        self.zip = tmp_path / "demo.zip"
        self.files = files
        sha, size, install = pcmfixtures.make_pcm_zip(self.zip, IDENTIFIER, files)
        self.package = pcmfixtures.make_package(
            IDENTIFIER, name=name, sha256=sha, size=size, install_size=install, version=version, status=status,
            license=license, **package_kw,
        )
        self.config = pcmfixtures.make_kicad_config(self.base, pcm=pcm, installed=installed, third_party=self.third)
        listings = addons.parse_packages(json.dumps({"packages": [self.package]}).encode("utf-8"))
        assert not isinstance(listings, Issue) and len(listings) == 1
        self.listing = listings[0]
        self.fetch = pcmfixtures.fake_fetch(self.zip)
        self.answers: list = [[]]  # what kicad_running_strict answers, one per call; the last one repeats
        self.strict_calls = 0
        self.stage_calls: list[dict] = []
        self.loose_calls = 0

    def strict(self):
        self.strict_calls += 1
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    def loose(self):
        self.loose_calls += 1
        return []

    def stage(self, plan, **kw):
        self.stage_calls.append(kw)
        return pcm_ops.stage_install(plan, **kw)

    def record(self) -> dict:
        path = self.config / kicad_pcm.INSTALLED_FILE
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"packages": []}

    def staging(self) -> list[Path]:
        folder = self.third / kicad_pcm.STAGING_FOLDER
        return sorted(folder.iterdir()) if folder.is_dir() else []


def services(world: World, **overrides):
    base = dict(
        curated=(),
        net_status=lambda root: GIT_MISSING,  # the KiCad way needs no Git
        clean_staging=lambda root: [],
        current_path_vars=lambda **kw: {},
        size_on_disk=lambda folder: 1_000_000,
        free_space=pcmfixtures.free_space(10**13),
        stock_fp=lambda fp_dir=None: frozenset(),
        stock_sym=lambda fp_dir=None: frozenset(),
        read_index=lambda: addons.IndexRead((world.listing,), None, False, ""),
        kicad_setup=lambda: kicad_pcm.locate(config_base=world.base),
        kicad_running=world.loose,
        kicad_running_strict=world.strict,
        pcm_fetch=world.fetch,
        pcm_stage_install=world.stage,
    )
    base.update(overrides)
    return replace(cd.CatalogServices(), **base)


def build(qtbot, tmp_path, world: World, **overrides):
    root = make_collection(tmp_path / "col")
    dialog = cd.CatalogDialog(root, services=services(world, **overrides), show_guide=lambda topic: None, clock=lambda: NOW)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(
        lambda: bool(dialog._index_state != "reading" and dialog._kicad_view is not None and dialog._kicad_view.offers),
        timeout=10000,
    )
    return dialog


def record(dialog):
    logs, outcomes = [], []
    dialog.log_line.connect(lambda text, level: logs.append((level, text)))
    dialog.job_finished.connect(outcomes.append)
    return logs, outcomes


def by_name(dialog):
    tree = dialog._tree
    return {tree.topLevelItem(i).text(0): tree.topLevelItem(i) for i in range(tree.topLevelItemCount())}


def select(dialog, name=NAME):
    item = by_name(dialog)[name]
    dialog._tree.setCurrentItem(item)
    item.setSelected(True)
    return item


def texts(widget):
    return [label.text() for label in widget.findChildren(QLabel)]


def elided(widget):
    return [label.full_text() for label in widget.findChildren(cd.ElidedLabel)]


def idle(dialog):
    return not dialog.is_job_running()


def open_licence(qtbot, dialog, name=NAME):
    select(dialog, name)
    row = dialog.current_row()
    button = dialog._reinstall_btn if row.state is cd.State.FOLDER_MISSING else dialog._add_btn
    assert button.isVisibleTo(dialog._details_page) and button.isEnabled(), button.toolTip()
    button.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "licence" and idle(dialog)), timeout=10000)
    return dialog._licence_page


def to_package(qtbot, dialog, name=NAME):
    page = open_licence(qtbot, dialog, name)
    if page.tick() is not None:
        page.tick().setChecked(True)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "package" and idle(dialog)), timeout=10000)
    return dialog._package_page


def result_lines(dialog):
    return dialog.message_area().lines()


# -- The tracer (D-38) -------------------------------------------------------------------------------


def test_tracer_add_the_kicad_way(qtbot, tmp_path):
    world = World(tmp_path)
    dialog = build(qtbot, tmp_path, world)
    logs, outcomes = record(dialog)
    assert dialog._net_status is not None and dialog._net_status.net is None  # Git is missing, and that does not matter
    item = by_name(dialog)[NAME]
    assert [item.text(1), item.text(2)] == ["Not installed", "CC BY 4.0"]

    licence = open_licence(qtbot, dialog)
    assert licence.heading_text() == "Add Demo Library"
    shown = texts(licence)
    assert cp.LICENCE_BODY in shown and "1.0" in shown and "CC BY 4.0" in shown and cp.KICAD_FOLDER_NOTE in shown
    assert world.third.as_posix() in elided(licence)
    assert licence.primary_button().text() == cp.download_text(1) == "Download and Check (about 1 MB)"
    assert licence.primary_button().isEnabled()
    assert world.fetch.calls == []  # nothing is downloaded before Download and Check

    licence.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "package" and idle(dialog)), timeout=10000)
    assert len(world.fetch.calls) == 1
    package = dialog._package_page
    assert package.heading_text() == "Add Demo Library"
    rows = package.what_rows()
    assert (f"{world.third.as_posix()}/symbols/{FOLDER_ID}/", "1 symbol library") in rows
    assert (f"{world.third.as_posix()}/footprints/{FOLDER_ID}/", "1 footprint library") in rows
    assert (f"{world.third.as_posix()}/3dmodels/{FOLDER_ID}/", cp.FOLDER_MODELS_TEXT) in rows
    assert (f"{world.third.as_posix()}/resources/{FOLDER_ID}/", cp.WHAT_ICON_TEXT) in rows
    assert ((world.config / kicad_pcm.INSTALLED_FILE).as_posix(), cp.WHAT_RECORD_TEXT) in rows
    assert grid_value(package, cp.NAMES_HEADING) == ["PCM_Demo"]
    assert grid_value(package, cp.SAME_NAMES_LABEL) == ["✓ None"] and package.clash_list() is None
    assert package.message_area().lines() == ["✓ " + cp.PACKAGE_READY_TEXT]
    assert package.primary_button().text() == "Add Library" and package.back_button().text() == "Discard Download"
    assert not (world.third / "symbols" / FOLDER_ID).exists() and world.record() == {"packages": []}  # preview first

    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    assert dialog.selected_id() == IDENTIFIER
    success = [text for level, text in logs if level == "success"]
    assert len(success) == 1 and success[0].startswith("Added Demo Library 1.0 to KiCad's add-on folder.")
    assert [level for level, _ in logs] == ["success"]
    assert result_lines(dialog) == ["✓ " + success[0]]
    assert not dialog._result_generate_btn.isVisibleTo(dialog) and dialog.message_area().note_text() == ""
    outcome = outcomes[-1]
    assert (outcome.kind, outcome.id, outcome.name, outcome.ok, outcome.where) == ("add", IDENTIFIER, NAME, True, "kicad")
    assert (world.third / "symbols" / FOLDER_ID / "Demo.kicad_sym").is_file()
    assert (world.third / "footprints" / FOLDER_ID / "Demo.pretty" / "R_0603.kicad_mod").is_file()
    assert [entry["package"]["identifier"] for entry in world.record()["packages"]] == [IDENTIFIER]
    assert world.loose_calls == 0 and world.strict_calls >= 2  # the plan and Add Library ask the strict check
    assert not (world.third / kicad_pcm.STAGING_FOLDER).exists()  # no empty staging folder is left (finding 8)


def test_counts_take_the_number_form():
    assert cp.kind_count(1, "symbol") == "1 symbol library"
    assert cp.kind_count(1, "footprint") == "1 footprint library"
    assert cp.kind_count(2, "symbol") == "2 symbol libraries"
    assert cp.kind_count(0, "footprint") == "0 footprint libraries"


# -- An old clone of a library of KiCad's list (plan 17-35; D-44) -------------------------------------------

ADDON_FIXTURE = Path(__file__).parent / "fixtures" / "addons" / "packages.json"
ADDON_LISTINGS = {item.identifier: item for item in addons.parse_packages(ADDON_FIXTURE.read_bytes())}
FOUR_MS = ADDON_LISTINGS["com.github.4ms.4ms-kicad-lib"]
NET_OK = NetStatus(object(), (2, 50, 0), None, None)
CLONE_ID = "4ms-4ms-kicad-lib"
NET_URL = NetStatus(SimpleNamespace(allow_file=False), (2, 50, 0), None, None)  # the real address check reads allow_file


def build_clone(qtbot, tmp_path):
    """A collection whose catalog.json lists an old ThirdParty clone of 4ms (an earlier build's D-33 Add), and KiCad's list."""
    world = World(tmp_path)
    root = make_collection(tmp_path / "col")
    make_third_party(root, CLONE_ID, {"4ms.kicad_sym": "(kicad_symbol_lib)"})
    clone = CatalogEntry(
        id=CLONE_ID, url="https://github.com/4ms/4ms-kicad-lib.git", branch="main", commit="a" * 40,
        licence_spdx="Unlicense", added_on="2026-11-20", name=FOUR_MS.name,
    )
    assert manifest.save(root, Manifest((clone,))) is None
    found = services(world, net_status=lambda root: NET_OK, read_index=lambda: addons.IndexRead((FOUR_MS,), None, False, ""))
    dialog = cd.CatalogDialog(root, services=found, show_guide=lambda topic: None, clock=lambda: NOW)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(
        lambda: bool(
            dialog._index_state == "ok" and dialog._net_status is not None and dialog._kicad_view is not None
            and dialog._kicad_view.offers
        ),
        timeout=10000,
    )
    return dialog, root


def rows_by_id(dialog):
    tree = dialog._tree
    return {tree.topLevelItem(i).data(0, cd._ROW_ID): tree.topLevelItem(i) for i in range(tree.topLevelItemCount())}


def test_tracer_second_copy(qtbot, tmp_path):
    dialog, root = build_clone(qtbot, tmp_path)
    logs, outcomes = record(dialog)
    rows = rows_by_id(dialog)
    assert rows[CLONE_ID].text(1) == "⚠ Problem: second copy"
    assert rows[FOUR_MS.identifier].text(1) == "Not installed"  # the row of KiCad's list stays beside it

    dialog._tree.setCurrentItem(rows[CLONE_ID])
    rows[CLONE_ID].setSelected(True)
    assert dialog.selected_id() == CLONE_ID
    assert strip_text(dialog) == "⚠ " + cd.SECOND_COPY_STRIP.format(name=FOUR_MS.name)
    assert dialog.message_area().isVisibleTo(dialog._details_page)
    page = dialog._details_page
    shown = [b.text() for b in (dialog._add_btn, dialog._reinstall_btn, dialog._update_btn, dialog._remove_btn, dialog._vars_btn)
             if b.isVisibleTo(page)]
    assert shown == ["Remove This Library"] and dialog._remove_btn.isEnabled(), dialog._remove_btn.toolTip()

    folder = root / "ThirdParty" / CLONE_ID
    dialog._remove_btn.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "remove" and idle(dialog)), timeout=10000)
    assert dialog._remove_page.heading_text() == f"Remove {FOUR_MS.name}?"
    assert folder.is_dir()  # nothing is deleted before the confirmation, and nothing is moved (D-44)
    dialog._remove_page.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)

    assert not folder.exists() and manifest.load(root).find(CLONE_ID) is None
    assert outcomes[-1].ok and (outcomes[-1].kind, outcomes[-1].id, outcomes[-1].where) == ("remove", CLONE_ID, "collection")
    rows = rows_by_id(dialog)
    assert CLONE_ID not in rows  # the clone's row leaves the list
    assert rows[FOUR_MS.identifier].text(1) == "Not installed"
    assert not (dialog._kicad_view.setup.third_party / "symbols").exists()  # nothing went into KiCad's add-on folder


def test_url_page_points_at_the_row(qtbot, tmp_path):
    """D-44: Add by URL of a repository on KiCad's list shows the pointer as its ✖ row; GitHub is never asked."""
    asked = []
    world = World(tmp_path)
    dialog = build(
        qtbot, tmp_path, world, net_status=lambda root: NET_URL, repo_info=lambda owner, repo: asked.append((owner, repo)),
        read_index=lambda: addons.IndexRead((FOUR_MS,), None, False, ""),
    )
    logs, outcomes = record(dialog)
    assert dialog._add_url_btn.isEnabled(), dialog._add_url_btn.toolTip()
    dialog._add_url_btn.click()
    page = dialog._url_page
    page.field().setText("https://github.com/4ms/4ms-kicad-lib")
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(page.refusal_texts() and idle(dialog)), timeout=10000)
    assert page.refusal_texts() == [
        "✖ This library is on KiCad's add-on list, so it is installed the way KiCad installs it. "
        "Select 4ms Kicad Libraries in the list to add it."
    ]
    assert dialog._page_kind == "url" and page.field().isEnabled() and page.field().text() == "https://github.com/4ms/4ms-kicad-lib"
    assert asked == [] and world.fetch.calls == []

    # once KiCad's record holds it, the line says it is installed and points to its row (finding 10c)
    saved = pcmfixtures.make_package(FOUR_MS.identifier, name=FOUR_MS.name, version="1.0", sha256="0" * 64)
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(
        json.dumps({"packages": [pcmfixtures.installed_entry(saved, "1.0")]}), encoding="utf-8",
    )
    dialog._start_view_read()
    qtbot.waitUntil(lambda: FOUR_MS.identifier in dialog._kicad_view.installed, timeout=10000)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and page.refusal_texts() and "already installed" in page.refusal_texts()[0]), timeout=10000)
    assert page.refusal_texts() == [
        "✖ 4ms Kicad Libraries is already installed from KiCad's add-on list. Select it in the list to see it."
    ]


# -- The Details page and buttons of KiCad-way rows (plan 17-35; D-39, D-40) ----------------------------------

ADDED_ON = int(datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc).timestamp())
OTHER_ID = "com.github.acme.many"
OTHER_NAME = "Many Library"


def value(dialog, key):
    widget = dialog._field_rows[key][1]
    if isinstance(widget, cd.ElidedLabel):
        return widget.full_text()
    if isinstance(widget, QLabel):
        return widget.text()
    return " ".join(label.text() for label in widget.findChildren(QLabel))


def field_shown(dialog, key):
    return dialog._field_rows[key][0].isVisibleTo(dialog._details_page)


def buttons(dialog):
    page = dialog._details_page
    found = (dialog._add_btn, dialog._reinstall_btn, dialog._update_btn, dialog._remove_btn, dialog._vars_btn)
    return [button.text() for button in found if button.isVisibleTo(page)]


def strip_text(dialog):
    """The Details message area's lines as one text ('' when it shows none)."""
    return "\n".join(dialog.message_area().lines())


def installed_world(tmp_path, *, listed="1.0", installed="1.0", pinned=False, repository=None, extra=()):
    """A world whose KiCad record holds the demo package at installed, its folders in place; the list offers listed."""
    world = World(tmp_path, version=listed)
    record = pcmfixtures.make_package(IDENTIFIER, name=NAME, version=installed, sha256="0" * 64)
    kw = {"pinned": pinned, "timestamp": ADDED_ON}
    if repository is not None:
        kw.update(repository_id="0123456789abcdef", repository_name=repository)
    entries = [pcmfixtures.installed_entry(record, installed, **kw)]
    pcmfixtures.place_folders(world.third, IDENTIFIER, pcmfixtures.library_files(IDENTIFIER))
    for identifier, symbols, footprints in extra:
        package = pcmfixtures.make_package(identifier, name=OTHER_NAME, version="2.0", sha256="0" * 64)
        entries.append(pcmfixtures.installed_entry(package, "2.0", timestamp=ADDED_ON))
        pcmfixtures.place_folders(world.third, identifier, pcmfixtures.library_files(identifier, symbols, footprints))
        world.extra_packages = [*getattr(world, "extra_packages", []), package]
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(json.dumps({"packages": entries}), encoding="utf-8")
    return world


def index_of(world, *, copy_date=""):
    packages = [world.package, *getattr(world, "extra_packages", [])]
    listings = addons.parse_packages(json.dumps({"packages": packages}).encode("utf-8"))
    issue = Issue(Severity.ERROR, "addons.unreadable", addons.OFFLINE_TEXT) if copy_date else None
    return lambda: addons.IndexRead(tuple(listings), issue, bool(copy_date), copy_date)


def test_details_of_an_installed_kicad_way_library(qtbot, tmp_path):
    world = installed_world(tmp_path, extra=((OTHER_ID, ("Alpha", "Beta"), ("F1", "F2", "F3")),))
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world))
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    item = select(dialog)
    assert value(dialog, "listed") == "KiCad's add-on list (reviewed by the KiCad team)"
    assert value(dialog, "size") == "about 1 MB" and item.text(3) == "1 MB" and item.text(3) != "Calculating..."
    assert dialog._size_queue == [] and dialog._size_running is None  # KiCad's install size: nothing is measured
    assert value(dialog, "libraries") == "1 symbol library, 1 footprint library"
    assert value(dialog, "vars") == cd.KICAD_VARS_TEXT == "None needed: KiCad finds the 3D models of its add-ons itself."
    assert value(dialog, "version") == "1.0 (added 2026-10-21)"
    assert value(dialog, "updates") == cd.KICAD_UPDATES_CURRENT_TEXT == "Up to date with KiCad's add-on list"
    assert value(dialog, "folder") == world.third.as_posix()
    for key in ("listed", "licence", "size", "libraries", "vars", "version", "updates", "folder"):
        assert field_shown(dialog, key), key
    assert buttons(dialog) == ["Update This Library", "Remove This Library"]
    assert not dialog._update_btn.isEnabled() and dialog._update_btn.toolTip() == cd.UPDATE_CURRENT_TIP
    assert dialog._remove_btn.isEnabled()  # Git is missing, and the KiCad way does not need it
    assert strip_text(dialog) == ""
    select(dialog, OTHER_NAME)
    assert value(dialog, "libraries") == "2 symbol libraries, 3 footprint libraries"

    copy = installed_world(tmp_path / "copy")  # the kept copy of KiCad's list is shown offline
    other = build(qtbot, tmp_path / "copy", copy, read_index=index_of(copy, copy_date="2026-11-20"))
    qtbot.waitUntil(lambda: by_name(other)[NAME].text(1) == "✓ Installed", timeout=10000)
    select(other)
    assert value(other, "updates") == "KiCad's add-on list from 2026-11-20: up to date"


def test_update_available_details(qtbot, tmp_path):
    world = installed_world(tmp_path, listed="1.1", installed="1.0")
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world))
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    select(dialog)
    assert strip_text(dialog) == "⚠ A newer version is available (1.0 -> 1.1)."
    assert value(dialog, "updates") == "KiCad's add-on list has version 1.1"
    assert value(dialog, "version") == "1.0 (added 2026-10-21)"
    assert buttons(dialog) == ["Update This Library", "Remove This Library"]
    assert dialog._update_btn.isEnabled() and "background" in dialog._update_btn.styleSheet()  # the primary button
    assert dialog._remove_btn.isEnabled()


def test_pinned_details(qtbot, tmp_path):
    world = installed_world(tmp_path, listed="1.1", installed="1.0", pinned=True)
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world))
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].toolTip(1) == cd.PINNED_TIP, timeout=10000)
    select(dialog)
    assert value(dialog, "updates") == cd.KICAD_PINNED_TEXT == (
        "Pinned in KiCad, so the app does not update it. Unpin it in KiCad's Plugin and Content Manager to update it here."
    )
    assert buttons(dialog) == ["Update This Library", "Remove This Library"]
    assert not dialog._update_btn.isEnabled() and dialog._update_btn.toolTip() == cd.PINNED_TIP
    assert dialog._remove_btn.isEnabled()
    assert strip_text(dialog) == ""


def test_installed_in_kicad_details(qtbot, tmp_path):
    world = installed_world(tmp_path, repository="Acme Add-ons")
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world))
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "Installed in KiCad", timeout=10000)
    select(dialog)
    assert strip_text(dialog) == cd.INSTALLED_IN_KICAD_STRIP.format(repository="Acme Add-ons") == (
        "This library was installed with KiCad's Plugin and Content Manager from Acme Add-ons. "
        "The catalog leaves it to KiCad: update or remove it there."
    )
    assert buttons(dialog) == []
    assert value(dialog, "vars") == cd.KICAD_VARS_TEXT and value(dialog, "libraries") == "1 symbol library, 1 footprint library"
    assert value(dialog, "version") == "1.0 (added 2026-10-21)" and not field_shown(dialog, "updates")


def test_cannot_be_added_yet_details(qtbot, tmp_path):
    world = World(tmp_path)
    bare = pcmfixtures.make_package(IDENTIFIER, name=NAME, versions=[])
    listing = addons.parse_packages(json.dumps({"packages": [bare]}).encode("utf-8"))[0]
    dialog = build(qtbot, tmp_path, world, read_index=lambda: addons.IndexRead((listing,), None, False, ""))
    item = by_name(dialog)[NAME]
    assert item.text(1) == "Cannot be added yet" and item.toolTip(1) == kicad_pcm.NO_VERSION_TEXT
    select(dialog)
    assert strip_text(dialog) == kicad_pcm.NO_VERSION_TEXT and dialog.message_area().isVisibleTo(dialog._details_page)
    assert buttons(dialog) == []
    assert value(dialog, "libraries") == cd.LIBRARIES_UNKNOWN_TEXT and value(dialog, "vars") == cd.KICAD_VARS_TEXT


def test_kicad_settings_not_found(qtbot, tmp_path):
    world = World(tmp_path)
    wurth = curated_list.curated_by_id("WurthElektronik")
    dialog = build(
        qtbot, tmp_path, world, kicad_setup=lambda: kicad_pcm.locate(config_base=tmp_path / "no-kicad"),
        curated=(wurth,), net_status=lambda root: NET_OK,
    )
    reason = "KiCad's settings were not found. Start KiCad once, then reopen the catalog."
    item = by_name(dialog)[NAME]
    assert item.text(1) == "Cannot be added yet" and item.toolTip(1) == reason
    select(dialog)
    assert strip_text(dialog) == reason and buttons(dialog) == []
    select(dialog, wurth.name)
    assert buttons(dialog) == ["Add This Library"] and dialog._add_btn.isEnabled()
    assert dialog._add_url_btn.isEnabled()


# -- Refusals and edges (D-43, CAT-02, CAT-08) ------------------------------------------------------------


def answer(monkeypatch, choice):
    """Replace the question's exec: record the box and press the named button."""
    seen = []

    def fake_exec(self):
        seen.append(self)
        for button in self.buttons():
            if button.text() == choice:
                button.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", fake_exec)
    return seen


def waiting_fetch(world: World, *, done=500, total=1000):
    """A fetch that reports done of total bytes, then waits until released (copies the zip) or cancelled (an Issue)."""
    release, started = threading.Event(), threading.Event()

    def fetch(url, dest, *, sha256, max_bytes, progress=None, cancel=None):
        if progress is not None:
            progress(done, total)
        started.set()
        while not release.is_set():
            if cancel is not None and cancel.is_set():
                return Issue(Severity.ERROR, "catalog.download_stopped", "The download was stopped.")
            time.sleep(0.005)
        return world.fetch(url, dest, sha256=sha256, max_bytes=max_bytes, progress=progress, cancel=cancel)

    return fetch, release, started


def test_kicad_open_refuses_on_the_licence_page(qtbot, tmp_path):
    world = World(tmp_path)
    world.answers = [["kicad", "pcbnew"]]
    dialog = build(qtbot, tmp_path, world)
    licence = open_licence(qtbot, dialog)
    text = (
        "✖ KiCad is open. Close KiCad, then try again: it keeps its own list of installed add-ons and would undo this change."
    )
    assert licence.message_area().lines() == [text]  # no process name (finding 10b)
    assert not licence.primary_button().isVisibleTo(licence) and licence.back_button().isVisibleTo(licence)
    assert licence.back_button().text() == "Back to List"
    assert world.fetch.calls == [] and world.stage_calls == []
    licence.back_button().click()
    assert dialog._page_kind is None and dialog._tree.isEnabled() and dialog.selected_id() == IDENTIFIER


def test_kicad_check_failed_refuses(qtbot, tmp_path):
    world = World(tmp_path)
    world.answers = [None]  # the process list could not be read: counts as KiCad open (D-43, fail closed)
    dialog = build(qtbot, tmp_path, world)
    licence = open_licence(qtbot, dialog)
    assert "✖ " + pcm_ops.KICAD_UNKNOWN_TEXT in texts(licence)
    assert not licence.primary_button().isVisibleTo(licence) and world.fetch.calls == []
    assert world.loose_calls == 0  # the git flows' warn-only check is never asked
    licence.back_button().click()

    world.answers = [[], None]  # the plan sees KiCad closed, Add Library cannot tell
    logs, outcomes = record(dialog)
    package = to_package(qtbot, dialog)
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and logs), timeout=10000)
    assert package.notice_text() == "✖ " + pcm_ops.KICAD_UNKNOWN_TEXT
    assert dialog._page_kind == "package" and dialog.holds_download() and len(world.staging()) == 1
    assert not (world.third / "symbols" / FOLDER_ID).exists() and world.record() == {"packages": []}
    assert logs == [("error", f"Could not add {NAME}: {pcm_ops.KICAD_UNKNOWN_TEXT}")] and outcomes == []


def test_kicad_started_during_the_preview(qtbot, tmp_path):
    world = World(tmp_path)
    world.answers = [[], ["kicad"], []]
    dialog = build(qtbot, tmp_path, world)
    logs, outcomes = record(dialog)
    package = to_package(qtbot, dialog)
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and logs), timeout=10000)
    reason = pcm_ops.KICAD_RUNNING_TEXT.format(names="kicad")
    assert package.notice_text() == "✖ " + reason
    assert dialog._page_kind == "package" and dialog.holds_download()
    assert package.primary_button().isEnabled() and package.back_button().isEnabled()
    assert package.primary_button().text() == "Add Library" and package.back_button().text() == "Discard Download"
    assert logs == [("error", f"Could not add {NAME}: {reason}")] and outcomes == []
    assert world.record() == {"packages": []}
    package.primary_button().click()  # KiCad was closed again
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    assert outcomes[-1].ok and outcomes[-1].where == "kicad"
    assert [entry["package"]["identifier"] for entry in world.record()["packages"]] == [IDENTIFIER]
    assert [level for level, _ in logs] == ["error", "success"] and not dialog.holds_download()


def test_failed_download_offers_try_again(qtbot, tmp_path):
    world = World(tmp_path)
    offline = Issue(Severity.ERROR, "catalog.download_offline", "The download could not reach the server.")
    calls = []

    def fetch(url, dest, **kw):
        calls.append(url)
        return offline if len(calls) == 1 else world.fetch(url, dest, **kw)

    dialog = build(qtbot, tmp_path, world, pcm_fetch=fetch)
    logs, outcomes = record(dialog)
    licence = open_licence(qtbot, dialog)
    licence.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "preview" and idle(dialog)), timeout=10000)
    page = dialog._preview_page
    assert page.is_refusal() and "✖ " + offline.text in texts(page)
    assert "Nothing was added. The downloaded copy was deleted." in texts(page)
    assert page.primary_button().text() == "Try Again" and page.primary_button().isVisibleTo(page)
    assert ("error", f"Could not add {NAME}: {offline.text}") in logs
    assert outcomes[-1].ok is False and outcomes[-1].where == "kicad" and world.staging() == []
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "package" and idle(dialog)), timeout=10000)
    assert len(calls) == 2 and dialog.holds_download()


@pytest.mark.parametrize("code", ["catalog.download_offline", "catalog.download_slow", "catalog.download_http"])
def test_download_failures_can_be_tried_again(code):
    assert code in cd.RETRY_CODES


def test_cancel_adding(qtbot, tmp_path):
    world = World(tmp_path)
    fetch, release, started = waiting_fetch(world)
    dialog = build(qtbot, tmp_path, world, pcm_fetch=fetch)
    logs, outcomes = record(dialog)
    licence = open_licence(qtbot, dialog)
    licence.primary_button().click()
    qtbot.waitUntil(lambda: bool(started.is_set()), timeout=10000)
    qtbot.waitUntil(lambda: dialog._job_label.full_text() == f"Downloading {NAME}... 50%", timeout=10000)
    assert dialog._job_cancel.text() == "Cancel Adding" and dialog._job_cancel.isEnabled()
    assert not licence.primary_button().isEnabled() and not licence.back_button().isEnabled()  # the page waits
    dialog._job_cancel.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog)), timeout=10000)
    assert ("info", f"Stopped adding {NAME}. Nothing was added.") in logs
    assert outcomes[-1].ok is False and outcomes[-1].where == "kicad"
    assert world.staging() == [] and world.record() == {"packages": []}
    assert dialog._pages.currentWidget() is dialog._details_page and dialog.selected_id() == IDENTIFIER


def test_close_rules(qtbot, tmp_path, monkeypatch):
    world = World(tmp_path)
    fetch, release, started = waiting_fetch(world)
    gate = threading.Event()

    def slow_apply(staged, *, running):
        gate.wait(10)
        return pcm_ops.apply_install(staged, running=running)

    dialog = build(qtbot, tmp_path, world, pcm_fetch=fetch, pcm_apply_install=slow_apply)
    logs, outcomes = record(dialog)
    # 1. closing during the download asks; Keep Working keeps it, Stop and Close stops it and deletes it
    open_licence(qtbot, dialog).primary_button().click()
    qtbot.waitUntil(lambda: bool(started.is_set()), timeout=10000)
    seen = answer(monkeypatch, "Keep Working")
    dialog.close()
    assert seen and seen[0].windowTitle() == "Stop the current job?" and dialog.isVisible() and dialog.is_job_running()
    answer(monkeypatch, "Stop and Close")
    dialog.close()
    qtbot.waitUntil(lambda: bool(not dialog.isVisible() and idle(dialog)), timeout=10000)
    assert ("info", f"Stopped adding {NAME}. Nothing was added.") in logs and world.staging() == []

    # 2. closing during Add Library is ignored: the final write cannot be stopped halfway
    release.set()
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(lambda: dialog._kicad_view is not None and bool(dialog._kicad_view.offers), timeout=10000)
    package = to_package(qtbot, dialog)
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog.is_job_running() and dialog._job.phase == "register"), timeout=10000)
    assert dialog._job_label.full_text() == f"Adding {NAME}..." and not dialog._job_cancel.isEnabled()
    assert dialog._job_cancel.toolTip() == cd.REGISTER_CANCEL_TIP
    dialog.close()
    assert dialog.isVisible() and dialog._job_label.full_text() == cd.REGISTER_CLOSE_TEXT
    gate.set()
    qtbot.waitUntil(lambda: bool(idle(dialog) and outcomes and outcomes[-1].ok), timeout=10000)

    # 3. closing with a download waiting on the preview deletes it
    world2 = World(tmp_path / "second")
    other = build(qtbot, tmp_path / "second", world2)
    logs2, _ = record(other)
    to_package(qtbot, other)
    assert len(world2.staging()) == 1
    other.close()
    qtbot.waitUntil(lambda: bool(not other.isVisible()), timeout=10000)
    assert world2.staging() == [] and ("info", f"Discarded the download of {NAME}. Nothing was added.") in logs2


def test_discard_download(qtbot, tmp_path):
    world = World(tmp_path)
    dialog = build(qtbot, tmp_path, world)
    logs, outcomes = record(dialog)
    package = to_package(qtbot, dialog)
    assert len(world.staging()) == 1
    package.back_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog)), timeout=10000)
    assert world.staging() == [] and not dialog.holds_download()
    assert ("info", f"Discarded the download of {NAME}. Nothing was added.") in logs
    assert outcomes[-1].ok is False and world.record() == {"packages": []}


# test_reinstall_kicad_way is replaced by test_record_without_folders (plan 17-39, finding 9: no Reinstall)


def test_names_preview_variants(qtbot, tmp_path):
    # KiCad's setting that adds add-on libraries is off
    world = World(tmp_path / "off", pcm={"lib_auto_add": False})
    dialog = build(qtbot, tmp_path / "off", world)
    package = to_package(qtbot, dialog)
    assert "⚠ " + cp.NAMES_KICAD_OFF_TEXT in texts(package)
    assert grid_value(package, cp.NAMES_HEADING) == ["PCM_Demo"]

    # a name KiCad's lists already use, and a testing version
    world = World(tmp_path / "taken", version="1.2", status="testing")
    (world.config / "sym-lib-table").write_text(
        '(sym_lib_table\n  (version 7)\n'
        '  (lib (name "PCM_Demo")(type "KiCad")(uri "${KICAD10_SYMBOL_DIR}/Other.kicad_sym")(options "")(descr ""))\n)\n',
        encoding="utf-8",
    )
    dialog = build(qtbot, tmp_path / "taken", world)
    licence = open_licence(qtbot, dialog)
    assert "1.2 (testing version)" in texts(licence)
    licence.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "package" and idle(dialog)), timeout=10000)
    package = dialog._package_page
    assert any(text.startswith("Version 1.2 (testing version) · ") for text in texts(package))
    assert grid_value(package, cp.NAMES_HEADING) == ["PCM_Demo"]
    assert "⚠ " + cp.NAMES_TAKEN_TEXT.format(n=1, names="PCM_Demo") in texts(package)

    # two symbol and three footprint libraries: counts in the number's form
    files = pcmfixtures.library_files(IDENTIFIER, symbols=("Alpha", "Beta"), footprints=("F1", "F2", "F3"))
    world = World(tmp_path / "many", files=files)
    dialog = build(qtbot, tmp_path / "many", world)
    package = to_package(qtbot, dialog)
    rows = {text: path for path, text in package.what_rows()}
    assert rows["2 symbol libraries"].endswith(f"/symbols/{FOLDER_ID}/")
    assert rows["3 footprint libraries"].endswith(f"/footprints/{FOLDER_ID}/")


def test_kicad_way_clashes_are_listed(qtbot, tmp_path):
    world = World(tmp_path)
    fp_dirs = []

    def stock_sym(fp_dir=None):
        fp_dirs.append(fp_dir)
        return frozenset({"PCM_Demo"})

    dialog = build(qtbot, tmp_path, world, stock_sym=stock_sym)
    dialog.set_scan(ScanResult(
        symbol_libs=[],
        footprint_libs=[FootprintLibrary("PCM_Demo", "Custom/Footprints/PCM_Demo.pretty", "Custom")],
    ))
    dialog.set_kicad_fp_dir(tmp_path / "kicad-stock" / "footprints")
    logs, outcomes = record(dialog)
    package = to_package(qtbot, dialog)
    clashes = package.clash_list()
    assert clashes is not None and clashes.row_count() == 2
    tree = clashes.tree()
    rows = sorted(tuple(tree.topLevelItem(i).text(c) for c in range(3)) for i in range(tree.topLevelItemCount()))
    assert rows == [("PCM_Demo", "Footprint", "your Custom libraries"), ("PCM_Demo", "Symbol", "a KiCad library")]
    shown = texts(package)
    assert "⚠ " + cp.CLASH_MANY_TEXT.format(n=2) in shown and cp.KICAD_CLASH_NOTE in shown and cp.CLASH_NOTE not in shown
    assert grid_value(package, cp.NAMES_HEADING) == ["PCM_Demo"]  # never renamed
    call = world.stage_calls[-1]
    assert call["own"] == {"PCM_Demo": "your Custom libraries"} and call["other_catalog"] == {}
    assert call["stock_sym"] == frozenset({"PCM_Demo"}) and fp_dirs == [tmp_path / "kicad-stock" / "footprints"]
    assert package.primary_button().isEnabled()
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    assert outcomes[-1].ok and (world.third / "footprints" / FOLDER_ID / "Demo.pretty").is_dir()


# -- Backstop: a name with markup (the window-minimum backstop is test_catalog_dialog_geometry's Rule B test) -------


def test_a_name_with_markup_shows_as_typed(qtbot, tmp_path):
    name = "R&D <Parts>"
    world = World(tmp_path, name=name)
    dialog = build(qtbot, tmp_path, world)
    logs, outcomes = record(dialog)
    licence = open_licence(qtbot, dialog, name)
    assert licence.heading_text() == f"Add {name}" and licence._heading.textFormat() == Qt.TextFormat.PlainText
    package = to_package(qtbot, dialog, name)
    assert package.heading_text() == f"Add {name}" and package._heading.textFormat() == Qt.TextFormat.PlainText
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    assert any(text.startswith(f"Added {name} 1.0") for level, text in logs if level == "success")
    assert by_name(dialog)[name].text(0) == name


# -- Update and Remove the KiCad way (plan 17-36; D-40, D-43, D-46, D-49) ------------------------------------


def update_world(tmp_path, *, old=("Demo", "Old"), new=("Demo", "New"), installed="1.0", listed="1.1", pinned=False,
                 repository=None, **package_kw):
    """KiCad's record holds the demo package at installed with the libraries old; KiCad's list offers listed with new."""
    files = pcmfixtures.library_files(IDENTIFIER, symbols=new, footprints=new, marker=listed)
    world = World(tmp_path, version=listed, files=files, **package_kw)
    saved = pcmfixtures.make_package(IDENTIFIER, name=NAME, version=installed, sha256="0" * 64)
    kw = {"pinned": pinned, "timestamp": ADDED_ON}
    if repository is not None:
        kw.update(repository_id="0123456789abcdef", repository_name=repository)
    entry = pcmfixtures.installed_entry(saved, installed, **kw)
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(json.dumps({"packages": [entry]}), encoding="utf-8")
    pcmfixtures.place_folders(world.third, IDENTIFIER, pcmfixtures.library_files(IDENTIFIER, old, old, marker=installed))
    return world


def list_rows(listing):
    tree = listing.tree()
    return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]


def recorded_version(world):
    return [entry["current_version"] for entry in world.record()["packages"]]


def test_tracer_update_the_kicad_way(qtbot, tmp_path):
    world = update_world(tmp_path)
    fetch, release, started = waiting_fetch(world)
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world), pcm_fetch=fetch)
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    select(dialog)
    assert dialog._update_btn.isEnabled(), dialog._update_btn.toolTip()

    dialog._update_btn.click()
    qtbot.waitUntil(lambda: bool(started.is_set()), timeout=10000)
    assert dialog._job_label.full_text() == f"Looking for changes in {NAME}..."
    assert dialog._job_cancel.text() == "Cancel Updating" and dialog._job_cancel.isEnabled()
    release.set()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "update" and idle(dialog)), timeout=10000)

    page = dialog._update_page
    assert page.heading_text() == f"Update {NAME}"
    shown = texts(page)
    assert "1.0  ->  1.1" in shown and cp.FILES_LABEL not in shown  # versions, and no file diff the KiCad way
    assert page.added_list() is not None and list_rows(page.added_list()) == ["PCM_New"]
    assert page.removed_list() is not None and list_rows(page.removed_list()) == ["⚠ PCM_Old"]
    assert cp.REMOVED_NOTE in shown
    assert grid_value(page, cp.LEFT_OUT_LABEL) == ["metadata.json (KiCad does not read it)"]
    assert page.message_area().lines() == ["✓ " + cp.PACKAGE_READY_TEXT]
    assert page.primary_button().text() == "Update Library" and page.back_button().text() == "Keep Current Version"
    # the new version waits in the staging folder; nothing in KiCad's folders or record changed yet (D-49)
    assert dialog.holds_download() and len(world.staging()) == 1
    assert (world.third / "symbols" / FOLDER_ID / "Old.kicad_sym").is_file() and recorded_version(world) == ["1.0"]

    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    text = f"Updated {NAME} to 1.1: 1 library added, 1 removed. KiCad sees the new version the next time it starts."
    assert result_lines(dialog) == ["✓ " + text]
    assert not dialog._result_generate_btn.isVisibleTo(dialog) and dialog.message_area().note_text() == ""
    assert ("success", text) in logs and [level for level, _ in logs] == ["success"]
    assert dialog.selected_id() == IDENTIFIER
    qtbot.waitUntil(lambda: value(dialog, "version").startswith("1.1 "), timeout=10000)
    assert recorded_version(world) == ["1.1"]
    assert (world.third / "symbols" / FOLDER_ID / "New.kicad_sym").is_file()
    assert not (world.third / "symbols" / FOLDER_ID / "Old.kicad_sym").exists()
    outcome = outcomes[-1]
    assert (outcome.kind, outcome.id, outcome.name, outcome.ok, outcome.where) == ("update", IDENTIFIER, NAME, True, "kicad")
    assert world.staging() == [] and not dialog.holds_download()
    assert world.loose_calls == 0 and world.strict_calls >= 2  # the plan and Update Library ask the strict check


def remove_plan(**kw):
    """A pcm_ops.RemovePlan for the page alone (no window, no disk)."""
    base = dict(
        identifier=IDENTIFIER, folder_id=FOLDER_ID, name=NAME, version="1.0", folders=(Path("addons/symbols") / FOLDER_ID,),
        symbol_names=("PCM_Demo",), footprint_names=("PCM_Demo",), size_bytes=1_500_000, auto_remove=True, refusals=(),
        kicad_open=(), setup=None,
    )
    base.update(kw)
    return pcm_ops.RemovePlan(**base)


def leave_rows(page):
    tree = page.nickname_list().tree()
    return [(tree.topLevelItem(i).text(0), tree.topLevelItem(i).text(1)) for i in range(tree.topLevelItemCount())]


def open_remove(qtbot, dialog):
    select(dialog)
    assert dialog._remove_btn.isVisibleTo(dialog._details_page) and dialog._remove_btn.isEnabled(), dialog._remove_btn.toolTip()
    dialog._remove_btn.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "remove" and idle(dialog)), timeout=10000)
    return dialog._remove_page


def test_remove_the_kicad_way(qtbot, tmp_path):
    world = installed_world(tmp_path)
    gate, started = threading.Event(), threading.Event()

    def slow_remove(plan, *, running):
        started.set()
        gate.wait(10)
        return pcm_ops.apply_remove(plan, running=running)

    dialog = build(qtbot, tmp_path, world, read_index=index_of(world), pcm_apply_remove=slow_remove)
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    symbols, footprints = world.third / "symbols" / FOLDER_ID, world.third / "footprints" / FOLDER_ID

    page = open_remove(qtbot, dialog)
    assert page.heading_text() == f"Remove {NAME}?"
    lead = (
        f"This deletes the folders of {NAME} in KiCad's add-on folder (1 MB) and its entry in KiCad's list of "
        "installed add-ons."
    )
    shown = texts(page)
    assert page.line_text() == lead and lead in shown
    assert symbols.as_posix() in elided(page) and footprints.as_posix() in elided(page)  # the folders, named
    assert page.nickname_list().heading_text() == "Libraries that leave KiCad: 1 symbol and 1 footprint library"
    assert page.nickname_list().tree().headerItem().text(1) == "Kind"
    assert leave_rows(page) == [("PCM_Demo", "Footprint"), ("PCM_Demo", "Symbol")]
    assert cp.KICAD_LEAVE_AUTO_TEXT == "KiCad drops them from its library lists the next time it starts."
    assert cp.KICAD_LEAVE_AUTO_TEXT in shown and cp.LEAVE_NOTE not in shown
    assert page.message_area().lines() == ["⚠ " + cp.KICAD_CLOSED_TEXT]
    keep, remove = page.back_button(), page.primary_button()
    assert keep.text() == "Keep Library" and keep.isDefault() and not remove.isDefault()
    assert remove.text() == "Remove Library"
    qtbot.keyClick(dialog, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)  # Ctrl+Return never removes
    assert dialog._page_kind == "remove" and not started.is_set()
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)  # Esc is Keep Library
    assert dialog._page_kind is None and not started.is_set() and symbols.is_dir()
    assert recorded_version(world) == ["1.0"]

    page = open_remove(qtbot, dialog)
    page.focus_first()
    assert page.focusWidget() is page.back_button()  # the first focus is Keep Library, never the destructive button
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(started.is_set()), timeout=10000)
    assert dialog._job_label.full_text() == f"Removing {NAME}..." and dialog._job_bar.maximum() == 0
    assert dialog._job_cancel.text() == "Cancel Removing" and not dialog._job_cancel.isEnabled()
    assert dialog._job_cancel.toolTip() == cd.REMOVE_CANCEL_TIP
    dialog.close()  # ignored while the Remove runs
    assert dialog.isVisible() and dialog._job_label.full_text() == cd.REMOVE_CLOSE_TEXT
    gate.set()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "Not installed", timeout=10000)
    text = f"Removed {NAME} from KiCad's add-on folder. {pcm_ops.AUTO_REMOVE_TEXT}"
    assert result_lines(dialog) == ["✓ " + text] and ("success", text) in logs
    assert not dialog._result_generate_btn.isVisibleTo(dialog) and dialog.message_area().note_text() == ""
    outcome = outcomes[-1]
    assert (outcome.kind, outcome.id, outcome.ok, outcome.where) == ("remove", IDENTIFIER, True, "kicad")
    assert not symbols.exists() and not footprints.exists() and world.record()["packages"] == []
    assert world.loose_calls == 0

    # the page's counts take the number's form, and its line follows KiCad's setting that drops the rows (D-39, D-46)
    page.show_package_plan(remove_plan(symbol_names=("A", "B"), footprint_names=("F1", "F2", "F3"), auto_remove=False), name=NAME)
    assert page.nickname_list().heading_text() == "Libraries that leave KiCad: 2 symbol and 3 footprint libraries"
    assert cp.KICAD_LEAVE_MANUAL_TEXT == (
        "Your KiCad setting keeps their rows in KiCad's library lists; remove them there yourself."
    )
    assert cp.KICAD_LEAVE_MANUAL_TEXT in texts(page) and cp.KICAD_LEAVE_AUTO_TEXT not in texts(page)
    page.show_package_plan(remove_plan(footprint_names=()), name=NAME)
    assert page.nickname_list().heading_text() == "Libraries that leave KiCad: 1 symbol library"


def test_remove_failure_keeps_the_record(qtbot, tmp_path):
    world = installed_world(tmp_path)
    failure = Issue(
        Severity.ERROR, "catalog.kicad_remove_failed",
        pcm_ops.REMOVE_FAILED_TEXT.format(name=NAME, reason="a file is in use", folder="addons"),
    )
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world), pcm_apply_remove=lambda plan, *, running: [failure])
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    page = open_remove(qtbot, dialog)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and outcomes), timeout=10000)
    assert dialog._page_kind == "remove" and "✖ " + failure.text in texts(page)
    assert failure.text.endswith("KiCad's record of it was kept.")
    assert page.back_button().text() == "Back to List" and not page.primary_button().isVisibleTo(page)
    assert logs == [("error", failure.text)] and outcomes[-1].ok is False and outcomes[-1].where == "kicad"
    assert recorded_version(world) == ["1.0"] and (world.third / "symbols" / FOLDER_ID).is_dir()
    page.back_button().click()
    assert dialog._page_kind is None and by_name(dialog)[NAME].text(1) == "✓ Installed"


def start_update(qtbot, dialog, *, forced=False):
    select(dialog)
    if forced:  # the button is disabled (pinned) or hidden: the flow itself still refuses
        dialog._begin_kicad_flow("update", dialog.current_row())
    else:
        assert dialog._update_btn.isEnabled(), dialog._update_btn.toolTip()
        dialog._update_btn.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "update" and idle(dialog)), timeout=10000)
    return dialog._update_page


def refused_on_the_update_page(dialog, page, text):
    assert dialog._page_kind == "update" and page.heading_text() == f"Update {NAME}"
    assert "✖ " + text in texts(page)
    assert page.back_button().text() == "Back to List" and not page.primary_button().isVisibleTo(page)
    assert not dialog.holds_download()


def test_update_refusals_in_the_window(qtbot, tmp_path):
    # pinned: the button is disabled, and a forced call is refused too (D-40)
    world = update_world(tmp_path / "pinned", pinned=True)
    dialog = build(qtbot, tmp_path / "pinned", world, read_index=index_of(world))
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].toolTip(1) == cd.PINNED_TIP, timeout=10000)
    select(dialog)
    assert not dialog._update_btn.isEnabled()
    page = start_update(qtbot, dialog, forced=True)
    refused_on_the_update_page(dialog, page, pcm_ops.PINNED_TEXT.format(name=NAME))
    assert world.fetch.calls == [] and ("error", f"Could not update {NAME}: {pcm_ops.PINNED_TEXT.format(name=NAME)}") in logs
    assert outcomes[-1].ok is False and outcomes[-1].where == "kicad"
    page.back_button().click()
    assert dialog._page_kind is None and dialog._tree.isEnabled()

    # KiCad's record changed to another repository after the list was read: the plan reads it again and refuses
    world = update_world(tmp_path / "other")
    dialog = build(qtbot, tmp_path / "other", world, read_index=index_of(world))
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    saved = pcmfixtures.make_package(IDENTIFIER, name=NAME, version="1.0", sha256="0" * 64)
    entry = pcmfixtures.installed_entry(saved, "1.0", repository_id="0123456789abcdef", repository_name="Acme Add-ons")
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(json.dumps({"packages": [entry]}), encoding="utf-8")
    page = start_update(qtbot, dialog)
    refused_on_the_update_page(
        dialog, page, f"{NAME} was installed from Acme Add-ons. Update it with KiCad's Plugin and Content Manager.",
    )

    # a library that asks KiCad to keep files on update
    world = update_world(tmp_path / "keep", keep_on_update=["footprints"])
    dialog = build(qtbot, tmp_path / "keep", world, read_index=index_of(world))
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    refused_on_the_update_page(dialog, start_update(qtbot, dialog), pcm_ops.KEEPS_FILES_TEXT)
    assert world.fetch.calls == []

    # KiCad open, or its state unknown, when the update is planned (D-43, fail closed)
    for folder, answers, text in (
        ("open", [["kicad"]], pcm_ops.KICAD_RUNNING_TEXT.format(names="kicad")),
        ("unknown", [None], pcm_ops.KICAD_UNKNOWN_TEXT),
    ):
        world = update_world(tmp_path / folder)
        world.answers = answers
        dialog = build(qtbot, tmp_path / folder, world, read_index=index_of(world))
        qtbot.waitUntil(lambda d=dialog: by_name(d)[NAME].text(1) == "⚠ Update available", timeout=10000)
        refused_on_the_update_page(dialog, start_update(qtbot, dialog), text)
        assert world.fetch.calls == [] and world.loose_calls == 0

    # KiCad started during the preview: Update Library is refused, the download waits, the button stays
    world = update_world(tmp_path / "started")
    world.answers = [[], ["kicad"], []]
    dialog = build(qtbot, tmp_path / "started", world, read_index=index_of(world))
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    page = start_update(qtbot, dialog)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and logs), timeout=10000)
    reason = pcm_ops.KICAD_RUNNING_TEXT.format(names="kicad")
    assert page.notice_text() == "✖ " + reason and logs == [("error", f"Could not update {NAME}: {reason}")]
    assert dialog._page_kind == "update" and dialog.holds_download() and len(world.staging()) == 1
    assert page.primary_button().isEnabled() and page.back_button().text() == "Keep Current Version"
    assert recorded_version(world) == ["1.0"] and outcomes == []
    page.primary_button().click()  # KiCad was closed again
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    assert outcomes[-1].ok and recorded_version(world) == ["1.1"] and world.staging() == []

    # KiCad's state cannot be read at Remove Library: the page says so, nothing is removed
    world = installed_world(tmp_path / "remove")
    world.answers = [[], None]
    dialog = build(qtbot, tmp_path / "remove", world, read_index=index_of(world))
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    page = open_remove(qtbot, dialog)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and outcomes), timeout=10000)
    assert dialog._page_kind == "remove" and "✖ " + pcm_ops.KICAD_UNKNOWN_TEXT in texts(page)
    assert logs == [("error", f"Could not remove {NAME}: {pcm_ops.KICAD_UNKNOWN_TEXT}")]
    assert recorded_version(world) == ["1.0"] and (world.third / "symbols" / FOLDER_ID).is_dir()


def test_update_close_rules(qtbot, tmp_path, monkeypatch):
    world = update_world(tmp_path)
    fetch, release, started = waiting_fetch(world)
    gate = threading.Event()

    def slow_apply(staged, plan, *, running):
        gate.wait(10)
        return pcm_ops.apply_update(staged, plan, running=running)

    dialog = build(qtbot, tmp_path, world, read_index=index_of(world), pcm_fetch=fetch, pcm_apply_update=slow_apply)
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    stopped = ("info", f"Stopped updating {NAME}. It stays on its current version.")

    # 1. Cancel Updating stops the download and deletes it
    select(dialog)
    dialog._update_btn.click()
    qtbot.waitUntil(lambda: bool(started.is_set()), timeout=10000)
    dialog._job_cancel.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog)), timeout=10000)
    assert stopped in logs and world.staging() == [] and recorded_version(world) == ["1.0"]
    assert outcomes[-1].ok is False and outcomes[-1].where == "kicad"

    # 2. closing during the look asks, with the update's consequence; Stop and Close stops it and deletes it
    logs.clear()
    started.clear()
    select(dialog)
    dialog._update_btn.click()
    qtbot.waitUntil(lambda: bool(started.is_set()), timeout=10000)
    seen = answer(monkeypatch, "Keep Working")
    dialog.close()
    assert seen and seen[0].windowTitle() == "Stop the current job?" and dialog.isVisible() and dialog.is_job_running()
    assert cd.CONSEQUENCE_UPDATE.format(name=NAME) in seen[0].text()
    answer(monkeypatch, "Stop and Close")
    dialog.close()
    qtbot.waitUntil(lambda: bool(not dialog.isVisible() and idle(dialog)), timeout=10000)
    assert stopped in logs and world.staging() == [] and recorded_version(world) == ["1.0"]

    # 3. Keep Current Version deletes the waiting download and changes nothing
    release.set()
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    page = start_update(qtbot, dialog)
    assert len(world.staging()) == 1
    page.back_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog)), timeout=10000)
    assert world.staging() == [] and not dialog.holds_download() and recorded_version(world) == ["1.0"]

    # 4. closing during Update Library is ignored: the write cannot be stopped halfway
    page = start_update(qtbot, dialog)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog.is_job_running() and dialog._job.phase == "apply"), timeout=10000)
    assert dialog._job_label.full_text() == f"Updating {NAME}..." and not dialog._job_cancel.isEnabled()
    assert dialog._job_cancel.text() == "Cancel Updating" and dialog._job_cancel.toolTip() == cd.UPDATE_CANCEL_TIP
    dialog.close()
    assert dialog.isVisible() and dialog._job_label.full_text() == cd.UPDATE_CLOSE_TEXT
    gate.set()
    qtbot.waitUntil(lambda: bool(idle(dialog) and outcomes and outcomes[-1].ok), timeout=10000)
    assert recorded_version(world) == ["1.1"]

    # 5. closing with the new version waiting on the preview deletes it and says the library stays as it is
    world2 = update_world(tmp_path / "second")
    other = build(qtbot, tmp_path / "second", world2, read_index=index_of(world2))
    logs2, _ = record(other)
    qtbot.waitUntil(lambda: by_name(other)[NAME].text(1) == "⚠ Update available", timeout=10000)
    start_update(qtbot, other)
    assert len(world2.staging()) == 1
    other.close()
    qtbot.waitUntil(lambda: bool(not other.isVisible()), timeout=10000)
    assert world2.staging() == [] and stopped in logs2 and recorded_version(world2) == ["1.0"]


def test_check_for_updates_reads_the_list_again(qtbot, tmp_path):
    """D-40, D-49: Check for Updates reads KiCad's add-on list again, and the rows of KiCad's list follow the new answer."""
    world = installed_world(tmp_path)  # KiCad's record and the list both at 1.0
    newer = update_world(tmp_path / "newer")  # the same library, with 1.1 on the list
    answers = [index_of(world), index_of(newer)]
    calls = []

    def read_index():
        calls.append(len(calls))
        return answers[min(len(calls), len(answers)) - 1]()

    dialog = build(
        qtbot, tmp_path, world, read_index=read_index, net_status=lambda root: NET_OK, check_updates=lambda *a, **kw: {},
    )
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    assert len(calls) == 1
    qtbot.waitUntil(lambda: dialog._check_btn.isEnabled(), timeout=10000)
    dialog._check_btn.click()
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    assert len(calls) == 2
    select(dialog)
    assert dialog._update_btn.isEnabled() and value(dialog, "updates") == "KiCad's add-on list has version 1.1"


# -- The package preview, the pin and the result that does not outlive its row (plan 17-39; findings 5, 6, 11) --


def grid_value(page, title):
    """The texts of the value cell of the grid row titled title (the label right of it, or the labels of its box)."""
    for label in page.findChildren(QLabel):
        if label.text() != title or label.parentWidget() is None:
            continue
        parent = label.parentWidget()
        grids = [parent.layout()] if isinstance(parent.layout(), QGridLayout) else []
        grids += parent.findChildren(QGridLayout)
        for grid in grids:
            index = grid.indexOf(label)
            if index < 0:
                continue
            row, _column, _rows, _columns = grid.getItemPosition(index)
            widget = grid.itemAtPosition(row, 1).widget()
            labels = [widget] if isinstance(widget, QLabel) else widget.findChildren(QLabel)
            return [found.full_text() if isinstance(found, cd.ElidedLabel) else found.text() for found in labels]
    raise AssertionError(f"no grid row {title}")


def test_package_preview_reads_like_the_mockup(qtbot, tmp_path):
    world = World(tmp_path)
    dialog = build(qtbot, tmp_path, world)
    package = to_package(qtbot, dialog)
    content = [label for label in package._content_scroll.findChildren(QLabel)]
    summary = [label for label in content if label.text() == "Version 1.0 · Licence CC BY 4.0 · about 1 MB"]
    assert len(summary) == 1 and theme.MUTED in summary[0].styleSheet()
    assert cp.SUMMARY_TEXT == "Version {version} · Licence {licence} · {size}"
    third = world.third.as_posix()
    assert package.what_rows() == [
        (f"{third}/symbols/{FOLDER_ID}/", "1 symbol library"),
        (f"{third}/footprints/{FOLDER_ID}/", "1 footprint library"),
        (f"{third}/3dmodels/{FOLDER_ID}/", cp.FOLDER_MODELS_TEXT),
        (f"{third}/resources/{FOLDER_ID}/", "Icon for KiCad"),
        ((world.config / kicad_pcm.INSTALLED_FILE).as_posix(), "KiCad's record"),
    ]
    where = [label for label in package.findChildren(cd.ElidedLabel) if label.full_text() == f"{third}/symbols/{FOLDER_ID}/"]
    assert len(where) == 1 and where[0].toolTip() == where[0].full_text()
    record = [label for label in content if label.text() == cp.WHAT_RECORD_TEXT]
    assert len(record) == 1 and record[0].toolTip() == cp.KICAD_RECORD_TEXT.format(name=NAME, version="1.0")
    assert grid_value(package, cp.NAMES_HEADING) == ["PCM_Demo"]
    names = [label for label in content if label.text() == "PCM_Demo"]
    assert names and names[0].toolTip() == cp.NAMES_KICAD_TEXT.format(example="PCM_Demo")
    assert grid_value(package, cp.SAME_NAMES_LABEL) == ["✓ None"]
    assert grid_value(package, cp.LEFT_OUT_LABEL) == ["metadata.json (KiCad does not read it)"]
    left = [label for label in content if label.text() == "metadata.json (KiCad does not read it)"]
    assert theme.MUTED in left[0].styleSheet()
    shown = texts(package)
    assert not any(text.startswith("⚠") for text in shown)  # the left-out file is no amber warning
    assert cp.LICENCE_LINE.format(name="CC BY 4.0") not in shown  # the licence is in the first line
    assert package.message_area().lines() == ["✓ Downloaded and checked. Keep KiCad closed until this ends."]
    assert cp.PACKAGE_READY_TEXT == "Downloaded and checked. Keep KiCad closed until this ends."
    assert cp.KICAD_CLOSED_TEXT not in [label.text() for label in content]
    back, primary = package.back_button(), package.primary_button()
    assert back.text() == "Discard Download" and primary.text() == "Add Library"
    assert back.mapTo(package, back.rect().topLeft()).x() < primary.mapTo(package, primary.rect().topLeft()).x()


def test_pinned_row_shows_the_pin(qtbot, tmp_path, monkeypatch):
    assert isinstance(cd.pin_glyph_shown(), bool)
    assert cd.PIN_GLYPH == "📌 " and cd.PINNED_TEXT == "Installed, pinned"
    for shown, cell, updates in (
        (True, "📌 Installed, pinned", "📌 " + cd.KICAD_PINNED_TEXT),
        (False, "Installed, pinned", cd.KICAD_PINNED_TEXT),
    ):
        monkeypatch.setattr(cd, "pin_glyph_shown", lambda shown=shown: shown)
        folder = tmp_path / ("glyph" if shown else "plain")
        world = installed_world(folder, listed="1.1", installed="1.0", pinned=True)
        dialog = build(qtbot, folder, world, read_index=index_of(world))
        qtbot.waitUntil(lambda d=dialog: by_name(d)[NAME].toolTip(1) == cd.PINNED_TIP, timeout=10000)
        item = by_name(dialog)[NAME]
        assert item.text(1) == cell
        assert item.foreground(1).color().name().upper() == theme.MUTED.upper()
        select(dialog)
        assert value(dialog, "updates") == updates


def test_result_does_not_outlive_its_row(qtbot, tmp_path):
    world = World(tmp_path, extra_versions=(pcmfixtures.version_entry("0.9"),))
    release = threading.Event()
    release.set()

    def setup():
        release.wait(10)
        return kicad_pcm.locate(config_base=world.base)

    dialog = build(qtbot, tmp_path, world, kicad_setup=setup)
    logs, outcomes = record(dialog)
    package = to_package(qtbot, dialog)
    release.clear()  # the view read after Add Library waits
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    assert by_name(dialog)[NAME].text(1) == "Not installed"  # the job's own read has not answered: the result stays
    added = result_lines(dialog)
    assert len(added) == 1 and added[0].startswith("✓ Added Demo Library 1.0")
    release.set()
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    assert result_lines(dialog) == added  # the expected state: settled

    # KiCad's record now says 0.9, a version KiCad's list knows: the row reads Update available and the result goes
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(
        json.dumps({"packages": [pcmfixtures.installed_entry(world.package, "0.9")]}), encoding="utf-8",
    )
    dialog._start_view_read()
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    assert result_lines(dialog) == ["⚠ A newer version is available (0.9 -> 1.0)."]

    # another row and back drops a result; so does a close and a reopen
    dialog.show_result([("Something happened.", "success")], generate=False, manifest_note=False)
    assert result_lines(dialog) == ["✓ Something happened."]
    dialog._tree.clearSelection()
    select(dialog)
    assert result_lines(dialog) == ["⚠ A newer version is available (0.9 -> 1.0)."]
    dialog.show_result([("Something happened.", "success")], generate=False, manifest_note=False)
    dialog.reject()
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=10000)
    dialog.show()
    qtbot.waitExposed(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    select(dialog)
    assert result_lines(dialog) == ["⚠ A newer version is available (0.9 -> 1.0)."]


def test_update_result_goes_when_the_row_moves_on(qtbot, tmp_path):
    world = update_world(tmp_path)
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world))
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    page = start_update(qtbot, dialog)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    updated = result_lines(dialog)
    assert len(updated) == 1 and updated[0].startswith(f"✓ Updated {NAME} to 1.1")
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(json.dumps({"packages": []}), encoding="utf-8")
    dialog._start_view_read()
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "Not installed", timeout=10000)
    assert result_lines(dialog) == []


# -- plan 17-39: a record without folders, an unknown version, the empty staging folder (findings 8, 9, 10) ------


def test_record_without_folders(qtbot, tmp_path):
    """Finding 9: KiCad's record still names the package but its folders are gone (removed in KiCad, its manager open)."""
    world = World(tmp_path)
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(
        json.dumps({"packages": [pcmfixtures.installed_entry(world.package, "1.0")]}), encoding="utf-8",
    )
    world.answers = [["kicad"]]
    dialog = build(qtbot, tmp_path, world)
    logs, outcomes = record(dialog)
    assert cd.KICAD_GONE_TEXT == "⚠ Folders gone"
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == cd.KICAD_GONE_TEXT, timeout=10000)
    item = by_name(dialog)[NAME]
    message = cd.KICAD_GONE_STRIP.format(name=NAME)
    assert item.foreground(1).color().name().upper() == theme.AMBER.upper() and item.toolTip(1) == message
    select(dialog)
    assert dialog.message_area().lines() == ["⚠ " + message]
    shown = texts(dialog._details_page) + elided(dialog._details_page)
    assert world.third.as_posix() not in shown
    assert not any("copied from another computer" in text for text in shown)
    for key in ("folder", "libraries", "version", "updates"):
        assert not field_shown(dialog, key), key
    assert buttons(dialog) == ["Remove This Library"] and dialog._reinstall_btn.isHidden()

    # KiCad runs: Remove This Library ends on the Remove page with the refusal and Back to List only, nothing written
    dialog._remove_btn.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "remove" and idle(dialog)), timeout=10000)
    page = dialog._remove_page
    assert page.message_area().lines() == ["✖ " + pcm_ops.KICAD_RUNNING_TEXT]
    assert not page.primary_button().isVisibleTo(page) and page.back_button().text() == "Back to List"
    assert [entry["package"]["identifier"] for entry in world.record()["packages"]] == [IDENTIFIER]
    page.back_button().click()

    # KiCad closed: only the entry goes, and the row reads Not installed with Add This Library
    world.answers = [[]]
    select(dialog)
    dialog._remove_btn.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "remove" and idle(dialog)), timeout=10000)
    assert page.line_text() == cp.KICAD_REMOVE_GONE_TEXT.format(name=NAME)
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes), timeout=10000)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "Not installed", timeout=10000)
    assert world.record()["packages"] == [] and outcomes[-1].ok
    select(dialog)
    assert buttons(dialog) == ["Add This Library"]


def test_unknown_installed_version_is_not_up_to_date(qtbot, tmp_path):
    """Finding 10a: version 0.7 is in neither KiCad's record nor KiCad's list, so the app does not say up to date."""
    world = installed_world(tmp_path, listed="1.1", installed="0.7")
    data = world.record()
    data["packages"][0]["package"]["versions"] = [pcmfixtures.version_entry("0.5")]
    (world.config / kicad_pcm.INSTALLED_FILE).write_text(json.dumps(data), encoding="utf-8")
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world))
    text = cd.KICAD_UPDATES_UNKNOWN_TEXT.format(version="0.7")
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].toolTip(1) == text, timeout=10000)
    item = by_name(dialog)[NAME]
    assert item.text(1) == "Installed" and item.foreground(1).color().name().upper() == theme.MUTED.upper()
    select(dialog)
    assert value(dialog, "updates") == text
    assert not dialog._update_btn.isEnabled() and dialog._update_btn.toolTip() == text
    assert cd.KICAD_UPDATES_CURRENT_TEXT not in texts(dialog._details_page)


def test_no_empty_staging_folder_is_left(qtbot, tmp_path):
    """Finding 8: after an Add, a Discard Download and a failed download no staging folder is left in KiCad's add-on folder."""
    world = World(tmp_path)
    offline = Issue(Severity.ERROR, "catalog.download_offline", "The download could not reach the server.")
    calls = []

    def fetch(url, dest, **kw):
        calls.append(url)
        return offline if len(calls) == 1 else world.fetch(url, dest, **kw)

    dialog = build(qtbot, tmp_path, world, pcm_fetch=fetch)
    logs, outcomes = record(dialog)
    staging = world.third / kicad_pcm.STAGING_FOLDER
    open_licence(qtbot, dialog).primary_button().click()  # the failed download
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "preview" and idle(dialog)), timeout=10000)
    assert not staging.exists()
    dialog._preview_page.back_button().click()
    package = to_package(qtbot, dialog)  # Discard Download
    assert staging.is_dir()
    package.back_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog)), timeout=10000)
    assert not staging.exists()
    package = to_package(qtbot, dialog)  # Add Library
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog) and outcomes and outcomes[-1].ok), timeout=10000)
    assert not staging.exists() and (world.third / "symbols" / FOLDER_ID).is_dir()


# -- Phase 18 plan 18-17 (A4, category D): a refused or failed KiCad-way job also shows one dialog --------------------


def test_kicad_way_refusals_show_one_dialog(qtbot, tmp_path, dialogs):
    world = World(tmp_path)
    world.answers = [[], ["kicad"], []]  # KiCad starts between the plan and Add Library
    dialog = build(qtbot, tmp_path, world)
    logs, _ = record(dialog)
    package = to_package(qtbot, dialog)
    assert dialogs.calls == []
    package.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and logs), timeout=10000)

    reason = pcm_ops.KICAD_RUNNING_TEXT.format(names="kicad")
    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level) == (dialog, "Add Library", "error")
    assert call.lines == (f"Could not add {NAME}: {reason}",)
    assert package.notice_text() == "✖ " + reason  # the page keeps its line


def test_failed_kicad_way_remove_shows_one_dialog(qtbot, tmp_path, dialogs):
    world = installed_world(tmp_path)
    failure = Issue(
        Severity.ERROR, "catalog.kicad_remove_failed",
        pcm_ops.REMOVE_FAILED_TEXT.format(name=NAME, reason="a file is in use", folder="addons"),
    )
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world), pcm_apply_remove=lambda plan, *, running: [failure])
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    page = open_remove(qtbot, dialog)
    assert dialogs.calls == []
    page.primary_button().click()
    qtbot.waitUntil(lambda: bool(idle(dialog) and outcomes), timeout=10000)

    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level) == (dialog, "Remove Library", "error")
    assert call.lines == (failure.text,)
    assert logs == [("error", failure.text)] and "✖ " + failure.text in texts(page)


def test_kicad_remove_refused_at_the_plan_shows_one_dialog(qtbot, tmp_path, dialogs):
    world = installed_world(tmp_path)
    world.answers = [["kicad"]]  # KiCad is open when Remove is planned
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world))
    logs, outcomes = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "✓ Installed", timeout=10000)
    select(dialog)
    dialog._remove_btn.click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind == "remove" and idle(dialog) and outcomes), timeout=10000)

    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level) == (dialog, "Remove Library", "error")
    assert call.lines == (logs[0][1],) and logs[0][1].startswith(f"Could not remove {NAME}: ")


def test_a_failed_read_of_kicads_list_shows_no_dialog(qtbot, tmp_path, dialogs):
    world = World(tmp_path)
    issue = Issue(Severity.ERROR, "addons.unreadable", addons.OFFLINE_TEXT)
    dialog = build(qtbot, tmp_path, world, read_index=lambda: addons.IndexRead((world.listing,), issue, False, ""))
    logs, _ = record(dialog)
    qtbot.waitUntil(lambda: bool(dialog._index_state != "reading"), timeout=10000)
    assert logs == []
    assert dialogs.calls == []


# -- Phase 18 plan 18-23 (A9b, WR-04): a licence page that opens with a refusal and a failed discard show one dialog ---


def test_licence_page_refusal_shows_one_dialog(qtbot, tmp_path, dialogs):
    world = World(tmp_path / "open")
    world.answers = [["kicad", "pcbnew"]]  # KiCad is open when the plan is made
    dialog = build(qtbot, tmp_path / "open", world)
    licence = open_licence(qtbot, dialog)
    assert licence.message_area().lines() == ["✖ " + pcm_ops.KICAD_RUNNING_TEXT]  # the page keeps its line
    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level) == (dialog, "Add Library", "error")
    assert call.lines == (pcm_ops.KICAD_RUNNING_TEXT,)
    licence.back_button().click()

    # the process list cannot be read: counts as KiCad open (D-43)
    world = World(tmp_path / "unknown")
    world.answers = [None]
    dialog = build(qtbot, tmp_path / "unknown", world)
    dialogs.calls.clear()
    open_licence(qtbot, dialog)
    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level, call.lines) == (dialog, "Add Library", "error", (pcm_ops.KICAD_UNKNOWN_TEXT,))

    # too little free space
    world = World(tmp_path / "space")
    dialog = build(qtbot, tmp_path / "space", world, free_space=pcmfixtures.free_space(1024 * 1024))
    dialogs.calls.clear()
    licence = open_licence(qtbot, dialog)
    (space_text,) = [t[2:] for t in texts(licence) if t.startswith("✖ There is not enough free space on")]
    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level, call.lines) == (dialog, "Add Library", "error", (space_text,))

    # a plan with no refusal shows no dialog
    world = World(tmp_path / "fine")
    dialog = build(qtbot, tmp_path / "fine", world)
    dialogs.calls.clear()
    open_licence(qtbot, dialog)
    assert dialogs.calls == []


def test_failed_kicad_discard_shows_one_dialog(qtbot, tmp_path, dialogs):
    world = World(tmp_path)
    failure = Issue(Severity.ERROR, "catalog.discard_failed", "The file is in use.")
    dialog = build(qtbot, tmp_path, world, pcm_discard=lambda staged: failure)
    logs, _ = record(dialog)
    package = to_package(qtbot, dialog)
    assert dialogs.calls == []
    package.back_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog)), timeout=10000)

    text = cd.LOG_DISCARD_FAILED.format(name=NAME, text=failure.text)
    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level, call.lines) == (dialog, "Add Library", "error", (text,))
    assert ("error", text) in logs


def test_failed_keep_current_version_shows_one_dialog(qtbot, tmp_path, dialogs):
    world = update_world(tmp_path)
    failure = Issue(Severity.ERROR, "catalog.discard_failed", "The file is in use.")
    dialog = build(qtbot, tmp_path, world, read_index=index_of(world), pcm_discard=lambda staged: failure)
    logs, _ = record(dialog)
    qtbot.waitUntil(lambda: by_name(dialog)[NAME].text(1) == "⚠ Update available", timeout=10000)
    page = start_update(qtbot, dialog)
    assert dialogs.calls == []
    page.back_button().click()
    qtbot.waitUntil(lambda: bool(dialog._page_kind is None and idle(dialog)), timeout=10000)

    text = cd.LOG_DISCARD_FAILED.format(name=NAME, text=failure.text)
    (call,) = dialogs.calls
    assert (call.parent, call.title, call.level, call.lines) == (dialog, "Update Library", "error", (text,))
    assert ("error", text) in logs
