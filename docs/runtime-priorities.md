# Runtime priorities — persistent engineering ledger

Updated 2026-12-13. This is the handoff for every Resonance Studio development
conversation. Update evidence, not status labels based on speculation.

## RS-02 · direct DiT cache identity

On maintenance 42eb1d5, the controlled worker test
`test_direct_dit_ignores_unused_lm_selection` recorded four DiT initializations
for three direct jobs followed by one LM-enabled job. Only the unused LM
choice changed between the direct jobs. With inactive LM settings excluded
from the cache identity, the same fixture recorded two DiT initializations
and one LM initialization. Enabling the LM still requires a new load.
These are simulated loader calls on Debian 13. Actual checkpoint residency,
timings, memory peaks and audio remain pending under G01 and G02.

## Candidate handoff

[Main 31556c3](release-readiness.md) passed native setup and release validation on 2026-12-13. The current priority is a real checkpoint resume and first generation on hosted ACE v0.1.8, with matched CPU and RTX 5060 runs, device metrics and output verification. Hosted bootstrap and queue fixtures do not measure model execution.

## Measured baseline

Revision `d94a810`, ACE revision `f36ff660abc7b03aba2d88524f42638e2826793b`,
RTX 5060, PyTorch 2.10.0+cu128, 15 s Turbo + 1.7B LM, explicit
`unloading_lazy`, automatic placement and LM loader, checkpoint backing.

- Successful 48 kHz stereo WAV, 15 s, 41.867 s wall time; worker generation 35.819 s.
- 24/24 decoder blocks, 8 full forwards, 192 calls, 6 CUDA VAE decode calls.
- Peak sampled RSS 8.81 GiB, peak process swap 641 MiB, minimum available host RAM 6.28 GiB.
- Peak PyTorch allocated CUDA 3.55 GiB; request end 17.25 MiB.
- Device-wide sampled mean GPU utilization 15.56%; max 90%. Not kernel occupancy.
- LM load 16.889 s. Three DiT materializations; first two had zero decoder forwards.
- 22.51 GiB streamed decoder H2D and equal reported avoided return bytes.
- Deferred/released lifecycle evidence for DiT, text encoder, VAE, and LM release.
  Weak-reference evidence does not prove all aliased storage or page cache is gone.

Earlier timings were 79.82/65.00/56.20/53.74/48.89 s across different
profiles and initial conditions. These are not controlled benchmarks.
The user report validated this specific combination, not automatic lifecycle,
all tasks, long audio, repeated generation, other GPUs or desktop responsiveness.

## Portability and architecture progress

- `51b0718`, `3671df7`, `5d0cd6a`: procfs EOF parsing, explicit UTF-8 IPC,
  and platform-scoped allocator cleanup. `87e1ef9`: macOS runner update.
- CI run 48330342184: Linux and Windows each passed native build, 2 native
  tests, staged installation and 74 Python tests (1 skipped). macOS job
  was cancelled; no macOS build qualification yet. No physical inference
  was performed by that CI.
- `1c3838c`: separated model-independent wire transport; test malformed
  JSON, Unicode round trip, EOF and shutdown cleanup.
- `4e80507`: isolated ACE compatibility helpers and reject mixed checkout
  imports in a single worker process.
- `92678b5`: unified cold selection, diagnosis and retry profile construction;
  reevaluate lifecycle when fresh available RAM changes even if placement
  does not. Candidate selection cannot bypass explicit CUDA LM requirement.
- Combined CI run 48333815944 passed on Linux, Windows and macOS: native
  build, 2 native tests, staged installation, 81 Python tests, 1 skipped.
  No new physical inference was performed.
- `6386cb2`: batch-local exact-key audio-code latent reuse, limited to
  unloading_lazy; Linux and Windows CI passed 83 Python tests (1 skipped)
  and both native tests. Real checkpoint cache-hit evidence pending.
- `1e4d7e2`: opt-in Turbo BF16 CUDA codec split, selective safetensors
  tensor loading and exact native parity verification. No physical
  parity or single full DiT materialization verified yet.

## Physical codec qualification — 2026-12-09

Revision `d844872d`, ACE `f36ff660`, RTX 5060, PyTorch 2.10.0+cu128:
- One run was rejected before loading: available host RAM 8.131 GiB,
  required 8.139 GiB. Retain admission thresholds.
- A separate verify run admitted streaming and completed selective codec
  load/decode/release (32 tensors, 210,076,812 checkpoint bytes, no
  decoder materialization in the selective path). Exact parity failed:
  10,290 / 24,000 elements differed, max absolute difference 0.037109375.
  No diffusion/audio result or cache hit was verified.
- Verification now records native/split attention implementation and
  per-tensor fingerprints including nonpersistent buffers before exact
  output comparison. This is diagnostic only, not an inference fix or
  performance benchmark. Native remains default; do not run split-only
  qualification until exact parity passes on the same revision.

- Follow-up physical verification at `bcfc21e0`: 37/38 fingerprints
  matched, native and split attention both SDPA. The only mismatch was
  `quantizer:buffer:layers.0.implicit_codebook` (64000 x 6, BF16).
  Output differed in 13,343/24,000 elements; max absolute error 0.046875.
  The FSQ constructor now uses the native inference dtype with an
  exception-safe scoped default-dtype override, rather than constructing
  the derived codebook in FP32 and casting afterwards. This is a
  targeted candidate fix; require a new physical exact parity run.

- Physical verify run at `cffc3596`, same ACE revision and RTX 5060:
  passed exact latent parity and all 38/38 fingerprints (zero differences).
  Batch cache recorded one miss and one hit (48,000 bytes each).
  Valid 15 s stereo 48 kHz WAV; wall time 36.434 s, generation 30.460 s,
  peak CUDA allocation 3,815,822,336 bytes. Two full DiT materializations
  (one native reference and one diffusion), 24/24 decoder blocks, eight
  complete forwards and 24,166,465,536 H2D streamed bytes.
  Next qualify split-only with exactly one full DiT materialization.
  Do not treat verify-mode timing as a controlled performance benchmark.
- Physical split-only run at `9aabe7d6`, same ACE revision and RTX 5060:
  passed, exactly one full DiT materialization, one codec release and one
  cache miss/hit (48,000 bytes each). Valid 15 s stereo 48 kHz WAV;
  wall 36.447 s, generation 30.496 s, peak sampled RSS 8.194 GiB,
  peak sampled swap 0.721 GiB, peak CUDA allocation 3.554 GiB.
  All 24 decoder blocks, eight forwards, 192 calls, six VAE decode calls;
  H2D 24,166,465,536 bytes (22.51 GiB), unchanged from verify and baseline.
  Device-wide mean GPU utilization 15.28%, maximum 90%.
  LM load stage 15.028 s and LM generation 2.535 s; model context
  5.385 s, CUDA decoder audit 3.990 s. These are separate measured
  stages, not additive across nested timings.
  Compared to the earlier 41.867 s reference the observed wall time
  is 12.95% lower, but this is not a controlled comparison.
  The single-materialization milestone is qualified for this configuration;
  native remains the default pending broader qualification.
