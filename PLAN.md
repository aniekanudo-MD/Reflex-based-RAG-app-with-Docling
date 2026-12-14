# Rework Plan — Reflex RAG App with Docling

**Branch:** `rework/principal-engineer`
**Status:** Implemented; independent evaluation/remediation in progress
**Owner:** Principal engineer review + rework
**Target:** Independent evaluation score **≥ 9.5 / 10**, zero open Critical/High findings, all verification from a clean environment.

---

## 1. Purpose

The current application is rated **2.5 / 10** by the principal-engineer baseline review. It has a coherent three-layer idea (Core / State / UI) and useful workarounds for known upstream bugs, but it also contains data-corrupting bugs, blocking calls in the Reflex event loop, unsafe HTML rendering, session leakage, dead code, and no automated tests.

This plan defines the full scope of the rework, the engineering standards, the TDD workflow, and the acceptance gates. Work is only complete when the independent evaluator confirms the rubric threshold has been met.

---

## 2. Scope

### 2.1 In scope — deficiencies to eliminate

#### A. Correctness & data integrity
- [ ] Fix incremental vector-store ID collisions (currently always start at `1` and overwrite chunks).
- [ ] Replace private Chroma `_collection` writes with a supported, deterministic ID strategy (`doc_id:chunk_index` / UUID namespace).
- [ ] Verify per-session Chroma isolation; use unique collection names or ephemeral clients per session.
- [ ] Fix `total_pages` aggregation (currently multiplies page documents by their `total_pages`).
- [ ] Fix progress semantics: a document is only `completed` after chunking, embedding, and indexing succeed.
- [ ] Fix document deletion: remove chunks, structure data, search tool/agent references, and buffers consistently.
- [ ] Fix clear-all: revoke/ignore in-flight Celery tasks; prevent late results from repopulating state.
- [ ] Fix retry/stop/reprocess lifecycle transitions and idempotency.
- [ ] Preserve conversation memory across document additions (do not destroy the checkpointer/session agent state unnecessarily).
- [ ] Propagate real parsing/embedding errors to users instead of generic "No text content".
- [ ] Correct page numbering across multi-batch PDFs and metadata contracts.
- [ ] Handle empty/whitespace chunks, duplicate filenames, and zero-page edge cases safely.

#### B. Architecture & patterns
- [ ] Remove dead/duplicate code: `core/worker.py`, `core/executor.py`, stale `components/upload.py` (or rewrite), unused state fields.
- [ ] Introduce a typed configuration module with validation instead of scattered `os.getenv`.
- [ ] Introduce typed domain models/dataclasses or Pydantic models for documents, chunks, tasks, and structure payloads.
- [ ] Keep strict layer boundaries: Core has zero Reflex imports; State only holds serializable data; UI holds only display/wiring.
- [ ] Inject external dependencies (LLM, embedder, Celery task handle, vector store factory) for testability.
- [ ] Eliminate module-level mutable globals (`_upload_buffers`, singleton registry leaks) in favor of session-scoped services with locking.
- [ ] Namespace Celery queues/keys and avoid global Redis purges.
- [ ] Use structured logging (`structlog`) everywhere; remove `print()` and stdlib logging bypasses.
- [ ] Remove or isolate fragile monkey-patching of Reflex library source behind an explicit, documented, opt-in compatibility step.

#### C. Security & multi-user isolation
- [ ] Eliminate XSS: never render raw document text/captions/table cells through `rx.html()`; render structured data with Reflex components or escape/sanitize server-side.
- [ ] Add server-side upload validation: extension allow-list, MIME sniffing, max bytes per file, max files per session, filename sanitization.
- [ ] Encrypt/isolate session data; registry keys only accessible by owning session; TTL + cleanup on disconnect.
- [ ] Remove module-level upload buffer keyed only by `doc_id`; bind uploads to `session_id` and clean them up.
- [ ] Harden document-content prompt injection (system prompt boundary, explicit instructions that document text is untrusted data).
- [ ] Avoid leaking secrets or document content in logs (redact API keys, avoid full question/document dumps).
- [ ] Safe Redis operations: no `KEYS`, no global purge of other tasks/queues.
- [ ] Bound state payloads: no full base64 images in synced Reflex state; serve assets via authenticated/expiring endpoint or thumbnails.
- [ ] Path traversal safety for any temporary file storage.

