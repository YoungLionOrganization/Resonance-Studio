"""Exercise the real worker protocol without model downloads or a GPU."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from backends.ace_step import local_worker as worker
from backends.ace_step.config import payload

ROOT = Path(__file__).resolve().parents[1]
WORKER = ROOT / "backends/ace_step/local_worker.py"


@pytest.fixture
def fake_engine(tmp_path):
    repo = tmp_path / "ace"
    package = repo / "acestep"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "handler.py").write_text("""
class AceStepHandler:
    def initialize_service(self, project_root, config_path, device, **kwargs):
        print("DIT_LOAD " + config_path)
        self.device = device
        return "ok", True
""")
    (package / "llm_inference.py").write_text("""
class LLMHandler:
    def initialize(self, checkpoint_dir, lm_model_path, backend, **kwargs):
        print("LM_LOAD " + lm_model_path)
        return "ok", True
""")
    (package / "inference.py").write_text("""
from pathlib import Path
from types import SimpleNamespace as N
class GenerationParams:
    def __init__(self, **kwargs): self.__dict__.update(kwargs)
class GenerationConfig(GenerationParams): pass
def create_sample(**kwargs): return N(success=True, caption="draft", lyrics="words")
def format_sample(**kwargs): return N(success=True, caption="formatted", lyrics="words")
def generate_music(dit_handler, llm_handler, params, config, save_dir, progress=None):
    if progress: progress(.5, desc="half")
    path = Path(save_dir) / "test.wav"
    path.write_bytes(b"RIFFfake")
    return N(success=True, audios=[dict(path=str(path), params=dict(seed=params.seed, caption=params.caption), sample_rate=48000)])
