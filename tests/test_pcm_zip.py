"""Plan 17-30: the zip rules for a package of KiCad's add-on list (D-43 as amended 2026-11-30, D-48).

Every zip is built in memory or under tmp_path and stays under 1 MB (the size rules are tested on headers).
Each refusal also asserts that nothing was written under dest.
"""

import stat
import zipfile

import pytest
from zipfixtures import lie_about_size, mark_encrypted, symlink_info, zip_bytes

from kicad_lib_manager.catalog import pcm_zip
from kicad_lib_manager.models import Issue, Severity

GOOD = ("symbols/Demo.kicad_sym", b"(kicad_symbol_lib)\n")
LIBRARY = [
    GOOD,
    ("footprints/Demo.pretty/R_0603.kicad_mod", b"(footprint)\n"),
    ("3dmodels/R_0603.step", b"ISO-10303-21;\n"),
    ("resources/icon.png", b"\x89PNG"),
]


def _pack(tmp_path, members, *, compression=zipfile.ZIP_DEFLATED, name="pkg.zip"):
    path = tmp_path / name
    path.write_bytes(zip_bytes(members, compression=compression))
    return path


def _refuse(tmp_path, members, code="catalog.zip_refused", **kwargs):
    """Run extract_checked on a zip with members after one good file; assert the refusal and an untouched dest."""
    compression = kwargs.pop("compression", zipfile.ZIP_DEFLATED)
    archive = _pack(tmp_path, [GOOD, *members], compression=compression)
    dest = tmp_path / "out" / "tree"
    result = pcm_zip.extract_checked(archive, dest, **kwargs)
    assert isinstance(result, Issue), result
    assert result.severity is Severity.ERROR and result.code == code
    assert not dest.exists()
    assert not (tmp_path / "out").exists() or list((tmp_path / "out").rglob("*")) == []
    return result


def _info(name, **attrs):
    """A ZipInfo whose name is set after the constructor, which would turn a backslash into a slash on Windows."""
    info = zipfile.ZipInfo("placeholder")
    info.filename = name
    for key, value in attrs.items():
        setattr(info, key, value)
    return info


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("symbols/../x.kicad_sym", "path traversal"),
        ("/symbols/x.kicad_sym", "absolute"),
        ("C:x", "drive-letter"),
        ("symbols/a:b.kicad_sym", "':'"),
        ("symbols/ab.kicad_sym", "control character"),
        ("symbols/a.", "ending in a dot or a space"),
        ("symbols/a ", "ending in a dot or a space"),
        ("symbols/CON.kicad_sym", "device name"),
        ("footprints/x.pretty/nul", "device name"),
        ("footprints/x.pretty/Lpt3.txt", "device name"),
        ("symbols/a//b.kicad_sym", "empty part"),
    ],
)
def test_hostile_names_refuse_the_whole_package(tmp_path, name, reason):
    issue = _refuse(tmp_path, [(name, b"x")])
    assert "nothing of it was unpacked" in issue.text
    assert reason in issue.text


def test_backslash_names_are_read_as_slashes(tmp_path):
    _refuse(tmp_path, [(_info("symbols\\..\\x.kicad_sym"), b"x")])
    _refuse(tmp_path, [(_info("symbols\\CON"), b"x")])


def test_a_symbolic_link_refuses(tmp_path):
    _refuse(tmp_path, [(symlink_info("symbols/link.kicad_sym"), b"target")])


def test_a_reparse_point_refuses(tmp_path):
    attr = _info("symbols/x", external_attr=0x400)
    _refuse(tmp_path, [(attr, b"x")])


def test_a_duplicate_by_letter_case_refuses(tmp_path):
    _refuse(tmp_path, [("symbols/A.kicad_sym", b"1"), ("symbols/a.kicad_sym", b"2")])


