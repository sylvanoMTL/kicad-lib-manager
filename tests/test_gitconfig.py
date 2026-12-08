"""The Git settings module (Phase 22-10, GIT-04): the exact subcommand list, the field checks, what a save writes and where.

The pure tests use a recording runner and start no process. The slow tests run real git on a scratch repository with
its account-wide and system settings pointed at scratch files (GIT_CONFIG_GLOBAL and GIT_CONFIG_SYSTEM through a runner
that adds them), so the machine's own Git settings are neither read nor written. The one test that lets Git find the
account file by itself first proves, with the same function the run-level guard uses, that every candidate lies in
the test's own home.
"""

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from customfixtures import git_settings_files
from gitfixtures import GIT, requires_git

from kicad_lib_manager import gitconfig, gitops, userdirs
from kicad_lib_manager.gitconfig import (
    CONFIG_SUBCOMMANDS, EMAIL_BAD, EMAIL_BLANK, NAME_BAD, NAME_BLANK, SOURCE_ACCOUNT, SOURCE_CUSTOM, SOURCE_NOT_SET,
    SOURCE_OUTSIDE, email_problem, name_problem, read_identity, run_config, write_identity,
)
from kicad_lib_manager.gitops import GitContext
from kicad_lib_manager.models import Issue

IDENTITY_VARS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")


@pytest.fixture(autouse=True)
def _no_identity_variables(monkeypatch):
    """A developer's own identity variables decide Git's answer, so every test starts without them."""
    for name in IDENTITY_VARS:
        monkeypatch.delenv(name, raising=False)


def recorder(returncode=0, stdout=b""):
    calls = []

    def runner(argv, **kwargs):
        calls.append((list(argv), kwargs.get("env")))
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr=b"")

    return runner, calls


# -- the exact subcommand list and the checks before a process starts (no process) -----------------------------------


def test_the_subcommand_list_is_exactly_config_remote_var():
    assert CONFIG_SUBCOMMANDS == {"config", "remote", "var"}


@pytest.mark.parametrize("subcommand", ["status", "commit", "push", "fetch", "add", "-c", ""])
def test_any_other_subcommand_raises_before_a_process_starts(subcommand):
    runner, calls = recorder()
    with pytest.raises(ValueError):
        run_config(GitContext(Path("git"), runner), Path("."), subcommand)
    assert calls == []


def test_no_subcommand_at_all_raises():
    runner, calls = recorder()
    with pytest.raises(ValueError):
        run_config(GitContext(Path("git"), runner), Path("."))
    assert calls == []


def test_gitops_still_keeps_config_and_remote_out_of_its_list():
    assert "config" not in gitops.ALLOWED_SUBCOMMANDS
    assert "remote" not in gitops.ALLOWED_SUBCOMMANDS


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("Alex Example", None),
        ("Zoë Müller & Co", None),  # every other character is kept as typed
        ("O'Brien, Jr.", None),
        ("", gitconfig.NAME_BLANK),
        ("   ", NAME_BLANK),
        ("Alex <Example>", NAME_BAD),
        ("Alex>", NAME_BAD),
        ("<", NAME_BAD),
        ("Alex\nExample", NAME_BAD),
        ("Alex\rExample", NAME_BAD),
        ("Alex\x00Example", NAME_BAD),
        ("Alex Example", NAME_BAD),
        ("x" * 150, None),
    ],
)
def test_name_problem(text, problem):
    assert name_problem(text) == problem


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("alex@example.com", None),
        ("a.b+c@sub.example.invalid", None),
        ("-a@example.com", None),
        ("", EMAIL_BLANK),
        ("  ", EMAIL_BLANK),
        ("alex", EMAIL_BAD),
        ("alex@", EMAIL_BAD),
        ("@example.com", EMAIL_BAD),
        ("a@b@example.com", EMAIL_BAD),
        ("alex @example.com", EMAIL_BAD),
        ("alex@exa mple.com", EMAIL_BAD),
        ("alex@example.com\n", EMAIL_BAD),
        ("al<ex@example.com", EMAIL_BAD),
        ("alex@example.com>", EMAIL_BAD),
        ("alex@example\x00.com", EMAIL_BAD),
    ],
)
def test_email_problem(text, problem):
    assert email_problem(text) == problem


