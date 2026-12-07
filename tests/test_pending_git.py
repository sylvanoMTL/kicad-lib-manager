"""The owner's hand-test case, on real git: parts left from earlier imports are read as parts and committed (GIT-01, D-01).

Every test builds a new collection with the app's own create_collection in a scratch folder, so nothing
here touches a real collection. The whole module builds real repositories, so it is slow.
"""

import subprocess
import time
from pathlib import Path

import pytest
from gitfixtures import (
    AMPLIFIER_LIBRARY,
    GIT,
    REGULATOR_LIBRARY,
    make_new_collection,
    requires_git,
    write_atomic_part,
)

from kicad_lib_manager import gittexts
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.pending import ADDED, pending_commit_plan, pending_message, read_pending
from kicad_lib_manager.models import Issue

pytestmark = [pytest.mark.slow, requires_git]

AMP_SYM = f"Symbols/{AMPLIFIER_LIBRARY}.kicad_sym"
REG_SYM = f"Symbols/{REGULATOR_LIBRARY}.kicad_sym"
SKELETON = {
    ".gitignore",
    "README.md",
    "3DModels/.gitkeep",
    "Footprints/Atomic_Footprints.pretty/.gitkeep",
    "Symbols/.gitkeep",
}


def _ctx():
    return GitContext(Path(GIT))


