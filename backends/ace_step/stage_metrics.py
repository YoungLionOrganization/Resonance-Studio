"""Non-invasive stage memory measurements for real inference.

Sampled peaks are lower bounds, not allocator high-water marks.
No CUDA synchronization, allocator reset, offload changes or tensor copies.
"""
from contextlib import contextmanager
from pathlib import Path
from functools import wraps
import sys
import time
import threading


def snapshot(device):
    sample = {}
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                sample["process_rss_bytes"] = int(line.split()[1])*1024
            elif line.startswith("VmSwap:"):
                sample["process_swap_bytes"] = int(line.split()[1])*1024
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                sample["host_available_bytes"] = int(line.split()[1])*1024
                break
    except (OSError, ValueError, IndexError):
        pass
    torch = sys.modules.get("torch")
    if torch is not None and device.startswith("cuda"):
        try:
            if torch.cuda.is_initialized():
                sample["cuda_allocated_bytes"] = torch.cuda.memory_allocated(device)
                sample["cuda_reserved_bytes"] = torch.cuda.memory_reserved(device)
        except Exception:
            pass
    return sample


class StageTrace:
    def __init__(self, device, emit, *, interval=.25, measure=snapshot):
        self.device, self.emit = device, emit
        self.interval, self.measure = interval, measure
        self.lock = threading.Lock()
        self.active = []
        self.stop = threading.Event()
        self.thread = None

    def _sample(self):
        try:
            point = self.measure(self.device)
        except Exception:
            return {}
        with self.lock:
            for state in self.active:
                state["samples"] += 1
                for name, value in point.items():
                    if name == "host_available_bytes":
                        state["extrema"][name] = min(value, state["extrema"].get(name, value))
                    else:
                        state["extrema"][name] = max(value, state["extrema"].get(name, value))
        return point

    def __enter__(self):
        def poll():
            while not self.stop.wait(self.interval):
                self._sample()
        self.thread = threading.Thread(target=poll, name="resonance-stage-metrics", daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()
        return False

    @contextmanager
    def stage(self, name):
        started = time.monotonic()
        state = dict(name=name, samples=0, extrema={})
        with self.lock:
            self.active.append(state)
        initial = self._sample()
        success = False
        try:
            yield
            success = True
        finally:
            final = self._sample()
            with self.lock:
                self.active.remove(state)
            self.emit("stage_metrics", stage=name, success=success,
                      elapsed_seconds=round(time.monotonic()-started, 6),
                      start=initial, end=final, sampled_extrema=state["extrema"],
                      samples=state["samples"])

    @contextmanager
    def observe_components(self, dit, lm):
        """Use known upstream boundaries if present; do not invent stages."""
        restored = []
        try:
            if dit is not None and callable(getattr(dit, "_load_model_context", None)):
                original = dit._load_model_context
                @wraps(original)
                @contextmanager
                def component(*args, **kwargs):
                    name = args[0] if args else kwargs.get("name", kwargs.get("model_name", "unknown"))
                    with self.stage("component:"+str(name)):
                        with original(*args, **kwargs) as value:
                            yield value
                dit._load_model_context = component
                restored.append((dit, "_load_model_context", original))
            if lm is not None:
                # Optional upstream LM entry point; report only if actually called.
                original_lm = getattr(lm, "generate_with_stop_condition", None)
                if callable(original_lm):
                    @wraps(original_lm)
                    def lm_generate(*args, **kwargs):
                        with self.stage("lm:generate_with_stop_condition"):
                            return original_lm(*args, **kwargs)
                    lm.generate_with_stop_condition = lm_generate
                    restored.append((lm, "generate_with_stop_condition", original_lm))
            yield
        finally:
            for obj, name, fn in reversed(restored):
                setattr(obj, name, fn)
