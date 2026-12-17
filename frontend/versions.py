"""Runnable AI generation versions and where their private local runs are kept.

A version is a fixed recipe that a user can run on their own photos. Experiment records
L01–L14 in ``evaluation/levels.json`` are a separate history: they were matching, recovery
or reconstruction trials, not versions that can be started from the workspace.

To add a version, append one entry here and register its ``Generation`` store in
``app.state.generations`` under the same id. Pages, result links, comparison and the
"Generate with this version" button then work without other changes.
"""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class Version:
    ident: str
    title: str
    short: str
    changed: str
    recipe: str
    baseline: str | None = None
    status: str = "candidate"


VERSIONS: tuple[Version, ...] = (
    Version(
        "colmap-sparse-v1",
        "COLMAP sparse reconstruction v1",
        "v1",
        "First runnable version: full photos go straight to COLMAP. Photos are only rotated "
        "upright and resized to at most 1600 px; nothing is masked.",
        "PyCOLMAP 4.2.1 · exhaustive SIFT (2,048 features) · one shared camera · CPU · "
        "sparse points packaged as GLB and USDZ",
        status="reference",
    ),
    Version(
        "colmap-sparse-v2-foodmask",
        "COLMAP sparse reconstruction v2, food only",
        "v2",
        "Same engine settings as v1, pinned to one CPU thread so repeat runs are identical. "
        "Each photo gets a training-free mask that finds the plate first and marks anything on it "
        "that differs in colour as food. The full photos still link the cameras; afterwards, 3D "
        "points seen mostly outside the food are removed. On bread and broccoli every photo stayed "
        "linked and non-food detections fell from about 23% to 4–9%.",
        "v1 recipe with 1 thread · ai.food_mask plate-contrast-v1 masks (CPU, no weights) · "
        "post-reconstruction majority-vote filter keeps food points · GLB and USDZ",
        baseline="colmap-sparse-v1",
        status="candidate",
    ),
)
STATUS_TONES = {"reference": "good", "candidate": "warn", "retired": "neutral"}


def get(ident: str) -> Version | None:
    return next((version for version in VERSIONS if version.ident == ident), None)


def store(state, ident: str):
    """The local ``Generation`` store for a version, or None when generation is off."""
    stores = getattr(state, "generations", None) or {}
    if ident in stores:
        return stores[ident]
    if ident == VERSIONS[0].ident:
        return getattr(state, "generation", None)
    return None


def stores(state) -> dict:
    found = {}
    for version in VERSIONS:
        item = store(state, version.ident)
        if item is not None:
            found[version.ident] = item
    return found


def parse_run(ident: str) -> UUID | None:
    """``run-<hex>`` result id → run UUID."""
    if not ident.startswith("run-"):
        return None
    try:
        return UUID(hex=ident[4:])
    except ValueError:
        return None


def find_run(state, ident: str):
    """(version id, store, receipt) for a ``run-<hex>`` result id, or None."""
    run_id = parse_run(ident)
    if run_id is None:
        return None
    for version, item in stores(state).items():
        receipt = item.read(run_id)
        if receipt is not None:
            return version, item, receipt
    return None


def all_runs(state) -> list[tuple[str, dict]]:
    """(version id, receipt) for every saved local run, newest first."""
    runs = [
        (version, receipt) for version, item in stores(state).items() for receipt in item.recent()
    ]
    return sorted(runs, key=lambda pair: pair[1].get("created_at", ""), reverse=True)
