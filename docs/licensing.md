# Licensing and redistribution review

The repository ships the [GNU General Public License, version 3](../LICENSE). The full text is installed with Studio. This review preserves that text and makes no additional “or later” grant. Distributors must keep copyright and license notices and provide the corresponding source for the binaries they distribute under the applicable GPL terms. Keep the exact source revision, build instructions and modifications available alongside each release.

## v0.1.0 inventory

| Item | Evidence | Remaining distribution check |
| --- | --- | --- |
| Desktop, CLI, worker and optional MCP | Root LICENSE and CMake install rules. The first-party Python modules are compiled with Cython. | Match corresponding source and build scripts to the actual binaries, including optional components. |
| ACE-Step 1.5 | [MIT notice at the hosted revision](https://github.com/ACE-Music/ACE-Step-1.5/blob/dce621408bee8c31b4fcf4811682eb9359e1bc94/LICENSE), copyright 2026 ACEStep. The installer stages a Git archive under runtime/ace-source. | Verify the installed notice and separately review vendored code. Recheck on every revision change. |
| uv | The [bootstrap builder](../scripts/prepare_bootstrap.py) extracts the executable and wheel license files into the bootstrap payload. | Compare each platform executable with its recorded hash and inspect the bundled notices. |
| Qt, multimedia codecs, IFW and platform libraries | The [installer workflow](../.github/workflows/installer.yml) selects Qt 6.8.3. Deployed files vary by OS. | Inventory actual modules, plugins, codecs and redistributables. Verify applicable terms, notices, source availability and relinking rights for each build. |
| Python, PyTorch and model checkpoints | Fetched separately in the thin setup. An offline package changes what is distributed. | Review each runtime, wheel and model revision before bundling. The ACE code license alone cannot establish rights to weights, inputs or generated recordings. |

The candidate manifest binds the SHA-256 of the CycloneDX inventory. Its current component list remains incomplete. Before publication, compare the installed file inventory with the SBOM and notices on all three platforms. Resolve unidentified files and ship required texts with the matching artifacts.
