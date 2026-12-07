"""The address rule of Custom's remote (Phase 22-13, GIT-03): what is accepted, what is refused and with which sentence.

Pure text, no process. Made-up `example.com` addresses and obvious sample words only; the strings that stand for a
password or an access key are built from parts so no file holds one as a single literal.
"""

import pytest

from kicad_lib_manager import gitaddress
from kicad_lib_manager.catalog import gitnet
from kicad_lib_manager.gitaddress import Address, check_address, display, host_of, shown, strip_userinfo

NOT_HTTPS = (
    "Use an https:// address, for example https://github.com/owner/repository. "
    "Other kinds of address are not supported."
)
HAS_SECRET = (
    "Remove the user name and password from the address. Git asks you to sign in when you push, "
    "so paste only the web address of the repository."
)
BAD_CHARACTERS = (
    "The address has spaces or other characters a web address cannot hold. "
    "Remove them, or paste the address again from your browser."
)
KEY = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"  # the shape of an access key, made up
WORD = "sample-word-1234"


def test_the_sentences_are_the_contract_words():
    assert gitaddress.NOT_HTTPS == NOT_HTTPS
    assert gitaddress.HAS_SECRET == HAS_SECRET
    assert gitaddress.BAD_CHARACTERS == BAD_CHARACTERS
    assert gitaddress.ADDRESS_OK == "This is an https address."


@pytest.mark.parametrize(
    ("text", "url", "host", "path"),
    [
        ("https://github.com/owner/repository", "https://github.com/owner/repository", "github.com", "owner/repository"),
        ("https://github.com/owner/repository.git", "https://github.com/owner/repository.git", "github.com", "owner/repository.git"),
        ("https://example.com:8443/owner/repository", "https://example.com:8443/owner/repository", "example.com:8443", "owner/repository"),
        ("https://git.example.com/group/sub/deeper/repository", "https://git.example.com/group/sub/deeper/repository", "git.example.com", "group/sub/deeper/repository"),
        ("https://example.com/own_er/re.po-sit~ory", "https://example.com/own_er/re.po-sit~ory", "example.com", "own_er/re.po-sit~ory"),
        ("HTTPS://GitHub.COM/Owner/Repository", "https://github.com/Owner/Repository", "github.com", "Owner/Repository"),  # host in lower case, path as typed
        ("  https://example.com/owner/repository/ \n", "https://example.com/owner/repository", "example.com", "owner/repository"),
        ("https://example.com/owner/repository///", "https://example.com/owner/repository", "example.com", "owner/repository"),
        ("https://192.0.2.7/owner/repository", "https://192.0.2.7/owner/repository", "192.0.2.7", "owner/repository"),
        ("https://example.com/a", "https://example.com/a", "example.com", "a"),
    ],
)
def test_accepted_addresses(text, url, host, path):
    assert check_address(text) == Address(url, host, path)


@pytest.mark.parametrize(
    "text",
    [
        "git@example.com:owner/repository.git",
        "git@example.com:owner/repository",
        "ssh://git@example.com/owner/repository",
        "ssh://example.com/owner/repository",
        "http://example.com/owner/repository",
        "git://example.com/owner/repository",
        "ftp://example.com/owner/repository",
        "file:///some/folder",
        "ext::sh -c something",
        "C:\\some\\folder",
        "C:/some/folder",
        "/some/folder",
        "//server/share/folder",
        "..\\folder",
        "example.com/owner/repository",
        "github.com",
        "-x",
        "--upload-pack=something",
        "-oOption=value",
        "",
        "   ",
        "https:/example.com/owner/repository",
        "https//example.com/owner/repository",
        "https://",
        "https://example.com",
        "https://example.com/",
        "https://example.com/owner//repository",
        "https://example.com/../repository",
        "https://example.com/./repository",
        "https://-example.com/owner/repository",
        "https://exa..mple.com/owner/repository",
        "https://:8443/owner/repository",
        "https://example.com:/owner/repository",
        "https://example.com:12a/owner/repository",
        "https://example.com:123456/owner/repository",
    ],
)
def test_refused_as_not_an_https_address(text):
    assert check_address(text) == NOT_HTTPS


@pytest.mark.parametrize(
    "text",
    [
        "https://example.com/owner/repository with space",
        "https://example.com/owner/repo\tsitory",
        "https://example.com/owner/repo\x00sitory",
        "https://example.com/owner/repo\x1bsitory",
        "https://example.com/owner/repo\nsitory",
        "https://example.com/owner/repository?x=1",
        "https://example.com/owner/repository?",
        "https://example.com/owner/repository#top",
        "https://example.com/owner/repository#",
        "https://example.com/owner/rep\\ository",
        "https://example.com/owner/rep'ository",
        'https://example.com/owner/rep"ository',
        "https://example.com/owner/rep;ository",
        "https://example.com/owner/rep$(ository)",
        "https://example.com/owner/rep%20ository",
        "https://example.com/owner/rep&ository",
        "https://example.com/owner/répository",
        "https://exa mple.com/owner/repository",
        "https://exämple.com/owner/repository",
        "https://[::1]/owner/repository",
        "https://example.com/own@er/repository",
    ],
)
def test_refused_for_characters_a_web_address_cannot_hold(text):
    assert check_address(text) == BAD_CHARACTERS


