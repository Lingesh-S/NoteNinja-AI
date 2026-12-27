# Real export samples

The [TCP notes](../../../../examples/tcp-congestion/notes.md) as real apps save them. `tests/test_note_exports.py` checks that each file gives the same lines and headings as the Markdown.

| File | How it was made |
|---|---|
| `word.docx` | Pasted into Word 2024 on Windows and saved |
| `word.pdf` | The same document, exported as PDF from Word |
| `browser.pdf` | Printed to PDF from Microsoft Edge, without headers and footers |

- **Headings in the Word files:** the paste merged the formatting, so headings are bold text of one size, not heading styles. NoteNinja reads them as headings, but the title and the sections end up on the same level.
- **Not covered:** OneNote and Google Docs exports, and a real Word file with heading styles. `tests/test_notes_docx.py` tests heading styles with generated files.
- **Personal data:** author, last-modified-by and company fields were cleared after exporting.

To add a sample, put it in this folder and clear those fields. The tests pick it up by its extension.
