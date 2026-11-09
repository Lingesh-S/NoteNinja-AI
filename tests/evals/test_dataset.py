from pathlib import Path

import pytest

from evals.dataset import EvalLabel, load_dataset

MINI = Path(__file__).resolve().parents[1] / "fixtures" / "evals" / "mini"


def test_load_mini_dataset() -> None:
    cases = load_dataset(MINI)
    assert [(c.lecture_id, c.variant) for c in cases] == [
        ("photosynthesis", "reference"),
        ("photosynthesis", "gaps"),
    ]
    reference, gaps = cases
    assert reference.labels == ()
    assert reference.notes_path.name == "reference.md"
    assert gaps.notes_path.name == "gaps.md"
    assert gaps.lecture_path == reference.lecture_path
    assert gaps.labels == (
        EvalLabel(
            kind="missed",
            start=12.0,
            end=18.0,
            quote="Plants release oxygen as a by-product of splitting water.",
        ),
    )


def test_unknown_label_kind_rejected(tmp_path: Path) -> None:
    lecture = tmp_path / "topic"
    (lecture / "variants").mkdir(parents=True)
    (lecture / "lecture.vtt").write_text("WEBVTT\n", encoding="utf-8")
    (lecture / "reference.md").write_text("# notes\n", encoding="utf-8")
    (lecture / "variants" / "v.md").write_text("# notes\n", encoding="utf-8")
    (lecture / "variants" / "v.labels.toml").write_text(
        '[[labels]]\nkind = "partial"\nstart = "00:01"\nend = "00:02"\nquote = "q"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="partial"):
        load_dataset(tmp_path)
