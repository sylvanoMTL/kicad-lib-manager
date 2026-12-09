"""gitops guards (Phase 6, GIT-05): the run_git choke point never reaches a remote and never runs a destructive command.

Pure tests use a recording runner and start no process. The one real-git test builds a throwaway
superproject and checks that a full probe plus commit changes no remote ref.
"""

import ast
import inspect
import os
import subprocess
import time
from pathlib import Path

import pytest
from gitfixtures import GIT, git_path, import_files, make_superproject, remote_refs, requires_git, write_hook

from kicad_lib_manager import gitops
from kicad_lib_manager.gitops import (
    ALLOWED_SUBCOMMANDS,
    GitContext,
    find_git,
    init_repository,
    run_git,
    upstream_ahead,
)
from kicad_lib_manager.importer.commit_plan import default_message
from kicad_lib_manager.importer.commit_step import probe_commit, run_commit
from kicad_lib_manager.models import Issue, Severity

PACKAGE = Path(gitops.__file__).resolve().parent

# The subcommand set fixed by plan 06-01; widening it is a deliberate, reviewed act.
# "tag" added by plan 13-03 (MIG-01): the pre-atomic recovery tag only, a constant lightweight tag
# name the code chooses, never typed text, never -f/--force, never pushed.
# "init" added by plan 15-02 (ROOT-06): gitops.init_repository only, a new collection's Custom repo,
# never a clone, never a remote.
# "check-attr" added by plan 22-28 (WR-05): gitops.lfs_files only, it reads which files the LFS filter covers.
# "hash-object" added by plan 22-32 (WR-01): gitops.same_as_last_commit only, never with -w, so it writes nothing.
EXPECTED_ALLOWED = {
    "--version", "rev-parse", "symbolic-ref", "status", "merge-base", "rev-list", "log", "ls-tree",
    "cat-file", "var", "add", "reset", "switch", "commit", "ls-files", "diff-tree", "check-ignore",
    "tag", "init", "check-attr", "hash-object",
}
# Subcommands that talk to a remote, rewrite history, move refs or discard work
FORBIDDEN_SUBCOMMANDS = (
    "push", "fetch", "pull", "ls-remote", "remote", "config", "stash", "clean", "checkout", "restore",
    "rebase", "merge", "am", "cherry-pick", "gc", "prune", "update-ref", "worktree", "submodule",
)
REMOTE_SUBCOMMANDS = ("push", "fetch", "pull", "ls-remote", "remote")
FORBIDDEN_CONSTANTS = {
    "push", "fetch", "pull", "ls-remote", "remote", "stash", "clean", "checkout", "restore", "rebase",
    "--no-verify", "--force", "-f", "--amend", "--hard", "--no-gpg-sign", "-a", "-A", "--all",
}
GIT_MODULES = (
    "gitops.py",
    "importer/commit_step.py",
    "importer/commit_plan.py",
    "widgets/commit_panel.py",
    "widgets/import_dialog.py",
    "importer/migration/precheck.py",
    "importer/pending.py",
)
REPO = Path("repo-for-tests")


def _recorder(returncode=0, stdout=b"", stderr=b""):
    """A stand-in for subprocess.run that records every call and returns a canned result."""
    calls = []

    def runner(argv, **kwargs):
        calls.append((list(argv), kwargs))
        return subprocess.CompletedProcess(argv, returncode, stdout, stderr)

    return runner, calls


# -- the allow-list ------------------------------------------------------------


def test_allow_list_is_exact_and_safe():
    assert set(ALLOWED_SUBCOMMANDS) == EXPECTED_ALLOWED
    assert not set(ALLOWED_SUBCOMMANDS) & set(FORBIDDEN_SUBCOMMANDS)


@pytest.mark.parametrize("subcommand", FORBIDDEN_SUBCOMMANDS)
def test_run_git_rejects_unlisted_subcommand(subcommand):
    runner, calls = _recorder()
    with pytest.raises(ValueError):
        run_git(GitContext(Path("git"), runner), REPO, subcommand)
    assert calls == []


def test_run_git_rejects_empty_argv():
    runner, calls = _recorder()
    with pytest.raises(ValueError):
        run_git(GitContext(Path("git"), runner), REPO)
    assert calls == []


# -- argv, environment and failure shape ---------------------------------------


