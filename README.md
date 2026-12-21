# Reflex-based RAG App with Docling

**Category:** AI & Agents
**Tech Stack:** Reflex, Docling, LangGraph, Google Gemini, Celery, Redis, ChromaDB, Python
**Status:** Active
**Thumbnail:** assets/thumbnail.png
**License:** MIT

## Overview

A document-intelligence RAG application that parses PDFs, DOCX, PPTX, and HTML with Docling, indexes them with Gemini embeddings, and answers questions through a streaming LangGraph agent with source citations. It provides per-document processing controls, document-structure analysis, and isolated per-browser sessions. Background parsing runs in Celery workers with Redis, while the Reflex UI stays responsive.

## Screenshots

### Vellum — Document Studio & Live Processing

![Vellum dashboard and Docling processing](assets/screenshots/dashboard.png)

*Upload, process, and monitor documents in the left sidebar with real-time Docling progress, distinct status badges, and starter prompt cards.*

### Chat with citations & diagram rendering

![Vellum chat with streamed answer and diagram block](assets/screenshots/chat.png)

*Token-streamed answers with inline source citations, crisp code/diagram blocks, one-click copy, and an auto-growing multi-line composer.*

### Document Studio (Analysis)

![Vellum Document Studio analysis dashboard](assets/screenshots/analysis.png)

*Per-document KPI summary, humanized content-type breakdown, searchable heading hierarchy, structured tables, and click-to-zoom extracted images.*

## Features

- **Multi-format parsing**: PDF, DOCX, PPTX, and HTML via Docling (OCR, tables, images)
- **Background processing**: parsing/chunking runs in Celery workers on a dedicated `rag_tasks` queue
- **Non-blocking indexing**: Gemini embeddings run off the Reflex event loop with process-wide rate limiting and retries
- **Per-document control**: upload, process, stop, retry, delete, and confirm-before-clear-all
- **Streaming chat**: token-level responses, citations/source badges, stop control, and clear history
- **Document analysis**: summary, hierarchy, tables, and images rendered as safe structured data (no raw HTML injection)
- **Session isolation**: per-session vector store, agent, uploads, structures, and TTL cleanup
- **Observability**: structured JSON logs, `/api/health`, broker-failure state, and stale-task timeouts

## Prerequisites

| Requirement | Why |
|---|---|
| **uv** | Installs/runs the Python app and Celery worker |
| **Python ≥ 3.12** | Runtime (uv can manage it) |
| **Redis server + `redis-cli`** | Celery broker, result backend, and cross-process asset store |
| **Google Gemini API key** | LLM and embedding calls |
| **Node/Bun** | Reflex installs frontend tooling on first run |
| **Varlock (optional)** | Schema-validated, encrypted local environment variables |

Install examples:

```bash
# Ubuntu/Debian/WSL
curl -LsSf https://astral.sh/uv/install.sh | sh
sudo apt-get update && sudo apt-get install -y redis-server redis-tools

# macOS
brew install uv redis
# optional varlock
brew install dmno-dev/tap/varlock
# or standalone:
curl -sSfL https://varlock.dev/install.sh | sh -s
```

## Configuration

Choose **one** of the following. The app itself reads environment variables through `python-dotenv`/`os.getenv`; either method provides the same values.

### Option A — Varlock (recommended for encrypted local secrets)