def test_an_encrypted_member_refuses(tmp_path):
    archive = tmp_path / "enc.zip"
    archive.write_bytes(mark_encrypted(zip_bytes([GOOD])))
    dest = tmp_path / "out"
    result = pcm_zip.extract_checked(archive, dest)
    assert isinstance(result, Issue) and result.code == "catalog.zip_refused" and "encrypted" in result.text
    assert not dest.exists()


def test_more_than_20000_entries_refuse(tmp_path):
    members = [(f"symbols/f{i}.txt", b"") for i in range(pcm_zip.MAX_MEMBERS)]  # plus GOOD: one too many
    issue = _refuse(tmp_path, members, compression=zipfile.ZIP_STORED)
    assert "20,000" in issue.text


def test_a_declared_file_above_400_mb_refuses_on_the_header(tmp_path):
    archive = tmp_path / "big.zip"
    archive.write_bytes(lie_about_size(zip_bytes([GOOD]), 500 * 1024 * 1024))
    dest = tmp_path / "out"
    result = pcm_zip.extract_checked(archive, dest)
    assert isinstance(result, Issue) and result.code == "catalog.zip_refused" and "400 MB" in result.text
    assert not dest.exists()
    assert pcm_zip.MAX_MEMBER_BYTES == 400 * 1024 * 1024


def test_a_total_above_what_the_list_says_refuses(tmp_path):
    big = ("symbols/Big.kicad_sym", b"A" * 1_100_000)
    archive = _pack(tmp_path, [big], compression=zipfile.ZIP_STORED)
    dest = tmp_path / "out"
    # the list says 1,000 bytes: 1.1 x 1,000 + 1 MB is under the 1,100,000 declared
    result = pcm_zip.extract_checked(archive, dest, install_size=1000)
    assert isinstance(result, Issue) and result.code == "catalog.zip_refused"
    assert "KiCad's list" in result.text
    assert not dest.exists()
    # the list's own size lets it through, and a list with no size is only held to the hard cap
    assert not isinstance(pcm_zip.extract_checked(archive, tmp_path / "ok1", install_size=1_100_000), Issue)
    assert not isinstance(pcm_zip.extract_checked(archive, tmp_path / "ok2", install_size=None), Issue)
    assert pcm_zip.MAX_TOTAL_BYTES == 1536 * 1024 * 1024


def test_the_total_limit_is_a_tenth_above_the_list_plus_a_megabyte():
    mb = 1024 * 1024
    assert pcm_zip._total_limit(1000) == 1100 + mb
    assert pcm_zip._total_limit(None) == pcm_zip.MAX_TOTAL_BYTES
    assert pcm_zip._total_limit(0) == pcm_zip.MAX_TOTAL_BYTES
    assert pcm_zip._total_limit(10**12) == pcm_zip.MAX_TOTAL_BYTES


def test_a_zip_bomb_ratio_refuses(tmp_path):
    bomb = ("3dmodels/zeros.step", b"\x00" * 1_500_000)  # a 1.5 MB file that packs to a few KB
    archive = _pack(tmp_path, [bomb])
    with zipfile.ZipFile(archive) as z:
        (info,) = z.infolist()
        assert info.file_size > 200 * max(info.compress_size, 1)
    dest = tmp_path / "out"
    result = pcm_zip.extract_checked(archive, dest)
    assert isinstance(result, Issue) and result.code == "catalog.zip_refused"
    assert not dest.exists()


def test_a_target_path_above_259_characters_refuses(tmp_path):
    name = GOOD[0]  # 22 characters
    archive = _pack(tmp_path, [GOOD])
    over = pcm_zip.extract_checked(archive, tmp_path / "out", longest_base=pcm_zip.MAX_PATH - len(name) + 1)
    assert isinstance(over, Issue) and over.code == "catalog.zip_refused"
    assert "260" in over.text and "259" in over.text
    assert not (tmp_path / "out").exists()
    fits = pcm_zip.extract_checked(archive, tmp_path / "fits", longest_base=pcm_zip.MAX_PATH - len(name))
    assert not isinstance(fits, Issue)
    assert pcm_zip.MAX_PATH == 259


