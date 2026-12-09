"""A committed file counts as committed whatever line-end setting Git has (Phase 22, plan 25, GIT-01, GIT-02, PART-01, PART-02).

Git for Windows ships with core.autocrlf=true. The app writes LF line ends, so a part it wrote and committed has
LF on disk and in the repository, while `cat-file --filters` gives the CRLF form Git would check out. Git calls
the file clean; the app compared only with the CRLF form and called the part "not committed yet". Every test
here builds a real git repository (autocrlf false and true), so each is marked slow.

T-22-65: only byte equality with a form of the committed file counts, so a real edit, with LF or with CRLF line
ends, is still found. Whether a file Git lists holds anything to commit is another question, and Git itself answers it
(gitops.same_as_last_commit, plan 22-32): what it would store again unchanged, also with both kinds of line ends, stops no step.
"""

import hashlib
import subprocess
import time
from pathlib import Path

import pytest
from customfixtures import ATOMIC_FOOTPRINTS
from gitfixtures import (
    AMPLIFIER_LIBRARY,
    GIT,
    git_path,
    import_files,
    make_new_collection,
    make_superproject,
    plan_of,
    requires_git,
)

from kicad_lib_manager import gitops
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.importer import commit_step
from kicad_lib_manager.importer.delete_part import plan_delete
from kicad_lib_manager.importer.layout import RepoLayout
from kicad_lib_manager.importer.pending import pending_commit_plan, read_pending
from kicad_lib_manager.models import Issue

pytestmark = [pytest.mark.slow, requires_git]

CRLF = bytes([13, 10])
LF = bytes([10])
AUTOCRLF = pytest.mark.parametrize("autocrlf", [False, True], ids=["autocrlf-false", "autocrlf-true"])
SYM = "Symbols/Atomic_Connector_Audio.kicad_sym"
LIBRARY_REL = f"Symbols/{AMPLIFIER_LIBRARY}.kicad_sym"
FOOTPRINT_REL = f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/LM324N.kicad_mod"
MODEL_REL = "3DModels/LM324N.step"
REGULATOR_RELS = (
    "Symbols/Atomic_Regulator_Linear.kicad_sym",
    f"Footprints/{ATOMIC_FOOTPRINTS}.pretty/MCP1703T-1202E_CB.kicad_mod",
    "3DModels/MCP1703T-1202E_CB.step",
)


def _ctx() -> GitContext:
    return GitContext(Path(GIT))


