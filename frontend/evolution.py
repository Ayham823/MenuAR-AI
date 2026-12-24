"""AI Evolution: one template for every saved level and engine version, and the level comparison.

Values come from the committed ledger (``evaluation/levels.json``), verified local packages and
recorded local trials. Nothing here computes, estimates or invents a result.
"""

import json
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from html import escape

from frontend import versions
from frontend.components import (
    ASSETS,
    EVIDENCE,
    EVIDENCE_GROUPS,
    STATUS,
    Filter,
    badge,
    brief,
    button,
    collection,
    commit,
    document,
    entry,
    evidence,
    evidence_group,
    facts,
    link,
    metric_bars,
    more,
    panel,
    short_id,
    state,
    stats,
    status,
)
from frontend.shell import icon

VIEWER = f'<script type="module" src="{ASSETS}/model-viewer.js"></script>'
NO_LEDGER = state(
    "empty",
    "The levels ledger is not available in this build",
    "Run the workspace from a repository checkout to view saved levels.",
)


def saved_levels() -> dict[str, dict]:
    from scripts.levels import load

    try:
        return load()
    except (OSError, ValueError, KeyError):
        return {}


def packages(saved: Iterable, level: str) -> list:
    """Verified local 3D packages made by a level or version, in saved order."""
    return [item for item in saved if item.level == level]


def model_address(ident: str) -> str:
    return f"/ai/3d-ar?model={ident}"


def preview(item, label: str = "") -> str:
    """3D preview that ``model-viewer.js`` loads only when it comes into view."""
    name = escape(label or item.title, quote=True)
    return (
        '<div class="result-thumb"><canvas class="model-canvas model-canvas--thumb" '
        f'data-model="{escape(item.ident, quote=True)}" width="320" height="180" role="img" '
        f'aria-label="3D preview of {name}"></canvas><span class="thumb-tag">{icon("cube")} 3D</span></div>'
    )


def _headline(level: dict) -> str:
    """The first saved value fills the picture of a level that has no 3D result."""
    name, metric = next(iter(level["metrics"].items()))
    return (
        f'<div class="result-thumb result-thumb--{evidence_group(level["classification"])}">'
        f'<strong class="thumb-value">{escape(brief(metric))}</strong>'
        f"<span>{escape(name.replace('_', ' '))}</span></div>"
    )


def level_card(level: dict, models: Sequence = (), attributes: str = "") -> str:
    """Compact card of a level. The full record stays in its template."""
    ident = level["id"]
    metrics = list(level["metrics"].items())
    shown = metrics[:3] if models else metrics[1:4]
    rows = "".join(
        f"<li><span>{escape(name.replace('_', ' '))}</span><b>{escape(brief(metric))}</b></li>"
        for name, metric in shown
    )
    address = f"/ai/evolution#level-{escape(ident, quote=True)}"
    view = ""
    if models:
        target = escape(model_address(models[0].ident), quote=True)
        view = f'<a class="card-action" href="{target}">{icon("cube")} Open in 3D</a>'
    return f"""<article class="result-card"{attributes}>{preview(models[0], level["title"]) if models else _headline(level)}
      <header><span class="result-id">{escape(short_id(ident))}</span> {evidence(level["classification"])} {status(level["outcome"])}</header>
      <h3><a href="{address}">{escape(level["title"])}</a></h3>
      <p class="result-meta">{escape(level["stage"])} · {escape(", ".join(level["engines"]) or "no engine")}</p>
      <ul class="result-metrics">{rows}</ul>
      <p class="card-actions">{view}<a class="card-action" href="{address}">View results and evidence</a></p></article>"""


@dataclass(frozen=True, slots=True)
class Record:
    """One level or engine version in the common template. Every field but the plain text is markup."""

    anchor: str
    tag: str
    title: str
    badges: str
    results: str
    limits: str
    evidence: Sequence[tuple[str, str]]
    models: Sequence
    phone: str
    actions: str
    kind: str = ""


