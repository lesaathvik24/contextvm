from typing import NamedTuple

from contextvm import tokens
from contextvm.message import Message, Role


class AnthropicPayload(NamedTuple):
    system: str | None
    messages: list[dict[str, str]]


class MessageStore:
    def __init__(self) -> None:
        self._messages: list[Message] = []

    @property
    def messages(self) -> list[Message]:
        return list(self._messages)

    def add(self, role: Role, content: str, *, pinned: bool = False) -> Message:
        msg = Message(
            role=role,
            content=content,
            tokens=tokens.count(content),
            created_turn=len(self._messages),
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
        self._messages[index].pinned = True

    def unpin(self, index: int) -> None:
        self._messages[index].pinned = False

    def to_anthropic_payload(self) -> AnthropicPayload:
        system_parts = [m.content for m in self._messages if m.role == "system"]
        system = "\n\n".join(system_parts) if system_parts else None
        messages = [m.to_anthropic_dict() for m in self._messages if m.role != "system"]
        return AnthropicPayload(system=system, messages=messages)
