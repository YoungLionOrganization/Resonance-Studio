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
