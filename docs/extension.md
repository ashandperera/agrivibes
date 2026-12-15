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

# Case 7: Sinhala language layer

## Problem

Farmers ask in Sinhala, including mixed Sinhala and English field names. The specialist agents, intake rules, and evidence checks are written for English. Sending Sinhala straight into those agents would skip the slot rules and the evidence checks.

## Design

`POST /chat` detects the language of each message before intake.

- Sinhala Unicode (U+0D80–U+0DFF) means `si`. Mixed Sinhala script and English words is still `si`.
- Empty text, Latin-only text, and romanised Sinhala are `en`. Uncertain input stays on the English path.
- `language` is returned on every `/chat` response, including clarification turns. It is the detected language of the farmer's message, even when the answer falls back to English.
- For `si`, a translator turns the message into English. Intake and the orchestrator see only that English text. The response `message` stays the farmer's original text.
- The English answer, including a Case 5 clarifying question, is translated back to Sinhala.
- English messages do not call the translator.

The production translator is one chat-model call (`ModelTranslator`), using the same `CHAT_MODEL` and OpenAI key as the agents. It is not a Google Translate call, a Python translation library, or another agent. Tests and the corruption checks inject a fake translator. `build_chat_service` and the eval harness both pass `ModelTranslator` around the existing chat model.

## Alternatives and trade-offs

- A translation API such as Google Translate would add a new vendor and a new key. The model can still change a number, so Python would still have to check the answer. The existing chat model is already configured.
- Detecting language with a model call would spend a request on every message, including English, and could be unsure. Sinhala script is a deterministic signal. Romanised Sinhala has no script, so it stays English.
- Letting the Advisory Agent answer in Sinhala directly is the unused stretch. The must-have path keeps every specialist in English so the existing evidence checks and Case 5 slot rules still apply.
- The cost of this path is two extra model calls on a Sinhala turn, and the model may paraphrase ordinary words. The prompt asks it to keep figures. The Python token check is what actually blocks a changed number or field ID.

Findings, requirements, and tool names stay in their existing English structure. Only the farmer-facing `answer` and clarifying question are translated.

## Glossary

`backend/src/agrivibe/language/glossary_si.json` lists 10 farm terms. The translator prompt includes those pairs. Edit the JSON to change a term; the agent prompts stay the same. The Sinhala wording is a draft for review, not an official Department of Agriculture list.

## Protected tokens

Before a Sinhala reply is shown, Python checks the English text against the translation. These must appear unchanged, with the same counts:

- field IDs such as `SL-PADDY-MINNERIYA`
- numbers, including decimals, percents, and a following unit such as `20 mm` or `15.2%`
- dates such as `2 October 2026` and `2026-10-02`
- citation IDs in brackets, such as `[cg-06]`

ASCII digits are required. Sinhala numerals do not count as the same token. If any protected token is missing or changed, the farmer sees the English answer plus: `The Sinhala translation could not be verified, so the English answer is shown to preserve the original figures.`

## When translation fails

If the Sinhala message cannot be translated, chat does not call intake or the orchestrator. The farmer sees: `I could not translate that message into English, so I did not ask the agents. Please ask again in English or Sinhala.` The same notice is used when the translator returns an empty string or raises. Untranslated Sinhala is not sent to the English agents.

## Limitation

Detection is per message, not per conversation. A Sinhala follow-up in an English thread is translated; an English follow-up is not. The translator can still paraphrase ordinary words. Only the protected tokens are checked mechanically. The glossary draft should be reviewed by someone who farms in Sinhala before it is treated as authoritative.
