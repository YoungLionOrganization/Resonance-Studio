# v0.1.0 release readiness

**Verdict: NOT_READY_RELEASE_BLOCKERS_REMAIN.** Feature freeze remains active.
No production publication, tag, package upload or update feed activation is authorized.

This is an engineering handoff, not a test certificate. The latest commit needs
qualification; historical Linux measurements cannot be used as current binary
evidence. Readiness must be established on the exact candidate commit and
artifact digests.

## Current evidence — 13 December 2026

`7aa7f7a` passed Development CI on Ubuntu 24.04, Windows 2022 and macOS 15.
Each platform passed 11 native tests and 51 isolated compiled backend
contracts. Python reported 182 passed and 4 skipped on Linux and 181 passed
and 5 skipped each on Windows and macOS. The same compiled payload was
smoked using standard CPython 3.10 through 3.14. The hosted ACE pin
declares a narrower Python range for inference.

The [13 December CI run](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49046871625) is the build and ABI evidence.

The earlier candidate `3b52722` generated a 60.84 MiB unsigned macOS ARM64
DMG and passed installer acceptance, including managed Python, the worker
handshake, MCP component handling, a synthetic component upgrade and purge.
Linux failed to link Qt Multimedia and Windows timed out at staged CLI help.
The collector did not run. The historical macOS evidence does not certify
another binary.

[Candidate run](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/48788171808) · [macOS installer](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/48788171808/artifacts/16525207733) · [macOS diagnostics](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/48788171808/artifacts/16524871696)

One live VAE acquisition completed from `ACE-Step/Ace-Step1.5` at
`19671f406d603126926c1b7e2adc169acbcade22`. The downloader verified two
files totaling 337,431,813 bytes before installing the checkpoint.
Cancellation, resumption, load and inference need separate evidence.

