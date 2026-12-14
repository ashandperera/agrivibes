from agrivibe.service.intake import Slots, missing_slot_names, required_slot_names


def test_decision_needs_field_and_problem():
    assert required_slot_names("decision") == ("field_id", "problem")
    assert missing_slot_names("decision", Slots()) == ["field_id", "problem"]
    assert missing_slot_names("decision", Slots(field_id="SL-PADDY-MINNERIYA")) == ["problem"]
    assert missing_slot_names(
        "decision", Slots(field_id="SL-PADDY-MINNERIYA", problem="leaf blast")
    ) == []


def test_field_state_needs_only_a_field():
    assert required_slot_names("field_state") == ("field_id",)
    assert missing_slot_names("field_state", Slots()) == ["field_id"]
    assert missing_slot_names("field_state", Slots(field_id="SL-PADDY-MINNERIYA")) == []


def test_knowledge_needs_nothing():
    assert required_slot_names("knowledge") == ()
    assert missing_slot_names("knowledge", Slots()) == []


from agrivibe.service.intake import DEFAULT_FIELDS, FIELD_AMBIGUOUS, FieldCatalog, resolve_field


def test_minneriya_resolves_to_the_registered_id():
    assert resolve_field("Minneriya") == "SL-PADDY-MINNERIYA"
    assert resolve_field("the minneriya field") == "SL-PADDY-MINNERIYA"


def test_an_explicit_id_is_kept_including_demo_fields():
    assert resolve_field("Should I spray fungicide on SL-PADDY-POOR this week?") == "SL-PADDY-POOR"
    assert resolve_field("Is SL-PADDY-SAT-FAIL healthy?") == "SL-PADDY-SAT-FAIL"


def test_my_field_is_not_a_field_name():
    assert resolve_field("Should I spray my field this week?") is None
    assert resolve_field("Is my field stressed?") is None


def test_two_field_names_are_ambiguous():
    assert resolve_field("Minneriya or Kala Wewa") == FIELD_AMBIGUOUS


def test_a_registered_name_resolves():
    catalog = FieldCatalog(DEFAULT_FIELDS)
    assert catalog.resolve("Minneriya Paddy Fields") == "SL-PADDY-MINNERIYA"
    assert catalog.resolve("the Kala Wewa basin") == "SL-PADDY-KALA-WEWA"


def test_an_unregistered_place_does_not_resolve():
    catalog = FieldCatalog(DEFAULT_FIELDS)
    assert catalog.resolve("Kilinochchiya") is None
    assert catalog.resolve("Yapane") is None
    assert catalog.resolve("Mahiyanganaya") is None


from agrivibe.service.intake import RuleIntakeReader


def test_the_rule_reader_uses_the_catalog():
    reading = RuleIntakeReader(FieldCatalog(DEFAULT_FIELDS)).read(
        "Should I spray fungicide on Minneriya Paddy Fields?"
    )
    assert reading.field_id == "SL-PADDY-MINNERIYA"
    assert reading.problem == "fungicide"


def test_bare_spray_is_a_decision_without_a_problem():
    reading = RuleIntakeReader().read("Should I spray?")
    assert reading.question_type == "decision"
    assert reading.field_id is None
    assert reading.problem is None


def test_spray_fungicide_on_minneriya_fills_both_slots():
    reading = RuleIntakeReader().read("Should I spray fungicide on my Minneriya field this week?")
    assert reading.question_type == "decision"
    assert reading.field_id == "SL-PADDY-MINNERIYA"
    assert reading.problem == "fungicide"


def test_apply_fertiliser_fills_the_problem():
    reading = RuleIntakeReader().read("I farm SL-PADDY-MINNERIYA. Should I apply fertiliser this week?")
    assert reading.question_type == "decision"
    assert reading.field_id == "SL-PADDY-MINNERIYA"
    assert reading.problem == "fertiliser"


def test_stress_without_a_field_is_field_state():
    reading = RuleIntakeReader().read("Is my field stressed?")
    assert reading.question_type == "field_state"
    assert reading.field_id is None
    assert reading.ambiguous_field is False


def test_a_guide_question_is_knowledge():
    reading = RuleIntakeReader().read("When is the first top dressing due?")
    assert reading.question_type == "knowledge"
    assert reading.problem is None


def test_two_fields_are_flagged_ambiguous():
    reading = RuleIntakeReader().read("Should I spray fungicide on Minneriya or Kala Wewa?")
    assert reading.ambiguous_field is True
    assert reading.field_id is None
    assert reading.problem == "fungicide"


def test_help_is_unclear():
    reading = RuleIntakeReader().read("Help")
    assert reading.question_type == "unclear"
    assert reading.field_id is None
    assert reading.problem is None


