# Native installer and maintenance tool (development)

This is a build pipeline, not an authorized public release. Build on the
target operating system and CPU architecture. Qt >= 6.7, Qt Installer
Framework, CMake, a C++23 toolchain and a platform-native Python payload
are required. The IFW generator produces a Linux .run, Windows .exe or
macOS .dmg containing an installer. It creates ResonanceMaintenanceTool
for component management and uninstall. An online update repository,
signing/notarization, clean-machine repair/upgrade qualification and
platform-specific runtime locks are still release gates.

## 1. Prepare Python

Do not copy a system venv: it can reference the original interpreter
and libraries. Obtain a trusted relocatable CPython distribution with
pip and a matching native wheelhouse, including the chosen PyTorch
CPU/CUDA backend, ACE dependencies and transitive dependencies.
Use an audited full pinned hash-lock for each OS/architecture/device
variant. Those wheelhouses and locks are not yet supplied by this project.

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

## 2. Build an installer

```sh
python scripts/build_installer.py --python-prefix /path/to/resonance-python \
  --ace-repo /path/to/ACE-Step-1.5 --ifw-root /path/to/QtIFW
```

The default ACE revision is the previously qualified
f36ff660abc7b03aba2d88524f42638e2826793b; choose a different full commit
only after qualification. The script takes a Git archive of the
selected revision, configures the installer build, runs CTest, stages
Qt + native binaries + Python + ACE source in a Unicode/space path,
checks relocated Python imports and exercises the installed native
CLI and Studio smoke session. It then rebuilds without test hooks and
runs CPack IFW. Output: build-installer/installers. No tag, release
or upload is performed.

Mandatory components: Studio/CLI and Python/ACE runtime.
Optional component: MCP adapter. All are included in the offline
installer. A Qt deployment script supplies Qt runtime libraries/plugins;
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

## Remaining acceptance gates

- Produce and test actual installers for Linux, Windows and macOS using
  platform-native, qualified Python payloads. Linux glibc compatibility,
  graphics/audio dependencies, Apple signing/notarization, Windows runtime
  dependencies, GPU drivers and real inference need clean-machine checks.
- Supply audited per-platform dependency locks and wheelhouses.
- Verify IFW install, update, repair/reinstall and uninstall, including
  preservation of user model data. A signed update feed is not configured.
- Validate real model downloads, interruption/resume and model loading on
  supported platforms. No checkpoint revision is automatically deemed
  compatible with the qualified ACE source.
