"""Overview and Research pages.

Every value comes from the committed ledger (``evaluation/levels.json``), the roadmap
(``configs/roadmap.json``) and the execution queue. Nothing here computes or invents a result.
"""

from collections import Counter
from collections.abc import Sequence
from html import escape

from frontend import queue, records
from frontend.catalog import NAVIGATION
from frontend.components import (
    button,
    evidence_group,
    level_links,
    link,
    panel,
    related,
    short_id,
    stats,
    status,
    table,
)
from frontend.evolution import NO_LEDGER, VIEWER, level_card, packages, saved_levels
from frontend.roadmap import load as roadmap

WORKING = {"prototype", "qualified", "foundation"}


def current_stage() -> str:
    stage = next((item for item in roadmap()["stages"] if item["status"] == "open"), None)
    return f"Current stage {stage['id']} · {stage['name']}" if stage else "No formal stage open"


def overview(saved: Sequence = ()) -> str:
    """The first page: where the project stands, its latest results and every part of it."""
    levels, data, tasks = saved_levels(), roadmap(), queue.load()
    real = sum(evidence_group(level["classification"]) == "real" for level in levels.values())
    stages = Counter(stage["status"] for stage in data["stages"])
    passed = sum(gate["status"] == "passed" for gate in data["gates"])
    working = sum(engine["status"] in WORKING for engine in data["engines"])
    open_tasks = sum(row["state"] != "Done" for row in tasks)
    figures = stats(
        (
            (str(len(levels)), "saved levels", "neutral", "/ai/evolution"),
            (str(real), "levels on real food", "warn", "/ai/evolution?group=real"),
            (f"{working} / 8", "engines with working code", "warn", "/control/engines"),
            (f"{stages['accepted']} / 35", "stages accepted", "neutral", "/control/roadmap"),
            (f"{passed} / 7", "gates passed", "neutral", "/control/roadmap"),
            (str(open_tasks) if tasks else "—", "tasks not done yet", "info", "/control"),
        )
    )
    latest = "".join(
        level_card(level, packages(saved, ident)) for ident, level in list(levels.items())[:-4:-1]
    )
    results = f'<div class="result-grid">{latest}</div>' if latest else NO_LEDGER
    parts = "".join(
        f'<section class="panel"><h3>{escape(group)}</h3>'
        + related(
            f"{group} pages",
            ((item.path, item.title, item.summary, item.icon) for item in sections),
        )
        + "</section>"
        for group, sections in NAVIGATION[1:]
    )
    return f"""<section class="hero hero--compact">
      <div class="hero-copy"><p class="eyebrow"><span></span>{escape(current_stage())}</p>
        <h1>Overview</h1>
        <p class="hero-summary">Capture real food, check what the views support and compare every saved level of the model.</p>
        <p class="actions">{button("/ai/studio", "Start a new experiment", "plus", primary=True)}
        {button("/ai/evolution", "All saved levels", "evolution")}</p>
      </div><div class="hero-art" aria-hidden="true"><div class="art-grid"></div><div class="art-rings"></div><div class="art-cube"></div></div>
    </section>
    <section class="section" aria-label="Project figures">{figures}</section>
    <section class="section" aria-labelledby="latest-title">
      <div class="section-head"><h2 id="latest-title">Latest results</h2>{link("/ai/evolution", "View all levels")}</div>
      {results}
    </section>
    {records.sessions("/ai/studio", optional=True)}
    <section class="section" aria-labelledby="map-title"><h2 id="map-title">Every part of the workspace</h2><div class="panel-grid workspace-map">{parts}</div></section>
    {VIEWER if any(packages(saved, ident) for ident in list(levels)[-3:]) else ""}"""


def priorities() -> str:
    return panel(
        "Research priorities",
        """<ul class="priority-list">
        <li><span aria-hidden="true">T4</span><div><strong>Food-aware next-best-view</strong><p>Five gains and one capture-cost objective.</p></div></li>
        <li><span aria-hidden="true">T5</span><div><strong>Learned metric scale</strong><p>Metric dimensions and uncertainty against independent references.</p></div></li>
        </ul>""",
        ident="priorities",
    )


ALGORITHMS = (
    ("SIFT and ORB pair matching", "E01, E02", ("L07", "L10", "L11", "L12", "L13")),
    ("Corner screening on a real pair", "E01, E02", ("L08",)),
    ("P03 calibrated support and RootSIFT-dense", "E02, E06", ("L07", "L11", "L12", "L13")),
    ("Affine-SIFT on wide baselines", "E02, E06", ("L11", "L12", "L13")),
    ("Incremental sparse triangulation", "E02, E03", ("L05",)),
    ("Ranked next-best-view trial", "E06", ("L06",)),
)


def page() -> str:
    known = {short_id(ident): ident for ident in saved_levels()}
    methods = table(
        "Algorithms tried",
        ("Method", "Engines", "Saved levels"),
        (
            (
                escape(name),
                escape(engines),
                level_links(known[ref] for ref in refs if ref in known) or "—",
            )
            for name, engines, refs in ALGORITHMS
        ),
    )
    engines = "".join(
        f'<li id="engine-{escape(item["id"])}"><a href="/control/engines#engine-{escape(item["id"])}">'
        f'<span class="stage-id">{escape(item["id"])}</span><span>{escape(item["name"])}</span>'
        f"{status(item['status'])}</a></li>"
        for item in roadmap()["engines"]
    )
    supporting = related(
        "Supporting research",
        (
            ("/control/rdls", "RDLS", "Reference eligibility and supervised targets", "learning"),
            ("/control/faar", "FAAR", "Failure-aware adaptive retraining", "refresh"),
            ("/control/experiments", "Experiments", "Every saved metric as a chart", "chart"),
        ),
    )
    return f"""<nav class="subnav" aria-label="On this page"><a href="#priorities">Priorities</a>
      <a href="#algorithms">Algorithms</a><a href="#engines">Engines</a><a href="#experiments">Experiments</a></nav>
      <div class="panel-pair">{priorities()}
      {
        panel(
            "Model development objective",
            "<p>Develop a project-owned specialized food reconstruction model or integrated trained "
            "system. Compare candidates under the research protocol before choosing models and "
            "architecture at Stage 16 and Gate 01.</p>",
        )
    }</div>
      {
        panel(
            "Algorithms tried",
            "<p>Each row links to the saved levels that hold its results, including negative ones.</p>"
            + methods,
            ident="algorithms",
        )
    }
      <section class="section" id="engines"><div class="section-head"><h2>Eight engines</h2>
        {link("/control/engines", "State, evidence and pipeline")}</div>
        <ul class="engine-strip">{engines}</ul></section>
      <section class="section" id="experiments"><h2>Experiments and supporting research</h2>{
        supporting
    }
      {records.integration("/ai/research")}</section>"""


def compare() -> str:
    from frontend import evolution

    return (
        evolution.compare()
        + '<section class="section"><h2>Other comparisons</h2>'
        + related(
            "Other comparisons",
            (
                (
                    "/ai/playground/runs",
                    "Engine versions",
                    "The same photos, several versions",
                    "flask",
                ),
                ("/ai/3d-ar#library", "3D results", "Two saved models that turn together", "cube"),
                ("/control/experiments", "All saved metrics", "Every level as a chart", "chart"),
            ),
        )
        + "</section>"
        + records.integration("/ai/compare")
    )
