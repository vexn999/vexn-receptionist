"""Deterministic safety checks that run BEFORE the LLM sees a message.

For clients with a safeguarding policy (e.g. children's care), we don't rely on
the model to spot risk: a keyword match short-circuits the conversation, shows
the configured safety message and flags it for urgent human review.
"""

from __future__ import annotations

import re

_SAFEGUARDING_PATTERNS = [
    r"\babus(e|ed|ing|ive)\b",
    r"\bneglect(ed|ing)?\b",
    r"\bself[- ]?harm",
    r"\bsuicid",
    r"\bkill(ing)? (myself|himself|herself|themselves)\b",
    r"\b(in|at) (immediate )?(danger|risk)\b",
    r"\b(gone|went|is|are|has been) missing\b",
    r"\b(hurt|hurting|hit|hits|hitting|beat|beats|beating) (me|him|her|them)\b",
    r"\bunsafe\b",
    # Passive phrasing: "is being hurt", "got hit", "been groomed"
    r"\b(being|been|getting|got|gets) (hurt|harmed|hit|beaten|attacked|bullied|groomed|touched|abused)\b",
    r"\bgroom(ed|ing)\b",
    r"\btouch(ed|es|ing) (me|him|her|them)\b",
    r"\bworried (about )?(a|the|my|this|that|one) (child|kid|boy|girl|young person)",
]
_SAFEGUARDING_RE = re.compile("|".join(_SAFEGUARDING_PATTERNS), re.IGNORECASE)


def safeguarding_triggered(text: str) -> bool:
    return bool(_SAFEGUARDING_RE.search(text or ""))
