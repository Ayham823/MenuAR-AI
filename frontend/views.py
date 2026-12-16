"""Semantic HTML components for the two direct-loopback workspaces."""

import json
from html import escape

from frontend.catalog import (
    CATALOG,
    PLANNED_FIELDS,
    PLATFORM_LABELS,
    RECORD_LABELS,
    Page,
    Platform,
    State,
    platform_root,
)
from frontend.shell import icon, page_icon, palette, sprite

ASSETS = "/workspace-static"
REPOSITORY = "https://github.com/Ayham823/MenuAR-AI"


def badge(label: str, tone: str = "neutral") -> str:
    return f'<span class="badge badge--{escape(tone)}">{escape(label)}</span>'


def _navigation(platform: Platform, root: str, active: str) -> str:
    groups = []
    for label, group in CATALOG[platform]:
        links = []
        for page in group:
            path = f"{root}/{page.slug}".rstrip("/")
            current = ' aria-current="page"' if page.slug == active else ""
            links.append(
                f'<li><a href="{escape(path)}"{current}>{page_icon(platform, page.slug)}'
                f"<span>{escape(page.title)}</span></a></li>"
            )
        if links:
            groups.append(f"<li><p>{escape(label)}</p><ul>{''.join(links)}</ul></li>")
    return f'<nav id="workspace-nav" aria-label="Workspace"><ul>{"".join(groups)}</ul></nav>'


def _layout(
    title: str,
    content: str,
    platform: Platform,
    *,
    root: str = "/ai",
    active: str = "-",
    context: str | None = None,
    navigation: bool = True,
) -> str:
    product = PLATFORM_LABELS[platform]
    brand = '<span class="brand-mark" aria-hidden="true"></span><span>MenuAR <b>AI</b></span>'
    nav = _navigation(platform, root, active) if navigation else ""
    toggle = (
        f'<button type="button" class="nav-toggle" aria-controls="workspace-nav" aria-expanded="true" hidden>{icon("menu")}<span>Menu</span></button>'
        if nav
        else ""
    )
    other = Platform.CONTROL if platform is Platform.RESEARCH else Platform.RESEARCH
    other_label = "Control Center" if other is Platform.CONTROL else "Research & AI"
    switch = (
        f'<a class="workspace-link" href="{platform_root(other)}" aria-label="{escape(PLATFORM_LABELS[other])}">{icon("switch")}<span>{escape(other_label)}</span></a>'
        if navigation
        else ""
    )
    tools = (
        '<button type="button" class="search-trigger" data-palette-open aria-haspopup="dialog" '
        f'aria-controls="palette">{icon("search")}<span>Search</span><kbd aria-hidden="true">Ctrl K</kbd></button>'
        '<button type="button" class="icon-button theme-toggle" data-theme-toggle aria-label="Theme: system">'
        f"{icon('system')}{icon('sun')}{icon('moon')}</button>"
        if navigation
        else ""
    )
    extras = palette(platform) if navigation else ""
    context_tag = f'<meta name="workspace-context" content="{escape(context)}">' if context else ""
    return f'''<!doctype html>
<html lang="en" dir="ltr">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light dark">
  {context_tag}
  <title>{escape(title)} | MenuAR AI</title>
  <script src="{ASSETS}/theme.js"></script>
  <link rel="stylesheet" href="{ASSETS}/workspace.css">
  <script type="module" src="{ASSETS}/workspace.js"></script>
  <script type="module" src="{ASSETS}/shell.js"></script>
</head>
<body data-platform="{platform.value}" class="{"with-sidebar" if nav else "without-sidebar"}">
  <a class="skip-link" href="#main-content">Skip to content</a>
  {sprite()}
  <aside class="sidebar" aria-label="Navigation and workspaces">
    <div class="sidebar-head"><a class="brand" href="/ai">{brand}</a>{toggle}</div>
    {nav}
  </aside>
  <div class="workspace">
    <header class="topbar"><div class="location"><span>{escape(product)}</span><span class="location-divider" aria-hidden="true">/</span><b>{escape(title)}</b></div>
      <div class="top-actions">{tools}{badge("Local preview")} {switch}</div></header>
    <main id="main-content" tabindex="-1">{content}</main>
    <footer class="workspace-footer"><span>MenuAR AI · data stays on this computer unless you share it</span><a href="{REPOSITORY}/issues/165">Workspace scope</a></footer>
  </div>
  {extras}
</body>
</html>'''


