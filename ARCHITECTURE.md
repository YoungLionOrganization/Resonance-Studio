# YoungLion Resonance Studio — Architecture and engineering requirements

Audit baseline: `71c5c2ed7e66c9652c5df3503b5eb391f0b103d858eeb8c994e393c61c4fa182` (main, 2026-12-13). Development CI [#264](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49031753365) succeeded at this baseline; [Prepare Release Candidate #8](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/48788171808) failed at an older SHA. Neither certifies physical inference or public release. v0.1.0 is now public. See 19 and 25–28.

## Shared preamble

This is the living engineering contract. Existing source, historical evidence, current qualification gaps and future proposals must not be conflated. Read this preamble and only the relevant numbered section, ancestors and dependencies referenced by [ROADMAP.md](ROADMAP.md). [AGENTS.md](AGENTS.md) governs work; [runtime ledger](docs/runtime-priorities.md) and [release readiness](docs/release-readiness.md) retain authoritative measurements and gates.

### System boundary

- Native C++23 Qt 6 Widgets desktop, separate QSS and EN/TR/AZ catalogs. Qt 6.4 source floor, Qt 6.7 installer floor. No browser frontend, HTTP, REST, Gradio or mandatory cloud.
- One authoritative job queue and QProcess worker; private UTF-8 JSON Lines boundary. ACE-specific tensor operations stay in the Python adapter; model weights, external Python and audio are independently owned.
- Optional local automation (QLocalServer/QLocalSocket, Unix socket/named pipe), native CLI and stdio MCP bridge, separate from private worker IPC. Explicit headless shares the same queue. Planned opt-in Local Link (23.0) is a separate content-only LAN boundary, never an automation endpoint.
- Hardware-aware placement and lifetime policy are independent: placement resident/staged/stream/hybrid/sequential/cpu; lifecycle offloading/unloading/lazy/unloading_lazy. Auto selection must preserve numerical intent and desktop reserves.
- Local-first, ad-free, portable, lightweight setup (< 200 MiB build guard, remeasure current payload), optional offline runtime, user-controlled download and no destructive uninstall.

```mermaid
flowchart TD
  GUI[Qt Widgets workspace] --> Q[Authoritative queue / session]
  CLI[Native CLI] --> LOCAL[Opt-in local IPC]
  MCP[MCP stdio bridge] --> CLI
  LOCAL --> Q
  Q --> WORKER[QProcess / private JSON Lines]
  WORKER --> ACE[ACE adapter]
  ACE --> PLAN[Admission / placement / lifecycle]
  PLAN --> LM[LM / text encoder]
  PLAN --> CODEC[Quantizer / detokenizer]
  PLAN --> DIT[DiT / checkpoint backing]
  PLAN --> VAE[VAE / output]
  VAE --> LIB[Local audio library]
  Q --> LIB
  SETUP[Runtime / model manager] --> ACE
  SETUP --> CHECKPOINT[Verified local checkpoints]
  CHECKPOINT --> PLAN
```

### Delivery policy and evidence

- P0 covers data safety, compatibility and patch qualification. P1 covers feature work on the isolated editor branch. P2 experiments require separate evidence.
- Order: 1–4 and 9 (contracts, admission and ownership), 5–8/10 (inference and model validation), 12/14/15/20 (shared queue and security), 16–19/3 (qualification and release), 11/13 (quality), 21 (future). 22 applies throughout.
- Model choice, precision, seed, duration, CFG, layers and token count are not silently altered. Native codec and zero layer cache remain defaults until evidence and approval change them.
- Historical local ACE `f36ff660abc7b03aba2d88524f42638e2826793b` and hosted public ACE v0.1.8 `dce621408bee8c31b4fcf4811682eb9359e1bc94` differ. The latter needs real inference qualification. ABI3 import compatibility is not upstream runtime compatibility.
- No automatic release, tags, package uploads, signing authorization or production update activation. Maintainer approval is required independently of tests.
- No GitHub open issues were returned by both open-issue search and listing on 2026-12-13. Requirements are derived from current source, specialized docs, historical evidence and owner plans. Do not invent issue IDs.

Primary references: [runtime](docs/runtime.md), [component architecture](docs/architecture.md), [GPU validation](docs/gpu-validation.md), [local API](docs/local-api.md), [installer](docs/installer.md), [distribution](docs/distribution.md), [release notes](RELEASES.md), [license](LICENSE).


## 1.0 Process boundary and backend independence

**Priority:** P0. **Ownership / inspection:** src/generation_controller.cpp; src/generation_request.cpp; src/workspace_runtime.cpp; src/workspace_queue.cpp; src/runtime_paths.cpp; tests/generation_controller.cpp; backends/ace_step/wire.py; backends/ace_step/local_worker.py; tests/test_wire.py; tests/test_worker_protocol.py.

Qt Widgets owns presentation. The C++23 Qt Core controller coordinates jobs. Python owns tensor execution. Private UTF-8 JSON Lines over QProcess, one command in flight, no HTTP/REST/Gradio or cloud requirement.

### 1.1 Compare desktop and standalone worker

**Contract / acceptance:** Pin identical ACE/checkpoint, seed, task and effective settings; compare request, result and output metadata without assuming timings match.

#### 1.1.1 Exercise both transports with a controlled ACE fixture

**Contract / acceptance:** Compare a pinned CPU test double through the Qt controller and standalone adapter. Verify effective parameters, result identity and WAV metadata.

#### 1.1.2 Repeat with pinned ACE weights on a qualified device

**Contract / acceptance:** Record the ACE revision, checkpoint digest, device and software versions. Compare the same seeded task, effective request, results and output metadata across both real inference paths.

### 1.2 Interrupt a worker without silent substitution

**Contract / acceptance:** Cancel, crash and EOF during loading/generation; visible error, no stale result, next job runs in a clean owned process.

### 1.3 Document native build and private transport

**Contract / acceptance:** CMakeLists.txt declares C++23 and Qt 6.4 source floor; docs/architecture.md documents QProcess and JSON Lines.

**Baseline evidence only:** CMakeLists.txt; docs/architecture.md. No fresh execution is asserted.

### 1.4 Negotiate worker protocol version

**Contract / acceptance:** Require ready/handshake before requests, reject incompatible versions and malformed capability data, with actionable recovery.

### 1.5 Bound frames, streams and errors

**Contract / acceptance:** Limit request/event sizes, validate UTF-8/JSON shape, stdout protocol only and stderr diagnostics; test truncated, malformed and oversized lines.

#### 1.5.1 Bound Python worker protocol frames

Reject oversized, invalid UTF-8 and unterminated requests without dispatch. Drain oversized lines through LF and accept the next valid request. Bound serialized events and protocol error messages. See [process limits](docs/architecture.md#process-contract).

#### 1.5.2 Bound native reads and diagnostics

Bound Qt stdout and stderr processing, reject malformed or oversized events including complete lines, and handle truncated events at EOF. Verify recovery and diagnostic limits with a controlled worker.

### 1.6 Separate request identity and worker generation

**Contract / acceptance:** Associate every event with current job and owned process; handle late events, restart, shutdown and reentrant callbacks without updating replacement state.

### 1.7 Maintain relocatable and Unicode paths

**Contract / acceptance:** Resolve developer, staged and macOS bundle paths; explicit interpreter/environment override wins; test spaces, non-ASCII and missing paths on three OSes.

### 1.8 Refine backend-independent controller

**Contract / acceptance:** Extract only needed queue/validation/process abstractions from Workspace; maintain standalone worker and GUI/headless behavior, avoid speculative second backend.

## 2.0 Memory admission and scheduling

**Priority:** P0. **Ownership / inspection:** backends/ace_step/hardware.py; backends/ace_step/system_probe.py; src/hardware_monitor.cpp; tests/test_hardware.py; tests/test_system_probe.py; scripts/verify_device.py.

Admission is a safety contract: live host available RAM, usable VRAM, actual model geometry and bounded reserves; estimates are not reservations. Never reduce desktop headroom or quality to force execution.

### 2.1 Record native-cache reference run

**Contract / acceptance:** Use same SFT + 1.7B LM workload, model/ACE revision, seed, RSS, swap, VRAM, time and audio metrics; retain normal native-cache reference.

### 2.2 Qualify 260-second SFT KV fallback

**Contract / acceptance:** Compare scoped BF16 CUDA KV offload against native cache at identical settings; collect token/CFG geometry, transfer, parity and memory; reject unsupported geometry and persistent shortages.

### 2.3 Separate placement from lifetime policy

**Contract / acceptance:** Document resident/staged/stream/hybrid/sequential/cpu placement vs component lifecycle and legacy modes; avoid presenting overlapping profiles as equivalent.

### 2.4 Unify diagnosis, cold execution and retry

**Contract / acceptance:** Use same candidate/admission functions with fresh memory samples; diagnose is advisory, retries recheck reserves; test changed host availability with same placement.

### 2.5 Compute per-stage resource budgets

**Contract / acceptance:** Account for weights, activations, KV, allocator, codec, VAE and CPU/GPU headroom, bounded duration/batch/token geometry and unknown measurements.

### 2.6 Preserve host/desktop reserves

**Contract / acceptance:** Test threshold boundaries, partial samples, pressure, pinned allocations and OOM; marginal VRAM resample remains bounded to current policy, never bypassing limits.

### 2.7 Make automatic strategy explainable

**Contract / acceptance:** Return selected/rejected candidates, measured vs estimated bytes, constraints, effective lifecycle and user-facing reason; stable machine keys.

### 2.8 Evaluate measured adaptive planner

**Contract / acceptance:** Use bounded per-device/model/revision/stage observations, conservative cold defaults and outlier rejection; validate estimates before replacing heuristics.

### 2.9 Qualify CPU execution and thread budgets

**Contract / acceptance:** Respect affinity, scoped intra-op cap and restoration; measure real CPU inference, responsiveness and memory; no blanket speed claim.

### 2.10 Consolidate legacy modes only after approval

**Contract / acceptance:** Inventory six user modes and migrations, preserve explicit settings and fallback semantics; no forced UI/default change on maintenance.

## 3.0 Managed installation and runtime setup

**Priority:** P0. **Ownership / inspection:** scripts/build_installer.py; scripts/verify_installer.py; scripts/prepare_python.py; scripts/prepare_bootstrap.py; scripts/check_runtime.py; backends/ace_step/runtime_setup.py; cmake/Installer.cmake; tests/test_runtime_setup.py.

Thin native setup by default, optional offline runtime. External Python and checkpoints are user-owned; installation, repair and purge cannot destroy them.

### 3.1 Measure installer and clean no-Python setup

**Contract / acceptance:** Measure exact setup with verified uv included against 200 MiB guard; install on clean native host, bootstrap approved CPython, venv, dependencies, worker handshake and inference separately.

### 3.2 Verify removal, reinstall, upgrade and purge

**Contract / acceptance:** Test actual A-to-B revision upgrade, component removal/reinstall, interrupted upgrade and purge; preserve audio, checkpoints, external Python and config.

### 3.3 Document thin versus offline packaging

**Contract / acceptance:** docs/distribution.md and CMakeLists.txt distinguish setup and optional offline payloads.

**Baseline evidence only:** docs/distribution.md; CMakeLists.txt. No fresh execution is asserted.

### 3.4 Discover and reuse compatible interpreters

**Contract / acceptance:** Probe explicit interpreter, venv/Conda, PATH, uv and platform locations; validate executable/prefix/architecture/imports without modifying selected environment.

### 3.5 Verify ACE Python range separately from ABI3

**Contract / acceptance:** Check selected upstream requires-python (hosted pin >=3.11,<3.13); ABI3 imports across 3.10–3.14 do not imply inference compatibility.

### 3.6 Create isolated dependency overlays

**Contract / acceptance:** Reference only explicitly selected external package roots; constrain inherited versions, use private pip, fail conflicts without downgrading system packages.

### 3.7 Qualify CPU/CUDA recommendations

**Contract / acceptance:** Use actual driver and Python compatibility, wheel availability and import/CUDA probe; keep user confirmation and no silent precision/device change.

### 3.8 Maintain pinned bootstrap and wheel locks

**Contract / acceptance:** Verify official uv hash, review security advisories and CPython catalog; Linux CPU/cu128 locks, add reviewed Windows/macOS locks and portable wheelhouses.

### 3.9 Handle offline and unavailable dependencies

**Contract / acceptance:** No hidden downloads; expose missing inputs, approved repair options and portable prefix preflight; reject copying nonrelocatable venv.

### 3.10 Own setup process trees

**Contract / acceptance:** Windows suspended child + kill-on-close Job Object, Unix process group where appropriate; cancellation stops owned descendants only; test actual grandchild and Unicode quoting.

### 3.11 Qualify native installer deployment

**Contract / acceptance:** Validate Qt platform/media plugins, Wayland/offscreen conditionals, DLL/RPATH/frameworks, spaces and Unicode, executable identity and signed artifacts separately.

## 4.0 Component lifecycle and resource ownership

**Priority:** P0. **Ownership / inspection:** backends/ace_step/component_lifecycle.py; backends/ace_step/local_worker.py; tests/test_component_lifecycle.py; tests/test_sequential.py.

Four explicit lifecycle strategies remain distinct from placement. A component has an owner, state, identity and release boundary; a weak reference alone cannot prove all aliased storage freed.

### 4.1 Document four lifecycle strategies

**Contract / acceptance:** Offloading = move retained weights to permitted tier; unloading = release and reload from source; lazy = materialize on demand; unloading_lazy = both. Exact implementation constraints remain in adapter.

**Baseline evidence only:** README.md; docs/runtime-priorities.md. No fresh execution is asserted.

### 4.2 Validate Offloading

**Contract / acceptance:** Track CPU/GPU tensor ownership, transfers, retention and activation headroom; preserve weights and output parity on every transition.

### 4.3 Validate Unloading

**Contract / acceptance:** Remove hooks/references and release component at stage boundary; prove no stale use, report retained aliases/cache and reload exact checkpoint.

### 4.4 Validate Lazy Loading

**Contract / acceptance:** Defer unused DiT/LM/text/VAE/codec components until required; test no-LM and unsupported tasks, no eager materialization solely for inspection.

### 4.5 Validate Unloading + Lazy

**Contract / acceptance:** Exercise qualified Turbo split route and other supported configurations; ensure release before subsequent heavy stage, deterministic re-materialization and valid audio.

### 4.6 Qualify automatic lifecycle choice

**Contract / acceptance:** Fresh resource data chooses compatible strategy; explicit user settings retained; compare each strategy across constrained and high-memory hardware.

### 4.7 Define resource ownership state machine

**Contract / acceptance:** Identify absent/deferred/loading/resident/offloaded/releasing/failed states and cache keys; test failure at each boundary, no double release or stale handles.

### 4.8 Bound component keep-alive

**Contract / acceptance:** Retain only compatible warm resources within measured budgets; release on model/runtime/device/precision change and explicit unload.

### 4.9 Test cancellation and cleanup under errors

**Contract / acceptance:** Release owned references and hooks even if one cleanup fails; preserve first error and invalidate unsafe worker; no false successful result.

## 5.0 DiT loading, checkpoint backing and streaming

**Priority:** P0. **Ownership / inspection:** backends/ace_step/checkpoint_backing.py; backends/ace_step/streaming.py; backends/ace_step/sequential.py; backends/ace_step/cuda_audit.py; tests/test_checkpoint_backing.py; tests/test_streaming.py.

Preserve every decoder block and original dtype. Streaming is synchronous bounded tensor movement, not a guarantee of speed or disk streaming; checkpoint-backed reload must retain exact identity.

### 5.1 Qualify native DiT reference

**Contract / acceptance:** Record model architecture, full weight/tensor inventory, seed, forward count and output before optimization.

### 5.2 Verify complete decoder traversal

**Contract / acceptance:** Audit all blocks exactly once per full forward, actual device placement and expected call count; reject unknown geometry or skipped layers.

### 5.3 Validate checkpoint-backed rebinding

**Contract / acceptance:** Validate offsets, names, shapes/dtypes, aliases and identity; compare exact weights and fail closed on changed/missing checkpoint.

### 5.4 Reduce initial DiT materialization

**Contract / acceptance:** Measure native load/rebind peak RSS and I/O; explore direct validated low-memory construction without losing derived buffers or altering computation.

### 5.5 Qualify adaptive group streaming

**Contract / acceptance:** Select groups from live available VRAM minus reserves; prove static/activation headroom and safe one-block retry.

### 5.6 Validate GPU layer cache

**Contract / acceptance:** Compare cache 0 vs bounded 1024 MiB and other safe budgets; record hits, eviction, peak weights and saved H2D, with exact parity.

### 5.7 Measure allocator reclaim

**Contract / acceptance:** Profile incremental host reclaim, page faults, RSSAnon/File, PSS and swap; avoid repeated global GC; prove benefits under matched conditions.

### 5.8 Preserve directional transfer accounting

**Contract / acceptance:** Report logical H2D, D2H and sum separately; distinguish avoided return from cache avoided upload, never claim PCIe counters.

### 5.9 Evaluate async prefetch after profiling

**Contract / acceptance:** Only if transfer bottleneck established; bound pinned host memory and in-flight groups, preserve ordering, error cleanup and parity. Feature branch.

## 6.0 Language model and KV-cache architecture

**Priority:** P0. **Ownership / inspection:** backends/ace_step/lm_loading.py; backends/ace_step/hardware.py; backends/ace_step/sequential.py; tests/test_lm_loading.py; tests/test_hardware.py.

LM is optional and independent of DiT CFG. Keep BF16 native/host/direct GPU and CPU paths explicit; supported cache geometry only, no token truncation or quality downgrade.

### 6.1 Qualify installed LM families

**Contract / acceptance:** Inspect and test 0.6B, 1.7B, 4B where installed and admissible; report unknown or missing separately, avoid treating advertised ID as supported inference.

### 6.2 Compare BF16 host and direct GPU loading

**Contract / acceptance:** Match checkpoint, task, seed, cache and memory state; report load time, RSS, swap, CUDA and final output; do not choose default from uncontrolled pairs.

### 6.3 Implement/qualify direct GPU lazy loading

**Contract / acceptance:** Evaluate exact tensor placement without duplicate host materialization; validate tied weights, dtypes, derived buffers and failure recovery.

### 6.4 Validate native LM cache admission

**Contract / acceptance:** Budget actual layers/heads/head dimensions, context, batch/CFG and workspace; enforce independent host/device requirements.

### 6.5 Verify scoped KV offload fallback

**Contract / acceptance:** Test Transformers DynamicCache support, full-attention Qwen geometry, <=4096 actual tokens and two CFG sequences per current gate; restore original cache policy on all exits.

### 6.6 Qualify long SFT request at physical boundary

**Contract / acceptance:** Reproduce 260 s 1.7B request, compare native vs offloaded cache output and timing; unavailable headroom is a valid rejection, not a reason to lower reserves.

### 6.7 Separate LM sampling and DiT guidance

**Contract / acceptance:** Preserve temperature, LM CFG, top-k/p, repetition and CoT settings; distilled Turbo disables inactive DiT CFG only, saved values survive switching.

### 6.8 Release LM before heavy DiT where required

**Contract / acceptance:** Verify stage release, no stale LM references, bounded cache and exact text/metadata output; track load cost independently.

## 7.0 Audio codec, quantizer, detokenizer and VAE

**Priority:** P0. **Ownership / inspection:** backends/ace_step/audio_codec.py; backends/ace_step/audio_code_cache.py; backends/ace_step/local_worker.py; tests/test_audio_codec.py; tests/test_audio_code_cache.py; scripts/verify_gpu.py.

Native codec remains default; split/verify are opt-in, capability-gated Turbo BF16 routes. Exact selective tensors and derived buffers matter; VAE and latent cache cannot alter signal silently.

### 7.1 Record historical selective codec parity

**Contract / acceptance:** Ledger reports cffc3596 exact 38/38 fingerprints and zero latent differences on RTX 5060; 9aabe7d6 split-only one full DiT materialization. This is historical evidence, not current pin qualification.

**Baseline evidence only:** docs/runtime-priorities.md (2026-12-09 physical codec qualification). No fresh execution is asserted.

### 7.2 Separate Quantizer and Detokenizer ownership

**Contract / acceptance:** Load only required codec tensors/buffers, no full DiT for codec-only work; validate key inventory, constructor dtype and attention implementation.

### 7.3 Qualify split versus native exact parity

**Contract / acceptance:** Reproduce FSQ implicit_codebook issue; compare all tensors, derived buffers and exact latents on same ACE/torch/device pin; reject mismatches, keep native default.

### 7.4 Verify one full DiT materialization

**Contract / acceptance:** In split-only supported text2music route, count materializations, codec release and real audio; verify-mode reference load is not counted as optimization win.

### 7.5 Validate batch-local latent cache

**Contract / acceptance:** Key by exact input, codec identity/config/dtype and scope; bounded bytes and release at batch end; demonstrate miss/hit and identical results.

### 7.6 Expand codec qualification cautiously

**Contract / acceptance:** Test model variants, tasks, durations, batch, checkpoint layouts and hosted ACE pin; reject unsupported combinations before generation.

### 7.7 Validate VAE chunking and output assembly

**Contract / acceptance:** Check chunk boundaries, sample counts, finite stereo signal, peak memory, seam artifacts and cancellation; preserve numerical and audio quality.

### 7.8 Benchmark codec/default decisions

**Contract / acceptance:** Compare controlled native/split/verify timings, memory, disk and transfer; owner-approved default change only after broader parity and safety evidence.

## 8.0 Model catalog, identity and checkpoint acquisition

**Priority:** P0. **Ownership / inspection:** src/model_catalog.cpp; backends/ace_step/model_download.py; src/workspace_settings.cpp; tests/native_core.cpp; tests/test_model_download.py.

Catalog discovery is not proof of completeness, authenticity or compatibility. Model files and versions remain stationary during source upgrades, independently owned from application binaries.

### 8.1 Document model families and supported catalog IDs

**Contract / acceptance:** Source lists Turbo/shift1/shift3/continuous, SFT/base, XL variants and 0.6B/1.7B/4B LMs; no inference claim.

**Baseline evidence only:** src/model_catalog.cpp. No fresh execution is asserted.

### 8.2 Validate safetensors metadata and shard maps

**Contract / acceptance:** Bound header, offsets, tensor shape/dtype arithmetic, duplicate names and shard coverage; test truncation, overflow, inconsistent index and missing files.

### 8.3 Bind model identity to immutable revision

**Contract / acceptance:** Record repo, revision, config, file lengths, strong digest and model family; reject unexpected changes between inspect/admission/load.

### 8.4 Qualify official Hugging Face acquisition

**Contract / acceptance:** Real download, interrupted/resumed transfer, LFS SHA-256 validation, staging and atomic install; existing valid folders never overwritten.

### 8.5 Bound download and disk use

**Contract / acceptance:** Preflight free space, aggregate bytes and staging, limit retries/parallelism; permanent ENOSPC/permission errors not retried; clear progress/cancel.

### 8.6 Qualify progress and resume accounting

**Contract / acceptance:** No duplicate incomplete bytes, monotonic committed progress, meaningful speed/ETA, unknown size explicit and correct resumed offsets.

### 8.7 Validate journaled ACE source migration

**Contract / acceptance:** Crash/fault inject at each rename; separate backup/install phases, lock, preserve checkpoints; ambiguous journals fail closed for manual recovery.

### 8.8 Evaluate multi-interface downloads

**Contract / acceptance:** Prior dual Ethernet/Wi-Fi idea is optional; use OS route/binding capabilities, integrity and resume, avoid bypassing admission, TLS or network limits.

### 8.9 Provide model management UX

**Contract / acceptance:** Installed/available/incomplete filters, size/dtype/revision and estimated hardware hints; explicit repair/download/remove with no deletion of external data.

### 8.10 Qualify auxiliary assets

**Contract / acceptance:** Verify VAE/text encoder/tokenizer and LM dependencies independently; clear missing/incompatible diagnostics and no silent automatic download.

## 9.0 ACE adapter and numerical compatibility

**Priority:** P0. **Ownership / inspection:** backends/ace_step/ace_compat.py; backends/ace_step/config.py; backends/ace_step/local_worker.py; tests/test_ace_compat.py; docs/release-readiness.md.

All ACE-specific imports/private hooks stay in the adapter. Historical local pin f36ff660 and hosted public v0.1.8 dce621408bee8c31b4fcf4811682eb9359e1bc94 are distinct qualification targets.

### 9.1 Pin and qualify public ACE revision

**Contract / acceptance:** Verify hosted tag resolves exactly to declared SHA; install its supported Python and dependencies, real inference matrix; historical local results do not transfer.

### 9.2 Reject mixed checkout imports

**Contract / acceptance:** One worker binds one ACE source; changing source/interpreter requires restart; inspect actual imported paths and prevent stale module reuse.

### 9.3 Version private hook compatibility

**Contract / acceptance:** Check signature, decoder shape, contexts, buffers and behavior for each supported pin; unsupported private layout rejects optimization rather than guessing.

### 9.4 Keep quality/precision explicit

**Contract / acceptance:** Auto/off preserve full precision; quantization only explicit. Test BF16 and approved dtype behavior without silent INT8 or CPU substitution.

### 9.5 Validate task-specific model capabilities

**Contract / acceptance:** Base/SFT/Turbo/XL, LM and task types use correct defaults and compatibility; unsupported paths rejected with precise reason.

### 9.6 Normalize result validation

**Contract / acceptance:** Ensure valid finite audio, output metadata and requested effective parameters; errors remain structured and localized at presentation boundary.

### 9.7 Design future native inference assessment

**Contract / acceptance:** After v0.1.0, compare C++/LibTorch/other viable runtimes using actual ACE dependencies, parity, package size and maintenance; no wholesale rewrite during freeze.

## 10.0 Music generation tasks and parameter contract

**Priority:** P0. **Ownership / inspection:** resources/parameters.json; backends/ace_step/config.py; src/workspace.cpp; src/workspace_queue.cpp; src/generation_request.cpp; tests/test_parameter_schema.py; tests/test_core.py.

Parameter keys, ranges and effective model defaults are language-neutral. Job snapshots immutable. Neither optimization nor UI may silently change musical intent.

### 10.1 Document schema-driven task surface

**Contract / acceptance:** resources/parameters.json declares text2music, cover, repaint, lego, extract, complete, model, duration and DiT/LM settings.

**Baseline evidence only:** resources/parameters.json. No fresh execution is asserted.

### 10.2 Qualify text-to-music manual and idea modes

**Contract / acceptance:** Prompt/lyrics/instrumental, generated metadata, seeds and sample mode produce correct snapshots; validation and errors consistent.

### 10.3 Qualify cover and reference audio

**Contract / acceptance:** Validate source/reference files, format, cover strength and permitted model/task; preserve source and output boundaries.

### 10.4 Qualify repaint interval

**Contract / acceptance:** Validate start/end/duration, mask mode and boundaries; preserve unaffected segments as defined by backend; test invalid and edge requests.

### 10.5 Qualify lego/extract/complete tasks

**Contract / acceptance:** Validate required inputs, model support, instructions and layer outputs; no claim merely because UI option exists.

### 10.6 Validate DiT controls and CFG states

**Contract / acceptance:** Steps, CFG, shift, solver, ADG, interval and timesteps must be task/model-aware; Turbo inactive CFG explained, SFT/base values restored.

### 10.7 Validate LM controls

**Contract / acceptance:** Temperature, guidance, sampling, CoT/meta/language and constrained decoding typed and bounded; unsupported controls disabled without overwriting preferences.

### 10.8 Validate duration, batch, seed and audio format

**Contract / acceptance:** Test schema boundaries, actual frame counts, requested variations and supported encoder; no silent duration/seed changes.

### 10.9 Reconcile frontend and backend validation

**Contract / acceptance:** Use single documented contract and regression fixtures; resolve test-only Turkish errors without leaking translated wire keys.

### 10.10 Add presets/project templates on the feature branch

**Contract / acceptance:** Version and migrate user presets, preserve advanced controls and source paths, no automatic overwrite or invented defaults.

## 11.0 Workspace, themes and localization

**Priority:** P1. **Ownership / inspection:** src/workspace.cpp; src/workspace_settings.cpp; src/combo_popup.h; resources/styles; resources/i18n; tests/test_i18n.py; CMakeLists.txt.

C++23 Qt Widgets, movable docks, native menus/toolbars and external QSS; Dark Gold, Light and System. EN/TR/AZ keys stable; no QML migration or forced shared visual identity.

### 11.1 Document current UI stack and themes

**Contract / acceptance:** README.md and CMakeLists.txt describe Qt Widgets, separate QSS and EN/TR/AZ catalogs.

**Baseline evidence only:** README.md; CMakeLists.txt. No fresh execution is asserted.

### 11.2 Audit dock/menu/toolbar layout

**Contract / acceptance:** Restore/save dock geometry across resize, monitors and DPI; safe reset for inaccessible layouts; editor, queue and library reachable.

### 11.3 Verify QSS control states

**Contract / acceptance:** Review hover/selected/focus/disabled/error for combo, checkbox, slider, table and buttons in both custom themes and native System.

### 11.4 Qualify real KDE Wayland popup behavior

**Contract / acceptance:** Manual pointer/keyboard test on actual compositor; offscreen synthetic smoke remains separate, no false coverage for skipped Wayland assertion.

### 11.5 Improve settings organization and compatibility

**Contract / acceptance:** Runtime, models, placement, lifecycle, codec, cache, LM, threads and diagnostics grouped; preserve saved preferences when incompatible settings masked.

### 11.6 Verify Light/Dark/System transitions

**Contract / acceptance:** Persist mode, follow OS palette in System, avoid hardcoded contrast regressions; test native dialogs and focus.

### 11.7 Ensure complete localization

**Contract / acceptance:** EN/TR/AZ catalog parity, placeholders, glyphs, large text and locale formatting; model IDs, paths, lyrics, prompt and protocol unchanged.

### 11.8 Check accessibility and responsive layout

**Contract / acceptance:** Keyboard navigation, focus order, shortcuts, labels, narrow window, 125–200% DPI and long translations; avoid expensive decoration.

### 11.9 Improve diagnostics and progress UX

**Contract / acceptance:** Show stages, effective settings, estimated/actual memory and actionable failures without freezing GUI; avoid exposing private paths in exported reports.

## 12.0 Queue, projects and durable job state

**Priority:** P0. **Ownership / inspection:** src/generation_controller.cpp; src/workspace_queue.cpp; src/workspace_runtime.cpp; src/workspace_library.cpp; src/local_session.h; tests/cli_smoke.cpp.

One authoritative queue and one owned inference worker across GUI, CLI, headless and MCP. Job IDs stable; retry creates lineage; no extra GPU worker per client.

### 12.1 Validate immutable job snapshots

**Contract / acceptance:** Enqueue copies all parameters and source/model/runtime identity; later UI changes cannot mutate waiting jobs.

### 12.2 Enforce job state transitions

**Contract / acceptance:** Queued/running/terminal, cancel/retry/pause/resume, stale events and progress; each terminal state emitted once; pause does not stop active work.

### 12.3 Persist durable job state

**Contract / acceptance:** Define versioned atomic records, crash/restart recovery and incomplete outputs; never auto-resume expensive jobs without clear user policy.

### 12.4 Preserve project and draft state

**Contract / acceptance:** Version project schema, restore editor/docks/settings, explicit save/open/recovery; separate draft and queue snapshots.

### 12.5 Bound queue/history resources

**Contract / acceptance:** Limit pending jobs, job record sizes, diagnostics and output reservations; pagination and clear full-queue errors.

### 12.6 Handle retry and idempotency

**Contract / acceptance:** Retry gets new ID and retry_of, retain original terminal record; exact key replay returns old ID; conflicting payload rejected.

### 12.7 Qualify warm worker and repeated generation

**Contract / acceptance:** Run compatible consecutive jobs without new worker, then change model/ACE/device settings; verify warm retention vs explicit unload, memory and correctness.

### 12.8 Ensure cancellation and partial output safety

**Contract / acceptance:** Stop owned worker, quarantine incomplete outputs and preserve other jobs; UI/CLI state consistent on error and app close.

## 13.0 Audio library, playback and export

**Priority:** P1. **Ownership / inspection:** src/audio_library.cpp; src/audio_player.cpp; src/workspace_library.cpp; tests/native_core.cpp.

Library is local user data; Qt Multimedia handles playback independently from inference. Generated audio must not be lost by package uninstall, filtering or export.

### 13.1 Validate library identity and metadata

**Contract / acceptance:** Stable canonical path/record ID, atomic metadata, missing files and duplicates; preserve history and selected visible item. Planned public song metadata is separated from private generation snapshots and immutable history in 24.1–24.4.

### 13.2 Bound large-library scanning and filtering

**Contract / acceptance:** Reuse rows and defer expensive metadata/artwork; benchmark large library without rebuilding on each keystroke or blocking GUI. Apply demand-only history residency 24.9 if/when approved; no eager full private snapshots in table rows.

### 13.3 Qualify playback and output-device switching

**Contract / acceptance:** Actual audio on Linux/Windows/macOS; play/pause/seek/end, changing output, interruptions and backend errors; no stale controls.

### 13.4 Validate audio file formats

**Contract / acceptance:** WAV/wav32/FLAC/MP3/Opus/AAC where encoder/backend supports; check headers, frame counts, metadata and failure semantics.

### 13.5 Provide safe export and naming

**Contract / acceptance:** Explicit path, collision confirmation, atomic copy/write and preserve original file; no hidden overwrite or external deletion. Metadata/cover/lyrics export options are planned in 24.6, preserving original audio and private history.

### 13.6 Improve waveform and editing later

**Contract / acceptance:** Optional waveform, trim/markers and lightweight project arrangement only on the feature branch and profiling; no premature full DAW rewrite.

### 13.7 Integrate YoungLion Music Player later

**Contract / acceptance:** Preserve approved same-device file/library contract; optional account-free Local Link publisher is planned in 23.0, separate from local automation. Maintain independent applications, no mandatory shared service or network.

## 14.0 Local automation API and CLI

**Priority:** P0. **Ownership / inspection:** src/local_session.h; src/cli.cpp; src/main.cpp; src/workspace_queue.cpp; tests/local_session.cpp; tests/cli_smoke.cpp; docs/local-api.md.

Explicit opt-in same-user local socket/named pipe, separate from worker IPC. No TCP, remote bind or automatic second session. Access scopes are session-wide for same-user processes, not isolation of mutually untrusted apps.

### 14.1 Document v1 protocol and permissions

**Contract / acceptance:** docs/local-api.md specifies 64 KiB LF frames, version/ID/error, --automation flags, methods, bounds and exit codes.

**Baseline evidence only:** docs/local-api.md. No fresh execution is asserted.

### 14.2 Qualify endpoint access across OSes

**Contract / acceptance:** Check owning-user permissions, stale socket race, session lock, Windows pipe ACL and no remote connection; document same-user risk.

### 14.3 Validate bounded request and response framing

**Contract / acceptance:** Malformed/version/UTF-8/oversize, partial frames, timeout, idle connections and response limits; no unbounded GUI blocking.

### 14.4 Qualify read-only and generation scopes

**Contract / acceptance:** Capabilities/status/models/hardware/queue, restricted generate; no source/output/engine overrides, arbitrary shell or secret leakage.

### 14.5 Qualify control and result permissions

**Contract / acceptance:** Targeted cancel/retry, pause/resume, result/diagnostics/library; generation permission also required for resume/retry; verify denied operations.

### 14.6 Verify simultaneous GUI/CLI ownership

**Contract / acceptance:** Concurrent requests see shared records, immutable drafts, exactly one worker and consistent queue; client disconnect does not cancel job.

### 14.7 Validate CLI wait/watch and exit codes

**Contract / acceptance:** Bound polling and timeout; terminal failure vs API/connection error; stable JSON stdout, no duplicate generation retry.

### 14.8 Harden paths, limits and idempotency

**Contract / acceptance:** Canonical existing result files only; validate pagination/IDs, 4096 key cap, no silent eviction; bound client count and request work.

### 14.9 Document language bindings and examples

**Contract / acceptance:** Portable Python/C++ examples over same versioned contract; optional subscriptions and finer grants only after threat model and approval.

## 15.0 MCP and explicit headless operation

**Priority:** P1. **Ownership / inspection:** mcp/resonance_mcp.py; src/main.cpp; src/cli.cpp; tests/test_mcp_bridge.py; tests/cli_smoke.cpp; docs/local-api.md.

MCP is optional zero-dependency stdio JSON-RPC adapter to CLI, not an inference server. Headless explicitly starts the same controller, never auto-launches for clients.

### 15.1 Document MCP and headless entrypoints

**Contract / acceptance:** README.md and docs/local-api.md describe optional MCP stdio and --headless with explicit automation flag.

**Baseline evidence only:** README.md; docs/local-api.md. No fresh execution is asserted.

### 15.2 Qualify MCP initialize and tool schemas

**Contract / acceptance:** Validate supported protocol revision, tools/list 15 current tools, argument typing, errors and structured results, protocol-only stdout.

### 15.3 Verify permissions propagate through MCP

**Contract / acceptance:** Bridge cannot widen Studio scopes or accept arbitrary execution; bound CLI subprocess/timeouts, sanitize errors and paths.

### 15.4 Test headless lifecycle

**Contract / acceptance:** Require automation flag; no window, same queue, correct shutdown, stale endpoint recovery and no implicit secondary worker.

### 15.5 Requalify real GUI/CLI/MCP generation

**Contract / acceptance:** Ledger historical RTX 5060 15 s seed42 Turbo and compiled 15/60/180 runs; rerun exact candidate/public pin, report actual audio and diagnostic evidence.

### 15.6 Qualify host interoperability

**Contract / acceptance:** Test a real MCP host with stdio, executable spaces/Unicode, disconnect/cancellation and tool discovery; document config, no remote HTTP.

### 15.7 Consider subscriptions only after need

**Contract / acceptance:** Bound event buffers, backpressure, per-client permissions and lifecycle; current polling remains valid, defer on maintenance.

## 16.0 Performance measurement and evidence ledger

**Priority:** P0. **Ownership / inspection:** docs/runtime-priorities.md; docs/gpu-validation.md; scripts/verify_gpu.py; scripts/verify_device.py; scripts/gpu_usage.py; backends/ace_step/stage_metrics.py; tests/test_stage_metrics.py; tests/test_gpu_repeat_summary.py.

Measure latency, memory, swap, transfer, CPU, storage and quality independently; no performance claim from uncontrolled comparisons. Keep every report under fixed gpu-validation root with unique run subdirectories.

### 16.1 Record historical device suite

**Contract / acceptance:** Ledger reports dca8b7e2 25 actual inference cases passed; native suite had 31 passed groups, 1 failed, 1 skipped, 1 unavailable; no claim for latest SHA.

**Baseline evidence only:** docs/runtime-priorities.md (2026-12-10 full device regression). No fresh execution is asserted.

### 16.2 Build controlled benchmark matrix

**Contract / acceptance:** 15/60/180 s and 260 s SFT case, pinned seed/model/ACE/torch, each lifecycle and placement, LM/no LM, cold/warm/repeat, actual free memory.

### 16.3 Measure repeat distributions

**Contract / acceptance:** At least 3 controlled runs for meaningful comparisons, record all failures and min/median/max, cache state and environmental differences; no cherry-picking.

### 16.4 Measure host resource cost

**Contract / acceptance:** RSS peak, anon/file/shared independently, PSS/private when supported, min available, process swap and system swap counters distinguished.

### 16.5 Measure device and transfer cost

**Contract / acceptance:** Peak allocated/reserved CUDA, device-wide memory/utilization with timestamp, logical H2D/D2H, cache hits and evictions; utilization not occupancy.

### 16.6 Measure CPU, I/O and stage attribution

**Contract / acceptance:** Process CPU seconds, thread cap, physical Linux I/O, portable counters, faults and nested timings; unknown values remain unknown.

### 16.7 Measure desktop responsiveness

**Contract / acceptance:** UI event-loop latency, queue updates, audio playback and interactive load under inference, low RAM/swap pressure; preserve desktop reserves.

### 16.8 Qualify audio quality independently

**Contract / acceptance:** Exact parity for same deterministic route, finite/non-silent and correct frame count, listening review and task-specific perceptual checks; do not equate valid file with good music.

### 16.9 Record and redact diagnostic bundles

**Contract / acceptance:** Fixed root gpu-validation; unique run ID, revision/model/runtime/settings, report/logs, no weights/WAVs in shared archive by default; redact paths/tokens before sharing.

### 16.10 Turn evidence into policy only with review

**Contract / acceptance:** Use matched tests and acceptance budgets; keep experimental defaults unchanged until reproducible improvements and quality/safety gates pass.

## 17.0 Cross-platform acceleration and portability

**Priority:** P0. **Ownership / inspection:** CMakeLists.txt; src/hardware_monitor.cpp; src/runtime_paths.cpp; backends/ace_step/system_probe.py; .github/workflows/ci.yml; docs/runtime.md.

Source floor Qt 6.4, installer floor Qt 6.7, C++23; Linux/Windows/macOS build qualification is distinct from physical inference. No generic NVIDIA/procfs assumptions.

### 17.1 Record current native CI baseline

**Contract / acceptance:** Development CI #264 at 71c5c2ed7e66 completed success; this is pre-documentation source CI, not real inference.

**Baseline evidence only:** https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49031753365. No fresh execution is asserted.

### 17.2 Qualify Linux physical CUDA

**Contract / acceptance:** Repeat current public ACE pin, installed models and runtime on RTX 5060 and additional NVIDIA tiers if available; X11/Wayland separate.

### 17.3 Qualify Windows physical CUDA

**Contract / acceptance:** Native setup, driver/Python, real inference, cancellation, Unicode paths, Qt Multimedia and restart; record artifact digest and OS/device.

### 17.4 Qualify macOS CPU and MPS

**Contract / acceptance:** Native arm64 installer, Python/framework paths, CPU correctness and MPS separately; no advertised Metal support without qualification.

### 17.5 Qualify portable CPU route

**Contract / acceptance:** Real supported CPU inference across OSes, memory admission and thread caps, audio and cancellation; distinguish correctness from practical speed.

### 17.6 Evaluate AMD ROCm

**Contract / acceptance:** Feature branch explicit device support matrix, PyTorch compatibility, placement/precision/telemetry and parity; CUDA hooks must not accidentally run.

### 17.7 Evaluate Intel XPU and other accelerators

**Contract / acceptance:** Feature branch capability probe, device-specific execution/metrics and fallback policy; unsupported devices fail honestly.

### 17.8 Test host-probe portability

**Contract / acceptance:** Linux procfs, Windows native APIs and macOS sysctl/mach; optional psutil, unknown metrics omitted, no polling-induced resource overhead.

### 17.9 Evaluate additional architecture targets

**Contract / acceptance:** ARM64 Linux/Windows, Intel macOS if justified, packaging and dependency availability; no mobile/browser claim or mandatory platform expansion.

## 18.0 Build, compiled payload and CI

**Priority:** P0. **Ownership / inspection:** CMakeLists.txt; scripts/compile_backend.py; .github/workflows/ci.yml; .github/workflows/installer.yml; tests/test_build_installer.py; tests/test_release_tools.py.

Development source and compiled installer payload are distinct. ABI3 compiles first-party modules only; not a security or anti-tampering guarantee. Keep actual license/source obligations.

### 18.1 Verify exact revision checkout

**Contract / acceptance:** Support SHA-1/SHA-256 Git object formats, no assumed 40-char SHA; verify detached SHA equals event, no tag/publication side effect.

### 18.2 Qualify native build matrix

**Contract / acceptance:** All three OSes configure/build/CTest/staged install; record exact job outputs; Qt version conditionals and plugin deployment checked.

### 18.3 Qualify source Python tests

**Contract / acceptance:** Run full portable suite with skips explained; fake IPC/torch tests are not hardware inference.

### 18.4 Qualify compiled first-party backend

**Contract / acceptance:** Cython 3.2.4 CPython 3.10 Limited API, short build paths, Unicode and ABI3 import matrix 3.10/11/12/13/14; tests no source leakage in release payload.

### 18.5 Verify source vs compiled inference parity

**Contract / acceptance:** Repeat exact fixed-seed physical WAV and output metadata on same qualified pin; historical bit-identical 15 s is scoped evidence.

### 18.6 Resolve hosted installer/candidate failures

**Contract / acceptance:** Inspect candidate #8 logs and fix actual failure; rerun Linux/Windows/macOS installer lanes, preserve acceptance checks.

### 18.7 Pin and inventory build inputs

**Contract / acceptance:** Record CMake/Qt/IFW/compiler/Cython/Python/ACE/uv, hashes, dependency locks and build OS; compare reproducibility where feasible.

### 18.8 Add static and regression gates

**Contract / acceptance:** Use targeted CTest/pytest, protocol/schema/i18n, architecture references and package validators; no suppression of failing cases to green CI.

### 18.9 Keep CI and publication independent

**Contract / acceptance:** Development builds and read-only candidate prep allowed; do not trigger publish, create tag, change authorization or upload public assets.

## 19.0 Release integrity, signing and distribution

**Priority:** P0. **Ownership / inspection:** releases/release.json; releases/assets.json; releases/release.py; .github/workflows/release.yml; .github/workflows/publish.yml; .github/workflows/update-repository.yml; .github/workflows/package-index.yml; docs/distribution.md; docs/release-readiness.md.

v0.1.0 is public. Protect existing releases and evaluate each maintenance patch independently.

### 19.1 Record release identity and gate

**Contract / acceptance:** Match tag, public stable release, approved publisher and signed bytes. Verify the distribution index separately.

**Evidence:** See docs/release-readiness.md for v0.1.0 and open platform checks.

### 19.2 Collect complete immutable candidate

**Contract / acceptance:** Bind source SHA, workflow provenance, version/platform, unique asset inventory, exact sizes and SHA-256, installer PASS reports and integrity-bound SBOM.

### 19.3 Verify independent signing

**Contract / acceptance:** Approved keyring, detached manifest signatures and authorized publishers; protected signing environment and negative tests; no fabricated keys or permission changes.

### 19.4 Qualify platform signing and notarization

**Contract / acceptance:** Windows Authenticode and Apple codesign/notarization as applicable, verify trust on clean client; clearly distinguish unsigned development artifacts.

### 19.5 Qualify signed IFW feed and freshness

**Contract / acceptance:** Validate archive length, strong hashes, signatures, rollback/replay and client-enforced authenticity; legacy SHA-1 only for compatibility.

### 19.6 Test release preflight

**Contract / acceptance:** Read-only validate actual collected artifacts and approval policy, compare manifest/SBOM/licenses; candidate identity independent of authorization.

### 19.7 Qualify package-manager channels separately

**Contract / acceptance:** Arch/AUR, APT, RPM/COPR, portable tar.zst/ZIP, WinGet/Scoop/Homebrew/AppImage; recipes and clean-client install/upgrade before claims.

### 19.8 Keep sandboxed formats deferred

**Contract / acceptance:** Flatpak/Snap conflict with arbitrary host Python/venv and driver access; evaluate explicit isolated runtime approach without weakening confinement.

### 19.9 Optimize shared package storage

**Contract / acceptance:** Measure packages.younglion.xyz quota, repeated Qt/runtime bytes and egress; immutable content-addressed objects, deduplication and retention with verified rollback.

### 19.10 Audit license and SBOM

**Contract / acceptance:** Inventory native, ACE, Python/wheels, Qt, Cython, models and third-party licenses; comply with actual repository license and distribution terms.

### 19.11 Require explicit publication authorization

**Contract / acceptance:** No automatic tag, GitHub Release, channel upload, CDN/feed activation or publisher change. After all gates, present exact candidate for owner decision.

## 20.0 Security, privacy and recovery

**Priority:** P0. **Ownership / inspection:** src/local_session.h; src/runtime_paths.cpp; backends/ace_step/wire.py; backends/ace_step/model_download.py; backends/ace_step/runtime_setup.py; releases/release.py.

Local-first and ad-free. Trust boundaries include downloaded checkpoints/source, external Python, local clients, subprocesses, media and update artifacts. Never promise an OS sandbox where none exists.

### 20.1 Threat-model external Python and ACE source

**Contract / acceptance:** Explicitly selected environment runs code with user privileges; verify identity and paths, warn about untrusted runtimes; no shell interpolation.

### 20.2 Constrain file and subprocess ownership

**Contract / acceptance:** Validate canonical paths and symlinks, owned temp/install/output roots, use argv and bounded environment; never delete unrelated user files.

### 20.3 Validate untrusted model and media metadata

**Contract / acceptance:** Bound parsing/allocations and use safe weights; reject unexpected executable/pickle paths and invalid archives, review dependency risk.

### 20.4 Protect local automation endpoints

**Contract / acceptance:** Same-user access scope, per-operation authorization, no remote network, bounded requests and no unrestricted file reads.

### 20.5 Keep credentials and diagnostics private

**Contract / acceptance:** No tokens, secrets, generated audio or local settings in Git; redact exports, explicit consent for support; no forced telemetry or ads.

### 20.6 Fault-inject recovery boundaries

**Contract / acceptance:** Disk-full, permission denied, process death, interrupted migration/download, corrupted config and installer rollback; old good data survives.

### 20.7 Review dependency and update risks

**Contract / acceptance:** Track upstream vulnerabilities with evidence, pin verified inputs and review remediation; never activate production feed without approval.

## 21.0 Post-release product and engine roadmap

**Priority:** P2. **Ownership / inspection:** README.md; docs/architecture.md; docs/runtime-priorities.md; docs/release-readiness.md.

Evaluate new adapters on the feature branch. Preserve independent local operation.

### 21.1 Define v0.1.x stability backlog

**Contract / acceptance:** After approval/publication, prioritize reproducible user bugs, compatibility, installer/quality fixes and no silent contract change.

### 21.2 Define future v0.2 scope

**Contract / acceptance:** Review durable projects, workflow UX, broader model/device support and integrations; assign versions only with owner approval.

### 21.3 Evaluate BF16/FP8/INT8/INT4

**Contract / acceptance:** Explicit user opt-in, backend/device capability and actual memory/quality/parity tests; never silently quantize.

### 21.4 Evaluate native inference and alternative adapters

**Contract / acceptance:** Compare C++23 native runtime, optional Python worker and future backends against exact parity, portability, licensing and size; only implement after approved design.

### 21.5 Evaluate process isolation and bounded parallel work

**Contract / acceptance:** Only if measured recovery/throughput justifies it; serialized inference default, per-device admission and no duplicate loads or memory overcommit.

### 21.6 Evaluate advanced music/audio workflows

**Contract / acceptance:** Potential multi-track arrangement, stems, audio conditioning and other generation tools; define user need, backend capability, local independence and resource budget first.

### 21.7 Keep optional ecosystem integration

**Contract / acceptance:** Music Player, other YoungLion tools and agents through versioned local API/files; optional content-only LAN publishing is planned in 23.0. No mandatory cloud, account or service.

### 21.8 Define beta/1.0 quality gates

**Contract / acceptance:** Stable documented contracts, reproducible device matrix, crash recovery, accessible UI and safe updates; no promised release date.

## 22.0 Verification, governance and agent workflow

**Priority:** P0. **Ownership / inspection:** AGENTS.md; ARCHITECTURE.md; ROADMAP.md; docs/runtime-priorities.md; docs/release-readiness.md; tests; scripts.

Permanent IDs and precise ranges, narrow evidence, Atomic & Incremental English Conventional Commits. Existing specialized documents remain authoritative for measured results and exact release policies.

### 22.1 Preserve product and owner rules

**Contract / acceptance:** Use full YoungLion Resonance Studio name and existing repo URL; native Qt/C++/QSS, local independent worker, no publishing without explicit approval.

**Baseline evidence only:** AGENTS.md; README.md. No fresh execution is asserted.

### 22.2 Maintain exact architecture references

**Contract / acceptance:** Select smallest leaf, ancestors and prerequisites; sync line ranges automatically, reject unknown/duplicate IDs and invalid parent status.

### 22.3 Reconcile open issue and ledger sources

**Contract / acceptance:** Audit 2026-12-13 found zero open issues in search and list; backlog derives from ledger/readiness/source, not invented tickets. Map future issues to stable briefs.

### 22.4 Separate historical and current evidence

**Contract / acceptance:** Record exact source SHA, artifact digest, ACE/model, Python/torch/device/OS, command, expected/actual and failures. CI/source tests/physical inference distinct.

### 22.5 Maintain fixed validation output root

**Contract / acceptance:** Use gpu-validation with unique child run directories; keep local reports out of source, preserve previous evidence and update ledger when verified.

### 22.6 Isolate release maintenance

**Contract / acceptance:** Check for editor dependencies in the maintenance build and stable feed writes from feature jobs. Reject both.

### 22.7 Maintain incremental commits and review

**Contract / acceptance:** Keep coupled docs/refs together, independent fixes separate, use expected branch SHA and avoid force pushes; explicit main instruction applies to this task only.

### 22.8 End each development conversation with runtime priorities

**Contract / acceptance:** Summarize four lifecycles, automatic selection, codec/DiT/LM/cache, planner, portability/quality and integration blockers; update ledger only with evidence.

## 23.0 YoungLion Local Link Studio publisher

**Priority:** P2 (planned feature branch integration; security/data-integrity is P0 before any future listener). **Ownership / inspection:** src/audio_library.cpp; src/audio_library.h; src/workspace_library.cpp; src/generation_controller.cpp; src/local_session.h (isolation checks only); docs/architecture.md; docs/local-api.md; native CMake and tests. New peer transport paths are proposed.

**Owner request (2026-12-15) — planned, not implemented.** Support user-authorized LAN publishing of completed music and durable collection updates to compatible YoungLion Music Players without account or Internet. The interoperable protocol and receiving behavior are owned by [Music Player architecture 23](https://github.com/YoungLionOrganization/Music-Player/blob/main/ARCHITECTURE.md#230-younglion-local-link-discovery-sharing-and-sync); keep shared fixtures in agreement. Prerequisites: 12 (durable job state), 13 (audio export/identity), 14/15/20 (existing same-user automation and security, not exposed to LAN), 16/17 (resource/portability) and 22.6 (feature freeze). Sequence: 23.1–23.4 scope/identity/events/trust; 23.5–23.6 publishing and authorized transfers; 23.7 UI; 23.8 joint validation. No release/version, feature-freeze override or inference change is implied.

### 23.1 Preserve an isolated, opt-in Studio network boundary

**Contract / acceptance:** YoungLion Local Link is the planned account-free LAN content-sharing capability; protocol authority is [Music Player architecture 23](https://github.com/YoungLionOrganization/Music-Player/blob/main/ARCHITECTURE.md#230-younglion-local-link-discovery-sharing-and-sync). A separately enabled, application-owned, narrowly scoped peer transport may advertise/accept/transfer authorized completed audio and collections on an approved LAN. It is not an HTTP/REST/browser server and must never expose same-user QLocalServer/CLI/MCP, private worker JSON Lines, inference, generation queue, models, private generation prompts/raw lyric inputs, projects, runtime, arbitrary commands or filesystem. Only explicitly published song lyrics and approved portable metadata/art are eligible under 24.7 and peer-specific grants. No required network listener at normal startup, account/cloud or Music Player installation; keep native standalone Studio and existing read-only local history intact. The documentation request does not lift v0.1.0 feature freeze or authorize a release; implement only when owner explicitly authorizes feature work and release gates allow.

### 23.2 Export stable completed-audio collection identities

**Contract / acceptance:** Inspect `src/audio_library.*`, `src/workspace_library.cpp`, `src/generation_controller.*` and actual history writer before selecting the minimal adapter. The publisher exposes user-selected completed history records or explicit export collections, stable origin/collection and per-occurrence IDs, committed monotonic collection revisions, ordered entries, user-approved title/metadata, digest/byte size/format and availability. Use persistent source IDs or a migration map; never expose raw history JSON, host paths, provider URIs, prompts, generation parameters, job diagnostics or model/checkpoint IDs, and do not mutate history solely for network state. Duplicate audio is deduplicated by verified digest without collapsing intentional occurrences. Same-device Music Player's existing manifest stays compatible; coordinate portable origin identifiers or verified digest recognition without breaking older readers. Public song metadata, artwork and lyrics are allowlisted projections specified in 24.1–24.4 and 24.7, distinct from private snapshot and raw inputs.

### 23.3 Publish only successful atomic completion events

**Contract / acceptance:** New successful generation/export commits history and stable readable supported media before notice; subscribe to native completed/library-change events (or existing atomic history watcher), coalesce actual normalized changes and persist revision independent of inference worker lifetime. No partial/failed/cancelled/in-progress files, temporary outputs, recurring full scans or forced model load. Propagate authorized additions/renames/order/removals to linked Players; incomplete or missing history is not an empty snapshot; explicit collection removal produces a tombstone without deleting audio. Reopen Studio after offline edits and reconcile latest durable revision on paired peer reconnect; Player may also detect same-device history update on startup or watcher and publish selected smart collection to another Player. No duplicate event loop or competing origin publishers. Published metadata-only revisions also notify subscribed peers (24.4/24.7), without a new generation or audio transfer.

### 23.4 Discover, pair and authorize compatible Music Players

**Contract / acceptance:** Match Music Player 23.1–23.4; service-scoped mDNS/DNS-SD, explicit scan/advertise toggles, on-link approved interfaces, manual local endpoint fallback, no subnet scan or WAN/relay. Use identical version/capability and authenticated encrypted pairing profile and cross-repository fixtures; QR/fingerprint confirmation and durable protected trust, per-peer/per-collection metadata and separate media grants, reject mismatch/revoke immediately and redact diagnostics. No discovery of all devices, access based on mere LAN presence or widening of local-session permissions. Studio advertises publisher capability, only teaches supported operations; unsupported edit/generate/control requests fail without invoking worker or local API.

### 23.5 Serve one-time sends and linked read-only Studio collections

**Contract / acceptance:** Offer Send via Local Link (copy) and Share/Link collection (persistent owner→subscriber) for completed audio; grant specific paired Player metadata and separately audio. Same snapshots/revision notices, idempotent delivery, ack, offline reconciliation and tombstones as Music Player 23.5–23.8; owner stays Studio, generated/smart membership cannot be edited by remote Player. Link can display/disconnect/revoke selected peers, and remote copy or detach never changes Studio history. Incoming arbitrary playlists, imports that trigger inference, two-way Studio smart edits, remote playback/control and account sync are not part of first milestone. Preserve independent user-owned recordings and ordinary local export. Metadata-only sharing, separate artwork and explicitly published lyrics grants follow 24.7, with embedded-tag disclosure checks.

### 23.6 Deliver media safely without competing with inference

**Contract / acceptance:** Resolve only explicitly granted media ID to a validated completed local record under actual read permission, no arbitrary path or remote file writes. Stream bounded chunks/digest verification, cancel or resume exact digest, quota/rate limit concurrent transfers, protect keys and logs, no new automatic copies on same-device history integration. Honor inference/resource admission, preserve CPU/RAM/VRAM reserves, never start/interrupt worker, load models or change effective numerical settings for Local Link. Offload hash/I/O from GUI, lazy-start peer services, unload idle buffers/discovery on disable, bounded backoff and automatic budget adjustment; keep native Qt floor and use smallest reviewed dependency. Separate socket/file workers and library snapshots from authoritative generation queue.

### 23.7 Provide native controls, consent and link status

**Contract / acceptance:** Qt Widgets/QSS settings and completed library context actions use Local Link / Yerel Bağlantı with visibility/scan, friendly label, nearby and paired devices, confirm/reject trust, collection/media permissions, one-time send/link, last synced revision, offline/pending/transferring/complete/error states, cancel/retry/revoke. Use existing EN/TR/AZ catalogs, native accessibility, Light/Dark Gold/System, no mandatory sign-in or persistent background daemon. Explain only approved completed outputs are shared and never silently enable listener; indicate firewall/blocked multicast/network change; preserve ordinary export and local Music Player manifest integration.

### 23.8 Verify Studio–Player compatibility and isolation

**Contract / acceptance:** Joint version/schema fixtures with Music Player 23.4 and its 23.14 matrix, simulated native peers and actual Linux/Windows/macOS Studio to desktop and Android Player on the same LAN. Reproduce: complete a new generated track, atomically publish history, Player existing linked playlist updates once, other trusted Player receives latest metadata and auto-downloads missing authorized audio if enabled; offline peer reconnects, no duplicate audio/history, playback remains usable, no change to inference quality. Test denied/revoked trust, incompatible versions, malformed paths/frames, missing/partial outputs, wrong hash/out of space, disabled listener/network, multiple interfaces, permission failures, stopped Studio and independent same-device watcher. Verify local IPC/MCP/CLI remains same-user only and private worker unreachable over LAN, no model loads or secrets from a peer, no inference regressions; report actual vs simulated tests and measured host/resource cost. Development CI only; no release tag/package/publication or inferred freeze exception. Qualify approved rich metadata and private-generation isolation using 24.8.

## 24.0 Published track metadata and lyrics

**Priority:** P2 (planned feature branch feature; privacy, file integrity and backward compatibility P0 before any future delivery). **Ownership / inspection:** src/audio_library.h; src/audio_library.cpp; src/workspace_library.cpp; src/generation_controller.h; src/audio_player.cpp; existing project/history schema and resources/translation catalogs; docs/architecture.md; native tests. New published projection/editor/sidecar paths are proposals.

**Owner request (2026-12-15) — planned, not implemented.** Keep the existing private project and inference result metadata, but provide clean optional song details, artwork and lyrics for completed output in Studio and a portable published projection for Music Player. [Music Player architecture 24](https://github.com/YoungLionOrganization/Music-Player/blob/main/ARCHITECTURE.md#240-rich-track-metadata-artwork-and-lyrics) owns shared format/fixtures. Prerequisites: 10/12/13 (request snapshots, history, export), 11 (native UX), 16/20 (performance/privacy), 22.6 (feature freeze); local projection and UI/export 24.1–24.6 after explicit approved feature work with mandatory demand-only record lifetime 24.9 from the first increment, Local Link metadata 24.7 after corresponding 23.x gates and Music Player 24.10, joint evidence 24.8/24.9. No required model loads, cloud account, API server or release/version authorization.

### 24.1 Separate published song metadata from private generation state

**Contract / acceptance:** Align public Track Metadata object and exact schema/fixtures with [Music Player architecture 24](https://github.com/YoungLionOrganization/Music-Player/blob/main/ARCHITECTURE.md#240-rich-track-metadata-artwork-and-lyrics). Existing `Workspace::appendAudio` constructs `history.json` records with title, path, date, project snapshot, `meta.metas` (including BPM fallback) and engine; `AudioLibrary` publishes via QSaveFile, and the history also restores original drafts. Preserve historical private project snapshots/restore behavior and immutable job data. Add a separately versioned, explicit published projection per completed record (stable ID/revision, user title, artist/album/album artist, credits/style/genre, date/language, cover/lyrics references, supported music facts BPM/key/time signature and technical/attribution when known). Only confirmed/provenance-labeled values; distinguish requested/generated metadata and measured audio facts, never put raw project, prompts, engine internals/seed, checkpoints, arbitrary paths or logs in public projection. Allow independently editing published fields without silently modifying request snapshot, numerical parameters, original media bytes or historical restore semantics. Existing legacy records still read title/path and compatible metadata; missing metadata optional. The published and private detail payloads have mandatory demand-only lifetimes under 24.9; no duplicate full records retained in library rows.

### 24.2 Preserve and expose user-selected song lyrics

**Contract / acceptance:** Distinguish actual public song lyrics from the immutable private prompt, raw generation lyric instruction and draft. Capture a faithful candidate from explicit generation lyric fields/result when available; retain language, stanza line breaks and origin, indicate request-provided/generated/editable lyrics vs actual transcription (not verified sung transcript). Instrumental mode or missing result text must not invent lyrics or display prompt. Studio local details can show user-authorized lyrics, edit/copy/import .txt/.lrc and explicitly choose Publish lyrics to Player (off by default for historical/private input and remote sharing; explicit publication for new tracks with preview). Do not automatically derive public lyrics from prompt or expose private context; no transcription/generation API needed and no timing unless trustworthy supplied. Same-device bridge reads only published projection, Local Link has separate peer lyric grant. Preserve older project restore and source text regardless of public edit/removal; remote peers cannot edit Studio generation state.

### 24.3 Manage artwork, musical metadata and optional external audio imports

**Contract / acceptance:** Native completed-audio records may attach user-selected/imported cover or use embedded cover from media; no required image model, generation service/account or forced placeholder saved as real art. Reuse Qt media metadata and shared normalization where feasible; associate artwork and lyrics with stable record identity, hash/size/type, validate content/limits/grants, lazy-load bounded thumbnails and detail assets, strip private metadata from derived shared artwork. Allow published title/artist/album/genre/credits, BPM/key/time signature, language/date and optional source attribution; read actual supported audio format/duration/rate/channels while distinguishing request from result. Existing library history import remains compatible; optional attached metadata for supported user-imported audio (including Suno only when tags/sidecars actually contain data) follows the common contract, not a promise of external vendor integration. Keep original assets and generation metadata immutable; cover/lyrics changes never invoke models or reload inference. Only decode artwork or parse lyrics for an active consumer and release after final use per 24.9.

### 24.4 Publish atomic metadata revisions and compatible local handoff

**Contract / acceptance:** Extend history compatibly or introduce narrowly scoped companion projection after reviewing existing `AudioLibrary::save`/`Workspace::appendAudio`; no raw history exposure to peers. Atomic QSaveFile transaction for canonical publication, stage validated companion assets before referenced revision; no inconsistent dangling asset advertisement. Existing local Music Player uses title/path fallback; new reader reads only explicit public fields and approved associated art/lyric assets through user-granted paths. Preserve stable ID and monotonic metadata revision for additions, field edits, removal and restart; record source/metadata provenance; emit change only after successful commit, coalesce unchanged state, distinguish missing/invalid history from explicit empty/removal. Updating metadata alone should notify existing watcher and Local Link subscription without changing audio digest or recording identity. Preserve additive library, previous usable state on partial write/disk-full, and do not scan/rebuild or transfer whole history repeatedly. Audio and public metadata export are independent of running inference.

### 24.5 Keep Studio library and song details uncluttered

**Contract / acceptance:** Keep current native history table compact (title/format/date/BPM where currently present), no flood of columns or full prompt/lyrics in table rows. Existing playback selection stays independent of metadata selection. Add a Track details action/optional dock or compact detail panel with cover, name, artist/album/style and relevant music facts; Lyrics as separate readable plain/timed view, Details collapsed for file technical/source and explicitly authorized published metadata. Private production settings/restore project remain existing distinct Studio workflow; clearly label private generation text versus shareable song lyrics and use publication/visibility controls with preview. Edit explicitly, retain selection/filter/scroll, hide absent fields, no decorative badges or unrelated model controls. Use native Qt Widgets/QSS, existing Light/Dark Gold/System, EN/TR/AZ translation keys, keyboard/large text and narrow/wide layout; never translate user lyrics/prompts. Test long lyrics, absent art, Unicode/RTL, cancellation, delayed assets and unwritable destination. Use 24.9 for selection/playback/panel switch lifetime, cancel late requests and keep only bounded summary pages and explicit detail.

### 24.6 Export audio with optional portable published metadata

**Contract / acceptance:** Existing `Workspace::exportSelected` is a byte copy; preserve fast unchanged-audio path. Add explicit export choices: audio only (disclose existing embedded tags), audio + versioned metadata sidecar/approved cover/plain or timed lyrics, and supported embedded metadata into a new copy only if writer and container verified. The public projection is allowlisted; never bundle private project, prompt, raw history, diagnostics or checkpoints. User preview, sanitized basename, no traversal/overwrite without confirmation, atomic staging of output and companion manifest; if any optional asset fails report partial status/rollback instead of claiming complete. Keep source original and immutable job history, no unnecessary re-encode, disclose unsupported fields and round-trip behavior. If audio already embeds excluded data, allow original only when its embedded optional fields match the user's export choice; otherwise offer verified sanitized copy with distinct digest. Prohibited private Studio fields cannot appear in the public package; block when redaction cannot be validated. No AI/model requirement for metadata editing or export.

### 24.7 Include approved metadata assets in Local Link publication

**Contract / acceptance:** Update Studio 23.1–23.8 to publish only Music Player Track Metadata v1 capability and approved public fields, cover and published lyrics with distinct preview/grants; no private prompt/raw lyric input, raw history, job snapshot, model/seed or filesystem exposure. Owner publishes committed revision regardless of changed playlist membership; paired subscriber applies new data once without audio resend if digest unchanged; separate content-hashed cover request, bounded plain/timed lyrics, scoped metadata-only vs audio transfer. Handle revoked/removed fields and origin revisions without deleting user files; prior recipients cannot be remotely forced to forget copied data. Inspect original embedded tags before sharing excluded fields; block unsafe redaction assumptions, require matching explicit grant for optional embedded artwork/lyrics or a verified sanitized copy, and block original bytes with prohibited private fields as documented in Music Player 24.10. Keep same-device read-only projection and permissions, no model load/worker/CLI/MCP exposure, compatible older peers and no automatic forwarding of private input. Shared synthetic contract fixtures in both repos. Stream approved public metadata/asset records, releasing each transfer's transient payload after use under 24.9.

### 24.8 Qualify published metadata, inference isolation and interoperability

**Contract / acceptance:** Test legacy/current atomic history, snapshot/restore integrity, explicit public vs private projection, title/date/BPM provenance (requested vs measured), missing/generated/edited lyrics and optional timed text, artwork hash/revision/image bounds, metadata-only edits and repeated events, sidecar/embedded export round trip where supported, malformed history/paths/oversized art/lyrics, excluded metadata in original audio, disk-full/restart/permission denial. Demonstrate completed track with authorized cover/lyrics in same-device Music Player and linked Android/desktop Player, update public lyrics/cover without new audio transfer or inference and preserve local user override. Validate local automation unchanged, unauthorized peers cannot retrieve private fields or media. Native Linux/Windows/macOS and actual receiver platform evidence separate from generated synthetic fixtures; measure large history, GUI responsiveness, RAM and delivery bytes. Keep inference admission, resource policies, actual job parameters, private snapshots and release feature freeze unchanged; no public release authority. Include demand-only history migration and last-consumer release/counter tests from 24.9.

### 24.9 Enforce demand-only published metadata and history unloading

**Contract / acceptance (owner clarification 2026-12-15; mandatory Unloading + Lazy Loading):** Apply [Music Player 24.13](https://github.com/YoungLionOrganization/Music-Player/blob/main/ARCHITECTURE.md#2413-enforce-demand-only-metadata-lifetime-and-immediate-unloading) to Studio's completed-audio library. Existing `src/audio_library.*` owns a QJsonArray history and `src/workspace_library.cpp` may store full records in table item user data: inspect and refactor this actual eager path when approved, do not keep all private snapshots/lyrics/art in memory and claim a lazy UI alone. Maintain lightweight stable IDs/path references, title/format/date/BPM summary only in bounded pages/visible table/model; persist original complete records, private generation/project snapshots and public published metadata separately or via a compatible indexed/streaming history representation. Migration must preserve `history.json` legacy read/import, atomic commit, local Music Player discovery and Restore Project semantics without requiring a full decoded rich-record collection resident at startup/refresh. The implementation may use a small transactional index and separately persisted detail records/projections or a bounded streaming/offset adapter after measuring; preserve old file readability and prior state, no unconditional second full history copy or eager scan of every audio tag/cover/lyrics. Keep current authoritative generation jobs/worker snapshots separately owned, never release active inference data because a library row changes.

**Lifetime/state contract:** Demand-load only current playback display subset and explicitly opened selected Track details/Lyrics/artwork/Restore Project or publication/export operation, not all history records. Each operation has a short-lived record ID/revision/generation/consumer lease; close panel, switch selected/playing track, cancel export, stop, suspend or leave screen releases that consumer, clears full record/lyrics/timing/art/decode buffers/table roles and cancels late work; default now-playing panel follows new track, old data releases on final consumer, explicit still-open separate detail view may hold only one required record. Reopen loads persisted data on demand; no previous-track rich-cache or hidden retained full QJsonObject/QVariantMap rows, do not carry private generation snapshot in public projection/model. Bound visible thumbnails/summary pages separately; explicit Restore Project may load one immutable snapshot and transfer ownership to current editable draft, then release transient record; preserve draft and active job ownership. Offload reads/parse/image work and publish/send via bounded record/chunk processing, release after durable commit or transmission; no forced model load or extra competing GUI/CPU/RAM/VRAM reservation. Disk records, original audio and approved persistent assets are retained; do not confuse app memory release with OS allocator/page-cache RSS or deletion of history/files.

**Acceptance / instrumentation:** Launch/reopen large history with no full-rich eager parse/materialization and bounded summary rows, private fields not present in UI table/published projection. Open and close track details/lyrics, switch A→B, rapidly reselect with delayed A result, multiple explicit consumers and last lease, restore selected project (draft survives), edit/publish metadata with no full library materialization, authorized Local Link export/transfer/cancel, actual playback while generation active. Test zero retired-record app-owned rich payload after final lease and bounded jobs/counters, repeat 100+ switches and measure host memory plateau, GUI timings, retained draft/queue and unchanged audio/inference resource admission; old history import/export, restart, corrupt record and missing asset remain functional. Source tests and actual desktop/inference qualification separated. No automatic widening of current v0.1.0 feature freeze, no publication or inference behavior change from documentation.

## 25.0 Audio project and edit transactions

Target design. Keep manual markers independent of inference. An immutable decoded PCM source belongs to a project with a digest, rate and channel order. Convert decimal seconds once by rounding half up to integer frames. Each [a,b) covers all channels. A child revision points to its parent and a content-addressed replacement plus stem, source hash, recipe, checkpoint revision, seed and variant. Read context without write authority. Compensate documented latency and padding, convert only generated material, reject ambiguous alignment and short results. Preserve N, layout and format. Crossfade inside the selection. Require explicit modes for duration or global changes. Never normalize the full mix.

Snapshot the accepted revision at enqueue. Only an explicit acceptance can move the head after a revision check. Stage chunks before atomic metadata replacement. Keep a recovery journal. Undo moves a pointer. Relink by hash and migrate copies before retiring old schemas. Collect unreachable chunks only after checking all retained branches. Export completed masters atomically to the library. Keep previews, rejected variants and transient stems private. Preserve player discovery and the content-only boundary in 23.

### 25.1 Repaint a chorus

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver repaint a chorus. Select 42–58 s, edit two lines of chorus two and loop A/B at matched position. Accept, undo, redo, reopen and export WAV. Verify lyrics and beat on licensed audio. Evidence pending in docs/delivery.md under 25.1. ACE weights and listening.

### 25.2 Repaint an instrumental bridge

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver repaint an instrumental bridge. Repeat 25.1 without vocals and listen for boundary clicks. Evidence pending in docs/delivery.md under 25.2. ACE weights and listening.

### 25.3 Preserve PCM

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver preserve pcm. Compare each channel outside against the previous revision at 44100/48000 Hz mono/stereo. Require nonzero changed interior, edge and overlapping edits. Evidence pending in docs/delivery.md under 25.3.

### 25.4 Reject bad alignment

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver reject bad alignment. Test negative, reversed, overflowing, one-frame, model minimum, delay and short output with no mutation. Evidence pending in docs/delivery.md under 25.4.

### 25.5 Decode lossy input once

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver decode lossy input once. Reopen MP3/AAC projects and compare lossless export to decoded PCM. Evidence pending in docs/delivery.md under 25.5.

### 25.6 Recover transactions

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver recover transactions. Kill worker, cancel, exhaust disk, deliver stale results, migrate old format, relink and prune without losing accepted edits. Evidence pending in docs/delivery.md under 25.6.

### 25.7 Edit named sections

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver edit named sections. Repeat verse and chorus IDs, adjust timing, lyric lines, tempo, meter, key, instruments, style and locks. Preview ambiguous commands. Evidence pending in docs/delivery.md under 25.7.

### 25.8 Mix real stems

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver mix real stems. Import aligned stems, solo/mute/gain, renew only drums, null-test locked vocals and export aligned WAVs. Check phase, clipping and leakage for mix + new − old. Evidence pending in docs/delivery.md under 25.8.

### 25.9 Navigate the timeline

P0 · feature · Requires 1, 9, 10.3–10.5, 10.9, 11, 12, 23. Deliver navigate the timeline. Test waveform pyramid, zoom, time entry, beat snap, keyboard, A/B, selection retention, locales, DPI and narrow themes. Evidence pending in docs/delivery.md under 25.9.

## 26.0 Local model execution

Extend the shared immutable queue and local session validation across GUI, CLI, headless and MCP. Dispatch typed capabilities via private QProcess JSON Lines. One manager serializes incompatible environments and releases unneeded resources between stages. No arbitrary commands or network listener. Bind intermediate outputs to revision and input digests. Retry only failed nodes, cascade cancellation and invalidate descendants on changes. Show missing, incompatible, license pending, untested, ready and error separately. Probe only user-selected roots, validate pinned provenance, language, license, size and free space before approved resumable staging. Repair and remove only owned files. Keep private content out of logs.

Separate resident/staged/stream/hybrid/sequential/cpu from offloading/unloading/lazy/unloading_lazy. Explain automatic placement with measured reserves. Keep native codec and zero layer cache. Never alter musical settings. Use distinct gpu-validation subdirectories for cold/warm/repeat measurements on 14 GiB CachyOS KDE Wayland and separate platform runs. Record wall, CPU, RAM, swap, VRAM, disk and both transfer directions. Unknown stays unknown.

### 26.1 ACE-Step 1.5 Turbo

P0 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver ace-step 1.5 turbo. Generate and repaint with exact checkpoint, verify 25.1–2. Evidence pending in docs/delivery.md under 26.1. Local checkpoint, rights and device evidence pending.

### 26.2 ACE-Step 1.5 SFT

P0 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver ace-step 1.5 sft. Compare real generation and interval support, check 260 s + 1.7B fallback. Evidence pending in docs/delivery.md under 26.2. Local checkpoint, rights and device evidence pending.

### 26.3 ACE-Step 1.5 Base

P0 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver ace-step 1.5 base. Test cover, lego, extract and complete independently with instrument instruction. Evidence pending in docs/delivery.md under 26.3. Local checkpoint, rights and device evidence pending.

### 26.4 Demucs

P0 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver demucs. Separate a real mix, listen and export aligned stems through 25.8. Evidence pending in docs/delivery.md under 26.4. Local checkpoint, rights and device evidence pending.

### 26.5 Whisper large-v3-turbo

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver whisper large-v3-turbo. Edit AZ/TR/EN speech and song transcripts, export TXT and timed SRT/VTT. Evidence pending in docs/delivery.md under 26.5. Local checkpoint, rights and device evidence pending.

### 26.6 Qwen3-ASR 1.7B

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver qwen3-asr 1.7b. Repeat 26.5 with supported timestamps or explicit plain text. Evidence pending in docs/delivery.md under 26.6. Local checkpoint, rights and device evidence pending.

### 26.7 DeepFilterNet

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver deepfilternet. Measure delay and A/B speech cleanup before transcription and subtitles. Evidence pending in docs/delivery.md under 26.7. Local checkpoint, rights and device evidence pending.

### 26.8 Stable Audio Open Small

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver stable audio open small. Render a short licensed effect and place at cursor. Evidence pending in docs/delivery.md under 26.8. Local checkpoint, rights and device evidence pending.

### 26.9 Stable Audio Open 1.0

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver stable audio open 1.0. Test duration limits and preview loop on a new layer. Evidence pending in docs/delivery.md under 26.9. Local checkpoint, rights and device evidence pending.

### 26.10 Qwen3-TTS

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver qwen3-tts. Regenerate a line and place speech on timeline. Evidence pending in docs/delivery.md under 26.10. Local checkpoint, rights and device evidence pending.

### 26.11 VoxCPM2

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver voxcpm2. Test line replacement and language limits separately. Evidence pending in docs/delivery.md under 26.11. Local checkpoint, rights and device evidence pending.

### 26.12 Azerbaijani Zenfira

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver azerbaijani zenfira. Identify local checkpoint and rights before AZ speech test. Evidence pending in docs/delivery.md under 26.12. Local checkpoint, rights and device evidence pending.

### 26.13 RVC

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver rvc. Separate, convert authorized vocal with pitch/index settings and remix as a new layer. Evidence pending in docs/delivery.md under 26.13. Local checkpoint, rights and device evidence pending.

### 26.14 Manage models and chained jobs

P1 · feature · Requires 1, 3, 9, 21.4, 25.3. Deliver manage models and chained jobs. Test missing model, environment switching, retry, cancellation, verified resume, update, repair and safe removal across task layouts. Evidence pending in docs/delivery.md under 26.14.

## 27.0 Creative operations

Use local processing only. Compare the requested change, boundaries, timing, melody, timbre and language with a licensed reference. Speech and transcription do not prove singing or translation.

### 27.1 Arrange around reference

P1 · feature · Requires 25, 26. Deliver arrange around reference. Render a separate revision and listen for rhythm and guitar alignment. Evidence pending in docs/delivery.md under 27.1. Model and listener evidence pending.

### 27.2 Map humming to instrument

P1 · feature · Requires 25, 26. Deliver map humming to instrument. Render a separate revision and listen for pitch and phrasing. Evidence pending in docs/delivery.md under 27.2. Model and listener evidence pending.

### 27.3 Add a layer

P1 · feature · Requires 25, 26. Deliver add a layer. Render a separate revision and listen for sync and leakage. Evidence pending in docs/delivery.md under 27.3. Model and listener evidence pending.

### 27.4 Extend a song

P1 · feature · Requires 25, 26. Deliver extend a song. Render a separate revision and listen for continuity across the explicit duration change. Evidence pending in docs/delivery.md under 27.4. Model and listener evidence pending.

### 27.5 Change genre

P1 · feature · Requires 25, 26. Deliver change genre. Render a separate revision and listen for arrangement and identity. Evidence pending in docs/delivery.md under 27.5. Model and listener evidence pending.

### 27.6 Resing selected lines

P1 · feature · Requires 25, 26. Deliver resing selected lines. Render a separate revision and listen for intelligibility, syllables and rhythm. Evidence pending in docs/delivery.md under 27.6. Model and listener evidence pending.

### 27.7 Translate sung lyrics

P1 · feature · Requires 25, 26. Deliver translate sung lyrics. Render a separate revision and listen for meaning, melody and vocal identity. Evidence pending in docs/delivery.md under 27.7. Model and listener evidence pending.

### 27.8 Replace backing

P1 · feature · Requires 25, 26. Deliver replace backing. Render a separate revision and listen for unchanged locked vocal. Evidence pending in docs/delivery.md under 27.8. Model and listener evidence pending.

## 28.0 Maintenance and Linux delivery

Promote only signed, hash-matched immutable assets after protected review. Keep large bytes on GitHub and use the pinned index with stable semver checks. Never overwrite a newer latest. Record submission, store review, HTTPS resolution and installation separately. Never let the updater mutate package-owned files. On failure preserve user state and the last trusted version. Roll back via a verified earlier package or issue a new patch.

### 28.1 Qt IFW Linux x86_64

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver qt ifw linux x86_64. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.1. Clean client and publication proof pending.

### 28.2 Portable tar.zst

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver portable tar.zst. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.2. Clean client and publication proof pending.

### 28.3 Arch and CachyOS signed Pacman

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver arch and cachyos signed pacman. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.3. Clean client and publication proof pending.

### 28.4 AUR source

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver aur source. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.4. Clean client and publication proof pending.

### 28.5 AUR binary

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver aur binary. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.5. Clean client and publication proof pending.

### 28.6 Debian and Ubuntu signed APT

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver debian and ubuntu signed apt. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.6. Clean client and publication proof pending.

### 28.7 Fedora signed RPM

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver fedora signed rpm. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.7. Clean client and publication proof pending.

### 28.8 COPR

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver copr. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.8. Clean client and publication proof pending.

### 28.9 AppImage FUSE and extraction

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver appimage fuse and extraction. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.9. Clean client and publication proof pending.

### 28.10 Flatpak portal runtime

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver flatpak portal runtime. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.10. Clean client and publication proof pending.

### 28.11 Flathub review

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver flathub review. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.11. Clean client and publication proof pending.

### 28.12 Snap confined runtime

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver snap confined runtime. Build recipe in clean CI, resolve signed metadata, install, launch, locate worker, upgrade, uninstall, verify user data, roll back and verify public download. Evidence pending in docs/delivery.md under 28.12. Clean client and publication proof pending.

### 28.13 Index stable release

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver index stable release. Inspect dry run, compare hashes, check immutable and latest HTTPS metadata and cache headers. Evidence pending in docs/delivery.md under 28.13.

### 28.14 Qualify next patch

P0 · maintenance · Requires 3, 19.7, 19.9, 22.6. Deliver qualify next patch. Reproduce a real regression, add test, forward-port, check unused semver and exact candidate before release. Evidence pending in docs/delivery.md under 28.14.

### 28.15 Linux per-user launchers and IFW accessibility

P0 · maintenance · Requires 28.1. [Issue #6](https://github.com/YoungLionOrganization/Resonance-Studio/issues/6). Own two XDG entries per installing account, scope repair and removal to the selected prefix, preserve personal data. Test both wizards, application search, launch, upgrade, pinning and purge on Plasma Wayland. Record artifact hash, screenshots and limitations in docs/installer.md. Desktop acceptance pending.

## 29.0 RS-02 development and physical acceptance

Apply 1, 16, 18, 20 and 22 across these leaves. Keep the existing process and trust boundaries. Verify independent behavior automatically. Track physical runs separately in MANUAL_TESTS.md.

The local checks in 29.1.1 through 29.6.1 refer to feature/audio-editing `3ba9b0e6b112d8cef1ef9f149e89fa0efc386da176b007d596f04f7b01af7771` on Debian 13, Python 3.12 and Qt 6.8.3 offscreen. On this revision `python -m pytest -q` passed 250 tests and `ctest --test-dir ../edit-build --output-on-failure` passed 13 tests. Source paths below refer to that revision. Each first child records a narrow result. The second covers delivery checks against the final branch tips. Physical results belong to the third child and can remain pending under RULES.md.

Delivery checks in 29.1.2 through 29.6.2 refer to feature/audio-editing `4b4975eec83135ef7de8e4eecedc9d410c761588acb0d89cdaee19b78cfc6d3a` and, for shared runtime behavior, maintenance/0.1 `231650f6ce75068c9f05c2a87512f8c3f0ea6b91ea2facc8ed0d6643ae72c724`. On Debian 13 with Python 3.12 and Qt 6.8.3 offscreen, `python -m pytest -q` and `ctest --test-dir ../edit-build --output-on-failure` passed 266 and 13 tests. Maintenance passed 224 and 12 using ../maint-build. Development CI passed on Linux, Windows and macOS for [feature](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/52133322614) and [maintenance](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/51419462723). Device and listening checks remain open.

### 29.1 Placement and component ownership

Requires 2, 4–7, 9 and 16. Plan per component using available RAM, VRAM, reserves, workload and capabilities. Exercise automatic and explicit CPU/GPU placement independently of offloading, unloading, lazy and unloading_lazy. Reuse compatible loads, evict idle components, bound KV and checkpoint caches and count full DiT loads. Quantizer and detokenizer must operate independently where supported. Test OOM recovery without silently changing musical parameters or skipping layers.

#### 29.1.1 Check cache identity and component admission

In backends/ace_step/local_worker.py, an unused LM choice does not invalidate a direct DiT load. The controlled worker tests test_direct_dit_ignores_unused_lm_selection and test_managed_cache_tracks_component_guard_inputs in tests/test_worker_protocol.py passed, including changed guard inputs.

#### 29.1.2 Verify placement and recovery on both branches

On both branches tests/test_component_lifecycle.py exercised delayed access, offload, release and reload. Tests in test_worker_protocol.py covered admission changes and OOM recovery without parameter changes. The codec, streaming and LM loading suites checked shard selection, buffer changes, placement restrictions and scoped cache cleanup. These checks do not establish GPU parity or savings.

#### 29.1.3 Qualify real component residency

Run R01 and the GPU cases in MANUAL_TESTS.md, including load counts and matched cold and warm metrics.

### 29.2 Non-destructive timeline

Requires 10, 12, 13, 25 and 27. Use sample boundaries for selections, tracks and locked stems. Cover waveform navigation, repaint, inpainting, extend, crop, split, merge, linear fades and crossfades. Compare original, accepted mix and alternatives. Preserve exterior PCM for every bounded edit. Test undo, redo, save, reopen, autosave, crash recovery and stale writes against deterministic mono and stereo files, including compressed imports.

#### 29.2.1 Check PCM editing, mixer and recovery

The edit CTest in tests/edit.cpp exercised src/edit.cpp with 44.1 and 48 kHz mono and stereo WAVs. Fades, clip outputs, mixer locks, interrupted previews, undo, redo and the extension prefix checks passed. Duration changes produce separate WAVs. The mixer stores references and hashes in the accepted patch.

#### 29.2.2 Verify complete timeline interactions

The edit CTest exercised deterministic 44.1 and 48 kHz mono and stereo WAVs, compressed imports, selection boundaries, previews, locked stems, undo, cancellation and interrupted project recovery. The editor verifies original bytes before playback and keeps duration-changing exports separate. R08–R10 cover listening and physical interaction.

#### 29.2.3 Audition edited recordings

Run E01 and R06–R10 as applicable. Record model execution and listening separately.

### 29.3 Shared adapter services

Requires 1, 3, 8, 9 and 26. Integrate ACE-Step, Demucs, Whisper, DeepFilterNet, Stable Audio Open, Qwen3-ASR, Qwen3-TTS, VoxCPM2 and RVC in that order. Discover installed assets and validate identity, isolation, capabilities, device and memory estimates, parameters, progress, cancel, errors, lifecycle and I/O as applicable. Require real execution paths, explicit installation and voice consent, offline failure and cleanup.

#### 29.3.1 Check local adapter dispatch and installation

The registry in backends/ace_step/audio_tasks.py and worker routing in local_worker.py passed tests/test_audio_tasks.py and tests/test_worker_protocol.py. tests/test_clip_install.py used local fixture bytes and tests/test_rvc.py used synthetic model fixtures. The runtime_paths CTest checked isolated interpreters.

#### 29.3.2 Verify the nine adapter routes

The worker protocol and audio task suites checked the ACE route and eight CPU routes, including inventory, consent, rejection, staging and rollback. The runtime_paths CTest checked interpreter selection. tests/test_clip_pcm.py used real CPU resampling and synthetic inputs. RVC used synthetic ONNX graphs. Local model checks require approved files. Real outputs remain pending.

#### 29.3.3 Qualify real checkpoint execution

Run E02, R02, R06, R07 and R11 using only separately approved model files and voices.

### 29.4 Durable local workflows

Requires 2, 12, 14, 15, 20 and 26.14. One queue serves GUI and local CLI. Persist immutable requests, stable priorities with FIFO ties, dependencies and batch order. Reject cycles, invalid imports and duplicate IDs. Admit only runnable jobs within budget. Test model chaining, pause/resume where supported, cancel, retry, interruption, restart recovery and bounded versioned JSON import/export without implicit execution.

#### 29.4.1 Check memory-aware scheduling and chaining

The generation_controller CTest exercised src/generation_controller.cpp with simulated memory readings, priorities and dependencies. test_vocal_chain in tests/test_audio_tasks.py checked both ASR routes with deterministic WAVs, downstream rollback and per-stage admission. The worker publishes the complete result together.

#### 29.4.2 Verify queue durability and local submission

The generation_controller, native_workspace, local_session and CLI tests covered priorities, memory admission, dependencies, retries, cancellation, paused import and recovery. Only independent new music jobs and their portable dependency chains survive restart. Temporary edit media are excluded. The Demucs to ASR chain stages both outputs together.

#### 29.4.3 Exercise a live worker session

Run R03 and R07 for cancellation, recovery and model switching under actual load.

### 29.5 Workspace controls

Requires 11–14 and 25. Preserve existing shortcuts and dock state. Group menu and toolbar actions around model management, resource monitoring, timeline editing, queue and history. Reveal advanced model parameters on demand. Verify keyboard navigation, localized labels, focus, accessible names, contrast and resizing on narrow and wide layouts.

#### 29.5.1 Check resource readings and workspace controls

The native_workspace CTest in src/workspace.cpp exercised the resource dock with known and missing readings, layout reset and localized action names. Shortcuts for editing, models and the monitor were present.

#### 29.5.2 Verify all workspace states

The native_workspace CTest exercised Turkish controls at 760 × 480 with enlarged text, layout restoration, keyboard shortcuts, translated action and monitor labels, Turbo guidance visibility and a 205-record history. Search retains access to records outside the current 100-row page. Physical accessibility checks remain in R10.

#### 29.5.3 Qualify the desktop experience

Run R04 and R10 on the target desktop and record screen reader and scaling observations.

### 29.6 Export and player handoff

Requires 13, 20, 24 and 25. Encode WAV, FLAC, MP3 and Opus locally. Round-trip supported metadata, lyrics, cover art and generation parameters with explicit fallbacks. Pass an existing validated file to YoungLion Music Player without copying project media. Test decode, duration, unsupported metadata, path quoting, existing targets, errors and interrupted writes.

#### 29.6.1 Check local encoding and player manifests

With FFmpeg available the edit CTest in tests/edit.cpp exercised encoded exports from src/edit.cpp. The native_core CTest in tests/native_core.cpp checked the existing file handoff from src/audio_library.cpp, including paths containing spaces and rejection of an existing destination.

#### 29.6.2 Verify export round trips

The edit and native_core CTests used local FFmpeg and ffprobe to check PCM, decode durations, interrupted exports, preserved destinations, tags, lyrics, covers and matching compressed packet hashes on retagging. WAV uses a public song JSON sidecar. Generation settings require separate private export. Player receives title and an existing recording path only.

#### 29.6.3 Listen through Music Player

Run R04 and R05 with an installed Player and a physical output device.
