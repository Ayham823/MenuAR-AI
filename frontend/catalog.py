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
            "Research & AI",
            (
                Page(
                    "",
                    "Home",
                    "Latest saved results, recent sessions and a quick start for a new experiment.",
                ),
                Page(
                    "studio",
                    "AI Studio",
                    "Capture food photos, analyse overlap, follow the next-view request and open "
                    "progressive reconstruction from one screen. Real-food surfaces and physical "
                    "scale remain unavailable.",
                    State.AVAILABLE,
                    "session",
                ),
                Page(
                    "3d-ar",
                    "3D & AR",
                    "Interactive viewers for saved studies, geometry, confidence and AR status. A "
                    "verified food mesh, materials and true-scale AR are not available yet.",
                ),
                Page(
                    "qr",
                    "QR & Sharing",
                    "A QR code for each saved level and result, for viewing on a phone over an "
                    "opt-in local share. Sharing is off by default and private results are never "
                    "published.",
                ),
                Page(
                    "compare",
                    "Compare",
                    "Compare two saved levels side by side from recorded values, with evidence "
                    "class warnings, and review the synthetic baseline comparison.",
                    State.AVAILABLE,
                ),
                Page(
                    "evolution",
                    "AI Evolution",
                    "Every preserved development level and experiment with its commit, evidence "
                    "class, saved results and reproduction command. Reviewed model releases are "
                    "unavailable.",
                    State.AVAILABLE,
                ),
                Page(
                    "research",
                    "Research",
                    "Research priorities, the eight engines, algorithms tried, experiments and "
                    "scientific evaluation evidence.",
                    State.AVAILABLE,
                ),
            ),
        ),
    ),
    Platform.CONTROL: (
        (
            "Overview",
            (
                Page(
                    "",
                    "Overview",
                    "Review the scoped records and research foundations for the project-owned model.",
                    State.AVAILABLE,
                ),
                Page(
                    "roadmap",
                    "Stages & Gates",
                    "Track the 35 stages, seven gates and eight engines with their recorded status and linked evidence.",
                    State.AVAILABLE,
                ),
            ),
        ),
        (
            "AI Engines",
            (
                Page(
                    "engines",
                    "AI Engines",
                    "The eight engines with their real state, saved evidence and an interactive pipeline diagram.",
                    State.AVAILABLE,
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
            "Data Center",
            (
                Page(
                    "datasets",
                    "Dataset Registry",
                    "Review the authorized synthetic dataset revision and partition counts. Locked Test remains under separate custody.",
                ),
                Page(
                    "sessions",
                    "Sessions",
                    "Read persisted capture and processing status for sessions in the current authorized control scope.",
                    State.AVAILABLE,
                    "session",
                ),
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
                    "assets",
                    "3D & AR Assets",
                    "Read development result metadata and its evidence status. Interactive inspection, AR exports and physical verification are unavailable.",
                    State.AVAILABLE,
                    "result",
                ),
            ),
        ),
        (
            "Learning Center",
            (
                Page(
                    "training",
                    "Training & Checkpoints",
                    "Stage 06 provides local synthetic CPU fit and checkpoint recovery. The browser has no training or resume control.",
                ),
                Page(
                    "rdls",
                    "RDLS",
                    "Review planned intake, reference eligibility and supervised target boundaries. External material enters through governed manual exports; browser intake is unavailable.",
                ),
                Page(
                    "faar",
                    "FAAR",
                    "Supporting research on failure-aware adaptive retraining. Not in active development; earlier research and saved results stay available.",
                ),
                Page(
                    "evolution",
                    "Versions & Levels",
                    "Review preserved development levels with commit, evidence class, saved results and reproduction command. Model promotion and rollback remain unavailable.",
                    State.AVAILABLE,
                ),
            ),
        ),
        (
            "Experiments",
            (
                Page(
                    "experiments",
                    "Experiments & Evaluation",
                    "Review the authorized synthetic evaluation summary when the local fixture enables projection.",
                ),
                Page(
                    "compare",
                    "Model Comparison",
                    "Review the authorized synthetic identity baseline comparison. Live model comparisons remain unavailable.",
                    State.UNAVAILABLE,
                ),
            ),
        ),
        (
            "System",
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
                    "security",
                    "Workspace Security",
                    "Review the local read-only workspace boundary and canonical scope rules.",
                    State.AVAILABLE,
                ),
                Page(
                    "costs",
                    "Costs",
                    "Paid execution is blocked. Actual costs are unknown. Offline estimates require an explicit duration, rate and currency.",
                    State.AVAILABLE,
                ),
                Page(
                    "backup",
                    "Backup & Recovery",
                    "Review local storage and check an authored recovery package before uploading or restoring it.",
                ),
                Page(
                    "docs",
                    "Documentation",
                    "Open the governing requirements, architecture and verification records used by this workspace.",
                    State.AVAILABLE,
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


# Earlier Research & AI addresses keep working and open the page that now holds them.
RESEARCH_ALIASES = {"inspect": "3d-ar", "ar": "3d-ar", "experiments": "research"}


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
