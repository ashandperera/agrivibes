"""Detect, translate, and check a chat turn. Agents still see English."""

from typing import Protocol

from langchain_core.messages import BaseMessage

from agrivibe.language.detect import Language, detect_language
from agrivibe.language.glossary import GlossaryEntry, glossary_lines, load_glossary
from agrivibe.language.tokens import missing_tokens

INPUT_FAILURE = (
    "I could not translate that message into English, so I did not ask the agents. "
    "Please ask again in English or Sinhala."
)
VERIFY_NOTE = (
    "The Sinhala translation could not be verified, so the English answer is shown "
    "to preserve the original figures."
)


class Translator(Protocol):
    """Turns farmer text between English and Sinhala. Tests pass a fake."""

    async def to_english(self, text: str, glossary: list[GlossaryEntry]) -> str: ...

    async def to_sinhala(self, text: str, glossary: list[GlossaryEntry]) -> str: ...


def _message_text(result: BaseMessage | str) -> str:
    content = result.content if isinstance(result, BaseMessage) else result
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict):
                parts.append(str(part.get("text", "")))
        return "".join(parts).strip()
    return str(content).strip()


class ModelTranslator:
    """One chat-model call per translation. This is not another agent."""

    def __init__(self, model) -> None:
        self.model = model

    async def to_english(self, text: str, glossary: list[GlossaryEntry]) -> str:
        return await self._translate(text, glossary, "English")

    async def to_sinhala(self, text: str, glossary: list[GlossaryEntry]) -> str:
        return await self._translate(text, glossary, "Sinhala")

    async def _translate(self, text: str, glossary: list[GlossaryEntry], target: str) -> str:
        prompt = (
            f"Translate the following farmer text into {target}.\n"
            "Do not answer the question. Do not add facts, advice, or warnings that are not in the text.\n"
            "Keep every field ID, number, unit, date, percent, and citation ID unchanged, with ASCII digits.\n"
            "Use this glossary when those English terms appear:\n"
            f"{glossary_lines(glossary)}\n\n"
            f"Text:\n{text}"
        )
        return _message_text(await self.model.ainvoke(prompt))


class LanguageLayer:
    """Wraps one farmer message. English skips translation. Sinhala is translated both ways."""

    def __init__(self, translator: Translator | None = None, glossary: list[GlossaryEntry] | None = None) -> None:
        self.translator = translator
        self.glossary = glossary if glossary is not None else load_glossary()

    async def prepare(self, message: str) -> tuple[Language, str, str | None]:
        """Returns the detected language, the English text for intake, and a blocking note.

        The note is set when Sinhala cannot be translated. Callers must not send the
        original Sinhala text to the English agents in that case.
        """
        language = detect_language(message)
        if language == "en":
            return language, message, None
        if self.translator is None:
            return language, message, INPUT_FAILURE
        try:
            english = await self.translator.to_english(message, self.glossary)
        except Exception:  # noqa: BLE001 - a dead translator must not send Sinhala into the agents
            return language, message, INPUT_FAILURE
        if not english.strip():
            return language, message, INPUT_FAILURE
        return language, english.strip(), None

    async def render(self, language: Language, english_text: str) -> str:
        """Translates an English reply back to Sinhala, or returns English when the check fails."""
        if language != "si":
            return english_text
        if self.translator is None:
            return f"{english_text}\n\n{VERIFY_NOTE}"
        try:
            translated = await self.translator.to_sinhala(english_text, self.glossary)
        except Exception:  # noqa: BLE001 - show the English answer rather than a broken translation
            return f"{english_text}\n\n{VERIFY_NOTE}"
        if not translated.strip() or missing_tokens(english_text, translated):
            return f"{english_text}\n\n{VERIFY_NOTE}"
        return translated.strip()