[Recovery pull request](https://github.com/YoungLionOrganization/Resonance-Studio/pull/4) · [Structured evidence](release-readiness.json)

## Verified pull request candidate

Development candidate `466eb73136396e21e64a132cb2ee023271db6e76ce3326d21a48c149aced2340` passed on all three native platforms. The source
ZIP matched a fresh Git archive of the exact commit byte for byte. The
collector verified the staged acceptance reports, checksums, manifest and SBOM.
The resulting candidate is unsigned. Its tests cover IFW update mechanics with
a synthetic component version, managed CPython and compiled worker protocol.

[Release candidate ZIP](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696875/artifacts/16689282833) · [Collector log](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696875/job/151179828114) · [Combined diagnostics](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696875/artifacts/16689621400)

| Target | Setup size | Artifact |
| --- | ---: | --- |
| Linux x86_64 | 87.59 MiB | [Installer and sidecars](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696875/artifacts/16689355580) |
| Windows x86_64 | 75.31 MiB | [Installer and sidecars](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696875/artifacts/16688494299) |
| macOS arm64 | 60.90 MiB | [Installer and sidecars](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696875/artifacts/16689023826) |

The Development CI run on this exact revision passed 11 native tests and
51 isolated compiled contract tests per platform. Python passed 182 tests
with 4 skips on Linux and 181 tests with 5 skips each on Windows and macOS.
CPython 3.10–3.14 is an ABI3 startup range. End-to-end inference on the new
ACE source and device-specific dependency qualification remain separate.

[Development CI](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696794) · [Report with SHA-256 digests](release-readiness.json)

## Installer recovery evidence

| Target | Measured setup size | Observation |
| --- | --- | --- |
| Linux x86-64 | 87.60 MiB | Native installation, Python bootstrap, compiled worker handshake, local IFW component upgrade, purge and preservation passed. [Artifact](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49141647268/artifacts/16688236673) |
| Windows x86-64 | 75.31 MiB | The setup executable built. Staged CLI help and the cancellation supervisor passed. Isolated install, bootstrap and component upgrade reached successful purge. The post-purge file inventory failed. [Failure log](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49142701933/job/151171173087) |
| macOS ARM64 | 60.90 MiB | Earlier unsigned setup passed installed and maintenance acceptance on a native runner. [Artifact](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49140277634/artifacts/16687692861) |

Linux and Windows figures above are from source `25cf0ef` in the pull request
run. The macOS figure is from `681ea88`. The Windows acceptance repeat on
`0ac5030` reported files remaining immediately after purge, and the runner
still observed a `cscript` process. The next Windows verification waits a
bounded interval and reports residual file paths. The Linux and macOS
upgrade tests use a synthetic component version of the same app payload.

[Recheck on all three targets](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49143696875)

## Maintainer prerequisites

- Qualify the hosted ACE commit on a disposable RTX 5060 setup using
  `scripts/verify_device.py --ace-repo <qualified-ACE-directory>` from the
  candidate checkout with the compatible existing ACE Python. Use an isolated
  ACE source checkout and preserve the existing checkpoints. Record exact
  commits, wheel versions, repeated 15/60/180-second runs and cancellation.
- Once a complete candidate exists on `main`, run the Publish Release
  workflow in `validate` mode with its `build_run_id` and full
  `candidate_commit`. Production signing requires `release-signing` and
  `release` environments with independent required reviewers and main-only
  rules, an approved public `releases/trusted-release-keys.gpg`, and
  authorized publisher logins. Configure `RESONANCE_SIGNING_FINGERPRINT` as
  the approved primary fingerprint variable and
  `RESONANCE_SIGNING_PRIVATE_KEY` and `RESONANCE_SIGNING_PASSPHRASE` as
  protected signing secrets. Platform certificates and notarization are
  separate release gates.
- Keep production IFW feeds blocked until client-side authenticity is
  verified and activation is separately authorized.

| Gate | Status | Required evidence |
| --- | --- | --- |
| Native builds and tests | NOT TESTED (new revision) | All native CI jobs and compiled-backend regression tests |
| ABI3 compatibility | NOT TESTED (new revision) | Native import matrix and exact supported dependency versions |
| Linux thin installer | NOT TESTED (new revision) | Actual installer size, staged inventory, isolated installation |
| Windows setup | NOT TESTED | Native installer, install, launch, runtime and uninstall |
| macOS setup | NOT TESTED | Native installer, install, launch, runtime and uninstall |
| Clean-device Python bootstrap | NOT TESTED | No-Python/no-uv install with hash-pinned bootstrap and actual runtime probe |
| Dependency reuse | NOT TESTED | Complete and partially populated external environment |
| Model acquisition | NOT TESTED | Real official Hub download, interrupted resume, hash and inference |
| Maintenance | NOT TESTED | Local A-to-B upgrade, component reinstall and purge preserving user files |
| Release candidate | NOT TESTED | Exact complete immutable candidate, manifests, checksums and release workflow |
| Publish preflight | NOT TESTED | Read-only validation on actual candidate |
| Production signing | BLOCKED | Approved keyring, protected signing and release environments; platform signing/notarization credentials |
| Production IFW update feed | BLOCKED | Client-enforced authenticity, signing and authorized activation |
| Licensing/SBOM | NOT TESTED | Actual staged component and third-party license inventory review |
| Package-manager channels | DEFERRED | Qualify separately; do not advertise unbuilt recipes |
| Publication | BLOCKED | Explicit maintainer approval after all applicable gates pass |

Use `scripts/verify_installer.py` for native setup and maintenance tests and
`scripts/verify_device.py` / `scripts/verify_gpu.py` for physical inference.
All reports stay under `gpu-validation`. Verify actual CI artifacts later,
not just YAML syntax. No signing credentials or publisher authorization are
created by these changes.

The first release remains C++ Studio + compiled first-party backend +
adaptive external Python/PyTorch. Native C++ inference and experimental
accelerators remain post-release work.

The bootstrap currently pins uv 0.9.18 from official PyPI hashes; review current security advisories and the supported standalone CPython catalog before freezing that dependency. The 200 MiB size limit must be re-measured with the bootstrap included. Windows process-tree cancellation remains a qualification/implementation gap. CI #245 at 8a8afa42 passed Linux (7 native, 161 Python, 49 compiled tests); macOS and Windows failed at GnuPG test-key generation (160 passed, 4 skipped each). Real signing is qualified on the Ubuntu signing host; other OSes retain portable integrity and authorization tests. ABI3 handshake matrix now also covers 3.11 and 3.13.

Windows now uses a native setup supervisor with a suspended child assigned to a kill-on-close Job Object before execution, covering runtime and model setup processes. It is not yet physically qualified; the installer payload check requires its presence.

Windows CI and staged installer checks now execute a real process-tree cancellation contract (including a grandchild process and Windows argument quoting), rather than relying on presence of the supervisor executable alone.

Release candidate collection now requires a native setup/maintenance PASS report bound to each exact installer digest and source commit. The reusable installer job runs IFW install, payload, CLI/Studio, remove/reinstall MCP, synthetic component-version upgrade and purge on disposable native CI runners. The synthetic upgrade exercises IFW mechanics, not a distinct application revision. A change to the read-only release workflow on main triggers a qualification run; it cannot publish. Physical GPU tests and signing remain separate.

Native installer qualification additionally performs a real uv-managed CPython 3.12 download into isolated user data, validates the installed interpreter location and the actual compiled worker handshake, and creates a venv. This is not PyTorch installation or inference qualification. The acceptance report requires this test for release collection.

Release candidate run #3 (48781826332) source archive completed but Linux failed during Qt download: aqt's Qt 6.8.3 package uses linux_gcc_64, not gcc_64. Corrected architecture and added diagnostic arch/prefix checks. Installer workflow changes now also trigger the read-only candidate pipeline. Actual installers are not yet qualified.

### Public ACE pin for hosted candidate

The historical local revision `f36ff660abc7b03aba2d88524f42638e2826793b` could not be fetched from public upstream (Actions `not our ref`, canonical GitHub API 422). Hosted builds now explicitly select `ACE-Music/ACE-Step-1.5` tag `v0.1.8`, immutable commit `dce621408bee8c31b4fcf4811682eb9359e1bc94`, and verify that the fetched tag resolves to exactly that SHA. Historical GPU measurements are not evidence for this new inference target. Its upstream project declares Python >=3.11,<3.13; ABI3 import checks on newer Python do not prove inference support. Local builds may keep the historically qualified source with an explicit revision. Physical inference and dependency qualification on the hosted pin remain required.

Run #6 reached compilation: Windows MSVC C1083 on nested generated object paths; Linux Qt 6.8.3 rejected Qt 6.10-only INCLUDE_PLUGINS. Cython now compiles relative staged sources and short object paths, and Qt deployment selects the API by Qt version with Linux Wayland module requested explicitly. The next candidate must verify the real staged installer; these changes are not yet qualified.

Run #258 failed across all OSes on overescaped Python-range regex. Candidate #7 failed on unlisted Qt Wayland module (Linux), cp1252 command logging of Unicode installation paths (Windows), and forcing absent offscreen plugin (macOS). Corrected regex, console logging, Qt module request and native desktop platform selection; next runs must verify. Unicode path and installer acceptance requirements remain enabled.
