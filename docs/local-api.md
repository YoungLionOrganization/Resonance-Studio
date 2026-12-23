# Local session API (development preview)

The opt-in native local transport connects other programs to the existing
YoungLion Resonance Studio GUI. It does not launch a model, start HTTP, or
open a network port. The GUI and automation share the same queue and
production worker. Closing the GUI ends this session.

## Start and use

From a normal build directory:

```sh
./build/resonance-studio --automation
./build/resonance-cli status
./build/resonance-cli capabilities
./build/resonance-cli models list
./build/resonance-cli models info acestep-v15-turbo
./build/resonance-cli hardware
./build/resonance-cli queue list
```

To allow generation, restart the GUI explicitly with:

```sh
./build/resonance-studio --automation-generate
```

Add `--headless` with any `--automation*` flag to run the local session without
showing the desktop window (for CLI/MCP-driven local runs; `--headless` without
`--automation*` exits with code 2). Add `--automation-control` to allow targeted cancellation, retry and queue
pause/resume, and `--automation-results` to allow result, diagnostics and
library query access. Each flag is opt-in. Retry and resume also require generation permission. All processes under the same
OS user share the enabled permissions; these are not per-client grants.

From a second terminal while the GUI is running:

```sh
./build/resonance-cli generate '{"prompt":"Cinematic synthwave","duration":15,"instrumental":true,"model":"acestep-v15-turbo","seed":42,"idempotency_key":"example-unique-key"}'
./build/resonance-cli job status JOB_ID
./build/resonance-cli job result JOB_ID
./build/resonance-cli call job.priority '{"job_id":"JOB_ID","priority":1}'
./build/resonance-cli job cancel JOB_ID
./build/resonance-cli job retry JOB_ID
./build/resonance-cli job diagnostics JOB_ID
./build/resonance-cli --timeout 600 job wait JOB_ID
./build/resonance-cli --timeout 600 job watch JOB_ID
./build/resonance-cli queue pause
./build/resonance-cli queue resume
./build/resonance-cli library list
./build/resonance-cli call queue.list '{"offset":0}'
```

CLI returns JSON to stdout; exit 0 means the method succeeded, not that an
accepted job completed. Exit 2 indicates invalid CLI input, 3 connection or
response error, 4 API error. For wait/watch only, exit 5 means failed or
cancelled job and exit 6 means timeout; exit 0 means completed. Wait outputs
one terminal JSON response. Watch emits JSON Lines only when job status or
progress changes. The CLI polls at 500 ms intervals, defaults to a 1800-second
timeout (1–86400 allowed) and does not cancel jobs on timeout or disconnection.
No automatic retry of generation: a connection
failure may occur after acceptance. Repeat the same request with the same
explicit idempotency key, or query the queue before resubmitting.
No session starts automatically. Read-only automation cannot submit jobs.
Both modes grant their respective access to processes running as the same
local OS user; they do not isolate mutually untrusted apps under that user.

## Version 1 wire contract

One UTF-8 JSON object terminated by LF per connection. A client connects,
writes one request, reads through the response LF, then closes the
connection. The server enforces a deadline even if a client keeps its
connection open. Max frame including LF: 64 KiB. Request IDs are strings,
1–128 characters. Example:

```json
{"version":1,"id":"example","method":"status","params":{}}
```

Example response:

```json
{"version":1,"id":"example","result":{"paused":false,"pending":0,"active_job_id":"","worker_running":false}}
```

Errors contain an error object with code and message instead of result.
Common errors: invalid_request, unsupported_version, message_too_large,
response_too_large, invalid_params, permission_denied, unknown_method,
queue_full, invalid_model, generation_rejected, job_not_found, session_closing,
job_not_finished, invalid_job_state, idempotency_conflict, idempotency_capacity.
The request ID is correlation only. Generation optionally takes a separate
idempotency_key (1–128 characters). Repeating the same JSON parameters with
the same key returns the original job ID and replayed=true, even when
the job is already terminal. Different parameters with the same key are
rejected. Keys are session-local and bounded to 4096; no automatic eviction.
The server limits simultaneous connections and disconnects idle clients.

