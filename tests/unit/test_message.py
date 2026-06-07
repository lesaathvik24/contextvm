import pytest

from contextvm.message import Message


def test_constructs_valid_roles() -> None:
    for role in ("system", "user", "assistant"):
        msg = Message(role=role, content="hi", tokens=2, created_turn=0)
        assert msg.role == role


def test_tool_role_is_not_valid() -> None:
    with pytest.raises((ValueError, TypeError)):
        Message(role="tool", content="hi", tokens=2, created_turn=0)  # type: ignore[arg-type]


def test_defaults_pinned_false_and_empty_metadata() -> None:
    msg = Message(role="user", content="hi", tokens=2, created_turn=0)
    assert msg.pinned is False
    assert msg.metadata == {}


def test_metadata_is_not_shared_between_instances() -> None:
    a = Message(role="user", content="a", tokens=2, created_turn=0)
    b = Message(role="user", content="b", tokens=2, created_turn=1)
    a.metadata["k"] = "v"
    assert b.metadata == {}


def test_metadata_mutable_in_place() -> None:
    # frozen=True prevents re-assigning .metadata, but mutating the dict is allowed.
    msg = Message(role="user", content="hi", tokens=2, created_turn=0)
    msg.metadata["source"] = "cli"
    assert msg.metadata["source"] == "cli"


def test_invalid_role_rejected_at_runtime() -> None:
    with pytest.raises(ValueError, match="role"):
        Message(role="bogus", content="hi", tokens=2, created_turn=0)  # type: ignore[arg-type]


def test_tokens_is_int() -> None:
    msg = Message(role="user", content="hi", tokens=3, created_turn=0)
    assert isinstance(msg.tokens, int)


def test_equality_and_repr() -> None:
    a = Message(role="user", content="hi", tokens=3, created_turn=0)
    b = Message(role="user", content="hi", tokens=3, created_turn=0)
    assert a == b
    assert "user" in repr(a)


def test_to_anthropic_dict_is_role_and_content() -> None:
    msg = Message(role="assistant", content="hello", tokens=5, created_turn=2)
    assert msg.to_anthropic_dict() == {"role": "assistant", "content": "hello"}


def test_message_is_frozen() -> None:
    msg = Message(role="user", content="hi", tokens=2, created_turn=0)
    with pytest.raises((AttributeError, TypeError)):
        msg.content = "mutated"  # type: ignore[misc]
