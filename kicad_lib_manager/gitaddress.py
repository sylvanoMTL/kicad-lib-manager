"""The web address of Custom's remote: the one strict check, and the removal of secrets from any text (Phase 22-13, GIT-03).

Custom is linked to a repository by its https address, typed or pasted by the user. This module decides what an
address may look like before it is stored or handed to a Git process, and it cuts a user name, a password or an
access key out of every text that is shown or logged (D-06: the app never stores, shows or logs a secret).

Accepted: https, a host of letters, digits, dots and hyphens with an optional port, and a path of letters, digits,
dots, hyphens, underscores, tildes and slashes. Refused: any other scheme or kind of address, a user part or an access
key, spaces and control characters, a query or a fragment. The check order is the order of the contract's rows, and
the first failing one decides. Stdlib only, no Qt, no process: it imports nothing of the package.
"""

import re
from dataclasses import dataclass

# The sentences of the form checks (UI-SPEC section 4, item 5), without the glyph the window adds
ADDRESS_OK = "This is an https address."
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

_SCHEME = "https://"
_HOST = r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?"
_ADDRESS_RE = re.compile(rf"(?P<host>{_HOST}(?::[0-9]{{1,5}})?)(?P<path>(?:/[A-Za-z0-9._~-]+)+)/*")
_ALLOWED_RE = re.compile(r"[A-Za-z0-9._~/:-]*")
# the user part of an http(s) address: everything up to the last @ before the path, the query or the fragment
_USERINFO_RE = re.compile(r"(https?://)[^/?#\s]*@", re.IGNORECASE)
# the access keys of the common hosts, by their fixed beginnings (GitHub, GitLab, Slack); never part of an address
_KEY_RE = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,}|glpat-[A-Za-z0-9_-]{12,}|xox[abprs]-[A-Za-z0-9-]{10,}"
)
_MASK = "..."


@dataclass(frozen=True)
class Address:
    """An address that passed the check, in its stored form.

    url is `https://` + the host in lower case + the path without a trailing slash; host keeps a port when there is one;
    path has no leading slash and keeps a trailing `.git`.
    """

    url: str
    host: str
    path: str


def strip_userinfo(text: str) -> str:
    """Remove `user:password@` from every http(s) address in text (the same rule as catalog.gitnet.strip_userinfo, also for a password that holds an @)."""
    return _USERINFO_RE.sub(r"\1", text)


def shown(text: str) -> str:
    """text as it may be shown, logged or kept in a tooltip: no user part and no access key in any address."""
    return _KEY_RE.sub(_MASK, strip_userinfo(text))


def check_address(text: str) -> "Address | str":
    """The Address for a usable https address, or the sentence of the first failing form check.

    Spaces at either end (a paste from the browser) are ignored; every other character is judged as typed. Nothing
    starts and nothing is read from the network.
    """
    text = text.strip()
    if text[: len(_SCHEME)].lower() != _SCHEME:
        return NOT_HTTPS
    rest = text[len(_SCHEME):]
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if "@" in authority or _KEY_RE.search(rest):
        return HAS_SECRET
    if _ALLOWED_RE.fullmatch(rest) is None:
        return BAD_CHARACTERS
    found = _ADDRESS_RE.fullmatch(rest)
    if found is None:
        return NOT_HTTPS
    segments = found.group("path").strip("/").split("/")
    host = found.group("host").lower()
    if any(segment in (".", "..") for segment in segments) or ".." in host:
        return NOT_HTTPS
    path = "/".join(segments)
    return Address(f"{_SCHEME}{host}/{path}", host, path)


def display(url: str) -> str:
    """`host/owner/repository`: the address without its scheme, a trailing slash or `.git`, and without any secret.

    Works for a stored address of any kind (a user part is cut out, an ssh address is shown as it is).
    """
    text = shown(url.strip())
    if text[: len(_SCHEME)].lower() == _SCHEME:
        text = text[len(_SCHEME):]
    text = text.rstrip("/")
    return re.sub(r"(?<=[^/])\.git$", "", text)


def host_of(url: str) -> str:
    """The host (with its port) of an https address, or "" for any other text."""
    text = shown(url.strip())
    if text[: len(_SCHEME)].lower() != _SCHEME:
        return ""
    return re.split(r"[/?#]", text[len(_SCHEME):], maxsplit=1)[0].lower()
