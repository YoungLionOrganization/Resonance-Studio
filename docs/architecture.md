# Architecture

Resonance Studio is a native desktop client for local inference. The first
backend is ACE-Step. The goal is independence from a particular operating
system, GPU vendor, model installation path, and GUI service, not a
premature rewrite of the model implementation.

## Current boundaries

- `src/workspace.cpp`: editor, shell, menus, layout and workspace state.
- `src/workspace_settings.cpp`: engine settings and runtime preferences.
- `src/workspace_queue.cpp` connects queue controls and status displays to the controller and checks local session permissions.
- `src/generation_request.*` validates project snapshots, derives effective parameters and resolves the ACE worker command and environment.
- `src/generation_controller.*` owns the Qt Core queue, job records, QProcess, event validation and per-job diagnostics.
- `src/workspace_library.cpp`: history, audio library and playback integration.
- `src/runtime_paths.*`: relocatable worker and configured interpreter discovery.
- `src/hardware_monitor.*`: OS memory status and optional NVIDIA status.
- `src/local_session.h` and `src/cli.cpp`: user-local JSON Lines IPC transport and native `resonance-cli` client.
- `mcp/resonance_mcp.py`: zero-dependency MCP stdio JSON-RPC 2.0 bridge over `resonance-cli`.
- `backends/ace_step/local_worker.py`: ACE request execution and orchestration.
- `backends/ace_step/wire.py`: model-independent UTF-8 JSON Lines transport and worker shutdown.
- `backends/ace_step/ace_compat.py`: checkout binding, upstream call signatures and result validation.
- `backends/ace_step/hardware.py`: checkpoint sizing, memory budgets, pure policy selection, cold candidate selection and retry profile construction.
- `backends/ace_step/system_probe.py`: platform-specific host memory measurements.
- `backends/ace_step/component_lifecycle.py`, `streaming.py`,
  `lm_loading.py`, `sequential.py`: ACE-specific inference mechanisms.
- `backends/ace_step/audio_code_cache.py`: batch-scoped latent reuse.
- `backends/ace_step/audio_codec.py`: experimental ACE-specific selective quantizer/detokenizer loading.
- `backends/ace_step/stage_metrics.py` and `cuda_audit.py`: measurements
  and verification, not model selection.

Each Studio session has one generation controller. Desktop and headless
automation submit snapshots to the same queue. Priority is scheduling
metadata outside the immutable worker request. Dispatch selects the highest
waiting priority, preserving submission order for ties. A change never
interrupts an active job. History remains in submission order. The controller resolves
the worker at dispatch time and publishes state, progress and audio via
Qt signals. Workspace owns the editor, history and playback. The
headless application still creates a hidden Workspace. The controller
can run with QCoreApplication alone. Python owns model initialization
and tensor execution.
Only JSON messages and file paths cross the process boundary. Do not
introduce a web service for local work.

## Process contract

A single pending command per worker; newline-delimited UTF-8 JSON.
The Python worker accepts requests up to 1 MiB and emits events up to
8 MiB, including the final LF in both limits. Oversized requests are
discarded through LF. Invalid UTF-8 and incomplete lines produce an error
without dispatch. Oversized results produce an error instead of partial
JSON. Protocol error messages are capped at 4096 characters. This cap
does not apply to stderr tracebacks.

The Qt queue reads both channels in chunks of at most 16 KiB. It checks
the 8 MiB event limit before parsing complete lines and requires a final
LF. On invalid UTF-8, malformed JSON, invalid event shape or truncated
output, the queue pauses, fails the active job and stops its worker.
Resume the queue or retry the job to start a fresh process.

Per job, Qt displays up to 64 KiB of stderr and continues draining the
pipe. It limits displayed worker messages to 4096 UTF-16 units and
telemetry previews to 4096 bytes. Saved telemetry retains up to 8192
events and 8 MiB of compact event JSON. The diagnostics report sets
`event_limit_reached` when the count is reached or the next event would
exceed the byte budget. Report metadata and formatting add bytes.

Commands: `load`, `generate`, `sample`, `format`, `diagnose`, `shutdown`.
Events: `ready`, `status`, `log`, `progress`, `result`, `error`, plus
optional diagnostic events. Waiting jobs retain their request snapshots.

The desktop waits for one process-level `ready` with numeric
`protocol_version: 1` and no `request_id`. The original v1 handshake
may omit `capabilities`. If present, it must be an object mapping
nonblank names to booleans with both `generate` and `request_id` true.
Incompatible handshakes pause the queue and prompt the user to reinstall
matching application and backend versions.

For requests with
a nonempty string `id` (up to 256 UTF-8 bytes), the worker echoes it as
`request_id` on every job event, including errors. Standalone commands
without an ID retain their original event shape. The Python adapter
uses the current request context. Deferred callbacks must carry that
context to preserve attribution. Runtime callbacks outside any request
context are ignored.

The desktop requires a matching `request_id` after the handshake. It
ignores late events from a different job. A missing ID during an active
job fails the job and stops the worker, so deploy the desktop and worker
together. Each process launch owns a separate QProcess and a local
generation counter. The counter stays constant across jobs on a warm
worker. Qt checks it on callbacks and checks job ownership again after
signals that can replace the active job. Shutdown ignores late callbacks.
Raw stderr remains a process diagnostic channel.

Restart on interpreter or repository changes; the worker rejects switching ACE
checkouts in an existing process because Python's imported modules cannot be
safely hot-swapped. Cancelling terminates the worker, not other applications. The wire keys remain stable and
language-neutral. A future independent backend must implement this
contract; do not create a speculative registry or second backend.

The desktop looks for `local_worker.py` relative to the executable
directory in the following order.

1. `backends/ace_step` in a developer build
2. `../share/resonance-studio/backends/ace_step` in a staged install
3. `../Resources/backends/ace_step` in a macOS application bundle

Set `RESONANCE_WORKER_DIR` to the directory containing `local_worker.py`
to use only that directory. An invalid override stops lookup. Worker
and Python paths support a leading `~/` and ignore outer whitespace.
Spaces and Unicode characters inside the path are preserved.

The configured Python executable or environment takes priority over
discovered interpreters. A saved path that no longer resolves stays
visible in Runtime setup. Select a replacement and check it before use.

## Limits

ACE-Step and its Python environment remain runtime dependencies. Its
private model hooks remain an adapter compatibility risk. CUDA inference
is physically qualified only for the reported combinations. CPU is an
existing route, not evidence of acceptable speed. Apple Metal/MPS,
AMD ROCm, Intel accelerators and packaged runtime provisioning are not
qualified by this refactor. Windows and macOS CI target compilation and
backend contract tests, not actual audio inference.

See [runtime priorities](runtime-priorities.md) for measured results,
open work and release blockers.

Cold diagnosis and execution use the same candidate selection function and
resource snapshot; execution retains compatible warm caches when admission
allows. A diagnostic plan is not a reservation or guarantee of later fit.

The [editing contracts](../ARCHITECTURE.md#250-audio-project-and-edit-transactions) describe feature work. The [support matrix](delivery.md) separates released behavior from proposed capabilities.
