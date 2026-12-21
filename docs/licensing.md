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

## Optional analysis and synthesis on the development branch

These are user-supplied inputs, not licensed redistribution assets. Checkpoint declarations below are from upstream repository metadata. Recheck the intended use and separate dependency terms before distribution. No inference, translation, language quality or voice rights follow from a model name.

| Roadmap | Source and revision | Rights and integration limits |
|---|---|---|
| 26.1–3 | [ACE base repository](https://huggingface.co/ACE-Music/Ace-Step1.5/tree/19671f406d603126926c1b7e2adc169acbcade22), [SFT](https://huggingface.co/ACE-Music/acestep-v15-sft/tree/c410d249e71ea9385a7b586865e65b1473e1098d), [Base](https://huggingface.co/ACE-Music/acestep-v15-base/tree/e432212fec32b8965a14ffa57ae653438d6abd14) | MIT metadata. Distinguish these checkpoint snapshots from the bundled Python source. |
| 26.4 | [Demucs](https://github.com/facebookresearch/demucs/tree/e976d93ecc3865e5757426930257e200846a520a) | MIT source. Our adapter uses torchaudio Hybrid Demucs, not the separate HTDemucs checkpoint. Verify the weight license and conversion origin. |
| 26.5–6 | [Whisper and Qwen ASR file pins](../backends/ace_step/speech_models.py) | MIT and Apache-2.0 metadata respectively. Test AZ/TR/EN speech and singing separately. No forced alignment in the Qwen path. |
| 26.7 | [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet/tree/7b14b895fe7fc42cab72b4a4c1e49c982bd6404b) | MIT and Apache license files. Inspect model rights separately. |
| 26.8–9 | [Small](https://huggingface.co/stabilityai/stable-audio-open-small/tree/ea2772170fc06f80dfd02bea6e57a44d9d4bc9d3), [1.0](https://huggingface.co/stabilityai/stable-audio-open-1.0/tree/f21265c1e2710b3bd2386596943f0007f55f802e) | Gated, distinct community license declarations. No terms accepted or checkpoints fetched. Only the 1.0 Diffusers path is wired. |
| 26.10–11 | [CustomVoice and VoxCPM2 file pins](../backends/ace_step/clip_models.py) | Apache-2.0 metadata. VoxCPM source inspected at 300e4260b509066151d623dc9c0aa922cf82232b. No cloning path. |
| 26.12–13 | [RVC](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI/tree/81eed5e8f68b6bed1789f682fe78cdd324495afc) | MIT source does not authorize a voice. No verified Zenfira profile or consent record. No use of third-party voices. |
