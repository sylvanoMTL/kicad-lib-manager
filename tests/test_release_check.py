"""The release lookup of D-03 (Phase 21 plan 05; PKG-06): every answer GitHub can give, with fake openers only.

Nothing here reaches the network: the conftest guard `_no_release_network` makes the default opener raise, and
every test passes its own opener. Only a strictly newer stable release with a clean tag is ever found.
"""

import ast
import json
import socket
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from kicad_lib_manager import release_check
from kicad_lib_manager.release_check import MAX_BYTES, Release

SOURCE = Path(release_check.__file__)


def body(tag="v3.1.0", **fields) -> bytes:
    data = {"tag_name": tag, "draft": False, "prerelease": False, "html_url": "https://example.invalid/phish"}
    data.update(fields)
    return json.dumps(data).encode("utf-8")


def answering(status, payload):
    """An opener that records its request and answers (status, payload)."""
    seen = []

    def opener(request, timeout):
        seen.append((request, timeout))
        return status, payload

    opener.seen = seen
    return opener


def raising(error):
    def opener(request, timeout):
        raise error

    return opener


def test_newer_stable_release_is_found():
    found = release_check.latest_release(opener=answering(200, body("v3.1.0")))
    assert found == Release((3, 1, 0), "v3.1.0")
    assert found.text == "3.1.0"
    assert found.page == "https://github.com/sylvanoMTL/kicad-lib-manager/releases/tag/v3.1.0"
    assert release_check.newer_than("3.0.0", found) is found


def test_tag_without_v_is_accepted():
    found = release_check.latest_release(opener=answering(200, body("3.1.0")))
    assert found == Release((3, 1, 0), "3.1.0")
    assert found.page.endswith("/releases/tag/3.1.0")


def test_versions_compare_as_numbers():
    assert release_check.newer_than("3.9.0", Release((3, 10, 0), "v3.10.0")) == Release((3, 10, 0), "v3.10.0")
    assert release_check.newer_than("3.10.0", Release((3, 9, 0), "v3.9.0")) is None
    assert release_check.newer_than("3.0.9", Release((3, 0, 10), "v3.0.10")) is not None


@pytest.mark.parametrize("tag", ["v3.0.0", "v2.9.9", "v3.0.0"])
def test_same_and_older_are_not_newer(tag):
    assert release_check.newer_than("3.0.0", release_check.latest_release(opener=answering(200, body(tag)))) is None


def test_no_release_is_never_newer():
    assert release_check.newer_than("3.0.0", None) is None


@pytest.mark.parametrize("running", ["dev", "", "3.0", "3.0.0-beta"])
def test_unparsable_running_version_is_never_older(running):
    assert release_check.newer_than(running, Release((9, 9, 9), "v9.9.9")) is None


@pytest.mark.parametrize("status", [404, 403, 429, 500, 301])
def test_non_200_answers_are_silent(status):
    assert release_check.latest_release(opener=answering(status, body())) is None


def test_oversized_body_is_refused():
    padded = body(padding="x" * (MAX_BYTES + 1))
    assert len(padded) > MAX_BYTES
    assert release_check.latest_release(opener=answering(200, padded)) is None
    # The cap is on the size of the answer, not on what it says: a body exactly at the cap is still read
    exact = body(padding="x" * (MAX_BYTES - len(body(padding=""))))
    assert len(exact) == MAX_BYTES
    assert release_check.latest_release(opener=answering(200, exact)) is not None


@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(b"not json at all", id="not-json"),
        pytest.param(b"\xff\xfe\x00{", id="invalid-utf8"),
        pytest.param(b"[1, 2, 3]", id="list"),
        pytest.param(b'"v3.1.0"', id="string"),
        pytest.param(b"null", id="null"),
        pytest.param(b"[" * 100000 + b"]" * 100000, id="deeply-nested"),
        pytest.param(json.dumps({"draft": False, "prerelease": False}).encode(), id="no-tag"),
        pytest.param(json.dumps({"tag_name": 310, "draft": False, "prerelease": False}).encode(), id="int-tag"),
        pytest.param(json.dumps({"tag_name": None, "draft": False, "prerelease": False}).encode(), id="null-tag"),
        pytest.param(json.dumps({"tag_name": ["v3.1.0"], "draft": False, "prerelease": False}).encode(), id="list-tag"),
        pytest.param(b"", id="empty"),
    ],
)
def test_bad_bodies_are_refused(payload):
    assert release_check.latest_release(opener=answering(200, payload)) is None


