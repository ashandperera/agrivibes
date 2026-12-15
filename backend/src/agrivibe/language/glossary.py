"""The editable Sinhala farm glossary used during translation."""

import json
from pathlib import Path

from pydantic import BaseModel, Field


class GlossaryEntry(BaseModel):
    """One farm term. Edit the JSON file; do not hard-code terms in prompts."""

    english: str = Field(min_length=1)
    sinhala: str = Field(min_length=1)


def load_glossary() -> list[GlossaryEntry]:
    """Loads the ten-term glossary shipped with the package.

    The Sinhala wording is a draft for the learner to review. It is not an official
    Department of Agriculture terminology list.
    """
    raw = Path(__file__).with_name("glossary_si.json").read_text(encoding="utf-8")
    entries = [GlossaryEntry.model_validate(item) for item in json.loads(raw)]
    if len(entries) < 10:
        raise ValueError("The Sinhala glossary must contain at least 10 farm terms.")
    return entries


def glossary_lines(entries: list[GlossaryEntry]) -> str:
    """The glossary as lines a translator can follow."""
    return "\n".join(f"{entry.english} = {entry.sinhala}" for entry in entries)
