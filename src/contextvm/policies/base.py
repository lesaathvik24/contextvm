from abc import ABC, abstractmethod

from contextvm import tokens
from contextvm.errors import BudgetExceededError
from contextvm.message import Message


class EvictionPolicy(ABC):
    # Contract every implementation honors (LSP):
    #   1. All pinned messages in input appear in output unchanged.
    #   2. total_tokens(output) <= budget, or BudgetExceededError is raised.
    #   3. Output preserves the original relative order of kept messages.
    #   4. Output is a subset of input — no messages are added or modified.
    @abstractmethod
    def fit(self, messages: list[Message], budget: int) -> list[Message]:
        ...


def total_tokens(messages: list[Message]) -> int:
    # TODO(phase1): Agent A is making tokens: int non-optional on Message.
    # Once that lands, simplify to: return sum(m.tokens for m in messages)
    return sum(m.tokens if m.tokens is not None else tokens.count(m.content) for m in messages)


def validate_fit_args(messages: list[Message], budget: int) -> None:
    """Validate arguments to fit(). Raises TypeError or ValueError."""
    if not isinstance(messages, list):
        raise TypeError(f"messages must be a list, got {type(messages).__name__}")
    if not isinstance(budget, int) or isinstance(budget, bool):
        raise TypeError(f"budget must be a non-negative int, got {type(budget).__name__}")
    if budget < 0:
        raise ValueError(f"budget must be >= 0, got {budget}")


def require_pinned_within_budget(messages: list[Message], budget: int) -> None:
    pinned = [m for m in messages if m.pinned]
    pinned_total = total_tokens(pinned)
    if pinned_total > budget:
        raise BudgetExceededError(
            pinned_tokens=pinned_total,
            budget=budget,
            pinned_messages=tuple(pinned),
        )
