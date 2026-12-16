"""Research & AI pages: Home, AI Studio, 3D & AR, QR, Compare, AI Evolution and Research.

Every value shown comes from the committed ledger (`evaluation/levels.json`), the roadmap
(`configs/roadmap.json`) or scoped workspace records loaded in the browser. Nothing here
computes, estimates or invents a result.
"""

from html import escape

from frontend.shell import icon

LEVEL_CLASSES = {
    "authored": ("Synthetic fixture", "neutral"),
    "real_reported": ("Real food · reported", "warn"),
    "real_verified": ("Real food · verified", "good"),
    "external_replica": ("Replica control", "info"),
    "public_real_food": ("Public real food", "warn"),
}
OUTCOMES = {"positive": "good", "negative": "bad", "mixed": "warn"}
ENGINE_TONES = {
    "qualified": "good",
    "prototype": "warn",
    "foundation": "info",
    "held": "warn",
    "unavailable": "neutral",
}


def _badge(label: str, tone: str = "neutral") -> str:
    return f'<span class="badge badge--{escape(tone)}">{escape(label)}</span>'


def data_class(classification: str) -> str:
    """Honest evidence label for a saved level; unknown classes are shown verbatim."""
    label, tone = LEVEL_CLASSES.get(classification, (classification, "neutral"))
    return _badge(label, tone)


def outcome(value: str) -> str:
    return _badge(value, OUTCOMES.get(value, "neutral"))


def _levels() -> dict | None:
    from scripts.levels import load

    try:
        return load()
    except (OSError, ValueError, KeyError):
        return None


def _roadmap() -> dict:
    from frontend.roadmap import load

    return load()


def _metric(metric: dict) -> str:
    unit = f" {metric['unit']}" if metric.get("unit") else ""
    return f"{metric['value']}{unit}"


def short_id(ident: str) -> str:
    return ident.split("-")[0]


def empty(title: str, detail: str, action: str = "") -> str:
    return f'<div class="empty-state"><strong>{escape(title)}</strong><p>{detail}</p>{action}</div>'


def stats(items: list[tuple[str, str, str]]) -> str:
    """Row of stat tiles: (value, label, tone)."""
    tiles = "".join(
        f'<div class="stat stat--{escape(tone)}"><dd>{escape(value)}</dd><dt>{escape(label)}</dt></div>'
        for value, label, tone in items
    )
    return f'<dl class="stats">{tiles}</dl>'


def level_card(level: dict, *, compact: bool = False) -> str:
    metrics = list(level["metrics"].items())[: 2 if compact else 3]
    rows = "".join(
        f"<li><span>{escape(name.replace('_', ' '))}</span><b>{escape(_metric(metric))}</b></li>"
        for name, metric in metrics
    )
    engines = ", ".join(level["engines"]) or "no engine"
    return f"""<article class="result-card">
      <header><span class="result-id">{escape(short_id(level["id"]))}</span>
        {data_class(level["classification"])} {outcome(level["outcome"])}</header>
      <h3><a href="/ai/evolution#level-{escape(level["id"], quote=True)}">{escape(level["title"])}</a></h3>
      <p class="result-meta">{escape(level["stage"])} · {escape(engines)}</p>
      <ul class="result-metrics">{rows}</ul></article>"""


def engine_strip() -> str:
    chips = "".join(
        f'<li><a href="/ai/research#engine-{escape(e["id"])}"><span class="stage-id">{escape(e["id"])}</span>'
        f"<span>{escape(e['name'])}</span>{_badge(e['status'], ENGINE_TONES.get(e['status'], 'neutral'))}</a></li>"
        for e in _roadmap()["engines"]
    )
    return f'<ul class="engine-strip">{chips}</ul>'


