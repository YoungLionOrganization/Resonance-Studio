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

## Full device regression (Linux desktop)

Run the sequential device suite from the repository root with the existing ACE interpreter:

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_device.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5"
```

It configures and builds an isolated build-device-validation directory,
runs native CTest, checks installation, exercises the available Wayland/X11
session with isolated smoke-test settings, and runs Python tests using an
existing pytest-capable interpreter. Then it validates installed checkpoints,
all six Turbo profiles, installed LM options, codec parity, BF16 host/direct
GPU loading, bounded layer cache, a CPU thread cap and 15/60/180 s inference.
Cases execute sequentially, retaining the existing admission guards. Missing
prerequisites are explicitly recorded; no packages or models are installed.

The output root remains gpu-validation. The suite writes device-report.json,
command logs and a unique device-*.zip containing only this suite's evidence
and new GPU reports/logs, not WAV files or checkpoint weights. Local paths
and system information are present; inspect the archive before sharing.
Generated audio remains in the individual GPU run directories. The suite
does not substitute for manual playback/queue interaction, warm-worker
inference tests or full physical CPU inference. A nonzero exit code means
failure or incomplete coverage; the archive is still produced.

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
memory-plan events even for failed cases. The follow-up LM+stream validation is recorded below. The original report with zero completed cases is not counted as
a completed inference case.

### Adaptive LM placement follow-up (Resonance 6c8f0d0)

Both follow-up reports use the same ACE revision, GPU, CUDA and PyTorch
environment. All six 15-second LM-assisted streaming cases passed with
11.024–11.355 GiB available host RAM, 5.842–5.867 GiB free VRAM and the
10.83 GiB estimated host-RAM admission threshold. Every case planned
CUDA BF16 LM offloading, executed all 24 DiT decoder blocks on CUDA,
and observed at most four resident blocks. The decoded 48 kHz stereo
outputs passed the finite/non-silent audio checks.

| Model | LM + Auto, previous revision (s) | LM + Stream, follow-up (s) |
|---|---:|---:|
| Base | 71.88 | 157.95 |
| SFT | 56.82 | 139.53 |
| Turbo | 57.33 | 74.52 |
| Turbo Continuous | 54.62 | 90.24 |
| Turbo Shift 1 | 68.54 | 92.60 |
| Turbo Shift 3 | 71.40 | 86.88 |

Peak PyTorch allocation was 3.554 GiB in every passing LM+stream case,
versus 4.823 GiB in the earlier LM+auto matrix (26.3% lower). These are
observational measurements across separate runs and revisions, not a
controlled benchmark or a total-device memory measurement.

A second follow-up matrix with 9.877–9.914 GiB available host RAM rejected
all six cases at the 10.83 GiB preflight threshold. No model inference
was executed in those cases. This confirms the admission guard operates;
it does not prove that the model actually requires 10.83 GiB of RAM.
Do not count the rejected trials as successful generations or bypass
the guard solely because swap is available.

All 24 distinct combinations of the six tested 2B DiTs and four
profile/LM configurations have now passed at least once across the
reported revisions. The original five critical acceptance items
(layer offloading, adaptive block streaming, real CUDA inference,
checkpoint integration and NVIDIA validation) are satisfied for
this scoped 15-second matrix. LM placement is recorded as the planned
policy, not independent layer-by-layer LM execution evidence.
XL checkpoints, low-host-RAM generation, longer durations and broader
hardware/runtime compatibility remain unqualified. Auto is preferred
when it fits; use streaming for VRAM-constrained workloads.

A passing CPU CI run only verifies policy and mock control-flow tests.
The physical GPU evidence above is separate. The project is still
unreleased.


## Stage-level measurement (development)

The production worker now samples process RSS/swap, host available RAM,
and current CUDA allocator usage during model loading and generation,
including observed upstream component contexts and the LM generation
entry point when available. These sampled extrema are lower bounds for
peak use, not allocator high-water marks. The sampler does not reset
CUDA peak counters, synchronize the GPU or change tensor placement.
The verification report retains stage_metrics events. Desktop generation
jobs with telemetry also save diagnostics.json alongside outputs,
including failed jobs; these records contain model/profile metadata and
memory events, not captions or lyrics. Measurements are not yet used
to automatically relax memory admission or tune block size.

Re-run a short physical GPU case after changing instrumentation:

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles stream \
  --lm acestep-5Hz-lm-1.7B --duration 15
```


