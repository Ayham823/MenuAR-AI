"""Master Control Center sections: Overview, AI Engines, Data Center, Learning Center,
Experiments and System.

Every value comes from committed project files (`configs/roadmap.json`, `NEXT_WORK.md`,
`evaluation/**`, `configs/drive-deliveries.json`) or scoped records loaded in the browser.
Missing files give an empty state; nothing is estimated or invented.
"""

import json
import re
from html import escape
from pathlib import Path

from frontend import queue
from frontend.research import (
    ENGINE_TONES,
    _badge,
    _levels,
    _roadmap,
    data_class,
    empty,
    outcome,
    short_id,
    stats,
)
from frontend.shell import icon

ROOT = Path(__file__).resolve().parent.parent
REPOSITORY = "https://github.com/Ayham823/MenuAR-AI"
STAGE_TONES = {
    "accepted": "good",
    "open": "warn",
    "registered": "info",
    "provisional": "neutral",
    "not_started": "neutral",
}
QUEUE_TONES = {
    "Done": "good",
    "In progress": "info",
    "Ready": "info",
    "Awaiting owner": "warn",
    "Blocked": "bad",
    "Held": "neutral",
}
# Pipeline order of the eight engines; E06 feeds the next capture back to E01.
PIPELINE = ("E01", "E02", "E03", "E07", "E04", "E05", "E08")


def stage_track(data: dict) -> str:
    gates = {gate["after"]: gate for gate in data["gates"]}
    cells = []
    for stage in data["stages"]:
        tone = STAGE_TONES.get(stage["status"], "neutral")
        label = f"{stage['id']} {stage['name']}: {stage['status'].replace('_', ' ')}"
        cells.append(
            f'<li class="track-cell track-cell--{tone}" title="{escape(label, quote=True)}">'
            f'<span class="visually-hidden">{escape(label)}</span></li>'
        )
        gate = gates.get(stage["id"])
        if gate:
            glabel = f"{gate['id']} gate, {gate['scope']}: {gate['status'].replace('_', ' ')}"
            gtone = "good" if gate["status"] == "passed" else "neutral"
            cells.append(
                f'<li class="track-gate track-gate--{gtone}" title="{escape(glabel, quote=True)}">'
                f'<span class="visually-hidden">{escape(glabel)}</span></li>'
            )
    legend = "".join(
        f'<li><span class="track-cell track-cell--{tone}" aria-hidden="true"></span>{escape(name)}</li>'
        for name, tone in (
            ("Accepted", "good"),
            ("Open", "warn"),
            ("Registered", "info"),
            ("Provisional or not started", "neutral"),
        )
    )
    return (
        f'<ol class="stage-track" aria-label="35 stages and 7 gates in order">{"".join(cells)}</ol>'
        f'<ul class="track-legend">{legend}<li><span class="track-gate" aria-hidden="true"></span>Gate</li></ul>'
    )


