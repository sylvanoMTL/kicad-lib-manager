"""The owner's acceptance case through the real main window on real git (Phase 22, plan 04, GIT-01).

In a new collection LM358N_NOPB was committed, then LM324N and MCP1703T-1202E_CB were imported and never committed.
Git > Commit Changes... must list those two parts ticked, never LM358N_NOPB, and Commit must make one commit that holds
exactly their files. Every test here builds a real git repository, so each is marked slow.
"""

import pytest
from customfixtures import ATOMIC_FOOTPRINTS, atomic_lib, atomic_part
from gitfixtures import make_new_collection
from PySide6.QtCore import Qt

from kicad_lib_manager import gitstate, gittexts, gitundo, main_window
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
def make_window(qtbot, monkeypatch, tmp_path, real_git_state):
    """A MainWindow on a collection built by make_new_collection; the scan and KiCad detection are replaced.

    The window reads the real Git state of its collection (`real_git_state`: the owner's acceptance test must run
    against what the menu item and the button really decide) and waits for the first answer to enable the item.
    """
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
        qtbot.waitUntil(lambda: window._git_state is not None and window._act_commit_changes.isEnabled(), timeout=30000)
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


def test_a_custom_on_no_branch_with_nothing_to_commit_can_be_switched_to_main(qtbot, make_window, tmp_path):
    """22-REVIEW-3 WR-05: the state `git submodule update` leaves; the undo, Push and Pull send the user to this window."""
    repos, root, window = make_window()
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-q", "-m", "Everything")
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    repos.git(repos.custom, "switch", "-q", "--detach")
    refused = gitundo.plan_undo(root, head)
    assert refused.text == gittexts.UNDO_NOT_ON_A_BRANCH and "Git > Commit Changes... offers it" in refused.text
    window._refresh_git_state()
    qtbot.waitUntil(lambda: window._act_commit_changes.toolTip() == gitstate.NO_BRANCH_TIP, timeout=30000)

    window._act_commit_changes.trigger()
    dialog = window._commit_changes_dialog
    button = dialog._panel._switch_button
    qtbot.waitUntil(lambda: dialog._panel.state() == "offer_switch", timeout=60000)
    assert button.isVisibleTo(dialog) and dialog._stack.currentIndex() == 1 and not dialog._commit_button.isVisibleTo(dialog)
    button.click()
    qtbot.waitUntil(lambda: dialog._changes is not None and not dialog._changes.no_branch, timeout=60000)
    assert repos.git(repos.custom, "symbolic-ref", "--short", "HEAD").strip() == "main"
    assert dialog._panel.state() == "idle" and not button.isVisibleTo(dialog)
    dialog.reject()
    qtbot.waitUntil(lambda: window._act_commit_changes.toolTip() == gitstate.NOTHING_TO_COMMIT_TIP, timeout=30000)
    assert isinstance(gitundo.plan_undo(root, head), gitundo.UndoPlan)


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


