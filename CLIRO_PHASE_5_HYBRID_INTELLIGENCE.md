# CLIRO Phase 5: Advanced Hybrid Intelligence

## Architecture

Phase 5 adds a deterministic routing and context layer to the existing Python AI gateway. It reuses the Ollama and OpenAI clients; it does not add another agent runtime, vector store, or model dependency.

- `backend/python/hybrid_intelligence.py`: request classification, provider/model selection, persisted routing preferences, bounded context composition, and process-local usage metrics.
- `backend/python/ai_providers.py`: Ollama discovery and the existing chat API, plus authenticated OpenAI model discovery/health checks and per-request model selection.
- `backend/python/cliro_backend.py`: settings/model/usage APIs, chat routing, cloud-fallback enforcement, and existing feature-specific context boundaries.
- `frontend/src/App.tsx`: Advanced AI Settings and provider health/usage display.
- `frontend/src/command-center.css`: compact settings/dashboard styling consistent with the existing CLIRO command center.

Existing Memory, Personal Manager, Document Intelligence, Smart PC, and project workspace modules retain their own storage and domain-specific operations.

## AI Routing Logic

Requests that reach the language-model path are classified locally using bounded deterministic patterns:

- General conversation
- Coding assistance
- Technical explanation
- Document question answering
- Document summarization
- Research assistance
- Personal planning
- Project analysis

Ollama is the default. With automatic routing enabled, an OpenAI preference selects OpenAI for coding, technical explanation, document, research, and project-analysis requests when it is configured; general conversation and other requests remain local. If automatic routing is disabled, the selected provider is used. If OpenAI is unavailable, the request reports the provider error rather than silently switching providers.

The current request may return `model` and `taskCategory` metadata in addition to the existing chat response fields. Existing deterministic computer actions remain outside the model router and are still handled by their validated Python routes.

## Model Manager

### Ollama

- Uses the existing `/api/tags` model discovery and local connection checks.
- Reports installed models and the configured model.
- Settings only accept a selected model that appears in the installed-model list.
- If a saved model is later removed, status reports the mismatch and chat returns an available-model suggestion instead of downloading or selecting an arbitrary model.
- When no explicit model is selected, task-aware selection prefers installed lightweight models up to 7B where available; configured or other installed models are used when no lightweight choice exists.

### OpenAI

- Configuration remains backend-only via `OPENAI_API_KEY`; the key is never included in status responses or frontend settings.
- The backend checks the configured account through the authenticated `/v1/models` endpoint and lists supported chat-model identifiers only.
- A model selection is validated against that account's available models. No model is downloaded by CLIRO.

Health checks retrieve model metadata only; they do not send user prompts, memory, documents, or project files.

## Provider Fallback

Cloud fallback is disabled by default and requires an explicit Advanced AI Settings opt-in. If an Ollama chat request fails, CLIRO may retry through OpenAI only when fallback is enabled and OpenAI is configured.

If Personal Memory is enabled but its own cloud-sharing consent is off, fallback is blocked even if the current request did not retrieve a memory. When memory cloud sharing is on, the existing bounded memory retrieval rules still apply. OpenAI failures are returned as errors; they do not trigger another hidden provider switch.

Document questions and project questions do not use general-chat fallback. They retain separate consent checks:

- Document context is sent to OpenAI only when Document Intelligence cloud sharing is enabled.
- An explicit Ollama/OpenAI choice in the Knowledge Hub is treated as a per-question provider selection, but an OpenAI choice is still denied until document cloud sharing is enabled.
- Project source context is sent to OpenAI only when `projectCloudSharing` is explicitly enabled in Advanced AI Settings. This closes the prior implicit project-context cloud path.

## Context Management

`HybridContextManager` composes bounded context for general chat and document answering, removes duplicate lines, and treats supplied context as untrusted reference data. It has a 12,000-character context-source budget. Personal Memory remains capped by its existing retrieval limits.

Other sources continue to use their existing specialized paths rather than being copied into a second store:

- Conversation turns are normalized and bounded by the existing chat-history code.
- Personal Manager actions and summaries are deterministic local operations; task data is not added to model prompts.
- Document RAG retrieves only relevant selected chunks and preserves document/page citations.
- Project workspace questions use bounded source excerpts and are protected by the new project cloud-sharing control.
- Smart PC operations remain allowlisted and are not executable model-generated actions.