@pytest.mark.parametrize(
    ("name", "email"),
    [("", "a@example.com"), ("Alex <A>", "a@example.com"), ("Alex", ""), ("Alex", "nope"), ("Alex\nB", "a@example.com")],
)
def test_a_bad_value_is_refused_before_any_process_starts(name, email):
    runner, calls = recorder()
    issue = write_identity(GitContext(Path("git"), runner), Path("."), name, email)
    assert isinstance(issue, Issue)
    assert calls == []


def test_the_name_and_email_are_their_own_argv_items_after_the_key():
    runner, calls = recorder()
    assert write_identity(GitContext(Path("git"), runner), Path("."), "-x --global", "-a@example.com") is None
    writes = [argv for argv, _env in calls if "--unset" not in argv and "--get" not in argv]
    assert [argv[argv.index("config"):] for argv in writes] == [
        ["config", "--local", "user.name", "-x --global"],
        ["config", "--local", "user.email", "-a@example.com"],
    ]
    # a Custom-only save never names the account settings, in an option or in the environment
    for argv, env in calls:
        assert "--global" not in argv[: argv.index("config") + 3]
        assert "GIT_CONFIG_GLOBAL" not in env


def test_everywhere_is_refused_in_a_rehearsal_before_any_process_starts(tmp_path, monkeypatch):
    monkeypatch.setattr(userdirs, "_scratch_root", tmp_path)
    runner, calls = recorder()
    issue = write_identity(GitContext(Path("git"), runner), Path("."), "Alex", "a@example.com", everywhere=True)
    assert isinstance(issue, Issue)
    assert "Not available in a rehearsal" in issue.text
    assert calls == []
    # also with a scratch account file named by the caller: the refusal does not depend on where the file is
    issue = write_identity(
        GitContext(Path("git"), runner), Path("."), "Alex", "a@example.com", everywhere=True, account_file=tmp_path / "a"
    )
    assert isinstance(issue, Issue)
    assert calls == []


def test_a_rehearsal_still_saves_for_custom_only(tmp_path, monkeypatch):
    monkeypatch.setattr(userdirs, "_scratch_root", tmp_path)
    runner, calls = recorder()
    assert write_identity(GitContext(Path("git"), runner), Path("."), "Alex", "a@example.com") is None
    assert calls


# -- real git ---------------------------------------------------------------------------------------------------------


class Scratch:
    """A scratch repository whose account-wide and system Git settings are scratch files."""

    def __init__(self, root: Path):
        self.root = root
        self.account = root / "account.cfg"
        self.system = root / "system.cfg"
        self.account.write_text("[user]\n\tuseConfigOnly = true\n", encoding="utf-8")  # no guessing from the account name
        self.system.write_text("", encoding="utf-8")
        self.repo = root / "Custom"
        self.ctx = GitContext(Path(GIT), self._run)
        done = subprocess.run(
            [GIT, "init", "-q", "-b", "main", str(self.repo)], env=self._env(), capture_output=True, timeout=60
        )
        assert done.returncode == 0, done.stderr

    def _env(self, env=None):
        env = dict(os.environ if env is None else env)
        env.setdefault("GIT_CONFIG_GLOBAL", str(self.account))
        env["GIT_CONFIG_SYSTEM"] = str(self.system)
        env.pop("GIT_CONFIG_NOSYSTEM", None)
        return env

    def _run(self, argv, **kwargs):
        kwargs["env"] = self._env(kwargs.get("env") or os.environ)
        return subprocess.run(argv, **kwargs)

    def git(self, *args, check=True):
        done = subprocess.run(
            [GIT, "-C", str(self.repo), *args], env=self._env(), capture_output=True, timeout=60
        )
        if check:
            assert done.returncode == 0, done.stderr
        return done.stdout.decode("utf-8", errors="replace").strip()


