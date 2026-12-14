"""Ask First intake: which slots a question needs, before any specialist runs."""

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
