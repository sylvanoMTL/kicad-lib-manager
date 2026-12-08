"""Offscreen MainWindow tests for the import entry point and the post-install rescan (plan 05-01).

The harness mirrors tests/test_main_window.py (fixtures cannot be imported across test
modules): QSettings goes into tmp_path and scan, KiCad detection, the library folder passed to MainWindow and the KiCad
config writer are replaced before the window exists.
"""

import os
import re
import threading
import types
from dataclasses import replace
from pathlib import Path

import path_var_seam
import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDragEnterEvent, QDropEvent, QKeySequence
from PySide6.QtWidgets import QMessageBox
from zipfixtures import UL_ZIP, footprint_library_for

from kicad_lib_manager import kicad_project, library_scanner, main_window, settings
from kicad_lib_manager import table_generator as tg
from kicad_lib_manager.library_scanner import ConfirmAnswer
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.plan import InstallResult, ToolContext
from kicad_lib_manager.importer.planner import build_plan as real_build_plan
from kicad_lib_manager.models import (
    FootprintLibrary, Issue, ScanResult, Severity, SymbolLibrary,
)
from kicad_lib_manager.widgets import theme
from kicad_lib_manager.widgets.import_dialog import ImportCore, ImportDialog

LIB = "Atomic_Battery_Management"
FP_LIB = footprint_library_for(LIB)
SYM_REL = f"Custom/Symbols/{LIB}.kicad_sym"
FP_REL = f"Custom/Footprints/{FP_LIB}.pretty"
USB_LIB = "Atomic_Connector"
USB_FP_LIB = footprint_library_for(USB_LIB)
USB_SYM_REL = f"Custom/Symbols/{USB_LIB}.kicad_sym"
USB_FP_REL = f"Custom/Footprints/{USB_FP_LIB}.pretty"
FFC_LIB = "Atomic_Connector_Audio"
FFC_FP_LIB = footprint_library_for(FFC_LIB)
FFC_SYM_REL = f"Custom/Symbols/{FFC_LIB}.kicad_sym"
FFC_FP_REL = f"Custom/Footprints/{FFC_FP_LIB}.pretty"
NEW_LIB = "Atomic_Sensor_Temperature"
NEW_FP_LIB = footprint_library_for(NEW_LIB)
NEW_SYM_REL = f"Custom/Symbols/{NEW_LIB}.kicad_sym"
NEW_FP_REL = f"Custom/Footprints/{NEW_FP_LIB}.pretty"
NO_DEST = kicad_project.NO_PROJECT_TEXT


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    QSettings.setPath(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        str(tmp_path / "qsettings"),
    )
    file_name = Path(settings.get_settings().fileName()).resolve()
    assert tmp_path.resolve() in file_name.parents


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path, make_project):
    def make(results, repo=None, wait=True):
        repo = Path(repo) if repo is not None else tmp_path / "repo"
        repo.mkdir(parents=True, exist_ok=True)
        make_project(repo)  # the library folder is also the KiCad project the lists are written into
        fp_dir = tmp_path / "kicad_fp"
        fp_dir.mkdir(exist_ok=True)
        queue = list(results)
        calls = []

        def fake_scan(root, progress=None, kicad_fp_dir=None, *, skip=None, checking=None, model_vars=None, prefixes=None):
            calls.append((root, kicad_fp_dir))
            # A gated item reads the hooks to play the part of the real scan
            make.hooks = (skip, checking)
            item = queue.pop(0) if len(queue) > 1 else queue[0]
            return item() if callable(item) else item

        config_base = tmp_path / "kicad_cfg"
        config_base.mkdir(exist_ok=True)
        config_file = config_base / "10.0" / "kicad_common.json"
        config_file.parent.mkdir(exist_ok=True)
        config_file.write_text('{"environment": {"vars": null}}\n', encoding="utf-8")

        # A caller passing config_base or backup_root itself makes a duplicate-keyword
        # TypeError here, so nothing can reach the real KiCad config. The window passes its
        # own running (the names its worker found); a direct call gets "KiCad is closed".
        def fake_sync(repo_root, **kwargs):
            kwargs.setdefault("running", lambda: [])
            return library_scanner.sync_kicad_path_vars(
                repo_root,
                **kwargs,
                config_base=config_base,
                backup_root=tmp_path / "backups",
            )

        # D-26: the checkout check must never read the owner's real %APPDATA% KiCad
        # config either; this tree has no KICAD_LIB_GITHUB, so nothing changes here
        monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
        monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
        monkeypatch.setattr(main_window, "scan_all", fake_scan)
        monkeypatch.setattr(main_window, "sync_kicad_path_vars", fake_sync)
        make.calls = calls
        make.repo = repo
        make.config_file = config_file
        first = queue[0] if queue and isinstance(queue[0], ScanResult) else None
        declared = (
            ({lib.rel_path for lib in first.symbol_libs if lib.selected},
             {lib.rel_path for lib in first.footprint_libs if lib.selected})
            if first is not None else None
        )
        w = main_window.MainWindow(repo)
        qtbot.addWidget(w)
        if wait:
            qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
            if declared is not None and w._scan_result is first:
                # The start replaces the ticks by what the project's lists hold (D-07): exactly the libraries the
                # scan declares ticked are ticked by hand afterwards, as the owner would
                for lib in first.symbol_libs:
                    lib.selected = lib.rel_path in declared[0]
                for lib in first.footprint_libs:
                    lib.selected = lib.rel_path in declared[1]
                w._populate_tree(first)
        return w

    make.calls = []
    make.repo = None
    make.hooks = None

    # Patched at fixture level so no test can block on a real modal dialog;
    # tests set make.answer to choose the reply and read make.questions for the calls
    def fake_question(window, *args):
        make.questions.append((window, *args))
        return make.answer

    monkeypatch.setattr(main_window.MainWindow, "_question", fake_question)
    make.answer = QMessageBox.StandardButton.Yes
    make.questions = []
    # The path-variable question is the Now / After dialog (D-09): it records into the same list
    path_var_seam.install(monkeypatch, make.questions, lambda: make.answer)

    # The KiCad-open check runs on a worker thread: record where it ran and what it found.
    # make.running is the answer; make.running_queue (if not empty) gives one answer per check.
    make.running = []
    make.running_queue = []
    make.check_threads = []

    def fake_running():
        make.check_threads.append(threading.get_ident())
        if make.running_queue:
            return list(make.running_queue.pop(0))
        return list(make.running)

    # The KiCad-open dialog is replaced the same way as the Yes/No question, so no test blocks
    make.kicad_answers = []
    make.kicad_calls = []

    def fake_ask_kicad_open(self, changes, names):
        make.kicad_calls.append((changes, list(names)))
        if make.kicad_answers:
            return make.kicad_answers.pop(0)
        return ConfirmAnswer.DECLINE

    monkeypatch.setattr(main_window, "kicad_running", fake_running)
    monkeypatch.setattr(main_window.MainWindow, "_ask_kicad_open", fake_ask_kicad_open)
    return make


def settle(qtbot, w):
    """Wait until the off-thread KiCad check and the path-variable question are done."""
    qtbot.waitUntil(lambda: not w._path_var_busy, timeout=30000)


def scan_with(*, selected_usb=False, with_installed=True, peer=None, selected_peer=False,
              lib=LIB, with_ffc=False) -> ScanResult:
    """A scan holding the USB connector library and (optionally) the installed library, with an optional same-nickname peer."""
    symbols = [SymbolLibrary(USB_LIB, USB_SYM_REL, "Custom")]
    footprints = [FootprintLibrary(USB_FP_LIB, USB_FP_REL, "Custom")]

    def footprint_lib(nickname: str, rel_path: str) -> FootprintLibrary:
        """Every Custom symbol library shares Atomic_Footprints, so a scan lists that one folder once."""
        known = next((f for f in footprints if f.rel_path == rel_path), None)
        if known is None:
            known = FootprintLibrary(nickname, rel_path, "Custom")
            footprints.append(known)
        return known

    if with_ffc:
        symbols.append(SymbolLibrary(FFC_LIB, FFC_SYM_REL, "Custom"))
        footprint_lib(FFC_FP_LIB, FFC_FP_REL)
    if with_installed:
        sym = SymbolLibrary(lib, f"Custom/Symbols/{lib}.kicad_sym", "Custom")
        fp = footprint_lib(footprint_library_for(lib), f"Custom/Footprints/{footprint_library_for(lib)}.pretty")
        symbols.append(sym)
        if peer is not None:
            peer_sym = SymbolLibrary(LIB, f"{peer}/Symbols/{LIB}.kicad_sym", peer)
            peer_fp = FootprintLibrary(FP_LIB, f"{peer}/Footprints/{FP_LIB}.pretty", peer)
            sym.collision_peers = [peer_sym.rel_path]
            fp.collision_peers = [peer_fp.rel_path]
            peer_sym.collision_peers = [sym.rel_path]
            peer_fp.collision_peers = [fp.rel_path]
            peer_sym.selected = peer_fp.selected = selected_peer
            symbols.append(peer_sym)
            footprints.append(peer_fp)
    symbols[0].selected = footprints[0].selected = selected_usb
    return ScanResult(symbol_libs=symbols, footprint_libs=footprints)


def stub_plan(
    repo: Path,
    library: str = LIB,
    new_library: bool = False,
    *,
    new_symbol_lib: bool | None = None,
    new_footprint_lib: bool | None = None,
    footprint_library: str | None = None,
    pretty: str | None = None,
):
    """A stand-in plan; footprint_library names the footprint library, pretty the .pretty folder the plan writes."""
    layout = RepoLayout.for_repo(repo)
    footprint_library = footprint_library or footprint_library_for(library)
    return types.SimpleNamespace(
        symbol_name="CSD85301Q2",
        library=library,
        new_symbol_lib=new_library if new_symbol_lib is None else new_symbol_lib,
        new_footprint_lib=new_library if new_footprint_lib is None else new_footprint_lib,
        footprint_library=footprint_library,
        symbol_lib_path=layout.symbols_dir / f"{library}.kicad_sym",
        pretty_path=layout.footprints_dir / f"{pretty or footprint_library}.pretty",
        layout=layout,
    )


