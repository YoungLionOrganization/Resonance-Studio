# YoungLion Resonance Studio

[![Development CI](https://github.com/YoungLionOrganization/Resonance-Studio/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/YoungLionOrganization/Resonance-Studio/actions/workflows/ci.yml)
[![Prepare Release Candidate](https://github.com/YoungLionOrganization/Resonance-Studio/actions/workflows/release.yml/badge.svg?branch=main)](https://github.com/YoungLionOrganization/Resonance-Studio/actions/workflows/release.yml)
[![License GPL v3](https://img.shields.io/badge/license-GPL%20v3-blue)](LICENSE)

Create music on your computer with a native Qt desktop, an audio library and a shared generation queue. Studio runs ACE-Step 1.5 in a separate local process. Once the runtime and models are installed, generation needs no cloud API.

[v0.1.0](https://github.com/YoungLionOrganization/Resonance-Studio/releases/tag/v0.1.0) is available for Linux x86-64, Windows x64 and Apple silicon. Read the [verification limits](docs/release-readiness.md) and [support matrix](docs/delivery.md) before installing.

[Install Studio](docs/getting-started.md) · [Generate a track](docs/usage.md) · [Use the CLI and MCP](docs/local-api.md) · [Review licensing](docs/licensing.md)

## Features

- Native Qt 6 Widgets workspace with movable docks, track editor, generation queue, audio library and built-in playback (`Qt Multimedia`).
- English, Turkish (`tr`) and Azerbaijani (`az`) UI catalogs (`resources/i18n/`), keeping protocol keys, model identifiers and paths language-neutral.
- Separate QSS themes: Dark Gold, Light and System.
- Adaptive hardware-aware memory scheduler (`resident`, `staged`, `stream`, `hybrid`, `sequential`, `cpu`), explicit component lifecycles (`offloading`, `unloading`, `lazy`, `unloading_lazy`), checkpoint-backed decoder block streaming, and optional bounded GPU layer cache.
- Opt-in local session IPC (`--automation`, `--automation-generate`, `--automation-control`, `--automation-results`, `--headless`) with `resonance-cli` and a zero-dependency MCP stdio JSON-RPC bridge (`mcp/resonance_mcp.py`).

## Build and test

Requirements: C++23 compiler, CMake >= 3.21, Ninja (recommended), Qt 6 (`Core`, `Gui`, `Widgets`, `Multimedia`, `Network`), and Python 3.10+ for backend/MCP tests.

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON
cmake --build build
ctest --test-dir build --output-on-failure
python -m pytest -q
```

Staged installation (copies binaries, worker scripts, `mcp/resonance_mcp.py` and `LICENSE`):

```sh
cmake --install build --config Release --prefix stage
```

## Platforms and runtime

The [thin installers](docs/installer.md) target Linux x86-64, Windows x64 and macOS on Apple silicon. They include Qt, the compiled worker and an ACE-Step source snapshot. Python, PyTorch and model weights are separate. See [distribution channels](docs/distribution.md) for package status.

Hosted builds use ACE-Step v0.1.8. Start with CPython 3.12. An earlier Linux RTX 5060 run used a different ACE revision. Current hardware qualification is tracked in the [runtime ledger](docs/runtime-priorities.md).

## Project references

[Runtime](docs/runtime.md) · [Architecture](docs/architecture.md) · [GPU validation](docs/gpu-validation.md) · [Release history](RELEASES.md)

## License

YoungLion Resonance Studio ships under the [GNU General Public License v3](LICENSE). See the [redistribution review](docs/licensing.md) for bundled components and separately downloaded models.
