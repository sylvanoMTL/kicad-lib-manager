"""KiCad's add-on folder in the main window (Phase 17 plan 31; CAT-10, CAT-05, D-41).

Every test builds MainWindow on a scratch folder under tmp_path. KiCad's settings live in the per-test APPDATA that
the suite's conftest creates (nothing real is read) and the add-on folder is a tmp folder named by those settings.
The scan itself is a fake: only the background read of the add-on folder is real.
"""

import os
from pathlib import Path

import path_var_seam
import pcmfixtures
import pytest
from catalogfixtures import FOOTPRINT_TEXT, SYMBOL_TEXT
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QMessageBox

from kicad_lib_manager import library_scanner, main_window, settings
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
def make_window(qtbot, monkeypatch, tmp_path, make_project):
    def make(results=None, *, wait=True, stock=()):
        repo = tmp_path / "repo"
        make_project(repo)  # the library folder is also the KiCad project the lists are written into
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
        # The path-variable question is the Now / After dialog (D-09); the answer stays No
        make.path_var_calls = []
        path_var_seam.install(monkeypatch, make.path_var_calls, lambda: QMessageBox.StandardButton.No)
        make.repo = repo
        make.fp_dir = fp_dir
        first = queue[0] if isinstance(queue[0], ScanResult) else None
        declared = (
            ({lib.rel_path for lib in first.symbol_libs if lib.selected},
             {lib.rel_path for lib in first.footprint_libs if lib.selected})
            if first is not None else None
        )
        window = main_window.MainWindow(repo)
        qtbot.addWidget(window)
        if wait:
            qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
            if declared is not None and (declared[0] or declared[1]) and window._scan_result is first:
                # The start replaces the ticks by what the project's lists hold (D-07): the libraries the scan
                # declares ticked are ticked by hand afterwards, as the owner would
                for lib in first.symbol_libs:
                    lib.selected = lib.rel_path in declared[0]
                for lib in first.footprint_libs:
                    lib.selected = lib.rel_path in declared[1]
                window._populate_tree(first)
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


def test_generate_tables_leaves_kicad_rows_alone(make_window, tmp_path, qtbot):
    third = make_kicad(tmp_path)
    put_package(third)
    own_sym = SymbolLibrary("New", "Custom/Symbols/New.kicad_sym", "Custom", selected=True)
    own_fp = FootprintLibrary("NewFP", "Custom/Footprints/NewFP.pretty", "Custom", selected=True)
    window = make_window([ScanResult(symbol_libs=[own_sym], footprint_libs=[own_fp])])
    make_window.wait_read(window)
    assert group_of(window._tree._sym_tree) is not None

    sym_row = (
        f'  (lib (name "PCM_Demo")(type "KiCad")(uri "${{KICAD10_3RD_PARTY}}/symbols/{FOLDER}/Demo.kicad_sym")'
        '(options "")(descr "Added by Plugin and Content Manager"))\n'
    )
    fp_row = (
        f'  (lib (name "PCM_Demo")(type "KiCad")(uri "${{KICAD10_3RD_PARTY}}/footprints/{FOLDER}/Demo.pretty")'
        '(options "")(descr "Added by Plugin and Content Manager"))\n'
    )
    repo = make_window.repo
    (repo / "sym-lib-table").write_text(f"(sym_lib_table\n  (version 7)\n{sym_row})\n", encoding="utf-8", newline="")
    (repo / "fp-lib-table").write_text(f"(fp_lib_table\n  (version 7)\n{fp_row})\n", encoding="utf-8", newline="")

    window._on_generate()
    qtbot.waitUntil(lambda: not window._path_var_busy, timeout=30000)

    sym_table = (repo / "sym-lib-table").read_text(encoding="utf-8")
    fp_table = (repo / "fp-lib-table").read_text(encoding="utf-8")
    assert sym_row in sym_table and fp_row in fp_table
    # KiCad's rows are the only rows of these libraries, and the app's own library was written beside them
    assert sym_table.count('(name "PCM_Demo")') == 1 and fp_table.count('(name "PCM_Demo")') == 1
    assert '(name "New")' in sym_table and '(name "NewFP")' in fp_table
    assert "Removed from" not in log_text(window)


def test_group_follows_rescan(make_window, tmp_path, qtbot):
    third = make_kicad(tmp_path)
    put_package(third)
    window = make_window()
    make_window.wait_read(window)
    assert group_of(window._tree._sym_tree).childCount() == 1

    put_package(third, "com_github_acme_second")
    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None and window._addon_read is None, timeout=30000)
    assert make_window.scans == 2
    group = group_of(window._tree._sym_tree)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["com_github_acme_second", "Demo Library"]


