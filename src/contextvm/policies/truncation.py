from contextvm.message import Message
from contextvm.policies.base import (
    EvictionPolicy,
    require_pinned_within_budget,
    total_tokens,
    validate_fit_args,
)


class NaiveTruncation(EvictionPolicy):
    """Drop the oldest non-pinned messages first until the total fits within budget.

    This is the simplest baseline: messages are evicted in insertion order
    (oldest first), skipping any pinned messages. Order of kept messages is
    preserved.

    Raises
    ------
    TypeError: if ``messages`` is not a list or ``budget`` is not a non-negative int.
    ValueError: if ``budget`` is negative.
    BudgetExceededError: if pinned messages alone exceed ``budget``.
    """

    def fit(self, messages: list[Message], budget: int) -> list[Message]:
        validate_fit_args(messages, budget)
        require_pinned_within_budget(messages, budget)
        if total_tokens(messages) <= budget:
            return messages

        dropped: set[int] = set()
        running = total_tokens(messages)
        for i, msg in enumerate(messages):
            if running <= budget:
                break
            if msg.pinned:
                continue
            dropped.add(i)
            running -= total_tokens([msg])

        kept = [m for i, m in enumerate(messages) if i not in dropped]

        # Post-condition: budget must be satisfied (catches off-by-one bugs).
        assert total_tokens(kept) <= budget, (
            f"BUG: fit() produced {total_tokens(kept)} tokens, budget={budget}"
        )

        return kept