## Checkpoint-backed streaming (experimental, opt-in)

The 9 December physical test of e3ae585 recorded peak process RSS 12.50 GiB,
peak process swap 6.86 GiB (separate sampled extrema), 3.55 GiB peak CUDA
allocation and 45.02 GiB cumulative decoder transfer traffic. The 10.83 GiB
combined RAM estimate rejected two attempts at 9.92 and 10.03 GiB available.
The successful attempt started at 11.59 GiB available. This is not evidence
that lowering the admission threshold alone is safe.

The new optional checkpoint-backed path remaps only frozen decoder weights
whose checkpoint names, shapes, dtypes and values match exactly. It retains
the original CPU parameters while temporary CUDA parameters execute, restores
them without copying unchanged weights back, and rejects observed mutation.
Buffer transfers retain their normal behavior. The safetensors-backed
storage may be reclaimed by the OS; actual RAM/swap benefits require
measurement. Admission is staged: DiT/auxiliary load is checked first,
then LM load is checked independently after verified remapping and host
allocator cleanup. An incompatible checkpoint fails explicitly, not with a
silent fallback. The previous stream profile is unchanged when disabled.

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles stream \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing
```

Check report.json for checkpoint_backed_bytes, avoided_return_bytes,
admission_ram_gib, before_lm_load and sampled stage memory. Compare at similar
initial RAM/VRAM availability. The new path is not yet physically qualified.


## GPU priority: whole-component execution first (experimental)

The 9 December checkpoint-backed run of 6f3853d passed all 24 decoder
blocks, eight forwards and 192 calls. It avoided 22.51 GiB of decoder
return transfers and took 65.00 seconds (27.32 seconds generation,
33.29 seconds model loading). Peak sampled RSS was 12.85 GiB,
swap 6.23 GiB, peak CUDA allocation 3.55 GiB. Available RAM at the
start was 11.345 GiB. This validates checkpoint-backed streaming, not
successful operation at 9–10 GiB available RAM.

The new gpu_stage profile prioritizes full unquantized DiT CUDA
residency during each upstream component context when the estimated
budget fits. With checkpoint backing, all frozen decoder blocks remain
resident across diffusion forwards, preserving original mapped CPU
weights for later restoration. On budget failure/OOM it retries a
smaller VAE chunk or partial decoder streaming. LM is planned for CUDA
component offload; CPU LM fallback is not selected. VAE CPU forcing
is disabled and actual VAE decode weights are checked for CUDA
residency. The upstream version may still fail or need smaller
workloads; the new profile is not yet physically qualified.
It does not eliminate CPU storage or all component transfers.

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles gpu_stage stream \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing
```

Compare observed max_resident_blocks (24 for whole-component execution),
decoder transfer_bytes, CUDA VAE audit, process RSS/swap, and elapsed
time. Optional nvidia-smi samples report device-wide utilization and
VRAM including other processes. Average utilization includes startup
and model loading; it is not the kernel-only utilization or SM occupancy.


### Physical GPU priority validation (a24ff7a, 9 December 2026)

One 15-second Turbo + 1.7B LM case per profile passed on RTX 5060.
GPU priority observed all 24 decoder blocks resident, eight complete
forwards and six CUDA VAE decode calls. The independent small CUDA
parity probe also passed two forwards with one full-decoder load.