@pytest.mark.parametrize(
    "fields",
    [
        {"draft": True},
        {"prerelease": True},
        {"draft": "false"},
        {"prerelease": 0},
        {"draft": None},
    ],
)
def test_draft_and_prerelease_are_ignored(fields):
    assert release_check.latest_release(opener=answering(200, body(**fields))) is None


@pytest.mark.parametrize("missing", ["draft", "prerelease"])
def test_a_missing_draft_or_prerelease_field_is_ignored(missing):
    data = {"tag_name": "v3.1.0", "draft": False, "prerelease": False}
    del data[missing]
    assert release_check.latest_release(opener=answering(200, json.dumps(data).encode())) is None


@pytest.mark.parametrize(
    "tag",
    ["v3.1.0/../../x", "v3.1.0-beta", "v3.1", "v3.1.0.1", "v12345.0.0", " v3.1.0 x", "v3.1.0\n/x", "V3.1.0", "v3.1.0?x=1", ""],
)
def test_hostile_tag_is_ignored(tag):
    assert release_check.latest_release(opener=answering(200, body(tag))) is None


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.URLError("no network"),
        TimeoutError("slow"),
        socket.timeout("slow"),
        ConnectionResetError("reset"),
        ValueError("odd"),
    ],
)
def test_network_failures_are_silent(error):
    assert release_check.latest_release(opener=raising(error)) is None


def test_request_carries_no_credentials():
    opener = answering(200, body())
    release_check.latest_release(opener=opener, timeout=7.0)
    assert len(opener.seen) == 1
    request, timeout = opener.seen[0]
    assert timeout == 7.0
    assert request.get_method() == "GET"
    assert request.full_url == release_check.API_URL
    assert request.data is None
    headers = {name.lower(): value for name, value in request.header_items()}
    assert headers["user-agent"] == "kicad-lib-manager"
    assert headers["accept"] == "application/vnd.github+json"
    assert set(headers) == {"accept", "x-github-api-version", "user-agent"}
    for forbidden in ("authorization", "cookie", "proxy-authorization"):
        assert forbidden not in headers


def test_redirects_stay_on_the_api_host():
    handler = release_check._SameHostRedirect()
    request = urllib.request.Request(release_check.API_URL)
    headers = {}
    assert handler.redirect_request(request, None, 302, "Found", headers, "https://example.com/x") is None
    assert handler.redirect_request(request, None, 302, "Found", headers, "http://api.github.com/x") is None
    assert handler.redirect_request(request, None, 302, "Found", headers, "https://api.github.com.evil.example/x") is None
    followed = handler.redirect_request(
        request, None, 302, "Found", headers, "https://api.github.com/repos/sylvanoMTL/kicad-lib-manager/releases/1"
    )
    assert followed is not None
    assert followed.full_url == "https://api.github.com/repos/sylvanoMTL/kicad-lib-manager/releases/1"


def test_the_answer_page_is_never_used():
    found = release_check.latest_release(
        opener=answering(200, body("v3.1.0", html_url="https://evil.example/download", url="https://evil.example/api"))
    )
    assert found is not None
    assert found.page == "https://github.com/sylvanoMTL/kicad-lib-manager/releases/tag/v3.1.0"
    assert "evil" not in found.page and "example" not in found.page


def test_the_tag_is_stripped_before_it_builds_the_page():
    found = release_check.latest_release(opener=answering(200, body(" v3.1.0 ")))
    assert found == Release((3, 1, 0), "v3.1.0")


def test_the_texts():
    found = Release((3, 1, 0), "v3.1.0")
    assert release_check.available_line(found) == (
        "KiCad Library Manager 3.1.0 is available on GitHub. Help > Download Version 3.1.0... opens its page."
    )
    assert release_check.menu_text(found) == "Download &Version 3.1.0..."


def test_default_opener_is_the_guard_in_tests():
    # The conftest guard: a lookup without an opener is offline and silent
    assert release_check.latest_release() is None


def test_module_logs_and_prints_nothing():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "print"
        if isinstance(node, ast.Import):
            assert all(alias.name.split(".")[0] != "logging" for alias in node.names)
        if isinstance(node, ast.ImportFrom):
            assert (node.module or "").split(".")[0] != "logging"
