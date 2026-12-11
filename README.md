# YoungLion Resonance Studio

A native local AI music and audio production studio built with C++23 and Qt 6 Widgets. ACE-Step 1.5 is the first inference backend, running in an isolated Python subprocess over UTF-8 JSON Lines IPC (`QProcess`) with no HTTP server, Gradio UI, or cloud API requirement.

**Development status:** v0.1.0 release-candidate preparation; unreleased. No release tag or published package has been authorized.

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

## Installer & distribution

See [native installer, Python runtime preparation and model downloads](docs/installer.md) and [distribution channels and release architecture](docs/distribution.md).
The default Qt IFW setup is lightweight (`145.84 MiB` measured locally on Linux x86-64 with Cython `cp310-abi3` compiled backend/MCP and no bundled Python/PyTorch), reusing compatible installed Python environments; a complete offline Python runtime remains an explicit optional build.

## Platform and qualification limits

- Linux, Windows and macOS native builds, staged installs, local IPC tests and portable Python contract tests run in Development CI.
- Physical CUDA inference is qualified on Linux (NVIDIA RTX 5060 / 8 GiB, ACE-Step 1.5 `f36ff660`, PyTorch 2.10.0+cu128), including headless Studio + CLI + MCP end-to-end generation (`acestep-v15-turbo`).
- Managed Python/model provisioning, Windows/macOS real inference, AMD ROCm, Apple Metal/MPS, Intel XPU, and full multi-duration/quality benchmarks are not yet qualified. See [runtime requirements](docs/runtime.md), [architecture](docs/architecture.md), [local API](docs/local-api.md), [GPU validation](docs/gpu-validation.md), [runtime priorities](docs/runtime-priorities.md), and [release notes](RELEASES.md).

The first public release (`v0.1.0`) will be tagged and published only after explicit maintainer approval.
