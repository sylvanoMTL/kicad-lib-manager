"""The one release lookup of D-03 (Phase 21): placeholder that answers nothing, so the tests are seen red first."""

import urllib.request
from dataclasses import dataclass

OWNER = "sylvanoMTL"
REPO = "kicad-lib-manager"
API_URL = f"https://api.github.com/repos/{OWNER}/{REPO}/releases/latest"
MAX_BYTES = 256 * 1024
TIMEOUT = 10.0


@dataclass(frozen=True)
class Release:
    version: tuple[int, int, int]
    tag: str

    @property
    def text(self) -> str:
        return ""

    @property
    def page(self) -> str:
        return ""


def parse_version(text) -> tuple[int, int, int] | None:
    return None


def _default_opener(request: urllib.request.Request, timeout: float) -> tuple[int, bytes]:
    return 0, b""


def latest_release(*, opener=None, timeout: float = TIMEOUT) -> Release | None:
    return None


def newer_than(current: str, release: Release | None) -> Release | None:
    return None


def available_line(release: Release) -> str:
    return ""


def menu_text(release: Release) -> str:
    return ""
