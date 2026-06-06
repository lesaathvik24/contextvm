import pytest

from contextvm.store import MessageStore


def test_add_preserves_order_and_assigns_increasing_turns() -> None:
    store = MessageStore()
    store.add_system("sys")
    store.add_user("u1")
    store.add_assistant("a1")
    roles = [m.role for m in store.messages]
    turns = [m.created_turn for m in store.messages]
    assert roles == ["system", "user", "assistant"]
    assert turns == [0, 1, 2]


def test_add_helpers_set_the_right_role() -> None:
    store = MessageStore()
    assert store.add_system("s").role == "system"
    assert store.add_user("u").role == "user"
    assert store.add_assistant("a").role == "assistant"
    assert store.add_tool("t").role == "tool"


def test_tokens_populated_on_add() -> None:
    store = MessageStore()
    msg = store.add_user("hello world")
    assert msg.tokens is not None
    assert msg.tokens > 0


def test_add_with_pinned_flag() -> None:
    store = MessageStore()
    msg = store.add_system("sys", pinned=True)
    assert msg.pinned is True


def test_pin_and_unpin_toggle_the_flag() -> None:
    store = MessageStore()
    store.add_user("u")
    assert store.messages[0].pinned is False
    store.pin(0)
    assert store.messages[0].pinned is True
    store.unpin(0)
    assert store.messages[0].pinned is False


def test_pin_out_of_range_raises() -> None:
    store = MessageStore()
    with pytest.raises(IndexError):
        store.pin(0)


def test_to_anthropic_payload_separates_system_and_preserves_order() -> None:
    store = MessageStore()
    store.add_system("you are helpful")
    store.add_user("hi")
    store.add_assistant("hello")
    payload = store.to_anthropic_payload()
    assert payload.system == "you are helpful"
    assert payload.messages == [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]


def test_to_anthropic_payload_joins_multiple_system_messages() -> None:
    store = MessageStore()
    store.add_system("a")
    store.add_system("b")
    assert store.to_anthropic_payload().system == "a\n\nb"


def test_empty_store_renders_empty_payload() -> None:
    payload = MessageStore().to_anthropic_payload()
    assert payload.system is None
    assert payload.messages == []


def test_messages_property_is_a_copy() -> None:
    store = MessageStore()
    store.add_user("u")
    store.messages.clear()
    assert len(store.messages) == 1