- Keep all physical verification outputs in the default `gpu-validation`
  directory; each run creates a unique timestamp/UUID subdirectory.

## Resource-efficiency gates

- Treat latency, peak sampled RSS, private/PSS memory, minimum available
  host RAM, swap pressure, process CPU time, physical storage I/O and
  H2D/D2H traffic as separate outcomes. Do not optimize latency at the
  cost of desktop responsiveness or by weakening admission reserves.
- Stage telemetry now records CPU seconds/average logical cores and
  Linux physical I/O bytes, minor/major faults and system swap-in/out
  page counters. Swap traffic is system-wide, not attributable to the
  worker. PSS/private memory is measured at stage boundaries only, not
  a peak. Nested stages overlap; do not sum their counters. Unknown
  metrics are omitted. Portable CPU time works without procfs; optional
  psutil provides memory details where supported. Avoid expensive full
  process memory queries on the periodic sampling path.
- Next obtain a resource baseline with the qualified split profile,
  then compare explicit direct_gpu LM to bf16_host with the same
  workload and reserves. Qualify actual peak memory and swap behavior
  before changing the automatic policy. GPU layer residency trades
  VRAM for reduced transfer; preserve activation/desktop headroom.

## Resource comparison — 2026-12-09

Physical runs at `7ad85c2a`, same ACE revision and RTX 5060, 15 s Turbo
split codec + 1.7B LM, one full DiT materialization in both:
- BF16 host: wall 39.746 s; LM load 16.814 s; peak sampled RSS 8.782 GiB;
  process swap 0.999 GiB; minimum available RAM 6.749 GiB; request CPU
  39.281 s; physical reads 9,800,372,224 bytes.
- Direct GPU: wall 35.688 s; LM load 13.076 s; peak sampled RSS 8.238 GiB;
  process swap 1.080 GiB; minimum available RAM 7.057 GiB; request CPU
  39.251 s; physical reads 9,180,790,784 bytes.
- Both peak CUDA allocation 3,815,822,336 bytes, streamed H2D
  24,166,465,536 bytes, 24 blocks / 8 forwards / 192 calls.
  Initial RAM and cache state differed. Do not default to direct GPU
  based on one pair, especially with increased swap. DiT materialization
  is the highest sampled RSS stage; LM loading remains a latency bottleneck.
- Experimental opt-in bounded GPU layer cache retains a prefix of frozen
  checkpoint-backed decoder blocks within one component context only.
  It reserves room for a regular streaming group and activation headroom,
  evicts on budget pressure and reports cache hits, saved H2D bytes,
  peak cache weight bytes and pressure evictions. Default remains zero.
  Validate tiny repeated-forward parity and real split-only generation
  with `--layer-cache-mib 1024 --placement stream`; use the default
  `gpu-validation` directory. Compare against cache disabled with
  otherwise identical settings. No real cache speed or memory claim yet.

## Physical GPU cache qualification — 2026-12-09

Revision `20dda8dd`, RTX 5060, 15 s Turbo + 1.7B LM, direct GPU LM,
split codec, unloading_lazy, stream placement, 1024 MiB cache.
- First run rejected at admission: usable VRAM 4.831 GiB vs required
  5 GiB for LM. Preserve desktop reserve and admission safeguards.
- Second run passed; 33.589 s wall, 28.053 s generation, one DiT
  materialization, 24 blocks / 8 forwards / 192 calls, 15 s 48 kHz
  stereo WAV. Tiny three-forward GPU cache parity also passed.
- Cached 8 blocks, 960.29 MiB, 56 hits, no pressure evictions.
  H2D 17,117,913,088 bytes vs uncached 24,166,465,536;
  avoided H2D 7,048,552,448 bytes (29.17%).
- Peak sampled RSS 8.215 GiB, process swap 522.39 MiB, peak CUDA
  allocation 3.551 GiB, minimum host available 7.468 GiB.
  Request CPU 37.056 s, physical reads 10,156,040,192 bytes.
  Device-wide peak 5662 MiB, mean utilization 17.12%.
  Initial RAM/cache state differs from previous runs; no controlled
  attribution of swap or disk changes. Cache remains opt-in.
- Next candidate: incremental host allocator reclaim every 512 MiB
  of exact checkpoint rebinding; avoid repeated full GC, retain exact
  weight comparisons and final cleanup. Report before/during/after
  rebind RSS, swap and host availability. This does not avoid the
  native initial DiT load or guarantee lower peak RSS. Verify using
  the same cache configuration and default gpu-validation directory.

## Marginal VRAM admission — 2026-12-09

Three physical attempts at `def6a721` with the same 1024 MiB cache
profile were rejected before loading. Host RAM was 9.116 / 10.207 /
9.971 GiB against 8.139 required. Usable VRAM was 4.698 / 4.865 /
4.889 GiB against 5.000 required for the 1.7B LM. The desktop reserve
was 0.606 GiB in all cases. No allocator-rebind or inference evidence.
The runtime now re-samples a marginal LM VRAM shortfall (up to 0.375
GiB) at 250 ms intervals for at most one second and recomputes the
cold plan from fresh RAM and VRAM readings. This never lowers admission
or changes model/precision. Persistent shortages remain rejected.
The reported LM placement now distinguishes direct GPU from host
offload. Re-run identical profile with sufficient available VRAM;
keep all output in gpu-validation. Direct GPU lazy loading, measured
LM workspace admission, and low-memory DiT loading remain open.

## Offline development batch — 2026-12-09

No new physical GPU evidence; preserve all previously qualified results.
- Studio now explains inactive DiT CFG for distilled Turbo and keeps LM
  CFG independent. Native workspace smoke test covers Turbo/SFT switching
  and preservation of saved project guidance values.
- Engine settings expose opt-in native/split/verify codec, bounded layer
  cache and CPU thread cap. Split requires compatible Adaptive
  unloading_lazy Turbo text2music; layer cache additionally requires
  explicit stream placement and checkpoint backing. Incompatible controls
  are disabled; effective job settings use native/zero without overwriting
  saved GPU preferences. The queue rejects unsupported codec tasks. Native codec and zero cache remain defaults.
