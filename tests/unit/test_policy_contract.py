"""Substitutability (LSP) contract: every EvictionPolicy must honor the same rules.

These assertions are policy-agnostic — they never assume *which* messages a given
policy keeps, only the invariants every policy must uphold. The eval harness swaps
policies blindly, so both must pass this identical suite.
"""

import pytest

from contextvm.errors import BudgetExceededError
from contextvm.message import Message
from contextvm.policies.base import EvictionPolicy, total_tokens
from contextvm.policies.importance import ImportanceScored
from contextvm.policies.truncation import NaiveTruncation

POLICIES = [NaiveTruncation(), ImportanceScored()]
POLICY_IDS = ["truncation", "importance"]


def _msg(
    content: str,
    *,
    tokens: int = 10,
    pinned: bool = False,
    turn: int = 0,
    role: str = "user",
) -> Message:
    return Message(role=role, content=content, tokens=tokens, created_turn=turn, pinned=pinned)  # type: ignore[arg-type]


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_no_op_when_everything_fits(policy: EvictionPolicy) -> None:
    msgs = [_msg("a", turn=0), _msg("b", turn=1, role="assistant")]
    assert policy.fit(msgs, budget=1000) == msgs


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_empty_returns_empty(policy: EvictionPolicy) -> None:
    assert policy.fit([], budget=100) == []


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_kept_total_within_budget(policy: EvictionPolicy) -> None:
    # 6 messages × 10 tokens = 60; budget 25 forces eviction.
    msgs = [_msg(str(i), turn=i // 2, role="user" if i % 2 == 0 else "assistant") for i in range(6)]
    kept = policy.fit(msgs, budget=25)
    assert total_tokens(kept) <= 25
    # At least one message kept if budget >= min token size.
    assert len(kept) > 0


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_pinned_always_kept(policy: EvictionPolicy) -> None:
    pinned1 = _msg("pinned1", pinned=True, turn=0)
    pinned2 = _msg("pinned2", pinned=True, role="assistant", turn=0)
    msgs = [
        pinned1,
        pinned2,
        _msg("a", turn=1),
        _msg("b", role="assistant", turn=1),
        _msg("c", turn=2),
    ]
    kept = policy.fit(msgs, budget=40)
    # All pinned messages must appear in output.
    kept_set = set(id(m) for m in kept)
    assert id(pinned1) in kept_set, "pinned1 must be kept"
    assert id(pinned2) in kept_set, "pinned2 must be kept"
    # Non-pinned in output must be a subset of non-pinned from input.
    input_non_pinned_ids = {id(m) for m in msgs if not m.pinned}
    for m in kept:
        if not m.pinned:
            assert id(m) in input_non_pinned_ids, "kept non-pinned must be from input"


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_pinned_overflow_raises(policy: EvictionPolicy) -> None:
    msgs = [_msg("p1", pinned=True), _msg("p2", pinned=True)]  # 20 pinned tokens
    with pytest.raises(BudgetExceededError):
        policy.fit(msgs, budget=10)


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_order_preserved_among_kept(policy: EvictionPolicy) -> None:
    # Create alternating user/assistant pairs for realistic input.
    roles = ["user", "assistant", "user", "assistant", "user", "assistant"]
    msgs = [_msg(c, turn=i // 2, role=roles[i]) for i, c in enumerate("abcdef")]
    kept = policy.fit(msgs, budget=30)
    # Assert output indices are strictly increasing (no reordering).
    indices = [msgs.index(m) for m in kept]
    assert indices == sorted(indices), "original order must be preserved among kept messages"


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_determinism(policy: EvictionPolicy) -> None:
    msgs = [
        _msg(str(i), turn=i // 2, role="user" if i % 2 == 0 else "assistant")
        for i in range(8)
    ]
    assert policy.fit(msgs, 30) == policy.fit(msgs, 30)


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_budget_zero_returns_no_unpinned(policy: EvictionPolicy) -> None:
    msgs = [_msg("a", turn=0), _msg("b", turn=1, role="assistant")]
    result = policy.fit(msgs, budget=0)
    assert result == []


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_budget_one_does_not_explode(policy: EvictionPolicy) -> None:
    # Tiny budget, non-empty input — should not raise, should not loop forever.
    msgs = [_msg("a", tokens=10, turn=0), _msg("b", tokens=10, turn=1, role="assistant")]
    result = policy.fit(msgs, budget=1)
    assert total_tokens(result) <= 1


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_kept_total_within_budget_exact(policy: EvictionPolicy) -> None:
    # Post-condition: for a range of budgets, total always <= budget.
    msgs = [
        _msg(str(i), turn=i // 2, role="user" if i % 2 == 0 else "assistant", tokens=10)
        for i in range(10)
    ]
    for budget in [0, 10, 25, 50, 75, 100]:
        kept = policy.fit(msgs, budget)
        assert total_tokens(kept) <= budget, f"over budget at budget={budget}"


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
@pytest.mark.parametrize("budget", [10, 20, 30, 40, 50])
def test_monotone_retention(policy: EvictionPolicy, budget: int) -> None:
    # More budget → at least as many messages kept (monotone retention).
    msgs = [
        _msg(str(i), turn=i // 2, role="user" if i % 2 == 0 else "assistant", tokens=10)
        for i in range(8)
    ]
    kept_small = policy.fit(msgs, budget)
    kept_large = policy.fit(msgs, budget + 10)
    assert len(kept_large) >= len(kept_small), (
        f"budget {budget+10} kept {len(kept_large)} < budget {budget} kept {len(kept_small)}"
    )


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_fit_rejects_non_list_messages(policy: EvictionPolicy) -> None:
    with pytest.raises(TypeError):
        policy.fit(None, 100)  # type: ignore[arg-type]


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_fit_rejects_non_int_budget(policy: EvictionPolicy) -> None:
    with pytest.raises(TypeError):
        policy.fit([], 100.5)  # type: ignore[arg-type]


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_fit_rejects_negative_budget(policy: EvictionPolicy) -> None:
    with pytest.raises(ValueError):
        policy.fit([], -10)
