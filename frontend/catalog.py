"""Labels, scoped route catalog and available local workspace capabilities."""

from dataclasses import dataclass
from enum import StrEnum


class Platform(StrEnum):
    RESEARCH = "research"
    CONTROL = "control"


class State(StrEnum):
    AVAILABLE = "Available"
    FOUNDATION = "Foundation"
    UNAVAILABLE = "Unavailable"


@dataclass(frozen=True, slots=True)
class Page:
    slug: str
    title: str
    summary: str
    state: State = State.FOUNDATION
    record: str | None = None


CATALOG: dict[Platform, tuple[tuple[str, tuple[Page, ...]], ...]] = {
    Platform.RESEARCH: (
        (
            "Workspace",
            (
                Page(
                    "",
                    "Home",
                    "Explore the MenuAR AI research workspace and its verified development capabilities.",
                ),
                Page(
                    "studio",
                    "AI Studio",
                    "Look up an authorized capture session. Reconstruction, capture guidance and scale estimates are unavailable.",
                    State.AVAILABLE,
                    "session",
                ),
                Page(
                    "evolution",
                    "AI Evolution",
                    "Future model versions will retain their training, evaluation and release history. Reviewed model releases are unavailable.",
                ),
                Page(
                    "compare",
                    "Model Comparison",
                    "Future comparisons will use equivalent inputs and pinned baselines. Live model comparisons are unavailable.",
                    State.UNAVAILABLE,
                ),
            ),
        ),
        (
            "Research",
            (
                Page(
                    "research",
                    "Research",
                    "Study food-aware next-best-view decisions and learned metric scale under controlled evidence.",
                ),
                Page(
                    "experiments",
                    "Experiments & Evaluation",
                    "Stage 06 runs a bounded synthetic scalar experiment locally. Experiment reports and checkpoints have no browser read service yet.",
                ),
                Page(
                    "inspect",
                    "3D Inspector",
                    "Geometry, materials and dimensions require a verified reconstruction asset. Interactive inspection is unavailable.",
                    State.UNAVAILABLE,
                ),
                Page(
                    "ar",
                    "AR Viewer",
                    "True-scale device validation, downloadable AR assets and web 3D fallback are unavailable.",
                    State.UNAVAILABLE,
                ),
            ),
        ),
    ),
    Platform.CONTROL: (
        (
            "Workspace",
            (
                Page(
                    "",
                    "Project Overview",
                    "Review the scoped records and research foundations for the project-owned model.",
                    State.AVAILABLE,
                ),
                Page(
                    "sessions",
                    "Sessions",
                    "Read persisted capture and processing status for sessions in the current authorized control scope.",
                    State.AVAILABLE,
                    "session",
                ),
                Page(
                    "models",
                    "Model Registry",
                    "Inspect saved model metadata by ID. Registrations record development metadata and carry no reviewed promotion.",
                    State.AVAILABLE,
                    "model",
                ),
                Page(
                    "pipelines",
                    "Pipeline Management",
                    "Inspect persisted job metadata linked to a session, model and configuration. Pipeline editing and dispatch are unavailable.",
                    State.AVAILABLE,
                    "job",
                ),
                Page(
                    "configurations",
                    "Configurations",
                    "Look up the profile and revision of a scoped configuration. Editing and rollback are future reviewed workflows.",
                    State.AVAILABLE,
                    "configuration",
                ),
            ),
        ),
        (
            "Research and evidence",
            (
                Page(
                    "capture-scale",
                    "Capture & Scale",
                    "Capture and processing status are readable. Metric scale values and scientific confidence require research evidence.",
                    State.AVAILABLE,
                    "session",
                ),
                Page(
                    "quality",
                    "Quality & Evidence",
                    "Read a scoped result’s structural evidence status. Private evidence payloads and scientific verification stay outside this view.",
                    State.AVAILABLE,
                    "result",
                ),
                Page(
                    "datasets",
                    "Dataset Registry",
                    "The Stage 06 registry runs in scoped synthetic tooling. Cross-scope listings and Locked Test are unavailable here.",
                ),
                Page(
                    "rdls",
                    "RDLS Learning Center",
                    "Review planned intake, reference eligibility and supervised target boundaries. External material enters through governed manual exports; browser intake is unavailable.",
                ),
                Page(
                    "training",
                    "Training & Checkpoints",
                    "Stage 06 provides local synthetic CPU fit and checkpoint recovery. The browser has no training or resume control.",
                ),
                Page(
                    "experiments",
                    "Experiments & Evaluation",
                    "Approved experiment, checkpoint and evaluation projections require a future reader with explicit scope and provenance.",
                ),
                Page(
                    "evolution",
                    "AI Evolution",
                    "Model lineage will link registration, configuration, data, training and reviewed evaluations. Promotion and rollback remain unavailable.",
                ),
                Page(
                    "compare",
                    "Model Comparison",
                    "Future comparisons will pin inputs, baselines, metric definitions and resource observations. No comparable live runs are published here.",
                    State.UNAVAILABLE,
                ),
                Page(
                    "assets",
                    "3D & AR Assets",
                    "Read development result metadata and its evidence status. Interactive inspection, AR exports and physical verification are unavailable.",
                    State.AVAILABLE,
                    "result",
                ),
            ),
        ),
        (
            "Operations",
            (
                Page(
                    "infrastructure",
                    "Infrastructure",
                    "Check the local store and database readiness. Compute fleet and resource dashboards are future capabilities.",
                    State.AVAILABLE,
                ),
                Page(
                    "monitoring",
                    "Monitoring",
                    "Review local process measurements, owned job counts and recent scoped request outcomes.",
                    State.AVAILABLE,
                ),
                Page(
                    "costs",
                    "Costs",
                    "Paid execution is blocked. Actual costs are unknown. Offline estimates require an explicit duration, rate and currency.",
                    State.AVAILABLE,
                ),
                Page(
                    "docs",
                    "Documentation",
                    "Open the governing requirements, architecture and verification records used by this workspace.",
                    State.AVAILABLE,
                ),
                Page(
                    "security",
                    "Workspace Security",
                    "Review the local read-only workspace boundary and canonical scope rules.",
                    State.AVAILABLE,
                ),
                Page(
                    "backup",
                    "Backup & Recovery",
                    "Archive custody, independent restoration acceptance and separate physical backup remain open. Browser operations are unavailable.",
                ),
            ),
        ),
    ),
}

