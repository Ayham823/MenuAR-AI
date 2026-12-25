"""Automatic check of one photographed dish: are the photos and the measurements usable?

Every photo gets a verdict with a reason, and the session gets the list of shots to repeat, named
by the numbers printed on the sheet. The check says nothing about reconstruction quality.
"""

from __future__ import annotations

import html
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from hashlib import sha256
from pathlib import Path

import numpy as np

from capture import sheet

SCHEMA = "menuar.capture-check.v1"
MEASUREMENTS = "menuar.capture-measurements.v1"
CALIBRATION = "menuar.camera-calibration.v1"
SUFFIXES = {".jpg", ".jpeg", ".png"}
PHONE_FORMATS = {".heic", ".heif", ".dng"}
LOW, HIGH, SPLIT = 15.0, 82.0, 47.0  # camera height in degrees; SPLIT parts the two rounds
ROUNDS = {"low": "الدورة المنخفضة", "high": "الدورة العالية"}
SHORT = {"low": "منخفضة", "high": "عالية"}
LIMITS = {
    "min_long_side_px": 3000,
    "max_blur_mm": 0.7,
    "max_clipped": 0.05,
    "paper_dark": 95,
    "max_rms_mm": 0.5,  # marker corners on the sheet; edges lifted by about 4 mm exceed it
    "min_photos": 20,
    "min_per_round": 10,
    "max_gap_deg": 45.0,
    "max_print_error": 0.01,
    "max_reading_spread_mm": 3.0,
    "max_height_change_mm": 3.0,
    "min_food_across_mm": 20.0,  # smaller length, width or plate values are centimetres
    "min_plate_mm": 60.0,
}
FOOD_TOP_MM = 110.0  # framing: a cylinder over the plate circle, up to this height


# ---------------------------------------------------------------- photos


def photo_files(folder: Path) -> tuple[list[Path], list[Path]]:
    files = sorted(p for p in folder.iterdir() if p.is_file())
    return (
        [p for p in files if p.suffix.lower() in SUFFIXES],
        [p for p in files if p.suffix.lower() in PHONE_FORMATS],
    )


def read_photo(path: Path) -> tuple[np.ndarray, dict]:
    """Stored pixels as grey, and the few EXIF facts the check needs. No location is read out."""
    import cv2
    from PIL import Image

    data = path.read_bytes()
    flags = cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
    image = cv2.imdecode(np.frombuffer(data, np.uint8), flags)
    if image is None:
        raise ValueError("unreadable")
    with Image.open(path) as opened:
        exif = opened.getexif()
        detail = exif.get_ifd(0x8769)
        located = bool(exif.get_ifd(0x8825))

    def value(source, tag):
        found = source.get(tag)
        try:
            return round(float(found), 3) if found is not None else None
        except (TypeError, ValueError, ZeroDivisionError):
            return None

    facts = {
        "sha256": sha256(data).hexdigest(),
        "size": [image.shape[1], image.shape[0]],
        "camera": str(exif.get(0x0110, "")).strip("\0 ") or None,
        "focal_mm": value(detail, 0x920A),
        "focal_35mm": value(detail, 0xA405),
        "zoom": value(detail, 0xA404),
        "taken": str(detail.get(0x9003, "")) or None,
        "has_location": located,
    }
    # brightest channel: a burnt colour is lost even where the grey value is not full
    facts["_clipped"] = image.max(axis=2) >= 254
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), facts


def lens(facts: dict) -> tuple:
    """What must stay equal for photos to share one calibration."""
    return (
        *facts["size"],
        facts["camera"],
        facts["focal_mm"],
        facts["focal_35mm"],
        facts["zoom"] if facts["zoom"] not in (None, 0.0) else 1.0,
    )


def _dish(height: float) -> np.ndarray:
    ring = np.linspace(0, 2 * np.pi, 48, endpoint=False)
    xy = sheet.PLATE_MM / 2 * np.column_stack([np.cos(ring), np.sin(ring)])
    return np.vstack([np.column_stack([xy, np.full(48, z)]) for z in (0.0, height)])