def install_result() -> InstallResult:
    return InstallResult(ok=True, library=LIB, new_library=False, touched=(), issues=())


def selected(result: ScanResult, rel_path: str) -> bool:
    libs = [*result.symbol_libs, *result.footprint_libs]
    return next(lib for lib in libs if lib.rel_path == rel_path).selected


def test_import_action_heads_the_file_menu(make_window):
    w = make_window([scan_with()])
    # Phase 19 (D-02): File holds Import Part..., a separator and Exit, nothing else
    bar = w.menuBar().actions()
    assert bar[0].text() == "&File"
    file_menu = w._file_menu
    assert file_menu is bar[0].menu()
    actions = file_menu.actions()
    first, second, third = actions
    assert first.text() == "&Import Part..."
    assert first.shortcut() == QKeySequence("Ctrl+I")
    assert first.statusTip() == "Import a vendor package (.zip or folder) into Custom/"
    assert first is w._act_import
    assert second.isSeparator()
    assert third.text() == "E&xit"
    assert w._act_catalog not in actions


def test_import_action_disabled_during_scan(qtbot, make_window):
    gate = threading.Event()

    def blocked():
        assert gate.wait(10)
        return scan_with()

    try:
        w = make_window([blocked], wait=False)
        assert w._worker is not None
        assert not w._act_import.isEnabled()
    finally:
        gate.set()
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    assert w._act_import.isEnabled()


def test_post_install_select_checks_installed_library(qtbot, make_window):
    first = scan_with(selected_usb=True)
    second = scan_with()
    w = make_window([first, second])
    # the user keeps the USB connector library checked in the GUI
    for lib in (*w._scan_result.symbol_libs, *w._scan_result.footprint_libs):
        lib.selected = lib.rel_path in (USB_SYM_REL, USB_FP_REL)
    before = len(make_window.calls)

    w._on_import_installed(install_result(), stub_plan(make_window.repo))
    assert w._worker is not None  # the scan starts at once (the fake scan itself runs on the worker)
    assert w._progress is None
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert len(make_window.calls) == before + 1
    result = w._scan_result
    assert selected(result, SYM_REL)
    assert selected(result, FP_REL)
    assert selected(result, USB_SYM_REL)
    assert selected(result, USB_FP_REL)
    assert w._pending_post_install is None
    item = w._tree._sym_items[SYM_REL]
    assert item.checkState(0) == Qt.CheckState.Checked


def test_post_install_select_waits_for_running_scan(qtbot, make_window):
    gate = threading.Event()
    running = scan_with()

    def blocked():
        assert gate.wait(10)
        return running

    final = scan_with()
    w = make_window([scan_with(), blocked, final])
    try:
        w._on_rescan()
        qtbot.waitUntil(lambda: len(make_window.calls) == 2, timeout=30000)
        assert w._worker is not None

        w._on_import_installed(install_result(), stub_plan(make_window.repo))
        assert len(make_window.calls) == 2  # no second scan while one runs
    finally:
        gate.set()
    qtbot.waitUntil(lambda: len(make_window.calls) == 3 and w._worker is None, timeout=30000)
    qtbot.wait(200)
    assert len(make_window.calls) == 3  # exactly one post-install scan
    assert not selected(running, SYM_REL)  # the scan that was already running did not apply it
    assert selected(final, SYM_REL)
    assert selected(final, FP_REL)


def test_post_install_select_unchecks_peer(qtbot, make_window):
    peer = "WurthElektronik"
    first = scan_with(peer=peer, selected_peer=True)
    second = scan_with(peer=peer, selected_peer=True)
    w = make_window([first, second])
    w._on_import_installed(install_result(), stub_plan(make_window.repo))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    result = w._scan_result
    peer_sym = f"{peer}/Symbols/{LIB}.kicad_sym"
    peer_fp = f"{peer}/Footprints/{FP_LIB}.pretty"
    assert selected(result, SYM_REL)
    assert selected(result, FP_REL)
    assert not selected(result, peer_sym)
    assert not selected(result, peer_fp)
    log = w._log._text.toPlainText()
    assert f"Unchecked {peer_sym}: {LIB} was just installed and has the same nickname" in log


def test_post_install_select_missing_library(qtbot, make_window):
    first = scan_with(selected_usb=True, with_installed=False)
    second = scan_with(selected_usb=True, with_installed=False)
    w = make_window([first, second])
    w._on_import_installed(install_result(), stub_plan(make_window.repo))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    result = w._scan_result
    assert [lib.rel_path for lib in result.symbol_libs if lib.selected] == [USB_SYM_REL]
    assert [lib.rel_path for lib in result.footprint_libs if lib.selected] == [USB_FP_REL]
    assert w._pending_post_install is None


def test_import_dialog_opens_window_modal(qtbot, make_window, tmp_path, monkeypatch):
    w = make_window([scan_with()])
    installed_calls = []
    monkeypatch.setattr(w, "_on_import_installed", lambda *args: installed_calls.append(args))
    package = tmp_path / "missing.zip"

    w._open_import(package)
    dialog = w._import_dialog
    assert isinstance(dialog, ImportDialog)
    assert dialog.windowModality() == Qt.WindowModality.WindowModal
    assert dialog.parent() is w

    dialog.installed.emit("result", "plan")
    assert installed_calls == [("result", "plan")]
    dialog.issues_logged.emit([Issue(Severity.WARNING, "x.y", "dialog says hello")])
    assert "dialog says hello" in w._log._text.toPlainText()

    w._open_import(package)  # a second open while one is showing creates nothing
    assert w._import_dialog is dialog

    dialog.reject()
    qtbot.waitUntil(lambda: w._import_dialog is None, timeout=30000)
    assert w._import_dialog is None


def test_main_window_rescans_after_import_dialog_fixes(qtbot, make_window, tmp_path, monkeypatch):
    backup_root = tmp_path / "atomic_backups"
    monkeypatch.setattr(main_window, "ATOMIC_BACKUP_ROOT", backup_root)
    w = make_window([scan_with()])
    scans: list[int] = []
    monkeypatch.setattr(w, "_start_scan", lambda *args, **kwargs: scans.append(1))

    w._open_import(tmp_path / "missing.zip")
    dialog = w._import_dialog
    assert isinstance(dialog, ImportDialog)
    assert dialog._atomic_backup_root == backup_root

    dialog.atomic_fixes_applied.emit([Issue(Severity.SUCCESS, "atomic.fixed", "fixed from the import dialog")])
    assert "fixed from the import dialog" in w._log._text.toPlainText()
    assert scans == [1]

    dialog.reject()
    qtbot.waitUntil(lambda: w._import_dialog is None, timeout=30000)
    assert w._import_dialog is None


# -- tables after the post-install rescan (plan 05-04, D-16, D-17) ---------------------------

def _managed(nick: str, rel: str) -> str:
    # D-20: a generated managed entry carries the description Generate/add-only would give it;
    # the window under test has no stock table, so stock is always {}
    descr = tg.library_description(nick, rel, {})
    return (
        f'  (lib (name "{nick}")(type "KiCad")(uri "${{KICAD_LIB_GITHUB}}/{rel}")'
        f'(options "")(descr "{descr}"))\n'
    )


EXT_SYM = '  (lib (name "Ext")(type "KiCad")(uri "C:/ext/Ext.kicad_sym")(options "")(descr ""))\n'
EXT_FP = '  (lib (name "ExtFP")(type "KiCad")(uri "C:/ext/ExtFP.pretty")(options "")(descr ""))\n'


def write_tables_in(repo: Path, sym_entries: str, fp_entries: str) -> tuple[bytes, bytes]:
    sym = f"(sym_lib_table\n  (version 7)\n{sym_entries})\n".encode("utf-8")
    fp = f"(fp_lib_table\n  (version 7)\n{fp_entries})\n".encode("utf-8")
    (repo / "sym-lib-table").write_bytes(sym)
    (repo / "fp-lib-table").write_bytes(fp)
    return sym, fp


def usb_tables(repo: Path, extra_sym: str = "", extra_fp: str = "", *, shared_listed: bool = True) -> tuple[bytes, bytes]:
    """Tables listing the USB symbol library; shared_listed=False leaves Atomic_Footprints out, so the first install adds it."""
    shared_entry = _managed(USB_FP_LIB, USB_FP_REL) if shared_listed else ""
    return write_tables_in(
        repo,
        EXT_SYM + _managed(USB_LIB, USB_SYM_REL) + extra_sym,
        EXT_FP + shared_entry + extra_fp,
    )


def log_text(w) -> str:
    return w._log._text.toPlainText()


def deselect_all_but_ffc(w):
    """The user's ungenerated selection: only the audio connector library is checked."""
    for lib in (*w._scan_result.symbol_libs, *w._scan_result.footprint_libs):
        lib.selected = lib.rel_path in (FFC_SYM_REL, FFC_FP_REL)


