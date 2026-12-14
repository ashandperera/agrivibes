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