- Optional CPU thread cap is scoped to one serialized PyTorch inference
  attempt, limited by process affinity and the existing intra-op pool;
  restores prior value even on failure. Zero preserves default. No claim
  of OS-wide CPU limit, inter-op/BLAS limit, or improved performance.
- Marginal VRAM re-sampling also applies at sequential and component
  execution boundaries; thresholds and desktop reserves unchanged.
- Validation supports `--cpu-threads N` and `--repeat N` (1–10).
  Every repetition starts a new worker; OS page cache is NOT flushed.
  Report includes successful-run min/median/max, sample counts and
  failures, with unknown metrics omitted and nested stages not summed.
  Default gpu-validation root and single-run directory names unchanged.
- Streamer teardown attempts cached, transient and static weight cleanup
  independently even when one release fails; the first error is retained
  and the worker must not treat that attempt as successful. Mocked CPU
  regression test added; real CUDA error recovery remains unqualified.
- Portable I/O counters are explicitly separate from Linux physical I/O;
  malformed procfs fields no longer hide valid adjacent metrics.
- Next physical qualification: same 15 s profile with repeat=3, first
  default CPU cap, then explicit cap (e.g. 4). Compare RAM, swap, CPU,
  wall time and H2D; then expand to 60/180 s. No automatic policy changes
  based on unqualified measurements.

## Desktop UI refinement — 2026-12-09

- Dark Gold and Light QSS now use clearer dock and table headings,
  stronger selected-tab hierarchy, a dedicated CFG explanation style,
  and a readable track summary. Duplicate focus selectors removed.
  System theme still uses the native palette, without a custom stylesheet.
- Engine settings grouped into runtime/models, memory/execution,
  experimental optimizations and language model, with EN/TR/AZ headings.
- Saved adaptive GPU placement, lifecycle, codec and cache preferences
  are retained while switching to CPU or legacy memory modes. The
  effective worker payload masks incompatible settings; an isolated
  native workspace smoke test covers switching away and back.
- No new dependency, GPU defaults, quality changes or physical
  performance claims. Native CI and visual review at normal and
  narrow window sizes remain required.

## Interaction states and transfer accounting — 2026-12-10

- Both custom QSS themes now distinguish combo popup hover, selected,
  selected-hover and disabled rows; checkbox checked, unchecked, mixed,
  hover, pressed and disabled states use two small shared XPM glyphs.
  Horizontal audio sliders and table hover receive matching styling.
  Native System theme remains unchanged; spin/scrollbar geometry stays native.
- Workspace smoke test renders distinct checkbox states in both themes
  and checks the embedded glyph resources. Real popup hover, DPI and
  desktop visual review remain pending.
- Preserve the saved LM loader when disabling LM or selecting CPU;
  send auto for incompatible requests rather than overwriting the preference.
  GPU-only settings are disabled for explicit CPU mode.
- Decoder block transfer accounting now exposes estimated h2d_bytes,
  d2h_bytes and their sum transfer_bytes. These count logical tensor
  movement, not PCIe hardware counters, and exclude static model
  tensors. Benchmark summaries no longer mislabel old bidirectional
  totals as H2D. Cache avoided H2D and checkpoint avoided return bytes
  remain separate. No new physical performance evidence.

## Explicit combo popup highlight and RSS attribution — 2026-12-10

The prior QSS-only popup hover was reported invisible on a real desktop.
StudioComboBox now uses a native Qt item delegate for full-row highlight.
Viewport mouse tracking records the actual hovered model index, without
consuming events or modifying the committed combo value. The delegate
uses the theme accent with contrasting text; keyboard selection retains
Qt's navigation, and the System mode uses its palette. The same widget
is used by workspace, application preferences and engine settings.
The native smoke test sends mouse moves to two popup rows and verifies
the rendered highlight color moves without changing the committed value.
Real desktop behavior still requires confirmation.

Linux process telemetry samples RssAnon, RssFile and RssShmem from the
existing /proc/self/status read; no additional expensive smaps polling.
Repeat summaries report these independently when available. This helps
separate heap-like RSS from mapped files (not all anonymous RSS is heap
and not all file RSS is checkpoint storage). Independently sampled
peaks need not add to total peak RSS. Admission thresholds, loader
defaults and model quality remain unchanged.

## Library and player interaction — 2026-12-10

Development CI #168 passed on Linux, Windows and macOS, including the
explicit popup highlight smoke test. Real KDE/Wayland hover verification
remains deferred.

- Library search now filters existing rows instead of rebuilding table
  items on each keystroke. Search includes the displayed title and path,
  with a native clear button. Hidden selections cannot be played/exported;
  a record refresh restores the previous visible selection by path.
  Record mutations still rebuild the table; no speculative model layer.
- Player handles slider value changes from keyboard, wheel and mouse,
  blocks position-update feedback, disables seek when unavailable, and
  disables playback controls on media errors. Missing titles fall back
  to the filename. Actual media playback requires desktop verification.
- Native smoke test exercises isolated library records, item reuse,
  hidden selection and refresh restoration. No new dependency or
  physical inference performance claim.

## Full device regression — RTX 5060, 10 December 2026

User-provided suite for Resonance dca8b7e2 and the existing ACE environment:
31 passed command groups, 1 failed, 1 skipped and 1 unavailable. Native
configure/build/install and CTest (2/2) passed; Development CI #178 also
passed. All 25 actual inference cases across the 16 GPU reports passed.
Six installed DiTs, two installed LMs, six Turbo profiles, exact codec
parity, split-only materialization, both BF16 loaders, bounded cache and
15/60/180-second requests produced valid finite, non-silent audio.
The local pytest run was skipped because no existing interpreter had pytest.

Wayland smoke failed with Qt's grabbing-popup diagnostic: the synthetic
showPopup invocation lacked compositor-issued input. Keep the synthetic
mouse/pixel regression in offscreen CTest; on Wayland explicitly skip just
that assertion, log the coverage gap, and run the remaining smoke checks.
This does not establish real pointer behavior. Added --native-only and
--test-python to verify_device.py for focused follow-up without rerunning
the successful GPU matrix. No inference defaults changed.

Representative measurements (seconds include fresh worker and validation):

| Configuration | Wall seconds | Decoder H2D GiB |
|---|---:|---:|
| Turbo 15 s, no LM, Auto | 16.84 | Not measured |
| Turbo 15 s, no LM, Adaptive | 20.07 | Not measured |
| Turbo 15 s, 1.7B LM, split BF16 host (2 runs mean) | 34.19 | 22.51 |
| Turbo 15 s, 1.7B LM, split direct GPU (2 runs mean) | 33.39 | 22.51 |
| Direct GPU + 1024 MiB cache (2 runs mean) | 34.39 | 15.94 |
| Direct GPU + cache + 4 CPU threads (2 runs mean) | 31.86 | 15.94 |
| Direct GPU + cache, 60 s | 36.41 | 15.94 |
| Direct GPU + cache, 180 s | 54.14 | 15.94 |

