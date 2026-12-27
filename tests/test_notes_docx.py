import io
from pathlib import Path

import pytest
from docx import Document
from docx.document import Document as WordDocument
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import parse_xml

from noteninja.domain import Notes
from noteninja.errors import InputError
from noteninja.notes import read_notes

NAMESPACES = " ".join(
    f'xmlns:{prefix}="{uri}"'
    for prefix, uri in {
        "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
        "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
        "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
        "wps": "http://schemas.microsoft.com/office/word/2010/wordprocessingShape",
        "v": "urn:schemas-microsoft-com:vml",
    }.items()
)
# The smallest valid PNG: one pixel.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63"
    "64f8cf500f0003860180346d5be50000000049454e44ae426082"
)


def add_xml(document: WordDocument, xml: str) -> None:
    """Append raw XML to the body, before its final section settings."""
    element = parse_xml(xml.replace(">", f" {NAMESPACES}>", 1))
    document.element.body.insert(len(document.element.body) - 1, element)


def read(document: WordDocument, folder: Path) -> Notes:
    document.save(str(folder / "n.docx"))
    return read_notes(folder / "n.docx")


def texts(notes: Notes) -> list[str]:
    return [line.text for line in notes.lines]


def test_headings_and_lists(tmp_path: Path) -> None:
    document = Document()
    document.add_heading("Lecture 7", level=0)  # the Title style
    document.add_heading("Loss", level=1)
    document.add_paragraph("two signals")
    document.add_heading("Timeouts", level=2)
    document.add_paragraph("cwnd drops to 1", style="List Bullet")
    document.add_paragraph("then slow start", style="List Bullet 2")
    document.add_paragraph("wait", style="List Number")
    document.add_paragraph("")
    notes = read(document, tmp_path)
    assert texts(notes) == [
        "# Lecture 7",
        "# Loss",
        "two signals",
        "## Timeouts",
        "- cwnd drops to 1",
        "  - then slow start",
        "1. wait",
    ]
    assert notes.lines[4].heading_path == ("Loss", "Timeouts")
    assert notes.numbering == "paragraph"
    assert notes.source == "n.docx"
    assert notes.unread == ()


