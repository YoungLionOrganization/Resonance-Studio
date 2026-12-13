"""Compare Qt dispatch with direct JSON Lines using the real adapter and a CPU test double."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

WORKER = Path(__file__).resolve().parents[1] / "backends/ace_step/local_worker.py"
MODEL = "acestep-v15-turbo"


def prepare(repo):
    package = repo / "acestep"
    package.mkdir(parents=True)
    (repo / "checkpoints" / MODEL).mkdir(parents=True)
    (package / "__init__.py").touch()
    (package / "handler.py").write_text("""
class AceStepHandler:
    def initialize_service(self, project_root, config_path, device, **kwargs):
        self.device, self.model = device, config_path
        return "ok", True
""")
    (package / "llm_inference.py").write_text("class LLMHandler: pass\n")
    (package / "inference.py").write_text("""
import json
from pathlib import Path
from types import SimpleNamespace
import wave

class GenerationParams:
    def __init__(self, **kwargs): self.__dict__.update(kwargs)

class GenerationConfig(GenerationParams): pass

def create_sample(**kwargs): raise AssertionError("unexpected draft")
def format_sample(**kwargs): raise AssertionError("unexpected format")

def generate_music(dit_handler, llm_handler, params, config, save_dir, progress=None):
    path = Path(save_dir) / "sample.wav"
    settings = dict(model=dit_handler.model, device=dit_handler.device,
                    params=vars(params), config=vars(config))
    path.with_suffix(".json").write_text(json.dumps(settings))
    with wave.open(str(path), "wb") as out:
        out.setparams((1, 2, 48000, 0, "NONE", ""))
        out.writeframes(bytes(2 * 48000 * int(params.duration)))
    audio = dict(path=str(path), params=vars(params), sample_rate=48000)
    return SimpleNamespace(success=True, audios=[audio])
""")


def inspect_result(result, directory):
    audio, = result
    path = Path(audio["path"]).resolve()
    assert path.is_relative_to(directory.resolve())
    settings = json.loads(path.with_suffix(".json").read_text())
    with wave.open(str(path)) as stream:
        header = stream.getparams()
    assert header[:4] == (1, 2, 48000, 48000 * 15)
    assert audio["sample_rate"] == 48000 and audio["metas"]["seed"] == 42
    assert settings["model"] == MODEL and settings["device"] == "cpu"
    assert settings["params"]["task_type"] == "text2music"
    assert settings["params"]["caption"] == "Şarkı"
    return settings, header, path.stat().st_size, {k: v for k, v in audio.items() if k != "path"}


def compare(root, studio):
    repo = root / "ace"
    prepare(repo)
    engine = dict(repo=repo.as_posix(), config=MODEL, device="cpu", backend="pt",
                  init_llm=False, lm="acestep-5Hz-lm-0.6B", offload=True, offload_dit=True,
                  flash=False, oom_retry=True, audio_codec="native", memory_mode="auto", quantization="auto")
    project = dict(task_type="text2music", caption=" Şarkı ", seed=42, use_random_seed=False,
                   audio_duration=15, thinking=False, audio_format="wav", guidance_scale=7,
                   batch_size=1, inference_steps=8, lyrics="words")
    (root / "comparison.json").write_text(json.dumps(dict(engine=engine, project=project)))
    env = dict(os.environ, RESONANCE_WORKER_DIR=str(WORKER.parent), PYTHONUTF8="1",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONNOUSERSITE="1")
    subprocess.run([studio, "--smoke-test", "--worker-smoke-test", Path(sys.executable).as_posix(),
                    "--compare-worker"], cwd=root, env=env, check=True, timeout=40)
    report = json.loads((root / "studio.json").read_bytes())
    request = report["request"]
    params = dict(project, prompt=project["caption"].strip(), sample_mode=False,
                  guidance_scale=1, use_adg=False, cfg_interval_start=0, cfg_interval_end=1)
    del params["caption"]
    expected = dict(op="generate", id=request["id"], row=0, engine=dict(engine, env=Path(sys.executable).as_posix()),
                    project=project, params=params, output=(root / "studio").as_posix())
    assert request == expected, (request, expected)
    expected["output"] = str(root / "direct")
    wire = json.dumps(expected) + '\n{"op":"shutdown"}\n'
    run = subprocess.run([sys.executable, "-u", WORKER], input=wire.encode(), cwd=repo, env=env,
                         stdout=subprocess.PIPE, check=True, timeout=40)
    events = [json.loads(line) for line in run.stdout.splitlines()]
    result, = [event for event in events if event["event"] == "result"]
    assert result["request_id"] == request["id"]
    assert inspect_result(report["result"], root / "studio") == inspect_result(result["data"], root / "direct")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        compare(Path(directory).resolve(), sys.argv[1])