def _models(record: Record) -> str:
    if not record.models:
        return state("empty", "No 3D result", "No 3D package of this record is on this computer.")
    tiles = "".join(
        f'<a class="model-tile" href="{escape(model_address(item.ident), quote=True)}">{preview(item)}'
        f"<span>{escape(item.title)}</span></a>"
        for item in record.models[:3]
    )
    rest = len(record.models) - 3
    every = (
        f'<p class="hint">{link("/ai/3d-ar", f"{rest} more in the 3D library")}</p>'
        if rest > 0
        else ""
    )
    return f'<div class="model-tiles">{tiles}</div>{every}'


def template(record: Record) -> str:
    """The one layout of every level and version: results, limits, 3D, evidence, phone, actions."""
    return f"""<details class="level-card{record.kind}" id="{escape(record.anchor, quote=True)}">
      <summary><span class="result-id">{escape(record.tag)}</span>
        <h3 class="level-title">{escape(record.title)}</h3><span class="level-badges">{record.badges}</span></summary>
      <div class="level-body">
        <section><h4>Results</h4>{record.results}</section>
        <section><h4>3D result</h4>{_models(record)}</section>
        <section><h4>Limits</h4><p class="level-limits">{escape(record.limits or "None recorded.")}</p></section>
        <section><h4>Phone</h4>{record.phone}</section>
        <section class="level-evidence"><h4>Evidence and reproduction</h4>{facts(record.evidence)}</section>
      </div>
      <p class="actions">{record.actions}</p></details>"""


def _phone(phone, ident: str) -> str:
    found = phone.level_qr(ident) if phone is not None and hasattr(phone, "level_qr") else None
    if found is None:
        return (
            '<p class="hint">Start the workspace with <code>--phone-ar</code> for a phone QR '
            '(<a href="/ai/qr">QR &amp; Sharing</a>).</p>'
        )
    address, svg = found
    return (
        f'<div class="phone-qr">{svg}</div>'
        f'<p><a href="{escape(address, quote=True)}">Open on phone</a></p>'
    )


def _level_record(level: dict, models: Sequence, phone) -> Record:
    ident = level["id"]
    known = EVIDENCE.get(level["classification"])
    if level["reproduce"]:
        reproduce = f"<code>python -m scripts.levels reproduce {escape(ident)}</code>"
    else:
        reproduce = escape(level.get("reproduce_note") or "Not recorded.")
    sources = " · ".join(
        f'<a rel="noreferrer" href="{escape(source, quote=True)}">source {index}</a>'
        for index, source in enumerate(level["sources"], 1)
    )
    engines = ", ".join(
        f'<a href="/control/engines#engine-{escape(name, quote=True)}">{escape(name)}</a>'
        for name in level["engines"]
    )
    view = button(model_address(models[0].ident), "Open in 3D", "cube") if models else ""
    return Record(
        anchor=f"level-{ident}",
        tag=short_id(ident),
        title=level["title"],
        badges=f"{badge(level['stage'])} {evidence(level['classification'])} {status(level['outcome'])}",
        results=metric_bars(level["metrics"]),
        limits=level["limitations"],
        evidence=(
            ("Measured on", escape(known.meaning if known else level["classification"])),
            ("Stage and engines", f"{escape(level['stage'])} · {engines or 'no engine'}"),
            ("Commit", commit(level["commit"])),
            ("Reproduce", reproduce),
            ("Sources", sources),
        ),
        models=models,
        phone=_phone(phone, ident),
        actions=view + button(f"/ai/compare?first={short_id(ident)}", "Compare", "compare"),
    )


@dataclass(frozen=True, slots=True)
class TrialModel:
    """A 3D result named by a recorded trial. Its files are checked when the viewer asks for it."""

    ident: str
    title: str


@dataclass(slots=True)
class Trials:
    """How the recorded local trials of one version ended, and their 3D results, newest first."""

    ended: Counter = field(default_factory=Counter)
    models: list[TrialModel] = field(default_factory=list)


