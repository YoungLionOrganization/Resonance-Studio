#!/usr/bin/env python3
"""Run actual ACE-Step checkpoints through Resonance's worker on a CUDA device.

No mocks, downloads, or CPU substitution. Run with the existing ACE interpreter.
A nonzero exit status means that at least one requested verification failed.
"""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backends.ace_step.config import payload
from scripts.gpu_usage import GpuUsageSampler, usage_report


def checkpoint_files(folder):
    """Check real safetensors headers, shard coverage, and on-disk lengths."""
    if not (folder / "config.json").is_file():
        raise ValueError(f"Missing checkpoint config: {folder}")
    single = folder / "model.safetensors"
    index = folder / "model.safetensors.index.json"
    if single.is_file():
        files = [single]
        weight_map = None
    elif index.is_file():
        weight_map = json.loads(index.read_text())["weight_map"]
        names = set(weight_map.values())
        if not names or any(Path(n).name != n for n in names):
            raise ValueError(f"Invalid shard index: {index}")
        files = [folder / n for n in sorted(names)]
    else:
        raise ValueError(f"No final safetensors checkpoint: {folder}")
    manifests = []
    for file in files:
        size = file.stat().st_size
        with file.open("rb") as stream:
            prefix = stream.read(8)
            if len(prefix) != 8:
                raise ValueError(f"Truncated safetensors file: {file}")
            length = struct.unpack("<Q", prefix)[0]
            if not 0 < length <= min(size-8, 100_000_000):
                raise ValueError(f"Invalid safetensors header: {file}")
            header = json.loads(stream.read(length))
        tensors = {k: v for k, v in header.items() if k != "__metadata__"}
        ranges = sorted(tuple(v["data_offsets"]) for v in tensors.values())
        end = 0
        for start, stop in ranges:
            if start != end or stop < start:
                raise ValueError(f"Invalid tensor offsets: {file}")
            end = stop
        if not tensors or end != size-8-length:
            raise ValueError(f"Truncated or inconsistent weights: {file}")
        if weight_map is not None:
            expected = {k for k, name in weight_map.items() if name == file.name}
            if expected != set(tensors):
                raise ValueError(f"Shard index mismatch: {file}")
        manifests.append(dict(file=str(file), bytes=size, tensors=len(tensors)))
    return manifests


def validate_audio(path, output_root, expected_duration):
    import numpy as np
    import soundfile as sf
    path = Path(path).resolve()
    if not path.is_relative_to(output_root.resolve()) or not path.is_file():
        raise ValueError(f"Missing or unexpected output path: {path}")
    info = sf.info(str(path))
    if info.samplerate <= 0 or info.channels <= 0 or info.frames <= 0:
        raise ValueError("Empty or undecodable generated audio")
    duration = info.frames / info.samplerate
    if not 0.80*expected_duration <= duration <= expected_duration+max(5, expected_duration*.2):
        raise ValueError(f"Audio duration differs from request: {duration:.2f}s")
    samples = 0
    squared = 0.0
    peak = 0.0
    with sf.SoundFile(str(path)) as stream:
        for block in stream.blocks(blocksize=65536, dtype="float32", always_2d=True):
            if not np.isfinite(block).all():
                raise ValueError("Generated audio contains NaN or infinity")
            samples += block.size
            squared += float(np.square(block.astype("float64")).sum())
            peak = max(peak, float(np.abs(block).max()))
    rms = math.sqrt(squared/samples) if samples else 0.0
    if rms <= 1e-6:
        raise ValueError("Generated audio is silent")
    return dict(path=str(path), sample_rate=info.samplerate, channels=info.channels,
                seconds=duration, frames=info.frames, rms=rms, peak=peak)