Cached cases saved about 29.2% of logical decoder upload traffic and
reported 56 hits and one full DiT materialization. Cache alone did not
consistently reduce wall time in this matrix. The 4-thread cap is promising
but two runs under differing host/cache conditions do not warrant a new
default. 60/180 s outputs were exactly 2,880,000 / 8,640,000 frames at
48 kHz stereo. Peak sampled RSS for split/direct/cached cases was often
8–9 GiB, whereas independently sampled anonymous RSS was about 3–4 GiB.
File-backed RSS is substantial, not equivalent to private heap usage;
independent peak values cannot be summed. Swap and file-cache conditions
varied. Further work: distinguish load/rebind costs, warm worker, real
CPU inference, manual desktop interaction and audio quality review.

## Precision policy and dead code — 2026-12-10

- `671173b`: legacy automatic, GPU-preferred and safe profiles silently
  converted the default `auto` quantization into INT8 weight-only DiT on
  GPUs under 20 GB. Only an explicit INT8 request now quantizes; saved
  `auto` values keep full precision. Engine settings drop the Auto option.
  Adaptive (the default) was already unquantized, so the qualified physical
  route is unchanged. CI run 48553298595 passed on Linux, Windows and
  macOS. No new physical inference was run for this change.
- `96020ec`: removed unused `PRESETS`, `direct_dit_values`, `atomic_json`
  and `critical_pressure` (only their own tests referenced them).
- Remaining architectural debt observed: six user-selectable memory modes
  (adaptive plus five legacy modes with their own retry stages) overlap
  with adaptive placement/lifecycle; consolidating them is a user-facing
  decision for the maintainer. `config.payload` still carries Turkish
  validation messages, but is only used by tests and validation scripts.

## Planned local integration API, CLI and MCP — 2026-12-10

Goal: external applications, scripts, AI agents and MCP hosts can control a
running YoungLion Resonance Studio session, including while its GUI is open.
The initial local session transport, native CLI and restricted generation
entry point are now implemented as a development preview; physical and
cross-platform security qualification remains open. See [local API](local-api.md).

### Architecture and constraints

- Extract shared job validation, immutable request snapshots, queue and
  worker ownership from GUI-specific code only as needed. GUI, CLI and all
  external clients use one authoritative session and queue; do not start a
  second inference worker merely to serve another client. Preserve current
  model admission, cancellation and verified generation paths.
- Use Qt local IPC (QLocalServer/QLocalSocket; Unix-domain sockets on
  Linux/macOS, local named pipes on Windows) with a versioned, language-neutral
  JSON Lines request/response/event contract. Keep the private QProcess worker
  protocol separate. No TCP listener, HTTP/REST service, cloud dependency or
  mandatory web server. Automation is explicitly enabled by the user.
- Discover a running session safely. With no session, CLI/MCP clients report a
  clear actionable error; later add an explicitly started headless session
  that uses the same controller, not a duplicate backend. Never silently
  launch a second GPU workload or change a running session's settings.
- Restrict the endpoint to the owning local user using OS-appropriate access
  control; verify session identity, clean up stale endpoints safely, validate
  paths and structured inputs, limit message size, pending requests and
  subscriptions, and expose only allowlisted operations. Separate read,
  generate, queue-control and library permissions; no arbitrary shell
  execution, credential disclosure, unrestricted file access or remote
  binding. Global/destructive operations require explicit authorization.
- Use stable job IDs, request IDs, error codes and protocol version negotiation.
  Return asynchronous job acceptance, status, progress, result and error
  information; distinguish accepted from completed. Nonblocking clients and
  bounded event buffers must not freeze the GUI. Disconnecting a client
  does not cancel a submitted job. Provide idempotency for safe retries.
- CLI: lightweight native client, human and machine-readable JSON output,
  meaningful exit codes, help/completion and optional wait/watch. Provide
  capabilities/status, model discovery, generation, queue listing, targeted
  cancellation/retry, job diagnostics, and authorized library access.
  A submitted job appears immediately in the GUI queue and a GUI-submitted
  job is visible to authorized external clients.
- Public local API: document request/response schemas, capability negotiation,
  lifecycle and error semantics; examples in Python and C++ first.
  Reuse the same contract for other language bindings rather than building
  independent inference adapters.
- MCP: optional separate stdio JSON-RPC bridge, launched by the MCP host,
  forwarding a narrow typed tool set to the existing local session.
  Implement initialization/capability negotiation, tools/list, tools/call,
  structured results and supported progress/cancellation semantics against
  a pinned supported MCP revision. Stdout is protocol-only; logs to stderr.
  Keep MCP dependencies separate from the studio's core runtime. Use the
  official SDK or specification as appropriate and validate with an MCP
  client; do not require HTTP or give agents unrestricted control.
  Reference: https://modelcontextprotocol.io/

### Current increment

- Opt-in `--automation` (read only) / `--automation-generate` (submission)
  starts a user-local, bounded JSON Lines endpoint inside the GUI process.
  The native resonance-cli uses the same endpoint, no HTTP or GPU worker.
- Capabilities, status, model directory discovery, paginated queue and job
  status; restricted new-music submission uses the existing enqueueSnapshot
  validation and queue. The GUI draft stays unchanged.
- The v1 transport rejects unterminated frames at the size limit and
  leaves the connection open for clients to read the complete reply.
  It reclaims idle and abandoned clients. Unix startup recovers an owned
  stale socket after checking for a live listener and rechecking its
  identity. Windows uses the existing local named pipe and session lock.
- CTest runs the native CLI against Studio with isolated settings and a
  paused queue. It checks both opt-in permission modes, job acceptance
  and lookup by the same ID, draft preservation, and endpoint shutdown.
  The [development run for `bd6f501`](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/48576139321)
  passed on Linux, Windows and macOS. It covered the five native tests,
  staged installation and the portable backend suite. This meets the
  existing-command CLI stabilization milestone.
- A separate Linux check with test hooks compiled out passed read-only
  access, missing-session handling, and restart after Studio was killed.
  These checks stop at the local session. Physical GUI/CLI inference and
  OS security qualification remain open.
- Job records now hold request, status, progress and output paths by ID;
  the GUI table is a projection. Retry retains the old job and appends a new
  attempt with retry_of. The queue and worker remain owned by Workspace;
  this is not a complete GUI-independent controller yet.
