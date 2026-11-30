"""KiCad's add-on folder in the main window (Phase 17 plan 31; CAT-10, CAT-05, D-41).

Every test builds MainWindow on a scratch folder under tmp_path. KiCad's settings live in the per-test APPDATA that
the suite's conftest creates (nothing real is read) and the add-on folder is a tmp folder named by those settings.
The scan itself is a fake: only the background read of the add-on folder is real.
"""

import json
import os
from pathlib import Path

import pcmfixtures
import pytest
from catalogfixtures import FOOTPRINT_TEXT, SYMBOL_TEXT
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QMessageBox

from kicad_lib_manager import library_scanner, main_window, settings
from kicad_lib_manager.catalog import kicad_pcm
from kicad_lib_manager.models import FootprintLibrary, ScanResult, SymbolLibrary
from kicad_lib_manager.widgets.library_table import ADDONS_GROUP_TEXT

IDENTIFIER = "com.github.acme.demo-lib"
FOLDER = "com_github_acme_demo-lib"


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "qsettings"))
    file_name = Path(settings.get_settings().fileName()).resolve()
    assert tmp_path.resolve() in file_name.parents


def installed_entry(identifier: str, name: str) -> dict:
    """An entry of KiCad's list of installed add-ons, shaped like the one KiCad writes."""
    return {
        "current_version": "1.0.0",
        "install_timestamp": 1792608291,
        "package": {
            "name": name,
            "description": "A demo library",
            "description_full": "A demo library for the tests",
            "identifier": identifier,
            "type": "library",
            "author": {"name": "Ada Example", "contact": {"web": "https://example.org/ada"}},
            "license": "CC-BY-4.0",
            "resources": {"Github": "https://github.com/acme/demo-lib"},
            "versions": [{"version": "1.0.0", "status": "stable", "kicad_version": "6.0"}],
        },
        "pinned": False,
        "repository_id": "46f88614eade3439",
        "repository_name": "KiCad official repository",
    }


def make_kicad(tmp_path: Path, *, name: str = "Demo Library", record: bool = True) -> Path:
    """KiCad 10 settings in the per-test APPDATA with an add-on folder; return the add-on folder."""
    third = tmp_path / "3rdparty"
    installed = [installed_entry(IDENTIFIER, name)] if record else []
    pcmfixtures.make_kicad_config(Path(os.environ["APPDATA"]) / "kicad", "10.0", third_party=third, installed=installed)
    return third


def put_package(third: Path, folder: str = FOLDER, *, symbol: str = SYMBOL_TEXT, footprint: str = FOOTPRINT_TEXT) -> None:
    """The library folders of one package: Demo.kicad_sym linking PCM_Demo:R_0603 and Demo.pretty/R_0603."""
    sym = third / "symbols" / folder / "Demo.kicad_sym"
    sym.parent.mkdir(parents=True, exist_ok=True)
    sym.write_text(symbol.replace('"Demo:R_0603"', '"PCM_Demo:R_0603"'), encoding="utf-8")
    mod = third / "footprints" / folder / "Demo.pretty" / "R_0603.kicad_mod"
    mod.parent.mkdir(parents=True, exist_ok=True)
    mod.write_text(footprint, encoding="utf-8")


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path):
    def make(results=None, *, wait=True, stock=()):
        repo = tmp_path / "repo"
        repo.mkdir(parents=True, exist_ok=True)
        fp_dir = tmp_path / "kicad_fp"
        fp_dir.mkdir(exist_ok=True)
        for name in stock:  # KiCad's own footprint libraries
            (fp_dir / f"{name}.pretty").mkdir(exist_ok=True)
        queue = list(results) if results else [ScanResult()]
        make.scans = 0

        def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None, prefixes=None):
            make.scans += 1
            item = queue.pop(0) if len(queue) > 1 else queue[0]
            return item() if callable(item) else item

        config_base = tmp_path / "kicad_cfg"
        (config_base / "10.0").mkdir(parents=True, exist_ok=True)
        (config_base / "10.0" / "kicad_common.json").write_text('{"environment": {"vars": null}}\n', encoding="utf-8")

        def fake_sync(repo_root, **kwargs):
            kwargs.setdefault("running", lambda: [])
            return library_scanner.sync_kicad_path_vars(
                repo_root, **kwargs, config_base=config_base, backup_root=tmp_path / "backups"
            )

        monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
        monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
        monkeypatch.setattr(main_window, "scan_all", fake_scan)
        monkeypatch.setattr(main_window, "sync_kicad_path_vars", fake_sync)
        monkeypatch.setattr(main_window, "kicad_running", lambda: [])
        monkeypatch.setattr(main_window.MainWindow, "_question", lambda self, *a: QMessageBox.StandardButton.No)
        make.repo = repo
        make.fp_dir = fp_dir
        window = main_window.MainWindow(repo)
        qtbot.addWidget(window)
        if wait:
            qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        return window

    make.scans = 0
    make.repo = None
    make.fp_dir = None
    make.wait_read = lambda window: qtbot.waitUntil(lambda: window._addon_read is None, timeout=30000)
    return make


