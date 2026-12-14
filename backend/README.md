# Backend

The backend is implemented in Python. `python/cliro_backend.py` is the API
server and listens on port 3001 by default.

Run the backend with `py -3 python/cliro_backend.py`. Install system
monitoring with `py -3 -m pip install -r requirements.txt`. Python tests run
with `py -3 -m unittest discover -s python`.

The backend loads environment variables from `backend/.env`. Existing process
environment variables take precedence. The frontend is never given backend
credentials.

## Local system information

`GET /api/status` reports live CPU, memory, storage, OS, and battery status.
Requests such as “show system status” or “tell me the laptop details” return
local OS readings directly instead of asking the language model to guess.
Values are marked unavailable if the operating system cannot provide them.

Supported current-fact requests use an explicit source. The Tamil Nadu Chief
Minister lookup reads the official Council of Ministers page. Unsupported
current or time-sensitive requests fail closed rather than being sent to
Ollama as if verified.

## User project workspace

`/api/projects` manages explicitly opened or created user project folders; the
CLIRO source tree is not pre-registered as a user project. The per-user
`LOCALAPPDATA/CLIRO/projects.json` file (or `~/.local/share/cliro/projects.json`
outside Windows) stores project metadata and execution status, but not source
code or credentials. Project creation requires an explicit confirmed request
and is restricted to the configured project workspace on E:.

New CLIRO-created projects use `E:\CLIROProjects`. Set `CLIRO_PROJECTS_ROOT`
to another directory on E: to choose a different trusted root; project
creation fails rather than falling back to another drive when E: is
unavailable. Project names and generated paths cannot select another drive or
escape that root, and an existing project is never overwritten.

The project generator uses the existing local Ollama provider and configured
model (default `qwen3:4b`). It first requests a structured architecture and
file plan, then generates bounded batches of complete file contents. Python
files are syntax-checked, all generated paths and non-empty contents are
validated, and every written file is read back for verification. Ollama,
validation, or write failures are returned as errors; the backend does not
silently replace failed AI output with starter or placeholder files. Project
creation requires a user-confirmed request, and generated code is never run
automatically. The Projects view streams generation stages and reports
populated files and available actions to open the result in Explorer or VS
Code.

Project inventory and file operations are limited to registered projects.
Advanced build/run, project modification, and execution approval workflows are
not available in this Python backend build.

## Local computer actions

CLIRO can launch a fixed allowlist of locally installed applications, including
Notepad, Calculator, File Explorer, Task Manager, Chrome, Edge, and VS Code.
It can open existing user folders and the configured CLIRO projects directory.
The model cannot choose executable paths. Multi-step typing/focus actions,
shell commands, process termination, arbitrary clicks, and destructive file
operations are not available through chat. The backend reports unsupported
actions instead of claiming they ran.
WhatsApp message dispatch is not integrated: send requests are returned as
unavailable actions before reaching a language model. The composer can open a
prefilled chat link, but users must review and send messages in WhatsApp.

## Language provider selection

Ollama remains the default general-conversation provider and uses
`qwen3:4b` by default. Set
`OPENAI_API_KEY` in the backend environment and choose **OpenAI** in CLIRO
Settings to route general chat to OpenAI; `OPENAI_MODEL` optionally selects
the model (default `gpt-4o-mini`). `OPENAI_API_KEY` is read only by the
backend and is never returned by an API endpoint or sent to the frontend.
Without the key, an OpenAI preference safely resolves to Ollama. Local system
information is collected before language-provider selection; unsupported
current facts are not presented as verified in this build.

Ordinary chat history is stored in the browser's local storage (up to 40 recent
messages) and shown in the History view. The active chat displays only the
latest question and response. Up to 20 recent turns are sent as separate
user/assistant messages when the latest prompt refers to earlier context;
standalone questions omit unrelated turns. The **New session** action clears
the saved conversation. Ollama keeps this context local; selecting OpenAI sends
it to OpenAI with the current prompt. History is not forwarded to legacy routes
or used to authorize computer actions.

The chat stream returns a sanitized final answer and structured activity-stage
events. Ollama output is buffered until complete; tagged reasoning and detected
untagged internal narration are withheld rather than exposed. Activity events
reflect actual request, permission, source, project, application, provider, and
response execution; no simulated progress timers are used. Ollama is asked for a
schema-constrained JSON answer and only its `answer` field is shown. If a
provider's first output is rejected as internal narration, CLIRO retries once
with a concise final-answer instruction before reporting an error.

## Project workspace

The Python backend supports opening an explicitly selected directory, creating
starter projects, listing/scanning registered projects, reading bounded
non-sensitive files, syntax-checking Python files, and asking Ollama/OpenAI
questions using bounded source context. Generated folders, symlinks, and
sensitive filenames are excluded from project views and model context.

Project execution/build, VS Code workspace trust, project patch approval, and
image generation are not implemented in the current Python backend. The UI
will receive an explicit unavailable response rather than reporting false
success. These routes must be ported and validated before those features can be
considered supported.
