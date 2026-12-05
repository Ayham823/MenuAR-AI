"""Bounded conversion with separately approved, hash-pinned FFmpeg and FFprobe binaries."""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from threading import Event, Thread
from time import monotonic

from backend.blender_runtime import _Monitor, host_memory
from backend.dataset_cli import _verify_runtime, runtime_pins
from backend.dataset_pipeline import _read_file
from backend.external_acquire import _regular, regular_directory
from training.external_dataset import NATIVE_ITEM_BYTES, digest
from training.external_native import CONVERSION, MAX_FRAMES, Conversion, FramePin
from training.records import MAX_RECORD_BYTES, canonical, decode, require

TOOL_APPROVAL = "stage14.external-decoder-tool"
MAX_PIXELS = 1920 * 1080
MAX_RSS = 512 * 1024**2
MAX_ALLOC = 128 * 1024**2
MAX_STDERR = 128 * 1024
LOG_PTS = re.compile(rb"\bn:\s*\d+ pts:\s*(-?\d+) pts_time:")
LOG_BASE = re.compile(rb"config in time_base: (\d+)/(\d+)")
COLOR = ("bt601-full", "bt601-limited", "bt709-full", "bt709-limited")
# libavfilter transformations of raw stored pixels, in EXIF orientation order.
ORIENT = (
    "",
    "hflip",
    "hflip,vflip",
    "vflip",
    "transpose=clock,hflip",
    "transpose=clock",
    "transpose=cclock,hflip",
    "transpose=cclock",
)


@dataclass(frozen=True, slots=True)
class ToolPolicy:
    release: str
    archive_sha256: str
    ffmpeg_sha256: str
    ffprobe_sha256: str
    purpose: str
    rights_receipt_sha256: str | None
    input_sha256: tuple[str, ...]

    def __post_init__(self):
        for value in (
            self.archive_sha256,
            self.ffmpeg_sha256,
            self.ffprobe_sha256,
            *self.input_sha256,
        ):
            digest(value)
        require(
            re.fullmatch(r"[A-Za-z0-9.+_-]{1,96}", self.release) is not None
            and self.purpose in ("authored_fixture_decode", "source_authorized_decode")
            and (self.rights_receipt_sha256 is not None)
            == (self.purpose == "source_authorized_decode")
            and 1 <= len(self.input_sha256) <= 32
            and self.input_sha256 == tuple(sorted(set(self.input_sha256))),
            "external_decoder_policy",
        )
        if self.rights_receipt_sha256:
            digest(self.rights_receipt_sha256)


def _digest_file(path: Path) -> str:
    regular_directory(path.parent)
    size = _regular(path, maximum=256 * 1024**2)
    require(size > 0, "external_decoder_file")
    digest = sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _run(args, cwd, until, max_out, *, readings=None) -> tuple[bytes, bytes]:
    """Bound both output streams, elapsed time and sampled direct-child memory."""
    require(monotonic() < until, "external_decoder_timeout")
    peak, cpu = 0, 0.0
    child = subprocess.Popen(
        args,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env={key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ},
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    overflow = Event()
    failed = Event()
    monitor = None
    buffers = (bytearray(), bytearray())

    def read(pipe, out, limit):
        try:
            while block := pipe.read1(65536):
                if len(out) + len(block) > limit:
                    overflow.set()
                    return
                out.extend(block)
        except OSError:
            failed.set()

    workers = tuple(
        Thread(target=read, args=(pipe, out, limit), daemon=True)
        for pipe, out, limit in zip(
            (child.stdout, child.stderr), buffers, (max_out, MAX_STDERR), strict=True
        )
    )
    try:
        if child.poll() is None:
            try:
                monitor = _Monitor(child)
            except (OSError, ValueError):
                require(child.poll() is not None, "external_decoder_monitor")
        for thread in workers:
            thread.start()
        while child.poll() is None:
            require(not overflow.is_set(), "external_decoder_output_limit")
            require(not failed.is_set(), "external_decoder_pipe")
            require(monotonic() < until, "external_decoder_timeout")
            if monitor is not None:
                used, seconds = monitor.sample()
                peak, cpu = max(peak, used), max(cpu, seconds)
                require(peak <= MAX_RSS, "external_decoder_memory")
            overflow.wait(0.02)
        for thread in workers:
            thread.join(timeout=max(0, until - monotonic()))
        require(not any(thread.is_alive() for thread in workers), "external_decoder_timeout")
        require(not overflow.is_set(), "external_decoder_output_limit")
        require(not failed.is_set() and child.returncode == 0, "external_decoder_failed")
        if readings is not None:
            readings.append((peak, cpu))
        return bytes(buffers[0]), bytes(buffers[1])
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)
        if monitor is not None:
            monitor.close()
        for pipe in (child.stdout, child.stderr):
            pipe.close()