def test_tables_new_library_add_only(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    first = scan_with(with_installed=False, with_ffc=True)
    second = scan_with(lib=NEW_LIB, with_ffc=True)
    w = make_window([first, second], repo=repo)
    deselect_all_but_ffc(w)
    config_before = make_window.config_file.read_text(encoding="utf-8")

    w._on_import_installed(install_result(), stub_plan(repo, NEW_LIB, new_library=True))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    sym_line = _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8")
    fp_line = _managed(NEW_FP_LIB, NEW_FP_REL).encode("utf-8")
    sym_new = (repo / "sym-lib-table").read_bytes()
    fp_new = (repo / "fp-lib-table").read_bytes()
    assert sym_new == old_sym[:-2] + sym_line + b")\n"
    assert fp_new == old_fp[:-2] + fp_line + b")\n"
    assert FFC_LIB.encode() not in sym_new
    assert make_window.config_file.read_text(encoding="utf-8") != config_before
    assert "KICAD_LIB_GITHUB" in make_window.config_file.read_text(encoding="utf-8")
    # the post-install path asks through the same helper as Generate: the Now / After dialog (D-09)
    assert len(make_window.questions) == 1
    assert make_window.questions[0].title == "Change KiCad path variables?"
    assert f"Added {NEW_LIB} to sym-lib-table and {NEW_FP_LIB} to fp-lib-table" in log_text(w)
    assert w._pending_post_install is None
    # the ungenerated selection is still only in the GUI
    assert selected(w._scan_result, FFC_SYM_REL)


def test_tables_new_library_declined_keeps_kicad_config(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    first = scan_with(with_installed=False, with_ffc=True)
    second = scan_with(lib=NEW_LIB, with_ffc=True)
    make_window.answer = QMessageBox.StandardButton.No
    w = make_window([first, second], repo=repo)
    deselect_all_but_ffc(w)
    config_before = make_window.config_file.read_bytes()

    w._on_import_installed(install_result(), stub_plan(repo, NEW_LIB, new_library=True))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    sym_line = _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8")
    fp_line = _managed(NEW_FP_LIB, NEW_FP_REL).encode("utf-8")
    assert (repo / "sym-lib-table").read_bytes() == old_sym[:-2] + sym_line + b")\n"
    assert (repo / "fp-lib-table").read_bytes() == old_fp[:-2] + fp_line + b")\n"
    assert make_window.config_file.read_bytes() == config_before
    assert not (tmp_path / "backups").exists()
    assert len(make_window.questions) == 1
    assert make_window.questions[0].title == "Change KiCad path variables?"
    assert "KiCad path variables left unchanged" in log_text(w)


def test_tables_new_library_repoints_a_stale_entry(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, _ = usb_tables(repo, _managed(NEW_LIB, "Custom/Symbols/Gone.kicad_sym"))
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, NEW_LIB, True)

    sym_new = (repo / "sym-lib-table").read_bytes()
    assert sym_new == old_sym.replace(b"Custom/Symbols/Gone.kicad_sym", NEW_SYM_REL.encode())
    assert (repo / "sym-lib-table_backup_1").read_bytes() == old_sym
    updated = f"Updated: {NEW_LIB} in sym-lib-table now points at {NEW_SYM_REL}"
    assert updated in log_text(w)
    text, severity = dialog.rows["tables"]
    assert updated in text
    assert severity is Severity.SUCCESS


def test_tables_new_library_live_clash_warns(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    other = f"WurthElektronik/KiCad-Library/Symbols/{NEW_LIB}.kicad_sym"
    (repo / other).parent.mkdir(parents=True)
    (repo / other).write_text("(kicad_symbol_lib)", encoding="utf-8")
    old_sym, _ = usb_tables(repo, _managed(NEW_LIB, other))
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, NEW_LIB, True)

    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert not (repo / "sym-lib-table_backup_1").exists()
    clash = (
        f"Not added to sym-lib-table: the name {NEW_LIB} already points at {other}; "
        "KiCad still loads that library. Rename one of them."
    )
    assert clash in log_text(w)
    text, severity = dialog.rows["tables"]
    assert clash in text
    assert severity is Severity.WARNING


def test_tables_existing_library_not_in_tables_warns(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo)
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)
    config_before = make_window.config_file.read_bytes()

    w._on_import_installed(install_result(), stub_plan(repo))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))
    assert f"{LIB} is not in the library tables. Press Generate Tables to add it." in log_text(w)
    assert make_window.config_file.read_bytes() == config_before


def test_tables_existing_library_listed_no_warning(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, _managed(LIB, SYM_REL))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)

    w._on_import_installed(install_result(), stub_plan(repo))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))
    assert "is not in the library tables" not in log_text(w)


def test_tables_existing_library_repoints_a_stale_entry(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, _managed(LIB, "Custom/Symbols/Gone.kicad_sym"))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    assert (repo / "sym-lib-table").read_bytes() == old_sym.replace(
        b"Custom/Symbols/Gone.kicad_sym", SYM_REL.encode()
    )
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert (repo / "sym-lib-table_backup_1").read_bytes() == old_sym
    updated = f"Updated: {LIB} in sym-lib-table now points at {SYM_REL}"
    assert updated in log_text(w)
    text, severity = dialog.rows["tables"]
    assert updated in text
    assert severity is Severity.SUCCESS
    assert "generate_hint" not in dialog.rows
    assert "is not in the library tables" not in log_text(w)


def test_tables_existing_library_live_clash_warns(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    other = f"WurthElektronik/KiCad-Library/Symbols/{LIB}.kicad_sym"
    (repo / other).parent.mkdir(parents=True)
    (repo / other).write_text("(kicad_symbol_lib)", encoding="utf-8")
    old_sym, old_fp = usb_tables(repo, _managed(LIB, other))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))
    clash = (
        f"Not added to sym-lib-table: the name {LIB} already points at {other}; "
        "KiCad still loads that library. Rename one of them."
    )
    assert clash in log_text(w)
    text, severity = dialog.rows["tables"]
    assert clash in text
    assert severity is Severity.WARNING


def test_tables_written_even_when_rescan_fails(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)

    def failing():
        raise RuntimeError("scan boom")

    w = make_window([scan_with(with_installed=False, with_ffc=True), failing], repo=repo)
    deselect_all_but_ffc(w)
    before = w._scan_result

    w._on_import_installed(install_result(), stub_plan(repo, NEW_LIB, new_library=True))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert "Scan error: scan boom" in log_text(w)
    assert (repo / "sym-lib-table").read_bytes() == (
        old_sym[:-2] + _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8") + b")\n"
    )
    assert (repo / "fp-lib-table").read_bytes() == (
        old_fp[:-2] + _managed(NEW_FP_LIB, NEW_FP_REL).encode("utf-8") + b")\n"
    )
    assert w._scan_result is before
    assert selected(w._scan_result, FFC_SYM_REL)
    assert not selected(w._scan_result, USB_SYM_REL)
    assert w._pending_post_install is None


def test_post_install_reveal_current_rows(qtbot, make_window):
    w = make_window([scan_with(with_installed=False), scan_with()])

    w._on_import_installed(install_result(), stub_plan(make_window.repo))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert w._tree._sym_tree.currentItem() is w._tree._sym_items[SYM_REL]
    assert w._tree._fp_tree.currentItem() is w._tree._fp_items[FP_REL]
    assert w._tree._sym_items[SYM_REL].parent().isExpanded()
    assert w._tree._fp_items[FP_REL].parent().isExpanded()


def test_tables_missing_destination_logs_error(qtbot, make_window, tmp_path):
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)])
    gone = tmp_path / "gone"
    w._dest_combo.setCurrentText(str(gone))

    w._on_import_installed(install_result(), stub_plan(make_window.repo, NEW_LIB, new_library=True))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert kicad_project.MISSING_TEXT.format(folder=gone) in log_text(w)
    assert not gone.exists()
    assert w._pending_post_install is None


@pytest.mark.parametrize("blank", ["", "   "], ids=["empty", "spaces"])
def test_tables_blank_destination_writes_nothing(qtbot, make_window, tmp_path, monkeypatch, blank):
    # A new library needs a project to add its rows to; an install into an existing library refuses nothing (WR-04)
    new_library = True
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    lib = NEW_LIB
    w = make_window([scan_with(with_installed=False), scan_with(lib=lib)], repo=repo)
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    w._dest_combo.setCurrentText(blank)
    questions_before = len(make_window.questions)

    dialog, _ = run_install(qtbot, w, repo, lib, new_library)

    assert os.listdir(cwd) == []
    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))
    assert NO_DEST in log_text(w)
    assert dialog.rows["tables"] == (NO_DEST, Severity.WARNING)
    assert w._pending_post_install is None
    assert len(make_window.questions) == questions_before


# -- Install Part's Library tables step on the shared check (plan 18-02, TBL-03, D-02, D-04, D-05) --

def folder_snapshot(folder: Path) -> dict:
    """Every file of a folder with its bytes and modification time, to prove nothing was written."""
    return {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sorted(folder.iterdir()) if path.is_file()
    }


def refusal_case(name, tmp_path, make_window, make_project, monkeypatch):
    """The Destination text of a refusal, the folder the part is installed against, and the sentence and severity."""
    repo = make_window.repo
    if name == "empty":
        return "", kicad_project.NO_PROJECT_TEXT, Severity.WARNING
    if name == "missing":
        gone = tmp_path / "gone"
        return str(gone), kicad_project.MISSING_TEXT.format(folder=gone), Severity.ERROR
    if name == "global":
        folder = make_window.config_file.parent  # the synthetic KiCad 10.0 settings folder
        return str(folder), tg.GLOBAL_LISTS_TEXT, Severity.ERROR
    if name == "no_project":
        folder = tmp_path / "plain"
        folder.mkdir()
        return str(folder), kicad_project.NOT_A_PROJECT_TEXT, Severity.ERROR
    if name == "several":
        folder = make_project(tmp_path / "many", "alpha")
        make_project(folder, "beta")
        text = kicad_project.SEVERAL_TEXT.format(names=tg.capped_names(["alpha", "beta"], 5))
        return str(folder), text, Severity.ERROR
    assert name == "open"
    import json

    (repo / "~proj.kicad_pro.lck").write_text(
        json.dumps({"username": "me", "hostname": "PC1"}), encoding="utf-8"
    )
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    monkeypatch.setattr(kicad_project, "process_check", lambda: ["kicad"])
    return str(repo), kicad_project.PROJECT_OPEN_TEXT, Severity.WARNING


