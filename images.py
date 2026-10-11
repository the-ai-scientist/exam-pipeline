"""PNG images for the vision check and the image mode of decompose.

number_png draws digits in a 5x7 pixel font with the standard library only, which is enough to test
whether a model can read text in an image. render_pages renders the pages of a PDF with pypdfium2
(the PDF engine of Chrome), which is only needed for `extract --images`.
"""

import base64
import struct
import zlib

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


def _encode_png(width, height, scanlines):
    """Encode RGB scanlines (each a filter byte 0 followed by width * 3 bytes) as a PNG file."""

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)  # 8 bits per channel, RGB
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(scanlines))
            + chunk(b"IEND", b""))


def png(width, height, pixel):
    """Encode an RGB image as PNG; pixel(x, y) returns an (r, g, b) tuple."""
    scanlines = b"".join(b"\x00" + bytes(c for x in range(width) for c in pixel(x, y)) for y in range(height))
    return _encode_png(width, height, scanlines)


def number_png(number, scale=8, margin=2):
    """Draw a number in black on white, each font pixel as a scale x scale square."""
    text = str(number)
    columns = len(text) * 6 - 1 + 2 * margin  # 5 columns per digit and 1 of spacing
    lines = 7 + 2 * margin

    def pixel(x, y):
        column, line = x // scale - margin, y // scale - margin
        digit, offset = divmod(column, 6)
        if 0 <= line < 7 and 0 <= column and offset < 5 and digit < len(text):
            if DIGITS[text[digit]][line][offset] == "#":
                return (0, 0, 0)
        return (255, 255, 255)

    return png(columns * scale, lines * scale, pixel)


def number_page_png(number, width=1241, height=1754, scale=3, margin=120):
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


def render_pages(pdf_path, dpi=150):
    """Render every page of a PDF; yields (page number, PNG bytes). Needs pypdfium2."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        for index in range(len(pdf)):
            bitmap = pdf[index].render(scale=dpi / 72, rev_byteorder=True)  # RGB byte order, white background
            if bitmap.n_channels != 3:
                raise ValueError(f"page {index + 1}: expected an RGB bitmap, got {bitmap.n_channels} channels")
            buffer, row = memoryview(bitmap.buffer).cast("B"), bitmap.width * 3
            scanlines = b"".join(b"\x00" + buffer[y * bitmap.stride:y * bitmap.stride + row].tobytes()
                                 for y in range(bitmap.height))
            yield index + 1, _encode_png(bitmap.width, bitmap.height, scanlines)
    finally:
        pdf.close()


def data_url(png_bytes):
    """The form in which an OpenAI-compatible server receives an image inside a message."""
    return "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")
