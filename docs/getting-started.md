# Install YoungLion Resonance Studio

v0.1.0 is under qualification. For a public build, use the [official Releases page](https://github.com/YoungLionOrganization/Resonance-Studio/releases). If the version is absent, there is no public installer for it. Developers can [build from source](../README.md#build-and-test). An Actions artifact is an unsigned test build.

## Choose the installer

| System | v0.1.0 filename |
| --- | --- |
| Linux x86-64 | `YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run` |
| Windows x64 | `YoungLion-Resonance-Studio-0.1.0-Windows-AMD64-setup.exe` |
| macOS on Apple silicon | `YoungLion-Resonance-Studio-0.1.0-Darwin-arm64-setup.dmg` |

These are the planned files for this version. Check the architecture before downloading. The source ZIP requires a compiler. Allow several additional gigabytes for dependencies and models.

## Verify and install

Download the matching installer and checksum list from the same release. Compare the full SHA-256 value with the entry for that filename. A matching digest checks file integrity. Verify publisher identity separately. Stop on a mismatch, a missing signature or an operating system trust warning.

**Linux** · From your download directory, check the file first.

```sh
sha256sum YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run
```

After verification, run as your normal desktop user.

```sh
chmod +x YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run
./YoungLion-Resonance-Studio-0.1.0-Linux-x86_64-setup.run
```

**Windows** · Run these commands in PowerShell in your download folder. Check the signer and require a valid signature before opening the EXE.

```powershell
$file = '.\YoungLion-Resonance-Studio-0.1.0-Windows-AMD64-setup.exe'
Get-FileHash -Algorithm SHA256 $file
Get-AuthenticodeSignature $file
```

**macOS** · Check the image in Terminal, then open the DMG in Finder and launch the installer inside. Keep Gatekeeper enabled.

```sh
shasum -a 256 YoungLion-Resonance-Studio-0.1.0-Darwin-arm64-setup.dmg
```

Choose a writable application folder. Keep your projects, output and model files outside it. Add the optional MCP component only if you use an MCP client.

## Prepare the engine

1. Launch Studio and open **Engine → Runtime setup**. Prefer standard CPython 3.12 for the bundled ACE-Step v0.1.8 source. Upstream specifies Python 3.11 or 3.12. The compiled bridge can start on additional versions.
2. Select a compatible environment and check its imports and device availability. If needed, review the proposed Python download or select an existing interpreter. Choose CPU or NVIDIA CUDA according to the device check. Approve package installation only after reviewing the target directory and download.
3. Keep the selected environment available. A private environment can reuse its packages. The thin installer excludes PyTorch and weights.
4. Finish pending jobs, open **Model manager** and choose **Download core models**. Check disk space, model terms and destination first. Select any additional model required by your preset. Wait for verification before starting a job.

Continue to [your first track](usage.md). For component changes or removal, close Studio and open `ResonanceMaintenanceTool` from the installation folder. Back up projects first. Manage external environments, checkpoints and audio separately. See the [installer reference](installer.md) for offline builds and maintenance.