@pytest.mark.parametrize("case", ["empty", "missing", "global", "no_project", "several", "open"])
def test_install_refusals_fill_the_row(qtbot, make_window, make_project, tmp_path, monkeypatch, case, dialogs):
    # A new library must add its rows, so it runs the shared check first; an install into an existing library
    # checks only when a row must be repointed (WR-04, the tests below)
    new_library = True
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    lib = NEW_LIB
    w = make_window([scan_with(with_installed=False), scan_with(lib=lib)], repo=repo)
    global_folder = make_window.config_file.parent
    (global_folder / "sym-lib-table").write_bytes(b"(sym_lib_table\r\n  (version 7)\r\n)\r\n")
    (global_folder / "fp-lib-table").write_bytes(b"(fp_lib_table\r\n  (version 7)\r\n)\r\n")
    text, sentence, severity = refusal_case(case, tmp_path, make_window, make_project, monkeypatch)
    w._dest_combo.setCurrentText(text)
    watched = [repo, global_folder] + ([Path(text)] if text and Path(text).is_dir() else [])
    before = [folder_snapshot(folder) for folder in watched]
    questions_before = len(make_window.questions)

    dialog, _ = run_install(qtbot, w, repo, lib, new_library)

    assert dialog.rows["tables"] == (sentence, severity)
    assert sentence in log_text(w)
    assert [folder_snapshot(folder) for folder in watched] == before  # no list created, changed or backed up
    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))
    assert w._pending_post_install is None
    assert len(make_window.questions) == questions_before  # no path-variable question
    assert dialog.rows["library_list"][1] is Severity.SUCCESS  # the part stays installed
    # the one Install Part dialog says the same sentence at the refusal's level (A4); the row and the log keep it
    shown = [call for call in dialogs.calls if call.title == "Install Part"]
    assert [(call.lines, call.level, call.done) for call in shown] == [
        ((sentence,), "warning" if severity is Severity.WARNING else "error", False),
    ]
    assert shown[0].parent is dialog


def test_install_check_shows_a_busy_cursor(qtbot, make_window, make_project, tmp_path, monkeypatch, dialogs):
    """A9a: a new-library install checks the project under a wait cursor that is given back after the table step."""
    from PySide6.QtWidgets import QApplication

    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, shared_listed=False)
    lib = NEW_LIB
    w = make_window([scan_with(with_installed=False), scan_with(lib=lib)], repo=repo)
    text, sentence, severity = refusal_case("open", tmp_path, make_window, make_project, monkeypatch)
    seen = []

    def check():
        cursor = QApplication.overrideCursor()
        seen.append(None if cursor is None else cursor.shape())
        return ["kicad"]

    monkeypatch.setattr(kicad_project, "process_check", check)
    w._dest_combo.setCurrentText(text)

    dialog, _ = run_install(qtbot, w, repo, lib, True)

    assert dialog.rows["tables"] == (sentence, severity)
    assert seen == [Qt.CursorShape.WaitCursor]
    assert QApplication.overrideCursor() is None


def install_titles(dialogs) -> list:
    """The Install Part dialogs recorded so far."""
    return [call for call in dialogs.calls if call.title == "Install Part"]


def open_in_kicad(make_window, monkeypatch):
    """The library folder's project is open in KiCad: a lock of this user and host and a running KiCad."""
    import json

    (make_window.repo / "~proj.kicad_pro.lck").write_text(
        json.dumps({"username": "me", "hostname": "PC1"}), encoding="utf-8"
    )
    monkeypatch.setattr(kicad_project, "current_user", lambda: "me")
    monkeypatch.setattr(kicad_project, "current_hosts", lambda: frozenset({"pc1"}))
    monkeypatch.setattr(kicad_project, "process_check", lambda: ["kicad"])


def test_install_into_a_listed_library_needs_no_project_check(qtbot, make_window, tmp_path, monkeypatch, dialogs):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, _managed(LIB, SYM_REL))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)
    open_in_kicad(make_window, monkeypatch)

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    assert kicad_project.PROJECT_OPEN_TEXT not in log_text(w)
    assert dialog.rows["tables"] == ("Not needed: existing libraries", Severity.INFO)
    assert "generate_hint" not in dialog.rows
    assert install_titles(dialogs) == []
    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))


def test_install_keeps_the_generate_hint_with_the_project_open(qtbot, make_window, tmp_path, monkeypatch, dialogs):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo)  # the lists lack the installed library
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)
    open_in_kicad(make_window, monkeypatch)

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    hint = f"{LIB} is not in the library tables. Press Generate Tables to add it."
    assert kicad_project.PROJECT_OPEN_TEXT not in log_text(w)
    assert dialog.rows["tables"] == ("Not needed: existing libraries", Severity.INFO)
    assert dialog.rows["generate_hint"] == (f"⚠ {hint}", Severity.WARNING)
    assert hint in log_text(w)
    shown = install_titles(dialogs)
    assert [(call.lines, call.level, call.done) for call in shown] == [((hint,), "warning", True)]
    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))


def test_install_repoint_runs_the_project_check(qtbot, make_window, tmp_path, monkeypatch, dialogs):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, _managed(LIB, "Custom/Symbols/Gone.kicad_sym"))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)
    open_in_kicad(make_window, monkeypatch)

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    assert dialog.rows["tables"] == (kicad_project.PROJECT_OPEN_TEXT, Severity.WARNING)
    assert kicad_project.PROJECT_OPEN_TEXT in log_text(w)
    shown = install_titles(dialogs)
    assert [(call.lines, call.level, call.done) for call in shown] == [
        ((kicad_project.PROJECT_OPEN_TEXT,), "warning", False),
    ]
    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert not list(repo.glob("*_backup_*"))


@pytest.mark.parametrize("case", ["empty", "missing", "global", "no_project", "several"])
def test_install_into_an_existing_library_without_a_project_refuses_nothing(
    qtbot, make_window, make_project, tmp_path, monkeypatch, case, dialogs,
):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo)  # the lists lack the installed library
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)
    global_folder = make_window.config_file.parent
    text, sentence, _severity = refusal_case(case, tmp_path, make_window, make_project, monkeypatch)
    w._dest_combo.setCurrentText(text)
    watched = [repo, global_folder] + ([Path(text)] if text and Path(text).is_dir() else [])
    before = [folder_snapshot(folder) for folder in watched]

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    assert sentence not in log_text(w)
    assert dialog.rows["tables"] == ("Not needed: existing libraries", Severity.INFO)
    assert "generate_hint" not in dialog.rows  # there are no lists to read, so nothing is known about the library
    assert install_titles(dialogs) == []
    assert [folder_snapshot(folder) for folder in watched] == before
    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert w._pending_post_install is None


def test_install_writes_the_picked_project_lists(qtbot, make_window, make_project, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, NEW_LIB, True)

    added = f"Added {NEW_LIB} to sym-lib-table and {NEW_FP_LIB} to fp-lib-table"
    assert dialog.rows["tables"] == (added, Severity.SUCCESS)
    assert NEW_LIB in (repo / "sym-lib-table").read_text(encoding="utf-8")

    # A picked project that has no lists yet gets one-library lists from the install
    board = make_project(tmp_path / "board", "board")
    w._dest_combo.setCurrentText(str(board))

    dialog, _ = run_install(qtbot, w, repo, NEW_LIB, True)

    assert dialog.rows["tables"] == (added, Severity.SUCCESS)
    assert NEW_LIB in (board / "sym-lib-table").read_text(encoding="utf-8")
    assert NEW_FP_LIB in (board / "fp-lib-table").read_text(encoding="utf-8")


def global_row(name: str) -> str:
    return f'  (lib (name "{name}")(type "KiCad")(uri "${{KICAD_SYMBOL_DIR}}/{name}.kicad_sym")(options "")(descr "g"))\n'


def test_install_repointing_a_row_names_a_shadowed_global_library(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, _managed(LIB, "Custom/Symbols/Gone.kicad_sym"))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)
    global_sym = make_window.config_file.parent / "sym-lib-table"
    global_sym.write_text("(sym_lib_table\n  (version 7)\n" + global_row(LIB) + ")\n", encoding="utf-8")
    global_before = global_sym.read_bytes()
    settings.add_dest_to_history(str(tmp_path / "elsewhere" / "other.kicad_pro"))

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    updated = f"Updated: {LIB} in sym-lib-table now points at {SYM_REL}"
    shadow = f"KiCad's global lists also hold 1 of these libraries; this project uses its own row: {LIB}."
    text, severity = dialog.rows["tables"]
    assert text.startswith(updated)
    assert text.endswith(f" {shadow}")
    assert severity is Severity.WARNING
    assert shadow in log_text(w)
    assert settings.load_dest_history()[0] == str(next(repo.glob("*.kicad_pro")))
    assert global_sym.read_bytes() == global_before
    assert not list(global_sym.parent.glob("*_backup_*"))


def test_install_that_changes_nothing_leaves_the_recent_list(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, _managed(LIB, SYM_REL))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)
    global_sym = make_window.config_file.parent / "sym-lib-table"
    global_sym.write_text("(sym_lib_table\n  (version 7)\n" + global_row(LIB) + ")\n", encoding="utf-8")
    elsewhere = str(tmp_path / "elsewhere" / "other.kicad_pro")
    settings.add_dest_to_history(elsewhere)

    run_install(qtbot, w, repo, LIB, False)

    assert "KiCad's global lists also hold" not in log_text(w)
    assert settings.load_dest_history()[0] == elsewhere


# -- drag and drop, toolbar button and busy state (plan 05-08, UX-01, D-03, D-19) -------------

BUSY_TEXT = "Import is unavailable while a scan is running."


def _mime(*paths) -> QMimeData:
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    return mime


def _drop_event(mime: QMimeData) -> QDropEvent:
    event = QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, mime,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    event.setAccepted(False)
    return event


