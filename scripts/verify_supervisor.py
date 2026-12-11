"""Windows-only contract test for suspended process containment and cancellation."""
import argparse
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

CHILD = """
import pathlib, subprocess, sys, time
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
pathlib.Path(sys.argv[1]).write_text(str(p.pid), encoding="ascii")
time.sleep(120)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("supervisor", type=Path)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Windows Job Object test requires Windows")
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    supervisor = args.supervisor.resolve(strict=True)
    # Validate quoting (spaces, quotes, trailing slash) and exit propagation.
    argument = 'a b "c" ' + chr(92)
    result = subprocess.run([str(supervisor), sys.executable, "-c",
        "import sys; assert sys.argv[1]==sys.argv[2]; sys.exit(17)",
        argument, argument], capture_output=True, timeout=20)
    if result.returncode != 17:
        raise RuntimeError(f"Supervisor exit/quoting failed: {result.returncode}: {result.stderr!r}")
    with tempfile.TemporaryDirectory(prefix="rs supervisor ") as directory:
        marker = Path(directory) / "descendant.pid"
        process = subprocess.Popen([str(supervisor), sys.executable, "-c", CHILD, str(marker)],
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        handle = None
        try:
            deadline = time.monotonic() + 20
            while not marker.is_file():
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Contained process did not start")
                time.sleep(0.05)
            pid = int(marker.read_text(encoding="ascii"))
            handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
            if not handle:
                raise ctypes.WinError(ctypes.get_last_error())
            process.kill()
            process.wait(timeout=10)
            if kernel.WaitForSingleObject(handle, 10000) != 0:
                raise RuntimeError("Descendant survived supervisor cancellation")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)
            if handle:
                kernel.CloseHandle(handle)
    print("Windows setup supervisor cancellation passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
