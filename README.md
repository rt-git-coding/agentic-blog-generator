# Blog Generator: A Technical Writing Agent with LangGraph and FastAPI

Writing a good technical article takes more than one prompt. You have to decide whether the topic needs fresh information, collect sources, plan an outline, write each section and put it all together.

This project turns those steps into an agent workflow. You type a topic into a web page, and a [LangGraph](https://langchain-ai.github.io/langgraph/) graph routes, researches, plans and writes a Markdown article while the browser shows each step as it happens.

---

## What it does

1. **Understands the request.** A router decides whether the topic is evergreen or needs web research.
2. **Researches** with Tavily through the Model Context Protocol (MCP), when needed, running the searches concurrently and building a deduplicated list of sources.
3. **Plans** the article: title, audience, tone and a set of sections, each with a goal, bullet points and a target word count.
4. **Writes the sections in parallel**, one worker per section.
5. **Assembles** the sections in order into one Markdown document.
6. **Delivers** the result with a live preview, a copy button and a `.md` download.

## Tech stack

| Layer | Technology |
|---|---|
| Workflow | LangGraph |
| Language model | OpenAI `gpt-4o`, through LangChain |
| Web search | Tavily's remote MCP server, through the MCP Python SDK |
| Structured output | Pydantic |
| Backend | FastAPI and Uvicorn |
| Live updates | Server-Sent Events (SSE) |
| Persistence | PostgreSQL, through LangGraph's `PostgresSaver` |
| Frontend | HTML, CSS and plain JavaScript, with `marked` and `DOMPurify` |
| Packaging | `uv`, Python 3.14 or later |

---

## Architecture

### System overview

```mermaid
flowchart LR
    UI[Browser UI] -- "POST /api/run" --> API[FastAPI routes]
    API --> STREAM[WorkflowStreamer]
    STREAM --> GRAPH[LangGraph workflow]
    GRAPH --> LLM[OpenAI gpt-4o]
    GRAPH --> MCP[MCP client]
    MCP -- "Streamable HTTP" --> SEARCH[Tavily MCP server]
    GRAPH --> DB[(PostgreSQL checkpoints)]
    STREAM --> FILES[outputs/run_id/blog.md]
    STREAM -- "SSE events" --> UI
```

### Agent workflow

```mermaid
flowchart TD
    START((Start)) --> router
    router -- needs research --> research
    router -- evergreen --> orchestrator
    research --> orchestrator
    orchestrator -- one Send per section --> worker1[worker]
    orchestrator --> worker2[worker]
    orchestrator --> workerN[worker]
    worker1 --> reducer
    worker2 --> reducer
    workerN --> reducer
    reducer --> END((End))
```

This is an **orchestrator-worker** pattern. The number of sections isn't known in advance, so the orchestrator creates the plan and `fanout()` starts one worker for each section using LangGraph's `Send` API. The reducer then combines their results.

---

## Folder structure

```text
MediumBlogGenerator/
├── app.py                        # FastAPI entry point (uvicorn app:app)
├── pyproject.toml                # Project metadata and dependencies
├── requirements.txt              # Dependency list for pip
├── uv.lock                       # Locked dependency versions
├── .python-version               # Python version used by uv
├── .env                          # Secrets (create it yourself, never commit it)
└── src/
    ├── bloggenerator/
    │   ├── __init__.py
    │   ├── config.py             # Builds the database URL
    │   ├── llm.py                # Shared language model
    │   ├── prompts.py            # Placeholder for prompts (no prompts yet)
    │   ├── schemas.py            # Pydantic models
    │   ├── state.py              # Shared graph state
    │   ├── api/
    │   │   ├── auth.py           # Login check
    │   │   ├── routes.py         # HTTP endpoints
    │   │   ├── schemas.py        # Request model
    │   │   ├── serialization.py  # SSE and stream helpers
    │   │   ├── settings.py       # Paths and logging
    │   │   ├── storage.py        # Saves finished articles
    │   │   └── streaming.py      # Runs the graph and emits events
    │   ├── checkpointer/
    │   │   └── checkpointer.py   # PostgreSQL checkpointer
    │   ├── graph/
    │   │   └── builder.py        # Builds and compiles the graph
    │   ├── nodes/
    │   │   ├── router.py         # Decides whether to research
    │   │   ├── researcher.py     # Collects evidence
    │   │   ├── orchestrator.py   # Plans the article
    │   │   ├── worker.py         # Writes one section
    │   │   └── reducer.py        # Merges sections
    │   └── services/
    │       ├── search.py         # Tavily search over MCP
    │       └── images.py         # Gemini image generation
    ├── static/
    │   ├── css/style.css         # Styling
    │   └── js/app.js             # Frontend logic
    ├── templates/
    │   └── index.html            # Web page
    ├── images/                   # Served at /images (created at startup)
    └── outputs/                  # Saved articles (created at startup)
```

---

## Modules explained

### Core

**`app.py`** creates the FastAPI application, mounts the `/static` and `/images` folders and registers the routes.

**`llm.py`** loads `.env` and creates one `gpt-4o` model (temperature 0.7, up to 2,000 output tokens) that every node shares.

**`config.py`** reads `DATABASE_URL` and adds `sslmode=require` if the URL doesn't set an SSL mode.

**`state.py`** defines `State`, the data passed between nodes:

| Field | Set by | Meaning |
|---|---|---|
| `topic` | API | What the user asked for |
| `mode`, `needs_research`, `queries` | router | Routing decision and search queries |
| `evidence` | research | Sources found |
| `plan` | orchestrator | Article outline |
| `sections` | workers | `(task_id, markdown)` pairs |
| `merged_md`, `final` | reducer | Assembled article |
| `md_with_placeholders` | image step (disabled) | Article with image markers |

`sections` is annotated with `operator.add`, so results from parallel workers are appended to one list instead of overwriting each other.

**`schemas.py`** holds the Pydantic models: `Task`, `Plan`, `EvidenceItem`, `EvidencePack`, `RouterDecision`, `ImageSpec` and `GlobalImagePlan`. The model is asked to answer in these shapes, so nodes receive typed objects rather than free text.

### Graph

**`graph/builder.py`** connects the nodes, builds the reducer as a subgraph and compiles the workflow with the PostgreSQL checkpointer.

### Nodes

**`nodes/router.py`** classifies the topic into one of three modes:

| Mode | Research | Used for |
|---|---|---|
| `closed_book` | No | Concepts and fundamentals |
| `hybrid` | Yes | Evergreen topics that benefit from current examples |
| `open_book` | Yes | News, "latest" topics, rankings and pricing |

`route_next()` then sends the run to `research` or straight to `orchestrator`. This file defines the `RouterDecision` model it uses.

**`nodes/researcher.py`** runs all the queries concurrently with `asyncio.gather` (up to 6 results per query), keeping results in query order. It then asks the model to turn the raw results into `EvidenceItem` objects and removes duplicate URLs. The node itself is synchronous and starts an event loop with `asyncio.run`.

**`nodes/orchestrator.py`** asks for a `Plan` of 5 to 9 sections. Each has a goal, 3 to 6 bullets, a target of 120 to 550 words and flags for research, citations and code. In `open_book` mode the plan becomes a news roundup.

**`nodes/worker.py`** has two parts. `fanout()` creates one job per section, and `worker_node()` writes that section. The prompt tells the writer to cite only URLs from the collected evidence when citations are required.

**`nodes/reducer.py`** sorts the sections by task ID, adds the blog title and returns the finished Markdown. The file also contains `decide_images` and `generate_and_place_images`, which are **not currently connected** to the graph.

### Services

**`services/search.py`** is an MCP client for Tavily's remote server (`https://mcp.tavily.com/mcp/`):

- `_call_tavily_mcp()` connects over Streamable HTTP and calls the `tavily_search` tool with `search_depth` set to `advanced`. `TAVILY_API_KEY` is sent in the `Authorization` header, so it isn't part of the URL.
- `_tavily_search()` is the async function the researcher uses. It normalizes each result into a title, URL, snippet, date and source. Date and source are empty when the response doesn't include them.

Each query opens its own connection, with a 60-second timeout setting. No local MCP server or Node.js is needed.

**`services/images.py`** generates an image with Gemini (`gemini-2.5-flash-image`). It is only used by the disabled image steps.

### Checkpointer

**`checkpointer/checkpointer.py`** opens a PostgreSQL connection, creates a `PostgresSaver` and calls `setup()` to prepare its tables. Each run's ID is used as the LangGraph `thread_id`, so its state is saved under that ID.

### API

**`api/routes.py`** defines the endpoints:

| Method | Path | Purpose |
|---|---|---|
| GET | `/` | Web page |
| POST | `/api/run` | Start a run and stream its progress |
| GET | `/api/runs/{run_id}/download` | Download the finished article |
| GET | `/api/health` | Check that the server is up |

**`api/auth.py`** protects the app with HTTP Basic authentication. Every request needs the username and password from `APP_USERNAME` and `APP_PASSWORD`, except `/api/health`. The app won't start if either is missing.

**`api/streaming.py`** contains `WorkflowStreamer`. It runs the graph with `stream_mode="updates"` and `subgraphs=True`, then converts each node update into a browser event.

**`api/serialization.py`** converts Pydantic objects to JSON and formats SSE messages.

**`api/storage.py`** saves each article to `src/outputs/<run_id>/blog.md`.

**`api/schemas.py`** validates the request: the topic must be 3 to 1,000 characters.

**`api/settings.py`** defines the template, static, image and output paths, and sets up logging.

### Frontend

**`templates/index.html`**, **`static/js/app.js`** and **`static/css/style.css`** make up a single-page interface with a topic box, an activity timeline, the article plan, a Markdown preview, and copy and download buttons. `app.js` reads the event stream with `fetch`, and sanitizes the rendered Markdown with `DOMPurify`.

---

## How live updates work

`POST /api/run` keeps the response open and sends events as the graph progresses:

| Event | Meaning |
|---|---|
| `run_started` | The run has an ID |
| `stage`, `substage` | A step started or finished |
| `routing` | Mode and search queries |
| `research_complete` | Number of sources and a sample of them |
| `plan` | The article outline |
| `section_complete` | One section is written |
| `final` | Full Markdown and download link |
| `done` | The run finished |
| `error` | The run failed, with a message |

---

## Getting started

### Prerequisites

- Python 3.14 or later
- [`uv`](https://docs.astral.sh/uv/)
- A PostgreSQL database
- OpenAI and Tavily API keys

### Setup

1. Install the dependencies:

   ```powershell
   uv sync
   ```

2. Create a `.env` file in the project root:

   ```text
   OPENAI_API_KEY=your-openai-key
   TAVILY_API_KEY=your-tavily-key
   DATABASE_URL=postgresql://user:password@host:5432/database
   APP_USERNAME=choose-a-username
   APP_PASSWORD=choose-a-long-random-password
   ```

3. Start the server:

   ```powershell
   uv run uvicorn app:app --reload
   ```

4. Open <http://127.0.0.1:8000> and sign in with your username and password.

Use `uv run` so that the project's own environment is used. A `uvicorn` installed elsewhere, such as in Anaconda, may fail with `ModuleNotFoundError`.

---

## Current limitations

- **No images.** The image steps are disabled, although the interface still lists "Generate visuals". Enabling them requires `GOOGLE_API_KEY`, reconnecting the nodes in `builder.py` and checking that generated filenames and save paths are safe.
- **Single database connection.** If the database drops the connection, runs may fail until the server restarts. A connection pool would be more resilient.
- **Database required at startup.** The app connects to PostgreSQL when it is imported.
- **Research is all or nothing.** If one search fails, the whole run fails. There is also no limit on how many searches run at once, so rate limits are possible.
- **No history screen.** Run state is saved, but the app has no way to list or resume earlier runs.
- **Local file storage.** Articles are saved on the server's disk.
- **Basic authentication only.** There is one shared login, with no rate limiting or sign-out. Use it only over HTTPS when deployed.
- **No automated tests.**

## Ideas for next steps

- Re-enable image generation.
- Use `psycopg-pool` for database connections.
- Reuse one MCP session for all searches, with retries and a concurrency limit.
- Add run history using the saved checkpoints.
- Move the node prompts into `prompts.py`.
- Add tests that use a fake language model.