""")
    for name in ("acestep-v15-turbo", "acestep-v15-base", "acestep-5Hz-lm-0.6B"):
        (repo / "checkpoints" / name).mkdir(parents=True)
    return dict(repo=str(repo), config="acestep-v15-turbo", lm="acestep-5Hz-lm-0.6B",
                device="cpu", backend="pt", init_llm=True, offload=True,
                offload_dit=True, flash=False, memory_mode="auto",
                quantization="auto", oom_retry=True)


def run_worker(engine, requests, env=None):
    wire = "".join(json.dumps(r, ensure_ascii=False)+"\n" for r in requests).encode("utf-8")
    run = subprocess.run([sys.executable, "-u", str(WORKER)], cwd=engine["repo"], input=wire,
                         capture_output=True, timeout=40, env=env)
    stderr = run.stderr.decode("utf-8", "replace")
    assert run.returncode == 0, f"worker exited {run.returncode}:\n{stderr}"
    return subprocess.CompletedProcess(run.args, 0, run.stdout.decode("utf-8"), stderr)


def test_protocol_is_utf8_independent_of_locale(fake_engine, tmp_path):
    import os
    raw = payload(dict(use_random_seed=False, seed=1), "Şarkı ərzində", "söz", False)
    request = dict(op="generate", id="unicode", engine=fake_engine, params=raw,
                   project={}, output=str(tmp_path / "çıktı"))
    env = dict(os.environ, PYTHONIOENCODING="latin-1", PYTHONUTF8="0")
    run = run_worker(fake_engine, [request, dict(op="shutdown")], env)
    assert "\r" not in run.stdout
    result = next(json.loads(l)["data"] for l in run.stdout.splitlines() if '"result"' in l)
    assert result[0]["metas"]["caption"] == "Şarkı ərzində"


def test_protocol_reuses_models_and_separates_logs(fake_engine, tmp_path):
    raw = payload(dict(use_random_seed=False, seed=42), "music", "words", False)
    base = dict(op="generate", id="first", engine=fake_engine, params=raw,
                project={}, output=str(tmp_path / "out"))
    requests = [base, dict(base, id="second"),
                dict(base, id="third", params=dict(raw, model="acestep-v15-base")),
                dict(base, id="invalid", params=dict(raw, model="missing")),
                dict(op="unload"), dict(op="shutdown")]
    run = run_worker(fake_engine, requests)
    events = [json.loads(line) for line in run.stdout.splitlines()]
    assert events[0]["event"] == "ready"
    assert events[0]["protocol_version"] == 1
    assert [e.get("request_id") for e in events if e["event"] in ("result", "error")] == [
        "first", "second", "third", "invalid", None]
    results = [e["data"] for e in events if e["event"] == "result"]
    assert len(results) == 4
    assert all(Path(r[0]["path"]).read_bytes() == b"RIFFfake" for r in results[:3])
    assert results[0][0]["metas"]["seed"] == 42
    assert len({r[0]["path"] for r in results[:3]}) == 3
    assert any(e["event"] == "progress" and e["value"] == .5 for e in events)
    assert len([e for e in events if e["event"] == "error"]) == 1
    assert run.stderr.count("DIT_LOAD") == 2
    assert "DIT_LOAD" not in run.stdout


def test_parameter_mapping_and_serial_seed():
    raw = payload(dict(use_random_seed=False, seed=42, batch_size=2,
                       timesteps="1,.5,0", key_scale="D Minor"), "music", "", True)
    params, config = worker.split_params(raw, dict(instrumental=True))
    assert params["caption"] == "music"
    assert params["lyrics"] == "[Instrumental]"
    assert params["keyscale"] == "D Minor"
    assert params["timesteps"] == [1, .5, 0]
    assert [x["seeds"] for x in worker.variation_configs(config, True)] == [[42], [43]]


def test_oom_recovery_preserves_requested_parameters(fake_engine, monkeypatch):
    settings = dict(fake_engine, device="cuda", quantization="int8")
    memory = dict(cpu="fake", ram_total=16, ram_free=12, swap_total=8, swap_free=8, cpu_threads=8)
    monkeypatch.setattr(worker, "system_memory", lambda **kwargs: memory)
    monkeypatch.setattr(worker, "ram_available", lambda: 12)
    events = []
    runtime = worker.Runtime(lambda event, **data: events.append((event, data)))
    monkeypatch.setattr(runtime, "hardware", lambda settings: (7., 8.))
    monkeypatch.setattr(runtime, "unload", lambda: None)
    calls = []
    def execute(request, profile, attempt):
        calls.append((dict(request["params"]), dict(profile)))
        if len(calls) == 1:
            raise RuntimeError("CUDA out of memory")
        return ["success"]
    monkeypatch.setattr(runtime, "execute", execute)
    raw = payload(dict(audio_duration=120, use_random_seed=False, seed=17,
                       thinking=False, use_cot_metas=False, use_cot_caption=False,
                       use_cot_language=False), "music", "", False)
    req = dict(op="generate", engine=settings, params=raw)
    assert runtime.handle(req) == ["success"]
    assert len(calls) == 2
    assert calls[0][0] == calls[1][0] == raw
    assert not calls[0][1]["offload_dit"]
    assert calls[1][1]["offload_dit"]
    assert runtime.handle(req) == ["success"]
    assert calls[-1][1]["offload_dit"]


def test_gpu_priority_reuses_compatible_cache_without_cold_admission(fake_engine, monkeypatch):
    settings = dict(fake_engine, device="cuda", memory_mode="gpu_stage",
                    stream_checkpoint_backing=True)
    memory = dict(cpu="fake", ram_total=16, ram_free=5, swap_total=8, swap_free=8)
    monkeypatch.setattr(worker, "system_memory", lambda **kwargs: memory)
    monkeypatch.setattr(worker, "ram_available", lambda: 5)
    events=[]
    runtime=worker.Runtime(lambda event, **data: events.append((event,data)))
    monkeypatch.setattr(runtime,"hardware",lambda settings:(6.72,7.58))
    raw=payload(dict(audio_duration=15,thinking=False,use_cot_metas=False,
                     use_cot_caption=False,use_cot_language=False),"music","",True)
    req=dict(op="generate",engine=settings,params=raw)
    work=worker.workload(settings,raw,False)
    p=worker.adapt_profile(worker.memory_profile(settings,6.72,7.58,duration=15),work,memory,6.72,7.58)
    runtime.key=runtime.model_key(dict(p,init_llm=False),work["model"],True)
    def unexpected_unload():
        pytest.fail("compatible warm cache was evicted despite workspace headroom")
    monkeypatch.setattr(runtime,"unload",unexpected_unload)
    monkeypatch.setattr(runtime,"execute",lambda *args:["success"])
    assert runtime.handle(req)==["success"]
    plan=next(data for event,data in events if event=="memory_plan")
    assert plan["model_cache_hit"]
    assert plan["admission_ram_gib"]==3.125
    assert plan["cold_admission_ram_gib"]>5


def test_adaptive_rechecks_memory_and_changes_automatic_strategy(fake_engine, monkeypatch):
    settings=dict(fake_engine,device="cuda",memory_mode="adaptive",placement_policy="auto")
    memory=dict(cpu="fake",ram_total=64,ram_free=40,swap_total=8,swap_free=8)
    monkeypatch.setattr(worker,"system_memory",lambda **kwargs:memory)
    monkeypatch.setattr(worker,"ram_available",lambda:40)
    runtime=worker.Runtime(lambda *args,**kwargs:None)
    gpu=[(18.,24.)]
    monkeypatch.setattr(runtime,"hardware",lambda settings:gpu[0])
    calls=[]
    monkeypatch.setattr(runtime,"execute",lambda request,profile,attempt:calls.append(profile["desktop_strategy"]) or ["ok"])
    raw=payload(dict(audio_duration=15,thinking=True),"music","",True)
    req=dict(op="generate",engine=settings,params=raw)
    assert runtime.handle(req)==["ok"]
    gpu[0]=(3.5,8.)
    settings["lm"]="acestep-5Hz-lm-1.7B"
    assert runtime.handle(req)==["ok"]
    assert calls==["resident","hybrid"]


def test_adaptive_cpu_auto_device_with_admission(fake_engine, monkeypatch):
    settings=dict(fake_engine,device="auto",memory_mode="adaptive")
    memory=dict(cpu="fake",ram_total=64,ram_free=40,swap_total=8,swap_free=8)
    monkeypatch.setattr(worker,"system_memory",lambda **kwargs:memory)
    monkeypatch.setattr(worker,"ram_available",lambda:40)
    runtime=worker.Runtime(lambda *args,**kwargs:None)
    def no_cuda(settings):
        settings["device"]="cpu"
        return 0,0
    monkeypatch.setattr(runtime,"hardware",no_cuda)
    monkeypatch.setattr(runtime,"execute",lambda req,profile,attempt:[profile["desktop_strategy"]])
    raw=payload(dict(audio_duration=15),"music","",True)
    assert runtime.handle(dict(op="generate",engine=settings,params=raw))==["cpu"]
    settings["allow_cpu_fallback"]=False
    with pytest.raises(RuntimeError,match="CUDA unavailable"):
        runtime.handle(dict(op="generate",engine=settings,params=raw))


def test_diagnose_reports_accelerators_and_rejects_unqualified_devices(fake_engine):
    runtime = worker.Runtime(lambda *args, **kwargs: None)
    diag = runtime.handle(dict(op="diagnose", engine=fake_engine, params={}))
    assert diag["accelerators"]["cpu"] is True
    for bad in ("mps", "xpu", "rocm"):
        bad_engine = dict(fake_engine, device=bad)
        with pytest.raises(RuntimeError, match="not yet qualified"):
            runtime.handle(dict(op="diagnose", engine=bad_engine, params={}))


def test_worker_handles_unicode_and_spaces_in_paths(tmp_path):
    base = tmp_path / "Müzik Şarkı ə"
    repo = base / "ACE Repo"
    pkg = repo / "acestep"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "handler.py").write_text(
        "class AceStepHandler:\n"
        "    def initialize_service(self, project_root, config_path, device, **kwargs):\n"
        "        return 'ok', True\n",
        encoding="utf-8",
    )
    (pkg / "llm_inference.py").write_text(
        "class LLMHandler:\n"
        "    def initialize(self, checkpoint_dir, lm_model_path, backend, **kwargs):\n"
        "        return 'ok', True\n",
        encoding="utf-8",
    )
    (pkg / "inference.py").write_text(
        "from pathlib import Path\n"
        "from types import SimpleNamespace as N\n"
        "class GenerationParams:\n"
        "    def __init__(self, **kwargs): self.__dict__.update(kwargs)\n"
        "class GenerationConfig(GenerationParams): pass\n"
        "def create_sample(**kwargs): return N(success=True)\n"
        "def format_sample(**kwargs): return N(success=True)\n"
        "def generate_music(dit_handler, llm_handler, params, config, save_dir, progress=None):\n"
        "    path = Path(save_dir) / 'şarkı.wav'\n"
        "    path.write_bytes(b'RIFFfake')\n"
        "    return N(success=True, audios=[dict(path=str(path), params=dict(seed=1), sample_rate=48000)])\n",
        encoding="utf-8",
    )
    (repo / "checkpoints" / "acestep-v15-turbo").mkdir(parents=True)
    engine = dict(
        repo=str(repo), config="acestep-v15-turbo", lm="acestep-5Hz-lm-0.6B",
        device="cpu", backend="pt", init_llm=False, offload=False, offload_dit=False,
        flash=False, quantization="off", memory_mode="auto", oom_retry=False,
    )
    raw = payload(dict(use_random_seed=False, seed=1, thinking=False,
                       use_cot_metas=False, use_cot_caption=False, use_cot_language=False),
                  "Şarkı ərzində", "", True)
    req = dict(op="generate", id="yol-1", engine=engine, params=raw, project={}, output=str(base / "Çıktı Qovluğu"))
    run = run_worker(engine, [req, dict(op="shutdown")])
    events = [json.loads(line) for line in run.stdout.splitlines()]
    errors = [e for e in events if e["event"] == "error"]
    assert not errors, errors
    result = next(e["data"] for e in events if e["event"] == "result")
    assert Path(result[0]["path"]).is_file()


def test_worker_rejects_invalid_frames_and_recovers():
    limit = 1024 * 1024
    command = b'{"op":"unload"}'
    exact = command.ljust(limit - 1) + b'\n'
    # A suffix of an oversized frame must never become a separate command.
    frames = (b'\xff\n' + b' ' * (limit + 1) + b'{"op":"shutdown"}\n'
              + exact + command)
    run = subprocess.run([sys.executable, "-u", str(WORKER)], input=frames,
                         capture_output=True, timeout=40)
    assert run.returncode == 0, run.stderr[-1000:]
    events = [json.loads(line) for line in run.stdout.splitlines()]
    assert [event['event'] for event in events if event['event'] != 'status'] == [
        'ready', 'error', 'error', 'result', 'error']
    assert 'UTF-8' in events[1]['message']
    assert 'exceeds' in events[2]['message']
    assert 'newline' in events[-1]['message']


def test_repaint_requires_compatible_ace_boundaries(fake_engine, tmp_path):
    module = Path(fake_engine["repo"]) / "acestep/inference.py"
    module.write_text(module.read_text().replace(
        "class GenerationConfig(GenerationParams): pass",
        """class GenerationConfig(GenerationParams): pass
