"""Engines the product offers, the measurements of a build and the geometry check result."""

import json
import math
import re
import shutil
import subprocess
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version

from backend import engine_catalog

ROOT = engine_catalog.ROOT
CONFIG = ROOT / "configs" / "product-engines.json"
FORMAT = "menuar.product-engines.v1"
CHECK_FORMAT = "menuar.geometry-check.v1"
BASE_PACKAGES = ("pycolmap", "numpy", "scipy", "opencv-python-headless", "scikit-image", "pillow")
# An engine with "walk" takes one ordered series from a slow walk around the dish.
# A hundred at most: the engines sort their inputs by names of two digits.
MOST_PHOTOS, MOST_WALK = 24, 100
CODE = re.compile(r"[a-z][a-z0-9_]{0,63}")


def load(path=CONFIG, catalog=None):
    data = json.loads(path.read_text("utf-8"))
    catalog = catalog or engine_catalog.load()
    engines = data["engines"]
    if data.get("format") != FORMAT or data["default"] not in engines:
        raise ValueError("Invalid product engine list")
    for ident, item in engines.items():
        low, best, rounds = item["minimumPhotos"], item["recommendedPhotos"], item["rounds"]
        walk = item.setdefault("walk", None)
        item.setdefault("sizeCard", None)
        # How many a build takes after the person added photos to an earlier capture.
        most = item.setdefault("maximumPhotos", best)
        limit = MOST_WALK if walk else MOST_PHOTOS
        if ident not in catalog or not 4 <= low <= best <= most <= limit:
            raise ValueError(f"Invalid product engine {ident}")
        if walk and not (walk["secondsBetweenPhotos"] > 0 and 640 <= walk["longestSide"] <= 1600):
            raise ValueError(f"Invalid walk of {ident}")
        if rounds is not None and (sum(rounds) != best or low != best or most != best):
            raise ValueError(f"The rounds of {ident} do not match its photo count")
    return data["default"], engines, catalog


def load_checker(path=CONFIG, name="checker", module="ai.geometry_check"):
    """The commit and files of the geometry check. To change the check, pin a new commit.

    ``experimentalChecker`` has a ``module`` of its own. Its result never decides anything.
    """
    checker = json.loads(path.read_text("utf-8")).get(name)
    if checker is None and name != "checker":
        return None
    module = checker.setdefault("module", module)
    names = checker["sources"]
    if (
        not engine_catalog.COMMIT.fullmatch(checker["commit"])
        or module.replace(".", "/") + ".py" not in names
        or len(set(names)) != len(names)
        or not all(engine_catalog.SOURCE.fullmatch(name) for name in names)
    ):
        raise ValueError("Invalid geometry checker")
    return checker


DEFAULT, PRODUCT, CATALOG = load()
CHECKER = load_checker()
TRIAL_CHECKER = load_checker(name="experimentalChecker")
ENGINES = tuple(PRODUCT)


@lru_cache
def problems(ident):
    """Why this computer cannot run the engine. Empty means ready."""
    engine, found = CATALOG[ident], []
    if shutil.which("git") is None:
        return ("git_missing",)
    for commit, reason in (
        (engine.commit, "revision_missing"),
        (CHECKER["commit"], "checker_missing"),
    ):
        pinned = subprocess.run(
            ["git", "cat-file", "-e", commit + "^{commit}"], cwd=ROOT, capture_output=True
        )
        if pinned.returncode:
            found.append(reason)
    for name in dict.fromkeys((*BASE_PACKAGES, *engine.packages)):
        try:
            version(name)
        except PackageNotFoundError:
            found.append("package_missing:" + name)
    return tuple(found)


