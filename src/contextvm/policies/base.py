from abc import ABC, abstractmethod

from contextvm import tokens
from contextvm.errors import BudgetExceededError
from contextvm.message import Message


class EvictionPolicy(ABC):
    @abstractmethod
    def fit(self, messages: list[Message], budget: int) -> list[Message]:
        # Contract every policy honors (LSP): pinned messages are always kept;
        # the kept total is <= budget or BudgetExceededError is raised; the
        # original order is preserved among the kept messages.
        ...


def total_tokens(messages: list[Message]) -> int:
    # tokens is int | None; the store populates it on add, but a None must still
    # contribute its real weight, so recompute locally (free, deterministic).
    return sum(m.tokens if m.tokens is not None else tokens.count(m.content) for m in messages)


def require_pinned_within_budget(messages: list[Message], budget: int) -> None:
    pinned_total = total_tokens([m for m in messages if m.pinned])
    if pinned_total > budget:
        raise BudgetExceededError(pinned_tokens=pinned_total, budget=budget)
