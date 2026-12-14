# CLIRO Phase 0: System Audit and Baseline Protection

Audit date: 2026-12-14
Repository: EswaraKaruppasamy211/Cliro
Branch: `main`
Git status at audit start: clean
Remote tracking: `origin/main`

## 1. Project Overview

CLIRO is a local-first React/TypeScript assistant with a Python HTTP API gateway. The live launch path is:

- Frontend: Vite/React on `127.0.0.1:5173`
- Backend: Python `ThreadingHTTPServer` on `127.0.0.1:3001`
- Local model runtime: Ollama on `127.0.0.1:11434`
- Optional cloud provider: OpenAI, configured only through backend environment settings

The repository also contains a legacy/secondary Node/Express and TypeScript backend implementation under `backend/src/` and `backend/package.json`. `start-cliro.bat`, `backend/README.md`, and the live startup test use `backend/python/cliro_backend.py`; the Node implementation is not the active startup path in the audited launch flow.

## 2. Existing Folder Structure

- `start-cliro.bat`: Detects Ollama, Python backend, and Vite frontend ports; starts missing services and verifies health.
- `backend/python/cliro_backend.py`: Active Python API entry point and HTTP route gateway.
- `backend/python/ai_providers.py`: Ollama/OpenAI provider integration and provider selection.
- `backend/python/backend_environment.py`: Loads `backend/.env` into process environment; process variables take precedence.
- `backend/python/cliro_datetime.py`: Deterministic local-date/time answers.
- `backend/python/computer_action_planner.py`: Converts supported prompts into fixed action plans.
- `backend/python/computer_action_runtime.py`: Executes the approved allowlisted Windows actions and verifies outcomes.
- `backend/python/permission_engine.py`: Permission levels and explicit approval checks.
- `backend/python/project_workspace.py`: Project registry, workspace scanning, file reading, and project analysis.
- `backend/python/project_generator.py`: Ollama-backed project planning and bounded file generation.
- `backend/python/system_tools.py`: System status, network, process, and storage information.
- `backend/python/query_router.py`: Deterministic routing for system facts, network queries, current facts, projects, and actions.
- `backend/python/test_*.py`: Python unit and integration tests.
- `backend/src/`: Legacy Node/Express/TypeScript implementation and related tests.
- `backend/test/`: Legacy Node test suite.
- `backend/vscode-extension/`: VS Code workspace-trust bridge.
- `frontend/src/App.tsx`: Main application state and route/workspace orchestration.
- `frontend/src/ChatConsole.tsx`: Chat presentation and streaming UI.
- `frontend/src/VisionVoiceControls.tsx`: Voice recognition and MediaPipe gesture UI.
- `frontend/src/vision/GestureRecognizer.ts`: Gesture classification and hold/cooldown logic.
- `frontend/src/conversationMemory.ts`: Browser local-storage history and bounded context logic.
- `frontend/src/speech.ts`: Browser speech synthesis, voice selection, and queue behavior.
- `frontend/src/chromeBridge.ts` and `chromeTabActions.ts`: Chrome extension bridge client.
- `frontend/chrome-extension/`: Manifest V3 extension, content script, and tab operation service worker.
- `frontend/public/models/` and `frontend/public/mediapipe/`: Local hand tracking models and WASM assets.
- `frontend/test/*.test.mjs`: Node-based frontend logic tests.
- `frontend/dist/`: Generated frontend build output; ignored by Git.
- `.venv/`: Local Python virtual environment; ignored as environment content.

## 3. Backend Architecture

The active backend is a single Python HTTP server:

- Entry point: `backend/python/cliro_backend.py`
- Host: `127.0.0.1`
- Port: `CLIRO_PYTHON_API_PORT`, default `3001`
- Threading server: `ThreadingHTTPServer`
- Request body limit: 16 MB
- JSON and Server-Sent-Events-style streaming responses
- CORS: permits HTTP/HTTPS origins on `localhost`, `127.0.0.1`, or `::1` on any port
- Origin rejection: returns HTTP 403 for disallowed origins
- Backend credentials are loaded into Python environment variables and are not sent by providers status routes

The backend preloads system facts and verified-source answers before general model routing. It has deterministic local routing for:

- System status and system details
- Running processes and network status
- Local date/time
- Selected current facts
- Supported application, folder, key, typing, and Chrome-search operations
- Project creation and project workspace operations

The project registry is stored outside the repository:

- Windows: `%LOCALAPPDATA%\CLIRO\projects.json`
- Non-Windows: `~/.local/share/cliro/projects.json`

