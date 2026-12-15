"""Per-message language detection. Uncertain input stays English."""

import re
from typing import Literal

Language = Literal["en", "si"]

# Sinhala Unicode block. Latin transliteration is not treated as Sinhala.
SINHALA_SCRIPT = re.compile(r"[\u0D80-\u0DFF]")


def detect_language(message: str) -> Language:
    """Returns `si` when Sinhala script is present, otherwise `en`.

    Mixed Sinhala and English is Sinhala. Empty text and Latin-only text are English.
    """
    if message and SINHALA_SCRIPT.search(message):
        return "si"
    return "en"