def home(sessions: str, current_stage: str) -> str:
    levels = _levels()
    if levels:
        latest = list(levels.values())[-3:][::-1]
        results = '<div class="result-grid">' + "".join(map(level_card, latest)) + "</div>"
    else:
        results = empty(
            "No saved levels in this build",
            "Run the workspace from a repository checkout to see saved results.",
        )
    return f"""<section class="hero hero--compact">
      <div class="hero-copy"><p class="eyebrow"><span></span>{escape(current_stage)}</p>
        <h1>Research &amp; AI Platform</h1>
        <p class="hero-summary">Capture real food, check what the views support and compare every saved level of the model.</p>
        <p class="actions"><a class="button button--hero" href="/ai/studio">{icon("plus")} Start a new experiment</a>
        <a class="button button--secondary button--hero" href="/ai/evolution">{icon("evolution")} All saved levels</a></p>
      </div><div class="hero-art" aria-hidden="true"><div class="art-grid"></div><div class="art-rings"></div><div class="art-cube"></div></div>
    </section>
    <section class="section" aria-labelledby="latest-title">
      <div class="section-head"><h2 id="latest-title">Latest results</h2>
        <a href="/ai/evolution">View all levels {icon("arrow")}</a></div>
      {results}
    </section>
    <div class="dashboard-grid">{sessions}<section class="panel"><h2>Start here</h2>
      <ol class="start-steps">
        <li><a href="/ai/studio">Capture food photos</a> one at a time and check which views overlap.</li>
        <li><a href="/ai/compare">Compare two saved levels</a> side by side.</li>
        <li><a href="/ai/research">Review the research</a>: priorities, engines and experiments.</li>
      </ol></section></div>
    <section class="section" aria-labelledby="engines-title">
      <div class="section-head"><h2 id="engines-title">Eight engines</h2>
        <a href="/ai/research#engines">Details {icon("arrow")}</a></div>
      {engine_strip()}
    </section>"""


STUDIO_STEPS = (
    ("Capture", "Add JPEG photos of the same stationary food.", "good", "Available"),
    (
        "Overlap analysis",
        "Every new photo is matched against every kept photo.",
        "good",
        "Available",
    ),
    (
        "Next-view guidance",
        "The session requests the view that links weak photos.",
        "warn",
        "Heuristic",
    ),
    (
        "Progressive reconstruction",
        "Sparse points per accepted revision in the 3D inspector.",
        "warn",
        "Prototype",
    ),
    ("Mesh, materials and scale", "Needs a verified reconstruction.", "neutral", "Unavailable"),
)


def studio_steps() -> str:
    steps = "".join(
        f'<li class="step step--{escape(tone)}"><span class="step-number">{n}</span>'
        f"<div><strong>{escape(title)}</strong> {_badge(state, tone)}<p>{escape(detail)}</p></div></li>"
        for n, (title, detail, tone, state) in enumerate(STUDIO_STEPS, 1)
    )
    return f'<ol class="stepper" aria-label="AI Studio workflow">{steps}</ol>'


def studio(context: str, workbench: str) -> str:
    return f"""{studio_steps()}
    <div id="food-pair" class="studio-workbench" data-context="{escape(context, quote=True)}">
    {workbench}
    </div>
    <script type="module" src="/workspace-static/capture-pair.js"></script>
    <details class="panel advanced">
      <summary>Progressive reconstruction from a calibrated study</summary>
      <p>Prepare a calibrated study from a saved capture session, then open its before and after
      revisions in the interactive 3D inspector. Run locally:</p>
      <p><code>uv run --locked --no-sync python -m scripts.review_viewer study</code></p>
      <p>Saved results of earlier studies are in <a href="/ai/evolution#level-L05-p03-incremental-study">L05</a>
      and <a href="/ai/evolution#level-L06-p03-view-choice-trial">L06</a>.</p>
    </details>"""


def view3d() -> str:
    engines = {e["id"]: e for e in _roadmap()["engines"]}
    cards = "".join(
        f'<li class="engine"><div><span class="stage-id">{e["id"]}</span> <strong>{escape(e["name"])}</strong> '
        f"{_badge(e['status'], ENGINE_TONES.get(e['status'], 'neutral'))}</div><p>{escape(e['summary'])}</p></li>"
        for e in (engines[i] for i in ("E02", "E03", "E07", "E08"))
    )
    capability = (
        ("Geometry", "Sparse points and cameras per accepted revision", "warn", "Prototype"),
        ("Confidence", "Colour by reprojection error or view count", "warn", "Prototype"),
        ("Mesh", "TripoSR single-view comparator, inputs held", "warn", "Held"),
        ("Materials and texture", "Needs a verified surface", "neutral", "Unavailable"),
        ("Dimensions", "Physical scale is unknown (E04)", "neutral", "Unavailable"),
        ("AR on a phone", "Display-only preview through QR & Sharing", "info", "Preview"),
        ("True-scale AR", "Device validation not done (E08)", "neutral", "Unavailable"),
    )
    rows = "".join(
        f"<tr><th scope='row'>{escape(name)}</th><td>{_badge(state, tone)}</td><td>{escape(detail)}</td></tr>"
        for name, detail, tone, state in capability
    )
    return f"""<section class="panel"><h2>What the 3D viewers can show today</h2>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels"><thead><tr><th scope="col">Capability</th>
      <th scope="col">State</th><th scope="col">Detail</th></tr></thead><tbody>{rows}</tbody></table></div>
    </section>
    <section class="panel"><h2>Open a viewer</h2>
      <ul class="viewer-list">
        <li><a href="/ai/studio">Interactive sparse inspector</a>: orbit, zoom, cameras and extent box for a
        calibrated study. Studies open from AI Studio or with
        <code>uv run --locked --no-sync python -m scripts.review_viewer study</code>.</li>
        <li><a href="/ai/qr">Phone AR preview</a>: QR codes open saved levels on a phone when the
        local share is running. Scale is display-only.</li>
      </ul>
    </section>
    <section class="panel"><h2>Engines behind 3D and AR</h2><ul class="engine-list">{cards}</ul></section>"""


