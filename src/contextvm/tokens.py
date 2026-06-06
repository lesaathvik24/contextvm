import math

from contextvm.message import Message

# Claude's tokenizer averages ~3.8 characters per token on English prose. This is a
# local approximation; the API-calibration test (skipped without a key) tunes/guards it.
_CHARS_PER_TOKEN = 3.8


def count(message_or_text: Message | str) -> int:
    text = message_or_text.content if isinstance(message_or_text, Message) else message_or_text
    if not text:
        return 0
    return math.ceil(len(text) / _CHARS_PER_TOKEN)
