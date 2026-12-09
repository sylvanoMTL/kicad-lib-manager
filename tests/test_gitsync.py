"""The network side of Git for Custom's own remote (Phase 22-14, D-06, D-08): the policy, the refusals and the sentences.

No test here starts a process or reaches a network: the local reads go through a fake runner and the network calls through
a fake starter, and every refusal proves the starter was never called. The real behaviour of the policy on local bare
repositories is proven in tests/test_gitsync_git.py (slow).
"""

import hashlib
import os
import stat
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from syncfixtures import (
    OTHER_SHA, SECRET_WORD, SHA, URL, USER_ONLY_URL, USER_PASSWORD_URL, Local, Recorder, heads, out, sync_git,
)

from kicad_lib_manager import gitsync, gittexts
from kicad_lib_manager.collection import OWN_DIR
from kicad_lib_manager.gitsync import (
    SYNC_SUBCOMMANDS, SyncRun, check_address_online, check_remote, classify, preflight, push,
)
from kicad_lib_manager.models import Severity

ROOT = Path("collection-under-test")
HOST = "github.com"


def remote_says(*answers):
    """A (git, starter, local) triple whose network calls answer in turn; the local reads give a healthy Custom."""
    starter = Recorder(*answers)
    local = Local()
    return sync_git(starter, local), starter, local


def check(*answers, stop=None, on_step=None):
    git, starter, local = remote_says(*answers)
    return check_remote(ROOT, git=git, stop=stop, on_step=on_step), starter, local


# -- the policy: argv and environment ---------------------------------------------------------------------------------


def test_the_argv_holds_the_policy_and_nothing_about_a_sign_in_helper():
    argv = gitsync._argv(sync_git(), "ls-remote", ["--heads", "--", "origin"], ROOT)
    items = [argv[i + 1] for i, word in enumerate(argv) if word == "-c"]
    assert items == [
        "protocol.allow=never", "protocol.https.allow=always", "core.askPass=", "core.fsmonitor=false",
        "submodule.recurse=false", "http.lowSpeedLimit=1000", "http.lowSpeedTime=120", "core.quotepath=false",
    ]
    assert not [item for item in items if item.startswith("credential.")]
    assert argv[:2] == ["git-under-test", "--literal-pathspecs"]
    assert argv[argv.index("-C") + 1] == str(ROOT)
    assert argv[-4:] == ["ls-remote", "--heads", "--", "origin"]


def test_only_the_test_permission_lets_the_file_transport_through():
    plain = gitsync._argv(sync_git(), "fetch", [], ROOT)
    allowed = gitsync._argv(sync_git(allow_file=True), "fetch", [], ROOT)
    assert "protocol.file.allow=always" not in plain
    assert "protocol.file.allow=always" in allowed
    assert [item for item in allowed if item.startswith("protocol.") and item != "protocol.file.allow=always"] == [
        "protocol.allow=never", "protocol.https.allow=always",
    ]


def test_the_environment_keeps_the_users_own_settings_and_sets_the_fixed_values():
    source = {
        "PATH": "p", "SYSTEMROOT": "s",
        "GCM_INTERACTIVE": "Never", "GCM_CREDENTIAL_STORE": "wincredman",  # the user's own helper settings stay
        "GIT_AUTHOR_NAME": "A", "GIT_AUTHOR_EMAIL": "a@example.invalid",  # built below without a literal address
        "GIT_CONFIG_GLOBAL": "x", "GIT_CONFIG_NOSYSTEM": "1", "GIT_DIR": "d", "GIT_TRACE": "1", "GIT_CURL_VERBOSE": "1",
        "GCM_TRACE": "1", "GCM_TRACE_SECRETS": "1", "GCM_TRACE_MSAUTH": "1",
        "GIT_ASKPASS": "ask.exe", "GIT_TERMINAL_PROMPT": "1",
    }
    env = gitsync._env(source)
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_ASKPASS"] == ""
    assert env["GIT_OPTIONAL_LOCKS"] == "0"
    assert env["GIT_LFS_SKIP_SMUDGE"] == "1"
    assert env["LC_ALL"] == "C"
    assert env["GCM_INTERACTIVE"] == "Never" and env["GCM_CREDENTIAL_STORE"] == "wincredman"
    assert env["GIT_AUTHOR_NAME"] == "A"
    for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "GIT_DIR", "GIT_TRACE", "GIT_CURL_VERBOSE", "GCM_TRACE",
                 "GCM_TRACE_SECRETS", "GCM_TRACE_MSAUTH"):
        assert name not in env, name


