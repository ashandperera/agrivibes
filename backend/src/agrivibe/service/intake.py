"""Ask First intake: which slots a question needs, before any specialist runs."""

import re
from typing import Literal

from pydantic import BaseModel

QuestionType = Literal["decision", "field_state", "knowledge"]


class Slots(BaseModel):
    """The details intake has collected for one request."""

    field_id: str | None = None
    problem: str | None = None


def required_slot_names(question_type: QuestionType) -> tuple[str, ...]:
    """The slots that must be filled before specialists may run."""
    if question_type == "decision":
        return ("field_id", "problem")
    if question_type == "field_state":
        return ("field_id",)
    return ()


def missing_slot_names(question_type: QuestionType, slots: Slots) -> list[str]:
    """Required slots that are still empty, field before problem."""
    return [name for name in required_slot_names(question_type) if not getattr(slots, name)]


FIELD_AMBIGUOUS = "ambiguous"

# Place names the farmer uses, mapped to FieldSat's registered IDs.
FIELD_ALIASES: tuple[tuple[str, str], ...] = (
    ("kala wewa", "SL-PADDY-KALA-WEWA"),
    ("kalawewa", "SL-PADDY-KALA-WEWA"),
    ("sammanthurai", "SL-PADDY-SAMMANTHURAI"),
    ("minneriya", "SL-PADDY-MINNERIYA"),
    ("pedro", "SL-TEA-PEDRO"),
)

FIELD_ID = re.compile(r"\bSL-(?:PADDY|TEA)-[A-Z0-9-]+\b", re.IGNORECASE)


def resolve_field(message: str) -> str | None:
    """The one field named in the message, or ambiguous when more than one matches."""
    found: list[str] = []
    lowered = message.lower()
    for alias, field_id in FIELD_ALIASES:
        if alias in lowered and field_id not in found:
            found.append(field_id)
    for match in FIELD_ID.findall(message):
        field_id = match.upper()
        if field_id not in found:
            found.append(field_id)
    if len(found) > 1:
        return FIELD_AMBIGUOUS
    if len(found) == 1:
        return found[0]
    return None


PROBLEM_PHRASES: tuple[str, ...] = (
    "leaf blast",
    "brown spot",
    "sheath blight",
    "fungicide",
    "fertiliser",
    "fertilizer",
    "pesticide",
    "herbicide",
    "insecticide",
    "urea",
    "insects",
    "weeds",
    "pest",
    "blast",
)


class IntakeReading(BaseModel):
    """What one message contributes before the manager merges saved state."""

    question_type: QuestionType
    field_id: str | None = None
    problem: str | None = None
    ambiguous_field: bool = False


def classify(message: str) -> QuestionType:
    """Question type from keywords. Decision wins over field-state."""
    text = message.lower()
    if any(hint in text for hint in ("should i", "can i", "shall i", "spray", "fertilis", "fertiliz")):
        return "decision"
    if any(hint in text for hint in ("stressed", "stress", "healthy", "rained", "rain", "ndvi")):
        return "field_state"
    return "knowledge"


def extract_problem(message: str) -> str | None:
    """A specific issue or treatment. A bare 'spray' is not a problem."""
    text = message.lower()
    for phrase in PROBLEM_PHRASES:
        if phrase in text:
            return phrase
    return None


class RuleIntakeReader:
    """Deterministic intake. Tests and the LLM fallback use this."""

    def read(self, message: str) -> IntakeReading:
        field = resolve_field(message)
        return IntakeReading(
            question_type=classify(message),
            field_id=None if field in (None, FIELD_AMBIGUOUS) else field,
            problem=extract_problem(message),
            ambiguous_field=field == FIELD_AMBIGUOUS,
        )
