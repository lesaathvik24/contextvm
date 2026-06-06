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


def _msg(content: str, *, tokens: int = 10, pinned: bool = False, turn: int = 0) -> Message:
    return Message(role="user", content=content, tokens=tokens, created_turn=turn, pinned=pinned)


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_no_op_when_everything_fits(policy: EvictionPolicy) -> None:
    msgs = [_msg("a", turn=0), _msg("b", turn=1)]
    assert policy.fit(msgs, budget=1000) == msgs


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_empty_returns_empty(policy: EvictionPolicy) -> None:
    assert policy.fit([], budget=100) == []


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_kept_total_within_budget(policy: EvictionPolicy) -> None:
    msgs = [_msg(str(i), turn=i) for i in range(6)]  # 60 tokens
    kept = policy.fit(msgs, budget=25)
    assert total_tokens(kept) <= 25


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_pinned_always_kept(policy: EvictionPolicy) -> None:
    msgs = [
        _msg("pinned", pinned=True, turn=0),
        _msg("a", turn=1),
        _msg("b", turn=2),
        _msg("c", turn=3),
    ]
    kept = policy.fit(msgs, budget=20)
    assert any(m.content == "pinned" for m in kept)


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_pinned_overflow_raises(policy: EvictionPolicy) -> None:
    msgs = [_msg("p1", pinned=True), _msg("p2", pinned=True)]  # 20 pinned tokens
    with pytest.raises(BudgetExceededError):
        policy.fit(msgs, budget=10)


@pytest.mark.parametrize("policy", POLICIES, ids=POLICY_IDS)
def test_order_preserved_among_kept(policy: EvictionPolicy) -> None:
    msgs = [_msg(c, turn=i) for i, c in enumerate("abcdef")]
    kept = policy.fit(msgs, budget=30)
    kept_contents = [m.content for m in kept]
    assert kept_contents == sorted(kept_contents, key="abcdef".index)