def group_of(tree):
    """The top-level 'KiCad add-ons' item of a tree, or None."""
    for index in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(index)
        if item.text(0) == ADDONS_GROUP_TEXT:
            return item
    return None


def walk(item):
    yield item
    for index in range(item.childCount()):
        yield from walk(item.child(index))


def log_text(window) -> str:
    return window._log._text.toPlainText()


def test_tracer_kicad_add_ons_group(make_window, tmp_path):
    put_package(make_kicad(tmp_path))
    window = make_window()
    make_window.wait_read(window)

    for tree in (window._tree._sym_tree, window._tree._fp_tree):
        group = group_of(tree)
        assert group is not None
        assert tree.topLevelItem(tree.topLevelItemCount() - 1) is group
        assert [group.child(i).text(0) for i in range(group.childCount())] == ["Demo Library"]
        package = group.child(0)
        assert [package.child(i).text(0) for i in range(package.childCount())] == ["PCM_Demo"]
        for item in walk(group):
            assert not item.flags() & Qt.ItemFlag.ItemIsUserCheckable
            assert item.data(0, Qt.ItemDataRole.CheckStateRole) is None
    # the app never takes these libraries into its own scan
    assert window._scan_result.symbol_libs == [] and window._scan_result.footprint_libs == []


def test_no_group_and_no_log_line_without_kicad_settings(make_window):
    window = make_window()
    make_window.wait_read(window)
    assert group_of(window._tree._sym_tree) is None and group_of(window._tree._fp_tree) is None
    assert "add-on" not in log_text(window).lower()


def row_of(group, nickname):
    return next(item for item in walk(group) if item.text(0) == nickname)


def test_missing_link_and_model_are_shown_and_logged_once_per_package_and_kind(make_window, tmp_path):
    third = make_kicad(tmp_path)
    put_package(
        third,
        symbol=SYMBOL_TEXT.replace('"Demo:R_0603"', '"Nowhere:R_0603"'),
        footprint=FOOTPRINT_TEXT.rstrip().removesuffix(")") + f'  (model "${{KICAD10_3RD_PARTY}}/3dmodels/{FOLDER}/gone.step")\n)\n',
    )
    window = make_window()
    make_window.wait_read(window)

    symbol_row = row_of(group_of(window._tree._sym_tree), "PCM_Demo")
    assert symbol_row.text(3) == "Missing FP"
    lines = [line.split("] ", 1)[-1] for line in log_text(window).splitlines()]
    assert sum(1 for line in lines if line.startswith("Demo Library: 1 3D model was not found")) == 1
    assert sum(1 for line in lines if line.startswith("Demo Library: 1 footprint link points")) == 1
    assert window._log._text.toPlainText().count("gone.step") == 1


def test_links_see_the_collection_and_kicads_own_libraries(make_window, tmp_path):
    third = make_kicad(tmp_path)
    put_package(third, symbol=SYMBOL_TEXT.replace('"Demo:R_0603"', '"Coll:R_0603"'))
    scan = ScanResult(footprint_libs=[FootprintLibrary("Coll", "Custom/Footprints/Coll.pretty", "Custom")])
    window = make_window([scan])
    make_window.wait_read(window)
    assert row_of(group_of(window._tree._sym_tree), "PCM_Demo").text(3) == "OK"
    assert "footprint link" not in log_text(window)


def test_links_see_kicads_stock_footprint_libraries(make_window, tmp_path):
    third = make_kicad(tmp_path)
    put_package(third, symbol=SYMBOL_TEXT.replace('"Demo:R_0603"', '"Stock:R_0603"'))
    window = make_window(stock=("Stock",))
    make_window.wait_read(window)
    assert row_of(group_of(window._tree._sym_tree), "PCM_Demo").text(3) == "OK"
    assert "footprint link" not in log_text(window)