The default project root is `E:\CLIROProjects`, with `CLIRO_PROJECTS_ROOT` able to select a different root only on the E: drive on Windows. Project metadata is stored in the registry; source content remains in project folders.

## 4. Frontend Architecture

The frontend is React 19 with TypeScript and Vite:

- Entry point: `frontend/src/main.tsx`
- Main application: `frontend/src/App.tsx`
- Vite port: strict `127.0.0.1:5173`
- API proxy: `/api` to `VITE_API_URL`, default `http://127.0.0.1:3001`
- UI: command-center/navigation, chat, history, projects, knowledge hub, and system status
- Markdown: `react-markdown` with highlighted fenced code
- Voice: browser speech-recognition and browser speech-synthesis
- Vision: MediaPipe Tasks Vision loaded from local model/WASM assets

The frontend normally uses relative `/api/...` paths and Vite proxying. It can directly use `VITE_API_URL` when configured. Provider selection is sent by chat requests and is not a backend-wide switch.

## 5. API Endpoint Documentation

### Active Python backend routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/status` | Basic CPU, memory, storage, OS, and battery status |
| GET | `/api/system/details` | Extended system details, volumes, network, uptime, and processes |
| GET | `/api/python/health` | Python runtime health |
| GET | `/api/projects` | Registered project list |
| GET | `/api/projects/:id` | Open and scan a registered project |
| GET | `/api/projects/:id/file?path=...` | Read a bounded, non-sensitive project file |
| GET | `/api/ai/connection` | Ollama connection and configured model |
| GET | `/api/ai/providers` | Provider status and optional image-provider status |
| GET | `/api/ai/models` | Ollama model list and configured model |
| POST | `/api/gesture/action` | Execute fixed, permission-checked gesture actions |
| POST | `/api/projects/open` | Open an explicitly selected project directory |
| POST | `/api/projects/:id/open-folder` | Open a registered project in Explorer |
| POST | `/api/projects/:id/open-vscode` | Open a registered project in VS Code |
| POST | `/api/projects/create?stream=true` | Generate and create an approved project with streaming progress |
| POST | `/api/projects/:id/analyze-file` | Analyze one project file |
| POST | `/api/projects/:id/ask` | Ask a provider about bounded project context |
| POST | `/api/projects/:id/analyze` | Analyze a registered project |
| POST | `/api/ai/chat?stream=true|false` | General chat, deterministic actions, providers, and streaming |

Other frontend methods/routes are not implemented by the active Python handler:

- `/api/chrome/tab-gesture/authorize`
- `/api/chrome/tab-gesture/complete`
- `/api/projects/executions/*`
- `/api/projects/:id/vscode/trust*`
- `/api/projects/:id/image`
- `/api/vscode/workspace-trust/*`

The legacy TypeScript backend source contains implementations for a wider route set, but it is not the active startup path. These routes must remain documented and must not be assumed working until routed through the active Python gateway or intentionally migrated.

### Request and response formats

- General chat JSON: `{ "prompt": string, "provider": "OLLAMA"|"OPENAI", "model": string?, "history": [{ role, content }] }`
- Project creation JSON: `{ "name", "folderName", "description", "language", "template", "generateWithAi": true, "confirmed": true }`
- Streaming chat uses newline-delimited `data:` events and `[DONE]`
- Errors use `{ "error": "..." }` with appropriate HTTP status
- Structured AI responses are normalized before presentation; provider narration is filtered

## 6. AI Provider Architecture

### Ollama

- Default base URL: `http://localhost:11434`
- Default model: `qwen3:4b`
- Environment: `OLLAMA_BASE_URL`, `OLLAMA_MODEL`
- Uses Ollama `/api/tags` and `/api/chat`
- Verified live availability: Ollama API returned 4 locally available models
- Configured model was available and provider status reported connected

### OpenAI

- Optional backend-only integration using `OPENAI_API_KEY`
- Optional `OPENAI_MODEL`, default `gpt-4o-mini`
- `CLIRO_AI_PROVIDER` selects preferred provider
- OpenAI preference silently falls back to Ollama when no key is configured
- API key is read only by the backend and is not returned to frontend provider status
- Live audit found no configured OpenAI key in the backend environment, so OpenAI was not verified end-to-end

### Multilingual support

The backend and frontend contain multilingual intent and chat handling for English, Tamil, and Tanglish. Full spoken and language-quality behavior remains browser/context dependent and was not manually exercised in this audit.

