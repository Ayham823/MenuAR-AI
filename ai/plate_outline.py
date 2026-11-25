"""Plate polygons in the coordinates of the displayed, EXIF-oriented photograph."""
from PIL import Image, ImageDraw


REVIEW_TARGETS = ('food_only', 'food_and_plate', 'complete_meal')


def pixel_polygon(outline, size):
    if not isinstance(outline, list) or not 3 <= len(outline) <= 128:
        raise ValueError('Choose between 3 and 128 points around the plate')
    width, height = size
    points = []
    for pair in outline:
        if (not isinstance(pair, list) or len(pair) != 2
                or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in pair)):
            raise ValueError('Use normalized [x, y] coordinates between 0 and 1')
        points.append((round(pair[0] * (width - 1)), round(pair[1] * (height - 1))))
    area = sum(points[i-1][0] * y - points[i-1][1] * x for i, (x, y) in enumerate(points))
    if not area:
        raise ValueError('The outline must enclose part of the plate')
    return points


def include_plate(mask, outline):
    combined = mask.copy()
    ImageDraw.Draw(combined).polygon(pixel_polygon(outline, mask.size), fill=255)
    return combined


def target_polygons(outline, size):
    """Accept one outline or up to 16 separate regions in oriented coordinates."""
    if not isinstance(outline, list) or not outline or not isinstance(outline[0], list) or not outline[0]:
        raise ValueError('A reviewed target needs at least one outline')
    polygons = outline if isinstance(outline[0][0], list) else [outline]
    if len(polygons) > 16:
        raise ValueError('Use at most 16 separate regions')
    return [pixel_polygon(p, size) for p in polygons]


def reviewed_mask(size, outline):
    mask = Image.new('L', size, 0)
    draw = ImageDraw.Draw(mask)
    for polygon in target_polygons(outline, size):
        draw.polygon(polygon, fill=255)
    return mask