def _counting_ctx():
    calls = []

    def runner(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.run(argv, **kwargs)

    return GitContext(Path(GIT), runner), calls


def _committed(repos, rev="HEAD"):
    out = repos.git(repos.custom, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", rev)
    return set(out.split())


@pytest.mark.parametrize("autocrlf", [False, True])
def test_hand_test_case_is_read_by_part_and_committed(tmp_path, autocrlf):
    repos, root = make_new_collection(tmp_path, autocrlf=autocrlf)
    ctx = _ctx()
    first = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    started = time.perf_counter()
    changes = read_pending(root, git=ctx)
    elapsed = time.perf_counter() - started
    assert not isinstance(changes, Issue), changes

    assert [(part.name, part.status) for part in changes.parts] == [
        ("LM324N", ADDED),
        ("MCP1703T-1202E_CB", ADDED),
    ]
    assert all(len(part.files) == 3 for part in changes.parts)
    assert {file.rel for file in changes.other_files} == SKELETON
    assert changes.count == 2 and not changes.is_empty and changes.problems == ()
    assert "LM358N_NOPB" not in {part.name for part in changes.parts}
    lm324, mcp = changes.parts
    assert [file.rel for file in lm324.files] == [AMP_SYM, "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod", "3DModels/LM324N.step"]
    assert [file.rel for file in mcp.files] == [REG_SYM, "Footprints/Atomic_Footprints.pretty/MCP1703T-1202E_CB.kicad_mod", "3DModels/MCP1703T-1202E_CB.step"]

    plan = pending_commit_plan(changes, {lm324.key, mcp.key}, False)
    assert plan is not None and plan.pending
    assert plan.message == pending_message(changes, {lm324.key, mcp.key}, False)
    assert plan.message.splitlines() == [
        "Add LM324N, MCP1703T-1202E_CB",
        "",
        "Add LM324N to Atomic_Amplifier_Operational",
        "Add MCP1703T-1202E_CB to Atomic_Regulator_Linear",
    ]
    expected = {file.rel for part in changes.parts for file in part.files}
    assert {file.rel for file in plan.files} == expected and len(expected) == 6

    probe = commit_step.probe_commit(plan, git=ctx)
    assert probe.state == "ready", probe.reason
    outcome = commit_step.run_commit(plan, plan.message, False, git=ctx, expected_branch=probe.branch)
    assert outcome.committed and not outcome.failed, outcome.issues

    assert _committed(repos) == expected  # exactly the ticked files: not the starter files, not the first part's
    assert _committed(repos, first) == {AMP_SYM, "Footprints/Atomic_Footprints.pretty/LM358N_NOPB.kicad_mod", "3DModels/LM358N_NOPB.step"}
    after = read_pending(root, git=ctx)
    assert not isinstance(after, Issue) and after.parts == () and {f.rel for f in after.other_files} == SKELETON
    print(f"read_pending on the hand-test fixture (autocrlf={autocrlf}): {elapsed * 1000:.0f} ms")


def test_the_starter_files_can_be_committed_with_the_parts(tmp_path):
    repos, root = make_new_collection(tmp_path)
    changes = read_pending(root, git=_ctx())
    assert not isinstance(changes, Issue)
    keys = {part.key for part in changes.parts}
    plan = pending_commit_plan(changes, keys, True)
    assert plan is not None
    outcome = commit_step.run_commit(plan, plan.message, False, git=_ctx())
    assert outcome.committed and not outcome.failed, outcome.issues
    assert _committed(repos) == {file.rel for file in plan.files} and len(plan.files) == 11
    done = read_pending(root, git=_ctx())
    assert not isinstance(done, Issue) and done.is_empty


def test_first_commit_on_a_branch_without_commits(tmp_path):
    repos, root = make_new_collection(tmp_path, commit_first=False)
    assert repos.git(repos.custom, "rev-parse", "-q", "--verify", "HEAD", check=False).strip() == ""
    changes = read_pending(root, git=_ctx())
    assert not isinstance(changes, Issue), changes
    assert [part.name for part in changes.parts] == ["LM324N", "LM358N_NOPB", "MCP1703T-1202E_CB"]
    assert {part.status for part in changes.parts} == {ADDED}
    assert {file.rel for file in changes.other_files} == SKELETON
    assert len(changes.ties()) == 1  # LM324N and LM358N_NOPB sit in one library file

    plan = pending_commit_plan(changes, {part.key for part in changes.parts}, True)
    assert plan is not None
    probe = commit_step.probe_commit(plan, git=_ctx())
    assert probe.state == "ready" and probe.no_commits and probe.branch == "main", probe.reason
    outcome = commit_step.run_commit(plan, plan.message, False, git=_ctx(), expected_branch=probe.branch)
    assert outcome.committed and not outcome.failed, outcome.issues
    assert len(_committed(repos)) == 13 == len(plan.files)  # 2 library files (one is shared by two parts), 3 footprints, 3 models, 5 starter files


def test_a_pending_plan_reads_status_once_and_never_asks_for_a_file(tmp_path):
    repos, root = make_new_collection(tmp_path)
    for number in range(20):
        path = repos.custom / "Docs" / f"note{number}.txt"
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"note {number}\n", encoding="utf-8")
    ctx, calls = _counting_ctx()
    changes = read_pending(root, git=ctx)
    assert not isinstance(changes, Issue)
    assert sum(1 for argv in calls if "status" in argv) == 1
    assert sum(1 for argv in calls if "cat-file" in argv) == 1  # the one changed library; no file costs a process of its own
    plan = pending_commit_plan(changes, (), True)
    assert plan is not None and len([f for f in plan.files if f.rel.startswith("Docs/")]) == 20
    calls.clear()
    probe = commit_step.probe_commit(plan, git=ctx)
    assert probe.state == "ready", probe.reason
    outcome = commit_step.run_commit(plan, plan.message, False, git=ctx, expected_branch=probe.branch)
    assert outcome.committed and not outcome.failed, outcome.issues
    assert not [argv for argv in calls if "cat-file" in argv]


def test_a_file_that_changes_after_the_read_commits_nothing(tmp_path):
    repos, root = make_new_collection(tmp_path)
    changes = read_pending(root, git=_ctx())
    assert not isinstance(changes, Issue)
    plan = pending_commit_plan(changes, {part.key for part in changes.parts}, False)
    before = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    (repos.custom / "3DModels" / "LM324N.step").write_bytes(b"changed after the read")
    outcome = commit_step.run_commit(plan, plan.message, False, git=_ctx())
    assert outcome.failed and not outcome.committed
    assert outcome.issues[0].code == "commit.stale_file"
    assert repos.git(repos.custom, "rev-parse", "HEAD").strip() == before


def test_an_unfinished_git_step_refuses_the_read(tmp_path):
    repos, root = make_new_collection(tmp_path)
    head = repos.git(repos.custom, "rev-parse", "HEAD").strip()
    git_dir = Path(repos.git(repos.custom, "rev-parse", "--absolute-git-dir").strip())
    (git_dir / "MERGE_HEAD").write_text(head + "\n", encoding="utf-8")
    result = read_pending(root, git=_ctx())
    assert isinstance(result, Issue) and result.text == gittexts.UNFINISHED_STEP


def test_a_folder_that_is_not_a_repository_of_its_own_refuses_the_read(tmp_path):
    (tmp_path / "Libs" / "Custom").mkdir(parents=True)
    result = read_pending(tmp_path / "Libs", git=_ctx())
    assert isinstance(result, Issue) and result.text == gittexts.NOT_A_REPOSITORY


def test_a_removed_and_a_changed_part_of_one_library_read_as_such(tmp_path):
    repos, root = make_new_collection(tmp_path)
    ctx = _ctx()
    # commit everything, then change one part, remove another and see both
    everything = read_pending(root, git=ctx)
    plan = pending_commit_plan(everything, {part.key for part in everything.parts}, True)
    assert commit_step.run_commit(plan, plan.message, False, git=ctx).committed
    write_atomic_part(repos.custom, AMPLIFIER_LIBRARY, "LM358N_NOPB")  # LM324N leaves the library file
    (repos.custom / "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod").unlink()
    (repos.custom / "3DModels/LM324N.step").unlink()
    changes = read_pending(root, git=ctx)
    assert not isinstance(changes, Issue)
    assert [(p.name, p.status) for p in changes.parts] == [("LM324N", "removed")]
    assert {f.rel for f in changes.parts[0].files} == {AMP_SYM, "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod", "3DModels/LM324N.step"}
    assert {f.status for f in changes.parts[0].files if f.rel != AMP_SYM} == {"removed"}
    assert pending_message(changes, {changes.parts[0].key}, False) == "Remove LM324N from Atomic_Amplifier_Operational"
    plan = pending_commit_plan(changes, {changes.parts[0].key}, False)
    probe = commit_step.probe_commit(plan, git=ctx)
    assert probe.state == "ready", probe.reason
    assert commit_step.run_commit(plan, plan.message, False, git=ctx, expected_branch=probe.branch).committed
    assert _committed(repos) == {AMP_SYM, "Footprints/Atomic_Footprints.pretty/LM324N.kicad_mod", "3DModels/LM324N.step"}
