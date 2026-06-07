from dataclasses import dataclass, field
from typing import Literal, get_args

Role = Literal["system", "user", "assistant"]

_VALID_ROLES: frozenset[str] = frozenset(get_args(Role))

# Metadata values are restricted to JSON-primitive types so deepcopy is safe
# and `Any` is banned from the public surface (per AGENTS.md).
MetadataValue = str | int | float | bool


@dataclass(frozen=True)
class Message:
    """Immutable record of a single conversation turn.

    Constructed only via ``MessageStore.add``; the store computes ``tokens``
    at insertion time so callers can trust it is always a positive int.

    Fields
    ------
    role: one of "system", "user", "assistant".
    content: non-empty str (validated at ``MessageStore.add``).
    tokens: approximate token cost, always ≥ 0.
    created_turn: zero-based user-message index at time of insertion.
    pinned: if True, eviction policies must keep this message.
    metadata: mutable dict for caller annotations; mutate in-place only
        (e.g. ``msg.metadata["key"] = value``).

    Raises
    ------
    ValueError if ``role`` is not one of the valid roles.
    """

    role: Role
    content: str
    tokens: int
    created_turn: int
    pinned: bool = False
    # metadata is intentionally not frozen — callers mutate it in-place
    # (dict.__setitem__) which is allowed even on a frozen dataclass because
    # frozen only prevents re-binding the field, not mutating the object it holds.
    metadata: dict[str, MetadataValue] = field(default_factory=dict, compare=False, hash=False)

    def __post_init__(self) -> None:
        if self.role not in _VALID_ROLES:
            raise ValueError(
                f"invalid role {self.role!r}; must be one of {sorted(_VALID_ROLES)}"
            )

    def to_anthropic_dict(self) -> dict[str, str]:
        """Return ``{"role": ..., "content": ...}`` suitable for the Anthropic Messages API."""
        return {"role": self.role, "content": self.content}
