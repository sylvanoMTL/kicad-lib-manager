"""Plan 17-30: the checked download of a package zip from KiCad's list (D-38, D-43, D-47). No test opens a connection:
every download goes through a fake server handed in as the opener, and the suite's default opener answers offline."""

import email.message
import hashlib
import http.client
import inspect
import io
import socket
import threading
import urllib.error
import urllib.request
import urllib.response
from pathlib import Path
from types import SimpleNamespace

import pcmfixtures
import pytest

from kicad_lib_manager.catalog import kicad_pcm, pcm_download, pcm_ops
from kicad_lib_manager.models import Issue, Severity

IDENTIFIER = "com.github.acme.demo-lib"
URL = "https://downloads.example.org/demo.zip"
PLENTY = lambda path: SimpleNamespace(total=10**13, used=0, free=10**13)  # noqa: E731


class FakeResponse:
    """What an opener returns: status, headers, read(n), geturl() and close()."""

    def __init__(self, chunks, *, status=200, headers=None, url=URL):
        self.status = status
        self.headers = {} if headers is None else headers
        self._chunks = list(chunks)
        self._url = url
        self.closed = False
        self.reads = 0

    def read(self, n=-1):
        self.reads += 1
        if not self._chunks:
            return b""
        chunk = self._chunks[0]
        if 0 <= n < len(chunk):
            self._chunks[0] = chunk[n:]
            return chunk[:n]
        return self._chunks.pop(0)

    def geturl(self):
        return self._url

    def close(self):
        self.closed = True