def _link(title: str, description: str, url: str, symbol: str) -> str:
    return f'''<a class="quick-link" href="{escape(url)}">
      <span class="quick-icon">{icon(symbol)}</span>
      <span><strong>{escape(title)}</strong><span>{escape(description)}</span></span>
      <span class="quick-arrow">{icon("arrow")}</span></a>'''


def _panel(title: str, content: str, kicker: str = "") -> str:
    detail = f'<p class="panel-kicker">{escape(kicker)}</p>' if kicker else ""
    return f'<section class="panel"><h2>{escape(title)}</h2>{detail}{content}</section>'


EVIDENCE_TONES = {
    "authored": "neutral",
    "real_reported": "warn",
    "real_verified": "good",
    "external_replica": "warn",
}


def _phone_cell(phone, ident: str) -> str:
    """QR that opens this saved level on a phone through the opt-in phone AR share."""
    found = phone.level_qr(ident) if phone is not None else None
    if found is None:
        return "<small>Start with <code>--phone-ar</code> for a phone QR.</small>"
    link, svg = found
    return f'<div class="phone-qr">{svg}</div><small><a href="{escape(link, quote=True)}">phone page</a></small>'


def _levels_compare(levels: dict, heading: int = 3) -> str:
    """Two-level visual comparison drawn in the browser from saved ledger values."""
    options = "".join(
        f'<option value="{escape(ident, quote=True)}">{escape(ident.split("-")[0])} · {escape(level["title"])}</option>'
        for ident, level in levels.items()
    )
    saved = json.dumps(
        {
            ident: {
                key: level[key]
                for key in ("title", "stage", "engines", "classification", "outcome", "metrics")
            }
            for ident, level in levels.items()
        }
    ).replace("<", "\\u003c")
    visual = f"""<section class="level-compare" aria-labelledby="level-compare-title">
      <h{heading} id="level-compare-title">Compare two saved levels</h{heading}>
      <div class="compare-pickers">
        <label for="level-first">First level</label><select id="level-first">{options}</select>
        <label for="level-second">Second level</label><select id="level-second">{options}</select>
      </div>
      <p role="status" id="level-compare-status">JavaScript draws the comparison from saved values.</p>
      <div class="table-scroll"><table class="levels" id="level-compare-table" hidden></table></div>
      <script type="application/json" id="levels-data">{saved}</script>
      <script type="module" src="{ASSETS}/levels-compare.js"></script>
    </section>"""
    return visual


