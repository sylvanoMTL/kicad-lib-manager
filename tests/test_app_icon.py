"""Tests for the app icon: the build script, the committed icon files, the loader and the startup wiring (quick 261201-iqn)."""

import importlib.util
import struct
import sys

import pytest
from PySide6.QtGui import QColor, QImage

from runfixtures import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "make_app_icon.py"
RESOURCES = REPO_ROOT / "kicad_lib_manager" / "resources"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TEXT_CHUNKS = {b"tEXt", b"iTXt", b"zTXt", b"eXIf"}
EXPECTED_SIZES = [16, 24, 32, 48, 64, 128, 256]
MARKER = "planted-metadata-marker"


def _load_script():
    """Load the script by path: a `scripts` package on sys.path could be shadowed by an installed one."""
    spec = importlib.util.spec_from_file_location("make_app_icon", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["make_app_icon"] = module
    spec.loader.exec_module(module)
    return module


icon_script = _load_script()


# -- test-local parsers, written independently of the script --------------------------------------


def parse_ico(data: bytes) -> list[dict]:
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind) == (0, 1)
    entries = []
    for k in range(count):
        width, height, colours, res, planes, bits, length, offset = struct.unpack(
            "<BBBBHHII", data[6 + 16 * k : 22 + 16 * k]
        )
        entries.append(
            {
                "width": width,
                "height": height,
                "colours": colours,
                "reserved": res,
                "planes": planes,
                "bits": bits,
                "length": length,
                "offset": offset,
                "data": data[offset : offset + length],
            }
        )
    return entries


def png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    assert data[:8] == PNG_SIGNATURE
    pos = 8
    chunks = []
    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        kind = data[pos + 4 : pos + 8]
        chunks.append((kind, data[pos + 8 : pos + 8 + length]))
        pos += 12 + length
    assert pos == len(data)
    return chunks


def png_header(data: bytes) -> tuple[int, int, int, int]:
    kind, body = png_chunks(data)[0]
    assert kind == b"IHDR"
    width, height, depth, colour = struct.unpack(">IIBB", body[:10])
    return width, height, depth, colour


def check_ico_structure(ico: bytes, png: bytes) -> None:
    entries = parse_ico(ico)
    assert len(entries) == 7
    assert [e["width"] for e in entries] == [16, 24, 32, 48, 64, 128, 0]
    assert [e["height"] for e in entries] == [16, 24, 32, 48, 64, 128, 0]
    expected = 6 + 16 * 7
    for entry, size in zip(entries, EXPECTED_SIZES):
        assert (entry["planes"], entry["bits"], entry["colours"]) == (1, 32, 0)
        assert entry["offset"] == expected
        expected += entry["length"]
        assert entry["offset"] + entry["length"] <= len(ico)
        assert entry["data"].startswith(PNG_SIGNATURE)
        assert png_header(entry["data"]) == (size, size, 8, 6)
        assert not TEXT_CHUNKS & {kind for kind, _ in png_chunks(entry["data"])}
    assert expected == len(ico)
    assert entries[-1]["data"] == png
    assert not TEXT_CHUNKS & {kind for kind, _ in png_chunks(png)}


def make_picture(path) -> None:
    image = QImage(200, 120, QImage.Format.Format_RGBA8888)
    image.fill(QColor(0, 0, 0, 0))
    for x in range(90, 190):
        for y in range(30, 90):
            image.setPixelColor(x, y, QColor(255, 0, 0, 255))
    image.setPixelColor(0, 0, QColor(10, 20, 30, 5))
    image.setPixelColor(199, 0, QColor(10, 20, 30, 7))
    image.setPixelColor(0, 119, QColor(10, 20, 30, 3))
    image.setText("Comment", MARKER)
    assert image.save(str(path), "PNG")


def alpha_box(image: QImage, threshold: int = 128) -> tuple[int, int, int, int]:
    xs, ys = [], []
    for y in range(image.height()):
        for x in range(image.width()):
            if image.pixelColor(x, y).alpha() >= threshold:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


@pytest.fixture
def built(tmp_path):
    picture = tmp_path / "source.png"
    make_picture(picture)
    out = tmp_path / "out"
    assert icon_script.main([str(picture), "--out-dir", str(out)]) == 0
    return picture, out