def _largest_gap(azimuths: list[float]) -> tuple[float, list[int]]:
    """Degrees without a photo, and the printed numbers at both ends."""
    if not azimuths:
        return 360.0, []
    ordered = np.sort(np.asarray(azimuths))
    gaps = np.diff(np.append(ordered, ordered[0] + 360))
    at = int(gaps.argmax())
    ends = [ordered[at], ordered[(at + 1) % len(ordered)]]
    return float(gaps[at]), [sheet.nearest_station(a) for a in ends]


def observe(folder: Path) -> tuple[dict, dict, dict]:
    """Markers and image facts for every readable photo; pixels are not kept in memory."""
    import cv2

    files, phone_only = photo_files(folder)
    rows, seen, clipped = {}, {}, {}
    for path in phone_only:
        rows[path.name] = {"reasons": ["heic"]}

    def one(path):
        try:
            gray, facts = read_photo(path)
        except (ValueError, OSError, SyntaxError, cv2.error):  # empty and broken files
            return None
        mask = facts.pop("_clipped").astype(np.float32)
        small = cv2.resize(mask, None, fx=0.125, fy=0.125, interpolation=cv2.INTER_AREA)
        found = sheet.detect(gray)
        facts["edges"] = sheet.edge_quality(gray, found)
        return found, small, {"reasons": [], **facts}

    with ThreadPoolExecutor(4) as pool:  # four 12 megapixel photos in memory at a time
        for path, result in zip(files, pool.map(one, files), strict=True):
            if result is None:
                rows[path.name] = {"reasons": ["unreadable"]}
            else:
                seen[path.name], clipped[path.name], rows[path.name] = result
    return rows, seen, clipped


def _misfit_mm(pose: sheet.Pose, camera: sheet.Camera) -> float:
    """How far the marker corners lie from the flat sheet, whatever the camera distance."""
    return pose.rms_px * pose.distance / float(camera.K[0, 0])


def _solve(group, size, camera, scale) -> sheet.Solution | None:
    """Solve, then once more without the photos that do not fit, so they cannot bend the lens."""
    solution = sheet.solve(group, size, camera, scale)
    if solution is None:
        return None
    limit = LIMITS["max_rms_mm"]
    off = [n for n, p in solution.poses.items() if _misfit_mm(p, solution.camera) > limit]
    rest = {n: found for n, found in group.items() if n not in off}
    better = sheet.solve(rest, size, camera, scale) if off else None
    if better is None:
        return solution
    for name in off:
        alone = sheet.solve({name: group[name]}, size, better.camera, scale)
        if alone:
            better.poses |= alone.poses
    return better


def has_camera_data(key: tuple) -> bool:
    return key[2] is not None or key[3] is not None


def _calibrated_camera(calibration: dict | None, key: tuple) -> sheet.Camera | None:
    """The saved lens, only when it passed and belongs to the phone and lens of these photos."""
    if calibration is None:
        return None
    if calibration.get("schema") != CALIBRATION:
        raise SystemExit(f"the calibration file is not {CALIBRATION}")
    if calibration.get("passed") is not True:
        reason = calibration.get("reason") or f"error {calibration.get('error')}"
        raise SystemExit(f"the calibration did not pass ({reason}): calibrate the phone again")
    if not calibration.get("camera") or not calibration.get("lens"):
        raise SystemExit("the calibration file has no camera or lens: calibrate the phone again")
    if not has_camera_data(key):
        return None  # not original files: every photo is reported, and no lens can be compared
    if tuple(calibration["lens"]) != key:
        raise SystemExit(
            f"the calibration is for {calibration['lens']}, these photos are {list(key)} "
            "(width, height, phone, focal length, 35 mm focal length, zoom): "
            "calibrate again with this phone and camera setting"
        )
    return sheet.Camera.from_dict(calibration["camera"])


