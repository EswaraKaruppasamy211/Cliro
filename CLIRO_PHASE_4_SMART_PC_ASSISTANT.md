# CLIRO Phase 4: Smart PC Assistant

## Architecture

Phase 4 adds a local Smart PC module without replacing existing system-monitoring or computer-action modules.

- `backend/python/smart_pc.py`: approved file discovery, storage summaries, application discovery, workflow validation, and action-history storage.
- Existing `computer_action_runtime.py`: fixed Windows application/focus/close and file launch primitives.
- Existing `computer_action_planner.py`: fixed action plans and plan validation.
- Existing `permission_engine.py`: safe-read, low-risk, approval-required, and blocked permission levels.
- `backend/python/cliro_backend.py`: Smart PC HTTP endpoints and natural-language routing.
- `frontend/src/SmartPC.tsx`: system/storage overview, app manager, file search, workflows, and activity history.
- `frontend/src/cliro-2060.css`: compact Smart PC styling in the existing CLIRO 2060 design.

No database or external automation package was introduced.

## Approved Filesystem Locations

The default approved roots are user directories and registered CLIRO project locations:

- Desktop
- Documents
- Downloads
- Pictures
- Music
- Videos
- Configured CLIRO projects root
- Explicitly registered project directories

The backend rejects search, reveal, open, and largest-folder requests outside these roots. Protected system folders are not searched by default.

File operations never delete, overwrite, move, or execute files. Executable formats are blocked for file opening. Open and reveal actions require explicit UI approval.

## File Discovery

Supported operations:

- Search files by name
- Search folders by name
- Filter files by extension
- Filter files by ISO-8601 modified date
- Return size and modified metadata
- Open a selected file after approval
- Reveal a selected file in File Explorer after approval

Results are bounded to 200 entries. Ignored directories include `.git`, virtual environments, package directories, build output, caches, and compiled Python folders.

## Storage Intelligence

The Smart PC status endpoint reports:

- Mounted storage volumes
- Total bytes
- Used bytes
- Free bytes
- Usage percentage
- System memory
- CPU usage
- Battery status
- Network interface state

Largest-folder scans are limited to approved roots and 30 top child folders. Cache candidates are not deleted. Cleanup is recommendation-only and no cleanup API performs deletion.

## Application Manager

The existing fixed allowlist is preserved:

- Notepad
- Calculator
- Paint
- Task Manager
- File Explorer
- Google Chrome
- Microsoft Edge
- Visual Studio Code
- Antigravity
- Settings

The UI may report installation and visible-running status. Open and focus use existing runtime verification. Close actions require explicit approval.

No arbitrary executable path or model-generated executable path is accepted.

## Workflows

Only predefined workflows are accepted:

- Development workspace
  - Open Visual Studio Code
  - Open the approved CLIRO projects folder
- Study workspace
  - Open Calculator

The complete workflow is shown before execution. Sensitive workflows require explicit approval. Execution stops on a failed step and logs the result. There is no shell-command or arbitrary-action workflow mode.

## Action History

History is stored separately at:

- Windows: `%LOCALAPPDATA%\CLIRO\smart_pc.json`
- Other platforms: `~/.local/share/cliro/smart_pc.json`

Each entry contains:

- Action name
- UTC timestamp
- Requested operation
- Approval status
- Execution result
- Failure reason

