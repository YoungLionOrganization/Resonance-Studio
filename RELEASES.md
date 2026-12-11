# Release notes

## Unreleased — toward v0.1.0

**No release tag, GitHub Release, or published package has been created.** Publication requires explicit maintainer authorization.

### Verified in development

- **Native Qt 6 Widgets studio (`C++23`):** movable dock layout, Manual/Idea prompt modes, track parameters, generation queue, audio library with search/filter, `Qt Multimedia` player, EN/TR/AZ catalogs, and Dark Gold / Light / System themes.
- **Independent ACE-Step 1.5 worker (`QProcess` + UTF-8 JSON Lines):** adaptive host/VRAM admission reserves, four component lifecycles (`offloading`, `unloading`, `lazy`, `unloading_lazy`), checkpoint-backed decoder block streaming, opt-in bounded GPU layer cache, opt-in Turbo BF16 selective codec split (exact parity verified on RTX 5060), and directional transfer / RSS / CUDA audits.
- **Local session API, `resonance-cli` and MCP bridge:** opt-in user-local socket/named-pipe transport (`--automation*`, `--headless`), scoped permissions (`capabilities`, `status`, `hardware.status`, `models.list`, `models.info`, `queue.*`, `job.*`, `library.list`, `generate` with idempotency keys), bounded CLI `wait`/`watch`, and pure-stdlib `mcp/resonance_mcp.py` (15 typed tools).
- **Linux Qt IFW installer & bundled-runtime RTX 5060 E2E:** built unsigned `YoungLion-Resonance-Studio-0.1.0-Linux-x86_64.run` (`2,942,588,691` bytes) bundling Python `3.11.18`, PyTorch `2.10.0+cu128` (`linux-x86_64-cu128.lock`), pinned ACE-Step `f36ff660`, Qt runtime, CLI and MCP bridge; verified isolated Unicode/space installation, `ResonanceMaintenanceTool` component removal/purge preserving user data, and real `15 s` / `60 s` / `180 s` Turbo WAV generation via auto-discovered bundled runtime.
- **Model Manager & official downloader:** byte-progress reporting, transient retry, LFS SHA-256 + atomic staging, status/search filtering, and revision-aware bundled ACE updates preserving `checkpoints/`.

### Remaining before public release

- Maintainer sign-off to tag and publish `v0.1.0`.
- Cross-platform `.exe`/`.dmg` installer builds via `.github/workflows/installer.yml` and clean-machine/real-inference qualification on Windows, macOS and non-NVIDIA accelerators.
- Live Hugging Face checkpoint download/resume qualification, signed IFW update repository verification, and controlled multi-run quality/benchmark matrix.