def _enter_event(mime: QMimeData) -> QDragEnterEvent:
    event = QDragEnterEvent(
        QPoint(10, 10), Qt.DropAction.CopyAction, mime,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    event.setAccepted(False)
    return event


@pytest.fixture
def opened(monkeypatch):
    """Record the path each _open_import call receives."""
    calls = []
    monkeypatch.setattr(
        main_window.MainWindow, "_open_import", lambda self, path=None: calls.append(path)
    )
    return calls


def test_drop_one_zip_opens_dialog(qtbot, make_window, opened, tmp_path):
    w = make_window([scan_with()])
    zip_path = tmp_path / "Part.ZIP"
    zip_path.write_bytes(b"PK")
    mime = _mime(zip_path)
    event = _drop_event(mime)
    w.dropEvent(event)
    assert event.isAccepted()
    qtbot.waitUntil(lambda: opened == [zip_path])  # the window opens once the drop has ended

    folder = tmp_path / "vendor_folder"
    folder.mkdir()
    mime2 = _mime(folder)
    w.dropEvent(_drop_event(mime2))
    qtbot.waitUntil(lambda: opened == [zip_path, folder])


def test_accepted_drop_opens_the_import_window_after_the_drop(qtbot, make_window, opened, tmp_path):
    w = make_window([scan_with()])
    zip_path = tmp_path / "Part.zip"
    zip_path.write_bytes(b"PK")
    mime = _mime(zip_path)
    event = _drop_event(mime)

    w.dropEvent(event)

    # inside the drop nothing is opened: the drag source is not held by a window or a box (WR-01)
    assert event.isAccepted()
    assert opened == []
    qtbot.waitUntil(lambda: opened == [zip_path])
    qtbot.wait(50)
    assert opened == [zip_path]  # once


def test_drop_several_paths_refused(make_window, opened, tmp_path):
    w = make_window([scan_with()])
    one = tmp_path / "a.zip"
    two = tmp_path / "b.zip"
    one.write_bytes(b"PK")
    two.write_bytes(b"PK")
    mime = _mime(one, two)
    event = _drop_event(mime)
    w.dropEvent(event)
    assert opened == []
    assert not event.isAccepted()
    log = w._log._text.toPlainText()
    assert "Drop ignored: drop one .zip file or one folder at a time." in log
    assert theme.AMBER.lower() in w._log._text.toHtml().lower()  # logged at warning level


def test_drop_wrong_type_refused(make_window, opened, tmp_path):
    w = make_window([scan_with()])
    deep = tmp_path / "some" / "very" / "long" / "folder"
    deep.mkdir(parents=True)
    notes = deep / "notes.txt"
    notes.write_text("x", encoding="utf-8")
    mime = _mime(notes)
    event = _drop_event(mime)
    w.dropEvent(event)
    assert opened == []
    assert not event.isAccepted()
    log = w._log._text.toPlainText()
    assert "Drop ignored: 'notes.txt' is not a .zip file or a folder." in log
    assert "very" not in log  # base name only


def test_drop_refused_while_busy(make_window, opened, tmp_path):
    w = make_window([scan_with()])
    zip_path = tmp_path / "Part.zip"
    zip_path.write_bytes(b"PK")
    mime = _mime(zip_path)

    w._worker = object()  # a scan is running
    try:
        enter = _enter_event(mime)
        w.dragEnterEvent(enter)
        assert not enter.isAccepted()
        assert w.statusBar().currentMessage() == BUSY_TEXT
        w.statusBar().clearMessage()
        drop = _drop_event(mime)
        w.dropEvent(drop)
        assert not drop.isAccepted()
        assert w.statusBar().currentMessage() == BUSY_TEXT
    finally:
        w._worker = None

    w.statusBar().clearMessage()
    w._import_dialog = object()  # the import dialog is open
    try:
        enter = _enter_event(mime)
        w.dragEnterEvent(enter)
        assert not enter.isAccepted()
        assert w.statusBar().currentMessage() == BUSY_TEXT
        drop = _drop_event(mime)
        w.dropEvent(drop)
        assert not drop.isAccepted()
    finally:
        w._import_dialog = None
    assert opened == []


def test_ignored_drop_shows_its_dialog_after_the_drop(qtbot, make_window, opened, tmp_path, dialogs):
    w = make_window([scan_with()])
    one = tmp_path / "a.zip"
    two = tmp_path / "b.zip"
    one.write_bytes(b"PK")
    two.write_bytes(b"PK")
    sentence = "Drop ignored: drop one .zip file or one folder at a time."
    several = _mime(one, two)  # the event does not own its mime data: keep it alive
    event = _drop_event(several)

    w.dropEvent(event)

    # inside the drop: the decision and the log line, no box (a box would hold the drag source, WR-01)
    assert not event.isAccepted()
    assert sentence in w._log._text.toPlainText()
    assert dialogs.calls == []
    # on the next turn of the event loop: the one dialog, and no second one
    qtbot.waitUntil(lambda: len(dialogs.calls) == 1)
    qtbot.wait(50)
    assert [(c.parent, c.title, c.lines, c.level, c.done) for c in dialogs.calls] == [
        (w, "Import Part", (sentence,), "warning", False),
    ]
    assert opened == []


def test_ignored_drop_shows_a_dialog(qtbot, make_window, opened, tmp_path, dialogs):
    w = make_window([scan_with()])
    one = tmp_path / "a.zip"
    two = tmp_path / "b.zip"
    one.write_bytes(b"PK")
    two.write_bytes(b"PK")
    notes = tmp_path / "notes.txt"
    notes.write_text("x", encoding="utf-8")

    # the events do not own their mime data: keep it alive
    several, text_file, single = _mime(one, two), _mime(notes), _mime(one)
    w.dropEvent(_drop_event(several))
    w.dropEvent(_drop_event(text_file))
    qtbot.waitUntil(lambda: len(dialogs.calls) == 2)

    sentences = (
        "Drop ignored: drop one .zip file or one folder at a time.",
        "Drop ignored: 'notes.txt' is not a .zip file or a folder.",
    )
    assert [(c.parent, c.title, c.lines, c.level, c.done) for c in dialogs.calls] == [
        (w, "Import Part", (sentences[0],), "warning", False),
        (w, "Import Part", (sentences[1],), "warning", False),
    ]
    log = w._log._text.toPlainText()
    assert all(sentence in log for sentence in sentences)

    # an accepted drop opens the import window and shows no dialog
    del dialogs.calls[:]
    w.dropEvent(_drop_event(single))
    qtbot.waitUntil(lambda: opened == [one])
    assert dialogs.calls == []

    # a drag refused while a scan runs stays a status-bar message: no drop happens
    w._worker = object()
    try:
        w.dragEnterEvent(_enter_event(single))
        w.dropEvent(_drop_event(single))
    finally:
        w._worker = None
    assert w.statusBar().currentMessage() == BUSY_TEXT
    assert dialogs.calls == []


def test_drag_enter_accepts_urls_when_idle(make_window, tmp_path):
    w = make_window([scan_with()])
    zip_path = tmp_path / "Part.zip"
    zip_path.write_bytes(b"PK")
    with_urls = _mime(zip_path)
    enter = _enter_event(with_urls)
    w.dragEnterEvent(enter)
    assert enter.isAccepted()

    text_only = QMimeData()
    text_only.setText("hello")
    enter = _enter_event(text_only)
    w.dragEnterEvent(enter)
    assert not enter.isAccepted()


def test_busy_state_controls(qtbot, make_window):
    w = make_window([scan_with()])
    controls = (
        w._act_import, w._import_part_action, w._import_bar_button, w._select_all_btn, w._deselect_all_btn,
        w._rescan_btn, w._act_rescan, w._act_set_kicad_path, w._act_generate,
        w._generate_btn,
    )
    w._set_scan_running(True)
    assert [c.isEnabled() for c in controls] == [False] * len(controls)
    w._set_scan_running(False)
    assert [c.isEnabled() for c in controls] == [True] * len(controls)


def test_action_bar_between_the_project_box_and_the_trees(qtbot, make_window, monkeypatch):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QAbstractButton, QGroupBox, QPushButton, QToolButton, QWidget

    w = make_window([scan_with()])
    w.resize(1000, 700)
    w.show()
    qtbot.waitExposed(w)
    # A11: one slim row, no box and no title, between the KiCad project box and the trees
    bar = w._action_bar
    assert isinstance(bar, QWidget) and not isinstance(bar, QGroupBox)
    top = lambda widget: widget.mapTo(w, QPoint(0, 0)).y()  # noqa: E731
    assert top(bar) >= top(w._project_box) + w._project_box.height()
    assert top(bar) + bar.height() <= top(w._tree)
    button = w._import_bar_button
    assert isinstance(button, QPushButton)
    assert button.parent() is bar
    assert button.text() == "+ Import Part into Custom..."
    assert button.toolTip() == "Import a vendor package (Ctrl+I)"
    assert w._rescan_btn.parent() is bar
    assert w._rescan_btn.toolTip() == "Rescan repository for libraries (Ctrl+Shift+R)"
    left = lambda widget: widget.mapTo(bar, QPoint(0, 0)).x()  # noqa: E731
    assert left(button) < left(w._rescan_btn)

    calls = []
    monkeypatch.setattr(w, "_open_import", lambda *args: calls.append(args))
    button.click()
    assert calls == [()]
    rescans = []
    monkeypatch.setattr(w, "_on_rescan", lambda *args: rescans.append(args))
    w._rescan_btn.clicked.disconnect()
    w._rescan_btn.clicked.connect(w._on_rescan)
    w._rescan_btn.click()
    assert len(rescans) == 1

    # The Symbols heading holds Select All and Deselect All and no other button; nothing in the trees offers Import Part
    heading = [
        b for b in w._tree.findChildren(QAbstractButton)
        if b.isVisibleTo(w._tree) and b.mapTo(w._tree, QPoint(0, 0)).y() < w._tree._sym_tree.mapTo(w._tree, QPoint(0, 0)).y()
    ]
    assert sorted(b.text() for b in heading) == ["Deselect All", "Select All"]
    assert not [b for b in w._tree.findChildren(QAbstractButton) if "Import Part" in b.text()]
    sym = w._tree._sym_tree
    for index in range(sym.topLevelItemCount()):
        item = sym.topLevelItem(index)
        assert all(sym.itemWidget(item, column) is None for column in range(sym.columnCount()))

    # The Library collection box holds no button of its own: only the notice's dismiss button is left in it
    box = w._collection_box
    assert box.findChildren(QPushButton) == []
    assert box.findChildren(QToolButton) == [tb for tb in box.findChildren(QToolButton) if w._checkout_banner.isAncestorOf(tb)]
    assert len(box.findChildren(QToolButton)) == 1
    layout = box.layout()
    assert all(layout.itemAt(i).layout() is None for i in range(layout.count()))
    # With no source sentence, tag or notice, the folder line is the only visible child of the box
    for hidden in (w._root_source, w._root_tag, w._checkout_banner):
        hidden.hide()
    assert [child for child in box.findChildren(QWidget) if child.isVisibleTo(box)] == [w._root_path]


def test_rescan_follows_the_import_button(qtbot, make_window, monkeypatch):
    """A14: Rescan sits right after the green Import button at the same height; nothing is at the right end."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QSpacerItem, QWidget

    w = make_window([scan_with()])
    w.resize(1000, 700)
    w.show()
    qtbot.waitExposed(w)
    bar = w._action_bar
    layout = bar.layout()
    # the layout order is the green button, Rescan, the Commit Changes (n) button (hidden here: nothing waits) and the
    # stretch (plan 22-08)
    assert layout.count() == 4
    assert layout.itemAt(0).widget() is w._import_bar_button
    assert layout.itemAt(1).widget() is w._rescan_btn
    assert layout.itemAt(2).widget() is w._commit_changes_btn and w._commit_changes_btn.isHidden()
    assert isinstance(layout.itemAt(3), QSpacerItem)
    assert [c for c in bar.findChildren(QWidget) if c.isVisibleTo(bar)] == [w._import_bar_button, w._rescan_btn]
    green, rescan = w._import_bar_button, w._rescan_btn
    pos = lambda widget: widget.mapTo(bar, QPoint(0, 0))  # noqa: E731
    gap = pos(rescan).x() - (pos(green).x() + green.width())
    assert 0 <= gap <= 12
    # same top and same height; Rescan's minimum height follows the green button's size hint
    assert rescan.minimumHeight() == green.sizeHint().height()
    assert pos(rescan).y() == pos(green).y()
    assert rescan.height() == green.height()
    # the rest of the row is empty
    assert bar.width() - (pos(rescan).x() + rescan.width()) > bar.width() / 3
    # Rescan keeps the normal look; the green button keeps the accent look
    assert rescan.styleSheet() == ""
    assert green.styleSheet() == theme.ACCENT_BUTTON_QSS
    assert green.toolTip() == "Import a vendor package (Ctrl+I)"
    assert rescan.toolTip() == "Rescan repository for libraries (Ctrl+Shift+R)"
    assert w._act_import.shortcut() == QKeySequence("Ctrl+I")
    assert w._act_rescan.shortcut() == QKeySequence("Ctrl+Shift+R")
    # both buttons still act
    calls = []
    monkeypatch.setattr(w, "_open_import", lambda *args: calls.append(args))
    green.click()
    assert calls == [()]
    rescans = []
    monkeypatch.setattr(w, "_on_rescan", lambda *args: rescans.append(args))
    rescan.clicked.disconnect()
    rescan.clicked.connect(w._on_rescan)
    rescan.click()
    assert len(rescans) == 1


def test_import_bar_button_is_green_with_readable_text(make_window):
    w = make_window([scan_with()])
    assert w._import_bar_button.styleSheet() == theme.ACCENT_BUTTON_QSS
    lines = theme.ACCENT_BUTTON_QSS.splitlines()
    plain = next(line for line in lines if line.startswith("QPushButton {"))
    hover = next(line for line in lines if line.startswith("QPushButton:hover"))
    disabled = next(line for line in lines if line.startswith("QPushButton:disabled"))

    def colour(rule: str, prop: str) -> str:
        return re.search(rf"(?<![-\w]){prop}: (#[0-9A-Fa-f]{{6}}|white)", rule).group(1)

    def luminance(value: str) -> float:
        value = "#FFFFFF" if value == "white" else value
        channels = [int(value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    def contrast(a: str, b: str) -> float:
        hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    assert colour(plain, "background-color") == "#107C10" and colour(plain, "color") == "white"
    assert colour(hover, "background-color") != colour(plain, "background-color")
    assert contrast("white", colour(plain, "background-color")) >= 4.5
    assert contrast("white", colour(hover, "background-color")) >= 4.5
    assert disabled in theme.PRIMARY_BUTTON_QSS.splitlines()
    assert "padding: 8px 16px" in plain and "min-height: 12px" in plain
    assert colour(plain, "background-color") != "#0078D4"


def test_import_bar_button_follows_the_action(make_window):
    w = make_window([scan_with()])
    button = w._import_bar_button
    action = w._import_part_action
    action.setEnabled(False)
    assert not button.isEnabled()
    action.setToolTip("x")
    action.setStatusTip("y")
    assert button.toolTip() == "x" and button.statusTip() == "y"
    action.setEnabled(True)
    assert button.isEnabled()


def test_generate_button_primary_style(make_window):
    w = make_window([scan_with()])
    assert w._generate_btn.styleSheet() == theme.PRIMARY_BUTTON_QSS


# -- plan 05-11 Task 1: the main window cannot close an installing dialog (D-10, T-05-33) -------------

def test_main_window_close_ignored_while_installing(make_window):
    w = make_window([scan_with()])
    w._import_dialog = types.SimpleNamespace(
        is_installing=lambda: True, is_finishing=lambda: False, reject=lambda: pytest.fail("rejected")
    )
    try:
        event = QCloseEvent()
        w.closeEvent(event)
        assert not event.isAccepted()
    finally:
        w._import_dialog = None


# -- plan 06-06 Task 1: nor can it close a dialog that runs a git job (D-07, T-06-24) -----------------

def test_main_window_close_ignored_while_committing(make_window):
    w = make_window([scan_with()])
    w._import_dialog = types.SimpleNamespace(
        is_installing=lambda: False,
        is_committing=lambda: True,
        is_finishing=lambda: False,
        reject=lambda: pytest.fail("rejected"),
    )
    try:
        event = QCloseEvent()
        w.closeEvent(event)
        assert not event.isAccepted()
    finally:
        w._import_dialog = None


# -- plan 11-09 Task 1: the read-only probe does not keep the window open (IN-02) ---------------------

def test_main_window_closes_while_probe_runs(make_window):
    w = make_window([scan_with()])
    rejected = []
    w._import_dialog = types.SimpleNamespace(
        is_installing=lambda: False,
        is_committing=lambda: False,
        is_probing=lambda: True,
        is_finishing=lambda: False,
        reject=lambda: rejected.append(True),
    )
    try:
        event = QCloseEvent()
        w.closeEvent(event)
        assert event.isAccepted()
        assert rejected == [True]
    finally:
        w._import_dialog = None


# -- plan 05-11 Task 2: the status rows of the Result view (POST-01, POST-02, D-16, D-17) ----------------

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


def installed_for(lib: str, new_library: bool) -> InstallResult:
    return InstallResult(ok=True, library=lib, new_library=new_library, touched=(), issues=())


def run_install(qtbot, w, repo, lib, new_library, **plan_options):
    """Report an install to the window with a recording dialog; return the dialog and the rows seen at once."""
    dialog = RecordingDialog()
    w._import_dialog = dialog
    try:
        w._on_import_installed(
            installed_for(lib, new_library), stub_plan(repo, lib, new_library=new_library, **plan_options)
        )
        at_once = dict(dialog.rows)
        qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
        settle(qtbot, w)
    finally:
        w._import_dialog = None
    return dialog, at_once


def test_status_rows_new_library_settle(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    dialog, at_once = run_install(qtbot, w, repo, NEW_LIB, True)

    assert at_once == {
        "library_list": ("Rescanning...", Severity.INFO),
        "tables": ("Updating...", Severity.INFO),
    }
    assert dialog.rows == {
        "library_list": (f"Updated; {NEW_LIB} is selected", Severity.SUCCESS),
        "tables": (f"Added {NEW_LIB} to sym-lib-table and {NEW_FP_LIB} to fp-lib-table", Severity.SUCCESS),
    }
    assert w.statusBar().currentMessage() == f"Installed CSD85301Q2 into {NEW_LIB}"


def test_post_install_check_runs_off_gui_thread(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    run_install(qtbot, w, repo, NEW_LIB, True)

    assert len(make_window.check_threads) == 1
    assert make_window.check_threads[0] != threading.main_thread().ident


def test_status_rows_existing_library_hint(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo)
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)

    dialog, at_once = run_install(qtbot, w, repo, LIB, False)

    assert at_once == {
        "library_list": ("Rescanning...", Severity.INFO),
        "tables": ("Not needed: existing libraries", Severity.INFO),
    }
    assert dialog.rows == {
        "library_list": (f"Updated; {LIB} is selected", Severity.SUCCESS),
        "tables": ("Not needed: existing libraries", Severity.INFO),
        "generate_hint": (
            f"⚠ {LIB} is not in the library tables. Press Generate Tables to add it.", Severity.WARNING,
        ),
    }


def test_status_rows_existing_library_listed_has_no_hint(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, _managed(LIB, SYM_REL), _managed(FP_LIB, FP_REL))
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, LIB, False)

    assert "generate_hint" not in dialog.rows
    assert dialog.rows["tables"] == ("Not needed: existing libraries", Severity.INFO)


def replace_plan(repo: Path, library: str = LIB, **plan_options):
    """A stand-in for the plan of a replace: the stand-in plan with the one flag the window reads."""
    plan = stub_plan(repo, library, **plan_options)
    plan.is_replace = True
    return plan


def run_replace(qtbot, w, repo, library: str = LIB, new_library: bool = False):
    """Report a replace to the window with a recording dialog; return the dialog."""
    dialog = RecordingDialog()
    w._import_dialog = dialog
    try:
        w._on_import_installed(installed_for(library, new_library), replace_plan(repo, library, new_library=new_library))
        qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
        settle(qtbot, w)
    finally:
        w._import_dialog = None
    return dialog


def test_a_replace_says_replaced_counts_custom_again_and_opens_no_warning_dialog(
    qtbot, make_window, tmp_path, dialogs, _no_git_state_read
):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo)  # the library is in no table: the install says so as a warning, in its rows and its dialog
    w = make_window([scan_with(with_installed=False), scan_with(), scan_with()], repo=repo)

    # the same install, once as an import: the hint is a warning, so the table step opens its done-with-a-warning dialog
    before = len(_no_git_state_read.calls)
    run_install(qtbot, w, repo, LIB, False)
    plain_reads = len(_no_git_state_read.calls) - before
    assert [(call.title, call.done) for call in dialogs.calls] == [("Install Part", True)]
    assert w.statusBar().currentMessage() == f"Installed CSD85301Q2 into {LIB}"
    dialogs.calls.clear()

    before = len(_no_git_state_read.calls)
    dialog = run_replace(qtbot, w, repo)
    replace_reads = len(_no_git_state_read.calls) - before

    assert w.statusBar().currentMessage() == f"Replaced CSD85301Q2 in {LIB}"
    assert dialog.rows["library_list"] == (f"Updated; {LIB} is selected", Severity.SUCCESS)
    assert dialog.rows["generate_hint"][1] is Severity.WARNING  # the rows carry the line ...
    assert dialogs.calls == []  # ... and no done-with-a-warning dialog opens
    assert replace_reads == plain_reads + 1  # Custom changed (and files were deleted): the count is read once more
    assert w._pending_post_install is None


def test_a_replace_titles_the_dialog_of_a_real_problem_replace_part(qtbot, make_window, tmp_path, dialogs):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)
    w._dest_combo.setCurrentText("")  # no KiCad project: the table step that must add a row refuses

    dialog = run_replace(qtbot, w, repo, NEW_LIB, new_library=True)

    assert dialog.rows["tables"] == (NO_DEST, Severity.WARNING)
    assert [(call.title, call.lines, call.level) for call in dialogs.calls] == [("Replace Part", (NO_DEST,), "warning")]
    assert (repo / "sym-lib-table").read_bytes() == old_sym and (repo / "fp-lib-table").read_bytes() == old_fp


def test_status_rows_new_library_already_listed(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, _managed(NEW_LIB, NEW_SYM_REL), _managed(NEW_FP_LIB, NEW_FP_REL))
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, NEW_LIB, True)

    assert dialog.rows["tables"] == (f"sym-lib-table already lists {NEW_LIB}; not changed; fp-lib-table already lists {NEW_FP_LIB}; not changed", Severity.INFO)


def test_status_rows_library_not_in_scan(qtbot, make_window, tmp_path):
    w = make_window([scan_with(with_installed=False), scan_with(with_installed=False)])

    dialog, _ = run_install(qtbot, w, make_window.repo, LIB, False)

    assert dialog.rows["library_list"] == (f"Updated; {LIB} was not found in the scan", Severity.WARNING)


def test_status_rows_rescan_failed_and_table_error(qtbot, make_window, tmp_path):
    import os
    import stat

    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo)

    def failing():
        raise RuntimeError("scan boom")

    w = make_window([scan_with(with_installed=False), failing], repo=repo)
    os.chmod(repo / "sym-lib-table", stat.S_IREAD)
    try:
        dialog, _ = run_install(qtbot, w, repo, NEW_LIB, True)
    finally:
        os.chmod(repo / "sym-lib-table", stat.S_IREAD | stat.S_IWRITE)

    assert dialog.rows["library_list"] == ("Rescan failed - see the log", Severity.ERROR)
    text, severity = dialog.rows["tables"]
    assert severity is Severity.ERROR
    assert not text.startswith("Added")
    assert text in log_text(w)  # the same failure line is in the log


def test_status_rows_destination_missing(qtbot, make_window, tmp_path):
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)])
    gone = tmp_path / "gone"
    w._dest_combo.setCurrentText(str(gone))

    dialog, _ = run_install(qtbot, w, make_window.repo, NEW_LIB, True)

    assert dialog.rows["tables"] == (kicad_project.MISSING_TEXT.format(folder=gone), Severity.ERROR)


def test_status_rows_skipped_after_dialog_closed(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)
    dialog = RecordingDialog()
    w._import_dialog = dialog
    w._on_import_installed(installed_for(NEW_LIB, True), stub_plan(repo, NEW_LIB, new_library=True))
    w._import_dialog = None  # the dialog is closed before the rescan ends
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert set(dialog.rows) == {"library_list", "tables"}
    assert dialog.rows["library_list"] == ("Rescanning...", Severity.INFO)  # nothing was set after the close
    assert f"Added {NEW_LIB} to sym-lib-table and {NEW_FP_LIB} to fp-lib-table" in log_text(w)  # the steps still ran
    assert w._pending_post_install is None


def test_post_install_steps_never_run_git(qtbot, make_window, tmp_path, monkeypatch):
    import subprocess

    calls = []
    real_run, real_popen = subprocess.run, subprocess.Popen

    def run(args, *a, **kw):
        calls.append(args)
        return real_run(args, *a, **kw)

    class Popen(real_popen):
        def __init__(self, args, *a, **kw):
            calls.append(args)
            super().__init__(args, *a, **kw)

    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", Popen)

    run_install(qtbot, w, repo, NEW_LIB, True)

    names = [Path(str(a[0] if isinstance(a, (list, tuple)) else a).split()[0]).name.lower() for a in calls]
    assert not [n for n in names if "git" in n], names


def test_main_window_close_closes_idle_dialog_first(qtbot, make_window, tmp_path):
    w = make_window([scan_with()])
    w._open_import()
    dialog = w._import_dialog
    assert isinstance(dialog, ImportDialog)
    order = []
    real_reject = dialog.reject
    dialog.reject = lambda: (order.append("dialog"), real_reject())
    real_save = main_window.save_window_geometry
    main_window.save_window_geometry = lambda geometry: (order.append("geometry"), real_save(geometry))
    try:
        event = QCloseEvent()
        w.closeEvent(event)
    finally:
        main_window.save_window_geometry = real_save
    assert event.isAccepted()
    assert order == ["dialog", "geometry"]
    assert w._import_dialog is None
    assert dialog._closing


# -- Phase 12 plan 12-07: closing the window while the dialog still builds (D-06, REV-04) -------------------

def gated_dialog_core(monkeypatch, gates, started):
    """Make the window's import core hold its first build_plan call open until a gate is released."""
    from kicad_lib_manager.importer.commit_step import CommitProbe

    def gated_build(candidate, options, layout, tools=ToolContext(), **kwargs):
        gate = threading.Event()
        gates.append(gate)
        started.set()
        assert gate.wait(30)
        return real_build_plan(candidate, options, layout, tools, **kwargs)

    core = replace(
        ImportCore(),
        detect_tools=lambda kicad_fp_dir: ToolContext(),
        kicad_running=lambda: [],
        probe_commit=lambda cplan, **kwargs: CommitProbe(state="unavailable", reason="not used"),
        build_plan=gated_build,
    )
    monkeypatch.setattr(main_window, "IMPORT_CORE", core)


@pytest.fixture
def held_build_window(qtbot, make_window, monkeypatch):
    """A shown window whose import dialog has a build held open; the gates are released at teardown."""
    gates: list[threading.Event] = []
    started = threading.Event()
    gated_dialog_core(monkeypatch, gates, started)
    w = make_window([scan_with()])
    w.show()
    w._open_import(UL_ZIP)
    qtbot.waitUntil(started.is_set, timeout=30000)
    yield w, gates
    for gate in gates:
        gate.set()


def test_main_window_close_waits_for_dialog_build(qtbot, held_build_window):
    w, gates = held_build_window
    dialog = w._import_dialog
    w.close()  # returns at once: the build is still held
    assert not gates[0].is_set()
    assert w.isVisible()
    assert w._import_dialog is dialog and dialog.is_finishing()

    gates[0].set()
    qtbot.waitUntil(lambda: not w.isVisible(), timeout=30000)
    assert w._import_dialog is None


def test_main_window_close_cancelled_with_dialog(qtbot, held_build_window):
    w, gates = held_build_window
    dialog = w._import_dialog
    w.close()
    assert dialog.is_finishing() and w._close_after_dialog

    dialog._finish_cancel.click()  # Cancel drops the window's pending close too
    assert not w._close_after_dialog
    gates[0].set()
    qtbot.waitUntil(
        lambda: dialog._building is None and not any(x.isRunning() for x in dialog._workers), timeout=30000
    )
    qtbot.wait(150)
    assert w.isVisible()
    assert w._import_dialog is dialog

    dialog.reject()  # an idle close of the dialog alone leaves the main window open
    qtbot.waitUntil(lambda: w._import_dialog is None, timeout=30000)
    qtbot.wait(150)
    assert w.isVisible()


# -- two nicknames in the post-install table step (plan 10-11, D-15, D-16) -----------------------

SHARED_FP = "Atomic_Footprints"
SHARED_FP_REL = f"Custom/Footprints/{SHARED_FP}.pretty"


def test_tables_new_symbol_and_new_footprint_library_use_their_own_names(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    w._on_import_installed(
        install_result(), stub_plan(repo, NEW_LIB, new_library=True, footprint_library=SHARED_FP)
    )
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    sym_new = (repo / "sym-lib-table").read_bytes()
    fp_new = (repo / "fp-lib-table").read_bytes()
    assert sym_new == old_sym[:-2] + _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8") + b")\n"
    assert fp_new == old_fp[:-2] + _managed(SHARED_FP, SHARED_FP_REL).encode("utf-8") + b")\n"
    assert f"Added {NEW_LIB} to sym-lib-table and {SHARED_FP} to fp-lib-table" in log_text(w)


def test_tables_only_the_footprint_library_is_new(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, _managed(LIB, SYM_REL), shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)

    plan = stub_plan(repo, LIB, new_symbol_lib=False, new_footprint_lib=True, footprint_library=SHARED_FP)
    w._on_import_installed(install_result(), plan)
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert (repo / "sym-lib-table").read_bytes() == old_sym
    assert (repo / "fp-lib-table").read_bytes() == old_fp[:-2] + _managed(SHARED_FP, SHARED_FP_REL).encode("utf-8") + b")\n"
    assert f"Added {SHARED_FP} to fp-lib-table" in log_text(w)
    assert "is not in the library tables" not in log_text(w)


def test_tables_shared_footprint_library_already_listed_adds_only_the_symbol(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    w._on_import_installed(install_result(), stub_plan(repo, NEW_LIB, new_symbol_lib=True, new_footprint_lib=False))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert (repo / "sym-lib-table").read_bytes() == old_sym[:-2] + _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8") + b")\n"
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert f"Added {NEW_LIB} to sym-lib-table" in log_text(w)


def test_tables_a_footprint_library_outside_the_repo_gets_no_fp_entry(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    plan = stub_plan(repo, NEW_LIB, new_library=True, footprint_library="Package_TO_SOT_SMD", pretty=NEW_FP_LIB)
    w._on_import_installed(install_result(), plan)
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert (repo / "sym-lib-table").read_bytes() == old_sym[:-2] + _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8") + b")\n"
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert b"Package_TO_SOT_SMD" not in (repo / "fp-lib-table").read_bytes()
    assert f"Added {NEW_LIB} to sym-lib-table" in log_text(w)


def test_hint_names_both_libraries_when_neither_is_in_the_tables(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with()], repo=repo)

    plan = stub_plan(repo, LIB, new_symbol_lib=False, new_footprint_lib=False, footprint_library=SHARED_FP)
    w._on_import_installed(install_result(), plan)
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert f"{LIB} and {SHARED_FP} are not in the library tables. Press Generate Tables to add them." in log_text(w)


