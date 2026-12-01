"""Public labels, audience route catalog and available workspace capabilities."""

from dataclasses import dataclass
from enum import StrEnum


class Platform(StrEnum):
    RESEARCH = "research"
    RESTAURANT = "restaurant"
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
    public: bool = False
    administrator: bool = False


CATALOG: dict[Platform, tuple[tuple[str, tuple[Page, ...]], ...]] = {
    Platform.RESEARCH: (
        (
            "Workspace",
            (
                Page(
                    "",
                    "Home",
                    "Explore the MenuAR AI research workspace and its verified development capabilities.",
                    public=True,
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
                    public=True,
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
                    public=True,
                ),
                Page(
                    "experiments",
                    "Experiments",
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
    Platform.RESTAURANT: (
        (
            "Restaurant operations",
            (
                Page(
                    "",
                    "Restaurant Dashboard",
                    "See the development records and planned workflows for your restaurant scope.",
                    State.AVAILABLE,
                ),
                Page(
                    "menus",
                    "Menu and Dish Management",
                    "Menu editing, dish pricing and item management are planned.",
                    State.UNAVAILABLE,
                ),
                Page(
                    "capture",
                    "Capture",
                    "Look up your restaurant’s capture sessions and intake status. Assisted capture and reconstruction are unavailable.",
                    State.AVAILABLE,
                    "session",
                ),
                Page(
                    "reviews",
                    "Review and Publication",
                    "Review, approval and publication require authorized releases. These actions are unavailable.",
                    State.UNAVAILABLE,
                ),
            ),
        ),
        (
            "Customer experience",
            (
                Page(
                    "publications",
                    "Digital Menu and QR",
                    "Customer menus and QR grants require an approved, published menu. They are unavailable.",
                    State.UNAVAILABLE,
                ),
                Page(
                    "ar",
                    "Customer 3D and AR",
                    "Customer viewing requires a published dish and supported assets. It is unavailable.",
                    State.UNAVAILABLE,
                ),
                Page(
                    "orders",
                    "Orders",
                    "Order intake and checkout are future supporting capabilities.",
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
                    "Track the current foundation, inspect scoped records and find the work that still needs review.",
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
                    "Training",
                    "Stage 06 provides local synthetic CPU fit and checkpoint recovery. The browser has no training or resume control.",
                ),
                Page(
                    "experiments",
                    "Experiments",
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
                    "Check local service readiness. Operational telemetry, alerting and uptime history are unavailable.",
                    State.AVAILABLE,
                ),
                Page(
                    "costs",
                    "Costs",
                    "No cost metering source is connected. Cost estimates and budget controls are unavailable.",
                    State.UNAVAILABLE,
                ),
                Page(
                    "docs",
                    "Documentation",
                    "Open the governing requirements, architecture and verification records used by this workspace.",
                    State.AVAILABLE,
                ),
                Page(
                    "admin",
                    "Security & Administration",
                    "Review the current audience and role. Account changes, secret management and policy editing are unavailable.",
                    State.AVAILABLE,
                    administrator=True,
                ),
                Page(
                    "backup",
                    "Backup & Recovery",
                    "Archive custody, independent restoration acceptance and separate physical backup remain open. Browser operations are unavailable.",
                    administrator=True,
                ),
            ),
        ),
    ),
}

PLATFORM_LABELS = {
    Platform.RESEARCH: "Research & AI Platform",
    Platform.RESTAURANT: "Restaurant Platform",
    Platform.CONTROL: "Master Control Center",
}

AUDIENCE = {
    Platform.RESEARCH: ("research", "development"),
    Platform.RESTAURANT: ("restaurant", "restaurant"),
    Platform.CONTROL: ("control", "administration"),
}

RECORD_LABELS = {
    "session": "Session",
    "model": "Model",
    "configuration": "Configuration",
    "job": "Job",
    "result": "Result",
}

CUSTOMER_MENU = Page(
    "",
    "Digital Menu and QR",
    "Customer menus require approved publication. No published menu is available from this development view.",
    State.UNAVAILABLE,
    public=True,
)
CUSTOMER_AR = Page(
    "ar",
    "Customer 3D and AR",
    "This view requires a published dish, verified device assets and a web 3D fallback. It is currently unavailable.",
    State.UNAVAILABLE,
    public=True,
)
CUSTOMER_ORDERS = Page(
    "orders",
    "Orders",
    "Ordering is a future supporting capability.",
    State.UNAVAILABLE,
    public=True,
)
QR_RELEASE = Page(
    "ar",
    "AR and QR Release",
    "Reviewed level and result QR releases are currently unavailable.",
    State.UNAVAILABLE,
    public=True,
)


def pages(platform: Platform) -> dict[str, Page]:
    return {page.slug: page for _, group in CATALOG[platform] for page in group}


def platform_root(platform: Platform, tenant: str | None = None) -> str:
    if platform is Platform.RESTAURANT:
        return f"/restaurants/{tenant}" if tenant else "/restaurants"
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
