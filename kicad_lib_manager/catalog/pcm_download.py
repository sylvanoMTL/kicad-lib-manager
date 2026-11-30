"""Download one package zip of KiCad's add-on list, checked while it streams (Phase 17; D-38, D-43, D-47).

download_package reads the zip in 256 KB chunks into a ".part" file beside its destination, hashes it as it goes
and renames it to the destination only when its SHA-256 is the one KiCad's list publishes. Every failure deletes
the part file and gives an Issue (never an exception). The address and every redirect must be https with a DNS
host name (no IP address, localhost, user name or port); the size is capped by what the list says; Cancel is
checked before every chunk; progress goes out at most once per whole per cent.

This is a NETWORK module: the commit path cannot import it (tests/test_catalog_layering.py), it starts no
process, and the test suite replaces _default_opener with one that answers offline. Qt-free.
"""

import hashlib
import http.client
import ipaddress
import os
import re
import socket
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from ..models import Issue, Severity

CHUNK = 256 * 1024
TIMEOUT = 30.0  # seconds one read may wait: the stall rule
MAX_REDIRECTS = 5
MAX_BYTES = 600 * 1024 * 1024
_USER_AGENT = "kicad-lib-manager"
_LABEL_RE = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_TLD_RE = re.compile(r"[a-z]{2,63}|xn--[a-z0-9-]{1,59}")
_REDIRECT_CODES = frozenset({300, 301, 302, 303, 305, 307, 308})

OFFLINE_TEXT = "The download could not reach the server. Check your internet connection, then try again."
SLOW_TEXT = "The server took too long to answer. Try again later."
MISMATCH_TEXT = (
    "The downloaded file does not match the check value KiCad's list publishes for it. Nothing was installed."
)
ADDRESS_TEXT = (
    "The download address in KiCad's list is not a safe web address (https with a host name), "
    "so nothing was downloaded."
)
REDIRECTS_TEXT = (
    "The download address in KiCad's list sends the request on too many times, so nothing was downloaded."
)
TOO_LARGE_TEXT = "The download is larger than KiCad's list says, so it was stopped and deleted."
HTTP_TEXT = "The server answered with an error ({status}). Try again later."
STOPPED_TEXT = "The download was stopped. Nothing was installed."
WRITE_TEXT = "The download could not be saved: {reason}"


def _error(code: str, text: str) -> Issue:
    return Issue(Severity.ERROR, code, text)


