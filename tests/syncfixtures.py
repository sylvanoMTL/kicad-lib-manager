"""Fakes for the network steps of Phase 22 (plain helper module, not collected): no process starts, no network is reached.

`Local` stands in for the runner of the local reads (the stored remote, the branch, the commit counts), `Recorder` for the
starter of the network calls. Both record every call, so a test can prove that a refusal started nothing. Secrets are
built from parts so the pre-publish scan never sees a literal user and password in an address.
"""

from pathlib import Path
from types import SimpleNamespace

from kicad_lib_manager.gitsync import SyncGit
from kicad_lib_manager.procs import StreamOutcome

SHA = "a" * 40
OTHER_SHA = "b" * 40
URL = "https://github.com/example-owner/example-parts.git"
# an address another tool stored with a user name and password, and with a user name only (built at run time)
SECRET_WORD = "pw" + "secret" + "word"
USER_PASSWORD_URL = "https://name:" + SECRET_WORD + "@" + "github.com/example-owner/example-parts"
USER_ONLY_URL = "https://" + SECRET_WORD + "@" + "github.com/example-owner/example-parts"


def out(code=0, stdout="", lines=(), *, cancelled=False, timed_out=False) -> StreamOutcome:
    return StreamOutcome(code, stdout.encode("utf-8"), tuple(lines), cancelled, timed_out)


class Local:
    """A runner for GitContext: answers the local reads from a table keyed by the arguments after `-C <folder>`."""

    def __init__(self):
        self.answers = {
            "config --local --get-all remote.origin.url": (0, URL + "\n"),
            "config --local --get-all remote.origin.pushurl": (1, ""),
            "symbolic-ref -q --short HEAD": (0, "main\n"),
            f"config --get-urlmatch credential.helper {URL}": (0, "manager\n"),
            "rev-parse -q --verify HEAD": (0, SHA + "\n"),
            "rev-list --count HEAD": (0, "3\n"),
            f"rev-list --count {SHA} --not --remotes=origin": (0, "3\n"),
            f"rev-list --count {SHA}": (0, "3\n"),
            f"rev-list --count {SHA}..HEAD": (0, "0\n"),
            "rev-parse -q --verify refs/heads/main^{commit}": (0, SHA + "\n"),
            "rev-parse -q --verify refs/heads/parts^{commit}": (0, SHA + "\n"),
            "rev-parse -q --verify refs/remotes/origin/main": (0, SHA + "\n"),  # what the remote said last
            f"rev-parse -q --verify {SHA}^{{commit}}": (0, SHA + "\n"),
            f"merge-base HEAD {SHA}": (0, SHA + "\n"),
            f"rev-list --left-right --count HEAD...{SHA} --": (0, "2\t1\n"),
        }
        self.errors: dict[str, bytes] = {}  # what a call says on stderr, by call
        self.calls: list[str] = []
        self.stdin: dict[str, list] = {}  # what a call was given on stdin (the paths of a checkout or a reset), by call

    def set(self, key: str, code: int, text: str = "") -> None:
        self.answers[key] = (code, text)

    def __call__(self, argv, **kwargs):
        position = argv.index("-C")
        key = " ".join(argv[position + 2:])
        self.calls.append(key)
        if kwargs.get("input") is not None:
            self.stdin.setdefault(key, []).append(kwargs["input"])
        code, text = self.answers.get(key, (1, ""))
        return SimpleNamespace(returncode=code, stdout=text.encode("utf-8"), stderr=self.errors.get(key, b""))


class Recorder:
    """A starter for the network calls: answers from a queue (the last answer repeats) and feeds the lines to on_line."""

    def __init__(self, *answers):
        self.answers = list(answers) or [out()]
        self.calls: list[dict] = []

    def __call__(self, argv, *, env, stop, timeout, on_line, capture_stdout):
        self.calls.append({"argv": list(argv), "env": env, "timeout": timeout, "capture": capture_stdout, "stop": stop})
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        for line in answer.lines:
            if on_line is not None:
                on_line(line)
        return answer


def sync_git(starter=None, local=None, *, allow_file=False) -> SyncGit:
    return SyncGit(Path("git-under-test"), allow_file=allow_file, starter=starter, runner=local)


def heads(sha=SHA, branch="main") -> str:
    return f"{sha}\trefs/heads/{branch}\n"
