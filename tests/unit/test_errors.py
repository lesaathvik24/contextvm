import pytest

from contextvm.errors import BudgetExceededError, ContextVMError
from contextvm.message import Message


def _pinned_msg(tokens: int = 10) -> Message:
    return Message(role="user", content="x", tokens=tokens, created_turn=0, pinned=True)


def test_budget_exceeded_is_exception_subclass() -> None:
    assert issubclass(BudgetExceededError, Exception)


def test_context_vm_error_base() -> None:
    assert issubclass(ContextVMError, Exception)
    assert issubclass(BudgetExceededError, ContextVMError)


def test_catchable_as_context_vm_error() -> None:
    with pytest.raises(ContextVMError):
        raise BudgetExceededError(pinned_tokens=10, budget=5)


def test_carries_pinned_tokens_and_budget() -> None:
    err = BudgetExceededError(pinned_tokens=500, budget=200)
    assert err.pinned_tokens == 500
    assert err.budget == 200


def test_overflow_computed() -> None:
    err = BudgetExceededError(pinned_tokens=500, budget=200)
    assert err.overflow == 300


def test_message_contains_numbers_and_overflow() -> None:
    err = BudgetExceededError(pinned_tokens=500, budget=200)
    text = str(err)
    assert "500" in text
    assert "200" in text
    assert "300" in text  # overflow amount


def test_pinned_messages_defaults_to_empty() -> None:
    err = BudgetExceededError(pinned_tokens=10, budget=5)
    assert err.pinned_messages == ()


def test_pinned_messages_carried() -> None:
    msgs = (_pinned_msg(30), _pinned_msg(40))
    err = BudgetExceededError(pinned_tokens=70, budget=20, pinned_messages=msgs)
    assert len(err.pinned_messages) == 2
    assert err.pinned_messages[0].tokens == 30
    assert err.pinned_messages[1].tokens == 40


def test_raises_and_is_catchable() -> None:
    with pytest.raises(BudgetExceededError) as exc_info:
        raise BudgetExceededError(pinned_tokens=10, budget=5)
    assert exc_info.value.pinned_tokens == 10
