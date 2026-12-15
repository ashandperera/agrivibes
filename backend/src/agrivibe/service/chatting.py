from uuid import uuid4

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, BaseMessage

from agrivibe.agents.orchestrator.memory import FarmerContext
from agrivibe.core.guardrails import start_recording
from agrivibe.core.tracing import Observability, run_config
from agrivibe.language.layer import LanguageLayer
from agrivibe.models.chat import ChatResponse
from agrivibe.service.answering import current_turn
from agrivibe.service.intake import ClarificationManager, RuleIntakeReader, handoff_message, saved_field_id


def tools_called(messages: list[BaseMessage]) -> list[str]:
    """Lists the tools the orchestrator called, in order.

    Args:
        messages: The orchestrator's messages for one turn.

    Returns:
        The tool names. A specialist's own tool calls are not here: they stay inside
        the specialist's run.
    """
    return [call["name"] for message in messages if isinstance(message, AIMessage) for call in message.tool_calls]


class ChatService:
    """Runs the farmer's messages through the orchestrator."""

    def __init__(
        self,
        orchestrator,
        tracer: BaseCallbackHandler | None = None,
        observability: Observability | None = None,
        tags: list[str] | None = None,
        manager: ClarificationManager | None = None,
        reader=None,
        store=None,
        language_layer: LanguageLayer | None = None,
    ):
        """Initializes the service.

        Args:
            orchestrator: The agent built by `build_orchestrator`.
            tracer: A callback handler to trace with, or None. Tests pass a recording one.
            observability: Langfuse, one trace per turn with a known id (Lesson 3). Takes precedence over `tracer`.
            tags: Tags for every trace, for example ["guardrails:on"].
            manager: Pending-slot manager. A new in-memory manager is used when omitted.
            reader: Intake reader with a `read` method. Sync or async. The rule reader is used when omitted.
            store: The LangGraph store that holds each farmer's saved field, or None.
            language_layer: Detects Sinhala, translates around intake, and checks numbers and field IDs.
                English messages skip translation. A layer without a translator is used when omitted.
        """
        self.orchestrator = orchestrator
        self.tracer = tracer
        self.observability = observability
        self.tags = tags or []
        self.manager = manager or ClarificationManager()
        self.reader = reader or RuleIntakeReader()
        self.store = store
        self.language_layer = language_layer or LanguageLayer()

    async def chat(self, message: str, user_id: str, thread_id: str | None = None) -> ChatResponse:
        """Sends one message to the orchestrator and returns its reply.

        Args:
            message: What the farmer wrote.
            user_id: Who wrote it. Keys the farmer's long-term memory.
            thread_id: The conversation to continue. A new one is started when empty.

        Returns:
            The reply, the tools the orchestrator called for it, and the saved requirements
            and findings. A missing required slot returns `needs_clarification` without
            calling the orchestrator.
        """
        conversation_started = False
        if thread_id:
            snapshot = self.orchestrator.get_state({"configurable": {"thread_id": thread_id}})
            conversation_started = bool((snapshot.values or {}).get("messages"))
        thread_id = thread_id or str(uuid4())
        trace_id, tracer = None, self.tracer
        if self.observability is not None:
            trace_id, tracer = self.observability.new_trace()
        language, working, blocked = await self.language_layer.prepare(message)
        if blocked:
            return ChatResponse(
                message=message,
                user_id=user_id,
                thread_id=thread_id,
                status="answered",
                answer=blocked,
                tools_called=[],
                requirements=None,
                findings={},
                trace_id=trace_id,
                language=language,
            )
        reading = self.reader.read(working)
        if hasattr(reading, "__await__"):
            reading = await reading
        decision = self.manager.decide(
            message=working,
            user_id=user_id,
            thread_id=thread_id,
            reading=reading,
            saved_field_id=saved_field_id(self.store, user_id),
            conversation_started=conversation_started,
        )
        if decision.action != "proceed":
            shown = await self.language_layer.render(language, decision.answer or "")
            return ChatResponse(
                message=message,
                user_id=user_id,
                thread_id=thread_id,
                status=decision.status,
                clarifying_question=shown if decision.action == "clarify" else None,
                answer=shown,
                tools_called=[],
                requirements=None,
                findings={},
                trace_id=trace_id,
                language=language,
            )
        events = start_recording()  # guardrails and tool errors append here during the run
        orchestrator_message = handoff_message(decision) if decision.field_id or decision.problem else working
        result = await self.orchestrator.ainvoke(
            # The empty findings clear the last question's evidence (see merge_findings).
            {"messages": [{"role": "user", "content": orchestrator_message}], "findings": {}},
            run_config("chat", thread_id, tracer, user_id, self.tags),
            context=FarmerContext(user_id=user_id),
        )
        if self.observability is not None and trace_id is not None:
            self.observability.record_events(trace_id, events)
        english_answer = result["messages"][-1].text
        return ChatResponse(
            message=message,
            user_id=user_id,
            thread_id=thread_id,
            status="answered",
            answer=await self.language_layer.render(language, english_answer),
            tools_called=tools_called(current_turn(result["messages"])),
            requirements=result.get("requirements"),
            findings=result.get("findings") or {},
            trace_id=trace_id,
            guardrails=sorted({name for name, _ in events}),
            language=language,
        )
