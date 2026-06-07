import math

from contextvm.message import Message

# Latin/English prose averages ~3.8 characters per token on Claude.
_CHARS_PER_TOKEN = 3.8

# CJK characters tokenize at roughly 1 char ≈ 1.5 tokens on Claude.
# Covers: CJK Unified Ideographs (4E00–9FFF, 3400–4DBF, 20000–2A6DF),
# Hiragana (3040–309F), Katakana (30A0–30FF), Hangul Syllables (AC00–D7AF).
_CJK_RANGES: tuple[tuple[int, int], ...] = (
    (0x3040, 0x309F),   # Hiragana
    (0x30A0, 0x30FF),   # Katakana
    (0x3400, 0x4DBF),   # CJK Unified Ideographs Extension A
    (0x4E00, 0x9FFF),   # CJK Unified Ideographs
    (0xAC00, 0xD7AF),   # Hangul Syllables
    (0x20000, 0x2A6DF), # CJK Unified Ideographs Extension B
)
_CJK_TOKENS_PER_CHAR = 1.5


def _is_cjk(cp: int) -> bool:
    return any(lo <= cp <= hi for lo, hi in _CJK_RANGES)


def _split_cjk(text: str) -> tuple[int, int]:
    """Return (cjk_char_count, latin_char_count) for ``text``."""
    cjk = sum(1 for ch in text if _is_cjk(ord(ch)))
    return cjk, len(text) - cjk


def count(message_or_text: "Message | str") -> int:
    """Approximate Claude token cost for a string or Message.

    Uses ``len / 3.8`` for Latin text and ``len * 1.5`` for CJK characters.
    Error is typically < 15% on English prose; CJK is within 2× of real cost.

    Parameters
    ----------
    message_or_text: a ``Message`` (counts its ``content``) or a plain ``str``.

    Returns
    -------
    int ≥ 0.

    Raises
    ------
    TypeError if the argument is neither ``Message`` nor ``str``.
    """
    if not isinstance(message_or_text, (Message, str)):
        raise TypeError(
            f"count() requires Message or str, got {type(message_or_text).__name__!r}"
        )
    text: str = (
        message_or_text.content
        if isinstance(message_or_text, Message)
        else message_or_text
    )
    if not text:
        return 0
    cjk_chars, latin_chars = _split_cjk(text)
    cjk_tokens = math.ceil(cjk_chars * _CJK_TOKENS_PER_CHAR)
    latin_tokens = math.ceil(latin_chars / _CHARS_PER_TOKEN)
    return cjk_tokens + latin_tokens
