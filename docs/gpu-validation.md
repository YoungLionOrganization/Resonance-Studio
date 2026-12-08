# Experimental CUDA streaming and real-checkpoint validation

## Scope and limits

Normal Auto/GPU preferred/Safe inference profiles remain available. The new
**Experimental layer streaming** profile is explicitly opt-in. It is intended
for CUDA, unquantized eager ACE-Step 1.5 DiT, with component offloading enabled.
VAE uses the conservative CPU profile. LM placement is adaptive: when its BF16
weights and estimated activation/KV reserve fit available VRAM, ACE's native
CUDA component-offload path is selected. Otherwise LM uses CPU FP32, subject
to the host-RAM guard. Actual upstream behavior must be verified. This adapter recognizes the decoder.layers ModuleList and
the upstream _load_model_context / _recursive_to_device transfer boundary.
Unsupported layouts fail rather than skip blocks or silently substitute CPU DiT.

Within the model context, non-decoder-block parameters/buffers are resident
on CUDA. Consecutive decoder groups are selected from live free VRAM plus
reusable allocator cache minus a configurable activation reserve. Transfers
are synchronous, with original weight dtype preserved; this is not async
prefetch or disk streaming. Every complete decoder forward must visit each
block exactly once. Actual block device residency is checked after each group
transfer. The adapter returns blocks to CPU on exit, including error paths.
One-block streaming retry is allowed after an OOM. There is no claim that
every model fits every GPU, or that streaming is faster than resident DiT.

## Run on the existing ACE environment

From the Resonance-Studio repository root:

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles auto stream --duration 15
```

Test all locally discovered DiT checkpoints (no model downloads):

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" --profiles auto stream --duration 15
```

For LM-assisted generation add `--lm acestep-5Hz-lm-1.7B` or another installed
LM. For a constrained GPU try `--max-blocks 1 --reserve-mib 1536`. Close other
GPU-heavy workloads before the run. Use `--duration 60` or a longer workload
after the short test passes. Use `--quantization off` for an unquantized
non-stream baseline if the installed TorchAO/compiled model is incompatible
with runtime auditing. No silent CPU substitution is accepted for DiT.

## Evidence and acceptance

The separate CUDA probe checks numerical parity between a small real
PyTorch decoder's fully resident output and streamed output with one- and
three-block residency. The actual checkpoint matrix runs the same production
worker as the Qt application, using local model files and fixed seed. It
records repository revisions, GPU and runtime versions, checkpoint header and
shard length checks, complete CUDA decoder forwards and actual CUDA weight/
output placement, peak allocated/reserved VRAM, elapsed time, observed
streaming residency, and decoded finite non-silent audio. All cases must
pass for exit code 0. The tool saves report.json, request.json, events.jsonl,
worker.log and generated audio under a unique gpu-validation directory
(excluded from version control). Structural safetensors validation is not
a trusted remote checksum verification.

## RTX 5060 validation — 8 December 2026

User-provided real hardware reports for Resonance revision 6be2159 and ACE
revision f36ff66: RTX 5060, CUDA 12.8, PyTorch 2.10.0+cu128, 7.58 GiB reported
VRAM. Each case requested a 15-second instrumental track.

| Profile | LM | Cases passed | Peak allocated VRAM (GiB) |
|---|---|---:|---:|
| Auto | Disabled | 6/6 | 4.53 |
| Stream | Disabled | 6/6 | 2.16–2.18 |
| Auto | 1.7B requested | 6/6 | 4.82 |
| Stream | 1.7B requested | 0/6 | Not measured |

Base, SFT, Turbo, Turbo Continuous, Turbo Shift 1 and Turbo Shift 3 all
passed direct DiT streaming. Every complete forward used all 24 decoder
blocks, with at most four blocks resident concurrently. Base/SFT executed
1,200 block calls; each Turbo variant executed 192. All passing cases
produced finite non-silent 48 kHz stereo WAV audio. The small CUDA numerical
parity test also passed. Streaming reduced measured PyTorch peak allocation
by roughly 52%, at the cost of increased elapsed time. These measurements
do not establish waveform equivalence on actual checkpoints or system-wide
VRAM usage.

The six LM+stream cases were rejected by the host RAM preflight before
inference, not by a CUDA OOM. The follow-up changes select CUDA-offloaded LM
when its independent budget fits, retain the host RAM guard, and record
memory-plan events even for failed cases. Revalidation of LM+stream is
pending. The original report with zero completed cases is not counted as
a completed inference case.

A passing CPU CI run only verifies policy and mock control-flow tests.
Do not mark the real CUDA/checkpoint acceptance criteria complete until
a real hardware report succeeds. The project is still unreleased.
