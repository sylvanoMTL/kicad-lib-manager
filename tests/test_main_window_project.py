"""Generate Tables writes the library lists of the KiCad project in the Destination box, never KiCad's global lists.

Offscreen MainWindow tests (Phase 18). The harness never touches the owner's machine: QSettings is redirected,
the scan, KiCad detection, the library folder, KiCad's config folder and the process list are replaced before
the window exists, and no dialog is ever opened.
"""

import os
import shutil
import types
from pathlib import Path

import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QComboBox, QLabel, QMessageBox

from kicad_lib_manager import kicad_project, library_scanner, main_window, settings
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.plan import InstallResult
from kicad_lib_manager.models import (
    AddonPackage, AddonScan, FootprintLibrary, FootprintRef, ScanResult, Severity, SymbolLibrary,
)
from kicad_lib_manager.widgets.log_panel import COLORS


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(tmp_path / "qsettings"))
    file_name = Path(settings.get_settings().fileName()).resolve()
    assert tmp_path.resolve() in file_name.parents


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, make_project):
    def make(scan, *, project_name="board", remember=True):
        library = tmp_path / "library"
        library.mkdir(parents=True, exist_ok=True)
        fp_dir = tmp_path / "kicad_fp"
        fp_dir.mkdir(exist_ok=True)
        # KiCad's config: one version folder with kicad_common.json and the global lists, bytes known
        config_base = tmp_path / "kicad_cfg"
        global_folder = config_base / "10.0"
        global_folder.mkdir(parents=True, exist_ok=True)
        (global_folder / "kicad_common.json").write_text('{"environment": {"vars": null}}\n', encoding="utf-8")
        (global_folder / "sym-lib-table").write_bytes(b"(sym_lib_table\r\n  (version 7)\r\n)\r\n")
        (global_folder / "fp-lib-table").write_bytes(b"(fp_lib_table\r\n  (version 7)\r\n)\r\n")
        make.global_folder = global_folder
        make.project = make_project(tmp_path / "board", project_name, remember=remember)

        def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None,
                      prefixes=None):
            return scan

        def fake_sync(repo_root, **kwargs):
            kwargs.setdefault("running", lambda: [])
            return library_scanner.sync_kicad_path_vars(
                repo_root, **kwargs, config_base=config_base, backup_root=tmp_path / "backups",
            )

        monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
        monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
        monkeypatch.setattr(main_window, "scan_all", fake_scan)
        monkeypatch.setattr(main_window, "sync_kicad_path_vars", fake_sync)
        monkeypatch.setattr(main_window, "kicad_running", lambda: [])
        make.questions = []

        def fake_question(self, *args):
            make.questions.append(args)
            return QMessageBox.StandardButton.No

        monkeypatch.setattr(main_window.MainWindow, "_question", fake_question)
        declared_sym = {lib.rel_path for lib in scan.symbol_libs if lib.selected}
        declared_fp = {lib.rel_path for lib in scan.footprint_libs if lib.selected}
        window = main_window.MainWindow(library)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        # The start replaces the ticks by what the project's lists hold (D-07): the libraries the scan declares
        # ticked are ticked by hand afterwards, as the owner would
        if declared_sym or declared_fp:
            for lib in scan.symbol_libs:
                lib.selected = lib.rel_path in declared_sym
            for lib in scan.footprint_libs:
                lib.selected = lib.rel_path in declared_fp
            window._populate_tree(scan)
        return window

    make.global_folder = None
    make.project = None
    make.questions = []
    return make


def ticked_scan() -> ScanResult:
    return ScanResult(
        symbol_libs=[SymbolLibrary("New", "Custom/Symbols/New.kicad_sym", "Custom", selected=True)],
        footprint_libs=[FootprintLibrary("NewFP", "Custom/Footprints/NewFP.pretty", "Custom", selected=True)],
    )


def log_text(window) -> str:
    return window._log._text.toPlainText()


def line_of(window, text: str) -> str:
    return next(line for line in window._log._text.toHtml().splitlines() if text in line)


def settle(qtbot, window):
    qtbot.waitUntil(lambda: not window._path_var_busy, timeout=30000)


def folder_state(folder: Path) -> dict[str, tuple[bytes, int]]:
    return {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sorted(folder.iterdir()) if path.is_file()
    }


def test_generate_writes_the_picked_project(qtbot, make_window):
    window = make_window(ticked_scan())
    project = make_window.project
    window._dest_combo.setEditText(str(project))

    window._on_generate()
    settle(qtbot, window)

    sym = (project / "sym-lib-table").read_text(encoding="utf-8")
    fp = (project / "fp-lib-table").read_text(encoding="utf-8")
    assert '(uri "${KICAD_LIB_GITHUB}/Custom/Symbols/New.kicad_sym")' in sym
    assert '(uri "${KICAD_LIB_GITHUB}/Custom/Footprints/NewFP.pretty")' in fp
    lines = [line.split("] ", 1)[-1] for line in log_text(window).splitlines()]
    start = lines.index("Generating the library lists of board (1 symbol and 1 footprint library)...")
    done = lines.index("Wrote the library lists of board: 1 symbol and 1 footprint library.")
    assert start < done
    assert COLORS["success"].lower() in line_of(window, "Wrote the library lists of board").lower()

    # nothing changed the second time
    window._on_generate()
    settle(qtbot, window)
    assert "The library lists of board are already up to date: 1 symbol and 1 footprint library." in log_text(window)
    # the library folder and KiCad's global lists were not written
    assert not (make_window.global_folder / "sym-lib-table_backup_1").exists()
    assert (make_window.global_folder / "sym-lib-table").read_bytes() == b"(sym_lib_table\r\n  (version 7)\r\n)\r\n"


def test_generate_names_the_project_not_the_folder_in_both_lines(qtbot, make_window):
    window = make_window(ticked_scan(), project_name="My Board")
    window._dest_combo.setEditText(str(make_window.project))

    window._on_generate()
    settle(qtbot, window)

    text = log_text(window)
    assert "Generating the library lists of My Board (1 symbol and 1 footprint library)..." in text
    assert "Wrote the library lists of My Board: 1 symbol and 1 footprint library." in text


def test_generate_accepts_the_path_of_the_kicad_pro_file(qtbot, make_window):
    window = make_window(ticked_scan())
    window._dest_combo.setEditText(f'"{make_window.project / "board.kicad_pro"}"')

    window._on_generate()
    settle(qtbot, window)

    assert (make_window.project / "sym-lib-table").is_file()


def test_generate_refuses_kicads_global_folder(qtbot, make_window):
    window = make_window(ticked_scan())
    folder = make_window.global_folder
    before = folder_state(folder)
    window._dest_combo.setEditText(str(folder))

    window._on_generate()

    text = "KiCad's global library lists are not written. Pick a KiCad project."
    assert text in log_text(window)
    assert COLORS["error"].lower() in line_of(window, text).lower()
    assert folder_state(folder) == before  # bytes and modification times
    assert sorted(path.name for path in folder.iterdir()) == ["fp-lib-table", "kicad_common.json", "sym-lib-table"]
    assert make_window.questions == []
    assert "Generating the library lists" not in log_text(window)


def test_generate_refuses_a_folder_without_a_project(qtbot, make_window, tmp_path):
    window = make_window(ticked_scan())
    plain = tmp_path / "plain"
    plain.mkdir()
    window._dest_combo.setEditText(str(plain))

    window._on_generate()

    assert "This folder is not a KiCad project (no .kicad_pro). Pick a project." in log_text(window)
    assert list(plain.iterdir()) == []
    assert make_window.questions == []