@pytest.mark.parametrize("folder", ["plugins", "colors", "templates", "scripts", "Plugins"])
def test_plugins_refuse_the_whole_package(tmp_path, folder):
    issue = _refuse(tmp_path, [(f"{folder}/x", b"code")], code="catalog.zip_not_library")
    assert "Plugin and Content Manager" in issue.text
    assert "plugins run code" in issue.text


def test_only_library_folders_are_unpacked(tmp_path):
    archive = _pack(
        tmp_path,
        [*LIBRARY, ("metadata.json", b"{}"), ("readme.txt", b"hi"), ("docs/guide.txt", b"guide")],
    )
    dest = tmp_path / "tree"
    result = pcm_zip.extract_checked(archive, dest)
    assert not isinstance(result, Issue), result
    assert result.kinds == ("symbols", "footprints", "3dmodels", "resources")
    assert result.files == 4
    for member, _data in LIBRARY:
        assert (dest / member).is_file()
    for left_out in ("metadata.json", "readme.txt", "docs", "docs/guide.txt"):
        assert not (dest / left_out).exists()
    (warning,) = result.warnings
    assert warning.severity is Severity.WARNING and warning.code == "catalog.zip_ignored"
    assert all(word in warning.text for word in ("metadata.json", "readme.txt", "docs"))
    assert result.ignored == ("docs", "metadata.json", "readme.txt")  # the preview's Left out row
    assert "guide.txt" not in warning.text


def test_every_other_top_level_entry_is_left_out(tmp_path):
    others = [(f"{letter}.txt", b"x") for letter in "gfedcba"]
    archive = _pack(tmp_path, [GOOD, *others])
    dest = tmp_path / "tree"
    result = pcm_zip.extract_checked(archive, dest)
    assert not isinstance(result, Issue)
    (warning,) = result.warnings
    for letter in "abcde":
        assert f"{letter}.txt" in warning.text
    assert "f.txt" not in warning.text and "g.txt" not in warning.text
    assert "2 more" in warning.text
    assert sorted(p.name for p in dest.rglob("*") if p.is_file()) == ["Demo.kicad_sym"]
    # no other entry, no warning
    clean = pcm_zip.extract_checked(_pack(tmp_path, LIBRARY, name="clean.zip"), tmp_path / "clean")
    assert not isinstance(clean, Issue) and clean.warnings == () and clean.ignored == ()


def test_a_folder_entry_of_a_library_folder_is_not_left_out(tmp_path):
    archive = _pack(tmp_path, [("symbols/", b""), ("footprints/", b""), GOOD, ("docs/", b"")])
    result = pcm_zip.extract_checked(archive, tmp_path / "tree")
    assert not isinstance(result, Issue)
    (warning,) = result.warnings
    assert "docs" in warning.text and "symbols" not in warning.text and "footprints" not in warning.text


@pytest.mark.parametrize("name", ["docs/../x.txt", "docs/CON.txt", "docs/a:b.txt", "other/trailing."])
def test_hostile_name_in_a_left_out_folder_refuses(tmp_path, name):
    _refuse(tmp_path, [(name, b"x")])


def test_more_than_a_thousand_entries_are_allowed(tmp_path):
    members = [(f"symbols/f{i}.kicad_sym", b"x") for i in range(1100)]
    archive = _pack(tmp_path, members, compression=zipfile.ZIP_STORED)
    result = pcm_zip.extract_checked(archive, tmp_path / "tree")
    assert not isinstance(result, Issue)
    assert result.files == 1100


def test_link_after_extraction_is_refused(tmp_path, monkeypatch):
    archive = _pack(tmp_path, LIBRARY)
    dest = tmp_path / "tree"
    monkeypatch.setattr(pcm_zip, "_is_link", lambda path: path.name == "R_0603.step")
    result = pcm_zip.extract_checked(archive, dest)
    assert isinstance(result, Issue) and result.code == "catalog.zip_refused"
    assert "link" in result.text
    assert not dest.exists()


