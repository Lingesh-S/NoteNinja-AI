"""Notes exported by real apps. How each file was made is in fixtures/notes/exports/README.md."""

import re
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfReader

from noteninja.domain import NoteLine
from noteninja.notes import read_notes
from noteninja.text import normalize

ROOT = Path(__file__).parent.parent
EXPORTS_DIR = Path(__file__).parent / "fixtures" / "notes" / "exports"
EXPORTS = sorted(path.name for path in EXPORTS_DIR.iterdir() if path.suffix in (".docx", ".pdf"))
SOURCE = ROOT / "examples" / "tcp-congestion" / "notes.md"
# Pasted into Word with merged formatting, which leaves headings as bold text of one size. The
# title and the sections can't be told apart, so they are read as headings of the same level.
ONE_LEVEL = {"word.docx", "word.pdf"}
_MARKER = re.compile(r"^\s*(?:[-*+]|\d+\.|#+)\s+")


def plain(line: NoteLine) -> str:
    return normalize(_MARKER.sub("", line.text)).text


@pytest.mark.parametrize("name", EXPORTS)
def test_export_matches_markdown(name: str) -> None:
    expected = {plain(line): line.heading_path for line in read_notes(SOURCE).lines if plain(line)}
    actual = {plain(line): line.heading_path for line in read_notes(EXPORTS_DIR / name).lines}
    if name in ONE_LEVEL:
        expected = {text: path[-1:] for text, path in expected.items()}
    missing = expected.keys() - actual.keys()
    assert not missing
    assert {text: actual[text] for text in expected} == expected


@pytest.mark.parametrize("name", EXPORTS)
def test_exports_have_no_personal_metadata(name: str) -> None:
    path = EXPORTS_DIR / name
    if path.suffix == ".pdf":
        reader = PdfReader(path)
        assert reader.metadata is None or not reader.metadata.author
        assert reader.xmp_metadata is None or not reader.xmp_metadata.dc_creator
        return
    with zipfile.ZipFile(path) as package:
        for part in ("docProps/core.xml", "docProps/app.xml"):
            if part not in package.namelist():
                continue
            text = package.read(part).decode("utf-8")
            for tag in ("dc:creator", "cp:lastModifiedBy", "Company", "Manager"):
                assert not re.search(rf"<{tag}>[^<]+</{tag}>", text), (part, tag)
