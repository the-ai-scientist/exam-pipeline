"""PNG images and small PDFs for the vision and probe checks, and the page images of decompose.

number_png draws digits in a 5x7 pixel font with the standard library only, which is enough to test
whether a model can read text in an image. number_pdf puts a number on a PDF page, also with the
standard library only, to test whether a server accepts PDF files. render_pages renders the pages
of a PDF with pypdfium2 (the PDF engine of Chrome), which is only needed for `extract --images`.
"""

import base64
import struct
import zlib
from collections.abc import Callable, Iterator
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
        if 0 <= line < 7 and 0 <= column and offset < 5 and digit < len(text):
            if DIGITS[text[digit]][line][offset] == "#":
                return (0, 0, 0)
        return (255, 255, 255)

    return columns * scale, lines * scale, pixel


def number_png(number: int, scale: int = 8, margin: int = 2) -> bytes:
    """Draw a number in black on white, each font pixel as a scale x scale square."""
    return png(*_number_drawing(number, scale, margin))


def number_pdf(number: int, as_image: bool = False) -> bytes:
    """A one-page PDF (A6) that shows the number. By default the number is text in Helvetica, so a server
    can also extract it as text; with as_image=True it is only a picture without a text layer, like a scan.

    A PDF is a list of numbered objects followed by a table (xref) of the byte offset where each one starts.
    Here: 1 catalog, 2 page list, 3 page, 4 drawing instructions, 5 font or image.
    """
    if as_image:
        width, height, pixel = _number_drawing(number, scale=8, margin=2)
        data = zlib.compress(_scanlines(width, height, pixel))
        # Predictor 15 tells the reader that each row starts with a PNG filter byte, as _scanlines writes them.
        fifth = (f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace /DeviceRGB "
                 f"/BitsPerComponent 8 /Filter /FlateDecode /DecodeParms << /Predictor 15 /Colors 3 "
                 f"/BitsPerComponent 8 /Columns {width} >> /Length {len(data)} >>\nstream\n").encode()
        fifth += data + b"\nendstream"
        resources = "/XObject << /Im1 5 0 R >>"
        drawing = f"q {width} 0 0 {height} 40 300 cm /Im1 Do Q"  # one image pixel per point
    else:
        fifth = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
        resources = "/Font << /F1 5 0 R >>"
        drawing = f"BT /F1 36 Tf 40 300 Td ({number}) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 298 420] /Resources << {resources} >> "
        f"/Contents 4 0 R >>".encode(),
        f"<< /Length {len(drawing)} >>\nstream\n{drawing}\nendstream".encode(),
        fifth,
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for n, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{n} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()  # every entry is exactly 20 bytes
    pdf += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    pdf += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(pdf)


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


def render_pages(pdf_path: Path, dpi: int = 150) -> Iterator[tuple[int, bytes]]:
    """Render every page of a PDF; yields (page number, PNG bytes). Needs pypdfium2."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        for index in range(len(pdf)):
            # RGB byte order, white background. pypdfium2 gives scale no type, so the type checker takes int from its
            # default of 1, although any number works.
            bitmap = pdf[index].render(scale=dpi / 72, rev_byteorder=True)  # pyright: ignore[reportArgumentType]
            if bitmap.n_channels != 3:
                raise ValueError(f"page {index + 1}: expected an RGB bitmap, got {bitmap.n_channels} channels")
            buffer, row = memoryview(bitmap.buffer).cast("B"), bitmap.width * 3
            scanlines = b"".join(b"\x00" + buffer[y * bitmap.stride:y * bitmap.stride + row].tobytes()
                                 for y in range(bitmap.height))
            yield index + 1, _encode_png(bitmap.width, bitmap.height, scanlines)
    finally:
        pdf.close()


def data_url(data: bytes, media_type: str = "image/png") -> str:
    """The form in which an OpenAI-compatible server receives an image or a file inside a message."""
    return f"data:{media_type};base64," + base64.b64encode(data).decode("ascii")
