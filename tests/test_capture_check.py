"""Food outline, photo quality, limits and defect evidence on drawn scenes with known answers."""

import importlib.util
import unittest

import numpy as np

READY = all(importlib.util.find_spec(n) for n in ("cv2", "scipy", "skimage", "pydantic"))
if READY:
    import cv2

    from ai import capture_check, capture_limits, food_view, model_evidence
    from capture import sheet
    from integration.e06 import contract

SIZE = (720, 1280)
K = np.array([[900.0, 0, 360], [0, 900.0, 640], [0, 0, 1]])
PX = 4  # drawn pixels a millimetre
BOX = (-60, 50, -40, 40)  # the drawn food on the sheet: x from, x to, y from, y to


def camera(azimuth, elevation, distance, aim=(0.0, 0.0, 0.0)):
    a, e = np.radians([azimuth, elevation])
    aim = np.array(aim)
    centre = aim + distance * np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])
    forward = (aim - centre) / distance
    right = np.cross(forward, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    R = np.stack([right, np.cross(forward, right), forward])
    return R, -R @ centre


def draw_page():
    """The printed sheet on a wooden table, a shadow and the food, seen from straight above."""
    table = 200
    w, h = int((sheet.WIDTH + 2 * table) * PX), int((sheet.HEIGHT + 2 * table) * PX)
    image = np.full((h, w, 3), (70, 120, 180), np.uint8)

    def at(x, y):
        return round((x + sheet.WIDTH / 2 + table) * PX), round((sheet.HEIGHT / 2 + table - y) * PX)

    def fill(x0, x1, y0, y1, colour):
        cv2.rectangle(image, at(x0, y1), at(x1, y0), colour, -1)

    fill(-sheet.WIDTH / 2, sheet.WIDTH / 2, -sheet.HEIGHT / 2, sheet.HEIGHT / 2, (235, 238, 240))
    book = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, sheet.DICTIONARY))
    side = int(sheet.MARKER_MM * PX)
    for ident in sheet.CENTRES:
        if ident != sheet.CENTRE_ID:
            x, y = at(*sheet.corners(ident)[0])
            marker = cv2.aruco.generateImageMarker(book, ident, side)
            image[y : y + side, x : x + side] = marker[..., None]
    fill(-75, 50, -55, 40, (92, 98, 105))  # a shadow beside the food: dark, hardly any colour
    fill(*BOX, (40, 90, 170))
    return image


def photo(page, pose):
    """The drawn page through a camera; everything lies flat on the sheet."""
    R, t = pose
    H = K @ np.column_stack([R[:, 0], R[:, 1], t])
    h, w = page.shape[:2]
    to_mm = np.array([[1 / PX, 0, -w / 2 / PX], [0, -1 / PX, h / 2 / PX], [0, 0, 1]])
    return cv2.warpPerspective(page, H @ to_mm, SIZE, flags=cv2.INTER_AREA)


def truth(pose):
    R, t = pose
    x0, x1, y0, y1 = BOX
    flat = np.array([[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]], float)
    uv = (flat @ R.T + t) @ K.T
    mask = np.zeros(SIZE[::-1], np.uint8)
    cv2.fillConvexPoly(mask, np.round(uv[:, :2] / uv[:, 2:]).astype(np.int32), 1)
    return mask > 0


def jpeg(image):
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def check(image, **more):
    got = capture_check.observe(jpeg(image), "p1", "dish", now=1, **more)
    contract.FrameQuality.model_validate(got["frameQuality"])
    if got["foodObservation"]:
        contract.FoodObservation.model_validate(got["foodObservation"])
    return got


