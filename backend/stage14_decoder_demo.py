"""Reproduce the owner-approved authored JPEG/H.264 portable qualification."""

import argparse
import json
import platform
import struct
import subprocess
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from backend.dataset_cli import runtime_pins
from backend.external_codec import TOOL_APPROVAL, ToolPolicy, _digest_file, convert
from backend.external_codec_evidence import EXECUTION, LEDGER, Execution, Ledger
from training.records import ResearchError, canonical, decode, require

COLORS = ((204, 42, 48), (34, 174, 73), (43, 68, 205), (224, 190, 38))
YUV = (48, 100, 148, 190)
WIDTH, HEIGHT = 64, 48
INPUTS = ("orientation6.jpg", "authored.mp4", "truncated.jpg", "truncated.mp4", "wide.jpg")


def _file(root, name, data):
    with (root / name).open("xb") as f:
        f.write(data)


def _envelope(schema, value):
    return canonical({"schema": schema, "version": 1, "payload": asdict(value)})


def prepare(executable: Path, trusted_executable: str, root: Path) -> None:
    """Create inputs from a separately authored grid and YUV sample matrix."""
    executable = executable.absolute()
    require(_digest_file(executable) == trusted_executable, "external_decoder_identity")
    root.mkdir()

    def ff(*args):
        require(_digest_file(executable) == trusted_executable, "external_decoder_identity")
        subprocess.run(
            [str(executable), "-nostdin", "-hide_banner", "-loglevel", "error", "-n", *args],
            cwd=root,
            check=True,
            timeout=30,
        )

    rgb = bytes(
        c for y in range(HEIGHT) for x in range(WIDTH) for c in COLORS[2 * (y >= 24) + (x >= 32)]
    )
    _file(root, "fixture.ppm", b"P6\n64 48\n255\n" + rgb)
    ff(
        "-i",
        "fixture.ppm",
        "-frames:v",
        "1",
        "-c:v",
        "mjpeg",
        "-pix_fmt",
        "yuvj444p",
        "-q:v",
        "2",
        "plain.jpg",
    )
    jpeg = (root / "plain.jpg").read_bytes()
    exif = b"Exif\0\0" + b"II" + struct.pack("<H I H H H I H H I", 42, 8, 1, 274, 3, 1, 6, 0, 0)
    oriented = jpeg[:2] + b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif + jpeg[2:]
    _file(root, "orientation6.jpg", oriented)
    _file(root, "truncated.jpg", oriented[:-13])
    frames = bytearray()
    for i in range(4):
        frames.extend(
            bytes(
                YUV[2 * (y >= 24) + (x >= 32)] + i * 8 for y in range(HEIGHT) for x in range(WIDTH)
            )
        )
        frames.extend(bytes([110]) * (WIDTH * HEIGHT))
        frames.extend(bytes([150]) * (WIDTH * HEIGHT))
    _file(root, "fixture.yuv", frames)
    color = (
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_range",
        "tv",
    )
    ff(
        "-f",
        "rawvideo",
        "-pixel_format",
        "yuv444p",
        "-video_size",
        "64x48",
        "-framerate",
        "5",
        *color,
        "-i",
        "fixture.yuv",
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "1",
        "-qp",
        "0",
        "-pix_fmt",
        "yuv444p",
        *color,
        "-movflags",
        "+faststart",
        "authored.mp4",
    )
    # Explicitly verify the encoded fixture preserves the authored input samples.
    require(_digest_file(executable) == trusted_executable, "external_decoder_identity")
    decoded = subprocess.check_output(
        [
            str(executable),
            "-nostdin",
            "-hide_banner",
            "-v",
            "error",
            "-i",
            "authored.mp4",
            "-frames:v",
            "4",
            "-c:v",
            "rawvideo",
            "-pix_fmt",
            "yuv444p",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
        cwd=root,
        timeout=30,
    )
    require(decoded == frames, "external_h264_fixture_not_lossless")
    _file(root, "truncated.mp4", (root / "authored.mp4").read_bytes()[:250])
    _file(root, "wide.ppm", b"P6\n1936 8\n255\n" + bytes([60]) * 1936 * 8 * 3)
    ff("-i", "wide.ppm", "-frames:v", "1", "-c:v", "mjpeg", "-pix_fmt", "yuvj444p", "wide.jpg")


def _check_pixels(raw, w, h, expected_at, tolerance):
    header = f"P6\n{w} {h}\n255\n".encode()
    require(raw.startswith(header) and len(raw) == len(header) + w * h * 3, "decoder_fixture_grid")
    pixels = raw[len(header) :]
    # Stay away from quadrant boundaries where the JPEG encoder can mix samples.
    samples = maximum = 0
    for y in range(4, h - 4, 4):
        for x in range(4, w - 4, 4):
            if abs(x - w // 2) < 4 or abs(y - h // 2) < 4:
                continue
            at = (y * w + x) * 3
            expected = expected_at(x, y)
            error = max(abs(a - b) for a, b in zip(pixels[at : at + 3], expected, strict=True))
            maximum = max(maximum, error)
            samples += 1
    require(samples > 0 and maximum <= tolerance, "decoder_fixture_pixel_mismatch")
    return {"samples": samples, "maximum_channel_error": maximum, "tolerance": tolerance}


def _expected_video(x, y, i):
    # BT.709 limited-range 8-bit YCbCr to full-range RGB, independently computed.
    luminance = (YUV[2 * (y >= 24) + (x >= 32)] + i * 8 - 16) * 255 / 219
    cb, cr = (110 - 128) * 255 / 224, (150 - 128) * 255 / 224
    return tuple(
        round(max(0, min(255, v)))
        for v in (
            luminance + 1.5748 * cr,
            luminance - 0.187324 * cb - 0.468124 * cr,
            luminance + 1.8556 * cb,
        )
    )


def run(root, assets, ffmpeg, ffprobe, policy, trusted):
    runtime = runtime_pins()
    require(sha256(policy).hexdigest() == trusted, "external_untrusted_decoder")
    config = decode(policy, TOOL_APPROVAL, ToolPolicy)
    require(config.purpose == "authored_fixture_decode", "external_decoder_rehearsal_purpose")
    require(
        set(config.input_sha256) == {sha256((assets / n).read_bytes()).hexdigest() for n in INPUTS},
        "external_decoder_rehearsal_inputs",
    )
    root.mkdir()
    _file(root, "tool-policy.json", policy)
    report = {
        "runtime": asdict(runtime),
        "host": platform.platform(),
        "approved_policy_sha256": trusted,
        "cases": {},
    }
    executions = []
    for filename in INPUTS:
        dest = root / Path(filename).stem
        jpeg = filename.endswith(".jpg")
        invalid = {
            "truncated.jpg": "external_jpeg_framing",
            "truncated.mp4": "external_decoder_single_video",
            "wide.jpg": "external_decoder_pixel_limit",
        }.get(filename)
        try:
            result = convert(
                assets / filename,
                dest,
                ffmpeg,
                ffprobe,
                policy,
                trusted,
                kind="jpeg" if jpeg else "mp4",
                color="bt601-full" if jpeg else "bt709-limited",
                frames=1 if jpeg else 3,
                receipt_runtime=runtime,
            )
        except ResearchError as error:
            if str(error) != invalid:
                raise
            require(not (dest / "execution.json").exists(), "external_bad_success_receipt")
            report["cases"][filename] = {"expected_rejection": invalid}
            continue
        require(invalid is None, "external_invalid_fixture_accepted")
        if jpeg:
            require(
                (result.width, result.height, result.orientation) == (48, 64, 6)
                and result.frames[0].pts_us == 0,
                "external_jpeg_rehearsal_orientation",
            )
            checks = [
                _check_pixels(
                    (dest / "frame-00.ppm").read_bytes(),
                    48,
                    64,
                    lambda x, y: COLORS[2 * (47 - x >= 24) + (y >= 32)],
                    8,
                )
            ]
        else:
            require(
                (result.width, result.height, result.orientation) == (64, 48, 1)
                and tuple(x.pts_us for x in result.frames) == (0, 200000, 400000),
                "external_video_rehearsal_timestamps",
            )
            checks = [
                _check_pixels(
                    (dest / f"frame-{i:02d}.ppm").read_bytes(),
                    64,
                    48,
                    lambda x, y: _expected_video(x, y, i),
                    4,
                )
                for i in range(3)
            ]
        execution = decode((dest / "execution.json").read_bytes(), EXECUTION, Execution)
        executions.append(execution)
        report["cases"][filename] = {
            "conversion": asdict(result),
            "execution": asdict(execution),
            "pixel_checks": checks,
        }
    ledger = _envelope(LEDGER, Ledger(tuple(sorted(executions, key=lambda x: x.conversion_sha256))))
    _file(root, "execution-ledger.json", ledger)
    report["execution_ledger_sha256"] = sha256(ledger).hexdigest()
    _file(root, "qualification.json", canonical(report))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    prep = subs.add_parser("prepare")
    prep.add_argument("ffmpeg", type=Path)
    prep.add_argument("approved_executable_sha256")
    prep.add_argument("fresh_inputs", type=Path)
    case = subs.add_parser("verify")
    for name in ("fresh_output", "authored_inputs", "ffmpeg", "ffprobe", "approved_policy"):
        case.add_argument(name, type=Path)
    case.add_argument("approved_policy_sha256")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.ffmpeg, args.approved_executable_sha256, args.fresh_inputs)
    else:
        print(
            json.dumps(
                run(
                    args.fresh_output,
                    args.authored_inputs,
                    args.ffmpeg,
                    args.ffprobe,
                    args.approved_policy.read_bytes(),
                    args.approved_policy_sha256,
                ),
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