def test_tables_an_official_link_into_a_new_symbol_library_adds_only_the_symbol_entry(qtbot, make_window, tmp_path):
    # The part is linked to KiCad's own Package_TO_SOT_SMD, so nothing of Custom/Footprints is written or listed (D-16)
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    plan = stub_plan(
        repo, NEW_LIB, new_symbol_lib=True, new_footprint_lib=False, footprint_library="Package_TO_SOT_SMD", pretty=SHARED_FP
    )
    w._on_import_installed(install_result(), plan)
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert (repo / "sym-lib-table").read_bytes() == old_sym[:-2] + _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8") + b")\n"
    assert (repo / "fp-lib-table").read_bytes() == old_fp
    assert f"Added {NEW_LIB} to sym-lib-table" in log_text(w)


def test_tables_new_symbol_library_adds_the_existing_unlisted_footprint_library(qtbot, make_window, tmp_path):
    # WR-05: Atomic_Footprints exists on disk but fp-lib-table does not list it, so the install adds it
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    w._on_import_installed(install_result(), stub_plan(repo, NEW_LIB, new_symbol_lib=True, new_footprint_lib=False))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    assert (repo / "sym-lib-table").read_bytes() == old_sym[:-2] + _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8") + b")\n"
    assert (repo / "fp-lib-table").read_bytes() == old_fp[:-2] + _managed(SHARED_FP, SHARED_FP_REL).encode("utf-8") + b")\n"
    assert f"Added {NEW_LIB} to sym-lib-table and {SHARED_FP} to fp-lib-table" in log_text(w)
    assert "is not in the library tables" not in log_text(w)


