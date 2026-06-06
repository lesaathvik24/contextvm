import copy
from typing import NamedTuple

from contextvm import tokens
from contextvm.message import Message, Role
from contextvm.policies.base import EvictionPolicy


class AnthropicPayload(NamedTuple):
    system: str | None
    messages: list[dict[str, str]]


class MessageStore:
    def __init__(self, policy: EvictionPolicy | None = None) -> None:
        self._messages: list[Message] = []
        self._user_count = 0
        # The store holds the policy but never calls it; the adapter drives fit()
        # before each send. None = no eviction (the eval's "Unlimited" baseline).
        self._policy = policy

    @property
    def policy(self) -> EvictionPolicy | None:
        return self._policy

    @property
    def messages(self) -> list[Message]:
        # Deep copy: callers get a read-only snapshot. Message is mutable
        # (pinned/tokens/metadata), so a shallow copy would let external code
        # bypass pin()/unpin() and corrupt store state. add() returns the live
        # handle for the one case callers legitimately mutate (attaching metadata).
        return copy.deepcopy(self._messages)

    def add(self, role: Role, content: str, *, pinned: bool = False) -> Message:
        if role == "user":
            self._user_count += 1
        # A "turn" is one user message plus the responses to it. System setup
        # before the first user message belongs to turn 0, so turn = user count - 1.
        created_turn = max(0, self._user_count - 1)
        msg = Message(
            role=role,
            content=content,
            tokens=tokens.count(content),
            created_turn=created_turn,
            pinned=pinned,
        )
        self._messages.append(msg)
        return msg

    def add_system(self, content: str, *, pinned: bool = False) -> Message:
        return self.add("system", content, pinned=pinned)

    def add_user(self, content: str, *, pinned: bool = False) -> Message:
        return self.add("user", content, pinned=pinned)

    def add_assistant(self, content: str, *, pinned: bool = False) -> Message:
        return self.add("assistant", content, pinned=pinned)

    def add_tool(self, content: str, *, pinned: bool = False) -> Message:
        return self.add("tool", content, pinned=pinned)

    def pin(self, index: int) -> None:
        self._require_valid_index(index)
        self._messages[index].pinned = True

    def unpin(self, index: int) -> None:
        self._require_valid_index(index)
        self._messages[index].pinned = False

    def _require_valid_index(self, index: int) -> None:
        # Reject negatives too: pin(-1) silently pinning the last message is a
        # caller bug we should surface, not a feature. Fail loud at the boundary.
        if not 0 <= index < len(self._messages):
            raise IndexError(f"message index {index} out of range (0..{len(self._messages) - 1})")

    def to_anthropic_payload(self) -> AnthropicPayload:
        system_parts = [m.content for m in self._messages if m.role == "system"]
        system = "\n\n".join(system_parts) if system_parts else None
        messages = [m.to_anthropic_dict() for m in self._messages if m.role != "system"]
        return AnthropicPayload(system=system, messages=messages)
