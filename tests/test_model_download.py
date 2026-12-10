import hashlib
from pathlib import Path
from types import SimpleNamespace as N

import pytest
from backends.ace_step.model_download import download, prepare_source, source


def hub_fixture(model, corrupt=False):
    repo,prefix=source(model)
    data={prefix+"config.json":b"{}",prefix+"model.safetensors":b"weights"}
    siblings=[N(rfilename=name,size=len(raw),lfs=N(sha256=hashlib.sha256(raw).hexdigest()))
              for name,raw in data.items()]
    api=N(model_info=lambda repo,files_metadata:N(sha="a"*40,siblings=siblings))
    def snapshot(**kwargs):
        assert kwargs["repo_id"]==repo and kwargs["revision"]=="a"*40
        assert set(kwargs["allow_patterns"])==set(data)
        for name,raw in data.items():
            path=Path(kwargs["local_dir"])/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(b"wrong!!" if corrupt and name.endswith("safetensors") else raw)
    return api,snapshot


@pytest.mark.parametrize("model",["acestep-v15-turbo","acestep-v15-sft"])
def test_publish_official_snapshot_and_never_overwrite(tmp_path,model):
    api,snapshot=hub_fixture(model)
    target=download(tmp_path,model,api,snapshot)
    assert (target/"model.safetensors").read_bytes()==b"weights"
    assert (target/".resonance-source.json").is_file()
    with pytest.raises(FileExistsError):
        download(tmp_path,model,api,snapshot)


def test_checksum_failure_not_published(tmp_path):
    api,snapshot=hub_fixture("acestep-v15-turbo",corrupt=True)
    with pytest.raises(RuntimeError,match="SHA-256 mismatch"):
        download(tmp_path,"acestep-v15-turbo",api,snapshot)
    assert not (tmp_path/"acestep-v15-turbo").exists()


def test_unknown_model_rejected():
    with pytest.raises(ValueError):
        source("../outside")


def test_prepare_source_preserves_existing_repository(tmp_path):
    seed=tmp_path/"seed"
    (seed/"acestep").mkdir(parents=True)
    (seed/"acestep"/"handler.py").write_text("pass")
    (seed/"checkpoints").mkdir()
    target=tmp_path/"user"/"ace"
    prepare_source(seed,target)
    assert (target/"acestep"/"handler.py").is_file()
    assert not (target/"checkpoints").exists()
    with pytest.raises(FileExistsError):
        prepare_source(seed,target)
