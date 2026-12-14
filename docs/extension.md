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

At startup the backend loads the intake catalog from FieldSat `list_fields` over MCP. If that lookup fails or returns no fields, intake uses the built-in catalog: Minneriya Paddy Fields, Sammanthurai Plains / Gal Oya Scheme, Mahaweli System H / Kala Wewa Basin, and Pedro Tea Estate. Chat-turn intake does not call FieldSat, and the startup lookup is not added to `tools_called`. A field resolves from a short alias (`minneriya`, `sammanthurai`, `kala wewa`, `kalawewa`, `pedro`), a registered name, or an explicit `SL-PADDY-*` / `SL-TEA-*` id. More than one match is ambiguous, and the farmer is asked to name one field. `my field` is not a field name. Intake does not invent an id.

If a reply to the field question does not match a registered field, intake says `I could not match that name to a registered field.` and asks which field again, listing the catalog names. That unmatched reply does not fill the problem slot.

An unclear message such as `Help` is asked: `Do you want a field check, a spray or fertiliser decision, or a guide question?`

When intake proceeds and a field or problem was resolved, the orchestrator receives the original question, then `Field: {id}` and `Problem: {problem}` when those slots are known. A knowledge question with no resolved slot is sent unchanged. The chat response `message` stays the farmer's latest text.

Do not ask for the field when that farmer's saved field is already in the orchestrator store.

## Pending state

Pending slots live in process memory, keyed by `(user_id, thread_id)`. A restart clears them, matching the baseline in-memory checkpointer. Database persistence is the unused stretch item. Postgres was not added.

## Two-question cap

Intake never asks more than two clarifying questions in a row. After that it returns `STOP_MESSAGE`, keeps `status` as `needs_clarification`, and does not call specialists.

## Limitation

The rule list can miss a rare wording. The LLM fallback runs only on exceptions or a missing `question_type`. A confident wrong model classification is corrected only by the knowledge-to-unclear check: if the model says `knowledge` and the message has no knowledge hint, no field, and no problem, Python treats it as `unclear`.