def overview(sessions: str, current_stage: str, priorities: str) -> str:
    data = _roadmap()
    counts: dict[str, int] = {}
    for stage in data["stages"]:
        counts[stage["status"]] = counts.get(stage["status"], 0) + 1
    passed = sum(gate["status"] == "passed" for gate in data["gates"])
    working = sum(e["status"] in ("prototype", "qualified", "foundation") for e in data["engines"])
    levels = _levels() or {}
    tiles = stats(
        [
            (str(counts.get("accepted", 0)), "of 35 stages accepted", "good"),
            (f"{passed} / 7", "gates passed", "neutral"),
            (f"{working} / 8", "engines with working code", "warn"),
            (str(len(levels)), "saved levels", "neutral"),
        ]
    )
    rows = queue.load()
    if rows:
        tasks = "".join(
            f'<tr><th scope="row"><a rel="noreferrer" aria-label="{row["id"]} open pull requests on GitHub" '
            f'href="{REPOSITORY}/pulls?q=is%3Apr+is%3Aopen+in%3Atitle+{row["id"]}">'
            f"{escape(row['id'])}</a></th><td>{escape(row['work'])}</td>"
            f"<td>{_badge(row['state'], QUEUE_TONES.get(row['state'], 'neutral'))}</td>"
            f"<td>{escape(row['depends'])}</td></tr>"
            for row in rows
        )
        task_table = (
            f"<p>{len(rows)} tasks from <code>NEXT_WORK.md</code> in priority order. "
            f'<a rel="noreferrer" href="{REPOSITORY}/issues/189">Team assignments</a> on GitHub. '
            "Select an ID to see open pull requests.</p>"
            '<div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels"><thead><tr><th scope="col">ID</th>'
            '<th scope="col">Work</th><th scope="col">State</th><th scope="col">Depends on</th>'
            f"</tr></thead><tbody>{tasks}</tbody></table></div>"
        )
        blockers = [row for row in rows if row["blocking"]]
        block_list = (
            "".join(
                f"<li><strong>{escape(row['id'])}</strong> {_badge(row['state'], QUEUE_TONES.get(row['state'], 'neutral'))}"
                f"<p>{escape(row['entry'])}</p></li>"
                for row in blockers
            )
            if blockers
            else "<li>No blocked work in the queue.</li>"
        )
    else:
        task_table = empty(
            "The execution queue is not in this build",
            "Open NEXT_WORK.md in a repository checkout, or run <code>python -m scripts.resume</code>.",
        )
        block_list = "<li>Unknown without the queue.</li>"
    return f"""<section class="hero hero--compact">
      <div class="hero-copy"><p class="eyebrow"><span></span>{escape(current_stage)}</p>
        <h1>Project Overview</h1>
        <p class="hero-summary">Stages, gates, engines, tasks and blockers of MenuAR AI from the committed roadmap and queue.</p>
        <p class="actions"><a class="button button--hero" href="/control/roadmap">{icon("flag")} Stages &amp; Gates</a>
        <a class="button button--secondary button--hero" href="/control/engines">{icon("chip")} AI Engines</a></p>
      </div><div class="hero-art" aria-hidden="true"><div class="art-grid"></div><div class="art-rings"></div><div class="art-cube"></div></div>
    </section>
    <div class="section">{tiles}</div>
    <section class="panel"><h2>Progress through 35 stages and 7 gates</h2>
      <p>Status as of {escape(data["as_of"])}. <a href="/control/roadmap">Open every stage</a>.</p>
      {stage_track(data)}</section>
    <div class="dashboard-grid">
      <section class="panel"><h2>Tasks</h2>{task_table}</section>
      <div class="side-stack"><section class="panel"><h2>Blockers</h2><ul class="blocker-list">{block_list}</ul></section>{priorities}</div>
    </div>{sessions}"""


def pipeline() -> str:
    engines = {e["id"]: e for e in _roadmap()["engines"]}
    nodes = []
    for position, ident in enumerate(PIPELINE):
        engine = engines[ident]
        tone = ENGINE_TONES.get(engine["status"], "neutral")
        nodes.append(
            f'<li><a class="pipe-node pipe-node--{tone}" href="#engine-{ident}" data-engine="{ident}">'
            f'<span class="stage-id">{ident}</span><strong>{escape(engine["name"])}</strong>'
            f"{_badge(engine['status'], tone)}</a></li>"
        )
        if position < len(PIPELINE) - 1:
            nodes.append(f'<li class="pipe-arrow" aria-hidden="true">{icon("arrow")}</li>')
    loop = engines["E06"]
    loop_tone = ENGINE_TONES.get(loop["status"], "neutral")
    details = json.dumps(
        {
            ident: {
                "name": e["name"],
                "status": e["status"],
                "summary": e["summary"],
                "stages": e["stages"],
                "levels": [[short_id(level), level] for level in e["levels"]],
            }
            for ident, e in engines.items()
        }
    ).replace("<", "\\u003c")
    return f"""<section class="panel"><h2>Pipeline</h2>
      <p class="hint">Select an engine for its state, stages and saved evidence.</p>
      <div class="pipe-track" tabindex="0" role="region" aria-label="Engine pipeline"><ol class="pipeline">{"".join(nodes)}</ol></div>
      <p class="pipe-loop"><span class="pipe-return" aria-hidden="true">{icon("refresh")}</span>
        <a class="pipe-node pipe-node--{loop_tone}" href="#engine-E06" data-engine="E06">
        <span class="stage-id">E06</span><strong>{escape(loop["name"])}</strong>{_badge(loop["status"], loop_tone)}</a>
        <span class="hint">chooses the next view and feeds it back to E01 capture.</span></p>
      <div class="pipe-detail" id="pipe-detail" role="status" aria-live="polite"></div>
      <script type="application/json" id="engine-data">{details}</script>
      <script type="module" src="/workspace-static/pipeline.js"></script>
    </section>"""


