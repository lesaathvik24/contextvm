from dataclasses import dataclass, field
from typing import Any, Literal, get_args

Role = Literal["system", "user", "assistant", "tool"]

_VALID_ROLES: frozenset[str] = frozenset(get_args(Role))


@dataclass
class Message:
    role: Role
    content: str
    tokens: int | None
    created_turn: int
    pinned: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Fail loud at the boundary: a Message is often built from caller/user
        # input, and an unknown role would silently corrupt the Anthropic payload.
        if self.role not in _VALID_ROLES:
            raise ValueError(f"invalid role {self.role!r}; must be one of {sorted(_VALID_ROLES)}")

    def to_anthropic_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}