def test_untick_the_failing_part_and_commit_the_others(qtbot, make_window, dialogs):
    """D-02 on real git: a part without a description blocks Commit with its reason row; unticked, the others commit."""
    repos, root, window = make_window()
    before = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    # MCP1703T-1202E_CB loses its description after it was imported: it no longer passes the atomic rule
    broken = atomic_part(
        "MCP1703T-1202E_CB", replace={"Footprint": f"{ATOMIC_FOOTPRINTS}:MCP1703T-1202E_CB"}, drop=("Description",)
    )
    (repos.custom / f"Symbols/{REG_LIB}.kicad_sym").write_bytes(atomic_lib((broken,)))

    window._act_commit_changes.trigger()
    dialog = window._commit_changes_dialog
    qtbot.waitUntil(lambda: dialog._panel.state() == "gated", timeout=60000)

    item = dialog._items[(f"Symbols/{REG_LIB}.kicad_sym", "MCP1703T-1202E_CB")]
    assert item.text(2) == "Added · 1 rule" and item.isExpanded()
    assert "escription" in item.child(0).text(0) and item.child(0).text(0).startswith("⚠ ")
    assert dialog._panel._strip.text().endswith("Untick it to commit the others, or fix it first.")
    assert not dialog._commit_button.isEnabled()
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)  # a refused commit does nothing
    qtbot.wait(100)
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == before

    item.setCheckState(0, Qt.CheckState.Unchecked)
    dialog._other_item.setCheckState(0, Qt.CheckState.Unchecked)
    wait_ready(qtbot, dialog)
    assert item.text(2) == "Added" and dialog._summary.text() == "Will commit 1 part (3 files)."
    assert dialog._panel.message().splitlines()[0] == "Add LM324N to Atomic_Amplifier_Operational"

    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._panel.committed(), timeout=60000)
    qtbot.waitUntil(lambda: [p.name for p in dialog._changes.parts] == ["MCP1703T-1202E_CB"], timeout=60000)

    assert committed_files(repos) == {
        f"Symbols/{AMP_LIB}.kicad_sym", "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod", "3DModels/LM324N.step",
    }
    status = repos.git(repos.custom, "status", "--porcelain")
    assert "MCP1703T-1202E_CB.kicad_mod" in status and f"{REG_LIB}.kicad_sym" in status  # the failing part's files wait
    assert dialogs.calls == []
    # what is left stays unticked, and nothing is judged until the user ticks it again
    left = dialog._items[(f"Symbols/{REG_LIB}.kicad_sym", "MCP1703T-1202E_CB")]
    assert left.checkState(0) == Qt.CheckState.Unchecked and dialog._panel.outcome_lines()


def test_a_commit_git_cannot_sign_goes_on_after_the_name_is_saved_without_reopening_the_window(qtbot, make_window, tmp_path):
    """The owner's own case (GIT-04): no identity, so the strip offers Git Name and Email...; Save for Custom, Close, Commit.

    The settings of this machine are not in play: HOME is the test's own, nothing asks for all repositories, and
    useConfigOnly keeps Git from guessing a name from the Windows account.
    """
    import os
    import sys

    from customfixtures import git_settings_files, git_settings_digest

    repos, root, window = make_window()
    before = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    for key in ("user.name", "user.email"):
        repos.git(repos.custom, "config", "--local", "--unset", key)
    repos.git(repos.custom, "config", "--local", "user.useConfigOnly", "true")
    account_files = git_settings_files(
        {name: os.environ.get(name) for name in ("HOME", "USERPROFILE", "XDG_CONFIG_HOME")}, sys.platform
    )
    assert git_settings_digest(account_files) == {}  # this test's own home holds no account settings

    window._act_commit_changes.trigger()
    dialog = window._commit_changes_dialog
    qtbot.waitUntil(lambda: dialog._panel.state() == "no_identity", timeout=60000)
    panel = dialog._panel
    assert panel._strip.text().startswith("⚠ Git does not know your name and email")
    assert not dialog._commit_button.isEnabled()
    assert panel._identity_button.text() == "Git Name and Email..." and panel._identity_button.isVisibleTo(dialog)

    panel._identity_button.click()
    identity = dialog._identity_dialog
    assert identity is not None and identity.isVisible()
    qtbot.waitUntil(lambda: identity.identity() is not None, timeout=30000)
    assert identity._now_source.text() == "Set for: not set"
    identity._name.setText("Alex Example")
    identity._name.textEdited.emit("Alex Example")
    identity._email.setText("alex@example.com")
    identity._email.textEdited.emit("alex@example.com")
    assert identity.save_text() == "Save for Custom"
    identity._save_button.click()
    qtbot.waitUntil(lambda: identity._result.isVisibleTo(identity), timeout=30000)
    assert identity._result.text().startswith("✓ Git will sign your next commits as Alex Example <alex@example.com>")
    assert repos.git(repos.custom, "config", "--local", "user.name").strip() == "Alex Example"
    identity._close_button.click()

    # closing the window checked again: the same Commit Changes window is ready, and Commit goes on
    assert dialog.isVisible() and window._commit_changes_dialog is dialog
    wait_ready(qtbot, dialog)
    qtbot.mouseClick(dialog._commit_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: dialog._panel.committed(), timeout=60000)
    assert repos.git(repos.custom, "rev-parse", "HEAD~1").strip() == before
    assert repos.git(repos.custom, "log", "-1", "--format=%an <%ae>").strip() == "Alex Example <alex@example.com>"
    assert git_settings_digest(account_files) == {}  # the account-wide settings were never written