@pytest.fixture
def scratch(tmp_path):
    return Scratch(tmp_path)


@pytest.mark.slow
@requires_git
def test_an_identity_that_nothing_sets_reads_blank_and_not_set(scratch):
    found = read_identity(scratch.ctx, scratch.repo)
    assert found.name == "" and found.email == ""
    assert found.source == SOURCE_NOT_SET
    assert not gitops.identity_known(scratch.ctx, scratch.repo)


@pytest.mark.slow
@requires_git
def test_a_save_for_custom_writes_the_repositorys_own_settings_only(scratch):
    before = scratch.account.read_bytes()
    assert write_identity(scratch.ctx, scratch.repo, "Alex Example", "alex@example.com") is None
    assert scratch.git("config", "--local", "user.name") == "Alex Example"
    assert scratch.git("config", "--local", "user.email") == "alex@example.com"
    assert gitops.identity_known(scratch.ctx, scratch.repo)
    assert scratch.account.read_bytes() == before
    found = read_identity(scratch.ctx, scratch.repo)
    assert (found.name, found.email, found.source) == ("Alex Example", "alex@example.com", SOURCE_CUSTOM)
    assert (found.own_name, found.own_email) == ("Alex Example", "alex@example.com")
    assert (found.account_name, found.account_email) == ("", "")


@pytest.mark.slow
@requires_git
def test_a_save_for_custom_creates_no_account_settings_file(scratch, tmp_path):
    absent = tmp_path / "never-created.cfg"
    assert write_identity(scratch.ctx, scratch.repo, "Alex", "alex@example.com", account_file=absent) is None
    assert not absent.exists()


@pytest.mark.slow
@requires_git
def test_awkward_text_is_kept_as_typed(scratch):
    name = "Zoë Müller & \"Co\" -x"
    assert write_identity(scratch.ctx, scratch.repo, name, "-z@example.com") is None
    found = read_identity(scratch.ctx, scratch.repo)
    assert found.name == name
    assert found.email == "-z@example.com"


@pytest.mark.slow
@requires_git
def test_a_save_of_equal_values_changes_nothing(scratch):
    assert write_identity(scratch.ctx, scratch.repo, "Alex", "alex@example.com") is None
    config_file = scratch.repo / ".git" / "config"
    before = config_file.read_bytes()
    assert write_identity(scratch.ctx, scratch.repo, "Alex", "alex@example.com") is None
    assert config_file.read_bytes() == before


@pytest.mark.slow
@requires_git
def test_the_four_sources(scratch, monkeypatch):
    assert read_identity(scratch.ctx, scratch.repo).source == SOURCE_NOT_SET
    # the computer's settings (the system file)
    scratch.system.write_text("[user]\n\tname = System Sam\n\temail = sam@example.com\n", encoding="utf-8")
    found = read_identity(scratch.ctx, scratch.repo)
    assert (found.source, found.name, found.email) == (SOURCE_OUTSIDE, "System Sam", "sam@example.com")
    # the account's settings win over the computer's
    scratch.account.write_text("[user]\n\tname = Account Ann\n\temail = ann@example.com\n", encoding="utf-8")
    found = read_identity(scratch.ctx, scratch.repo)
    assert (found.source, found.name, found.account_name) == (SOURCE_ACCOUNT, "Account Ann", "Account Ann")
    # Custom's own settings win over both
    scratch.git("config", "--local", "user.name", "Own Olga")
    found = read_identity(scratch.ctx, scratch.repo)
    assert (found.source, found.name, found.email) == (SOURCE_CUSTOM, "Own Olga", "ann@example.com")
    # an identity variable of the session is outside this app and wins
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Variable Vic")
    found = read_identity(scratch.ctx, scratch.repo)
    assert (found.source, found.name) == (SOURCE_OUTSIDE, "Variable Vic")


