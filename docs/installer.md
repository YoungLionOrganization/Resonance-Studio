# Native installer and maintenance tool (development)

For desktop setup, see the [installation guide](getting-started.md). Build on the
target operating system and CPU architecture. Qt >= 6.7, Qt Installer
Framework, CMake, a C++23 toolchain and a platform-native Python payload
are required. The IFW generator produces a Linux .run, Windows .exe or
macOS .dmg containing an installer. It creates ResonanceMaintenanceTool
for component management and uninstall. An online update repository,
signing/notarization, clean-machine repair/upgrade qualification and
platform-specific runtime locks are still release gates.

## Default: lightweight setup installer

The normal installer builder compiles the first-party `backends/ace_step`
modules and MCP bridge using Cython 3.2.4 and the CPython 3.10 Limited API.
Install `Cython==3.2.4` and `setuptools` in the **build** Python environment.
Windows ships `.pyd`, Linux/macOS `.abi3.so`; only tiny entrypoint/package
launchers remain as `.py`. ACE-Step upstream source and third-party packages
are not rewritten or hidden. The installed interpreter must be standard
CPython and compatible with the extension; ABI3 forward compatibility and
real inference must be verified on supported Python versions. No Cython or
compiler installation is required on end-user devices. A developer can use
`--source-backend` for debugging, but this is not the default installer.
Compilation raises the bar for casual source inspection, not a security or
anti-tampering guarantee. Signed installers and update manifests remain gates.

The normal IFW installer includes the native application, Qt deployment,
worker scripts, pinned ACE source and optional MCP, but **no Python interpreter,
PyTorch wheels, CUDA wheel payload or model weights**. Build on the target OS:

```sh
python scripts/build_installer.py --ace-repo /path/to/ACE-Step-1.5 \
  --ifw-root /path/to/QtIFW
```

Output: `build-installer/installers/setup`. The default 200 MiB budget is a
build guard, not a measured package size. The manual installer workflow now
builds this flavor on all three OSes without preparing a PyTorch wheelhouse.