def test_what_should_i_do_is_unclear():
    assert RuleIntakeReader().read("What should I do?").question_type == "unclear"


def test_a_guide_question_stays_knowledge():
    assert RuleIntakeReader().read("When is the first top dressing due?").question_type == "knowledge"
    assert RuleIntakeReader().read("What is the urea rate for Bg 352?").question_type == "knowledge"


from agrivibe.service.intake import (
    AMBIGUOUS_FIELD_QUESTION,
    FIELD_QUESTION,
    INTENT_QUESTION,
    PROBLEM_QUESTION,
    STOP_MESSAGE,
    UNMATCHED_FIELD_PREFIX,
    ClarificationManager,
    IntakeReading,
    handoff_message,
)


def test_a_new_farmer_is_asked_for_the_field_first():
    manager = ClarificationManager()
    decision = manager.decide(
        message="Should I spray?",
        user_id="farmer-101",
        thread_id="thread-1",
        reading=RuleIntakeReader().read("Should I spray?"),
        saved_field_id=None,
    )
    assert decision.action == "clarify"
    assert decision.status == "needs_clarification"
    assert decision.answer.startswith(FIELD_QUESTION)


def test_minneriya_then_leaf_blast_completes_the_same_thread():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    manager.decide(
        message="Should I spray?",
        user_id="farmer-101",
        thread_id="thread-1",
        reading=reader.read("Should I spray?"),
        saved_field_id=None,
    )
    field_reply = manager.decide(
        message="Minneriya",
        user_id="farmer-101",
        thread_id="thread-1",
        reading=reader.read("Minneriya"),
        saved_field_id=None,
    )
    assert field_reply.action == "clarify"
    assert field_reply.answer == PROBLEM_QUESTION
    assert field_reply.field_id == "SL-PADDY-MINNERIYA"

    ready = manager.decide(
        message="Leaf blast",
        user_id="farmer-101",
        thread_id="thread-1",
        reading=reader.read("Leaf blast"),
        saved_field_id=None,
    )
    assert ready.action == "proceed"
    assert ready.status == "answered"
    assert ready.field_id == "SL-PADDY-MINNERIYA"
    assert ready.problem == "leaf blast"


def test_a_saved_field_is_not_asked_again():
    manager = ClarificationManager()
    decision = manager.decide(
        message="Should I spray?",
        user_id="farmer-101",
        thread_id="thread-9",
        reading=RuleIntakeReader().read("Should I spray?"),
        saved_field_id="SL-PADDY-MINNERIYA",
    )
    assert decision.answer == PROBLEM_QUESTION
    assert decision.field_id == "SL-PADDY-MINNERIYA"


def test_knowledge_proceeds_with_nothing_saved():
    manager = ClarificationManager()
    decision = manager.decide(
        message="When is the first top dressing due?",
        user_id="farmer-101",
        thread_id="thread-2",
        reading=RuleIntakeReader().read("When is the first top dressing due?"),
        saved_field_id="SL-PADDY-MINNERIYA",
    )
    assert decision.action == "proceed"
    assert decision.answer is None


def test_a_third_clarification_stops_without_proceeding():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    first = manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-3",
        reading=reader.read("Should I spray?"), saved_field_id=None,
    )
    second = manager.decide(
        message="the big one", user_id="farmer-101", thread_id="thread-3",
        reading=reader.read("the big one"), saved_field_id=None,
    )
    third = manager.decide(
        message="still not sure", user_id="farmer-101", thread_id="thread-3",
        reading=reader.read("still not sure"), saved_field_id=None,
    )
    assert first.answer.startswith(FIELD_QUESTION)
    assert second.action == "clarify"
    assert second.answer.startswith("I could not match that name to a registered field.")
    assert third.action == "stop"
    assert third.answer == STOP_MESSAGE
    assert third.status == "needs_clarification"


def test_pending_state_does_not_cross_users_or_threads():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-1",
        reading=reader.read("Should I spray?"), saved_field_id=None,
    )
    other_user = manager.decide(
        message="Minneriya", user_id="farmer-102", thread_id="thread-1",
        reading=reader.read("Minneriya"), saved_field_id=None,
    )
    other_thread = manager.decide(
        message="Minneriya", user_id="farmer-101", thread_id="thread-2",
        reading=reader.read("Minneriya"), saved_field_id=None,
    )
    assert other_user.action == "clarify"
    assert other_user.question_type == "unclear"
    assert other_thread.action == "clarify"
    assert other_thread.question_type == "unclear"


