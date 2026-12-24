"""One navigation map for every page: groups, sections, tabs, addresses and access scope."""

from dataclasses import dataclass
from enum import StrEnum


class Platform(StrEnum):
    RESEARCH = "research"
    CONTROL = "control"


class State(StrEnum):
    AVAILABLE = "Available"
    FOUNDATION = "Foundation"
    UNAVAILABLE = "Unavailable"


def platform_root(platform: Platform) -> str:
    return "/ai" if platform is Platform.RESEARCH else "/control"


@dataclass(frozen=True, slots=True)
class Page:
    slug: str
    title: str
    summary: str
    state: State = State.AVAILABLE
    record: str | None = None
    platform: Platform = Platform.RESEARCH
    tab: str = ""
    address: str = ""
    # Earlier names and common words, so search still finds a page that moved.
    keywords: str = ""

    @property
    def path(self) -> str:
        return self.address or f"{platform_root(self.platform)}/{self.slug}".rstrip("/")

    @property
    def label(self) -> str:
        return self.tab or self.title


@dataclass(frozen=True, slots=True)
class Section:
    """One entry in the shared navigation; its pages are the tabs shown on each of them.

    A section may hold pages of both workspaces. Every page keeps its own address, read grant and
    context, so grouping pages here never widens what a page can read.
    """

    title: str
    icon: str
    summary: str
    pages: tuple[Page, ...]

    @property
    def path(self) -> str:
        return self.pages[0].path


def _research(slug: str, title: str, summary: str, **fields) -> Page:
    return Page(slug, title, summary, platform=Platform.RESEARCH, **fields)


def _control(slug: str, title: str, summary: str, **fields) -> Page:
    return Page(slug, title, summary, platform=Platform.CONTROL, **fields)


