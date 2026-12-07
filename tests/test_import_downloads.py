"""Newest part zip lookup and age text for the Import dialog's Start page (plan 05-05, UX-02; quick 261207-nyo).

Every zip here is a small real zip built in a temp folder; the real Downloads folder is never read.
"""

import io
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from kicad_lib_manager.importer import downloads
from kicad_lib_manager.importer.downloads import DownloadsOffer, age_text, holds_part, newest_part_zip

REPO_ROOT = Path(__file__).resolve().parent.parent
T0 = 1_700_000_000.0
PART = {"part.kicad_sym": b"(kicad_symbol_lib)", "part.kicad_mod": b"(footprint)"}


def _zip_bytes(members: dict[str, bytes], compression=zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return buffer.getvalue()


def _zip(path: Path, members: dict[str, bytes], mtime: float = T0) -> Path:
    path.write_bytes(_zip_bytes(members))
    os.utime(path, (mtime, mtime))
    return path


def _touch(path: Path, mtime: float) -> Path:
    path.write_bytes(b"x")
    os.utime(path, (mtime, mtime))
    return path


@pytest.fixture
def opened(monkeypatch) -> list[str]:
    """Every path the module opened as a zip (a nested zip from memory is not recorded)."""
    seen: list[str] = []
    real = downloads._open_zip

    def recording(source):
        if not isinstance(source, io.BytesIO):
            seen.append(str(source))
        return real(source)

    monkeypatch.setattr(downloads, "_open_zip", recording)
    return seen


# -- holds_part -------------------------------------------------------------------


def test_holds_part_reports_the_kinds_in_order(tmp_path):
    with_model = _zip(tmp_path / "a.zip", {**PART, "part.step": b"s", "readme.txt": b"r"})
    assert holds_part(with_model) == ("symbol", "footprint", "model")
    without_model = _zip(tmp_path / "b.zip", PART)
    assert holds_part(without_model) == ("symbol", "footprint")
    for ext in (".stp", ".wrl"):
        assert holds_part(_zip(tmp_path / f"c{ext}.zip", {**PART, f"m{ext}": b"m"})) == ("symbol", "footprint", "model")


def test_holds_part_ignores_letter_case_and_folders(tmp_path):
    path = _zip(tmp_path / "a.zip", {"KiCad/PART.KICAD_SYM": b"s", "KiCad/Part.Kicad_Mod": b"f", "KiCad/M.STEP": b"m"})
    assert holds_part(path) == ("symbol", "footprint", "model")


@pytest.mark.parametrize(
    "members",
    [
        {"photo.jpg": b"j", "notes.txt": b"n"},
        {"model.step": b"m"},
        {"old.lib": b"l", "old.dcm": b"d", "old.mod": b"m"},
        {"part.kicad_sym": b"s"},
        {"part.kicad_mod": b"f"},
        {**PART, "board.kicad_pro": b"{}"},
        {**PART, "deep/inside/Board.KICAD_PRO": b"{}"},
        {},
    ],
    ids=["photos", "model only", "legacy", "symbol only", "footprint only", "project", "project deep", "empty"],
)
def test_holds_part_refuses_what_is_no_part(tmp_path, members):
    assert holds_part(_zip(tmp_path / "x.zip", members)) == ()


def test_macosx_debris_does_not_count(tmp_path):
    only_junk = _zip(tmp_path / "a.zip", {"__MACOSX/part.kicad_sym": b"s", "._part.kicad_mod": b"f", "part.kicad_mod": b"f"})
    assert holds_part(only_junk) == ()
    # junk never hides a real part nor counts as a project
    fine = _zip(tmp_path / "b.zip", {**PART, "__MACOSX/._x.kicad_pro": b"j", "._y.kicad_pro": b"j"})
    assert holds_part(fine) == ("symbol", "footprint")


def test_a_part_one_level_down_counts_and_two_levels_do_not(tmp_path):
    inner = _zip_bytes({**PART, "m.step": b"m"})
    outer = _zip(tmp_path / "outer.zip", {"inner.zip": inner, "readme.txt": b"r"})
    assert holds_part(outer) == ("symbol", "footprint", "model")
    # the symbol outside, the footprint inside the nested zip: together they are a part
    split = _zip(tmp_path / "split.zip", {"s.kicad_sym": b"s", "f.zip": _zip_bytes({"f.kicad_mod": b"f"})})
    assert holds_part(split) == ("symbol", "footprint")
    deep = _zip(tmp_path / "deep.zip", {"a.zip": _zip_bytes({"b.zip": inner})})
    assert holds_part(deep) == ()


def test_a_project_inside_a_nested_zip_refuses_the_zip(tmp_path):
    inner = _zip_bytes({"p.kicad_pro": b"{}"})
    assert holds_part(_zip(tmp_path / "a.zip", {**PART, "p.zip": inner})) == ()


def test_nested_zip_over_the_limit_is_passed_over(tmp_path, monkeypatch):
    inner = _zip_bytes({**PART, "pad.bin": os.urandom(3000)}, compression=zipfile.ZIP_STORED)
    outer = _zip(tmp_path / "outer.zip", {"inner.zip": inner})
    assert holds_part(outer) == ("symbol", "footprint")
    monkeypatch.setattr(downloads, "MAX_NESTED_BYTES", 1000)
    assert holds_part(outer) == ()


def test_nested_zip_whose_header_lies_about_its_size_is_passed_over():
    class Lying:
        def open(self, info):
            return io.BytesIO(b"x" * 5000)  # more bytes than the header says

    info = zipfile.ZipInfo("inner.zip")
    info.file_size = 10
    assert downloads._read_capped(Lying(), info, 1000) is None
    assert downloads._read_capped(Lying(), info, 5000) == b"x" * 5000


def test_at_most_five_nested_zips_are_opened(tmp_path):
    inner = _zip_bytes({"readme.txt": b"r"})
    five = _zip(tmp_path / "five.zip", {**PART, **{f"n{i}.zip": inner for i in range(5)}})
    assert holds_part(five) == ("symbol", "footprint")
    six = _zip(tmp_path / "six.zip", {**PART, **{f"n{i}.zip": inner for i in range(6)}})
    assert holds_part(six) == ()


def test_damaged_empty_encrypted_and_vanished_zips_are_no_part(tmp_path):
    good = _zip_bytes(PART)
    damaged = tmp_path / "damaged.zip"
    damaged.write_bytes(good[: len(good) // 2])
    assert holds_part(damaged) == ()
    garbage = tmp_path / "garbage.zip"
    garbage.write_bytes(b"this is not a zip" * 20)
    assert holds_part(garbage) == ()
    zero = tmp_path / "zero.zip"
    zero.write_bytes(b"")
    assert holds_part(zero) == ()
    assert holds_part(tmp_path / "vanished.zip") == ()
    locked = bytearray(good)
    locked[locked.find(b"PK\x01\x02") + 8] |= 1  # the encrypted flag of the first member
    encrypted = tmp_path / "encrypted.zip"
    encrypted.write_bytes(bytes(locked))
    assert holds_part(encrypted) == ()
    # a nested zip that is damaged leaves the whole zip in doubt
    broken_inner = _zip(tmp_path / "outer.zip", {**PART, "inner.zip": good[: len(good) // 2]})
    assert holds_part(broken_inner) == ()


def test_a_hostile_name_is_no_part(tmp_path):
    assert holds_part(_zip(tmp_path / "a.zip", {**PART, "../escape.txt": b"x"})) == ()
    assert holds_part(_zip(tmp_path / "b.zip", {**PART, "/abs.txt": b"x"})) == ()


def test_too_many_entries_is_no_part(tmp_path, monkeypatch):
    path = _zip(tmp_path / "a.zip", {**PART, "a.txt": b"a", "b.txt": b"b"})
    assert holds_part(path) == ("symbol", "footprint")
    monkeypatch.setattr(downloads, "MAX_MEMBERS", 3)
    assert holds_part(path) == ()
    # the members of a nested zip count with the outer ones, as in the intake
    nested = _zip(tmp_path / "n.zip", {**PART, "i.zip": _zip_bytes({"a": b"a", "b": b"b"})})
    assert holds_part(nested) == ()


# -- newest_part_zip --------------------------------------------------------------


def test_newer_zips_that_are_no_part_are_passed_over(tmp_path):
    part = _zip(tmp_path / "part.zip", {**PART, "p.step": b"m"}, T0)
    _zip(tmp_path / "photos.zip", {"a.jpg": b"j"}, T0 + 10)
    _zip(tmp_path / "model.zip", {"m.step": b"m"}, T0 + 20)
    _zip(tmp_path / "legacy.zip", {"o.lib": b"l"}, T0 + 30)
    _zip(tmp_path / "project.zip", {**PART, "b.kicad_pro": b"{}"}, T0 + 40)
    _zip(tmp_path / "symbol.zip", {"s.kicad_sym": b"s"}, T0 + 50)
    offer = newest_part_zip(tmp_path)
    assert offer == DownloadsOffer(part, pytest.approx(T0), ("symbol", "footprint", "model"), True)


def test_the_newest_part_wins_and_the_folder_rules_stay(tmp_path):
    _zip(tmp_path / "a.zip", PART, T0)
    newest = _zip(tmp_path / "B.ZIP", PART, T0 + 60)
    _zip(tmp_path / "c.txt", PART, T0 + 600)  # not a zip
    (tmp_path / "d.zip").mkdir()  # a folder named like a zip
    os.utime(tmp_path / "d.zip", (T0 + 900, T0 + 900))
    sub = tmp_path / "sub"
    sub.mkdir()
    _zip(sub / "e.zip", PART, T0 + 1200)  # not recursive
    offer = newest_part_zip(tmp_path)
    assert offer.path == newest
    assert offer.mtime == pytest.approx(T0 + 60)
    assert offer.kinds == ("symbol", "footprint")
    assert offer.any_zip is True


def test_two_zips_with_one_time_are_ordered_by_name(tmp_path):
    _zip(tmp_path / "b.zip", PART, T0)
    first = _zip(tmp_path / "a.zip", PART, T0)
    assert newest_part_zip(tmp_path).path == first


def test_no_zip_no_part_and_missing_folder(tmp_path):
    nothing = DownloadsOffer(None, 0.0, (), False)
    assert newest_part_zip(tmp_path) == nothing
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    assert newest_part_zip(tmp_path) == nothing
    assert newest_part_zip(tmp_path / "does_not_exist") == nothing
    _zip(tmp_path / "photos.zip", {"a.jpg": b"j"})
    assert newest_part_zip(tmp_path) == DownloadsOffer(None, 0.0, (), True)


def test_a_zip_that_vanishes_after_the_listing_is_passed_over(tmp_path, monkeypatch):
    older = _zip(tmp_path / "older.zip", PART, T0)
    listing = [(T0 + 50, "gone.zip", tmp_path / "gone.zip", False), (T0, "older.zip", older, False)]
    monkeypatch.setattr(downloads, "_list_zips", lambda folder: list(listing))
    assert newest_part_zip(tmp_path).path == older


def test_only_the_newest_thousand_zips_are_looked_into(tmp_path, monkeypatch):
    _zip(tmp_path / "old_part.zip", PART, T0)
    _zip(tmp_path / "a.zip", {"x.jpg": b"j"}, T0 + 10)
    _zip(tmp_path / "b.zip", {"x.jpg": b"j"}, T0 + 20)
    monkeypatch.setattr(downloads, "MAX_ZIPS_LOOKED_AT", 2)
    assert newest_part_zip(tmp_path) == DownloadsOffer(None, 0.0, (), True)


def test_cancelled_stops_the_search(tmp_path, opened):
    _zip(tmp_path / "part.zip", PART)
    offer = newest_part_zip(tmp_path, cancelled=lambda: True)
    assert offer == DownloadsOffer(None, 0.0, (), True)
    assert opened == []
    # cancelled between two zips: the second is never opened
    _zip(tmp_path / "a.zip", {"x.jpg": b"j"}, T0 + 10)
    calls = []

    def flips():
        calls.append(1)
        return len(calls) > 1

    offer = newest_part_zip(tmp_path, cancelled=flips)
    assert offer.path is None
    assert len(opened) == 1


@pytest.mark.parametrize("attribute", [0x1000, 0x40000, 0x400000], ids=["offline", "recall on open", "recall on data access"])
def test_a_cloud_only_file_is_never_opened(tmp_path, monkeypatch, opened, attribute):
    older = _zip(tmp_path / "older.zip", PART, T0)
    cloud = _zip(tmp_path / "cloud.zip", PART, T0 + 100)

    def entry(path: Path, mtime: float, attributes: int):
        return SimpleNamespace(
            name=path.name,
            path=str(path),
            is_file=lambda: True,
            stat=lambda: SimpleNamespace(st_mtime=mtime, st_file_attributes=attributes),
        )

    class Scan:
        def __enter__(self):
            return [entry(cloud, T0 + 100, attribute), entry(older, T0, 0)]

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(downloads, "os", SimpleNamespace(scandir=lambda folder: Scan()))
    offer = newest_part_zip(tmp_path)
    assert offer.path == older
    assert str(cloud) not in opened
    assert opened == [str(older)]


def test_a_folder_of_only_cloud_zips_has_a_zip_but_no_part(tmp_path, monkeypatch, opened):
    cloud = _zip(tmp_path / "cloud.zip", PART, T0)
    monkeypatch.setattr(downloads, "_list_zips", lambda folder: [(T0, "cloud.zip", cloud, True)])
    assert newest_part_zip(tmp_path) == DownloadsOffer(None, 0.0, (), True)
    assert opened == []


def test_looking_writes_nothing(tmp_path, monkeypatch):
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    folder = tmp_path / "Downloads"
    folder.mkdir()
    _zip(folder / "a.zip", {**PART, "i.zip": _zip_bytes({"x.step": b"m"})}, T0)
    _zip(folder / "b.zip", {"x.jpg": b"j"}, T0 + 5)

    def snapshot():
        return sorted((p.name, p.stat().st_size, p.stat().st_mtime) for p in folder.rglob("*"))

    before = snapshot()
    assert newest_part_zip(folder).path == folder / "a.zip"
    assert snapshot() == before
    assert list(temp.iterdir()) == []
    assert sorted(p.name for p in tmp_path.iterdir()) == ["Downloads", "temp"]


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "just now"),
        (59, "just now"),
        (60, "1 minute ago"),
        (125, "2 minutes ago"),
        (3599, "59 minutes ago"),
        (3600, "1 hour ago"),
        (7300, "2 hours ago"),
        (86399, "23 hours ago"),
        (86400, "1 day ago"),
        (3 * 86400, "3 days ago"),
        (-5, "just now"),
    ],
)
def test_age_text_buckets(seconds, expected):
    assert age_text(seconds) == expected


def test_downloads_module_is_qt_free():
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "import kicad_lib_manager.importer.downloads; "
        "print([m for m in sys.modules if m.split('.')[0] in ('PySide6', 'shiboken6')])"
    )
    out = subprocess.run(
        [sys.executable, "-I", "-c", code, str(REPO_ROOT)],
        capture_output=True, text=True, check=True,
    )
    assert out.stdout.strip() == "[]"
