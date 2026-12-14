# Troubleshooting

## Common issues

### `GOOGLE_API_KEY is not configured`
Add `GOOGLE_API_KEY` to `.env` and restart the Celery worker and Reflex app.

### Document error "No text content extracted from document"
The PDF/DOCX/PPTX/HTML may be scanned images without OCR text, corrupted, or
unsupported. Check `logs/app.log` and `logs/celery.log` for the detailed error.

### Document stuck in Queued/Processing
Check that the Celery worker is running on the `rag_tasks` queue:
`ps aux | grep celery` and `tail -f logs/celery.log`. Restart with `bash start.sh`.

### Embedding 429 / quota error
Google free-tier quota is limited. Wait for quota reset, reduce document count,
or configure a paid key / tune `EMBEDDING_RPM_LIMIT`.

### Celery result corruption
Tasks always return plain dicts and never store raw exceptions. If old malformed
metadata exists from a previous version, run with opt-in cleanup:
`RAG_PURGE_TASK_META=1 bash start.sh`.

### State sync / pickling errors
Never store Docling documents, PIL images, Chroma instances, or agents in
`rx.State`. Keep them in `core/session_registry.py` and store plain dicts/lists
in state. Images are served from the asset endpoint.

### Cross-session data contamination
`session_id` must come from `BaseState`. All backend objects are session-scoped
and vector-store collection names include session context.

### XSS in document content
Document text/captions/table cells are rendered as structured data through
Reflex text/table components, never injected as raw HTML. Do not reintroduce
`rx.html()` with document content.

### Reflex polling in Codespaces
If websocket transport fails in Codespaces, set `RAG_APPLY_POLLING_PATCH=1`
before running `start.sh`. The patch rewrites installed Reflex source and is
explicitly opt-in; local development uses websocket transport by default.

## Performance notes

- PDFs are parsed in 50-page batches to bound memory.
- Embedding calls are batched (up to 100 texts) and paced; they run off the
  event loop so the UI remains responsive.
- Chat updates are throttled while streaming instead of forcing a state sync
  per token.
- Extracted images live in a TTL-bounded asset store and are not embedded in
  state.