#### D. Performance & scalability
- [ ] Move synchronous embedding/API calls and `time.sleep` out of the asyncio event loop (async SDK or worker thread / worker process).
- [ ] Implement a non-blocking token-bucket/rate limiter for embedding requests.
- [ ] Reuse a single Docling converter and embedder client per worker/process instead of recreating per document/request.
- [ ] Replace infinite 2-second polling per session with bounded, event-aware polling or push/poll-until-idle with backoff and start/stop control.
- [ ] Avoid recreating the LangGraph agent checkpointer on every document completion.
- [ ] Batch/stream chat updates sensibly; remove unconditional `asyncio.sleep(0.02)` per token.
- [ ] Cap state size and avoid syncing large binary/base64 blobs; paginate or lazy-load structure assets.
- [ ] Avoid copying PDF streams unnecessarily where safe; keep memory bounded for large files.

#### E. UI/UX & accessibility
- [ ] Single coherent design system and layout; remove duplicate upload widgets/IDs (`upload_files` collision).
- [ ] Clear document lifecycle UX: uploading → queued → parsing → chunking → embedding → indexing → ready, with real progress and actionable errors/retry.
- [ ] Chat UX: no blank assistant bubble on failure, disabled input while streaming, stop/cancel support, clear error states.
- [ ] Render citations as distinct, readable sources (filename/page) rather than only inline markdown.
- [ ] Analysis tabs: safe hierarchy/tables/images rendering, responsive grid, empty/loading/error states, image thumbnails rather than raw data URIs in state.
- [ ] Responsive/mobile-friendly sidebar, keyboard accessibility, focus states, ARIA labels on icon buttons, color contrast.
- [ ] Remove mixed light/dark hardcoded colors; use theme tokens consistently.

#### F. Reliability & observability
- [ ] Correlation/session IDs in every log line; structured event names; no sensitive content.
- [ ] Health/readiness endpoints or state checks for Redis/Celery/API key.
- [ ] Graceful degradation when Redis/Celery is unavailable (clear UI error, no hang).
- [ ] Robust `start.sh`: validate prerequisites, avoid killing unrelated processes, safe shutdown, no destructive Redis flush, idempotent startup.
- [ ] Session cleanup on disconnect/unload and periodic stale-session TTL sweep.
- [ ] Dependency/config documentation in `README.md`, `.env.example`, `AGENTS.md` kept accurate.

#### G. Testing, docs, tooling
- [ ] Add `pytest` suite with pure-core unit tests, integration tests (fake Celery/eager, fake embedder/LLM), and state/UI logic tests.
- [ ] Add security regression tests (XSS payload, traversal, oversize upload, cross-session isolation).
- [ ] Add lifecycle tests for upload → parse → embed → index → chat → delete → clear.
- [ ] Add lint/type/format configuration (`ruff`, `mypy`/pyright where practical) and make checks pass.
- [ ] Document architecture, setup, testing, and known constraints; remove stale claims in `AGENTS.md`.
- [ ] Optional Playwright E2E smoke when environment supports it; otherwise deterministic state/component tests and manual smoke script.

### 2.2 Out of scope (unless explicitly requested later)
- Hosted/production deployment infrastructure (Docker/K8s/Terraform) — local/Codespaces remains the target.
- Replacing Google Gemini as the default provider (keep provider boundary injectable so it can be swapped later).
- New product features beyond reliability/UX fixes (multi-tenant auth, document editing, OCR model replacement).

---

## 3. Engineering standards

