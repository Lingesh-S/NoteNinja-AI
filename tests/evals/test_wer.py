import pytest

from evals.wer import term_recall, word_error_rate


@pytest.mark.parametrize(
    ("reference", "hypothesis", "expected"),
    [
        ("slow start doubles", "slow start doubles", 0),
        ("slow start doubles cwnd", "slow start doubled cwnd", 0.25),
        ("16 segments", "Sixteen, segments!", 0),
        ("the sender's B-tree", "The senders b tree", 0),
        ("twenty five keys and fifty million rows", "25 keys and 50 million rows", 0),
        ("one hundred, two hundred and fifty six", "100, 256", 1 / 7),  # only "and" is missing
        ("zero point zero one", "0.01", 0),
        ("ten thousand is eighty percent", "10,000 is 80%", 0),
        ("one two", "", 1),
        ("loss", "a loss was seen", 3),
    ],
)
def test_word_error_rate(reference: str, hypothesis: str, expected: float) -> None:
    assert word_error_rate(reference, hypothesis) == pytest.approx(expected)


def test_empty_reference() -> None:
    with pytest.raises(ValueError, match="reference"):
        word_error_rate("...", "words")


def test_term_recall() -> None:
    reference = "cwnd grows, cwnd halves, and ssthresh follows"
    assert term_recall(["cwnd", "ssthresh"], reference, "CWND grows, see wind halves") == (1, 3)
    assert term_recall(["B-tree"], "a B-tree", "a b tree") == (1, 1)
    assert term_recall(["cwnd"], "cwnd", "cwnd cwnd") == (1, 1)