@pytest.mark.slow
@requires_git
def test_a_different_account_identity_is_untouched_by_a_save_for_custom(scratch):
    scratch.account.write_text("[user]\n\tname = Account Ann\n\temail = ann@example.com\n", encoding="utf-8")
    before = scratch.account.read_bytes()
    assert write_identity(scratch.ctx, scratch.repo, "Own Olga", "olga@example.com", account_file=scratch.account) is None
    assert scratch.account.read_bytes() == before
    found = read_identity(scratch.ctx, scratch.repo)
    assert (found.name, found.account_name) == ("Own Olga", "Account Ann")


@pytest.mark.slow
@requires_git
def test_everywhere_writes_the_account_file_and_replaces_a_different_account_identity(scratch):
    scratch.account.write_text(
        "[user]\n\tname = Account Ann\n\temail = ann@example.com\n\tuseConfigOnly = true\n", encoding="utf-8"
    )
    scratch.git("config", "--local", "user.name", "Own Olga")
    issue = write_identity(scratch.ctx, scratch.repo, "New Nia", "nia@example.com", everywhere=True, account_file=scratch.account)
    assert issue is None
    text = scratch.account.read_text(encoding="utf-8")
    assert "New Nia" in text and "nia@example.com" in text and "Account Ann" not in text
    assert "useConfigOnly" in text  # the rest of the file stays
    # Custom's own name differed, so it no longer overrides what was just saved
    found = read_identity(scratch.ctx, scratch.repo, account_file=scratch.account)
    assert (found.name, found.email, found.source) == ("New Nia", "nia@example.com", SOURCE_ACCOUNT)
    assert found.own_name == ""


@pytest.mark.slow
@requires_git
def test_everywhere_keeps_a_custom_value_that_is_already_the_same(scratch):
    scratch.git("config", "--local", "user.name", "Same Sue")
    assert write_identity(scratch.ctx, scratch.repo, "Same Sue", "sue@example.com", everywhere=True, account_file=scratch.account) is None
    assert scratch.git("config", "--local", "user.name") == "Same Sue"


@pytest.mark.slow
@requires_git
def test_the_default_account_file_lies_in_the_tests_own_home(scratch, tmp_path_factory):
    # the same function the run-level guard uses: every file Git could pick for the account settings is in this test's home
    home = Path(os.environ["HOME"]).resolve()
    # (Git takes HOME first, so the profile-drive variables of the machine are not in play; the run-level guard lists them too)
    names = ("HOME", "USERPROFILE", "XDG_CONFIG_HOME")
    candidates = git_settings_files({name: os.environ.get(name) for name in names}, sys.platform)
    assert candidates
    for path in candidates:
        assert home in Path(path).resolve().parents, f"{path} is outside the test's home"
        assert not Path(path).exists()
    # Git finds the account file by itself (no GIT_CONFIG_GLOBAL): the write lands in that home
    plain = GitContext(Path(GIT), None)
    assert write_identity(plain, scratch.repo, "Home Hal", "hal@example.com", everywhere=True) is None
    written = [Path(path) for path in candidates if Path(path).exists()]
    assert len(written) == 1
    assert "Home Hal" in written[0].read_text(encoding="utf-8")


@pytest.mark.slow
@requires_git
def test_a_settings_file_that_cannot_be_written_gives_a_reason_and_changes_nothing(scratch):
    config_file = scratch.repo / ".git" / "config"
    before = config_file.read_bytes()
    lock = scratch.repo / ".git" / "config.lock"
    lock.write_text("held by another program", encoding="utf-8")
    try:
        issue = write_identity(scratch.ctx, scratch.repo, "Alex", "alex@example.com")
    finally:
        lock.unlink()
    assert isinstance(issue, Issue)
    assert issue.text and len(issue.text) <= 200 and "\n" not in issue.text
    assert config_file.read_bytes() == before


