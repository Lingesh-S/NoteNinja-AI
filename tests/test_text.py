from hypothesis import given
from hypothesis import strategies as st

from noteninja.text import estimate_tokens, normalize, split_lines, word_count


def test_normalize_basic() -> None:
    assert normalize("  The “Slow  Start”\n— phase ").text == 'the "slow start" - phase'


def test_to_original_maps_back() -> None:
    original = "A  “B”"
    n = normalize(original)  # 'a "b"'
    s, e = n.to_original(2, 5)
    assert original[s:e] == "“B”"


def test_word_count() -> None:
    assert word_count("cwnd drops  to one") == 4
    assert word_count("   ") == 0


def test_estimate_tokens() -> None:
    assert estimate_tokens("abcd" * 10) == 10
    assert estimate_tokens("abcde") == 2


@given(st.text())
def test_idempotent(s: str) -> None:
    assert normalize(normalize(s).text).text == normalize(s).text


@given(st.text())
def test_offsets_monotonic_and_in_bounds(s: str) -> None:
    n = normalize(s)
    assert len(n.offsets) == len(n.text)
    assert list(n.offsets) == sorted(n.offsets)
    assert all(0 <= o < len(s) for o in n.offsets)


def test_split_lines_counts_only_cr_and_lf() -> None:
    assert split_lines("") == []
    assert split_lines("a\r\nb\rc\nd\n") == ["a", "b", "c", "d"]
    assert split_lines("a\n\n") == ["a", ""]
    soft = f"a\x0bb\x0cc{chr(0x2028)}d"
    assert split_lines(soft) == [soft]