def test_generate_refuses_several_projects(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    many = make_project(tmp_path / "many", "alpha")
    (many / "beta.kicad_pro").write_text("{}\n", encoding="utf-8")
    window._dest_combo.setEditText(str(many))

    window._on_generate()

    assert (
        "This folder holds several KiCad projects: alpha, beta. Press Browse... and pick the one you mean."
        in log_text(window)
    )
    assert sorted(path.name for path in many.iterdir()) == ["alpha.kicad_pro", "beta.kicad_pro"]
    assert make_window.questions == []


def test_generate_refuses_a_missing_folder_and_a_blank_box(qtbot, make_window, tmp_path):
    window = make_window(ticked_scan())
    gone = tmp_path / "gone"
    window._dest_combo.setEditText(str(gone))
    window._on_generate()
    assert f"The folder {gone} does not exist. Press Browse... and pick a KiCad project." in log_text(window)
    assert not gone.exists()

    window._dest_combo.setEditText("  ")
    window._on_generate()
    assert kicad_project.NO_PROJECT_TEXT in log_text(window)
    assert make_window.questions == []


def test_generate_with_nothing_ticked_writes_nothing(qtbot, make_window):
    scan = ScanResult(
        symbol_libs=[SymbolLibrary("New", "Custom/Symbols/New.kicad_sym", "Custom")],
        footprint_libs=[FootprintLibrary("NewFP", "Custom/Footprints/NewFP.pretty", "Custom")],
    )
    window = make_window(scan)
    window._dest_combo.setEditText(str(make_window.project))

    window._on_generate()

    assert "No libraries selected." in log_text(window)
    assert [path.name for path in make_window.project.iterdir()] == ["board.kicad_pro"]
    assert make_window.questions == []


def test_a_refusal_is_returned_as_its_issue(qtbot, make_window):
    window = make_window(ticked_scan())
    window._dest_combo.setEditText(str(make_window.global_folder))
    issues = window._on_generate()
    assert [(issue.code, issue.severity) for issue in issues] == [("generate.global_folder", Severity.ERROR)]
    assert os.path.isdir(make_window.global_folder)


def put_lock(project: Path) -> Path:
    import json

    lock = project / "~board.kicad_pro.lck"
    lock.write_text(json.dumps({"username": "me", "hostname": "PC1"}), encoding="utf-8")
    return lock


def test_generate_refuses_an_open_project(qtbot, make_window, monkeypatch):
    window = make_window(ticked_scan())
    project = make_window.project
    lock = put_lock(project)
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    monkeypatch.setattr(kicad_project, "process_check", lambda: ["kicad"])
    window._dest_combo.setEditText(str(project))
    before = folder_state(project)

    window._on_generate()

    assert kicad_project.PROJECT_OPEN_TEXT in log_text(window)
    assert COLORS["warning"].lower() in line_of(window, kicad_project.PROJECT_OPEN_TEXT).lower()
    assert folder_state(project) == before  # no list, no backup, and the lock is left alone
    assert lock.exists()
    assert make_window.questions == []

    # KiCad closed: the stale lock is left in place and the same Generate writes
    monkeypatch.setattr(kicad_project, "process_check", lambda: [])
    window._on_generate()
    settle(qtbot, window)
    assert (project / "sym-lib-table").is_file()
    assert lock.exists()
    assert "Wrote the library lists of board" in log_text(window)


def test_generate_refuses_when_the_process_list_cannot_be_read(qtbot, make_window, monkeypatch):
    window = make_window(ticked_scan())
    project = make_window.project
    put_lock(project)
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    monkeypatch.setattr(kicad_project, "process_check", lambda: None)
    window._dest_combo.setEditText(str(project))

    window._on_generate()

    assert kicad_project.CHECK_FAILED_TEXT in log_text(window)
    assert not (project / "sym-lib-table").exists()
    assert make_window.questions == []


@pytest.mark.parametrize("answer", [[], ["kicad"], "raises"])
def test_generate_shows_a_busy_cursor_while_the_project_check_runs(qtbot, make_window, monkeypatch, answer):
    """A9a: the synchronous project check runs under a wait cursor that is always given back."""
    from PySide6.QtWidgets import QApplication

    window = make_window(ticked_scan())
    project = make_window.project
    put_lock(project)
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    seen = []

    def check():
        cursor = QApplication.overrideCursor()
        seen.append(None if cursor is None else cursor.shape())
        if answer == "raises":
            raise RuntimeError("process list broke")
        return answer

    monkeypatch.setattr(kicad_project, "process_check", check)
    window._dest_combo.setEditText(str(project))
    before = folder_state(project)

    if answer == "raises":
        with pytest.raises(RuntimeError):
            window._on_generate()
    else:
        window._on_generate()
        settle(qtbot, window)

    assert seen == [Qt.CursorShape.WaitCursor]
    assert QApplication.overrideCursor() is None
    if answer == ["kicad"]:
        assert folder_state(project) == before  # refused, nothing written
    elif answer == []:
        assert (project / "sym-lib-table").is_file()


# -- Removed rows (TBL-05, D-10, D-11) ------------------------------------------------------

def _lines(window) -> list[str]:
    return [line.split("] ", 1)[-1] for line in log_text(window).splitlines()]


def _managed_row(name: str, rel: str) -> str:
    return f'  (lib (name "{name}")(type "KiCad")(uri "${{KICAD_LIB_GITHUB}}/{rel}")(options "")(descr ""))\n'


KIPRJMOD_ROW = '  (lib (name "Local")(type "KiCad")(uri "${KIPRJMOD}/local.kicad_sym")(options "")(descr "mine"))\n'
PCM_ROW = (
    '  (lib (name "PCM_Foo")(type "KiCad")(uri "${KICAD10_3RD_PARTY}/symbols/foo/Foo.kicad_sym")'
    '(options "")(descr "from KiCad"))\n'
)
USER_G_ROW = '  (lib (name "G")(type "KiCad")(uri "/somewhere/else/G.kicad_sym")(options "")(descr "mine too"))\n'


def test_generate_names_removed_libraries(qtbot, make_window):
    scan = ScanResult(
        symbol_libs=[
            SymbolLibrary("New", "Custom/Symbols/New.kicad_sym", "Custom", selected=True),
            SymbolLibrary("U", "Custom/Symbols/U.kicad_sym", "Custom", selected=False),
        ],
        footprint_libs=[FootprintLibrary("NewFP", "Custom/Footprints/NewFP.pretty", "Custom", selected=True)],
    )
    window = make_window(scan)
    project = make_window.project
    old = (
        "(sym_lib_table\n  (version 7)\n"
        + KIPRJMOD_ROW
        + _managed_row("U", "Custom/Symbols/U.kicad_sym")
        + PCM_ROW
        + _managed_row("G", "Custom/Symbols/G.kicad_sym")
        + USER_G_ROW
        + ")\n"
    ).encode("utf-8")
    (project / "sym-lib-table").write_bytes(old)
    window._dest_combo.setEditText(str(project))

    window._on_generate()
    settle(qtbot, window)

    text = (project / "sym-lib-table").read_text(encoding="utf-8")
    # the managed rows of U and G are gone; the three other rows are byte for byte there, in their order
    assert "Custom/Symbols/U.kicad_sym" not in text
    assert "${KICAD_LIB_GITHUB}/Custom/Symbols/G.kicad_sym" not in text
    kept = [line + "\n" for line in text.splitlines() if line in (KIPRJMOD_ROW.rstrip("\n"), PCM_ROW.rstrip("\n"), USER_G_ROW.rstrip("\n"))]
    assert kept == [KIPRJMOD_ROW, PCM_ROW, USER_G_ROW]
    assert '(uri "${KICAD_LIB_GITHUB}/Custom/Symbols/New.kicad_sym")' in text
    # the numbered backup holds the old file
    assert (project / "sym-lib-table_backup_1").read_bytes() == old

    unticked = "Removed 1 symbol library from the library lists of board because it is not ticked: U."
    gone = (
        "Removed 1 symbol library from the library lists of board because it is no longer in your collection: G. "
        "Parts from it stop loading in this project."
    )
    lines = _lines(window)
    start = lines.index("Generating the library lists of board (1 symbol and 1 footprint library)...")
    backup = lines.index("Backed up sym-lib-table -> sym-lib-table_backup_1")
    removed_info = lines.index(unticked)
    removed_gone = lines.index(gone)
    done = lines.index("Wrote the library lists of board: 1 symbol and 1 footprint library.")
    assert start < backup < removed_info < removed_gone < done
    assert COLORS["info"].lower() in line_of(window, unticked).lower()
    assert COLORS["warning"].lower() in line_of(window, "no longer in your collection").lower()


def test_nothing_ticked_changes_nothing(qtbot, make_window):
    scan = ScanResult(
        symbol_libs=[SymbolLibrary("U", "Custom/Symbols/U.kicad_sym", "Custom", selected=False)],
        footprint_libs=[FootprintLibrary("UFP", "Custom/Footprints/UFP.pretty", "Custom", selected=False)],
    )
    window = make_window(scan)
    project = make_window.project
    (project / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + _managed_row("U", "Custom/Symbols/U.kicad_sym") + ")\n", encoding="utf-8",
    )
    window._dest_combo.setEditText(str(project))
    before = folder_state(project)

    window._on_generate()

    assert "No libraries selected." in log_text(window)
    assert not any("Removed " in line for line in _lines(window))
    assert folder_state(project) == before  # the list keeps its bytes and no backup file appears
    assert not list(project.glob("*_backup_*"))
    assert make_window.questions == []


# -- The split warning, the shadowing line and the order of the Generate report (D-08, D-12) ---------------

SHADOW_ROW = (
    '  (lib (name "New")(type "KiCad")(uri "${KICAD_SYMBOL_DIR}/New.kicad_sym")(options "")(descr "global"))\n'
)


def _split_and_removed_scan() -> ScanResult:
    return ScanResult(
        symbol_libs=[
            SymbolLibrary("New", "Custom/Symbols/New.kicad_sym", "Custom", selected=True),
            SymbolLibrary("U", "Custom/Symbols/U.kicad_sym", "Custom", selected=False),
            SymbolLibrary(
                "S2", "Custom/Symbols/S2.kicad_sym", "Custom", selected=False,
                footprint_refs=[FootprintRef("SplitFP", "x")],
            ),
        ],
        footprint_libs=[
            FootprintLibrary("NewFP", "Custom/Footprints/NewFP.pretty", "Custom", selected=True),
            FootprintLibrary("SplitFP", "Custom/Footprints/SplitFP.pretty", "Custom", selected=True),
        ],
    )


def test_generate_log_order(qtbot, make_window):
    window = make_window(_split_and_removed_scan())
    project = make_window.project
    (project / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + _managed_row("U", "Custom/Symbols/U.kicad_sym") + ")\n", encoding="utf-8",
    )
    # KiCad's global symbol list already holds a library named like one written here
    (make_window.global_folder / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + SHADOW_ROW + ")\n", encoding="utf-8",
    )
    window._dest_combo.setEditText(str(project))

    window._on_generate()
    settle(qtbot, window)

    removed = "Removed 1 symbol library from the library lists of board because it is not ticked: U."
    split = (
        "1 footprint library is listed in board without a symbol library that uses it: SplitFP. "
        "Symbol and footprint libraries belong on or off together."
    )
    wrote = "Wrote the library lists of board: 1 symbol and 2 footprint libraries."
    shadow = "KiCad's global lists also hold 1 of these libraries; this project uses its own row: New."
    lines = _lines(window)
    start = lines.index("Generating the library lists of board (1 symbol and 2 footprint libraries)...")
    per_file = lines.index("Backed up sym-lib-table -> sym-lib-table_backup_1")
    written = [i for i, line in enumerate(lines) if line.startswith("Written fp-lib-table")]
    assert written
    positions = [start, per_file, written[0], lines.index(removed), lines.index(split), lines.index(wrote), lines.index(shadow)]
    assert positions == sorted(positions) and len(set(positions)) == len(positions)
    # the checkout and path-variable steps come after the report, never inside it
    assert not [line for line in lines[positions[-1] + 1:] if line in (removed, split, wrote)]
    assert COLORS["warning"].lower() in line_of(window, split).lower()
    assert COLORS["warning"].lower() in line_of(window, shadow).lower()
    assert COLORS["success"].lower() in line_of(window, wrote).lower()
    # KiCad's global lists were only read
    assert (make_window.global_folder / "sym-lib-table").read_text(encoding="utf-8").count("New.kicad_sym") == 1
    assert not list(make_window.global_folder.glob("*_backup_*"))


def test_no_shadowing_line_when_nothing_clashes(qtbot, make_window):
    window = make_window(ticked_scan())
    window._dest_combo.setEditText(str(make_window.project))

    window._on_generate()
    settle(qtbot, window)

    assert "Wrote the library lists of board" in log_text(window)
    assert "KiCad's global lists also hold" not in log_text(window)
    assert "without a symbol library that uses" not in log_text(window)


def test_shadowing_never_blocks(qtbot, make_window):
    window = make_window(ticked_scan())
    project = make_window.project
    # KiCad's global symbol list cannot be read (a folder where the file should be)
    global_sym = make_window.global_folder / "sym-lib-table"
    global_sym.unlink()
    global_sym.mkdir()
    window._dest_combo.setEditText(str(project))

    window._on_generate()
    settle(qtbot, window)

    assert (project / "sym-lib-table").is_file() and (project / "fp-lib-table").is_file()
    assert "Wrote the library lists of board: 1 symbol and 1 footprint library." in log_text(window)
    assert "KiCad's global lists also hold" not in log_text(window)


def test_kicad_addons_are_not_written(qtbot, make_window, tmp_path):
    window = make_window(ticked_scan())
    project = make_window.project
    window._tree.set_addons(AddonScan(
        third_party=tmp_path / "3rdparty", prefix="PCM_",
        packages=[AddonPackage(
            "demo", "Demo",
            symbol_libs=[SymbolLibrary("PCM_Demo", "symbols/demo/Demo.kicad_sym", "KiCad add-ons", selected=True)],
            footprint_libs=[FootprintLibrary("PCM_Demo", "footprints/demo/PCM_Demo.pretty", "KiCad add-ons", selected=True)],
        )],
    ))
    window._dest_combo.setEditText(str(project))

    window._on_generate()
    settle(qtbot, window)

    for name in ("sym-lib-table", "fp-lib-table"):
        assert "PCM_Demo" not in (project / name).read_text(encoding="utf-8")


# -- the KiCad project box: items, Browse, the typed text (Phase 18, D-03, D-06) ------------------------------------


def box_items(window) -> list[str]:
    combo = window._dest_combo
    return [combo.itemText(i) for i in range(combo.count())]


def pick_returning(monkeypatch, answer: str) -> list[str]:
    """Replace the Browse dialog by a stand-in that records its start folder and answers answer."""
    starts: list[str] = []

    def fake(parent, start):
        starts.append(start)
        return answer

    monkeypatch.setattr(main_window, "pick_project_file", fake)
    return starts


def test_top_of_window_layout(qtbot, make_window):
    """A1: two stacked boxes, the collection above the project, each action in the box it acts on."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QGroupBox, QPushButton, QWidget

    window = make_window(ticked_scan())
    window.resize(1100, 750)
    window.show()
    qtbot.waitExposed(window)
    qtbot.wait(50)

    boxes = window.findChildren(QGroupBox)
    assert [box.title() for box in boxes] == ["Library collection", "KiCad project"]
    collection, project = window._collection_box, window._project_box
    assert boxes == [collection, project]

    def top(widget):
        return widget.mapTo(window, QPoint(0, 0)).y()

    def left(widget):
        return widget.mapTo(window, QPoint(0, 0)).x()

    def bottom(widget):
        return top(widget) + widget.height()

    assert bottom(collection) <= top(project) and bottom(project) <= top(window._tree)
    for box in (collection, project):
        assert box.width() >= window.centralWidget().width() - 40  # full width, nothing beside it

    # A7: the collection box holds only its lines, no button row
    assert collection.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly) == [
        window._root_path, window._root_source, window._root_tag, window._checkout_banner,
    ]
    assert not collection.findChildren(QPushButton)
    for widget in (window._dest_combo, window._browse_btn, window._generate_btn, window._project_row,
                   window._model_line):
        assert widget.parent() is project

    # line A directly under the box, left-aligned with it, above line B
    assert top(window._project_row) >= bottom(window._dest_combo)
    assert top(window._project_row) < top(window._model_line)
    assert left(window._project_folder) == left(window._dest_combo)
    assert left(window._generate_btn) > left(window._browse_btn) > left(window._dest_combo)

    assert not [b for b in window.findChildren(QPushButton) if b.text() == "Change Folder..."]
    assert not [label for label in window.findChildren(QLabel) if label.text() == "KiCad project:"]

    # A11, A14: the action bar sits between the KiCad project box and the trees, Import Part on its left, Rescan right after it
    bar = window._action_bar
    assert bottom(project) <= top(bar) and bottom(bar) <= top(window._tree)
    assert window._import_bar_button.parent() is bar and window._rescan_btn.parent() is bar
    assert left(window._import_bar_button) < left(window._rescan_btn)
    assert 0 <= left(window._rescan_btn) - (left(window._import_bar_button) + window._import_bar_button.width()) <= 12

    # Select All and Deselect All sit beside the Symbols heading of the trees, in that order; no Rescan or Import Part
    # button is on that row or on the Custom row
    heading = next(label for label in window._tree.findChildren(QLabel) if label.text() == "Symbols")
    heading_buttons = (window._select_all_btn, window._deselect_all_btn)
    for button in heading_buttons:
        assert button.parent() is window._tree
        assert abs((top(button) + button.height() // 2) - (top(heading) + heading.height() // 2)) <= 6
        assert left(button) > left(heading)
    assert left(heading_buttons[0]) < left(heading_buttons[1])
    assert [b.text() for b in window._tree.findChildren(QPushButton)] == ["Select All", "Deselect All"]
    sym_tree = window._tree._sym_tree
    assert all(
        sym_tree.itemWidget(sym_tree.topLevelItem(i), column) is None
        for i in range(sym_tree.topLevelItemCount()) for column in range(sym_tree.columnCount())
    )


def test_the_box_reads_kicad_project(qtbot, make_window):
    window = make_window(ticked_scan())
    combo = window._dest_combo

    assert not any(label.text() == "KiCad project:" for label in window.findChildren(QLabel))
    assert window._project_box.title() == "KiCad project"
    assert not any(label.text() == "Destination:" for label in window.findChildren(QLabel))
    assert combo.accessibleName() == "KiCad project"
    assert combo.toolTip() == (
        "The KiCad project the library lists are written into. Press Browse... or paste the project's folder."
    )
    assert combo.lineEdit().placeholderText() == "Pick a KiCad project"
    assert window._browse_btn.toolTip() == "Pick the KiCad project the library lists go into"
    assert window._browse_btn.accessibleName() == "Browse for a KiCad project"
    assert combo.sizeAdjustPolicy() == QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon


def test_browse_picks_a_project_file(qtbot, make_window, tmp_path, make_project, monkeypatch):
    window = make_window(ticked_scan())
    picked = make_project(tmp_path / "picked", "picked", remember=False)
    file = picked / "picked.kicad_pro"
    starts = pick_returning(monkeypatch, str(file))
    window._dest_combo.setEditText("")

    window._browse_btn.click()
    # the pick is resolved off the GUI thread, like a typed folder
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)

    # no project in the box: the dialog starts in the home folder, never in the library folder
    assert starts == [str(Path.home())]
    combo = window._dest_combo
    assert combo.currentText() == "picked"
    assert combo.itemData(combo.currentIndex(), Qt.ItemDataRole.UserRole) == str(file)
    assert combo.itemData(combo.currentIndex(), Qt.ItemDataRole.ToolTipRole) == str(picked)
    assert settings.load_dest_history()[0] == str(file)

    # the pick is answered and its ticks are read; the owner ticks, then presses Generate Tables
    wait_for_line(qtbot, window)
    tick(window, "New", "NewFP")
    window._on_generate()
    settle(qtbot, window)
    assert (picked / "sym-lib-table").is_file() and (picked / "fp-lib-table").is_file()
    assert "Wrote the library lists of picked" in log_text(window)

    # the next start shows the same project
    again = main_window.MainWindow(tmp_path / "library")
    qtbot.addWidget(again)
    qtbot.waitUntil(lambda: again._worker is None, timeout=30000)
    assert again._dest_combo.currentText() == "picked"

    # a second Browse starts in the project's folder; Cancel changes nothing
    starts = pick_returning(monkeypatch, "")
    history = settings.load_dest_history()
    window._browse_btn.click()
    assert starts == [str(picked)]
    assert window._dest_combo.currentText() == "picked"
    assert settings.load_dest_history() == history


def test_browse_pick_resolves_off_the_gui_thread(qtbot, make_window, tmp_path, make_project, monkeypatch):
    import threading

    from kicad_lib_manager.widgets.theme import MUTED

    window = make_window(ticked_scan())
    picked = make_project(tmp_path / "picked", "picked", remember=False)
    file = picked / "picked.kicad_pro"
    starts = pick_returning(monkeypatch, str(file))
    gate = threading.Event()
    real = kicad_project.resolve

    def held(text, folders):
        if kicad_project.clean_text(text) == str(file):
            gate.wait(10)
        return real(text, folders)

    monkeypatch.setattr(kicad_project, "resolve", held)
    history = settings.load_dest_history()
    window._dest_combo.setEditText("")

    window._browse_btn.click()

    # the pick waits for its answer: line A says so, nothing is stored and the window stays responsive
    assert starts == [str(Path.home())]
    assert window._project_state.text() == "Checking the folder..."
    assert MUTED in window._project_state.styleSheet()
    assert window._project_check is not None
    assert settings.load_dest_history() == history
    assert not window._generate_btn.isEnabled()

    gate.set()
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)

    combo = window._dest_combo
    assert combo.currentText() == "picked"
    assert combo.itemData(combo.currentIndex(), Qt.ItemDataRole.UserRole) == str(file)
    assert combo.itemData(combo.currentIndex(), Qt.ItemDataRole.ToolTipRole) == str(picked)
    assert settings.load_dest_history()[0] == str(file)
    assert window._project.name == "picked"

    # a second Browse starts in the project's folder; Cancel changes nothing
    starts = pick_returning(monkeypatch, "")
    history = settings.load_dest_history()
    window._browse_btn.click()
    assert starts == [str(picked)]
    assert window._project_check is None
    assert combo.currentText() == "picked"
    assert settings.load_dest_history() == history


def test_a_browse_pick_that_is_no_project_is_not_stored(qtbot, make_window, tmp_path, make_project, monkeypatch):
    window = make_window(ticked_scan())
    history = settings.load_dest_history()
    in_global = make_window.global_folder / "stray.kicad_pro"
    in_global.write_text("{}\n", encoding="utf-8")
    missing = tmp_path / "nowhere" / "gone.kicad_pro"
    plain = tmp_path / "plain"
    plain.mkdir()
    many = make_project(tmp_path / "many", "alpha", remember=False)
    (many / "beta.kicad_pro").write_text("{}\n", encoding="utf-8")
    kinds = [
        (str(in_global), kicad_project.GLOBAL),
        (str(missing), kicad_project.MISSING),
        (str(plain), kicad_project.NOT_A_PROJECT),
        (str(many), kicad_project.SEVERAL),
    ]

    for text, kind in kinds:
        pick_returning(monkeypatch, text)
        window._browse_btn.click()
        qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)

        assert window._project.kind == kind
        assert settings.load_dest_history() == history  # never stored
        assert window._dest_combo.currentText() == text  # stays as typed text
        assert window._project_state.full_text() == f"⚠ {kicad_project.state_line(window._project)}"
        assert not window._generate_btn.isEnabled()

    # a later start does not show any of them
    again = main_window.MainWindow(tmp_path / "library")
    qtbot.addWidget(again)
    qtbot.waitUntil(lambda: again._worker is None, timeout=30000)
    assert box_items(again) == ["board"]


def test_no_existing_tables_line_on_a_box_change(qtbot, make_window, tmp_path, make_project, monkeypatch):
    """No box change logs what a folder's table files hold: the tick read-back line says it once (finding 6a)."""
    sym_rows = {"New": "Custom/Symbols/New.kicad_sym"}
    fp_rows = {"NewFP": "Custom/Footprints/NewFP.pretty"}
    window = make_window(ticked_scan())
    listed = make_project(tmp_path / "listed", "listed", remember=False)
    write_lists(listed, sym_rows, fp_rows)
    write_lists(make_window.project, sym_rows, fp_rows)
    write_lists(make_window.global_folder, sym_rows, fp_rows)
    window._log._text.clear()

    def no_table_lines(where: str):
        text = log_text(window)
        assert "Existing sym-lib-table" not in text, where
        assert "Existing fp-lib-table" not in text, where
        assert "preserved on generate" not in text, where

    # KiCad's global folder, confirmed and activated
    confirm(window, str(make_window.global_folder))
    wait_for_line(qtbot, window)
    window._dest_combo.textActivated.emit(str(make_window.global_folder))
    wait_for_line(qtbot, window)
    no_table_lines("global folder")

    # a project that has lists
    confirm(window, str(listed))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    no_table_lines("project with lists")

    # a Browse pick
    pick_returning(monkeypatch, str(make_window.project / "board.kicad_pro"))
    window._browse_btn.click()
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    no_table_lines("browse pick")

    # a Rescan
    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    no_table_lines("rescan")

    # the start (the remembered project holds lists)
    again = main_window.MainWindow(tmp_path / "library")
    qtbot.addWidget(again)
    qtbot.waitUntil(lambda: again._worker is None, timeout=30000)
    start_text = again._log._text.toPlainText()
    assert "Existing sym-lib-table" not in start_text and "Existing fp-lib-table" not in start_text


def test_recent_items_show_name_and_folder(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    a = make_project(tmp_path / "a", "a", remember=False)
    b = make_project(tmp_path / "b", "b", remember=False)
    c = tmp_path / "c"
    c.mkdir()
    stored = [str(a / "a.kicad_pro"), str(b), str(c), str(make_window.global_folder), str(tmp_path / "gone")]
    settings.get_settings().setValue("dest_history", stored)
    before = log_text(window)

    window._populate_dest_combo()

    assert box_items(window) == ["a", "b"]
    combo = window._dest_combo
    assert [combo.itemData(i, Qt.ItemDataRole.UserRole) for i in range(2)] == [
        str(a / "a.kicad_pro"), str(b / "b.kicad_pro"),
    ]
    assert [combo.itemData(i, Qt.ItemDataRole.ToolTipRole) for i in range(2)] == [str(a), str(b)]
    assert log_text(window) == before  # nothing about the dropped entries
    assert settings.load_dest_history() == stored  # display only

    # a typed folder that is none of the items stays the text after the recent-list check; the gone project leaves
    (a / "a.kicad_pro").unlink()
    window._check_project_list(settings.load_dest_history())
    typed = tmp_path / "typed"
    window._dest_combo.setEditText(str(typed))  # typed before the answer arrives
    window._keep_typed_destination()
    qtbot.waitUntil(lambda: window._project_list_check is None, timeout=30000)
    assert window._dest_combo.currentText() == str(typed)
    assert window._dest_text() == str(typed)
    assert box_items(window) == ["b"]
    assert settings.load_dest_history() == stored  # the check only reads


def test_typed_text_reaches_the_write(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    listed = make_project(tmp_path / "listed", "listed", remember=False)
    typed = make_project(tmp_path / "typed", "typed", remember=False)
    settings.get_settings().setValue("dest_history", [str(listed / "listed.kicad_pro")])
    window._populate_dest_combo()
    combo = window._dest_combo

    # a listed item current: the item's own file, never its display text read as a path
    assert combo.currentText() == "listed"
    assert window._dest_text() == str(listed / "listed.kicad_pro")
    assert window._dest_path() == listed

    # a typed folder confirmed with Enter
    combo.setEditText(str(typed))
    combo.lineEdit().editingFinished.emit()
    assert window._dest_text() == str(typed)
    window._on_generate()  # the ticks come from another project: they are read first, nothing is written (CR-01)
    settle(qtbot, window)
    assert not (typed / "sym-lib-table").exists()
    tick(window, "New", "NewFP")  # the owner checks the ticks, then presses again
    window._on_generate()
    settle(qtbot, window)
    assert (typed / "sym-lib-table").is_file()
    assert not (listed / "sym-lib-table").exists()

    # an edited display text is typed text, not the item's data
    combo.setCurrentIndex(combo.findText("listed"))
    combo.setEditText("listedx")
    assert window._dest_text() == "listedx"
    window._on_generate()
    assert not (listed / "sym-lib-table").exists()
    assert not (listed / "fp-lib-table").exists()


def test_a_typed_kicad_pro_path_means_its_folder(qtbot, make_window, tmp_path):
    window = make_window(ticked_scan())
    file = make_window.project / "board.kicad_pro"
    window._dest_combo.setEditText(f' "{file}" ')
    assert window._dest_path() == make_window.project
    window._dest_combo.setEditText("relative/folder")
    assert window._dest_path() is None
    window._dest_combo.setEditText("   ")
    assert window._dest_path() is None


# -- the start without a library-folder default, and Generate waiting for a project (D-06, Pitfall 1) ----------------


def test_empty_start_disables_generate(qtbot, make_window):
    window = make_window(ticked_scan(), remember=False)
    project = make_window.project
    assert window._dest_combo.currentText() == ""
    assert not window._dest_combo.itemText(0)
    controls = (window._generate_btn, window._act_generate)
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == control.statusTip() == "Pick a KiCad project"

    # a scan that finishes leaves them disabled (the busy refresh applies the project term)
    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == "Pick a KiCad project"

    # typing a folder enables Generate again, with no log line per keystroke
    before = log_text(window)
    window._dest_combo.setEditText(str(project))
    for control in controls:
        assert control.isEnabled()
    assert window._act_generate.toolTip() == main_window._GENERATE_TIP
    assert window._generate_btn.toolTip() == ""
    assert log_text(window) == before

    window._dest_combo.setEditText("")
    assert not window._generate_btn.isEnabled() and not window._act_generate.isEnabled()

    # a busy reason keeps its own tip while it applies, then the project tip or the normal one
    window._catalog_busy = lambda: True
    window._refresh_busy_controls()
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == control.statusTip() == main_window._WAIT_FOR_CATALOG
    del window._catalog_busy
    window._refresh_busy_controls()
    for control in controls:
        assert control.toolTip() == "Pick a KiCad project"

    window._dest_combo.setEditText(str(project))
    window._catalog_busy = lambda: True
    window._refresh_busy_controls()
    assert window._generate_btn.toolTip() == main_window._WAIT_FOR_CATALOG
    del window._catalog_busy
    window._refresh_busy_controls()
    assert window._generate_btn.isEnabled() and window._act_generate.isEnabled()
    assert window._act_generate.toolTip() == main_window._GENERATE_TIP


def test_a_remembered_project_enables_generate_at_start(qtbot, make_window):
    window = make_window(ticked_scan())
    assert window._generate_btn.isEnabled() and window._act_generate.isEnabled()
    assert window._act_generate.toolTip() == main_window._GENERATE_TIP


# -- Generate Tables follows what the box resolved to (owner decision 6b, A2) ------------------------------------


def _unusable_text(kind: str, make_window, tmp_path: Path, make_project) -> str:
    """The text of one unusable folder state."""
    if kind == "global":
        return str(make_window.global_folder)
    if kind == "plain":
        plain = tmp_path / "plain"
        plain.mkdir()
        return str(plain)
    if kind == "several":
        many = make_project(tmp_path / "many", "alpha", remember=False)
        (many / "beta.kicad_pro").write_text("{}\n", encoding="utf-8")
        return str(many)
    if kind == "gone":
        return str(tmp_path / "gone")
    return str(tmp_path / "board" / "gone.kicad_pro")


@pytest.mark.parametrize("kind", ["global", "plain", "several", "gone", "missing_file"])
def test_generate_disabled_for_an_unusable_folder(qtbot, make_window, tmp_path, make_project, kind):
    window = make_window(ticked_scan())
    project = make_window.project
    text = _unusable_text(kind, make_window, tmp_path, make_project)
    controls = (window._generate_btn, window._act_generate)

    confirm(window, text)
    wait_for_line(qtbot, window)

    sentence = kicad_project.state_line(window._project)
    assert sentence and "⚠" not in sentence
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == control.statusTip() == sentence

    # text typed after the answer and not confirmed is not a resolved state: today's rule (enabled when not blank)
    window._dest_combo.setEditText(text + "x")
    for control in controls:
        assert control.isEnabled()
    assert window._act_generate.toolTip() == main_window._GENERATE_TIP
    assert window._generate_btn.toolTip() == ""

    # confirming a project enables them with the existing tooltips
    confirm(window, str(project))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    for control in controls:
        assert control.isEnabled()
    assert window._act_generate.toolTip() == window._act_generate.statusTip() == main_window._GENERATE_TIP
    assert window._generate_btn.toolTip() == ""


def test_generate_disabled_while_checking(qtbot, make_window, tmp_path, make_project, monkeypatch):
    import threading

    window = make_window(ticked_scan())
    first = make_project(tmp_path / "first", "first", remember=False)
    gate = threading.Event()
    started = []
    real = kicad_project.resolve

    def slow(text, folders):
        started.append(text)
        gate.wait(10)
        return real(text, folders)

    monkeypatch.setattr(kicad_project, "resolve", slow)
    controls = (window._generate_btn, window._act_generate)
    assert all(control.isEnabled() for control in controls)

    confirm(window, str(first))
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == control.statusTip() == "Checking the folder..."
    qtbot.waitUntil(lambda: bool(started), timeout=5000)

    gate.set()
    qtbot.waitUntil(lambda: window._project_folder.full_text() == str(first), timeout=10000)
    for control in controls:
        assert control.isEnabled()
    assert window._act_generate.toolTip() == window._act_generate.statusTip() == main_window._GENERATE_TIP
    assert window._generate_btn.toolTip() == ""


def test_busy_reasons_win_over_the_folder_state(qtbot, make_window, tmp_path):
    window = make_window(ticked_scan())
    plain = tmp_path / "plain"
    plain.mkdir()
    controls = (window._generate_btn, window._act_generate)
    confirm(window, str(plain))
    wait_for_line(qtbot, window)
    sentence = kicad_project.state_line(window._project)
    assert sentence
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == control.statusTip() == sentence

    window._catalog_busy = lambda: True
    window._refresh_busy_controls()
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == control.statusTip() == main_window._WAIT_FOR_CATALOG

    del window._catalog_busy
    window._refresh_busy_controls()
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == control.statusTip() == sentence

    # a running scan disables them whatever the folder state is
    window._set_scan_running(True)
    for control in controls:
        assert not control.isEnabled()
    window._set_scan_running(False)
    for control in controls:
        assert not control.isEnabled()
        assert control.toolTip() == sentence


def test_the_library_folder_is_never_put_in_the_box(qtbot, make_window, tmp_path):
    window = make_window(ticked_scan(), remember=False)
    library = tmp_path / "library"
    settings.add_dest_to_history(str(library))
    window._populate_dest_combo()
    assert window._dest_combo.currentText() == ""
    assert box_items(window) == []
    assert settings.load_dest_history() == [str(library)]


def test_recent_projects_backstop(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan(), remember=False)
    folders = []
    for number in range(10):
        name = "board" if number in (3, 6) else f"p{number}"
        folder = make_project(tmp_path / "recent" / f"f{number}", name, remember=True)
        folders.append((name, folder))
    window._populate_dest_combo()

    def label(name, folder):
        return f"board ({folder.name})" if name == "board" else name

    expected = [label(name, folder) for name, folder in reversed(folders)]
    assert box_items(window) == expected
    assert [text for text in expected if text.startswith("board")] == ["board (f6)", "board (f3)"]
    combo = window._dest_combo
    assert [combo.itemData(i, Qt.ItemDataRole.ToolTipRole) for i in range(combo.count())] == [
        str(folder) for _, folder in reversed(folders)
    ]

    # one project folder deleted: absent after the recent-list check that follows the next Browse pick, the other
    # nine stay in order; the project picked goes to the top
    gone_name, gone_folder = folders[5]
    shutil.rmtree(gone_folder)
    pick_name, pick_folder = folders[2]
    pick(qtbot, window, pick_folder, pick_name)
    qtbot.waitUntil(lambda: len(box_items(window)) == 9, timeout=30000)
    qtbot.waitUntil(lambda: window._project_list_check is None, timeout=30000)
    picked_text = label(pick_name, pick_folder)
    assert box_items(window) == [picked_text] + [
        text for text in expected if text not in (label(gone_name, gone_folder), picked_text)
    ]
    assert window._dest_combo.currentText() == picked_text

    # a fresh fill from the stored list drops it too
    window._populate_dest_combo()
    assert label(gone_name, gone_folder) not in box_items(window)
    assert len(box_items(window)) == 9

    # a long item never widens the toolbar
    window.resize(900, 600)
    window.show()
    qtbot.waitExposed(window)
    combo = window._dest_combo
    width = combo.width()
    combo.addItem("x" * 150 + " (" + "y" * 150 + ")")
    qtbot.wait(50)
    assert combo.width() == width
    assert combo.sizeHint().width() < 700
    assert window._generate_btn.geometry().right() <= window.width()


def test_box_handlers_read_no_disk_on_the_gui_thread(qtbot, make_window, tmp_path, make_project, monkeypatch):
    """A confirmed folder, a Browse pick and the refill after a Generate never resolve a folder on the GUI thread."""
    import threading

    window = make_window(ticked_scan())
    typed = make_project(tmp_path / "typed", "typed", remember=False)
    picked = make_project(tmp_path / "picked", "picked", remember=False)
    main = threading.current_thread()
    on_main: dict[str, int] = {"resolve": 0, "remembered_projects": 0}

    def spy(name, real):
        def wrapper(*args, **kwargs):
            if threading.current_thread() is main:
                on_main[name] += 1
            return real(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(kicad_project, "resolve", spy("resolve", kicad_project.resolve))
    monkeypatch.setattr(
        kicad_project, "remembered_projects", spy("remembered_projects", kicad_project.remembered_projects),
    )

    confirm(window, str(typed))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=30000)
    pick_returning(monkeypatch, str(picked / "picked.kicad_pro"))
    window._browse_btn.click()
    qtbot.waitUntil(lambda: window._project_check is None, timeout=30000)
    qtbot.waitUntil(lambda: window._project_list_check is None, timeout=30000)
    assert window._project.name == "picked"
    assert on_main == {"resolve": 0, "remembered_projects": 0}

    # Generate checks the project it writes on the GUI thread (the one shared check), but the refill that follows
    # it lists no stored project there
    tick(window, "New", "NewFP")
    window._on_generate()
    settle(qtbot, window)
    qtbot.waitUntil(lambda: window._project_list_check is None, timeout=30000)
    assert "Wrote the library lists of picked" in log_text(window)
    assert on_main["remembered_projects"] == 0
    assert box_items(window)[0] == "picked"


def test_failed_generate_does_not_remember_the_project(qtbot, make_window, tmp_path, make_project, monkeypatch):
    from kicad_lib_manager.models import Issue
    from kicad_lib_manager.table_generator import WriteResult

    window = make_window(ticked_scan())
    other = make_project(tmp_path / "other", "other", remember=False)
    confirm(window, str(other))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=30000)
    qtbot.waitUntil(lambda: window._ticks_for == os.path.normcase(str(other / "other.kicad_pro")), timeout=30000)
    tick(window, "New", "NewFP")
    history = settings.load_dest_history()
    failed = WriteResult(issues=[Issue(Severity.ERROR, "table.write_failed", "Could not write.")], failed=True)
    monkeypatch.setattr(main_window, "write_project_tables", lambda *args, **kwargs: failed)

    issues = window._on_generate()

    assert any(issue.severity is Severity.ERROR for issue in issues)
    assert settings.load_dest_history() == history
    assert window._project_list_check is None


# -- Line A and line B under the toolbar (TBL-04, TBL-06, D-04, D-13.1) ------------------------------------

MODEL_LINE = "Library lists are written into this KiCad project."
MODEL_TIP = (
    "KiCad reads a project's own library lists before its global lists, so each project can use a different "
    "set of libraries."
)


def confirm(window, text: str):
    """Type text into the box and confirm it, as Enter or leaving the box does."""
    window._dest_combo.setEditText(text)
    window._dest_combo.lineEdit().editingFinished.emit()


def wait_for_line(qtbot, window):
    """Wait until the project line has an answer (no 'Checking the folder...' any more)."""
    qtbot.waitUntil(lambda: window._project_state.text() != "Checking the folder...", timeout=10000)


def line_a_is_hidden(window) -> bool:
    return all(label.isHidden() for label in (window._project_folder, window._project_state))


def test_project_line_states(qtbot, make_window, tmp_path, make_project):
    from kicad_lib_manager.widgets.theme import AMBER, MUTED

    window = make_window(ticked_scan())
    window.show()
    qtbot.waitExposed(window)
    project = make_window.project
    many = make_project(tmp_path / "many", "alpha", remember=False)
    (many / "beta.kicad_pro").write_text("{}\n", encoding="utf-8")
    plain = tmp_path / "plain"
    plain.mkdir()
    gone = tmp_path / "gone"

    # the remembered project shows at the start, resolved without a wait
    assert window._project_folder.full_text() == str(project)
    assert window._project_folder.toolTip() == str(project)
    assert window._project_folder.font().family() == "Consolas"
    assert window._project_state.isHidden()
    assert window._model_line.text() == MODEL_LINE
    assert window._model_line.toolTip() == MODEL_TIP
    assert MUTED in window._model_line.styleSheet()
    top = window._tree.mapTo(window, window._tree.rect().topLeft()).y()

    cases = [
        (str(gone), "⚠ This folder does not exist. Press Browse... and pick a KiCad project."),
        (str(make_window.global_folder), "⚠ KiCad's global library lists are not written. Pick a KiCad project."),
        (str(plain), "⚠ This folder is not a KiCad project (no .kicad_pro). Pick a project."),
        (str(many), "⚠ This folder holds several KiCad projects: alpha, beta. Press Browse... and pick one."),
    ]
    for text, expected in cases:
        confirm(window, text)
        wait_for_line(qtbot, window)
        assert window._project_state.text() == expected
        assert AMBER in window._project_state.styleSheet()
        assert window._project_folder.isHidden()
        assert not window._project_state.isHidden()
        assert window._model_line.text() == MODEL_LINE
        assert window._tree.mapTo(window, window._tree.rect().topLeft()).y() == top

    # a project again: only its folder (the name is in the box), no amber
    confirm(window, str(project))
    wait_for_line(qtbot, window)
    assert window._project_folder.full_text() == str(project)
    assert window._project_state.isHidden()
    assert window._tree.mapTo(window, window._tree.rect().topLeft()).y() == top

    # an empty box hides line A and keeps its height; line B stays
    confirm(window, "")
    assert line_a_is_hidden(window)
    assert window._model_line.text() == MODEL_LINE
    assert window._model_line.toolTip() == MODEL_TIP
    assert window._tree.mapTo(window, window._tree.rect().topLeft()).y() == top


def test_empty_start_shows_only_the_model_line(qtbot, make_window):
    window = make_window(ticked_scan(), remember=False)
    assert line_a_is_hidden(window)
    assert window._model_line.text() == MODEL_LINE
    assert not window._model_line.isHidden()


def test_project_line_checks_off_the_gui_thread(qtbot, make_window, tmp_path, make_project, monkeypatch):
    import threading

    from kicad_lib_manager.widgets.theme import MUTED

    window = make_window(ticked_scan())
    first = make_project(tmp_path / "first", "first", remember=False)
    second = make_project(tmp_path / "second", "second", remember=False)
    gates = {str(first): threading.Event(), str(second): threading.Event()}
    started = []
    real = kicad_project.resolve

    def slow(text, folders):
        started.append(text)
        gate = gates.get(kicad_project.clean_text(text))
        if gate is not None:
            gate.wait(10)
        return real(text, folders)

    monkeypatch.setattr(kicad_project, "resolve", slow)

    confirm(window, str(first))
    assert window._project_state.text() == "Checking the folder..."
    assert MUTED in window._project_state.styleSheet()
    assert window._project_folder.isHidden()
    qtbot.waitUntil(lambda: bool(started), timeout=5000)
    # the window answers while the check waits
    window._dest_combo.setToolTip("still responsive")
    assert window._dest_combo.toolTip() == "still responsive"

    confirm(window, str(second))
    qtbot.waitUntil(lambda: len(started) == 2, timeout=5000)
    gates[str(second)].set()
    qtbot.waitUntil(lambda: window._project_folder.full_text() == str(second), timeout=10000)
    gates[str(first)].set()  # the older answer arrives late and is ignored
    qtbot.wait(300)
    assert window._project_folder.full_text() == str(second)


def test_typed_project_becomes_an_item(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    typed = make_project(tmp_path / "typed", "typed", remember=False)
    history = settings.load_dest_history()

    confirm(window, str(typed))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._dest_combo.currentText() == "typed", timeout=10000)

    combo = window._dest_combo
    assert combo.itemData(combo.currentIndex(), Qt.ItemDataRole.UserRole) == str(typed / "typed.kicad_pro")
    assert combo.itemData(combo.currentIndex(), Qt.ItemDataRole.ToolTipRole) == str(typed)
    assert combo.itemText(combo.currentIndex()) == "typed"
    assert settings.load_dest_history() == history  # the recent list changes only through Browse, Generate, Install


def test_typed_project_of_a_listed_name_relabels_both_items(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    other = make_project(tmp_path / "other", "board", remember=False)
    assert box_items(window) == ["board"]

    confirm(window, str(other))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: len(box_items(window)) == 2, timeout=10000)

    combo = window._dest_combo
    by_file = {
        combo.itemData(i, Qt.ItemDataRole.UserRole): (combo.itemText(i), combo.itemData(i, Qt.ItemDataRole.ToolTipRole))
        for i in range(combo.count())
    }
    assert by_file == {
        str(make_window.project / "board.kicad_pro"): (f"board ({make_window.project.name})", str(make_window.project)),
        str(other / "board.kicad_pro"): ("board (other)", str(other)),
    }
    assert combo.currentText() == "board (other)"
    # the write follows the item's data, never the label
    assert window._dest_text() == str(other / "board.kicad_pro")


def test_project_name_shown_as_typed(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    odd = make_project(tmp_path / "odd", "A&B 1", remember=False)

    confirm(window, str(odd))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project_folder.full_text() == str(odd), timeout=10000)

    assert window._dest_combo.itemText(window._dest_combo.currentIndex()) == "A&B 1"
    assert window._model_line.textFormat() == Qt.TextFormat.PlainText


# -- The ticks follow the picked project (D-07, D-08) ----------------------------------------------------

def _fp_row(name: str, rel: str) -> str:
    return f'  (lib (name "{name}")(type "KiCad")(uri "${{KICAD_LIB_GITHUB}}/{rel}")(options "")(descr ""))\n'


def write_lists(project: Path, syms: dict[str, str], fps: dict[str, str]) -> None:
    """Give a project library lists that hold managed rows (name -> path under the library folder)."""
    (project / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + "".join(_managed_row(n, rel) for n, rel in syms.items()) + ")\n",
        encoding="utf-8",
    )
    (project / "fp-lib-table").write_text(
        "(fp_lib_table\n  (version 7)\n" + "".join(_fp_row(n, rel) for n, rel in fps.items()) + ")\n",
        encoding="utf-8",
    )


def sym(name: str, source: str = "Custom", *, selected: bool = False, links=()) -> SymbolLibrary:
    return SymbolLibrary(
        name, f"{source}/Symbols/{name}.kicad_sym", source, selected=selected,
        footprint_refs=[FootprintRef(link, "x") for link in links],
    )


def fp(name: str, source: str = "Custom", *, selected: bool = False) -> FootprintLibrary:
    return FootprintLibrary(name, f"{source}/Footprints/{name}.pretty", source, selected=selected)


def ticked(window) -> tuple[list[str], list[str]]:
    """The nicknames ticked in the scan result, checked against what the trees show."""
    result = window._scan_result
    syms = sorted(lib.nickname for lib in result.symbol_libs if lib.selected)
    fps = sorted(lib.nickname for lib in result.footprint_libs if lib.selected)
    shown_syms = sorted(
        lib.nickname for lib in result.symbol_libs
        if window._tree._sym_items[lib.rel_path].checkState(0) == Qt.CheckState.Checked
    )
    shown_fps = sorted(
        lib.nickname for lib in result.footprint_libs
        if window._tree._fp_items[lib.rel_path].checkState(0) == Qt.CheckState.Checked
    )
    assert (shown_syms, shown_fps) == (syms, fps)
    return syms, fps


def tick(window, *nicknames: str) -> None:
    """The owner ticks libraries by hand."""
    for lib in window._scan_result.symbol_libs + window._scan_result.footprint_libs:
        if lib.nickname in nicknames:
            lib.selected = True
    window._populate_tree(window._scan_result)


def pick(qtbot, window, project: Path, name: str) -> None:
    """Pick a project as Browse does and wait until its answer is in."""
    window._use_destination(str(project / f"{name}.kicad_pro"))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project.name == name, timeout=10000)
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)


