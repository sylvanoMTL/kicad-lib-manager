#!/usr/bin/env python3
"""Build the app icon files from a picture (quick 261201-iqn).

Usage:
    python scripts/make_app_icon.py PICTURE [--out-dir FOLDER]

Steps: load PICTURE (a PNG with transparency), clear alpha below 8 to fully transparent, crop to the visible
pixels, add about 4% padding, make it square and centred, then scale every size smoothly from that one large
square. Writes app_icon.png (256x256) and app_icon.ico (16, 24, 32, 48, 64, 128, 256 as PNG entries in an
ICONDIR container) into FOLDER (default: kicad_lib_manager/resources). The picture is rebuilt from raw pixel
bytes, so no text metadata of PICTURE reaches the outputs. The same picture gives identical bytes.
"""

import argparse
import struct
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRect, Qt
from PySide6.QtGui import QImage

SIZES = (16, 24, 32, 48, 64, 128, 256)
NOISE_ALPHA = 8
PADDING = 0.04
PNG_SIZE = 256
DEFAULT_OUT_DIR = Path(__file__).resolve().parent.parent / "kicad_lib_manager" / "resources"


class IconError(Exception):
    """A reason the icon cannot be built."""


def clear_noise(image: QImage) -> QImage:
    """Return a fresh RGBA8888 picture with every pixel of alpha below NOISE_ALPHA set to 0,0,0,0."""
    source = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = source.width(), source.height()
    per_line = source.bytesPerLine()
    raw = bytes(source.constBits())
    data = bytearray(per_line * height)
    for y in range(height):
        row = y * per_line
        line = bytearray(raw[row : row + per_line])
        for x in range(width):
            if line[4 * x + 3] < NOISE_ALPHA:
                line[4 * x : 4 * x + 4] = b"\x00\x00\x00\x00"
        data[row : row + per_line] = line
    return QImage(bytes(data), width, height, per_line, QImage.Format.Format_RGBA8888).copy()


def content_box(image: QImage) -> QRect | None:
    """The bounding rectangle of the pixels with alpha above 0, or None when there are none."""
    source = image.convertToFormat(QImage.Format.Format_RGBA8888)
    width, height = source.width(), source.height()
    per_line = source.bytesPerLine()
    raw = bytes(source.constBits())
    left, top, right, bottom = width, height, -1, -1
    for y in range(height):
        row = y * per_line
        for x in range(width):
            if raw[row + 4 * x + 3] > 0:
                left = min(left, x)
                right = max(right, x)
                top = min(top, y)
                bottom = max(bottom, y)
    if right < 0:
        return None
    return QRect(left, top, right - left + 1, bottom - top + 1)


def square_master(image: QImage, box: QRect) -> QImage:
    """Crop to the visible box with padding, square and centred; the part outside the picture is transparent."""
    w, h = box.width(), box.height()
    pad = max(1, round(PADDING * max(w, h)))
    side = max(w, h) + 2 * pad
    left = box.left() - (side - w) // 2
    top = box.top() - (side - h) // 2
    square = image.copy(QRect(left, top, side, side))
    return square.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)


def png_bytes(image: QImage) -> bytes:
    """The PNG file bytes of a picture."""
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    ok = image.save(buffer, "PNG")
    buffer.close()
    if not ok:
        raise IconError("cannot encode a picture as PNG")
    return bytes(data)


def ico_bytes(entries: list[tuple[int, bytes]]) -> bytes:
    """An ICONDIR container of PNG entries, given as (size, png bytes) in the order to store them."""
    count = len(entries)
    head = struct.pack("<HHH", 0, 1, count)
    directory = b""
    offset = 6 + 16 * count
    for size, data in entries:
        directory += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return head + directory + b"".join(data for _size, data in entries)


def build(picture: Path) -> tuple[bytes, bytes]:
    """The bytes of app_icon.png and app_icon.ico for a picture."""
    loaded = QImage(str(picture))
    if loaded.isNull():
        raise IconError(f"cannot read {picture.name} as a picture")
    cleaned = clear_noise(loaded)
    box = content_box(cleaned)
    if box is None:
        raise IconError("the picture has no visible pixels")
    master = square_master(cleaned, box)
    entries = []
    for size in SIZES:
        scaled = master.scaled(
            size,
            size,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ).convertToFormat(QImage.Format.Format_ARGB32)
        entries.append((size, png_bytes(scaled)))
    png = dict(entries)[PNG_SIZE]
    return png, ico_bytes(entries)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the app icon files from a picture.")
    parser.add_argument("picture", type=Path, help="the source picture (PNG with transparency)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="where to write the two files")
    args = parser.parse_args(argv)
    try:
        png, ico = build(args.picture)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for name, data in (("app_icon.png", png), ("app_icon.ico", ico)):
            (args.out_dir / name).write_bytes(data)
            written.append(f"wrote {name}: {len(data)} bytes")
    except (IconError, OSError) as exc:
        print(f"make_app_icon: {exc}", file=sys.stderr)
        return 1
    print("\n".join(written))
    return 0


if __name__ == "__main__":
    sys.exit(main())