## 7. Existing Feature Inventory

| Feature | Classification | Evidence |
|---|---|---|
| Python backend startup | Working | Live `/api/python/health` returned online |
| Frontend startup | Working | Vite served HTTP 200 on `127.0.0.1:5173` |
| System status | Working | Live `/api/status` returned online |
| Ollama provider | Working | Live `/api/ai/providers` and `/api/ai/models` succeeded |
| OpenAI provider integration | Partially Working | Code exists, but no key was configured for live verification |
| OpenAI fallback to Ollama | Working | Provider code and live status returned Ollama preference |
| Tamil/English/Tanglish intent | Partially Working | Implementation exists; language-quality manual verification not completed |
| Browser voice recognition | Partially Working | Implementation exists; browser permission and recognition require manual verification |
| Browser speech output | Partially Working | Implementation exists; browser voice/permission behavior requires manual verification |
| Holographic command-center UI | Working | Frontend build and HTTP startup passed |
| CPU/RAM/storage/battery monitoring | Working | Backend status route and unit tests passed; live status route succeeded |
| Project registry and workspace | Working | Python unit tests passed and routes are implemented |
| Project generation | Working | Unit tests passed; live generation was not executed to avoid generated side effects |
| Code analysis | Working | Python unit tests passed |
| Chrome extension assets | Partially Working | Extension implementation and unit tests exist; active Python routes and live Chrome profile not verified |
| Hand gesture recognition | Partially Working | Recognizer tests and code exist; real camera/manual gestures not verified |
| Chat history | Working | Browser local-storage implementation has passing unit tests |
| Approved PC actions | Working | Permission and runtime unit tests passed; no real OS action was executed |
| Existing API health/status endpoints | Working | Live health and status checks passed |
| Project build/run workflows | Not Implemented | Explicitly unavailable in the active Python backend |
| VS Code trust workflows | Not Implemented | Legacy source exists; active Python routes are absent |
| Image generation | Not Implemented | Reports unavailable unless provider configuration exists; no live provider was configured |
| Personal memory system | Not Implemented | No durable semantic/user-memory subsystem exists |
| Knowledge/document hub | Partially Working | UI exists; upload/document processing was identified as unavailable |
| Legacy Node backend | Not Verified | Source exists, but live startup and launch path use Python |

## 8. Dependencies

### Python

- `psutil>=7.0` in `backend/requirements.txt`
- Python project metadata requires Python `>=3.11`
- Standard-library HTTP, JSON, URL, HTML, and filesystem APIs are used
- No third-party HTTP framework is required for the active backend
- Local virtual environment exists but should remain ignored and not be committed

### Frontend

- React `^19.2.8`
- React DOM `^19.2.8`
- `@mediapipe/tasks-vision ^1.0.1`
- `react-markdown ^10.1.0`
- `rehype-highlight ^7.0.2`
- Vite `^8.3.0`
- TypeScript `~6.0.2`
- Oxlint `^1.81.0`
- Node test runner is used for frontend module tests

### Legacy Node backend

- Express 5
- CORS
- dotenv
- better-sqlite3
- systeminformation
- TypeScript 7

The Node backend dependencies are secondary and may become stale or duplicate Python behavior. Dependency reconciliation will be a Phase 1 design issue rather than an automatic Phase 0 change.

## 9. Security Review

### Secret handling

- `.gitignore` ignores `.env`, `.env.*`, and database files while allowing `.env.example`.
- `backend/.env` exists and contains environment configuration, including project paths/provider settings. No secret values were printed in this audit.
- A key-name audit found no evidence of `OPENAI_API_KEY` in the backend environment file; OpenAI configuration could still be supplied through process environment variables.
- Provider routes return configuration booleans/status only, not secret values.

### CORS and origin control

- The Python backend permits only HTTP/HTTPS origins for loopback hostnames and rejects other Origin headers.
- The frontend Chrome extension also limits content-script origin use to localhost/127.0.0.1 on port 5173.

### Filesystem controls

- Project creation is restricted to a configured E: drive root on Windows.
- Project names and generated relative file paths are validated.
- Existing project destinations are not overwritten.
- Sensitive filenames and ignored directories are excluded from project scans and model context.
- Project file reads are bounded.
- Registry metadata does not include source code or credentials.

### Computer action controls

