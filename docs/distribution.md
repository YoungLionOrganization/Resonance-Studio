# Package Distribution, Channels & Release Architecture

## v0.1.0 package policy

GitHub Releases hosts the [allowlisted files](../releases/assets.json). The [package index workflow](../.github/workflows/package-index.yml) delegates to the [pinned shared workflow](https://github.com/YoungLionOrganization/github-release-template/blob/e5b432a798407d7b39cab398a008ee63ba2205c8/.github/workflows/package-index.yml). R2 receives immutable per-tag metadata and a version-checked latest.json for stable semantic versions. Keep binaries on GitHub.

After a stable release is public, check the indexing run. Releases created by the workflow token may not start another workflow. If needed, dispatch **Index published packages** on main with the existing tag and leave **publish** unchecked. Inspect the generated index before enabling writes. Automatic uploads require `PACKAGE_INDEX_ENABLED=true`. A manual publish selects writes explicitly. Both paths need `R2_ENDPOINT`, `R2_BUCKET_NAME`, `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY`. Never put credentials in the index.

## Architecture Overview

YoungLion Resonance Studio uses a **lightweight adaptive installer** (`setup` flavor, `< 200 MiB` budget) by default rather than bundling multi-gigabyte Python/PyTorch wheelhouses:

1. **Separated storage boundaries:**
   - **Application install prefix** (`Resonance Studio`): native `resonance-studio` and `resonance-cli` C++23 binaries, Qt runtime deployment libs/plugins, Cython ABI3 compiled backend modules (`backends/ace_step/*.abi3.so`/`.pyd`, `mcp/resonance_mcp.abi3.so`), minimal launcher `.py` shims, pinned ACE-Step source snapshot, and `ResonanceMaintenanceTool`.
   - **External or managed Python runtime:** reuses compatible CPython 3.10–3.14 environments (`PATH`, `VIRTUAL_ENV`, `CONDA_PREFIX`, `uv`, `pyenv`, managed `AppLocalDataLocation/runtime/environments/*`, Windows `py`/AppData, macOS Homebrew/Frameworks) before offering isolated private venv provisioning or `uv python install 3.12`.
   - **Download cache & staging:** Hugging Face `.resonance-downloads/` staging and OS pip wheel caches remain separate from application binaries.
   - **Checkpoints & ACE source revisions:** `prepare_source()` updates bundled ACE source in-place via `.resonance-ace-migration.json` journal while leaving `checkpoints/` stationary on disk; uninstallation (`purge`) never deletes user checkpoints, generated audio, external Python environments, or `AppConfigLocation` settings.

## Package Channel Support Matrix

| Platform | Channel | Format / Mechanism | Runtime Reuse & GPU Compatibility | Status |
|---|---|---|---|---|
| **Linux x86-64** | Qt IFW Smart Setup | `.run` (`145.84 MiB` local build) | Full host Python, CUDA/GPU & custom dir support | Historical local build only. Current hosted ACE pin needs GPU verification |
| **Linux x86-64** | Qt IFW Offline | `.run` (`~2.74 GiB`) | Bundled portable Python 3.11 + `cu128` wheels | Opt-in only (`--offline`) |
| **Linux x86-64** | Portable Archive | `.tar.zst` | Full host Python & GPU access | Candidate format (workflow/script ready) |
| **Linux (Arch/CachyOS)** | AUR (`PKGBUILD`) | Native package / relocatable install | Full host Python & NVIDIA CUDA access | Recipe planned; unverified PKGBUILD |
| **Linux (Debian/Ubuntu)** | YoungLion APT (`.deb`) | Native APT repo (`packages.younglion.xyz`) | Full host Python & GPU access | Deferred until APT signing/repo keys configured |
| **Linux (Fedora)** | COPR / RPM (`.rpm`) | Native RPM | Full host Python & GPU access | Deferred pending clean VM verification |
| **Linux** | AppImage | `.AppImage` | Host Python possible via FUSE/mount paths | Candidate; needs clean-distro FUSE check |
| **Linux** | **Flatpak / Snap** | Sandboxed container | **Restricted:** container isolation blocks arbitrary host Python/venv/pyenv discovery and complicates pip wheel builds & CUDA driver binding | **Deferred / Architecturally restricted** |
| **Windows x86-64** | Qt IFW Smart Setup | `.exe` | Full host Python (`py`, AppData, `uv`, Conda) & CUDA access | Hosted installer passed. Physical GPU and Authenticode pending |
| **Windows x86-64** | Portable ZIP / WinGet / Scoop | `.zip` + manifest | Full host Python & GPU access | Downstream manifests depend on published release URL/SHA-256 |
| **macOS ARM64** | Qt IFW Smart Setup | `.dmg` | Host Python (`/opt/homebrew`, venv, `uv`); CPU/MPS qualification separate | Hosted installer passed. Signing, notarization and MPS inference pending |
| **macOS ARM64** | Homebrew Cask | Cask formula | Depends on signed/notarized `.dmg` | Deferred until Apple notarization configured |

> [!IMPORTANT]
> Sandboxed Linux formats (**Flatpak** and strict-confinement **Snap**) conflict with lightweight host-Python reuse because container namespaces obscure system/user Python interpreters and toolchains. Native Qt IFW (`.run`), portable archives, and native distro packages (`.pkg.tar.zst`/`.deb`/`.rpm`) are the prioritized Linux distribution channels.

## Release, Signing & Update Repository Workflows

All release workflows support **SHA-1 (40-hex) and SHA-256 (64-hex)** Git commits and require explicit opt-in dispatch:

- `.github/workflows/ci.yml`: Continuous native + CTest + pytest + multi-CPython ABI3 verification across Ubuntu, Windows, and macOS.
- `.github/workflows/installer.yml`: Manual `workflow_dispatch` (or `workflow_call`) building the lightweight compiled `setup` installer across Linux/Windows/macOS (`< 200 MiB` guard), emitting `.sha256` and `.manifest.json`.
- `.github/workflows/release.yml`: Manual `workflow_dispatch` (`dry_run: true` default) producing immutable `source.zip`, platform installers, `manifest.json`, `SHA256SUMS.txt`, and CycloneDX `sbom.json` in `release-candidate` without tagging or publishing.
- `.github/workflows/publish.yml`: Consumes a verified immutable `release-candidate` artifact by `build_run_id`, defaulting to `validate` mode. Actual publication requires `mode=publish`, protected `environment: release`, a non-empty authorized `publishers` list, matching successful release workflow provenance and a detached GPG signature on `manifest.json` validated using `releases/trusted-release-keys.gpg`. The maintainer authorized `Cavanshirpro` for v0.1.0. The public keyring pins the YoungLion Resonance Studio identity. Candidate collection verifies every installer sidecar against the commit, ACE revision, compiled ABI, size and checksum.
- `.github/workflows/update-repository.yml`: Generates a Qt IFW update repository (`Updates.xml`, component `.7z` archives, `repository-manifest.json`) as a development artifact. Production update feeds remain disabled for `v0.1.0`.

### Code Signing & Integrity Interfaces

- **Linux:** Unsigned development installers include `.sha256` and `.manifest.json` (`qualification: "development-unsigned"`). The protected workflow signs `manifest.json` with GPG. IFW feed authentication requires separate verification.
- **Windows:** Requires EV/OV Authenticode code signing (`signtool.exe`) for `resonance-studio.exe`, `resonance-cli.exe`, `ResonanceMaintenanceTool.exe`, and the `.exe` setup binary in a protected signing environment.
- **macOS:** Requires Developer ID Application + Installer signing (`codesign --options runtime`), `xcrun notarytool`, and `xcrun stapler` before DMG/Homebrew Cask distribution.

Publication requires an explicit `candidate_commit` and `build_run_id`. The trusted current main checkout supplies publication policy and approved keys; validation accepts a successful candidate built at an ancestor of that checkout. For signing or publication of a stable 0.1.x patch above 0.1.0, releases/patch_gate.py additionally requires the dispatch, main and maintenance/0.1 heads to match the candidate, with a successful ci.yml main push at that commit. Changing publisher authorization does not change candidate identity. No publisher or production key is configured automatically.


### Protected signing procedure

Verify the primary fingerprint `4E2BB6759B1164D57AD5FF14F5E8996BDD8EA252`
and signing subkey `A794020AFC1B1F3B2EDB3A7CB73DDB1418739D3C`
with `gpg --show-keys --with-subkey-fingerprint releases/trusted-release-keys.gpg`.
Both expire on 2028-12-13. The following bootstrap instructions apply to
a new installation of the signing infrastructure.

An approved organization GPG key can be reused. Check the organization
secret scope for this repository before adding credentials. A repository
check cannot detect secrets restricted to the signing environment.
Run the following in Bash from the repository root with an authorized
GitHub CLI session and a trusted local GnuPG installation. Compare the
full fingerprint with the maintainer through an independent channel.
Only the public keyring belongs in Git.

```bash
repo=YoungLionOrganization/Resonance-Studio
gpg --list-keys --fingerprint
read -r -p "Approved primary fingerprint (uppercase, no spaces): " fpr
(
  set -euo pipefail
  [[ $fpr =~ ^([A-F0-9]{40}|[A-F0-9]{64})$ ]]
  keyring=releases/trusted-release-keys.gpg
  test ! -e "$keyring"
  gpg --output "$keyring" --export "$fpr"
  test -s "$keyring"
  gpg --show-keys --fingerprint "$keyring"
)
```

If existing organization credentials already reach this repository with
the names below, skip the corresponding uploads. Configure and protect
the environment first. For a locally held signing key use an armored
export directly into GitHub CLI with shell tracing disabled.

```bash
(
  set +x
  set -euo pipefail
  [[ $fpr =~ ^([A-F0-9]{40}|[A-F0-9]{64})$ ]]
  gh api "repos/$repo/environments/release-signing" --silent
  gh variable set RESONANCE_SIGNING_FINGERPRINT -R "$repo" --env release-signing --body "$fpr"
  gpg --armor --export-secret-keys "$fpr" | gh secret set RESONANCE_SIGNING_PRIVATE_KEY -R "$repo" --env release-signing
  gh secret set RESONANCE_SIGNING_PASSPHRASE -R "$repo" --env release-signing
)
```


1. Maintainer approves the public verification keyring at
   `releases/trusted-release-keys.gpg` and authorized publishers separately.
2. Configure required reviewers and main-only restrictions for the
   `release-signing` and `release` GitHub environments. The repository
   workflow alone does not establish environment protection.
3. In the signing environment set secret `RESONANCE_SIGNING_PRIVATE_KEY`,
   optional secret `RESONANCE_SIGNING_PASSPHRASE`, and variable
   `RESONANCE_SIGNING_FINGERPRINT` (full uppercase fingerprint).
4. Dispatch Publish Release with mode `validate`, build run ID and exact
   candidate commit. After independent qualification, dispatch `sign`
   with the same inputs. This produces only a detached signature artifact.
5. Only after explicit publication approval, select `publish` with that
   signing run ID and the same candidate identity. GPG verification binds
   the signature to the exact candidate even across authorization commits.

Platform signing/notarization and
physical qualification remain separate release gates.

Hosted installer CI now advertises only the supported lightweight setup build; offline builds remain local with an explicitly prepared runtime. Installer filenames are normalized and release validation checks actual platform/architecture metadata. Build sidecars include a production-stage installed-size inventory and native bootstrap provenance; compressed installer size is still measured separately.

Development update repositories now use the same reusable native installer workflow, producing separate OS/architecture artifacts. `repogen` writes to a private staging directory and never overwrites an existing destination. The metadata includes native target and hashes of every repository file. Production IFW update authenticity, client verification and activation remain separate gates; do not use the unsigned test feed in production.

The authorized production publisher rejects existing tags and releases by default, creates a draft only after signature validation, re-downloads all uploaded assets and compares their hashes with the signed candidate, and only then makes the release public. A failed upload or verification requires operator inspection; it must not silently overwrite an existing release. Run 50506013874 completed the approved empty-draft recovery path. Supply a draft ID only after checking its owner, tag, target, title and empty inventory.