@pytest.mark.parametrize(
    "text",
    [
        f"https://user:{WORD}@example.com/owner/repository",
        f"https://user@example.com/owner/repository",
        f"https://{WORD}@example.com/owner/repository",
        f"https://:{WORD}@example.com/owner/repository",
        f"https://user:{WORD}@example.com",
        f"https://user:p@ss@example.com/owner/repository",
        f"HTTPS://user:{WORD}@example.com/owner/repository",
        f"https://{KEY}@example.com/owner/repository",
        f"https://example.com/{KEY}",
        f"https://example.com/owner/{KEY}/repository",
        "https://example.com/" + "github_pat_" + "A1b2C3d4E5f6G7h8I9j0",
        "https://example.com/" + "glpat-" + "A1b2C3d4E5f6G7h8",
    ],
)
def test_a_user_part_or_an_access_key_is_refused_with_the_secret_sentence(text):
    assert check_address(text) == HAS_SECRET


def test_the_secret_check_comes_after_the_scheme_check():
    # a bare key or an ssh address is not an https address at all: that sentence is the useful one
    assert check_address(KEY) == NOT_HTTPS
    assert check_address(f"ssh://user:{WORD}@example.com/o/r") == NOT_HTTPS


def test_a_refusal_never_repeats_the_text_it_judged():
    for text in (f"https://user:{WORD}@example.com/o/r", f"https://example.com/{KEY}", "https://example.com/o/r x"):
        sentence = check_address(text)
        assert isinstance(sentence, str)
        assert WORD not in sentence and KEY not in sentence and "example.com" not in sentence


# -- strip_userinfo, shown, display, host_of -----------------------------------------------------------------------------

SHARED_SAMPLES = [
    f"https://user:{WORD}@example.com/owner/repository.git",
    "https://user@example.com/owner/repository",
    "https://example.com/owner/repository",
    f"fatal: unable to access 'https://user:{WORD}@example.com/o/r.git/': Could not resolve host",
    f"Cloning into 'x' from https://a:{WORD}@example.com/o/r and https://b:{WORD}@example.org/q/s",
    f"http://user:{WORD}@example.com/o/r",
    "no address in this line",
    "",
    "ssh://git@example.com/owner/repository",  # not an http(s) address: both leave it alone
    "mail someone@example.com about https://example.com/o/r",
]


@pytest.mark.parametrize("text", SHARED_SAMPLES)
def test_strip_userinfo_agrees_with_the_catalogs_on_the_shared_samples(text):
    assert strip_userinfo(text) == gitnet.strip_userinfo(text)


def test_strip_userinfo_removes_the_whole_user_part_even_with_an_at_in_the_password():
    # the catalog's rule stops at the first @, so a password with an @ would leave a rest: this one never does
    assert strip_userinfo("https://user:p@ss@example.com/o/r") == "https://example.com/o/r"
    assert strip_userinfo("HTTPS://user:p@example.com/o/r") == "HTTPS://example.com/o/r"
    assert strip_userinfo("https://example.com/o/r?mail=a@b") == "https://example.com/o/r?mail=a@b"  # an @ after the path is no user part


def test_shown_also_masks_an_access_key():
    text = shown(f"see https://user:{WORD}@example.com/o/r and {KEY} and https://example.com/{KEY}/x")
    assert WORD not in text and KEY not in text
    assert text.startswith("see https://example.com/o/r and ")


def test_display_is_host_and_path_without_scheme_slash_dot_git_and_secret():
    assert display("https://github.com/owner/repository.git") == "github.com/owner/repository"
    assert display("https://github.com/owner/repository/") == "github.com/owner/repository"
    assert display(f"https://user:{WORD}@example.com:8443/o/r.git") == "example.com:8443/o/r"
    assert display("HTTPS://Example.com/o/r") == "Example.com/o/r"
    assert display("git@example.com:owner/repository.git") == "git@example.com:owner/repository"
    assert display("https://example.com/o/.git") == "example.com/o/.git"  # only a repository name ends in .git
    assert KEY not in display(f"https://example.com/{KEY}/r")


def test_host_of_gives_the_host_with_its_port_or_nothing():
    assert host_of("https://github.com/owner/repository") == "github.com"
    assert host_of(f"https://user:{WORD}@Example.com:8443/o/r") == "example.com:8443"
    assert host_of("git@example.com:owner/repository.git") == ""
    assert host_of("") == ""


def test_the_module_imports_nothing_of_the_package_and_no_qt():
    import ast
    from pathlib import Path

    tree = ast.parse(Path(gitaddress.__file__).read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            imported.add(("." * node.level) + (node.module or ""))
        elif isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
    assert imported <= {"re", "dataclasses"}