| Metric | Checkpoint stream | GPU priority + checkpoint backing |
|---|---:|---:|
| Total elapsed (s) | 61.85 | 56.20 |
| Cold model load (s) | 28.87 | 31.53 |
| Generation (s) | 28.13 | 20.32 |
| Final observed model context (s) | 5.82 | 2.37 |
| Final observed VAE context (s) | 8.68 | 1.42 |
| Cumulative decoder H2D (GiB) | 22.51 | 8.44 |
| Peak allocated CUDA (GiB) | 3.55 | 4.82 |
| Device-wide mean GPU utilization (%) | 12.47 | 12.54 |
| Device-wide max sampled GPU utilization (%) | 89 | 98 |
| Sampled peak process RSS (GiB) | 15.10 | 13.82 |
| Sampled peak process swap (GiB) | 5.69 | 6.68 |

GPU priority loaded the full decoder once per upstream model context,
three times total, not just once per entire job. Startup and idle time
are included in device-wide samples. These are single observations,
not repeated controlled benchmarks. Initial available RAM differed
(11.606 vs 11.320 GiB); sampled RSS includes mapped pages and is not
unique physical memory consumption.

Cold loading is now the largest measured latency component. The
follow-up code records separate load:dit_and_aux, load:checkpoint_backing
and load:lm stages and model_cache events. For an exact compatible
already-loaded configuration, a duration-dependent additional-workspace
guard replaces the cold-weight admission estimate. Incompatible models
or real memory pressure still cause eviction; the critical RAM guard
remains. This warm admission heuristic and actual warm-job speed
require physical validation. No claim of a new cold-start RAM saving
is made. Test two successive generations with the same model, profile
and LM in the desktop application without unloading, then inspect
diagnostics.json for model_cache_hit and the model_load duration.


## Adaptive desktop policy (development)

The new Adaptive desktop mode samples available RAM and CUDA capacity at
admission and again before retries. It reserves RAM for normal desktop use
(default 15% of physical RAM, bounded to 2–8 GiB) and VRAM for other GPU users
(default 8%, bounded to 0.5–2 GiB); both reserves can be overridden in Engine
settings. It selects resident CUDA when the combined estimated workload fits
the available VRAM budget, otherwise stage-wise CUDA, then block streaming.
It does not silently switch the LM or VAE to CPU. Explicit CPU selection is
allowed with a conservative host-memory estimate. Swap is not counted as
available RAM. The optional checkpoint-backed staged loading retains its
second independent LM admission check, with the desktop reserve included.
A compatible warm cache is reused only when additional workspace fits;
an incompatible or low-headroom cache is evicted and the budget re-evaluated.

The desktop monitor releases idle adaptive workers on sustained low available
RAM or after a configurable idle timeout (default 120 seconds). During an
adaptive job, three consecutive critical RAM samples can stop the worker
even if swap remains available. This is a protective cancellation, not
resumable inference or live tensor migration. GPU activity from other
applications is reflected in available VRAM at planning/retry time; a game
starting during inference may still lead to OOM and retry. It does not close
other applications. These estimates and reserves are policy targets, not
hard OS limits, and physical validation is pending. Existing explicitly
saved profiles are unchanged; new desktop configurations default to Adaptive.
On non-Linux systems the worker can read memory through psutil if installed;
otherwise unknown available RAM fails admission rather than assuming capacity.

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles adaptive \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing
```

Keep ordinary desktop applications open for this test. If it refuses the
job, inspect memory_plan events before adjusting reserves; do not disable
safety merely to make a test pass. True low-RAM initial model loading and
live mid-job memory migration are separate optimization work.


### Adaptive physical validation, 9 December 2026 (f3fa9e3)

One of two 15-second Turbo + 1.7B LM cases passed. Both selected partial
decoder streaming with the 2.1795 GiB desktop RAM reserve and 0.6062 GiB
VRAM reserve. The first started at 9.566 GiB available RAM and stopped
at the second admission check (6.734 available versus 7.63 required).
The second started at 10.994 GiB and passed that check (7.694 available).
It produced valid 48 kHz stereo audio in 53.743 seconds, all 24 decoder
blocks, eight forwards and six CUDA VAE decodes. Peak allocated CUDA
memory was 3.554 GiB. LM loading took 24.973 seconds, with sampled peak
RSS 13.883 GiB, peak swap 5.561 GiB and minimum host available RAM
2.514 GiB. Only about 8.1 MiB of PyTorch CUDA allocation was observed
during LM loading. RSS and swap maxima need not coincide; mapped file
pages can inflate RSS without equally reducing available RAM.

The current upstream main LM loader calls from_pretrained before
converting to the target dtype. The exact locally tested ACE revision
could not be retrieved remotely; compatibility with that revision is
not assumed. The opt-in low-memory LM adapter scopes the loader
override to the selected local safetensors checkpoint, supplies BF16
and low_cpu_mem_usage to Transformers, checks materialized parameter
dtype, emits lm_loader evidence, and restores the upstream module
binding even on failure. It leaves ACE tokenization, constrained
decoding and generation intact. No numerical parity or actual memory
improvement is claimed before testing. The existing admission
thresholds and default profile behavior are unchanged. Some Transformers
versions may require Accelerate for low_cpu_mem_usage.

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles adaptive \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing --low-memory-lm
```