def local_trials(lab) -> dict[str, Trials]:
    found: dict[str, Trials] = {}
    for record in lab.history() if lab else ():
        for ident, trial in record["trials"].items():
            version = found.setdefault(ident, Trials())
            version.ended[str(trial.get("status"))] += 1
            if trial.get("status") == "succeeded" and trial.get("model"):
                title = f"Trial of {record['created'][:10]} · {record['dish']}"
                version.models.append(TrialModel(trial["model"], title))
    return found


def _version_record(version, models: Sequence, trials: Trials) -> Record:
    models = [*models, *trials.models]
    total = sum(trials.ended.values())
    outcome = "".join(
        f"<li>{status(name)} <b>{count}</b></li>" for name, count in trials.ended.items()
    )
    results = (
        f"<p>{total} recorded {'trial' if total == 1 else 'trials'} on this computer.</p>"
        f'<ul class="outcome-list">{outcome}</ul>'
        if total
        else '<p class="hint">No trial of this version is recorded on this computer.</p>'
    )
    files = " · ".join(document(name, commit=version.commit) for name in version.sources)
    run = button(f"/ai/playground/runs?version={version.ident}", "Trials in Playground", "flask")
    view = button(model_address(models[0].ident), "Open in 3D", "cube") if models else ""
    return Record(
        anchor=f"version-{version.ident}",
        tag=version.ident,
        title=version.title,
        badges=badge(version.output, "info"),
        results=f"<p>{escape(version.summary)}</p>{results}",
        limits=version.limits,
        evidence=(
            ("Commit", commit(version.commit)),
            ("Source files", files),
            (
                "Steps",
                "<ol class='plain-list'>"
                + "".join(f"<li>{escape(name)}</li>" for name, _ in version.steps)
                + "</ol>"
                if version.steps
                else "",
            ),
        ),
        models=models,
        phone='<p class="hint">Open a 3D result to share it with a phone.</p>',
        actions=view + run,
        kind=" level-card--row",
    )


def bread_gallery(entries, phone) -> str:
    """Three versions on the same 14 photos, with each original beside its 3D result."""
    from frontend.models import bread_phone_capture

    changes = (
        ("Sparse reconstruction", "COLMAP triangulated matching points across the input views."),
        ("Surface v1", "A connected mesh carries a photo texture. Hidden sides are inferred."),
        ("Surface v2", "Hole closure, outline walls, roughness and occlusion maps."),
    )
    cards = []
    for item, (title, change) in zip(entries, changes, strict=True):
        ident = escape(item.ident, quote=True)
        photo = f"/ai/models/{ident}/bread-photo/0"
        mesh = item.manifest.get("mesh")
        metric = (
            f"{mesh['triangles']:,} triangles · {mesh['texture_px']} px texture"
            if mesh
            else f"{item.manifest['input']['points_kept']:,} displayed points"
        )
        found = phone.model_qr(item.ident) if phone and hasattr(phone, "model_qr") else None
        code = f'<div class="qr-code">{found[1]}</div>' if found else ""
        cards.append(f"""<article class="result-card">
          <h4>{title}</h4>
          <div class="dish-pair"><a href="{photo}" target="_blank" rel="noopener">
          <img loading="lazy" src="{photo}" alt="Original bread photo, first of 14"></a>{preview(item, title)}</div>
          <p class="result-meta">Original photo · Drag the 3D preview</p>
          <p>{escape(change)}</p><strong>{metric}</strong>
          <a class="card-action" href="{escape(model_address(item.ident), quote=True)}">{icon("cube")} Open in 3D</a>
          <a class="card-action" rel="ar" href="/ai/models/{ident}/download/usdz"><img loading="lazy" src="{photo}" width="28" height="28" alt=""> iPhone AR · USDZ</a>
          {code}<p class="hint">Physical AR evidence pending · Display scale</p></article>""")
    first = escape(entries[0].ident, quote=True)
    photos = "".join(
        f'<a href="/ai/models/{first}/bread-photo/{i}" target="_blank" rel="noopener">'
        f'<img loading="lazy" src="/ai/models/{first}/bread-photo/{i}" alt="Bread photo {i + 1}"></a>'
        for i in range(14)
    )
    capture = (
        more(
            "iPhone AR photo · Version unconfirmed",
            f'<img loading="lazy" class="bread-capture" src="/ai/models/{first}/bread-phone" '
            'alt="Bread displayed in AR above a laptop on an iPhone">'
            "<p>Owner capture. The exact model version is unknown.</p>",
        )
        if bread_phone_capture()
        else ""
    )
    return f"""<p>Nutrition5k · Google Research · Camera A ·
        <a rel="noreferrer" href="https://github.com/google-research-datasets/Nutrition5k">Source</a> ·
        <a rel="noreferrer" href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>
        <div class="result-grid bread-grid">{"".join(cards)}</div>
        {more("All 14 original photos", f'<div class="photo-strip">{photos}</div>')}{capture}"""


