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

### 28.1 and 28.13 · 2026-12-20

[Manual index run](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/50639730143) succeeded. The [immutable record](https://packages.younglion.xyz/store/catalog/younglionorganization/resonance-studio/releases/v0.1.0.json) and [stable pointer](https://packages.younglion.xyz/store/catalog/younglionorganization/resonance-studio/latest.json) both returned HTTP 200 with the exact dry-run bytes. Cache-Control was public max-age 31536000 immutable and no-cache respectively. Both responses reported DYNAMIC. This verifies metadata only. No binary mirroring, store listing or native repository is implied.

Downloaded the Linux setup from the indexed GitHub URL on Debian 13 x86_64. SHA-256 67aa63d74373db0eebbaa19f3937a072b699da9d117d7a94e9cf23061dc2b229. Installed studio, runtime and MCP in an empty temporary prefix with an isolated home. Studio --smoke-test under offscreen Qt exited 0, CLI help worked and the installed ABI3 worker returned ready protocol 1. XCB, Wayland, FFmpeg and OpenSSL plugins are present. A live audio device, desktop and upgrade remain untested.

### 10.9 and 28.14 · Maintenance

6be8703 fixes invalid repaint input. At e56173c native_core accepted a negative start with the end sentinel, and Runtime.handle reached engine initialization with an invalid interval. Added tests in tests/native_core.cpp and tests/test_core.py. GCC 14.2, Qt 6.8.2 and Python 3.12 on Debian passed 12 CTest cases and 207 pytest cases with four skipped. Preserve -1 as the end sentinel. Next qualify the patch independently of editing.

### 28.2 · Local portable build

On Debian 13 x86_64, run `python3 packaging/linux/portable.py RELEASE_DIR NEW_OUTPUT` with a verified release directory containing the public manifest, detached signature and Linux installer. Requires GNU tar, zstd, gpgv and Python 3.10–3.14. Use a disposable build environment. The script accepts the existing setup license prompts, extracts only the portable directories, omits IFW management and tests a fresh extraction under another path.

The v0.1.0 trial produced 74,415,468 bytes, SHA-256 1d92487b2c0637ef9207fef1c5a87bb4fdcd2d27e30b7f0102ef2007966cafb3. Offscreen GUI, CLI and ABI3 worker startup passed. PulseAudio could not connect. This derivative has no distribution signature. Independent redistribution review, install and upgrade on clean distributions, playback, signed repository metadata and publication remain open. Do not append it to v0.1.0.

### 28.3–28.9 · Local x86_64 trials from 0.1.0

Unsigned local artifacts. No repository, AUR or COPR submission. CI 50642069282 passed Arch, Debian and Fedora. AppImage setup stopped at missing libxcb-icccm.so.4 on Ubuntu. The follow-up installs the IFW XCB runtime dependencies before extracting the signed setup.

| Channel | SHA-256 | Observed scope |
|---|---|---|
| Arch source | 3c0c05064a299cf82eea43c6b5da331ebfda766b15f23e3d38037c29ce17efb0 | makepkg, pacman and repo-add in Arch containers |
| Arch binary | 985edcaa10f7a5f789ad104af4837191647c2cad06362fffd3caec439cacf2e6 | Same container test, separate .SRCINFO |
| Debian 13 | 058a7efaa09166709020f47d17d53aaa806299f296506dbd6e7db317e8848ba7 | Fresh apt install, Studio offscreen, CLI, worker ready, purge retained user file, local Packages and Release |
| Fedora 44 | 252e2314bba80bfbb519cf087bc63f7c7949d394b6f241255af89743f6ae90ee | rpmbuild, fresh install, Studio offscreen, CLI, worker ready, rpm erase retained user file, createrepo_c |
| AppImage | 06dfeca9fe5f88e50d3a86e4c3d4354bd0ad3ccee9b8d3a605726aeb72f47c83 | Debian extract-and-run passed. FUSE mount denied |

All rows still require real desktop playback, prior-version upgrade, rollback, clean target qualification and distribution approval. Native signing requires project keys and product-specific repository routing. Never redirect another product's aliases. No application updater is shipped in these derivatives.

### 28.10–28.12 · Sandbox package attempts

Flatpak 1.16 on Debian, KDE 6.10 SDK. The first container denied nested namespaces. A user-local build with bubblewrap enabled compiled the v0.1.0 archive, passed the Python worker ready check and ran offscreen Studio and CLI inside flatpak build. Exported commit 56416a0686a7b37e5977ea35c1c9a4ed928969aacbcece83ecd37ae2091e70bb, unsigned local bundle SHA-256 4fdcad54d5b0f34e3738c07478dd2c6dd23f2b8604f4b974de61db75f5e6b763. User installation stopped at the system bus parental controls query. No installed-runtime or Flathub claim.

Snapcraft 8.14.5 in a disposable core24 container built the strict devel amd64 snap after adding make and selecting the source subdirectory. SHA-256 1a73adfeac7d02855e9633b2530372446362d0dd1939eb4a01b58740ada801eb. Unused library warnings require review. No snapd installation or store submission. Both channels still need portal access, desktop menu verification, offline startup with packaged Python, persistent model storage, driver and audio device tests, upgrade, data retention and rollback.

CI 50834076805 passed Arch, Debian, Fedora, Flatpak and Snap builds. The AppImage job passed installer extraction but missed libEGL. A clean Ubuntu 24.04 trial also needed libgssapi-krb5-2. Without libxrandr2 the process returned zero despite a missing multimedia backend. After installing it the same AppImage reported FFmpeg 7.1 on extract-and-run. No audio server or FUSE test. Treat player initialization failure as an error even with a zero exit.
