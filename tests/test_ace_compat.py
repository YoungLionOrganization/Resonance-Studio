from pathlib import Path
from types import SimpleNamespace
import sys
import pytest
from backends.ace_step.ace_compat import bind_repository, supported_call


def test_checkout_binding_rejects_switch_and_normalizes(tmp_path, monkeypatch):
    first,second=tmp_path/'first',tmp_path/'second'
    for path in (first,second):
        (path/'acestep').mkdir(parents=True)
    monkeypatch.setattr(sys,'path',list(sys.path))
    monkeypatch.delitem(sys.modules,'acestep',raising=False)
    result=bind_repository(first)
    assert Path(result)==first.resolve() and sys.path[0]==result
    assert bind_repository(first,result)==result
    with pytest.raises(RuntimeError,match='restart the worker'):
        bind_repository(second,result)
    assert sys.path[0]==result


def test_foreign_import_is_rejected(tmp_path, monkeypatch):
    (tmp_path/'acestep').mkdir()
    monkeypatch.setitem(sys.modules,'acestep',SimpleNamespace(__file__=str(tmp_path/'other'/'acestep'/'__init__.py')))
    with pytest.raises(RuntimeError,match='another checkout'):
        bind_repository(tmp_path)


def test_required_and_optional_upstream_arguments():
    warnings=[]
    def call(device): return device
    assert supported_call(call,{'device':'cpu','optional':True},warnings.append,('device',))=='cpu'
    assert warnings and 'optional' in warnings[0]
    with pytest.raises(RuntimeError,match='required'):
        supported_call(call,{'device':'cpu','required':True},warnings.append,('required',))