def validate_events(events, profile):
    results = [e["data"] for e in events if e.get("event") == "result"]
    audits = [e for e in events if e.get("event") == "cuda_audit"]
    metrics = [e for e in events if e.get("event") == "metrics"]
    streams = [e for e in events if e.get("event") == "streaming"]
    errors = [e.get("message") for e in events if e.get("event") == "error"]
    if errors or len(results) != 1 or not results[0] or not audits or not metrics:
        raise ValueError(f"Worker verification failed: {errors or 'missing result/audit/metrics'}")
    for a in audits:
        if (not str(a["device"]).startswith("cuda:") or a["completed_forwards"] < 1
                or a["decoder_blocks"] < 1 or a["executed_blocks"] != a["decoder_blocks"]
                or a["block_calls"] != a["decoder_blocks"]*a["completed_forwards"]
                or not a["cuda_elapsed_ms"] > 0):
            raise ValueError("Incomplete CUDA decoder evidence")
    if any(m["peak_allocated_bytes"] <= 0 or m["peak_reserved_bytes"] < m["peak_allocated_bytes"] for m in metrics):
        raise ValueError("Missing CUDA memory evidence")
    if profile == "stream":
        verified = [s for s in streams if s.get("completed_forwards", 0) > 0]
        if not verified or not any(s["max_resident_blocks"] < s["blocks"] for s in verified):
            raise ValueError("No genuinely partial decoder block residency observed")
        if any(s["executed_blocks"] != s["blocks"] or s["transfer_bytes"] <= 0 for s in verified):
            raise ValueError("Incomplete layer streaming evidence")
    return results[0], audits, metrics, streams


def git_revision(path):
    try:
        return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"],
                                       text=True, stderr=subprocess.DEVNULL, timeout=10).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def tiny_cuda_parity(device, checkpoint_backing=False):
    """Independent real CUDA test: layer streaming must preserve eager outputs."""
    import torch
    from torch import nn
    from backends.ace_step.streaming import BlockStreamer
    torch.manual_seed(1234)
    class Decoder(nn.Module):
        def __init__(self):
            super().__init__()
            self.proj = nn.Linear(32, 32)
            self.layers = nn.ModuleList([nn.Linear(32, 32) for _ in range(5)])
        def forward(self, x):
            x = self.proj(x)
            for block in self.layers:
                x = torch.tanh(block(x))
            return x
    class Model(nn.Module):
        def __init__(self):
            super().__init__()
            self.decoder = Decoder()
        def forward(self, x):
            return self.decoder(x)
    model = Model().eval().requires_grad_(False)
    x = torch.randn(2, 12, 32, device=device)
    with torch.inference_mode():
        expected = model.to(device)(x).clone()
        model.to("cpu")
        reports = []
        cases = [(1, False, False), (3, False, False)] + ([(1, True, False), (3, True, False), (5, True, True)] if checkpoint_backing else [])
        for max_blocks, reuse, whole in cases:
            streamer = BlockStreamer(model, device, reserve_mib=256,
                                     max_blocks=max_blocks, reuse_cpu=reuse, whole=whole)
            streamer.activate()
            try:
                actual = model(x)
                torch.cuda.synchronize(device)
                torch.testing.assert_close(actual, expected, rtol=1e-5, atol=1e-6)
                stats = streamer.stats()
                assert stats["completed_forwards"] == 1
                assert stats["executed_blocks"] == 5
                assert stats["max_resident_blocks"] <= max_blocks
                if whole:
                    torch.testing.assert_close(model(x), expected, rtol=1e-5, atol=1e-6)
                    assert streamer.group_loads == 1
            finally:
                streamer.deactivate()
            stats = streamer.stats()
            if reuse:
                assert stats["avoided_return_bytes"] > 0
            reports.append(dict(stats, cpu_backing=reuse))
            assert all(p.device.type == "cpu" for p in model.parameters())
        if checkpoint_backing:
            # The small deterministic decoder must reuse frozen weights across
            # forwards, produce the same result and release every cached block.
            streamer = BlockStreamer(model, device, reserve_mib=256,
                                     max_blocks=2, reuse_cpu=True, cache_mib=1)
            streamer.activate()
            try:
                for _ in range(3):
                    torch.testing.assert_close(model(x), expected, rtol=1e-5, atol=1e-6)
                stats = streamer.stats()
                assert stats['completed_forwards'] == 3
                assert stats['cache_hits'] > 0
                assert stats['cache_saved_h2d_bytes'] > 0
                assert stats['cache_peak_bytes'] <= 1024**2
                assert stats['max_resident_blocks'] < 5
                assert stats['h2d_bytes'] + stats['cache_saved_h2d_bytes'] == 3*sum(streamer.sizes)
            finally:
                streamer.deactivate()
            assert not streamer.cached and not streamer.resident
            assert all(p.device.type == 'cpu' for p in model.parameters())
            reports.append(dict(streamer.stats(), cpu_backing=True))
    return reports


def report_events(directory, kind):
    """Preserve preflight evidence even when generation failed before CUDA."""
    path = Path(directory) / "events.jsonl"
    if not path.is_file():
        return []
    plans = []
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event, dict) and event.get("event") == kind:
                plans.append(event)
    return plans