def test_run_git_argv_and_env(monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.setenv(name, "elsewhere")
    runner, calls = _recorder(stdout=b"ok\n")
    result = run_git(GitContext(Path("git"), runner), REPO, "status", "--porcelain")

    assert not isinstance(result, Issue) and result.returncode == 0
    ((argv, kwargs),) = calls
    assert argv[1:6] == ["--literal-pathspecs", "-c", "core.quotepath=false", "-C", str(REPO)]
    assert argv[6] == "status"
    env = kwargs["env"]
    assert not {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"} & set(env)
    assert env["GIT_TERMINAL_PROMPT"] == "0" and env["GIT_OPTIONAL_LOCKS"] == "0"
    assert not kwargs.get("shell")
    assert kwargs["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)


def test_run_git_strips_every_git_variable_regardless_of_case(monkeypatch):
    _clear_identity(monkeypatch)  # a developer's own identity variables must not change the result
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "elsewhere")
    monkeypatch.setenv("git_ceiling_directories", "elsewhere")
    runner, calls = _recorder()
    run_git(GitContext(Path("git"), runner), REPO, "--version")
    git_keys = {key for key in calls[0][1]["env"] if key.upper().startswith("GIT_")}
    assert git_keys == {"GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS", "GIT_EDITOR"}


def test_run_git_keeps_only_identity_variables(monkeypatch):
    _clear_identity(monkeypatch)
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_PARAMETERS"):
        monkeypatch.setenv(name, "elsewhere")
    for name in IDENTITY_NAMES:  # the four name and email variables and both DATE variables
        monkeypatch.setenv(name, f"value of {name}")
    runner, calls = _recorder()
    run_git(GitContext(Path("git"), runner), REPO, "--version")
    env = calls[0][1]["env"]
    git_keys = {key for key in env if key.upper().startswith("GIT_")}
    assert git_keys == {*KEPT_IDENTITY_NAMES, "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS", "GIT_EDITOR"}
    assert all(env[name] == f"value of {name}" for name in KEPT_IDENTITY_NAMES)


@pytest.mark.parametrize("windows", [True, False])
def test_env_keeps_four_identity_names(windows):
    environ = {
        **{name: f"value of {name}" for name in KEPT_IDENTITY_NAMES},
        "GIT_AUTHOR_DATE": "2001-02-03T04:05:06+0000",
        "git_committer_date": "2001-02-03T04:05:06+0000",
        "GIT_DIR": "elsewhere",
        "GIT_INDEX_FILE": "elsewhere",
        "git_work_tree": "elsewhere",
        "GIT_CONFIG_GLOBAL": "elsewhere",
        "PATH": "somewhere",
    }
    env = gitops._env(environ, windows=windows)
    git_keys = {key for key in env if key.upper().startswith("GIT_")}
    assert git_keys == {*KEPT_IDENTITY_NAMES, "GIT_TERMINAL_PROMPT", "GIT_OPTIONAL_LOCKS", "GIT_EDITOR"}
    assert all(env[name] == f"value of {name}" for name in KEPT_IDENTITY_NAMES)
    assert env["PATH"] == "somewhere"


def test_env_folds_case_only_on_windows():
    environ = {"git_author_name": "low", "Git_Committer_Email": "c@example.invalid"}

    folded = gitops._env(environ, windows=True)
    assert folded["GIT_AUTHOR_NAME"] == "low" and folded["GIT_COMMITTER_EMAIL"] == "c@example.invalid"
    assert not [k for k in folded if k.upper().startswith("GIT_") and k != k.upper()]

    kept = gitops._env(environ, windows=False)
    assert "GIT_AUTHOR_NAME" not in kept and "GIT_COMMITTER_EMAIL" not in kept
    assert not [k for k in kept if k.upper().startswith("GIT_") and k != k.upper()]


@pytest.mark.parametrize("windows", [True, False])
@pytest.mark.parametrize("upper_first", [True, False])
def test_env_exact_upper_case_wins(windows, upper_first):
    pairs = [("GIT_AUTHOR_NAME", "UP"), ("git_author_name", "low")]
    environ = dict(pairs if upper_first else reversed(pairs))
    assert gitops._env(environ, windows=windows)["GIT_AUTHOR_NAME"] == "UP"


def test_run_git_has_no_input_keyword():
    for function in (gitops.run_git, gitops._commit_with_message):
        parameters = inspect.signature(function).parameters
        assert "stdin_data" in parameters and "input" not in parameters, function.__name__


def test_run_git_timeout_and_oserror_become_issues():
    def times_out(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 1)

    def cannot_start(argv, **kwargs):
        raise OSError(2, "No such file or directory")

    timed = run_git(GitContext(Path("git"), times_out), REPO, "status")
    missing = run_git(GitContext(Path("git"), cannot_start), REPO, "status")

    assert isinstance(timed, Issue) and timed.code == "git.timeout" and timed.severity is Severity.ERROR
    assert isinstance(missing, Issue) and missing.code == "git.not_run" and missing.severity is Severity.ERROR


def test_find_git_refuses_inside_repo(tmp_path):
    repo = tmp_path / "repo"
    inside = repo / "tools" / "git.exe"
    outside = tmp_path / "bin" / "git.exe"

    none = find_git(repo, which=lambda name: None)
    refused = find_git(repo, which=lambda name: str(inside))
    found = find_git(repo, which=lambda name: str(outside))

    assert isinstance(none, Issue) and none.code == "git.not_found"
    assert isinstance(refused, Issue) and refused.code == "git.inside_repo"
    assert found == outside.resolve()


# -- where the installer finds Git when PATH has none (Phase 21, orchestrator decision 5) ----------


def _exe(*parts: str) -> str:
    return os.path.join(*parts, "cmd", "git.exe")


def _installed(real, present, *, hkcu=None, hklm=None, environ=None, platform="win32", reads=None):
    """Call the real installed_git over a fake registry, environment and file system (a set of path strings)."""
    values = {"HKCU": hkcu, "HKLM": hklm}

    def read(hive):
        if reads is not None:
            reads.append(hive)
        value = values[hive]
        if isinstance(value, Exception):
            raise value
        return value

    return real(read_install_path=read, environ=environ or {}, exists=lambda path: path in present, platform=platform)


def test_hkcu_wins_over_hklm(_no_installed_git):
    user, machine = "U:\\Git", "M:\\Git"
    present = {_exe(user), _exe(machine)}
    assert _installed(_no_installed_git.real, present, hkcu=user, hklm=machine) == _exe(user)


def test_hklm_when_hkcu_has_no_git(_no_installed_git):
    user, machine = "U:\\Git", "M:\\Git"
    assert _installed(_no_installed_git.real, {_exe(machine)}, hkcu=user, hklm=machine) == _exe(machine)
    assert _installed(_no_installed_git.real, {_exe(machine)}, hkcu=None, hklm=machine) == _exe(machine)


def test_program_files_when_the_registry_has_none(_no_installed_git):
    environ = {"ProgramW6432": "P:\\Programs64", "ProgramFiles": "P:\\Programs32"}
    present = {_exe("P:\\Programs64", "Git"), _exe("P:\\Programs32", "Git")}
    found = _installed(_no_installed_git.real, present, environ=environ)
    assert found == _exe("P:\\Programs64", "Git")
    only_plain = {os.path.join("P:\\Programs32", "Git", "cmd", "git.exe")}
    assert _installed(_no_installed_git.real, only_plain, environ={"ProgramFiles": "P:\\Programs32"}) == next(iter(only_plain))


def test_local_appdata_last(_no_installed_git):
    environ = {"ProgramW6432": "P:\\Programs64", "LOCALAPPDATA": "L:\\Local"}
    per_user = os.path.join("L:\\Local", "Programs", "Git", "cmd", "git.exe")
    program_files = os.path.join("P:\\Programs64", "Git", "cmd", "git.exe")
    assert _installed(_no_installed_git.real, {per_user}, environ=environ) == per_user
    assert _installed(_no_installed_git.real, {per_user, program_files}, environ=environ) == program_files


def test_nothing_found_is_none(_no_installed_git):
    environ = {"ProgramW6432": "P:\\Programs64", "LOCALAPPDATA": "L:\\Local"}
    assert _installed(_no_installed_git.real, set(), hkcu="U:\\Git", hklm="M:\\Git", environ=environ) is None


def test_a_failing_registry_read_is_skipped(_no_installed_git):
    machine = "M:\\Git"
    found = _installed(_no_installed_git.real, {_exe(machine)}, hkcu=OSError("no key"), hklm=machine)
    assert found == _exe(machine)


def test_other_systems_look_nowhere(_no_installed_git):
    reads = []
    environ = {"ProgramFiles": "P:\\Programs", "LOCALAPPDATA": "L:\\Local"}
    present = {os.path.join("P:\\Programs", "Git", "cmd", "git.exe")}
    assert _installed(_no_installed_git.real, present, hkcu="U:\\Git", environ=environ, platform="linux", reads=reads) is None
    assert reads == []


def test_find_git_falls_back_when_path_has_none(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    outside = tmp_path / "tools" / "git.exe"
    monkeypatch.setattr(gitops.shutil, "which", lambda name: None)
    monkeypatch.setattr(gitops, "installed_git", lambda **kwargs: str(outside))
    assert find_git(repo) == outside.resolve()


def test_find_git_refuses_a_fallback_git_inside_the_repository(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    inside = repo / "Git" / "cmd" / "git.exe"
    monkeypatch.setattr(gitops.shutil, "which", lambda name: None)
    monkeypatch.setattr(gitops, "installed_git", lambda **kwargs: str(inside))
    refused = find_git(repo)
    assert isinstance(refused, Issue) and refused.code == "git.inside_repo"


def test_an_injected_which_never_uses_the_fallback(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(gitops, "installed_git", lambda **kwargs: calls.append(1) or str(tmp_path / "git.exe"))
    missing = find_git(tmp_path / "repo", which=lambda name: None)
    assert isinstance(missing, Issue) and missing.code == "git.not_found"
    assert calls == []


def test_tests_never_reach_the_registry():
    assert gitops.installed_git() is None


# -- source-level guards -------------------------------------------------------


def test_git_modules_hold_no_remote_or_destructive_argument():
    for name in GIT_MODULES:
        tree = ast.parse((PACKAGE / name).read_text(encoding="utf-8"))
        found = {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in FORBIDDEN_CONSTANTS
        }
        assert not found, f"{name} holds a forbidden git argument: {sorted(found)}"


def test_only_known_modules_import_subprocess():
    importers = set()
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [node.module.split(".")[0]]
            if "subprocess" in names:
                importers.add(path.relative_to(PACKAGE).as_posix())
    assert importers == {"gitops.py", "kicad_process.py", "importer/kicad_cli.py", "procs.py"}


# -- init for a new collection (Phase 15, ROOT-06) ------------------------------


def test_init_min_version():
    assert gitops.INIT_MIN_VERSION == (2, 28)
    assert gitops.MIN_GIT_VERSION == (2, 25)


def test_init_repository_argv():
    runner, calls = _recorder()
    result = init_repository(GitContext(Path("git"), runner), REPO)

    assert not isinstance(result, Issue) and result.returncode == 0
    ((argv, kwargs),) = calls
    assert argv[1:6] == ["--literal-pathspecs", "-c", "core.quotepath=false", "-C", str(REPO)]
    assert argv[6:] == ["init", "--template=", "-b", "main"]
    assert kwargs["creationflags"] == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert not kwargs.get("shell")


@pytest.mark.parametrize("branch", ["", "-x", "a b", "../x", "a..b", "x/y"])
def test_init_repository_rejects_odd_branch(branch):
    runner, calls = _recorder()
    with pytest.raises(ValueError):
        init_repository(GitContext(Path("git"), runner), REPO, branch)
    assert calls == []


@pytest.mark.slow
@requires_git
def test_init_repository_real(tmp_path, monkeypatch):
    # a user-global template that carries a hook must not reach the new repository
    home = tmp_path / "home"
    hook = home / "template" / "hooks" / "pre-commit"
    hook.parent.mkdir(parents=True)
    hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    (home / ".gitconfig").write_text(f"[init]\n\ttemplateDir = {(home / 'template').as_posix()}\n", encoding="utf-8")
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    folder = tmp_path / "Custom"
    folder.mkdir()
    ctx = GitContext(Path(GIT))
    done = init_repository(ctx, folder)

    assert not isinstance(done, Issue) and done.returncode == 0, getattr(done, "output", done)
    head = run_git(ctx, folder, "symbolic-ref", "--short", "HEAD")
    assert not isinstance(head, Issue) and head.stdout.strip() == "main"
    hooks = folder / ".git" / "hooks"
    leftovers = [f.name for f in hooks.iterdir() if f.suffix != ".sample"] if hooks.is_dir() else []
    assert leftovers == []


# -- a whole commit, against real git ------------------------------------------


IDENTITY_NAMES = (
    "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE",
    "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE",
)  # fmt: skip
KEPT_IDENTITY_NAMES = (
    "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL",
)  # fmt: skip
ENV_IDENTITY = {
    "GIT_AUTHOR_NAME": "Env Author",
    "GIT_AUTHOR_EMAIL": "author@example.invalid",
    "GIT_COMMITTER_NAME": "Env Committer",
    "GIT_COMMITTER_EMAIL": "committer@example.invalid",
}
ATOMIC_FP = "Footprints/Atomic_Footprints.pretty/ENV1.kicad_mod"


def _clear_identity(monkeypatch):
    for name in IDENTITY_NAMES:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(name.lower(), raising=False)


def _isolate_identity(monkeypatch, repos, home):
    """Leave no identity in any config: the repo-local one is removed, HOME is empty and the variables are unset."""
    home.mkdir(parents=True, exist_ok=True)
    repos.git(repos.custom, "config", "--unset", "user.name")
    repos.git(repos.custom, "config", "--unset", "user.email")
    repos.git(repos.custom, "config", "user.useConfigOnly", "true")
    for name in ("HOME", "USERPROFILE", "XDG_CONFIG_HOME"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.delenv("EMAIL", raising=False)
    _clear_identity(monkeypatch)


def _set_identity(monkeypatch, **values):
    for name, value in values.items():
        monkeypatch.setenv(name, value)


@pytest.mark.slow
@requires_git
def test_commit_with_identity_from_environment_only(tmp_path, monkeypatch):
    repos = make_superproject(tmp_path / "git")
    _isolate_identity(monkeypatch, repos, tmp_path / "home")
    ctx = GitContext(Path(GIT))
    import_files(repos, {ATOMIC_FP: b'(footprint "ENV1")\n'})
    assert gitops.add_intent(ctx, repos.custom, [ATOMIC_FP]).returncode == 0  # commit --only knows new files by intent

    refused = gitops.commit_paths(ctx, repos.custom, "Env identity", [ATOMIC_FP])
    assert isinstance(refused, Issue) or refused.returncode != 0, "no identity anywhere, so the commit must fail"

    _set_identity(monkeypatch, **ENV_IDENTITY)
    done = gitops.commit_paths(ctx, repos.custom, "Env identity", [ATOMIC_FP])

    assert not isinstance(done, Issue) and done.returncode == 0, getattr(done, "output", done)
    line = repos.git(repos.custom, "log", "-1", "--format=%an <%ae>|%cn <%ce>").strip()
    assert line == "Env Author <author@example.invalid>|Env Committer <committer@example.invalid>"


@pytest.mark.slow
@requires_git
def test_commit_ignores_exported_dates(tmp_path, monkeypatch):
    repos = make_superproject(tmp_path / "git")
    _isolate_identity(monkeypatch, repos, tmp_path / "home")
    ctx = GitContext(Path(GIT))
    import_files(repos, {ATOMIC_FP: b'(footprint "ENV1")\n'})
    assert gitops.add_intent(ctx, repos.custom, [ATOMIC_FP]).returncode == 0

    _set_identity(monkeypatch, **ENV_IDENTITY)
    _set_identity(monkeypatch, GIT_AUTHOR_DATE="2001-02-03T04:05:06+0000", GIT_COMMITTER_DATE="2001-02-03T04:05:06+0000")
    done = gitops.commit_paths(ctx, repos.custom, "Env identity", [ATOMIC_FP])

    assert not isinstance(done, Issue) and done.returncode == 0, getattr(done, "output", done)
    line = repos.git(
        repos.custom, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%ad|%cd", "--date=format:%Y"
    ).strip()
    identity, author_year, committer_year = line.rsplit("|", 2)
    assert identity == "Env Author <author@example.invalid>|Env Committer <committer@example.invalid>"
    assert author_year != "2001" and committer_year != "2001", line


@pytest.mark.slow
@requires_git
def test_identity_known_needs_author_and_committer(tmp_path, monkeypatch):
    repos = make_superproject(tmp_path / "git")
    _isolate_identity(monkeypatch, repos, tmp_path / "home")
    ctx = GitContext(Path(GIT))
    committer = {k: v for k, v in ENV_IDENTITY.items() if k.startswith("GIT_COMMITTER")}
    author = {k: v for k, v in ENV_IDENTITY.items() if k.startswith("GIT_AUTHOR")}

    assert gitops.identity_known(ctx, repos.custom) is False

    _set_identity(monkeypatch, **committer)
    assert gitops.identity_known(ctx, repos.custom) is False  # committer alone is not enough

    _clear_identity(monkeypatch)
    _set_identity(monkeypatch, **author)
    assert gitops.identity_known(ctx, repos.custom) is False  # nor is the author alone

    _set_identity(monkeypatch, **committer)
    assert gitops.identity_known(ctx, repos.custom) is True


@pytest.mark.slow
@requires_git
def test_full_commit_never_contacts_a_remote(tmp_path):
    repos = make_superproject(tmp_path / "git")
    symbols = "Symbols/IC_Battery_Charger_TI.kicad_sym"
    cplan = import_files(
        repos,
        {
            symbols: (repos.custom / symbols).read_bytes() + b"; edited by the import\n",
            "Footprints/IC_Battery_Charger_TI.pretty/FP1.kicad_mod": b'(footprint "FP1")\n',
        },
    )
    calls = []

    def runner(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.run(argv, **kwargs)

    ctx = GitContext(Path(GIT), runner)
    refs = remote_refs(repos)

    probe = probe_commit(cplan, git=ctx)
    outcome = run_commit(cplan, default_message(cplan), True, git=ctx)

    assert probe.state == "ready"
    assert outcome.committed and outcome.parent_commit is not None and not outcome.failed
    assert calls, "the runner recorded nothing, so the test proved nothing"
    for argv in calls:
        assert argv[6] in ALLOWED_SUBCOMMANDS, argv
        assert not set(argv[6:]) & set(REMOTE_SUBCOMMANDS), argv
    assert remote_refs(repos) == refs
    assert upstream_ahead(ctx, repos.custom) == ("origin/main", 1)
    assert upstream_ahead(ctx, repos.parent) == ("origin/main", 1)


# -- status_changes: the codes and the paths of one status call (Phase 22, D-01) -----------------


def test_status_changes_argv_and_entries():
    out = b" M Symbols/A.kicad_sym\0?? README.md\0D  3DModels/old.step\0?? dir with space/\xc3\xbc.txt\0"
    runner, calls = _recorder(stdout=out)
    entries = gitops.status_changes(GitContext(Path("git"), runner), REPO)

    ((argv, _),) = calls
    assert argv[6:] == ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--no-renames"]
    assert entries == [
        gitops.StatusEntry(" M", "Symbols/A.kicad_sym"),
        gitops.StatusEntry("??", "README.md"),
        gitops.StatusEntry("D ", "3DModels/old.step"),
        gitops.StatusEntry("??", "dir with space/ü.txt"),
    ]


def test_status_changes_of_a_clean_folder_is_empty():
    runner, _ = _recorder(stdout=b"")
    assert gitops.status_changes(GitContext(Path("git"), runner), REPO) == []


def test_status_changes_failure_is_an_issue():
    runner, _ = _recorder(returncode=128, stderr=b"fatal: not a git repository")
    result = gitops.status_changes(GitContext(Path("git"), runner), REPO)
    assert isinstance(result, Issue) and result.code == "git.failed"


def test_status_changes_starts_one_process_whatever_the_number_of_files():
    runner, calls = _recorder(stdout=b"".join(b"?? f%d.txt\0" % n for n in range(500)))
    entries = gitops.status_changes(GitContext(Path("git"), runner), REPO)
    assert len(entries) == 500 and len(calls) == 1


# -- Pull's read-only analysis (Phase 22, plan 16): fake runner, no process --------------------------------

TIP = "d4" * 20


def test_merge_base_returns_the_full_id_none_for_no_common_history_and_an_issue_for_a_failure():
    runner, calls = _recorder(stdout=(SHA_A + "\n").encode())
    assert gitops.merge_base(GitContext(Path("git"), runner), REPO, "HEAD", TIP) == SHA_A
    ((argv, _),) = calls
    assert argv[6:] == ["merge-base", "HEAD", TIP]
    runner, _ = _recorder(returncode=1, stdout=b"")
    assert gitops.merge_base(GitContext(Path("git"), runner), REPO, "HEAD", TIP) is None  # exit 1 and no output: no history in common
    runner, _ = _recorder(returncode=128, stderr=b"fatal: Not a valid object name")
    failed = gitops.merge_base(GitContext(Path("git"), runner), REPO, "HEAD", TIP)
    assert isinstance(failed, Issue) and failed.code == "git.failed"
    runner, _ = _recorder(returncode=0, stdout=b"not an id\n")
    assert isinstance(gitops.merge_base(GitContext(Path("git"), runner), REPO, "HEAD", TIP), Issue)


def test_ahead_behind_counts_each_side_and_is_none_when_git_cannot():
    runner, calls = _recorder(stdout=b"2\t5\n")
    assert gitops.ahead_behind(GitContext(Path("git"), runner), REPO, "HEAD", TIP) == (2, 5)
    ((argv, _),) = calls
    assert argv[6:] == ["rev-list", "--left-right", "--count", f"HEAD...{TIP}", "--"]
    for bad in (dict(returncode=128), dict(stdout=b""), dict(stdout=b"x y\n")):
        runner, _ = _recorder(**bad)
        assert gitops.ahead_behind(GitContext(Path("git"), runner), REPO, "HEAD", TIP) is None


def test_changed_between_lists_status_and_path_without_rename_detection_unquoted():
    out = "M\0Symbols/A.kicad_sym\0A\0dir with space/ü.txt\0D\0Footprints/old.pretty/x.kicad_mod\0T\0link\0".encode()
    runner, calls = _recorder(stdout=out)
    got = gitops.changed_between(GitContext(Path("git"), runner), REPO, "HEAD", TIP)
    ((argv, _),) = calls
    assert argv[6:] == ["diff-tree", "-r", "--no-renames", "--name-status", "-z", "HEAD", TIP, "--"]
    assert got == [
        ("M", "Symbols/A.kicad_sym"), ("A", "dir with space/ü.txt"), ("D", "Footprints/old.pretty/x.kicad_mod"), ("T", "link"),
    ]


def test_changed_between_of_two_equal_commits_is_empty_and_a_failure_is_an_issue():
    runner, _ = _recorder(stdout=b"")
    assert gitops.changed_between(GitContext(Path("git"), runner), REPO, "HEAD", "HEAD") == []
    runner, _ = _recorder(returncode=128, stderr=b"fatal: bad revision")
    got = gitops.changed_between(GitContext(Path("git"), runner), REPO, "HEAD", TIP)
    assert isinstance(got, Issue) and got.code == "git.failed"


def test_unmerged_paths_lists_each_conflicted_path_once_sorted():
    out = (
        "100644 aaaa 1\tSymbols/B.kicad_sym\0" "100644 bbbb 2\tSymbols/B.kicad_sym\0"
        "100644 cccc 3\tSymbols/B.kicad_sym\0" "100644 dddd 2\tSymbols/A.kicad_sym\0"
    ).encode()
    runner, calls = _recorder(stdout=out)
    assert gitops.unmerged_paths(GitContext(Path("git"), runner), REPO) == ["Symbols/A.kicad_sym", "Symbols/B.kicad_sym"]
    ((argv, _),) = calls
    assert argv[6:] == ["ls-files", "-u", "-z"]
    runner, _ = _recorder(stdout=b"")
    assert gitops.unmerged_paths(GitContext(Path("git"), runner), REPO) == []
    runner, _ = _recorder(returncode=128)
    assert isinstance(gitops.unmerged_paths(GitContext(Path("git"), runner), REPO), Issue)


# -- the History reads (Phase 22, plan 12, GIT-04): fake runner, no process ---------------------------------

SHA_A = "a1" * 20
SHA_B = "b2" * 20
SHA_C = "c3" * 20


def _record(sha, when, author, subject, body=""):
    return f"{sha}\x1f{when}\x1f{author}\x1f{subject}\x1f{body}".encode()


def _log_runner(log_out=b"", *, head=True, branch=b"main\n", log_code=0):
    """Answers rev-parse (is there a commit), symbolic-ref (which branch) and log; records every argv."""
    calls = []

    def runner(argv, **kwargs):
        calls.append(list(argv))
        sub = argv[6]
        if sub == "rev-parse":
            return subprocess.CompletedProcess(argv, 0 if head else 1, SHA_A.encode() + b"\n" if head else b"", b"")
        if sub == "symbolic-ref":
            return subprocess.CompletedProcess(argv, 0 if branch else 1, branch or b"", b"")
        if sub == "log":
            return subprocess.CompletedProcess(argv, log_code, log_out, b"")
        raise AssertionError(f"unexpected git {sub}")

    return runner, calls


def test_commit_log_argv_asks_for_one_more_than_the_limit_in_utf8_and_reads_records():
    out = (
        _record(SHA_A, 1700000000, "Alex Example", "Add 2 parts", "Second paragraph\n\nImport-Source: x\n") + b"\0"
        + _record(SHA_B, 1699990000, "Ann Example", "Add LM358N", "") + b"\0"
    )
    runner, calls = _log_runner(out)
    entries, more = gitops.commit_log(GitContext(Path("git"), runner), REPO, limit=500)

    log_argv = next(argv for argv in calls if argv[6] == "log")
    assert log_argv[6:9] == ["log", "-n", "501"]
    assert "-z" in log_argv and "--encoding=UTF-8" in log_argv and "--no-show-signature" in log_argv
    assert more is False
    assert [(e.sha, e.time, e.author, e.subject) for e in entries] == [
        (SHA_A, 1700000000, "Alex Example", "Add 2 parts"),
        (SHA_B, 1699990000, "Ann Example", "Add LM358N"),
    ]
    assert entries[0].body == "Second paragraph\n\nImport-Source: x"  # the trailing line break of a body is dropped
    assert entries[1].body == ""


def test_commit_log_says_there_are_more_only_when_one_more_than_the_limit_came_back():
    three = b"".join(_record(sha, 1700000000, "A", "s") + b"\0" for sha in (SHA_A, SHA_B, SHA_C))
    runner, _ = _log_runner(three)
    entries, more = gitops.commit_log(GitContext(Path("git"), runner), REPO, limit=2)
    assert [e.sha for e in entries] == [SHA_A, SHA_B] and more is True
    entries, more = gitops.commit_log(GitContext(Path("git"), runner), REPO, limit=3)
    assert len(entries) == 3 and more is False


def test_commit_log_of_a_branch_without_commits_is_empty_and_starts_no_log():
    runner, calls = _log_runner(head=False)
    assert gitops.commit_log(GitContext(Path("git"), runner), REPO) == ([], False)
    assert not [argv for argv in calls if argv[6] == "log"]


def test_commit_log_with_no_commit_and_no_branch_is_an_issue_not_an_empty_list():
    runner, _ = _log_runner(head=False, branch=b"")
    result = gitops.commit_log(GitContext(Path("git"), runner), REPO)
    assert isinstance(result, Issue) and result.code == "git.failed"


def test_commit_log_failure_is_an_issue():
    runner, _ = _log_runner(log_code=128)
    result = gitops.commit_log(GitContext(Path("git"), runner), REPO)
    assert isinstance(result, Issue) and result.code == "git.failed"


def test_commit_log_damaged_bytes_become_replacement_characters_and_a_stray_separator_drops_only_that_record():
    good = _record(SHA_A, 1700000000, "Ann Zz", "subject").replace(b"Zz", b"\xff\xfe")
    stray = f"{SHA_B}\x1f1700000000\x1fAnn\x1fsub\x1fject\x1fbody".encode()  # a unit separator inside the subject
    runner, _ = _log_runner(good + b"\0" + stray + b"\0")
    entries, _more = gitops.commit_log(GitContext(Path("git"), runner), REPO)
    assert [e.sha for e in entries] == [SHA_A, SHA_B]
    assert "�" in entries[0].author
    assert entries[1].subject == "sub"  # the fifth field takes the rest, so nothing is lost or crashes


def test_commit_file_changes_argv_and_words():
    out = b"A\0Symbols/a.kicad_sym\0M\0Footprints/b.kicad_mod\0D\0old.txt\0T\0link\0"
    runner, calls = _recorder(stdout=out)
    result = gitops.commit_file_changes(GitContext(Path("git"), runner), REPO, SHA_A)

    ((argv, _),) = calls
    assert argv[6] == "log"
    assert {"-n", "1", "-m", "--first-parent", "--name-status", "--no-renames", "-z", "--format="} <= set(argv)
    assert argv[-2:] == [SHA_A, "--"]  # the id is a revision and never a path
    assert result == [("Added", "Symbols/a.kicad_sym"), ("Changed", "Footprints/b.kicad_mod"), ("Removed", "old.txt"), ("Changed", "link")]


@pytest.mark.parametrize("text", ["HEAD", "abc", "--all", "-p", SHA_A.upper(), SHA_A + "g", ""])
def test_commit_file_changes_takes_only_a_full_commit_id_and_starts_nothing_else(text):
    runner, calls = _recorder()
    assert gitops.commit_file_changes(GitContext(Path("git"), runner), REPO, text) is None
    assert calls == []


def test_commit_file_changes_unreadable_is_none():
    runner, _ = _recorder(returncode=128)
    assert gitops.commit_file_changes(GitContext(Path("git"), runner), REPO, SHA_A) is None


# -- the time limit of a commit ends everything a script started (plan 22-28, 22-REVIEW WR-07) -------------------


@pytest.mark.slow
@requires_git
def test_a_commit_whose_script_never_ends_stops_at_the_limit_and_leaves_no_lock(tmp_path):
    repos = make_superproject(tmp_path / "git")
    custom = repos.custom
    rels = ["3DModels/new.step"]
    (custom / rels[0]).write_bytes(b"step\n")
    write_hook(repos, custom, "commit-msg", "#!/bin/sh\nsleep 40\necho late > late.txt\n")
    ctx = GitContext(Path(GIT))  # the app's own runner
    head = gitops.head_commit(ctx, custom)
    assert gitops.add_intent(ctx, custom, rels).returncode == 0

    began = time.monotonic()
    run = gitops.commit_paths(ctx, custom, "Add a part", rels, timeout=4)

    assert time.monotonic() - began < 15
    assert isinstance(run, Issue) and run.code == "git.timeout"
    assert gitops.head_commit(ctx, custom) == head and not (custom / "late.txt").exists()
    lock = git_path(repos, custom, "index.lock")
    assert not lock.exists() and not list(lock.parent.glob("next-index-*.lock"))
    git_path(repos, custom, "hooks/commit-msg").unlink()
    assert gitops.commit_paths(ctx, custom, "Add a part", rels).returncode == 0  # Custom is not blocked


@pytest.mark.slow
@requires_git
def test_only_a_lock_the_ended_step_made_is_removed(tmp_path):
    repos = make_superproject(tmp_path / "git")
    ctx = GitContext(Path(GIT))
    lock = git_path(repos, repos.custom, "index.lock")
    lock.write_bytes(b"")
    gitops.drop_own_locks(ctx, repos.custom, time.time() + 60)
    assert lock.exists()  # older than the step: another program's
    gitops.drop_own_locks(ctx, repos.custom, time.time() - 1)
    assert not lock.exists()


def test_the_calls_that_can_start_programs_of_the_user_have_the_limit_for_the_whole_tree(monkeypatch):
    started = []
    answer = subprocess.CompletedProcess([], 0, b"", b"")
    plain, whole = GitContext(Path("git")), GitContext(Path("git"), whole_tree=True)
    with monkeypatch.context() as patched:
        patched.setattr(gitops, "run_to_end", lambda argv, **kwargs: started.append(("tree", argv[6])) or answer)
        patched.setattr(gitops, "run_process", lambda argv, **kwargs: started.append(("one", argv[6])) or answer)
        for sub in ("commit", "switch", "add", "reset", "status"):
            gitops.run_git(plain, REPO, sub)
        gitops.run_git(whole, REPO, "status")
    assert started == [("tree", "commit"), ("tree", "switch"), ("tree", "add"), ("tree", "reset"), ("one", "status"), ("tree", "status")]
    runner, calls = _recorder()
    gitops.run_git(GitContext(Path("git"), runner, whole_tree=True), REPO, "commit")
    assert len(calls) == 1  # a stand-in of a test is used as it is