1. **TDD first:** each fix starts with a failing test (or documented reproduction), then minimal implementation, then refactor.
2. **No silent failures:** errors are logged with context and surfaced to state/UI; no bare `except` swallowing.
3. **No blocking I/O in async paths:** embedding, Redis, and LLM calls must not block the Reflex event loop.
4. **Serialization safety:** Reflex state holds only primitives/containers; backend objects live in session-scoped registry with locks/TTL.
5. **Security by default:** treat uploaded documents as untrusted input; escape all rendered document content.
6. **Small commits:** one coherent slice per commit; tests and docs updated with the slice.
7. **Evidence over claims:** every rubric item maps to code + tests + verification command.

---

## 4. TDD workflow (per slice)

1. **Red:** write failing test or deterministic reproduction script; confirm failure.
2. **Green:** implement the smallest clean fix; run focused tests.
3. **Refactor:** remove duplication/dead code, improve typing/logging; rerun tests.
4. **Verify:** run full suite + lint/type checks; update docs/PLAN checkboxes.
5. **Record:** note commands/results for the independent evaluator.

Verification commands (to be finalized once environment syncs):

```bash
uv run pytest -q
uv run ruff check .
uv run python -m compileall RAG_app
# optional type check: uv run mypy RAG_app
```

---

## 5. Work phases

### Phase 0 — Baseline & plan (in progress)
- Create branch `rework/principal-engineer`.
- Write this PLAN.md and freeze rubric.
- Install dependencies and record baseline failures.
- Deliverable: baseline audit notes + reproducible failing tests.

### Phase 1 — Foundation
- Typed `Settings`/config, logging cleanup, typed schemas, error types.
- Session-scoped upload/service registry with locks/TTL.
- Remove dead modules and broken stale UI.
- Tests: config validation, session isolation/cleanup, logging/no-print guard.

### Phase 2 — Ingestion pipeline
- Upload validation + session-scoped bytes storage.
- Docling processor fixes (stats, page numbering, error reporting, converter reuse).
- Celery task: progress states, plain-dict failures, namespaced queue, safe revocation.
- Chunking + deterministic IDs + safe vector store manager.
- Embedding: injectable client, async-safe rate limiting, no event-loop blocking.
- Tests: processor metadata, stats, ID uniqueness, delete/retry/clear lifecycle, fake Celery/eager.

### Phase 3 — Retrieval, agent & chat
- Session-scoped vector store/agent; preserve memory across doc additions.
- Tool citation formatting + prompt-injection boundary.
- Streaming chat fixes, error states, cancel/clear semantics.
- Tests: retrieval/tool output, chat state transitions, failure paths.

### Phase 4 — UI/UX & safe rendering
- Redesign sidebar/dashboard/chat/analysis components.
- Remove raw HTML injection; structured safe rendering; image asset endpoint/thumbs.
- Responsive/accessible polish and coherent theme.
- Tests: state serializers, rendering safety helpers, component module imports.

### Phase 5 — Reliability, ops & docs
- start.sh hardening, health checks, graceful shutdown, .env.example, README/AGENTS corrections.
- Correlation logging and bounded polling.
- Tests: startup script shellcheck/static assertions where practical, health logic.

### Phase 6 — Verification & independent evaluation
- Run full tests/lint/type/compile/security checks.
- Spawn a fresh independent evaluator thread (not the implementer):
  - Recommended: **Claude Haiku 5.5** (`opencode-go/claude-haiku-5-5#max`) or **GLM-5.3-Flash** (`opencode-go/glm-5.3-flash#max`) as independent evaluator.
  - Evaluator receives repo, rubric, commands; inspects code, runs tests, probes edge cases.
- If score < 9.5 or any Critical/High finding remains: remediate and re-evaluate. Repeat until criteria met.
- Final report: before/after scorecard, evidence, residual risks.

### Agent/model workflow
- **Main visible thread:** DeepSeek V4.1 Flash (max) — coordination, implementation, tests, verification.
- **Named visible review threads:** GLM-5.3-Flash for architecture/design critique; Claude Haiku 5.5 for UX/design critique and independent final evaluation.
- No hidden delegation; every spawned thread's purpose and outcome is reported in the main thread.

---

## 6. Evaluation rubric (frozen)