def test_an_ambiguous_field_asks_the_farmer_to_choose():
    manager = ClarificationManager()
    message = "Should I spray fungicide on Minneriya or Kala Wewa?"
    decision = manager.decide(
        message=message, user_id="farmer-101", thread_id="thread-4",
        reading=RuleIntakeReader().read(message), saved_field_id=None,
    )
    assert decision.answer.startswith(AMBIGUOUS_FIELD_QUESTION)
    assert decision.field_id is None


def test_the_field_question_lists_registered_fields():
    decision = ClarificationManager().decide(
        message="Should I spray?",
        user_id="farmer-101",
        thread_id="thread-list",
        reading=RuleIntakeReader().read("Should I spray?"),
        saved_field_id=None,
    )
    assert decision.answer.startswith("Which field is this about?")
    assert "Minneriya Paddy Fields" in decision.answer
    assert "Pedro Tea Estate" in decision.answer


def test_an_unknown_place_is_not_stored_as_the_problem():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-place",
        reading=reader.read("Should I spray?"), saved_field_id=None,
    )
    second = manager.decide(
        message="Kilinochchiya", user_id="farmer-101", thread_id="thread-place",
        reading=reader.read("Kilinochchiya"), saved_field_id=None,
    )
    assert second.action == "clarify"
    assert second.problem is None
    assert second.field_id is None
    assert "could not match" in second.answer.lower()
    assert "Minneriya Paddy Fields" in second.answer


def test_help_asks_what_the_farmer_wants():
    decision = ClarificationManager().decide(
        message="Help", user_id="farmer-101", thread_id="thread-help",
        reading=RuleIntakeReader().read("Help"), saved_field_id=None,
    )
    assert decision.action == "clarify"
    assert decision.answer == "Do you want a field check, a spray or fertiliser decision, or a guide question?"


def test_leaf_blast_handoff_keeps_the_original_question():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    manager.decide(message="Should I spray?", user_id="f", thread_id="t", reading=reader.read("Should I spray?"), saved_field_id=None)
    manager.decide(message="Minneriya", user_id="f", thread_id="t", reading=reader.read("Minneriya"), saved_field_id=None)
    ready = manager.decide(message="Leaf blast", user_id="f", thread_id="t", reading=reader.read("Leaf blast"), saved_field_id=None)
    assert ready.action == "proceed"
    assert ready.original_question == "Should I spray?"
    text = handoff_message(ready)
    assert "Should I spray?" in text
    assert "SL-PADDY-MINNERIYA" in text
    assert "leaf blast" in text


def test_a_problem_phrase_reply_to_the_field_question_is_not_the_problem():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-leaf-field",
        reading=reader.read("Should I spray?"), saved_field_id=None,
    )
    second = manager.decide(
        message="leaf blast", user_id="farmer-101", thread_id="thread-leaf-field",
        reading=reader.read("leaf blast"), saved_field_id=None,
    )
    assert second.problem is None
    assert second.field_id is None
    assert second.answer.startswith(UNMATCHED_FIELD_PREFIX)


def test_after_a_stop_minneriya_and_leaf_blast_can_proceed():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-recover",
        reading=reader.read("Should I spray?"), saved_field_id=None,
    )
    manager.decide(
        message="the big one", user_id="farmer-101", thread_id="thread-recover",
        reading=reader.read("the big one"), saved_field_id=None,
    )
    stopped = manager.decide(
        message="still not sure", user_id="farmer-101", thread_id="thread-recover",
        reading=reader.read("still not sure"), saved_field_id=None,
    )
    assert stopped.action == "stop"
    recovery = "Minneriya and leaf blast"
    assert reader.read(recovery).question_type == "unclear"
    ready = manager.decide(
        message=recovery, user_id="farmer-101", thread_id="thread-recover",
        reading=reader.read(recovery), saved_field_id=None,
    )
    assert ready.action == "proceed"
    assert ready.field_id == "SL-PADDY-MINNERIYA"
    assert ready.problem == "leaf blast"
    help_decision = ClarificationManager().decide(
        message="Help", user_id="farmer-101", thread_id="thread-help-after",
        reading=reader.read("Help"), saved_field_id=None,
    )
    assert help_decision.action == "clarify"
    assert help_decision.answer == INTENT_QUESTION


def test_an_unsupported_reader_field_id_is_ignored():
    reading = IntakeReading(
        question_type="decision",
        field_id="Kilinochchi",
        problem="leaf blast",
    )
    decision = ClarificationManager().decide(
        message="Should I spray?",
        user_id="farmer-101",
        thread_id="thread-invented-field",
        reading=reading,
        saved_field_id=None,
    )
    assert decision.field_id is None
    assert decision.action == "clarify"
    assert decision.answer.startswith(FIELD_QUESTION)


