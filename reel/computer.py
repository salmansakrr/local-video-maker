"""What this computer has: graphics card, memory, free space. Uses nothing outside Python, so the installer can ask before anything is installed."""
from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path


def _run(*args: str) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def ram_gb() -> int:
    if platform.system() == "Windows":
        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]
        s = Status(size=ctypes.sizeof(Status))
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return round(s.total / 2**30)
    if platform.system() == "Darwin":
        return round(int(_run("sysctl", "-n", "hw.memsize") or 0) / 2**30)
    try:
        return round(int(re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text()).group(1)) / 2**20)
    except (OSError, AttributeError):
        return 0


def card() -> dict:
    """The biggest card. kind: nvidia, amd, apple or none. Two cards do not add up, so only one counts."""
    found = []
    for line in _run("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits").splitlines():
        name, _, size = line.rpartition(",")
        if size.strip().isdigit():
            found.append((round(int(size) / 1024), name.strip()))
    if found:
        size, name = max(found)
        return {"kind": "nvidia", "name": name, "gb": size}
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return {"kind": "apple", "name": _run("sysctl", "-n", "machdep.cpu.brand_string").strip() or "Apple chip", "gb": ram_gb()}
    if platform.system() == "Linux":
        sizes = [int(p.read_text()) for p in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total")]
        if sizes:
            return {"kind": "amd", "name": "AMD card", "gb": round(max(sizes) / 2**30)}
    if platform.system() == "Windows":
        names = _run("powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name").splitlines()
        amd = next((n.strip() for n in names if re.search(r"radeon\s+(rx|pro|ai)", n, re.I)), "")
        if amd:
            return {"kind": "amd", "name": amd, "gb": 0}          # Windows does not report the size of these honestly
    return {"kind": "none", "name": "", "gb": 0}


def look(models: Path) -> dict:
    here = models
    while not here.exists() and here != here.parent:
        here = here.parent
    return {"system": {"Darwin": "Mac"}.get(platform.system(), platform.system()), "card": card(), "ram_gb": ram_gb(), "free_gb": round(shutil.disk_usage(here).free / 1e9), "models_dir": str(models)}


def free_memory() -> float:
    """Memory nobody uses right now, in GB."""
    import os
    import sys
    try:
        if sys.platform == "win32":
            import ctypes
            box = (ctypes.c_ulonglong * 8)()
            ctypes.cast(box, ctypes.POINTER(ctypes.c_ulong))[0] = 64
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(box))
            return box[2] / 1e9
        if sys.platform.startswith("linux"):
            for line in open("/proc/meminfo", encoding="ascii"):
                if line.startswith("MemAvailable"):
                    return int(line.split()[1]) / 1e6
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 1e9 / 3
    except (OSError, ValueError, AttributeError):
        return 4.0


def busy() -> float:
    """How much of the processor is in use right now, 0 to 1."""
    if platform.system() != "Windows":
        try:
            return min(1.0, os.getloadavg()[0] / (os.cpu_count() or 1))
        except (OSError, AttributeError):
            return 0.0

    def times() -> list[int]:
        box = [ctypes.c_ulonglong() for _ in range(3)]          # idle, kernel with idle in it, user
        return [b.value for b in box] if ctypes.windll.kernel32.GetSystemTimes(*map(ctypes.byref, box)) else [0, 0, 0]
    a = times()
    time.sleep(.4)
    b = times()
    whole = (b[1] - a[1]) + (b[2] - a[2])
    return max(0.0, 1 - (b[0] - a[0]) / whole) if whole else 0.0