First compare under an already-admissible initial memory state; the
6.734 GiB staged admission rejection remains intentional until actual
loading measurements justify revising the estimate. Check lm_loaders
and load:lm stage memory/time. This adapter does not guarantee browser
responsiveness, eliminate LM offload, or solve all low-memory cases.


## Configurable placement and LM loading policies

Adaptive desktop now has a separate resource placement selector:
automatic, resident GPU, stage-wise GPU, GPU block streaming, or hybrid
CPU LM/VAE + GPU DiT. Automatic prefers resident, then whole-component
GPU, then streaming, then hybrid when VRAM is insufficient for the LM
but the conservative host RAM estimate fits. Explicit strategies are
not silently replaced with another strategy. CPU-only inference can
be selected via Device; with Device Auto and no CUDA, CPU admission is
allowed unless disabled by the caller. The CUDA verifier still requires
GPU DiT. Physical results for hybrid and automatic CPU fallback are
pending. The policy uses live available memory per job and retry, not
continuous migration, and retains reserve and admission checks.

LM loading is independently configurable: automatic (validated BF16
host loader for compatible local CUDA safetensors, otherwise native),
native ACE, BF16 host, or experimental direct GPU BF16. Direct GPU
uses a full device map and validates every LM parameter at loading
and after initialization. It is only allowed without LM CPU offload
(e.g. resident GPU); it does not implement SSD-to-GPU DMA or lazy
stage-wise LM eviction. The automatic loader deliberately does not
select unvalidated direct GPU loading yet. Existing explicit memory
profiles remain selectable. New GUI configurations default to adaptive
automatic placement and automatic loader. The direct GPU path requires
a compatible Transformers/Accelerate stack and physical validation.

Example automatic test (keeps normal desktop applications open):

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles adaptive \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing \
  --placement auto --lm-loader auto
```

On a GPU with sufficient VRAM for all components, use
`--placement resident --lm-loader direct_gpu` to qualify direct
LM loading. Do not expect that combination to fit the RTX 5060 8 GB
with the 1.7B LM and Turbo simultaneously.


### Low-resource admission regression (4be9fcc)

A 15-second Turbo + 1.7B LM job was rejected with 7.914 GiB
available RAM (9.559 GiB estimated admission threshold) and 4.935
GiB usable VRAM (5.0 GiB estimated LM requirement). No inference
or model loading occurred. CUDA parity probes passed. The planner
now records candidate-specific RAM/VRAM rejection reasons and an
explicit admission status; automatic placement considers feasible
alternatives without changing the selected model or parameters.

An experimental explicit placement `sequential` runs LM first,
releases its weights, then loads DiT at ACE's existing generation
boundary. It preserves upstream seeds, metadata and semantic codes.
It is limited to LM-assisted text2music without draft/format or
source/reference input. It checks RAM and VRAM independently again
at each phase, retains desktop reserves and does not enter the
automatic candidate set until physical testing. It can optionally
use direct GPU LM loading. The exact local ACE revision remains
unqualified. This method avoids overlapping model lifetimes but
does not remove the conservative single-stage DiT admission
requirement; the reported 7.914 GiB RAM state may still be rejected.
It reloads per variant and gives up warm-model caching.

Test first with sufficient available RAM and VRAM:

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles adaptive \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing \
  --placement sequential --lm-loader direct_gpu
```

