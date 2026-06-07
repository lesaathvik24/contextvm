import math
import types

from contextvm.message import Message, Role
from contextvm.policies.base import (
    EvictionPolicy,
    require_pinned_within_budget,
    total_tokens,
    validate_fit_args,
)

# _ROLE_WEIGHTS is immutable to prevent accidental global mutation.
# TODO(phase1): Remove "tool" entry once Agent A drops Role "tool" from message.py.
# Agent A has already removed "tool" from Role, so it is absent here.
_ROLE_WEIGHTS: types.MappingProxyType[str, float] = types.MappingProxyType(
    {
        "system": 1.0,
        "user": 0.7,
        "assistant": 0.5,
    }
)

# Provisional default; pending T4.5 ablation at values 0.02 / 0.05 / 0.10.
_DEFAULT_LAMBDA: float = 0.05

# λ is clamped to (0, 1.0]. At λ >> 1, exp(-λ·age) saturates to ~0 for all
# non-zero ages and role-weight dominates, which breaks the "higher λ drops
# old messages sooner" monotonicity guarantee. The clamp keeps the formula in
# the range where recency is the tiebreaker the caller expects.
_LAMBDA_MAX: float = 1.0

_VALID_WEIGHT_KEYS: frozenset[str] = frozenset({"role", "recency"})

DEFAULT_WEIGHTS: dict[str, float] = {"role": 0.4, "recency": 0.6}


def score_message(
    msg: Message,
    latest_turn: int,
    weights: dict[str, float],
    decay_lambda: float,
) -> float:
    """Score a single message. Higher score → higher retention priority.

    Pinned messages always return ``math.inf`` — pinning is structural, not weighted.

    Parameters
    ----------
    msg: the message to score.
    latest_turn: the highest ``created_turn`` in the conversation.
    weights: ``{"role": float, "recency": float}`` — must sum to a positive value.
    decay_lambda: recency decay constant in (0, _LAMBDA_MAX].
    """
    if msg.pinned:
        return math.inf
    # age is non-negative by contract; clamp defensively for direct callers.
    age = max(0, latest_turn - msg.created_turn)
    recency = math.exp(-decay_lambda * age)
    return weights["role"] * _ROLE_WEIGHTS[msg.role] + weights["recency"] * recency


def _repair_alternation(messages: list[Message]) -> list[Message]:
    """Remove messages that break user/assistant alternation.

    System messages are passed through unchanged at their original positions.
    Among non-system messages, we walk forward and keep a message only when it
    does not repeat the previous non-system role. When a run of same-role
    messages appears, we keep the *last* one (highest score order is already
    encoded in the input's order — callers should only call this on an
    already-ordered list).
    """
    result: list[Message] = []
    last_non_system_role: Role | None = None
    for msg in messages:
        if msg.role == "system":
            result.append(msg)
            continue
        if msg.role == last_non_system_role:
            # Same role as previous non-system — drop the earlier occurrence
            # to prefer the later (higher-priority) message.
            for j in range(len(result) - 1, -1, -1):
                if result[j].role != "system":
                    result.pop(j)
                    break
        result.append(msg)
        last_non_system_role = msg.role
    return result


class ImportanceScored(EvictionPolicy):
    """Eviction policy that keeps the highest-scoring messages within budget.

    Scores each non-pinned message as:
        ``weights["role"] * role_weight + weights["recency"] * exp(-λ * age)``

    where ``age`` is the number of user-message turns since the message was added.
    Lowest-scoring messages are evicted first; ties broken by age (older loses),
    then by original index for full determinism.

    After scoring, a post-processing step repairs user/assistant alternation so
    the output is always a valid Anthropic Messages API transcript.

    Parameters
    ----------
    weights: partial or full ``{"role": float, "recency": float}`` dict.
        Unknown keys raise ``ValueError``. Values must be non-negative.
        Defaults: ``role=0.4, recency=0.6``.
    decay_lambda: recency decay constant, clamped to ``(0, 1.0]``.
        Higher values make older messages score lower *faster*.
        Raises ``ValueError`` if negative.
    """

    def __init__(
        self,
        weights: dict[str, float] | None = None,
        decay_lambda: float = _DEFAULT_LAMBDA,
    ) -> None:
        if decay_lambda < 0:
            raise ValueError(f"decay_lambda must be >= 0, got {decay_lambda}")
        # Clamp to _LAMBDA_MAX to preserve monotonicity of the recency term.
        self._lambda = min(decay_lambda, _LAMBDA_MAX)

        provided = weights or {}
        unknown = set(provided.keys()) - _VALID_WEIGHT_KEYS
        if unknown:
            valid = sorted(_VALID_WEIGHT_KEYS)
            raise ValueError(
                f"unknown weight keys {sorted(unknown)}; valid keys are {valid}"
            )
        for k, v in provided.items():
            if not isinstance(v, (int, float)) or isinstance(v, bool) or v < 0:
                raise ValueError(f"weight '{k}' must be a non-negative float, got {v!r}")

        # Merge over defaults so a partial dict still has every key.
        self._weights = {**DEFAULT_WEIGHTS, **provided}

    def fit(self, messages: list[Message], budget: int) -> list[Message]:
        """Return the highest-priority subset of ``messages`` within ``budget`` tokens.

        Raises
        ------
        TypeError: if ``messages`` is not a list or ``budget`` is not a non-negative int.
        ValueError: if ``budget`` is negative.
        BudgetExceededError: if pinned messages alone exceed ``budget``.
        """
        validate_fit_args(messages, budget)
        require_pinned_within_budget(messages, budget)
        if total_tokens(messages) <= budget:
            return messages

        latest_turn = max(m.created_turn for m in messages)
        # Drop lowest score first; tie → older (smaller created_turn) loses;
        # final tiebreak → original index, for full determinism.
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

        kept = [m for i, m in enumerate(messages) if i not in dropped]

        # Post-condition: budget must be satisfied (catches implementation bugs).
        assert total_tokens(kept) <= budget, (
            f"BUG: fit() produced {total_tokens(kept)} tokens, budget={budget}"
        )

        # Alternation repair: remove messages that produce adjacent same-role runs.
        # The Anthropic Messages API rejects non-alternating user/assistant sequences.
        return _repair_alternation(kept)
