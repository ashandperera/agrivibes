"""Tokens that a Sinhala translation must keep unchanged."""

import re
from collections import Counter

# Longer matches win when they overlap, so "20 mm" and "2 October 2026" stay whole tokens.
FIELD_ID = re.compile(r"\bSL-[A-Z0-9]+(?:-[A-Z0-9]+)+\b", re.IGNORECASE)
DATE = re.compile(
    r"\b\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b",
    re.IGNORECASE,
)
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
CITATION = re.compile(r"\[[A-Za-z0-9][\w.-]*\]")
# No trailing word boundary: `%` is not a word character, so `\b` would stop before it.
NUMBER = re.compile(
    r"-?\b\d{1,3}(?:,\d{3})*(?:\.\d+)?%?(?:\s(?:mm|cm|km|kg|g|ha))?",
    re.IGNORECASE,
)

PATTERNS = (FIELD_ID, DATE, ISO_DATE, CITATION, NUMBER)


def protected_tokens(text: str) -> list[str]:
    """Field IDs, dates, numbers with units, and citation IDs, without double-counting overlaps."""
    spans = [match for pattern in PATTERNS for match in pattern.finditer(text)]
    spans.sort(key=lambda match: (match.start(), -(match.end() - match.start())))
    chosen: list[str] = []
    last_end = -1
    for match in spans:
        if match.start() < last_end:
            continue
        chosen.append(match.group(0))
        last_end = match.end()
    return chosen


def missing_tokens(english: str, translated: str) -> list[str]:
    """Protected tokens from the English text that the translation dropped or changed.

    Counts matter: two occurrences of `20` in the English answer still require two in the translation.
    """
    needed = Counter(protected_tokens(english))
    found = Counter(protected_tokens(translated))
    missing: list[str] = []
    for token, count in needed.items():
        short = count - found.get(token, 0)
        missing.extend([token] * short)
    return missing
