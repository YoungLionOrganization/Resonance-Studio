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


def test_malformed_proc_field_does_not_hide_other_metrics(tmp_path):
    path=tmp_path/'meminfo'
    path.write_text('MemTotal: invalid kB\nMemAvailable: 2048 kB\nSwapFree: 512 kB\n')
    assert probe.memory_bytes(path)=={'MemAvailable':2048*1024,'SwapFree':512*1024}


def test_portable_io_does_not_claim_physical_disk_bytes(monkeypatch):
    import sys
    from types import SimpleNamespace
    fake=SimpleNamespace(Process=lambda:SimpleNamespace(
        io_counters=lambda:SimpleNamespace(read_bytes=100,write_bytes=20,read_count=3,write_count=1)))
    monkeypatch.setitem(sys.modules,'psutil',fake)
    monkeypatch.setattr(probe.sys,'platform','win32')
    result=probe.process_resource_counters()
    assert result['process_io_accounted_read_bytes']==100
    assert result['process_io_accounted_write_bytes']==20
    assert 'process_io_read_bytes' not in result
    assert result['process_cpu_seconds']>=0


def test_rss_attribution_uses_proc_status_without_expensive_probe(tmp_path, monkeypatch):
    status=tmp_path/'status'
    status.write_text('VmRSS: 900 kB\nVmSwap: 12 kB\nRssAnon: 600 kB\nRssFile: 250 kB\nRssShmem: 50 kB\n')
    original=probe.proc_bytes
    monkeypatch.setattr(probe,'proc_bytes',lambda path,keys:
        original(status,keys) if path=='/proc/self/status' else {})
    monkeypatch.setattr(probe,'memory_bytes',lambda:{})
    assert probe.process_memory(detailed=False)=={
        'process_rss_bytes':900*1024,'process_swap_bytes':12*1024,
        'process_rss_anon_bytes':600*1024,'process_rss_file_bytes':250*1024,
        'process_rss_shmem_bytes':50*1024}
