# Release notes

## Unreleased — toward v0.1.0

**No release tag, GitHub Release, or published package has been created.** Publication requires explicit maintainer authorization.

### Verified in development

- **Native Qt 6 Widgets studio (`C++23`):** movable dock layout, Manual/Idea prompt modes, track parameters, generation queue, audio library with search/filter, `Qt Multimedia` player, EN/TR/AZ catalogs, and Dark Gold / Light / System themes.
- **Independent ACE-Step 1.5 worker (`QProcess` + UTF-8 JSON Lines):** adaptive host/VRAM admission reserves, four component lifecycles (`offloading`, `unloading`, `lazy`, `unloading_lazy`), checkpoint-backed decoder block streaming, opt-in bounded GPU layer cache, opt-in Turbo BF16 selective codec split (exact parity verified on RTX 5060), and directional transfer / RSS / CUDA audits.
- **Local session API, `resonance-cli` and MCP bridge:** opt-in user-local socket/named-pipe transport (`--automation*`, `--headless`), scoped permissions (`capabilities`, `status`, `hardware.status`, `models.list`, `models.info`, `queue.*`, `job.*`, `library.list`, `generate` with idempotency keys), bounded CLI `wait`/`watch`, and pure-stdlib `mcp/resonance_mcp.py` (15 typed tools).
- **Lightweight Linux Qt IFW setup & compiled RTX 5060 parity:** built unsigned `YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run` (`152,922,223` bytes = `145.84 MiB`; Cython `3.2.4` `cp310-abi3` backend + MCP, no bundled Python/PyTorch) alongside `.sha256`, `.manifest.json`, and local Qt IFW update repository (`repogen`); verified ABI3 startup across CPython `3.10.22`/`3.11.18`/`3.12.16`/`3.14.10`, reuse of existing `~/AI/.envs/ace`, `ResonanceMaintenanceTool` `--ar check-updates`, MCP removal, zero-leftover `purge` preserving user WAVs, and bit-for-bit identical 15 s WAV output (`2,880,044` B, `sha256: 22035f6e...`) vs source backend plus 60 s and 180 s CUDA Turbo runs on RTX 5060.
- **Release & distribution workflows:** added `releases/` validator/collector (`manifest.json`, `SHA256SUMS.txt`, CycloneDX `sbom.json`), dry-run modular `.github/workflows/{installer,release,publish,update-repository}.yml` supporting SHA-1/SHA-256 repos, and package channel matrix in [distribution docs](docs/distribution.md).
- **Model Manager & official downloader:** byte-progress reporting without double-counting `.incomplete` blobs, non-retry of permanent IO/permission errors, LFS SHA-256 + atomic staging, checkpoint-stationary journaled ACE updates, and EN/TR/AZ Model Manager + Runtime Setup dialogs.

### Remaining before public release

- Maintainer sign-off to tag and publish `v0.1.0`.
- Cross-platform `.exe`/`.dmg` installer builds via `.github/workflows/installer.yml` and clean-machine/real-inference qualification on Windows, macOS and non-NVIDIA accelerators.
- Live Hugging Face checkpoint download/resume qualification, signed IFW update repository verification, and controlled multi-run quality/benchmark matrix.
