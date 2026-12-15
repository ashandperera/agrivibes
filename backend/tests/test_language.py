"""Sinhala detection, translation, and token checks. The translator is always a fake."""

import asyncio
import json
from pathlib import Path

from langchain_core.messages import AIMessage

from agrivibe.dependencies import get_chat_service
from agrivibe.language.detect import detect_language
from agrivibe.language.glossary import load_glossary
from agrivibe.language.layer import INPUT_FAILURE, VERIFY_NOTE, LanguageLayer, ModelTranslator
from agrivibe.language.tokens import missing_tokens, protected_tokens
from agrivibe.main import app
from agrivibe.service.chatting import ChatService
from tests.fakes import ScriptedChatModel
from tests.test_chat import chat, use_orchestrator

ENGLISH_DECISION = "Should I spray fungicide on the Minneriya field this week?"
ENGLISH_ANSWER = "Wait. Rain was 20 mm on SL-PADDY-MINNERIYA on 2 October 2026 (15.2%). See [cg-06]."
SINHALA_SPRAY = "මිනේරිය කුඹුරට දිලීර නාශක ඉසින්නද?"
FIELD_QUESTION = "කුමන කුඹුර ගැනද?"


class FakeTranslator:
    """Returns scripted text and records the glossary it was given."""

    def __init__(self, english: str, sinhala=None, fail_english: bool = False, fail_sinhala: bool = False):
        self.english = english
        self.sinhala = sinhala
        self.fail_english = fail_english
        self.fail_sinhala = fail_sinhala
        self.seen: list[tuple[str, str, list]] = []

    async def to_english(self, text: str, glossary: list) -> str:
        self.seen.append(("en", text, glossary))
        if self.fail_english:
            raise RuntimeError("translator down")
        return self.english

    async def to_sinhala(self, text: str, glossary: list) -> str:
        self.seen.append(("si", text, glossary))
        if self.fail_sinhala:
            raise RuntimeError("translator down")
        if callable(self.sinhala):
            return self.sinhala(text)
        return text if self.sinhala is None else self.sinhala


def _service(vector_store, translator, answers: list[AIMessage] | None = None):
    replies = answers if answers is not None else [AIMessage(content=ENGLISH_ANSWER)]
    _, models = use_orchestrator(vector_store, orchestrator=replies)
    current = app.dependency_overrides[get_chat_service]()
    service = ChatService(
        current.orchestrator,
        store=current.store,
        manager=current.manager,
        reader=current.reader,
        language_layer=LanguageLayer(translator=translator),
    )
    app.dependency_overrides[get_chat_service] = lambda: service
    return models


def test_sinhala_script_is_detected_and_uncertain_text_stays_english():
    assert detect_language("මගේ කුඹුර") == "si"
    assert detect_language("Should I spray?") == "en"
    assert detect_language("") == "en"
    assert detect_language("???") == "en"
    assert detect_language("mama kumbura spray") == "en"
    assert detect_language("මිනේරිය Minneriya field rain") == "si"


def test_glossary_has_ten_editable_terms():
    entries = load_glossary()
    assert len(entries) >= 10
    by_english = {entry.english: entry.sinhala for entry in entries}
    assert by_english["paddy"] == "වී"
    assert by_english["NDVI"].startswith("NDVI")
    assert by_english["leaf blast"] == "පත්‍ර අංගමාරය"


def test_protected_tokens_keep_numbers_dates_field_ids_and_citations():
    tokens = protected_tokens(ENGLISH_ANSWER)
    assert "20 mm" in tokens
    assert "SL-PADDY-MINNERIYA" in tokens
    assert "2 October 2026" in tokens
    assert "15.2%" in tokens
    assert "[cg-06]" in tokens
    assert missing_tokens(ENGLISH_ANSWER, f"වැස්ස {ENGLISH_ANSWER}") == []
    assert "20 mm" in missing_tokens(ENGLISH_ANSWER, ENGLISH_ANSWER.replace("20 mm", "25 mm"))
    assert "SL-PADDY-MINNERIYA" in missing_tokens(ENGLISH_ANSWER, ENGLISH_ANSWER.replace("SL-PADDY-MINNERIYA", "the field"))
    assert "[cg-06]" in missing_tokens(ENGLISH_ANSWER, ENGLISH_ANSWER.replace("[cg-06]", ""))
    assert missing_tokens("NDVI changed by 46 mm on 2026-10-02.", "NDVI 46 mm 2026-10-02") == []
    assert missing_tokens("20 mm fell, then 20 mm more.", "20 mm fell") == ["20 mm"]
    assert missing_tokens("NDVI changed -15.2%.", "NDVI changed 15.2%.") == ["-15.2%"]
    assert "20 mm" in missing_tokens("Rain was 20 mm.", "වර්ෂාව මි.මී. ෨෦ ක් විය.")


def test_the_model_translator_sends_the_glossary_with_the_text():
    model = ScriptedChatModel(replies=[AIMessage(content="Should I spray?")])
    translated = asyncio.run(ModelTranslator(model).to_english(SINHALA_SPRAY, load_glossary()))
    assert translated == "Should I spray?"
    sent = model.received[0][0].content
    assert "paddy = වී" in sent
    assert SINHALA_SPRAY in sent
    assert "Do not answer the question." in sent


