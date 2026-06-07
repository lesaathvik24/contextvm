import math

import pytest

from contextvm.errors import BudgetExceededError
from contextvm.message import Message, Role
from contextvm.policies.importance import (
    _LAMBDA_MAX,  # noqa: PLC2701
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
        for role in ("system", "user", "assistant")
    }
    assert scores["system"] > scores["user"] > scores["assistant"]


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
    role_heavy = score_message(msg, latest, {"role": 1.0, "recency": 0.0}, 0.05)
    recency_heavy = score_message(msg, latest, {"role": 0.0, "recency": 1.0}, 0.05)
    assert role_heavy != recency_heavy


def test_age_clamped_to_zero_for_direct_caller() -> None:
    # Direct call with msg.created_turn > latest_turn would produce negative age.
    # score_message clamps to max(0, ...) so recency = exp(0) = 1.0.
    msg = _msg(turn=10)
    s = score_message(msg, latest_turn=5, weights=DEFAULT_WEIGHTS, decay_lambda=0.1)
    expected = DEFAULT_WEIGHTS["role"] * 0.7 + DEFAULT_WEIGHTS["recency"] * 1.0
    assert s == pytest.approx(expected)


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


def test_pinned_overflow_carries_overflow_amount() -> None:
    msgs = [_msg(pinned=True, tokens=30), _msg(pinned=True, tokens=40)]  # 70 pinned
    with pytest.raises(BudgetExceededError) as exc_info:
        ImportanceScored().fit(msgs, budget=20)
    err = exc_info.value
    assert err.pinned_tokens == 70
    assert err.budget == 20
    assert err.overflow == 50
    assert len(err.pinned_messages) == 2


def test_tie_drops_older_first() -> None:
    # recency disabled -> two user messages tie on score; the older (turn 0) loses.
    policy = ImportanceScored(weights={"role": 1.0, "recency": 0.0})
    # Use user+assistant pair so alternation is valid, but we need 2 same-role:
    # only 1 user can survive anyway (budget=10).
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
    # Realistic alternating conversation: user/assistant pairs at turns 0,1,2.
    msgs = [
        _msg(role="user", turn=0, content="u0"),
        _msg(role="assistant", turn=0, content="a0"),
        _msg(role="user", turn=1, content="u1"),
        _msg(role="assistant", turn=1, content="a1"),
        _msg(role="user", turn=2, content="u2"),
        _msg(role="assistant", turn=2, content="a2"),
    ]
    kept = ImportanceScored().fit(msgs, budget=20)  # drop 4; keep 2
    indices = [msgs.index(m) for m in kept]
    assert indices == sorted(indices), "output order must match input order"


def test_fit_output_is_deterministic() -> None:
    msgs = [
        _msg(role="user", turn=i, content=str(i))
        for i in range(5)
    ]
    policy = ImportanceScored()
    assert policy.fit(msgs, 20) == policy.fit(msgs, 20)


# --- validation -----------------------------------------------------------


def test_negative_lambda_raises() -> None:
    with pytest.raises(ValueError, match="decay_lambda"):
        ImportanceScored(decay_lambda=-0.1)


def test_unknown_weight_key_raises() -> None:
    with pytest.raises(ValueError, match="unknown weight keys"):
        ImportanceScored(weights={"banana": 1.0})


def test_negative_weight_value_raises() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        ImportanceScored(weights={"role": -1.0})


def test_lambda_clamped_to_max() -> None:
    # λ > _LAMBDA_MAX is silently clamped, not rejected.
    p = ImportanceScored(decay_lambda=999.0)
    assert p._lambda == _LAMBDA_MAX


def test_fit_rejects_non_list_messages() -> None:
    with pytest.raises(TypeError, match="messages must be a list"):
        ImportanceScored().fit(None, 100)  # type: ignore[arg-type]


def test_fit_rejects_non_int_budget() -> None:
    with pytest.raises(TypeError, match="budget must be a non-negative int"):
        ImportanceScored().fit([], 100.5)  # type: ignore[arg-type]


def test_fit_rejects_negative_budget() -> None:
    with pytest.raises(ValueError, match="budget must be"):
        ImportanceScored().fit([], -1)


# --- alternation repair ---------------------------------------------------


def test_fit_output_alternates_user_assistant() -> None:
    # After scoring, adjacent same-role messages are removed.
    msgs = [
        _msg(role="user", turn=0, content="u0"),
        _msg(role="assistant", turn=0, content="a0"),
        _msg(role="user", turn=1, content="u1"),
        _msg(role="assistant", turn=1, content="a1"),
        _msg(role="user", turn=2, content="u2"),
    ]
    kept = ImportanceScored().fit(msgs, budget=30)
    non_system = [m for m in kept if m.role != "system"]
    for a, b in zip(non_system, non_system[1:], strict=False):
        assert a.role != b.role, f"adjacent same-role: {a.role!r} → {b.role!r}"


# --- exact-fit (off-by-one) -----------------------------------------------


def test_exactly_one_message_must_drop() -> None:
    # 3 messages, each 10 tokens, budget=20 → exactly one must drop.
    # Scoring: system (highest) > user (middle, recent) > assistant (lowest, older).
    msgs = [
        _msg(role="assistant", turn=0, content="oldest-assistant", tokens=10),
        _msg(role="system", turn=1, content="mid-system", tokens=10),
        _msg(role="user", turn=2, content="newest-user", tokens=10),
    ]
    kept = ImportanceScored().fit(msgs, budget=20)
    contents = [m.content for m in kept]
    assert "oldest-assistant" not in contents
    assert "mid-system" in contents
    assert "newest-user" in contents