## Specialized Responsibilities

- General Assistant: general chat, task classification, bounded conversation/memory context.
- Coding and Technical Assistance: use the same validated provider clients with task metadata; no automatic project changes.
- Document Assistant: existing RAG retrieval, source references, and document-specific cloud consent.
- Personal Planner: existing deterministic Personal Manager operations; no autonomous task modifications.
- Research Assistance: provider-backed text answers only; current facts still follow the existing verification policy.

No role can execute arbitrary shell commands or modify files without the existing approval workflow.

## Privacy and Security Controls

Settings are stored locally at:

- Windows: `%LOCALAPPDATA%\\CLIRO\\hybrid_intelligence.json`
- Other platforms: `~/.local/share/cliro/hybrid_intelligence.json`

The settings file contains provider/model preferences and consent booleans only; it does not contain API keys or prompt content. Defaults are local-first: Ollama preferred, automatic routing enabled, cloud fallback disabled, and project cloud sharing disabled.

Personal Memory and document consent remain independent. Project context has its own explicit cloud-sharing switch. Provider health checks send no user content. The router never converts model output into shell commands, executable paths, or unapproved system actions.

## Usage Dashboard

Advanced AI Settings reports:

- Selected provider preference and model
- Ollama installed models and health
- OpenAI configuration, health, and available supported models
- Automatic routing, cloud fallback, and project-sharing controls
- Successful and failed provider request counts
- Measured average response time
- Local versus cloud request counts and errors

Metrics are held in memory for the current backend process and reset when CLIRO restarts. Token counts and costs are not estimated or invented.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/ai/intelligence` | Routing preferences, provider health, and available model status |
| POST | `/api/ai/intelligence` | Update validated provider/model/privacy settings |
| GET | `/api/ai/usage` | Read current-process request/error/timing metrics |
| GET | `/api/ai/providers` | Existing provider status, now including routing preference and fallback state |
| GET | `/api/ai/models` | Existing Ollama model list and configured model |
| POST | `/api/ai/chat` | Existing chat contract with task-based routing and additive model/category metadata |
| POST | `/api/projects/:id/ask` | Existing bounded project questions, now requiring project cloud consent before OpenAI |
| POST | `/api/documents/ask` | Existing document RAG, routed by task type and still gated by document cloud consent |

Settings updates accept only known fields. Unknown keys (including attempted API-key fields) are rejected.

## Performance Decisions

- No model downloads, vector databases, new packages, or parallel model requests.
- Ollama requests remain sequential and use existing bounded timeouts.
- Lightweight installed local models are preferred for automatic task selection when a model was not explicitly selected.
- Provider health checks are performed only when the Advanced AI status endpoint is requested.
- Usage statistics keep counters only; no prompts, files, memory text, or secrets are recorded.

## Test Results

- Hybrid-intelligence unit tests: task categories, provider/model routing, local-first defaults, settings validation/corruption handling, bounded deduplicated context, and usage metrics.
- Gateway tests: intelligence/settings APIs, fallback disabled by default, fallback with and without unshared memory, project cloud-sharing enforcement, and legacy response compatibility.
- Complete Python backend suite: 180 tests passed, including provider selection, cloud-consent boundaries, model discovery, and previous phase regressions.
- Frontend production build: passed.
- Frontend lint: passed with React warnings and no errors.
- Frontend Node suite: 37 passed, 1 pre-existing activity-panel assertion failed because it expects `D:\\CLIROProjects`. This known baseline failure was not changed or weakened.

## Limitations

- Classification is deterministic pattern matching, not a learned intent model.
- Automatic cloud routing is intentionally conservative and requires OpenAI preference plus an eligible task; general conversation remains local.
- OpenAI model availability depends on the configured account and network access.
- The final regression suite mocked provider availability; live Ollama/OpenAI connectivity was not re-tested during this phase.
- Usage metrics are process-local and do not include token/cost data.
- Manager context is served through deterministic local operations rather than being automatically inserted into general LLM prompts.
- Provider answer quality depends on installed/configured models and the user's provider availability.
