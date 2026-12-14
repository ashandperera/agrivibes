"""Structured LLM intake, with the rule reader as a fallback when the model fails."""

from agrivibe.service.intake import IntakeReading, RuleIntakeReader

INTAKE_PROMPT = """Classify one farmer message for AgriVibe intake.
question_type is decision, field_state, or knowledge.
field_id is the explicit SL-PADDY or SL-TEA id, or null.
problem is a specific crop problem or treatment such as leaf blast or fungicide.
A bare "Should I spray?" has problem null.
Set ambiguous_field true only when the message names two fields.
Return only the schema."""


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
                return reading
            return IntakeReading.model_validate(reading)
        except Exception:  # noqa: BLE001 - any classifier failure must fall back to the rules
            return self.rules.read(message)
