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


from agrivibe.service.intake import FIELD_AMBIGUOUS, resolve_field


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


from agrivibe.service.intake import RuleIntakeReader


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


from agrivibe.service.intake import (
    AMBIGUOUS_FIELD_QUESTION,
    FIELD_QUESTION,
    PROBLEM_QUESTION,
    STOP_MESSAGE,
    ClarificationManager,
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
    assert decision.answer == FIELD_QUESTION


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
    assert first.answer == FIELD_QUESTION
    assert second.action == "clarify"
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
    assert other_user.action == "proceed"
    assert other_user.question_type == "knowledge"
    assert other_thread.action == "proceed"


def test_an_ambiguous_field_asks_the_farmer_to_choose():
    manager = ClarificationManager()
    message = "Should I spray fungicide on Minneriya or Kala Wewa?"
    decision = manager.decide(
        message=message, user_id="farmer-101", thread_id="thread-4",
        reading=RuleIntakeReader().read(message), saved_field_id=None,
    )
    assert decision.answer == AMBIGUOUS_FIELD_QUESTION
    assert decision.field_id is None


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