def cube(lost=0):
    v = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
    f = np.array(
        [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1]]
        + [[2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    )
    return v, f[lost:]


def near(got, want, off=1e-6):
    return np.allclose(got, want, rtol=0, atol=off)


@unittest.skipUnless(READY, "install the engines profile")
class CaptureCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = draw_page()

    def test_outline_without_shadow_and_table(self):
        for azimuth in (-90, 20, 140):
            pose = camera(azimuth, 55, 420)
            image = photo(self.page, pose)
            view = food_view.find(image, sheet.detect(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)))
            want = truth(pose)
            assert view.method == "sheet" and view.confidence > 0.8
            assert (view.mask & want).sum() / (view.mask | want).sum() > 0.93

    def test_a_whole_photo_is_accepted_and_placed(self):
        pose = camera(-90, 60, 420)
        got = check(photo(self.page, pose), pose=pose, K=K, sheet_required=True)
        assert got["frameQuality"]["accepted"] and got["frameQuality"]["clipping"] is False
        assert near(got["foodObservation"]["center"], [-5, 0, 0], 4)
        assert got["foodObservation"]["visibleComponents"] is None

    def test_cut_off_food_is_refused_unless_it_is_a_close_up(self):
        image = photo(self.page, camera(-90, 60, 420, aim=(140, 0, 0)))
        whole = check(image)["frameQuality"]
        assert whole["rejectionReasons"] == ["food_cut_off"] and whole["clipping"] is True
        close = check(image, capture_type="close_up")["frameQuality"]
        assert close["accepted"] and close["captureType"] == "close_up"

    def test_an_unsure_outline_never_claims_a_whole_food(self):
        image = np.full((1280, 720, 3), 200, np.uint8)
        cv2.circle(image, (360, 640), 180, (40, 90, 170), -1)
        noise = np.random.default_rng(0).normal(0, 6, image.shape)
        image = np.clip(image + noise, 0, 255).astype(np.uint8)
        quality = check(image)["frameQuality"]
        assert quality["clipping"] is None and quality["accepted"]
        missing = check(image, sheet_required=True)["frameQuality"]
        assert missing["rejectionReasons"] == ["sheet_not_visible"]

    def test_technical_refusals(self):
        image = photo(self.page, camera(-90, 60, 420))
        assert (
            "too_dark" in check((image * 0.05).astype(np.uint8))["frameQuality"]["rejectionReasons"]
        )
        soft = cv2.GaussianBlur(image, (0, 0), 14)
        assert "blurred" in check(soft)["frameQuality"]["rejectionReasons"]
        small = cv2.resize(image, (270, 480), interpolation=cv2.INTER_AREA)
        assert "resolution_too_low" in check(small)["frameQuality"]["rejectionReasons"]
        assert "duplicate_photo" in check(image, repeat=True)["frameQuality"]["rejectionReasons"]
        broken = capture_check.observe(b"no photo", "p1", "dish")
        assert broken["frameQuality"]["rejectionReasons"] == ["unreadable_photo"]
        assert broken["foodObservation"] is None

    def test_limits_match_the_product(self):
        from backend import product_quality as quality

        for name in ("DARK", "BRIGHT", "BLURRED", "SOFT"):
            assert getattr(capture_check, name) == getattr(quality, name)

    def test_size_on_the_sheet_and_distance_limits(self):
        poses = [camera(a, 40, 420) for a in range(0, 360, 30)]
        seen = [food_view.Seen(truth(p), *p, K, np.zeros(5)) for p in poses]
        found = food_view.solid(seen, step=2)
        assert near(found["length_mm"], 110, 5)
        assert near(found["width_mm"], 80, 5)
        assert near(found["centre_mm"], [-5, 0, 0], 3)
        assert food_view.solid(seen[:2])["knowledge"] == "unknown"
        limits = capture_limits.limits(SIZE, K, food=found, now=1)
        contract.PhysicalConstraints.model_validate(limits)
        low = limits["distanceLimits"]["low"]
        for azimuth in range(0, 360, 45):
            pose = camera(azimuth, 45, low, aim=found["centre_mm"])
            assert not food_view.cut_off(truth(pose))["clipped"]

    def test_the_centre_of_a_slice_does_not_depend_on_the_grid(self):
        corners = np.array([[-95, 40, 0], [-20, -90, 0], [70, 60, 0]], float)

        def outline(pose):
            uv = (corners @ pose[0].T + pose[1]) @ K.T
            mask = np.zeros(SIZE[::-1], np.uint8)
            cv2.fillConvexPoly(mask, np.round(uv[:, :2] / uv[:, 2:]).astype(np.int32), 1)
            return mask > 0

        poses = [camera(a, 55, 420) for a in range(0, 360, 30)]
        seen = [food_view.Seen(outline(p), *p, K, np.zeros(5)) for p in poses]
        found = [food_view.solid(seen, step=step) for step in (4, 5, 6)]
        whole = food_view.solid(seen, step=5, points=True)
        skin = whole.pop("points_mm")
        assert whole == found[1]
        assert skin.shape[1] == 3 and skin[:, 2].min() == 0
        assert skin[:, 2].max() == whole["height_mm_at_most"]
        assert np.linalg.norm(skin[:, :2] - whole["centre_mm"][:2], axis=1).max() <= (
            whole["reach_mm"] + 0.1
        )
        for size in found:
            assert near(size["centre_mm"], found[0]["centre_mm"], 5)
            far = np.linalg.norm(corners - size["centre_mm"], axis=1).max()
            assert far <= size["reach_mm"] + 3
            low = capture_limits.limits(SIZE, K, food=size, now=1)["distanceLimits"]["low"]
            for azimuth in range(0, 360, 45):
                pose = camera(azimuth, 45, low, aim=size["centre_mm"])
                assert not food_view.cut_off(outline(pose))["clipped"]

    def test_unknown_food_gives_no_distance(self):
        limits = capture_limits.limits(SIZE, K, now=1)
        assert limits["distanceLimits"] is None and limits["detectedObstacles"] is None

    def test_surface_defects(self):
        facts, defects = model_evidence.surface(*cube())
        assert facts["openEdges"] == facts["nonManifoldEdges"] == 0 and not defects
        facts, defects = model_evidence.surface(*cube(lost=2))
        assert facts["holes"] == 1 and defects[0]["kind"] == "hole"
        assert near(defects[0]["location"], [0, 0.5, 0.5])
        v, f = cube()
        facts, defects = model_evidence.surface(
            np.concatenate([v, v * 0.2 + 3]), np.concatenate([f, f + 8])
        )
        assert facts["parts"] == 2 and [d["kind"] for d in defects] == ["separate_part"]

    def test_silhouette_defects_have_a_place(self):
        from ai.geometry_check import Camera

        verts, faces = cube()
        verts = (verts - 0.5) * 60
        seen = []
        for azimuth in (0, 90, 180, 270):
            R, t = camera(azimuth, 30, 400)
            lens = Camera(str(azimuth), np.zeros((1280, 720, 3), np.uint8), K, R, t)
            food = verts * [1, 1, 2] + [0, 0, 30]  # the real food is twice as tall
            from ai.geometry_check import silhouette

            seen.append(model_evidence.Witness(lens, silhouette(lens, food, faces)))
        facts, defects = model_evidence.silhouettes(verts, faces, seen, np.eye(4))
        assert facts["foodCoveredMedian"] < 0.8 and facts["modelBeyondFoodHighest"] == 0
        assert {d["kind"] for d in defects} == {"food_missing"}
        for found in defects:
            contract.Defect.model_validate(found)
        assert model_evidence.silhouettes(verts, faces, [], np.eye(4)) == (
            {"photosCompared": 0.0},
            [],
        )

    def test_marker_reference_finds_the_cameras_again(self):
        from evaluation.product import marker_reference as reference

        rng = np.random.default_rng(1)
        source = np.concatenate([np.c_[sheet.corners(m), np.zeros(4)] for m in range(1, 13)])
        turn = np.linalg.qr(rng.normal(size=(3, 3)))[0]
        turn *= np.sign(np.linalg.det(turn))
        target = 0.03 * source @ turn.T + [1, 2, 3]
        target[:4] += 0.5  # one curled marker
        scale, R, shift, use = reference.robust(target, source, 2.0)
        assert near(scale, 1 / 0.03) and use.sum() == 44
        assert near(scale * target[4:] @ R.T + shift, source[4:], 1e-6)
        point = np.array([3.0, 4, 50])
        centres = rng.normal(size=(4, 3))
        rays = [(c, (point - c) / np.linalg.norm(point - c)) for c in centres]
        assert near(reference.triangulate(rays), point)

    def test_single_photo_pose_matches_the_drawn_camera(self):
        from evaluation.product.marker_poses import pose_of, turn_between
        from evaluation.product.marker_reference import raw_markers

        R, t = camera(-60, 50, 430)
        found = raw_markers(cv2.cvtColor(photo(self.page, (R, t)), cv2.COLOR_BGR2GRAY))
        board = np.concatenate([np.c_[sheet.corners(m), np.zeros(4)] for m in found])
        made = pose_of(board, np.concatenate(list(found.values())), K, np.zeros(5))
        assert turn_between(made[0], R) < 0.5
        assert near(-made[0].T @ made[1], -R.T @ t, 4)


if __name__ == "__main__":
    unittest.main()
