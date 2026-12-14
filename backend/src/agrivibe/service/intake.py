"""Ask First intake: which slots a question needs, before any specialist runs."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

QuestionType = Literal["decision", "field_state", "knowledge", "unclear"]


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
    if question_type == "unclear":
        return ("intent",)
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


@dataclass(frozen=True)
class RegisteredField:
    id: str
    name: str
    crop: str


DEFAULT_FIELDS: tuple[RegisteredField, ...] = (
    RegisteredField("SL-PADDY-MINNERIYA", "Minneriya Paddy Fields", "paddy"),
    RegisteredField("SL-PADDY-SAMMANTHURAI", "Sammanthurai Plains / Gal Oya Scheme", "paddy"),
    RegisteredField("SL-PADDY-KALA-WEWA", "Mahaweli System H / Kala Wewa Basin", "paddy"),
    RegisteredField("SL-TEA-PEDRO", "Pedro Tea Estate", "tea"),
)


class FieldCatalog:
    def __init__(self, fields: tuple[RegisteredField, ...] = DEFAULT_FIELDS) -> None:
        self.fields = fields

    def names(self) -> str:
        labels = [field.name for field in self.fields]
        if len(labels) == 1:
            return labels[0]
        return ", ".join(labels[:-1]) + ", or " + labels[-1]

    def resolve(self, message: str) -> str | None:
        found: list[str] = []
        lowered = message.lower()
        for alias, field_id in FIELD_ALIASES:
            if alias in lowered and field_id not in found:
                found.append(field_id)
        for field in self.fields:
            if field.name.lower() in lowered and field.id not in found:
                found.append(field.id)
        for match in FIELD_ID.findall(message):
            field_id = match.upper()
            if field_id not in found:
                found.append(field_id)
        if len(found) > 1:
            return FIELD_AMBIGUOUS
        if len(found) == 1:
            return found[0]
        return None


def resolve_field(message: str) -> str | None:
    """The one field named in the message, or ambiguous when more than one matches."""
    return FieldCatalog().resolve(message)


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


KNOWLEDGE_HINTS = (
    "urea", "rate", "top dressing", "when is", "when do", "what is the", "dose",
    "circular", "guide", "bg 352", "bg352", "fertiliser subsidy", "fertilizer subsidy",
    "subsidy",
)


def looks_like_knowledge(message: str) -> bool:
    text = message.lower()
    return any(hint in text for hint in KNOWLEDGE_HINTS)


def classify(message: str) -> QuestionType:
    """Question type from keywords. Vague phrases win over decision keywords."""
    text = message.lower()
    if "what should i do" in text:
        return "unclear"
    if any(hint in text for hint in ("should i", "can i", "shall i", "spray", "fertilis", "fertiliz")):
        return "decision"
    if any(hint in text for hint in ("stressed", "stress", "healthy", "rained", "rain", "ndvi")):
        return "field_state"
    if looks_like_knowledge(message):
        return "knowledge"
    return "unclear"


def extract_problem(message: str) -> str | None:
    """A specific issue or treatment. A bare 'spray' is not a problem."""
    text = message.lower()
    for phrase in PROBLEM_PHRASES:
        if phrase in text:
            return phrase
    return None


class RuleIntakeReader:
    """Deterministic intake. Tests and the LLM fallback use this."""

    def __init__(self, catalog: FieldCatalog | None = None) -> None:
        self.catalog = catalog if catalog is not None else FieldCatalog()

    def read(self, message: str) -> IntakeReading:
        field = self.catalog.resolve(message)
        return IntakeReading(
            question_type=classify(message),
            field_id=None if field in (None, FIELD_AMBIGUOUS) else field,
            problem=extract_problem(message),
            ambiguous_field=field == FIELD_AMBIGUOUS,
        )


FIELD_QUESTION = "Which field is this about?"
PROBLEM_QUESTION = "What problem are you seeing?"
AMBIGUOUS_FIELD_QUESTION = "Which field do you mean? Name one field."
INTENT_QUESTION = "Do you want a field check, a spray or fertiliser decision, or a guide question?"
UNMATCHED_FIELD_PREFIX = "I could not match that name to a registered field."
STOP_MESSAGE = (
    "I still need the missing detail before I can check this. "
    "Please send the field and the problem in one message."
)
FRESH_PREFIXES = ("should ", "can ", "shall ", "when ", "what ", "is ", "has ", "how ")


def field_question(catalog: FieldCatalog) -> str:
    return f"{FIELD_QUESTION} {catalog.names()}."


def unmatched_field_question(catalog: FieldCatalog) -> str:
    return f"{UNMATCHED_FIELD_PREFIX} {field_question(catalog)}"


def ambiguous_field_question(catalog: FieldCatalog) -> str:
    return f"{AMBIGUOUS_FIELD_QUESTION} {catalog.names()}."


def looks_like_fresh_question(message: str) -> bool:
    """A new question starts a new request. A short slot reply continues the pending one."""
    return message.lower().strip().startswith(FRESH_PREFIXES)


def looks_like_follow_up(message: str) -> bool:
    """A continuation of the current conversation, such as asking about next week."""
    return message.lower().strip().startswith("what about")


def intent_type_from_reply(message: str) -> QuestionType | None:
    """The question type named in a reply to INTENT_QUESTION, if any."""
    text = message.lower()
    if "field check" in text:
        return "field_state"
    if "spray decision" in text or "fertiliser decision" in text or "fertilizer decision" in text:
        return "decision"
    if "guide question" in text:
        return "knowledge"
    return None


class IntakeDecision(BaseModel):
    """Whether ChatService may call the orchestrator."""

    action: Literal["clarify", "stop", "proceed"]
    status: Literal["needs_clarification", "answered"]
    question_type: QuestionType
    field_id: str | None = None
    problem: str | None = None
    answer: str | None = None
    original_question: str


def handoff_message(decision: IntakeDecision) -> str:
    if decision.field_id is None and decision.problem is None:
        return decision.original_question
    lines = [decision.original_question]
    if decision.field_id:
        lines.append(f"Field: {decision.field_id}")
    if decision.problem:
        lines.append(f"Problem: {decision.problem}")
    return "\n".join(lines)


class _Pending(BaseModel):
    question_type: QuestionType
    field_id: str | None = None
    problem: str | None = None
    clarification_count: int = 0
    original_question: str
    question: str | None = None


class ClarificationManager:
    """Pending slots for one process, keyed by farmer and thread."""

    def __init__(self, catalog: FieldCatalog | None = None) -> None:
        self.catalog = catalog or FieldCatalog()
        self._pending: dict[tuple[str, str], _Pending] = {}

    def _is_field_slot_question(self, question: str | None) -> bool:
        if not question:
            return False
        return question.startswith((FIELD_QUESTION, UNMATCHED_FIELD_PREFIX, AMBIGUOUS_FIELD_QUESTION))

    def _supported_field_id(self, field_id: str | None) -> str | None:
        """Keep a reader field only when the catalog or an explicit SL id supports it."""
        if field_id is None:
            return None
        candidate = field_id.strip()
        if not candidate:
            return None
        for field in self.catalog.fields:
            if field.id.lower() == candidate.lower():
                return field.id
        if FIELD_ID.fullmatch(candidate):
            return candidate.upper()
        return None

    def _resolved_field(self, reading: IntakeReading, message: str) -> str | None:
        catalog_field = self.catalog.resolve(message)
        if catalog_field:
            return catalog_field
        return self._supported_field_id(reading.field_id)

    def _is_only_field_reply(self, message: str, resolved: str | None) -> bool:
        """True when the reply names a field and nothing else, such as a problem."""
        if resolved is None:
            return False
        if extract_problem(message):
            return False
        leftover = message.lower()
        for field in self.catalog.fields:
            leftover = leftover.replace(field.name.lower(), " ")
        for alias, _field_id in FIELD_ALIASES:
            leftover = leftover.replace(alias, " ")
        leftover = FIELD_ID.sub(" ", leftover)
        fillers = {
            "the", "a", "an", "my", "our", "this", "that",
            "field", "fields", "farm", "plot",
            "at", "in", "on", "of", "near",
            "or", "and", "please",
        }
        tokens = [token for token in re.findall(r"[a-z0-9]+", leftover) if token not in fillers]
        return not tokens

    def decide(
        self,
        *,
        message: str,
        user_id: str,
        thread_id: str,
        reading: IntakeReading,
        saved_field_id: str | None,
        conversation_started: bool = False,
    ) -> IntakeDecision:
        key = (user_id, thread_id)
        pending = self._pending.get(key)
        continuing = pending is not None and not looks_like_fresh_question(message)
        if (
            pending is None
            and conversation_started
            and reading.question_type == "unclear"
            and looks_like_follow_up(message)
        ):
            return IntakeDecision(
                action="proceed",
                status="answered",
                question_type=reading.question_type,
                field_id=None,
                problem=None,
                original_question=message,
            )
        asked_field = False
        reply_ambiguous = reading.ambiguous_field
        unmatched_field_reply = False

        if continuing:
            original_question = pending.original_question
            question_type = pending.question_type
            field_id = pending.field_id
            problem = pending.problem
            count = pending.clarification_count
            asked = pending.question
            asked_field = self._is_field_slot_question(asked)

            if question_type == "unclear":
                adopted = intent_type_from_reply(message)
                if adopted:
                    question_type = adopted
                    field_id = field_id or self._resolved_field(reading, message)
                    if field_id == FIELD_AMBIGUOUS:
                        field_id = None
                        reply_ambiguous = True
                    problem = problem or reading.problem
                elif reading.question_type in ("decision", "field_state", "knowledge"):
                    question_type = reading.question_type
                    field_id = field_id or self._supported_field_id(reading.field_id)
                    problem = problem or reading.problem
                else:
                    self._pending.pop(key, None)
                    return IntakeDecision(
                        action="stop",
                        status="needs_clarification",
                        question_type=question_type,
                        field_id=field_id,
                        problem=problem,
                        answer=STOP_MESSAGE,
                        original_question=original_question,
                    )

            if asked_field:
                resolved = self._resolved_field(reading, message)
                if resolved == FIELD_AMBIGUOUS:
                    field_id = None
                    reply_ambiguous = True
                elif resolved:
                    field_id = resolved
                else:
                    unmatched_field_reply = True
                problem = pending.problem
            elif asked == PROBLEM_QUESTION and problem is None:
                resolved = self._resolved_field(reading, message)
                field_only = self._is_only_field_reply(message, resolved)
                if resolved == FIELD_AMBIGUOUS:
                    # Keep a known or saved field. Do not store the two-field reply as the problem.
                    if field_id is None and not saved_field_id:
                        reply_ambiguous = True
                elif resolved:
                    field_id = field_id or resolved
                if reading.problem:
                    problem = reading.problem
                elif not field_only:
                    stripped = message.strip()
                    if stripped:
                        problem = stripped.lower()
            else:
                field_id = field_id or self._resolved_field(reading, message)
                if field_id == FIELD_AMBIGUOUS:
                    field_id = None
                    reply_ambiguous = True
                problem = problem or reading.problem
        else:
            original_question = message
            question_type = reading.question_type
            field_id = self._resolved_field(reading, message)
            problem = reading.problem
            count = 0
            if reading.ambiguous_field or field_id == FIELD_AMBIGUOUS:
                field_id = None
                reply_ambiguous = True

        if field_id is None and saved_field_id:
            field_id = saved_field_id
            reply_ambiguous = False

        if question_type == "unclear" and field_id and problem:
            question_type = "decision"

        slots = Slots(field_id=field_id, problem=problem)
        if question_type == "unclear":
            missing = ["intent"]
        else:
            missing = missing_slot_names(question_type, slots)
        if reply_ambiguous and field_id is None and "field_id" not in missing:
            missing = ["field_id", *missing]

        if not missing:
            self._pending.pop(key, None)
            return IntakeDecision(
                action="proceed",
                status="answered",
                question_type=question_type,
                field_id=field_id,
                problem=problem,
                original_question=original_question,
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
                original_question=original_question,
            )

        if question_type == "unclear":
            question = INTENT_QUESTION
        elif reply_ambiguous and field_id is None:
            question = ambiguous_field_question(self.catalog)
        elif unmatched_field_reply and field_id is None:
            question = unmatched_field_question(self.catalog)
        elif "field_id" in missing:
            question = field_question(self.catalog)
        else:
            question = PROBLEM_QUESTION

        if self._is_field_slot_question(question) or question == PROBLEM_QUESTION:
            count += 1
        self._pending[key] = _Pending(
            question_type=question_type,
            field_id=field_id,
            problem=problem,
            clarification_count=count,
            original_question=original_question,
            question=question,
        )
        return IntakeDecision(
            action="clarify",
            status="needs_clarification",
            question_type=question_type,
            field_id=field_id,
            problem=problem,
            answer=question,
            original_question=original_question,
        )


def saved_field_id(store, user_id: str) -> str | None:
    """The farmer's saved field from the orchestrator store, if one is already known."""
    if store is None:
        return None
    saved = store.get(("farmers", user_id), "farm")
    if saved is None:
        return None
    return saved.value.get("field_id")


async def load_field_catalog(fieldsat) -> FieldCatalog:
    tool = next((item for item in fieldsat.tools if item.name == "list_fields"), None)
    if tool is None:
        return FieldCatalog(DEFAULT_FIELDS)
    try:
        message = await tool.ainvoke({"type": "tool_call", "id": "intake-fields", "name": "list_fields", "args": {}})
        payload = message.artifact["structured_content"]
        fields = tuple(
            RegisteredField(item["id"], item["name"], item.get("crop", "paddy"))
            for item in payload["fields"]
        )
    except Exception:  # noqa: BLE001 - intake must still start if the field list cannot be read
        return FieldCatalog(DEFAULT_FIELDS)
    if not fields:
        return FieldCatalog(DEFAULT_FIELDS)
    return FieldCatalog(fields)
