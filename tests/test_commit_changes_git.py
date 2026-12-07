"""The owner's acceptance case through the real main window on real git (Phase 22, plan 04, GIT-01).

In a new collection LM358N_NOPB was committed, then LM324N and MCP1703T-1202E_CB were imported and never committed.
Git > Commit Changes... must list those two parts ticked, never LM358N_NOPB, and Commit must make one commit that holds
exactly their files. Every test here builds a real git repository, so each is marked slow.
"""

import pytest
from gitfixtures import make_new_collection
from PySide6.QtCore import Qt

from kicad_lib_manager import main_window
from kicad_lib_manager.collection import Source
from kicad_lib_manager.models import ScanResult

pytestmark = pytest.mark.slow

AMP_LIB = "Atomic_Amplifier_Operational"
REG_LIB = "Atomic_Regulator_Linear"
SIX_FILES = {
    f"Symbols/{AMP_LIB}.kicad_sym",
    "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod",
    "3DModels/LM324N.step",
    f"Symbols/{REG_LIB}.kicad_sym",
    "Footprints/Atomic_Footprints.pretty/MCP1703T-1202E_CB.kicad_mod",
    "3DModels/MCP1703T-1202E_CB.step",
}


@pytest.fixture
def make_window(qtbot, monkeypatch, tmp_path):
    """A MainWindow on a collection built by make_new_collection; the scan and KiCad detection are replaced."""
    fp_dir = tmp_path / "kicad_fp"
    fp_dir.mkdir()
    config_base = tmp_path / "kicad_cfg"
    config_base.mkdir()
    monkeypatch.setattr(main_window, "CHECKOUT_CONFIG_BASE", config_base)
    monkeypatch.setattr(main_window, "load_kicad_fp_dir", lambda: fp_dir)
    monkeypatch.setattr(main_window, "scan_all", lambda root, progress=None, kicad_fp_dir=None, **kwargs: ScanResult())
    monkeypatch.setattr(main_window, "sync_kicad_path_vars", lambda repo_root, **kwargs: [])
    monkeypatch.setattr(main_window, "kicad_running", lambda: [])

    def make(**fixture_options):
        repos, root = make_new_collection(tmp_path / "scene", **fixture_options)
        window = main_window.MainWindow(root, Source.CHOSEN)
        qtbot.addWidget(window)
        qtbot.waitUntil(lambda: window._worker is None, timeout=30000)
        return repos, root, window

    return make


def log_lines(window) -> list[str]:
    return [line.split("] ", 1)[-1] for line in window._log._text.toPlainText().splitlines()]


def rows(dialog) -> list[tuple]:
    """(text, library, status, ticked) of every top-level row of the part tree."""
    tree = dialog._tree
    found = []
    for index in range(tree.topLevelItemCount()):
        item = tree.topLevelItem(index)
        found.append((item.text(0), item.text(1), item.text(2), item.checkState(0) == Qt.CheckState.Checked))
    return found


def committed_files(repos, rev: str = "HEAD") -> set[str]:
    out = repos.git(repos.custom, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", rev)
    return set(out.split())


def wait_ready(qtbot, dialog):
    qtbot.waitUntil(
        lambda: dialog._panel.state() == "ready" and dialog._commit_button.isEnabled(), timeout=60000
    )


def test_forgotten_parts_are_committed_from_the_git_menu(qtbot, make_window):
    repos, root, window = make_window()
    first = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    assert window._act_commit_changes.isEnabled()

    window._act_commit_changes.trigger()
    dialog = window._commit_changes_dialog
    assert dialog is not None
    wait_ready(qtbot, dialog)

    assert rows(dialog) == [
        ("LM324N", AMP_LIB, "Added", True),
        ("MCP1703T-1202E_CB", REG_LIB, "Added", True),
        ("Other files", "", "5 files", True),
    ]
    assert "LM358N_NOPB" not in {item[0] for item in rows(dialog)}
    assert dialog._count_label.text() == "(2 parts)"

    other = dialog._other_item
    other.setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    assert dialog._summary.text() == "Will commit 2 parts (6 files)."
    assert dialog._panel.message().splitlines()[0] == "Add LM324N, MCP1703T-1202E_CB"

    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._panel.committed(), timeout=60000)
    qtbot.waitUntil(lambda: not dialog._changes.parts, timeout=60000)

    assert committed_files(repos) == SIX_FILES
    assert repos.git(repos.custom, "log", "-1", "--format=%s").strip() == "Add LM324N, MCP1703T-1202E_CB"
    assert repos.git(repos.custom, "rev-parse", "HEAD~1").strip() == first
    short = repos.git(repos.custom, "rev-parse", "--short=7", "HEAD").strip()
    assert f"Committed {short} on main in Custom" in log_lines(window)
    # the window now lists only what is left: the starter files
    assert [row[0] for row in rows(dialog)] == ["Other files"]
    assert any(line.startswith("✓ Committed ") for line in dialog._panel.outcome_lines())
    assert "Committed: LM324N, MCP1703T-1202E_CB (6 files)." in "\n".join(dialog._panel.outcome_lines())


def test_the_window_commits_nothing_by_itself(qtbot, make_window):
    repos, root, window = make_window()
    before = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    window._act_commit_changes.trigger()
    dialog = window._commit_changes_dialog
    wait_ready(qtbot, dialog)
    # Enter on the tree stops there (it never reaches a default button); Ctrl+Return in the message box does nothing
    for key, modifier in (
        (Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Enter, Qt.KeyboardModifier.NoModifier),
        (Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier),
    ):
        qtbot.keyClick(dialog._tree, key, modifier)
    qtbot.keyClick(dialog._panel.tab_widgets()[0], Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert dialog.isVisible()
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == before
    # Enter anywhere else is the default button, which is Close: the window closes and nothing is committed
    assert dialog._close_button.isDefault() and not dialog._commit_button.isDefault()
    qtbot.keyClick(dialog._panel.tab_widgets()[1], Qt.Key.Key_Return)
    qtbot.waitUntil(lambda: not dialog.isVisible(), timeout=10000)
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == before