History is bounded to 500 entries and can be cleared through a confirmed API/UI action.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/smart-pc/status` | Approved roots and history status |
| GET | `/api/smart-pc/system` | CPU, memory, storage, battery, OS, and network |
| GET | `/api/smart-pc/storage` | Storage volumes and memory summary |
| GET | `/api/smart-pc/apps` | Fixed allowlist app status |
| GET | `/api/smart-pc/history` | Action history |
| DELETE | `/api/smart-pc/history` | Clear action history |
| GET | `/api/smart-pc/search?kind=&root=&name=&extension=&modifiedAfter=` | Approved file/folder discovery |
| GET | `/api/smart-pc/largest-folders?root=` | Largest child folders |
| POST | `/api/smart-pc/file/open` | Open a selected approved file |
| POST | `/api/smart-pc/file/reveal` | Reveal a selected approved file |
| POST | `/api/smart-pc/app` | Open, focus, or close an allowlisted app |
| POST | `/api/smart-pc/workflow` | Execute a predefined workflow |

## Permission Model

- File/folder listing: safe read
- Open/focus app: low risk
- Closing app or foreground window: approval required
- Open selected file/reveal file: explicit approval
- Multi-step workflows: explicit approval for sensitive development workflow
- Clipboard, shell, executable, deletion, overwrite, and move operations: blocked or unavailable

The existing permission engine remains authoritative. A successful response is returned only after the runtime reports a verified result.

## AI Integration

The existing `/api/ai/chat` routing recognizes:

- Storage availability questions
- Running approved application questions
- Development-workspace preparation proposals
- Approved-project Python file discovery
- Existing system status requests

AI does not generate executable paths or shell commands. AI intent produces only validated proposals or fixed action plans handled by dedicated Python modules.

## Frontend

The new Smart PC dashboard adds:

- System overview
- Storage overview
- Approved application manager
- File/folder search
- Selected-file open/reveal controls
- Workflow confirmation
- Action history
- Clear-history confirmation

The existing navigation, holographic command center, Voice/Vision, Memory, Personal Manager, Document Intelligence, and Projects views remain unchanged.

## Security

- Loopback API access continues to use existing origin/CORS checks
- File searches are limited to approved roots
- Executable file opening is blocked
- No deletion, overwrite, move, shell, guessed-coordinate, or arbitrary executable action is implemented
- Action metadata is stored without file contents or secrets
- Corrupted action history is not silently overwritten
- Search and workflow limits reduce resource use

## Tests

Focused Smart PC coverage includes:

- File name and extension filtering
- Directory restriction
- Modified-date filtering
- File metadata
- Approval-required file opening
- Executable-file blocking
- Reveal restrictions
- Largest-folder bounds
- Application allowlist discovery
- Live system overview
- Action-history CRUD
- Corrupted-history protection
- Workflow approval/cancellation
- Unknown and study workflow validation
- Gateway status/app/history routes

Regression coverage includes Memory, Personal Manager, Document Intelligence, chat, system tools, projects, Chrome bridge, gesture, and permission tests.

Run Python tests:

```powershell
Set-Location E:\PR\Cliro\backend
..\.venv\Scripts\python.exe -m unittest discover -s python
```

Run frontend:

```powershell
Set-Location E:\PR\Cliro\frontend
npm run build
npm run lint
node --test test/*.test.mjs
```

Verified results:

- 14 Smart PC unit tests passed
- Gateway Smart PC tests passed
- Complete Python backend suite: 161 passed
- Frontend production build: passed
- Frontend lint: no errors; existing React effect/purity warnings plus the Smart PC effect warning
- Frontend Node suite: 37 passed and the known stale `D:\CLIROProjects` test remained failed
- Live isolated backend on port 3002 returned status, system metrics, volumes, and 10 allowlisted applications

## Limitations

- Application discovery is limited to the fixed allowlist and visible Windows windows.
- Running-process discovery for a closed app is not guaranteed.
- File search does not read file content.
- Storage cleanup only reports recommendations; no deletion API exists.
- Workflows are predefined and cannot yet be assembled as arbitrary user-defined plans.
- Natural-language file search is bounded to deterministic project/Python examples.
- Screen coordinates and click/scroll automation remain unavailable.
- Desktop notifications and background closed-app scheduling remain outside this phase.

## Safe Usage

Open the Smart PC view from the command navigation. Select one approved search root, enter optional name/extension filters, and approve open/reveal actions explicitly. Launch/focus application controls remain allowlist-scoped. Close and workflow operations require confirmation.
