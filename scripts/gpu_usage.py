"""Optional device-wide utilization samples; not per-process GPU accounting."""
import csv
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path
from statistics import mean


def parse_gpu_rows(output):
    result = []
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(row) != 5:
            continue
        try:
            index, uuid, util, used, total = row
            index, util, used, total = int(index), int(util), int(used), int(total)
            if index < 0 or not 0 <= util <= 100 or not 0 <= used <= total or total <= 0:
                continue
            result.append(dict(index=index, uuid=uuid, utilization_percent=util,
                               memory_used_mib=used, memory_total_mib=total))
        except ValueError:
            continue
    return result


def summarize(samples):
    groups = {}
    for sample in samples:
        for gpu in sample["devices"]:
            groups.setdefault(gpu["uuid"], []).append(gpu)
    return [dict(index=rows[0]["index"], uuid=key, samples=len(rows),
                 mean_utilization_percent=round(mean(r["utilization_percent"] for r in rows), 2),
                 max_utilization_percent=max(r["utilization_percent"] for r in rows),
                 peak_memory_used_mib=max(r["memory_used_mib"] for r in rows),
                 memory_total_mib=rows[0]["memory_total_mib"])
            for key, rows in groups.items()]


class GpuUsageSampler:
    def __init__(self, directory, interval=1):
        self.path = Path(directory)/"gpu_usage.json"
        self.interval = interval
        self.samples = []
        self.stop = threading.Event()
        self.executable = shutil.which("nvidia-smi")
        self.error = None
        self.thread = None

    def __enter__(self):
        self.started = time.monotonic()
        def poll():
            while not self.stop.is_set():
                try:
                    proc = subprocess.run([self.executable,
                        "--query-gpu=index,uuid,utilization.gpu,memory.used,memory.total",
                        "--format=csv,noheader,nounits"], capture_output=True,
                        text=True, timeout=3, check=True)
                    devices = parse_gpu_rows(proc.stdout)
                    if devices:
                        self.samples.append(dict(elapsed_seconds=round(time.monotonic()-self.started,3),
                                                 devices=devices))
                except (OSError, subprocess.SubprocessError) as exc:
                    self.error = str(exc)
                    break
                if self.stop.wait(self.interval):
                    break
        if self.executable:
            self.thread = threading.Thread(target=poll, daemon=True)
            self.thread.start()
        else:
            self.error = "nvidia-smi unavailable"
        return self

    def __exit__(self, *exc):
        self.stop.set()
        if self.thread:
            self.thread.join()
        data = dict(scope="device-wide; includes other processes and model loading",
                    interval_seconds=self.interval, available=bool(self.samples),
                    error=self.error, summary=summarize(self.samples), samples=self.samples)
        self.path.write_text(json.dumps(data, indent=2))
        return False


def usage_report(directory):
    path = Path(directory)/"gpu_usage.json"
    if path.is_file():
        return json.loads(path.read_text())
    return {"available": False, "summary": []}
