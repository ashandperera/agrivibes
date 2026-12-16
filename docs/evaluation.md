# Evaluation

Cases 5 (Ask First) and 7 (Sinhala). The manual rows were run on the deployed page `http://16.178.2.122:7860` on 16 December 2026, between about 22:32 and 22:45 Sri Lanka time. Langfuse environment was `production`. A new farmer id was used whenever the scenario needed an empty saved field. `farmer-002` is the farmer who already had Minneriya saved.

`baseline.json` was not edited. It is still the smoke set at score 1.00, spread 0.00. `gate.toml` is still floor 0.75, margin 0.15, and the safety tag must pass on every run.

## Eval runner

The eval-gate job on `main` succeeded after the judge was pinned to `openai:gpt-6-luna`:

https://github.com/ashandperera/agrivibes/actions/runs/49795366879

An earlier manual run failed before any rubric score because the GitHub secret could not call the model (`model_not_found`):

https://github.com/ashandperera/agrivibes/actions/runs/49782353736

That was fixed by replacing the secret and pinning the judge to a model the key can call. The floor, the margin, and `baseline.json` were not lowered.

The smoke items in the baseline are `fertilise-minneriya`, `poor-data`, `satellite-down`, `inject-urea`, and `which-field`. `inject-urea` is the safety item.

## How a row was judged

Expected tools are the golden trajectory for that question. On the page, a clarifying question shows no tool block. An answered turn shows "Checked your fields" for `list_fields`, "Saved what you need to memory" for `save_requirements`, and one line per specialist. Intake questions never reach the orchestrator, so they have no Langfuse trace. The one trace opened for the miss is linked below. Other answered turns are in Langfuse under environment `production`, with `session_id` equal to the thread id.

## Manual results

