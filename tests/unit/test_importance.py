import math

import pytest

from contextvm.errors import BudgetExceededError
from contextvm.message import Message, Role
from contextvm.policies.importance import (
    DEFAULT_WEIGHTS,
    ImportanceScored,
    score_message,
)


def _msg(
    *,
    role: Role = "user",
    tokens: int = 10,
    pinned: bool = False,
    turn: int = 0,
    content: str = "x",
) -> Message:
    return Message(role=role, content=content, tokens=tokens, created_turn=turn, pinned=pinned)


# --- pure scoring ---------------------------------------------------------


def test_score_orders_roles_at_equal_recency() -> None:
    latest = 0
    scores = {
        role: score_message(_msg(role=role), latest, DEFAULT_WEIGHTS, decay_lambda=0.05)
        for role in ("system", "user", "tool", "assistant")
    }
    assert scores["system"] > scores["user"] > scores["tool"] > scores["assistant"]


def test_pinned_scores_infinite() -> None:
    s = score_message(_msg(pinned=True, role="assistant", turn=0), 100, DEFAULT_WEIGHTS, 0.05)
    assert s == math.inf


def test_higher_lambda_lowers_old_message_score() -> None:
    old = _msg(turn=0)
    latest = 10
    slow = score_message(old, latest, DEFAULT_WEIGHTS, decay_lambda=0.02)
    fast = score_message(old, latest, DEFAULT_WEIGHTS, decay_lambda=0.10)
    assert fast < slow


def test_weights_change_the_score() -> None:
    msg = _msg(role="system", turn=0)
    latest = 10
    role_heavy = score_message(msg, latest, {"role": 1.0, "recency": 0.0, "pinned": 0.2}, 0.05)
    recency_heavy = score_message(msg, latest, {"role": 0.0, "recency": 1.0, "pinned": 0.2}, 0.05)
    assert role_heavy != recency_heavy


# --- fit ------------------------------------------------------------------


def test_no_op_when_everything_fits() -> None:
    msgs = [_msg(turn=0), _msg(turn=1)]
    assert ImportanceScored().fit(msgs, budget=100) == msgs


def test_empty_returns_empty() -> None:
    assert ImportanceScored().fit([], budget=10) == []


def test_drops_lowest_scoring_first() -> None:
    msgs = [
        _msg(role="system", pinned=True, turn=0, content="pin"),
        _msg(role="assistant", turn=0, content="old-assistant"),
        _msg(role="user", turn=5, content="recent-user"),
    ]
    kept = ImportanceScored().fit(msgs, budget=20)  # room for 2 of 3
    assert [m.content for m in kept] == ["pin", "recent-user"]


def test_pinned_never_dropped() -> None:
    msgs = [
        _msg(role="assistant", pinned=True, turn=0, content="pinned-old"),
        _msg(role="user", turn=5, content="recent"),
    ]
    kept = ImportanceScored().fit(msgs, budget=10)  # room for 1
    assert [m.content for m in kept] == ["pinned-old"]


def test_pinned_overflow_raises() -> None:
    msgs = [_msg(pinned=True), _msg(pinned=True)]  # 20 pinned tokens
    with pytest.raises(BudgetExceededError):
        ImportanceScored().fit(msgs, budget=10)


def test_tie_drops_older_first() -> None:
    # recency disabled -> two user messages tie on score; the older (turn 0) loses.
    policy = ImportanceScored(weights={"role": 1.0, "recency": 0.0, "pinned": 0.2})
    msgs = [_msg(role="user", turn=0, content="older"), _msg(role="user", turn=1, content="newer")]
    kept = policy.fit(msgs, budget=10)  # room for 1
    assert [m.content for m in kept] == ["newer"]


def test_weights_change_which_message_survives() -> None:
    msgs = [
        _msg(role="system", turn=0, content="old-system"),
        _msg(role="assistant", turn=5, content="new-assistant"),
    ]
    default_kept = ImportanceScored().fit(msgs, budget=10)
    recency_kept = ImportanceScored(weights={"role": 0.0, "recency": 1.0}).fit(msgs, budget=10)
    assert [m.content for m in default_kept] == ["old-system"]
    assert [m.content for m in recency_kept] == ["new-assistant"]


def test_order_preserved_among_kept() -> None:
    msgs = [
        _msg(role="user", turn=0, content="a"),
        _msg(role="user", turn=1, content="b"),
        _msg(role="user", turn=2, content="c"),
    ]
    kept = ImportanceScored().fit(msgs, budget=20)  # drop 1 -> keep 2
    assert [m.content for m in kept] == ["b", "c"]
