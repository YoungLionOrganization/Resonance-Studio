"""Offline real ACE repaint or explicit PCM-only qualification with no model claims."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backends.ace_step.config import payload


def compare(source, master):
    with wave.open(str(source)) as a, wave.open(str(master)) as b:
        if a.getparams() != b.getparams() or a.getsampwidth() != 2 or a.getnchannels() not in (1, 2):
            raise ValueError("Expected matching PCM16 mono or stereo")
        rate, channels = a.getframerate(), a.getnchannels()
        if a.getnframes() < rate*58:
            raise ValueError("Source too short")
        changes = [0]*channels
        nonzero = False
        for part, count in enumerate((42*rate, 16*rate, a.getnframes()-58*rate)):
            while count:
                n = min(65536, count)
                old, new = a.readframes(n), b.readframes(n)
                if len(old) != len(new) or len(old) != n*channels*2:
                    raise ValueError("Truncated PCM")
                if part != 1 and old != new:
                    raise ValueError("Exterior changed")
                if part == 1:
                    nonzero |= bool(new.strip(b'\0'))
                    for i in range(channels):
                        x, y = memoryview(old).cast('h')[i::channels], memoryview(new).cast('h')[i::channels]
                        changes[i] += sum(l != r for l, r in zip(x, y))
                count -= n
        if not nonzero or not any(changes):
            raise ValueError("Silent or unchanged selection")
        return dict(rate=rate, frames=a.getnframes(), channels=channels,
                    changed_samples=changes, exterior_mismatches=0)


def inference(args, directory):
    repo = args.ace.resolve()
    for name in ("acestep-v15-turbo", "vae", "Qwen3-Embedding-0.6B"):
        folder = repo / "checkpoints" / name
        if not folder.is_dir() or not any(folder.glob("*.safetensors")):
            raise ValueError(f"Missing local checkpoint: {name}")
    with wave.open(str(args.source)) as f:
        duration = f.getnframes()/f.getframerate()
        if not 58 <= duration <= 3600 or f.getsampwidth()!=2:
            raise ValueError("Expected 58–3600 s of PCM16")
    prompt = args.prompt_file.read_text(encoding="utf-8")
    lyrics = args.lyrics_file.read_text(encoding="utf-8") if args.lyrics_file else ""
    params = payload(dict(task_type="repaint", repainting_start=42, repainting_end=58,
                          model="acestep-v15-turbo", chunk_mask_mode="explicit",
                          audio_duration=duration, guidance_scale=1., inference_steps=8,
                          seed=args.seed, use_random_seed=False, audio_format="wav"),
                     prompt, lyrics, not bool(args.lyrics_file), str(args.source))
    engine = dict(repo=str(repo), config=params["model"], lm="acestep-5Hz-lm-0.6B",
                  device=args.device, backend="pt", init_llm=False, offload=True,
                  offload_dit=True, flash=False, memory_mode="adaptive", audio_codec="native",
                  stream_cache_mib=0, quantization="off", oom_retry=False)
    job = dict(op="generate", id=uuid.uuid4().hex, params=params, output=str(directory),
               project=dict(source=str(args.source.resolve()), instrumental=not bool(args.lyrics_file)),
               engine=engine)
    request = json.dumps(job)+'\n{"op":"shutdown"}\n'
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONUTF8="1")
    result = subprocess.run([sys.executable, "-B", "-u", ROOT/"backends/ace_step/local_worker.py"],
                            cwd=repo, input=request.encode(), stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, timeout=7200, env=env, check=True)
    for line in result.stdout.splitlines():
        event = json.loads(line)
        if event.get("request_id")==job["id"] and event.get("event")=="result":
            audio, = event["data"]
            path = Path(audio["path"]).resolve(strict=True)
            if path.is_relative_to(directory/job["id"]):
                return path
    raise RuntimeError("No validated worker output. Check local model, runtime and admission.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--verifier", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--ace", type=Path)
    mode.add_argument("--replacement", type=Path)
    parser.add_argument("--prompt-file", type=Path)
    parser.add_argument("--lyrics-file", type=Path)
    parser.add_argument("--device", choices=("cpu","cuda","mps"), default="cpu")
    parser.add_argument("--seed", type=int, default=271828)
    args = parser.parse_args()
    if args.ace and not args.prompt_file:
        parser.error("--ace requires --prompt-file")
    directory = ROOT/"gpu-validation"/("repaint-"+uuid.uuid4().hex)
    directory.mkdir(mode=0o700, parents=True)
    start = time.monotonic()
    report = dict(mode="worker" if args.ace else "pcm-only", listening="pending", passed=False)
    try:
        generated = args.replacement or inference(args, directory)
        subprocess.run([args.verifier.resolve(), args.source.resolve(), generated.resolve(), directory],
                       check=True, timeout=300)
        report.update(compare(args.source, directory/"master.wav"))
        report["passed"] = True
    finally:
        report["wall_seconds"] = time.monotonic()-start
        (directory/"report.json").write_text(json.dumps(report, indent=2))
        print(directory.name, report)


if __name__ == "__main__":
    main()