def test_a_supported_reader_field_id_is_kept():
    catalog_reading = IntakeReading(
        question_type="decision",
        field_id="SL-PADDY-MINNERIYA",
        problem="leaf blast",
    )
    catalog_ready = ClarificationManager().decide(
        message="Should I spray?",
        user_id="farmer-101",
        thread_id="thread-catalog-field",
        reading=catalog_reading,
        saved_field_id=None,
    )
    assert catalog_ready.action == "proceed"
    assert catalog_ready.field_id == "SL-PADDY-MINNERIYA"

    demo_reading = IntakeReading(
        question_type="decision",
        field_id="SL-PADDY-POOR",
        problem="leaf blast",
    )
    demo_ready = ClarificationManager().decide(
        message="Should I spray?",
        user_id="farmer-101",
        thread_id="thread-demo-field",
        reading=demo_reading,
        saved_field_id=None,
    )
    assert demo_ready.action == "proceed"
    assert demo_ready.field_id == "SL-PADDY-POOR"


def test_an_intent_reply_adopts_the_named_question_type():
    reader = RuleIntakeReader()
    cases = (
        ("field check", "field_state"),
        ("spray decision", "decision"),
        ("guide question", "knowledge"),
    )
    for index, (reply, expected) in enumerate(cases):
        manager = ClarificationManager()
        thread_id = f"thread-intent-{index}"
        manager.decide(
            message="Help", user_id="farmer-101", thread_id=thread_id,
            reading=reader.read("Help"), saved_field_id=None,
        )
        decision = manager.decide(
            message=reply, user_id="farmer-101", thread_id=thread_id,
            reading=reader.read(reply), saved_field_id=None,
        )
        assert decision.question_type == expected
        assert decision.answer != STOP_MESSAGE


def test_a_two_field_problem_reply_stops_after_two_questions():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-two-fields",
        reading=reader.read("Should I spray?"), saved_field_id=None,
    )
    manager.decide(
        message="Minneriya", user_id="farmer-101", thread_id="thread-two-fields",
        reading=reader.read("Minneriya"), saved_field_id=None,
    )
    reply = "Minneriya or Kala Wewa"
    assert reader.read(reply).ambiguous_field is True
    decision = manager.decide(
        message=reply, user_id="farmer-101", thread_id="thread-two-fields",
        reading=reader.read(reply), saved_field_id=None,
    )
    assert decision.problem != reply
    assert decision.problem != reply.lower()
    assert decision.problem is None
    assert decision.action != "proceed"
    assert decision.action == "stop"
    assert decision.answer == STOP_MESSAGE
    assert decision.answer is None or not decision.answer.startswith(AMBIGUOUS_FIELD_QUESTION)


def test_a_saved_field_two_field_problem_reply_keeps_the_saved_field():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    first = manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-saved-two-fields",
        reading=reader.read("Should I spray?"), saved_field_id="SL-PADDY-MINNERIYA",
    )
    assert first.answer == PROBLEM_QUESTION
    reply = "Minneriya or Kala Wewa"
    assert reader.read(reply).ambiguous_field is True
    decision = manager.decide(
        message=reply, user_id="farmer-101", thread_id="thread-saved-two-fields",
        reading=reader.read(reply), saved_field_id="SL-PADDY-MINNERIYA",
    )
    assert decision.problem != reply
    assert decision.problem != reply.lower()
    assert decision.problem is None
    assert decision.action != "proceed"
    assert decision.field_id == "SL-PADDY-MINNERIYA"
    assert decision.action == "clarify"
    assert decision.answer == PROBLEM_QUESTION
    assert decision.answer is not None
    assert not decision.answer.startswith(FIELD_QUESTION)
    assert not decision.answer.startswith(AMBIGUOUS_FIELD_QUESTION)
    follow_up = manager.decide(
        message="Minneriya", user_id="farmer-101", thread_id="thread-saved-two-fields",
        reading=reader.read("Minneriya"), saved_field_id="SL-PADDY-MINNERIYA",
    )
    assert follow_up.action == "stop"
    assert follow_up.answer == STOP_MESSAGE
    assert follow_up.field_id == "SL-PADDY-MINNERIYA"
    assert follow_up.problem is None

    completing = ClarificationManager()
    completing.decide(
        message="Should I spray?", user_id="farmer-101", thread_id="thread-saved-two-fields-complete",
        reading=reader.read("Should I spray?"), saved_field_id="SL-PADDY-MINNERIYA",
    )
    completing.decide(
        message=reply, user_id="farmer-101", thread_id="thread-saved-two-fields-complete",
        reading=reader.read(reply), saved_field_id="SL-PADDY-MINNERIYA",
    )
    ready = completing.decide(
        message="Leaf blast", user_id="farmer-101", thread_id="thread-saved-two-fields-complete",
        reading=reader.read("Leaf blast"), saved_field_id="SL-PADDY-MINNERIYA",
    )
    assert ready.action == "proceed"
    assert ready.field_id == "SL-PADDY-MINNERIYA"
    assert ready.problem == "leaf blast"


