"""The owner's hand test of the Git menu, steps 5 to 12 of plan 22-23, in one go (plan 22-30), and the undo that follows
the delete (plan 22-31): the owner pressed Pull to get the part back, which cannot work.

The real main window, its real windows and scans and real git, against a local bare repository. Each step presses what the
owner is told to press, so an item that is greyed out when the owner gets there fails here first. What this cannot play is
the sign-in at GitHub: a script that waits stands in for the sign-in window of step 6.
"""

from functools import partial

import pytest
from gitfixtures import AMPLIFIER_LIBRARY, make_new_collection, requires_git, second_clone, sync_git, write_hook
from PySide6.QtCore import Qt
from test_import_dialog_replace import commit_in_result, import_through_the_window, package, real_window  # noqa: F401
from test_main_window_delete import part_row, select

from kicad_lib_manager import gitsync, main_window
from kicad_lib_manager.widgets.git_step_dialog import SyncCore
from kicad_lib_manager.widgets.remote_dialog import RemoteCore

ADDRESS = "https://example.invalid/owner/kicad-test-parts"
REGULATOR = "Atomic_Regulator_Linear"
PART = "MCP1703T-1202E_CB"


@pytest.mark.slow
@requires_git
def test_the_steps_5_to_12_of_the_owner_can_be_followed_as_written(qtbot, real_window, tmp_path, monkeypatch, dialogs):  # noqa: F811
    repos, root = make_new_collection(tmp_path / "scene")
    custom = repos.custom
    repos.git(custom, "add", "-A")  # step 2, Commit Changes, has its own test
    repos.git(custom, "commit", "-m", "The forgotten parts")
    bare = tmp_path / "github.git"
    repos.git(tmp_path, "init", "--bare", "-b", "main", str(bare))
    repos.git(custom, "config", f"url.{bare.as_posix()}.insteadOf", ADDRESS)
    git = sync_git()
    monkeypatch.setattr(main_window, "SYNC_CORE", SyncCore(
        check_remote=partial(gitsync.check_remote, git=git), push=partial(gitsync.push, git=git), pull=partial(gitsync.pull, git=git),
    ))
    monkeypatch.setattr(main_window, "REMOTE_CORE", RemoteCore(check_online=partial(gitsync.check_address_online, git=git)))
    monkeypatch.setattr(main_window, "DELETE_BACKUP_ROOT", tmp_path / "delete_backups")
    window = real_window(root)

    def click(button):
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)

    def idle():
        return window._reading() is None and window._git_state_task is None and window._delete_phase is None

    def press(action):
        """What the owner does: wait until the app is done with the last step, open the menu, press the item."""
        qtbot.waitUntil(idle, timeout=60000)
        assert action.isEnabled(), f"{action.text()} is greyed out: {action.toolTip()}"
        action.trigger()

    def step(action) -> str:
        """Run Check Remote, Push or Pull to its end and close its window; returns the result sentence."""
        press(action)
        dialog = window._sync_dialog
        lines = []
        dialog.finished.connect(lambda _result: lines.append(dialog._heading.text().removeprefix("✓ ")))
        qtbot.waitUntil(lambda: bool(lines) or dialog._close_button.isVisible(), timeout=60000)
        if not lines:  # Check Remote closes by itself after a good answer
            click(dialog._close_button)
        qtbot.waitUntil(lambda: window._sync_dialog is None, timeout=30000)
        return lines[0]

    def type_address(remote):
        qtbot.waitUntil(remote._address.isEnabled, timeout=30000)
        remote._address.selectAll()
        qtbot.keyClicks(remote._address, ADDRESS)

    def save_remote(remote):
        qtbot.waitUntil(remote._save_button.isEnabled, timeout=30000)
        click(remote._save_button)
        qtbot.waitUntil(lambda: remote.remote() is not None and not remote.is_busy(), timeout=30000)

    # 5. Link it
    press(window._act_remote)
    remote = window._remote_dialog
    type_address(remote)
    save_remote(remote)
    click(remote._close_button)

    # 6. Cancel the sign-in
    waits = write_hook(repos, custom, "pre-push", "#!/bin/sh\ntouch asked\nsleep 30\n")
    press(window._act_push)
    dialog = window._sync_dialog
    qtbot.waitUntil((custom / "asked").exists, timeout=30000)
    click(dialog._cancel_button)
    qtbot.waitUntil(dialog._close_button.isVisible, timeout=30000)
    assert dialog._heading.text() == "Cancelled. Nothing was sent."
    click(dialog._close_button)
    waits.unlink()
    (custom / "asked").unlink()

    # 7. Push
    assert step(window._act_push) == "Pushed 2 commits to example.invalid (branch main)."

    # 8. Remove the link and set it again
    press(window._act_remote)
    remote = window._remote_dialog
    qtbot.waitUntil(remote._remove_button.isVisible, timeout=30000)
    click(remote._remove_button)
    click(remote._confirm_button)
    qtbot.waitUntil(lambda: remote.remote() is None and not remote.is_busy(), timeout=30000)
    type_address(remote)
    qtbot.waitUntil(remote._check_button.isEnabled, timeout=30000)
    said = []
    monkeypatch.setattr(remote, "_show_network_row", lambda sentence, *args, **kwargs: said.append(sentence))
    click(remote._check_button)
    qtbot.waitUntil(lambda: bool(said), timeout=30000)
    assert said == ["example.invalid answered: the repository exists and already holds commits."]
    save_remote(remote)
    click(remote._close_button)

    # 9. Replace a part
    qtbot.waitUntil(idle, timeout=60000)
    assert window._act_import.isEnabled()
    corrected = package(tmp_path / "packages", "LM324N.zip", symbol="LM324N", footprint="SOIC-14", pads=("1", "2", "3", "4"), units=2)
    result = import_through_the_window(qtbot, window, corrected, AMPLIFIER_LIBRARY, replace_it=True)
    commit_in_result(qtbot, result)
    result._result_view.close_button.click()
    qtbot.waitUntil(lambda: window._import_dialog is None, timeout=30000)

    # 10. Pull when both sides changed
    github = second_clone(repos, bare, name="github_page")
    github.change({"README.md": "changed on the GitHub page\n"}, message="Update README.md")
    assert step(window._act_check_remote) == "example.invalid: you have 1 commit to push and 1 commit to pull."
    assert (window._act_push.text(), window._act_push.isEnabled()) == ("&Push (1 commit)", False)
    assert window._act_pull.text() == "Pu&ll (1 commit)"
    assert step(window._act_pull).startswith("Pulled 1 commit from example.invalid and combined them with your 1 commit")
    assert step(window._act_push) == "Pushed 2 commits to example.invalid (branch main)."

    # 11. Pull when only GitHub changed
    repos.git(github.folder, "pull", "-q", "origin", "main")
    tip = github.change({"README.md": "changed once more\n"}, message="Update README.md")
    assert step(window._act_pull) == "Pulled 1 commit from example.invalid. 1 file changed in Custom."
    assert repos.git(custom, "rev-parse", "HEAD").strip() == tip

    # 12. Delete a part: first no, then yes
    there = {path: path.read_bytes() for path in custom.rglob(f"*{PART}*")}
    there[custom / f"Symbols/{REGULATOR}.kicad_sym"] = (custom / f"Symbols/{REGULATOR}.kicad_sym").read_bytes()
    assert len(there) == 3
    for answer in ("_keep", "_delete"):
        qtbot.waitUntil(idle, timeout=60000)
        select(window, part_row(window, REGULATOR, PART))
        press(window._act_delete_part)
        qtbot.waitUntil(lambda: window._delete_dialog is not None, timeout=30000)
        click(getattr(window._delete_dialog, answer))
        if answer == "_keep":
            qtbot.waitUntil(idle, timeout=30000)
            assert (custom / f"Symbols/{REGULATOR}.kicad_sym").is_file()
    qtbot.waitUntil(lambda: window._deleted_dialog is not None, timeout=60000)
    deleted = window._deleted_dialog
    commit_in_result(qtbot, deleted)
    click(deleted._view.close_button)
    qtbot.waitUntil(idle, timeout=60000)
    assert repos.git(custom, "log", "-1", "--format=%s").strip() == f"Remove {PART} from {REGULATOR}"
    assert not any(path.exists() for path in there)
    assert step(window._act_push) == "Pushed 1 commit to example.invalid (branch main)."
    assert step(window._act_pull) == "Nothing to pull: Custom already has everything from example.invalid."  # not the way back

    # Then undo it: the part is there again, and Push sends the undo
    press(window._act_history)
    history = window._history_dialog
    qtbot.waitUntil(lambda: history.shown_state() == "list" and not history.is_busy(), timeout=30000)
    assert history._undo_button.isEnabled(), history._undo_button.toolTip()
    click(history._undo_button)
    qtbot.waitUntil(history.is_asking, timeout=60000)
    assert history._question.rows() == [(f"{PART} comes back", REGULATOR)]
    click(history._question.undo_button)
    qtbot.waitUntil(lambda: not history.is_undoing() and not history.is_busy(), timeout=60000)
    assert history._results.texts() == [f"✓ Undone: Remove {PART} from {REGULATOR}. {PART} is back in {REGULATOR}."]
    assert history._d_title.toPlainText() == f'Undo "Remove {PART} from {REGULATOR}"'  # the new commit is selected
    click(history._close_button)
    qtbot.waitUntil(idle, timeout=60000)
    assert {path: path.read_bytes() for path in there} == there
    assert part_row(window, REGULATOR, PART) is not None
    assert repos.git(custom, "status", "--porcelain").strip() == ""
    assert step(window._act_push) == "Pushed 1 commit to example.invalid (branch main)."
    assert repos.git(bare, "rev-parse", "main").strip() == repos.git(custom, "rev-parse", "HEAD").strip()
    assert dialogs.calls == []