def memory_plans(directory):
    return report_events(directory, "memory_plan")


def run_case(args, model, profile, directory):
    directory.mkdir(parents=True, exist_ok=False)
    checkpoint_root = args.ace_repo / "checkpoints"
    manifests = checkpoint_files(checkpoint_root / model)
    if not (checkpoint_root / model / "silence_latent.pt").is_file():
        raise ValueError("Missing DiT silence_latent.pt")
    for auxiliary in ("vae", "Qwen3-Embedding-0.6B"):
        if not (checkpoint_root / auxiliary).is_dir():
            raise ValueError(f"Missing shared checkpoint directory: {auxiliary}")
    if args.lm:
        manifests += checkpoint_files(args.ace_repo / "checkpoints" / args.lm)
    turbo = "turbo" in model
    raw = payload(dict(model=model, audio_duration=args.duration, bpm=120,
                       key_scale="D Minor", time_signature="4", batch_size=1,
                       audio_format="wav", inference_steps=args.steps or (8 if turbo else 50),
                       guidance_scale=1.0 if turbo else 7.0, shift=3.0 if turbo else 1.0,
                       use_random_seed=False, seed=271828, thinking=bool(args.lm),
                       use_cot_metas=False, use_cot_caption=False, use_cot_language=False,
                       allow_lm_batch=False), "Cinematic synthwave instrumental, melodic synthesizer and drums",
                  "", True)
    engine = dict(repo=str(args.ace_repo), config=model, lm=args.lm or "acestep-5Hz-lm-0.6B",
                  device=args.device, backend="pt", init_llm=bool(args.lm), offload=True,
                  offload_dit=True, flash=False, memory_mode=profile,
                  quantization="off" if profile in ("stream","gpu_stage","adaptive") else args.quantization,
                  oom_retry=True, verify_cuda=True, stream_max_blocks=args.max_blocks,
                  stream_checkpoint_backing=args.checkpoint_backing, stream_cache_mib=args.layer_cache_mib,
                  low_memory_lm=args.low_memory_lm,
                  lm_loader_policy=args.lm_loader or ("bf16_host" if args.low_memory_lm else "auto" if profile == "adaptive" else "standard"),
                  placement_policy=args.placement,
                  lifecycle_policy=args.lifecycle,
                  audio_codec=args.audio_codec, cpu_threads=args.cpu_threads,
                  desktop_ram_reserve_mib=args.desktop_ram_reserve_mib,
                  desktop_vram_reserve_mib=args.desktop_vram_reserve_mib,
                  stream_reserve_mib=args.reserve_mib)
    job = dict(op="generate", id=uuid.uuid4().hex, output=str(directory),
               params=raw, project=dict(instrumental=True), engine=engine)
    (directory/"request.json").write_text(json.dumps(job, indent=2))
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUTF8="1")
    start = time.monotonic()
    with GpuUsageSampler(directory), (directory/"events.jsonl").open("w") as out, (directory/"worker.log").open("w") as err:
        result = subprocess.run([sys.executable, "-u", str(ROOT/"backends/ace_step/local_worker.py")],
                                cwd=args.ace_repo, env=env,
                                input=json.dumps(job)+"\n"+json.dumps(dict(op="shutdown"))+"\n",
                                text=True, stdout=out, stderr=err, timeout=args.timeout)
    if result.returncode:
        raise RuntimeError(f"Worker exited {result.returncode}; inspect {directory/'worker.log'}")
    events = [json.loads(line) for line in (directory/"events.jsonl").read_text().splitlines()]
    outputs, audits, metrics, streams = validate_events(events, profile)
    planned_backing = any(e.get('checkpoint_backing') for e in memory_plans(directory))
    if args.checkpoint_backing and (profile == 'stream' or (profile in ('gpu_stage','adaptive') and planned_backing)) and not any(e.get('checkpoint_backed_bytes',0)>0 and e.get('avoided_return_bytes',0)>0 for e in streams):
        raise ValueError('No checkpoint-backed streaming evidence')
    if args.layer_cache_mib:
        if not any(e.get('cache_hits',0)>0 and e.get('cache_saved_h2d_bytes',0)>0
                   and 0<e.get('cache_peak_bytes',0)<=args.layer_cache_mib*1024**2 for e in streams):
            raise ValueError('No verified bounded layer cache reuse; inspect available VRAM')
    vae_audits = [e for e in events if e.get('event') == 'vae_cuda_audit']
    plans = [e for e in memory_plans(directory) if e.get('stage') != 'before_lm_load']
    final_plan = next((p for p in reversed(plans) if p.get('desktop_strategy')), {})
    if (profile == 'gpu_stage' or (profile == 'adaptive' and final_plan.get('vae_placement') != 'cpu')) and (not vae_audits or any(not e['device'].startswith('cuda:') or e['decode_calls'] < 1 for e in vae_audits)):
        raise ValueError('No successful CUDA VAE decode evidence')
    lm_loaders = report_events(directory, 'lm_loader')
    if (args.low_memory_lm or args.lm_loader == 'bf16_host') and args.lm and not any(e.get('mode') == 'direct_bf16' for e in lm_loaders):
        raise ValueError('No direct BF16 LM load evidence')
    if args.lm_loader == 'direct_gpu' and args.lm and not any(e.get('mode') == 'direct_gpu_bf16' for e in lm_loaders):
        raise ValueError('No direct GPU LM load evidence')
    if args.placement == 'sequential' and not any(e.get('event')=='component_lifecycle' and e.get('component')=='lm' and e.get('state')=='released' for e in events):
        raise ValueError('No sequential LM release evidence')
    lifecycle_events = report_events(directory, 'component_lifecycle')
    mode = final_plan.get('effective_lifecycle','offloading')
    for component in ('model','vae','text_encoder'):
        if mode in ('lazy','unloading_lazy'):
            if not any(e.get('component')==component and e.get('state')=='deferred' for e in lifecycle_events):
                raise ValueError('Missing lazy evidence for '+component)
        if mode in ('unloading','unloading_lazy'):
            if not any(e.get('component')==component and e.get('state')=='released' for e in lifecycle_events):
                raise ValueError('Missing release evidence for '+component)
    if mode in ('unloading','unloading_lazy') and args.lm and not any(e.get('component')=='lm' and e.get('state')=='released' for e in lifecycle_events):
        raise ValueError('Missing LM release evidence')
    codec_events=report_events(directory,'audio_codec')
    dit_load_count=sum(e.get('component')=='model' and e.get('state')=='loaded' for e in lifecycle_events)
    if args.audio_codec=='split' and dit_load_count!=1:
        raise ValueError(f'Split codec expected one full DiT materialization, observed {dit_load_count}')
    if args.audio_codec!='native' and not any(e.get('mode')=='split' and e.get('state')=='released' for e in codec_events):
        raise ValueError('No selective codec release evidence')
    if args.audio_codec=='verify' and not any(e.get('state')=='parity_pass' and e.get('exact') for e in codec_events):
        raise ValueError('No exact native codec parity evidence')
    if args.cpu_threads:
        budgets = report_events(directory, 'cpu_thread_budget')
        if not budgets or any(e.get('requested') != args.cpu_threads or
                              not 1 <= e.get('effective',0) <= args.cpu_threads for e in budgets):
            raise ValueError('Missing or invalid CPU thread budget evidence')
    audio = [validate_audio(item["path"], directory, args.duration) for item in outputs]
    return dict(model=model, profile=profile, status="passed", duration_seconds=time.monotonic()-start,
                checkpoint_files=manifests, cuda_audits=audits, vae_cuda_audits=vae_audits, metrics=metrics,
                streaming=streams, audio=audio, dit_materializations=dit_load_count, memory_plans=memory_plans(directory), stage_metrics=report_events(directory, 'stage_metrics'), checkpoint_rebind=report_events(directory,'checkpoint_rebind'), cpu_thread_budget=report_events(directory,'cpu_thread_budget'), model_cache=report_events(directory, 'model_cache'), lm_loaders=report_events(directory, 'lm_loader'), component_lifecycle=report_events(directory, 'component_lifecycle'), audio_code_cache=report_events(directory,'audio_code_cache'), audio_codec=report_events(directory,'audio_codec'), gpu_usage=usage_report(directory), evidence_dir=str(directory))