- Added scoped job.result, job.cancel and job.retry, with explicit startup
  flags for control and result path access. External retries preserve pause.
  Session-local idempotency keys prevent duplicate submissions, capped at
  4096 with compact SHA-256 request fingerprints and no silent eviction.
- Expanded CLI smoke cases test actual IPC authorization, cancellation,
  retry lineage, duplicate submissions and a simulated result event.
  New CI/physical verification remains pending.
- The b7421d2 CI run 48614626699 completed Linux and Windows jobs successfully
  (6 native cases and portable Python suite; Linux 98 passed/4 skipped).
  macOS was cancelled when newer commits arrived.
- Added hardware.status from the existing asynchronous hardware monitor;
  timestamps and unknown values are explicit, with no additional GPU probe.
  Added job.diagnostics for successfully saved terminal job reports and
  authorized queue.pause/resume. Pause does not interrupt active inference;
  resume requires control and generation permissions. Existing GUI resume
  calls the same helper.
- Native CLI job wait/watch uses bounded client-side status polling and
  reports terminal failure/cancellation and timeout through distinct exit
  codes. No extra server scheduler, subscription service or dependency.
  Expanded real IPC smoke cases cover these contracts, including simulated
  diagnostics and non-cancelling wait timeout. New CI is pending.
- Added `models.info` (read-only single-model checkpoint inspection via
  `inspectModel` with path-traversal rejection and no host path leakage) and
  scoped `library.list` (`--automation-results` permission, `offset`/`limit`/`query`
  validation, canonical paths for existing files, no engine/project internals),
  with matching `resonance-cli models info ID` and `resonance-cli library list`
  commands. CI run `4866263` (`d398245`) passed on Linux, Windows and macOS.
- Added zero-dependency `mcp/resonance_mcp.py` (15 typed tools over stdio
  JSON-RPC 2.0 via `resonance-cli`, installed under `share/resonance-studio/mcp`
  alongside `LICENSE`) and explicit `--headless` automation mode (requires an
  `--automation*` flag, covered by `cli_headless` CTest and `test_mcp_bridge.py`).
- Physical headless Studio + CLI + MCP end-to-end qualification on RTX 5060
  (`acestep-v15-turbo`, Adaptive + `unloading_lazy`, checkpoint backing,
  15 s instrumental, seed 42, host RAM 10,347/14,879 MiB, free VRAM 6,531/8,151 MiB):
  MCP listed 15 tools, `studio_models_info` verified `complete=true` (677 tensors,
  4,787,825,604 bytes, BF16), `studio_generate` queued `367e72db-b5a9-49ef-97ef-14b1f4943218`,
  and `resonance-cli job wait` completed in `26.555 s` wall time (`9.149 s`
  generation time after OOM fallback from `staged` to `gpu_stage_stream`, 24/24
  blocks, 8 forwards, 192 calls, 6 CUDA VAE decode calls, peak CUDA allocated
  2.16 GiB / 2,321,300,480 bytes, 24,166,465,536 H2D bytes). Verified 48 kHz
  stereo 15.0 s WAV (`2,880,044` bytes), 84 diagnostics events and `library.list`
  hit (`exists=true`).
- Platform compatibility (`ee845c0`, `1445b45`): added macOS `.app/Contents/Resources`
  worker/MCP resolution, whitespace trimming and leading `~` expansion in
  `pythonInterpreter()`, binary UTF-8 LF stdout in `resonance-cli` (for Windows
  pipes), native macOS `sysctl`/`mach` memory and CPU-brand fallbacks in
  `system_probe.py`, explicit UTF-8 procfs reads, `detect_accelerators()` in
  worker `diagnose` output, ROCm logging distinction, honest rejection of
  unqualified accelerators (`mps`/`xpu`/`rocm`), and Unicode/space-path
  coverage across native and worker tests.
- Remaining: durable job state, finer permission scopes, optional subscriptions,
  managed runtime/checkpoint provisioning, broader benchmarks and maintainer
  release sign-off for `v0.1.0`. Inference defaults and resource safeguards are preserved.

### Implementation order and release acceptance

1. P0 — extract/test shared session commands and stable job IDs; native
   local endpoint with permissions, framing, validation and discovery.
2. P0 — CLI status, models, generate, job status/watch and cancel; test
   simultaneous GUI/CLI requests, queue synchronization, client disconnects,
   no-session errors and one-worker ownership.
3. P1 — complete documented local API and Python/C++ usage examples,
   library queries, diagnostics, capabilities and scoped permissions.
4. P1 — optional MCP stdio adapter and host configuration examples;
   qualify tool schema validation, cancellation, errors and lifecycle.
5. P1 — explicit headless session and recovery, using the same local API.
6. P0 integration release gate — cross-platform CI for malformed/oversized
   requests, permission denial, stale endpoint recovery, multiple clients,
   cancellation and event ordering; real GUI + CLI + MCP inference on a
   qualified device. No weakening of RAM/VRAM safeguards. No public release
   without explicit maintainer authorization.

## Installer and managed model downloads — 2026-12-11

- Added protocol v1 handshake between C++ and Python, installer-only
  relocatable interpreter preflight and isolated dependency import checks.
- Native Qt IFW packaging and offline runtime preparation helpers; required
  studio/runtime components and optional MCP; target-specific builds,
  staged Unicode/space-path verification and test-hook-free packaging.
- Model Manager can prepare bundled ACE source into user storage and
  explicitly download official model snapshots in a separate process.
  Revision, sizes and available LFS hashes are checked before publication.
  Existing model folders are never overwritten.
- Linux CI on 81a2422 passed 7 native tests and 110 Python tests (4 skipped).
- Added minimal inference spec (`packaging/requirements-inference.in`) and
  SHA-256 hash-locked Linux x86-64 locks (`cu128` 69 wheels, `cpu` 51 packages),
  PEP 668 `EXTERNALLY-MANAGED` prefix cleanup (`prepare_python.py`), `patchelf`
  + `qoffscreen`/`qwayland` Linux Qt deployment (`5c6bea6`), and fixed CPackIFW
  component dependency IDs (`xyz.younglion.resonancestudio.*` without hyphens).
