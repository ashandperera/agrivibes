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
