from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from contextvm.message import Message


class ContextVMError(Exception):
    """Base class for all ContextVM errors. Catch this to handle any library error."""


class BudgetExceededError(ContextVMError):
    """Raised when pinned messages alone exceed the token budget.

    Attributes
    ----------
    pinned_tokens: total tokens consumed by pinned messages.
    budget: the budget that was exceeded.
    overflow: how many tokens over budget (pinned_tokens - budget).
    pinned_messages: the pinned Message objects that caused the overflow.
    """

    def __init__(
        self,
        pinned_tokens: int,
        budget: int,
        pinned_messages: tuple[Message, ...] = (),
    ) -> None:
        self.pinned_tokens = pinned_tokens
        self.budget = budget
        self.overflow = pinned_tokens - budget
        self.pinned_messages = pinned_messages
        super().__init__(
            f"pinned messages require {pinned_tokens} tokens but the budget is {budget} "
            f"(over by {self.overflow}); unpin something or raise the budget"
        )