def test_heading_from_based_on_style(tmp_path: Path) -> None:
    document = Document()
    style = document.styles.add_style("Exam topic", WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = document.styles["Heading 2"]
    document.add_paragraph("Fast retransmit", style="Exam topic")
    assert texts(read(document, tmp_path)) == ["## Fast retransmit"]


def add_bold(document: WordDocument, text: str, style: str | None = None) -> None:
    document.add_paragraph(style=style).add_run(text).bold = True


def test_bold_line_is_heading(tmp_path: Path) -> None:
    document = Document()
    document.add_heading("TCP", level=1)
    add_bold(document, "Loss")
    document.add_paragraph("two signals tell the sender that something was dropped")
    add_bold(document, "A bold sentence is only emphasis.")
    add_bold(document, "timeout", style="List Bullet")
    document.add_paragraph("cwnd ").add_run("drops").bold = True
    notes = read(document, tmp_path)
    assert texts(notes) == [
        "# TCP",
        "## Loss",
        "two signals tell the sender that something was dropped",
        "A bold sentence is only emphasis.",
        "- timeout",
        "cwnd drops",
    ]
    assert notes.lines[2].heading_path == ("TCP", "Loss")


def test_bold_headings_without_heading_styles(tmp_path: Path) -> None:
    document = Document()
    add_bold(document, "Loss")
    document.add_paragraph("two signals")
    assert texts(read(document, tmp_path)) == ["# Loss", "two signals"]


def test_bold_from_a_style(tmp_path: Path) -> None:
    document = Document()
    style = document.styles.add_style("Topic", WD_STYLE_TYPE.PARAGRAPH)
    style.font.bold = True
    document.add_paragraph("Loss", style="Topic")
    document.add_paragraph("two signals")
    document.add_paragraph(style="Topic").add_run("plain").bold = False
    assert texts(read(document, tmp_path)) == ["# Loss", "two signals", "plain"]


def test_mostly_bold_notes_have_no_bold_headings(tmp_path: Path) -> None:
    document = Document()
    add_bold(document, "timeout means cwnd drops")
    add_bold(document, "then slow start")
    document.add_paragraph("ok")
    assert texts(read(document, tmp_path)) == [
        "timeout means cwnd drops",
        "then slow start",
        "ok",
    ]


def test_outline_level_and_body_text_level(tmp_path: Path) -> None:
    document = Document()
    for level, text in ((2, "deep"), (9, "body")):  # Word counts from 0, and 9 is body text
        add_xml(
            document,
            f'<w:p><w:pPr><w:outlineLvl w:val="{level}"/></w:pPr>'
            f"<w:r><w:t>{text}</w:t></w:r></w:p>",
        )
    assert texts(read(document, tmp_path)) == ["### deep", "body"]


def test_list_level_and_list_switched_off(tmp_path: Path) -> None:
    document = Document()
    # In python-docx's template, number 1 is a bullet list. Number 0 switches a list off.
    for properties, text in (
        ('<w:numPr><w:ilvl w:val="2"/><w:numId w:val="1"/></w:numPr>', "deep"),
        ('<w:pStyle w:val="ListBullet"/><w:numPr><w:numId w:val="0"/></w:numPr>', "plain"),
    ):
        add_xml(document, f"<w:p><w:pPr>{properties}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>")
    lines = texts(read(document, tmp_path))
    assert lines[0].startswith("    ")
    assert lines[1] == "plain"


def test_text_python_docx_skips(tmp_path: Path) -> None:
    document = Document()
    add_xml(
        document,
        "<w:p><w:r><w:t>ssthresh = </w:t></w:r><m:oMath><m:f><m:num><m:r><m:t>cwnd</m:t></m:r>"
        "</m:num><m:den><m:r><m:t>2</m:t></m:r></m:den></m:f></m:oMath></w:p>",
    )
    add_xml(
        document,
        '<w:p><w:ins w:id="1" w:author="a"><w:r><w:t>inserted</w:t></w:r></w:ins>'
        '<w:del w:id="2" w:author="a"><w:r><w:delText>deleted</w:delText></w:r></w:del>'
        '<w:moveFrom w:id="3" w:author="a"><w:r><w:t>moved away</w:t></w:r></w:moveFrom></w:p>',
    )
    box = "<w:txbxContent><w:p><w:r><w:t>boxed</w:t></w:r></w:p></w:txbxContent>"
    add_xml(
        document,
        "<w:p><w:r><w:t>around the box</w:t></w:r><w:r><mc:AlternateContent>"
        f'<mc:Choice Requires="wps"><w:drawing><wps:txbx>{box}</wps:txbx></w:drawing></mc:Choice>'
        f"<mc:Fallback><w:pict><v:textbox>{box}</v:textbox></w:pict></mc:Fallback>"
        "</mc:AlternateContent></w:r></w:p>",
    )
    add_xml(
        document,
        "<w:sdt><w:sdtContent><w:p><w:r><w:t>controlled</w:t></w:r></w:p></w:sdtContent></w:sdt>",
    )
    assert texts(read(document, tmp_path)) == [
        "ssthresh = cwnd/2",
        "inserted",
        "around the box",
        "boxed",
        "controlled",
    ]


def math(inner: str) -> str:
    return f"<w:p><m:oMath>{inner}</m:oMath></w:p>"


def run(text: str) -> str:
    return f"<m:r><m:t>{text}</m:t></m:r>"


@pytest.mark.parametrize(
    ("inner", "expected"),
    [
        (f"<m:sSup><m:e>{run('2')}</m:e><m:sup>{run('n')}</m:sup></m:sSup>", "2^n"),
        (f"<m:sSub><m:e>{run('x')}</m:e><m:sub>{run('i')}</m:sub></m:sSub>", "x_i"),
        (
            f"<m:sSubSup><m:e>{run('x')}</m:e><m:sub>{run('i')}</m:sub>"
            f"<m:sup>{run('2')}</m:sup></m:sSubSup>",
            "x_i^2",
        ),
        (f"<m:sSup><m:e>{run('2')}</m:e><m:sup>{run('n+1')}</m:sup></m:sSup>", "2^(n+1)"),
        (f"<m:f><m:num>{run('a+b')}</m:num><m:den>{run('2')}</m:den></m:f>", "(a+b)/2"),
        (f"<m:rad><m:deg/><m:e>{run('n')}</m:e></m:rad>", "sqrt(n)"),
        (f"<m:rad><m:deg>{run('3')}</m:deg><m:e>{run('n')}</m:e></m:rad>", "root_3(n)"),
        (f"{run('P')}<m:d><m:e>{run('A|B')}</m:e></m:d>{run('=1')}", "P(A|B)=1"),
        (f"<m:d><m:e>{run('a')}</m:e><m:e>{run('b')}</m:e></m:d>", "(a|b)"),
        (
            '<m:d><m:dPr><m:begChr m:val="|"/><m:endChr m:val="|"/></m:dPr>'
            f"<m:e>{run('x')}</m:e></m:d>",
            "|x|",
        ),
        (
            f"<m:f><m:num><m:d><m:e>{run('a+b')}</m:e></m:d></m:num>"
            f"<m:den>{run('2')}</m:den></m:f>",
            "(a+b)/2",
        ),
        (
            f"<m:f><m:num><m:d><m:e>{run('a')}</m:e></m:d><m:d><m:e>{run('b')}</m:e></m:d></m:num>"
            f"<m:den>{run('2')}</m:den></m:f>",
            "((a)(b))/2",
        ),
        (
            f'<m:nary><m:naryPr><m:chr m:val="\u2211"/></m:naryPr><m:sub>{run("i=1")}</m:sub>'
            f"<m:sup>{run('n')}</m:sup><m:e>{run('i')}</m:e></m:nary>",
            "\u2211_(i=1)^n i",
        ),
        (
            f"<m:nary><m:sub>{run('0')}</m:sub><m:sup>{run('1')}</m:sup>"
            f"<m:e>{run('x')}</m:e></m:nary>",
            "\u222b_0^1 x",
        ),
        (
            f"<m:func><m:fName><m:limLow><m:e>{run('lim')}</m:e><m:lim>{run('n')}</m:lim>"
            f"</m:limLow></m:fName><m:e>{run('f')}</m:e></m:func>",
            "lim_n f",
        ),
        (
            f'<m:bar><m:barPr><m:pos m:val="top"/></m:barPr><m:e>{run("A")}</m:e></m:bar>',
            "bar(A)",
        ),
        (f"<m:acc><m:e>{run('p')}</m:e></m:acc>", "hat(p)"),
        (
            "<m:m>"
            + "".join(
                f"<m:mr><m:e>{run(a)}</m:e><m:e>{run(b)}</m:e></m:mr>" for a, b in ("12", "34")
            )
            + "</m:m>",
            "[1, 2; 3, 4]",
        ),
        (f"<m:eqArr><m:e>{run('x=1')}</m:e><m:e>{run('y=2')}</m:e></m:eqArr>", "x=1; y=2"),
    ],
)
def test_equations(inner: str, expected: str, tmp_path: Path) -> None:
    document = Document()
    add_xml(document, math(inner))
    assert texts(read(document, tmp_path)) == [expected]


def add_scripts(document: WordDocument, *pieces: tuple[str, str]) -> None:
    """A paragraph of runs, each "" for normal text, "superscript" or "subscript"."""
    runs = "".join(
        f'<w:r><w:rPr><w:vertAlign w:val="{align or "baseline"}"/></w:rPr>'
        f'<w:t xml:space="preserve">{text}</w:t></w:r>'
        for text, align in pieces
    )
    add_xml(document, f"<w:p>{runs}</w:p>")


def test_superscripts_and_subscripts(tmp_path: Path) -> None:
    up, down = "superscript", "subscript"
    document = Document()
    add_scripts(document, ("2", ""), ("1", up), ("0", up), (" = 1024", ""))
    add_scripts(document, ("O(n", ""), ("2 ", up), ("log n)", ""))
    add_scripts(document, ("x", ""), ("i", down), (" and e", ""), ("n+1", up))
    add_scripts(document, ("the 1", ""), ("st", up), (" and 4", ""), ("th", up), (" loss", ""))
    assert texts(read(document, tmp_path)) == [
        "2^10 = 1024",
        "O(n^2 log n)",
        "x_i and e^(n+1)",
        "the 1st and 4th loss",
    ]


def test_symbol_font(tmp_path: Path) -> None:
    document = Document()
    symbols = "".join(f'<w:sym w:font="Symbol" w:char="F0{code}"/>' for code in ("61", "A3", "AE"))
    add_xml(document, f"<w:p><w:r><w:t>x</w:t>{symbols}<w:t>y</w:t></w:r></w:p>")
    assert texts(read(document, tmp_path)) == ["x\u03b1\u2264->y"]


def test_word_arrows(tmp_path: Path) -> None:
    # Typing --> in Word inserts an arrow from the Wingdings font, not a normal character.
    document = Document()
    add_xml(
        document,
        '<w:p><w:r><w:t xml:space="preserve">timeout </w:t></w:r>'
        '<w:r><w:sym w:font="Wingdings" w:char="F0E0"/></w:r>'
        '<w:r><w:t xml:space="preserve"> cwnd = 1</w:t><w:br/><w:t>then</w:t><w:tab/>'
        "<w:t>slow</w:t><w:noBreakHyphen/><w:t>start</w:t></w:r></w:p>",
    )
    assert texts(read(document, tmp_path)) == ["timeout -> cwnd = 1 then slow-start"]


def test_table_rows(tmp_path: Path) -> None:
    document = Document()
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip(table._cells, "abcd", strict=True):
        cell.text = text
    assert texts(read(document, tmp_path)) == ["a | b", "c | d"]


def test_table_used_as_a_layout(tmp_path: Path) -> None:
    # Cornell-style notes: cues in the left cell, a whole list in the right one.
    document = Document()
    cells = document.add_table(rows=1, cols=2)._cells
    cells[0].text = "Loss?"
    cells[1].text = "two signals"
    cells[1].add_paragraph("timeout", style="List Bullet")
    assert texts(read(document, tmp_path)) == ["Loss?", "two signals", "- timeout"]


def test_table_of_contents_is_skipped(tmp_path: Path) -> None:
    document = Document()
    document.styles.add_style("toc 1", WD_STYLE_TYPE.PARAGRAPH)
    document.add_paragraph("Loss 3", style="toc 1")
    document.add_heading("Loss", level=1)
    assert texts(read(document, tmp_path)) == ["# Loss"]


def test_unread_images(tmp_path: Path) -> None:
    document = Document()
    document.add_paragraph("see the graph")
    document.add_picture(io.BytesIO(PNG))
    assert read(document, tmp_path).unread == ("1 image",)
    document.add_picture(io.BytesIO(PNG))
    assert read(document, tmp_path).unread == ("2 images",)


def test_only_images(tmp_path: Path) -> None:
    document = Document()
    document.add_picture(io.BytesIO(PNG))
    with pytest.raises(InputError, match="no typed text"):
        read(document, tmp_path)


def test_empty_document(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="empty"):
        read(Document(), tmp_path)


@pytest.mark.parametrize("data", [b"not a zip", b"PK\x03\x04broken", b"\xd0\xcf\x11\xe0old", b""])
def test_broken_or_protected(data: bytes, tmp_path: Path) -> None:
    (tmp_path / "n.docx").write_bytes(data)
    with pytest.raises(InputError, match="isn't a Word file NoteNinja can open") as caught:
        read_notes(tmp_path / "n.docx")
    assert "password" in str(caught.value)
    assert ".doc" in str(caught.value)


def test_unread_footnotes(tmp_path: Path) -> None:
    document = Document()
    add_xml(document, '<w:p><w:r><w:t>RTT</w:t><w:footnoteReference w:id="2"/></w:r></w:p>')
    assert read(document, tmp_path).unread == ("1 footnote",)


def test_unread_endnotes(tmp_path: Path) -> None:
    document = Document()
    add_xml(document, '<w:p><w:r><w:t>RTT</w:t><w:endnoteReference w:id="2"/></w:r></w:p>')
    assert read(document, tmp_path).unread == ("1 endnote",)
