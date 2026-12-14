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


FIELD_QUESTION = "Which field is this about?"
PROBLEM_QUESTION = "What problem are you seeing?"
AMBIGUOUS_FIELD_QUESTION = "Which field do you mean? Name one field."
STOP_MESSAGE = (
    "I still need the missing detail before I can check this. "
    "Please send the field and the problem in one message."
)
FRESH_PREFIXES = ("should ", "can ", "shall ", "when ", "what ", "is ", "has ", "how ")


def looks_like_fresh_question(message: str) -> bool:
    """A new question starts a new request. A short slot reply continues the pending one."""
    return message.lower().strip().startswith(FRESH_PREFIXES)


class IntakeDecision(BaseModel):
    """Whether ChatService may call the orchestrator."""

    action: Literal["clarify", "stop", "proceed"]
    status: Literal["needs_clarification", "answered"]
    question_type: QuestionType
    field_id: str | None = None
    problem: str | None = None
    answer: str | None = None


class _Pending(BaseModel):
    question_type: QuestionType
    field_id: str | None = None
    problem: str | None = None
    clarification_count: int = 0


class ClarificationManager:
    """Pending slots for one process, keyed by farmer and thread."""

    def __init__(self) -> None:
        self._pending: dict[tuple[str, str], _Pending] = {}

    def decide(
        self,
        *,
        message: str,
        user_id: str,
        thread_id: str,
        reading: IntakeReading,
        saved_field_id: str | None,
    ) -> IntakeDecision:
        key = (user_id, thread_id)
        pending = self._pending.get(key)
        if pending is not None and not looks_like_fresh_question(message):
            question_type = pending.question_type
            field_id = pending.field_id or reading.field_id
            problem = pending.problem or reading.problem
            if field_id is None and question_type != "knowledge":
                field_id = reading.field_id or resolve_field(message)
                if field_id == FIELD_AMBIGUOUS:
                    field_id = None
            if problem is None and "problem" in required_slot_names(question_type):
                stripped = message.strip()
                if stripped and resolve_field(stripped) in (None, FIELD_AMBIGUOUS):
                    problem = stripped.lower()
            count = pending.clarification_count
        else:
            question_type = reading.question_type
            field_id = reading.field_id
            problem = reading.problem
            count = 0
            if reading.ambiguous_field:
                field_id = None

        if field_id is None and saved_field_id and not reading.ambiguous_field:
            field_id = saved_field_id

        slots = Slots(field_id=field_id, problem=problem)
        missing = missing_slot_names(question_type, slots)
        if reading.ambiguous_field and field_id is None and "field_id" not in missing:
            missing = ["field_id", *missing]

        if not missing:
            self._pending.pop(key, None)
            return IntakeDecision(
                action="proceed",
                status="answered",
                question_type=question_type,
                field_id=field_id,
                problem=problem,
            )

        if count >= 2:
            self._pending.pop(key, None)
            return IntakeDecision(
                action="stop",
                status="needs_clarification",
                question_type=question_type,
                field_id=field_id,
                problem=problem,
                answer=STOP_MESSAGE,
            )

        if reading.ambiguous_field and field_id is None and looks_like_fresh_question(message):
            question = AMBIGUOUS_FIELD_QUESTION
        elif "field_id" in missing:
            question = FIELD_QUESTION
        else:
            question = PROBLEM_QUESTION
        self._pending[key] = _Pending(
            question_type=question_type,
            field_id=field_id,
            problem=problem,
            clarification_count=count + 1,
        )
        return IntakeDecision(
            action="clarify",
            status="needs_clarification",
            question_type=question_type,
            field_id=field_id,
            problem=problem,
            answer=question,
        )


def saved_field_id(store, user_id: str) -> str | None:
    """The farmer's saved field from the orchestrator store, if one is already known."""
    if store is None:
        return None
    saved = store.get(("farmers", user_id), "farm")
    if saved is None:
        return None
    return saved.value.get("field_id")
