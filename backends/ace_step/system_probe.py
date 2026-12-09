"""OS memory telemetry, independent of the inference backend.

Unknown values remain absent. Swap/commit capacity is never usable RAM.
Linux uses procfs; optional psutil supplies portable measurements elsewhere.
"""
import gc
import os
import platform
import sys
from pathlib import Path

GIB = 1024**3


def proc_bytes(path, keys):
    values = {}
    try:
        for line in Path(path).read_text().splitlines():
            key, _, value = line.partition(':')
            if key in keys:
                fields = value.split()
                if len(fields) == 2 and fields[1] == 'kB':
                    amount = int(fields[0])
                    if amount >= 0:
                        values[key] = amount * 1024
    except (OSError, ValueError, IndexError):
        pass
    return values


def portable_memory():
    values = {}
    try:
        import psutil
        vm = psutil.virtual_memory()
        values.update(MemTotal=vm.total, MemAvailable=vm.available)
        swap = psutil.swap_memory()
        values.update(SwapTotal=swap.total, SwapFree=swap.free)
    except (ImportError, OSError, RuntimeError):
        pass
    if 'MemAvailable' not in values and platform.system() == 'Windows':
        # GlobalMemoryStatusEx is available without optional packages.
        # Its pagefile fields describe commit limits, not actual free swap.
        import ctypes
        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32)] + [
                (name, ctypes.c_uint64) for name in
                ('total_phys','avail_phys','total_page','avail_page',
                 'total_virtual','avail_virtual','avail_extended')]
        state = MemoryStatus()
        state.length = ctypes.sizeof(state)
        try:
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
                values.update(MemTotal=state.total_phys, MemAvailable=state.avail_phys)
        except (AttributeError, OSError):
            pass
    return values


def memory_bytes(path='/proc/meminfo'):
    values = proc_bytes(path, ('MemTotal','MemAvailable','SwapTotal','SwapFree'))
    if path == '/proc/meminfo' and 'MemAvailable' not in values:
        values.update(portable_memory())
    return values


def system_memory(path='/proc/meminfo', *, include_cpu=True):
    values = memory_bytes(path)
    cpu = platform.processor() or platform.machine()
    if include_cpu:
        try:
            for line in Path('/proc/cpuinfo').read_text().splitlines():
                if line.startswith('model name'):
                    cpu = line.split(':', 1)[1].strip()
                    break
        except OSError:
            pass
    def gib(key):
        return round(values[key]/GIB, 3) if key in values else None
    return dict(cpu=cpu, ram_total=gib('MemTotal'), ram_free=gib('MemAvailable'),
                swap_total=gib('SwapTotal'), swap_free=gib('SwapFree'),
                cpu_threads=os.cpu_count(), platform=platform.system())


def process_memory():
    values = proc_bytes('/proc/self/status', ('VmRSS','VmSwap'))
    result = {key:values[source] for key,source in
              (('process_rss_bytes','VmRSS'),('process_swap_bytes','VmSwap')) if source in values}
    if 'process_rss_bytes' not in result:
        try:
            import psutil
            process = psutil.Process()
            result['process_rss_bytes'] = process.memory_info().rss
            try:
                swap = getattr(process.memory_full_info(), 'swap', None)
                if swap is not None:
                    result['process_swap_bytes'] = swap
            except (psutil.Error, OSError):
                pass
        except (ImportError, OSError, RuntimeError):
            pass
        except Exception as exc:
            # Some psutil platforms report permission failures as psutil.Error.
            if not isinstance(exc, psutil.Error):
                raise
    available = memory_bytes().get('MemAvailable')
    if available is not None:
        result['host_available_bytes'] = available
    return result


def trim_host_allocator():
    """Return freed heap pages to the OS where the C library supports it.

    malloc_trim is a glibc extension; other platforms only run the collector.
    """
    gc.collect()
    if not sys.platform.startswith('linux'):
        return
    try:
        import ctypes
        trim = getattr(ctypes.CDLL(None), 'malloc_trim', None)
        if trim is not None:
            trim(0)
    except (OSError, AttributeError, TypeError):
        pass