def test_a_late_answer_is_dropped(make_window, tmp_path):
    from kicad_lib_manager.models import AddonScan

    put_package(make_kicad(tmp_path))
    window = make_window()
    make_window.wait_read(window)
    before = group_of(window._tree._sym_tree)
    assert before is not None

    window._on_addons_read(window._addon_seq - 1, AddonScan(tmp_path, "PCM_"))
    assert group_of(window._tree._sym_tree) is before

    window._closing = True
    window._on_addons_read(window._addon_seq, AddonScan(tmp_path, "PCM_"))
    assert group_of(window._tree._sym_tree) is before


# -- After a KiCad-way job of the catalog window (plan 17-36; D-38, D-46) -------------------------------------


def catalog_services():
    """The catalog window's services without Git, network or KiCad's real folders (KiCad is read from the test's APPDATA)."""
    from dataclasses import replace

    from kicad_lib_manager.catalog.ops import NetStatus
    from kicad_lib_manager.models import Issue, Severity
    from kicad_lib_manager.widgets import catalog_dialog as cd

    missing = NetStatus(None, None, Issue(Severity.ERROR, "git.not_found", "Git was not found."), None)
    return replace(
        cd.CatalogServices(),
        net_status=lambda root: missing,
        clean_staging=lambda root: [],
        current_path_vars=lambda **kw: {},
        size_on_disk=lambda folder: 1,
        check_updates=lambda *a, **kw: {},
    )


def test_kicad_way_job_re_reads_the_group(make_window, tmp_path, qtbot, monkeypatch):
    from kicad_lib_manager.widgets.catalog_dialog import CatalogOutcome

    monkeypatch.setattr(main_window, "CATALOG_SERVICES", catalog_services(), raising=False)
    third = make_kicad(tmp_path)
    put_package(third)
    window = make_window()
    make_window.wait_read(window)
    window._open_catalog()
    dialog = window._catalog
    seen, questions, rescans = [], [], []
    real = dialog.set_finishing
    monkeypatch.setattr(dialog, "set_finishing", lambda on: seen.append(bool(on)) or real(on))
    monkeypatch.setattr(window, "_question", lambda *a: questions.append(a) or QMessageBox.StandardButton.No)
    monkeypatch.setattr(window, "_exec_path_var_dialog", lambda dialog: questions.append(("dialog",)) or False)
    monkeypatch.setattr(window, "_start_catalog_rescan", lambda followup: rescans.append(followup))
    monkeypatch.setattr(window, "_sync_path_vars", lambda *a, **kw: questions.append(("sync",)))
    scans = make_window.scans

    put_package(third, "com_github_acme_second")  # what KiCad's add-on folder holds after the job
    dialog.job_finished.emit(CatalogOutcome("add", IDENTIFIER, "Demo Library", True, where="kicad"))
    assert not dialog.is_finishing() and not window._refreshing  # no hold (finding 4)
    qtbot.waitUntil(lambda: window._addon_read is None and dialog.message_area().busy_text() == "", timeout=30000)

    group = group_of(window._tree._sym_tree)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["com_github_acme_second", "Demo Library"]
    assert seen == []  # the catalog window was never put into its finishing state
    assert questions == [] and rescans == [] and make_window.scans == scans  # no question, no rescan of the collection
    assert window._catalog_followup is None and not window._refreshing and not window._refresh_overlay.isVisible()

    # a failed or stopped KiCad-way job changes nothing: no read, no finishing state
    seen.clear()
    reads = []
    monkeypatch.setattr(window, "_start_addon_read", lambda *a, **kw: reads.append(a))
    dialog.job_finished.emit(CatalogOutcome("update", IDENTIFIER, "Demo Library", False, where="kicad"))
    assert seen == [] and reads == []


# -- The startup check of KiCad's add-on list (plan 17-36; CAT-07, D-49) ----------------------------------------

SPARKFUN = "com.github.sparkfun.sparkfun-kicad-libraries"


def sparkfun(version: str) -> dict:
    return pcmfixtures.make_package(SPARKFUN, name="SparkFun", version=version, sha256="0" * 64)


def index_with(*packages, issue=None):
    import json

    from kicad_lib_manager.catalog import addons

    listings = addons.parse_packages(json.dumps({"packages": list(packages)}).encode("utf-8"))
    return addons.IndexRead(tuple(listings), issue, bool(issue is not None and listings), "")


def snapshot(*folders: Path) -> dict:
    """Every file under the folders with its size and modification time."""
    found = {}
    for folder in folders:
        for path in Path(folder).rglob("*"):
            if path.is_file():
                info = path.stat()
                found[path] = (info.st_size, info.st_mtime_ns)
    return found


