from abc import ABC, abstractmethod

from contextvm.message import Message


class EvictionPolicy(ABC):
    @abstractmethod
    def fit(self, messages: list[Message], budget: int) -> list[Message]:
        # Contract every policy honors (LSP): pinned messages are always kept;
        # the kept total is <= budget or BudgetExceededError is raised; the
        # original order is preserved among the kept messages.
        ...