On first launch, Runtime setup is offered if Python or ACE source is missing.
Engine > Runtime setup also lets users select an existing interpreter or
browse for one, check its imports and actual CUDA availability, then reuse it
without downloading Python or packages. Newer versions are accepted when
checks pass; this is an import-level check, not inference qualification.
If packages are missing, choose CPU or NVIDIA CUDA and explicitly approve
installation into a new private venv with system-site-packages. Working
inherited top-level packages are constrained at their observed versions;
missing dependencies use tested top-level pins. Conflicts or unavailable
wheels fail rather than silently downgrading the selected system interpreter.
Transitive resolution is not yet a complete hash-locked flexible-version
runtime. Thin setup ships a verified uv executable. Runtime setup can provision Python 3.12 with explicit consent. See [Python-free bootstrap](#python-free-bootstrap) for details.

## Optional offline installer: prepare Python

Do not copy a system venv: it can reference the original interpreter
and libraries. Obtain a trusted relocatable CPython distribution with
pip and a matching native wheelhouse, including the chosen PyTorch
CPU/CUDA backend, ACE dependencies and transitive dependencies.
Use an audited full pinned hash-lock for each OS/architecture/device
variant. Linux CPU/CUDA locks exist; portable wheelhouses and Windows/macOS locks remain external inputs.

```sh
python scripts/prepare_python.py --base /path/to/portable-python \
  --wheelhouse /path/to/wheels --requirements /path/to/requirements.lock \
  --output /path/to/resonance-python
```

The helper installs offline with --require-hashes and runs pip check.
It does not silently substitute CPU wheels for GPU wheels. The
packaging preflight checks the interpreter prefix, critical imports,
ACE source imports and worker handshake. A standalone Python prefix
prepared by another trusted process can also be supplied directly.

## Build the optional large offline installer

```sh
python scripts/build_installer.py --offline --python-prefix /path/to/resonance-python \
  --ace-repo /path/to/ACE-Step-1.5 --ifw-root /path/to/QtIFW
```

The default ACE revision is the previously qualified
f36ff660abc7b03aba2d88524f42638e2826793b; choose a different full commit
only after qualification. The script takes a Git archive of the
selected revision, configures the installer build, runs CTest, stages
Qt + native binaries + Python + ACE source in a Unicode/space path,
checks relocated Python imports and exercises the installed native
CLI and Studio smoke session. It then rebuilds without test hooks and
runs CPack IFW. Output: build-installer/installers/offline. No tag, release
or upload is performed.

Mandatory components: Studio/CLI and ACE source. Optional component: MCP.
The explicit offline flavor additionally includes portable Python and its dependencies. A Qt deployment script supplies Qt runtime libraries/plugins;
OS drivers and system libraries remain host prerequisites. Do not
distribute Qt, Python dependencies or ACE source until license notices
and redistribution obligations have been reviewed.

## 3. First launch and models

Open Engine > Model manager. With a new installation, use **Prepare
bundled ACE runtime** to copy the shipped ACE source into the writable
per-user runtime repository; the existing model directory is never
replaced. Use **Download core models** for VAE, Qwen3 embedding and
Turbo. Download a selected DiT or LM separately. Downloads run in
an independent process with progress logs and cancellation. Inference
is kept offline; the download action explicitly connects to the
official ACE-Step Hugging Face repositories.

The downloader resolves a Hub commit before download, checks file
sizes and provided LFS SHA-256 hashes, records provenance, and publishes
a completed model directory only after verification. Existing folders
are not overwritten, including incomplete folders. Interrupted downloads
retain staging files for reuse when the remote revision is unchanged.
Core setup skips existing folders rather than silently repairing them.
A newly downloaded revision still needs structural and physical inference
qualification; hashes from the Hub are not a project-maintained signed
model manifest. Model data is under the configured ACE repository's
checkpoints directory, outside the default installation prefix.

## Verified Linux development build and isolated RTX 5060 test — 2026-12-11

- Dependency lockfiles added at `packaging/locks/linux-x86_64-cu128.lock` (69 binary
  wheels with SHA-256 hashes, Python `3.11.18`, PyTorch `2.10.0+cu128`,
  Transformers `4.57.6`, Safetensors `0.7.0`, Hugging Face Hub `0.36.0`,
  Soundfile `0.13.1`, NumPy `2.3.5`) and `packaging/locks/linux-x86_64-cpu.lock`,
  compiled from `packaging/requirements-inference.in`.
- Built unsigned Linux x86-64 Qt IFW 4.7 offline installer
  `build-installer/ifw-linux/installers/YoungLion-Resonance-Studio-0.1.0-Linux-x86_64.run`
  (`2,942,588,691` bytes) with pinned ACE-Step `f36ff660abc7b03aba2d88524f42638e2826793b`,
  `patchelf` RPATH rewriting, and Linux `qxcb`/`qwayland`/`qoffscreen` plugins.
- Installed non-interactively into an isolated Unicode/space directory
  (`gpu-validation/installer-e2e-20261211T002350Z/Resonance Studio ə`) and
  launched with isolated `HOME`/`XDG_*` and unset `LD_LIBRARY_PATH`/`QT_PLUGIN_PATH`.
  Confirmed automatic discovery of the bundled Python runtime and prepared
  ACE source, installed `resonance-cli`, installed `mcp/resonance_mcp.py`, and
  real RTX 5060 `acestep-v15-turbo` generation (`15 s` via MCP in `37.038 s`
  wall / CUDA peak `2.16 GiB`, `60 s` via CLI in `9.012 s` wall / CUDA peak
  `2.20 GiB`, `180 s` via CLI in `14.514 s` wall / CUDA peak `2.33 GiB`; all
  valid 48 kHz stereo WAVs).
- Verified `ResonanceMaintenanceTool` optional MCP component removal and full
  `purge`, preserving generated WAV outputs and existing checkpoints (note: Python
  execution against the install prefix left untracked `__pycache__/*.pyc` files).

## Verified Linux lightweight installer & RTX 5060 parity — 2026-12-11

- Built unsigned lightweight Linux x86-64 Qt IFW 4.7 installer
  `YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run` (`152,922,223` bytes =
  `145.84 MiB` on CachyOS Qt 6.12.1; excludes Python, PyTorch, CUDA wheels, and models)
  plus sidecar `.sha256`, `.manifest.json`, and local `repogen` update repository
  (`build-installer/ifw-thin/update-repo/Updates.xml` + `repository-manifest.json`).
- Compiled ABI3 verification (`cp310-abi3`, Cython `3.2.4`): 17 `backends/ace_step/*.abi3.so`
  modules + `mcp/resonance_mcp.abi3.so` passed `31/31` isolated contract tests and
  `--verify-only` handshakes across local CPython `3.10.22`, `3.11.18`, `3.12.16`,
  `~/AI/.envs/ace` (`3.11.18`), and `3.14.10`.
- Qualified isolated installation under `gpu-validation/thin-installer-20261211T015331Z/Resonance Studio ə`
  with isolated `HOME`/`XDG_*` and unset `LD_LIBRARY_PATH`/`QT_PLUGIN_PATH`:
  - Confirmed zero `runtime/python`, zero forbidden implementation `.py` sources, existing env reuse
    (`~/AI/.envs/ace` passed CUDA check after making `torchcodec` optional with `soundfile` fallback
    for FFmpeg 9 hosts and dropping unused `sentencepiece`), partial `--plan` JSON on `/usr/bin/python3`,
    and clean no-Python `resonance-cli --help`.
  - Real RTX 5060 inference (`acestep-v15-turbo` + `1.7B LM`, `seed=42`, `unloading_lazy`,
    checkpoint-backed): compiled 15 s via MCP (`21.261 s` wall, CUDA peak `2205.36 MiB`,
    `2,880,044` B WAV) produced a **bit-for-bit identical SHA-256 WAV**
    (`22035f6ed398906aada575decff79cb472acb79200ca15318139ca228696d9b6`) compared to the
    source 15 s CLI run (`11.694 s` warm cache, CUDA peak `2205.67 MiB`); compiled 60 s CLI
    (`26.711 s`, `11,520,044` B WAV, CUDA peak `2229.31 MiB`) and 180 s CLI (`20.232 s`,
    `34,560,044` B WAV, CUDA peak `2314.53 MiB`) also passed (`24/24` CUDA blocks, 8 forwards,
    `22.51 GiB` H2D).
  - `ResonanceMaintenanceTool` verified `--ar "file://.../update-repo" check-updates` (`rc=0`),
    optional `mcp` component removal, and `purge` leaving zero leftover files (`[]`, no `.pyc`
    residue) while preserving all generated WAVs and external `~/AI/music/ACE-Step-1.5` / `~/AI/.envs/ace`
    (note: Qt IFW 4.7 itself requires an ASCII `--cp` cache path on Linux if `XDG_CACHE_HOME`
    contains non-ASCII characters).

## Remaining acceptance gates

- Produce and test actual installers for Windows (`.exe`) and macOS (`.dmg`)
  via `.github/workflows/installer.yml` (manual `workflow_dispatch`) and clean
  target machines (Linux glibc compatibility across distributions, Apple
  signing/notarization, Windows runtime dependencies, GPU drivers and real
  inference).
- Supply audited locks/wheelhouses for Windows and macOS targets and verify
  live Hugging Face downloads, interruption/resume and model loading.
- Verify IFW online repository updates and repair/reinstall against a signed
  test feed (no production update feed is configured).
- Maintainer authorization before tagging or distributing `v0.1.0`.

### Python-free bootstrap

Thin installers now build with a small native uv executable extracted from a SHA-256-pinned official wheel (see `packaging/uv-bootstrap.lock`), not Python or PyTorch. Runtime Setup can install Python into app-local `runtime/interpreters` with explicit consent even if neither Python nor uv is installed. No PATH changes; uv cache is app-local. The pinned uv version and supported Python build catalog require periodic security review. The new installer size and clean-device flow still need native qualification.

Model resume now validates existing staged files before reuse, discards corrupt unpublished files, verifies available Git blob IDs in addition to LFS SHA-256, and rejects duplicate or unsafe staging paths. This is not a code-authenticity guarantee: some official ACE checkpoint repositories contain Python implementation files required by upstream loaders. Review the pinned model revision and upstream trust-remote-code behavior before claiming production qualification.


### Repeatable native installer acceptance

Run on the native target, preferably a disposable test account/VM:

```sh
python scripts/verify_installer.py --installer /path/to/setup.run \
  --local-repo /path/to/local-update-repo
```

For a genuine A-to-B update, supply a development repository with a newer
component version and `--upgrade-version X.Y.Z`. The suite verifies the
installer sidecar, native target, bootstrap checksum, installed CLI/Studio,
MCP removal/reinstallation, local update checking and uninstall preservation.
It records skipped upgrade cases explicitly. Reports remain under
`gpu-validation`; no model weights, runtime or installer binaries enter the
report archive. The suite itself has not yet been physically qualified on
all target OSes. Run in a disposable account on Windows/macOS because
environment variables alone do not isolate every OS registration mechanism.

Runtime Setup displays the detected NVIDIA driver and a conservative CUDA 12.8 recommendation based on the [NVIDIA CUDA 12.8 GA toolkit driver table](https://docs.nvidia.com/cuda/archive/12.8.0/cuda-toolkit-release-notes/index.html). This is advisory, not a compatibility boundary or a claim that PyTorch inference works. Actual import/device probes remain required; no automatic CPU fallback or GPU download is triggered.

### Public ACE pin for hosted candidate

The historical local revision `f36ff660abc7b03aba2d88524f42638e2826793b` could not be fetched from public upstream (Actions `not our ref`, canonical GitHub API 422). Hosted builds now explicitly select `ACE-Music/ACE-Step-1.5` tag `v0.1.8`, immutable commit `dce621408bee8c31b4fcf4811682eb9359e1bc94`, and verify that the fetched tag resolves to exactly that SHA. Historical GPU measurements are not evidence for this new inference target. Its upstream project declares Python >=3.11,<3.13; ABI3 import checks on newer Python do not prove inference support. Local builds may keep the historically qualified source with an explicit revision. Physical inference and dependency qualification on the hosted pin remain required.

### 28.15 · Linux desktop integration (#6)

The public v0.1.0 x86_64 setup (SHA-256 67aa63d74373db0eebbaa19f3937a072b699da9d117d7a94e9cf23061dc2b229) installed both binaries without desktop files in a clean Debian 13 account directory. Keep that signed release unchanged. The maintenance change adds two user menu entries, independent icons, a Studio desktop ID and installer branding. A private prefix must be writable by the installing user. Use the same account and XDG_DATA_HOME for maintenance.

For a new setup, repair missing launchers with the installed script. For a legacy 0.1.0 installation, first copy the desktop files from a reviewed maintenance checkout as shown. Legacy IFW has no corresponding undo operation, so run the remove command before uninstalling that version.

```bash
prefix="$HOME/YoungLion/ResonanceStudio"  # adjust for a custom location
desktop="$prefix/share/resonance-studio/desktop"
# Legacy setup only, from the repository root
mkdir -p "$desktop"
cp packaging/desktop/{register.sh,*.svg,*.png} "$desktop/"
bash "$desktop/register.sh" install
# Before purging a legacy installation
# bash "$desktop/register.sh" remove
```

After purging a migrated 0.1.0 installation, check the old prefix before reinstalling. IFW leaves manually copied migration files behind and can refuse a nonempty folder. Once the maintenance tool exits, review the remaining files and move the old folder to a backup beside it. Keep the backup until you have recovered any personal files. Never approve wiping an occupied prefix.

```bash
# Only after purge, with the same prefix as above
if [[ -d "$prefix" && ! -e "$prefix/bin/resonance-studio" ]]; then
    backup=$(mktemp -d "$prefix.backup.XXXXXX") && mv -- "$prefix" "$backup/remaining"
fi
```

A different installation owning the same desktop ID is left alone. Resolve that conflict before registering another prefix. Repair does not modify projects, environments or models. Offline maintenance cannot offer an update or optional component source without an available repository. Do not choose removal to check for updates. Plasma 6 search, taskbar grouping, pinning, Wayland, dark theme and HiDPI acceptance remain open.

#### Local artifact evidence

Debian 13 x86_64, Qt 6.8.3 and IFW 4.7, ACE dce621408bee8c31b4fcf4811682eb9359e1bc94. Local compiled setup from e1fb33476804d380d83beb1352df2b135857f6de2f05b16ba8e7c4035d66b30e was 93,569,185 bytes, SHA-256 357a4ccea8a193b3e4e4fe7266c41062616c326f77afd1a657da7daaf95ff60b. This unsigned trial is never promoted. Verify a hosted candidate separately.

The original v0.1.0 installation accepted the migration script. Both launchers also passed desktop-file-validate on fresh 0.1.1 setup at a Unicode prefix with spaces. Under Xvfb, gio launch opened both intended executables with WM_CLASS instances resonance-studio and ResonanceMaintenanceTool. No working audio server. A second isolated public v0.1.0 setup updated from a local repogen directory built from the exact 0.1.1 component tree. All three component versions advanced, the Studio executable matched the clean 0.1.1 install byte-for-byte, CLI help and worker protocol 1 startup passed. Purge removed both launchers, then reinstalling the signed original restored all three 0.1.0 components. A private user sentinel survived both operations. No public update repository was used.

| X11 capture | v0.1.0 | Local maintenance build |
|---|---|---|
| Setup | [Before](installer-linux/setup-before.png) | [After](installer-linux/setup-after.png) |
| Maintenance | [Before](installer-linux/maintenance-before.png) | [After](installer-linux/maintenance-after.png) |