def _exif(block: bytes) -> int:
    tiff = block[6:]
    require(len(tiff) >= 8 and tiff[:2] in (b"II", b"MM"), "external_jpeg_exif")
    order = "little" if tiff[:2] == b"II" else "big"

    def integer(pos, size):
        require(0 <= pos <= len(tiff) - size, "external_jpeg_exif")
        return int.from_bytes(tiff[pos : pos + size], order)

    require(integer(2, 2) == 42, "external_jpeg_exif")
    offset = integer(4, 4)
    require(offset >= 8, "external_jpeg_exif")
    count = integer(offset, 2)
    require(count <= 256 and offset + 2 + count * 12 + 4 <= len(tiff), "external_jpeg_exif")
    tags = [
        offset + 2 + entry * 12
        for entry in range(count)
        if integer(offset + 2 + entry * 12, 2) == 274
    ]
    require(len(tags) <= 1, "external_jpeg_orientation")
    if not tags:
        return 1
    tag = tags[0]
    value = integer(tag + 8, 2)
    require(
        integer(tag + 2, 2) == 3 and integer(tag + 4, 4) == 1 and 1 <= value <= 8,
        "external_jpeg_orientation",
    )
    return value


def _jpeg_orientation(raw: bytes) -> int:
    require(raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"), "external_jpeg_framing")
    pos, orientation = 2, None
    for _ in range(128):
        require(len(raw) - pos >= 4 and raw[pos] == 255, "external_jpeg_segment")
        marker = raw[pos + 1]
        size = int.from_bytes(raw[pos + 2 : pos + 4], "big")
        end = pos + 2 + size
        require(
            marker not in (0, 255, 216, 217) and size >= 2 and end <= len(raw),
            "external_jpeg_segment",
        )
        if marker == 218:
            return orientation if orientation is not None else 1
        body = raw[pos + 4 : end]
        if marker == 225 and body.startswith(b"Exif\x00\x00"):
            require(orientation is None, "external_jpeg_duplicate_exif")
            orientation = _exif(body)
        require(
            marker != 226 or not body.startswith(b"ICC_PROFILE\x00"), "external_jpeg_icc_review"
        )
        pos = end
    require(False, "external_jpeg_segment_limit")


def _video_orientation(stream) -> int:
    displays = [
        s for s in stream.get("side_data_list", []) if s.get("side_data_type") == "Display Matrix"
    ]
    require(len(displays) <= 1, "external_video_display_matrix")
    if not displays:
        return 1
    item = displays[0]
    matrix = [
        tuple(map(int, row.split(":")[1].split()))
        for row in item["displaymatrix"].splitlines()
        if row.strip()
    ]
    vectors = {
        0: ((65536, 0, 0), (0, 65536, 0), (0, 0, 1073741824)),
        90: ((0, -65536, 0), (65536, 0, 0), (0, 0, 1073741824)),
        180: ((-65536, 0, 0), (0, -65536, 0), (0, 0, 1073741824)),
        270: ((0, 65536, 0), (-65536, 0, 0), (0, 0, 1073741824)),
    }
    rotation = item.get("rotation")
    require(
        type(rotation) is int and tuple(matrix) == vectors.get(rotation % 360),
        "external_video_display_matrix",
    )
    return {0: 1, 90: 8, 180: 3, 270: 6}[rotation % 360]


def _inspect_stream(data, kind, declared_color):
    require(type(data) is dict and type(data.get("streams")) is list, "external_decoder_probe")
    streams = [s for s in data["streams"] if s.get("codec_type") == "video"]
    require(len(streams) == 1, "external_decoder_single_video")
    stream = streams[0]
    require(
        stream.get("codec_name") == ("mjpeg" if kind == "jpeg" else "h264")
        and stream.get("disposition", {}).get("attached_pic", 0) == 0,
        "external_decoder_codec",
    )
    w, h = stream.get("width"), stream.get("height")
    require(
        type(w) is int
        and type(h) is int
        and 9 <= w <= 1920
        and 8 <= h <= 1920
        and w * h <= MAX_PIXELS,
        "external_decoder_pixel_limit",
    )
    require(
        stream.get("pix_fmt")
        in ("yuvj420p", "yuvj422p", "yuvj444p", "yuv420p", "yuv422p", "yuv444p"),
        "external_decoder_pixel_format",
    )
    space, extent = declared_color.split("-")
    named_spaces = {"bt709": "bt709", "smpte170m": "bt601", "bt470bg": "bt601"}
    reported_space, reported_range = stream.get("color_space"), stream.get("color_range")
    require(
        (
            reported_space in (None, "unknown", "unspecified")
            or named_spaces.get(reported_space) == space
        )
        and (
            reported_range in (None, "unknown", "unspecified")
            or reported_range == {"limited": "tv", "full": "pc"}[extent]
        )
        and stream.get("color_transfer")
        in (None, "unknown", "unspecified", "bt709", "smpte170m", "iec61966-2-1")
        and stream.get("color_primaries")
        in (None, "unknown", "unspecified", "bt709", "smpte170m", "bt470bg"),
        "external_decoder_explicit_color",
    )
    require(kind != "jpeg" or declared_color == "bt601-full", "external_jpeg_color")
    return w, h, stream


def _timestamps(log: bytes, frames: int, kind: str) -> tuple[int, ...]:
    if kind == "jpeg":
        require(frames == 1, "external_decoder_single_jpeg")
        return (0,)
    bases = LOG_BASE.findall(log)
    values = LOG_PTS.findall(log)
    require(len(bases) == 1 and len(values) == frames, "external_decoder_timestamp_evidence")
    num, den = map(int, bases[0])
    require(0 < num <= 10**9 and 0 < den <= 10**9, "external_decoder_time_base")
    times = tuple(round(Fraction(int(v) * num * 1000000, den)) for v in values)
    require(times == tuple(sorted(set(times))) and times[0] >= 0, "external_decoder_timestamps")
    return times


def convert(
    source: Path,
    destination: Path,
    ffmpeg: Path,
    ffprobe: Path,
    approval: bytes,
    trusted: str,
    *,
    kind: str,
    color: str,
    frames: int,
    receipt_runtime=None,
) -> Conversion:
    require(sha256(approval).hexdigest() == trusted, "external_untrusted_decoder")
    policy = decode(approval, TOOL_APPROVAL, ToolPolicy)
    require(
        kind in ("jpeg", "mp4")
        and color in COLOR
        and 1 <= frames <= MAX_FRAMES
        and (kind != "jpeg" or frames == 1),
        "external_decoder_request",
    )
    regular_directory(destination.parent)
    regular_directory(source.parent)
    before = _regular(source, maximum=NATIVE_ITEM_BYTES)
    raw = source.read_bytes()
    raw_hash = sha256(raw).hexdigest()
    require(len(raw) == before and raw_hash in policy.input_sha256, "external_decoder_input_scope")
    require(host_memory()[1] >= MAX_RSS + 512 * 1024**2, "external_decoder_host_memory")
    require(not os.path.lexists(destination), "external_decoder_output_exists")
    require(
        shutil.disk_usage(destination.parent).free
        >= 1024**3 + frames * (MAX_PIXELS * 3 + 64) + before,
        "external_decoder_storage",
    )
    ffmpeg, ffprobe = ffmpeg.absolute(), ffprobe.absolute()
    require(
        ffmpeg.name.casefold() in ("ffmpeg", "ffmpeg.exe")
        and ffprobe.name.casefold() in ("ffprobe", "ffprobe.exe"),
        "external_decoder_executable",
    )

    def verify():
        require(
            (_digest_file(ffmpeg), _digest_file(ffprobe))
            == (policy.ffmpeg_sha256, policy.ffprobe_sha256),
            "external_decoder_identity",
        )

    started = monotonic()
    readings = []
    if receipt_runtime is not None:
        _verify_runtime(receipt_runtime)
    verify()
    until = monotonic() + 60

    def run(args, cwd, deadline, limit):
        if receipt_runtime is None:
            return _run(args, cwd, deadline, limit)
        return _run(args, cwd, deadline, limit, readings=readings)

    for path in (ffmpeg, ffprobe):
        version, _ = run([str(path), "-version"], destination.parent, until, 32768)
        fields = version.splitlines()[0].split() if version.splitlines() else []
        require(
            len(fields) > 2 and fields[2].decode("ascii") == policy.release,
            "external_decoder_release",
        )

    if kind == "mp4":
        require(len(raw) >= 16 and raw[4:8] == b"ftyp", "external_mp4_framing")
    exif = _jpeg_orientation(raw) if kind == "jpeg" else None
    destination.mkdir()
    local = destination / ("original.jpg" if kind == "jpeg" else "original.mp4")
    with local.open("xb") as f:
        f.write(raw)
    demux = ["-f", "mjpeg"] if kind == "jpeg" else ["-f", "mov", "-enable_drefs", "0"]
    common = [
        "-protocol_whitelist",
        "file,pipe",
        "-max_alloc",
        str(MAX_ALLOC),
        "-probesize",
        "2097152",
        "-analyzeduration",
        "2000000",
        *demux,
    ]
    verify()
    probe, _ = run(
        [str(ffprobe), "-v", "error", *common, "-show_streams", "-of", "json", "-i", local.name],
        destination,
        until,
        65536,
    )
    w, h, stream = _inspect_stream(json.loads(probe), kind, color)
    orientation = exif if exif is not None else _video_orientation(stream)
    space, extent = color.split("-")
    filters = [f"scale=in_color_matrix={space}:in_range={extent}:out_range=full", "format=rgb24"]
    if ORIENT[orientation - 1]:
        filters.append(ORIENT[orientation - 1])
    filters.extend((f"trim=end_frame={frames}", "showinfo"))
    verify()
    pixels, details = run(
        [
            str(ffmpeg),
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "info",
            "-xerror",
            "-noautorotate",
            "-filter_threads",
            "1",
            "-threads",
            "1",
            "-err_detect",
            "explode",
            "-max_pixels",
            str(MAX_PIXELS),
            "-copyts",
            *common,
            "-i",
            local.name,
            "-map",
            "0:v:0",
            "-an",
            "-sn",
            "-dn",
            "-vf",
            ",".join(filters),
            "-frames:v",
            str(frames),
            "-fps_mode",
            "passthrough",
            "-c:v",
            "rawvideo",
            "-threads",
            "1",
            "-pix_fmt",
            "rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
        destination,
        until,
        w * h * 3 * frames,
    )
    verify()
    count, remainder = divmod(len(pixels), w * h * 3)
    require(1 <= count <= frames and remainder == 0, "external_decoder_frame_count")
    times = _timestamps(details, count, kind)
    width, height = (h, w) if orientation >= 5 else (w, h)
    header = f"P6\n{width} {height}\n255\n".encode("ascii")
    pins = []
    stride = w * h * 3
    for index, timestamp in enumerate(times):
        ppm = header + pixels[index * stride : (index + 1) * stride]
        with (destination / f"frame-{index:02d}.ppm").open("xb") as frame:
            frame.write(ppm)
        pins.append(FramePin(timestamp, sha256(ppm).hexdigest()))
    proof = Conversion(
        raw_hash,
        trusted,
        policy.ffmpeg_sha256,
        policy.ffprobe_sha256,
        policy.release,
        "jpeg-rgb8-v1" if kind == "jpeg" else "mp4-h264-rgb8-v1",
        width,
        height,
        orientation,
        color,
        tuple(pins),
    )
    payload = canonical({"schema": CONVERSION, "version": 1, "payload": asdict(proof)})
    with (destination / "conversion.json").open("xb") as f:
        f.write(payload)
    if receipt_runtime is not None:
        from backend.external_codec_evidence import EXECUTION, Execution

        _verify_runtime(receipt_runtime)
        verify()
        require(len(readings) == 4, "external_decoder_execution_observations")
        execution = Execution(
            raw_hash,
            sha256(payload).hexdigest(),
            trusted,
            receipt_runtime,
            datetime.now(UTC).replace(microsecond=0).isoformat(),
            platform.platform(),
            round(monotonic() - started, 6),
            max(x[0] for x in readings),
            round(sum(x[1] for x in readings), 6),
            sum((destination / f"frame-{i:02d}.ppm").stat().st_size for i in range(count)),
        )
        envelope = canonical({"schema": EXECUTION, "version": 1, "payload": asdict(execution)})
        with (destination / "execution.json").open("xb") as f:
            f.write(envelope)
    return proof


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["jpeg", "mp4"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--ffmpeg", required=True, type=Path)
    parser.add_argument("--ffprobe", required=True, type=Path)
    parser.add_argument("--approval", required=True, type=Path)
    parser.add_argument("--color", required=True, choices=COLOR)
    parser.add_argument("--frames", type=int, default=1)
    args = parser.parse_args()
    try:
        proof = convert(
            args.source,
            args.destination,
            args.ffmpeg,
            args.ffprobe,
            _read_file(args.approval, MAX_RECORD_BYTES),
            os.environ.get("MENUAR_EXTERNAL_DECODER_SHA256", ""),
            kind=args.kind,
            color=args.color,
            frames=args.frames,
            receipt_runtime=runtime_pins(),
        )
    except (ValueError, OSError, subprocess.SubprocessError):
        parser.exit(1, "external_decoder_rejected\n")
    print(json.dumps(asdict(proof), sort_keys=True))


if __name__ == "__main__":
    main()