@pytest.mark.slow
@requires_git
def test_a_failure_of_the_second_setting_puts_the_first_back(scratch):
    scratch.git("config", "--local", "user.name", "Old Owen")
    real = scratch.ctx.runner

    def runner(argv, **kwargs):
        if "user.email" in argv and "--get" not in argv and "--unset" not in argv:
            return SimpleNamespace(returncode=255, stdout=b"", stderr=b"error: could not lock config file\n")
        return real(argv, **kwargs)

    issue = write_identity(GitContext(Path(GIT), runner), scratch.repo, "New Nia", "nia@example.com")
    assert isinstance(issue, Issue)
    assert "could not lock config file" in issue.text
    assert scratch.git("config", "--local", "user.name") == "Old Owen"
    assert scratch.git("config", "--local", "user.email", check=False) == ""


@pytest.mark.slow
@requires_git
def test_a_signed_commit_follows_the_save(scratch):
    (scratch.repo / "a.txt").write_text("a", encoding="utf-8")
    scratch.git("add", "a.txt")
    refused = subprocess.run(
        [GIT, "-C", str(scratch.repo), "commit", "-m", "x"], env=scratch._env(), capture_output=True, timeout=60
    )
    assert refused.returncode != 0  # Git cannot sign it yet
    assert write_identity(scratch.ctx, scratch.repo, "Alex Example", "alex@example.com") is None
    scratch.git("-c", "commit.gpgsign=false", "commit", "-m", "x")
    assert scratch.git("log", "-1", "--format=%an <%ae>") == "Alex Example <alex@example.com>"


def test_a_timeout_and_an_os_error_come_back_as_issues_not_exceptions():
    import subprocess

    def slow(argv, **kwargs):
        raise subprocess.TimeoutExpired(argv, 1)

    def broken(argv, **kwargs):
        raise OSError(2, "No such file")

    timed_out = run_config(GitContext(Path("git"), slow), Path("."), "config", "--get", "user.name")
    assert isinstance(timed_out, Issue) and timed_out.code == "git.timeout"
    missing = run_config(GitContext(Path("git"), broken), Path("."), "config", "--get", "user.name")
    assert isinstance(missing, Issue) and missing.code == "git.not_run"
    assert isinstance(write_identity(GitContext(Path("git"), slow), Path("."), "Alex", "a@example.com"), Issue)


# -- the remote of Custom (plan 22-13, GIT-03) ------------------------------------------------------------------------
# Every address is a made-up one on example.com; a planted secret is an obvious sample.

PLANTED = "sample-word-1234"
GOOD = "https://example.com/owner/repository"


def test_a_bad_address_is_refused_before_any_process_starts():
    runner, calls = recorder()
    ctx = GitContext(Path("git"), runner)
    for text in ("git@example.com:o/r.git", "ssh://example.com/o/r", "/some/folder", "-x", "", "https://example.com/o/r x",
                 f"https://user:{PLANTED}@example.com/o/r"):
        issue = gitconfig.set_remote(ctx, Path("."), text)
        assert isinstance(issue, Issue) and issue.code == gitconfig.REMOTE_INVALID, text
        assert PLANTED not in issue.text
    assert calls == []


def test_a_new_remote_is_added_with_the_address_after_the_option_end():
    seen = []
    stored = []  # what the fake settings hold for remote.origin.url

    def runner(argv, **kwargs):
        args = [str(item) for item in argv]
        args = args[args.index("-C") + 2:]
        seen.append(args)
        if args[:2] == ["remote", "add"]:
            stored.append(args[-1])
        if "--get-all" in args and args[-1] == "remote.origin.url":
            lines = "".join(url + "\n" for url in stored)
            return SimpleNamespace(returncode=0 if stored else 1, stdout=lines.encode(), stderr=b"")
        if "--get-all" in args:
            return SimpleNamespace(returncode=1, stdout=b"", stderr=b"")
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    assert gitconfig.set_remote(GitContext(Path("git"), runner), Path("."), "  https://Example.com/owner/repository/ ") is None
    assert ["remote", "add", "--", "origin", "https://example.com/owner/repository"] in seen
    assert ["config", "--local", "--unset-all", "remote.origin.pushurl"] in seen