def test_sinhala_is_translated_before_intake_and_the_answer_comes_back(client, vector_store):
    translator = FakeTranslator(ENGLISH_DECISION, sinhala=lambda text: f"පිළිතුර: {text}")
    models = _service(vector_store, translator)
    reply = chat(client, SINHALA_SPRAY)

    assert reply["language"] == "si"
    assert reply["status"] == "answered"
    assert reply["answer"].startswith("පිළිතුර:")
    assert "20 mm" in reply["answer"] and "SL-PADDY-MINNERIYA" in reply["answer"]
    assert translator.seen[1] == ("si", ENGLISH_ANSWER, translator.seen[1][2])
    sent = json.dumps(models["orchestrator"].received, default=str)
    assert "fungicide" in sent
    assert "මිනේරිය" not in sent
    assert translator.seen[0][0] == "en"
    assert any(entry.english == "field" for entry in translator.seen[0][2])


def test_english_skips_translation(client, vector_store):
    translator = FakeTranslator(ENGLISH_DECISION, fail_english=True, fail_sinhala=True)
    _service(vector_store, translator)
    reply = chat(client, ENGLISH_DECISION)

    assert reply["language"] == "en"
    assert reply["answer"] == ENGLISH_ANSWER
    assert translator.seen == []


def test_a_changed_number_falls_back_to_english(client, vector_store):
    translator = FakeTranslator(ENGLISH_DECISION, sinhala=lambda text: text.replace("20 mm", "25 mm"))
    _service(vector_store, translator)
    reply = chat(client, SINHALA_SPRAY)

    assert reply["language"] == "si"
    assert "20 mm" in reply["answer"]
    assert "25 mm" not in reply["answer"]
    assert VERIFY_NOTE in reply["answer"]


def test_a_dropped_field_id_falls_back_to_english(client, vector_store):
    translator = FakeTranslator(ENGLISH_DECISION, sinhala=lambda text: text.replace("SL-PADDY-MINNERIYA", "කුඹුර"))
    _service(vector_store, translator)
    reply = chat(client, SINHALA_SPRAY)

    assert "SL-PADDY-MINNERIYA" in reply["answer"]
    assert VERIFY_NOTE in reply["answer"]


def test_a_dropped_citation_falls_back_to_english(client, vector_store):
    translator = FakeTranslator(ENGLISH_DECISION, sinhala=lambda text: text.replace("[cg-06]", ""))
    _service(vector_store, translator)
    reply = chat(client, SINHALA_SPRAY)

    assert "[cg-06]" in reply["answer"]
    assert VERIFY_NOTE in reply["answer"]


def test_a_failed_input_translation_does_not_call_the_agents(client, vector_store):
    translator = FakeTranslator("", fail_english=True)
    models = _service(vector_store, translator)
    reply = chat(client, SINHALA_SPRAY)

    assert reply["language"] == "si"
    assert reply["answer"] == INPUT_FAILURE
    assert reply["tools_called"] == []
    assert models["orchestrator"].calls == 0
    assert "මිනේරිය" not in reply["answer"]


def test_an_empty_translation_does_not_call_the_agents(client, vector_store):
    translator = FakeTranslator("   ")
    models = _service(vector_store, translator)
    reply = chat(client, SINHALA_SPRAY)

    assert reply["answer"] == INPUT_FAILURE
    assert models["orchestrator"].calls == 0


def test_a_failed_output_translation_keeps_the_english_answer(client, vector_store):
    translator = FakeTranslator(ENGLISH_DECISION, fail_sinhala=True)
    _service(vector_store, translator)
    reply = chat(client, SINHALA_SPRAY)

    assert reply["language"] == "si"
    assert ENGLISH_ANSWER in reply["answer"]
    assert VERIFY_NOTE in reply["answer"]


def test_a_sinhala_clarification_is_translated_and_skips_specialists(client, vector_store):
    translator = FakeTranslator("Should I spray?", sinhala=FIELD_QUESTION)
    models = _service(vector_store, translator)
    reply = chat(client, "ඉසින්නද?")

    assert reply["language"] == "si"
    assert reply["status"] == "needs_clarification"
    assert reply["answer"] == FIELD_QUESTION
    assert reply["clarifying_question"] == FIELD_QUESTION
    assert reply["tools_called"] == []
    assert models["orchestrator"].calls == 0
    assert translator.seen[0][0] == "en"
    assert translator.seen[1][0] == "si"


def test_each_message_keeps_its_own_language(client, vector_store):
    translator = FakeTranslator(ENGLISH_DECISION, sinhala=lambda text: f"පිළිතුර: {text}")
    answer = AIMessage(content=ENGLISH_ANSWER)
    _service(vector_store, translator, answers=[answer, answer])
    english = chat(client, ENGLISH_DECISION)
    sinhala = chat(client, SINHALA_SPRAY, thread_id=english["thread_id"])

    assert english["language"] == "en"
    assert english["answer"] == ENGLISH_ANSWER
    assert sinhala["language"] == "si"
    assert sinhala["answer"].startswith("පිළිතුර:")
    assert [direction for direction, _, _ in translator.seen] == ["en", "si"]


def test_case7_golden_items_stay_out_of_the_smoke_gate():
    golden = Path(__file__).parents[1] / "evals" / "golden.jsonl"
    items = [json.loads(line) for line in golden.read_text(encoding="utf-8").splitlines() if line.strip()]
    case7 = [item for item in items if "case7" in item["tags"]]
    assert len(case7) >= 8
    assert all("smoke" not in item["tags"] for item in case7)
    ids = {item["id"] for item in case7}
    assert {"si-top-dressing", "si-mixed-rain", "si-uncertain-english", "si-leaf-blast"} <= ids
