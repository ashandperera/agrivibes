"""Structured LLM intake, with the rule reader as a fallback when the model fails."""

from agrivibe.service.intake import IntakeReading, RuleIntakeReader, looks_like_knowledge

INTAKE_PROMPT = """Classify one farmer message for AgriVibe intake.
question_type is decision, field_state, knowledge, or unclear.
Use unclear when the farmer has not said whether they want a field check, a spray or fertiliser decision, or a guide question.
field_id is the explicit SL-PADDY or SL-TEA id, or null. Do not invent an id.
problem is a specific crop problem or treatment such as leaf blast or fungicide.
A bare "Should I spray?" has problem null.
Set ambiguous_field true only when the message names two fields.
Return only the schema."""


def _unclear_if_empty_knowledge(reading: IntakeReading, message: str) -> IntakeReading:
    if (
        reading.question_type == "knowledge"
        and not looks_like_knowledge(message)
        and reading.field_id is None
        and reading.problem is None
    ):
        return reading.model_copy(update={"question_type": "unclear"})
    return reading


class FallbackIntakeReader:
    """Tries a structured model, then the deterministic rules if that call fails."""

    def __init__(self, model, rules: RuleIntakeReader | None = None) -> None:
        """Initializes the reader.

        Args:
            model: A chat model that supports `with_structured_output`.
            rules: The rule reader used when the model call fails. A new one is used when omitted.
        """
        self.model = model
        self.rules = rules or RuleIntakeReader()

    async def read(self, message: str) -> IntakeReading:
        """Reads one farmer message.

        Args:
            message: What the farmer wrote.

        Returns:
            The model's reading, or the rule reader's reading when the model fails
            or omits `question_type`.
        """
        try:
            structured = self.model.with_structured_output(IntakeReading)
            reading = await structured.ainvoke(f"{INTAKE_PROMPT}\n\nFarmer message:\n{message}")
            if reading is None or getattr(reading, "question_type", None) is None:
                return self.rules.read(message)
            if isinstance(reading, IntakeReading):
                return _unclear_if_empty_knowledge(reading, message)
            return _unclear_if_empty_knowledge(IntakeReading.model_validate(reading), message)
        except Exception:  # noqa: BLE001 - any classifier failure must fall back to the rules
            return self.rules.read(message)
