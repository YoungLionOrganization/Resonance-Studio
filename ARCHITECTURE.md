# Resonance-Studio · architecture

Inspected [d5aed8ebcc](https://github.com/YoungLionOrganization/Resonance-Studio/commit/d5aed8ebcc0c4775bfcca430a5e9bf661f2e93c2c6349fbcd9298d9e8542d7e3) on main. Read [agent rules](AGENTS.md) before editing. Use the IDs in the [roadmap](ROADMAP.md#verification-plan) to select the relevant section.

## System boundary

The Qt Widgets application starts an isolated inference process over UTF-8 JSON Lines. ACE-specific work stays behind the backend adapter. Installation and model availability constrain which requests can run.

**Local references** — [docs/runtime-priorities.md](docs/runtime-priorities.md), [docs/architecture.md](docs/architecture.md).

**Verification entry point** — Use the runtime ledger, backend tests and scripts/verify_installer.py. Keep mocked IPC, physical inference and installer evidence separate.

Each section identifies the implementation or distribution surface and the behavior to preserve. The two checks are acceptance criteria. They do not certify the baseline.

## 1. Process boundary

[src/workspace_runtime.cpp](src/workspace_runtime.cpp) · [backends/ace_step](backends/ace_step)

Stable message keys connect desktop and worker. Display translation must leave model IDs, paths and project text unchanged.

### 1.1 Baseline

Compare one local job from the desktop and standalone worker using the same checkpoint.

### 1.2 Boundary case

Interrupt a worker and verify a visible failure without silent parameter substitution.

## 2. Memory admission

[docs/runtime-priorities.md](docs/runtime-priorities.md) · [scripts/verify_device.py](scripts/verify_device.py)

The 260 s SFT + 1.7B LM request previously failed preflight. The scoped KV fallback still needs physical qualification.

### 2.1 Baseline

Record a native-cache reference run with model revision, RSS, VRAM and audio results.

### 2.2 Boundary case

Qualify the 260 s fallback on supported hardware with parity and transfer metrics, retaining rejection for unsupported geometry.

## 3. Managed installation

[scripts/verify_installer.py](scripts/verify_installer.py) · [scripts/prepare_python.py](scripts/prepare_python.py)

A clean installation needs compatible Python, dependencies and verified checkpoints independently of a developer environment.

### 3.1 Baseline

Measure native installer size and test setup on a clean host without Python.

### 3.2 Boundary case

Test removal, reinstall, upgrade and purge without losing unrelated user files.
