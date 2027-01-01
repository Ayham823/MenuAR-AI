"""Measurements of one uploaded photo. What a single photo cannot show stays unknown.

The sharpness limits come from 171 frames of 19 licensed uCO3D hamburger clips, 640 px wide: real
frames measured 3 to 811, and the same frames with a Gaussian blur of 4 px at most 1.9. Light
motion blur overlaps with real frames of smooth food and is not detected.
"""

from io import BytesIO

VERSION = "photo-quality-v1"
BLURRED = 2.5
SOFT = 8.0
# Around a turning plate the background holds still, so little movement alone is not a repeat.
# Different views that barely moved kept at most 0.57 of their points, repeated ones at least 0.73.
SAME_VIEW = 0.65
# On a slow walk neighbours are close: standing still measured at most 0.0026, steps from 0.0043.
STANDING = 0.003
DARK, BRIGHT = 20, 240
HIGHLIGHT = 250
MANY_HIGHLIGHTS = 0.02
UNKNOWN = ("cameraPose", "distance", "elevation", "spatialCoverage", "missingViewpoints")


def working(jpeg):
    """The 640 px grey copy, or None where OpenCV is not installed."""
    try:
        import cv2
        import numpy as np

        from ai.frame_selection import working_copy
    except ImportError:
        return None
    image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    return None if image is None else working_copy(image)


def measure(jpeg, mean, contrast):
    """Sharpness and light of a photo. `mean` and `contrast` use the full picture."""
    result = dict(
        version=VERSION,
        brightness=round(mean, 2),
        contrast=round(contrast, 2),
        sharpness=None,
        highlightShare=None,
        movement=None,
        overlap=None,
        light="bad" if not DARK <= mean <= BRIGHT else "warn" if not 45 <= mean <= 215 else "ok",
        focus="unknown",
        reflections="unknown",
        unknown=list(UNKNOWN),
    )
    grey = working(jpeg)
    if grey is not None:
        from ai.frame_selection import sharpness

        value = sharpness(grey)
        share = float((grey >= HIGHLIGHT).mean())
        result.update(
            sharpness=round(value, 2),
            highlightShare=round(share, 4),
            focus="bad" if value < BLURRED else "warn" if value < SOFT else "ok",
            # A white plate looks the same as a reflection, so this is a hint and never a refusal.
            reflections="possible" if share > MANY_HIGHLIGHTS else "none_seen",
        )
    return result


def food_view(jpeg):
    """Whether the whole dish is in the photo. Only the printed sheet makes that measurable."""
    result = dict(state="unknown", markers=None, quality=None, food=None)
    try:
        import cv2
        import numpy as np

        from ai.capture_check import observe
        from capture import sheet
    except ImportError:
        return result
    grey = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    markers = sheet.detect(grey)
    result["markers"] = len(markers)
    if len(markers) >= 2:  # without the sheet the outline takes seconds and is often only a part
        found = observe(jpeg, "photo", "dish", markers=markers)
        cut = found["frameQuality"]["clipping"]
        state = "unknown" if cut is None else "cut_off" if cut else "whole"
        result.update(state=state, quality=found["frameQuality"], food=found["foodObservation"])
    return result


def compare(before, after, walk=False):
    """(movement, overlap, repeat) against an earlier photo. Movement None means not measurable."""
    first, second = working(before), working(after)
    if first is None or second is None:
        return None, None, False
    from ai.frame_selection import Limits, motion

    if first.shape != second.shape:
        return None, None, False
    moved, survived = motion(first, second)
    if survived < Limits().lost or moved == float("inf"):
        return None, round(survived, 3), False
    repeat = moved < (STANDING if walk else Limits().repeat) and survived >= SAME_VIEW
    return round(moved, 5), round(survived, 3), repeat


def original(data):
    """(media type, bytes to keep). A photo with a stored location is not kept as sent."""
    from PIL import Image

    with Image.open(BytesIO(data)) as image:
        media = Image.MIME.get(image.format, "application/octet-stream")
        located = bool(image.getexif().get_ifd(0x8825))
    return media, None if located else data