# -- the build script -------------------------------------------------------------------------------


def test_script_writes_exactly_the_two_files(built):
    _picture, out = built
    assert sorted(p.name for p in out.iterdir()) == ["app_icon.ico", "app_icon.png"]


def test_png_is_square_transparent_corners_and_centred(built):
    _picture, out = built
    image = QImage(str(out / "app_icon.png"))
    assert (image.width(), image.height()) == (256, 256)
    for x, y in ((0, 0), (255, 0), (0, 255), (255, 255)):
        assert image.pixelColor(x, y).alpha() == 0
    centre = image.pixelColor(128, 128)
    assert (centre.red(), centre.green(), centre.blue(), centre.alpha()) == (255, 0, 0, 255)
    left, top, right, bottom = alpha_box(image)
    margin_left, margin_right = left, 255 - right
    margin_top, margin_bottom = top, 255 - bottom
    assert abs(margin_left - margin_right) <= 2
    assert abs(margin_top - margin_bottom) <= 2
    assert 7 <= margin_left <= 13


def test_clear_noise_clears_alpha_below_the_threshold():
    image = QImage(3, 1, QImage.Format.Format_RGBA8888)
    image.setPixelColor(0, 0, QColor(9, 8, 7, 7))
    image.setPixelColor(1, 0, QColor(9, 8, 7, 8))
    image.setPixelColor(2, 0, QColor(9, 8, 7, 255))
    cleaned = icon_script.clear_noise(image)
    assert [cleaned.pixelColor(x, 0).alpha() for x in range(3)] == [0, 8, 255]
    first = cleaned.pixelColor(0, 0)
    assert (first.red(), first.green(), first.blue(), first.alpha()) == (0, 0, 0, 0)


def test_ico_structure_and_256_entry_equals_the_png(built):
    _picture, out = built
    check_ico_structure((out / "app_icon.ico").read_bytes(), (out / "app_icon.png").read_bytes())


def test_no_source_metadata_reaches_the_outputs(built):
    _picture, out = built
    for name in ("app_icon.png", "app_icon.ico"):
        data = (out / name).read_bytes()
        assert MARKER.encode() not in data
    png = (out / "app_icon.png").read_bytes()
    assert not TEXT_CHUNKS & {kind for kind, _ in png_chunks(png)}


def test_same_picture_gives_identical_bytes(built, tmp_path):
    picture, out = built
    other = tmp_path / "again"
    assert icon_script.main([str(picture), "--out-dir", str(other)]) == 0
    for name in ("app_icon.png", "app_icon.ico"):
        assert (out / name).read_bytes() == (other / name).read_bytes()


def test_bad_pictures_return_1_and_write_nothing(tmp_path, capsys):
    garbage = tmp_path / "garbage.png"
    garbage.write_bytes(b"not a picture at all")
    clear = tmp_path / "clear.png"
    image = QImage(20, 20, QImage.Format.Format_RGBA8888)
    image.fill(QColor(255, 255, 255, 5))
    assert image.save(str(clear), "PNG")
    for k, picture in enumerate((tmp_path / "missing.png", garbage, clear)):
        out = tmp_path / f"out{k}"
        capsys.readouterr()
        assert icon_script.main([str(picture), "--out-dir", str(out)]) == 1
        captured = capsys.readouterr()
        lines = [line for line in captured.err.splitlines() if line.strip()]
        assert len(lines) == 1
        assert lines[0].startswith("make_app_icon:")
        assert not out.exists()


def test_default_out_dir_is_the_resources_folder():
    assert icon_script.DEFAULT_OUT_DIR == REPO_ROOT / "kicad_lib_manager" / "resources"


# -- the committed files ----------------------------------------------------------------------------


def test_committed_icon_files_structure():
    ico = (RESOURCES / "app_icon.ico").read_bytes()
    png = (RESOURCES / "app_icon.png").read_bytes()
    check_ico_structure(ico, png)
    image = QImage(str(RESOURCES / "app_icon.png"))
    assert (image.width(), image.height()) == (256, 256)
    for x, y in ((0, 0), (255, 0), (0, 255), (255, 255)):
        assert image.pixelColor(x, y).alpha() == 0