def _sources() -> list[dict]:
    """Data sources named in committed evaluation files, with their recorded licence."""
    found = []
    for path in sorted((ROOT / "evaluation").glob("*/*.json")):
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        dataset = data.get("dataset") if isinstance(data.get("dataset"), dict) else {}
        source = data.get("source") if isinstance(data.get("source"), dict) else {}
        name = dataset.get("name") or source.get("dataset")
        licence = dataset.get("license") or source.get("license") or data.get("license")
        if not name and isinstance(licence, str):
            name = licence.split("(", 1)[-1].rstrip(")") if "(" in licence else None
        if not name and "capture" in data:
            name = "Owner phone photos"
        found.append(
            {
                "file": path.relative_to(ROOT).as_posix(),
                "name": name or "Unnamed source",
                "licence": licence or "Owner's own photos; private, not committed or published",
                "class": data.get("data_class") or data.get("classification") or "unknown",
            }
        )
    return found


def data_sources() -> str:
    rows = _sources()
    if not rows:
        return (
            '<section class="panel"><h2>Data sources and licences</h2>'
            + empty(
                "No evaluation files in this build",
                "Run the workspace from a repository checkout to see recorded sources.",
            )
            + "</section>"
        )
    body = "".join(
        f"<tr><th scope='row'>{escape(row['name'])}</th><td>{escape(row['licence'])}</td>"
        f"<td>{data_class(row['class'])}</td>"
        f'<td><a href="{REPOSITORY}/blob/main/{escape(row["file"], quote=True)}"><code>{escape(row["file"])}</code></a></td></tr>'
        for row in rows
    )
    return f"""<section class="panel"><h2>Data sources and licences</h2>
      <p>From the committed evaluation files. Raw images, videos and private photos are never
      stored in the repository; Locked Test material stays under separate custody.</p>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels"><thead><tr><th scope="col">Source</th>
      <th scope="col">Licence</th><th scope="col">Class</th><th scope="col">Saved file</th></tr></thead>
      <tbody>{body}</tbody></table></div></section>"""


def models(phone) -> str:
    entries = getattr(phone, "entries", None) if phone is not None else None
    items = [e for e in (entries or {}).values() if getattr(e, "kind", "") == "model"]
    if not items:
        return (
            '<section class="panel"><h2>3D models</h2>'
            + empty(
                "No packaged 3D model is being shared",
                "Packaged phone AR models (sparse points, display-only scale) are listed while the "
                "workspace runs with <code>--phone-ar</code>. Package one with "
                "<code>python -m scripts.phone_ar import-ply</code>.",
            )
            + "</section>"
        )
    rows = "".join(
        f"<tr><th scope='row'>{escape(e.title)}</th><td>{_badge(e.label, e.tone)}</td>"
        f"<td>{escape(e.scale or 'unknown')}</td><td>{escape(e.detail)}</td></tr>"
        for e in items
    )
    return f"""<section class="panel"><h2>3D models</h2><div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels">
      <thead><tr><th scope="col">Model</th><th scope="col">Class</th><th scope="col">Scale</th>
      <th scope="col">Detail</th></tr></thead><tbody>{rows}</tbody></table></div></section>"""


def paused(name: str, docs: tuple[tuple[str, str], ...]) -> str:
    links = "".join(
        f'<li><a href="{REPOSITORY}/blob/main/{escape(path, quote=True)}">{escape(label)}</a></li>'
        for label, path in docs
    )
    return f"""<p class="notice notice--paused">{_badge("Not in active development", "warn")}
      {escape(name)} is kept as research and future work (owner decision, 2026-12-16). Nothing is
      deleted; the documents and any saved results stay available here.</p>
    <section class="panel"><h2>Research records</h2><ul class="doc-list">{links}</ul></section>"""


def weights() -> str:
    engines = {e["id"]: e for e in _roadmap()["engines"]}
    held = engines["E07"]
    return f"""<section class="panel"><h2>Weights and releases</h2>
      <p>No model weights are released or stored in the repository. {escape(held["name"])} ({held["id"]}):
      {escape(held["summary"])} Reviewed promotion and rollback are not available.</p></section>"""


