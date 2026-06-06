from contextvm.message import Message
from contextvm.policies.base import (
    EvictionPolicy,
    require_pinned_within_budget,
    total_tokens,
)


class NaiveTruncation(EvictionPolicy):
    def fit(self, messages: list[Message], budget: int) -> list[Message]:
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
        return [m for i, m in enumerate(messages) if i not in dropped]
