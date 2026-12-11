from types import SimpleNamespace as N
from pathlib import Path
from backends.ace_step.runtime_setup import probe


def test_probe_reuses_newer_compatible_runtime(tmp_path):
    (tmp_path / "acestep").mkdir()
    def importer(name):
        return N(__version__="2.11.0", cuda=N(is_available=lambda: True),
                 version=N(hip=None), __file__=str(tmp_path / "acestep" / "module.py"))
    result = probe(tmp_path, "cu128", importer)
    assert not result["problems"]
    assert result["cuda"] and result["versions"]["torch"] == "2.11.0"


def test_missing_module_and_cuda_are_reported(tmp_path):
    (tmp_path / "acestep").mkdir()
    def importer(name):
        if name == "safetensors":
            raise ImportError("missing")
        return N(__version__="2.10.0", cuda=N(is_available=lambda: False),
                 version=N(hip=None), __file__=str(tmp_path / "acestep" / "module.py"))
    result = probe(tmp_path, "cu128", importer)
    assert any("safetensors" in p for p in result["problems"])
    assert any("CUDA" in p for p in result["problems"])


def test_missing_source_never_imports(tmp_path):
    def fail(name):
        raise AssertionError("unexpected import")
    assert probe(tmp_path, "existing", fail)["problems"] == ["ACE source not found"]


def test_dependency_plan_preserves_newer_torch_and_other_working_packages():
    from backends.ace_step.runtime_setup import dependency_plan
    report = {"cuda": True, "distributions": {"torch": "2.11.0+cu130",
              "torchaudio": "2.11.0+cu130", "numpy": "2.4.0"}}
    reuse, missing, constraints = dependency_plan(
        report, "torch==2.10.0\ntorchaudio==2.10.0\nnumpy==2.3.5\nsafetensors==0.7.0\n", "cu128")
    assert reuse and missing == ["safetensors==0.7.0"]
    assert constraints == ["torch==2.11.0+cu130", "torchaudio==2.11.0+cu130", "numpy==2.4.0"]


def test_dependency_plan_cpu_torch_is_not_reused_for_cuda():
    from backends.ace_step.runtime_setup import dependency_plan
    reuse, missing, constraints = dependency_plan(
        {"cuda": False, "distributions": {"torch": "2.10.0+cpu", "torchaudio": "2.10.0+cpu"}},
        "torch==2.10.0\ntorchaudio==2.10.0", "cu128")
    assert not reuse and len(missing) == 2 and not constraints


def test_probe_reports_abi_and_accelerators(tmp_path):
    (tmp_path / "acestep").mkdir()
    def importer(name):
        return N(__version__="2.10.0", cuda=N(is_available=lambda: True),
                 version=N(hip="6.3"), backends=N(mps=N(is_available=lambda: False)),
                 xpu=N(is_available=lambda: False),
                 __file__=str(tmp_path / "acestep" / "module.py"))
    result = probe(tmp_path, "existing", importer)
    assert result["abi_compatible"] is True
    assert result["accelerators"] == {"cpu": True, "cuda": False, "rocm": True, "mps": False, "xpu": False}
    assert result["cuda"] is False


def test_probe_treats_broken_optional_torchcodec_as_warning(tmp_path):
    (tmp_path / "acestep").mkdir()
    def importer(name):
        if name == "torchcodec":
            raise RuntimeError("Could not load libtorchcodec")
        return N(__version__="2.10.0", cuda=N(is_available=lambda: True),
                 version=N(hip=None), __file__=str(tmp_path / "acestep" / "module.py"))
    result = probe(tmp_path, "cu128", importer)
    assert not result["problems"]
    assert any("torchcodec" in w for w in result["warnings"])


def test_plan_cli_outputs_dry_run_json(tmp_path):
    import json
    import subprocess
    import sys
    (tmp_path / "acestep").mkdir()
    req = tmp_path / "req.in"
    req.write_text("torch==2.10.0\nsafetensors==0.7.0\n", encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "backends/ace_step/runtime_setup.py"
    run = subprocess.run(
        [sys.executable, "-E", "-s", "-B", str(script),
         "--ace-source", str(tmp_path), "--variant", "cpu", "--plan", "--requirements", str(req)],
        capture_output=True, text=True, check=True, timeout=30
    )
    payload = json.loads(run.stdout)
    assert payload["variant"] == "cpu"
    assert "probe" in payload and isinstance(payload["wanted"], list)
