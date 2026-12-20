# v0.1.0 release readiness

**Published** on 2026-12-20. [v0.1.0](https://github.com/YoungLionOrganization/Resonance-Studio/releases/tag/v0.1.0) is public, stable and points to `b9ad9c13a2dea5af7a1545479df42bf3a05e8317635a7b05c2ed81ac9c69b9b3`. [Protected publication](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/50506013874) followed inspection of an empty draft after run 50375096966 failed. All eight asset hashes match the candidate. The signed manifest SHA-256 is `9f5e539f5939608e5b1cea43faf1756fa2a9543b611988ad820fa4fd8ae6abc0`. See [channel status](delivery.md).
The previous hold is historical. Keep platform trust, license review and physical inference open independently.

## v0.1.0 qualification changes on 2026-12-14

The maintainer approved publication and authorized `Cavanshirpro` as
publisher. Both protected environments restrict deployment to main and
require Cavanshirpro review. The maintainer supplied the public verification
keyring and configured the signing subkey in `release-signing`.
See [distribution](distribution.md#protected-signing-procedure).

[Candidate 49364693324](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49364693324)
at `b9ad9c13a2dea5af7a1545479df42bf3a05e8317635a7b05c2ed81ac9c69b9b3`
passed installer acceptance on all three platforms and
[validation](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49377151321).
That validation skipped signing and publication.

[Protected signing run 49392768272](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49392768272)
used policy revision `005c74972a085bfecca40e62ee5ce581a420dc0a7bd0b88eb5732cc907001a93`
on ubuntu-24.04. After Cavanshirpro approved the signing environment,
`python3 releases/release.py sign candidate --commit "$CANDIDATE_COMMIT"`
verified the complete candidate, signed its manifest and verified the
detached signature with GnuPG against the approved keyring. Publication
was skipped. The following SHA-256 values identify the GitHub Actions ZIPs.

| Artifact | SHA-256 |
| --- | --- |
| Candidate 16800854450 | `c0c3d86f14526d857b64dc1044b6f746e531417a0854f3b3e428d8ad7908f7ea` |
| Signature 16809118450 | `925f1ed75a04fc10cd6ab724244fb54542df2c092a52eb5407f79cfb5971a8f1` |

The manifest signature authenticates the asset hashes. Windows Authenticode,
macOS Developer ID and notarization, actual inference with the hosted ACE
pin and the [distribution inventory review](licensing.md) remain open.
Changing binaries or the SBOM requires a fresh candidate and signature.

The repository-level [settings check](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49170852822)
could not see the signing secrets or fingerprint. The updated signing check runs under
`release-signing` after environment approval. The package index check runs
independently. A successful settings check establishes availability only.
The signing workflow verifies the candidate signature against the approved
public keyring.

Earlier candidates cannot satisfy the new installer checks. The production
Studio must answer the installed CLI through its read-only GUI session
before and after a private IFW upgrade. The acceptance suite now checks a
distinct replacement CLI, its version and SHA-256. The test binary is built
only for the disposable feed. This exercises executable replacement within
one source revision. Cross-release user data migration, physical inference,
platform signing and redistribution review remain separate checks.

## Historical main build on 2026-12-13

Source `31556c3cc8d56688f2a694cfac6ebd058b187851809b1e88dbde3f92ea8d032a` passed [Development CI](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49161472829), [candidate collection](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49161472845) and [protected workflow preflight in validate mode](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49163007621). Signing and publication were skipped.

[Candidate ZIP](https://github.com/YoungLionOrganization/Resonance-Studio/actions/runs/49161472845/artifacts/16696891358) SHA-256 `5d4534505caa6f672920e8c47fd8e80c549080b747464411d68f165f2a2777b9`. The enclosed manifest and SHA256SUMS.txt identify individual files. This result covers only the revision above. Rebuild after merging installer, SBOM or source changes.

| Gate | Result | Scope or missing evidence |
| --- | --- | --- |
| Native CI and installer acceptance | PASS | Linux x64, Windows x64, macOS ARM64. Includes managed Python 3.12 bootstrap and CLI/Studio startup on hosted runners. |
| Maintenance | PARTIAL | Component removal, reinstall, synthetic version upgrade and purge passed. Distinct application payloads still need upgrade testing. |
| Physical inference | OPEN | Qualify hosted ACE v0.1.8, dependency reuse, real checkpoint resume, load and generation on target hardware. |
| Production binary | OPEN | Replace installed Studio smoke mode with isolated ordinary startup verification. |
| Collection and validate | PASS | Exact source archive comparison, installer reports, sizes, hashes, manifest and SBOM integrity. |
| Signing | BLOCKED | Empty publisher list, no approved keyring, no release-signing or release environments returned by GitHub. Windows Authenticode and Apple Developer ID/notarization remain open. |
| Distribution | OPEN | [License and component review](licensing.md), client verification of IFW updates and separate package channel checks. |

## Historical investigations

Earlier failures below describe the original runs. The table above supersedes their build status.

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
