import os

import pytest

from contextvm.message import Message
from contextvm.tokens import count


def test_empty_string_is_zero() -> None:
    assert count("") == 0


def test_nonempty_is_positive_int() -> None:
    n = count("hello world")
    assert isinstance(n, int)
    assert n > 0


def test_deterministic() -> None:
    assert count("the quick brown fox") == count("the quick brown fox")


def test_monotonic_in_length() -> None:
    short = count("hello")
    long = count("hello there, how are you doing today?")
    assert long >= short


def test_counts_a_message_by_its_content() -> None:
    msg = Message(role="user", content="hello world", tokens=None, created_turn=0)
    assert count(msg) == count("hello world")


CALIBRATION_CORPUS = [
    "Hello, my name is Lekhan and I am building a context-window eviction library.",
    "The quick brown fox jumps over the lazy dog.",
    "def add(a: int, b: int) -> int:\n    return a + b",
    "In 2026, large language models still struggle with long-context recall.",
    "Pinned messages must never be evicted, even under tight token budgets.",
]


@pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY"),
    reason="calibration needs a real ANTHROPIC_API_KEY; skipped to keep CI free",
)
def test_calibration_within_two_percent_mean_error() -> None:
    import anthropic

    client = anthropic.Anthropic()
    rel_errors: list[float] = []
    for text in CALIBRATION_CORPUS:
        api = client.messages.count_tokens(
            model="claude-sonnet-4-6",
            messages=[{"role": "user", "content": text}],
        ).input_tokens
        local = count(text)
        rel_errors.append(abs(local - api) / api)
    mean_error = sum(rel_errors) / len(rel_errors)
    assert mean_error <= 0.02, f"mean relative error {mean_error:.3%} exceeds 2%"