A passing result must include verified LM release, full CUDA
decoder execution and CUDA VAE decode. Compare stage RSS, swap,
latency and actual GPU allocation. Failure is evidence for further
qualification, not grounds to disable admission safeguards.


## Independent component lifecycle policies

Engine > Model lifecycle defaults to Automatic in the Adaptive desktop
profile. It is independent of device placement and LM loading method.

| Policy | Weight lifetime |
| --- | --- |
| Offloading | Existing ACE loading and placement; inactive offloaded weights stay on CPU. Resident placement keeps them on GPU. |
| Unloading | Eager initialization; unload LM at the LM/DiT boundary and release inactive DiT/VAE/text weights, reloading when necessary. |
| Lazy | Defer DiT/VAE/text weights until accessed; retain loaded components through native offload/streaming for reuse. |
| Unloading + Lazy | Defer DiT/VAE/text weights, release components after each usage context; with LM-assisted text2music load and release LM before DiT. |

Automatic selects the existing offloading route for resident/hybrid/CPU
and high RAM headroom. On compatible staged/streaming CUDA text2music
it uses lazy at moderate headroom, unloading at narrow but sufficient
eager-load headroom, or unloading + lazy when the eager-load estimate
does not fit. The new paths are experimental: the planner checks
independent ACE loader/context hooks and rejects explicit incompatible
policies. Automatic does not change the selected model or prompt.
For other tasks the native route remains available. The current
local ACE revision has not yet been validated with these independent
component hooks. Models can be accessed outside the expected contexts
in some upstream versions, so actual lifetime and compatibility must
be measured. Nested active contexts cannot evict one another.

The isolated DiT/auxiliary admission estimates are checked again before
each materialization, and the host reserve is retained during execution.
LM and decoder stages have separate budget checks. The earlier
8.531 GiB available RAM report rejected at 9.559 GiB. With separate
lifetimes and the same weights/reserve the initial heuristic threshold
is about 8.139 GiB, not a measured maximum RSS or success guarantee.
The scheduler does not count swap as RAM or reduce desktop reserves.
CUDA available capacity includes only unallocated cached CUDA memory,
not active PyTorch allocations.

For every component the runtime records deferred/loaded/released
events. Eviction rejects outstanding references to the module or its
direct parameter/buffer objects; this does not guarantee every aliased
tensor storage or OS cache page has been reclaimed. For streaming,
the existing block mechanism can still return static/streamed weights
to CPU before release. LM loader defaults remain unchanged; direct
GPU remains experimental. CUDA audit is attached inside actual
component use rather than triggering eager loading for diagnostics.

To qualify the low-RAM route explicitly, then automatic:

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles adaptive \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing \
  --placement auto --lifecycle unloading_lazy --lm-loader auto
