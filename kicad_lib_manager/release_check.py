"""The one release lookup of D-03 (Phase 21; PKG-06): is there a newer stable release of this app on GitHub?

latest_release asks api.github.com for the latest non-draft, non-prerelease release of the tool repository.
The request carries no token, password, cookie or personal detail (Accept, the API version and a generic
User-Agent only), and redirects stay inside https://api.github.com/. The answer is untrusted: a body over
256 KB is refused, every field is type-checked, the tag must be three numbers, and the page address is built
from the owner, the repository and the checked tag, never taken from the answer. Every failure (no network,
a slow or odd answer, a rate limit) answers None and nothing is logged or printed here: the caller says
nothing either. Nothing is downloaded or installed. Stdlib only; Qt-free.
"""

import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass

OWNER = "sylvanoMTL"
REPO = "kicad-lib-manager"
API_URL = f"https://api.github.com/repos/{OWNER}/{REPO}/releases/latest"
MAX_BYTES = 256 * 1024
TIMEOUT = 10.0
_API_PREFIX = "https://api.github.com/"
_USER_AGENT = "kicad-lib-manager"
# v3.1.0 or 3.1.0: three numbers of 1 to 4 digits, nothing else (no suffix, no path segment, no space)
_TAG_RE = re.compile(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})")


@dataclass(frozen=True)
class Release:
    version: tuple[int, int, int]
    tag: str  # checked against _TAG_RE

    @property
    def text(self) -> str:
        """The version as dotted numbers, for example 3.1.0."""
        return ".".join(str(part) for part in self.version)

    @property
    def page(self) -> str:
        """The release page, built from the checked tag; the address in GitHub's answer is never used."""
        return f"https://github.com/{OWNER}/{REPO}/releases/tag/{self.tag}"


def parse_version(text) -> tuple[int, int, int] | None:
    """(major, minor, patch) of a tag such as v3.1.0 or 3.1.0, else None (a non-string, a suffix, a path)."""
    if not isinstance(text, str):
        return None
    found = _TAG_RE.fullmatch(text.strip())
    if found is None:
        return None
    major, minor, patch = (int(group) for group in found.groups())
    return major, minor, patch


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only when it stays inside https://api.github.com/ (a renamed repository redirects there)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not isinstance(newurl, str) or not newurl.startswith(_API_PREFIX):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _build_opener() -> urllib.request.OpenerDirector:
    """An opener with no proxy-auth, cookie or credential handler of its own and the redirect rule above."""
    return urllib.request.build_opener(_SameHostRedirect())


def _default_opener(request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    """(status, body capped at MAX_BYTES + 1) of one request; an HTTP error status is an answer, not a raise."""
    try:
        with _build_opener().open(request, timeout=timeout) as response:
            return response.status, response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        return e.code, b""


def latest_release(
    *,
    opener: Callable[[urllib.request.Request, float], tuple[int, bytes]] | None = None,
    timeout: float = TIMEOUT,
) -> Release | None:
    """The latest stable release GitHub shows, or None for anything else (never raises).

    opener(request, timeout) returns (status, body) or raises; the default one uses urllib and is looked up
    when the function runs, so a test can replace it.
    """
    request = urllib.request.Request(
        API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": _USER_AGENT,
        },
        method="GET",
    )
    try:
        status, body = (opener or _default_opener)(request, timeout)
    except (OSError, ValueError, TimeoutError):
        return None
    if status != 200 or not isinstance(body, (bytes, bytearray)) or len(body) > MAX_BYTES:
        return None
    try:
        data = json.loads(bytes(body).decode("utf-8"))
    except (ValueError, RecursionError, UnicodeDecodeError):
        return None
    if not isinstance(data, dict) or data.get("draft") is not False or data.get("prerelease") is not False:
        return None
    tag = data.get("tag_name")
    version = parse_version(tag)
    if version is None:
        return None
    return Release(version, tag.strip())


def newer_than(current: str, release: Release | None) -> Release | None:
    """The release when it is strictly newer than the running version `current`, else None (also for an unreadable one)."""
    if release is None:
        return None
    running = parse_version(current)
    if running is None or release.version <= running:
        return None
    return release


def available_line(release: Release) -> str:
    """The one log line of D-03 for a newer release."""
    return (
        f"KiCad Library Manager {release.text} is available on GitHub. "
        f"Help > Download Version {release.text}... opens its page."
    )


def menu_text(release: Release) -> str:
    """The text of the Help item once a newer release is known (mnemonic V)."""
    return f"Download &Version {release.text}..."
