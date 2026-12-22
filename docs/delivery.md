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

### 25.1–25.6 · First feature increment

At 9766264, tests/edit.cpp covered PCM16 WAV 44.1/48 kHz mono and stereo, first/last samples, one-frame rejection, malformed ranges, stale writers, overlapping edits, changed source, undo, reopen and redo. At 5ea93a7 Studio gained Input tools → Edit selection in EN/TR/AZ. On Debian 13 Qt 6.8.2 offscreen, 13 CTest cases passed including preview isolation in the controlled subprocess. 207 Python tests passed and four skipped. No recorded hardware or listening pass.

Build with BUILD_TESTING=ON. Use `python3 scripts/verify_repaint.py input.wav --verifier build/verify_edit --replacement aligned.wav` for a PCM-only test. The first 60 s synthetic 330 Hz and 440 Hz stereo trial at 48 kHz changed 767933 samples per channel in [2016000,2784000), zero exterior differences. Undo restored the source hash and redo survived reopen. The source and replacement are synthetic, with no model involved.

For a separate real trial, use the selected ACE environment, a trusted checkout with installed checkpoints and a licensed PCM16 recording. Replace --replacement with `--ace CHECKOUT --device cuda --prompt-file DESCRIPTION --lyrics-file LYRICS`. Omit --lyrics-file for instrumental. Inspect the private gpu-validation/repaint-* directory locally. Keep reports and recordings out of commits. Verify exact checkpoint, timing, resource and listening evidence before closing 25.1. The worker is offline and existing admission remains in force.

### 25–27 · Editing handoff, 2026-12-21

Cavanshirpro maintenance tip c91a5be covers #6, including the previously missing Linux launchers. Forward port 3e117d1. Keep release preparation on main and maintenance/0.1. The development tree at 6c27e1d adds project v2 sections, named variants, locked ranges, stem deltas, relinking, one-time MP3/AAC decode, zoom, beat snapping and keyboard handles. On Debian 13, Qt 6.8.2, GCC 14.2, Python 3.12, FFmpeg, 223 pytest cases passed with four skipped and 13 native CTest cases passed. Model jobs and physical audio playback remain unqualified.

The PCM-only verifier ran three times against 60 s of independent generated tones at 48 kHz stereo with the native transaction helper. Each run found 767,933 changed samples per channel in 42–58 s and zero outside. Wall seconds 1.967, 1.957, 1.928. Linux child CPU user/system seconds 1.842/0.166, 1.902/0.100, 1.965/0.120. Cumulative child peak RSS 13,300 KiB. Input/output block counters 29392/118632, 0/118600, 0/118600. These are cached-file-sensitive process counters. No GPU, VRAM, transfer or swap measurement. The 16 GiB cgroup is not the 14 GiB CachyOS desktop.

Open first: 25.1, 25.2, 26.1. Use the hardware command above with licensed vocal and instrumental recordings, then verify 26.4–26.7 via scripts/verify_analysis.py. Check approved local model snapshots and private environments first. No weights were available in this workspace. Do not mark a model ready based on shape tests or synthetic PCM. 26.8, 26.12 and 26.13 have no working adapter. For 26.9–26.11 test each local clip engine, timing and mix level. Chaining, environment switching, a persistent mixer, human review and full desktop qualification are still open.