- Built real Linux IFW installer `YoungLion-Resonance-Studio-0.1.0-Linux-x86_64.run`
  (`2,942,588,691` bytes, unsigned development build). Installed non-interactively
  into `gpu-validation/installer-e2e-20261211T002350Z/Resonance Studio ə`
  and verified auto-discovered bundled Python `3.11.18` (`torch 2.10.0+cu128`)
  and bundled ACE `f36ff660` with isolated `HOME`/`XDG_*` on RTX 5060:
  - `15 s` (MCP `studio_generate`): `37.038 s` wall, 48 kHz stereo WAV (`2,880,044` B),
    CUDA peak `2.16 GiB`, RSS peak `8.67 GiB` (anon `3.01 GiB`, file `7.44 GiB`),
    H2D `22.51 GiB`, `6` VAE calls.
  - `60 s` (`resonance-cli`): `9.012 s` wall, WAV (`11,520,044` B), CUDA peak
    `2.20 GiB`, RSS peak `7.10 GiB` (anon `3.52 GiB`), `24` VAE calls.
  - `180 s` (`resonance-cli`): `14.514 s` wall, WAV (`34,560,044` B), CUDA peak
    `2.33 GiB`, RSS peak `8.18 GiB` (anon `3.43 GiB`), `71` VAE calls.
  - `ResonanceMaintenanceTool`: verified MCP removal and `purge` while preserving
    user WAVs and checkpoints (untracked `__pycache__/*.pyc` remained from prefix runs).
    Saved `diagnostics-bundle.zip` (`1,205,393` B).
- Model download/UI & CI (`b9925e4`, `c4bf95d`, `abbbb8c`): added structured
  `PROGRESS` byte/speed/ETA reporting, transient network retry, revision-aware
  bundled ACE updates preserving `checkpoints/`, Model Manager status filter &
  RAM/VRAM hints (EN/TR/AZ), and manual `workflow_dispatch` 3-OS `.github/workflows/installer.yml`.
- Remaining: Windows/macOS `.exe`/`.dmg` build & real inference qualification,
  clean-machine Linux distribution checks, live Hub download/resume test, signed
  IFW update repository qualification, and maintainer sign-off for `v0.1.0`.

## Lightweight distribution — 2026-12-11

- Default IFW setup excludes Python/PyTorch; `YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run`
  measured `152,922,223` bytes (`145.84 MiB`, under the 200 MiB guard) on CachyOS Qt 6.12.1.
  Explicit `--offline` retains the large distribution path. Manual workflows
  (`.github/workflows/installer.yml`, `release.yml`, `publish.yml`, `update-repository.yml`)
  support dry-run validation and SHA-256 Git commits without auto-publishing `v0.1.0`.
- `runtime_setup.py` discovers existing Python (`PATH`, `VIRTUAL_ENV`, `CONDA_PREFIX`, managed
  `runtime/environments/*`, `uv`, `pyenv`, Conda bases, Windows `py`/AppData, macOS
  Homebrew/Frameworks), exposes `--plan`, treats `torchcodec` as optional (`soundfile`
  fallback for FFmpeg 9 hosts) and drops unused `sentencepiece` so `~/AI/.envs/ace` passes
  reuse cleanly; UI adds Refresh + user-confirmed `uv python install 3.12`. Flexible-version
  resolution and driver-aware CUDA wheel recommendations remain open.
- `model_download.py` `prepare_source()` now keeps `checkpoints/` stationary on disk during
  bundled ACE updates via `.resonance-ace-migration.json` recovery journal, skips retrying
  permanent filesystem/permission errors (`PermissionError`, `ENOSPC`), and caps `.incomplete`
  progress against missing bytes to prevent double-counting.
- Verified local Qt IFW update repo (`repogen`, `--ar check-updates`), MCP component removal,
  and zero-leftover `purge` with `PYTHONDONTWRITEBYTECODE=1` / `-B`.

## Compiled first-party backend — development

- Compiled all 17 `backends/ace_step` modules + `mcp/resonance_mcp` with Cython `3.2.4`
  (`cp310-abi3`); passed 31 isolated contract tests and `--verify-only` across local CPython
  `3.10.22`, `3.11.18`, `3.12.16`, `~/AI/.envs/ace` (`3.11.18`), and `3.14.10`.
- Physical RTX 5060 parity (`gpu-validation/thin-installer-20261211T015331Z/`, `acestep-v15-turbo`
  + `1.7B LM`, `seed=42`, `unloading_lazy`): compiled 15 s MCP (`21.261 s`, CUDA peak `2205.36 MiB`,
  `2,880,044` B WAV) produced a **bit-for-bit identical WAV** (`sha256: 22035f6e...`) to the source
  15 s CLI run (`11.694 s`, CUDA peak `2205.67 MiB`); compiled 60 s (`26.711 s`, `11,520,044` B) and
  180 s (`20.232 s`, `34,560,044` B) CLI runs also passed (`24/24` CUDA blocks, 8 forwards).
- Windows/macOS `.exe`/`.dmg` runtime + physical GPU qualification and signing/notarization remain release gates.

## Release safety hardening — development

- ACE source migration now records old/new entry inventories and separate
  backup/install phases, with a process lock and fail-closed journal recovery.
  Checkpoints remain stationary; legacy ambiguous journals are preserved for
  manual recovery. Fault-injection tests cover interruption after each rename.
- Release candidates now require complete, unique inventories, exact workflow
  and source-commit provenance, per-installer sidecars, ABI and size checks,
  and an integrity-bound SBOM. Publish requires a detached manifest signature
  verified against an approved keyring (not yet configured).
- No release or production update publication; new CI verification pending.

## Runtime reuse and release authorization — development

- Managed venvs may reference active package roots from the explicitly
  selected virtual environment without copying packages; verify interpreter,
  architecture, prefix and private pip before installing. External package
  paths are references, not a security sandbox; keep the original environment.
  Missing optional torchcodec/sentencepiece are not mandatory downloads.
  A real two-venv regression test was added; CI/physical qualification pending.
- Candidate identity is independent of current authorization policy; signing
  is a separate protected, read-only operation and publication still requires
  approved keys, authorized publisher and explicit approval.

## Open work (priority order)

- [ ] P0: Local integration API, shared session controller and live CLI
  control; P1 MCP stdio bridge and explicit headless session (plan above).
- [ ] P0: Keep backend-independent local JSON Lines IPC and OS-aware paths;
  qualify native builds and runtime installation on Linux, Windows, macOS.
- [ ] P0: Version/qualify the ACE private-hook adapter; preserve the known
  successful route. Separate concerns without inventing a second backend.
- [ ] P0: Independent quantizer/detokenizer loading and batch-local
  code-to-latent reuse implemented experimentally. Verify exact native
  parity on the installed ACE revision, cache-hit evidence, one full DiT
  materialization, actual latency and memory improvements before defaulting
  to split. Exact parity and cache hit now verified for the reported runtime;
  split-only materialization is now verified for this configuration.
  Broader qualification and controlled benchmarks remain pending.
  The native route remains the default.
