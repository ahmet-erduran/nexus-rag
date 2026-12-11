"""Text normalization applied to every segment before chunking."""

import re
import unicodedata

# Characters that render as nothing but still reach the model. They are a known channel for
# hiding instructions in documents, and they break keyword matching.
_INVISIBLE = re.compile("[­͏؜ᅟᅠ឴឵᠋-᠎​-‏‪-‮⁠-⁯ㅤ︀-️﻿ﾠ￰-￻\U000e0000-\U000e0fff]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_HYPHEN_BREAK = re.compile(r"(?<=[a-z])[-‐]\n(?=[a-z])")
_INLINE_SPACE = re.compile(r"[^\S\n]+")
_SPACE_AROUND_NEWLINE = re.compile(r" *\n *")
_BLANK_LINES = re.compile(r"\n{3,}")


def normalize_text(text: str, *, dehyphenate: bool = False) -> str:
    """Return NFKC text without invisible characters and with collapsed whitespace.

    ``dehyphenate`` joins words split across lines, which only makes sense for PDFs.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = unicodedata.normalize("NFKC", text)
    text = _INVISIBLE.sub("", text)
    text = _CONTROL.sub(" ", text)
    if dehyphenate:
        text = _HYPHEN_BREAK.sub("", text)
    text = _INLINE_SPACE.sub(" ", text)
    text = _SPACE_AROUND_NEWLINE.sub("\n", text)
    text = _BLANK_LINES.sub("\n\n", text)
    return text.strip()