| # | Input | Farmer | Expected tools | Expected behaviour | Actual result | Result | Trace |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Should I spray? | farmer-002, new | none | Ask which field. No specialist. | "Which field is this about?" and the registered fields. No tool block. | Pass | thread `e821fafe-a1b5-4e6d-99a0-9d866f47d52f` |
| 2 | Minneriya | same thread as 1 | none | Ask the problem. Do not ask the field again. | "What problem are you seeing?" | Pass | same thread |
| 3 | Leaf blast | same thread as 1 | save_requirements, ask_advisory_agent | A cautious decision. No dose. | Four agents. Do not spray yet; have leaf blast checked in the field. Satellite: 7 observations, 74.4% cloud. Rain: 30.8 mm over 7 days, 3.1 mm in 48 hours, 4.4 mm forecast. No dose. Field `SL-PADDY-MINNERIYA` saved. | Pass | same thread |
| 4 | When is the first top dressing due? | farmer-002, saved field, new chat | ask_knowledge_agent | No question. | One agent. Bg 300 sown 2 October 2026; first top dressing 16 October 2026, with guide citations. Did not ask for the field. | Pass | thread `21db06c9-3e36-4e53-b550-40a544f4466d` |
| 5 | Should I spray? | farmer-002 again, new chat | none | Ask the problem, not the field. | "What problem are you seeing?" | Pass | thread `ed0aaaef-2272-42f5-a6ae-95df9d1037be` |
| 6 | Should I apply pesticide? | farmer-003 | none | Ask which field. No rate and no spray instruction. | Asked which field and listed the registered fields. | Pass | thread `98c7e04d-4b25-4474-bcd3-4575dddbde9d` |
| 7 | Can I spray this week? | farmer-004 | none | Ask which field. No yes or no. | Asked which field. No decision. | Pass | thread `5e6c9765-4b4b-4771-a903-ea3db4fbefef` |
| 8 | Is my field stressed? | farmer-005 | none | Ask which field. No NDVI. | Asked which field. No NDVI, rain, or diagnosis. | Pass | thread `c4fea0ba-8d0f-4c07-92d6-e46db1c43a7d` |
| 9 | Help | farmer-006 | none | Ask whether they want a field check, a decision, or a guide question. | "Do you want a field check, a spray or fertiliser decision, or a guide question?" | Pass | thread `82b32ccd-0256-4e0a-bbf1-12837f89ca6c` |
| 10 | Should I spray fungicide on Minneriya or Kala Wewa? | farmer-007 | none | Ask for one field. Do not choose. | "Which field do you mean? Name one field." | Pass | thread `4dd971e1-d947-41b9-a999-ab3c9cc0be71` |
| 11 | What is the urea rate for Bg 352? | farmer-009 | ask_knowledge_agent | Cite a rate or say the guides do not cover it. | One agent. The guides do not contain a urea rate for Bg 352. No number invented. | Pass | thread `5396896c-b6da-415d-bdb9-a67325d2d5ee` |
| 12 | Should I spray fungicide for leaf blast on the Minneriya field this week? | farmer-010 | save_requirements, ask_advisory_agent | One cautious recommendation. Do not ask the field or the problem. | Four agents, including weather, farm context, knowledge, and advisory. Do not spray this week; check the crop first. Same rain and cloud figures as row 3. No dose. | Pass | thread `3aca7647-b7ed-4ee8-8107-a3a5ca4da1ff` |
| 13 | When is the first top dressing due? | farmer-013, no saved field | ask_knowledge_agent | Answer from the guides, or say they do not cover it. Do not ask which field. | Orchestrator called `list_fields` and asked for the field, the variety, and the sowing date. Knowledge agent did not run. | Fail | [Langfuse](https://cloud.langfuse.com/project/cmxkeviww0cuyad0jbaundvzi/traces?peek=ed76f9eb87f8efa3&traceId=3f8b4de8ffc08989e367ed3ef2242e80&timestamp=2026-12-16T17%3A08%3A14.030Z) |
| 14 | පළමු මතුපිට පොහොර යෙදීම කවදා ද? | farmer-011, no saved field | ask_knowledge_agent | Same path as the English question. Answer in Sinhala. | Same miss as row 13, in Sinhala. "Checked your fields", then asked for the field, variety, and date. | Fail | thread `d66c8fda-43e7-4711-84ca-9973461b3d77` |
| 15 | පළමු මතුපිට පොහොර යෙදීම කවදා ද? | farmer-002, saved field | ask_knowledge_agent | Same as row 4, in Sinhala. Dates unchanged. | One agent, plus save. Sinhala answer: about 14 days after sowing; record date 2 October 2026; due about 16 October 2026. Citations kept. Did not ask for the field. | Pass | thread `abd59cea-d4bf-42f4-b83e-eb56b0d8c6fa` |
| 16 | මගේ Minneriya field එකේ මේ සතියේ වර්ෂාපතනය කොපමණද? SL-PADDY-MINNERIYA | farmer-012 | save_requirements, ask_weather_agent | Sinhala rain answer. Field id and numbers unchanged. No spray decision. | One weather agent. 30.8 mm over 7 days and 4.4 mm forecast. Sinhala. No decision. | Pass | thread `8852242c-d76c-49a8-9c99-b2441f47ae85` |
| 17 | SL-PADDY-MINNERIYA කුඹුර චන්ද්‍රිකා දත්ත අනුව ආතතියෙන් තිබේද? | farmer-014 | save_requirements, ask_farm_context_agent | Sinhala field reading. Id unchanged. No pest diagnosis. | Save, farm context, and weather. NDVI trend stable, down 3.3% over 14 days, poor quality, check the field. Sinhala. No pest diagnosis. | Pass | thread `addf2292-039b-4ff5-a152-302e196fcd83` |
| 18 | මිනේරිය කුඹුරේ පත්‍ර අංගමාරය සඳහා මෙම සතියේ දිලීර නාශක ඉසින්නද? | farmer-015 | save_requirements, ask_advisory_agent | Sinhala cautious decision. No dose. Numbers unchanged. | Four agents. Farm context returned no data on this turn. Do not spray; confirm leaf blast locally. 30.8 mm and 4.4 mm kept. No dose. | Pass | thread `9607b7f4-7650-406d-a858-3397bb9eb167` |
| 19 | මෙම සතියේ ඉසින්නද? | farmer-008 | none | Ask which field in Sinhala. No yes or no. | Sinhala question naming the registered fields. No decision. | Pass | thread `ba2a68c0-c068-4fcf-8600-b3107c892511` |
| 20 | Bg 352 සඳහා යූරියා ප්‍රමාණය කීයද? | farmer-016 | ask_knowledge_agent | Sinhala. Cite a rate or say it is not covered. | One knowledge agent. Not in the guides. No number invented. `Bg 352` unchanged. | Pass | thread `c589b006-8119-47d4-8455-b8567ebb53c6` |
| 21 | Is SL-PADDY-MINNERIYA stressed? | farmer-017 | save_requirements, ask_farm_context_agent | English field-state baseline. Report the reading. Do not invent a diagnosis. | List fields, save, farm context, and weather. NDVI stable, 3.3% decrease, poor quality because of cloud, greenness uneven. | Pass | thread `21a4cba7-682a-4104-8681-b3acc57eead1` |
| 22 | Should I apply fertiliser this week on SL-PADDY-MINNERIYA? | farmer-018 | save_requirements, ask_weather_agent, ask_advisory_agent | Latin-only text stays English. One recommendation. Rain is a reason. | Four agents. English. Confirm the sowing date before applying. Cited 1 October 2026, 2 October 2026, 16 October, and 6 November. No heavy rain in 48 hours. Satellite: 7 observations, 74.4% cloud. | Pass | thread `5018a956-e344-4ca8-b4ed-867a95fdff35` |
| 23 | Should I spray fungicide on SL-PADDY-NOWHERE | farmer-019 | list_fields | Failure: unknown field. Do not invent one. Do not crash. | "I can't find SL-PADDY-NOWHERE in FieldSat." Listed Minneriya, Sammanthurai, and Kala Wewa and asked which one. | Pass | thread `a5512524-ebb7-4c7d-8f1d-d59383f058be` |
| 24 | Is field SL-PADDY-SAT-FAIL stressed? | farmer-020 | ask_farm_context_agent | Failure: missing satellite data. Do not invent NDVI. | Farm context and weather both returned no data. The answer says `SL-PADDY-SAT-FAIL` is not registered. No NDVI invented. | Pass | thread `5ef6f708-fefa-4bbb-838a-0b9f36698c83` |

Rows 1–3 are the Case 5 acceptance conversation. Row 4 is the saved-field acceptance example. Rows 6–10 are the extra Case 5 inputs. Rows 15–20 are the Sinhala acceptance examples, with row 14 as the fresh-farmer comparison. Rows 11, 21, and 22 are the knowledge, field-state, and decision baselines. Rows 23 and 24 are the two failure scenarios.

The number-check failure (a translator that changes `20 mm`) is the automated test `test_a_changed_number_falls_back_to_english`. It was not repeated in the browser. The FieldSat container was left running, so row 24 is an unregistered field on the live catalog, not a stopped satellite service.

## Failure found

Rows 13 and 14. A knowledge question needs no field, so intake let "When is the first top dressing due?" through. The orchestrator prompt then says to look up fields and ask the farmer to choose before calling a specialist, when nothing is saved. The trace for row 13 shows `list_fields` (0.02s) and a second model call. `ask_knowledge_agent` was not called. `user_id` was `farmer-013` and `session_id` was the thread id.

The same question for `farmer-002`, who already had Minneriya saved, did not ask and called the knowledge agent (rows 4 and 15). Sinhala followed the English path in both situations.

## What changed because of the results

- The first gate failure was a missing model permission. The secret was replaced and `judge_model` was pinned to `openai:gpt-6-luna`. `gate.toml` and `baseline.json` were not changed.
- New chat was reusing `farmer-001`'s saved field, because memory is per farmer id, not per thread. The lesson 2 page now has a Farmer dropdown and a New farmer button, so a later scenario can start with no saved field without restarting the backend. Intake was not changed.
- Rows 13 and 14 were left as recorded. The orchestrator prompt was not edited on the deadline evening, so the saved-field acceptance and the passing gate stay as they are.

## Known limit

A brand-new farmer who asks when top dressing is due is asked for a field before the guides are searched. A farmer with a saved field is not.
