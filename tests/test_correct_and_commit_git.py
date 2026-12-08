"""The commit after a correction, on real git (plan 22-27; 22-REVIEW WR-01, WR-08, WR-09, IN-02, IN-03).

Every test builds a real git repository, so each is marked slow. The collection is the owner's (gitfixtures
make_new_collection): LM358N_NOPB is committed, LM324N and MCP1703T-1202E_CB were imported and never committed. The
natural way to correct a wrong import is to replace or delete it before anything was committed, and that must end in a
commit, or in the plain answer that nothing is left to commit.
"""

import dataclasses
import hashlib
import sys
from pathlib import Path

import pytest
from customfixtures import ATOMIC_FOOTPRINTS
from gitfixtures import AMPLIFIER_LIBRARY, GIT, REGULATOR_LIBRARY, import_files, make_new_collection, plan_of, requires_git, write_atomic_part
from installfixtures import ATOMIC_PROPS, vendor_footprint, vendor_symbol_lib
from zipfixtures import STEP_BYTES, make_zip

from kicad_lib_manager import gitops
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.applier import apply_plan
from kicad_lib_manager.importer.commit_plan import build_commit_plan, default_message
from kicad_lib_manager.importer.delete_part import apply_delete, delete_commit_plan, plan_delete
from kicad_lib_manager.importer.detect import detect_candidate
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.package import open_package
from kicad_lib_manager.importer.pending import pending_commit_plan, read_pending
from kicad_lib_manager.importer.plan import InstallOptions, ToolContext
from kicad_lib_manager.importer.replace import build_replace_plan
from kicad_lib_manager.models import Issue, Severity

pytestmark = [pytest.mark.slow, requires_git]

REPO_ROOT = Path(__file__).resolve().parent.parent
AMPLIFIER = f"Symbols/{AMPLIFIER_LIBRARY}.kicad_sym"
REGULATOR = f"Symbols/{REGULATOR_LIBRARY}.kicad_sym"
PRETTY = f"Footprints/{ATOMIC_FOOTPRINTS}.pretty"
SKELETON = {".gitignore", "README.md", "Symbols/.gitkeep", "3DModels/.gitkeep", f"{PRETTY}/.gitkeep"}


def _ctx() -> GitContext:
    return GitContext(Path(GIT))


def _head(repos) -> str:
    return repos.git(repos.custom, "rev-parse", "HEAD").strip()


def _left(repos) -> set[str]:
    """Every path git still lists as changed, without the starter files of a new collection."""
    lines = repos.git(repos.custom, "status", "--porcelain", "--untracked-files=all").splitlines()
    return {line[3:] for line in lines} - SKELETON


def _committed(repos) -> list[str]:
    lines = repos.git(repos.custom, "show", "--name-status", "--no-renames", "--format=", "HEAD").splitlines()
    return sorted(line.replace("\t", " ") for line in lines if line)


def _commit(cplan, message=None, **kwargs):
    probe = commit_step.probe_commit(cplan, git=_ctx())
    assert probe.state == "ready", (probe.state, probe.reason)
    shown = probe.plan if probe.plan is not None else cplan
    outcome = commit_step.run_commit(
        cplan, message or default_message(shown), False, expected_branch=probe.branch, git=_ctx(), **kwargs
    )
    return probe, shown, outcome


def _replace_lm324n(repos, root, tmp_path):
    """Import a corrected package over the LM324N that was never committed; returns the commit plan of the result."""
    members = [
        ("LM324N.kicad_sym", vendor_symbol_lib("LM324N", version=20251024, units=2, props=ATOMIC_PROPS)),
        ("SOIC-14.kicad_mod", vendor_footprint("SOIC-14", pads=("1", "2", "3", "4"))),
        ("LM324N.step", STEP_BYTES.replace(b"test", b"corrected")),
    ]
    with open_package(make_zip(tmp_path / "LM324N.zip", members), REPO_ROOT) as package:
        candidate, _ = detect_candidate(package)
        rp = build_replace_plan(candidate, InstallOptions(library=AMPLIFIER_LIBRARY), RepoLayout.for_repo(root), ToolContext(), git=_ctx())
        assert not rp.plan.blocked, rp.plan.issues
        result = apply_plan(rp.plan, backup_root=tmp_path / "backups")
        assert result.ok, result.issues
        return build_commit_plan(result, rp.plan, vendor_label="Ultra Librarian")


