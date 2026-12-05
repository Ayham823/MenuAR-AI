"""Discovery, native resource observations and bounded single-view Blender processes."""

import ctypes
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass
from hashlib import file_digest
from pathlib import Path
from time import monotonic, sleep

from training.blender_evidence import RendererProfile
from training.blender_geometry import (
    DISK_RESERVE,
    MEMORY_LIMIT,
    OUTPUT_LIMIT,
    SCRATCH_LIMIT,
    VIEW_TIMEOUT,
)
from training.records import ResearchError, require

WORKER = Path(__file__).with_name("blender_worker_script.py").resolve()
POLL_SECONDS = 0.1


def executable_digest(path: Path) -> str:
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def discover(explicit: Path | None = None) -> Path:
    if explicit is not None:
        options = [explicit]
    else:
        found = shutil.which("blender")
        options = [Path(found)] if found else []
        if os.name == "nt":
            install = (
                Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Blender Foundation"
            )
            options.extend(sorted(install.glob("Blender 4.5*/blender.exe"), reverse=True))
    for path in options:
        if path.is_file() and not path.is_junction():
            resolved = path.resolve(strict=True)
            require(
                resolved.name.casefold() in ("blender", "blender.exe"), "blender_executable_name"
            )
            return resolved
    raise ResearchError("blender_runtime_unavailable")


def qualify(executable: Path) -> RendererProfile:
    require(executable.is_absolute() and executable.is_file(), "blender_runtime_unavailable")
    before = executable_digest(executable)
    result = subprocess.run(
        [str(executable), "--version"],
        capture_output=True,
        timeout=10,
        check=True,
    )
    match = re.search(rb"^Blender (4\.5\.\d+)(?:\s|$)", result.stdout)
    require(match is not None, "blender_runtime_requires_4_5")
    require(executable_digest(executable) == before, "blender_executable_changed")
    return RendererProfile(match.group(1).decode("ascii"), before, executable_digest(WORKER))


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (key, ctypes.c_uint64)
        for key in (
            "total_phys",
            "available_phys",
            "total_page",
            "available_page",
            "total_virtual",
            "available_virtual",
            "extended_virtual",
        )
    ]


def host_memory() -> tuple[int, int]:
    if os.name == "nt":
        data = _MemoryStatus()
        data.length = ctypes.sizeof(data)
        require(
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)),
            "blender_host_memory_unavailable",
        )
        return data.total_phys, data.available_phys
    if sys.platform == "linux":
        report = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        return tuple(int(report[k].split()[0]) * 1024 for k in ("MemTotal", "MemAvailable"))
    raise ResearchError("blender_host_monitor_unavailable")


class _ProcessMemory(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32)] + [
        (key, ctypes.c_size_t)
        for key in (
            "peak_rss",
            "rss",
            "peak_paged",
            "paged",
            "peak_unpaged",
            "unpaged",
            "page",
            "peak_page",
            "private",
        )
    ]


class _FileTime(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_uint32)]

    def seconds(self):
        return ((self.high << 32) | self.low) / 10_000_000


class _Monitor:
    def __init__(self, child):
        self.child = child
        self.handle = None
        if os.name == "nt":
            api = ctypes.windll.kernel32
            api.OpenProcess.restype = ctypes.c_void_p
            self.handle = api.OpenProcess(0x0410, 0, child.pid)
            require(self.handle, "blender_worker_monitor_unavailable")
        else:
            require(sys.platform == "linux", "blender_worker_monitor_unavailable")

    def sample(self):
        if self.handle is not None:
            api = ctypes.windll.kernel32
            memory = _ProcessMemory()
            memory.size = ctypes.sizeof(memory)
            handle = ctypes.c_void_p(self.handle)
            require(
                ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.size),
                "blender_worker_monitor_unavailable",
            )
            created, exited, kernel, user = (_FileTime() for _ in range(4))
            require(
                api.GetProcessTimes(
                    handle,
                    ctypes.byref(created),
                    ctypes.byref(exited),
                    ctypes.byref(kernel),
                    ctypes.byref(user),
                ),
                "blender_worker_monitor_unavailable",
            )
            return max(memory.peak_rss, memory.private), kernel.seconds() + user.seconds()
        proc = Path(f"/proc/{self.child.pid}")
        try:
            status = dict(line.split(":", 1) for line in (proc / "status").read_text().splitlines())
            times = (proc / "stat").read_text().rsplit(")", 1)[1].split()
            rss = int(status.get("VmHWM", status.get("VmRSS", "0")).split()[0]) * 1024
            return rss, (int(times[11]) + int(times[12])) / os.sysconf("SC_CLK_TCK")
        except FileNotFoundError:
            if self.child.poll() is not None:
                return 0, 0.0
            raise

    def close(self):
        if self.handle is not None:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.handle))


@dataclass(frozen=True, slots=True)
class Usage:
    wall_s: float
    sampled_cpu_s: float
    monitored_memory_bytes: int
    peak_scratch_bytes: int
    remaining_bytes: int


