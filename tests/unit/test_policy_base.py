import pytest

from contextvm.errors import BudgetExceededError
from contextvm.message import Message
from contextvm.policies.base import (
    EvictionPolicy,
    require_pinned_within_budget,
    total_tokens,
)


def _msg(
    content: str,
    *,
    role: str = "user",
    tokens: int | None = 1,
    pinned: bool = False,
) -> Message:
    return Message(role=role, content=content, tokens=tokens, created_turn=0, pinned=pinned)  # type: ignore[arg-type]


def test_eviction_policy_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError):
        EvictionPolicy()  # type: ignore[abstract]


def test_concrete_subclass_satisfies_the_contract() -> None:
    class KeepAll(EvictionPolicy):
        def fit(self, messages: list[Message], budget: int) -> list[Message]:
            return messages

    policy = KeepAll()
    msgs = [_msg("a"), _msg("b")]
    assert policy.fit(msgs, budget=100) == msgs


def test_total_tokens_sums_token_counts() -> None:
    assert total_tokens([_msg("a", tokens=3), _msg("b", tokens=4)]) == 7


def test_total_tokens_recomputes_when_tokens_is_none() -> None:
    # A None-token message must still contribute (mypy forces handling it);
    # we recompute locally via tokens.count rather than treating it as 0.
    msg = _msg("hello world this is some text", tokens=None)
    assert total_tokens([msg]) > 0


def test_total_tokens_of_empty_is_zero() -> None:
    assert total_tokens([]) == 0


def test_require_pinned_within_budget_passes_when_fits() -> None:
    msgs = [_msg("a", tokens=5, pinned=True), _msg("b", tokens=5)]
    require_pinned_within_budget(msgs, budget=10)  # only pinned (5) counted, no raise


def test_require_pinned_within_budget_raises_on_overflow() -> None:
    msgs = [_msg("a", tokens=8, pinned=True), _msg("b", tokens=8, pinned=True)]
    with pytest.raises(BudgetExceededError) as exc:
        require_pinned_within_budget(msgs, budget=10)
    assert exc.value.pinned_tokens == 16
    assert exc.value.budget == 10
