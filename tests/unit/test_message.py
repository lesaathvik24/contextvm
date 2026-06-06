import pytest

from contextvm.message import Message


def test_constructs_each_role() -> None:
    for role in ("system", "user", "assistant", "tool"):
        msg = Message(role=role, content="hi", tokens=None, created_turn=0)
        assert msg.role == role


def test_defaults_pinned_false_and_empty_metadata() -> None:
    msg = Message(role="user", content="hi", tokens=None, created_turn=0)
    assert msg.pinned is False
    assert msg.metadata == {}


def test_metadata_is_not_shared_between_instances() -> None:
    a = Message(role="user", content="a", tokens=None, created_turn=0)
    b = Message(role="user", content="b", tokens=None, created_turn=1)
    a.metadata["k"] = "v"
    assert b.metadata == {}


def test_invalid_role_rejected_at_runtime() -> None:
    with pytest.raises(ValueError, match="role"):
        Message(role="bogus", content="hi", tokens=None, created_turn=0)  # type: ignore[arg-type]


def test_equality_and_repr() -> None:
    a = Message(role="user", content="hi", tokens=3, created_turn=0)
    b = Message(role="user", content="hi", tokens=3, created_turn=0)
    assert a == b
    assert "user" in repr(a)


def test_to_anthropic_dict_is_role_and_content() -> None:
    msg = Message(role="assistant", content="hello", tokens=5, created_turn=2)
    assert msg.to_anthropic_dict() == {"role": "assistant", "content": "hello"}
