# Release notes

## Unreleased — toward v0.1.0

**No release tag, GitHub Release, or published package has been created.** Publication requires explicit maintainer authorization.

### Verified in development

- **Native Qt 6 Widgets studio (`C++23`):** movable dock layout, Manual/Idea prompt modes, track parameters, generation queue, audio library with row-preserving search, `Qt Multimedia` player, EN/TR/AZ catalogs, and Dark Gold / Light / System themes.
- **Independent ACE-Step 1.5 worker (`QProcess` + UTF-8 JSON Lines):** adaptive host/VRAM admission reserves, four component lifecycles (`offloading`, `unloading`, `lazy`, `unloading_lazy`), checkpoint-backed decoder block streaming, opt-in bounded GPU layer cache, opt-in Turbo BF16 selective codec split (exact parity verified on RTX 5060), and directional transfer / RSS / CUDA audits.
- **Local session API, `resonance-cli` and MCP bridge:** opt-in user-local socket/named-pipe transport (`--automation*`, `--headless`), scoped permissions (`capabilities`, `status`, `hardware.status`, `models.list`, `models.info`, `queue.*`, `job.*`, `library.list`, `generate` with idempotency keys), bounded CLI `wait`/`watch`, and pure-stdlib `mcp/resonance_mcp.py` (15 typed tools).
- **Physical RTX 5060 qualification:** headless Studio + CLI + MCP end-to-end 15 s Turbo generation (`acestep-v15-turbo`, 48 kHz stereo WAV, automatic OOM fallback to block streaming), plus matrix/split-codec/cache checks recorded in [runtime priorities](docs/runtime-priorities.md).

### Remaining before public release

- Maintainer sign-off to tag and publish `v0.1.0`.
- Managed Python runtime and verified model checkpoint provisioning (currently expects an existing compatible Python environment and ACE-Step checkout).
- Broader physical qualification across Windows, macOS, non-NVIDIA accelerators, longer durations (`60/180 s`), and controlled multi-run benchmarks.