def test_tables_new_symbol_library_leaves_a_listed_footprint_library_alone(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    old_sym, old_fp = usb_tables(repo)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    w._on_import_installed(install_result(), stub_plan(repo, NEW_LIB, new_symbol_lib=True, new_footprint_lib=False))
    qtbot.waitUntil(lambda: w._worker is None, timeout=30000)
    settle(qtbot, w)

    fp_bytes = (repo / "fp-lib-table").read_bytes()
    assert fp_bytes == old_fp
    assert fp_bytes.decode("utf-8").count(f'(name "{SHARED_FP}")') == 1
    assert not list(repo.glob("fp-lib-table_backup_*"))
    assert (repo / "sym-lib-table").read_bytes() == old_sym[:-2] + _managed(NEW_LIB, NEW_SYM_REL).encode("utf-8") + b")\n"
    assert f"fp-lib-table already lists {SHARED_FP}; not changed" in log_text(w)


def test_status_rows_new_symbol_library_adds_an_unlisted_footprint_library(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo, shared_listed=False)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    dialog, at_once = run_install(qtbot, w, repo, NEW_LIB, True, new_footprint_lib=False)

    assert at_once["tables"] == ("Updating...", Severity.INFO)
    assert dialog.rows["tables"] == (
        f"Added {NEW_LIB} to sym-lib-table and {SHARED_FP} to fp-lib-table", Severity.SUCCESS,
    )
    assert "generate_hint" not in dialog.rows


def test_status_rows_new_symbol_library_with_a_listed_footprint_library(qtbot, make_window, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    usb_tables(repo)
    w = make_window([scan_with(with_installed=False), scan_with(lib=NEW_LIB)], repo=repo)

    dialog, _ = run_install(qtbot, w, repo, NEW_LIB, True, new_footprint_lib=False)

    assert dialog.rows["tables"] == (
        f"Added {NEW_LIB} to sym-lib-table; fp-lib-table already lists {SHARED_FP}; not changed", Severity.INFO,
    )
    assert "generate_hint" not in dialog.rows


# -- the shared User Guide beside the import window (plan 12-18, G-12-22) ---------------------------

from PySide6.QtWidgets import QApplication  # noqa: E402
from test_main_window import (  # noqa: E402,F401
    _close_guides,
    click_guide_row,
    click_in_window,
    guide_key,
    guide_windows,
)

from kicad_lib_manager.importer.content import ContentText  # noqa: E402
from kicad_lib_manager.widgets.atomic_check_dialog import AtomicCheckDialog  # noqa: E402
from kicad_lib_manager.widgets.content_view import ContentViewDialog  # noqa: E402


def open_import_window(qtbot, w, tmp_path):
    w.show()
    qtbot.waitExposed(w)
    w._open_import(tmp_path / "missing.zip")
    dialog = w._import_dialog
    qtbot.waitUntil(dialog.isVisible, timeout=30000)
    return dialog


def test_import_help_uses_the_shared_guide(qtbot, make_window, tmp_path):
    w = make_window([scan_with()])
    dialog = open_import_window(qtbot, w, tmp_path)
    assert w._guide is None
    dialog._help_action.trigger()
    guide = w._guide
    assert guide is not None and guide.isVisible()
    assert guide_key(guide) == "importing"
    assert dialog._help_dialog is None
    assert guide not in dialog.findChildren(type(guide))

    guide.show_topic("shortcuts")
    dialog._help_action.trigger()
    assert w._guide is guide and guide_key(guide) == "importing"
    assert len(guide_windows()) == 1
    dialog.reject()


def test_guide_takes_clicks_beside_the_import_window_and_its_dialogs(qtbot, make_window, tmp_path):
    w = make_window([scan_with()])
    dialog = open_import_window(qtbot, w, tmp_path)
    dialog._help_action.trigger()
    guide = w._guide
    qtbot.waitExposed(guide)

    # The main window stays locked while the import window is open; the guide does not
    clicks = []
    w._select_all_btn.clicked.connect(lambda: clicks.append(True))
    click_in_window(w, w._select_all_btn)
    assert clicks == []
    click_guide_row(guide, "shortcuts")
    qtbot.waitUntil(lambda: guide_key(guide) == "shortcuts", timeout=30000)

    view = ContentViewDialog(ContentText(title="View", header="", body="text", kind="error"), parent=dialog)
    view.open()
    qtbot.waitExposed(view)
    assert view.windowModality() == Qt.WindowModality.WindowModal
    click_guide_row(guide, "importing")
    qtbot.waitUntil(lambda: guide_key(guide) == "importing", timeout=30000)
    view.close()

    atomic = AtomicCheckDialog(ScanResult(), tmp_path, parent=dialog)
    atomic.open()
    qtbot.waitExposed(atomic)
    click_guide_row(guide, "shortcuts")
    qtbot.waitUntil(lambda: guide_key(guide) == "shortcuts", timeout=30000)
    assert QApplication.activeModalWidget() is not guide
    atomic.close()
    dialog.reject()


def test_guide_stays_open_after_the_import_window_closes(qtbot, make_window, tmp_path):
    w = make_window([scan_with()])
    dialog = open_import_window(qtbot, w, tmp_path)
    dialog._help_action.trigger()
    guide = w._guide
    qtbot.waitExposed(guide)

    dialog._start_cancel_btn.click()
    qtbot.waitUntil(lambda: w._import_dialog is None, timeout=30000)
    assert w._import_dialog is None
    assert guide.isVisible() and w._guide is guide
    click_guide_row(guide, "shortcuts")
    qtbot.waitUntil(lambda: guide_key(guide) == "shortcuts", timeout=30000)