- [ ] P0: Reproducible benchmark matrix, including 15/60/180 s, repeated
  jobs, cold/warm cache, different memory pressures, automatic and explicit
  modes, quality/seed parity and real desktop responsiveness.
- [ ] P1: GPU layer residency/cache based on actual safe budget; avoid
  unnecessary PCIe transfers. No unvalidated full-GPU claim.
- [ ] P1: Direct GPU + lazy loading; validate supported checkpoint paths.
- [ ] P1: Measured memory planner with bounded history; current estimates
  are heuristics. Collect RSS/PSS when available, swap activity, I/O and
  CPU/GPU metrics before claiming resource savings.
- [ ] P1: Bounded component cache and keep-alive; never load across
  unverified released references.
- [ ] P2: Asynchronous prefetch and pinned memory only after profiling
  proves transfer-bound execution; do not add a complex scheduler first.
- [ ] P2: BF16/FP8/INT8/INT4 qualification and audio quality parity.
- [ ] P2: Process isolation if actual memory recovery needs it.
- [ ] P0 release gate: managed runtime, pinned dependencies, verified
  checkpoint acquisition, compatibility and packaging; no publication
  without explicit maintainer authorization.

## Reminder for conversation endings

Report remaining: broader codec qualification, GPU transfer/cache, measured
scheduler, direct GPU lazy loading, portability/adapter qualification,
full benchmark/quality validation, and local API/CLI/MCP integration.
Keep it short and mark new
measurements or completions only when verified.

- Development: added build-time verified standalone uv bootstrap for clean devices; native installer size and no-Python installation tests remain pending.

- Development: installer acceptance harness (`scripts/verify_installer.py`) added for actual native installation, component removal/reinstallation, local upgrade and purge. Test execution remains required; no new physical qualification claimed.

- Development: native runtime setup now displays driver-aware CUDA 12.8 recommendations without changing inference settings. Additional wheel variants and physical qualification remain open.

- Runtime setup distinguishes ABI3 compatibility from the selected ACE source's declared Python compatibility range and refuses package installation into an incompatible interpreter. Native Cython release compilation disables Unix compiler debug information; installer size impact requires measurement.

- Development: reported SFT + 1.7B LM + 260 s failed preflight (5.817 GiB LM estimate vs 5.545–5.707 GiB usable VRAM). Added capability-gated sequential CUDA BF16 KV-cache offload fallback using Transformers DynamicCache; bounded full-attention Qwen geometry, 4096 actual tokens and two CFG sequences, separate host/device guards, no reduced desktop reserve, no truncated tokens or precision change. Native cache remains preferred. Physical 260 s inference, output parity, CPU/VRAM/transfer costs and actual local Transformers compatibility still require qualification.

## Worker frame recovery

Requirement 1.5.1, `backends/ace_step/wire.py` at
`0f218c0d5c33ce0022033c293ecc53aa7b2bca6722e40e5b28c068bc04016701`,
Debian 13 x86-64, CPython 3.12.14.
`python -m pytest -q tests/test_wire.py tests/test_worker_protocol.py`
passed all 13 tests. The standalone process rejected invalid UTF-8 and
an oversized line containing a shutdown suffix, processed the next
exact-limit unload and rejected a final command missing LF as expected.
In-memory tests confirmed oversized event rejection and bounded error
messages. Native Qt stream handling and real inference remain unverified
by these tests.

## Native worker streams

Requirement 1.5.2, `src/workspace_queue.cpp` at
`77a44ca931ecf2840b7430fba7b28bdc424fd4feb4f1b3d5599d21abd945adcf`.
Debian 13 x86-64, GCC 14.2, Qt 6.8.2 offscreen, CPython 3.12.14.
With `BUILD_TESTING=ON`, `cmake --build "$B" -j4` and
`ctest --test-dir "$B" --output-on-failure` passed all eight tests.
`ctest --test-dir "$B" -R worker_streams --repeat until-fail:5 --output-on-failure`
passed five consecutive runs.

`tests/worker_smoke.cpp` drives `tests/worker_fixture/local_worker.py`
through the queue's QProcess. Before the fix, malformed JSON followed
by a result completed the job. The queue now rejects that stream,
invalid UTF-8, invalid event fields, incomplete EOF, an oversized line
and an unterminated frame at the limit. A fresh process accepted an
exact 8 MiB line and completed with a synthetic WAV. The log retained
64 KiB from a 256 KiB stderr burst and the report flagged omitted
telemetry at the byte limit. These are application-level limits, not
measurements of Qt internal buffering or process RSS. No ACE inference,
Windows or macOS run was performed for this increment.

## Request and process identity

Requirement 1.6, `backends/ace_step/wire.py` and `src/workspace_queue.cpp`
at `d4bc5c86fa799fa62887a3d485c30e58f8cc7a7a3470b20399305619b2b1a52c`.
Debian 13 x86-64, GCC 14.2, Qt 6.8.2 offscreen, CPython 3.12.14.

- `python -m pytest -q tests/test_wire.py tests/test_worker_protocol.py`
  passed 14 tests. Events kept the originating ID in a delayed copied
  context and errors did not leak IDs to later malformed requests.
- `cmake --build "$B" -j4` with testing enabled and
  `ctest --test-dir "$B" --output-on-failure` passed all eight tests.
  `ctest --test-dir "$B" -R worker_streams --repeat until-fail:5 --output-on-failure`
  passed five runs. Before the fix the second job failed with the first
  job's delayed error. With `tests/worker_fixture/local_worker.py`,
  `tests/worker_smoke.cpp` verified warm reuse, rejection of untagged
  events, successful replacement inside a progress callback, an injected
  old generation event carrying the current ID, and shutdown during a job.
- With Cython 3.2.4, `CC=gcc CXX=g++ LDSHARED="gcc -shared" CFLAGS=-O0 python scripts/compile_backend.py --output ../scratch/identity-abi --parallel 4 --contract-tests`
  passed 51 isolated tests. An isolated copy of `tests/test_wire.py`
  with the compiled backend passed all four tests under
  `python -E -s -B -m pytest -q test_wire.py` after confirming the
  imported module was `wire.abi3.so`.

These local tests used controlled workers and synthetic audio. Physical
inference, other interpreters, Windows and macOS remain unverified here.

## Relocatable worker and interpreter paths

Requirement 1.7, `src/runtime_paths.cpp`, `src/workspace_runtime.cpp` and
`tests/runtime_paths.cpp` at
`7e5329f469fe8e3473f9301fd2a9c5e538ffc31942d7a338e69d104c3f1ed7ed`.
Before the fix a padded worker override failed to resolve. The test
creates a Python environment without pip under `Müzik Şarkı ə`, moves
the source worker between developer, staged and macOS bundle layouts
and launches it from an unrelated working directory. Each launch must
emit protocol v1 ready and exit cleanly on shutdown. The test also
checks interpreter and worker override priority, blank and missing
paths and bundled runtime discovery.