def test_startup_check_of_kicads_list(make_window, tmp_path, qtbot, monkeypatch, make_project):
    from kicad_lib_manager.catalog import addons
    from kicad_lib_manager.models import Issue, Severity

    third = tmp_path / "3rdparty"
    kicad_base = Path(os.environ["APPDATA"]) / "kicad"
    entry = pcmfixtures.installed_entry(sparkfun("1.0"), "1.0")
    config = pcmfixtures.make_kicad_config(kicad_base, "10.0", third_party=third, installed=[entry])
    reads, answer = [], {"index": index_with(sparkfun("1.1"))}

    def read_index(*, cache_file, **kw):  # the kept copy is the published one: no network (D-36)
        reads.append(cache_file)
        return answer["index"]

    monkeypatch.setattr(addons, "read_index", read_index)
    repo = make_project(tmp_path / "repo")
    before = snapshot(repo, config, third)
    window = make_window()
    line = "1 library from KiCad's add-on list has an update: SparkFun"
    qtbot.waitUntil(lambda: line in log_text(window) and window._addon_check is None, timeout=30000)
    assert log_text(window).count(line) == 1
    assert window._act_catalog.text() == f"{main_window.CATALOG_TEXT} (1 update)"
    assert reads and all(path == settings.addon_index_file() for path in reads)
    assert snapshot(repo, config, third) == before  # nothing in the collection or KiCad's folders is written (D-49)

    # the menu counts the git updates of catalog libraries and the KiCad-list updates together
    monkeypatch.setattr(main_window.catalog_status, "update_count", lambda states, mf: len(states))
    window._apply_catalog_states({"Acme": None})
    assert window._act_catalog.text() == f"{main_window.CATALOG_TEXT} (2 updates)"
    window._apply_catalog_states({})
    assert window._act_catalog.text() == f"{main_window.CATALOG_TEXT} (1 update)"

    # a pinned package adds nothing (D-40)
    pinned = pcmfixtures.installed_entry(sparkfun("1.0"), "1.0", pinned=True)
    pcmfixtures.make_kicad_config(kicad_base, "10.0", third_party=third, installed=[pinned])
    window._start_addon_check()
    qtbot.waitUntil(lambda: window._addon_check is None, timeout=30000)
    assert window._act_catalog.text() == main_window.CATALOG_TEXT and log_text(window).count(line) == 1

    # KiCad's list cannot be read and no copy is kept: silent, no line, no count
    pcmfixtures.make_kicad_config(kicad_base, "10.0", third_party=third, installed=[entry])
    answer["index"] = addons.IndexRead((), Issue(Severity.ERROR, "addons.unreadable", addons.OFFLINE_TEXT), False, "")
    shown = log_text(window)
    window._start_addon_check()
    qtbot.waitUntil(lambda: window._addon_check is None, timeout=30000)
    assert log_text(window) == shown and window._act_catalog.text() == main_window.CATALOG_TEXT


def test_kicad_way_update_recounts_the_menu(make_window, tmp_path, qtbot, monkeypatch):
    """After a KiCad-way job the list is checked again: the menu returns to its plain text once the update is in."""
    from kicad_lib_manager.catalog import addons
    from kicad_lib_manager.widgets.catalog_dialog import CatalogOutcome

    monkeypatch.setattr(main_window, "CATALOG_SERVICES", catalog_services(), raising=False)
    third = tmp_path / "3rdparty"
    kicad_base = Path(os.environ["APPDATA"]) / "kicad"
    pcmfixtures.make_kicad_config(kicad_base, "10.0", third_party=third, installed=[pcmfixtures.installed_entry(sparkfun("1.0"), "1.0")])
    monkeypatch.setattr(addons, "read_index", lambda *, cache_file, **kw: index_with(sparkfun("1.1")))
    window = make_window()
    qtbot.waitUntil(lambda: window._act_catalog.text() == f"{main_window.CATALOG_TEXT} (1 update)", timeout=30000)
    window._open_catalog()
    shown = log_text(window)

    pcmfixtures.make_kicad_config(kicad_base, "10.0", third_party=third, installed=[pcmfixtures.installed_entry(sparkfun("1.1"), "1.1")])
    window._catalog.job_finished.emit(CatalogOutcome("update", SPARKFUN, "SparkFun", True, where="kicad"))
    qtbot.waitUntil(lambda: window._act_catalog.text() == main_window.CATALOG_TEXT, timeout=30000)
    qtbot.waitUntil(lambda: not window._catalog.is_finishing() and window._addon_check is None, timeout=30000)
    assert "KiCad's add-on list" not in log_text(window)[len(shown):]  # the recount after a job is quiet