def check_photos(
    folder: Path,
    calibration: dict | None = None,
    scale: sheet.PrintScale | None = None,
) -> tuple[dict, sheet.Solution | None, bool]:
    """Rows, solution, and whether the saved calibration was used."""
    import cv2

    rows, seen, clipped = observe(folder)
    if not rows:
        raise SystemExit(f"no photos in {folder}")
    lenses = Counter(lens(rows[n]) for n in seen)
    main = lenses.most_common(1)[0][0] if lenses else None
    digests, group = Counter(), {}
    for name in seen:
        row = rows[name]
        digests[row["sha256"]] += 1
        if digests[row["sha256"]] > 1:
            row["reasons"].append("duplicate")
        if row["focal_mm"] is None and row["camera"] is None:
            row["reasons"].append("not_original")
        if max(row["size"]) < LIMITS["min_long_side_px"]:
            row["reasons"].append("small")
        if lens(row) == main:
            group[name] = seen[name]
        elif "not_original" not in row["reasons"]:
            row["reasons"].append("other_lens")
    solution = camera = None
    if group:
        camera = _calibrated_camera(calibration, main)
        solution = _solve(group, tuple(main[:2]), camera, scale)
    for name in group:
        row = rows[name]
        pose = solution.poses.get(name) if solution else None
        row["markers"] = sum(m in sheet.CENTRES for m in group[name])
        if pose is None:
            row["reasons"].append("sheet_not_seen" if row["markers"] < 6 else "no_position")
            continue
        width, height = row["size"]
        row.update(
            azimuth_deg=round(pose.azimuth, 1),
            elevation_deg=round(pose.elevation, 1),
            distance_mm=round(pose.distance),
            misfit_mm=round(_misfit_mm(pose, solution.camera), 2),
            station=sheet.nearest_station(pose.azimuth),
            round="low" if pose.elevation < SPLIT else "high",
        )
        if not LOW <= pose.elevation <= HIGH:
            row["reasons"].append("wrong_height")
        if sheet.CENTRE_ID in group[name]:
            row["reasons"].append("no_plate")
        outline = sheet.project(solution.camera, pose, _dish(FOOD_TOP_MM))
        margin = 0.01 * max(width, height)
        inside = (outline > margin).all() and (outline < np.array([width, height]) - margin).all()
        if not inside:
            row["reasons"].append("cut_off")
        edges = row["edges"]
        if edges:
            focal = solution.camera.K[0, 0]
            edges["blur_mm"] = round(edges["blur_px"] * pose.distance / focal, 2)
            if edges["blur_mm"] > LIMITS["max_blur_mm"]:
                row["reasons"].append("blurred")
            if edges["paper"] < LIMITS["paper_dark"]:
                row["reasons"].append("dark")
        # blur alone moves the corners, so the sheet is only blamed for a sharp photo
        if row["misfit_mm"] > LIMITS["max_rms_mm"] and "blurred" not in row["reasons"]:
            row["reasons"].append("sheet_bent")
        dish = np.zeros(clipped[name].shape, np.uint8)
        food = _dish(FOOD_TOP_MM * 0.6) * [0.62, 0.62, 1.0]  # the food, not the white rim
        hull = cv2.convexHull((sheet.project(solution.camera, pose, food) / 8).astype(np.float32))
        cv2.fillConvexPoly(dish, np.round(hull).astype(np.int32), 1)
        share = float(clipped[name][dish > 0].mean()) if dish.any() else 0.0
        row["clipped_share"] = round(share, 3)
        if share > LIMITS["max_clipped"]:
            row["reasons"].append("burnt")
    for row in rows.values():
        row["usable"] = not row["reasons"]
    return rows, solution, camera is not None


# ---------------------------------------------------------------- measurements


