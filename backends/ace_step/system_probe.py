"""OS memory telemetry, independent of the inference backend.

Unknown values remain absent. Swap/commit capacity is never usable RAM.
Linux uses procfs; optional psutil supplies portable measurements elsewhere.
"""
import gc
import os
import platform
import sys
import time
from pathlib import Path

GIB = 1024**3


def proc_bytes(path, keys):
    values = {}
    try:
        for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
            key, _, value = line.partition(':')
            if key in keys:
                fields = value.split()
                if len(fields) == 2 and fields[1] == 'kB':
                    try:
                        amount = int(fields[0])
                    except ValueError:
                        continue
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
    except Exception as exc:
        if not isinstance(exc, getattr(sys.modules.get('psutil'), 'Error', ())):
            raise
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
    if 'MemAvailable' not in values and platform.system() == 'Darwin':
        values.update(darwin_memory())
    return values


def darwin_cpu_name():
    try:
        import ctypes
        lib = ctypes.CDLL('/usr/lib/libSystem.B.dylib')
        buf = ctypes.create_string_buffer(128)
        size = ctypes.c_size_t(ctypes.sizeof(buf))
        if lib.sysctlbyname(b'machdep.cpu.brand_string', buf, ctypes.byref(size), None, 0) == 0:
            name = buf.value.decode('utf-8', 'replace').strip()
            if name:
                return name
    except (OSError, AttributeError, ValueError, TypeError):
        pass
    return None


def darwin_memory():
    values = {}
    try:
        import ctypes
        lib = ctypes.CDLL('/usr/lib/libSystem.B.dylib')
        total = ctypes.c_uint64(0)
        size = ctypes.c_size_t(ctypes.sizeof(total))
        if lib.sysctlbyname(b'hw.memsize', ctypes.byref(total), ctypes.byref(size), None, 0) == 0 and total.value > 0:
            values['MemTotal'] = int(total.value)
        host = lib.mach_host_self()
        try:
            page_size = ctypes.c_size_t(0)
            vm_buf = (ctypes.c_uint32 * 38)()
            count = ctypes.c_uint32(38)
            HOST_VM_INFO64 = 4
            if lib.host_page_size(host, ctypes.byref(page_size)) == 0 and lib.host_statistics64(
                host, HOST_VM_INFO64, ctypes.byref(vm_buf), ctypes.byref(count)
            ) == 0:
                available = (int(vm_buf[0]) + int(vm_buf[2])) * int(page_size.value)
                if 'MemTotal' in values:
                    available = min(available, values['MemTotal'])
                values['MemAvailable'] = available
        finally:
            try:
                task = ctypes.c_uint32.in_dll(lib, 'mach_task_self_').value
                lib.mach_port_deallocate(task, host)
            except (ValueError, AttributeError, OSError):
                pass
    except (OSError, AttributeError, ValueError, TypeError):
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
        if platform.system() == 'Darwin':
            cpu = darwin_cpu_name() or cpu
        else:
            try:
                for line in Path('/proc/cpuinfo').read_text(encoding='utf-8', errors='replace').splitlines():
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


def process_memory(*, detailed=True):
    values = proc_bytes('/proc/self/status', ('VmRSS','VmSwap','RssAnon','RssFile','RssShmem'))
    result = {key:values[source] for key,source in
              (('process_rss_bytes','VmRSS'),('process_swap_bytes','VmSwap'),
               ('process_rss_anon_bytes','RssAnon'),('process_rss_file_bytes','RssFile'),
               ('process_rss_shmem_bytes','RssShmem')) if source in values}
    if 'process_rss_bytes' not in result:
        try:
            import psutil
            process = psutil.Process()
            result['process_rss_bytes'] = process.memory_info().rss
            if detailed:
                try:
                    info = process.memory_full_info()
                    for field in ('swap', 'pss', 'uss'):
                        value = getattr(info, field, None)
                        if value is not None:
                            result['process_'+field+'_bytes'] = value
                except (psutil.Error, OSError):
                    pass
        except (ImportError, OSError, RuntimeError):
            pass
        except Exception as exc:
            # Some psutil platforms report permission failures as psutil.Error.
            if not isinstance(exc, getattr(sys.modules.get('psutil'), 'Error', ())):
                raise
    memory = memory_bytes()
    if 'MemAvailable' in memory:
        result['host_available_bytes'] = memory['MemAvailable']
    if 'SwapFree' in memory:
        result['host_swap_free_bytes'] = memory['SwapFree']
    return result


