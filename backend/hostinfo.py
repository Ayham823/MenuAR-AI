"""Current host and process readings from the operating system, without extra packages.

Every reader returns ``None`` when the platform cannot supply the value; nothing is estimated.
"""

import ctypes
import os
from pathlib import Path


def _windows_memory() -> tuple[int, int] | None:
    class Status(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_ulong),
            ("load", ctypes.c_ulong),
            ("total", ctypes.c_ulonglong),
            ("available", ctypes.c_ulonglong),
            ("rest", ctypes.c_ulonglong * 5),
        ]

    data = Status()
    data.size = ctypes.sizeof(data)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):
        return None
    return data.total, data.available


def host_memory() -> tuple[int, int] | None:
    """Total and available physical bytes."""
    try:
        if os.name == "nt":
            return _windows_memory()
        fields = {}
        for line in Path("/proc/meminfo").read_text("ascii").splitlines():
            name, _, value = line.partition(":")
            fields[name] = int(value.split()[0]) * 1024
        return fields["MemTotal"], fields["MemAvailable"]
    except (OSError, ValueError, KeyError, IndexError, AttributeError):
        return None


def host_cpu_times() -> tuple[float, float] | None:
    """Cumulative busy and total CPU time; only differences between two calls are meaningful."""
    try:
        if os.name == "nt":
            idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
            if not ctypes.windll.kernel32.GetSystemTimes(
                ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
            ):
                return None
            total = kernel.value + user.value  # kernel time already includes idle time
            return float(total - idle.value), float(total)
        with open("/proc/stat", encoding="ascii") as stream:
            values = [int(value) for value in stream.readline().split()[1:9]]
        return float(sum(values) - values[3] - values[4]), float(sum(values))
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def process_rss() -> int | None:
    """Current resident bytes of this process."""
    try:
        if os.name == "nt":
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [
                    ("size", wintypes.DWORD),
                    ("faults", wintypes.DWORD),
                    ("peak_rss", ctypes.c_size_t),
                    ("rss", ctypes.c_size_t),
                    ("rest", ctypes.c_size_t * 6),
                ]

            current = ctypes.WinDLL("kernel32").GetCurrentProcess
            current.restype = wintypes.HANDLE
            read = ctypes.WinDLL("psapi").GetProcessMemoryInfo
            read.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
            data = Counters()
            data.size = ctypes.sizeof(data)
            return data.rss if read(current(), ctypes.byref(data), data.size) else None
        pages = int(Path("/proc/self/statm").read_text("ascii").split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError, AttributeError):
        return None
