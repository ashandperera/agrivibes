from langchain_core.messages import AIMessage

from tests.test_chat import chat, use_orchestrator

FIELD_QUESTION = "Which field is this about?"
PROBLEM_QUESTION = "What problem are you seeing?"


def test_should_i_spray_asks_for_the_field_and_skips_the_orchestrator(client, vector_store):
    _, models = use_orchestrator(vector_store, orchestrator=[AIMessage(content="unused")])

    body = chat(client, "Should I spray?", user_id="farmer-new")

    assert body["status"] == "needs_clarification"
    assert body["answer"].startswith(FIELD_QUESTION)
    assert body["clarifying_question"].startswith(FIELD_QUESTION)
    assert body["tools_called"] == []
    assert body["thread_id"]
    assert models["orchestrator"].calls == 0


def test_the_acceptance_sequence_ends_in_the_decision_flow(client, vector_store):
    _, models = use_orchestrator(
        vector_store,
        orchestrator=[AIMessage(content="Wait. Check the crop for leaf blast before you spray.")],
    )

    first = chat(client, "Should I spray?", user_id="farmer-new")
    second = chat(client, "Minneriya", user_id="farmer-new", thread_id=first["thread_id"])
    third = chat(client, "Leaf blast", user_id="farmer-new", thread_id=first["thread_id"])

    assert first["answer"].startswith(FIELD_QUESTION) and first["tools_called"] == []
    assert second["answer"] == PROBLEM_QUESTION and second["tools_called"] == []
    assert second["thread_id"] == first["thread_id"]
    assert third["status"] == "answered"
    assert third["message"] == "Leaf blast"
    assert third["answer"] == "Wait. Check the crop for leaf blast before you spray."
    assert models["orchestrator"].calls == 1

    sent = models["orchestrator"].received[-1]
    text = "\n".join(message.text for message in sent if getattr(message, "text", None))
    assert "Should I spray?" in text
    assert "SL-PADDY-MINNERIYA" in text
    assert "leaf blast" in text
    assert first["answer"].startswith(FIELD_QUESTION)
    assert "Minneriya Paddy Fields" in first["answer"]


def test_a_saved_field_skips_the_field_question(client, vector_store):
    from langgraph.store.memory import InMemoryStore

    from agrivibe.dependencies import get_chat_service
    from agrivibe.main import app
    from agrivibe.service.chatting import ChatService
    from agrivibe.service.intake import ClarificationManager, RuleIntakeReader

    store = InMemoryStore()
    store.put(("farmers", "farmer-known"), "farm", {"field_id": "SL-PADDY-MINNERIYA", "crop": "paddy"})
    _, models = use_orchestrator(
        vector_store,
        orchestrator=[AIMessage(content="The documents do not give a date.")],
    )
    service = app.dependency_overrides[get_chat_service]()
    app.dependency_overrides[get_chat_service] = lambda: ChatService(
        service.orchestrator,
        manager=ClarificationManager(),
        reader=RuleIntakeReader(),
        store=store,
    )

    knowledge = chat(client, "When is the first top dressing due?", user_id="farmer-known")
    decision = chat(client, "Should I spray?", user_id="farmer-known")

    assert knowledge["status"] == "answered"
    assert knowledge["answer"] == "The documents do not give a date."
    assert decision["status"] == "needs_clarification"
    assert decision["answer"] == PROBLEM_QUESTION
    assert "field" not in decision["answer"].lower()
    assert models["orchestrator"].calls == 1


def test_an_unknown_place_does_not_become_the_problem(client, vector_store):
    _, models = use_orchestrator(vector_store, orchestrator=[AIMessage(content="unused")])
    first = chat(client, "Should I spray?", user_id="farmer-place")
    second = chat(client, "Kilinochchiya", user_id="farmer-place", thread_id=first["thread_id"])
    assert second["status"] == "needs_clarification"
    assert "could not match" in second["answer"].lower()
    assert second["tools_called"] == []
    assert models["orchestrator"].calls == 0


def test_help_asks_before_any_agent(client, vector_store):
    _, models = use_orchestrator(vector_store, orchestrator=[AIMessage(content="unused")])
    body = chat(client, "Help", user_id="farmer-help")
    assert body["status"] == "needs_clarification"
    assert body["answer"] == "Do you want a field check, a spray or fertiliser decision, or a guide question?"
    assert body["tools_called"] == []
    assert models["orchestrator"].calls == 0