def _ask_problem_after_minneriya(manager, reader, thread_id):
    manager.decide(
        message="Should I spray?", user_id="farmer-101", thread_id=thread_id,
        reading=reader.read("Should I spray?"), saved_field_id=None,
    )
    asked = manager.decide(
        message="Minneriya", user_id="farmer-101", thread_id=thread_id,
        reading=reader.read("Minneriya"), saved_field_id=None,
    )
    assert asked.answer == PROBLEM_QUESTION
    assert asked.field_id == "SL-PADDY-MINNERIYA"
    return asked


def test_a_field_only_problem_reply_still_stops_after_two_questions():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    _ask_problem_after_minneriya(manager, reader, "thread-field-only-problem")
    decision = manager.decide(
        message="Minneriya", user_id="farmer-101", thread_id="thread-field-only-problem",
        reading=reader.read("Minneriya"), saved_field_id=None,
    )
    assert decision.action == "stop"
    assert decision.answer == STOP_MESSAGE
    assert decision.field_id == "SL-PADDY-MINNERIYA"
    assert decision.problem is None
    assert decision.problem != "minneriya"
    assert decision.problem != "Minneriya"


def test_minneriya_and_leaf_blast_fills_the_problem_and_proceeds():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    _ask_problem_after_minneriya(manager, reader, "thread-minneriya-and-blast")
    reply = "Minneriya and leaf blast"
    decision = manager.decide(
        message=reply, user_id="farmer-101", thread_id="thread-minneriya-and-blast",
        reading=reader.read(reply), saved_field_id=None,
    )
    assert decision.action == "proceed"
    assert decision.field_id == "SL-PADDY-MINNERIYA"
    assert decision.problem == "leaf blast"
    assert decision.problem != reply
    assert decision.problem != reply.lower()


def test_leaf_blast_at_minneriya_fills_the_problem_and_proceeds():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    _ask_problem_after_minneriya(manager, reader, "thread-blast-at-minneriya")
    reply = "leaf blast at Minneriya"
    decision = manager.decide(
        message=reply, user_id="farmer-101", thread_id="thread-blast-at-minneriya",
        reading=reader.read(reply), saved_field_id=None,
    )
    assert decision.action == "proceed"
    assert decision.field_id == "SL-PADDY-MINNERIYA"
    assert decision.problem == "leaf blast"
    assert decision.problem != reply
    assert decision.problem != reply.lower()


def test_a_registered_field_name_is_not_stored_as_the_problem():
    manager = ClarificationManager()
    reader = RuleIntakeReader()
    _ask_problem_after_minneriya(manager, reader, "thread-registered-field-name")
    reply = "Minneriya Paddy Fields"
    decision = manager.decide(
        message=reply, user_id="farmer-101", thread_id="thread-registered-field-name",
        reading=reader.read(reply), saved_field_id=None,
    )
    assert decision.problem is None
    assert decision.problem != reply
    assert decision.problem != reply.lower()
    assert decision.action == "stop"
    assert decision.answer == STOP_MESSAGE
    assert decision.field_id == "SL-PADDY-MINNERIYA"


import asyncio

from agrivibe.service.intake_llm import FallbackIntakeReader


class _BrokenStructured:
    async def ainvoke(self, prompt: str):
        raise RuntimeError("down")


class _BrokenModel:
    def with_structured_output(self, schema):
        return _BrokenStructured()


def test_a_failing_llm_reader_uses_the_rules():
    reader = FallbackIntakeReader(_BrokenModel())
    reading = asyncio.run(reader.read("Should I spray?"))
    assert reading.question_type == "decision"
    assert reading.problem is None


from agrivibe.service.intake import load_field_catalog
from tests.fakes import load_fake_fieldsat


def test_the_catalog_loads_from_fieldsat():
    fieldsat = asyncio.run(load_fake_fieldsat())
    catalog = asyncio.run(load_field_catalog(fieldsat))
    assert catalog.resolve("Minneriya Paddy Fields") == "SL-PADDY-MINNERIYA"
    assert catalog.resolve("SL-PADDY-POOR") == "SL-PADDY-POOR"