def test_what_the_policy_never_sets_is_missing_from_the_argv_and_the_environment():
    env = gitsync._env({"PATH": "p"})
    argv = gitsync._argv(sync_git(), "fetch", [], ROOT)
    absent = [name for kind, name, _value, _why in gitsync.POLICY if kind == "absent"]
    assert {"credential.helper", "GCM_INTERACTIVE", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM"} <= set(absent)
    for name in absent:
        assert name not in env
        assert not [word for word in argv if word.startswith(name)]


def test_the_subcommand_list_is_exact_and_anything_else_raises_before_a_start():
    assert SYNC_SUBCOMMANDS == {"ls-remote", "fetch", "push"}  # Push joined in plan 22-15; Pull comes with 22-16
    starter = Recorder()
    for sub in ("pull", "clone", "merge", "status", "config", "remote", "reset", "send-pack", ""):
        with pytest.raises(ValueError):
            gitsync._exec(sync_git(starter), sub, [], repo=ROOT, stop=None)
    assert starter.calls == []


def test_the_timeouts_are_the_long_ones_a_sign_in_needs():
    git, starter, _local = remote_says(out(0, heads()))
    check_remote(ROOT, git=git)
    assert {call["timeout"] for call in starter.calls} == {600.0}
    assert all(call["capture"] for call in starter.calls)
    assert all(call["env"]["GIT_TERMINAL_PROMPT"] == "0" for call in starter.calls)


# -- the failure table (research A3), one canned text per row --------------------------------------------------------

CANNED = [
    (["fatal: unable to access 'https://no-such-host.invalid/x.git/': Could not resolve host: no-such-host.invalid"],
     "", gittexts.NOT_REACHABLE),
    (["fatal: unable to access 'https://127.0.0.1:1/x.git/': Failed to connect to 127.0.0.1:1 after 0 ms: Could not connect to server"],
     "", gittexts.NOT_REACHABLE),
    (["fatal: unable to access 'https://h/x.git/': Connection timed out after 5000 milliseconds"], "", gittexts.NOT_REACHABLE),
    (["fatal: unable to access 'https://h/x.git/': SSL certificate problem: unable to get local issuer certificate"], "",
     gittexts.NOT_REACHABLE),
    (["error: RPC failed; curl 28 Operation too slow. Less than 1000 bytes/sec transferred the last 120 seconds"], "",
     gittexts.STALLED),
    (["fatal: could not read Username for 'https://github.com': terminal prompts disabled"], "", gittexts.SIGN_IN),
    (["fatal: Authentication failed for 'https://github.com/o/r.git/'"], "", gittexts.SIGN_IN),
    (["fatal: unable to access 'https://github.com/o/r.git/': The requested URL returned error: 403"], "", gittexts.SIGN_IN),
    (["fatal: repository 'https://github.com/o/r.git/' not found"], "", gittexts.NOT_FOUND),
    (["remote: Repository not found.", "fatal: repository 'https://github.com/o/r.git/' not found"], "", gittexts.NOT_FOUND),
    ([], "!\trefs/heads/main:refs/heads/main\t[rejected] (fetch first)\n", gittexts.REJECTED_NEWS),
    ([], "!\trefs/heads/main:refs/heads/main\t[rejected] (non-fast-forward)\n", gittexts.REJECTED_NEWS),
    (["remote: error: GH007: Your push would publish a private email address."],
     "!\trefs/heads/main:refs/heads/main\t[remote rejected] (push declined due to email privacy restrictions)\n",
     gittexts.PRIVATE_EMAIL),
    (["remote: error: GH006: Protected branch update failed for refs/heads/main."],
     "!\trefs/heads/main:refs/heads/main\t[remote rejected] (protected branch hook declined)\n", gittexts.PROTECTED_BRANCH),
    (["remote: error: File big.bin is 120.00 MB; this exceeds GitHub's file size limit of 100.00 MB"],
     "!\trefs/heads/main:refs/heads/main\t[remote rejected] (pre-receive hook declined)\n", gittexts.TOO_LARGE),
    (["remote: something else"], "!\trefs/heads/main:refs/heads/main\t[remote rejected] (hook declined)\n",
     gittexts.REJECTED_OTHER),
    (["fatal: transport 'ssh' not allowed"], "", gittexts.UNSUPPORTED),
    (["fatal: transport 'file' not allowed"], "", gittexts.UNSUPPORTED),
    (["fatal: Unable to create '/x/.git/index.lock': File exists."], "", gittexts.IN_USE),
    (["fatal: something nobody expected"], "", gittexts.OTHER_FAILURE),
    ([], "", gittexts.OTHER_FAILURE),
]


@pytest.mark.parametrize(("lines", "stdout", "key"), CANNED)
def test_classify_reads_every_row_of_the_table(lines, stdout, key):
    assert classify(SyncRun(1, stdout, tuple(lines))) == key


def test_the_first_matching_row_wins():
    run = SyncRun(1, "", ("fatal: Could not resolve host: h", "fatal: Authentication failed for 'https://h/'"))
    assert classify(run) == gittexts.NOT_REACHABLE


@pytest.mark.parametrize("key", [gittexts.NOT_REACHABLE, gittexts.SIGN_IN, gittexts.NOT_FOUND, gittexts.TIMED_OUT,
                                 gittexts.OTHER_FAILURE])
def test_every_failure_has_a_sentence_in_every_step_that_names_the_host_and_a_next_step(key):
    for step in (gittexts.STEP_CHECK, gittexts.STEP_PUSH, gittexts.STEP_PULL, gittexts.STEP_ADDRESS):
        text = gittexts.network_failure(key, step, HOST)
        assert HOST in text
        if not (key == gittexts.SIGN_IN and step == gittexts.STEP_ADDRESS):  # the sign-in row is a warning, not an error
            assert any(
                phrase in text for phrase in ("try again", "again", "Check", "Use Git >", "Open Git >", "Close", "Press")
            ), text
        if step == gittexts.STEP_PUSH:
            assert "Nothing was sent." in text or "nothing was sent" in text.lower()
        if step == gittexts.STEP_PULL:
            assert "Nothing was changed." in text


def test_the_contract_sentences_of_check_remote_word_for_word():
    assert gittexts.network_failure(gittexts.NOT_REACHABLE, gittexts.STEP_CHECK, HOST) == (
        f"Could not reach {HOST}. Check your internet connection and the address in Git > Remote..., then try again."
    )
    assert gittexts.network_failure(gittexts.SIGN_IN, gittexts.STEP_CHECK, HOST) == (
        f"{HOST} did not accept your sign-in, so nothing was checked. Try again and sign in when the browser opens."
    )
    assert gittexts.network_failure(gittexts.NOT_FOUND, gittexts.STEP_CHECK, HOST) == (
        f"{HOST} says this repository does not exist, or you may not use it. Open Git > Remote... and check the address."
    )
    assert gittexts.not_made_from_custom(HOST) == (
        f"{HOST} already holds different work: that repository was not made from Custom (for example, it was created with "
        "a README). Nothing was sent or changed. Create a new empty repository (no README, no .gitignore, no licence), then "
        "use Git > Remote... to link Custom to it."
    )


# -- the refusals before any network process (UI-SPEC section 4b) ---------------------------------------------------


def refused(mutate, *, git_kwargs=None):
    """Prepare a healthy Custom, let `mutate(local)` break one thing and return (outcome, starter)."""
    starter = Recorder(out(0, heads()))
    local = Local()
    mutate(local)
    outcome = check_remote(ROOT, git=sync_git(starter, local, **(git_kwargs or {})))
    assert starter.calls == [], "a refusal must start no network process"
    return outcome, starter


REMOTE_KEY = "config --local --get-all remote.origin.url"
PUSH_KEY = "config --local --get-all remote.origin.pushurl"

REFUSALS = [
    ("not_https_ssh", lambda local: local.set(REMOTE_KEY, 0, "ssh://git" + "@" + "github.com/o/r.git\n"), gitsync.NOT_HTTPS),
    ("not_https_scp", lambda local: local.set(REMOTE_KEY, 0, "git" + "@" + "github.com:o/r.git\n"), gitsync.NOT_HTTPS),
    ("not_https_folder", lambda local: local.set(REMOTE_KEY, 0, "C:/some/folder/r.git\n"), gitsync.NOT_HTTPS),
    ("not_https_ext", lambda local: local.set(REMOTE_KEY, 0, "ext::sh -c touch% /tmp/x\n"), gitsync.NOT_HTTPS),
    ("password", lambda local: local.set(REMOTE_KEY, 0, USER_PASSWORD_URL + "\n"), gitsync.HAS_SECRET),
    ("user_only", lambda local: local.set(REMOTE_KEY, 0, USER_ONLY_URL + "\n"), gitsync.HAS_SECRET),
    ("access_key", lambda local: local.set(REMOTE_KEY, 0, "https://github.com/ghp_" + "a" * 30 + "/r\n"), gitsync.HAS_SECRET),
    ("second_address", lambda local: local.set(PUSH_KEY, 0, "https://github.com/o/other.git\n"), gitsync.TWO_ADDRESSES),
    ("two_reading_addresses", lambda local: local.set(REMOTE_KEY, 0, URL + "\nhttps://github.com/o/two.git\n"),
     gitsync.TWO_ADDRESSES),
    ("detached", lambda local: local.set("symbolic-ref -q --short HEAD", 1), gitsync.NOT_ON_A_BRANCH),
    ("unfinished_step", lambda local: local.set("rev-parse --git-path MERGE_HEAD", 0, str(Path(__file__).resolve())), gitsync.UNFINISHED),
    ("no_sign_in_helper", lambda local: local.set(f"config --get-urlmatch credential.helper {URL}", 1), gitsync.NO_HELPER),
    ("no_commit_yet", lambda local: local.set("rev-parse -q --verify HEAD", 1), gitsync.NO_COMMITS),
    ("no_remote", lambda local: local.set(REMOTE_KEY, 1), gitsync.NO_REMOTE),
    ("unreadable_settings", lambda local: local.set(REMOTE_KEY, 128, ""), gitsync.REMOTE_UNREADABLE),
]


@pytest.mark.parametrize(("name", "mutate", "kind"), REFUSALS, ids=[row[0] for row in REFUSALS])
def test_a_refusal_starts_no_network_process_and_says_one_plain_sentence(name, mutate, kind):
    outcome, _starter = refused(mutate)
    assert outcome.kind == kind
    assert outcome.level == Severity.ERROR and not outcome.ok
    assert "Git >" in outcome.text or "try again" in outcome.text or "Commit your parts" in outcome.text
    assert SECRET_WORD not in repr(outcome)


def test_each_refusal_is_the_exact_sentence_of_section_4b():
    assert gittexts.REMOTE_NOT_HTTPS == (
        "The remote of Custom is not an https web address, so this app cannot use it. "
        "Open Git > Remote... and save the https address of the repository."
    )
    assert gittexts.REMOTE_HAS_SECRET == (
        "Remove the user name and password from the address. Git asks you to sign in when you push, so paste only the web "
        "address of the repository. Open Git > Remote... and save the address again, then try again."
    )
    assert gittexts.REMOTE_TWO_ADDRESSES == (
        "Custom sends to a different address than it reads from. Save the address again in Git > Remote..., then try again."
    )
    assert gittexts.NOT_ON_A_BRANCH_SYNC == (
        "Custom is not on a branch, and Git can only push or pull a branch. "
        "Switch Custom to main (Git > Commit Changes... offers it), then try again."
    )
    assert gittexts.no_sign_in_helper(HOST) == (
        f"Git on this computer has no sign-in helper, so it cannot sign in to {HOST}. "
        "Reinstall Git for Windows and keep the sign-in helper option ticked, then try again."
    )
    for name, mutate, kind in REFUSALS:
        if name in ("not_https_ssh", "password", "second_address", "detached", "no_sign_in_helper"):
            outcome, _ = refused(mutate)
            expected = {
                gitsync.NOT_HTTPS: gittexts.REMOTE_NOT_HTTPS,
                gitsync.HAS_SECRET: gittexts.REMOTE_HAS_SECRET,
                gitsync.TWO_ADDRESSES: gittexts.REMOTE_TWO_ADDRESSES,
                gitsync.NOT_ON_A_BRANCH: gittexts.NOT_ON_A_BRANCH_SYNC,
                gitsync.NO_HELPER: gittexts.no_sign_in_helper(HOST),
            }[kind]
            assert outcome.text == expected


def test_a_stored_secret_is_in_no_text_step_line_output_log_line_or_argument():
    for url in (USER_PASSWORD_URL, USER_ONLY_URL):
        steps: list[str] = []
        starter = Recorder(out(0, heads()))
        local = Local()
        local.set(REMOTE_KEY, 0, url + "\n")
        outcome = check_remote(ROOT, git=sync_git(starter, local), on_step=steps.append)
        assert starter.calls == [] and steps == []
        assert SECRET_WORD not in outcome.text and SECRET_WORD not in repr(outcome)
        assert not any(SECRET_WORD in call for call in local.calls if "remote.origin.url" not in call)


def test_the_test_permission_skips_only_the_https_and_the_sign_in_helper_checks():
    # a local address and no sign-in helper: allowed only with the test permission
    def local_address(local):
        local.set(REMOTE_KEY, 0, "C:/some/folder/r.git\n")
        local.set(f"config --get-urlmatch credential.helper {URL}", 1)

    starter = Recorder(out(0, ""))
    local = Local()
    local_address(local)
    outcome = check_remote(ROOT, git=sync_git(starter, local, allow_file=True))
    assert starter.calls and outcome.kind == gitsync.EMPTY
    # the permission never skips the secret check, the second address or the branch check
    for mutate, kind in (
        (lambda local: local.set(REMOTE_KEY, 0, USER_PASSWORD_URL + "\n"), gitsync.HAS_SECRET),
        (lambda local: local.set(PUSH_KEY, 0, "C:/other.git\n"), gitsync.TWO_ADDRESSES),
        (lambda local: local.set("symbolic-ref -q --short HEAD", 1), gitsync.NOT_ON_A_BRANCH),
    ):
        outcome, _ = refused(mutate, git_kwargs={"allow_file": True})
        assert outcome.kind == kind


def test_no_code_of_the_app_sets_the_test_permission():
    package = Path(gitsync.__file__).parent
    for path in package.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "SyncGit(" not in text or path.name == "gitsync.py", path  # nobody else builds one
        if path.name == "gitsync.py":
            assert "allow_file=True" not in text and "allow_file = True" not in text


# -- Check Remote with a fake remote ---------------------------------------------------------------------------------


def test_news_on_both_sides_names_how_many_commits_wait_on_each():
    outcome, starter, _ = check(out(0, heads()))
    assert outcome.kind == gitsync.NEWS and outcome.ok and outcome.level == Severity.INFO
    assert outcome.text == "github.com: you have 2 commits to push and 1 commit to pull."
    assert (outcome.ahead, outcome.behind, outcome.tip, outcome.branch, outcome.host) == (2, 1, SHA, "main", HOST)
    assert [call["argv"][call["argv"].index("-C") + 3] for call in starter.calls] == ["--heads"]  # one call: the tip was known


def test_a_part_that_is_zero_is_left_out_of_the_news():
    git, _starter, local = remote_says(out(0, heads()))
    local.set(f"rev-list --left-right --count HEAD...{SHA} --", 0, "2\t0\n")
    assert check_remote(ROOT, git=git).text == "github.com: you have 2 commits to push."
    local.set(f"rev-list --left-right --count HEAD...{SHA} --", 0, "0\t1\n")
    assert check_remote(ROOT, git=git).text == "github.com has 1 commit to pull."


def test_up_to_date_says_so():
    git, _starter, local = remote_says(out(0, heads()))
    local.set(f"rev-list --left-right --count HEAD...{SHA} --", 0, "0\t0\n")
    outcome = check_remote(ROOT, git=git)
    assert outcome.kind == gitsync.UP_TO_DATE and outcome.text == "github.com: Custom is up to date."
    assert (outcome.ahead, outcome.behind) == (0, 0)


def test_an_empty_remote_and_a_remote_without_this_branch_say_what_is_there():
    outcome, _, _ = check(out(0, ""))
    assert outcome.kind == gitsync.EMPTY
    assert outcome.text == "github.com is empty: you have 3 commits to push."
    assert (outcome.ahead, outcome.behind, outcome.tip) == (3, 0, "")
    outcome, _, _ = check(out(0, heads(OTHER_SHA, "other")))
    assert outcome.kind == gitsync.NO_BRANCH
    assert outcome.text == "github.com has no branch main yet: you have 3 commits to push."


def test_a_remote_newest_commit_not_known_here_is_fetched_into_its_tracking_branch_only():
    git, starter, local = remote_says(out(0, heads()), out(0, ""))
    answers = [(1, ""), (0, SHA + "\n")]  # not known before the fetch, known after it
    key = f"rev-parse -q --verify {SHA}^{{commit}}"
    original = local.__call__

    def runner(argv, **kwargs):
        if " ".join(argv[argv.index("-C") + 2:]) == key:
            local.set(key, *answers.pop(0))
        return original(argv, **kwargs)

    git = sync_git(starter, runner)
    outcome = check_remote(ROOT, git=git)
    assert outcome.kind == gitsync.NEWS
    fetch = starter.calls[1]["argv"]
    tail = fetch[fetch.index("fetch"):]
    assert tail == ["fetch", "--no-tags", "--no-recurse-submodules", "--progress", "--", "origin",
                    "+refs/heads/main:refs/remotes/origin/main"]


def test_a_remote_without_common_history_is_refused_and_nothing_is_joined():
    git, _starter, local = remote_says(out(0, heads()))
    local.set(f"merge-base HEAD {SHA}", 1, "")
    outcome = check_remote(ROOT, git=git)
    assert outcome.kind == gitsync.UNRELATED and outcome.level == Severity.ERROR
    assert outcome.text == gittexts.not_made_from_custom(HOST)
    assert not outcome.ok


@pytest.mark.parametrize(
    ("answer", "key"),
    [
        (out(128, "", ["fatal: unable to access 'https://github.com/o/r.git/': Could not resolve host: github.com"]),
         gittexts.NOT_REACHABLE),
        (out(128, "", ["fatal: could not read Username for 'https://github.com': terminal prompts disabled"]),
         gittexts.SIGN_IN),
        (out(128, "", ["remote: Repository not found.", "fatal: repository 'https://github.com/o/r.git/' not found"]),
         gittexts.NOT_FOUND),
        (out(128, "", ["fatal: transport 'ssh' not allowed"]), gittexts.UNSUPPORTED),
        (out(128, "", ["fatal: what is this"]), gittexts.OTHER_FAILURE),
    ],
)
def test_a_failed_listing_says_its_failure_and_keeps_the_git_lines_for_show(answer, key):
    outcome, _, _ = check(answer)
    assert outcome.kind == key and outcome.level == Severity.ERROR and not outcome.ok
    assert outcome.text == gittexts.network_failure(key, "check", HOST)
    assert outcome.output == answer.lines[-8:]


@pytest.mark.parametrize(("step", "nothing"), [("check", ""), ("push", " Nothing was sent."), ("pull", " Nothing was changed."), ("address", "")])
def test_a_transport_that_is_blocked_after_the_address_was_checked_is_a_setting_that_rewrites_it(step, nothing):
    """Changed in 22-28 (WR-10): the stored address is an https one, so the old advice to save it again led nowhere."""
    assert gittexts.network_failure(gittexts.UNSUPPORTED, step, HOST) == (
        f"A Git setting on this computer sends the address of {HOST} another way than https, and this app uses only https.{nothing} "
        f"Remove the line that rewrites {HOST} (insteadOf or pushInsteadOf) from your Git settings, then try again."
    )


def test_a_timeout_a_cancel_and_a_start_failure_each_say_one_sentence():
    outcome, _, _ = check(out(None, "", [], timed_out=True))
    assert outcome.kind == gittexts.TIMED_OUT and outcome.text == gittexts.network_failure(gittexts.TIMED_OUT, "check", HOST)
    outcome, _, _ = check(out(None, "", [], cancelled=True))
    assert outcome.kind == gitsync.CANCELLED and outcome.text == "Cancelled. Nothing was changed."
    assert outcome.level == Severity.INFO and not outcome.ok

    def not_started(argv, **kwargs):
        raise OSError("no such file")

    outcome = check_remote(ROOT, git=sync_git(not_started, Local()))
    assert outcome.kind == gitsync.GIT_NOT_STARTED and outcome.text == gittexts.GIT_NOT_STARTED


def test_the_stop_flag_reaches_the_process_and_a_stop_between_two_calls_cancels():
    stopped = {"on": False}
    git, starter, _ = remote_says(out(0, heads()))
    check_remote(ROOT, git=git, stop=lambda: stopped["on"])
    assert starter.calls[0]["stop"]() is False
    stopped["on"] = True
    assert starter.calls[0]["stop"]() is True


def test_the_plain_step_lines_follow_git_s_own_progress_and_never_repeat():
    steps: list[str] = []
    lines = ["remote: Enumerating objects: 5, done.", "Receiving objects:  50% (1/2)", "Resolving deltas: 100% (1/1)",
             "From https://github.com/o/r", "irrelevant line"]
    git, starter, local = remote_says(out(0, heads(), lines))
    local.set(f"rev-parse -q --verify {SHA}^{{commit}}", 1, "")
    answers = [(1, ""), (0, SHA + "\n")]
    original = local.__call__

    def runner(argv, **kwargs):
        if " ".join(argv[argv.index("-C") + 2:]) == f"rev-parse -q --verify {SHA}^{{commit}}":
            local.set(f"rev-parse -q --verify {SHA}^{{commit}}", *answers.pop(0))
        return original(argv, **kwargs)

    starter.answers = [out(0, heads(), lines), out(0, "", lines)]
    check_remote(ROOT, git=sync_git(starter, runner), on_step=steps.append)
    assert steps == ["Contacting github.com...", "Receiving changes..."]
    assert gitsync.plain_step("Writing objects: 100% (3/3)") == "Sending the new commits..."
    assert gitsync.plain_step("Counting objects: 3, done.") == "Sending the new commits..."
    assert gitsync.plain_step("something else") is None


def test_git_output_passes_the_cleaning_before_it_reaches_a_text_step_line_or_output():
    lines = [
        f"fatal: unable to access '{USER_PASSWORD_URL}/': Could not resolve host: github.com",
        f"remote: see {USER_ONLY_URL}",
    ]
    steps: list[str] = []
    git, starter, _ = remote_says(out(128, "", lines))
    outcome = check_remote(ROOT, git=git, on_step=steps.append)
    assert SECRET_WORD not in repr(outcome) and SECRET_WORD not in " ".join(steps)
    assert outcome.output and all("github.com" in line for line in outcome.output)


def test_the_show_box_gets_at_most_eight_lines():
    lines = [f"line {number}" for number in range(30)]
    outcome, _, _ = check(out(128, "", lines))
    assert outcome.output == tuple(f"line {number}" for number in range(22, 30))


def test_a_second_check_gives_the_same_answer():
    git, _starter, _local = remote_says(out(0, heads()))
    first = check_remote(ROOT, git=git)
    assert check_remote(ROOT, git=git) == first


def test_check_remote_asks_for_no_commit_and_no_branch_change_in_custom():
    git, starter, local = remote_says(out(0, heads()))
    check_remote(ROOT, git=git)
    forbidden = ("commit", "switch", "reset", "add", "tag", "merge ", "checkout", "push", "pull")
    for call in local.calls:
        assert not call.startswith(forbidden), call
    subs = [[w for w in c["argv"] if w in SYNC_SUBCOMMANDS] for c in starter.calls]
    assert all(subs)


# -- Check Address (the Remote window's button) -----------------------------------------------------------------------


def address(answer, text=URL, local=None):
    starter = Recorder(answer)
    outcome = check_address_online(text, git=sync_git(starter, local or Local()))
    return outcome, starter


def test_an_empty_repository_at_the_address_is_said_to_exist_and_be_empty():
    outcome, starter = address(out(0, ""))
    assert outcome.kind == gitsync.ADDRESS_EMPTY and outcome.ok
    assert outcome.text == "github.com answered: the repository exists and is empty."
    tail = starter.calls[0]["argv"]
    assert tail[tail.index("ls-remote"):] == ["ls-remote", "--heads", "--", URL]


def test_a_repository_that_holds_commits_adds_the_amber_note():
    outcome, _ = address(out(0, heads()))
    assert outcome.kind == gitsync.ADDRESS_NOT_EMPTY and outcome.ok
    assert outcome.text == "github.com answered: the repository exists and already holds commits."
    assert outcome.note == (
        "A repository that is not empty works only when it holds nothing but commits from Custom. Push is refused otherwise."
    )


def test_the_address_failures_are_the_rows_of_the_contract():
    outcome, _ = address(out(128, "", ["fatal: could not read Username for 'https://github.com': terminal prompts disabled"]))
    assert outcome.kind == gittexts.SIGN_IN and outcome.level == Severity.WARNING
    assert outcome.text == (
        "github.com asked for a sign-in. Git opens your browser to sign in the first time you push or pull; "
        "this app never sees your password."
    )
    outcome, _ = address(out(128, "", ["fatal: repository 'https://github.com/o/r.git/' not found"]))
    assert outcome.level == Severity.ERROR
    assert outcome.text == "github.com says this repository does not exist, or you may not use it. Check the address."
    outcome, _ = address(out(128, "", ["fatal: unable to access 'x': Could not resolve host: github.com"]))
    assert outcome.text == "Could not reach github.com. Check your internet connection, then try again."


def test_an_address_that_fails_the_form_check_starts_nothing_and_never_shows_the_secret():
    for text in (USER_PASSWORD_URL, USER_ONLY_URL, "git" + "@" + "github.com:o/r.git", "ssh://github.com/o/r", ""):
        outcome, starter = address(out(0, ""), text)
        assert starter.calls == []
        assert outcome.kind == gitsync.BAD_ADDRESS and outcome.level == Severity.ERROR
        assert SECRET_WORD not in repr(outcome)


def test_check_address_needs_the_sign_in_helper_and_saves_nothing():
    local = Local()
    local.set(f"config --get-urlmatch credential.helper {URL}", 1)
    outcome, starter = address(out(0, ""), local=local)
    assert outcome.kind == gitsync.NO_HELPER and starter.calls == []
    # nothing was written: only reads reached Git's settings
    assert all(call.startswith("config --get") or call.startswith("config --local --get") for call in local.calls)


def test_check_address_is_cancelled_through_the_stop_flag():
    starter = Recorder(out(None, "", [], cancelled=True))
    outcome = check_address_online(URL, git=sync_git(starter, Local()), stop=lambda: True)
    assert outcome.kind == gitsync.CANCELLED and outcome.text == "Cancelled. Nothing was saved."


def test_preflight_is_what_push_and_pull_will_reuse():
    ready = preflight(ROOT, sync_git(Recorder(), Local()))
    assert isinstance(ready, gitsync.Prepared)
    assert (ready.host, ready.branch, ready.url) == (HOST, "main", URL)
    assert ready.custom == ROOT / OWN_DIR


# -- Push (plan 22-15): the argument list, the result lines, what is certain ----------------------------------------------

NEW_BRANCH = f"To https://github.com/example-owner/example-parts.git\n*\t{SHA}:refs/heads/main\t[new branch]\nDone\n"
FAST_FORWARD = f" \t{SHA}:refs/heads/main\t1111111..2222222\nDone\n"
UP_TO_DATE_LINE = f"=\t{SHA}:refs/heads/main\t[up to date]\nDone\n"
SENDING_LINES = ["Enumerating objects: 9, done.", "Counting objects: 100% (9/9), done.", "Writing objects:  40% (2/5)"]


def pushing(*answers, branch="main", linked=False):
    """A (git, starter, local) triple for Push: the network calls answer in turn, Custom is on `branch`."""
    starter = Recorder(*answers)
    local = Local()
    local.set("symbolic-ref -q --short HEAD", 0, branch + "\n")
    if linked:
        local.set(f"config --get branch.{branch}.remote", 0, "origin\n")
        local.set(f"config --get branch.{branch}.merge", 0, f"refs/heads/{branch}\n")
    return sync_git(starter, local), starter, local


def run_push(*answers, branch="main", linked=False, **kwargs):
    git, starter, local = pushing(*answers, branch=branch, linked=linked)
    return push(ROOT, git=git, **kwargs), starter, local


@pytest.mark.parametrize("branch", ["main", "parts"])
@pytest.mark.parametrize("linked", [False, True])
def test_push_argv_is_exact(branch, linked):
    """The whole argument list is the policy, then the one push of the current branch to the branch of the same name."""
    _outcome, starter, _local = run_push(out(0, NEW_BRANCH.replace("main", branch)), branch=branch, linked=linked)
    (call,) = starter.calls
    policy = [word for item in gitsync._NET_CONFIG for word in ("-c", item)]
    push_only = [word for item in gitsync._PUSH_CONFIG for word in ("-c", item)]
    ref = f"{SHA}:refs/heads/{branch}"  # the commit written down before the push, never a name that can move (22-28, IN-01)
    expected = [
        "git-under-test", "--literal-pathspecs", *policy, *push_only, "-C", str(ROOT / OWN_DIR),
        "push", "--porcelain", "--progress", "origin", ref,
    ]
    assert call["argv"] == expected
    assert not [word for word in call["argv"] if word in ("--force", "-f", "--force-with-lease", "--delete", "-d", "--tags",
                                                          "--mirror", "--all", "--prune", "--follow-tags", "--no-verify")]
    assert not [word for word in call["argv"] if word.startswith("+") or word.endswith(":")]  # no forcing refspec, no delete
    assert call["timeout"] == 1800.0 and call["capture"]


@pytest.mark.parametrize("linked", [False, True])
def test_the_first_push_links_the_branch_and_notes_what_the_remote_holds(linked):
    """A commit id cannot be linked with `-u`, so the app writes the two settings itself, and only when they are missing."""
    git, _starter, local = pushing(out(0, NEW_BRANCH), linked=linked)
    local.set("rev-parse -q --verify refs/remotes/origin/main", 1, "")
    local.set(f"update-ref refs/remotes/origin/main {SHA}", 0, "")
    assert push(ROOT, git=git).kind == gitsync.PUSHED
    written = [call for call in local.calls if call.startswith("config --local branch.")]
    assert written == ([] if linked else ["config --local branch.main.remote origin"])  # the fake refuses the first, so it stops
    assert f"update-ref refs/remotes/origin/main {SHA}" in local.calls


def test_a_push_that_failed_links_and_notes_nothing():
    git, _starter, local = pushing(out(128, "", ["fatal: what is this"]))
    assert not push(ROOT, git=git).ok
    assert not [call for call in local.calls if call.startswith(("config --local branch.", "update-ref"))]


def test_what_another_program_committed_meanwhile_still_waits():
    git, _starter, local = pushing(out(0, NEW_BRANCH))
    local.set(f"rev-list --count {SHA}..HEAD", 0, "2\n")
    outcome = push(ROOT, git=git)
    assert (outcome.ahead, outcome.behind, outcome.tip) == (2, 0, SHA)


def test_a_branch_that_cannot_be_read_starts_no_push():
    git, starter, local = pushing(out(0, NEW_BRANCH))
    local.set("rev-parse -q --verify refs/heads/main^{commit}", 1, "")
    outcome = push(ROOT, git=git)
    assert outcome.kind == gittexts.OTHER_FAILURE and starter.calls == []


def test_what_a_push_adds_to_the_policy_switches_off_the_settings_that_could_widen_it():
    assert dict(item.split("=", 1) for item in gitsync._PUSH_CONFIG) == {
        "push.followTags": "false", "push.recurseSubmodules": "no", "remote.origin.mirror": "false",
    }
    plain = gitsync._argv(sync_git(), "fetch", [], ROOT)
    assert not [word for word in plain if word.startswith(("push.", "remote.origin.mirror"))]  # only a push is told these


def test_a_new_branch_is_pushed_and_says_how_many_commits_were_sent():
    outcome, _starter, _local = run_push(out(0, NEW_BRANCH))
    assert outcome.kind == gitsync.PUSHED and outcome.ok and outcome.level == Severity.SUCCESS
    assert outcome.text == f"Pushed 3 commits to {HOST} (branch main)."
    assert (outcome.ahead, outcome.behind, outcome.host, outcome.branch, outcome.tip) == (0, 0, HOST, "main", SHA)
    assert not outcome.uncertain and outcome.output == ()


def test_a_fast_forward_counts_the_commits_between_the_two_ids_git_printed():
    git, _starter, local = pushing(out(0, FAST_FORWARD), linked=True)
    local.set("rev-parse -q --verify 1111111^{commit}", 0, SHA + "\n")
    local.set("rev-list --count 1111111..2222222", 0, "2\n")
    outcome = push(ROOT, git=git)
    assert outcome.text == f"Pushed 2 commits to {HOST} (branch main)."
    local.set("rev-list --count 1111111..2222222", 0, "1\n")
    assert push(ROOT, git=git).text == f"Pushed 1 commit to {HOST} (branch main)."


def test_a_fast_forward_whose_old_id_is_not_known_here_uses_the_count_made_before():
    outcome, _starter, _local = run_push(out(0, FAST_FORWARD), linked=True)  # the fake knows no 1111111
    assert outcome.text == f"Pushed 3 commits to {HOST} (branch main)."


def test_nothing_new_says_so_and_changes_nothing():
    outcome, _starter, _local = run_push(out(0, UP_TO_DATE_LINE), linked=True)
    assert outcome.kind == gitsync.NOTHING_TO_PUSH and outcome.ok and outcome.level == Severity.INFO
    assert outcome.text == f"Nothing to push: {HOST} already has all your commits."
    assert (outcome.ahead, outcome.behind) == (0, 0)


def test_the_result_is_read_from_the_status_line_and_not_from_the_prose():
    prose = ["Everything up-to-date", "To https://github.com/o/r.git", "   1111111..2222222  main -> main"]
    outcome, _starter, _local = run_push(out(0, UP_TO_DATE_LINE, prose), linked=True)
    assert outcome.kind == gitsync.NOTHING_TO_PUSH
    # Git exits 0 but prints no status for the branch: nothing can be claimed
    outcome, _starter, _local = run_push(out(0, "Done\n", ["Pushed to somewhere"]), linked=True)
    assert outcome.kind == gittexts.OTHER_FAILURE and not outcome.ok


def test_a_push_that_finished_right_before_cancel_was_noticed_is_reported_as_sent():
    outcome, _starter, _local = run_push(out(0, NEW_BRANCH, SENDING_LINES, cancelled=True))
    assert outcome.kind == gitsync.PUSHED and not outcome.uncertain


def test_push_counts_before_it_starts_and_tells_the_window_without_the_network():
    counted, steps = [], []
    git, starter, local = pushing(out(0, NEW_BRANCH))
    push(ROOT, git=git, on_count=counted.append, on_step=steps.append)
    assert counted == [3]
    assert f"rev-list --count {SHA} --not --remotes=origin" in local.calls
    assert steps[0] == f"Contacting {HOST}..."


def test_a_stop_before_the_push_starts_sends_nothing_and_starts_no_process():
    git, starter, _local = pushing(out(0, NEW_BRANCH))
    outcome = push(ROOT, git=git, stop=lambda: True)
    assert outcome.kind == gitsync.CANCELLED and outcome.text == "Cancelled. Nothing was sent." and not outcome.uncertain
    assert starter.calls == []


def test_push_is_refused_by_the_shared_preflight_without_starting_a_process():
    git, starter, local = pushing(out(0, NEW_BRANCH))
    local.set("config --local --get-all remote.origin.url", 1, "")
    outcome = push(ROOT, git=git)
    assert outcome.kind == gitsync.NO_REMOTE and outcome.text == gittexts.NO_REMOTE and starter.calls == []
    git, starter, local = pushing(out(0, NEW_BRANCH))
    local.set("rev-parse -q --verify HEAD", 1, "")
    outcome = push(ROOT, git=git)
    assert outcome.kind == gitsync.NO_COMMITS and outcome.text == gittexts.NO_COMMITS and starter.calls == []


def test_the_texts_of_a_good_push_word_for_word():
    assert gittexts.pushed(HOST, "main", 2) == "Pushed 2 commits to github.com (branch main)."
    assert gittexts.pushed(HOST, "main", 1) == "Pushed 1 commit to github.com (branch main)."
    assert gittexts.pushed(HOST, "main", None) == "Pushed to github.com (branch main)."
    assert gittexts.nothing_to_push(HOST) == "Nothing to push: github.com already has all your commits."
    assert gittexts.PUSH_CANCELLED == "Cancelled. Nothing was sent."


# -- Push, every refusal and what is certain (plan 22-15, UI-SPEC sections 4 and 4b) ------------------------------------

REJECTED_FETCH_FIRST = "!\trefs/heads/main:refs/heads/main\t[rejected] (fetch first)\nDone\n"
REJECTED_BY_HOOK = "!\trefs/heads/main:refs/heads/main\t[remote rejected] (pre-receive hook declined)\nDone\n"
GIT_REFUSED_LINES = [
    "To https://github.com/example-owner/example-parts.git",
    " ! [rejected]        main -> main (fetch first)",
    "error: failed to push some refs to 'https://github.com/example-owner/example-parts.git'",
]


def learns(local, *, ahead=2, behind=1):
    """What the check that follows a refusal because of news reads from Custom: the remote's newest commit is known."""
    local.set(f"rev-parse -q --verify {OTHER_SHA}^{{commit}}", 0, OTHER_SHA + "\n")
    local.set(f"merge-base HEAD {OTHER_SHA}", 0, SHA + "\n")
    local.set(f"rev-list --left-right --count HEAD...{OTHER_SHA} --", 0, f"{ahead}\t{behind}\n")


def test_a_remote_with_news_refuses_with_the_pull_first_sentence_and_the_counts_are_learned():
    git, starter, local = pushing(out(1, REJECTED_FETCH_FIRST, GIT_REFUSED_LINES), out(0, heads(OTHER_SHA)))
    learns(local)
    outcome = push(ROOT, git=git)
    assert outcome.kind == gittexts.REJECTED_NEWS and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.text == (
        f"{HOST} did not accept the push because it holds commits you do not have. Nothing was sent. "
        "Use Git > Pull first, then push again."
    )
    assert (outcome.ahead, outcome.behind, outcome.tip, outcome.host, outcome.branch) == (2, 1, OTHER_SHA, HOST, "main")
    subs = [call["argv"][call["argv"].index("-C") + 2] for call in starter.calls]
    assert subs == ["push", "ls-remote"]  # the one question after the refusal; nothing more is sent
    assert not outcome.uncertain


def test_news_is_refused_the_same_way_when_git_says_non_fast_forward():
    line = "!\trefs/heads/main:refs/heads/main\t[rejected] (non-fast-forward)\nDone\n"
    git, _starter, local = pushing(out(1, line, ["error: failed to push some refs"]), out(0, heads(OTHER_SHA)))
    learns(local)
    assert push(ROOT, git=git).kind == gittexts.REJECTED_NEWS


def test_when_the_question_after_a_refusal_fails_the_refusal_stays_without_counts():
    git, _starter, _local = pushing(out(1, REJECTED_FETCH_FIRST, GIT_REFUSED_LINES), out(1, "", ["fatal: could not read Username for 'https://github.com': terminal prompts disabled"]))
    outcome = push(ROOT, git=git)
    assert outcome.kind == gittexts.REJECTED_NEWS and (outcome.ahead, outcome.behind) == (None, None)


def test_a_remote_that_was_not_made_from_custom_gets_the_other_sentence():
    git, _starter, local = pushing(out(1, REJECTED_FETCH_FIRST, GIT_REFUSED_LINES), out(0, heads(OTHER_SHA)))
    local.set(f"rev-parse -q --verify {OTHER_SHA}^{{commit}}", 0, OTHER_SHA + "\n")
    local.set(f"merge-base HEAD {OTHER_SHA}", 1, "")  # nothing in common
    outcome = push(ROOT, git=git)
    assert outcome.kind == gitsync.UNRELATED and outcome.text == gittexts.not_made_from_custom(HOST)


def test_a_cancel_during_the_question_after_a_refusal_keeps_the_refusal_without_counts():
    git, _starter, _local = pushing(out(1, REJECTED_FETCH_FIRST, GIT_REFUSED_LINES), out(None, "", [], cancelled=True))
    outcome = push(ROOT, git=git)
    assert outcome.kind == gittexts.REJECTED_NEWS and outcome.ahead is None


def test_the_private_email_refusal_says_what_to_do_in_the_exact_words():
    lines = ["remote: error: GH007: Your push would publish a private email address.", "To https://github.com/o/r.git"]
    outcome, _starter, _local = run_push(out(1, REJECTED_BY_HOOK, lines))
    assert outcome.kind == gittexts.PRIVATE_EMAIL and not outcome.uncertain
    assert outcome.text == (
        "GitHub refused the push because your newest commit carries a private email address. Nothing was sent. "
        "Open Git > Git Name and Email... and use the private address GitHub shows in Settings > Emails "
        "(it ends in @users.noreply.github.com), make a new commit, then push again."
    )


def test_the_protected_branch_refusal_names_the_host_and_the_branch():
    lines = ["remote: error: GH006: Protected branch update failed for refs/heads/parts."]
    stdout = REJECTED_BY_HOOK.replace("main", "parts")
    outcome, _starter, _local = run_push(out(1, stdout, lines), branch="parts")
    assert outcome.kind == gittexts.PROTECTED_BRANCH
    assert outcome.text == (
        f"{HOST} does not let you push straight to parts. Nothing was sent. "
        f"Change the protection of that branch on {HOST}, then push again."
    )


def test_the_file_too_large_refusal_points_to_show():
    lines = ["remote: error: File big.bin is 120.00 MB; this exceeds GitHub's file size limit of 100.00 MB"]
    outcome, _starter, _local = run_push(out(1, REJECTED_BY_HOOK, lines))
    assert outcome.kind == gittexts.TOO_LARGE
    assert outcome.text == (
        f"{HOST} refused the push because a file is larger than it accepts (100 MB on GitHub). Nothing was sent. "
        "Press Show to see which file."
    )
    assert any("big.bin" in line for line in outcome.output)


def test_any_other_refusal_shows_the_lines_the_host_gave_behind_show():
    lines = ["Counting objects: 100% (9/9), done.", "remote: this repository is archived", "To https://github.com/o/r.git",
             "error: failed to push some refs to 'https://github.com/o/r.git'"]
    outcome, _starter, _local = run_push(out(1, REJECTED_BY_HOOK, lines))
    assert outcome.kind == gittexts.REJECTED_OTHER and not outcome.ok
    assert outcome.text == f"{HOST} refused the push. Nothing was sent. Press Show for the reason it gave."
    assert any("this repository is archived" in line for line in outcome.output)
    assert any("[remote rejected] (pre-receive hook declined)" in line for line in outcome.output)
    assert not any(line.startswith(("Counting objects", "To ")) for line in outcome.output)  # progress is not what Show is for


def test_a_refusal_git_does_not_explain_by_a_known_phrase_is_still_the_other_sentence():
    stdout = "!\trefs/heads/main:refs/heads/main\t[rejected] (stale info)\nDone\n"
    outcome, _starter, _local = run_push(out(1, stdout, ["error: failed to push some refs"]))
    assert outcome.kind == gittexts.REJECTED_OTHER


def test_the_show_box_gets_at_most_eight_lines_and_no_secret():
    lines = [f"remote: line {n}" for n in range(30)] + [f"error: failed to push some refs to '{USER_PASSWORD_URL}'"]
    outcome, _starter, _local = run_push(out(1, REJECTED_BY_HOOK, lines))
    assert len(outcome.output) == 8
    assert SECRET_WORD not in " ".join((outcome.text, *outcome.output))


@pytest.mark.parametrize(
    ("lines", "key"),
    [
        (["fatal: unable to access 'https://h/x.git/': Could not resolve host: h"], gittexts.NOT_REACHABLE),
        (["fatal: could not read Username for 'https://github.com': terminal prompts disabled"], gittexts.SIGN_IN),
        (["fatal: repository 'https://github.com/o/r.git/' not found"], gittexts.NOT_FOUND),
    ],
)
def test_not_reachable_sign_in_refused_and_not_found_say_nothing_was_sent_when_no_commit_had_begun_to_go(lines, key):
    outcome, _starter, _local = run_push(out(128, "", lines))
    assert outcome.kind == key and not outcome.uncertain
    assert outcome.text == gittexts.network_failure(key, "push", HOST)
    assert "Nothing was sent." in outcome.text


def test_a_cancel_before_any_commit_began_to_go_says_nothing_was_sent():
    outcome, _starter, _local = run_push(out(None, "", ["Enumerating objects: 9, done.", "Counting objects: 50% (4/9)"],
                                             cancelled=True))
    assert outcome.kind == gitsync.CANCELLED and outcome.level == Severity.INFO and not outcome.uncertain
    assert outcome.text == "Cancelled. Nothing was sent."


def test_a_cancel_after_the_commits_began_to_go_says_it_does_not_know_and_points_to_check_remote():
    outcome, _starter, _local = run_push(out(None, "", SENDING_LINES, cancelled=True))
    assert outcome.kind == gitsync.CANCELLED and outcome.uncertain and outcome.level == Severity.WARNING
    assert outcome.text == (
        f"Cancelled while your commits were being sent, so it is not known whether {HOST} received them. "
        f"Press Git > Check Remote to see what {HOST} has."
    )
    assert "Nothing was sent" not in outcome.text


def test_a_lost_connection_after_the_commits_began_to_go_says_it_does_not_know():
    lines = [*SENDING_LINES, "error: RPC failed; curl 56 Recv failure: Connection was reset", "fatal: the remote end hung up unexpectedly"]
    outcome, _starter, _local = run_push(out(128, "", lines))
    assert outcome.uncertain and outcome.level == Severity.ERROR
    assert outcome.text == (
        f"The connection to {HOST} stopped while your commits were being sent, so it is not known whether they arrived. "
        f"Press Git > Check Remote to see what {HOST} has, then push again if commits are still waiting."
    )
    assert "Nothing was sent" not in outcome.text


def test_a_stall_after_the_commits_began_to_go_is_not_claimed_either():
    outcome, _starter, _local = run_push(out(None, "", SENDING_LINES, timed_out=True))
    assert outcome.uncertain and "not known whether they arrived" in outcome.text
    outcome, _starter, _local = run_push(out(128, "", [*SENDING_LINES, "error: RPC failed; curl 28 Operation too slow."]))
    assert outcome.uncertain


def test_a_stall_before_anything_was_sent_says_so_in_the_stall_words():
    outcome, _starter, _local = run_push(out(None, "", [], timed_out=True))
    assert outcome.kind == gittexts.TIMED_OUT and not outcome.uncertain
    assert outcome.text == gittexts.network_failure(gittexts.TIMED_OUT, "push", HOST)


def test_a_refusal_the_remote_answered_is_certain_even_after_the_commits_were_sent():
    outcome, _starter, _local = run_push(out(1, REJECTED_BY_HOOK, [*SENDING_LINES, "remote: error: GH006: Protected branch update failed"]))
    assert outcome.kind == gittexts.PROTECTED_BRANCH and not outcome.uncertain and "Nothing was sent." in outcome.text


def test_git_not_started_sends_nothing():
    def not_started(argv, **kwargs):
        raise OSError("no such file")

    local = Local()
    outcome = push(ROOT, git=sync_git(not_started, local))
    assert outcome.kind == gitsync.GIT_NOT_STARTED and outcome.text == gittexts.GIT_NOT_STARTED and not outcome.uncertain


def test_no_text_of_a_push_names_an_address_or_a_secret():
    cases = [
        out(1, REJECTED_BY_HOOK, [f"remote: x {USER_PASSWORD_URL}"]),
        out(128, "", [f"fatal: unable to access '{USER_ONLY_URL}': Could not resolve host: h"]),
        out(None, "", SENDING_LINES, cancelled=True),
        out(0, NEW_BRANCH),
    ]
    for answer in cases:
        outcome, _starter, _local = run_push(answer)
        assert SECRET_WORD not in " ".join((outcome.text, outcome.note, *outcome.output))
        assert "https://" not in outcome.text


def test_the_step_lines_of_a_push_are_the_plain_ones_and_never_repeat():
    steps: list[str] = []
    lines = ["Enumerating objects: 9, done.", "Counting objects: 100% (9/9), done.", "Writing objects:  40% (2/5)",
             "Writing objects: 100% (5/5), done."]
    run_push(out(0, NEW_BRANCH, lines), on_step=steps.append)
    assert steps == [f"Contacting {HOST}...", "Sending the new commits..."]


def test_every_push_sentence_names_what_to_do_next_or_what_is_certain():
    for key in (gittexts.REJECTED_NEWS, gittexts.REJECTED_OTHER, gittexts.PRIVATE_EMAIL, gittexts.PROTECTED_BRANCH,
                gittexts.TOO_LARGE):
        text = gittexts.network_failure(key, "push", HOST, "main")
        assert "Nothing was sent." in text and HOST in text or key == gittexts.PRIVATE_EMAIL
        assert any(word in text for word in ("Use Git >", "Open Git >", "Change the protection", "Press Show"))


# -- Pull (plans 22-16 and 22-17): the apply list, the decisions before a file is written, the undo, the sentences ----------

PULL_HEAD_LINE = f"{OTHER_SHA}\trefs/heads/main\n"
MINE_SHA = "d" * 40  # the commit Custom is on when it has commits of its own
COMBINED_SHA = "c" * 40  # the commit that combines both sides
THIRD_SHA = "e" * 40  # a commit a Pull never makes
STATUS_KEY = "status --porcelain=v1 -z --untracked-files=all --no-renames"
MERGE_KEY = f"merge --ff-only --no-overwrite-ignore {OTHER_SHA}"
COMBINE_KEY = f"merge --no-ff --no-edit -X no-renames -m Combine changes from {HOST} {OTHER_SHA}"
MOVE_TO_COMBINED_KEY = f"merge --ff-only --no-overwrite-ignore {COMBINED_SHA}"
PATHS = "--pathspec-from-file=- --pathspec-file-nul"


def files_key(old, new):
    return f"diff-tree -r --no-renames --raw --no-abbrev -z {old} {new} --"


def blob_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d" % len(data) + bytes(1) + data).hexdigest()


class Pulling(Local):
    """The local reads of a healthy Custom that is behind the remote by `behind` commits, with real files in a scratch folder.

    changes is `letter, path, letter, path` (NUL-separated): each file holds `old <path>` before and `new <path>` in the update.
    The one write into Custom is the move forward: it writes the files (unless writes is False) and then moves HEAD (unless
    moves is False), and answers `merge`. With ahead > 0 Custom is on MINE_SHA and the combining commit COMBINED_SHA is made in
    a folder outside Custom first. The first status answer is `status`, the ones after the write are `status_after`.
    """

    def __init__(self, *, ahead=0, behind=2, changes="M\0Symbols/A.kicad_sym\0A\0Symbols/B.kicad_sym\0", status="",
                 merge=(0, ""), moves=True, writes=True, status_after=None, mine="", identity=True, result=None):
        super().__init__()
        self.root = Path(tempfile.mkdtemp(prefix="pulling_", dir=os.environ.get("PYTEST_PULLING_DIR")))
        self.custom = self.root / OWN_DIR
        self.custom.mkdir()
        self.moves, self.writes, self.merged = moves, writes, False
        self.status_after = status if status_after is None else status_after
        self.before = MINE_SHA if ahead else SHA
        self.target = COMBINED_SHA if ahead else OTHER_SHA
        self.result = result or self.target
        fields = changes.split("\0")[:-1]
        self.changed = list(zip(fields[::2], fields[1::2], strict=True))
        raw = ""
        for letter, path in self.changed:
            old, new = b"old " + path.encode(), b"new " + path.encode()
            sides = ["0" * 40 if letter == "A" else blob_id(old), "0" * 40 if letter == "D" else blob_id(new)]
            raw += f":100644 100644 {sides[0]} {sides[1]} {letter}\0{path}\0"
            self.set(f"cat-file --filters {self.before}:{path}", 0 if letter != "A" else 128, old.decode())
            if letter != "A":
                self.put(path, old)
        for base in {SHA, self.before}:
            for tip in {OTHER_SHA, self.target}:
                self.set(files_key(base, tip), 0, raw)
        self.set("check-attr -z --stdin filter", 0, "")
        self.set("cat-file --batch-check=%(objectname) %(objectsize) --buffer", 0, "")
        listed = [(path, blob_id(b"old " + path.encode())) for letter, path in self.changed if letter != "A"]
        self.set("ls-files -s -z", 0, "".join(f"100644 {sha} 0\t{path}\0" for path, sha in listed))
        self.set(f"rev-parse -q --verify {OTHER_SHA}^{{commit}}", 0, OTHER_SHA + "\n")
        self.set("rev-parse -q --verify HEAD", 0, self.before + "\n")
        self.set("rev-parse -q --verify refs/remotes/origin/main", 0, OTHER_SHA + "\n")
        self.set(f"merge-base HEAD {OTHER_SHA}", 0, SHA + "\n")
        self.set(f"rev-list --left-right --count HEAD...{OTHER_SHA} --", 0, f"{ahead}\t{behind}\n")
        own = mine.split("\0")[:-1]
        self.set(files_key(SHA, MINE_SHA), 0, "".join(
            f":100644 100644 {blob_id(b'x')} {blob_id(b'my ' + path.encode())} {letter}\0{path}\0"
            for letter, path in zip(own[::2], own[1::2], strict=True)
        ))
        self.set(STATUS_KEY, 0, status)
        self.set(MERGE_KEY, *merge)
        self.set(MOVE_TO_COMBINED_KEY, *merge)
        if identity:
            self.set("var GIT_AUTHOR_IDENT", 0, "A <a@example.invalid> 1 +0000\n")
            self.set("var GIT_COMMITTER_IDENT", 0, "A <a@example.invalid> 1 +0000\n")
        # the folder outside Custom where the combining commit is made
        self.aside_calls: list[str] = []
        self.aside = {
            f"read-tree {MINE_SHA}": (0, ""), "checkout-index --all --quiet": (0, ""), COMBINE_KEY: (0, ""),
            "rev-parse -q --verify HEAD": (0, COMBINED_SHA + "\n"),
            f"rev-list --parents -n 1 {COMBINED_SHA}": (0, f"{COMBINED_SHA} {MINE_SHA} {OTHER_SHA}\n"),
        }

    def put(self, path: str, data: bytes) -> None:
        (self.custom / path).parent.mkdir(parents=True, exist_ok=True)
        (self.custom / path).write_bytes(data)

    def content(self, path: str) -> bytes | None:
        target = self.custom / path
        return target.read_bytes() if target.is_file() else None

    def __call__(self, argv, **kwargs):
        position = argv.index("-C")
        key = " ".join(argv[position + 2:])
        if Path(argv[position + 1]) != self.custom:
            self.aside_calls.append(key)
            code, text = self.aside.get(key, (1, ""))
            return SimpleNamespace(returncode=code, stdout=text.encode("utf-8"), stderr=b"a script said no\n" if code else b"")
        if key.startswith("worktree "):
            self.set(key, 0, "")
        if key in (MERGE_KEY, MOVE_TO_COMBINED_KEY):
            self.merged = True
            if self.writes:
                for letter, path in self.changed:  # as Git does: first what goes, then what comes
                    if letter == "D":
                        (self.custom / path).unlink()
                for letter, path in self.changed:
                    if letter != "D":
                        self.put(path, b"new " + path.encode())
            if self.moves:
                self.set("rev-parse -q --verify HEAD", 0, self.result + "\n")
            self.set(STATUS_KEY, 0, self.status_after)
            if self.moves and self.before == MINE_SHA:
                self.set(f"rev-list --left-right --count HEAD...{OTHER_SHA} --", 0, "2\t0\n")
        return super().__call__(argv, **kwargs)


@pytest.fixture(autouse=True)
def _scratch_for_pulling(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTEST_PULLING_DIR", str(tmp_path))


def pulling(local=None, *, listing=None, **kwargs):
    local = local or Pulling(**kwargs)
    starter = Recorder(listing or out(0, PULL_HEAD_LINE))
    return sync_git(starter, local), starter, local


def run_pull(local=None, **kwargs):
    stop = kwargs.pop("stop", None)
    on_apply = kwargs.pop("on_apply", None)
    on_step = kwargs.pop("on_step", None)
    git, starter, local = pulling(local, **kwargs)
    return gitsync.pull(local.root, git=git, stop=stop, on_apply=on_apply, on_step=on_step), starter, local


def written_calls(local):
    """Every call that changed something in Custom, in order."""
    return [call for call in local.calls if call.startswith(("merge --", "update-ref", "reset", "checkout", "worktree"))]


def test_the_apply_lists_are_exact_and_anything_else_raises_before_a_start():
    assert gitsync.APPLY_SUBCOMMANDS == {"merge", "reset", "update-index", "update-ref", "read-tree", "worktree"}
    assert gitsync.ASIDE_SUBCOMMANDS == {"read-tree", "update-index", "checkout-index", "merge", "commit"}
    assert gitsync.OWN_INDEX_SUBCOMMANDS == {"read-tree", "update-index", "write-tree"}
    local = Local()
    for sub in ("pull", "clean", "stash", "rebase", "commit", "fetch", "push", "add", "branch", "restore", "rm", "checkout",
                "checkout-index", "update-index", "write-tree", ""):
        with pytest.raises(ValueError):
            gitsync._apply(sync_git(Recorder(), local), sub, [], repo=ROOT)
    assert local.calls == []


@pytest.mark.parametrize("sub, args, paths", [
    ("reset", [], ["a"]),  # no commit and no paths
    ("reset", ["-q", OTHER_SHA], []),  # a commit but no paths
    ("reset", ["-q", OTHER_SHA, *gitsync._PATHS_FROM_STDIN], []),  # the form is right but nothing is named
    ("reset", ["--hard", OTHER_SHA, *gitsync._PATHS_FROM_STDIN], ["a"]),  # never throws other changes away
    ("reset", ["--merge", OTHER_SHA, *gitsync._PATHS_FROM_STDIN], ["a"]),
    ("reset", ["-q", "HEAD", *gitsync._PATHS_FROM_STDIN], ["a"]),  # a full id only, never HEAD
    ("update-index", ["-z", "--index-info"], []),  # nothing named
    ("update-index", ["--refresh"], ["a"]),  # single entries only
    ("checkout", [OTHER_SHA, *gitsync._PATHS_FROM_STDIN], ["a"]),  # writes over whatever a file holds: no form at all
    ("update-ref", ["refs/heads/main", OTHER_SHA, SHA], []),  # never a branch of the user
    ("update-ref", ["refs/heads/main", OTHER_SHA], []),
    ("update-ref", ["-d", "refs/heads/main"], []),
    ("update-ref", ["HEAD", OTHER_SHA], []),
    ("update-ref", ["refs/tags/x", OTHER_SHA], []),
    ("update-ref", ["refs/remotes/other/main", OTHER_SHA], []),  # another remote is not the app's
    ("update-ref", ["refs/remotes/origin/../../heads/main", OTHER_SHA], []),
    ("update-ref", ["refs/remotes/origin/main", "main"], []),
    ("merge", ["--squash", OTHER_SHA], []),
    ("merge", ["--ff-only", OTHER_SHA], []),  # it would overwrite a file the ignore rules hide
    ("merge", ["--ff-only", "--no-overwrite-ignore", "main"], []),  # a full id only
    ("merge", ["--no-ff", "--no-edit", "-X", "no-renames", "-m", "x", OTHER_SHA], []),  # never a combine in Custom itself
    ("merge", ["--abort"], []),  # nor the step that would take one back
    ("worktree", ["add", "--detach", str(ROOT.resolve()), OTHER_SHA], []),  # it would write every file
    ("worktree", ["add", "--detach", "--no-checkout", "folder", OTHER_SHA], []),
    ("worktree", ["add", "--detach", "--no-checkout", str(ROOT.resolve()), "main"], []),
    ("worktree", ["prune"], []),
    ("read-tree", [OTHER_SHA], []),  # Git's list without the files
    ("read-tree", ["--reset", "-u", OTHER_SHA], []),  # writes over whatever a file holds
    ("read-tree", ["-m", "-u", "HEAD", OTHER_SHA], []),
    ("read-tree", ["-m", "-u", OTHER_SHA], []),
])
def test_only_the_forms_a_pull_uses_are_started(sub, args, paths):
    local = Local()
    with pytest.raises(ValueError):
        gitsync._apply(sync_git(Recorder(), local), sub, args, repo=ROOT, paths=paths)
    assert local.calls == []


@pytest.mark.parametrize("sub, args, folder", [
    ("merge", ["--no-ff", "--no-edit", "-X", "no-renames", "-m", "-bad", OTHER_SHA], "aside"),
    ("merge", ["--no-ff", "-m", "x", OTHER_SHA], "aside"),
    ("merge", ["--no-ff", "--no-edit", "-X", "no-renames", "-m", "x", OTHER_SHA], OWN_DIR),  # in Custom itself
    ("merge", ["--no-ff", "--no-edit", "-X", "no-renames", "-m", "x", OTHER_SHA], f"{OWN_DIR}/inside"),
    ("read-tree", ["-u", OTHER_SHA], "aside"),
    ("read-tree", ["--reset", OTHER_SHA], "aside"),
    ("checkout-index", ["--all", "--force"], "aside"),
    ("reset", ["-q", OTHER_SHA, *gitsync._PATHS_FROM_STDIN], "aside"),
    ("commit", ["-F", "-"], "aside"),  # no message
    ("update-index", ["-z", "--index-info"], "aside"),  # nothing named
])
def test_only_the_forms_a_combine_uses_are_started_and_never_in_custom(sub, args, folder):
    local = Local()
    with pytest.raises(ValueError):
        gitsync._aside(sync_git(Recorder(), local), sub, args, folder=ROOT / folder, custom=ROOT / OWN_DIR)
    assert local.calls == []


@pytest.mark.parametrize("sub, args, folder", [
    ("commit", ["-F", "-"], OWN_DIR),  # never in Custom itself: the undo of a commit is made aside too (plan 22-31)
    ("commit", ["--amend", "-F", "-"], "aside"),
    ("commit", ["--no-verify", "-F", "-"], "aside"),
    ("commit", ["-a", "-F", "-"], "aside"),
    ("update-index", ["-z", "--index-info"], OWN_DIR),
    ("update-index", ["--refresh"], "aside"),
    ("read-tree", [OTHER_SHA], "aside"),  # it takes no input
])
def test_only_the_forms_an_undo_uses_are_started_with_input_and_never_in_custom(sub, args, folder):
    local = Local()
    git = sync_git(Recorder(), local)
    with pytest.raises(ValueError):
        gitsync._aside(git, sub, args, folder=ROOT / folder, custom=ROOT / OWN_DIR, data=b"x")
    assert local.calls == []


@pytest.mark.parametrize("sub, args, data, index", [
    ("read-tree", ["-u", OTHER_SHA], None, "own/index"),
    ("update-index", ["-z", "--index-info"], None, "own/index"),  # nothing to add
    ("update-index", ["--refresh"], b"x", "own/index"),
    ("write-tree", ["--missing-ok"], None, "own/index"),
    ("commit", [], None, "own/index"),
    ("write-tree", [], None, f"{OWN_DIR}/.git/index"),  # the list of Custom itself
])
def test_a_list_of_files_of_its_own_is_never_the_one_of_custom(sub, args, data, index):
    local = Local()
    with pytest.raises(ValueError):
        gitsync._own_index(sync_git(Recorder(), local), sub, args, ROOT / OWN_DIR, ROOT / index, data)
    assert local.calls == []


def test_the_new_files_are_written_in_a_step_of_their_own_before_a_file_is_replaced():
    words = ["M", "Symbols/A.kicad_sym", "A", "3DModels/new.step", "A", "3DModels/hidden.bak", "D", "3DModels/x", "A", "3DModels/x/y.step"]
    changes = "".join(word + chr(0) for word in words)
    local = Pulling(changes=changes)
    tree = "f" * 40
    local.set("check-ignore --no-index -z --stdin", 0, "3DModels/hidden.bak" + chr(0))
    for key, text in ((f"read-tree {SHA}", ""), ("update-index -z --index-info", ""), ("write-tree", tree + "\n"),
                      (f"read-tree -m -u {SHA} {tree}", "")):
        local.set(key, 0, text)
    outcome, _starter, local = run_pull(local)
    assert outcome.kind == gitsync.PULLED
    # the ignored file and the one whose folder name is still a file are left to the move forward
    new = blob_id(b"new 3DModels/new.step")
    assert local.stdin["update-index -z --index-info"] == [f"100644 {new}\t3DModels/new.step".encode() + bytes(1)]
    assert local.calls.index(f"read-tree -m -u {SHA} {tree}") + 1 == local.calls.index(MERGE_KEY)


@pytest.mark.parametrize("changes", ["A\0a.step\0A\0b.step\0", "M\0a.step\0D\0b.step\0"], ids=["only new", "none new"])
def test_there_is_no_such_step_when_there_is_nothing_to_protect_or_nothing_to_add(changes):
    outcome, _starter, local = run_pull(changes=changes)
    assert outcome.kind == gitsync.PULLED and not [call for call in local.calls if "read-tree" in call or "check-ignore" in call]


def test_the_forms_a_pull_uses_are_accepted_and_paths_go_to_git_on_stdin_nul_separated():
    seen = []

    def runner(argv, **kwargs):
        seen.append((argv, kwargs.get("input")))
        return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    git = sync_git(Recorder(), runner)
    folder = str(ROOT.resolve())
    for sub, args, paths in (
        ("merge", ["--ff-only", "--no-overwrite-ignore", OTHER_SHA], ()),
        ("update-ref", ["refs/remotes/origin/main", SHA], ()), ("update-ref", ["-d", "refs/remotes/origin/a/b"], ()),
        ("worktree", ["add", "--detach", "--no-checkout", folder, SHA], ()), ("worktree", ["remove", "--force", folder], ()),
        ("read-tree", ["-m", "-u", SHA, OTHER_SHA], ()),
        ("reset", ["-q", SHA, *gitsync._PATHS_FROM_STDIN], ["Symbols/a b.kicad_sym", "x/é.step"]),
    ):
        assert isinstance(gitsync._apply(git, sub, args, repo=ROOT, paths=paths), gitsync.gitops.GitRun)
    assert seen[6][1] == b"Symbols/a b.kicad_sym" + bytes(1) + "x/é.step".encode("utf-8") + bytes(1)
    assert all(kwargs_input is None for _argv, kwargs_input in seen[:6])
    combine = ["--no-ff", "--no-edit", "-X", "no-renames", "-m", "Combine changes from github.com", OTHER_SHA]
    for sub, args in (("read-tree", [SHA]), ("checkout-index", ["--all", "--quiet"]), ("merge", combine)):
        assert isinstance(
            gitsync._aside(git, sub, args, folder=ROOT / "aside", custom=ROOT / OWN_DIR), gitsync.gitops.GitRun
        )


def test_the_move_forward_is_one_merge_of_the_full_id_with_the_apply_policy():
    argv = gitsync._apply_argv(sync_git(), "merge", ["--ff-only", "--no-overwrite-ignore", OTHER_SHA], ROOT)
    assert argv == [
        "git-under-test", "--literal-pathspecs", "-c", "core.fsmonitor=false", "-c", "submodule.recurse=false",
        "-c", "core.quotepath=false", "-c", "merge.autoStash=false", "-c", "merge.directoryRenames=false", "-C", str(ROOT),
        "merge", "--ff-only", "--no-overwrite-ignore", OTHER_SHA,
    ]
    assert not [word for word in argv if "network" in word or word.startswith(("protocol.", "credential."))]


def test_a_pull_moves_forward_with_one_merge_call_and_tells_the_window_right_before_it():
    told = []
    local = Pulling()
    outcome, starter, local = run_pull(local, on_apply=lambda: told.append(list(local.calls)))
    assert outcome.kind == gitsync.PULLED and outcome.ok and outcome.level == Severity.SUCCESS
    assert outcome.text == "Pulled 2 commits from github.com. 2 files changed in Custom."
    assert outcome.files == ("Symbols/A.kicad_sym", "Symbols/B.kicad_sym")
    assert (outcome.ahead, outcome.behind, outcome.tip, outcome.host, outcome.branch) == (0, 0, OTHER_SHA, HOST, "main")
    assert outcome.note == "" and outcome.output == ()
    assert written_calls(local) == [MERGE_KEY]
    assert len(told) == 1 and MERGE_KEY not in told[0]  # told before the first write
    # the files are looked at once more after that, directly before the write
    between = local.calls[len(told[0]):local.calls.index(MERGE_KEY)]
    assert between[:3] == ["symbolic-ref -q --short HEAD", "rev-parse -q --verify HEAD", STATUS_KEY]
    assert between[3:] == ["check-ignore --no-index -z --stdin", f"read-tree {SHA}"]  # the new files first (this fake has no tree)
    subs = [call["argv"][call["argv"].index("-C") + 2] for call in starter.calls]
    assert subs == ["ls-remote"]  # the remote's newest commit was known: no fetch, and no network call for the update


def test_the_remotes_newest_commit_is_fetched_when_it_is_not_known_here():
    local = Pulling()
    local.set(f"rev-parse -q --verify {OTHER_SHA}^{{commit}}", 1, "")  # not known here, and still not after the fetch
    git, starter, local = pulling(local)
    starter.answers = [out(0, PULL_HEAD_LINE), out(0)]
    outcome = gitsync.pull(local.root, git=git)
    subs = [call["argv"][call["argv"].index("-C") + 2] for call in starter.calls]
    assert subs == ["ls-remote", "fetch"]
    assert outcome.kind == gittexts.OTHER_FAILURE and not outcome.ok  # the commit never arrived
    assert local.calls.count(MERGE_KEY) == 0  # a commit that did not arrive is never merged


def test_nothing_to_pull_when_the_remote_has_nothing_new_and_no_merge_runs():
    outcome, _starter, local = run_pull(ahead=2, behind=0)
    assert outcome.kind == gitsync.NOTHING_TO_PULL and outcome.ok
    assert outcome.text == "Nothing to pull: Custom already has everything from github.com."
    assert (outcome.ahead, outcome.behind, outcome.tip) == (2, 0, OTHER_SHA)
    assert MERGE_KEY not in local.calls


def test_a_remote_without_this_branch_or_an_empty_remote_has_nothing_to_pull():
    outcome, _starter, local = run_pull(listing=out(0, ""))
    assert outcome.kind == gitsync.NOTHING_TO_PULL and outcome.tip == ""
    other_branch = f"{OTHER_SHA}\trefs/heads/other\n"
    outcome, _starter, local = run_pull(listing=out(0, other_branch))
    assert outcome.kind == gitsync.NOTHING_TO_PULL
    assert MERGE_KEY not in local.calls


def test_both_sides_with_news_in_different_files_are_combined_outside_custom_and_the_counts_follow():
    steps = []
    outcome, _starter, local = run_pull(ahead=1, behind=2, mine="M\0Symbols/Mine.kicad_sym\0", on_step=steps.append)
    assert outcome.kind == gitsync.PULLED and outcome.level == Severity.SUCCESS
    assert outcome.text == (
        f"Pulled 2 commits from {HOST} and combined them with your 1 commit (one new commit). "
        "2 files changed in Custom. Use Git > Push to send yours."
    )
    assert [call for call in local.aside_calls if call.startswith("merge ")] == [COMBINE_KEY]
    added, removed, moved = [call for call in written_calls(local)]
    assert added.startswith("worktree add --detach --no-checkout ") and added.endswith(f" {MINE_SHA}")
    assert removed.startswith("worktree remove --force ")  # before the write into Custom, which is the same as for a plain move
    assert moved == MOVE_TO_COMBINED_KEY
    assert (outcome.ahead, outcome.behind, outcome.tip) == (2, 0, OTHER_SHA)  # the combining commit is ahead of the remote
    assert steps == [f"Contacting {HOST}...", "Combining the changes of both sides...", "Updating the files of Custom..."]


@pytest.mark.parametrize("way", ["refused", "other parents", "no folder"])
def test_a_combining_commit_that_could_not_be_made_writes_nothing_into_custom(way):
    local = Pulling(ahead=1, behind=2, mine="M\0Symbols/Mine.kicad_sym\0")
    if way == "refused":
        local.aside[COMBINE_KEY] = (1, "")
        local.aside["rev-parse -q --verify HEAD"] = (0, MINE_SHA + "\n")
        local.aside[f"rev-list --parents -n 1 {MINE_SHA}"] = (0, f"{MINE_SHA} {SHA}\n")
    elif way == "other parents":
        local.aside[f"rev-list --parents -n 1 {COMBINED_SHA}"] = (0, f"{COMBINED_SHA} {SHA} {OTHER_SHA}\n")
    else:
        local.aside[f"read-tree {MINE_SHA}"] = (128, "")
    told = []
    outcome, _starter, local = run_pull(local, on_apply=lambda: told.append(1))
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.text == gittexts.PULL_FAILED_UNCHANGED
    assert told == [] and not [call for call in local.calls if call.startswith("merge --")]
    assert local.content("Symbols/A.kicad_sym") == b"old Symbols/A.kicad_sym"
    if way == "refused":
        assert "a script said no" in outcome.output


def test_the_same_file_changed_on_both_sides_is_refused_with_its_name_and_starts_no_merge():
    told = []
    outcome, _starter, local = run_pull(
        ahead=1, behind=2, mine="M\0Symbols/A.kicad_sym\0", on_apply=lambda: told.append(1)
    )
    assert outcome.kind == gitsync.SAME_FILE and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files == ("Symbols/A.kicad_sym",)
    assert outcome.text == gittexts.pull_same_file(HOST, ["Symbols/A.kicad_sym"])
    assert (outcome.ahead, outcome.behind, outcome.tip) == (1, 2, OTHER_SHA)
    assert told == [] and written_calls(local) == [] and local.aside_calls == []


def test_a_combine_without_a_name_and_email_is_refused_before_anything_is_written():
    told = []
    outcome, _starter, local = run_pull(
        ahead=1, behind=2, mine="M\0Symbols/Mine.kicad_sym\0", identity=False, on_apply=lambda: told.append(1)
    )
    assert outcome.kind == gitsync.NO_IDENTITY and not outcome.ok
    assert outcome.text.startswith("Nothing was changed. Git does not know your name and email")
    assert "Git > Git Name and Email..." in outcome.text
    assert told == [] and written_calls(local) == [] and local.aside_calls == []


def test_a_move_forward_does_not_ask_for_a_name_and_email():
    outcome, _starter, local = run_pull(identity=False)
    assert outcome.kind == gitsync.PULLED
    assert not [call for call in local.calls if call.startswith("var ")]


def test_a_file_marked_for_a_commit_stops_a_combine_but_not_a_move_forward():
    status = "M  Symbols/Other.kicad_sym\0"
    outcome, _starter, local = run_pull(ahead=1, behind=2, mine="M\0Symbols/Mine.kicad_sym\0", status=status)
    assert outcome.kind == gitsync.UNCOMMITTED and outcome.files == ("Symbols/Other.kicad_sym",)
    assert outcome.text.startswith("Nothing was changed. These files are waiting for a commit")
    assert written_calls(local) == [] and local.aside_calls == []
    outcome, _starter, _local = run_pull(status=status)
    assert outcome.kind == gitsync.PULLED


def test_no_common_history_is_refused_and_never_joined():
    local = Pulling()
    local.set(f"merge-base HEAD {OTHER_SHA}", 1, "")
    outcome, _starter, local = run_pull(local)
    assert outcome.kind == gitsync.UNRELATED and outcome.text == gittexts.not_made_from_custom(HOST)
    assert MERGE_KEY not in local.calls


@pytest.mark.parametrize("status", [" M Symbols/A.kicad_sym\0", "M  Symbols/A.kicad_sym\0", " D Symbols/A.kicad_sym\0",
                                    "?? Symbols/B.kicad_sym\0", "?? symbols/a.kicad_sym\0"])
def test_uncommitted_work_in_the_way_refuses_with_the_names_and_starts_no_merge(status):
    told = []
    outcome, _starter, local = run_pull(status=status, on_apply=lambda: told.append(1))
    assert outcome.kind == gitsync.UNCOMMITTED and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.text.startswith("Nothing was changed. These files have changes that are not committed")
    assert outcome.files and outcome.files[0] in outcome.text
    assert (outcome.ahead, outcome.behind) == (0, 2)
    assert told == [] and MERGE_KEY not in local.calls


def test_other_uncommitted_work_is_no_reason_to_refuse():
    outcome, _starter, _local = run_pull(status=" M Symbols/Other.kicad_sym\0?? notes.txt\0")
    assert outcome.kind == gitsync.PULLED


def test_at_most_five_files_are_named_in_the_sentence_and_all_are_in_the_outcome():
    changes = "".join(f"M\0Symbols/L{n}.kicad_sym\0" for n in range(8))
    status = "".join(f" M Symbols/L{n}.kicad_sym\0" for n in range(8))
    outcome, _starter, _local = run_pull(changes=changes, status=status)
    assert len(outcome.files) == 8
    assert outcome.text.count("Symbols/L") == 5 and "and 3 more" in outcome.text


def test_an_unfinished_step_right_before_the_update_refuses_and_writes_nothing(monkeypatch):
    calls = []

    def busy(ctx, repo):
        calls.append(1)
        return "a merge" if len(calls) > 1 else None  # clear at the preflight, set once the network has answered

    monkeypatch.setattr(gitsync.gitops, "busy_operation", busy)
    outcome, _starter, local = run_pull()
    assert outcome.kind == gitsync.UNFINISHED and outcome.text == gittexts.UNFINISHED_STEP
    assert MERGE_KEY not in local.calls


def test_a_cancel_before_the_update_changes_nothing_and_never_tells_the_window():
    told = []
    outcome, _starter, local = run_pull(stop=lambda: True, on_apply=lambda: told.append(1))
    assert outcome.kind == gitsync.CANCELLED and outcome.text == "Cancelled. Nothing was changed."
    assert told == [] and MERGE_KEY not in local.calls


def test_a_stop_asked_after_the_listing_cancels_before_the_update():
    state = {"asked": 0}

    def stop():
        state["asked"] += 1
        return state["asked"] >= 2  # not after the listing, yes right before the update

    told = []
    outcome, _starter, local = run_pull(stop=stop, on_apply=lambda: told.append(1))
    assert outcome.kind == gitsync.CANCELLED and told == []
    assert MERGE_KEY not in local.calls


# -- an update that ended badly: the success with a warning, nothing to undo, and the undo against the recorded commit -----


def test_a_move_that_ended_at_the_wanted_commit_is_a_success_with_a_warning_when_git_did_not_end_well():
    outcome, _starter, local = run_pull(merge=(1, ""))  # a script of the user ended with an error after the files were in
    assert outcome.kind == gitsync.PULLED and outcome.level == Severity.SUCCESS and outcome.ok
    assert outcome.note == (
        "The update is complete, but Git did not end normally afterwards. Press Show to see what it said."
    )
    assert outcome.text == "Pulled 2 commits from github.com. 2 files changed in Custom."
    assert written_calls(local) == [MERGE_KEY]  # nothing is undone


def test_a_failed_update_that_changed_nothing_says_so_and_undoes_nothing():
    outcome, _starter, local = run_pull(Pulling(merge=(1, ""), moves=False, writes=False))
    assert outcome.kind == gitsync.UPDATE_FAILED and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.text == gittexts.PULL_FAILED_UNCHANGED
    assert written_calls(local) == [MERGE_KEY]


def test_another_program_using_custom_is_reported_when_nothing_was_written():
    local = Pulling(merge=(128, ""), moves=False, writes=False)
    local.errors[MERGE_KEY] = b"fatal: Unable to create '/x/index.lock': File exists.\n"
    outcome, _starter, _local = run_pull(local)
    assert outcome.kind == gitsync.UPDATE_FAILED
    assert outcome.text == "Another program is using Custom right now. Nothing was changed. Close it (or wait a few minutes), then try again."


@pytest.mark.parametrize("ahead", [0, 1], ids=["move forward", "combine"])
def test_an_update_that_stopped_halfway_is_undone_file_by_file_to_the_recorded_commit(ahead):
    """Changed in 22-28: the app writes each file back itself, after a look at it; no checkout, no moved branch, no abort."""
    changes = "M\0Symbols/A.kicad_sym\0A\0Symbols/B.kicad_sym\0D\0Symbols/C.kicad_sym\0"
    local = Pulling(ahead=ahead, behind=2, changes=changes, mine="M\0Symbols/Mine.kicad_sym\0" if ahead else "", merge=(1, "x"), moves=False)
    outcome, _starter, local = run_pull(local)
    assert outcome.kind == gitsync.UPDATE_FAILED and outcome.text == gittexts.PULL_UNDONE
    assert local.content("Symbols/A.kicad_sym") == b"old Symbols/A.kicad_sym"
    assert local.content("Symbols/B.kicad_sym") is None
    assert local.content("Symbols/C.kicad_sym") == b"old Symbols/C.kicad_sym"
    assert f"cat-file --filters {local.before}:Symbols/A.kicad_sym" in local.calls  # the recorded commit, never HEAD
    assert [call for call in written_calls(local) if not call.startswith("worktree")] == [MOVE_TO_COMBINED_KEY if ahead else MERGE_KEY]
    assert (outcome.ahead, outcome.behind) == (ahead, 2)  # what Custom and the remote hold is still as the check found it


def test_git_s_list_of_files_goes_back_only_where_it_holds_the_update(monkeypatch):
    monkeypatch.setattr(gitsync.time, "sleep", lambda seconds: None)
    local = Pulling(merge=(1, "x"), moves=False)
    reset = f"reset -q {SHA} {PATHS}"
    new = {path: blob_id(b"new " + path.encode()) for _letter, path in local.changed}
    local.set("ls-files -s -z", 0, "".join(f"100644 {sha} 0\t{path}\0" for path, sha in new.items()))
    local.set(reset, 0, "")
    outcome, _starter, local = run_pull(local)
    assert set(local.stdin[reset]) == {b"Symbols/A.kicad_sym" + bytes(1) + b"Symbols/B.kicad_sym" + bytes(1)}
    assert len(local.stdin[reset]) == 4  # another Git program may hold the list for a moment
    # the stand-in never changes the list, so the answer must not claim that all is as it was
    assert outcome.kind == gitsync.UPDATE_HALFWAY and outcome.files == ("Symbols/A.kicad_sym", "Symbols/B.kicad_sym")


def test_no_file_is_touched_when_another_program_moved_custom_while_the_update_ran():
    local = Pulling(merge=(1, "x"), result=THIRD_SHA)
    outcome, _starter, local = run_pull(local)
    assert outcome.kind == gitsync.UPDATE_HALFWAY and outcome.text == (
        "The update did not finish, and another program moved Custom to another commit or branch meanwhile, so the app left all "
        "files as they are. Close any other Git program that uses Custom, "
        "then look at Git > Commit Changes... and Git > History... before you go on."
    )
    assert written_calls(local) == [MERGE_KEY]
    assert local.content("Symbols/A.kicad_sym") == b"new Symbols/A.kicad_sym"


def test_a_file_that_cannot_be_put_back_is_named_and_nothing_claims_all_is_well():
    local = Pulling(merge=(1, "x"), moves=False)
    local.set(f"cat-file --filters {SHA}:Symbols/A.kicad_sym", 128, "")  # Git cannot give the old version
    outcome, _starter, local = run_pull(local)
    assert outcome.kind == gitsync.UPDATE_HALFWAY and not outcome.ok and outcome.level == Severity.ERROR
    assert outcome.files == ("Symbols/A.kicad_sym",)
    assert outcome.text == (
        "The update stopped halfway and these files could not be put back: Symbols/A.kicad_sym. "
        "Close the programs that use them, then press Git > Pull again."
    )
    assert "nothing was changed" not in outcome.text.lower()


def test_a_file_that_could_not_be_replaced_is_named_in_the_undone_sentence():
    local = Pulling(merge=(1, ""), moves=False)
    local.errors[MERGE_KEY] = b"error: unable to unlink old 'Symbols/A.kicad_sym': Invalid argument\n"
    outcome, _starter, _local = run_pull(local)
    assert outcome.kind == gitsync.UPDATE_FAILED
    assert outcome.text == (
        "Symbols/A.kicad_sym is in use, so the update was undone and nothing was changed. "
        "Close the program that has it open, then pull again."
    )
    assert outcome.files == ("Symbols/A.kicad_sym",)


def test_the_pull_sentences_name_the_host_what_changed_and_what_to_do_next():
    assert gittexts.pulled(HOST, 1, 1) == f"Pulled 1 commit from {HOST}. 1 file changed in Custom."
    assert gittexts.pulled(HOST, 3, 4) == f"Pulled 3 commits from {HOST}. 4 files changed in Custom."
    assert gittexts.pull_in_use(["a.kicad_sym", "b.kicad_mod"]).startswith("Nothing was changed. These files are in use")
    assert "Close the programs" in gittexts.pull_in_use(["a.kicad_sym", "b.kicad_mod"])
    assert gittexts.PULL_CANCELLED == "Cancelled. Nothing was changed."
    assert gittexts.UPDATE_NOT_STOPPABLE == "The update cannot be stopped halfway."
    assert gittexts.update_undone_in_use(["a", "b"]) == (
        "These files are in use, so the update was undone and nothing was changed: a, b. "
        "Close the programs that have them open, then pull again."
    )
    assert gittexts.parts_no_longer_pass(1, ["LM324N"]) == (
        "After this update 1 part no longer passes the atomic rule: LM324N. "
        "Open Libraries > Check Atomic Parts... to see why."
    )
    seven = gittexts.parts_no_longer_pass(7, [f"P{n}" for n in range(7)])
    assert sum(f"P{n}," in seven or f"P{n} " in seven for n in range(7)) == 5 and "and 2 more" in seven


def test_the_gittexts_of_the_interim_versions_are_gone():
    for name in ("pull_both_sides", "PULL_FAILED_CHANGED", "UPDATE_HALFWAY_BRANCH", "UPDATE_HALFWAY_OPEN"):
        assert not hasattr(gittexts, name)
    assert not hasattr(gitsync, "BOTH")


# -- the pure decisions ---------------------------------------------------------------------------------------------------


def test_overlap_is_the_same_file_changed_on_both_sides_decided_without_regard_to_case():
    assert gitsync.overlap(["a/x.kicad_sym", "b.txt"], ["c.txt", "a/x.kicad_sym"]) == ["a/x.kicad_sym"]
    assert gitsync.overlap(["Foo.kicad_mod"], ["foo.kicad_mod"]) == ["Foo.kicad_mod"]
    assert gitsync.overlap([("M", "A/X.txt")], [("D", "a/x.txt")]) == ["A/X.txt"]  # a deletion against a change is one path


def test_overlap_counts_a_file_against_a_folder_of_that_name_in_both_directions():
    assert gitsync.overlap(["3DModels/set"], ["3DModels/set/one.step"]) == ["3DModels/set"]
    assert gitsync.overlap(["3DModels/set/one.step"], ["3DModels/set"]) == ["3DModels/set"]
    assert gitsync.overlap(["3DModels/SET/one.step"], ["3dmodels/set"]) == ["3dmodels/set"]


def test_overlap_of_disjoint_sets_is_nothing_and_the_result_is_sorted_and_counts_each_file_once():
    assert gitsync.overlap(["a.txt", "b/c.txt"], ["d.txt", "b/e.txt"]) == []
    assert gitsync.overlap(["b.txt", "A.txt", "a.TXT"], ["a.txt", "B.txt"]) == ["A.txt", "b.txt"]
    assert gitsync.overlap([], ["a.txt"]) == [] and gitsync.overlap(["a.txt"], []) == []


def test_a_rename_counts_on_both_names():
    # git_changed_between gives a rename as a deletion and an addition, so a rename on one side overlaps a change of either name
    renamed = [("D", "Symbols/Old.kicad_sym"), ("A", "Symbols/New.kicad_sym")]
    assert gitsync.overlap(renamed, [("M", "Symbols/Old.kicad_sym")]) == ["Symbols/Old.kicad_sym"]
    assert gitsync.overlap(renamed, [("A", "symbols/new.kicad_sym")]) == ["Symbols/New.kicad_sym"]
    assert gitsync.overlap(renamed, [("M", "Symbols/Other.kicad_sym")]) == []


def test_the_files_marked_for_a_commit_are_the_ones_with_a_first_status_column():
    got = gitsync.staged_paths(entries(("M ", "b.txt"), (" M", "x.txt"), ("??", "y.txt"), ("A ", "a.txt"), ("UU", "c.txt")))
    assert got == ["a.txt", "b.txt", "c.txt"]


def entries(*items):
    from kicad_lib_manager.gitops import StatusEntry

    return [StatusEntry(code, path) for code, path in items]


def test_overlap_of_uncommitted_files_and_the_update_is_decided_without_regard_to_case(tmp_path):
    changes = [("M", "Symbols/Atomic_A.kicad_sym"), ("A", "Footprints/New.pretty/Foo.kicad_mod")]
    got = gitsync.uncommitted_in_the_way(
        tmp_path, entries((" M", "symbols/atomic_a.kicad_sym"), ("??", "Footprints/New.pretty/foo.kicad_mod")), changes
    )
    assert got == ["Footprints/New.pretty/foo.kicad_mod", "symbols/atomic_a.kicad_sym"]


def test_a_file_and_a_folder_of_the_same_name_overlap_in_both_directions(tmp_path):
    # the update adds a file where the user has a folder with files, and a folder where the user has a file
    got = gitsync.uncommitted_in_the_way(tmp_path, entries(("??", "3DModels/set/one.step")), [("A", "3DModels/set")])
    assert got == ["3DModels/set/one.step"]
    got = gitsync.uncommitted_in_the_way(tmp_path, entries(("??", "3DModels/set")), [("A", "3DModels/set/one.step")])
    assert got == ["3DModels/set"]


def test_disjoint_paths_do_not_overlap_and_the_result_is_sorted(tmp_path):
    assert gitsync.uncommitted_in_the_way(tmp_path, entries((" M", "a.txt"), ("??", "b/c.txt")), [("M", "d.txt")]) == []
    got = gitsync.uncommitted_in_the_way(tmp_path, entries((" M", "b.txt"), (" M", "a.txt")), [("M", "a.txt"), ("M", "b.txt")])
    assert got == ["a.txt", "b.txt"]


def test_a_deletion_against_a_change_is_one_path(tmp_path):
    assert gitsync.uncommitted_in_the_way(tmp_path, entries((" D", "a.txt")), [("M", "a.txt")]) == ["a.txt"]
    assert gitsync.uncommitted_in_the_way(tmp_path, entries((" M", "a.txt")), [("D", "a.txt")]) == ["a.txt"]


def test_a_file_that_exists_on_the_disk_where_the_update_adds_one_counts_although_git_lists_nothing(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "hidden.bak").write_text("mine\n", encoding="utf-8")
    assert gitsync.uncommitted_in_the_way(tmp_path, [], [("A", "x/hidden.bak"), ("A", "x/other.txt")]) == ["x/hidden.bak"]
    # what has to move is named: the file that stands where a folder is wanted, not the file that would lie in it
    assert gitsync.uncommitted_in_the_way(tmp_path, [], [("A", "x/hidden.bak/new.txt")]) == ["x/hidden.bak"]


def test_a_hidden_file_in_the_way_of_a_pull_is_not_sent_to_commit_changes():
    """22-REVIEW-3 IN-02: Commit Changes does not list it. A file that can be committed comes first."""
    prepared = gitsync.Prepared(Path("Custom"), None, "", "github.com", "main")
    found = gitsync.uncommitted(prepared, (), ["3DModels/a.step"], entries((" M", "b.txt")))
    assert found.text == (
        "Nothing was changed. The update would overwrite 3DModels/a.step, and Git does not list it because of a .gitignore rule. "
        "Move or rename it, then pull."
    )
    found = gitsync.uncommitted(prepared, (), ["3DModels/a.step", "b.txt"], entries((" M", "b.txt")))
    assert found.files == ("b.txt",) and found.text.endswith("b.txt. Commit them first (Git > Commit Changes...), then pull.")


def test_locked_files_leaves_out_what_does_not_exist_what_is_added_and_what_can_be_written(tmp_path):
    (tmp_path / "ok.txt").write_text("1\n", encoding="utf-8")
    changes = [("M", "ok.txt"), ("D", "gone.txt"), ("A", "new.txt"), ("M", "sub")]
    (tmp_path / "sub").mkdir()
    assert gitsync.locked_files(tmp_path, changes) == []


def test_the_ancestors_of_a_path():
    assert gitsync._ancestors("a/b/c.txt") == ["a", "a/b"] and gitsync._ancestors("c.txt") == []


@pytest.mark.skipif(sys.platform != "win32", reason="a file held open without sharing is a Windows lock")
def test_a_file_another_program_holds_open_is_found_and_a_read_only_file_is_left_to_git(tmp_path):
    from gitfixtures import locked_file

    held = tmp_path / "held.kicad_sym"
    held.write_text("a\n", encoding="utf-8")
    free = tmp_path / "free.kicad_sym"
    free.write_text("b\n", encoding="utf-8")
    read_only = tmp_path / "read_only.kicad_sym"
    read_only.write_text("c\n", encoding="utf-8")
    read_only.chmod(stat.S_IREAD)
    changes = [("M", "held.kicad_sym"), ("M", "free.kicad_sym"), ("D", "read_only.kicad_sym")]
    try:
        with locked_file(held):
            assert gitsync.locked_files(tmp_path, changes) == ["held.kicad_sym"]
        assert gitsync.locked_files(tmp_path, changes) == []  # the lock is gone with the block
        assert held.read_text(encoding="utf-8") == "a\n"  # looking changed nothing
    finally:
        read_only.chmod(stat.S_IWRITE | stat.S_IREAD)
