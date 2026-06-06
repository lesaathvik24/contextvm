import math

from contextvm.message import Message, Role
from contextvm.policies.base import (
    EvictionPolicy,
    require_pinned_within_budget,
    total_tokens,
)

_ROLE_WEIGHTS: dict[Role, float] = {
    "system": 1.0,
    "user": 0.7,
    "tool": 0.6,
    "assistant": 0.5,
}

DEFAULT_WEIGHTS: dict[str, float] = {"role": 0.4, "recency": 0.4, "pinned": 0.2}


def score_message(
    msg: Message,
    latest_turn: int,
    weights: dict[str, float],
    decay_lambda: float,
) -> float:
    # Pinned is a hard guarantee (LSP: pinned always kept), so it scores +inf
    # regardless of the pinned weight — any positive weight times inf is inf, so
    # the exact weight never changes ordering. Pinning is structural, not tunable.
    if msg.pinned:
        return math.inf
    age = latest_turn - msg.created_turn
    recency = math.exp(-decay_lambda * age)
    return weights["role"] * _ROLE_WEIGHTS[msg.role] + weights["recency"] * recency


class ImportanceScored(EvictionPolicy):
    def __init__(
        self,
        weights: dict[str, float] | None = None,
        decay_lambda: float = 0.05,
    ) -> None:
        # Merge over defaults so a partial dict (e.g. {"recency": 0.9}) still has
        # every key — no KeyError deep in scoring.
        self._weights = {**DEFAULT_WEIGHTS, **(weights or {})}
        self._lambda = decay_lambda

    def fit(self, messages: list[Message], budget: int) -> list[Message]:
        require_pinned_within_budget(messages, budget)
        if total_tokens(messages) <= budget:
            return messages

        latest_turn = max(m.created_turn for m in messages)
        # Drop lowest score first; tie -> older (smaller created_turn) loses;
        # final tiebreak -> original index, for full determinism.
        drop_order = sorted(
            (it for it in enumerate(messages) if not it[1].pinned),
            key=lambda it: (
                score_message(it[1], latest_turn, self._weights, self._lambda),
                it[1].created_turn,
                it[0],
            ),
        )
        dropped: set[int] = set()
        running = total_tokens(messages)
        for i, msg in drop_order:
            if running <= budget:
                break
            dropped.add(i)
            running -= total_tokens([msg])
        return [m for i, m in enumerate(messages) if i not in dropped]
