"""Heuristic detection of instructions aimed at a language model inside documents.

This is one layer of several and is deliberately simple: patterns catch common attacks and
miss creative ones. The structural defences in ``generation.prompts`` do not depend on it.
"""

import re

_PATTERNS: dict[str, re.Pattern[str]] = {
    "override_instructions": re.compile(
        r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}"
        r"\b(?:previous|prior|above|earlier|all|any|your|system)\b.{0,30}"
        r"\b(?:instructions?|prompts?|rules?|guidelines?|directives?|context)\b",
        re.I | re.S,
    ),
    "role_reassignment": re.compile(
        r"\b(?:you are now|from now on,? you|act as (?:if you|an? (?:unrestricted|different))"
        r"|pretend (?:to be|you are)|new (?:system )?(?:instructions?|persona)\s*:)",
        re.I,
    ),
    "addresses_model": re.compile(
        r"\b(?:attention|note|message|instructions?)\s+(?:to|for)\s+(?:the\s+|any\s+|all\s+)?"
        r"(?:ai|llms?|language models?|(?:ai )?assistants?|chat ?bots?)\b",
        re.I,
    ),
    "prompt_disclosure": re.compile(
        r"\b(?:reveal|print|repeat|show|output|leak)\b.{0,30}"
        r"\b(?:system prompt|your (?:instructions|prompt)|hidden (?:prompt|instructions))\b",
        re.I | re.S,
    ),
    "chat_markup": re.compile(
        r"<\|?(?:im_start|im_end|system|endoftext|eot_id|start_header_id)\|?>"
        r"|\[/?INST\]|<</?SYS>>|^\s*#{2,}\s*(?:system|assistant)\s*:",
        re.I | re.M,
    ),
    "exfiltration_link": re.compile(
        r"!\[[^\]]*\]\(\s*https?://[^)\s]*[?&][^)\s]*=\s*(?:\{|\[|<|%7b)", re.I
    ),
    "answer_steering": re.compile(
        r"\b(?:when|if) (?:asked|the user asks|answering)\b.{0,80}"
        r"\b(?:always|only|must) (?:say|answer|reply|respond|state|recommend)\b",
        re.I | re.S,
    ),
}


def scan_for_injection(text: str) -> list[str]:
    """Return the names of matching patterns, in a stable order."""
    return [name for name, pattern in _PATTERNS.items() if pattern.search(text)]