def qr(phone) -> str:
    levels = _levels() or {}
    if phone is None or not hasattr(phone, "level_qr"):
        listed = "".join(
            f"<li>{escape(short_id(ident))} · {escape(level['title'])}</li>"
            for ident, level in list(levels.items())[::-1]
        )
        return (
            '<section class="panel">'
            + empty(
                "Phone sharing is off",
                "QR codes appear here only while you run the opt-in local share. Start the workspace "
                "with <code>--phone-ar</code> on a trusted network; links expire and nothing is "
                "uploaded or published.",
            )
            + f'</section><section class="panel"><h2>Saved levels that will get a QR code</h2><ol class="plain-list">{listed}</ol></section>'
        )
    cards = []
    for ident, level in list(levels.items())[::-1]:
        found = phone.level_qr(ident)
        if found is None:
            continue
        link, svg = found
        cards.append(
            f'<article class="qr-card" data-qr-card><div class="qr-code">{svg}</div>'
            f"<div><span class='result-id'>{escape(short_id(ident))}</span> {data_class(level['classification'])}"
            f"<h3>{escape(level['title'])}</h3>"
            f'<p class="actions"><a class="button button--secondary" href="{escape(link, quote=True)}">Open phone page</a>'
            f'<button type="button" class="button button--secondary" data-qr-download="{escape(short_id(ident), quote=True)}">Download QR</button>'
            f'<button type="button" class="button button--secondary" data-qr-share="{escape(link, quote=True)}">Copy link</button></p>'
            "</div></article>"
        )
    if not cards:
        return (
            '<section class="panel">'
            + empty("No shareable levels", "The phone share has no entries.")
            + "</section>"
        )
    return (
        '<p class="notice">The phone share is running on your local network. Links expire; scale is display-only.</p>'
        f'<div class="qr-grid">{"".join(cards)}</div><script type="module" src="/workspace-static/qr.js"></script>'
    )


def compare(levels_widget: str) -> str:
    return levels_widget


def evolution(phone=None) -> str:
    levels = _levels()
    if not levels:
        return (
            '<section class="panel">'
            + empty(
                "The levels ledger is not available in this build",
                "Run the workspace from a repository checkout to view saved levels.",
            )
            + "</section>"
        )
    counts: dict[str, int] = {}
    for level in levels.values():
        counts[level["outcome"]] = counts.get(level["outcome"], 0) + 1
    real = sum(level["classification"].startswith(("real", "public")) for level in levels.values())
    summary = stats(
        [
            (str(len(levels)), "saved levels", "neutral"),
            (str(real), "on real food", "warn"),
            (str(counts.get("positive", 0)), "positive", "good"),
            (
                str(counts.get("negative", 0) + counts.get("mixed", 0)),
                "negative or mixed, kept",
                "bad",
            ),
        ]
    )
    stages: dict[str, list[str]] = {}
    for level in levels.values():
        stages.setdefault(level["stage"], []).append(_level_entry(level, phone))
    timeline = "".join(
        f'<li class="timeline-stage"><h3>Stage {escape(stage)}</h3><ol class="timeline-levels">{"".join(items)}</ol></li>'
        for stage, items in stages.items()
    )
    return f"""{summary}
    <p class="notice">Saved values from <code>evaluation/levels.json</code>; viewing never recomputes.
    Synthetic fixtures are engineering checks, real-food results were reported locally and are not
    independently rerun, and replica controls use public non-food replicas.
    <a href="/ai/compare">Compare two levels</a>.</p>
    <ol class="timeline">{timeline}</ol>"""


