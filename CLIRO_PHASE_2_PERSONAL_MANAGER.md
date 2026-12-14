# CLIRO Phase 2: Personal Manager

## Architecture

Phase 2 adds a separate personal-manager subsystem to the active Python backend. It does not use or overwrite the Phase 1 Personal Memory store.

- `backend/python/personal_manager.py`: task, reminder, study-session, filtering, due-date, timezone, and atomic JSON storage logic.
- `backend/python/cliro_backend.py`: Personal Manager HTTP routes and deterministic AI chat actions.
- `frontend/src/PersonalManager.tsx`: task dashboard, reminder panel, daily overview, and study-session UI.
- `frontend/src/command-center.css`: compact styling that extends the existing CLIRO 2060 design system.

No database or external scheduling package was added.

## Storage

Personal Manager data is stored separately at:

- Windows: `%LOCALAPPDATA%\CLIRO\personal_manager.json`
- Other platforms: `~/.local/share/cliro/personal_manager.json`

The store contains versioned `tasks`, `reminders`, and `studySessions` arrays. Writes use a temporary `.tmp` file and `os.replace`. Invalid or corrupt JSON is detected and is not silently overwritten. Personal Manager operations are rejected while the file is marked corrupted.

Each task contains:

- `id`
- `title`
- `description`
- `status`: `pending` or `completed`
- `priority`: `low`, `medium`, or `high`
- `createdAt`
- optional `dueDate`

Each reminder contains:

- `id`
- `title`
- `description`
- `remindAt`
- `status`
- `createdAt`
- `notifiedAt` after first detection

Each study session contains:

- `id`
- `subject`
- `topic`
- `plannedDate`
- `startTime`
- `durationMinutes`
- `status`

## APIs

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/manager/status` | Summary counts, progress, timezone, and corruption status |
| GET | `/api/manager/tasks?status=&priority=` | Filtered task list |
| POST | `/api/manager/tasks` | Create a task |
| PATCH/PUT | `/api/manager/tasks/:id` | Edit or complete/reopen a task |
| DELETE | `/api/manager/tasks/:id` | Delete a task |
| GET | `/api/manager/reminders` | List reminders |
| POST | `/api/manager/reminders` | Create a reminder |
| PATCH/PUT | `/api/manager/reminders/:id` | Edit or complete/reopen a reminder |
| DELETE | `/api/manager/reminders/:id` | Delete a reminder |
| GET | `/api/manager/reminders/due` | Detect and acknowledge due reminders once |
| GET | `/api/manager/study` | List study sessions |
| POST | `/api/manager/study` | Create a study session |
| PATCH/PUT | `/api/manager/study/:id` | Edit or complete/reopen a study session |
| DELETE | `/api/manager/study/:id` | Delete a study session |
| GET | `/api/manager/daily` | Today's tasks, schedule, overdue tasks, and progress |

Existing Phase 1 memory endpoints and existing chat/project/system endpoints remain unchanged.

## Scheduling and Notifications

Reminders use ISO-8601 local-time values and are stored with timezone offsets when created. Due checks use the system local timezone and safely handle missed/overdue reminders.

After a reminder is acknowledged once, `notifiedAt` prevents duplicate in-app notifications. Reopening or completed status prevents repeated due notifications.

CLIRO currently provides **in-app reminder detection only while the backend and frontend are running**. It does not claim OS scheduling or notifications while CLIRO is closed. Desktop notification APIs and OS permissions were not added.

The frontend polls the due-reminder endpoint every 15 seconds and shows an in-app status notice. Missed reminders are detected as soon as CLIRO is running again.

## Daily and Study Planning

The daily overview includes:

- Today's due tasks
- Pending tasks
- Completed tasks
- Overdue tasks
- Today's study sessions
- Completed-task progress percentage

Study sessions are user-defined. CLIRO does not create a fixed academic schedule.

## AI Integration

The existing `POST /api/ai/chat` route understands:

- `Create a task to complete my project`
- `Show my pending tasks`
- `Show my completed tasks`
- `Show my overdue tasks`
- `What should I work on today?`
- `Mark <task title> as completed`
- `Remind me to <activity> at HH:MM`

Manager actions only run for explicit create, mark-completed, and reminder requests. General model calls remain separate and use Ollama/OpenAI provider selection. Relevant Phase 1 personal memory is still retrieved only under existing memory and cloud-sharing rules.

## Frontend Integration

A Personal Manager navigation entry opens the new dashboard. The dashboard reuses existing workspace panels and action styles and includes:

- Progress cards
- Task creation and filtering
- Task completion/reopen and deletion
- Reminder creation and completion/reopen/deletion
- Daily task and study schedule overview
- Study-session creation, completion/reopen, and deletion
- In-app due-reminder status

The holographic command-center shell is unchanged.

## Tests

New unit coverage includes:

- Task CRUD and completion
- Priority/status filtering
- Due and overdue tasks
- Reminder CRUD and due detection
- Duplicate notification prevention
- Missed/future reminder behavior
- Timezone offset handling
- Invalid reminder/task/study input
- Study-session CRUD
- Corrupted-storage protection
- Persistent storage
- Progress calculations
- Atomic JSON writes
- Gateway task/study/daily API coverage

Existing Phase 1 memory tests and chat/provider tests remain in the complete Python suite.

Verified results:

- 14 focused Personal Manager tests passed
- Complete Python suite: 132 passed
- Frontend production build: passed
- Frontend lint: no errors; existing React warnings plus one PersonalManager effect warning
- Frontend Node suite: 37 passed and the same known stale `D:\CLIROProjects` test remained failed
- Gateway CRUD/daily tests passed in the Python suite
- Live port 3001 remained occupied by an earlier backend process, so new live routes could not be smoke-tested without replacing a shared process

## Limitations

- Reminder delivery works only while CLIRO is running.
- There is no operating-system notification implementation.
- Browser refresh or frontend closure does not independently trigger reminders; the backend polling detection begins when CLIRO is running.
- Task editing is supported through API and task status controls; the UI currently uses inline controls for completion and deletion rather than a separate title editor.
- Reminder/study title edits are supported by API but are not all exposed as separate edit forms in the initial UI.
- Personal Manager is local-only and is not synchronized across devices.

## Future Improvements

- Desktop notifications with explicit user permission
- OS background scheduler/Windows Task Scheduler integration
- Full reminder and study-session edit forms
- Calendar/week view
- Recurring tasks and reminders
- Semantic natural-language date parsing