def integer_counters(path, keys):
    """Read procfs counters without interpreting missing data as zero."""
    result = {}
    try:
        for line in Path(path).read_text(encoding='utf-8', errors='replace').splitlines():
            fields = line.replace(':', ' ', 1).split()
            if len(fields) == 2 and fields[0] in keys:
                try:
                    value = int(fields[1])
                    if value >= 0:
                        result[fields[0]] = value
                except ValueError:
                    continue
    except OSError:
        pass
    return result


def process_resource_counters():
    """Boundary-only CPU time and physical I/O counters (not logical reads)."""
    result = {'process_cpu_seconds': time.process_time()}
    if sys.platform.startswith('linux'):
        io = integer_counters('/proc/self/io', ('read_bytes', 'write_bytes'))
        for key, value in io.items():
            result['process_io_'+key] = value
        vm = integer_counters('/proc/vmstat', ('pswpin', 'pswpout'))
        for key, value in vm.items():
            result['system_'+key+'_pages'] = value
        try:
            import resource
            usage = resource.getrusage(resource.RUSAGE_SELF)
            result.update(process_minor_faults=usage.ru_minflt,
                          process_major_faults=usage.ru_majflt)
        except (ImportError, OSError):
            pass
    else:
        # Windows and other psutil platforms may count cached I/O. Keep
        # those counters separate from Linux physical storage bytes.
        try:
            import psutil
            io = psutil.Process().io_counters()
            for key in ('read_bytes','write_bytes','read_count','write_count'):
                value = getattr(io,key,None)
                if isinstance(value,int) and value >= 0:
                    result['process_io_accounted_'+key] = value
        except (ImportError, AttributeError, OSError, NotImplementedError):
            pass
        except Exception as exc:
            if not isinstance(exc,getattr(sys.modules.get('psutil'),'Error',())):
                raise
    return result


def process_memory_detail():
    """Expensive memory accounting at stage boundaries, not every sample."""
    if sys.platform.startswith('linux'):
        values = proc_bytes('/proc/self/smaps_rollup',
                            ('Pss','Private_Clean','Private_Dirty','SwapPss'))
        result = {}
        if 'Pss' in values:
            result['process_pss_bytes'] = values['Pss']
        if 'Private_Clean' in values and 'Private_Dirty' in values:
            result['process_private_bytes'] = values['Private_Clean']+values['Private_Dirty']
        if 'SwapPss' in values:
            result['process_swap_pss_bytes'] = values['SwapPss']
        return result
    return {key:value for key,value in process_memory(detailed=True).items()
            if key in ('process_pss_bytes','process_uss_bytes','process_swap_bytes')}


def trim_host_allocator(*, collect=True):
    """Return freed heap pages to the OS where the C library supports it.

    malloc_trim is a glibc extension; other platforms only run the collector.
    """
    if collect:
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


def detect_accelerators():
    """Report actually available PyTorch accelerator backends without raising."""
    caps = {
        'cpu': True,
        'cuda': False,
        'rocm': False,
        'mps': False,
        'xpu': False,
        'torch_version': None,
        'cuda_version': None,
        'hip_version': None,
    }
    try:
        import torch
    except Exception:
        return caps
    caps['torch_version'] = getattr(torch, '__version__', None)
    version = getattr(torch, 'version', None)
    cuda_ver = getattr(version, 'cuda', None)
    hip_ver = getattr(version, 'hip', None)
    caps['cuda_version'] = cuda_ver
    caps['hip_version'] = hip_ver
    try:
        cuda_avail = bool(torch.cuda.is_available())
    except Exception:
        cuda_avail = False
    caps['rocm'] = cuda_avail and bool(hip_ver)
    caps['cuda'] = cuda_avail and not bool(hip_ver)
    try:
        mps_backend = getattr(getattr(torch, 'backends', None), 'mps', None)
        caps['mps'] = bool(mps_backend is not None and mps_backend.is_available())
    except Exception:
        pass
    try:
        xpu = getattr(torch, 'xpu', None)
        caps['xpu'] = bool(xpu is not None and xpu.is_available())
    except Exception:
        pass
    return caps