def _phone_cell(phone, ident: str) -> str:
    found = phone.level_qr(ident) if phone is not None and hasattr(phone, "level_qr") else None
    if found is None:
        return (
            "<p>Start the workspace with <code>--phone-ar</code> for a phone QR "
            '(<a href="/ai/qr">QR &amp; Sharing</a>).</p>'
        )
    link, svg = found
    return f'<div class="phone-qr">{svg}</div><p><a href="{escape(link, quote=True)}">Open on phone</a></p>'


def _level_entry(level: dict, phone) -> str:
    ident = level["id"]
    metrics = "".join(
        f"<tr><th scope='row'>{escape(name.replace('_', ' '))}</th><td>{escape(_metric(metric))}</td></tr>"
        for name, metric in level["metrics"].items()
    )
    if level["reproduce"]:
        reproduce = f"<code>python -m scripts.levels reproduce {escape(ident)}</code>"
    else:
        reproduce = escape(level["reproduce_note"])
    sources = " ".join(
        f'<a href="{escape(source, quote=True)}">source {index}</a>'
        for index, source in enumerate(level["sources"], 1)
    )
    return f"""<li><details class="level-card" id="level-{escape(ident, quote=True)}">
      <summary><span class="result-id">{escape(short_id(ident))}</span>
        <span class="level-title">{escape(level["title"])}</span>
        <span class="level-badges">{data_class(level["classification"])} {outcome(level["outcome"])}</span></summary>
      <div class="level-body">
        <div><h4>Saved results</h4><table class="levels metric-table"><tbody>{metrics}</tbody></table>
          <p class="level-limits">{escape(level["limitations"])}</p></div>
        <div><h4>Reproduce</h4><p>Commit <code>{escape(level["commit"][:12])}</code>
          · engines {escape(", ".join(level["engines"]) or "none")}</p><p>{reproduce}</p><p>{sources}</p>
          <h4>Phone</h4>{_phone_cell(phone, ident)}</div>
      </div></details></li>"""


def research_page(priorities: str, engines: str) -> str:
    levels = _levels() or {}
    algorithms = (
        ("SIFT and ORB pair matching", "E01, E02", ("L07", "L10", "L11", "L12", "L13")),
        ("Corner screening on a real pair", "E01, E02", ("L08",)),
        ("P03 calibrated support and RootSIFT-dense", "E02, E06", ("L07", "L11", "L12", "L13")),
        ("Affine-SIFT on wide baselines", "E02, E06", ("L11", "L12", "L13")),
        ("Incremental sparse triangulation", "E02, E03", ("L05",)),
        ("Ranked next-best-view trial", "E06", ("L06",)),
    )
    known = {short_id(ident): ident for ident in levels}
    rows = "".join(
        f"<tr><th scope='row'>{escape(name)}</th><td>{escape(engines_)}</td><td>"
        + ", ".join(
            f'<a href="/ai/evolution#level-{escape(known[ref], quote=True)}">{ref}</a>'
            for ref in refs
            if ref in known
        )
        + "</td></tr>"
        for name, engines_, refs in algorithms
    )
    nav = (
        '<nav class="subnav" aria-label="On this page"><a href="#priorities">Priorities</a>'
        '<a href="#engines">Engines</a><a href="#algorithms">Algorithms</a>'
        '<a href="#experiments">Experiments</a></nav>'
    )
    return f"""{nav}<div id="priorities">{priorities}</div>
      <section class="panel"><h2>Model development objective</h2><p>Develop a project-owned specialized
      food reconstruction model or integrated trained system. Compare candidates under the research
      protocol before choosing models and architecture at Stage 16 and Gate 01.</p></section>
      <div id="engines">{engines}</div>
      <section class="panel" id="algorithms"><h2>Algorithms tried</h2>
      <p>Each row links to the saved levels that hold its results, including negative ones.</p>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels"><thead><tr><th scope="col">Method</th>
      <th scope="col">Engines</th><th scope="col">Saved levels</th></tr></thead><tbody>{rows}</tbody></table></div>
      </section>"""