```

Use `--lifecycle auto`, `offloading`, `lazy`, or `unloading`
to compare. The verifier requires actual deferred/released evidence
for the selected lifecycle, decoder CUDA execution and CUDA VAE.
No real checkpoint result for the new lifecycles is claimed yet.


### First independent lifecycle hardware run (c90cd65)

The unloading_lazy request started with 8.711 GiB available RAM and
5.118 GiB usable VRAM after reserve. The LM phase passed: BF16 host
loading took 13.454 seconds, sampled peak RSS was 4.824 GiB,
peak process swap zero, peak allocated CUDA 3.551 GiB during LM
generation. LM release was recorded and CUDA allocation returned to
8.1 MiB at lazy DiT initialization. All three DiT-side components
were deferred. The job failed later, in an upstream VAE conditioning
scope, when DiT load admission saw 8.136 versus 8.139 GiB required.
No completed music, DiT diffusion or VAE decode was verified.

ACE target conditioning can enter a VAE scope for semantic-code
conversion using DiT, or for silence latents that do not require
VAE weights. In unloading_lazy the VAE scope now defers allocation
until a real VAE attribute/method access. A scope that never touches
VAE weights emits unused_context; actual decode still uses the
native component loader and CUDA audit. Truly overlapping active
components cannot be discarded. Marginal RAM admission shortfalls
(up to 128 MiB) now trigger own-heap cleanup and up to four
quarter-second rechecks. The threshold and desktop reserve are
unchanged; if the available RAM stays below budget the job rejects.
The new behavior is covered by mocked lifecycle tests, not yet by
a complete physical checkpoint run.


### Independent lifecycle release-boundary regression (03420df)

The next physical run admitted 8.979 GiB host RAM and 5.087 GiB usable
VRAM. DiT loading began with 8.578 GiB available versus 8.139 GiB
required; the unused VAE context no longer materialized VAE weights.
LM loading and generation succeeded and LM release was recorded.
The request stopped during the initial model context with an
outstanding-reference error, before verified diffusion or final audio.
Sampled request peak RSS was 9.311 GiB, minimum host available RAM
7.806 GiB, peak process swap 156 KiB, and peak allocated CUDA
3.551 GiB. These are partial-run metrics, not a successful benchmark.

In ACE's current upstream audio-code helper, local quantizer and
detokenizer references can outlive the inner model context. The
component manager now retains only weak references when retiring a
module, emits release_pending if necessary, and verifies release
after the native helper returns, before any new component
materialization, and before successful generation completion.
Persistent live references still block new loads and produce
release_blocked evidence with a bounded list of reference names.
No release event is emitted until all tracked objects are gone.
This is object lifetime evidence, not a guarantee about aliased
storage or OS cache pages. CUDA audits are registered before
streaming forward hooks, so validation observes CUDA weights before
the streaming hook releases the group. Physical validation remains
required; no RAM or VRAM thresholds were relaxed.


## Audio-code conditioning deduplication and selective loading

Current upstream ACE target-latent preparation and LM hint preparation
both call `_decode_audio_codes_to_latents` for the same serialized code
string. For unloading_lazy, a cache scoped to the native `_prepare_batch`
call reuses a private clone of a deterministic non-gradient 3-D latent
for the same exact code string, device and dtype. It is bounded to 16
entries and 16 MiB and cleared on return or exception. No inter-job
cache, and no mutation of native inference parameters. Cache hits are
recorded as `audio_code_cache` events. It may not hit if the local
upstream revision uses different codes or gradient-enabled contexts.

The separate opt-in `audio_codec` path reads only the safetensors
prefixes `tokenizer.quantizer.` and `detokenizer.` (including indexed
shards). It uses the checkpoint's native FSQ and detokenizer constructors
without constructing the full decoder or other DiT components, validates
the exact persistent state keys and shapes, initializes nonpersistent
buffers through the native constructors, preserves CPU RNG during
construction and invokes the original ACE conversion helper against a
restricted facade. The current prototype is limited to local
acestep-v15-turbo, BF16 CUDA, no flash attention, and unloading_lazy.
It requires compatible native checkpoint code (SDPA non-flash path);
the exact installed ACE revision is not yet qualified. It retains
host/device admission checks and verifies tracked module/tensor release.
Unsupported cases fail explicitly; no silent precision or algorithm change.

First run the parity qualification (native full DiT conversion and
selective conversion, exact tensor equality required):

```bash
"$HOME/AI/.envs/ace/bin/python" scripts/verify_gpu.py \
  --ace-repo "$HOME/AI/music/ACE-Step-1.5" \
  --models acestep-v15-turbo --profiles adaptive \
  --lm acestep-5Hz-lm-1.7B --duration 15 --checkpoint-backing \
  --placement auto --lifecycle unloading_lazy --lm-loader auto \
  --audio-codec verify
```

Only after parity passes on the same checkpoint and runtime, repeat
with `--audio-codec split`. The verifier requires selective release
evidence and exactly one full DiT materialization in split mode, in
addition to full decoder CUDA and VAE evidence. Native mode remains
the default. Report includes selected checkpoint bytes, cache events,
codec evidence and full DiT materialization count. No actual speedup
or memory reduction is asserted before real measurements. Verification
runs have extra work and are not performance benchmarks.