def _recording_ctx():
    calls = []

    def runner(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.run(argv, **kwargs)

    return GitContext(Path(GIT), runner), calls


def _cat_file_calls(calls) -> int:
    return sum(1 for argv in calls if argv[6] == "cat-file")


def _to_lf(repos, rel) -> bytes:
    """Rewrite a file as the app would have written it (LF) and confirm Git still calls it clean.

    Where this repository stores CRLF (autocrlf=false and a file committed with CRLF) the file is left as it is:
    the bytes on disk are then what the repository holds.
    """
    path = repos.custom / rel
    original = path.read_bytes()
    data = original.replace(CRLF, LF)
    path.write_bytes(data)
    repos.git(repos.custom, "add", "--", rel)  # the index learns the new size; the stored blob does not change
    if repos.git(repos.custom, "diff", "--cached", "--name-only", "--", rel).strip():
        path.write_bytes(original)
        repos.git(repos.custom, "add", "--", rel)
        data = original
    assert repos.git(repos.custom, "status", "--porcelain", "--", rel).strip() == "", "Git must call the file clean"
    return data


def _with_crlf(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


# -- gitops: the forms a committed file can have on disk -------------------------------------------------


@AUTOCRLF
def test_a_clean_file_matches_in_every_form_git_calls_clean(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    ctx = _ctx()
    as_checked_out = (repos.custom / SYM).read_bytes()
    as_written = as_checked_out.replace(b"\r\n", b"\n")

    assert gitops.head_matches(ctx, repos.custom, SYM, as_checked_out)
    assert gitops.head_matches(ctx, repos.custom, SYM, as_written)
    assert gitops.head_matches_digest(ctx, repos.custom, SYM, hashlib.sha256(as_written).hexdigest())
    forms = list(gitops.committed_forms(ctx, repos.custom, SYM))
    assert (len(forms) == 2) is autocrlf  # autocrlf=true: the CRLF form Git checks out and the LF form it stores
    assert forms[0] == gitops.head_blob(ctx, repos.custom, SYM)


@AUTOCRLF
@pytest.mark.parametrize("style", ["lf", "crlf"])
def test_an_edit_is_found_with_either_line_end(tmp_path, autocrlf, style):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    ctx = _ctx()
    text = (repos.custom / SYM).read_bytes().replace(b"\r\n", b"\n") + b"; edited\n"
    data = text if style == "lf" else _with_crlf(text)

    assert not gitops.head_matches(ctx, repos.custom, SYM, data)
    assert not gitops.head_matches_digest(ctx, repos.custom, SYM, hashlib.sha256(data).hexdigest())


def test_a_file_the_commit_lacks_matches_nothing(tmp_path):
    repos = make_superproject(tmp_path / "git")
    ctx = _ctx()

    assert list(gitops.committed_forms(ctx, repos.custom, "Symbols/nothing.kicad_sym")) == []
    assert not gitops.head_matches(ctx, repos.custom, "Symbols/nothing.kicad_sym", b"")
    assert gitops.head_blob_like(ctx, repos.custom, "Symbols/nothing.kicad_sym", b"x") is None


def test_mixed_line_ends_are_no_form_of_the_committed_file(tmp_path):
    # Git lists the file, because its length is another one, although it would store it unchanged
    repos = make_superproject(tmp_path / "git", autocrlf=True)
    lines = (repos.custom / SYM).read_bytes().replace(CRLF, LF).split(LF)
    mixed = CRLF.join(lines[:3]) + LF + LF.join(lines[3:])
    (repos.custom / SYM).write_bytes(mixed)
    assert repos.git(repos.custom, "status", "--porcelain", "--", SYM).strip() != ""

    assert not gitops.head_matches(_ctx(), repos.custom, SYM, mixed)


def test_what_the_comparison_costs_in_git_processes(tmp_path):
    crlf_repos = make_superproject(tmp_path / "crlf", autocrlf=True)
    lf_repos = make_superproject(tmp_path / "lf", autocrlf=False)
    checked_out = (crlf_repos.custom / SYM).read_bytes()
    stored = checked_out.replace(b"\r\n", b"\n")

    ctx, calls = _recording_ctx()
    assert gitops.head_matches(ctx, crlf_repos.custom, SYM, checked_out)
    assert _cat_file_calls(calls) == 1  # the file Git checked out: found in the first form

    ctx, calls = _recording_ctx()
    assert gitops.head_matches(ctx, crlf_repos.custom, SYM, stored)
    assert _cat_file_calls(calls) == 2  # the LF file the app wrote: the stored form is looked up as well

    ctx, calls = _recording_ctx()
    assert not gitops.head_matches(ctx, crlf_repos.custom, SYM, stored + b"; edited\n")
    assert _cat_file_calls(calls) == 2

    for data in (stored, stored + b"; edited\n"):  # no conversion in this repository: the first form is the only one
        ctx, calls = _recording_ctx()
        assert gitops.head_matches(ctx, lf_repos.custom, SYM, data) is (data == stored)
        assert _cat_file_calls(calls) == 1


@AUTOCRLF
def test_the_form_for_a_diff_has_the_line_ends_of_the_file(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    ctx = _ctx()
    stored = (repos.custom / SYM).read_bytes().replace(b"\r\n", b"\n")

    assert b"\r\n" not in gitops.head_blob_like(ctx, repos.custom, SYM, stored + b"; edited\n")
    if autocrlf:
        assert b"\r\n" in gitops.head_blob_like(ctx, repos.custom, SYM, _with_crlf(stored) + b"; edited\n")
        assert gitops.head_blob_like(ctx, repos.custom, SYM, _with_crlf(stored)) == gitops.head_blob(ctx, repos.custom, SYM)


# -- Git itself says which listed files hold something to commit (plan 22-32, T-22-79) ---------------------

TEXT = b"one\ntwo\nthree\nlast\n"
# what the last commit holds (the first value) and what was saved since
SAVED = {
    "windows": (TEXT, _with_crlf(TEXT)),
    "both": (TEXT, TEXT.replace(LF, CRLF, 2)),
    "unix": (_with_crlf(TEXT), TEXT),
    "edited": (TEXT, TEXT.replace(b"two", b"TWO")),
    "edited_windows": (TEXT, _with_crlf(TEXT).replace(b"two", b"TWO")),
    "edited_both": (TEXT, TEXT.replace(LF, CRLF, 2).replace(b"last", b"LAST")),
    "as_long_as_windows": (TEXT, TEXT + b"new\n"),  # four more bytes: a length cannot tell it from other line ends
    "no_last_line_end": (TEXT, _with_crlf(TEXT[:-1])),
    "single_return": (TEXT, TEXT.replace(LF, b"\r", 1)),
    "binary": (b"\0" + TEXT, b"\0" + _with_crlf(TEXT)),
}


@pytest.mark.parametrize("autocrlf, attributes, nothing_new", [
    ("true", "", {"windows", "both"}),
    ("input", "", {"windows", "both"}),
    ("true", "* text=auto eol=lf\n", {"windows", "both", "unix"}),
    ("false", "* text=auto eol=lf\n", {"windows", "both", "unix"}),
    ("false", "", set()),
    ("true", "* -text\n", set()),
])
def test_only_what_git_would_store_unchanged_is_left_out(tmp_path, autocrlf, attributes, nothing_new):
    repos = make_superproject(tmp_path / "git")
    custom = repos.custom
    repos.git(custom, "config", "core.autocrlf", "false")
    for name, (committed, _saved) in SAVED.items():
        (custom / f"{name}.step").write_bytes(committed)
    (custom / ".gitattributes").write_text(attributes, encoding="ascii", newline="\n")
    repos.git(custom, "add", "-A")
    repos.git(custom, "commit", "-q", "-m", "files")
    repos.git(custom, "config", "core.autocrlf", autocrlf)
    time.sleep(1.1)  # Git notes the length of a file only when it was not written in the same moment
    repos.git(custom, "update-index", "-q", "--refresh", check=False)
    for name, (_committed, saved) in SAVED.items():
        (custom / f"{name}.step").write_bytes(saved)
    index = git_path(repos, custom, "index")
    before = index.read_bytes()

    entries = gitops.status_changes(_ctx(), custom)
    kept = {entry.path for entry in gitops.without_empty_entries(_ctx(), custom, entries)}

    assert index.read_bytes() == before
    listed = {entry.path for entry in entries}
    assert {f"{name}.step" for name in nothing_new} == listed - kept
    repos.git(custom, "add", "-A")
    assert kept == set(repos.git(custom, "diff", "--cached", "--name-only").split())  # exactly what a commit would hold


def test_a_file_a_filter_program_works_on_starts_no_program_and_stays_listed(tmp_path):
    repos = make_superproject(tmp_path / "git", autocrlf=True)
    custom, trace = repos.custom, tmp_path / "started"
    (custom / SYM).write_bytes((custom / SYM).read_bytes().replace(CRLF, LF))
    entries = gitops.status_changes(_ctx(), custom)
    assert gitops.same_as_last_commit(_ctx(), custom, [SYM]) == {SYM.casefold()}
    (custom / ".gitattributes").write_bytes(b"*.kicad_sym filter=mine\n")
    repos.git(custom, "config", "filter.mine.clean", f"touch '{trace.as_posix()}'; cat")

    assert gitops.same_as_last_commit(_ctx(), custom, [SYM]) == set()
    assert gitops.without_empty_entries(_ctx(), custom, entries) == entries and not trace.exists()


def test_a_commit_of_a_part_beside_a_library_with_other_line_ends_shows_no_error(tmp_path):
    repos = make_superproject(tmp_path / "git")
    custom = repos.custom
    repos.git(custom, "config", "core.autocrlf", "input")
    data = (custom / SYM).read_bytes().replace(CRLF, LF)
    (custom / SYM).write_bytes(data)
    repos.git(custom, "add", "--", SYM)
    repos.git(custom, "commit", "-q", "--allow-empty", "-m", "Unix line ends")
    (custom / SYM).write_bytes(_with_crlf(data))
    (custom / "notes.txt").write_bytes(b"mine\n")

    changes = read_pending(repos.parent)
    plan = pending_commit_plan(changes, [part.key for part in changes.parts], True)
    assert [file.rel for file in plan.files] == ["notes.txt"]
    assert commit_step.probe_commit(plan, git=_ctx()).other_changes == 0
    outcome = commit_step.run_commit(plan, "Add my notes", False, git=_ctx())
    assert outcome.committed and not outcome.failed, outcome.issues
    assert (custom / SYM).read_bytes() == _with_crlf(data)


# -- the Commit step of an import -----------------------------------------------------------------------


@AUTOCRLF
def test_a_second_import_into_a_committed_library_flags_no_file_changed_before(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM)  # the file as the app wrote it
    plan = import_files(repos, {SYM: written + b"; imported\n"})

    probe = commit_step.probe_commit(plan, git=_ctx())

    assert probe.state == "ready"
    assert probe.dirty_before == frozenset()


@AUTOCRLF
@pytest.mark.parametrize("style", ["lf", "crlf"])
def test_an_edit_made_before_the_import_is_still_flagged(tmp_path, autocrlf, style):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM) + b"; edited before the import\n"
    (repos.custom / SYM).write_bytes(written if style == "lf" else _with_crlf(written))
    plan = import_files(repos, {SYM: written + b"; imported\n"})

    probe = commit_step.probe_commit(plan, git=_ctx())

    assert probe.dirty_before == frozenset({SYM})


@AUTOCRLF
def test_a_file_rewritten_with_its_own_bytes_is_seen_as_already_committed(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM)
    plan = import_files(repos, {SYM: written})

    probe = commit_step.probe_commit(plan, git=_ctx())

    assert probe.identical == frozenset({SYM}) and probe.all_identical is True


@AUTOCRLF
def test_a_changed_file_is_not_seen_as_already_committed(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM)
    plan = import_files(repos, {SYM: written + b"; imported\n"})

    probe = commit_step.probe_commit(plan, git=_ctx())

    assert probe.identical == frozenset()


@AUTOCRLF
def test_the_view_before_this_import_says_the_file_matched_the_last_commit(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM)
    backup = tmp_path / "backup"
    backup.mkdir()
    (backup / "Atomic_Connector_Audio.kicad_sym_backup_1").write_bytes(written)
    plan = import_files(repos, {SYM: written + b"; imported\n"})
    plan = _with_backup(plan, backup)

    content = commit_step.pre_import_diff(plan, SYM, git=_ctx())

    assert content.kind == "unchanged" and content.body == "The file matched the last commit before this import."


@AUTOCRLF
def test_the_view_before_this_import_shows_only_the_real_edit(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM) + b"; edited before the import\n"
    (repos.custom / SYM).write_bytes(written)  # the edit is on disk when the import starts
    backup = tmp_path / "backup"
    backup.mkdir()
    (backup / "Atomic_Connector_Audio.kicad_sym_backup_1").write_bytes(written)
    plan = _with_backup(import_files(repos, {SYM: written + b"; imported\n"}), backup)

    content = commit_step.pre_import_diff(plan, SYM, git=_ctx())

    changed = [line for line in content.body.splitlines() if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    assert content.kind == "diff" and changed == ["+; edited before the import"]


@AUTOCRLF
def test_the_diff_of_a_waiting_file_shows_only_the_real_edit(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM)
    plan = import_files(repos, {SYM: written + b"; edited\n"})
    plan = _pending(plan)

    content = commit_step.pending_diff(plan, SYM, git=_ctx())

    changed = [line for line in content.body.splitlines() if line[:1] in "+-" and line[:3] not in ("+++", "---")]
    assert content.kind == "diff" and changed == ["+; edited"]


@AUTOCRLF
def test_the_diff_of_an_unchanged_waiting_file_says_it_matches(tmp_path, autocrlf):
    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf)
    written = _to_lf(repos, SYM)
    plan = _pending(import_files(repos, {SYM: written}))

    content = commit_step.pending_diff(plan, SYM, git=_ctx())

    assert content.kind == "unchanged" and content.body == "The file matches the last commit."


def _with_backup(plan, backup):
    import dataclasses

    return dataclasses.replace(plan, backup_dir=backup)


def _pending(plan):
    import dataclasses

    return dataclasses.replace(plan, pending=True)


# -- Delete Part and Replace Part -----------------------------------------------------------------------


def _commit_everything(repos) -> None:
    rels = [LIBRARY_REL, FOOTPRINT_REL, MODEL_REL, *REGULATOR_RELS]
    outcome = commit_step.run_commit(plan_of(repos, rels), "Add the other parts", False, git=_ctx())
    assert outcome.committed and not outcome.failed, outcome.issues


@AUTOCRLF
def test_delete_part_calls_a_committed_part_committed(tmp_path, autocrlf):
    repos, root = make_new_collection(tmp_path / "scene", autocrlf=autocrlf)
    _commit_everything(repos)
    assert repos.git(repos.custom, "status", "--porcelain", "--", LIBRARY_REL).strip() == ""
    assert b"\r" not in (repos.custom / LIBRARY_REL).read_bytes()  # what the app wrote: LF on disk

    for part in ("LM324N", "LM358N_NOPB"):
        plan = plan_delete(RepoLayout.for_repo(root), LIBRARY_REL, part, git=_ctx())

        assert not isinstance(plan, Issue), plan
        assert plan.uncommitted is False, part


@AUTOCRLF
@pytest.mark.parametrize("style", ["lf", "crlf"])
def test_delete_part_still_finds_an_edit_that_is_not_committed(tmp_path, autocrlf, style):
    repos, root = make_new_collection(tmp_path / "scene", autocrlf=autocrlf)
    _commit_everything(repos)
    path = repos.custom / LIBRARY_REL
    edited = path.read_bytes().replace(b"Test part LM324N", b"Test part LM324N, edited")
    assert edited != path.read_bytes()
    path.write_bytes(edited if style == "lf" else _with_crlf(edited))

    plan = plan_delete(RepoLayout.for_repo(root), LIBRARY_REL, "LM324N", git=_ctx())

    assert not isinstance(plan, Issue), plan
    assert plan.uncommitted is True
    if style == "lf" or autocrlf:  # a whole file in CRLF that the repository stores as LF is another file, for Git too
        other = plan_delete(RepoLayout.for_repo(root), LIBRARY_REL, "LM358N_NOPB", git=_ctx())
        assert not isinstance(other, Issue) and other.uncommitted is False  # the part next to it was not edited


@AUTOCRLF
def test_delete_part_calls_a_part_that_was_never_committed_uncommitted(tmp_path, autocrlf):
    repos, root = make_new_collection(tmp_path / "scene", autocrlf=autocrlf)

    plan = plan_delete(RepoLayout.for_repo(root), LIBRARY_REL, "LM324N", git=_ctx())

    assert not isinstance(plan, Issue), plan
    assert plan.uncommitted is True


def test_a_part_in_a_file_with_checked_out_line_ends_is_committed_too(tmp_path):
    # the other direction: the work tree copy has the CRLF line ends Git would check out, and `git diff` finds no change
    repos, root = make_new_collection(tmp_path / "scene", autocrlf=True)
    _commit_everything(repos)
    path = repos.custom / LIBRARY_REL
    path.write_bytes(_with_crlf(path.read_bytes()))
    assert repos.git(repos.custom, "diff", "--name-only", "--", LIBRARY_REL).strip() == ""

    plan = plan_delete(RepoLayout.for_repo(root), LIBRARY_REL, "LM324N", git=_ctx())

    assert not isinstance(plan, Issue), plan
    assert plan.uncommitted is False


# -- Delete Part: the part is committed with a real edit in the same file, replace sees it too ----------


@AUTOCRLF
def test_replace_calls_a_committed_part_committed_and_an_edited_one_uncommitted(tmp_path, autocrlf):
    from test_replace_git import (  # the corrected package and the first wrong import of the owner's hand test
        _corrected_package,
        _wrong_first_import,
    )

    from kicad_lib_manager.importer.detect import detect_candidate
    from kicad_lib_manager.importer.plan import InstallOptions, ToolContext
    from kicad_lib_manager.importer.replace import build_replace_plan

    repos, root = make_new_collection(tmp_path / "scene", autocrlf=autocrlf)
    _wrong_first_import(repos)
    layout = RepoLayout.for_repo(root)

    with _corrected_package(tmp_path) as package:
        candidate, _ = detect_candidate(package)
        rp = build_replace_plan(candidate, InstallOptions(library=AMPLIFIER_LIBRARY), layout, ToolContext(), git=_ctx())
        assert not rp.plan.blocked, rp.plan.issues
        assert rp.info.uncommitted is False

        path = repos.custom / LIBRARY_REL
        path.write_bytes(path.read_bytes().replace(b"Test part LM324N", b"Test part LM324N, edited"))
        edited = build_replace_plan(candidate, InstallOptions(library=AMPLIFIER_LIBRARY), layout, ToolContext(), git=_ctx())
        assert edited.info.uncommitted is True


# -- Commit Changes, the status and the token comparison do not depend on line ends ------------------------


@AUTOCRLF
def test_the_parts_waiting_are_found_whatever_the_line_end_setting(tmp_path, autocrlf):
    from kicad_lib_manager.importer.pending import read_pending

    repos, root = make_new_collection(tmp_path / "scene", autocrlf=autocrlf)
    _commit_everything(repos)
    assert read_pending(root, git=_ctx()).parts == ()

    path = repos.custom / LIBRARY_REL
    path.write_bytes(path.read_bytes().replace(b"Test part LM324N", b"Test part LM324N, edited"))
    waiting = read_pending(root, git=_ctx())

    assert not isinstance(waiting, Issue), waiting
    assert [(part.name, part.status) for part in waiting.parts] == [("LM324N", "changed")]


# -- Check again -----------------------------------------------------------------------------------------


@AUTOCRLF
def test_check_again_adds_no_footprint_nobody_touched_and_adds_an_edited_one(tmp_path, autocrlf):
    from customfixtures import atomic_part
    from installfixtures import vendor_footprint
    from test_commit_step import _gate_plan, _populate_atomic
    from zipfixtures import STEP_BYTES

    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf, populate=_populate_atomic)
    good = atomic_part("PASSING-1")
    plan = _gate_plan(repos, good, atomic_part("NEW-A"), head_parts=(good,))
    tracked = "Footprints/Atomic_Footprints.pretty/GENERIC-2PIN.kicad_mod"
    written = _to_lf(repos, tracked)  # the footprint the committed part links, as the app wrote it

    untouched, _ = commit_step.recheck_commit(plan, git=_ctx())

    assert [f.rel for f in untouched.files] == [f.rel for f in plan.files]

    edited = vendor_footprint("GENERIC-2PIN", models=("${CUSTOM_3DMODEL_DIR}/OTHER.step",))
    (repos.custom / tracked).write_bytes(edited)
    (repos.custom / "3DModels" / "OTHER.step").write_bytes(STEP_BYTES)

    after, probe = commit_step.recheck_commit(plan, git=_ctx())

    added = next(f for f in after.files if f.rel == tracked)
    assert added.note == "added"
    # its base is the last commit's copy of the file, in the form with the line ends of the new content
    assert added.base_sha256 in {hashlib.sha256(form).hexdigest() for form in gitops.committed_forms(_ctx(), repos.custom, tracked)}
    assert added.base_sha256 == hashlib.sha256(gitops.head_blob_like(_ctx(), repos.custom, tracked, edited)).hexdigest()
    assert hashlib.sha256(written).hexdigest() in {hashlib.sha256(form).hexdigest() for form in gitops.committed_forms(_ctx(), repos.custom, tracked)}
    assert probe.state == "ready", probe.reason


# -- the highlight of changed parts compares tokens, so line ends never matter -------------------------------


def _populate_connector(custom: Path) -> None:
    from customfixtures import write_atomic_files

    write_atomic_files(custom)
    (custom / ".gitignore").write_bytes(b"*.bak\n")


@AUTOCRLF
def test_the_scan_highlight_is_the_same_for_a_file_written_with_lf(tmp_path, autocrlf):
    from kicad_lib_manager.library_scanner import scan_all

    repos = make_superproject(tmp_path / "git", autocrlf=autocrlf, populate=_populate_connector)
    rel = "Symbols/Atomic_Connector.kicad_sym"
    written = _to_lf(repos, rel)

    def marked():
        result = scan_all(repos.parent, kicad_fp_dir=tmp_path / "no_kicad")
        library = next(lib for lib in result.symbol_libs if lib.nickname == "Atomic_Connector")
        return {entry.name: entry.status for entry in library.symbols if entry.status}

    assert marked() == {}
    assert b"Test part USB4105-GF-A" in written
    (repos.custom / rel).write_bytes(written.replace(b"Test part USB4105-GF-A", b"Edited by hand in KiCad"))
    assert marked() == {"USB4105-GF-A": "changed"}