def _levels(phone=None) -> str:
    """Saved development levels from the committed ledger; nothing is recomputed here."""
    from scripts.levels import load

    try:
        levels = load()
    except (OSError, ValueError, KeyError):
        return _panel(
            "Development levels and experiments",
            "<p>The levels ledger is not available in this build. "
            "Run the workspace from a repository checkout to view saved levels.</p>",
        )
    rows = []
    for level in levels.values():
        results = "".join(
            f"<li>{escape(name)}: {escape(str(metric['value']))}"
            f"{' ' + escape(metric['unit']) if metric.get('unit') else ''}</li>"
            for name, metric in level["metrics"].items()
        )
        if level["reproduce"]:
            reproduce = f"<code>python -m scripts.levels reproduce {escape(level['id'])}</code>"
        else:
            reproduce = escape(level["reproduce_note"])
        sources = " ".join(
            f'<a href="{escape(source)}">source {index}</a>'
            for index, source in enumerate(level["sources"], 1)
        )
        outcome = badge(level["outcome"], "warn" if level["outcome"] == "negative" else "good")
        evidence = badge(
            level["classification"], EVIDENCE_TONES.get(level["classification"], "neutral")
        )
        rows.append(
            f'<tr id="level-{escape(level["id"], quote=True)}"><th scope="row">{escape(level["title"])}<br><small>{escape(level["id"])}</small></th>'
            f"<td>{escape(level['stage'])}<br><small>{escape(', '.join(level['engines']) or '—')}</small></td>"
            f'<td>{evidence} {outcome}</td><td><ul class="level-metrics">{results}</ul>'
            f"<small>{escape(level['limitations'])}</small></td>"
            f"<td><small><code>{escape(level['commit'][:12])}</code><br>{reproduce}<br>{sources}</small></td>"
            f"<td>{_phone_cell(phone, level['id'])}</td></tr>"
        )
    table = (
        '<div class="table-scroll"><table class="levels"><caption>Preserved levels, newest last</caption>'
        '<thead><tr><th scope="col">Level</th><th scope="col">Stage / engines</th>'
        '<th scope="col">Evidence</th><th scope="col">Saved results and limits</th>'
        f'<th scope="col">Commit and reproduction</th><th scope="col">Phone / AR</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    )
    note = (
        "<p>Saved results from <code>evaluation/levels.json</code>. Viewing never recomputes. "
        "Authored results are synthetic fixtures; real_reported results were reported locally and "
        "not independently rerun; external_replica results use public non-food replicas as an "
        "auxiliary control. Compare two levels with <code>python -m scripts.levels compare A B</code>.</p>"
    )
    visual = _levels_compare(levels)
    return _panel("Development levels and experiments", note + visual + table)


STATE_TONES = {
    "accepted": "good",
    "passed": "good",
    "qualified": "good",
    "open": "warn",
    "in_review": "warn",
    "prototype": "warn",
    "held": "warn",
}


def _roadmap_summary() -> str:
    from frontend.roadmap import load

    data = load()
    counts: dict[str, int] = {}
    for stage in data["stages"]:
        counts[stage["status"]] = counts.get(stage["status"], 0) + 1
    current = next((s for s in data["stages"] if s["status"] == "open"), None)
    items = "".join(
        f"<div><dt>{escape(state.replace('_', ' '))}</dt>"
        f"<dd>{count} stage{'s' if count != 1 else ''}</dd></div>"
        for state, count in counts.items()
    )
    lead = (
        f"<p>Current formal stage: <strong>{escape(current['id'])} {escape(current['name'])}</strong>."
        if current
        else "<p>No formal stage is open."
    )
    passed = sum(gate["status"] == "passed" for gate in data["gates"])
    lead += f' Gates passed: {passed} of 7. <a href="/control/roadmap">Open the roadmap</a></p>'
    return _panel("Formal roadmap", f'{lead}<dl class="roadmap-counts">{items}</dl>')


def _roadmap() -> str:
    from frontend.roadmap import load

    data = load()
    gates = {gate["after"]: gate for gate in data["gates"]}
    phases: dict[str, list[str]] = {}
    for stage in data["stages"]:
        tone = STATE_TONES.get(stage["status"], "neutral")
        levels = len(stage["levels"])
        evidence = (
            f"<small>{levels} saved level{'s' if levels != 1 else ''}</small>" if levels else ""
        )
        item = (
            f'<li class="stage stage--{escape(stage["status"])}"><span class="stage-id">{escape(stage["id"])}</span>'
            f"<span>{escape(stage['name'])}</span>{badge(stage['status'].replace('_', ' '), tone)}{evidence}</li>"
        )
        gate = gates.get(stage["id"])
        if gate:
            item += (
                f'<li class="gate"><span class="stage-id">{escape(gate["id"])}</span>'
                f"<span>Gate · {escape(gate['scope'])}</span>"
                f"{badge(gate['status'].replace('_', ' '), STATE_TONES.get(gate['status'], 'neutral'))}</li>"
            )
        phases.setdefault(stage["phase"], []).append(item)
    stages = "".join(
        f'<section class="phase"><h3>{escape(name)}</h3><ol class="stage-list">{"".join(items)}</ol></section>'
        for name, items in phases.items()
    )
    engines = "".join(
        f'<li class="engine"><div><span class="stage-id">{escape(e["id"])}</span> '
        f"<strong>{escape(e['name'])}</strong> {badge(e['status'], STATE_TONES.get(e['status'], 'neutral'))}</div>"
        f"<p>{escape(e['summary'])}</p><small>Stages {escape(', '.join(e['stages']))}"
        f"{' · evidence: ' + escape(', '.join(e['levels'])) if e['levels'] else ''}</small></li>"
        for e in data["engines"]
    )
    source = (
        f'<p>Status from <a href="{REPOSITORY}/blob/main/configs/roadmap.json">configs/roadmap.json</a> '
        f"as of {escape(data['as_of'])}. Names and order follow the "
        f'<a href="{REPOSITORY}/blob/main/docs/00-project/stage-01/01.06-MASTER-BACKLOG.md">Master backlog</a>. '
        "The MVP is a bounded engineering milestone and does not skip gates.</p>"
    )
    return _panel("Engines", f'<ul class="engine-list">{engines}</ul>') + _panel(
        "35 stages and 7 gates", source + f'<div class="phase-grid">{stages}</div>'
    )


def _engine_status() -> str:
    """Research view of each engine: real state, saved evidence and how to try it now."""
    from frontend.roadmap import load

    items = []
    for engine in load()["engines"]:
        trial = engine.get("try")
        if trial and trial.get("href"):
            action = f'<a href="{escape(trial["href"])}">{escape(trial["label"])}</a>'
        elif trial and trial.get("command"):
            action = f"Run locally: <code>{escape(trial['command'])}</code>"
        else:
            action = "Not available to try yet."
        evidence = ""
        if engine["levels"]:
            links = ", ".join(
                f'<a href="/ai/evolution#level-{escape(ident, quote=True)}">{escape(ident.split("-")[0])}</a>'
                for ident in engine["levels"]
            )
            evidence = f"<small>Saved levels: {links}</small><br>"
        items.append(
            f'<li class="engine" id="engine-{escape(engine["id"])}"><div><span class="stage-id">{escape(engine["id"])}</span> '
            f"<strong>{escape(engine['name'])}</strong> "
            f"{badge(engine['status'], STATE_TONES.get(engine['status'], 'neutral'))}</div>"
            f"<p>{escape(engine['summary'])}</p>{evidence}<small>{action}</small></li>"
        )
    return _panel(
        "Engines: actual state",
        '<p>Results come from saved evidence in <a href="/ai/evolution">AI Evolution</a>.</p>'
        f'<ul class="engine-list">{"".join(items)}</ul>',
    )


def _sessions(root: str, slug: str) -> str:
    path = escape(f"{root}/{slug}")
    return _panel(
        "Recent sessions",
        f'''<div data-sessions="{path}" aria-busy="true">
          <p class="load-message" role="status">Loading sessions…</p><ul class="record-list" hidden></ul>
          <button class="button button--secondary" type="button" data-retry hidden>Retry</button>
          <noscript><p>JavaScript is needed to load scoped records in this view.</p></noscript>
        </div>''',
    )


def _start_here() -> str:
    return _panel(
        "Start here",
        """<ol class="start-steps">
        <li><a href="/ai/studio/pair-check">Capture food photos</a>: add photos one at a time and check which views overlap.</li>
        <li><a href="/ai/evolution">Review saved levels</a>: every experiment and result, with side-by-side comparison.</li>
        </ol>""",
    )


def _research_priorities() -> str:
    return _panel(
        "Research priorities",
        """<ul class="priority-list">
        <li><span aria-hidden="true">T4</span><div><strong>Food-aware next-best-view</strong><p>Five gains and one capture-cost objective.</p></div></li>
        <li><span aria-hidden="true">T5</span><div><strong>Learned metric scale</strong><p>Metric dimensions and uncertainty against independent references.</p></div></li>
        </ul>""",
    )


def _current_stage() -> str:
    from frontend.roadmap import load

    stage = next((s for s in load()["stages"] if s["status"] == "open"), None)
    return f"Current stage {stage['id']} · {stage['name']}" if stage else "No formal stage open"


def _dashboard(platform: Platform, root: str) -> str:
    if platform is Platform.CONTROL:
        title = "Project Overview"
        lead = "Organize datasets, learning evidence and evaluation for the project-owned food-to-3D model."
        action = ("Open Learning Center", f"{root}/rdls")
        links = (
            (
                "Dataset Registry",
                "Reference eligibility and dataset lineage",
                "datasets",
                "database",
            ),
            ("Training & Checkpoints", "Run plans and recovery evidence", "training", "activity"),
            ("Experiments & Evaluation", "Baseline, metrics and review", "experiments", "chart"),
        )
        side = _research_priorities()
        lower = _roadmap_summary()
        sessions = _sessions(root, "sessions")
        engines = ""
    else:
        title = "Research & AI Platform"
        lead = "Developing a project-owned food-to-3D model through guided capture, measured evidence and controlled evaluation."
        action = ("Explore the research", f"{root}/research")
        links = (
            ("AI Studio", "Capture food photos and check overlap", "studio", "camera"),
            ("AI Evolution", "Preserved levels, experiments and results", "evolution", "evolution"),
            ("Model Comparison", "See planned comparison inputs", "compare", "compare"),
        )
        side = _research_priorities()
        lower = _start_here()
        sessions = _sessions(root, "studio")
        engines = _engine_status()
    shortcuts = "".join(
        _link(label, detail, f"{root}/{slug}", symbol) for label, detail, slug, symbol in links
    )
    return f'''<section class="hero">
      <div class="hero-copy"><p class="eyebrow"><span></span>{escape(_current_stage())}</p>
        <h1>{escape(title)}</h1><p class="hero-summary">{escape(lead)}</p>
        <a class="button button--hero" href="{escape(action[1])}">{escape(action[0])} <span aria-hidden="true">→</span></a>
      </div><div class="hero-art" aria-hidden="true"><div class="art-grid"></div><div class="art-rings"></div><div class="art-cube"></div></div>
    </section>
    <section class="shortcuts" aria-label="Quick access">{shortcuts}</section>
    <div class="dashboard-grid">{lower}{side}</div>{engines}{sessions}'''


def _lookup(kind: str) -> str:
    label = escape(RECORD_LABELS[kind])
    return f'''<details class="panel advanced" data-advanced-lookup>
        <summary>Advanced: look up a {label.lower()} record by ID</summary>
        <p class="panel-kicker">For development records only. Links from recent records open this automatically.</p>
        <form class="lookup" data-lookup="{escape(kind)}" method="get">
          <div class="field"><label for="record-id">{label} ID</label><input id="record-id" name="record" required
             pattern="[a-f0-9]{{32}}" maxlength="32" autocomplete="off" spellcheck="false"
             aria-describedby="record-hint"><small id="record-hint">Enter the 32-character ID from your scope.</small></div>
          <button class="button" type="submit">Look up</button>
        </form><p class="load-message" role="status" data-lookup-status>Enter an ID to look up a development record.</p>
        <dl class="details-list" data-record-output hidden></dl>
        <noscript><p>JavaScript is needed to look up scoped records in this view.</p></noscript>
        </details>'''


INTEGRATION_PAGES = {
    Platform.RESEARCH: {
        "studio": ("Synthetic capture and evidence", "capture"),
        "research": ("Synthetic training and evaluation", "evaluation"),
        "compare": ("Synthetic baseline comparison", "evaluation"),
        "evolution": ("Synthetic candidate review", "evaluation"),
    },
    Platform.CONTROL: {
        "pipelines": ("Synthetic worker and attempts", "capture"),
        "sessions": ("Synthetic capture and evidence", "capture"),
        "capture-scale": ("Synthetic capture and evidence", "capture"),
        "quality": ("Synthetic revision evidence", "capture"),
        "models": ("Synthetic model registration", "capture"),
        "configurations": ("Synthetic configuration pin", "capture"),
        "datasets": ("Synthetic dataset lineage", "evaluation"),
        "rdls": ("Synthetic learning targets", "evaluation"),
        "training": ("Synthetic checkpoint and resume", "evaluation"),
        "experiments": ("Synthetic evaluation report", "evaluation"),
        "evolution": ("Synthetic candidate review", "evaluation"),
        "compare": ("Synthetic baseline comparison", "evaluation"),
    },
}


def _integration(title: str, section: str, optional: bool = False) -> str:
    panel = _panel(
        title,
        f"""<div data-integration="{section}" aria-busy="true">
        <p role="status">Loading integration evidence…</p>
        <dl class="details-list" data-integration-details hidden></dl>
        <ul class="record-list" data-integration-images hidden></ul>
        <button class="button button--secondary" type="button" data-refresh hidden>Retry</button>
        </div>""",
    )
    # An optional panel hides itself while no synthetic run is registered.
    return panel.replace('class="panel"', 'class="panel panel--optional"', 1) if optional else panel


CAPTURE_WORKBENCH = """    <section class="panel pair-controls">
    <label for="food-photo">Choose the first two JPEGs in capture order</label>
    <input id="food-photo" type="file" accept="image/jpeg,.jpg,.jpeg" multiple
      aria-describedby="pair-limit">
    <p id="pair-limit">Up to 8 MiB and 16 megapixels per photo. The local server receives reduced
    grayscale pixels for matching. Originals stay in the browser.</p>
    <button type="button" id="pair-run" class="button button--secondary">Check overlap</button>
    <button type="button" id="pair-export" class="button button--secondary" hidden>Save session</button>
    <p role="status" id="pair-status">Choose two views to start.</p></section>
    <div id="pair-evidence" hidden>
      <section class="dashboard-grid pair-grid" aria-label="Compared photos">
        <div class="panel"><h2 id="pair-label-1">Previous photo</h2><canvas id="pair-view-1"
          aria-label="Previous photo and tentative matches"></canvas><p id="pair-metrics-1"></p></div>
        <div class="panel"><h2 id="pair-label-2">New photo</h2><canvas id="pair-view-2"
          aria-label="New photo and tentative matches"></canvas><p id="pair-metrics-2"></p></div>
      </section>
      <section class="panel"><h2>Next capture</h2><p id="pair-result"></p><p id="pair-action"></p>
      <p>Teal marks meet the provisional epipolar check. Amber marks are tentative.
      Surface coverage and scale remain unknown until calibrated reconstruction.</p>
      <h3>Checked pairs</h3><ol id="pair-history"></ol></section>
    </div>
    <section class="panel" id="session-panel" hidden aria-labelledby="session-title">
      <h2 id="session-title">Capture session</h2>
      <p>Each new photo is checked against every kept photo. Linked photos share supported
      correspondences; this shows overlap, not a reconstruction, surface coverage or scale.</p>
      <p role="status" id="session-coverage"></p>
      <div class="table-scroll"><table class="levels" id="session-matrix"></table></div>
      <h3>Requested view</h3><p id="session-request"></p>
      <h3>Photos</h3><ol id="session-views"></ol>
    </section>
    <section class="panel pair-controls">
      <h2>Open a saved capture session</h2>
      <label for="pair-summary-file">Approved session or summary JSON</label>
      <input id="pair-summary-file" type="file" accept="application/json,.json">
      <label for="pair-summary-digest">SHA-256 received separately</label>
      <input id="pair-summary-digest" type="text" maxlength="64" autocomplete="off" spellcheck="false">
      <button type="button" id="pair-import" class="button button--secondary">Open session</button>
      <p role="status" id="pair-summary-status"></p><ol id="pair-summary-rows"></ol>
    </section>
"""


def capture_pair(context: str) -> str:
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>MenuAR AI · Food capture check</title>
    <script src="/workspace-static/theme.js"></script>
    <link rel="stylesheet" href="/workspace-static/workspace.css"></head>
    <body><main class="content" id="food-pair" data-context="{escape(context, quote=True)}">
    <p><a href="/ai/studio">Research &amp; AI Platform · AI Studio</a></p>
    <header class="page-intro"><h1>Check a food photo pair</h1>
    <p>Compare two views of the same stationary food, then keep adding views. The workspace checks
    pixel overlap with every kept photo, requests the next view and lets you remove a weak photo
    before you prepare a calibrated study.</p></header>
    {CAPTURE_WORKBENCH}
    <script type="module" src="/workspace-static/capture-pair.js"></script>
    </main></body></html>"""


def _intro(page: Page) -> str:
    tone = {State.AVAILABLE: "good", State.UNAVAILABLE: "warn", State.FOUNDATION: "neutral"}[
        page.state
    ]
    return (
        f'<div class="page-intro">{badge(page.state, tone)}<h1>{escape(page.title)}</h1>'
        f"<p>{escape(page.summary)}</p></div>"
    )


def _research(page: Page, root: str, context: str, phone) -> str:
    """Research & AI pages; each holds its advanced tools in expandable sections."""
    from frontend import research

    slug = page.slug
    if not slug:
        return research.home(_sessions(root, "studio"), _current_stage())
    content = _intro(page)
    integrated = INTEGRATION_PAGES[Platform.RESEARCH].get(slug)
    if slug == "studio":
        content += research.studio(context, CAPTURE_WORKBENCH)
        content += _integration(*integrated, optional=True)
        content += _panel(
            "Local image diagnostics",
            """<div data-capture-diagnostics hidden>
            <p id="capture-png-limits">Choose a PNG up to 2 MiB and 1024 × 1024 pixels.
            Analysis stays in this browser tab. Dark pixels have luma below 35,
            and bright pixels have luma above 225, on a 0–255 scale.</p>
            <label for="capture-png">PNG image</label>
            <input id="capture-png" type="file" accept="image/png,.png"
              aria-describedby="capture-png-limits" disabled>
            <p role="status" data-capture-result></p>
            </div>""",
        )
        content += _sessions(root, slug) + _lookup("session")
    elif slug == "3d-ar":
        content += research.view3d()
    elif slug == "qr":
        content += research.qr(phone)
    elif slug == "compare":
        from scripts.levels import load

        try:
            widget = _levels_compare(load(), heading=2)
        except (OSError, ValueError, KeyError):
            widget = "<p>The levels ledger is not available in this build.</p>"
        content += f'<section class="panel">{widget}</section>'
        content += _integration(*integrated, optional=True)
    elif slug == "evolution":
        content += research.evolution(phone)
        content += _integration(*integrated, optional=True)
    elif slug == "research":
        content += research.research_page(_research_priorities(), _engine_status())
        content += f'<div id="experiments">{_integration(*integrated, optional=True)}</div>'
    return content


def render_page(
    platform: Platform,
    page: Page,
    root: str,
    context: str,
    phone=None,
) -> str:
    if platform is Platform.RESEARCH:
        return _layout(
            page.title,
            _research(page, root, context, phone),
            platform,
            root=root,
            active=page.slug,
            context=context,
        )
    if not page.slug:
        content = _dashboard(platform, root)
    else:
        tone = {State.AVAILABLE: "good", State.UNAVAILABLE: "warn", State.FOUNDATION: "neutral"}[
            page.state
        ]
        content = f'<div class="page-intro">{badge(page.state, tone)}<h1>{escape(page.title)}</h1><p>{escape(page.summary)}</p></div>'
        integrated = INTEGRATION_PAGES[platform].get(page.slug)
        if platform is Platform.RESEARCH and page.slug == "studio":
            content += _panel(
                "Food capture",
                "<p>Add food photos one at a time, see which views link, follow the requested next "
                "view and remove weak photos.</p>"
                '<p class="actions"><a class="button" href="/ai/studio/pair-check">Start a capture session</a> '
                '<a class="button button--secondary" href="/ai/evolution">Review saved levels</a></p>',
            )
        if integrated:
            studio = platform is Platform.RESEARCH and page.slug == "studio"
            content += _integration(*integrated, optional=studio)
        if platform is Platform.RESEARCH and page.slug == "studio":
            content += _panel(
                "Local image diagnostics",
                """<div data-capture-diagnostics hidden>
                <p id="capture-png-limits">Choose a PNG up to 2 MiB and 1024 × 1024 pixels.
                Analysis stays in this browser tab. Dark pixels have luma below 35,
                and bright pixels have luma above 225, on a 0–255 scale.</p>
                <label for="capture-png">PNG image</label>
                <input id="capture-png" type="file" accept="image/png,.png"
                  aria-describedby="capture-png-limits" disabled>
                <p role="status" data-capture-result></p>
                </div>""",
            )
        if page.record:
            if page.record == "session":
                content += _sessions(root, page.slug)
            content += _lookup(page.record)
        if platform is Platform.CONTROL and page.slug == "infrastructure":
            content += _panel(
                "Local readiness",
                '<div data-readiness aria-busy="true"><p role="status">Checking readiness…</p><button class="button button--secondary" type="button" data-retry hidden>Retry</button></div>',
            )
        if platform is Platform.CONTROL and page.slug == "monitoring":
            content += _panel(
                "Operational evidence",
                """<div data-operations aria-busy="true">
                <p role="status">Loading operational evidence…</p>
                <dl class="details-list" data-measurements hidden></dl>
                <div data-request-history hidden>
                  <h3>Recent scoped requests</h3>
                  <ul class="operation-requests" data-request-events></ul>
                </div>
                <button class="button button--secondary" type="button" data-refresh>Refresh evidence</button>
                </div>""",
            )
        if platform is Platform.CONTROL and page.slug == "security":
            content += _panel(
                "Local access boundary",
                "<p>The server uses fixed read-only grants for Research and Control. Locked Test remains under separate custody.</p>",
            )
        if platform is Platform.CONTROL and page.slug == "backup":
            content += _panel(
                "Storage and package verification",
                """<div class="drive-review" data-drive-review>
                <p data-drive-space role="status">Checking local storage…</p>
                <p>Use the catalog hash received separately from the downloaded files.
                Both selected files are checked in this browser.</p>
                <form data-drive-form class="drive-form">
                  <div>
                    <label for="drive-catalog">Drive catalog (JSON)</label>
                    <input id="drive-catalog" type="file" accept=".json" required>
                  </div>
                  <div>
                    <label for="drive-archive">Recovery archive (ZIP)</label>
                    <input id="drive-archive" type="file" accept=".zip" required>
                  </div>
                  <div class="drive-trust">
                    <label for="drive-trust">Expected catalog SHA-256</label>
                    <input id="drive-trust" autocomplete="off" spellcheck="false"
                      maxlength="64" pattern="[a-fA-F0-9]{64}" required>
                  </div>
                  <button class="button" type="submit">Check files</button>
                  <p data-drive-status role="status"></p>
                </form>
                <p>Use the recovery command in an independent checkout for a full restore into a new local directory.</p>
                </div>""",
            )
        if platform is Platform.CONTROL and page.slug == "docs":
            content += _panel(
                "Governing records",
                '<ul class="doc-list">'
                f'<li><a href="{REPOSITORY}/blob/main/docs/00-project/stage-01/01.02-REQUIREMENTS.md">Stage 01 requirements</a></li>'
                f'<li><a href="{REPOSITORY}/blob/main/docs/02-architecture/stage-04/PLATFORM-ROUTES.md">Platform access and routes</a></li>'
                f'<li><a href="{REPOSITORY}/blob/main/docs/00-project/stage-06/VERIFICATION.md">Stage 06 verification</a></li>'
                f'<li><a href="{REPOSITORY}/issues/165">Stage 07 scope and authorization</a></li></ul>',
            )
        if page.slug == "evolution":
            content += _levels(phone)
        if platform is Platform.CONTROL and page.slug == "roadmap":
            content += _roadmap()
        if platform is Platform.RESEARCH and page.slug == "research":
            content += _research_priorities()
            content += _panel(
                "Model development objective",
                "<p>Develop a project-owned specialized food reconstruction model or integrated trained system. Compare candidates under the research protocol before choosing models and architecture at Stage 16 and Gate 01.</p>",
            )
        if page.slug in PLANNED_FIELDS and not integrated:
            fields = "".join(f"<li>{escape(field)}</li>" for field in PLANNED_FIELDS[page.slug])
            content += _panel(
                "Planned record fields",
                f'<p>These fields describe the future read view.</p><ul class="field-list">{fields}</ul>',
            )
    return _layout(
        page.title,
        content,
        platform,
        root=root,
        active=page.slug,
        context=context,
    )


def denied(platform: Platform, status: int) -> str:
    title, detail = {
        403: ("Workspace access denied", "Open the configured direct loopback address."),
        404: ("Page unavailable", "This page is outside the active local workspace."),
        409: ("Workspace context changed", "Reload after verifying the local development launch."),
    }.get(
        status,
        (
            "Local workspace unavailable",
            "Start the local development preview with its server-owned read grants.",
        ),
    )
    content = f'<div class="page-intro"><h1>{escape(title)}</h1><p>{escape(detail)}</p></div>'
    return _layout(title, content, platform, root=platform_root(platform), navigation=False)
