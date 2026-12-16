# AgriVibe

Demo: https://drive.google.com/file/d/1OQAO9Ye_-S3iQpbkwsRmK8NQcx1NHZoL/view?usp=sharing

This fork adds Case 5 (Ask First) and Case 7 (Sinhala). Intake runs before the orchestrator, and Sinhala messages are translated around the English agents. The design is in [docs/extension.md](docs/extension.md), the shape of the system is in [docs/architecture.md](docs/architecture.md), and a from-scratch server rebuild is in [docs/deployment.md](docs/deployment.md). The live manual results are in [docs/evaluation.md](docs/evaluation.md).

Cases 5 and 7 add no environment variables. `LANGFUSE_ENVIRONMENT` is a Lesson 3 setting: `development` on a laptop, `production` in `compose.yaml`. The lesson 2 page reads `AGRIVIBE_BACKEND_MODE` (`lesson2` or `fullstack`), `AGRIVIBE_TIMEOUT` (seconds, default 180), and `AGRIVIBE_LESSON2_USER_ID` (default `farmer-001`). In lesson 2 the sidebar can switch to `farmer-002` and onward. That switch is only the page. The backend still stores a saved field per farmer id, in memory.

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Docker with Compose v2
- OpenAI and Pinecone API keys
- Copernicus Data Space OAuth client credentials

## Run locally

```bash
cd fieldsat
uv sync
cp .env.example .env
uv run fieldsat --transport http --port 8001
```

```bash
cd backend
uv sync
cp .env.example .env
uv run fastapi dev
```

```bash
cd frontend
uv sync
cp .env.example .env
AGRIVIBE_BACKEND_MODE=lesson2 uv run python app.py
```

## Run with Docker Compose

```bash
cp .env.example .env
docker compose up -d --build
```

The app runs at http://localhost:7860.

## Tests

```bash
cd backend && uv run pytest
cd frontend && uv run pytest
cd fieldsat && uv run pytest
```

The smoke eval gate calls the real model. It needs `OPENAI_API_KEY`. CI runs this, then `evals.gate`, and compares the score with `backend/evals/baseline.json`:

```bash
cd backend
uv run python -m evals.run_evals --set smoke --runs 2 --no-langfuse --no-pinecone
uv run python -m evals.gate
```
