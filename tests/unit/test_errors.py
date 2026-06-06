import pytest

from contextvm.errors import BudgetExceededError


def test_is_an_exception_subclass() -> None:
    assert issubclass(BudgetExceededError, Exception)


def test_carries_pinned_tokens_and_budget() -> None:
    err = BudgetExceededError(pinned_tokens=500, budget=200)
    assert err.pinned_tokens == 500
    assert err.budget == 200


def test_message_contains_both_numbers() -> None:
    err = BudgetExceededError(pinned_tokens=500, budget=200)
    text = str(err)
    assert "500" in text
    assert "200" in text


def test_raises_and_is_catchable() -> None:
    with pytest.raises(BudgetExceededError) as exc_info:
        raise BudgetExceededError(pinned_tokens=10, budget=5)
    assert exc_info.value.pinned_tokens == 10
