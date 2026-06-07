import pytest

from contextvm.message import Message
from contextvm.policies.base import EvictionPolicy
from contextvm.store import MessageStore


class _StubPolicy(EvictionPolicy):
    def __init__(self) -> None:
        self.fit_calls = 0

    def fit(self, messages: list[Message], budget: int) -> list[Message]:
        self.fit_calls += 1
        return messages


def test_store_defaults_to_no_policy() -> None:
    assert MessageStore().policy is None


def test_store_holds_the_policy_reference() -> None:
    policy = _StubPolicy()
    assert MessageStore(policy=policy).policy is policy


def test_store_never_invokes_fit_on_its_own() -> None:
    policy = _StubPolicy()
    store = MessageStore(policy=policy)
    store.add_user("u")
    store.add_assistant("a")
    _ = store.messages
    store.to_anthropic_payload()
    assert policy.fit_calls == 0


def test_add_preserves_order() -> None:
    store = MessageStore()
    store.add_system("sys")
    store.add_user("u1")
    store.add_assistant("a1")
    assert [m.role for m in store.messages] == ["system", "user", "assistant"]


def test_created_turn_increments_per_conversational_turn() -> None:
    store = MessageStore()
    store.add_system("sys")       # setup, before any exchange -> turn 0
    store.add_user("u1")          # first exchange -> turn 0
    store.add_assistant("a1")     # response to u1 -> turn 0
    store.add_user("u2")          # new exchange -> turn 1
    store.add_assistant("a2")     # response to u2 -> turn 1
    assert [m.created_turn for m in store.messages] == [0, 0, 0, 1, 1]


def test_created_turn_is_zero_for_system_only() -> None:
    store = MessageStore()
    store.add_system("a")
    assert [m.created_turn for m in store.messages] == [0]


def test_add_helpers_set_the_right_role() -> None:
    store = MessageStore()
    assert store.add_system("s").role == "system"
    assert store.add_user("u").role == "user"
    assert store.add_assistant("a").role == "assistant"


def test_no_add_tool_helper() -> None:
    store = MessageStore()
    assert not hasattr(store, "add_tool")


def test_tokens_populated_on_add() -> None:
    store = MessageStore()
    msg = store.add_user("hello world")
    assert isinstance(msg.tokens, int)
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


def test_pin_and_unpin_reject_negative_index() -> None:
    store = MessageStore()
    store.add_user("u")
    with pytest.raises(IndexError):
        store.pin(-1)
    with pytest.raises(IndexError):
        store.unpin(-1)


def test_pin_already_pinned_raises() -> None:
    store = MessageStore()
    store.add_user("u")
    store.pin(0)
    with pytest.raises(ValueError, match="already pinned"):
        store.pin(0)


def test_unpin_already_unpinned_raises() -> None:
    store = MessageStore()
    store.add_user("u")
    with pytest.raises(ValueError, match="already unpinned"):
        store.unpin(0)


def test_pin_on_empty_store_raises_informative_error() -> None:
    with pytest.raises(IndexError, match="empty"):
        MessageStore().pin(0)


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


def test_multiple_system_messages_raises() -> None:
    store = MessageStore()
    store.add_system("a")
    with pytest.raises(ValueError, match="multiple system messages"):
        store.add_system("b")


def test_empty_store_renders_empty_payload() -> None:
    payload = MessageStore().to_anthropic_payload()
    assert payload.system is None
    assert payload.messages == []


def test_messages_property_returns_tuple_snapshot() -> None:
    store = MessageStore()
    store.add_user("u")
    snap = store.messages
    assert isinstance(snap, tuple)
    assert len(snap) == 1


def test_messages_tuple_is_shallow_but_message_is_frozen() -> None:
    store = MessageStore()
    store.add_user("u")
    snap = store.messages
    # Message is frozen — content cannot be mutated
    with pytest.raises((AttributeError, TypeError)):
        snap[0].content = "mutated"  # type: ignore[misc]


def test_add_returns_live_message_for_metadata() -> None:
    store = MessageStore()
    msg = store.add_user("u")
    msg.metadata["source"] = "cli"
    assert store.messages[0].metadata == {"source": "cli"}


def test_set_metadata_helper() -> None:
    store = MessageStore()
    store.add_user("u")
    store.set_metadata(0, "key", "val")
    assert store.messages[0].metadata["key"] == "val"


def test_add_rejects_non_str_content() -> None:
    store = MessageStore()
    with pytest.raises(TypeError, match="content must be str"):
        store.add_user(None)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="content must be str"):
        store.add_user(["a", "b"])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="content must be str"):
        store.add_user(42)  # type: ignore[arg-type]


def test_to_anthropic_payload_accepts_filtered_messages() -> None:
    store = MessageStore()
    store.add_system("sys")
    store.add_user("u1")
    store.add_user("u2")
    # Simulate adapter passing trimmed list
    trimmed = [m for m in store.messages if m.content != "u1"]
    payload = store.to_anthropic_payload(messages=list(trimmed))
    assert payload.system == "sys"
    assert payload.messages == [{"role": "user", "content": "u2"}]


def test_public_imports_from_package_root() -> None:
    from contextvm import BudgetExceededError, Message, MessageStore  # noqa: F401


def test_store_rejects_non_policy_argument() -> None:
    with pytest.raises(TypeError, match="EvictionPolicy"):
        MessageStore(policy="bogus")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="EvictionPolicy"):
        MessageStore(policy=42)  # type: ignore[arg-type]


def test_pin_rejects_non_int_index() -> None:
    store = MessageStore()
    store.add_user("u")
    with pytest.raises(TypeError, match="index must be an int"):
        store.pin("foo")  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="index must be an int"):
        store.unpin(1.0)  # type: ignore[arg-type]
