# API reference

FastAPI app: `app.main:app`. Routes have **no global prefix**. Interactive docs: **`/docs`** (Swagger), **`/redoc`**, **`/openapi.json`**.

Base URL in examples: `http://127.0.0.1:8000` (adjust host/port as needed).

---

## Health

| Method | Path      | Description      |
|--------|-----------|------------------|
| **GET** | `/health` | Liveness check. |

**Response** (`HealthResponse`): `{ "status": "ok" }`

### Example

```bash
curl -s http://127.0.0.1:8000/health
```

```json
{ "status": "ok" }
```

---

## Screenshot

| Method | Path          | Description |
|--------|---------------|-------------|
| **GET** | `/screenshot` | Full-screen capture; response body is raw image bytes. |

**Query**

| Name     | Default | Description |
|----------|---------|-------------|
| `format` | `png`   | `png` (lossless) or `jpeg`. |

**Response:** `image/png` or `image/jpeg`. On failure (no display, headless, permission): **503** JSON `{"detail": "..."}`.

Requires a graphical session (`DISPLAY` for X11, etc.) and `pyautogui` able to access the screen (same constraints as Cursor automation).

### Example

```bash
curl -s -o screen.png "http://127.0.0.1:8000/screenshot?format=png"
```

---

## Shell (stateful session)

One process-wide `ShellController` holds a single shell session (cwd and command execution).

| Method | Path               | Description                                      |
|--------|--------------------|--------------------------------------------------|
| **GET** | `/state`           | Current working directory of the session.      |
| **POST** | `/execute`        | Run a shell command in that session (`cd` persists). |
| **POST** | `/session/reset`  | Replace the session with a fresh one (new cwd).  |

### GET `/state`

**Response** (`SessionStateResponse`): `{ "cwd": "<string>" }`

#### Example

```bash
curl -s http://127.0.0.1:8000/state
```

```json
{ "cwd": "/home/atulitgaur/cursor_from_phone/backend" }
```

### POST `/execute`

**Body** (`ExecuteRequest`):

| Field     | Type   | Notes |
|-----------|--------|--------|
| `command` | string | Required, min length 1. Examples: `cd /path`, `mkdir x`, `jarvis ...`. |

**Response** (`CommandResult`):

| Field        | Type           | Notes |
|--------------|----------------|--------|
| `cwd`        | string         | Cwd after the command. |
| `stdout`     | string         | |
| `stderr`     | string         | |
| `exit_code`  | int            | |
| `error`      | string \| null | |
| `jarvis`     | object \| null | If the command **starts with** `jarvis`, stdout JSON may be parsed into `JarvisAttachment` (`parsed`, `raw`, `parse_error`). |

**Shell behavior (Linux/macOS):** Commands run with `shell=True` using **`/bin/bash`** by default (not POSIX `sh` / `dash`), so **`source`**, `[[ … ]]`, and other bash syntax work. Override the binary with env **`API_SHELL_EXECUTABLE`** (e.g. `/usr/bin/zsh`). If **`python3`** is “not found”, the API process inherits the same **`PATH`** as the server (uvicorn). Fix by starting the server from a shell where `python3` works, or set `PATH` in the service/unit that launches uvicorn, or call the interpreter by full path (e.g. `/usr/bin/python3` or your venv’s `python`).

#### Examples

Change directory (session cwd updates; later `/run` without `root` uses this cwd):

```bash
curl -s -X POST http://127.0.0.1:8000/execute \
  -H "Content-Type: application/json" \
  -d '{"command": "cd /home/atulitgaur/cursor_from_phone/backend"}'
```

```json
{
  "cwd": "/home/atulitgaur/cursor_from_phone/backend",
  "stdout": "",
  "stderr": "",
  "exit_code": 0,
  "error": null,
  "jarvis": null
}
```

Run a command and capture stdout:

```bash
curl -s -X POST http://127.0.0.1:8000/execute \
  -H "Content-Type: application/json" \
  -d '{"command": "pwd && echo hello"}'
```

```json
{
  "cwd": "/home/atulitgaur/cursor_from_phone/backend",
  "stdout": "/home/atulitgaur/cursor_from_phone/backend\nhello\n",
  "stderr": "",
  "exit_code": 0,
  "error": null,
  "jarvis": null
}
```

### POST `/session/reset`

**Response** (`SessionResetResponse`): `{ "cwd": "<string>", "reset": true }`

#### Example

```bash
curl -s -X POST http://127.0.0.1:8000/session/reset
```

```json
{
  "cwd": "/home/atulitgaur",
  "reset": true
}
```

