from backends.ace_step import system_probe as probe
from backends.ace_step.hardware import system_memory
from backends.ace_step.stage_metrics import snapshot


def test_proc_memory_uses_bytes_and_ignores_unknown_units(tmp_path):
    path = tmp_path/'meminfo'
    path.write_text('MemTotal: 16777216 kB\nMemAvailable: 8388608 kB\nSwapFree: 9 MB\n')
    assert probe.memory_bytes(path) == {'MemTotal':16*probe.GIB,'MemAvailable':8*probe.GIB}
    assert system_memory(path)['swap_free'] is None


def test_portable_memory_is_shared_by_admission_and_telemetry(monkeypatch):
    monkeypatch.setattr(probe,'proc_bytes',lambda *args:{})
    monkeypatch.setattr(probe,'portable_memory',lambda:{'MemTotal':16*probe.GIB,'MemAvailable':8*probe.GIB})
    assert system_memory()['ram_free']==8
    sample=snapshot('cpu')
    assert sample['host_available_bytes']==8*probe.GIB
    assert system_memory()['swap_free'] is None


def test_allocator_trim_is_glibc_only(monkeypatch):
    import ctypes
    def unsupported(name):
        raise TypeError('CDLL(None) is unsupported on Windows')
    monkeypatch.setattr(ctypes, 'CDLL', unsupported)
    monkeypatch.setattr(probe.sys, 'platform', 'win32')
    probe.trim_host_allocator()
    monkeypatch.setattr(probe.sys, 'platform', 'linux')
    probe.trim_host_allocator()