| Category | Weight | 9.5+ expectation |
|---|---:|---|
| Correctness & data integrity | 20% | No known data-loss/stats/state bugs; deterministic ingestion; verified edge cases |
| Architecture & code quality | 15% | Clean layers, typed contracts, no dead code, DI, readable |
| Security & isolation | 15% | No XSS/injection, strict per-session isolation, upload validation, safe ops |
| Performance & scalability | 15% | Non-blocking event loop, bounded state, efficient embedding/vector indexing |
| UI/UX & accessibility | 15% | Coherent responsive design, clear states, citations, accessibility basics |
| Reliability & observability | 10% | Structured logs, error propagation, cleanup, graceful failure, health |
| Testing & documentation | 10% | Meaningful tests, CI-ready checks, accurate docs/runbook |

**Pass condition:** weighted score ≥ 95/100 **and** zero open Critical/High findings **and** all verification commands pass from a clean environment.

---

## 7. Definition of done

- [ ] All scope checkboxes above completed or explicitly deferred with rationale.
- [ ] `uv run pytest -q` passes with meaningful coverage of core, state, lifecycle, and security regressions.
- [ ] `uv run ruff check .` and compile checks pass.
- [ ] No blocking calls in async/state paths; no raw document HTML injection; no global unsessioned mutable state.
- [ ] Dead code removed; README, AGENTS.md, `.env.example` accurate.
- [ ] Independent evaluator thread confirms score ≥ 9.5/10 with zero Critical/High findings.
- [ ] Final summary posted in main thread with evidence and commands.

---

## 8. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Heavy dependency install / no API key in sandbox | Build fakes/injected clients; keep real-key smoke optional; verify logic deterministically |
| Scope creep into full product redesign | Freeze rubric/scope here; prioritize correctness/security/UX required for score |
| Subjective UI rating | Use design critic threads + concrete accessibility/responsive/state requirements |
| Evaluator disagreement | Pre-agreed rubric; remediation loop with evidence |
| Regression during refactor | TDD, vertical slices, full suite after each slice |

---

## 9. Implementation status (commit e59102e)

**Verification run:**

```text
.venv/bin/pytest        67 passed
.venv/bin/ruff check .  All checks passed
.venv/bin/reflex compile  Success
```

**Completed in this rework:**
- Core/state/UI layering, typed Pydantic state models, deterministic chunk IDs, exact deletes, per-session collections and vector-store lock.
- Session registry with TTL, generation guards, active-work protection, per-session uploads and cleanup.
- Cross-process Redis-backed image asset store (with in-memory fallback) and hardened `/api/assets/{id}` endpoint.
- Secure structured rendering (no raw HTML in Analysis or chat markdown), prompt-injection boundary, upload validation (size, magic, OOXML structure, HTML `file://` rejection), filename sanitization and budgets.
- Async Celery/Chroma/embedding calls via `asyncio.to_thread`; generation-token self-limiting poll loop; broker-failure threshold and stale-task timeout; health endpoint.
- Partial PDF failures now fail loudly; document stats count only completed docs; real Docling captions receive `doc`.
- UI: auto-scroll, accessible icon labels/live regions/progress labels, skip link, reduced motion, table captions, responsive layout/mobile ordering, real CSS classes.
- Docs/config corrected; destructive Redis cleanup opt-in; single version; async state tests, security regressions, cross-process asset test, Task JSON contract tests, lifecycle tests.

**Explicitly deferred / still open for a future iteration:**
- Playwright E2E suite (local compile/state tests exist; Playwright is not available in this sandbox). A GitHub Actions CI workflow now runs compile/lint/tests/Reflex compile.
- Full server-side disconnect hook for immediate session cleanup (TTL + active-work protection currently prevent in-flight purges; idle sessions expire after `SESSION_TTL_SECONDS`).
- Redis-side aggregate asset budget (in-memory store enforces total budget; Redis path enforces per-asset + TTL).
- Correlation-ID binding across every structured log line (structlog contextvars is configured but not wired into every event).
