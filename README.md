# Reflex-based RAG App with Docling

Document intelligence RAG application built with Reflex, Docling, LangGraph,
Google Gemini, Celery + Redis, and Chroma.

## Features

- **Multi-format parsing**: PDF, DOCX, PPTX, HTML via Docling (OCR, tables, images)
- **Background processing**: Docling parsing/chunking runs in Celery workers on a dedicated `rag_tasks` queue
- **Non-blocking indexing**: Gemini embeddings are computed off the Reflex event loop with rate limiting and retries
- **Per-document control**: upload, process, stop, retry, delete, clear-all
- **Streaming chat**: cited answers with source badges, stop button, and clear history
- **Document analysis**: summary, hierarchy, tables, and images rendered as structured safe data (no raw HTML injection)
- **Session isolation**: per-session vector store, agent, uploads, structures, and TTL cleanup
- **Structured logging**: JSON logs via structlog to console and rotating `logs/app.log`

## Setup

```bash
uv sync
cp .env.example .env
# Set GOOGLE_API_KEY in .env
bash start.sh
```

- Frontend: http://localhost:3001
- Backend API: http://localhost:8002
- Redis: redis://localhost:6379
- Celery worker queue: `rag_tasks` (logs in `logs/celery.log`)

`start.sh` starts Redis if needed, initializes the frontend, starts the Celery
worker with model pre-warming, and launches Reflex. It does **not** purge Redis
by default; destructive cleanup is opt-in via `RAG_PURGE_TASK_META=1` /
`RAG_PURGE_QUEUE=1`.

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | — (required for LLM/embeddings) | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Chat model |
| `EMBEDDING_MODEL` | `gemini-embedding-2-preview` | Embedding model |
| `EMBEDDING_BATCH_SIZE` | `100` | Max texts per API call |
| `EMBEDDING_RPM_LIMIT` | `5` | Requests/minute pacing |
| `EMBEDDING_MAX_RETRIES` | `5` | Retries on 429 |
| `DOCLING_FORCE_FULL_PAGE_OCR` | `0` | Force full-page OCR for image-heavy/slide PDFs |
| `MAX_UPLOAD_MB` | `50` | Per-file size limit |
| `MAX_SESSION_UPLOAD_MB` | `100` | Total staged upload budget per session |
| `MAX_FILES_PER_SESSION` | `10` | Files per session |
| `SESSION_TTL_SECONDS` | `86400` | Inactive session expiry |
| `ASSET_TTL_SECONDS` | `3600` | Extracted image asset TTL |
| `ASSET_MAX_BYTES` | `26214400` | Max single extracted image size |
| `ASSET_MAX_TOTAL_BYTES` | `104857600` | In-memory asset store budget |
| `ASSET_BACKEND` | `auto` | `auto`, `redis`, or `memory` asset transport |
| `ASSET_SIGNING_SECRET` | derived from API key | HMAC secret for short-lived signed asset URLs |
| `MAX_TOTAL_UPLOAD_MB` | `512` | Process-wide staged upload budget |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker/result backend |
| `CELERY_QUEUE` | `rag_tasks` | Dedicated task queue |
| `LOG_LEVEL` | `INFO` | Log verbosity |

Asset URLs are short-lived HMAC-signed capability links (5-minute expiry).

If a slide/image-heavy PDF extracts garbled or incomplete text, set
`DOCLING_FORCE_FULL_PAGE_OCR=1` in `.env` and restart the Celery worker
(`bash start.sh`) to force full-page OCR. OCR quality still depends on the
source image resolution and RapidOCR model.

Health check: `GET /api/health` reports Redis connectivity, API-key presence, and asset backend.

### Codespaces

In Codespaces, set `RAG_APPLY_POLLING_PATCH=1` before running `start.sh` if
websocket transport fails (the patch rewrites installed Reflex source; it is
explicitly opt-in). Local development uses websocket transport by default.

## Architecture

Strict three-layer split:

1. **Core (`RAG_app/core/`)** — pure Python, no Reflex imports:
   - `config.py`: validated typed settings
   - `validation.py`: filename sanitization, size/type/signature checks
   - `session_registry.py`: thread-safe session registry with locking and TTL
   - `assets.py`: bounded TTL asset store for extracted images
   - `document_processor.py`: Docling parsing, PDF batching, truthful errors
   - `pipeline.py`: pure lifecycle/payload/state-projection helpers
   - `celery_app.py` / `celery_tasks.py`: JSON-safe parsing tasks
   - `embeddings.py`: direct google-genai batch embeddings + async wrappers
   - `vector_store.py`: deterministic doc-scoped chunk IDs, safe delete/replace
   - `indexing.py`: session-scoped vector indexing and single agent creation
   - `tools.py` / `agent.py`: async search tool and LangGraph agent
   - `structure.py`: safe structured hierarchy/tables/image metadata
   - `citations.py`: citation extraction
   - `logging_config.py`: structlog setup
2. **State (`RAG_app/state/`)** — Reflex state with only serializable data,
   delegating backend work to Core/session registry.
3. **UI (`RAG_app/components/`, `RAG_app/pages/`)** — components only; safe
   structured rendering, responsive layout, no business logic.

### Processing lifecycle

`uploaded → queued → processing (parsing/chunking) → indexing (embedding + Chroma) → completed`

Errors are surfaced with actionable messages. Embedding/indexing failures mark
the document as error rather than showing false completion.

## Testing

```bash
uv run pytest -q
uv run ruff check .
```

Tests cover configuration/validation, session isolation/TTL, vector-store ID
determinism and per-session collections, structure serialization and XSS safety,
asset store limits, citations, pipeline/task contracts, indexing/agent reuse,
and security regressions, plus state-layer polling/upload/chat/cancel transitions.

### Manual smoke test

1. Upload a PDF/DOCX/PPTX/HTML; verify validation and staging.
2. Process and watch progress reach completed only after indexing.
3. Ask a question; verify streaming, stop button, and citation badges.
4. Check Analysis tabs (hierarchy/tables/images render as components; images load from `/api/assets/{id}`).
5. Delete/clear documents; verify chunks and structures disappear.
6. Open an incognito window; verify session isolation.

## Troubleshooting

| Issue | Solution |
|---|---|
| `GOOGLE_API_KEY is not configured` | Add key to `.env`; restart app/worker |
| Embedding 429 errors | Free-tier quota/rate limit; wait or tune `EMBEDDING_RPM_LIMIT` |
| Documents stuck in Processing | Check worker: `ps aux | grep celery` and `logs/celery.log` |
| Celery result corruption | Don't manually store raw exceptions; this app returns plain failure dicts. Opt-in cleanup: `RAG_PURGE_TASK_META=1 bash start.sh` |
| Redis shared with other apps | App uses `rag_tasks` queue; never purges Redis by default |

## License

MIT License