class FakeServer:
    """An opener(request, timeout) that serves one body in chunks and records every request."""

    def __init__(self, body: bytes, *, parts=3, status=200, with_length=True):
        step = max(1, -(-len(body) // parts))
        self.chunks = [body[i : i + step] for i in range(0, len(body), step)]
        self.status = status
        self.with_length = with_length
        self.requests = []
        self.responses = []

    def __call__(self, request, timeout):
        self.requests.append((request, timeout))
        headers = {"Content-Length": str(sum(len(c) for c in self.chunks))} if self.with_length else {}
        response = FakeResponse(self.chunks, status=self.status, headers=headers, url=request.full_url)
        self.responses.append(response)
        return response


def _world(tmp_path):
    config = pcmfixtures.make_kicad_config(
        tmp_path / "kicad", "10.0", third_party=tmp_path / "3rdparty", installed=[], pcm={}
    )
    sha, size, install_size = pcmfixtures.make_pcm_zip(tmp_path / "pkg.zip", IDENTIFIER)
    package = pcmfixtures.make_package(IDENTIFIER, sha256=sha, size=size, install_size=install_size)
    package["versions"][0]["download_url"] = URL
    setup = kicad_pcm.locate(config_base=tmp_path / "kicad")
    assert not isinstance(setup, Issue)
    installed = kicad_pcm.read_installed(setup)
    plan = pcm_ops.plan_install(setup, package, installed, running=lambda: [], free_space=PLENTY)
    assert plan.refusals == ()
    return config, plan, (tmp_path / "pkg.zip").read_bytes(), sha


def test_tracer_download_check_and_unpack(tmp_path):
    config, plan, body, sha = _world(tmp_path)
    server = FakeServer(body, parts=3)
    seen = []
    staged = pcm_ops.stage_install(
        plan,
        fetch=lambda *a, **k: pcm_download.download_package(*a, opener=server, **k),
        progress=lambda step, done, total: seen.append((step, done, total)),
    )
    assert not isinstance(staged, Issue), staged
    assert (staged.tree / "symbols" / "Demo.kicad_sym").is_file()
    assert (staged.tree / "footprints" / "Demo.pretty").is_dir()
    assert staged.symbol_names == ("Demo",) and staged.footprint_names == ("Demo",)

    # one GET, with the app's user agent, to the address the list names
    ((request, timeout),) = server.requests
    assert request.full_url == URL and request.get_method() == "GET"
    assert request.get_header("User-agent") == "kicad-lib-manager"
    assert timeout == pcm_download.TIMEOUT == 30.0
    assert server.responses[0].closed

    # progress: (done, total) pairs up to (size, size), then the check step
    downloads = [(done, total) for step, done, total in seen if step == pcm_ops.DOWNLOAD_STEP]
    assert downloads[-1] == (len(body), len(body))
    assert all(total == len(body) for _, total in downloads)
    assert [done for done, _ in downloads] == sorted(done for done, _ in downloads)
    assert seen[-1] == (pcm_ops.CHECK_STEP, 0, 0)
    assert pcm_ops.DOWNLOAD_STEP == "download" and pcm_ops.CHECK_STEP == "check"

    # no zip and no part file stays in the staging folder
    leftovers = [p.name for p in staged.folder.iterdir()]
    assert leftovers == ["tree"]
    assert not list((tmp_path / "3rdparty").rglob("*.part"))
    assert not list((tmp_path / "3rdparty").rglob("package.zip"))


def test_stage_install_downloads_with_its_default_fetch(tmp_path):
    """Without a fetch, stage_install uses pcm_download.download_package: here the suite's offline answer."""
    _config, plan, _body, _sha = _world(tmp_path)
    issue = pcm_ops.stage_install(plan)
    assert isinstance(issue, Issue) and issue.code == "catalog.download_offline"
    assert not (tmp_path / "3rdparty" / kicad_pcm.STAGING_FOLDER).exists()  # emptied, so dropped (17-39)


def test_stage_install_caps_the_download_by_the_list(tmp_path):
    _config, plan, body, sha = _world(tmp_path)
    calls = []

    def fetch(url, dest, *, sha256, max_bytes, progress, cancel):
        calls.append((url, sha256, max_bytes))
        Path(dest).write_bytes(body)

    pcm_ops.stage_install(plan, fetch=fetch)
    assert calls == [(URL, sha, min(len(body) * 105 // 100 + 64 * 1024, pcm_download.MAX_BYTES))]
    assert pcm_download.MAX_BYTES == 600 * 1024 * 1024


def test_hash_mismatch_is_refused(tmp_path):
    _config, plan, body, sha = _world(tmp_path)
    changed = bytearray(body)
    changed[len(changed) // 2] ^= 0x01
    server = FakeServer(bytes(changed))
    dest = tmp_path / "out" / "package.zip"
    dest.parent.mkdir()
    issue = pcm_download.download_package(URL, dest, sha256=sha, max_bytes=10**7, opener=server)
    assert isinstance(issue, Issue)
    assert issue.severity is Severity.ERROR and issue.code == "catalog.download_mismatch"
    assert issue.text == (
        "The downloaded file does not match the check value KiCad's list publishes for it. Nothing was installed."
    )
    assert issue.text == pcm_download.MISMATCH_TEXT
    assert list(dest.parent.iterdir()) == []

    # and through stage_install nothing stays behind
    staged = pcm_ops.stage_install(
        plan, fetch=lambda *a, **k: pcm_download.download_package(*a, opener=server, **k)
    )
    assert isinstance(staged, Issue) and staged.code == "catalog.download_mismatch"
    assert not (tmp_path / "3rdparty" / kicad_pcm.STAGING_FOLDER).exists()  # emptied, so dropped (17-39)


def test_the_published_value_is_compared_without_letter_case(tmp_path):
    body = b"x" * 1000
    dest = tmp_path / "ok.zip"
    sha = hashlib.sha256(body).hexdigest().upper()
    assert pcm_download.download_package(URL, dest, sha256=sha, max_bytes=10**6, opener=FakeServer(body)) is None
    assert dest.read_bytes() == body
    assert not (tmp_path / "ok.zip.part").exists()


def test_suite_has_no_network(tmp_path):
    dest = tmp_path / "x.zip"
    issue = pcm_download.download_package(URL, dest, sha256="0" * 64, max_bytes=100)
    assert isinstance(issue, Issue)
    assert issue.code == "catalog.download_offline"
    assert issue.text == pcm_download.OFFLINE_TEXT
    assert list(tmp_path.iterdir()) == []


# -- the download rules (Task 3) -------------------------------------------------


def _digest(body):
    return hashlib.sha256(body).hexdigest()


def _empty_dest(folder):
    folder.mkdir()
    return folder / "package.zip"


UNSAFE = [
    "http://downloads.example.org/x.zip",
    "ftp://downloads.example.org/x.zip",
    "file:///some/where/x.zip",
    "https://10.0.0.1/x.zip",
    "https://[::1]/x.zip",
    "https://127.1/x.zip",
    "https://localhost/x.zip",
    "https://host.localhost/x.zip",
    "https://" + "bob" + chr(64) + "host.org/x.zip",  # a user name in front of the host
    "https://host.org:8443/x.zip",
    "https://hostwithnodot/x.zip",
    "https://exa mple.org/x.zip",
    "https://host.org\\x.zip",
    "",
]


@pytest.mark.parametrize("url", UNSAFE)
def test_unsafe_addresses_are_refused_before_any_request(tmp_path, url):
    dest = _empty_dest(tmp_path / "dl")
    calls = []

    def opener(request, timeout):
        calls.append(request)
        raise AssertionError("an unsafe address was requested")

    issue = pcm_download.download_package(url, dest, sha256="0" * 64, max_bytes=10**6, opener=opener)
    assert isinstance(issue, Issue)
    assert (issue.severity, issue.code) == (Severity.ERROR, "catalog.download_address")
    assert issue.text == pcm_download.ADDRESS_TEXT
    assert calls == []
    assert list(dest.parent.iterdir()) == []


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/acme/demo/releases/download/1.0/demo.zip",
        "https://release-assets.githubusercontent.com/x/y",
        "https://downloads.example.org/demo.zip",
        "https://xn--bcher-kva.example/demo.zip",
    ],
)
def test_ordinary_https_hosts_are_safe(url):
    assert pcm_download.safe_address(url)


class _Net(urllib.request.HTTPSHandler):
    """A stand-in for the network under the real redirect handler: each route is (status, Location, body)."""

    def __init__(self, routes):
        super().__init__()
        self.routes = routes
        self.seen = []

    def https_open(self, req):
        self.seen.append(req.full_url)
        status, location, body = self.routes[req.full_url]
        headers = email.message.Message()
        headers["Content-Length"] = str(len(body))
        if location:
            headers["Location"] = location
        response = urllib.response.addinfourl(io.BytesIO(body), headers, req.full_url, status)
        response.msg = "x"
        return response


def _chain_opener(net):
    return lambda request, timeout: pcm_download._build_opener(net).open(request, timeout=timeout)


def test_redirects(tmp_path):
    body = b"PK-a-package" * 100
    start = "https://github.com/acme/demo/releases/download/1.0/demo.zip"
    target = "https://release-assets.githubusercontent.com/x/demo.zip"

    # github.com -> release-assets.githubusercontent.com is followed
    net = _Net({start: (302, target, b""), target: (200, None, body)})
    dest = _empty_dest(tmp_path / "ok")
    issue = pcm_download.download_package(start, dest, sha256=_digest(body), max_bytes=10**6, opener=_chain_opener(net))
    assert issue is None
    assert net.seen == [start, target]
    assert dest.read_bytes() == body

    # a redirect to http, to an IP address, to a user name or to a port is refused
    bad_targets = (
        "http://downloads.example.org/x.zip",
        "https://10.0.0.1/x.zip",
        "https://" + "bob" + chr(64) + "host.org/x.zip",
        "https://host.org:8443/x.zip",
    )
    for number, bad in enumerate(bad_targets):
        net = _Net({start: (302, bad, b"")})
        refused = _empty_dest(tmp_path / f"refused{number}")
        issue = pcm_download.download_package(start, refused, sha256=_digest(body), max_bytes=10**6, opener=_chain_opener(net))
        assert isinstance(issue, Issue) and issue.code == "catalog.download_address", bad
        assert net.seen == [start]
        assert list(refused.parent.iterdir()) == []


def test_the_redirect_limit_is_five(tmp_path):
    assert pcm_download.MAX_REDIRECTS == 5
    assert pcm_download._SafeRedirect.max_redirections == 5

    def chain(hops):
        urls = [f"https://hop{i}.example.org/x" for i in range(hops + 1)]
        body = b"zip"
        routes = {urls[i]: (302, urls[i + 1], b"") for i in range(hops)}
        routes[urls[hops]] = (200, None, body)
        return urls, routes, body

    urls, routes, body = chain(5)  # five redirects are followed
    dest = _empty_dest(tmp_path / "five")
    issue = pcm_download.download_package(urls[0], dest, sha256=_digest(body), max_bytes=10**6, opener=_chain_opener(_Net(routes)))
    assert issue is None
    assert dest.read_bytes() == body

    urls, routes, body = chain(6)  # the sixth is refused
    dest = _empty_dest(tmp_path / "six")
    issue = pcm_download.download_package(urls[0], dest, sha256=_digest(body), max_bytes=10**6, opener=_chain_opener(_Net(routes)))
    assert isinstance(issue, Issue) and issue.code == "catalog.download_redirects"
    assert issue.text == pcm_download.REDIRECTS_TEXT
    assert list(dest.parent.iterdir()) == []


def test_the_default_opener_sends_no_cookies_or_credentials():
    kinds = {type(handler) for handler in pcm_download._build_opener().handlers}
    assert urllib.request.HTTPCookieProcessor not in kinds
    assert not any("Auth" in kind.__name__ for kind in kinds)
    assert pcm_download._SafeRedirect in kinds


def test_size_caps(tmp_path):
    body = b"x" * 1000
    dest = _empty_dest(tmp_path / "dl")
    # a Content-Length above the cap refuses before a byte is read
    server = FakeServer(body, parts=1)
    issue = pcm_download.download_package(URL, dest, sha256=_digest(body), max_bytes=500, opener=server)
    assert isinstance(issue, Issue) and issue.code == "catalog.download_too_large"
    assert issue.text == pcm_download.TOO_LARGE_TEXT
    assert server.responses[0].reads == 0
    assert list(dest.parent.iterdir()) == []

    # a body that grows past the cap with no Content-Length is stopped at the cap
    server = FakeServer(body, parts=10, with_length=False)
    issue = pcm_download.download_package(URL, dest, sha256=_digest(body), max_bytes=250, opener=server)
    assert isinstance(issue, Issue) and issue.code == "catalog.download_too_large"
    assert server.responses[0].reads == 3  # 100 + 100 + 100 > 250
    assert list(dest.parent.iterdir()) == []

    # a Content-Length that lies low does not lift the cap
    lying = FakeResponse([body[i : i + 100] for i in range(0, 1000, 100)], headers={"Content-Length": "100"})
    issue = pcm_download.download_package(URL, dest, sha256=_digest(body), max_bytes=250, opener=lambda r, t: lying)
    assert isinstance(issue, Issue) and issue.code == "catalog.download_too_large"
    assert list(dest.parent.iterdir()) == []

    # exactly at the cap is fine
    assert pcm_download.download_package(URL, dest, sha256=_digest(body), max_bytes=1000, opener=FakeServer(body)) is None


def test_cancel_stops_within_a_chunk(tmp_path):
    body = b"y" * (4 * pcm_download.CHUNK)
    server = FakeServer(body, parts=4)
    cancel = threading.Event()
    dest = _empty_dest(tmp_path / "dl")
    issue = pcm_download.download_package(
        URL,
        dest,
        sha256=_digest(body),
        max_bytes=10**8,
        progress=lambda done, total: cancel.set() if done > 0 else None,
        cancel=cancel,
        opener=server,
    )
    assert isinstance(issue, Issue)
    assert (issue.severity, issue.code) == (Severity.ERROR, "catalog.download_stopped")
    assert issue.text == pcm_download.STOPPED_TEXT
    assert server.responses[0].reads == 1  # one chunk was read, then the stop was seen
    assert list(dest.parent.iterdir()) == []
    assert server.responses[0].closed

    # set before the download starts: not a byte is read
    server = FakeServer(body, parts=4)
    already = threading.Event()
    already.set()
    issue = pcm_download.download_package(URL, dest, sha256=_digest(body), max_bytes=10**8, cancel=already, opener=server)
    assert issue is not None and issue.code == "catalog.download_stopped"
    assert server.responses[0].reads == 0
    assert list(dest.parent.iterdir()) == []


def test_progress_once_per_whole_percent(tmp_path):
    body = bytes(range(100)) * 1000  # 100,000 bytes in 1,000 chunks of 100
    server = FakeServer(body, parts=1000)
    calls = []
    dest = _empty_dest(tmp_path / "dl")
    issue = pcm_download.download_package(
        URL, dest, sha256=_digest(body), max_bytes=10**7, progress=lambda d, t: calls.append((d, t)), opener=server
    )
    assert issue is None
    assert len(calls) <= 101
    assert calls[-1] == (len(body), len(body))
    percents = [done * 100 // total for done, total in calls]
    assert percents == sorted(set(percents))
    assert all(total == len(body) for _, total in calls)

    # no Content-Length: the total is 0 and the last call has the whole size
    server = FakeServer(body, parts=10, with_length=False)
    calls.clear()
    issue = pcm_download.download_package(
        URL, dest, sha256=_digest(body), max_bytes=10**7, progress=lambda d, t: calls.append((d, t)), opener=server
    )
    assert issue is None
    assert calls[-1] == (len(body), 0) and all(total == 0 for _, total in calls)


def test_stall_is_slow(tmp_path):
    assert inspect.signature(pcm_download.download_package).parameters["timeout"].default == 30.0
    dest = _empty_dest(tmp_path / "dl")

    class Stalls(FakeResponse):
        def read(self, n=-1):
            raise socket.timeout("timed out")

    issue = pcm_download.download_package(URL, dest, sha256="0" * 64, max_bytes=10**6, opener=lambda r, t: Stalls([b"x"]))
    assert isinstance(issue, Issue) and issue.code == "catalog.download_slow"
    assert issue.text == pcm_download.SLOW_TEXT
    assert list(dest.parent.iterdir()) == []

    def connect_timeout(request, timeout):
        raise urllib.error.URLError(TimeoutError("timed out"))

    issue = pcm_download.download_package(URL, dest, sha256="0" * 64, max_bytes=10**6, opener=connect_timeout)
    assert issue is not None and issue.code == "catalog.download_slow"


def test_failures_have_their_own_plain_answers(tmp_path):
    dest = _empty_dest(tmp_path / "dl")

    def unreachable(request, timeout):
        raise urllib.error.URLError(OSError("no route"))

    issue = pcm_download.download_package(URL, dest, sha256="0" * 64, max_bytes=10**6, opener=unreachable)
    assert issue is not None and issue.code == "catalog.download_offline" and issue.text == pcm_download.OFFLINE_TEXT

    def not_found(request, timeout):
        raise urllib.error.HTTPError(URL, 404, "Not Found", {}, None)

    issue = pcm_download.download_package(URL, dest, sha256="0" * 64, max_bytes=10**6, opener=not_found)
    assert issue is not None and issue.code == "catalog.download_http"
    assert issue.text == "The server answered with an error (404). Try again later."

    server = FakeServer(b"x", status=503)
    issue = pcm_download.download_package(URL, dest, sha256="0" * 64, max_bytes=10**6, opener=server)
    assert issue is not None and issue.code == "catalog.download_http" and "503" in issue.text
    assert server.responses[0].reads == 0 and server.responses[0].closed

    def cut(request, timeout):
        raise http.client.IncompleteRead(b"")

    issue = pcm_download.download_package(URL, dest, sha256="0" * 64, max_bytes=10**6, opener=cut)
    assert issue is not None and issue.code == "catalog.download_offline"
    assert list(dest.parent.iterdir()) == []


def test_a_destination_that_cannot_be_written_is_a_plain_answer(tmp_path):
    body = b"x" * 10
    missing = tmp_path / "no-such-folder" / "package.zip"
    issue = pcm_download.download_package(URL, missing, sha256=_digest(body), max_bytes=100, opener=FakeServer(body))
    assert isinstance(issue, Issue) and issue.code == "catalog.download_write"
    assert issue.text.startswith("The download could not be saved:")
