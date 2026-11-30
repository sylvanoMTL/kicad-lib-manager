"""Plan 17-30: the checked download of a package zip from KiCad's list (D-38, D-43, D-47). No test opens a connection:
every download goes through a fake server handed in as the opener, and the suite's default opener answers offline."""

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pcmfixtures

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
    assert not list((tmp_path / "3rdparty" / kicad_pcm.STAGING_FOLDER).iterdir())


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
    assert list((tmp_path / "3rdparty" / kicad_pcm.STAGING_FOLDER).iterdir()) == []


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