RATIO = re.compile(r"^of (\d+) ")


def charts() -> str:
    """Horizontal bars for saved metrics recorded as 'k of N' values; nothing is derived."""
    levels = _levels() or {}
    blocks = []
    for ident, level in list(levels.items())[::-1]:
        bars = []
        for name, metric in level["metrics"].items():
            unit = metric.get("unit") or ""
            match = RATIO.match(unit + " ")
            value = metric["value"]
            if not match or not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            total = int(match.group(1))
            if total <= 0:
                continue
            share = max(0.0, min(1.0, value / total))
            bars.append(
                f'<li><span class="bar-label">{escape(name.replace("_", " "))}</span>'
                f'<meter min="0" max="{total}" value="{value}" aria-label="{escape(name, quote=True)}: {value} {escape(unit, quote=True)}"></meter>'
                f'<span class="bar-value">{value} {escape(unit)} · {round(share * 100)}%</span></li>'
            )
        values = [
            (name, metric)
            for name, metric in level["metrics"].items()
            if not RATIO.match((metric.get("unit") or "") + " ")
            and isinstance(metric["value"], (int, float))
            and not isinstance(metric["value"], bool)
        ]
        tiles = "".join(
            f'<div class="stat stat--neutral"><dd>{escape(str(metric["value"]))}</dd>'
            f"<dt>{escape(name.replace('_', ' '))}{' · ' + escape(metric['unit']) if metric.get('unit') else ''}</dt></div>"
            for name, metric in values
        )
        if bars or tiles:
            body = (f'<ul class="bars">{"".join(bars)}</ul>' if bars else "") + (
                f'<dl class="stats stats--compact">{tiles}</dl>' if tiles else ""
            )
            blocks.append(
                f'<details class="panel advanced chart-block"{" open" if not blocks else ""}>'
                f"<summary>{escape(short_id(ident))} · {escape(level['title'])} "
                f"{data_class(level['classification'])} {outcome(level['outcome'])}</summary>"
                f"{body}</details>"
            )
    if not blocks:
        return (
            '<section class="panel"><h2>Charts</h2>'
            + empty("No ratio metrics saved", "Charts appear for saved metrics recorded as k of N.")
            + "</section>"
        )
    return (
        '<section class="section"><div class="section-head"><h2>Saved metrics as charts</h2>'
        '<a href="/ai/compare">Compare two levels</a></div>'
        '<p class="hint">Bars show saved values recorded as k of N; other saved numbers are shown as '
        "values. Newest first; negative results are kept.</p>" + "".join(blocks) + "</section>"
    )


def _delivery_count(delivery: dict) -> object:
    """Expected artifacts of a handoff delivery, or archive members of a split bundle."""
    archive = delivery.get("archive")
    if isinstance(archive, dict):
        return archive.get("expected_members", "?")
    return delivery.get("expected_artifacts", "?")


def deliveries() -> str:
    try:
        data = json.loads((ROOT / "configs" / "drive-deliveries.json").read_text("utf-8"))
        items = data["deliveries"]
    except (OSError, ValueError, KeyError):
        items = []
    if not items:
        return (
            '<section class="panel"><h2>Sync and deliveries</h2>'
            + empty(
                "No pinned deliveries in this build",
                "Pinned Google Drive deliveries are listed in configs/drive-deliveries.json.",
            )
            + "</section>"
        )
    rows = "".join(
        f"<tr><th scope='row'>{escape(str(d.get('version', '?')))}</th><td>{escape(str(d.get('drive_folder', '')))}</td>"
        f"<td>{escape(str(_delivery_count(d)))}</td><td>{escape(str(d.get('scope', '')))}</td></tr>"
        for d in items
    )
    return f"""<section class="panel"><h2>Sync and deliveries</h2>
      <p>Approved Google Drive deliveries pinned by hash. Both computers restore the same pinned
      delivery with <code>python -m scripts.resume --drive-dir &lt;folder&gt; --restore-into &lt;new folder&gt;</code>;
      pins are never edited.</p>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels"><thead><tr><th scope="col">Version</th>
      <th scope="col">Drive folder</th><th scope="col">Artifacts</th><th scope="col">Scope</th></tr></thead>
      <tbody>{rows}</tbody></table></div></section>"""