def _delete(root, rel, part, tmp_path):
    plan = plan_delete(RepoLayout.for_repo(root), rel, part, git=_ctx())
    assert not isinstance(plan, Issue), plan
    result = apply_delete(plan, backup_root=tmp_path / "backups")
    assert result.ok, result.issues
    return delete_commit_plan(result)


# -- WR-01: a removed file that Git never had is not part of a commit -------------------------------------------------


@pytest.mark.parametrize("staged", [False, True])
def test_replacing_a_part_that_was_never_committed_can_be_committed(tmp_path, staged):
    repos, root = make_new_collection(tmp_path / "scene")
    if staged:  # another Git tool marked the wrong import for a commit: `AD` once its footprint is gone
        repos.git(repos.custom, "add", "--", AMPLIFIER, f"{PRETTY}/LM324N.kicad_mod", "3DModels/LM324N.step")
    cplan = _replace_lm324n(repos, root, tmp_path)
    assert cplan.removed == ("LM324N.kicad_mod",)

    probe, shown, outcome = _commit(cplan)

    assert outcome.committed and not outcome.failed, outcome.issues
    # the list of files, the message and the commit agree: the footprint Git never had is in none of them
    assert [f.rel for f in shown.files] == ["3DModels/LM324N.step", f"{PRETTY}/SOIC-14.kicad_mod", AMPLIFIER]
    assert "Removed:" not in repos.git(repos.custom, "log", "-1", "--format=%B")
    assert _committed(repos) == ["A 3DModels/LM324N.step", f"A {PRETTY}/SOIC-14.kicad_mod", f"M {AMPLIFIER}"]
    assert not {path for path in _left(repos) if "LM324N" in path or "SOIC" in path}  # no `AD` entry either (22-30)


