"""Native process peak resident memory on the supported CI hosts."""

import ctypes
import os
import sys


def peak_rss_bytes() -> int:
    if os.name == "nt":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak_rss", ctypes.c_size_t),
                ("rss", ctypes.c_size_t),
                ("peak_paged", ctypes.c_size_t),
                ("paged", ctypes.c_size_t),
                ("peak_nonpaged", ctypes.c_size_t),
                ("nonpaged", ctypes.c_size_t),
                ("page_file", ctypes.c_size_t),
                ("peak_page_file", ctypes.c_size_t),
            ]

        current_process = ctypes.WinDLL("kernel32", use_last_error=True).GetCurrentProcess
        current_process.argtypes = []
        current_process.restype = wintypes.HANDLE
        memory = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
        memory.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
        memory.restype = wintypes.BOOL
        counters = Counters()
        counters.size = ctypes.sizeof(counters)
        if not memory(current_process(), ctypes.byref(counters), counters.size):
            raise OSError("unable to measure peak working set")
        return counters.peak_rss

    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024
