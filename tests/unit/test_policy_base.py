import pytest

from contextvm.message import Message
from contextvm.policies.base import EvictionPolicy


def _msg(content: str, *, role: str = "user") -> Message:
    return Message(role=role, content=content, tokens=1, created_turn=0)  # type: ignore[arg-type]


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