def test_a_replace_with_one_committed_and_one_uncommitted_old_file_names_only_the_committed_one(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    repos.git(repos.custom, "add", "--", AMPLIFIER, f"{PRETTY}/LM324N.kicad_mod", "3DModels/LM324N.step")
    repos.git(repos.custom, "commit", "-m", "Add LM324N")
    # by hand, and never committed: the 3D model has another name, and the footprint names it
    (repos.custom / "3DModels/LM324N.step").rename(repos.custom / "3DModels/LM324N_old.step")
    (repos.custom / PRETTY / "LM324N.kicad_mod").write_bytes(vendor_footprint("LM324N", models=("${CUSTOM_3DMODEL_DIR}/LM324N_old.step",)))
    cplan = _replace_lm324n(repos, root, tmp_path)
    assert cplan.removed == ("LM324N.kicad_mod", "LM324N_old.step")

    _, shown, outcome = _commit(cplan)

    assert outcome.committed and not outcome.failed, outcome.issues
    assert shown.removed == ("LM324N.kicad_mod",)
    assert "Removed: LM324N.kicad_mod\n" in repos.git(repos.custom, "log", "-1", "--format=%B")
    assert f"D {PRETTY}/LM324N.kicad_mod" in _committed(repos)


@pytest.mark.parametrize(("rel", "part", "commit_first"), [(AMPLIFIER, "LM324N", True), (REGULATOR, "MCP1703T-1202E_CB", True), (REGULATOR, "MCP1703T-1202E_CB", False)])
def test_deleting_a_part_that_was_never_committed_leaves_nothing_to_commit(tmp_path, rel, part, commit_first):
    repos, root = make_new_collection(tmp_path / "scene", commit_first=commit_first)
    head = _head(repos) if commit_first else ""
    repos.git(repos.custom, "add", "-A")  # another Git tool marked everything for a commit: the marks go with the part (22-30)
    cplan = _delete(root, rel, part, tmp_path)

    probe = commit_step.probe_commit(cplan, git=_ctx())

    assert probe.state == "ready" and probe.all_identical, (probe.state, probe.reason)
    assert probe.plan is not None and not any(f.deleted for f in probe.plan.files)
    assert probe.nothing_text == "Nothing to commit: the deleted files were never committed, so Git has nothing to record"
    outcome = commit_step.run_commit(cplan, default_message(cplan), False, expected_branch=probe.branch, git=_ctx())
    assert not outcome.committed and [i.code for i in outcome.issues] == ["commit.nothing_to_commit"]
    assert outcome.issues[0].text == f"Not committed. {probe.nothing_text}."
    assert (_head(repos) if commit_first else "") == head
    assert not [path for path in _left(repos) if part in path or path == rel]


def test_another_uncommitted_part_of_the_library_is_not_committed_as_the_removal_of_this_one(tmp_path):
    """LM324N and LM2904 were both imported and forgotten: deleting LM324N leaves LM2904's change, which has its own name."""
    repos, root = make_new_collection(tmp_path / "scene")
    write_atomic_part(repos.custom, AMPLIFIER_LIBRARY, "LM2904", others=("LM358N_NOPB", "LM324N"))
    cplan = _delete(root, AMPLIFIER, "LM324N", tmp_path)

    probe = commit_step.probe_commit(cplan, git=_ctx())

    assert probe.state == "ready" and probe.all_identical and probe.plan.files == ()
    changes = read_pending(root, git=_ctx())
    assert [(part.name, part.status) for part in changes.parts if part.library == AMPLIFIER_LIBRARY] == [("LM2904", "added")]


def test_a_delete_message_names_only_the_files_the_commit_removes(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    repos.git(repos.custom, "add", "--", AMPLIFIER, f"{PRETTY}/LM324N.kicad_mod")
    repos.git(repos.custom, "commit", "-m", "Add LM324N without its 3D model")
    cplan = _delete(root, AMPLIFIER, "LM324N", tmp_path)
    assert "3D model: LM324N.step" in default_message(cplan)

    _, shown, outcome = _commit(cplan)

    assert outcome.committed and not outcome.failed, outcome.issues
    assert default_message(shown) == (
        f"Remove LM324N from {AMPLIFIER_LIBRARY}\n\nSymbol: LM324N\nFootprint: {ATOMIC_FOOTPRINTS}:LM324N"
    )
    assert _committed(repos) == [f"D {PRETTY}/LM324N.kicad_mod", f"M {AMPLIFIER}"]


def test_a_removal_another_tool_already_marked_can_be_committed(tmp_path):
    """The same cause in Commit Changes: after `git rm` the path is in the last commit and not in Git's list any more."""
    repos, root = make_new_collection(tmp_path / "scene")
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    repos.git(repos.custom, "rm", "-q", "README.md")

    changes = read_pending(root, git=_ctx())
    assert [(f.rel, f.status) for f in changes.other_files] == [("README.md", "removed")]
    _, _, outcome = _commit(pending_commit_plan(changes, (), True))

    assert outcome.committed and not outcome.failed, outcome.issues
    assert _committed(repos) == ["D README.md"] and _left(repos) == set()


# -- WR-08: path lists of any length ----------------------------------------------------------------------------------


def test_a_thousand_files_are_committed_in_one_step(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    folder = repos.custom / "3DModels" / "a folder with a name that is long enough to fill a command line soon"
    folder.mkdir()
    for number in range(1000):
        (folder / f"part number {number:04d}.step").write_bytes(STEP_BYTES + str(number).encode())

    changes = read_pending(root, git=_ctx())
    cplan = pending_commit_plan(changes, (), True)
    assert len(cplan.files) == 1000 and sum(len(f.rel) for f in cplan.files) > 32767
    _, _, outcome = _commit(cplan)

    assert outcome.committed and not outcome.failed, outcome.issues
    assert len(_committed(repos)) == 1000 and _left(repos) == set()


def test_every_path_list_of_gitops_takes_a_thousand_names(tmp_path):
    repos, _root = make_new_collection(tmp_path / "scene")
    rels = [f"3DModels/{'x' * 60}{number:04d}.step" for number in range(1000)]
    for rel in rels:
        (repos.custom / rel).write_bytes(b"x")
    ctx, custom = _ctx(), repos.custom

    assert gitops.tracked_paths(ctx, custom, rels) == set()
    assert gitops.ignored_paths(ctx, custom, rels) == []
    assert gitops.add_intent(ctx, custom, rels).returncode == 0
    assert gitops.tracked_paths(ctx, custom, rels) == set(rels)
    assert gitops.unstage(ctx, custom, rels).returncode == 0
    assert gitops.tracked_paths(ctx, custom, rels) == set()


# -- WR-09: a file that comes back with another letter case -------------------------------------------------------------


def _ignores_case(folder: Path) -> bool:
    probe = folder / "CaseProbe"
    probe.write_bytes(b"")
    try:
        return (folder / "caseprobe").exists()
    finally:
        probe.unlink()


@pytest.mark.parametrize("taken_out", [False, True])
def test_a_model_that_comes_back_with_another_letter_case_is_committed(tmp_path, taken_out):
    repos, _root = make_new_collection(tmp_path / "scene")
    if not _ignores_case(repos.custom):
        pytest.skip("case-sensitive volume")
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    (repos.custom / "3DModels/LM324N.step").unlink()
    if taken_out:
        repos.git(repos.custom, "rm", "-q", "--cached", "3DModels/LM324N.step")
    cplan = import_files(repos, {"3DModels/LM324N.STEP": b"another vendor's model\n"}, symbol="LM324N", library=AMPLIFIER_LIBRARY)

    _, _, outcome = _commit(cplan)

    assert outcome.committed and not outcome.failed, outcome.issues
    assert _committed(repos) == ["M 3DModels/LM324N.step"] and _left(repos) == set()
    assert repos.git(repos.custom, "show", "HEAD:3DModels/LM324N.step") == "another vendor's model\n"


def test_a_removed_file_is_found_under_the_spelling_git_has(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    if not _ignores_case(repos.custom):
        pytest.skip("case-sensitive volume")
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    footprint = repos.custom / PRETTY / "LM324N.kicad_mod"
    footprint.rename(footprint.with_name("lm324n.kicad_mod"))  # renamed in the Explorer: only the letter case
    cplan = _delete(root, AMPLIFIER, "LM324N", tmp_path)
    assert f"{PRETTY}/lm324n.kicad_mod" in [f.rel for f in cplan.files]

    _, _, outcome = _commit(cplan)

    assert outcome.committed and not outcome.failed, outcome.issues
    assert _committed(repos) == ["D 3DModels/LM324N.step", f"D {PRETTY}/LM324N.kicad_mod", f"M {AMPLIFIER}"]


# -- IN-02: what is committed is what was judged --------------------------------------------------------------------------


def _save_before(monkeypatch, name: str, path: Path, data: bytes):
    """Another program saves the file right before the gitops function `name` runs."""
    real = getattr(gitops, name)
    state = {"saved": 0}

    def saving(*args, **kwargs):
        if not state["saved"]:
            state["saved"] += 1
            path.write_bytes(data)
        return real(*args, **kwargs)

    monkeypatch.setattr(gitops, name, saving)
    return state


def test_a_file_saved_after_the_check_stops_the_commit(tmp_path, monkeypatch):
    repos, _root = make_new_collection(tmp_path / "scene")
    rels = [REGULATOR, f"{PRETTY}/MCP1703T-1202E_CB.kicad_mod", "3DModels/MCP1703T-1202E_CB.step"]
    cplan, head, before = plan_of(repos, rels), _head(repos), _left(repos)
    library = repos.custom / REGULATOR
    state = _save_before(monkeypatch, "add_intent", library, library.read_bytes() + b"\n")  # the gate has judged it already

    outcome = commit_step.run_commit(cplan, "Add the regulator", False, git=_ctx())

    assert state["saved"] == 1
    assert not outcome.committed and [i.code for i in outcome.issues] == ["commit.stale_file"]
    assert REGULATOR in outcome.issues[0].text and "Click Check again" in outcome.issues[0].text
    assert _head(repos) == head and _left(repos) == before
    assert repos.git(repos.custom, "diff", "--cached", "--name-only") == ""  # nothing stays marked


@pytest.mark.parametrize("when", ["read_by_git", "put_back", "after_git_read_it"])
def test_committed_content_that_was_not_judged_is_a_warning_and_nothing_is_undone(tmp_path, monkeypatch, when):
    repos, _root = make_new_collection(tmp_path / "scene")
    rels = [REGULATOR, f"{PRETTY}/MCP1703T-1202E_CB.kicad_mod", "3DModels/MCP1703T-1202E_CB.step"]
    cplan, head = plan_of(repos, rels), _head(repos)
    library = repos.custom / REGULATOR
    judged = library.read_bytes()
    real = gitops.commit_paths

    def commit_paths(*args, **kwargs):
        if when != "after_git_read_it":
            library.write_bytes(judged + b"\n\n")
        run = real(*args, **kwargs)
        if when == "put_back":
            library.write_bytes(judged)
        elif when == "after_git_read_it":
            library.write_bytes(judged + b"\n\n")
        return run

    monkeypatch.setattr(gitops, "commit_paths", commit_paths)
    outcome = commit_step.run_commit(cplan, "Add the regulator", False, git=_ctx())

    assert outcome.committed and not outcome.failed and _head(repos) != head
    warnings = [i for i in outcome.issues if i.code == "commit.unchecked_content"]
    if when == "after_git_read_it":
        assert warnings == []  # the commit holds what was judged; the later save waits for the next commit
        return
    assert [(w.severity, w.text) for w in warnings] == [(
        Severity.WARNING,
        f"Custom/{REGULATOR} changed while it was being committed, so the commit holds content that was not checked. "
        "Use Libraries > Check Atomic Parts... to check it, then commit a correction if it needs one.",
    )]


def test_a_removed_file_that_comes_back_before_the_commit_stops_it(tmp_path, monkeypatch):
    repos, root = make_new_collection(tmp_path / "scene")
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    model = repos.custom / "3DModels/LM324N.step"
    cplan, head = _delete(root, AMPLIFIER, "LM324N", tmp_path), _head(repos)
    _save_before(monkeypatch, "identity_known", model, b"back again")

    outcome = commit_step.run_commit(cplan, default_message(cplan), False, git=_ctx())

    assert not outcome.committed and outcome.failed and _head(repos) == head


@pytest.mark.skipif(sys.platform != "win32", reason="the line ends of Windows")
def test_a_clean_commit_under_autocrlf_gives_no_warning(tmp_path):
    repos, _root = make_new_collection(tmp_path / "scene", autocrlf=True)
    library = repos.custom / REGULATOR
    library.write_bytes(library.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    cplan = plan_of(repos, [REGULATOR, f"{PRETTY}/MCP1703T-1202E_CB.kicad_mod", "3DModels/MCP1703T-1202E_CB.step"])

    _, _, outcome = _commit(cplan)

    assert outcome.committed and [i.code for i in outcome.issues if i.severity is Severity.WARNING] == []


# -- IN-03: a file taken out of Git's list but still on the disk --------------------------------------------------------


def test_a_file_taken_out_of_gits_list_counts_as_changed_and_can_be_committed(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    repos.git(repos.custom, "rm", "-q", "--cached", "README.md")
    (repos.custom / "README.md").write_bytes(b"edited\n")

    changes = read_pending(root, git=_ctx())
    assert [(f.rel, f.status) for f in changes.other_files] == [("README.md", "changed")]
    probe, _, outcome = _commit(pending_commit_plan(changes, (), True))

    assert probe.other_changes == 0
    assert outcome.committed and not outcome.failed, outcome.issues
    assert _committed(repos) == ["M README.md"] and _left(repos) == set()


def test_a_file_taken_out_of_gits_list_and_not_edited_is_no_change(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    repos.git(repos.custom, "add", "-A")
    repos.git(repos.custom, "commit", "-m", "Everything")
    repos.git(repos.custom, "rm", "-q", "--cached", "README.md", AMPLIFIER)

    changes = read_pending(root, git=_ctx())

    assert changes.parts == () and changes.other_files == ()


def test_a_library_taken_out_of_gits_list_lists_only_its_changed_parts(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    library = repos.custom / AMPLIFIER
    repos.git(repos.custom, "rm", "-q", "--cached", AMPLIFIER)  # the last commit holds LM358N_NOPB, the disk LM324N too

    changes = read_pending(root, git=_ctx())

    amplifier = [(part.name, part.status) for part in changes.parts if part.library == AMPLIFIER_LIBRARY]
    assert amplifier == [("LM324N", "added")]
    cplan = pending_commit_plan(changes, [part.key for part in changes.parts if part.name == "LM324N"], False)
    _, _, outcome = _commit(cplan)
    assert outcome.committed and not outcome.failed, outcome.issues
    assert f"M {AMPLIFIER}" in _committed(repos)
    assert hashlib.sha256(library.read_bytes()).hexdigest() == next(f for f in cplan.files if f.rel == AMPLIFIER).expected_sha256


def test_a_settled_plan_settles_to_itself(tmp_path):
    repos, root = make_new_collection(tmp_path / "scene")
    cplan = _delete(root, AMPLIFIER, "LM324N", tmp_path)
    probe = commit_step.probe_commit(cplan, git=_ctx())
    again = commit_step.probe_commit(probe.plan, git=_ctx())
    assert again.plan == probe.plan and again.all_identical and again.nothing_text == probe.nothing_text
    assert dataclasses.replace(again, plan=None, issues=()) == dataclasses.replace(probe, plan=None, issues=())
