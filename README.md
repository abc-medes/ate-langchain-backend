# ATE — AI Health Companion Backend

> A LangGraph-orchestrated FastAPI service that turns everyday conversation into a
> living, organ-level model of a user's health.

ATE is the AI backend behind a mobile health companion. Instead of asking users to
log numbers, it listens to natural-language messages ("I slept 4 hours and had three
coffees"), classifies intent, and updates a per-organ **Body Simulator** that decays
and recovers over time. On top of that state it generates personalized insights,
tracking questions, and product recommendations — streamed back to the client in real
time.

---

## ✨ Highlights

- **Body Simulator** — Maintains a per-organ health state (Brain, Heart, Liver, …) with
  baseline values and time-based recovery rates, evolving from each user event.
- **Intent-aware pipeline** — A lightweight classifier routes every message
  (`HABIT_UPDATE`, `LIVE_EVENT`, `SYMPTOM_REPORT`, `EMOTIONAL_STATE`, …) to the right
  downstream chain, keeping the expensive models off the hot path.
- **LangGraph conversation graph** — Streaming chat replies composed through a compiled
  `StateGraph`, with per-session history caching.
- **Long-term memory** — Durable health facts are extracted from conversation and
  persisted to Supabase, then fed back as context.
- **Real-time delivery** — A Redis-backed event queue and WebSocket channel push body
  state and insight updates to the app as they are produced.
- **RAG vector store** — Supabase pgvector–backed retrieval for grounded, normalized
  food/product data.

## 🏗️ Architecture

```
                 ┌──────────────────────────────────────────────┐
   Mobile App ──▶│  FastAPI  (REST + WebSocket)                  │
                 │   ├─ /api/generate/chat-reply   (stream)      │
                 │   ├─ /api/initialize/body-simulator           │
                 │   ├─ /api/create/tracking-questions           │
                 │   ├─ /api/vector/{store,query}                │
                 │   └─ /ws/body-state            (push)         │
                 └───────────────┬──────────────────────────────┘
                                 │
                       ┌─────────▼──────────┐
                       │   LLMService       │  orchestration layer
                       │  (LangChain chains │
                       │   + LangGraph)     │
                       └─────────┬──────────┘
            ┌────────────────────┼─────────────────────┐
            ▼                    ▼                     ▼
   Body Simulator       Insights / Symptom      Product Recommender
   (organ state)        analysis & memory         (RAG over vectors)
            │                    │                     │
            ▼                    ▼                     ▼
        Supabase  ◀───────  persistence  ───────▶  Redis (events + snapshots)
```

### Layout

```
src/ai_backend/
├── main.py              # App factory, logging config, router wiring
├── config.py            # Env-driven settings + startup validation
├── routers/             # HTTP & WebSocket endpoints
├── services/            # Domain logic (LLM, body simulator, insights, auth, …)
├── graphs/              # LangGraph conversation graph & nodes
├── prompts/             # Versioned prompt templates per capability
├── redis/               # Event queue + state snapshots
├── models/              # Pydantic request/response & domain models
└── utils/               # Health scoring & chat helpers
```

## 🛠️ Tech Stack

| Area            | Choice                                            |
| --------------- | ------------------------------------------------- |
| API             | FastAPI · Uvicorn                                 |
| LLM Orchestration | LangChain · LangGraph · LangSmith (tracing)     |
| Models          | OpenAI                                            |
| Persistence     | Supabase (Postgres + pgvector)                    |
| Realtime / Cache| Redis                                             |
| Validation      | Pydantic v2                                       |
| Deploy          | Docker · Railway                                  |

## 🚀 Getting Started

### Prerequisites

- Python 3.12+
- A Redis instance (or use the bundled `docker-compose`)
- OpenAI and Supabase credentials

### Environment

Create a `.env` file in the project root:

```dotenv
OPENAI_API_KEY=sk-...
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_PRIVATE_KEY=...
REDIS_URL=redis://localhost:6379        # production-style single URL
# or, for local discrete settings:
REDIS_HOST=localhost
REDIS_PORT=6379
LANGSMITH_API_KEY=...                    # optional, enables tracing
LOG_LEVEL=INFO                           # DEBUG for verbose traces
```

`config.validate()` runs on startup and logs a clear warning if any required
variable is missing.

### Run with Docker (recommended)

```bash
docker-compose up --build      # starts the API on :8080 alongside Redis
```

### Run locally

```bash
pip install -r requirements.txt
export PYTHONPATH=$PWD/src
python -c "from ai_backend.main import start; start()"
```

The service is then available at `http://localhost:8080` — visit `/` for a health check.

## 📡 Selected Endpoints

| Method | Path                              | Purpose                                  |
| ------ | --------------------------------- | ---------------------------------------- |
| `POST` | `/api/generate/chat-reply`        | Streamed, context-aware chat response    |
| `POST` | `/api/initialize/body-simulator`  | Seed a user's initial organ-level state  |
| `POST` | `/api/memory/process`             | Extract & persist long-term health facts |
| `POST` | `/api/create/tracking-questions`  | Generate personalized tracking questions |
| `POST` | `/api/vector/query`               | RAG retrieval over the vector store      |
| `WS`   | `/ws/body-state`                  | Realtime body-state & insight push       |

```bash
curl -X POST http://localhost:8080/api/vector/query/ \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Kimchi"}'
```

## 🧪 Testing & Quality

Core domain logic (health scoring, body-simulator recovery rates, config
validation) is covered by a fast, dependency-light test suite. The tested
modules are pure, so the suite runs without any LLM, Supabase, or Redis access.

```bash
pip install -r requirements-dev.txt
ruff check src tests     # lint
pytest                   # unit tests
```

CI (GitHub Actions) runs lint + tests on every push and pull request — see
[`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## 🗺️ Roadmap

- Portion-aware nutrition estimation (function-calling + per-serving weights)
- Deeper personalization from dietary preferences & history
- AI meal / recipe generation grounded in the vector store
- Automatic data enrichment from external nutrition APIs

---

<sub>Built with LangChain, LangGraph, FastAPI, Supabase, and Redis.</sub>
