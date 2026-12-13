"""Run the P02 comparator only in a released, offline CPU runtime."""

import base64
import json
import os
import platform
import re
import selectors
import signal
import stat
import subprocess
from datetime import UTC, datetime, timedelta
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from time import monotonic_ns
from typing import Literal

from pydantic import Field, model_validator

from ai.engine import AdapterFault
from backend.schemas import Command, Digest, IDField

SOURCE = "107cefdc244c39106fa830359024f6a2f1c78871"
WEIGHT_PINS = {
    "weights/model.ckpt": "429e2c6b22a0923967459de24d67f05962b235f79cde6b032aa7ed2ffcd970ee",
    "weights/config.yaml": "74ca708ce086bf68e97709ea6b3d91f14717921c04691e84043f0eb8fcc68e62",
    "weights/dino-config.json": "b87c0270b97db085fd82cf114a761fd0f62ae7914fbd407c752a2260646b689c",
}
MAX_IMAGE_BYTES = 4 * 1024**2
MAX_MESH_BYTES = 16 * 1024**2
MAX_WORKER_BYTES = 4 * 1024**3
MAX_SECONDS = 300
MAX_THREADS = 4
MAX_AXIS = 1024
RUNTIME_BYTES = 6 * 1024**3
WORKER = Path(__file__).with_name("triposr_worker.py")
BWRAP = Path("/usr/bin/bwrap")


class RuntimePins(Command):
    runtime_sha256: Digest
    host_sha256: Digest
    runner_sha256: Digest
    model_rights_sha256: Digest
    reviewer: str = Field(min_length=1, max_length=120)
    custodian: str = Field(min_length=1, max_length=120)
    issued_at: datetime
    expires_at: datetime

    @model_validator(mode="after")
    def release_interval(self):
        if any(t.utcoffset() is None for t in (self.issued_at, self.expires_at)):
            raise ValueError("comparator release dates require a time zone")
        if not self.issued_at < self.expires_at <= self.issued_at + timedelta(days=7):
            raise ValueError("comparator release date bounds")
        return self

    def current(self) -> None:
        if not self.issued_at <= datetime.now(UTC) < self.expires_at:
            raise ValueError("comparator_inference_release_inactive")


class RuntimeApproval(RuntimePins):
    schema_id: Literal["menuar.p02.triposr-runtime-approval.v1"]
    purpose: Literal["offline_runtime_readback_only"]


class Release(RuntimePins):
    schema_id: Literal["menuar.p02.triposr-release.v1"]
    scope: IDField
    operator: IDField
    session: IDField
    image: IDField
    input_sha256: Digest
    source_rights_sha256: Digest
    retain_until: datetime
    max_output_bytes: int = Field(default=1024**2, gt=0, le=MAX_MESH_BYTES)
    purpose: Literal["private_research_development_comparator"]

    @model_validator(mode="after")
    def dates(self):
        if self.retain_until.utcoffset() is None or not (
            self.expires_at <= self.retain_until <= self.issued_at + timedelta(days=30)
        ):
            raise ValueError("comparator retention date bounds")
        return self


class FilePin(Command):
    path: str = Field(min_length=1, max_length=512)
    bytes: int = Field(ge=0, le=2 * 1024**3)
    sha256: Digest


class RuntimeManifest(Command):
    schema_id: Literal["menuar.p02.triposr-runtime.v1"]
    source_commit: Literal[SOURCE]
    bwrap_sha256: Digest
    python: Literal["env/bin/python"]
    files: list[FilePin] = Field(min_length=1, max_length=30_000)


def _approved_bytes(path: Path, approved: str) -> bytes:
    if not re.fullmatch("[a-f0-9]{64}", approved):
        raise ValueError("comparator_release_digest_required")
    with path.open("rb") as f:
        raw = f.read(8193)
    if len(raw) > 8192 or sha256(raw).hexdigest() != approved:
        raise ValueError("comparator_release_digest_mismatch")
    return raw


def read_release(path: Path, approved: str) -> tuple[Release, bytes]:
    raw = _approved_bytes(path, approved)
    release = Release.model_validate_json(raw)
    release.current()
    return release, raw


def read_runtime_approval(path: Path, approved: str) -> RuntimeApproval:
    approval = RuntimeApproval.model_validate_json(_approved_bytes(path, approved))
    approval.current()
    return approval


