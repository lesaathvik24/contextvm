import pytest

from contextvm.errors import BudgetExceededError
from contextvm.message import Message
from contextvm.policies.truncation import NaiveTruncation


def _msg(content: str, *, tokens: int = 10, pinned: bool = False, turn: int = 0) -> Message:
    return Message(role="user", content=content, tokens=tokens, created_turn=turn, pinned=pinned)


def test_no_op_when_everything_fits() -> None:
    msgs = [_msg("a"), _msg("b")]
    kept = NaiveTruncation().fit(msgs, budget=100)
    assert kept == msgs


def test_drops_oldest_non_pinned_first() -> None:
    msgs = [_msg("old", turn=0), _msg("mid", turn=1), _msg("new", turn=2)]
    kept = NaiveTruncation().fit(msgs, budget=20)  # room for 2 of 3
    assert [m.content for m in kept] == ["mid", "new"]


def test_pinned_messages_are_never_dropped() -> None:
    msgs = [_msg("pinned-old", pinned=True, turn=0), _msg("a", turn=1), _msg("b", turn=2)]
    kept = NaiveTruncation().fit(msgs, budget=20)  # room for 2
    assert any(m.content == "pinned-old" for m in kept)
    assert [m.content for m in kept] == ["pinned-old", "b"]


def test_pinned_overflow_raises() -> None:
    msgs = [_msg("p1", pinned=True), _msg("p2", pinned=True)]  # 20 pinned tokens
    with pytest.raises(BudgetExceededError):
        NaiveTruncation().fit(msgs, budget=10)


def test_empty_returns_empty() -> None:
    assert NaiveTruncation().fit([], budget=10) == []


def test_order_is_preserved_among_kept() -> None:
    msgs = [_msg("a", turn=0), _msg("b", turn=1), _msg("c", turn=2), _msg("d", turn=3)]
    kept = NaiveTruncation().fit(msgs, budget=20)  # keep newest 2
    assert [m.content for m in kept] == ["c", "d"]