def safe_address(url) -> bool:
    """True for an https address with a DNS host name and no user name, port or odd character (D-43)."""
    if not isinstance(url, str) or any(ord(ch) <= 32 or ord(ch) == 127 or ch == "\\" for ch in url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname
    if parts.scheme != "https" or not host or "@" in parts.netloc or port is not None:
        return False
    try:
        ipaddress.ip_address(host)
        return False  # an IP literal
    except ValueError:
        pass
    labels = host.split(".")
    if len(host) > 253 or len(labels) < 2 or host == "localhost" or host.endswith(".localhost"):
        return False
    return all(_LABEL_RE.fullmatch(label) for label in labels) and _TLD_RE.fullmatch(labels[-1]) is not None


class _UnsafeRedirect(Exception):
    """A redirect to an address that fails safe_address (never leaves this module)."""


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow at most MAX_REDIRECTS redirects, each to an address that passes safe_address; any other is refused."""

    max_redirections = MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not safe_address(newurl):
            raise _UnsafeRedirect(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _build_opener(*handlers) -> urllib.request.OpenerDirector:
    """An opener with the redirect rule above; it never adds cookies or credentials (extra handlers are for tests)."""
    return urllib.request.build_opener(_SafeRedirect(), *handlers)


def _default_opener(request: urllib.request.Request, timeout: float):
    """The open response of one request; an HTTP error status is raised as urllib.error.HTTPError."""
    return _build_opener().open(request, timeout=timeout)


def _length(response) -> int:
    """The Content-Length the server sent, or 0 when it sent none or an odd value."""
    try:
        value = int(response.headers.get("Content-Length", 0))
    except (AttributeError, TypeError, ValueError):
        return 0
    return value if value > 0 else 0


class _Progress:
    """Passes (done, total) on at most once per whole per cent; with no total, once per chunk."""

    def __init__(self, callback: Callable | None, total: int):
        self.callback = callback
        self.total = total
        self.last_key = None
        self.last_pair = None

    def update(self, done: int) -> None:
        if self.callback is None:
            return
        key = done * 100 // self.total if self.total else done
        if key != self.last_key:
            self.last_key = key
            self.last_pair = (done, self.total)
            self.callback(done, self.total)

    def finish(self, done: int) -> None:
        if self.callback is not None and self.last_pair != (done, self.total):
            self.last_pair = (done, self.total)
            self.callback(done, self.total)


def _stream(response, part: Path, sha256: str, max_bytes: int, progress, cancel) -> Issue | None:
    """Read the body into part, hashing it; the Issue that stops it, or None when the digest is the published one."""
    status = getattr(response, "status", 200)
    if status != 200:
        return _error("catalog.download_http", HTTP_TEXT.format(status=status))
    total = _length(response)
    if total > max_bytes:
        return _error("catalog.download_too_large", TOO_LARGE_TEXT)
    digest = hashlib.sha256()
    done = 0
    report = _Progress(progress, total)
    try:
        out = open(part, "wb")
    except OSError as e:
        return _error("catalog.download_write", WRITE_TEXT.format(reason=e.strerror or e))
    with out:
        report.update(0)
        while True:
            if cancel is not None and cancel.is_set():
                return _error("catalog.download_stopped", STOPPED_TEXT)
            chunk = response.read(CHUNK)
            if not chunk:
                break
            done += len(chunk)
            if done > max_bytes:
                return _error("catalog.download_too_large", TOO_LARGE_TEXT)
            digest.update(chunk)
            try:
                out.write(chunk)
            except OSError as e:
                return _error("catalog.download_write", WRITE_TEXT.format(reason=e.strerror or e))
            report.update(done)
    report.finish(done)
    if digest.hexdigest() != str(sha256).strip().lower():
        return _error("catalog.download_mismatch", MISMATCH_TEXT)
    return None


def download_package(
    url: str,
    dest: Path,
    *,
    sha256: str,
    max_bytes: int,
    progress: Callable[[int, int], None] | None = None,
    cancel=None,
    opener=None,
    timeout: float = TIMEOUT,
) -> Issue | None:
    """Download url to dest when its SHA-256 is sha256; an Issue (and no file) in every other case.

    opener(request, timeout) returns a response with status, headers, read(n), geturl() and close(), or raises;
    the default is the module's _default_opener (looked up at call time, so the suite can replace it). cancel is
    a threading.Event or None; progress(done, total) gets total 0 when the server sends no Content-Length.
    """
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    if not safe_address(url):
        return _error("catalog.download_address", ADDRESS_TEXT)
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT}, method="GET")
    response = None
    try:
        response = (opener or _default_opener)(request, timeout)
        issue = _stream(response, part, sha256, max_bytes, progress, cancel)
        if issue is None:
            try:
                os.replace(part, dest)
            except OSError as e:
                return _error("catalog.download_write", WRITE_TEXT.format(reason=e.strerror or e))
        return issue
    except _UnsafeRedirect:
        return _error("catalog.download_address", ADDRESS_TEXT)
    except urllib.error.HTTPError as e:
        if e.code in _REDIRECT_CODES:
            return _error("catalog.download_redirects", REDIRECTS_TEXT)
        return _error("catalog.download_http", HTTP_TEXT.format(status=e.code))
    except urllib.error.URLError as e:
        if isinstance(e.reason, _UnsafeRedirect):
            return _error("catalog.download_address", ADDRESS_TEXT)
        slow = isinstance(e.reason, (TimeoutError, socket.timeout))
        return _error("catalog.download_slow", SLOW_TEXT) if slow else _error("catalog.download_offline", OFFLINE_TEXT)
    except (TimeoutError, socket.timeout):
        return _error("catalog.download_slow", SLOW_TEXT)
    except (OSError, http.client.HTTPException, ValueError):
        return _error("catalog.download_offline", OFFLINE_TEXT)
    finally:
        if response is not None:
            try:
                response.close()
            except Exception:  # a close that fails changes nothing for the caller
                pass
        try:
            part.unlink()
        except OSError:
            pass