- Fixed application and folder allowlists are used.
- Shell commands, process termination, arbitrary executable paths, destructive filesystem actions, guessed clicks, and scrolling are blocked.
- Closing/disruptive actions and clipboard paste require approval.
- Gesture actions use fixed plans and permission checks.
- Volume actions and open/focus actions are low-risk; close/minimize/lock actions are approval-required.

### Browser and voice privacy

- Conversation data is stored in browser local storage and sent to OpenAI only when OpenAI is selected and the chat context is considered relevant.
- Browser speech recognition may use browser-specific/cloud behavior depending on browser implementation.
- Browser speech synthesis is local to the browser.
- The Chrome extension declares only `tabs`; it has no host permissions and does not collect page content or browsing history.

### Risks

- An existing `backend/.env` may contain credentials if later process environment changes are introduced, so it must never be committed or logged.
- The CORS regex permits loopback origins on arbitrary ports; if exposed services share the browser origin policy, this should be tightened in a future security phase.
- API authorization is based on a local HTTP origin and action-level permission checks, not authenticated user accounts.
- The Python backend binds only to loopback, but some endpoints expose substantial local system data.
- Legacy Node and VS Code trust code can duplicate or conflict with active Python behavior.
- Project context is currently sent to providers based on selected provider and must be treated as sensitive.

## 10. Baseline Test Results

### Git

- Branch: `main`
- Status: clean before report creation
- Remote: `origin/main`
- No uncommitted user changes
- No commit was created
- A baseline commit may be created by the user after reviewing this report

### Python

- Command: `python -m unittest discover -s python`
- Result: 104 tests passed
- Includes providers, environment loading, backend routes, system tools, project workspace/generator, permission engine, and chat routing

### Frontend build

- Command: `npm run build`
- Result: passed
- Vite built 405 modules successfully

### Frontend lint

- Command: `npm run lint`
- Result: passed with 5 React purity/set-state-effect warnings in `frontend/src/App.tsx`
- No lint errors were reported

### Frontend Node tests

- Command: `node --test test/*.test.mjs`
- Result: 37 passed, 1 failed
- Passing coverage included Chrome bridge, gesture logic, speech, conversation storage, and action trust
- Failure: `frontend/test/activity.test.mjs:21` expected `D:\CLIROProjects` in `App.tsx`, but the active project-root presentation did not contain that exact string
- This is a stale drive-specific test expectation or a presentation mismatch and was not modified during the audit

### Live services

- Ollama: available; API `/api/tags` returned 4 local models
- Python backend: started successfully and `/api/python/health` returned online
- `/api/status`: returned online
- `/api/ai/providers`: Ollama preferred, Ollama connected, OpenAI not configured
- `/api/ai/models`: returned 4 models and configured model `qwen3:4b`
- Vite frontend: served HTTP 200 from `127.0.0.1:5173`
- Backend and frontend processes were stopped after verification

### Not executed

- Project generation against the real filesystem
- Generated project build/run/test
- Arbitrary shell commands
- Real Chrome tab operations
- Real application open/close/type actions
- Real browser camera gestures
- Real microphone/speech-recognition behavior
- OpenAI API request
- Browser speech synthesis voice quality

## 11. Missing or Incomplete Features

- Personal Memory System: Not Implemented
- Project build/run/stop workflows in Python: Not Implemented
- VS Code workspace trust: Not Implemented in active Python backend
- Project modification engine: Not Implemented as automatic file editing
- Image generation: Not Implemented/Unavailable
- Knowledge/document upload and document intelligence: Not Implemented in the UI/backend
- Advanced voice: Not Verified; browser APIs exist
- Semantic click/scroll UI automation: Not Implemented
- Authenticated multi-user access: Not Implemented
- Memory deletion/review UI: Not Implemented
- Legacy Node backend parity: Incomplete/Not Verified
- Live Chrome tab control: Partially Working/Not Fully Verified
- Live gesture control: Partially Working/Not Fully Verified
- OpenAI live request: Not Verified

## 12. Technical Risks

1. The repository has two backend implementations. Route parity and launch instructions must prevent accidental use of the wrong backend.
2. Frontend code contains routes for execution/trust/image features that the active Python backend does not provide.
3. Project-root expectations differ in current test text and project configuration: `D:\CLIROProjects` appears in a test, while the active backend default is `E:\CLIROProjects`.
4. Browser local storage has no encryption and can contain sensitive conversation text.
5. Conversation context is optionally sent to OpenAI, with no explicit memory consent boundary beyond provider selection.
6. Loopback-only CORS controls are useful but not user authentication.
7. The Python backend exposes system information to any allowed browser origin on loopback.
8. Legacy Node dependencies and source are likely stale relative to the active Python implementation.
9. Some UI labels or feature areas may imply a capability that the backend returns as unavailable.
10. Generated project code is currently user-reviewed and not automatically run, which is safe but may leave build/run workflows incomplete.

