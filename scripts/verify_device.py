#!/usr/bin/env python3
"""Sequential device regression suite. Uses existing Qt/ACE, never installs packages.
Run from the repository root with the existing ACE Python interpreter.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ace-repo", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, default=Path("build-device-validation"))
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--native-only", action="store_true", help="Repeat build, desktop and Python checks without GPU inference")
    parser.add_argument("--test-python", type=Path, help="Existing interpreter with pytest installed")
    parser.add_argument("--timeout", type=int, default=1800, help="Timeout per GPU inference case")
    args = parser.parse_args()
    if args.parallel < 1 or args.timeout < 1:
        parser.error("Parallelism and timeout must be positive")
    ace = args.ace_repo.expanduser().resolve()
    os.chdir(ROOT)
    build = args.build_dir.expanduser().resolve()
    output = ROOT / "gpu-validation"
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    suite = output / ("device-" + stamp)
    suite.mkdir(parents=True)
    summary = {"schema": 1, "status": "running", "started_utc": stamp,
               "python": sys.executable, "ace_repo": str(ace),
               "scope": "native" if args.native_only else "full", "cases": []}
    reports = []
    def save():
        temp = suite / "device-report.tmp"
        temp.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        temp.replace(suite / "device-report.json")
    def record(name, status, **extra):
        summary["cases"].append(dict(name=name, status=status, **extra))
        save()
        print(f"  {status.upper()}: {name}", flush=True)
    def run(name, command, *, env=None, optional=False, gpu=False):
        command = [str(x) for x in command]
        log = suite / (name + ".log")
        print(f"\n>>> {name}: {shlex.join(command)}", flush=True)
        before = set(output.iterdir()) if gpu else set()
        start = time.monotonic()
        code = None
        error = None
        try:
            with log.open("w", encoding="utf-8") as stream:
                stream.write("$ " + shlex.join(command) + "\n")
                stream.flush()
                result = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                        env=env, check=False,
                                        timeout=120 if name in ("wayland-smoke","xcb-smoke") else None)
                code = result.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            error = str(exc)
            with log.open("a", encoding="utf-8") as stream:
                stream.write(error + "\n")
        evidence = []
        if gpu:
            for directory in sorted(set(output.iterdir()) - before):
                report = directory / "report.json"
                if directory.is_dir() and report.is_file():
                    reports.append(directory)
                    evidence.append(str(report.relative_to(ROOT)))
        record(name, "passed" if code == 0 else "unavailable" if optional else "failed",
               exit_code=code, elapsed_seconds=round(time.monotonic()-start, 3),
               command=command, log=log.name, reports=evidence, error=error)
        if code != 0:
            lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
            print("\n".join(lines[-12:]), flush=True)
        return code == 0
    def skip(name, reason):
        record(name, "skipped", reason=reason)
    def gpu(name, model, *options):
        run(name, [sys.executable, ROOT/"scripts/verify_gpu.py", "--ace-repo", ace,
                   "--models", model, "--timeout", args.timeout, *options], gpu=True)
    def finalize():
        required = [case for case in summary["cases"] if case["status"] not in ("unavailable", "skipped")]
        summary["counts"] = {state:sum(c["status"]==state for c in summary["cases"])
                             for state in ("passed","failed","skipped","unavailable")}
        summary["status"] = ("failed" if any(c["status"]=="failed" for c in required) else
                             "incomplete" if summary["counts"]["skipped"] or not required else "passed")
        save()
        archive = output / ("device-" + stamp + ".zip")
        # Include logs/requests/reports, not generated WAVs, model weights or
        # prior validation runs. Full audio remains in its original directory.
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            for directory in [suite, *reports]:
                for file in directory.rglob("*"):
                    if file.is_file() and not file.is_symlink() and file.suffix.lower() in (".json",".jsonl",".log",".txt",".csv"):
                        z.write(file, file.relative_to(ROOT))
        print("\n" + json.dumps(summary["counts"], indent=2), flush=True)
        print("REPORT:", suite/"device-report.json", flush=True)
        print("UPLOAD:", archive, flush=True)
        return 0 if summary["status"]=="passed" else 1

    try:
        save()
        run("git-revision", ["git","rev-parse","HEAD"])
        run("git-status", ["git","status","--short"], optional=True)
        run("ace-revision", ["git","-C",ace,"rev-parse","HEAD"], optional=True)
        run("system", ["uname","-a"], optional=True)
        run("memory", ["free","-h"], optional=True)
        run("disk", ["df","-h",ROOT,ace], optional=True)
        run("gpu-before", ["nvidia-smi"], optional=True)
        run("qt-version", ["qtpaths6","--qt-version"], optional=True)
        run("session", [sys.executable,"-c",
            "import os; print({k:os.getenv(k) for k in ('XDG_SESSION_TYPE','QT_QPA_PLATFORM','XDG_CURRENT_DESKTOP')})"])
        configured = run("configure", ["cmake","-S",ROOT,"-B",build,"-DCMAKE_BUILD_TYPE=Release","-DBUILD_TESTING=ON"])
        built = configured and run("build", ["cmake","--build",build,"--config","Release","--parallel",args.parallel])
        if built:
            run("ctest", ["ctest","--test-dir",build,"-C","Release","--output-on-failure"])
            run("install", ["cmake","--install",build,"--config","Release","--prefix",suite/"stage"])
            executable = build / "resonance-studio"
            if os.environ.get("WAYLAND_DISPLAY"):
                summary["desktop_popup_coverage"] = "offscreen_automated; real Wayland pointer input requires manual verification"
                run("wayland-smoke", [executable,"--smoke-test"], env=dict(os.environ,QT_QPA_PLATFORM="wayland"))
            elif os.environ.get("DISPLAY"):
                run("xcb-smoke", [executable,"--smoke-test"], env=dict(os.environ,QT_QPA_PLATFORM="xcb"))
            else:
                skip("desktop-smoke","No graphical Linux session detected")
        else:
            skip("ctest-install-desktop","Native build unavailable")
        # Do not modify the inference environment just to install pytest.
        candidates = ([str(args.test_python.expanduser().resolve())] if args.test_python else
                      [sys.executable, shutil.which("python3")])
        test_python = next((p for p in dict.fromkeys(candidates) if p and
            subprocess.run([p,"-c","import pytest"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0),None)
        if test_python:
            run("python-tests",[test_python,"-m","pytest","-q","-rs","tests"])
        else:
            skip("python-tests","pytest unavailable in existing ACE/system Python")
        if args.native_only:
            return finalize()
        cuda = run("ace-runtime",[sys.executable,"-c",
            "import torch, soundfile, safetensors, numpy; print(torch.__version__, torch.version.cuda); "
            "assert torch.cuda.is_available(), 'CUDA unavailable'; print(torch.cuda.get_device_name(0))"])
        checkpoint = ace/"checkpoints"
        turbo = "acestep-v15-turbo"
        lm = "acestep-5Hz-lm-1.7B"
        models = sorted(p.name for p in checkpoint.glob("acestep-v15*") if p.is_dir())
        lms = sorted(p.name for p in checkpoint.glob("acestep-5Hz-lm-*") if p.is_dir())
        summary.update(installed_dit=models,installed_lm=lms)
        save()
        if not cuda or not (ace/"acestep").is_dir():
            skip("gpu-matrix","ACE source or CUDA runtime unavailable")
        else:
            if turbo in models:
                gpu("turbo-native-profiles",turbo,"--profiles","auto","safe","gpu","stream","gpu_stage","adaptive","--duration","15")
            else:
                skip("turbo-native-profiles","Turbo checkpoint missing")
            for model in models:
                if model != turbo:
                    gpu("dit-"+model,model,"--profiles","adaptive","--duration","15")
            if turbo in models:
                for model in lms:
                    gpu("lm-"+model,turbo,"--profiles","adaptive","--lm",model,"--duration","15")
            if turbo in models and lm in lms:
                common = ["--profiles","adaptive","--lm",lm,"--checkpoint-backing",
                          "--placement","stream","--lifecycle","unloading_lazy"]
                gpu("codec-native",turbo,*common,"--audio-codec","native","--lm-loader","bf16_host","--duration","15")
                gpu("codec-parity",turbo,*common,"--audio-codec","verify","--lm-loader","bf16_host","--duration","15")
                gpu("split-bf16-host",turbo,*common,"--audio-codec","split","--lm-loader","bf16_host","--duration","15","--repeat","2")
                direct = [*common,"--audio-codec","split","--lm-loader","direct_gpu"]
                gpu("split-direct-gpu",turbo,*direct,"--duration","15","--repeat","2")
                cached = [*direct,"--layer-cache-mib","1024"]
                gpu("cache-1024",turbo,*cached,"--duration","15","--repeat","2")
                gpu("cache-cpu4",turbo,*cached,"--duration","15","--cpu-threads","4","--repeat","2")
                for duration in (60,180):
                    gpu(f"cache-duration-{duration}",turbo,*cached,"--duration",str(duration))
            else:
                skip("optimized-matrix","Turbo or 1.7B LM checkpoint missing")
        run("gpu-after",["nvidia-smi"],optional=True)
        run("memory-after",["free","-h"],optional=True)
    except KeyboardInterrupt:
        record("suite-interrupted","failed",reason="Interrupted by user")
    except Exception as exc:
        record("suite-error","failed",reason=repr(exc))
    return finalize()


if __name__ == "__main__":
    raise SystemExit(main())