def gpu_probe(device, checkpoint_backing=False):
    import torch
    if not torch.cuda.is_available():
        raise RuntimeError("No CUDA GPU in this Python environment; actual test not run")
    torch.cuda.set_device(torch.device(device))
    return dict(torch=torch.__version__, cuda=torch.version.cuda,
                gpu=torch.cuda.get_device_name(device),
                compute_capability=torch.cuda.get_device_capability(device),
                total_vram_bytes=torch.cuda.get_device_properties(device).total_memory,
                tiny_cuda_parity=tiny_cuda_parity(device, checkpoint_backing))


def summarize_repeats(cases):
    """Aggregate only successful cold-worker runs; never turn missing data into zero."""
    from statistics import median
    groups = {}
    for case in cases:
        groups.setdefault((case['model'],case['profile']),[]).append(case)
    summaries = []
    for (model,profile), group in groups.items():
        passed = [c for c in group if c['status']=='passed']
        metrics = {}
        def record(name, values):
            values = [v for v in values if isinstance(v,(int,float)) and not isinstance(v,bool)]
            if values:
                metrics[name] = dict(samples=len(values), minimum=min(values),
                                     median=median(values), maximum=max(values))
        def extrema(case, key, reducer=max):
            values = [e['sampled_extrema'][key] for e in case.get('stage_metrics',[])
                      if e.get('stage')=='request' and key in e.get('sampled_extrema',{})]
            return reducer(values) if values else None
        def counter(case,key):
            values = [e['resource_delta'][key] for e in case.get('stage_metrics',[])
                      if e.get('stage')=='request' and key in e.get('resource_delta',{})]
            return sum(values) if values else None
        record('wall_seconds',[c.get('duration_seconds') for c in passed])
        for key in ('process_rss_bytes','process_rss_anon_bytes','process_rss_file_bytes',
                    'process_rss_shmem_bytes','process_swap_bytes','cuda_allocated_bytes','cuda_reserved_bytes'):
            record(key,[extrema(c,key) for c in passed])
        record('minimum_host_available_bytes',[extrema(c,'host_available_bytes',min) for c in passed])
        for key in ('process_cpu_seconds','process_io_read_bytes','process_io_write_bytes','system_pswpin_pages','system_pswpout_pages'):
            record(key,[counter(c,key) for c in passed])
        # Older reports only contain the bidirectional total; never infer
        # a transfer direction from that value.
        for key in ('transfer_bytes','h2d_bytes','d2h_bytes','avoided_return_bytes','cache_saved_h2d_bytes'):
            record('stream_'+key,[sum(e[key] for e in c['streaming'])
                                  for c in passed if c.get('streaming') and
                                  all(key in e for e in c['streaming'])])
        summaries.append(dict(model=model,profile=profile,passed=len(passed),
                              failed=len(group)-len(passed),metrics=metrics))
    return summaries


