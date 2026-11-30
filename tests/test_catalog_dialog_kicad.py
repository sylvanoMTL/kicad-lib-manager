"""The catalog window adds a library of KiCad's add-on list the KiCad way (Phase 17 plan 34; CAT-01, CAT-02, CAT-08, CAT-09, CAT-10, D-38, D-39, D-43, D-46, D-47).

Every test builds the window on a tmp KiCad settings folder (pcmfixtures.make_kicad_config) whose add-on folder is a
tmp folder, with the real pcm_ops functions, a fetch that copies a package zip built in the test and a stand-in for
the check whether KiCad runs. No git, no network, no window on the desktop, and KiCad's real folders are never read.
"""

import json
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pcmfixtures
import pytest
from collectionfixtures import make_collection
from PySide6.QtWidgets import QLabel

from kicad_lib_manager.catalog import addons, kicad_pcm, pcm_ops
from kicad_lib_manager.catalog.ops import NetStatus
from kicad_lib_manager.models import Issue, Severity
from kicad_lib_manager.widgets import catalog_dialog as cd
from kicad_lib_manager.widgets import catalog_pages as cp

IDENTIFIER = "com.github.acme.demo-lib"
FOLDER_ID = "com_github_acme_demo-lib"
NAME = "Demo Library"
NOW = datetime(2026, 11, 30, 12, 0, 0)
GIT_MISSING = NetStatus(None, None, Issue(Severity.ERROR, "git.not_found", "Git was not found."), None)


class World:
    """A KiCad settings folder, its add-on folder, one package of KiCad's list and the zip its version points at."""

    def __init__(self, tmp_path: Path, *, version="1.0", status="stable", license="CC-BY-4.0", files=None, pcm=None,
                 installed=None, name=NAME):
        self.tmp = tmp_path
        self.base = tmp_path / "kicad"
        self.third = tmp_path / "addons"
        self.zip = tmp_path / "demo.zip"
        self.files = files
        sha, size, install = pcmfixtures.make_pcm_zip(self.zip, IDENTIFIER, files)
        self.package = pcmfixtures.make_package(
            IDENTIFIER, name=name, sha256=sha, size=size, install_size=install, version=version, status=status,
            license=license,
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
    return [label.text() for label in dialog._result_strip.findChildren(QLabel) if label.objectName() == "resultLine"]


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
    shown = texts(package)
    assert "✓ Downloaded and checked: 1 symbol library and 1 footprint library." in shown
    rows = package.what_rows()
    assert (f"{world.third.as_posix()}/symbols/{FOLDER_ID}/", "1 symbol library") in rows
    assert (f"{world.third.as_posix()}/footprints/{FOLDER_ID}/", "1 footprint library") in rows
    assert (f"{world.third.as_posix()}/3dmodels/{FOLDER_ID}/", cp.FOLDER_MODELS_TEXT) in rows
    assert (f"{world.third.as_posix()}/resources/{FOLDER_ID}/", cp.FOLDER_RESOURCES_TEXT) in rows
    assert ((world.config / kicad_pcm.INSTALLED_FILE).as_posix(), cp.KICAD_RECORD_TEXT.format(name=NAME, version="1.0")) in rows
    assert cp.NAMES_KICAD_TEXT.format(example="PCM_Demo") in shown
    assert "✓ " + cp.NO_CLASH_TEXT in shown and package.clash_list() is None
    assert cp.KICAD_CLOSED_TEXT in shown and cp.LICENCE_LINE.format(name="CC BY 4.0") in shown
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
    assert not dialog._result_generate_btn.isVisibleTo(dialog) and not dialog._result_note.isVisibleTo(dialog)
    outcome = outcomes[-1]
    assert (outcome.kind, outcome.id, outcome.name, outcome.ok, outcome.where) == ("add", IDENTIFIER, NAME, True, "kicad")
    assert (world.third / "symbols" / FOLDER_ID / "Demo.kicad_sym").is_file()
    assert (world.third / "footprints" / FOLDER_ID / "Demo.pretty" / "R_0603.kicad_mod").is_file()
    assert [entry["package"]["identifier"] for entry in world.record()["packages"]] == [IDENTIFIER]
    assert world.loose_calls == 0 and world.strict_calls >= 2  # the plan and Add Library ask the strict check
    assert world.staging() == []


def test_counts_take_the_number_form():
    assert cp.kind_count(1, "symbol") == "1 symbol library"
    assert cp.kind_count(1, "footprint") == "1 footprint library"
    assert cp.kind_count(2, "symbol") == "2 symbol libraries"
    assert cp.kind_count(0, "footprint") == "0 footprint libraries"