## 13. Recommended Improvements

1. Add a short architecture statement naming `backend/python/cliro_backend.py` as the supported runtime and mark legacy Node code accordingly.
2. Add a route inventory test that compares frontend `/api` dependencies against the active handler.
3. Resolve the `D:\` versus `E:\` project-root test mismatch by using the configured runtime root or removing machine-specific assertions.
4. Add `.env.example` entries for OpenAI and project paths, with placeholders only and no secret values.
5. Add startup smoke tests that check health, provider status, and frontend reachability without starting generated projects.
6. Document which backend feature sets are supported, partial, and unavailable in one user-facing compatibility matrix.
7. Before adding memory, add an explicit schema, privacy boundary, deletion flow, and opt-in setting.
8. Consider a bounded in-process authentication token or local-pairing mechanism only after reviewing threat model; do not add it without a defined need.
9. Consolidate duplicated backend/provider implementations or clearly isolate the legacy build to prevent future drift.
10. Add regression tests for frontend routes that the Python backend does not implement so UI does not display false backend success.

## 14. Phase 1 Implementation Plan

Phase 1 should implement the Personal Memory System only after an explicit approval step and after this baseline remains untouched.

### Memory architecture

- Store memory in a dedicated local JSON or SQLite database, outside browser local storage.
- Keep separate record types:
  - user preferences
  - stable project context
  - recent conversation summaries
  - user-confirmed facts
  - explicit reminders/tasks
- Keep raw chat history separate from durable memory.
- Store timestamps, source conversation ID, sensitivity class, confidence, and provenance.
- Use append/update/retirement records rather than silently overwriting memory.

### Local storage

- Recommended Windows location: `%LOCALAPPDATA%\CLIRO\memory.db` or `memory.json`
- Recommended non-Windows location: `~/.local/share/cliro/memory.db`
- Keep memory excluded from source trees, project scans, Git, logs, and provider prompts unless explicitly selected.
- Add file permissions and atomic writes.
- Encrypt-at-rest should be considered, while clearly noting OS-account isolation is not complete protection.

### User preferences

- User-controlled fields such as language, response style, voice preference, preferred provider, project root, and privacy mode.
- Provide default values; never infer sensitive preferences automatically.
- Expose edit and reset operations.

### Project context

- Store only approved project names, descriptions, selected workspace paths, tech stack, and concise summaries.
- Never copy full source, secrets, `.env`, credentials, or ignored files into memory.
- Associate project memory with an explicit project ID and allow removal of one project's memory.

### Conversation context

- Keep current browser transcript behavior unchanged initially.
- Add opt-in conversion of a reviewed conversation turn or summary into durable memory.
- Preserve a clear distinction between ephemeral chat context and persistent memory.
- Use bounded retrieval; do not send the entire memory database to a provider.

### Memory retrieval

- Add deterministic key/type filtering before semantic ranking.
- Retrieval candidates should include relevance, freshness, confidence, and sensitivity.
- Only inject relevant records into the provider request.
- Return source IDs and short review summaries to the UI.
- Fail closed for ambiguous or sensitive records.

### User-controlled review and deletion

- Provide a Memory view with list/search/review controls.
- Separate "view memory," "forget one memory," "forget project memory," and "clear all memory."
- Require explicit confirmation for all deletes and bulk clear operations.
- Add export and audit-log controls before cloud-provider use.

### Privacy and security

- Default to memory off until the user enables it.
- Default provider sharing of memory to off, with per-category consent.
- Never persist API keys or secret files in memory.
- Redact or reject sensitive patterns before storage.
- Send memory to OpenAI only with explicit provider and memory-sharing consent.
- Ollama remains the default local-only retrieval path.
- Add tests for secret redaction, deletion, prompt injection, cross-project isolation, and provider payload inspection.

## Personal Memory Phase 1 Acceptance Criteria

Phase 1 is complete only when:

- Memory is opt-in and stored locally
- The user can review, edit, export, and delete memory
- Retrieval is bounded and provenance-aware
- Sensitive project files and secrets are excluded
- Ollama and OpenAI memory behavior is explicit and testable
- Existing chat, voice, project, and UI behavior remains backward compatible
- No future memory feature executes project code or arbitrary commands