def test_kicad_way_job_does_not_hold_the_window(make_window, tmp_path, qtbot, monkeypatch):
    """Finding 4 (17-38): after a KiCad-way job the catalog window carries on; a busy line says what still waits."""
    import threading

    from kicad_lib_manager.widgets import catalog_dialog as cd
    from kicad_lib_manager.widgets.catalog_dialog import CatalogOutcome

    monkeypatch.setattr(main_window, "CATALOG_SERVICES", catalog_services(), raising=False)
    third = make_kicad(tmp_path)
    put_package(third)
    window = make_window()
    make_window.wait_read(window)
    window._open_catalog()
    dialog = window._catalog
    finishing = []
    real_finishing = dialog.set_finishing
    monkeypatch.setattr(dialog, "set_finishing", lambda on: finishing.append(bool(on)) or real_finishing(on))
    gate = threading.Event()
    real_scan = main_window.scan_addons

    def held(*args, **kwargs):
        gate.wait(10)
        return real_scan(*args, **kwargs)

    monkeypatch.setattr(main_window, "scan_addons", held)
    dialog.job_finished.emit(CatalogOutcome("add", IDENTIFIER, "Demo Library", True, where="kicad"))
    area = dialog.message_area()
    assert not dialog.is_finishing() and True not in finishing
    assert area.busy_text() == cd.ADDON_REFRESH_TEXT == "Refreshing the KiCad add-ons list in the main window..."
    assert area.busy_bar().isVisibleTo(dialog) and area.busy_bar().maximum() == 0  # indeterminate
    assert dialog._action_block(kicad=True) is None  # the KiCad-way buttons are not held
    assert dialog._add_url_btn.isEnabled() or dialog._add_url_btn.toolTip() != cd.FINISHING_TIP
    gate.set()
    qtbot.waitUntil(lambda: window._addon_read is None and dialog.message_area().busy_text() == "", timeout=30000)
    group = group_of(window._tree._sym_tree)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["Demo Library"]

    # a read that fails takes the busy line away too
    def broken(*args, **kwargs):
        raise RuntimeError("the add-on folder could not be read")

    monkeypatch.setattr(main_window, "scan_addons", broken)
    dialog.job_finished.emit(CatalogOutcome("remove", IDENTIFIER, "Demo Library", True, where="kicad"))
    qtbot.waitUntil(lambda: window._addon_read is None and dialog.message_area().busy_text() == "", timeout=30000)
    # a failed or stopped job starts no read and shows no busy line
    reads = []
    monkeypatch.setattr(window, "_start_addon_read", lambda *a, **kw: reads.append(a))
    dialog.job_finished.emit(CatalogOutcome("update", IDENTIFIER, "Demo Library", False, where="kicad"))
    assert reads == [] and dialog.message_area().busy_text() == "" and True not in finishing


# ── The reuse of the add-on folder read (quick task 261130-to4) ───────────────────────────────────────────────


class LibraryReads:
    """Counts the symbol and footprint files read inside one add-on folder."""

    def __init__(self, monkeypatch, third: Path):
        from kicad_lib_manager import kicad_files

        self.symbols = 0
        self.footprints = 0
        self.parses = 0
        root = str(third)
        real_source, real_parse, real_symbol = kicad_files.read_source, kicad_files.parse, library_scanner._symbol_file_facts

        def source(path):
            if str(path).startswith(root):
                self.footprints += 1
            return real_source(path)

        def parse(*args, **kwargs):
            self.parses += 1
            return real_parse(*args, **kwargs)

        def symbol(path):
            if str(path).startswith(root):
                self.symbols += 1
            return real_symbol(path)

        monkeypatch.setattr(kicad_files, "read_source", source)
        monkeypatch.setattr(kicad_files, "parse", parse)
        monkeypatch.setattr(library_scanner, "_symbol_file_facts", symbol)

    def counts(self):
        return (self.symbols, self.footprints, self.parses)


def test_a_second_read_with_nothing_changed_reads_no_file(make_window, tmp_path, monkeypatch):
    third = make_kicad(tmp_path)
    put_package(third)
    window = make_window()
    make_window.wait_read(window)
    cache = window._addon_cache
    before = snapshot(third)

    reads = LibraryReads(monkeypatch, third)
    window._start_addon_read()
    make_window.wait_read(window)

    assert reads.counts() == (0, 0, 0)
    assert window._addon_cache is cache
    group = group_of(window._tree._sym_tree)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["Demo Library"]
    assert row_of(group, "PCM_Demo") is not None
    assert snapshot(third) == before


