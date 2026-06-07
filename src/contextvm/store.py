from typing import NamedTuple

from contextvm import tokens
from contextvm.message import Message, MetadataValue, Role
from contextvm.policies.base import EvictionPolicy


class AnthropicPayload(NamedTuple):
    system: str | None
    messages: list[dict[str, str]]


class MessageStore:
    """Ordered store of conversation messages with optional eviction policy.

    All messages are added through typed helpers (``add_user``, etc.) which
    validate content, compute token cost, and return an immutable ``Message``.
    The adapter — not the store — calls ``policy.fit()`` before each send.

    Raises
    ------
    TypeError if non-str content is passed to any ``add_*`` method.
    ValueError if ``add_system`` is called more than once.
    IndexError if ``pin``/``unpin`` receives an out-of-range index.
    ValueError if ``pin``/``unpin`` is called on a message whose ``pinned``
        flag already matches the requested state.
    """

    def __init__(self, policy: EvictionPolicy | None = None) -> None:
        if policy is not None and not isinstance(policy, EvictionPolicy):
            raise TypeError(
                f"policy must be an EvictionPolicy instance or None, "
                f"got {type(policy).__name__!r}"
            )
        self._messages: list[Message] = []
        self._user_count = 0
        self._has_system = False
        self._policy = policy

    @property
    def policy(self) -> EvictionPolicy | None:
        return self._policy

    @property
    def messages(self) -> tuple[Message, ...]:
        # Return a shallow tuple of immutable (frozen) Message objects.
        # Callers get a safe snapshot without the cost of deep-copying every field.
        return tuple(self._messages)

    def add(self, role: Role, content: str, *, pinned: bool = False) -> Message:
        """Construct and store a new message.

        Parameters
        ----------
        role: one of "system", "user", "assistant".
        content: must be a non-empty ``str``.
        pinned: if True, eviction policies will never drop this message.

        Returns
        -------
        The immutable ``Message`` that was stored. Its ``metadata`` dict may be
        mutated in-place (``msg.metadata["key"] = value``).

        Raises
        ------
        TypeError if ``content`` is not a ``str``.
        ValueError if ``role == "system"`` and a system message already exists.
        """
        if not isinstance(content, str):
            raise TypeError(
                f"content must be str, got {type(content).__name__!r}"
            )
        if role == "system":
            if self._has_system:
                raise ValueError(
                    "multiple system messages not supported in v0.1; "
                    "pass a single system prompt"
                )
            self._has_system = True
        if role == "user":
            self._user_count += 1
        # A "turn" is one user message plus the responses to it. System setup
        # before the first user message belongs to turn 0.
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

    def pin(self, index: int) -> None:
        """Pin the message at ``index`` so eviction policies keep it.

        Raises
        ------
        IndexError if ``index`` is out of range or the store is empty.
        ValueError if the message is already pinned.
        """
        self._require_valid_index(index)
        msg = self._messages[index]
        if msg.pinned:
            raise ValueError(f"message at index {index} is already pinned")
        # frozen=True prevents field re-assignment; use object.__setattr__ to
        # mutate pinned while keeping the rest of the frozen contract intact.
        object.__setattr__(msg, "pinned", True)

    def unpin(self, index: int) -> None:
        """Unpin the message at ``index``.

        Raises
        ------
        IndexError if ``index`` is out of range or the store is empty.
        ValueError if the message is already unpinned.
        """
        self._require_valid_index(index)
        msg = self._messages[index]
        if not msg.pinned:
            raise ValueError(f"message at index {index} is already unpinned")
        object.__setattr__(msg, "pinned", False)

    def set_metadata(self, index: int, key: str, value: MetadataValue) -> None:
        """Attach or update a metadata entry on the message at ``index``."""
        self._require_valid_index(index)
        self._messages[index].metadata[key] = value

    def _require_valid_index(self, index: int) -> None:
        if not isinstance(index, int) or isinstance(index, bool):
            raise TypeError(f"index must be an int, got {type(index).__name__!r}")
        if len(self._messages) == 0:
            raise IndexError("store is empty; cannot pin")
        if not 0 <= index < len(self._messages):
            raise IndexError(
                f"message index {index} out of range (0..{len(self._messages) - 1})"
            )

    def to_anthropic_payload(
        self, messages: "list[Message] | None" = None
    ) -> AnthropicPayload:
        """Project messages into an ``AnthropicPayload`` (system + messages list).

        Parameters
        ----------
        messages: optional pre-filtered list (e.g. from ``policy.fit()``).
            Defaults to the full live message list.

        Returns
        -------
        AnthropicPayload with ``system: str | None`` and
        ``messages: list[dict[str, str]]`` (non-system messages only).
        """
        source = messages if messages is not None else self._messages
        system_msgs = [m.content for m in source if m.role == "system"]
        system = system_msgs[0] if system_msgs else None
        chat_messages = [m.to_anthropic_dict() for m in source if m.role != "system"]
        return AnthropicPayload(system=system, messages=chat_messages)
