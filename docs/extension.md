# Case 5: Ask First

## Problem

Vague farmer questions were reaching the specialists. A message such as "Should I spray?" does not name a field or a crop problem, so weather, farm context, knowledge, and advisory agents were being asked to decide without the details a decision needs.

## Design

`POST /chat` now runs intake before `orchestrator.ainvoke()`.

- When the app is built in `build_chat_service`, intake uses a structured LLM reader (`FallbackIntakeReader`). If that call fails, or the model omits `question_type`, the deterministic rule reader is used.
- Tests and `evals/harness.py` keep `RuleIntakeReader`. The smoke evals stay offline for classification and do not spend a second model call before the orchestrator.
- A Python `ClarificationManager` sits in front of the orchestrator. It merges the reading with the farmer's saved field and any pending slots for that `(user_id, thread_id)`.
- If a required slot is missing, `/chat` returns `status: "needs_clarification"`, one short question, the same `thread_id`, and `tools_called: []`. Specialists do not run.
- A complete request uses the existing orchestrator unchanged.

## Slot rules

- A decision question needs a field and a problem.
- A knowledge question needs nothing.
- A field-state question needs a field. This is a design decision: satellite and weather checks are about one registered field, so intake asks for it before those specialists run.

`spray` alone is not the problem slot. `fungicide`, `fertiliser`, and named diseases such as leaf blast do fill it.

Field names resolve only through the alias table and explicit `SL-PADDY-*` / `SL-TEA-*` IDs. Intake does not call FieldSat. More than one match is ambiguous, and the farmer is asked to name one field.

Do not ask for the field when that farmer's saved field is already in the orchestrator store.

## Pending state

Pending slots live in process memory, keyed by `(user_id, thread_id)`. A restart clears them, matching the baseline in-memory checkpointer. Database persistence is the unused stretch item. Postgres was not added.

## Two-question cap

Intake never asks more than two clarifying questions in a row. After that it returns `STOP_MESSAGE`, keeps `status` as `needs_clarification`, and does not call specialists.

## Limitation

The rule list can miss a rare wording. The LLM fallback runs only on exceptions or a missing `question_type`, so a confident wrong classification is not retried.