def tree_bytes(path: Path) -> int:
    """Count only regular files under the owned run directory, excluding redirected paths."""
    count, size = 0, 0
    for root, dirs, files in os.walk(path, followlinks=False):
        for entry in (*dirs, *files):
            candidate = Path(root) / entry
            try:
                info = candidate.lstat()
            except FileNotFoundError:
                # Worker-owned temporary files may disappear between listing and stat.
                continue
            require(
                not candidate.is_symlink()
                and not candidate.is_junction()
                and (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)),
                "blender_unsafe_scratch_entry",
            )
            count += 1
            require(count <= 2048, "blender_scratch_entry_limit")
            if stat.S_ISREG(info.st_mode):
                size += info.st_size
    return size


def aggregate_bytes(roots: tuple[Path, ...], bucket: str) -> int:
    require(bucket in ("retained", "scratch"), "blender_storage_bucket")
    total = 0
    for root in roots:
        require(
            root.is_dir()
            and not root.is_symlink()
            and not root.is_junction()
            and root.resolve() == root,
            "blender_previous_run_unavailable",
        )
        path = root / bucket
        if path.exists() or path.is_symlink() or path.is_junction():
            require(
                path.is_dir() and not path.is_symlink() and not path.is_junction(),
                "blender_unsafe_scratch_entry",
            )
            total += tree_bytes(path)
    return total


def capacity(root: Path, *, reserve_scratch: bool = False) -> dict:
    total, available = host_memory()
    free = shutil.disk_usage(root).free
    require(available >= MEMORY_LIMIT + 512 * 1024**2, "blender_insufficient_available_memory")
    threshold = DISK_RESERVE + (SCRATCH_LIMIT + OUTPUT_LIMIT if reserve_scratch else 0)
    require(free >= threshold, "blender_insufficient_disk")
    return {
        "logical_cpus": os.cpu_count(),
        "system_ram_bytes": total,
        "available_ram_bytes": available,
        "free_disk_bytes": free,
    }


def run_view(
    executable: Path,
    specification: Path,
    scratch: Path,
    retained: Path,
    scratch_budget: Path,
    *,
    run_roots: tuple[Path, ...] = (),
) -> Usage:
    """Poll output, memory and wall limits. A violation terminates the owned child."""
    retained_bytes = aggregate_bytes(run_roots, "retained") if run_roots else tree_bytes(retained)
    require(retained_bytes < OUTPUT_LIMIT, "blender_retained_limit")
    require(shutil.disk_usage(scratch).free >= DISK_RESERVE, "blender_insufficient_disk")
    output = scratch / "output"
    output.mkdir()
    sandbox = scratch / "settings"
    sandbox.mkdir()
    inherited = {
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "SYSTEMDRIVE",
        "PROGRAMFILES",
        "PROGRAMDATA",
        "COMSPEC",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "LANG",
        "LANGUAGE",
        "LC_ALL",
        "TZ",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in inherited}
    env.update({"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"})
    for key in (
        "TMP",
        "TEMP",
        "TMPDIR",
        "BLENDER_USER_CONFIG",
        "BLENDER_USER_SCRIPTS",
        "BLENDER_USER_DATAFILES",
    ):
        env[key] = str(sandbox)
    command = [
        str(executable),
        "--background",
        "--factory-startup",
        "--disable-autoexec",
        "--threads",
        "1",
        "--python-exit-code",
        "40",
        "--python",
        str(WORKER),
        "--",
        str(specification),
        str(output),
    ]
    started = monotonic()
    maximum_memory, maximum_scratch, cpu = 0, 0, 0.0
    with (scratch / "blender.log").open("xb") as log:
        with subprocess.Popen(
            command,
            cwd=scratch,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        ) as child:
            monitor = None
            try:
                monitor = _Monitor(child)
                while True:
                    exit_code = child.poll()
                    if exit_code is None:
                        try:
                            memory, sampled_cpu = monitor.sample()
                        except (ResearchError, OSError):
                            if child.poll() is None:
                                raise
                        else:
                            maximum_memory = max(memory, maximum_memory)
                            cpu = max(cpu, sampled_cpu)
                    scratch_size = (
                        aggregate_bytes(run_roots, "scratch")
                        if run_roots
                        else tree_bytes(scratch_budget)
                    )
                    maximum_scratch = max(maximum_scratch, scratch_size)
                    free = shutil.disk_usage(scratch).free
                    require(maximum_memory <= MEMORY_LIMIT, "blender_worker_memory_limit")
                    require(maximum_scratch <= SCRATCH_LIMIT, "blender_worker_scratch_limit")
                    require(free >= DISK_RESERVE, "blender_minimum_free_disk")
                    require(monotonic() - started <= VIEW_TIMEOUT, "blender_worker_timeout")
                    if exit_code is not None:
                        require(
                            exit_code == 0 and maximum_memory > 0,
                            "blender_worker_failed_or_unmeasured",
                        )
                        break
                    sleep(POLL_SECONDS)
            except BaseException:
                if child.poll() is None:
                    child.kill()
                    child.wait()
                raise
            finally:
                if monitor is not None:
                    monitor.close()
    return Usage(monotonic() - started, cpu, maximum_memory, maximum_scratch, free)


def audit(explicit: Path | None, directory: Path) -> dict:
    host = capacity(directory, reserve_scratch=True)
    executable = discover(explicit)
    profile = qualify(executable)
    return {"host": host, "renderer": asdict(profile), "executable": str(executable)}
