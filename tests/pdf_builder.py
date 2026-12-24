"""Writes small PDFs from positioned text, so tests need no PDF-writing library."""

import io
from collections.abc import Sequence
from typing import NamedTuple

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

PAGE_WIDTH, PAGE_HEIGHT = 595, 842  # A4 in points


class Text(NamedTuple):
    """A piece of text with its baseline at (x, y), counted from the bottom left of the page."""

    x: float
    y: float
    size: float
    text: str
    bold: bool = False


def build_pdf(*pages: Sequence[Text], password: str | None = None) -> bytes:
    """A PDF with one page per sequence. An empty sequence gives a page without text."""
    writer = PdfWriter()
    for texts in pages:
        page = writer.add_blank_page(PAGE_WIDTH, PAGE_HEIGHT)
        fonts = DictionaryObject(
            {
                NameObject(name): DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Font"),
                        NameObject("/Subtype"): NameObject("/Type1"),
                        NameObject("/BaseFont"): NameObject(base),
                        NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
                    }
                )
                for name, base in (("/F1", "/Helvetica"), ("/F2", "/Helvetica-Bold"))
            }
        )
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): fonts})
        stream = DecodedStreamObject()
        stream.set_data(b"\n".join(_operators(text) for text in texts))
        page[NameObject("/Contents")] = writer._add_object(stream)
    if password is not None:
        writer.encrypt(password, algorithm="RC4-128")  # needs no extra crypto package
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _operators(text: Text) -> bytes:
    encoded = text.text.encode("cp1252")
    for special in (b"\\", b"(", b")"):
        encoded = encoded.replace(special, b"\\" + special)
    font = b"F2" if text.bold else b"F1"
    return b"BT /%s %g Tf 1 0 0 1 %g %g Tm (%s) Tj ET" % (
        font,
        text.size,
        text.x,
        text.y,
        encoded,
    )