def test_a_new_package_is_the_only_one_read_again(make_window, tmp_path, monkeypatch):
    third = make_kicad(tmp_path)
    put_package(third)
    window = make_window()
    make_window.wait_read(window)

    put_package(third, "com_github_acme_second")
    reads = LibraryReads(monkeypatch, third)
    window._start_addon_read()
    make_window.wait_read(window)

    assert reads.counts() == (1, 1, 0)
    group = group_of(window._tree._sym_tree)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["com_github_acme_second", "Demo Library"]


def test_a_collection_change_flips_a_link_without_reading_a_file(make_window, tmp_path, monkeypatch, qtbot):
    third = make_kicad(tmp_path)
    put_package(third, symbol=SYMBOL_TEXT.replace('"Demo:R_0603"', '"Coll:R_0603"'))
    collection = ScanResult(footprint_libs=[FootprintLibrary("Coll", "Custom/Footprints/Coll.pretty", "Custom")])
    window = make_window([ScanResult(), collection])
    make_window.wait_read(window)
    assert row_of(group_of(window._tree._sym_tree), "PCM_Demo").text(3) == "Missing FP"

    reads = LibraryReads(monkeypatch, third)
    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None and window._addon_read is None, timeout=30000)

    assert make_window.scans == 2
    assert row_of(group_of(window._tree._sym_tree), "PCM_Demo").text(3) == "OK"
    assert reads.counts() == (0, 0, 0)


# ── The kept read of the add-on folder across app starts (quick task 261201-eao) ──────────────────────────────


def group_rows(window) -> list:
    """(name, status) of every row under the add-ons group of both trees."""
    rows = []
    for tree in (window._tree._sym_tree, window._tree._fp_tree):
        rows.append([(item.text(0), item.text(3)) for item in walk(group_of(tree))])
    return rows


def kept_file(third: Path) -> Path:
    return settings.addon_read_store_file(settings.scan_cache_folder(), third)


def test_a_second_start_reads_no_add_on_file(make_window, tmp_path, monkeypatch):
    third = make_kicad(tmp_path)
    put_package(third)
    before = snapshot(third)
    first = make_window()
    make_window.wait_read(first)

    kept = kept_file(third)
    assert kept.is_file()
    assert kept.parent == settings.scan_cache_file(make_window.repo).parent
    assert Path(settings.get_settings().fileName()).resolve().parent in kept.resolve().parents
    for outside in (third, make_window.repo, Path(os.environ["APPDATA"]) / "kicad"):
        assert outside.resolve() not in kept.resolve().parents
    rows = group_rows(first)
    first.close()

    reads = LibraryReads(monkeypatch, third)
    second = make_window()
    make_window.wait_read(second)

    assert reads.counts() == (0, 0, 0)
    assert second._addon_cache is not first._addon_cache
    assert group_rows(second) == rows
    assert snapshot(third) == before


def test_a_corrupt_kept_read_is_ignored_and_written_again(make_window, tmp_path, monkeypatch, qtbot):
    from kicad_lib_manager import scan_cache

    third = make_kicad(tmp_path)
    put_package(third)
    first = make_window()
    make_window.wait_read(first)
    first.close()
    kept = kept_file(third)
    kept.write_text("{ this is not json", encoding="utf-8")

    reads = LibraryReads(monkeypatch, third)
    with qtbot.captureExceptions() as exceptions:
        second = make_window()
        make_window.wait_read(second)

    assert exceptions == []
    group = group_of(second._tree._sym_tree)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["Demo Library"]
    assert row_of(group, "PCM_Demo") is not None
    assert reads.counts() == (1, 1, 0)
    assert "Reading KiCad's add-on folder failed" not in log_text(second)
    assert scan_cache.load_addon_store(kept, third, library_scanner.AddonReadCache()) is True


def test_a_package_changed_between_starts_is_the_only_one_read(make_window, tmp_path, monkeypatch):
    third = make_kicad(tmp_path)
    put_package(third)
    put_package(third, "com_github_acme_second")
    first = make_window()
    make_window.wait_read(first)
    first.close()

    put_package(third, "com_github_acme_second", footprint=FOOTPRINT_TEXT + "\n\n")
    reads = LibraryReads(monkeypatch, third)
    second = make_window()
    make_window.wait_read(second)

    assert reads.counts() == (1, 1, 0)
    group = group_of(second._tree._sym_tree)
    assert [group.child(i).text(0) for i in range(group.childCount())] == ["com_github_acme_second", "Demo Library"]