---

## Run (Cursor + workspace)

| Method        | Path       | Description |
|---------------|------------|-------------|
| **POST**      | `/run`     | Send prompt to Cursor, wait for disk quiescence, return `RunResponse`. |
| **WebSocket** | `/ws/run`  | Same pipeline with JSON messages (progress + final result). |

Requires a graphical session and Cursor automation (see app code). For long runs, prefer **`/ws/run`** for progress events.

### Request body (`RunRequest`)

Same for POST `/run` and the **first** WebSocket message.

| Field                         | Type    | Default | Notes |
|-------------------------------|---------|---------|--------|
| `prompt`                      | string  | required | Sent to Cursor (paste + Enter). Min length 1. |
| `root`                        | string \| null | `null` | Project directory. **Omit or null** → use **shell session cwd** (same as `GET /state`, set with `cd` via `/execute`). |
| `poll_interval_seconds`       | float   | `5`     | 1–120. Seconds between filesystem snapshots while waiting. |
| `consecutive_quiet_polls`     | int     | `5`     | 1–50. Stop after this many polls in a row with **no change vs previous poll**. |
| `require_change_from_baseline` | bool | `false` | If `true`, do not finish until the tree differs from the **pre-prompt snapshot** at least once (can wait indefinitely if nothing writes). |
| `prompt_retries`              | int     | `3`     | 1–10. Retries for sending the prompt to Cursor. |

### POST `/run`

**Errors:** `400` with `detail` string if validation fails (e.g. `root` is not an existing directory).

**Response** (`RunResponse`):

| Field | Notes |
|-------|--------|
| `root` | Resolved project path. |
| `prompt` | Echo of the prompt. |
| `cursor_send_ok` | Whether Cursor automation reported success. |
| `cursor_send_detail` | Optional detail string. |
| `baseline_files_captured` | Count of text files in the pre-prompt snapshot. |
| `changes` | `WorkspaceChanges` (see below). |
| `quiescence_polls` | Poll intervals before quiescence ended. |
| `quiescence_seen_change_from_baseline` | Whether any snapshot differed from the pre-prompt baseline before stop. |

### `WorkspaceChanges`

| Field | Notes |
|-------|--------|
| `has_git` | Whether `.git` exists under `root`. |
| `git_diff` | `git diff HEAD` text if git repo (else may be null). |
| `git_status_short` | `git status --short` if git repo. |
| `git_error` | Optional git error string. |
| `snapshot` | `SnapshotDiffBundle` or null: `created`, `deleted`, `modified` (each modified entry has `path` + `unified_diff`). Non-git trees rely on this snapshot diff. |

#### Example: minimal `POST /run` (uses session cwd)

Set cwd first, then run (same pattern as `scripts/ws_run_client.js`):

```bash
curl -s -X POST http://127.0.0.1:8000/execute \
  -H "Content-Type: application/json" \
  -d '{"command": "cd /home/atulitgaur/cursor_from_phone/backend"}'

curl -s -X POST http://127.0.0.1:8000/run \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "add a hello.py that prints hello world",
    "poll_interval_seconds": 5,
    "consecutive_quiet_polls": 5,
    "prompt_retries": 3
  }'
```

#### Example: explicit `root`

```bash
curl -s -X POST http://127.0.0.1:8000/run \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "refactor the README",
    "root": "/home/atulitgaur/cursor_from_phone/backend",
    "poll_interval_seconds": 5,
    "consecutive_quiet_polls": 5
  }'
```

#### Example: truncated `RunResponse` (non-git repo, snapshot diff)

```json
{
  "root": "/home/atulitgaur/cursor_from_phone/backend",
  "prompt": "write a python file for multiples of 10",
  "cursor_send_ok": true,
  "cursor_send_detail": null,
  "baseline_files_captured": 30,
  "changes": {
    "has_git": false,
    "git_diff": null,
    "git_status_short": null,
    "git_error": null,
    "snapshot": {
      "created": ["multiples_of_10.py"],
      "deleted": [],
      "modified": []
    }
  },
  "quiescence_polls": 11,
  "quiescence_seen_change_from_baseline": true
}
```

#### Example: error (bad `root`)

```bash
curl -s -w "\nHTTP %{http_code}\n" -X POST http://127.0.0.1:8000/run \
  -H "Content-Type: application/json" \
  -d '{"prompt": "x", "root": "/no/such/path"}'
```

```json
{
  "detail": "root is not an existing directory: /no/such/path. Omit root to use the shell session cwd, or pass a valid path."
}
```

---