def test_the_subcommands_of_the_remote_are_all_in_the_list():
    assert {"remote", "config"} <= CONFIG_SUBCOMMANDS


def test_the_text_of_a_remote_hides_a_secret():
    remote = gitconfig.Remote(f"https://user:{PLANTED}@example.com/o/r", f"https://other:{PLANTED}@example.com/o/r")
    assert PLANTED not in repr(remote) and PLANTED not in str(remote)
    assert "example.com/o/r" in repr(remote)


def test_a_reason_that_names_an_address_never_carries_its_secret():
    run = gitconfig.GitRun(1, "", f"fatal: unable to access 'https://user:{PLANTED}@example.com/o/r.git/'\n", b"")
    assert PLANTED not in gitconfig._reason(run)


def test_the_sign_in_helper_is_read_from_the_settings():
    runner, calls = recorder(stdout=b"manager\n")
    assert gitconfig.sign_in_helper(GitContext(Path("git"), runner), Path("."), GOOD) is True
    # changed in 22-28 (WR-11): Git is asked for this address, so a helper set for its host only is found
    assert calls[0][0][calls[0][0].index("config"):] == ["config", "--get-urlmatch", "credential.helper", GOOD]
    for returncode, stdout in ((1, b""), (0, b"\n"), (128, b"manager\n")):
        runner, _calls = recorder(returncode=returncode, stdout=stdout)
        assert gitconfig.sign_in_helper(GitContext(Path("git"), runner), Path("."), GOOD) is False


class Recording:
    """A GitContext over a scratch repository that remembers every Git command it started."""

    def __init__(self, scratch):
        self.subcommands: list[str] = []
        real = scratch.ctx.runner

        def runner(argv, **kwargs):
            flat = [str(item) for item in argv]
            self.subcommands.append(flat[flat.index("-C") + 2])
            return real(argv, **kwargs)

        self.ctx = GitContext(Path(GIT), runner)


@pytest.mark.slow
@requires_git
def test_the_remote_is_added_changed_and_removed_without_a_network_process(scratch):
    seen = Recording(scratch)
    assert gitconfig.read_remote(seen.ctx, scratch.repo) is None
    assert gitconfig.set_remote(seen.ctx, scratch.repo, "https://Example.com/owner/repository.git/") is None
    found = gitconfig.read_remote(seen.ctx, scratch.repo)
    assert (found.url, found.push_url, found.more_urls) == ("https://example.com/owner/repository.git", "", False)
    assert scratch.git("remote") == "origin"
    assert gitconfig.set_remote(seen.ctx, scratch.repo, "https://example.com/other/place") is None  # a change
    assert gitconfig.read_remote(seen.ctx, scratch.repo).url == "https://example.com/other/place"
    assert scratch.git("remote") == "origin"  # still the one remote
    assert gitconfig.remove_remote(seen.ctx, scratch.repo) is None
    assert gitconfig.read_remote(seen.ctx, scratch.repo) is None
    assert scratch.git("remote") == ""
    assert gitconfig.remove_remote(seen.ctx, scratch.repo) is None  # none set: already what was asked
    # only the local settings were read and written: no fetch, push, pull, ls-remote or clone ever started
    # (symbolic-ref, since 22-28: another address drops the notes of the old repository, unless Custom is on no branch)
    assert set(seen.subcommands) <= {"config", "remote", "symbolic-ref"}


@pytest.mark.slow
@requires_git
def test_a_second_sending_address_goes_with_a_save(scratch):
    scratch.git("remote", "add", "origin", GOOD)
    scratch.git("config", "--local", "remote.origin.pushurl", "https://example.com/elsewhere/place")
    found = gitconfig.read_remote(scratch.ctx, scratch.repo)
    assert found.push_url == "https://example.com/elsewhere/place"
    assert gitconfig.set_remote(scratch.ctx, scratch.repo, GOOD) is None
    after = gitconfig.read_remote(scratch.ctx, scratch.repo)
    assert (after.url, after.push_url) == (GOOD, "")
    assert scratch.git("config", "--local", "--get-all", "remote.origin.pushurl", check=False) == ""