def checked_file(path: Path, pin: FilePin) -> None:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size != pin.bytes:
        raise ValueError("comparator_runtime_file_mismatch")
    with path.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != pin.sha256:
            raise ValueError("comparator_runtime_file_mismatch")


def verify_bundle(root: Path, approved: str) -> RuntimeManifest:
    if root.is_symlink() or not root.is_dir():
        raise ValueError("comparator_runtime_root_invalid")
    manifest_path = root / "runtime.json"
    if not stat.S_ISREG(manifest_path.lstat().st_mode):
        raise ValueError("comparator_runtime_manifest_invalid")
    with manifest_path.open("rb") as f:
        raw = f.read(5 * 1024**2 + 1)
    if len(raw) > 5 * 1024**2 or sha256(raw).hexdigest() != approved:
        raise ValueError("comparator_runtime_digest_mismatch")
    manifest = RuntimeManifest.model_validate_json(raw)
    expected = {}
    for pin in manifest.files:
        path = PurePosixPath(pin.path)
        if (
            path.is_absolute()
            or path.as_posix() != pin.path
            or ".." in path.parts
            or not re.fullmatch(r"[A-Za-z0-9._+/-]+", pin.path)
            or pin.path in expected
            or pin.path == "runtime.json"
        ):
            raise ValueError("comparator_runtime_path_invalid")
        expected[pin.path] = pin
    if sum(p.bytes for p in expected.values()) > RUNTIME_BYTES:
        raise ValueError("comparator_runtime_size_limit")
    mandatory = {
        *WEIGHT_PINS,
        manifest.python,
        "environment.lock",
        "source/tsr/system.py",
        "source/tsr/models/tokenizers/image.py",
    }
    if not mandatory <= expected.keys() or any(
        expected[path].sha256 != digest for path, digest in WEIGHT_PINS.items()
    ):
        raise ValueError("comparator_runtime_pins_incomplete")
    directories = [root]
    while directories:
        for child in directories.pop().iterdir():
            mode = child.lstat().st_mode
            if stat.S_ISDIR(mode):
                directories.append(child)
            elif stat.S_ISREG(mode) and child != manifest_path:
                key = child.relative_to(root).as_posix()
                pin = expected.pop(key, None)
                if pin is None:
                    raise ValueError("comparator_runtime_unpinned_file")
                checked_file(child, pin)
            elif not stat.S_ISREG(mode):
                raise ValueError("comparator_runtime_unsafe_file")
    if expected:
        raise ValueError("comparator_runtime_missing_files")
    return manifest


def verify_host(release: RuntimePins, manifest: RuntimeManifest) -> None:
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("comparator_requires_approved_native_linux")
    if "microsoft" in Path("/proc/sys/kernel/osrelease").read_text().lower():
        raise ValueError("comparator_requires_approved_native_linux")
    if os.geteuid() == 0:
        raise ValueError("comparator_requires_unprivileged_operator")
    machine = Path("/etc/machine-id").read_bytes().strip()
    if sha256(machine).hexdigest() != release.host_sha256:
        raise ValueError("comparator_host_mismatch")
    if sha256(BWRAP.read_bytes()).hexdigest() != manifest.bwrap_sha256 or not os.access(
        BWRAP, os.X_OK
    ):
        raise ValueError("comparator_sandbox_identity_mismatch")
    if sha256(WORKER.read_bytes()).hexdigest() != release.runner_sha256:
        raise ValueError("comparator_runner_identity_mismatch")
    group = next(
        (s[3:] for s in Path("/proc/self/cgroup").read_text().splitlines() if s.startswith("0::")),
        "",
    )
    if not group.startswith("/") or group == "/" or ".." in PurePosixPath(group).parts:
        raise ValueError("comparator_cgroup_required")
    pool = Path("/sys/fs/cgroup") / group.lstrip("/")
    maximum = (pool / "memory.max").read_text().strip()
    cpus = (pool / "cpuset.cpus.effective").read_text().strip()
    slots = 0
    for extent in cpus.split(","):
        lower, _, upper = extent.partition("-")
        if not lower.isdecimal() or (upper and not upper.isdecimal()):
            raise ValueError("comparator_cpu_pool_invalid")
        slots += int(upper or lower) - int(lower) + 1
    if (
        not maximum.isdecimal()
        or not 0 < int(maximum) <= MAX_WORKER_BYTES
        or (pool / "memory.swap.max").read_text().strip() != "0"
        or not 1 <= slots <= MAX_THREADS
        or len(os.sched_getaffinity(0)) > MAX_THREADS
    ):
        raise ValueError("comparator_host_limits_unverified")