## WebSocket `/ws/run`

1. Client connects; server accepts.
2. Client sends **one** JSON object (same shape as `RunRequest`).
3. Server messages (JSON):

| `type`     | Payload | Meaning |
|------------|---------|---------|
| `started`  | `root`, `hint` | Run accepted; `root` is resolved path. |
| `progress` | `poll`, `stable_count`, `seen_change_from_baseline`, `delta_from_baseline`, … | Quiescence ticks. Baseline is **fixed** (pre-prompt). `stable_count` counts consecutive polls with **no change vs previous poll**. `delta_from_baseline` summarizes paths vs baseline (lists may be truncated; see `paths_truncated`). |
| `done`     | `result` | Full `RunResponse` (same as POST `/run`). |
| `error`    | `detail` | Invalid body, bad `root`, or server error. |

Then the socket closes. If the connection drops with WebSocket close **1012**, a common cause is **uvicorn `--reload`** restarting the worker; run without reload for stable long-lived WebSocket tests.

### Example messages (server → client)

**Started**

```json
{
  "type": "started",
  "root": "/home/atulitgaur/cursor_from_phone/backend",
  "hint": "If the socket drops with code 1012, avoid uvicorn --reload (file saves restart the worker). Use: uvicorn app.main:app --host 127.0.0.1 --port 8000"
}
```

**Progress** (shape varies; includes delta when implemented)

```json
{
  "type": "progress",
  "poll": 3,
  "stable_count": 2,
  "seen_change_from_baseline": true,
  "delta_from_baseline": {
    "created": ["multiples_of_10.py"],
    "deleted": [],
    "modified_paths": [],
    "counts": { "created": 1, "deleted": 0, "modified": 0 },
    "paths_truncated": false
  }
}
```

**Done**

```json
{
  "type": "done",
  "result": {
    "root": "/home/atulitgaur/cursor_from_phone/backend",
    "prompt": "write a python file for multiples of 10",
    "cursor_send_ok": true,
    "cursor_send_detail": null,
    "baseline_files_captured": 30,
    "changes": {
      "has_git": false,
      "git_diff": null,
      "git_status_short": null,
      "git_error": null,
      "snapshot": {
        "created": ["multiples_of_10.py"],
        "deleted": [],
        "modified": []
      }
    },
    "quiescence_polls": 11,
    "quiescence_seen_change_from_baseline": true
  }
}
```

**Error**

```json
{
  "type": "error",
  "detail": "invalid body: ..."
}
```

### Example: Node (`ws` package)

First message after connect must be the full `RunRequest` JSON:

```javascript
const WebSocket = require("ws");
const ws = new WebSocket("ws://127.0.0.1:8000/ws/run");

ws.on("open", () => {
  ws.send(
    JSON.stringify({
      prompt: "add a small README section",
      poll_interval_seconds: 5,
      consecutive_quiet_polls: 5,
      prompt_retries: 3,
    })
  );
});

ws.on("message", (data) => {
  console.log(JSON.parse(data.toString()));
});
```

Repo helper: `node scripts/ws_run_client.js [host:port]` (also `POST /execute` to set cwd first).

### Example: Python (`websockets`)

Requires `pip install websockets` (not a server dependency; only for this client snippet).

```python
import asyncio
import json
import websockets

async def main():
    uri = "ws://127.0.0.1:8000/ws/run"
    body = {
        "prompt": "create multiples_of_12.py",
        "poll_interval_seconds": 5,
        "consecutive_quiet_polls": 5,
        "prompt_retries": 3,
    }
    async with websockets.connect(uri) as ws:
        await ws.send(json.dumps(body))
        async for msg in ws:
            print(json.loads(msg))

asyncio.run(main())
```

### Example: `websocat` (CLI)

Send one JSON line after connect (adjust JSON to one line):

```bash
echo '{"prompt":"hello","poll_interval_seconds":5,"consecutive_quiet_polls":5,"prompt_retries":3}' \
  | websocat ws://127.0.0.1:8000/ws/run
```

---

## Typical flow (session cwd + run)

1. `POST /execute` with `"command": "cd /path/to/your/project"` so the shared shell session cwd matches the repo.
2. `GET /state` to confirm `cwd`.
3. `POST /run` with body **without** `root`, or open WebSocket `/ws/run` and send the same `RunRequest` without `root`.

---

## Operational notes

- **Concurrent runs:** Multiple clients are allowed; they share one shell session and one Cursor/keyboard target, so overlapping runs can interfere.
- **OpenAPI:** `GET /openapi.json` for the machine-readable spec.