class GenerationParams:
    def __init__(self, caption, lyrics, src_audio, task_type, instrumental, duration, seed):
        self.caption, self.seed = caption, seed
"""))
    source = tmp_path / "source.wav"
    source.touch()
    raw = payload(dict(task_type="repaint", repainting_start=42, repainting_end=58,
                       chunk_mask_mode="explicit", seed=2, use_random_seed=False),
                  "bridge", "", True, str(source))
    req = dict(op="generate", id="patch", engine=fake_engine, params=raw,
               project=dict(source=str(source), instrumental=True), output=str(tmp_path / "out"))
    events = run_worker(fake_engine, [req, dict(op="shutdown")]).stdout.splitlines()
    replies = [json.loads(line) for line in events]
    assert any(e["event"]=="error" and "repainting_start" in e["message"] for e in replies)
    assert not any(e["event"]=="result" for e in replies)


def test_direct_dit_ignores_unused_lm_selection(fake_engine, tmp_path):
    raw = payload(dict(use_random_seed=False, seed=42, thinking=False,
                       use_cot_metas=False, use_cot_caption=False,
                       use_cot_language=False), "music", "", True)
    base = dict(op="generate", engine=dict(fake_engine, init_llm=False), params=raw,
                project={}, output=str(tmp_path / "out"))
    alternate = dict(base["engine"], lm="acestep-5Hz-lm-1.7B")
    run = run_worker(fake_engine, [
        dict(base, id="first"), dict(base, id="second", engine=alternate),
        dict(base, id="third"), dict(base, id="enabled", engine=fake_engine,
                                     params=dict(raw, thinking=True)),
        dict(op="shutdown")])
    events = [json.loads(line) for line in run.stdout.splitlines()]
    assert [e["request_id"] for e in events if e["event"] == "result"] == [
        "first", "second", "third", "enabled"]
    assert run.stderr.count("LM_LOAD") == 1
    assert run.stderr.count("DIT_LOAD") == 2
    assert [e["hit"] for e in events if e["event"] == "model_cache"] == [
        False, True, True, False]


@pytest.mark.parametrize("change", [
    {"desktop_vram_reserve_gib": 2},
    {"task": "repaint"},
    {"dit_gib": 5},
    {"aux_gib": 2},
])
def test_managed_cache_tracks_component_guard_inputs(fake_engine, change):
    profile = worker.memory_profile(dict(fake_engine, device="cuda"), 6, 8, duration=15)
    work = dict(duration=15, task="text2music", dit_gib=4, aux_gib=1)
    profile.update(init_llm=False, effective_lifecycle="lazy", desktop_vram_reserve_gib=1,
                   component_workload=work)
    updated = dict(profile, **change) if "desktop_vram_reserve_gib" in change else dict(
        profile, component_workload=dict(work, **change))
    def key(settings):
        return worker.Runtime.model_key(settings, "test")
    assert key(profile) != key(updated)
    assert key(dict(profile, effective_lifecycle="offloading")) == key(
        dict(updated, effective_lifecycle="offloading"))


def test_adapter_discovery_and_rejected_routes_preserve_warm_ace(fake_engine, tmp_path):
    raw = payload(dict(use_random_seed=False, seed=42), "music", "words", False)
    job = dict(op="generate", id="first", engine=fake_engine, params=raw,
               project={}, output=str(tmp_path / "out"))
    requests = [job, dict(op="adapters", id="catalog"),
                dict(op="audio_task", id="unknown", params=dict(model="unknown")),
                dict(op="audio_task", id="device", params=dict(model="DeepFilterNet3", device="cuda")),
                dict(job, id="second"), dict(op="shutdown")]
    run = run_worker(fake_engine, requests)
    messages = [json.loads(line) for line in run.stdout.splitlines()]
    terminal = {m['request_id']: m for m in messages if m['event'] in ('error', 'result')}
    assert terminal['catalog']['event'] == 'result'
    catalog = terminal['catalog']['data']
    assert len(catalog) == 9
    assert catalog['ace-step']['devices'] == ['auto', 'cpu', 'cuda']
    assert 'generate' in catalog['ace-step']['operations']
    assert catalog['DeepFilterNet3']['ram_gib'] == 4
    assert catalog['hdemucs_high_trained']['capability'] == 'separate'
    assert all(c['devices'] == ['cpu'] for name, c in catalog.items() if name != 'ace-step')
    assert str(tmp_path) not in json.dumps(catalog)
    assert terminal['unknown']['event'] == terminal['device']['event'] == 'error'
    assert terminal['second']['event'] == 'result'
    assert run.stderr.count('DIT_LOAD') == 1


def test_rejected_audio_paths_do_not_evict_ace(tmp_path):
    runtime = worker.Runtime(lambda *args, **kwargs: None)
    runtime.key = ("warm",)
    request = dict(op="audio_task", id="missing", output=str(tmp_path),
                   params=dict(model="DeepFilterNet3", directory=str(tmp_path),
                               source=str(tmp_path/"missing.wav")))
    with pytest.raises(ValueError, match="source"):
        runtime.handle(request)
    assert runtime.key == ("warm",)
