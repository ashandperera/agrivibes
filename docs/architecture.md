# Architecture

Case 5 and Case 7 sit in front of the existing orchestrator. They do not add a service. On the deployed server only the frontend port is published. The backend and FieldSat stay on the Compose network.

```mermaid
flowchart TD
  farmer[Farmer]
  frontend["Gradio frontend :7860 public"]
  backend["Backend :8000 private"]
  language["Language layer"]
  intake["Intake"]
  orchestrator["Orchestrator"]
  weather["Weather agent"]
  farm["Farm context agent"]
  knowledge["Knowledge agent"]
  advisory["Advisory agent"]
  fieldsat["FieldSat :8001 private"]
  copernicus["Copernicus live satellite"]
  pinecone["Pinecone guides"]
  langfuse["Langfuse production"]

  farmer --> frontend
  frontend -->|"HTTP /chat only"| backend
  backend --> language
  language --> intake
  intake -->|"missing field or problem"| frontend
  intake -->|"slots complete, or a knowledge question"| orchestrator
  orchestrator --> weather
  orchestrator --> farm
  orchestrator --> knowledge
  orchestrator --> advisory
  weather --> fieldsat
  farm --> fieldsat
  fieldsat --> copernicus
  knowledge --> pinecone
  backend --> langfuse
```

## One turn

1. The page sends the farmer's text, the thread id, and the selected farmer id. In lesson 2 that id starts at `farmer-001`. New farmer uses `farmer-002` and so on.
2. The language layer reads the message. Sinhala script (`U+0D80`–`U+0DFF`) is `si`. Latin-only text, including romanised Sinhala, is `en`. A Sinhala message is translated to English before intake. English skips translation. `language` is returned on every `/chat` response.
3. Intake decides the question type. A decision needs a field and a problem. A field check needs a field. A guide question needs nothing. A missing slot returns `needs_clarification`, one question, the same `thread_id`, and no tools. The orchestrator is not called. At most two questions are asked in a row.
4. A saved field lives in the in-memory store under `("farmers", user_id)`, key `farm`. Intake does not ask for the field again when that value is already there. A new chat keeps the same farmer. A new farmer id starts with no saved field. A process restart clears the store.
5. When intake proceeds, the orchestrator calls the specialists. Weather and farm context use FieldSat over MCP. Knowledge searches Pinecone. Advisory runs only for a decision, after the evidence is in. The English answer is translated back to Sinhala when the farmer wrote in Sinhala. Field ids, numbers with units, dates, and citation ids must survive that translation. If they do not, the farmer sees the English answer and a short note.

## What stays private

Compose publishes `${FRONTEND_PORT:-7860}` on the frontend only. The backend listens on port 8000 and FieldSat on port 8001 inside the Compose network. The frontend calls the backend at `http://backend:8000`. The backend calls FieldSat at `http://fieldsat:8001/mcp`. Neither port is in the security group.