def _read_result(process, maximum: int) -> bytes:
    deadline = monotonic_ns() + MAX_SECONDS * 10**9
    buffers = {"output": bytearray(), "error": bytearray()}
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ, "output")
        selector.register(process.stderr, selectors.EVENT_READ, "error")
        while selector.get_map():
            remaining = (deadline - monotonic_ns()) / 10**9
            if remaining <= 0:
                raise AdapterFault("comparator_timeout")
            for key, _ in selector.select(remaining):
                data = os.read(key.fd, 65536)
                if not data:
                    selector.unregister(key.fileobj)
                    continue
                buf = buffers[key.data]
                if len(buf) + len(data) > (maximum if key.data == "output" else 128 * 1024):
                    raise AdapterFault("comparator_output_limit")
                buf.extend(data)
    try:
        code = process.wait(timeout=max(0, (deadline - monotonic_ns()) / 10**9))
    except subprocess.TimeoutExpired as error:
        raise AdapterFault("comparator_timeout") from error
    if code:
        raise AdapterFault("comparator_worker_failed")
    return bytes(buffers["output"])


class OfflineRuntime:
    def __init__(self, root: Path, release: RuntimePins):
        self.root = root.absolute()
        self.release = release

    def verify(self) -> None:
        self.release.current()
        if platform.system() != "Linux":
            raise ValueError("comparator_requires_approved_native_linux")
        manifest = verify_bundle(self.root, self.release.runtime_sha256)
        verify_host(self.release, manifest)

    def run(self, image: bytes, grid: tuple[int, int]) -> tuple[bytes, dict]:
        if not isinstance(self.release, Release):
            raise AdapterFault("comparator_execution_release_required")
        with TemporaryDirectory(prefix="menuar-comparator-") as directory:
            original = Path(directory) / "rgb"
            original.write_bytes(image)
            args = [
                str(BWRAP),
                "--unshare-all",
                "--unshare-user",
                "--disable-userns",
                "--die-with-parent",
                "--new-session",
                "--clearenv",
                "--ro-bind",
                "/usr",
                "/usr",
                "--ro-bind-try",
                "/lib",
                "/lib",
                "--ro-bind-try",
                "/lib64",
                "/lib64",
                "--proc",
                "/proc",
                "--dev",
                "/dev",
                "--size",
                str(192 * 1024**2),
                "--tmpfs",
                "/tmp",
                "--dir",
                "/work",
                "--chdir",
                "/work",
                "--setenv",
                "HOME",
                "/tmp",
                "--setenv",
                "HF_HUB_OFFLINE",
                "1",
                "--setenv",
                "TRANSFORMERS_OFFLINE",
                "1",
                "--setenv",
                "OMP_NUM_THREADS",
                "4",
                "--setenv",
                "OPENBLAS_NUM_THREADS",
                "4",
                "--setenv",
                "MKL_NUM_THREADS",
                "4",
                "--ro-bind",
                str(self.root),
                "/bundle",
                "--ro-bind",
                str(WORKER),
                "/work/worker.py",
                "--ro-bind",
                str(original),
                "/work/input",
                "--remount-ro",
                "/",
                "/bundle/env/bin/python",
                "-I",
                "-B",
                "/work/worker.py",
                str(grid[0]),
                str(grid[1]),
            ]
            with subprocess.Popen(
                args,
                env={},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            ) as process:
                try:
                    result = json.loads(
                        _read_result(process, 4 * ((self.release.max_output_bytes + 2) // 3) + 8192)
                    )
                finally:
                    if process.poll() is None:
                        try:
                            os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
            if not isinstance(result, dict) or set(result) != {"mesh_b64", "metrics"}:
                raise AdapterFault("comparator_worker_receipt_invalid")
            return base64.b64decode(result["mesh_b64"], validate=True), result["metrics"]
