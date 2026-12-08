"""What a User Guide picture may not show (T-22-63): a text that belongs to this PC, this account or a real address.

``refused(text)`` answers why a text is refused, or None. The capture runs it on every text of every window it records
(``capture_pictures.widget_texts``), and ``scan_bytes`` runs the same rules over a finished ``.pic`` file, so a test can
read the committed pictures as well. Made-up samples use the neutral names of ``scripts/guide/sample.py``: the folder
``C:\\KiCad\\Example_Parts``, the person ``Alex Example`` and the domain example.com.

Standard library only.
"""

import getpass
import os
import re
import socket
import subprocess
from pathlib import Path

# A folder of a made-up sample: a drive path is allowed only below one of these roots
SAMPLE_ROOTS = ("KiCad", "Example")
SAMPLE_DOMAINS = ("example.com", "example.org", "example.net")

_DRIVE_PATH = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]):[\\/]+([^\\/\s]*)")
_GIT_BASH_PATH = re.compile(r"(?<![\w:/.])/[A-Za-z]/(?:Users|Git_Repo_Clones|Documents|home)\b")
_HOME_FOLDER = re.compile(r"[\\/](?:Users|home)[\\/]|AppData|%USERPROFILE%|%LOCALAPPDATA%|%APPDATA%", re.IGNORECASE)
_EMAIL = re.compile(r"([A-Za-z0-9._%+-]+)@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
_TEMP_FOLDER = re.compile(r"doc-pictures|guide-pictures", re.IGNORECASE)


def _own_names() -> tuple[str, ...]:
    """The names of this account and this computer, lower case: they never belong in a picture."""
    names = set()
    for source in (getpass.getuser, socket.gethostname, lambda: Path.home().name, lambda: os.environ.get("USERNAME", "")):
        try:
            value = source()
        except Exception:
            continue
        if value and len(value) >= 4:
            names.add(value.lower())
    return tuple(sorted(names))


def _deny_terms() -> tuple[str, ...]:
    """The owner's deny terms, when this clone names a file (git config prepublish.denyTermsFile); none otherwise."""
    try:
        done = subprocess.run(
            ["git", "config", "--get", "prepublish.denyTermsFile"], capture_output=True, text=True, timeout=10, check=False
        )
        path = Path(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip() else None
        if path is None or not path.is_file():
            return ()
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except (OSError, subprocess.SubprocessError):
        return ()
    return tuple(line.strip().lower() for line in lines if line.strip() and not line.lstrip().startswith("#"))


_OWN = _own_names()
_DENY = _deny_terms()


def refused(text: str, *, recorded: bool = False) -> str | None:
    """Why ``text`` may not be on a picture (the rule, never the text), or None when it may.

    ``recorded`` is for text read back out of a finished recording, where a stray character of the file's own framing can
    stick to the front of a string: an address then needs a name of two characters or more before the @.
    """
    if not text:
        return None
    for match in _DRIVE_PATH.finditer(text):
        if match.group(2).lower() not in {root.lower() for root in SAMPLE_ROOTS}:
            return "a drive path of this PC"
    if _GIT_BASH_PATH.search(text) or _HOME_FOLDER.search(text):
        return "a home folder or a user folder"
    if _TEMP_FOLDER.search(text):
        return "a folder of this run"
    for match in _EMAIL.finditer(text):
        if recorded and len(match.group(1)) < 2:
            continue
        if match.group(2).lower() not in SAMPLE_DOMAINS:
            return "an e-mail address that is not at example.com"
    lowered = text.lower()
    for name in _OWN:
        if re.search(rf"(?<![a-z0-9]){re.escape(name)}(?![a-z0-9])", lowered):
            return "a name of this account or computer"
    for term in _DENY:
        if term in lowered:
            return "a deny term of the owner"
    return None


def scan_bytes(data: bytes) -> str | None:
    """The same rules over a finished recording: its text is stored as UTF-16 (ASCII for some strings), so read both."""
    for decoded in (data.decode("utf-16-le", errors="ignore"), data[1:].decode("utf-16-le", errors="ignore"),
                    data.decode("latin-1", errors="ignore")):
        for chunk in re.split(r"[\x00-\x08\x0b-\x1f]+", decoded):
            why = refused(chunk, recorded=True)
            if why:
                return why
    return None
