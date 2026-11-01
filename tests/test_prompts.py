import pytest

from noteninja.prompts import load_prompt


def test_load_extract_prompt() -> None:
    prompt = load_prompt("extract")
    assert prompt.id == "extract.v1"
    assert prompt.system.strip()
    assert "$window_text" in prompt.user_template
    assert "---user---" not in prompt.system


def test_render_fills_values() -> None:
    rendered = load_prompt("extract").render(window_text="cwnd doubles every round trip")
    assert "cwnd doubles every round trip" in rendered
    assert "$window_text" not in rendered


def test_render_keeps_dollar_signs_in_values() -> None:
    assert "the plan costs $5 a month" in load_prompt("extract").render(
        window_text="the plan costs $5 a month"
    )


def test_render_missing_value_raises() -> None:
    with pytest.raises(KeyError):
        load_prompt("extract").render()


def test_unknown_prompt_raises() -> None:
    with pytest.raises(FileNotFoundError):
        load_prompt("does-not-exist")