def main():
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--internal-gpu-probe":
        print(json.dumps(gpu_probe(sys.argv[2], len(sys.argv)==4 and sys.argv[3]=="backing")))
        return 0
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ace-repo", type=Path, required=True)
    parser.add_argument("--models", nargs="+", help="Explicit DiT checkpoint names; default discovers all installed DiT directories")
    parser.add_argument("--profiles", nargs="+", choices=("auto", "safe", "gpu", "stream", "gpu_stage", "adaptive"), default=["auto", "stream"])
    parser.add_argument("--lm", help="Optional 5Hz LM checkpoint; default direct DiT")
    parser.add_argument("--device", default="cuda:0")
    parser.add_argument("--duration", type=int, default=15)
    parser.add_argument("--repeat", type=int, default=1, help="Repeat each case in a fresh worker (OS file cache is not flushed)")
    parser.add_argument("--steps", type=int, default=0, help="Override model-specific 8/50 steps")
    parser.add_argument("--quantization", choices=("auto", "int8", "off"), default="auto")
    parser.add_argument("--audio-codec", choices=("native","verify","split"), default="native", help="Experimental selective codec; verify exact native parity first")
    parser.add_argument("--lifecycle", choices=("auto","offloading","unloading","lazy","unloading_lazy"), default="auto", help="Independent component lifecycle for adaptive mode")
    parser.add_argument("--placement", choices=("auto","resident","staged","stream","hybrid","sequential"), default="auto", help="Placement policy for adaptive mode")
    parser.add_argument("--lm-loader", choices=("auto","standard","bf16_host","direct_gpu"), default=None)
    parser.add_argument("--low-memory-lm", action="store_true", help="Experimental direct BF16 safetensors LM loading")
    parser.add_argument("--desktop-ram-reserve-mib", type=int, default=0)
    parser.add_argument("--desktop-vram-reserve-mib", type=int, default=0)
    parser.add_argument("--max-blocks", type=int, default=4)
    parser.add_argument("--cpu-threads", type=int, default=0, help="Optional PyTorch intra-op thread cap; 0 preserves default")
    parser.add_argument("--layer-cache-mib", type=int, default=0, help="Experimental bounded GPU decoder cache; 0 disables")
    parser.add_argument("--checkpoint-backing", action="store_true", help="Experimental exact checkpoint-backed decoder streaming")
    parser.add_argument("--reserve-mib", type=int, default=1536)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--output", type=Path, default=Path("gpu-validation"))
    args = parser.parse_args()
    args.ace_repo = args.ace_repo.expanduser().resolve()
    args.output = args.output.expanduser().resolve()
    if not (args.ace_repo/"acestep").is_dir():
        parser.error("ACE-Step source directory not found")
    if not args.device.startswith("cuda") or not 10 <= args.duration <= 600 or not 1 <= args.max_blocks <= 64 or args.reserve_mib < 256 or args.timeout <= 0 or args.steps < 0:
        parser.error("Invalid CUDA verification parameters")
    if not 1 <= args.repeat <= 10:
        parser.error("Repeat count must be between 1 and 10")
    if not 0 <= args.cpu_threads <= 256:
        parser.error("CPU thread cap must be between 0 and 256")
    if not 0 <= args.layer_cache_mib <= 8192:
        parser.error("Layer cache must be between 0 and 8192 MiB")
    if args.layer_cache_mib and (not args.checkpoint_backing or args.audio_codec != 'split' or args.lifecycle != 'unloading_lazy' or args.profiles != ['adaptive']):
        parser.error("Layer cache requires adaptive, checkpoint backing, split codec and unloading_lazy")
    models = args.models or sorted(p.name for p in (args.ace_repo/"checkpoints").glob("acestep-v15*") if p.is_dir())
    names = models + ([args.lm] if args.lm else [])
    if not models or any(Path(name).name != name or name in (".", "..") for name in names):
        parser.error("Choose valid local checkpoint names")
    root = args.output / (dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid.uuid4().hex[:8])
    root.mkdir(parents=True)
    report = dict(resonance_revision=git_revision(ROOT), ace_revision=git_revision(args.ace_repo),
                  python=sys.version, device=args.device, lm=args.lm, requested_duration=args.duration,
                  repeat=args.repeat, repeat_scope="fresh_worker_not_cold_os_cache",
                  cases=[], status="failed")
    report_path = root/"report.json"
    def save():
        temp = report_path.with_suffix(".tmp")
        temp.write_text(json.dumps(report, indent=2))
        temp.replace(report_path)
    save()
    try:
        # Isolate the CUDA parity probe; its context is gone before model inference.
        probe = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--internal-gpu-probe", args.device] + (["backing"] if args.checkpoint_backing else []),
                               capture_output=True, text=True, timeout=120)
        if probe.returncode:
            raise RuntimeError(probe.stderr.strip() or "CUDA probe failed")
        report.update(json.loads(probe.stdout))
        save()
        for model in models:
            for profile in dict.fromkeys(args.profiles):
                for repeat in range(1,args.repeat+1):
                    print(f"Testing {model} / {profile} ({repeat}/{args.repeat})", flush=True)
                    directory = root / (f"{model}-{profile}" if args.repeat==1 else f"{model}-{profile}-r{repeat:02d}")
                    try:
                        case = run_case(args, model, profile, directory)
                    except Exception as exc:
                        case = dict(model=model, profile=profile, status="failed", error=str(exc),
                                    memory_plans=memory_plans(directory), stage_metrics=report_events(directory, 'stage_metrics'), checkpoint_rebind=report_events(directory,'checkpoint_rebind'), cpu_thread_budget=report_events(directory,'cpu_thread_budget'), model_cache=report_events(directory, 'model_cache'), lm_loaders=report_events(directory, 'lm_loader'), component_lifecycle=report_events(directory, 'component_lifecycle'), audio_code_cache=report_events(directory,'audio_code_cache'), audio_codec=report_events(directory,'audio_codec'), gpu_usage=usage_report(directory), evidence_dir=str(directory))
                    case["repeat_index"] = repeat
                    report["cases"].append(case)
                    report["repeat_summary"] = summarize_repeats(report["cases"])
                    save()
                    print(f"  {case['status']}: {case.get('error', case.get('duration_seconds'))}", flush=True)
        if report["cases"] and all(c["status"] == "passed" for c in report["cases"]):
            report["status"] = "passed"
    except Exception as exc:
        report["error"] = str(exc)
        print(str(exc), file=sys.stderr)
    finally:
        save()
        print(f"Report: {report_path}", flush=True)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
