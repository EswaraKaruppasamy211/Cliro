# CLIRO Phase 1: Personal Memory System

## Memory Architecture

Phase 1 adds a local-first personal-memory subsystem to the active Python backend. It is optional and disabled by default.

Logical components:

- `PersonalMemoryStore`: validates, loads, updates, and atomically saves memory records.
- Memory privacy checks: reject sensitive categories and unsupported data.
- Memory retrieval: scores a small number of relevant records for a prompt.
- Python API routes: expose status, CRUD, clear, and cloud-sharing controls.
- React Settings section: enables/disables memory and manages approved records.

Existing chat history remains isolated in browser local storage. Durable memory is stored separately in CLIRO application data.

## Folder and Storage

The store file is located at:

- Windows: `%LOCALAPPDATA%\CLIRO\memory.json`
- Other platforms: `~/.local/share/cliro/memory.json`

Storage format:

```json
{
  "version": 1,
  "enabled": false,
  "cloudSharing": false,
  "memories": [],
  "updatedAt": "UTC timestamp"
}
```

Each record contains:

- `id`
- `category`: `user_preference`, `project_context`, or `general_context`
- `title`
- `content`
- `createdAt`
- `updatedAt`

Writes use a `.tmp` file and `os.replace` to avoid partial JSON files. The implementation never overwrites unrelated files. Corrupt or invalid JSON is ignored with a visible status warning and is not silently treated as valid memory.

## Privacy Rules

Memory is disabled until explicitly enabled. Saving a record requires an explicit approved API action.

The privacy controller rejects:

- Passwords and passphrases
- API keys and access/refresh tokens
- Secrets and private keys
- Payment, bank, salary, passport, or insurance identifiers
- Medical/health records and prescriptions

Memory records are limited to 80-character titles and 2,000-character content. The store is bounded to 500 records.

Disabling memory:

- Stops new memory writes
- Stops memory retrieval
- Disables cloud sharing
- Leaves normal browser chat history and existing chat behavior unchanged

Clearing all memories requires a separate explicit confirmation.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/memory/status` | Get enabled, cloud-sharing, count, and warning status |
| POST | `/api/memory/status` | Enable/disable memory or cloud sharing |
| GET | `/api/memory` | List saved memories while memory is enabled |
| POST | `/api/memory` | Save an explicitly approved memory |
| POST | `/api/memory/:id` | Compatibility update endpoint |
| PATCH | `/api/memory/:id` | Update an explicitly approved memory |
| DELETE | `/api/memory/:id` | Delete one memory |
| DELETE | `/api/memory` | Clear all memories after `confirmed: true` |

Example status update:

```json
{"enabled": true}
```

Example approved save:

```json
{
  "approved": true,
  "category": "project_context",
  "title": "CLIRO architecture",
  "content": "CLIRO uses React and a Python HTTP backend."
}
```

## Retrieval Flow

When a general chat request is sent:

1. Existing provider and chat history selection remain unchanged.
2. The backend checks whether memory is enabled.
3. Ollama requests may use local retrieved memory.
4. OpenAI requests use retrieved memory only when cloud sharing is enabled.
5. Prompt words are matched against a bounded set of stored records.
6. At most 8 records and 4,000 characters are included.
7. Unrelated memories and the complete memory store are not injected.
8. Memory failures do not fail normal chat.

Deterministic system actions and current-fact routes do not add memory context.

## Local and Cloud Boundaries

- Ollama: memory remains local.
- OpenAI: memory is sent only after both memory enablement and cloud-sharing enablement.
- OpenAI API keys remain backend-only.
- Chat provider selection does not implicitly enable memory or cloud sharing.
- Memory storage and browser chat history are separate.

## Frontend Integration

The existing Settings page includes a compact Personal Memory section:

- Enable/disable checkbox
- Optional OpenAI cloud-sharing checkbox
- Saved memory list
- Add memory form
- Edit memory action
- Delete memory action
- Clear-all action with browser confirmation
- Privacy warning and status notice

The existing holographic command-center UI and navigation were preserved.

## New Dependencies

No new third-party dependencies were introduced. The implementation uses Python standard-library modules and existing React/Vite code.

## Tests

Coverage is provided for:

- Disabled default state
- Enable and disable
- Approved save, list, update, and delete
- Clear-all behavior
- Invalid category and empty input
- Sensitive information rejection
- Corrupt JSON recovery
- Bounded project retrieval
- OpenAI cloud-sharing restriction
- Atomic JSON writes
- Existing memory API routes

Run Python tests:

```powershell
Set-Location E:\PR\Cliro\backend
..\.venv\Scripts\python.exe -m unittest discover -s python
```

Run frontend build and tests:

```powershell
Set-Location E:\PR\Cliro\frontend
npm run build
npm run lint
node --test test/*.test.mjs
```

Verified Phase 1 results:

- Personal-memory unit tests: 11 passed
- Complete Python backend suite: 116 passed
- Frontend build: passed
- Frontend lint: passed with 5 baseline-plus-1-effect warnings; no lint errors
- Frontend Node suite: 37 passed and the same known stale-path test remained failed
- Live `/api/memory/status` and `/api/memory`: memory disabled, cloud sharing disabled, and count zero
- Live Vite frontend: HTTP 200

## Known Limitations

- Memory records must be manually approved and entered; conversations are not silently extracted.
- Retrieval is keyword-based and bounded, not semantic/vector retrieval.
- Cloud-sharing consent is global, not per-record.
- Memory data is stored unencrypted in application data.
- No authenticated multi-user isolation is implemented.
- Existing project/workspace records are not automatically copied into personal memory.
- Browser storage remains separate and may still contain ordinary chat history.

## Future Improvements

- Per-record and per-category cloud-sharing consent
- Optional semantic retrieval after a privacy and threat-model review
- Export/import and backup controls
- OS-level encryption and keyring integration
- Memory provenance and source-turn review
- Automatic memory suggestions with explicit approval
- Cross-device synchronization only with explicit opt-in