| Method | Parameters / result |
| --- | --- |
| capabilities | Available methods, protocol, generation/control/results permissions |
| status | Queue counts, active job ID, paused/worker state |
| hardware.status | Cached RAM/swap/NVIDIA GPU sample, UTC timestamp and age; null for unavailable values; no synchronous probe |
| models.list | Known DiT directories and model defaults; not checkpoint integrity proof |
| models.info | model_id; inspect installation, completeness, size, tensor count, dtypes and DiT defaults; rejects unknown/unsafe IDs |
| library.list | Optional offset, limit (1–100, default 50), query; compact metadata and canonical paths for existing files; results permission required |
| queue.list | Optional integer offset; up to 100 session rows, total, next_offset |
| queue.pause | No parameters; prevent new jobs from starting, without stopping active inference; control permission |
| queue.resume | No parameters; resume pending jobs; control and generation permissions |
| job.status | job_id; state, model, progress, optional retry_of |
| job.result | job_id; terminal state and output paths; results permission required |
| job.diagnostics | job_id; terminal state, available flag and canonical path to successfully written diagnostics, if still present; results permission required |
| job.dependency | job_id and depends_on (earlier job ID, empty string clears). Waiting jobs only. Requires control permission. |
| job.priority | job_id and integer priority (-1 low, 0 normal, 1 high). Waiting jobs only. Requires control permission. |
| job.cancel | job_id; cancel only that waiting/running job; control permission |
| job.retry | job_id; retry a failed/cancelled job, new ID and retry_of; control and generation permissions |
| generate | prompt, integer duration 10–600, optional model/title/lyrics/instrumental/seed/idempotency_key; accepted, job_id and replayed |

Generation supports new music only. Defaults are model-specific steps/CFG/
shift and the configured engine profile, batch 1, WAV, no LM thinking, and
instrumental unless specified. The GUI draft is not modified. Source paths,
output overrides, shell commands and engine overrides are not accepted.
The existing worker checks model availability and memory admission. Jobs
can still be rejected or fail after acceptance. Results appear in the GUI
Library. Job records are independent of table contents; retries append a new
record and retain the previous ID. Results expose only canonical file paths
within the job output directory, not file contents. Active cancellation
pauses the queue, while cancelling a waiting job leaves other jobs alone.
External retry preserves the paused state; resume is explicit through the GUI
or authorized CLI. Admission and emergency memory protection are unchanged.
Records and keys are in memory, not a durable history across restarts.
Events, finer scopes and durable history remain later milestones.

## MCP stdio bridge

`mcp/resonance_mcp.py` is a zero-dependency Python 3 stdio JSON-RPC 2.0 adapter
that exposes 15 typed tools (`studio_status`, `studio_capabilities`,
`studio_hardware`, `studio_models_list`, `studio_models_info`,
`studio_queue_list`, `studio_job_status`, `studio_job_result`,
`studio_job_diagnostics`, `studio_job_cancel`, `studio_job_retry`,
`studio_queue_pause`, `studio_queue_resume`, `studio_library_list`,
`studio_generate`) backed by `resonance-cli`.

Example MCP host entry:

```json
{
  "mcpServers": {
    "resonance-studio": {
      "command": "python3",
      "args": ["/path/to/resonance-studio/share/resonance-studio/mcp/resonance_mcp.py"]
    }
  }
}
```

Set `RESONANCE_CLI` if `resonance-cli` is not on `PATH` or next to the
installed prefix. Stdout emits JSON-RPC 2.0 lines only; Studio must be started
explicitly with the desired `--automation*` flags (and optionally `--headless`).

## Endpoint

Qt local socket; Unix-domain socket on Linux/macOS and local named pipe on
Windows. On Unix the endpoint is `younglion-resonance-<uid>/session.sock`
under Qt's temp directory. The parent must be owned by the current UID and
deny group/other access. On Windows the pipe name is
`younglion-resonance-<first 32 hex chars of SHA-256 of AppLocalDataLocation>`.
Use the same OS user and environment as the GUI. The private directory on
Unix and Qt's `UserAccessOption` on Windows restrict endpoint access. An
exclusive session lock prevents duplicate Studio sessions. On Unix, with
the lock held, Studio removes a stale socket only after checking its owner
and identity and getting a connection refusal. Startup reports an error
if the endpoint is live, changes during the check, or has an unexpected type.

The native CLI can be used as a language-neutral subprocess adapter before
native language bindings exist. Example Python:

```python
import json
import subprocess

reply = subprocess.run(
    ["resonance-cli", "status"],
    check=True, capture_output=True, text=True,
)
print(json.loads(reply.stdout)["result"])
```

Native transport tests use real local sockets. The `cli_read_only`,
`cli_generation`, `cli_control` and `cli_headless` CTest cases run the CLI executable
against Studio with isolated settings and a paused queue. They exercise
permission decisions, windowless `--headless` startup, job acceptance, idempotent replay, targeted cancellation,
retry ancestry, result and diagnostics retrieval from simulated worker events,
queue controls, hardware sample availability, wait/watch terminal outcomes and
timeout behavior, the shared queue, draft preservation and session shutdown.
End-to-end headless + CLI + MCP physical generation was verified on Linux
(RTX 5060, `acestep-v15-turbo`, 15 s 48 kHz stereo WAV); Windows/macOS real
inference and OS security audits remain open.

MCP transport bounds each JSONL request at 64 KiB and tool arguments at 12 KiB UTF-8 for native CLI safety, validates JSON-RPC IDs and declared argument types/ranges, and requires initialize + notifications/initialized before tool access. Invalid requests are rejected before spawning the CLI; permissions are still enforced by the native local session.
