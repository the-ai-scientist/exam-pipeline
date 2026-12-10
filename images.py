"""PNG images for the vision check.

number_png draws digits in a 5x7 pixel font with the standard library only, which is enough to test
whether a model can read text in an image.
"""

import base64
import struct
import zlib
from collections.abc import Callable
from pathlib import Path

# The colour of each pixel of an image: pixel(x, y) returns (r, g, b), each from 0 to 255.
Pixel = Callable[[int, int], tuple[int, int, int]]

DIGITS = {
    "0": [" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "],
    "1": ["  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "2": [" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"],
    "3": ["#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "],
    "4": ["   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "],
    "5": ["#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "],
    "6": ["  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "],
    "7": ["#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "],
    "8": [" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "],
    "9": [" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "],
}


def _encode_png(width: int, height: int, scanlines: bytes) -> bytes:
    """Encode RGB scanlines (each a filter byte 0 followed by width * 3 bytes) as a PNG file."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8 bits per channel, RGB
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(scanlines))
            + chunk(b"IEND", b""))


def _scanlines(width: int, height: int, pixel: Pixel) -> bytes:
    """RGB rows, each a filter byte 0 followed by width * 3 bytes; pixel(x, y) returns an (r, g, b) tuple."""
    return b"".join(b"\x00" + bytes(c for x in range(width) for c in pixel(x, y)) for y in range(height))


def png(width: int, height: int, pixel: Pixel) -> bytes:
    """Encode an RGB image as PNG; pixel(x, y) returns an (r, g, b) tuple."""
    return _encode_png(width, height, _scanlines(width, height, pixel))


def _number_drawing(number: int, scale: int, margin: int) -> tuple[int, int, Pixel]:
    """Width, height and pixel function of a number in black on white, each font pixel a scale x scale square."""
    text = str(number)
    columns = len(text) * 6 - 1 + 2 * margin  # 5 columns per digit and 1 of spacing
    lines = 7 + 2 * margin

    def pixel(x: int, y: int) -> tuple[int, int, int]:
        column, line = x // scale - margin, y // scale - margin
        digit, offset = divmod(column, 6)
        if (0 <= line < 7 and 0 <= column and offset < 5 and digit < len(text)
                and DIGITS[text[digit]][line][offset] == "#"):
            return (0, 0, 0)
        return (255, 255, 255)

    return columns * scale, lines * scale, pixel


def number_png(number: int, scale: int = 8, margin: int = 2) -> bytes:
    """Draw a number in black on white, each font pixel as a scale x scale square."""
    return png(*_number_drawing(number, scale, margin))


def number_page_png(number: int, width: int = 1241, height: int = 1754, scale: int = 3, margin: int = 120) -> bytes:
    """A white image of the size of an A4 page at 150 dpi, with the number drawn small near the top
    left, about as large as a line of 10-point text."""
    text = str(number)
    white = b"\xff" * (3 * width)
    scanlines = []
    for y in range(height):
        line = (y - margin) // scale
        row = bytearray(white)
        if 0 <= line < 7 and y >= margin:
            for column in range(len(text) * 6 - 1):
                digit, offset = divmod(column, 6)
                if offset < 5 and DIGITS[text[digit]][line][offset] == "#":
                    start = 3 * (margin + column * scale)
                    row[start:start + 3 * scale] = b"\x00" * (3 * scale)
        scanlines.append(b"\x00" + bytes(row))
    return _encode_png(width, height, b"".join(scanlines))


MEDIA_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}  # the figure files problem-db allows


def file_url(path: Path) -> str:
    """A figure file as a data URL, with the media type taken from its extension."""
    return data_url(path.read_bytes(), MEDIA_TYPES[path.suffix.lower()])


def data_url(data: bytes, media_type: str = "image/png") -> str:
    """The form in which an OpenAI-compatible server receives an image or a file inside a message."""
    return f"data:{media_type};base64," + base64.b64encode(data).decode("ascii")
