# Delivery and support matrix

## Baseline on 2026-12-20

YoungLionOrganization/Resonance-Studio main at `338ab1f2bb9d7c1246ee7bdbd0bb3d4d0d3b64291385a5f7dc0f9b551a7accbb` was clean. No open issues or PRs returned. CI 50639093447 was queued. Its application tree matches [the signed candidate](release-readiness.md). Later commits changed release controls, tests and documentation. Use this policy baseline for maintenance/0.1 and feature/audio-editing with separate builds. No 0.1.1 tag or release found. Reserve no number until a compatible fix passes.

## Released paths and proposed edits

Reviewed [DeepMind](https://blog.google/innovation-and-ai/models-and-research/google-deepmind/lyria-4/), [prompt guide](https://deepmind.google/models/lyria/prompt-guide/) and [Flow Music](https://blog.google/innovation-and-ai/models-and-research/google-labs/introducing-lyria-4/) on 2026-12-20. These are interaction references. Local work requires no Google account or upload. No quality equivalence is claimed.

| Operation | v0.1.0 local path | Evidence gap |
| --- | --- | --- |
| Timestamped plan | Lyrics and manual parameters only | No structured repeated sections |
| Selected region | Experimental ACE repaint with start/end seconds | No frame-safe merge or A/B history |
| Swap a stem | Experimental Base extract + lego/complete | No validated separation or aligned remix |
| Reference audio | Direct source/reference request and cover | Checkpoint and hardware test pending |
| Humming to instrument | Unsupported | No pitch or melody transfer evidence |
| Genre transfer | Experimental cover + prompt | No identity or timing guarantee |
| Translate sung lyrics | Unsupported | Manual lyrics are not translation |

Trace at baseline: resources/parameters.json populates Workspace controls. src/generation_request.cpp validates source existence and interval order, then GenerationController queues a snapshot. backends/ace_step/config.py handles defaults. local_worker.py forwards src_audio and parameters, disables thinking on cover/repaint/extract, checks Base and instruction for lego/extract/complete, invokes generate_music and accepts nonempty result.audios files. Those checks do not establish decoded duration or audible changes. No installed ACE or user checkpoints identified in this workspace. Hosted v0.1.8 dce621408 differs from historical f36ff660. No physical run or listening result recorded here.

## 28 · Distribution

Linux x86_64 Qt IFW setup is 91,851,140 bytes (87.60 MiB), below 200 MiB. Windows x64 and macOS arm64 setup are also public. Native installer CI is documented in release readiness. Clean upgrade across releases remains open. Portable, Arch/CachyOS, AUR, Debian/Ubuntu, RPM, COPR, AppImage, Flatpak, Flathub and Snap have no verified publication here. Require separate rows of evidence for each ID in 28 before advertising support.

28.13 · Initial HTTPS checks returned 404 for packages.younglion.xyz/store/catalog/younglionorganization/resonance-studio/{releases/v0.1.0,latest}.json. Shared workflow e5b432a7 uses generator 3af5dba8. Dry run 50639463103 returned eight GitHub URLs, sizes, digests and the correct source SHA. Archive SHA-256 8dd45abc9e6fd017b798c3364e60b4b337ea6a055c6c039356a2404d353329eb. Repository variable and secret listing returned 403. Manual promotion 50639730143 is independent of automatic indexing. Check external resolution after completion.

### RS-01 · 28.1–28.3 and 28.15 local checks

Verified the v0.1.0 manifest with gpgv and releases/trusted-release-keys.gpg, then matched the Linux setup and source ZIP sizes and SHA-256 digests. Public assets remain immutable. These unsigned local builds use packaging/linux at `4151b29c4508cb4b4e6bd1df160de5e5cec2eed51490a0fd419a38280e1fad78` and the original release payloads. They exclude later maintenance fixes.

| Local artifact | SHA-256 |
| --- | --- |
| Portable tar.zst | `1d92487b2c0637ef9207fef1c5a87bb4fdcd2d27e30b7f0102ef2007966cafb3` |
| Arch 0.1.0-1 binary repack | `2ab034dfaa5e2732b354ff230521e60845006da35dc265a0b253a974b151bade` |
| Arch 0.1.0-1 source build | `d6dd384ce6f5a2d3951e9c381f7d665cc1fb8ccf7b7ef91a69b78907718f6007` |

On Debian 13 x86_64 with isolated homes, portable.py built and relocated the archive. Extracted twice into fresh paths with spaces, ran smoke() and removed each tree. On Arch x86_64, check-arch.sh built both packages in a fresh archlinux:base-devel container (sha256:754e5935939a70ad97ee24578ecab61bd0d04575d9d6ad0a4063bda57c825d36) with the host CA bundle. Both passed pacman install and removal. Reinstalled and removed the binary repack a second time. External project, model and settings sentinel contents survived both portable cycles and the binary reinstall. All three packages passed offscreen Studio smoke, CLI help and worker protocol 1 startup. PulseAudio was unavailable. No cross-version Arch rollback, signing, CachyOS or Wayland result.

For [#6](https://github.com/YoungLionOrganization/Resonance-Studio/issues/6), see [legacy rollback](installer.md) and maintenance commit 93ea831. The migrated public setup passed launcher repair and reinstall after backing up the remaining prefix. Fresh maintenance setup, upgrade and Plasma acceptance remain open for this revision.

### 28.1 and 28.13 · 2026-12-20

[Manual index run](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/50639730143) succeeded. The [immutable record](https://packages.younglion.xyz/store/catalog/younglionorganization/resonance-studio/releases/v0.1.0.json) and [stable pointer](https://packages.younglion.xyz/store/catalog/younglionorganization/resonance-studio/latest.json) both returned HTTP 200 with the exact dry-run bytes. Cache-Control was public max-age 31536000 immutable and no-cache respectively. Both responses reported DYNAMIC. This verifies metadata only. No binary mirroring, store listing or native repository is implied.

Downloaded the Linux setup from the indexed GitHub URL on Debian 13 x86_64. SHA-256 67aa63d74373db0eebbaa19f3937a072b699da9d117d7a94e9cf23061dc2b229. Installed studio, runtime and MCP in an empty temporary prefix with an isolated home. Studio --smoke-test under offscreen Qt exited 0, CLI help worked and the installed ABI3 worker returned ready protocol 1. XCB, Wayland, FFmpeg and OpenSSL plugins are present. A live audio device, desktop and upgrade remain untested.

### 10.9 and 28.14 · Maintenance

6be8703 fixes invalid repaint input. At e56173c native_core accepted a negative start with the end sentinel, and Runtime.handle reached engine initialization with an invalid interval. Added tests in tests/native_core.cpp and tests/test_core.py. GCC 14.2, Qt 6.8.2 and Python 3.12 on Debian passed 12 CTest cases and 207 pytest cases with four skipped. Preserve -1 as the end sentinel. Next qualify the patch independently of editing.

28.14 · At 95649fe a controlled ACE interface lacking repaint bounds emitted a result after dropping the selection. At 736ce81 the same worker protocol fixture rejects that interface. 208 Python tests passed, four skipped and all 12 native tests passed. Run 50640211146 predates this fix and must not be promoted. A new run on the synchronized maintenance and main tips is required. Signing still requires protected review. The historical package settings job 152012007541 reported both R2 credentials available, expected bucket, endpoint configured and automatic indexing disabled. Use explicit dry-run and reviewed manual indexing for each release.

### 28.14 · Installer SDK

Candidate 50641702252 at 7b397a1 passed Linux and Windows. The macOS 26.6 SDK could not link Qt 6.8.3 against AGL (job 156268447279). Restore the ARM64 macos-15 installer runner from successful 49364693324 while keeping development CI on macos-26. Requalify the full candidate before signing. P0 #6 also requires a Linux installer fix. The v0.1.0 release and checksums must remain intact.