This repository is set up for [Varlock](https://varlock.dev) with:

- **`.env.schema`** — committed schema declaring required/optional keys, types, and sensitivity. Non-secret defaults live here.
- **`.env.local`** — local, git-ignored secrets (encrypted locally with Varlock). Never commit this file.
- **`.env.example`** — optional plaintext bootstrap example for non-Varlock users.

You do **not** need a plain `.env` file when using Varlock.

1. Install Varlock if needed:
   ```bash
   brew install dmno-dev/tap/varlock
   # or: curl -sSfL https://varlock.dev/install.sh | sh -s
   ```

2. Create or update `.env.local` with your local values. For example:
   ```bash
   GOOGLE_API_KEY=your-real-key
   ASSET_SIGNING_SECRET=$(openssl rand -hex 32)
   # optional: HF_TOKEN=your-huggingface-token
   ```
   If values are plaintext, encrypt all `@sensitive` values in place:
   ```bash
   varlock encrypt --file .env.local
   ```
   To add a single encrypted value without putting it in shell history:
   ```bash
   printf '%s' 'your-real-key' | varlock encrypt --key GOOGLE_API_KEY >> .env.local
   ```

3. Validate the resolved configuration (sensitive values are redacted):
   ```bash
   varlock load
   varlock explain GOOGLE_API_KEY    # shows where/how the value resolves
   varlock reveal GOOGLE_API_KEY     # securely view the decrypted value
   ```

4. Install dependencies and run commands with the resolved environment injected:
   ```bash
   uv sync
   varlock run -- uv run pytest
   varlock run -- uv run ruff check .
   varlock run -- bash start.sh
   ```

   `start.sh` launches `uv`, Celery, and Reflex as child processes, so they inherit the environment injected by `varlock run`. To run individual commands:
   ```bash
   varlock run -- uv run reflex compile
   varlock run -- bash -c 'uv run reflex run'
   ```

Useful Varlock checks:
```bash
varlock audit          # compare vars used in code against .env.schema
varlock scan --staged  # scan staged files for accidental secret leaks
```

> Varlock docs: https://varlock.dev — `.env.schema` is safe to commit; `.env.local` is local-only/encrypted.

### Option B — Standard `.env`

```bash
uv sync
cp .env.example .env
# edit .env and set GOOGLE_API_KEY and ASSET_SIGNING_SECRET
bash start.sh
```

### Key environment variables

Both Varlock and `.env` expose the same names. See `.env.schema`/`.env.example` for the authoritative list.

| Variable | Default | Purpose |
|---|---|---|
| `GOOGLE_API_KEY` | — (required) | Google Gemini API key |
| `ASSET_SIGNING_SECRET` | derived from API key | HMAC secret for short-lived asset URLs (≥32 chars) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Chat model |
| `EMBEDDING_MODEL` | `gemini-embedding-2-preview` | Embedding model |
| `EMBEDDING_BATCH_SIZE` | `100` | Max texts per API call |
| `EMBEDDING_RPM_LIMIT` | `5` | Requests/minute pacing |
| `EMBEDDING_MAX_RETRIES` | `5` | Retries on 429 |
| `DOCLING_FORCE_FULL_PAGE_OCR` | `0` | Force full-page OCR for image-heavy/slide PDFs |
| `MAX_UPLOAD_MB` | `50` | Per-file size limit |
| `MAX_SESSION_UPLOAD_MB` | `100` | Staged upload budget per session |
| `MAX_TOTAL_UPLOAD_MB` | `512` | Process-wide staged upload budget |
| `MAX_FILES_PER_SESSION` | `10` | Files per session |
| `SESSION_TTL_SECONDS` | `86400` | Inactive session expiry |
| `ASSET_TTL_SECONDS` | `3600` | Extracted image asset TTL |
| `ASSET_MAX_BYTES` | `26214400` | Max single extracted image size |
| `ASSET_MAX_TOTAL_BYTES` | `104857600` | In-memory asset store budget |
| `ASSET_BACKEND` | `auto` | `auto`, `redis`, or `memory` asset transport |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker/result backend |
| `CELERY_QUEUE` | `rag_tasks` | Dedicated task queue |
| `LOG_LEVEL` | `INFO` | Log verbosity |

Asset URLs are short-lived HMAC-signed capability links (5-minute expiry).

If a slide/image-heavy PDF extracts garbled or incomplete text, set
`DOCLING_FORCE_FULL_PAGE_OCR=1` and restart the worker (`bash start.sh`), then
reprocess the document. OCR quality still depends on source image resolution
and the RapidOCR model.

Health check: `GET http://localhost:8002/api/health` reports Redis connectivity, API-key presence, and asset backend.

### GitHub Codespaces

If websocket transport fails in Codespaces, set `RAG_APPLY_POLLING_PATCH=1`
before running `start.sh`. The patch rewrites installed Reflex source and is
explicitly opt-in. Local development uses websocket transport by default.

## Run

```bash
varlock run -- bash start.sh
# or, with a plain .env:
bash start.sh
```

- Frontend: **http://localhost:3001**
- Backend API: **http://localhost:8002**
- Redis: `redis://localhost:6379`
- Celery worker: queue `rag_tasks`, logs in `logs/celery.log`

`start.sh` starts Redis if needed, initializes the frontend, starts the Celery
worker with model pre-warming, and launches Reflex. It does **not** purge Redis
by default; destructive cleanup is opt-in via `RAG_PURGE_TASK_META=1` /
`RAG_PURGE_QUEUE=1`.

## Architecture

Strict three-layer split:

1. **Core (`RAG_app/core/`)** — pure Python, no Reflex imports:
   - `config.py`: typed, validated settings
   - `validation.py`: filename sanitization, size/type/signature/OOXML checks
   - `session_registry.py`: thread-safe sessions with TTL, locks, generations
   - `assets.py`: Redis/in-memory image assets + signed URL helpers
   - `document_processor.py`: Docling ingestion, PDF batching, truthful errors
   - `pipeline.py`: pure lifecycle/task-payload helpers
   - `celery_app.py` / `celery_tasks.py`: JSON-safe parsing tasks
   - `embeddings.py`: batched Gemini embeddings, async wrappers, rate limiting
   - `vector_store.py`: deterministic doc-scoped IDs, safe delete/replace
   - `indexing.py`: session-scoped indexing and single-agent creation
   - `tools.py` / `agent.py`: async search tool and streaming LangGraph agent
   - `structure.py`: safe structured hierarchy/table/image data
   - `citations.py` / `chat_helpers.py`: citations and stream normalization
   - `logging_config.py`: structlog setup with session correlation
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
varlock run -- uv run pytest -q
varlock run -- uv run ruff check .
varlock run -- uv run reflex compile
```

Or with a plain `.env`/shell environment, omit the `varlock run --` prefix.

Tests cover configuration/validation, session isolation/TTL, vector-store ID
determinism and per-session collections, structure serialization/XSS safety,
asset store limits/signing, citations, pipeline/task contracts, indexing/agent
reuse, streaming/cancel behavior, and state-layer polling/upload transitions.

### Manual smoke test

1. Upload a PDF/DOCX/PPTX/HTML; verify validation and staging.
2. Process and watch progress reach completed only after indexing.
3. Ask a question; verify streaming, stop behavior, and citation badges.
4. Check Analysis tabs; images load through signed asset URLs.
5. Delete/clear documents; verify chunks and structures disappear.
6. Open an incognito window; verify session isolation.

## Troubleshooting

| Issue | Solution |
|---|---|
| `GOOGLE_API_KEY is not configured` | Add key to `.env.local` (Varlock) or `.env`; restart app/worker |
| Varlock validation fails | Run `varlock load --show-all`; ensure required sensitive values exist in `.env.local` |
| Embedding 429 errors | Free-tier quota/rate limit; wait or tune `EMBEDDING_RPM_LIMIT` |
| Documents stuck in Processing | Check `ps aux | grep celery` and `logs/celery.log` |
| Garbled text from slide/image PDFs | Try `DOCLING_FORCE_FULL_PAGE_OCR=1`, restart, reprocess |
| Celery result corruption | Plain failure dicts are returned; opt-in cleanup: `RAG_PURGE_TASK_META=1 bash start.sh` |
| Redis shared with other apps | App uses `rag_tasks` queue and never purges Redis by default |

## License

MIT License