@pytest.mark.slow
@requires_git
def test_several_reading_addresses_become_the_one_saved(scratch):
    scratch.git("remote", "add", "origin", "https://example.com/a/one")
    scratch.git("config", "--local", "--add", "remote.origin.url", "https://example.com/a/two")
    assert gitconfig.read_remote(scratch.ctx, scratch.repo).more_urls
    assert gitconfig.set_remote(scratch.ctx, scratch.repo, GOOD) is None
    found = gitconfig.read_remote(scratch.ctx, scratch.repo)
    assert (found.url, found.more_urls) == (GOOD, False)


@pytest.mark.slow
@requires_git
def test_a_stored_address_with_a_user_part_is_read_as_stored_and_replaced_by_a_save(scratch):
    scratch.git("remote", "add", "origin", f"https://user:{PLANTED}@example.com/o/r")
    found = gitconfig.read_remote(scratch.ctx, scratch.repo)
    assert PLANTED in found.url  # read as stored: only the shown text hides it
    assert PLANTED not in repr(found)
    assert gitconfig.set_remote(scratch.ctx, scratch.repo, "https://example.com/o/r") is None
    assert PLANTED not in (scratch.repo / ".git" / "config").read_text(encoding="utf-8")


@pytest.mark.slow
@requires_git
def test_an_address_that_looks_like_an_option_is_refused_and_nothing_is_written(scratch):
    before = (scratch.repo / ".git" / "config").read_bytes()
    for text in ("--upload-pack=calc", "-oProxyCommand=calc", "ext::sh -c calc", "file:///tmp/r"):
        assert isinstance(gitconfig.set_remote(scratch.ctx, scratch.repo, text), Issue)
    assert (scratch.repo / ".git" / "config").read_bytes() == before


@pytest.mark.slow
@requires_git
def test_a_settings_file_that_cannot_be_written_keeps_the_remote_as_it_was(scratch):
    scratch.git("remote", "add", "origin", GOOD)
    lock = scratch.repo / ".git" / "config.lock"
    lock.write_text("held by another program", encoding="utf-8")
    try:
        issue = gitconfig.set_remote(scratch.ctx, scratch.repo, "https://example.com/other/place")
        removed = gitconfig.remove_remote(scratch.ctx, scratch.repo)
    finally:
        lock.unlink()
    assert isinstance(issue, Issue) and isinstance(removed, Issue)
    assert gitconfig.read_remote(scratch.ctx, scratch.repo).url == GOOD


@pytest.mark.slow
@requires_git
def test_the_sign_in_helper_follows_the_computers_settings(scratch):
    assert gitconfig.sign_in_helper(scratch.ctx, scratch.repo, GOOD) is False
    scratch.system.write_text("[credential]\n\thelper = manager\n", encoding="utf-8")
    assert gitconfig.sign_in_helper(scratch.ctx, scratch.repo, GOOD) is True


@pytest.mark.slow
@requires_git
@pytest.mark.parametrize(("lines", "found"), [
    ('[credential "https://example.com"]\n\thelper = \n\thelper = !gh auth git-credential\n', True),  # as the GitHub tool writes it
    ('[credential "https://*.com"]\n\thelper = manager\n', True),
    ('[credential "https://other.example"]\n\thelper = manager\n', False),
    ('[credential]\n\thelper = manager\n[credential "https://example.com"]\n\thelper = \n', False),  # switched off for this host
])
def test_a_sign_in_helper_set_for_the_host_only_is_found(scratch, lines, found):
    scratch.system.write_text(lines, encoding="utf-8")
    assert gitconfig.sign_in_helper(scratch.ctx, scratch.repo, GOOD) is found