def _versions(saved: Sequence, phone, lab) -> str:
    from frontend.models import bread_comparison

    comparison = bread_comparison(saved)
    shared = dict(
        zip(
            ("colmap-sparse-v1", "colmap-surface-v1", "colmap-surface-v2"),
            comparison[0] if comparison else (),
            strict=False,
        )
    )
    trials = local_trials(lab)
    cards = []
    for version in versions.catalogue():
        models = packages(saved, version.ident)
        if version.ident in shared and shared[version.ident] not in models:
            models = [shared[version.ident], *models]
        cards.append(
            template(_version_record(version, models, trials.get(version.ident, Trials())))
        )
    known = set(versions.KNOWN) | set(saved_levels())
    others = Counter(item.level for item in saved if item.level and item.level not in known)
    rest = (
        '<p class="hint">Saved 3D results also name versions that this build does not run: '
        + ", ".join(f"<code>{escape(name)}</code> ({count})" for name, count in others.items())
        + f". {link('/ai/3d-ar', 'Open them in the 3D library')}</p>"
        if others
        else ""
    )
    bread = (
        more(
            "One bread dish · 14 shared photos · three versions side by side",
            bread_gallery(comparison[0], phone),
            kind="panel advanced",
            ident="bread",
        )
        if comparison
        else ""
    )
    return f'<div class="version-list">{"".join(cards)}</div>{rest}{bread}'


def releases() -> str:
    """Weights and release state of the engine that would need them."""
    from frontend.roadmap import load

    held = next(engine for engine in load()["engines"] if engine["id"] == "E07")
    return panel(
        "Weights and releases",
        f"<p>No model weights are released or stored in the repository. {escape(held['name'])} "
        f"({held['id']}): {escape(held['summary'])} Model promotion and rollback remain "
        "unavailable.</p>",
        ident="releases",
    )


