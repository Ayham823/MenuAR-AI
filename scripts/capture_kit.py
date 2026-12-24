"""Capture kit: printable sheet, guide and form, phone calibration and the session check.

    python -m scripts.capture_kit print <new-folder>
    python -m scripts.capture_kit calibrate <photos> <new.json> --side 50 --height 63.2
    python -m scripts.capture_kit check <photos> <new-folder> [--measurements m.json]

Photos, filled forms and reports are private. Keep them out of Git.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "capture" / "kit"
BROWSERS = (
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "google-chrome",
    "chromium",
    "chromium-browser",
)


def marker_svg(marker: int, x: float, y: float, side: float) -> str:
    """One marker as exact vector squares; ``x, y`` is its centre in page millimetres, y down."""
    import cv2

    from capture import sheet

    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, sheet.DICTIONARY))
    bits = cv2.aruco.generateImageMarker(dictionary, marker, 6)
    cell, left, top = side / 6, x - side / 2, y - side / 2
    white = "".join(
        f"M{left + c * cell:.4f} {top + r * cell:.4f}h{cell:.4f}v{cell:.4f}h-{cell:.4f}z"
        for r in range(6)
        for c in range(6)
        if bits[r, c]
    )
    # white cells are drawn on one black square, so no hairlines show between black cells
    return (
        f'<rect x="{left:.4f}" y="{top:.4f}" width="{side}" height="{side}"/>'
        f'<path d="{white}" fill="#fff"/>'
    )


def sheet_svg(left: float, width: float) -> str:
    """The part of the A3 sheet from ``left`` (mm) that is ``width`` wide.

    On A4 pages the numbers 1 and 7 move 10 mm to the right of the join, because most printers
    leave a blank margin there.
    """
    from math import cos, radians, sin

    from capture import sheet

    mid_x, mid_y = sheet.WIDTH / 2, sheet.HEIGHT / 2
    parts = [
        marker_svg(m, mid_x + x, mid_y - y, sheet.MARKER_MM) for m, (x, y) in sheet.CENTRES.items()
    ]
    r = sheet.PLATE_MM / 2
    parts.append(
        f'<circle cx="{mid_x}" cy="{mid_y}" r="{r}" fill="none" stroke="#777" stroke-width=".3" '
        'stroke-dasharray="3 2"/>'
        f'<path d="M{mid_x - 8} {mid_y}h16M{mid_x} {mid_y - 8}v16" stroke="#777" '
        'stroke-width=".3"/>'
    )
    for number in range(1, sheet.STATIONS + 1):
        a = radians(sheet.station_azimuth(number))
        x, y = mid_x + (r + 6) * cos(a), mid_y - (r + 6) * sin(a)
        if width < sheet.WIDTH and abs(x - mid_x) < 1:
            x += 10
        parts.append(
            f'<path d="M{mid_x + (r - 1.5) * cos(a):.2f} {mid_y - (r - 1.5) * sin(a):.2f}'
            f'L{mid_x + (r + 2.2) * cos(a):.2f} {mid_y - (r + 2.2) * sin(a):.2f}" stroke="#000" '
            'stroke-width=".6"/>'
            f'<text x="{x:.2f}" y="{y + 1.8:.2f}" font-size="5" font-weight="700" '
            f'text-anchor="middle">{number}</text>'
        )
    for side, name in ((-1, "اليسرى"), (1, "اليمنى")):
        parts.append(
            f'<text x="{mid_x + side * 55}" y="{mid_y - 49}" font-size="4.6" font-weight="700" '
            f'text-anchor="middle" direction="rtl">الصفحة {name}</text>'
            f'<text x="{mid_x + side * 55}" y="{mid_y - 40}" font-size="4.2" '
            'text-anchor="middle" direction="rtl">قبل التصوير: قِس بالمسطرة بين الحافتين'
            "</text>"
            f'<text x="{mid_x + side * 55}" y="{mid_y - 33}" font-size="4.2" '
            'text-anchor="middle" direction="rtl">الخارجيتين للمربعات السوداء في هذه الصفحة:'
            "</text>"
            f'<text x="{mid_x + side * 55}" y="{mid_y - 25}" font-size="4.6" font-weight="700" '
            f'text-anchor="middle" direction="rtl">العرض {sheet.PRINT_WIDTH_MM:g} مم، '
            f"والارتفاع {sheet.PRINT_HEIGHT_MM:g} مم</text>"
        )
    parts.append(
        f'<text x="{mid_x + 55}" y="{mid_y + 30}" font-size="4.2" text-anchor="middle" '
        'direction="rtl">ضع الصحن هنا داخل الدائرة</text>'
        f'<text x="{mid_x - 55}" y="{mid_y + 30}" font-size="3.4" text-anchor="middle">'
        f"{sheet.VERSION}</text>"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{sheet.HEIGHT}mm" '
        f'viewBox="{left} 0 {width} {sheet.HEIGHT}">{"".join(parts)}</svg>'
    )


def check_svg() -> str:
    from capture import sheet

    side = sheet.CHECK_MM
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" '
        f'viewBox="0 0 210 297">{marker_svg(sheet.CHECK_ID, 105, 90, side)}'
        '<rect x="70" y="55" width="70" height="70" fill="none" stroke="#777" '
        'stroke-width=".3" stroke-dasharray="3 2"/>'
        + "".join(
            f'<text x="105" y="{y}" font-size="5" text-anchor="middle" direction="rtl">{text}</text>'
            for y, text in (
                (145, "علامة فحص الدقة (تُستعمل مرة واحدة لكل هاتف)"),
                (156, "1. قص المربع على الخط المتقطع، وألصقه مستويًا على سطح علبة صلبة."),
                (165, "2. قِس بالقدمة ضلع المربع الأسود، وارتفاع العلبة مع الورقة."),
                (174, "3. ضع العلبة في وسط ورقة القياس، من دون صحن."),
                (183, "4. التقط 16 صورة حولها: 8 منخفضة و8 عالية."),
            )
        )
        + "</svg>"
    )


def _html(body: str, size: str) -> str:
    return (
        '<!doctype html><meta charset="utf-8"><style>'
        f"@page{{size:{size};margin:0}}html,body{{margin:0;font-family:'Segoe UI',Tahoma}}"
        "svg{display:block;break-after:page}svg:last-child{break-after:auto}"
        f"</style>{body}"
    )


def pages() -> dict[str, str]:
    form = (KIT / "form.html").read_text("utf-8")
    return {
        "1-guide": (KIT / "guide.html").read_text("utf-8"),
        "2-sheet-a4-two-pages": _html(sheet_svg(0, 210) + sheet_svg(210, 210), "210mm 297mm"),
        "2-sheet-a3-one-page": _html(sheet_svg(0, 420), "420mm 297mm"),
        "3-form": form,
        "4-check-marker": _html(check_svg(), "210mm 297mm"),
    }


def find_browser() -> str:
    for name in (os.environ.get("MENUAR_BROWSER"), *BROWSERS):
        if name and (Path(name).is_file() or shutil.which(name)):
            return name
    raise SystemExit("Edge or Chrome is needed to write the PDF files (set MENUAR_BROWSER)")


def _is_pdf(path: Path) -> bool:
    try:
        return path.read_bytes().rstrip().endswith(b"%%EOF")
    except OSError:  # not there yet, or still being written
        return False


def write_pdf(browser: str, source: Path, target: Path, profile: Path, limit_s: float = 90) -> None:
    """Print one page to PDF and close the browser that was started for it.

    Edge can write the file and stay open, so the finished file is the signal, not the exit.
    """
    process = subprocess.Popen(
        [
            browser,
            "--headless",
            "--disable-gpu",
            "--no-first-run",
            f"--user-data-dir={profile}",
            "--no-pdf-header-footer",
            f"--print-to-pdf={target}",
            source.as_uri(),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    end = monotonic() + limit_s
    try:
        while not _is_pdf(target):
            if monotonic() > end:
                raise SystemExit(f"{target.name} was not written by {browser}")
            if process.poll() is not None:  # a launcher may leave the work to another process
                end = min(end, monotonic() + 15)
            sleep(0.2)
    finally:
        if process.poll() is None:
            process.terminate()
            with suppress(subprocess.TimeoutExpired):  # a busy computer closes it later
                process.wait(15)


def print_kit(args) -> int:
    out = args.out.resolve()
    if out.exists():
        raise SystemExit(f"{out} exists; choose a new folder")
    browser = find_browser()
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:

        def one(item):
            name, text = item
            source = Path(scratch) / f"{name}.html"
            source.write_text(text, "utf-8")
            write_pdf(browser, source, out / f"{name}.pdf", Path(scratch) / f"profile-{name}")

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one, pages().items()))
    shutil.copyfile(KIT / "form.html", out / "3-form.html")
    print(f"{out}: print the PDF files at 100 % (actual size)")
    return 0


def _load(path: Path | None) -> dict | None:
    return json.loads(path.read_text("utf-8-sig")) if path else None


def calibrate(args) -> int:
    from capture import calibration, session

    if args.out.exists():
        raise SystemExit(f"{args.out} exists; calibrations are not overwritten")
    scale, notes = session.print_scale(_load(args.measurements))
    if "print_reading_wrong" in notes:
        raise SystemExit("the ruler readings of the print are far from the expected size")
    measured = None if notes == ["print_not_measured"] else scale
    result = calibration.calibrate(args.photos, args.side, args.height, measured)
    args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8")
    shown = ("passed", "reason", "error", "object", "ruler_mm", "rms_px", "print_measured")
    print(json.dumps({k: result[k] for k in shown if k in result}, indent=1))
    return 0 if result["passed"] else 2


def check(args) -> int:
    from capture import session

    if args.out.exists():
        raise SystemExit(f"{args.out} exists; choose a new folder")
    beside = args.photos / "measurements.json"
    measurements = args.measurements or (beside if beside.is_file() else None)
    report = session.check(args.photos, _load(measurements), _load(args.calibration))
    session.write(report, args.out)
    print("\n".join(session.summary_lines(report)))
    print(args.out / "report.html")
    return 0 if report["photos_ok"] and report["measurements"]["complete"] else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("print", help="write the PDF files to print")
    p.add_argument("out", type=Path)
    p.set_defaults(func=print_kit)
    c = sub.add_parser("calibrate", help="calibrate one phone and measure the known object")
    c.add_argument("photos", type=Path)
    c.add_argument("out", type=Path)
    c.add_argument("--side", type=float, required=True, help="black square side in mm, by caliper")
    c.add_argument("--height", type=float, required=True, help="box height with the paper, in mm")
    c.add_argument("--measurements", type=Path, help="form file with the ruler readings")
    c.set_defaults(func=calibrate)
    k = sub.add_parser("check", help="check the photos and measurements of one session")
    k.add_argument("photos", type=Path)
    k.add_argument("out", type=Path)
    k.add_argument(
        "--measurements", type=Path, help="default: measurements.json in the photos folder"
    )
    k.add_argument("--calibration", type=Path)
    k.set_defaults(func=check)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