def print_scale(measurements: dict | None) -> tuple[sheet.PrintScale, list[str]]:
    """Real size of the print from the four ruler readings, or nominal size with a warning."""
    printed = (measurements or {}).get("print_mm") or {}
    keys = ("left_width", "left_height", "right_width", "right_height")
    if any(not isinstance(printed.get(k), (int, float)) for k in keys):
        return sheet.PrintScale(), ["print_not_measured"]
    nominal = (sheet.PRINT_WIDTH_MM, sheet.PRINT_HEIGHT_MM) * 2
    ratios = [printed[k] / n for k, n in zip(keys, nominal, strict=True)]
    if any(not 0.85 < r < 1.15 for r in ratios):
        return sheet.PrintScale(), ["print_reading_wrong"]
    notes = ["print_resized"] if max(abs(r - 1) for r in ratios) > LIMITS["max_print_error"] else []
    return sheet.PrintScale(tuple(ratios[:2]), tuple(ratios[2:])), notes


def check_measurements(data: dict | None) -> dict:
    if data is None:
        return {"complete": False, "problems": ["missing"], "food_mm": None}
    if data.get("schema") != MEASUREMENTS:
        raise SystemExit(f"the measurements file is not {MEASUREMENTS}")
    problems = [
        n for n in print_scale(data)[1] if n in ("print_not_measured", "print_reading_wrong")
    ]
    people = [str(data.get(k) or "").strip().casefold() for k in ("photographer", "measurer")]
    if not all(people):
        problems.append("names")
    elif people[0] == people[1]:
        problems.append("same_person")
    rights = data.get("rights") or {}
    if not rights.get("owner") or rights.get("private_research") is not True:
        problems.append("rights")
    food, result = data.get("food_mm") or {}, {}
    for key in ("length", "width", "height"):
        readings = [v for v in food.get(key) or [] if isinstance(v, (int, float)) and v > 0]
        if len(readings) < 3:
            problems.append(f"{key}_readings")
            continue
        spread = max(readings) - min(readings)
        if spread > LIMITS["max_reading_spread_mm"]:
            problems.append(f"{key}_spread")
        result[key] = {
            "mean": round(float(np.mean(readings)), 2),
            "sd": round(float(np.std(readings, ddof=1)), 2),
            "readings": readings,
        }
    before, after = food.get("height_before"), result.get("height")
    if not isinstance(before, (int, float)):
        problems.append("height_before")
    elif after and abs(after["mean"] - before) > LIMITS["max_height_change_mm"]:
        problems.append("food_changed")
    plate = data.get("plate_mm") or {}
    if any(not isinstance(plate.get(k), (int, float)) for k in ("diameter", "surface_height")):
        problems.append("plate")
    across = [result[k]["mean"] for k in ("length", "width") if k in result]
    diameter = plate.get("diameter")
    if any(v < LIMITS["min_food_across_mm"] for v in across) or (
        isinstance(diameter, (int, float)) and diameter < LIMITS["min_plate_mm"]
    ):
        problems.append("centimetres")
    return {
        "complete": not problems,
        "problems": problems,
        "food_mm": result or None,
        "plate_mm": plate or None,
        "publication_allowed": rights.get("publication") is True,
    }


# ---------------------------------------------------------------- session