PLATFORM_LABELS = {
    Platform.RESEARCH: "Research & AI Platform",
    Platform.CONTROL: "Master Control Center",
}

AUDIENCE = {
    Platform.RESEARCH: ("research", "development"),
    Platform.CONTROL: ("control", "administration"),
}

RECORD_LABELS = {
    "session": "Session",
    "model": "Model",
    "configuration": "Configuration",
    "job": "Job",
    "result": "Result",
}


def pages(platform: Platform) -> dict[str, Page]:
    return {page.slug: page for _, group in CATALOG[platform] for page in group}


def platform_root(platform: Platform) -> str:
    return "/ai" if platform is Platform.RESEARCH else "/control"


PLANNED_FIELDS = {
    "datasets": (
        "Dataset version and exact parent",
        "Source rights and declared split",
        "Reference eligibility and provenance",
    ),
    "rdls": (
        "Manual result and original provenance",
        "Reference pairing and uncertainty",
        "Task target, mask and review status",
    ),
    "training": (
        "Model, dataset, code and configuration pins",
        "Attempt and resource evidence",
        "Checkpoint and resume lineage",
    ),
    "experiments": (
        "Protocol, run and evaluation report",
        "Failure and missing-evidence notes",
        "Reviewer and evidence references",
    ),
    "compare": (
        "Pinned evaluation inputs",
        "Matched baseline and metric definitions",
        "Measured resource and uncertainty evidence",
    ),
    "evolution": (
        "Version and derivation history",
        "Evidence and recorded acceptance",
        "Reviewed promotion and rollback target",
    ),
}