def test_a_member_that_lies_about_its_size_is_refused(tmp_path):
    archive = tmp_path / "lie.zip"
    archive.write_bytes(lie_about_size(zip_bytes([("symbols/Demo.kicad_sym", b"x" * 5000)]), 100))
    dest = tmp_path / "tree"
    result = pcm_zip.extract_checked(archive, dest)
    assert isinstance(result, Issue) and result.code == "catalog.zip_refused"
    assert not dest.exists()


def test_a_file_that_is_no_zip_is_refused(tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip at all")
    result = pcm_zip.extract_checked(bad, tmp_path / "tree")
    assert isinstance(result, Issue) and result.code == "catalog.zip_refused"
    assert not (tmp_path / "tree").exists()


def test_inspect_zip_reports_without_writing(tmp_path):
    archive = _pack(tmp_path, [*LIBRARY, ("metadata.json", b"{}")])
    report = pcm_zip.inspect_zip(archive, install_size=10_000, longest_base=100)
    assert not isinstance(report, Issue)
    assert report.kinds == ("symbols", "footprints", "3dmodels", "resources")
    assert set(report.members) == {name for name, _ in LIBRARY}
    assert report.ignored == ("metadata.json",)
    assert report.longest_path == 100 + len("footprints/Demo.pretty/R_0603.kicad_mod")
    assert report.declared_bytes == sum(len(data) for _, data in LIBRARY) + 2
    assert [p.name for p in tmp_path.iterdir()] == ["pkg.zip"]


def test_the_shared_rules_are_the_importers(tmp_path):
    from kicad_lib_manager.importer import package

    assert pcm_zip.hostile_reason is package.hostile_reason
    assert pcm_zip.ratio_exceeded is package.ratio_exceeded
    info = zipfile.ZipInfo("a/b")
    info.external_attr = (stat.S_IFLNK | 0o777) << 16
    assert package.hostile_reason("a/b", info) == "a symbolic link"


@pytest.mark.parametrize(
    "members",
    [
        [("metadata.json", b"{}")],  # only the package's own description
        [("metadata.json", b"{}"), ("Symbols/Demo.kicad_sym", b"x"), ("FOOTPRINTS/x.pretty/a.kicad_mod", b"x")],
        [("resources/icon.png", b"\x89PNG"), ("metadata.json", b"{}")],  # an icon is no library
        [("symbols/", b""), ("footprints/", b""), ("readme.txt", b"hi")],  # empty library folders
    ],
)
def test_a_package_with_no_library_content_is_refused(tmp_path, members):
    """WR-02: nothing to install is a refusal before anything is unpacked, never an empty install."""
    archive = _pack(tmp_path, members)
    report = pcm_zip.inspect_zip(archive)
    assert isinstance(report, Issue) and report.code == "catalog.zip_no_library"
    dest = tmp_path / "out" / "tree"
    result = pcm_zip.extract_checked(archive, dest)
    assert isinstance(result, Issue)
    assert (result.severity, result.code, result.text) == (Severity.ERROR, "catalog.zip_no_library", pcm_zip.NO_LIBRARY_TEXT)
    assert "symbols, footprints or 3D models" in result.text and "nothing was added" in result.text
    assert not dest.exists()


@pytest.mark.parametrize("member", [GOOD, ("footprints/Demo.pretty/R_0603.kicad_mod", b"(footprint)\n"), ("3dmodels/R.step", b"x")])
def test_one_library_kind_is_enough(tmp_path, member):
    result = pcm_zip.extract_checked(_pack(tmp_path, [member, ("resources/icon.png", b"\x89PNG")]), tmp_path / "tree")
    assert not isinstance(result, Issue), result
