"""Token counts for prompts and filing text.

cl100k_base is exact for that encoding. Manifest rows without document text
keep the dataset's chars/4 estimate and say so in token_source.
"""

from __future__ import annotations

import tiktoken

_ENCODING_NAME = "cl100k_base"
_encoding: tiktoken.Encoding | None = None


def encoding_name() -> str:
    return _ENCODING_NAME


def count_tokens(text: str) -> int:
    global _encoding
    if _encoding is None:
        _encoding = tiktoken.get_encoding(_ENCODING_NAME)
    return len(_encoding.encode(text, disallowed_special=()))