def test_ticks_read_back_from_the_project(qtbot, make_window, tmp_path, make_project):
    scan = ScanResult(
        symbol_libs=[sym("S1"), sym("S2", links=["F2"]), sym("X")],
        footprint_libs=[fp("F1"), fp("F2"), fp("FX")],
    )
    window = make_window(scan)
    a = make_project(tmp_path / "a", "a", remember=False)
    b = make_project(tmp_path / "b", "b", remember=False)
    write_lists(a, {"S1": "Custom/Symbols/S1.kicad_sym"}, {"F1": "Custom/Footprints/F1.pretty"})
    write_lists(b, {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    tick(window, "S1", "S2", "X", "FX")
    window._log._text.clear()

    pick(qtbot, window, b, "b")

    assert ticked(window) == (["S2"], ["F2"])
    text = log_text(window)
    assert "Read the ticks from the library lists of b: 1 symbol and 1 footprint library are ticked." in text
    assert COLORS["info"].lower() in line_of(window, "Read the ticks from the library lists of b").lower()
    assert make_window.questions == []

    pick(qtbot, window, a, "a")
    assert ticked(window) == (["S1"], ["F1"])
    assert "Read the ticks from the library lists of a: 1 symbol and 1 footprint library are ticked." in log_text(window)

    pick(qtbot, window, b, "b")
    assert ticked(window) == (["S2"], ["F2"])
    assert log_text(window).count("Read the ticks from the library lists of b") == 2


def test_one_ticked_library_reads_is(qtbot, make_window, tmp_path, make_project):
    window = make_window(ScanResult(symbol_libs=[sym("S1")], footprint_libs=[fp("F1")]))
    a = make_project(tmp_path / "a", "a", remember=False)
    write_lists(a, {"S1": "Custom/Symbols/S1.kicad_sym"}, {})

    pick(qtbot, window, a, "a")

    assert "Read the ticks from the library lists of a: 1 symbol library is ticked." in log_text(window)


def test_project_without_lists_ticks_the_atomic_libraries(qtbot, make_window, tmp_path, make_project):
    scan = ScanResult(
        symbol_libs=[
            sym("Atomic_Res", links=["Linked", "Atomic_Footprints"]), sym("Plain"),
            sym("Third", "ThirdParty"), sym("Atomic_Third", "ThirdParty"),
        ],
        footprint_libs=[
            fp("Atomic_Footprints"), fp("Linked"), fp("Plain"), fp("Third", "ThirdParty"),
        ],
    )
    window = make_window(scan)
    fresh = make_project(tmp_path / "fresh", "fresh", remember=False)
    tick(window, "Plain", "Third")
    window._log._text.clear()

    pick(qtbot, window, fresh, "fresh")

    assert ticked(window) == (["Atomic_Res"], ["Atomic_Footprints", "Linked"])
    text = log_text(window)
    assert (
        "fresh has no library lists yet. Your Atomic_ libraries are ticked. Press Generate Tables to write them."
        in text
    )
    assert "Read the ticks from" not in text
    assert "linked to the pre-selected" not in text
    assert not (fresh / "sym-lib-table").exists() and not (fresh / "fp-lib-table").exists()


def test_split_warning_after_read_back(qtbot, make_window, tmp_path, make_project):
    scan = ScanResult(
        symbol_libs=[sym("WE_S", "WurthElektronik", links=["WE_FP"]), sym("S1")],
        footprint_libs=[fp("WE_FP", "WurthElektronik"), fp("F1")],
    )
    window = make_window(scan)
    p = make_project(tmp_path / "p", "p", remember=False)
    write_lists(p, {"S1": "Custom/Symbols/S1.kicad_sym"}, {"WE_FP": "WurthElektronik/Footprints/WE_FP.pretty"})
    window._log._text.clear()

    pick(qtbot, window, p, "p")

    lines = _lines(window)
    read = lines.index("Read the ticks from the library lists of p: 1 symbol and 1 footprint library are ticked.")
    split = (
        "1 footprint library is listed in p without a symbol library that uses it: WE_FP. "
        "Symbol and footprint libraries belong on or off together."
    )
    assert lines.index(split) > read
    assert COLORS["warning"].lower() in line_of(window, split).lower()


def test_read_back_waits_for_the_scan(qtbot, make_window, tmp_path, make_project, monkeypatch):
    import threading

    scan = ScanResult(symbol_libs=[sym("S1"), sym("S2")], footprint_libs=[fp("F1")])
    window = make_window(scan)
    b = make_project(tmp_path / "b", "b", remember=False)
    write_lists(b, {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    tick(window, "S1")
    window._log._text.clear()
    release = threading.Event()

    def blocked_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None,
                     prefixes=None):
        release.wait(20)
        return scan

    monkeypatch.setattr(main_window, "scan_all", blocked_scan)
    window._on_rescan()
    qtbot.waitUntil(lambda: window._scan_running, timeout=5000)

    pick(qtbot, window, b, "b")

    assert "Read the ticks from" not in log_text(window)
    release.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    assert ticked(window) == (["S2"], [])
    assert "Read the ticks from the library lists of b: 1 symbol library is ticked." in log_text(window)
    assert "Kept " not in log_text(window)


def test_read_back_never_writes(qtbot, make_window, tmp_path, make_project):
    scan = ScanResult(symbol_libs=[sym("S1"), sym("Atomic_A")], footprint_libs=[fp("F1")])
    window = make_window(scan)
    a = make_project(tmp_path / "a", "a", remember=False)
    fresh = make_project(tmp_path / "fresh", "fresh", remember=False)
    write_lists(a, {"S1": "Custom/Symbols/S1.kicad_sym"}, {})
    before_a, before_fresh = folder_state(a), folder_state(fresh)
    global_before = folder_state(make_window.global_folder)

    pick(qtbot, window, a, "a")
    pick(qtbot, window, fresh, "fresh")
    pick(qtbot, window, a, "a")

    assert folder_state(a) == before_a  # bytes and modification times
    assert folder_state(fresh) == before_fresh
    assert not list(a.glob("*_backup_*")) and not list(fresh.glob("*_backup_*"))
    assert folder_state(make_window.global_folder) == global_before
    assert make_window.questions == []


def test_rescan_keeps_unsaved_ticks(qtbot, make_window, tmp_path, make_project):
    scan = ScanResult(symbol_libs=[sym("S1"), sym("S2")], footprint_libs=[fp("F1")])
    window = make_window(scan)
    b = make_project(tmp_path / "b", "b", remember=False)
    write_lists(b, {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    pick(qtbot, window, b, "b")
    tick(window, "S1")
    assert ticked(window) == (["S1", "S2"], [])

    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)

    assert ticked(window) == (["S1", "S2"], [])
    assert "Kept 2 selections after rescan" in log_text(window)

    # the same project confirmed again is not read again
    count = log_text(window).count("Read the ticks from")
    confirm(window, str(b / "b.kicad_pro"))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    assert ticked(window) == (["S1", "S2"], [])
    assert log_text(window).count("Read the ticks from") == count


def test_the_remembered_project_is_read_at_the_start(qtbot, make_window, tmp_path, make_project):
    scan = ScanResult(symbol_libs=[sym("S1"), sym("S2")], footprint_libs=[fp("F1")])
    # make_window remembers the same project again; give it lists before the window exists
    make_project(tmp_path / "board", "board", remember=True)
    write_lists(tmp_path / "board", {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    window = make_window(scan)
    assert ticked(window) == (["S2"], [])
    assert "Read the ticks from the library lists of board: 1 symbol library is ticked." in log_text(window)


# -- Install Part on the shared check: the shadowing line, the recent list, the write-path invariant (plan 18-06) --

class RecordingDialog:
    """Stands in for the import dialog: records the post-install status rows the main window sets."""

    def __init__(self):
        self.calls = []

    def is_installing(self):
        return False

    def is_committing(self):
        return False

    def is_probing(self):
        return False

    def is_finishing(self):
        return False

    def reject(self):
        pass

    def set_post_install_status(self, row, text, severity):
        self.calls.append((row, text, severity))

    @property
    def rows(self):
        return {row: (text, severity) for row, text, severity in self.calls}


def run_install(qtbot, window, *, library="New", footprint="NewFP", new_library=True, close_early=False):
    """Report an install of library/footprint to the window with a recording dialog; return the dialog.

    close_early closes the import window (the stand-in) right after the install is reported, before the rescan ends.
    """
    layout = RepoLayout.for_repo(window._root)
    plan = types.SimpleNamespace(
        symbol_name="PART", library=library, new_symbol_lib=new_library, new_footprint_lib=new_library,
        footprint_library=footprint,
        symbol_lib_path=layout.symbols_dir / f"{library}.kicad_sym",
        pretty_path=layout.footprints_dir / f"{footprint}.pretty",
        layout=layout,
    )
    dialog = RecordingDialog()
    window._import_dialog = dialog
    try:
        window._on_import_installed(
            InstallResult(ok=True, library=library, new_library=new_library, touched=(), issues=()), plan,
        )
        if close_early:
            window._import_dialog = None
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        settle(qtbot, window)
    finally:
        window._import_dialog = None
    return dialog


ADDED = "Added New to sym-lib-table and NewFP to fp-lib-table"
SHADOW_SENTENCE = "KiCad's global lists also hold 1 of these libraries; this project uses its own row: New."


def test_install_writes_the_picked_project(qtbot, make_window):
    window = make_window(ticked_scan())
    project = make_window.project
    window._dest_combo.setEditText(str(project))

    dialog = run_install(qtbot, window)

    assert '(uri "${KICAD_LIB_GITHUB}/Custom/Symbols/New.kicad_sym")' in (project / "sym-lib-table").read_text(
        encoding="utf-8"
    )
    assert '(uri "${KICAD_LIB_GITHUB}/Custom/Footprints/NewFP.pretty")' in (project / "fp-lib-table").read_text(
        encoding="utf-8"
    )
    assert dialog.rows["tables"] == (ADDED, Severity.SUCCESS)
    assert settings.load_dest_history()[0] == str(project / "board.kicad_pro")
    assert "KiCad's global lists also hold" not in log_text(window)
    # KiCad's global lists were only read
    assert (make_window.global_folder / "sym-lib-table").read_bytes() == b"(sym_lib_table\r\n  (version 7)\r\n)\r\n"
    assert not list(make_window.global_folder.glob("*_backup_*"))


def test_install_names_a_shadowed_global_library(qtbot, make_window):
    window = make_window(ticked_scan())
    project = make_window.project
    (make_window.global_folder / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + SHADOW_ROW + ")\n", encoding="utf-8",
    )
    global_before = folder_state(make_window.global_folder)
    window._dest_combo.setEditText(str(project))

    dialog = run_install(qtbot, window)

    assert dialog.rows["tables"] == (f"{ADDED} {SHADOW_SENTENCE}", Severity.WARNING)
    assert SHADOW_SENTENCE in log_text(window)
    assert COLORS["warning"].lower() in line_of(window, SHADOW_SENTENCE).lower()
    assert settings.load_dest_history()[0] == str(project / "board.kicad_pro")
    assert folder_state(make_window.global_folder) == global_before


def test_install_that_changes_nothing_adds_no_shadowing_line(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    project = make_window.project
    other = make_project(tmp_path / "other", "other")  # remembered after board, so it heads the recent list
    (make_window.global_folder / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + SHADOW_ROW + ")\n", encoding="utf-8",
    )
    window._dest_combo.setEditText(str(project))
    run_install(qtbot, window)
    settings.add_dest_to_history(str(other / "other.kicad_pro"))
    log_before = log_text(window).count(SHADOW_SENTENCE)

    # the same install again: both rows are listed already, nothing is written
    dialog = run_install(qtbot, window)

    text, severity = dialog.rows["tables"]
    assert SHADOW_SENTENCE not in text
    assert severity is Severity.INFO
    assert log_text(window).count(SHADOW_SENTENCE) == log_before
    assert settings.load_dest_history()[0] == str(other / "other.kicad_pro")  # the recent list was not touched


def test_install_repointing_a_row_remembers_the_project(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    project = make_window.project
    other = make_project(tmp_path / "other", "other")
    (project / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + _managed_row("New", "Custom/Symbols/Gone.kicad_sym") + ")\n",
        encoding="utf-8",
    )
    (make_window.global_folder / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + SHADOW_ROW + ")\n", encoding="utf-8",
    )
    settings.add_dest_to_history(str(other / "other.kicad_pro"))
    window._dest_combo.setEditText(str(project))

    dialog = run_install(qtbot, window, new_library=False)

    text, severity = dialog.rows["tables"]
    assert text.startswith("Updated: New in sym-lib-table now points at Custom/Symbols/New.kicad_sym")
    assert text.endswith(f" {SHADOW_SENTENCE}")
    assert severity is Severity.WARNING
    assert settings.load_dest_history()[0] == str(project / "board.kicad_pro")


def install_calls(dialogs) -> list:
    return [call for call in dialogs.calls if call.title == "Install Part"]


def test_install_dialog_over_the_import_window(qtbot, make_window, tmp_path, dialogs):
    import json

    from kicad_lib_manager import kicad_setup

    window = make_window(ticked_scan())
    project = make_window.project
    window._dest_combo.setEditText(str(project))

    # a new library and no project picked: one warning dialog with the refusal, the part stays installed
    window._dest_combo.setEditText("")
    dialog = run_install(qtbot, window)
    [call] = install_calls(dialogs)
    assert (call.parent, call.lines, call.level, call.done) == (dialog, (kicad_project.NO_PROJECT_TEXT,), "warning", False)
    assert dialog.rows["tables"] == (kicad_project.NO_PROJECT_TEXT, Severity.WARNING)
    dialogs.calls.clear()

    # a library KiCad's global lists also hold: the shadowing line is one done-with-a-warning dialog over the import window
    (make_window.global_folder / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + SHADOW_ROW + ")\n", encoding="utf-8",
    )
    window._dest_combo.setEditText(str(project))
    dialog = run_install(qtbot, window)
    [call] = install_calls(dialogs)
    assert (call.parent, call.lines, call.level, call.done) == (dialog, (SHADOW_SENTENCE,), "warning", True)
    assert dialog.rows["tables"] == (f"{ADDED} {SHADOW_SENTENCE}", Severity.WARNING)
    dialogs.calls.clear()

    # the import window closed before the rescan ended: the same dialog opens over the main window
    (project / "sym-lib-table").unlink()
    (project / "fp-lib-table").unlink()
    run_install(qtbot, window, close_early=True)
    [call] = install_calls(dialogs)
    assert call.parent is window
    assert (call.lines, call.done) == ((SHADOW_SENTENCE,), True)
    dialogs.calls.clear()

    # a wrong checkout: its text is one more line of the same dialog
    (make_window.global_folder / "kicad_common.json").write_text(
        json.dumps({"environment": {"vars": {"KICAD_LIB_GITHUB": str(tmp_path / "elsewhere")}}}), encoding="utf-8",
    )
    mismatch = kicad_setup.checkout_mismatch(window._root, config_base=main_window.CHECKOUT_CONFIG_BASE)
    assert mismatch is not None
    checkout = kicad_setup.wrong_checkout_warning(mismatch)
    (project / "sym-lib-table").unlink()
    (project / "fp-lib-table").unlink()
    dialog = run_install(qtbot, window)
    [call] = install_calls(dialogs)
    assert (call.parent, call.lines, call.level, call.done) == (dialog, (SHADOW_SENTENCE, checkout), "warning", True)
    assert dialog.rows["checkout_hint"] == (f"⚠ {checkout}", Severity.WARNING)
    assert checkout in log_text(window)
    dialogs.calls.clear()

    # a refusal and a wrong checkout together: one error or warning dialog holds both
    window._dest_combo.setEditText("")
    dialog = run_install(qtbot, window)
    [call] = install_calls(dialogs)
    assert (call.lines, call.level, call.done) == ((kicad_project.NO_PROJECT_TEXT, checkout), "warning", False)


def atomic_scan() -> ScanResult:
    return ScanResult(
        symbol_libs=[SymbolLibrary("Atomic_New", "Custom/Symbols/Atomic_New.kicad_sym", "Custom", selected=True)],
        footprint_libs=[
            FootprintLibrary("Atomic_Footprints", "Custom/Footprints/Atomic_Footprints.pretty", "Custom", selected=True),
        ],
    )


def watched_folders(make_window, *extra: Path) -> list[Path]:
    return [make_window.global_folder, make_window.global_folder.parent, *extra]


def test_every_write_goes_through_the_project_check(qtbot, make_window, tmp_path):
    """The assumption-delta invariant: Generate, the migration's Generate and Install Part write one folder only."""
    window = make_window(atomic_scan())
    project = make_window.project
    library = window._root
    plain = tmp_path / "plain"
    plain.mkdir()

    def entry_points():
        return [
            ("generate", window._on_generate),
            ("migration", window._run_migration_generate),
            ("install", lambda: run_install(qtbot, window, library="Atomic_New", footprint="Atomic_Footprints")),
        ]

    # 1. the box on a folder that is not a project: nothing is written, the refusal is logged
    window._dest_combo.setEditText(str(plain))
    watched = [plain, library, make_window.global_folder]
    before = [folder_state(folder) for folder in watched]
    for name, run in entry_points():
        run()
        settle(qtbot, window)
        assert [folder_state(folder) for folder in watched] == before, name
    assert log_text(window).count(kicad_project.NOT_A_PROJECT_TEXT) == 3

    # 2. the box on a project: the list files appear in the project's folder and nowhere else
    window._dest_combo.setEditText(str(project))
    for name, run in entry_points():
        (project / "sym-lib-table").unlink(missing_ok=True)
        (project / "fp-lib-table").unlink(missing_ok=True)
        run()
        settle(qtbot, window)
        assert (project / "sym-lib-table").is_file(), name
        assert (project / "fp-lib-table").is_file(), name
        assert [folder_state(folder) for folder in [plain, library, make_window.global_folder]] == before, name
    assert sorted(path.name for path in make_window.global_folder.iterdir()) == [
        "fp-lib-table", "kicad_common.json", "sym-lib-table",
    ]


def test_restore_backup_opens_on_the_project_and_knows_the_global_folders(qtbot, make_window, monkeypatch):
    window = make_window(ticked_scan())
    calls = []

    class FakeDialog:
        selected_backup_num = None
        selected_folder = None

        def __init__(self, default_folder="", parent=None, *, global_folders=()):
            calls.append((default_folder, list(global_folders)))

        def setWindowModality(self, modality):
            pass

        def exec(self):
            return 0

    monkeypatch.setattr(main_window, "BackupDialog", FakeDialog)

    window._dest_combo.setEditText(str(make_window.project))
    window._on_restore_backup()
    window._dest_combo.setEditText("")
    window._on_restore_backup()

    assert calls[0][0] == str(make_window.project)  # the project's folder
    assert calls[1][0] == ""  # blank without a project
    assert make_window.global_folder in calls[0][1] and calls[1][1] == calls[0][1]


def test_failed_restore_shows_a_dialog(qtbot, make_window, monkeypatch, dialogs):
    from kicad_lib_manager.models import Issue

    window = make_window(ticked_scan())
    picked = make_window.project

    class FakeDialog:
        selected_backup_num = 3
        selected_folder = picked

        def __init__(self, default_folder="", parent=None, *, global_folders=()):
            pass

        def setWindowModality(self, modality):
            pass

        def exec(self):
            return 1

    monkeypatch.setattr(main_window, "BackupDialog", FakeDialog)
    answers = []
    monkeypatch.setattr(main_window, "restore_backup_pair", lambda folder, num: answers[0])

    # an error line in the restore: one dialog holding the error lines
    answers.append([
        Issue(Severity.INFO, "restore.start", "Restoring backup 3"),
        Issue(Severity.ERROR, "restore.failed", "Could not restore sym-lib-table: access denied"),
        Issue(Severity.ERROR, "restore.failed", "Could not restore fp-lib-table: access denied"),
    ])
    window._on_restore_backup()
    assert [(c.parent, c.title, c.lines, c.level) for c in dialogs.calls] == [
        (window, "Restore Backup", (
            "Could not restore sym-lib-table: access denied",
            "Could not restore fp-lib-table: access denied",
        ), "error")
    ]
    assert "Could not restore sym-lib-table: access denied" in window._log._text.toPlainText()

    # a restore that succeeds records nothing
    del dialogs.calls[:]
    answers[0] = [Issue(Severity.SUCCESS, "restore.done", "Restored backup 3")]
    window._on_restore_backup()
    assert dialogs.calls == []


# -- Long names and folders stay readable (UI-SPEC long-text backstop, TBL-04) -----------------------------


def long_folder(base: Path, length: int) -> Path:
    """A folder under base whose whole path is exactly length characters, in segments of at most 30."""
    folder = base
    while len(str(folder)) < length:
        room = length - len(str(folder)) - 1  # one separator
        folder = folder / ("d" * max(1, min(30, room)))
    assert len(str(folder)) == length
    return folder


def test_layout_fits_at_900_by_600(qtbot, make_window, tmp_path, make_project):
    """Backstop: at 900 x 600 every control of both boxes lies inside the window and the minimum width stays low."""
    window = make_window(ticked_scan())
    name = "P" + "n" * 59
    folder = long_folder(tmp_path / "deep", 150)
    project = make_project(folder, name, remember=False) / f"{name}.kicad_pro"
    window.resize(900, 600)
    window.show()
    qtbot.waitExposed(window)
    window._use_destination(str(project))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=30000)
    window._root_tag.setText("⚠ KiCad reads a different folder")
    window._root_tag.show()
    qtbot.wait(50)

    for button in (window._import_bar_button, window._rescan_btn, window._dest_combo, window._browse_btn,
                   window._generate_btn):
        assert button.isVisible()
        top_left = button.mapTo(window, button.rect().topLeft())
        bottom_right = button.mapTo(window, button.rect().bottomRight())
        assert top_left.x() >= 0 and top_left.y() >= 0
        assert bottom_right.x() < window.width() and bottom_right.y() < window.height()
    for button in (window._import_bar_button, window._rescan_btn, window._generate_btn):
        assert button.width() >= button.sizeHint().width()
    # the bar lies between the project box and the trees, and the window keeps its height
    box_bottom = window._project_box.mapTo(window, window._project_box.rect().bottomLeft()).y()
    assert window._action_bar.mapTo(window, window._action_bar.rect().topLeft()).y() > box_bottom
    bar_bottom = window._action_bar.mapTo(window, window._action_bar.rect().bottomLeft()).y()
    assert bar_bottom <= window._tree.mapTo(window, window._tree.rect().topLeft()).y()
    assert window.height() == 600
    assert window.minimumSizeHint().width() <= 900


def test_action_bar_never_widens_the_window(qtbot, make_window):
    """A1, A7, A11 backstop: the action bar leaves the window's minimum width alone."""
    window = make_window(ticked_scan())
    window.show()
    qtbot.waitExposed(window)

    def minimum_width() -> int:
        window._action_bar.layout().invalidate()
        window._tree.layout().invalidate()
        window.centralWidget().layout().activate()
        window.layout().activate()
        return window.minimumSizeHint().width()

    window._action_bar.hide()
    without = minimum_width()
    window._action_bar.show()
    with_bar = minimum_width()
    assert with_bar == without
    # the bar is narrower than the project box, which sets the window's minimum width
    assert window._action_bar.minimumSizeHint().width() < window._project_box.minimumSizeHint().width()
    assert with_bar <= 900

    # A14: Rescan, as tall as the green button, changes neither the minimum width nor the minimum height
    def minimum_size():
        minimum_width()
        return window.minimumSizeHint().width(), window.minimumSizeHint().height()

    window._rescan_btn.hide()
    without_rescan = minimum_size()
    window._rescan_btn.show()
    with_rescan = minimum_size()
    assert with_rescan == without_rescan
    assert window._action_bar.minimumSizeHint().height() <= window._import_bar_button.sizeHint().height()


def test_long_project_names_elide(qtbot, make_window, tmp_path, make_project, monkeypatch):
    from PySide6.QtCore import QPoint

    from kicad_lib_manager.widgets.migration_dialog import MigrationDialog

    class QuietMigrationDialog(MigrationDialog):
        def _start_check(self):  # the check reads a real library folder; this test only looks at the Result view
            pass

    window = make_window(ticked_scan())
    window.resize(900, 600)
    window.show()
    qtbot.waitExposed(window)
    name = "P" + "n" * 59
    folder = long_folder(tmp_path / "deep", 150)
    project = make_project(folder, name, remember=False) / f"{name}.kicad_pro"
    assert len(name) == 60 and len(str(folder)) == 150

    window._use_destination(str(project))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=30000)
    qtbot.wait(50)

    # line A: the folder is elided in the middle with the whole folder as its tooltip (the name is in the box)
    shown = window._project_folder.text()
    assert "…" in shown and shown != str(folder)
    assert window._project_folder.full_text() == str(folder)
    assert window._project_folder.toolTip() == str(folder)
    assert window._project_folder.geometry().right() <= window.width()

    # the toolbar: Generate Tables stays whole inside the window and the box keeps its width
    button = window._generate_btn
    left = button.mapTo(window, QPoint(0, 0)).x()
    assert button.isVisible() and left + button.width() <= window.width()
    assert button.width() >= button.sizeHint().width()
    assert window._dest_combo.width() >= window._dest_combo.minimumWidth()
    assert window._dest_combo.itemText(window._dest_combo.currentIndex()) == name

    # the migration Result view of the same project: the field shows the middle-elided text at 900 x 600
    dialog = QuietMigrationDialog(tmp_path / "library", None)
    qtbot.addWidget(dialog)
    dialog._show_page(dialog._result_page)
    dialog.resize(900, 600)
    dialog.show()
    qtbot.waitExposed(dialog)
    window._migration_dialog = dialog
    window._mirror_destination()
    full = f"{name} ({folder})"
    edit = dialog._dest_edit
    assert dialog.destination_text() == full
    assert "…" in edit.text() and edit.text() != full
    assert edit.toolTip() == full
    assert edit.fontMetrics().horizontalAdvance(edit.text()) <= edit.width()
    assert edit.geometry().right() <= dialog.width()
    window._migration_dialog = None

    # names with & and < show as typed on line A, in the box and in the migration field
    typed = "A&B <x>"
    state = kicad_project.ProjectState(
        kicad_project.PROJECT, folder=tmp_path / "typed", name=typed, file=tmp_path / "typed" / f"{typed}.kicad_pro",
    )
    window._paint_project(state)
    assert window._project_folder.full_text() == str(tmp_path / "typed")
    assert window._project_folder.textFormat() == Qt.TextFormat.PlainText
    window._dest_combo.addItem(kicad_project.box_labels([state.file])[0])
    assert window._dest_combo.itemText(window._dest_combo.count() - 1) == typed
    dialog.set_destination(state.display, None, folder=str(state.folder))
    assert dialog.destination_text() == f"{typed} ({tmp_path / 'typed'})"
    dialog.close()


# -- Generate makes the ticks belong to the project it writes (CR-01, A6) ------------------------------

TICKS_CHANGED = "The ticks now come from the library lists of {name}. Check them, then press Generate Tables again."


def test_generate_reads_the_ticks_of_a_typed_project_first(qtbot, make_window, tmp_path, make_project):
    scan = ScanResult(
        symbol_libs=[sym("S1"), sym("S2", links=["F2"])],
        footprint_libs=[fp("F1"), fp("F2")],
    )
    window = make_window(scan)
    a = make_project(tmp_path / "a", "a", remember=False)
    b = make_project(tmp_path / "b", "b", remember=False)
    write_lists(a, {"S1": "Custom/Symbols/S1.kicad_sym"}, {"F1": "Custom/Footprints/F1.pretty"})
    write_lists(b, {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    pick(qtbot, window, a, "a")
    assert ticked(window) == (["S1"], ["F1"])
    before_a, before_b = folder_state(a), folder_state(b)
    window._log._text.clear()

    # a pasted folder, never confirmed: Ctrl+G arrives first
    window._dest_combo.setEditText(str(b))
    window._act_generate.trigger()
    settle(qtbot, window)

    assert folder_state(a) == before_a and folder_state(b) == before_b  # bytes and modification times
    assert not list(a.glob("*_backup_*")) and not list(b.glob("*_backup_*"))
    assert ticked(window) == (["S2"], ["F2"])
    lines = _lines(window)
    read = lines.index("Read the ticks from the library lists of b: 1 symbol and 1 footprint library are ticked.")
    warned = lines.index(TICKS_CHANGED.format(name="b"))
    assert read < warned
    assert COLORS["warning"].lower() in line_of(window, "The ticks now come from").lower()
    assert not any(line.startswith("Generating the library lists of") for line in lines)

    window._act_generate.trigger()
    settle(qtbot, window)

    text = log_text(window)
    assert "Wrote the library lists of b" in text or "The library lists of b are already up to date" in text
    assert "S2" in (b / "sym-lib-table").read_text(encoding="utf-8")
    assert "S1" not in (b / "sym-lib-table").read_text(encoding="utf-8")
    assert folder_state(a) == before_a


def test_ticks_never_read_count_as_another_project(qtbot, make_window, make_project, tmp_path):
    window = make_window(ticked_scan(), remember=False)
    project = make_window.project
    assert window._ticks_for is None
    window._dest_combo.setEditText(str(project))
    window._log._text.clear()

    window._on_generate()
    settle(qtbot, window)

    assert not (project / "sym-lib-table").exists() and not (project / "fp-lib-table").exists()
    assert "Read the ticks from the library lists of board" in log_text(window) or "has no library lists yet" in log_text(window)
    assert TICKS_CHANGED.format(name="board") in log_text(window)
    tick(window, "New", "NewFP")

    window._on_generate()
    settle(qtbot, window)

    assert (project / "sym-lib-table").is_file()
    assert "Wrote the library lists of board" in log_text(window)


def test_generate_on_the_project_the_ticks_come_from_writes_at_once(qtbot, make_window, tmp_path, make_project):
    window = make_window(ticked_scan())
    a = make_project(tmp_path / "a", "a", remember=False)
    pick(qtbot, window, a, "a")
    tick(window, "New", "NewFP")
    window._log._text.clear()

    window._on_generate()
    settle(qtbot, window)

    assert (a / "sym-lib-table").is_file()
    assert "The ticks now come from" not in log_text(window)
    assert "Read the ticks from" not in log_text(window)
    assert "Wrote the library lists of a" in log_text(window)


def test_migration_outcome_names_the_ticks_warning():
    from kicad_lib_manager.models import Issue

    text = TICKS_CHANGED.format(name="b")
    issues = [Issue(Severity.WARNING, "generate.ticks_changed", text)]
    assert main_window.MainWindow._generate_outcome(issues) == (text, Severity.WARNING)


# -- A typed .kicad_pro that does not exist is its own state (IN-05) -----------------------------------------

def test_typed_missing_project_file_is_refused(qtbot, make_window):
    from kicad_lib_manager.widgets.theme import AMBER

    window = make_window(ticked_scan())
    board = make_window.project
    before = folder_state(board)
    sentence = "The project file gone.kicad_pro does not exist. Press Browse... and pick a KiCad project."

    confirm(window, str(board / "gone.kicad_pro"))
    wait_for_line(qtbot, window)

    assert window._project_state.full_text() == f"⚠ {sentence}"  # the label may elide what it shows
    assert AMBER in window._project_state.styleSheet()
    assert kicad_project.state_note(window._project) == sentence  # the migration Result view's note

    window._log._text.clear()
    issues = window._on_generate()

    assert [(issue.code, issue.severity, issue.text) for issue in issues] == [
        ("generate.project_file_missing", Severity.ERROR, sentence),
    ]
    assert sentence in log_text(window)
    assert COLORS["error"].lower() in line_of(window, sentence).lower()
    assert folder_state(board) == before  # no write, no backup
    assert not list(board.glob("*_backup_*"))


# -- A pick waiting for a scan is read when any scan ends (WR-01) --------------------------------------------

def _hold_rescan_library(monkeypatch, *, fail=False):
    import copy
    import threading

    release = threading.Event()

    def held(root, previous, kind, rel_path, kicad_fp_dir=None, *, model_vars=None, prefixes=None):
        release.wait(20)
        return library_scanner.LibraryRescan(copy.deepcopy(previous), [], [])

    monkeypatch.setattr(main_window, "rescan_library", held)
    return release


def test_pending_ticks_read_after_a_library_rescan(qtbot, make_window, tmp_path, make_project, monkeypatch):
    scan = ScanResult(symbol_libs=[sym("S1"), sym("S2")], footprint_libs=[fp("F1")])
    window = make_window(scan)
    b = make_project(tmp_path / "b", "b", remember=False)
    write_lists(b, {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    tick(window, "S1")
    window._log._text.clear()
    release = _hold_rescan_library(monkeypatch)
    window._on_library_rescan_requested("symbol", "Custom/Symbols/S1.kicad_sym")
    qtbot.waitUntil(lambda: window._scan_running, timeout=5000)

    pick(qtbot, window, b, "b")

    assert "Read the ticks from" not in log_text(window)
    release.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    assert ticked(window) == (["S2"], [])
    assert log_text(window).count("Read the ticks from the library lists of b") == 1


def test_pending_ticks_read_after_a_failed_scan(qtbot, make_window, tmp_path, make_project, monkeypatch):
    import threading

    scan = ScanResult(symbol_libs=[sym("S1"), sym("S2")], footprint_libs=[fp("F1")])
    window = make_window(scan)
    b = make_project(tmp_path / "b", "b", remember=False)
    write_lists(b, {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    tick(window, "S1")
    window._log._text.clear()
    release = threading.Event()

    def failing_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None,
                     prefixes=None):
        release.wait(20)
        raise RuntimeError("disk gone")

    monkeypatch.setattr(main_window, "scan_all", failing_scan)
    window._on_rescan()
    qtbot.waitUntil(lambda: window._scan_running, timeout=5000)

    pick(qtbot, window, b, "b")

    assert "Read the ticks from" not in log_text(window)
    release.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    assert "Scan error: disk gone" in log_text(window)
    assert ticked(window) == (["S2"], [])
    assert log_text(window).count("Read the ticks from the library lists of b") == 1


def test_pending_ticks_dropped_for_a_non_project(qtbot, make_window, tmp_path, make_project, monkeypatch):
    import threading

    scan = ScanResult(symbol_libs=[sym("S1"), sym("S2")], footprint_libs=[fp("F1")])
    window = make_window(scan)
    b = make_project(tmp_path / "b", "b", remember=False)
    write_lists(b, {"S2": "Custom/Symbols/S2.kicad_sym"}, {})
    plain = tmp_path / "plain"
    plain.mkdir()
    tick(window, "S1")
    window._log._text.clear()
    release = threading.Event()

    def held_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None,
                  prefixes=None):
        release.wait(20)
        return scan

    monkeypatch.setattr(main_window, "scan_all", held_scan)
    window._on_rescan()
    qtbot.waitUntil(lambda: window._scan_running, timeout=5000)
    pick(qtbot, window, b, "b")
    assert window._ticks_pending

    confirm(window, str(plain))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    assert not window._ticks_pending

    release.set()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    assert "Read the ticks from" not in log_text(window)
    assert ticked(window) == (["S1"], [])
    assert "Kept 1 selection after rescan" in log_text(window) or "Kept 1 selections after rescan" in log_text(window)

    # a later Rescan reads nothing either and keeps the ticks
    window._log._text.clear()
    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    assert "Read the ticks from" not in log_text(window)
    assert ticked(window) == (["S1"], [])


# -- A refusal of Generate Tables also shows one dialog over the main window (A4) ------------------------------


def test_generate_refusal_shows_one_dialog(qtbot, make_window, monkeypatch, dialogs):
    window = make_window(ticked_scan())
    project = make_window.project
    put_lock(project)
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    monkeypatch.setattr(kicad_project, "process_check", lambda: ["kicad"])
    window._dest_combo.setEditText(str(project))

    window._act_generate.trigger()

    assert [(c.parent, c.title, c.lines, c.level, c.done) for c in dialogs.calls] == [
        (window, "Generate Tables", (kicad_project.PROJECT_OPEN_TEXT,), "warning", False),
    ]
    assert kicad_project.PROJECT_OPEN_TEXT in log_text(window)

    # KiCad's global settings folder: an error box, the same one dialog
    dialogs.calls.clear()
    window._dest_combo.setEditText(str(make_window.global_folder))
    window._act_generate.trigger()
    assert [(c.parent, c.title, c.lines, c.level) for c in dialogs.calls] == [
        (window, "Generate Tables", ("KiCad's global library lists are not written. Pick a KiCad project.",), "error"),
    ]

    # the Generate Tables button asks the same way
    dialogs.calls.clear()
    window._generate_btn.click()
    assert len(dialogs.calls) == 1


def test_generate_ticks_warning_shows_one_dialog(qtbot, make_window, tmp_path, make_project, dialogs):
    window = make_window(ticked_scan())
    other = make_project(tmp_path / "other", "other", remember=False)
    window._dest_combo.setEditText(str(other))

    window._act_generate.trigger()
    settle(qtbot, window)

    assert [(c.parent, c.title, c.lines, c.level) for c in dialogs.calls] == [
        (window, "Generate Tables", (TICKS_CHANGED.format(name="other"),), "warning"),
    ]


# -- Generate's failed write and its done-with-a-warning dialog (A4) -------------------------------------------


def test_generate_warnings_show_one_done_dialog(qtbot, make_window, tmp_path, dialogs):
    scan = _split_and_removed_scan()
    window = make_window(scan)
    project = make_window.project
    (project / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + _managed_row("G", "Custom/Symbols/G.kicad_sym") + ")\n", encoding="utf-8",
    )
    (make_window.global_folder / "sym-lib-table").write_text(
        "(sym_lib_table\n  (version 7)\n" + SHADOW_ROW + ")\n", encoding="utf-8",
    )
    # KiCad reads another folder than the library folder: the wrong-checkout text is the last line
    other = tmp_path / "other-checkout"
    (make_window.global_folder / "kicad_common.json").write_text(
        '{"environment": {"vars": {"KICAD_LIB_GITHUB": "' + other.as_posix() + '"}}}\n', encoding="utf-8",
    )
    window._dest_combo.setEditText(str(project))

    window._on_generate()
    settle(qtbot, window)

    assert len(dialogs.calls) == 1
    call = dialogs.calls[0]
    assert (call.parent, call.title, call.level, call.done) == (window, "Generate Tables", "warning", True)
    gone = (
        "Removed 1 symbol library from the library lists of board because it is no longer in your collection: G. "
        "Parts from it stop loading in this project."
    )
    split = (
        "1 footprint library is listed in board without a symbol library that uses it: SplitFP. "
        "Symbol and footprint libraries belong on or off together."
    )
    shadow = "KiCad's global lists also hold 1 of these libraries; this project uses its own row: New."
    assert list(call.lines[:3]) == [gone, split, shadow]
    assert len(call.lines) == 4 and "KiCad reads its libraries from" in call.lines[3]
    # the log keeps every one of those lines, in the order of the dialog
    lines = _lines(window)
    assert [lines.index(text) for text in call.lines[:3]] == sorted(lines.index(text) for text in call.lines[:3])
    assert call.lines[3] in lines


def test_generate_success_shows_no_dialog(qtbot, make_window, dialogs):
    window = make_window(ticked_scan())
    window._dest_combo.setEditText(str(make_window.project))

    window._on_generate()
    settle(qtbot, window)

    assert "Wrote the library lists of board" in log_text(window)
    assert dialogs.calls == []


def test_generate_write_failure_shows_an_error_dialog(qtbot, make_window, monkeypatch, dialogs):
    from kicad_lib_manager.models import Issue
    from kicad_lib_manager.table_generator import WriteResult

    window = make_window(ticked_scan())
    window._dest_combo.setEditText(str(make_window.project))
    failed = WriteResult(issues=[Issue(Severity.ERROR, "fs.write_failed", "Could not write sym-lib-table.")], failed=True)
    monkeypatch.setattr(main_window, "write_project_tables", lambda *args, **kwargs: failed)

    window._on_generate()
    settle(qtbot, window)

    assert [(c.parent, c.title, c.lines, c.level, c.done) for c in dialogs.calls] == [
        (window, "Generate Tables", ("Could not write sym-lib-table.",), "error", False),
    ]
    assert "Could not write sym-lib-table." in log_text(window)


# -- the path-variable step after Generate Tables: its window and its quiet (WR-02, WR-03) -----------------------


def test_generate_passes_its_window_to_the_path_variable_step(qtbot, make_window, monkeypatch, dialogs):
    from PySide6.QtWidgets import QWidget

    from kicad_lib_manager.models import Issue

    window = make_window(ticked_scan())
    window._dest_combo.setEditText(str(make_window.project))
    stand_in = QWidget()  # the migration window
    qtbot.addWidget(stand_in)
    seen = []

    def question(self, title, text, buttons, default):
        seen.append((title, getattr(self, "_question_parent", "missing")))
        return QMessageBox.StandardButton.Yes

    def asking_sync(root, *, running=None, confirm=None, **kwargs):
        assert confirm([("KICAD_LIB_GITHUB", None, "C:/x")]) is True
        return [Issue(Severity.WARNING, "config.kicad_running", "KiCad is open.")]

    monkeypatch.setattr(main_window.MainWindow, "_question", question)
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", asking_sync)

    window._on_generate(origin=stand_in)
    settle(qtbot, window)

    # the question and the dialog both open over the window Generate Tables was pressed in
    assert seen == [("Change KiCad path variables?", stand_in)]
    assert [(c.parent, c.title, c.level, c.done) for c in dialogs.calls] == [
        (stand_in, "KiCad Path Variables", "warning", True),
    ]
    assert window._question_parent is None and window._path_var_origin is None

    # from the main window the question opens over the main window (no parent of its own)
    seen.clear()
    dialogs.calls.clear()
    window._on_generate()
    settle(qtbot, window)
    assert seen == [("Change KiCad path variables?", None)]
    assert [(c.parent, c.title) for c in dialogs.calls] == [(window, "KiCad Path Variables")]


def test_generate_without_kicad_settings_shows_only_its_own_dialogs(qtbot, make_window, monkeypatch, tmp_path, dialogs):
    window = make_window(ticked_scan())
    window._dest_combo.setEditText(str(make_window.project))
    empty = tmp_path / "no_kicad_settings"
    empty.mkdir()
    real_sync = library_scanner.sync_kicad_path_vars

    def sync_without_settings(root, **kwargs):
        kwargs.setdefault("running", lambda: [])
        return real_sync(root, **kwargs, config_base=empty, backup_root=tmp_path / "backups")

    monkeypatch.setattr(main_window, "sync_kicad_path_vars", sync_without_settings)

    window._on_generate()
    settle(qtbot, window)
    window._on_generate()
    settle(qtbot, window)

    # the tables were written (no dialog of Generate's own) and the step that could not ask stays in the log
    assert "Wrote the library lists of board" in log_text(window) or "already up to date" in log_text(window)
    assert "KiCad's settings were not found, so the path variables were not changed." in log_text(window)
    assert [c for c in dialogs.calls if c.title == "KiCad Path Variables"] == []
    assert dialogs.calls == []


# -- the ticks wait for a project (A8, A10) -----------------------------------------------------------------------

TICKS_LOCKED = "Pick a KiCad project first: the ticks are the libraries of that project."


def _library_rows(window):
    """Every group row and library row of both trees (the add-on group excluded)."""
    rows = []
    for tree in (window._tree._sym_tree, window._tree._fp_tree):
        for index in range(tree.topLevelItemCount()):
            group = tree.topLevelItem(index)
            if group.data(0, Qt.ItemDataRole.UserRole + 2):
                continue
            rows.append(group)
            rows.extend(group.child(child) for child in range(group.childCount()))
    return rows


def _ticks_are_locked(window) -> bool:
    return window._tree.ticks_locked() and all(
        not row.flags() & Qt.ItemFlag.ItemIsUserCheckable for row in _library_rows(window)
    )


def test_ticks_locked_until_a_project_is_picked(qtbot, make_window):
    window = make_window(ticked_scan())
    project = make_window.project
    buttons = (window._select_all_btn, window._deselect_all_btn)
    assert not window._tree.ticks_locked()  # the remembered project is in the box

    window._dest_combo.setEditText("")
    window._resolve_project()

    assert _ticks_are_locked(window)
    for button in buttons:
        assert not button.isEnabled()
        assert button.toolTip() == button.statusTip() == TICKS_LOCKED
    assert window._tree.isEnabled()
    assert window._tree._sym_tree.headerItem().toolTip(0) == TICKS_LOCKED

    window._use_destination(str(project))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)

    assert not window._tree.ticks_locked()
    assert all(row.flags() & Qt.ItemFlag.ItemIsUserCheckable for row in _library_rows(window))
    for button in buttons:
        assert button.isEnabled()
        assert button.toolTip() == "" and button.statusTip() == ""
    assert window._generate_btn.isEnabled() and window._act_generate.isEnabled()


def test_locked_ticks_look_greyed_until_a_project_is_picked(qtbot, make_window):
    window = make_window(ticked_scan())
    project = make_window.project
    trees = (window._tree._sym_tree, window._tree._fp_tree)

    def first_row_greyed(tree) -> bool:
        return tree.itemDelegateForColumn(0).greyed(tree.indexFromItem(tree.topLevelItem(0), 0))

    assert not any(first_row_greyed(tree) for tree in trees)

    window._dest_combo.setEditText("")
    window._resolve_project()

    assert all(first_row_greyed(tree) is True for tree in trees)
    assert all(tree.isEnabled() and tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsEnabled for tree in trees)

    window._use_destination(str(project))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)

    assert not any(first_row_greyed(tree) for tree in trees)
    assert all(tree.isEnabled() and tree.topLevelItem(0).flags() & Qt.ItemFlag.ItemIsEnabled for tree in trees)


@pytest.mark.parametrize("kind", ["global", "plain", "several", "gone", "missing_file"])
def test_ticks_lock_follows_the_project_box_states(qtbot, make_window, tmp_path, make_project, kind):
    window = make_window(ticked_scan())
    project = make_window.project
    text = _unusable_text(kind, make_window, tmp_path, make_project)
    buttons = (window._select_all_btn, window._deselect_all_btn)

    confirm(window, text)
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)

    assert _ticks_are_locked(window)
    for button in buttons:
        assert not button.isEnabled()
        assert button.toolTip() == button.statusTip() == TICKS_LOCKED
    assert window._tree._fp_tree.headerItem().toolTip(0) == TICKS_LOCKED

    # text typed after the answer and not confirmed is no state: the ticks are editable, as Generate is enabled
    window._dest_combo.setEditText(text + "x")
    assert not window._tree.ticks_locked()
    assert all(row.flags() & Qt.ItemFlag.ItemIsUserCheckable for row in _library_rows(window))
    for button in buttons:
        assert button.isEnabled()
        assert button.toolTip() == "" and button.statusTip() == ""

    # confirming a project gives the ticks back
    confirm(window, str(project))
    wait_for_line(qtbot, window)
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    assert not window._tree.ticks_locked()
    assert all(button.isEnabled() for button in buttons)


def test_ticks_lock_while_the_folder_is_checked(qtbot, make_window, tmp_path, make_project, monkeypatch):
    import threading

    window = make_window(ticked_scan())
    first = make_project(tmp_path / "first", "first", remember=False)
    gate = threading.Event()
    real = kicad_project.resolve

    def slow(text, folders):
        gate.wait(10)
        return real(text, folders)

    monkeypatch.setattr(kicad_project, "resolve", slow)
    confirm(window, str(first))

    assert _ticks_are_locked(window)
    for button in (window._select_all_btn, window._deselect_all_btn):
        assert not button.isEnabled()
        assert button.toolTip() == button.statusTip() == "Checking the folder..."
    assert window._tree._sym_tree.headerItem().toolTip(0) == "Checking the folder..."

    gate.set()
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    assert not window._tree.ticks_locked()
    assert window._select_all_btn.isEnabled()
    assert window._select_all_btn.toolTip() == ""


def test_busy_reasons_win_over_the_tick_lock(qtbot, make_window):
    window = make_window(ticked_scan())
    window._dest_combo.setEditText("")
    window._resolve_project()
    buttons = (window._select_all_btn, window._deselect_all_btn)
    assert all(button.toolTip() == TICKS_LOCKED for button in buttons)

    # a running scan: the buttons have no tip of their own, the lock stays on the trees
    window._set_scan_running(True)
    for button in buttons:
        assert not button.isEnabled()
        assert button.toolTip() == button.statusTip() == ""
    assert window._tree.ticks_locked()
    window._set_scan_running(False)
    for button in buttons:
        assert not button.isEnabled()
        assert button.toolTip() == button.statusTip() == TICKS_LOCKED

    # the catalog's refresh overlay covers the trees
    window._refreshing = True
    window._refresh_busy_controls()
    assert not window._tree.isEnabled()
    for button in buttons:
        assert not button.isEnabled()
        assert button.toolTip() == button.statusTip() == ""
    window._refreshing = False
    window._refresh_busy_controls()
    assert window._tree.isEnabled()
    for button in buttons:
        assert not button.isEnabled()
        assert button.toolTip() == button.statusTip() == TICKS_LOCKED

    # with a project in the box a scan still disables them and the end gives them back
    window._use_destination(str(make_window.project))
    qtbot.waitUntil(lambda: window._project_check is None, timeout=10000)
    window._set_scan_running(True)
    assert not window._select_all_btn.isEnabled()
    window._set_scan_running(False)
    assert window._select_all_btn.isEnabled() and window._select_all_btn.toolTip() == ""


def test_programmatic_ticks_work_while_locked(qtbot, make_window):
    scan = ticked_scan()
    window = make_window(scan)
    project = make_window.project
    before = folder_state(project)
    window._dest_combo.setEditText("")
    window._resolve_project()
    assert _ticks_are_locked(window)
    sym_item = window._tree._sym_items[scan.symbol_libs[0].rel_path]
    assert sym_item.checkState(0) == Qt.CheckState.Checked

    # the read-back of a picked project (it holds no list, so nothing of ticked_scan is an Atomic_ library)
    state = kicad_project.resolve(str(project), [])
    assert state.kind == kicad_project.PROJECT
    window._apply_project_ticks(scan, state)
    window._populate_tree(scan)

    sym_item = window._tree._sym_items[scan.symbol_libs[0].rel_path]
    assert sym_item.checkState(0) == Qt.CheckState.Unchecked
    assert _ticks_are_locked(window)

    # a Rescan's populate keeps the lock and the ticks
    scan.symbol_libs[0].selected = True
    window._on_rescan()
    qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
    assert _ticks_are_locked(window)
    assert window._tree._sym_items[scan.symbol_libs[0].rel_path].checkState(0) == Qt.CheckState.Checked

    # nothing of it wrote or backed up a list
    assert folder_state(project) == before