def check(folder: Path, measurements: dict | None, calibration: dict | None = None) -> dict:
    scale, notes = print_scale(measurements)
    rows, solution, calibrated = check_photos(folder, calibration, scale)
    usable = {n: r for n, r in rows.items() if r["usable"]}
    rounds, problems = {}, []
    for key in ROUNDS:
        members = [r for r in usable.values() if r["round"] == key]
        gap, ends = _largest_gap([r["azimuth_deg"] for r in members])
        have = {r["station"] for r in members}
        rounds[key] = {
            "usable": len(members),
            "largest_gap_deg": round(gap, 1),
            "gap_between": ends,
            "missing_stations": [k for k in range(1, sheet.STATIONS + 1) if k not in have],
        }
        if len(members) < LIMITS["min_per_round"] or gap > LIMITS["max_gap_deg"]:
            problems.append(f"round_{key}")
    if len(usable) < LIMITS["min_photos"]:
        problems.append("few_photos")
    if any(r.get("has_location") for r in rows.values()):
        notes.append("location")
    if solution and max(map(abs, solution.join[:2])) > 5:
        notes.append("join")
    report = {
        "schema": SCHEMA,
        "sheet": sheet.VERSION,
        "checked": date.today().isoformat(),
        "limits": LIMITS,
        "photos_ok": not problems,
        "photo_problems": problems,
        "photos_total": len(rows),
        "photos_usable": len(usable),
        "rounds": rounds,
        "notes": notes,
        "measurements": check_measurements(measurements),
        "geometry": None,
        "photos": rows,
        "says_nothing_about": "photo linking, reconstruction quality and shape accuracy",
    }
    if solution:
        report["geometry"] = {
            "camera": solution.camera.as_dict(),
            "camera_source": "calibration file" if calibrated else "these photos",
            "rms_px": round(solution.rms_px, 3),
            "page_join_mm_mm_deg": [round(v, 2) for v in solution.join],
            "scale_verified": "print_not_measured" not in notes
            and "print_reading_wrong" not in notes,
            "frame": "sheet mm: x right, y page top, z up; x_camera = R x + t; stored pixels",
            "poses": {
                n: {"R": p.R.round(8).tolist(), "t_mm": p.t.round(4).tolist()}
                for n, p in solution.poses.items()
            },
        }
    return report


# ---------------------------------------------------------------- Arabic report

REASONS = {
    "heic": "صيغة HEIC. اختر «الأكثر توافقًا» في إعدادات كاميرا iPhone، أو صدّر الصورة JPEG",
    "unreadable": "الملف لا يُفتح",
    "duplicate": "نسخة مكررة من صورة أخرى",
    "not_original": "ليست الملف الأصلي (بلا بيانات كاميرا). انقلها بكابل أو Drive، لا بواتساب",
    "small": "دقتها منخفضة. استعمل الملف الأصلي",
    "other_lens": "عدسة أو تقريب أو اتجاه حفظ مختلف عن بقية الصور",
    "sheet_not_seen": "ورقة القياس غير ظاهرة بما يكفي",
    "no_position": "تعذّر حساب موضع الكاميرا",
    "sheet_bent": "الورقة غير مستوية أو تحركت صفحتاها",
    "wrong_height": "الكاميرا منخفضة جدًا أو فوق الصحن تمامًا",
    "no_plate": "الصحن ليس في وسط الورقة",
    "cut_off": "جزء من الصحن أو الطعام خارج الصورة. ابتعد قليلًا",
    "blurred": "مهزوزة أو خارج التركيز",
    "dark": "الإضاءة ضعيفة",
    "burnt": "الإضاءة قوية على الطعام وضاعت تفاصيله",
}
NOTES = {
    "print_not_measured": "لم تُكتب قياسات الطباعة الأربعة، فالحجم الحقيقي غير مؤكد",
    "print_reading_wrong": "قياسات الطباعة بعيدة جدًا عن المطلوب. أعد القياس بالمسطرة",
    "print_resized": "الطابعة غيّرت الحجم أكثر من 1%. صُحّح الحساب بقياساتك",
    "location": "الصور تحمل موقع التصوير. أبقها خاصة، ولا ترفعها إلى المستودع العام",
    "join": "بين الصفحتين فرق أكبر من 5 مم. حُسب الفرق، والأفضل إعادة لصقهما",
}
MEASURE = {
    "missing": "لا يوجد ملف قياسات",
    "print_not_measured": NOTES["print_not_measured"],
    "print_reading_wrong": NOTES["print_reading_wrong"],
    "centimetres": "بعض الأطوال صغيرة جدًا، كأنها بالسنتيمتر. اكتبها بالمليمتر",
    "names": "اسم المصوّر أو اسم من يقيس ناقص",
    "same_person": "المصوّر هو من قاس. يجب أن يقيس شخص آخر",
    "rights": "صاحب الصور أو موافقته على الاستعمال ناقصة",
    "height_before": "الارتفاع قبل التصوير ناقص",
    "food_changed": "تغيّر ارتفاع الطعام أكثر من 3 مم أثناء الجلسة",
    "plate": "قطر الصحن أو ارتفاع سطحه عن الورقة ناقص",
} | {
    f"{key}_{kind}": text.format(name)
    for key, name in (("length", "الطول"), ("width", "العرض"), ("height", "الارتفاع"))
    for kind, text in (
        ("readings", "{}: المطلوب ثلاث قراءات"),
        ("spread", "{}: القراءات متباعدة أكثر من 3 مم"),
    )
}


