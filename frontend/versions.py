"""Engine versions that run on this computer: what each one does, its limits and its steps.

``backend.playground`` owns the list, the pinned commits and the source files. The text here follows
the documentation of those files at the pinned commits and states no result.
"""

from dataclasses import dataclass

from backend.playground import MASK, PROFILE, VERSIONS, sources

SPARSE = "Sparse points"
SURFACE = "Textured surface"


@dataclass(frozen=True, slots=True)
class Version:
    ident: str
    title: str
    output: str
    summary: str
    limits: str
    steps: tuple[tuple[str, str], ...]

    @property
    def commit(self) -> str:
        return VERSIONS[self.ident]

    @property
    def sources(self) -> list[str]:
        return sources(self.ident)


_POSES = (
    ("Find features", "SIFT, up to 2,048 per photo, one shared camera, on the CPU."),
    ("Match photos", "Every pair of photos is compared."),
    ("Estimate cameras", "Incremental mapping places the photos and triangulates points."),
)
_PACKAGE = ("Package", "GLB, USDZ and a manifest that pins both files by SHA-256.")
_SURFACE = (
    ("Camera poses", "The sparse recipe on one thread, then pinhole cameras."),
    ("Depth per photo", "Plane-sweep stereo with a check between views."),
    ("Surface", "Depth maps are fused only where the photos observed the food."),
)

KNOWN = {
    version.ident: version
    for version in (
        Version(
            "colmap-sparse-v1",
            "COLMAP sparse reconstruction v1",
            SPARSE,
            "Estimates the camera of each photo and a sparse point cloud of the dish.",
            "Points only, with no surface. Display scale and orientation are unverified.",
            (*_POSES, _PACKAGE),
        ),
        Version(
            "colmap-surface-v1",
            "Textured surface v1",
            SURFACE,
            "Builds a connected surface from the photos and textures it with them.",
            "Sides that no photo saw are closed straight down to the table. Size is display-only "
            "unless a printed marker is visible.",
            (
                *_SURFACE,
                ("Texture", "Each spot is coloured from the photos that see it best."),
                _PACKAGE,
            ),
        ),
        Version(
            "colmap-surface-v2",
            "Textured surface v2",
            SURFACE,
            "Surface v1 with closed holes, outline walls, and roughness and occlusion maps.",
            "Walls that no photo saw are invented geometry and stay counted. Roughness is a "
            "heuristic.",
            (
                *_SURFACE,
                ("Close holes", "Interior holes are closed and walls follow the outer edge only."),
                ("Texture and materials", "Photo texture, sky occlusion and estimated roughness."),
                _PACKAGE,
            ),
        ),
        Version(
            PROFILE,
            "Burger profile v1",
            SURFACE,
            "Turns the outline of one annotated photo into a rounded preview.",
            "Estimated from manual landmarks on photo 1. The rear repeats the front, and there "
            "are no camera poses and no measured size. AR placement is unverified.",
            (
                ("Read landmarks", "A reviewed outline that belongs to exactly one photo."),
                ("Shape", "The outline is turned into a closed, rounded form."),
                ("Texture", "The visible side is mapped and repeated on the unseen rear."),
                _PACKAGE,
            ),
        ),
        Version(
            MASK,
            "Food mask before sparse v1",
            SPARSE,
            "Masks the background first, then runs the sparse recipe on the food only.",
            "Points only. Pale food on a white plate is a known failure of the mask.",
            (
                ("Mask the food", "The plate is found first, then the food inside it."),
                *_POSES,
                _PACKAGE,
            ),
        ),
    )
}


def catalogue() -> list[Version]:
    """Every runnable version in the order the Playground lists them."""
    return [
        KNOWN.get(ident)
        or Version(ident, ident, "Unknown", "No description is recorded for this version.", "", ())
        for ident in VERSIONS
    ]


def title(ident: str) -> str:
    known = KNOWN.get(ident)
    return known.title if known else ident