NAVIGATION: tuple[tuple[str, tuple[Section, ...]], ...] = (
    (
        "General",
        (
            Section(
                "Overview",
                "home",
                "Latest results, progress and where to start.",
                (
                    _research(
                        "",
                        "Overview",
                        "Latest saved results, project progress and every part of the workspace.",
                        keywords="home research ai platform start",
                    ),
                ),
            ),
        ),
    ),
    (
        "AI Workspace",
        (
            Section(
                "AI Studio",
                "camera",
                "Capture food photos, check overlap and build a 3D result.",
                (
                    _research(
                        "studio",
                        "AI Studio",
                        "Photos, overlap analysis, next-view guidance and the 3D model on one screen.",
                        record="session",
                        tab="Capture",
                    ),
                    _research(
                        "generate",
                        "Generate 3D",
                        "Build a sparse 3D result from 4 to 24 overlapping JPEGs of one still dish.",
                        address="/ai/generate/colmap-sparse-v1",
                        keywords="colmap sparse reconstruction v1 run",
                    ),
                ),
            ),
            Section(
                "AI Playground",
                "flask",
                "Run several engine versions on the same photos and keep every trial.",
                (
                    _research(
                        "playground",
                        "AI Playground",
                        "Several engine versions on the same photos, side by side. Every trial is "
                        "kept, including the ones that failed.",
                        address="/ai/playground/runs",
                        keywords="trials runs burger experiment history",
                    ),
                ),
            ),
            Section(
                "3D & AR",
                "cube",
                "Browse, turn and compare saved 3D results, then open them on a phone.",
                (
                    _research(
                        "3d-ar",
                        "3D & AR",
                        "Turn, inspect and compare saved 3D results. Scale is display-only.",
                        tab="3D library",
                        keywords="viewer inspector models glb usdz",
                    ),
                    _research(
                        "qr",
                        "QR & Sharing",
                        "A QR code per saved result for your phone. Sharing is off by default and "
                        "nothing is published.",
                        keywords="phone ar share",
                    ),
                    _control(
                        "assets",
                        "3D & AR Assets",
                        "Models shared with a phone right now, and the recorded evidence status of a "
                        "registered result.",
                        record="result",
                        tab="Asset records",
                    ),
                ),
            ),
        ),
    ),
    (
        "Research",
        (
            Section(
                "AI Evolution",
                "evolution",
                "Every saved level and engine version in one format.",
                (
                    _research(
                        "evolution",
                        "AI Evolution",
                        "Every saved level and engine version, with its results, limits and the "
                        "commit that produced it.",
                        tab="Levels & versions",
                        keywords="versions levels weights releases timeline gallery ledger",
                    ),
                    _research(
                        "compare",
                        "Compare",
                        "Two saved levels side by side, comparable metrics only.",
                        keywords="model comparison",
                    ),
                ),
            ),
            Section(
                "Experiments",
                "chart",
                "Saved metrics as charts, and training evidence.",
                (
                    _control(
                        "experiments",
                        "Experiments & Evaluation",
                        "Saved metrics of every level as charts. Negative results are kept.",
                        tab="Results",
                        keywords="metrics charts evaluation",
                    ),
                    _control(
                        "training",
                        "Training & Checkpoints",
                        "Stage 06 provides local synthetic CPU fit and checkpoint recovery. The "
                        "browser has no training or resume control.",
                        state=State.FOUNDATION,
                        keywords="learning center",
                    ),
                ),
            ),
            Section(
                "Data Center",
                "database",
                "Data sources, licences, sessions and evidence records.",
                (
                    _control(
                        "datasets",
                        "Dataset Registry",
                        "Data sources with their recorded licence and class. Locked Test remains "
                        "under separate custody.",
                        keywords="licence sources nutrition5k nu food",
                    ),
                    _control(
                        "sessions",
                        "Sessions",
                        "Capture and processing status of the sessions in the Control scope.",
                        record="session",
                    ),
                    _control(
                        "capture-scale",
                        "Capture & Scale",
                        "What capture and scale checks can state today, and the status of one "
                        "session.",
                        record="session",
                        keywords="calibration dimensions",
                    ),
                    _control(
                        "quality",
                        "Quality & Evidence",
                        "How saved evidence is classed, and the structural status of one result.",
                        record="result",
                    ),
                ),
            ),
            Section(
                "Research",
                "learning",
                "Priorities, algorithms tried and supporting research.",
                (
                    _research(
                        "research",
                        "Research",
                        "Research priorities, algorithms tried and scientific evaluation evidence.",
                        tab="Priorities & algorithms",
                        keywords="t4 t5 next best view metric scale",
                    ),
                    _control(
                        "rdls",
                        "RDLS",
                        "Planned intake, reference eligibility and supervised target boundaries. "
                        "External material enters through governed manual exports; browser intake is "
                        "unavailable.",
                        state=State.FOUNDATION,
                        keywords="learning center result driven learning",
                    ),
                    _control(
                        "faar",
                        "FAAR",
                        "Supporting research on failure-aware adaptive retraining. Earlier research "
                        "and saved results stay available.",
                        state=State.FOUNDATION,
                        keywords="learning center failure aware adaptive retraining",
                    ),
                ),
            ),
        ),
    ),
    (
        "Engineering",
        (
            Section(
                "AI Engines",
                "chip",
                "The eight engines, their real state and the versions that run.",
                (
                    _control(
                        "engines",
                        "AI Engines",
                        "The eight engines with their real state, saved evidence and an interactive "
                        "pipeline diagram.",
                        tab="Engines",
                    ),
                    _control(
                        "models",
                        "Model Registry",
                        "Pinned engine versions, and saved model metadata by ID. Registrations carry "
                        "no reviewed promotion.",
                        record="model",
                    ),
                    _control(
                        "pipelines",
                        "Pipeline Management",
                        "The steps and source files each version runs, and persisted job metadata by "
                        "ID. Pipeline editing and dispatch are unavailable.",
                        record="job",
                        tab="Pipelines",
                    ),
                    _control(
                        "configurations",
                        "Configurations",
                        "Pinned packages and committed configuration files, and saved configurations "
                        "by ID. Editing and rollback are future reviewed workflows.",
                        record="configuration",
                    ),
                ),
            ),
            Section(
                "Project Management",
                "flag",
                "Tasks, blockers, stages, gates and governing records.",
                (
                    _control(
                        "",
                        "Project Management",
                        "The execution queue in priority order, with what each task waits for.",
                        tab="Tasks",
                        keywords="master control center project overview queue blockers",
                    ),
                    _control(
                        "roadmap",
                        "Stages & Gates",
                        "The 35 stages and seven gates with their recorded status and saved levels.",
                        keywords="roadmap progress",
                    ),
                    _control(
                        "costs",
                        "Costs",
                        "Paid execution is blocked. Actual costs are unknown.",
                        keywords="spending budget",
                    ),
                    _control(
                        "docs",
                        "Documentation",
                        "The governing requirements, architecture and verification records used by "
                        "this workspace.",
                    ),
                ),
            ),
            Section(
                "Project Control",
                "activity",
                "Health, performance, security and recovery of this workspace.",
                (
                    _control(
                        "project-control",
                        "Project Control",
                        "Health, performance, errors, logs and security of this workspace on one "
                        "page.",
                        tab="Health",
                        keywords="system observability logs errors",
                    ),
                    _control(
                        "infrastructure",
                        "Infrastructure",
                        "Readiness of the local store and database. Compute fleet dashboards are "
                        "future capabilities.",
                        keywords="system",
                    ),
                    _control(
                        "monitoring",
                        "Monitoring",
                        "Local process measurements, owned job counts and recent scoped request "
                        "outcomes.",
                        keywords="system operations",
                    ),
                    _control(
                        "security",
                        "Workspace Security",
                        "The local read-only workspace boundary and canonical scope rules.",
                        tab="Security",
                        keywords="system access",
                    ),
                    _control(
                        "backup",
                        "Backup & Recovery",
                        "Local storage, pinned deliveries, and a check of a recovery package before "
                        "you upload or restore it.",
                        keywords="system drive deliveries sync",
                    ),
                ),
            ),
        ),
    ),
)

SECTIONS: tuple[Section, ...] = tuple(section for _, group in NAVIGATION for section in group)

# The pages each workspace serves, by section.
CATALOG: dict[Platform, tuple[tuple[str, tuple[Page, ...]], ...]] = {
    platform: tuple(
        (section.title, owned)
        for section in SECTIONS
        if (owned := tuple(page for page in section.pages if page.platform is platform))
    )
    for platform in Platform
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

# Earlier addresses keep working and open the page that now holds them.
RESEARCH_ALIASES = {"inspect": "3d-ar", "ar": "3d-ar", "experiments": "research"}
CONTROL_ALIASES = {"project": "", "evidence": "quality", "ar": "assets"}
# These Control pages repeated the levels ledger. They now open its single page; browsers keep the
# #level-… part of a saved link across the redirect.
CONTROL_MOVED = {
    "evolution": "/ai/evolution",
    "versions": "/ai/evolution",
    "compare": "/ai/compare",
}


def pages(platform: Platform) -> dict[str, Page]:
    return {page.slug: page for _, group in CATALOG[platform] for page in group}


def locate(platform: Platform, slug: str) -> tuple[str, Section, Page] | None:
    """Group label, section and page of a slug; None for pages outside the navigation."""
    for group, sections in NAVIGATION:
        for section in sections:
            for page in section.pages:
                if page.platform is platform and page.slug == slug:
                    return group, section, page
    return None