On Debian 13 x86-64, GCC 14.2, Qt 6.8.2 and CPython 3.12.14,
`cmake --build "$B" -j4` and `ctest --test-dir "$B" --output-on-failure`
passed all nine tests. After `cmake --install "$B" --prefix "$stage"`
into `Resonance 1.7 Şarkı ə`, both the installed Studio offscreen
`--smoke-test` and `"$B/runtime_path_tests" "$(which python)" "$stage/share/resonance-studio/backends/ace_step"`
passed from outside the checkout.

[Development CI](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49044683352)
ran `ctest --test-dir build -C Release --output-on-failure` with Python 3.12.
All nine tests passed on each runner, including `runtime_paths` on
[Ubuntu 24.04](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49044683352/job/150859132993),
[Windows 2022](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49044683352/job/150859132972)
and [macOS 15](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49044683352/job/150859132672).
The bundle layout is a test fixture. Signed installer deployment, physical
inference and interactive runtime selection remain separate checks.

## Qt Core generation controller

Requirement 1.8, `src/generation_request.cpp`, `src/generation_controller.cpp`
and `src/workspace_queue.cpp` at
`b23a8dadb3fa4e45a517ec4db18b581a0301c49a0cee7c20fa0b3f932050d4b6`.
Debian 13 x86-64, GCC 14.2, Qt 6.8.2 offscreen, CPython 3.12.14.

- `cmake --build "$B" -j4` and `ctest --test-dir "$B" --output-on-failure`
  passed all 11 tests. `tests/native_core.cpp` checked invalid timesteps,
  the LM requirement and preservation of the project, seed and duration
  when deriving effective Turbo parameters.
- `tests/generation_controller.cpp` ran with QCoreApplication and the
  controlled process in `tests/worker_fixture/local_worker.py`. It checked
  snapshot isolation, setup and pause gates, cancellation, retry lineage,
  warm reuse after failure, output attribution and shutdown. The only Qt
  dependency reported by `ldd "$B/generation_controller_tests"` was Qt6Core.
- `ctest --test-dir "$B" -R '^(generation_controller|worker_streams_headless)$' --repeat until-fail:5 --output-on-failure`
  passed five runs of each. Desktop and hidden Workspace tests exercised
  the same protocol and recovery cases in `tests/worker_smoke.cpp`.
- `python -m pytest -q tests/test_wire.py tests/test_worker_protocol.py`
  passed 14 standalone transport and worker tests. These checks used
  controlled workers and fixtures. They do not measure physical inference.
- A separate Release build with `BUILD_TESTING=OFF` passed
  `QT_QPA_PLATFORM=offscreen "$B/resonance-studio" --smoke-test`.
  This was a local build without packaging or publication.

## Worker handshake and interruption recovery

[CI run 49158780233](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49158780233)
tested `1f97f3568846ec0a8f7e38b8442937843879dc62ef4bfe1a5d3d7e1ec0565972`
including the handshake change in
`438102c1176329103c3d72505d348f35db47dfc9a740bd4ce9282e65605a4418`.
GitHub-hosted ubuntu-24.04, windows-2022 and macos-15 used Qt 6,
Python 3.12 and the Release configuration in `.github/workflows/ci.yml`.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build build --config Release --parallel 2
ctest --test-dir build -C Release --output-on-failure
python -m pytest -q
```

All three jobs passed 11/11 CTests. Pytest passed 182 with 4 skipped on
Linux and 181 with 5 skipped on each of Windows and macOS.
`worker_streams` and `worker_streams_headless` drove
`src/generation_controller.cpp` through `tests/worker_smoke.cpp`
and the controlled process in `tests/worker_fixture/local_worker.py`.

- 1.2 ran cancel, process kill and unexpected EOF at simulated loading
  and generation progress. Each paused the queue with the expected
  cancellation or visible failure and no output. A new process completed
  the next job despite an injected result from the old process.
- 1.4 accepted original v1 and explicit compatible capabilities. Bad
  versions, job-scoped ready frames and invalid or insufficient capability
  declarations failed with the reinstall message before dispatch.
  These tests exercise process behavior without loading any weights.

## Controlled desktop and direct worker comparison

[Ubuntu job 151224794731](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49159500559/job/151224794731)
at `c0b6c18e7c8f9cb7796f4d604e79513fec4b44f702dd4843d64a340ad164e791`
passed 12/12 CTests including `worker_parity` using the same Release
commands above on ubuntu-24.04, Qt 6 offscreen and Python 3.12.
`tests/worker_parity.py` launched `tests/worker_smoke.cpp` with
`src/generation_request.cpp` and `src/generation_controller.cpp`,
then ran `backends/ace_step/local_worker.py` directly. Both used the
same disposable CPU fixture and empty `acestep-v15-turbo` checkpoint
directory. The seeded text2music request (42, 15 seconds, eight steps,
LM disabled) retained project guidance 7 and applied Turbo guidance 1.
The request matched the independent expectation. Adapter arguments,
result metadata and WAV properties agreed (mono, 16-bit, 48 kHz,
720000 frames). Timing was excluded.

This covers 1.1.1 on Linux only. The Windows smoke check failed at
this revision. The follow-up `7d272ea89332f7c221bd72550905a0f7c843302368e57cc410b29a45d3074043`
uses QFileInfo for native file identity. See the subsequent CI run for
platform results. The fixture writes silence without PyTorch or ACE
weights. Real ACE/checkpoint comparison remains open under 1.1.2.

2026-12-20 · [v0.1.0 publication evidence](release-readiness.md) supersedes the candidate status. Physical qualification remains open. Next measure a licensed 42–58 s repaint with hosted ACE, including frame alignment, memory and listening evidence under 25.1.

### Worker adapter discovery

The private JSON Lines worker accepts `{"op":"adapters","id":"catalog"}`.
Its result lists operation names, capabilities, supported device choices and
CPU task RAM floors in GiB. ACE-Step uses a null floor because its existing
`diagnose` operation estimates memory for the selected workload. Discovery
does not load models, check installed weights, start a server or probe GPUs.

ACE-Step retains its own cache, placement and retry logic. Unsupported task
routes, devices and missing input paths are rejected before releasing that
cache. Valid CPU analysis jobs release ACE components before RAM admission
and run cleanup on exit. See the controlled JSON Lines checks in
`tests/test_worker_protocol.py`. Their synthetic load counts do not measure
model throughput or hardware memory.
