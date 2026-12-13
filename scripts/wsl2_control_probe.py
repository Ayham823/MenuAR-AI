"""Control-only probe for a separately approved existing Ubuntu WSL2 guest."""

import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from time import monotonic
from uuid import uuid4

NAMESPACE = r"""
import errno, os, socket
from pathlib import Path
assert os.geteuid() != 0
assert not Path('/init').exists()
assert not Path('/dev/vsock').exists()
assert not Path('/mnt/c').exists() and not Path('/mnt/wsl').exists()
assert not any(key in os.environ for key in ('WSL_INTEROP', 'WSL_DISTRO_NAME'))
assert all(' - 9p ' not in line and ' - drvfs ' not in line
           for line in Path('/proc/self/mountinfo').read_text().splitlines())
status = dict(line.split(':', 1) for line in Path('/proc/self/status').read_text().splitlines())
assert int(status['CapEff'].strip(), 16) == 0 and status['NoNewPrivs'].strip() == '1'
assert {name for _, name in socket.if_nameindex()} == {'lo'}
with socket.socket() as client:
    assert client.connect_ex(('192.0.2.1', 9)) in (errno.ENETUNREACH, errno.EHOSTUNREACH)
try:
    # AF_VSOCK is Linux family 40. A network namespace alone is insufficient
    # evidence that the guest cannot create sockets to the Windows host.
    bridge = socket.socket(getattr(socket, 'AF_VSOCK', 40), socket.SOCK_STREAM)
except OSError as error:
    assert error.errno in (errno.EAFNOSUPPORT, errno.EPROTONOSUPPORT, errno.EACCES, errno.EPERM)
else:
    bridge.close()
    raise AssertionError('WSL2 guest-to-host socket creation is still available')
assert os.statvfs('/').f_flag & os.ST_RDONLY
tmp = os.statvfs('/tmp')
assert tmp.f_blocks * tmp.f_frsize == 1024**2
print('namespace-isolation-verified', flush=True)
"""

CGROUP = r"""
import json, os, pathlib, subprocess, sys
line = next(x for x in pathlib.Path('/proc/self/cgroup').read_text().splitlines()
            if x.startswith('0::/'))
group = pathlib.Path('/sys/fs/cgroup') / line[4:]
memory = (group / 'memory.max').read_text().strip()
swap = (group / 'memory.swap.max').read_text().strip()
effective = (group / 'cpuset.cpus.effective').read_text().strip()
cpus = sorted(os.sched_getaffinity(0))
assert memory == '4294967296' and swap == '0'
assert effective == '0-3' and cpus == [0, 1, 2, 3]
runtime = subprocess.check_output(
    ['/usr/bin/systemctl', '--user', 'show', sys.argv[1], '--property', 'RuntimeMaxUSec', '--value'],
    text=True, timeout=5).strip()
assert runtime == '5min'
sandbox = ['/usr/bin/bwrap', '--unshare-all', '--unshare-user', '--disable-userns',
           '--die-with-parent', '--new-session', '--clearenv',
           '--ro-bind', '/usr', '/usr', '--ro-bind-try', '/lib', '/lib',
           '--ro-bind-try', '/lib64', '/lib64', '--proc', '/proc', '--dev', '/dev',
           '--size', '1048576', '--tmpfs', '/tmp', '--remount-ro', '/',
           '/usr/bin/python3', '-I', '-c', sys.argv[2]]
result = subprocess.check_output(sandbox, text=True, timeout=10).strip()
assert result == 'namespace-isolation-verified'
print(json.dumps({'memory_max_bytes': int(memory), 'swap_max_bytes': int(swap),
                  'effective_cpus': cpus, 'worker_deadline_seconds': 300,
                  'namespace': result}), flush=True)
"""


def transient(seconds, args):
    unit = f"menuar-wsl2-probe-{uuid4().hex}.service"
    return subprocess.run(
        [
            "/usr/bin/systemd-run",
            "--user",
            "--quiet",
            "--pipe",
            "--wait",
            "--collect",
            f"--unit={unit}",
            "-p",
            "MemoryMax=4294967296",
            "-p",
            "MemorySwapMax=0",
            "-p",
            "AllowedCPUs=0-3",
            "-p",
            f"RuntimeMaxSec={seconds}s",
            "-p",
            "KillMode=control-group",
            "-p",
            "KillSignal=SIGKILL",
            "/usr/bin/python3",
            "-I",
            "-c",
            *args(unit),
        ],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )


def main():
    if sys.argv[1:] != ["--approved-control-only"]:
        raise SystemExit("Express control-only approval is required.")
    if (
        platform.system() != "Linux"
        or "microsoft" not in Path("/proc/sys/kernel/osrelease").read_text().lower()
        or os.geteuid() == 0
        or not __debug__
    ):
        raise SystemExit("Run from the approved unprivileged WSL2 guest with assertions enabled.")
    resource = transient(300, lambda unit: [CGROUP, unit, NAMESPACE])
    if resource.returncode:
        raise SystemExit(resource.stderr.strip() or "WSL2 cgroup or namespace probe failed.")
    started = monotonic()
    deadline = transient(
        1, lambda _: ["import time; print('watchdog-armed', flush=True); time.sleep(15)"]
    )
    elapsed = monotonic() - started
    if (
        deadline.returncode == 0
        or "watchdog-armed" not in deadline.stdout
        or not 0.7 <= elapsed < 6
    ):
        raise SystemExit("Transient control group did not enforce the short watchdog check.")
    print(
        json.dumps(
            json.loads(resource.stdout)
            | {
                "short_watchdog_elapsed_seconds": elapsed,
                "classification": "authored_control_probe_only",
            }
        )
    )


if __name__ == "__main__":
    main()