def _round_line(key: str, report: dict) -> str:
    part = report["rounds"][key]
    numbers = "، ".join(map(str, part["missing_stations"]))
    if f"round_{key}" in report["photo_problems"]:
        if not numbers:
            first, last = part["gap_between"]
            return f"{ROUNDS[key]}: أضف صورة في منتصف المسافة بين الرقمين {first} و{last}"
        return f"{ROUNDS[key]}: أعد التصوير عند الأرقام {numbers}"
    return f"{ROUNDS[key]}: مكتملة" + (f"، ومن دون صورة عند {numbers}" if numbers else "")


def summary_lines(report: dict) -> list[str]:
    done = report["measurements"]
    lines = [
        "الصور مقبولة" if report["photos_ok"] else "الصور تحتاج إعادة",
        f"الصور الصالحة: {report['photos_usable']} من {report['photos_total']}، "
        f"والمطلوب {LIMITS['min_photos']} على الأقل",
        *(_round_line(key, report) for key in ROUNDS),
    ]
    if not report["photos_ok"]:
        lines.append(
            "إن بقي الصحن والورقة في مكانهما فأعد هذه الصور فقط. وإن تحرك أحدهما فأعد الدورتين"
        )
    lines.append("القياسات مكتملة" if done["complete"] else "القياسات غير مكتملة")
    lines += [MEASURE[p] for p in done["problems"]]
    return lines + [NOTES[n] for n in report["notes"] if n not in done["problems"]]


def page(report: dict) -> str:
    """The report as one Arabic page that opens without a server."""
    rows = []
    for name, row in report["photos"].items():
        where = f"{row['station']} · {SHORT[row['round']]}" if "station" in row else "—"
        why = "؛ ".join(REASONS[r] for r in row["reasons"]) or "صالحة"
        style = "good" if row["usable"] else "bad"
        rows.append(
            f'<tr class="{style}"><td dir="ltr">{html.escape(name)}</td><td>{where}</td>'
            f"<td>{why}</td></tr>"
        )
    items = "".join(f"<li>{html.escape(line)}</li>" for line in summary_lines(report)[1:])
    ok = report["photos_ok"]
    return f"""<!doctype html><html lang="ar" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width"><title>فحص جلسة التصوير</title><style>
body{{font:16px/1.7 "Segoe UI",Tahoma,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1rem;
color:#1c2321;background:#fff}}table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #d5dad7;padding:.4rem;text-align:start;vertical-align:top}}
.verdict{{font-size:1.4rem;font-weight:700;color:{"#17633f" if ok else "#a3301c"}}}
.bad td:last-child{{color:#a3301c}}</style>
<h1>فحص جلسة التصوير</h1><p class="verdict">{summary_lines(report)[0]}</p><ul>{items}</ul>
<table><tr><th>الصورة</th><th>الرقم والدورة</th><th>النتيجة</th></tr>{"".join(rows)}</table>
<p>يفحص هذا التقرير صلاحية الصور والقياسات فقط. لا يقيس جودة المجسم.</p></html>
"""


def write(report: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=False)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    (out / "report.json").write_text(text + "\n", "utf-8")
    (out / "report.html").write_text(page(report), "utf-8")