def describe(ident):
    engine, item = CATALOG[ident], PRODUCT[ident]
    missing = problems(ident)
    return dict(
        id=ident,
        version=ident.rpartition("-")[2],
        displayName=engine.title,
        summary=engine.summary,
        capabilities=item["capabilities"],
        minimumPhotos=item["minimumPhotos"],
        recommendedPhotos=item["recommendedPhotos"],
        maximumPhotos=item["maximumPhotos"],
        rounds=item["rounds"],
        walk=item["walk"],
        sizeCard=item["sizeCard"],
        captureRequirements=item["captureRequirements"],
        availability=dict(available=not missing, reasons=list(missing)),
        hardware=item["hardware"],
        limitations=engine.limits,
        timeoutSeconds=engine.timeout_seconds,
        default=ident == DEFAULT,
    )


def number(value):
    good = type(value) in (int, float) and math.isfinite(value)
    return value if good else None


def codes(value):
    if not isinstance(value, list):
        return []
    return [x for x in value[:20] if isinstance(x, str) and CODE.fullmatch(x)]


def unverified(reason):
    return dict(
        status="unverified",
        reason=reason,
        reasons=[reason],
        warnings=[],
        checks=[],
        metrics={},
        checker=None,
        seconds=None,
    )


def verification(report, exit_code, glb_sha256):
    """The stored result of ai.geometry_check. Anything unexpected counts as unverified."""
    status = {0: "passed", 2: "failed", 3: "unverified"}.get(exit_code)
    if (
        status is None
        or not isinstance(report, dict)
        or report.get("format") != CHECK_FORMAT
        or report.get("status") != status
        or (status != "unverified" and report.get("glb_sha256") != glb_sha256)
    ):
        return unverified("check_error")
    reasons = codes(report.get("reasons"))
    reason = next(iter(codes([report.get("reason")])), None)
    if (status == "passed") != (reason is None and not reasons):
        return unverified("check_error")
    checks = []
    for item in report.get("checks") or []:
        if isinstance(item, dict) and codes([item.get("id")]) and len(checks) < 40:
            state = item.get("status")
            checks.append(
                dict(
                    id=item["id"],
                    status=state if state in ("passed", "failed", "warning") else "unknown",
                    value=number(item.get("value")),
                    limit=number(item.get("limit")),
                )
            )
    if status == "passed" and any(item["status"] == "failed" for item in checks):
        return unverified("check_error")
    metrics = report.get("metrics")
    return dict(
        status=status,
        reason=reason or next(iter(reasons), None),
        reasons=reasons,
        warnings=codes(report.get("warnings")),
        checks=checks,
        metrics={
            key: number(value)
            for key, value in list((metrics if isinstance(metrics, dict) else {}).items())[:40]
            if CODE.fullmatch(key)
        },
        checker=str(report.get("checker") or report.get("version") or "")[:80] or None,
        seconds=number(report.get("seconds")),
    )


def verification_of(model):
    """Models from before the check have no result, so nobody can rely on them."""
    return model.get("verification") or unverified("not_checked")


def diagnostics(trial, check, photos, waited):
    """Measured values only. None means that the engine did not report it."""
    metrics, used, seen = (
        trial.get("metrics") or {},
        trial.get("resources") or {},
        (check or {}).get("metrics", {}),
    )

    def first(*values):
        return next((v for v in map(number, values) if v is not None), None)

    return dict(
        inputPhotos=photos,
        registeredPhotos=first(seen.get("registered_cameras"), metrics.get("registered")),
        reprojectionErrorPx=first(seen.get("reprojection_px"), metrics.get("mean_reprojection_px")),
        sparsePoints=first(seen.get("sparse_points"), metrics.get("sparse_points")),
        foregroundPoints=first(seen.get("foreground_points")),
        triangles=first(metrics.get("triangles"), seen.get("triangles")),
        waitSeconds=waited,
        engineSeconds=first(used.get("wall_seconds"), trial.get("seconds")),
        cpuSeconds=first(used.get("cpu_seconds")),
        peakMemoryBytes=first(used.get("peak_rss_bytes")),
        verification=(check or {}).get("status"),
        warnings=(check or {}).get("warnings", []),
    )