def page(phone=None, saved: Sequence = (), lab=None) -> str:
    levels = saved_levels()
    if not levels:
        return panel("Saved levels", NO_LEDGER) + releases()
    outcomes = Counter(level["outcome"] for level in levels.values())
    groups = Counter(evidence_group(level["classification"]) for level in levels.values())
    summary = stats(
        (
            (str(len(levels)), "saved levels", "neutral"),
            (str(groups["real"]), "on real food", "warn"),
            (str(outcomes["positive"]), "positive", "good"),
            (str(outcomes["negative"] + outcomes["mixed"]), "negative or mixed, kept", "bad"),
        )
    )
    cards, records = [], []
    linked = {ident: packages(saved, ident) for ident in levels}
    for position, (ident, level) in enumerate(reversed(levels.items())):
        cards.append(
            level_card(
                level,
                linked[ident],
                # The card carries the values; the timeline entry shares its identifier.
                entry(
                    ident,
                    group=evidence_group(level["classification"]),
                    outcome=level["outcome"],
                    engine=" ".join(level["engines"]) or "none",
                    **{"3d": "yes" if linked[ident] else "no"},
                    stage=level["stage"],
                    number=len(levels) - position,
                    title=level["title"],
                ),
            )
        )
        records.append(
            f"<li{entry(ident)}>{template(_level_record(level, linked[ident], phone))}</li>"
        )
    engines = sorted({name for level in levels.values() for name in level["engines"]})
    filters = (
        Filter(
            "group",
            "Evidence",
            tuple((key, label) for key, label in EVIDENCE_GROUPS if groups[key]),
            chips=True,
        ),
        Filter(
            "3d", "3D result", (("yes", "With 3D"),) if any(linked.values()) else (), chips=True
        ),
        Filter("outcome", "Outcome", tuple((name, STATUS[name][0]) for name in sorted(outcomes))),
        Filter("engine", "Engine", tuple((name, name) for name in engines)),
    )
    library = collection(
        "levels",
        f"""<section id="gallery" aria-label="Results gallery" data-layout-view="gallery">
          <div class="result-grid result-grid--gallery">{"".join(cards)}</div></section>
        <section id="timeline" aria-label="Timeline" data-layout-view="timeline">
          <ol class="timeline-levels">{"".join(records)}</ol></section>""",
        noun="saved levels",
        total=len(levels),
        filters=filters,
        orders=(
            ("-number", "Newest first"),
            ("number", "Oldest first"),
            ("stage", "Stage"),
            ("outcome", "Outcome"),
            ("title", "Title"),
        ),
        layouts=(("gallery", "Gallery", "grid"), ("timeline", "Timeline", "list")),
        page_size=12,
    )
    about = more(
        "About these values",
        "<p>Saved values from <code>evaluation/levels.json</code>; viewing never recomputes. "
        "Synthetic fixtures are engineering checks, real-food results were reported locally and are "
        "not independently rerun, and replica controls use public non-food replicas.</p>",
    )
    engine_versions = _versions(saved, phone, lab)
    drawn = 'data-model="' in library + engine_versions
    return f"""<nav class="subnav" aria-label="On this page"><a href="#experiments">Saved levels</a>
      <a href="#development">Engine versions</a><a href="#releases">Weights and releases</a></nav>
    <section id="experiments" class="section"><h2>Saved levels</h2>{summary}{library}{about}</section>
    <section id="development" class="section"><div class="section-head"><h2>Engine versions</h2>
      {link("/ai/playground/runs", "Compare them on the same photos")}</div>
      <p class="hint">The versions that run on this computer, in the same format as the levels.
      Previews load when a version is opened.</p>{engine_versions}</section>
    {releases()}{VIEWER if drawn else ""}"""


def compare() -> str:
    """Two saved levels side by side, drawn in the browser from the values embedded here."""
    levels = saved_levels()
    if not levels:
        return panel("Compare two saved levels", NO_LEDGER)
    options = "".join(
        f'<option value="{escape(ident, quote=True)}">{escape(short_id(ident))} · {escape(level["title"])}</option>'
        for ident, level in levels.items()
    )
    fields = ("title", "stage", "engines", "classification", "outcome", "metrics")
    saved = {ident: {key: level[key] for key in fields} for ident, level in levels.items()}
    labels = {
        "classes": {key: [item.label, item.tone] for key, item in EVIDENCE.items()},
        "outcomes": {key: tone for key, (_, tone) in STATUS.items()},
    }

    def embedded(ident: str, value: dict) -> str:
        text = json.dumps(value).replace("<", "\\u003c")
        return f'<script type="application/json" id="{ident}">{text}</script>'

    return f"""<section class="panel level-compare" aria-labelledby="level-compare-title">
      <h2 id="level-compare-title">Compare two saved levels</h2>
      <div class="compare-pickers">
        <div class="compare-side"><label for="level-first">First level</label><select id="level-first">{options}</select>
          <div class="compare-card" id="compare-card-first"></div></div>
        <div class="compare-side"><label for="level-second">Second level</label><select id="level-second">{options}</select>
          <div class="compare-card" id="compare-card-second"></div></div>
      </div>
      <p role="status" id="level-compare-status">JavaScript draws the comparison from saved values.</p>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Compared metrics"><table class="levels compare-table" id="level-compare-table" hidden></table></div>
      <p class="compare-toggle" hidden><label><input type="checkbox" id="compare-all">
        <span id="compare-all-label">Show metrics recorded in only one level</span></label></p>
      {embedded("levels-data", saved)}{embedded("level-labels", labels)}
      <script type="module" src="{ASSETS}/levels-compare.js"></script>
    </section>"""
