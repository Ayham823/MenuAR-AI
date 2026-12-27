"""Research records, Engineering and Project Control pages served by the Control workspace.

Every value comes from committed project files (``configs/roadmap.json``, ``NEXT_WORK.md``,
``evaluation/**``, ``configs/drive-deliveries.json``), from constants of the running code or from
scoped records loaded in the browser. A missing file gives an empty state; nothing is estimated.
"""

import json
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from html import escape
from pathlib import Path

from backend import level_generation as limits
from backend.operations import CostRequest, estimate_cost
from frontend import observability, queue, records, versions
from frontend.catalog import Page
from frontend.components import (
    ASSETS,
    EVIDENCE,
    EVIDENCE_GROUPS,
    RATIO,
    REPOSITORY,
    STATUS,
    Filter,
    badge,
    button,
    collection,
    commit,
    document,
    entry,
    evidence,
    evidence_group,
    level_links,
    link,
    metric_bars,
    more,
    panel,
    record_fields,
    related,
    row,
    short_id,
    state,
    state_of,
    stats,
    status,
    table,
)
from frontend.evolution import NO_LEDGER, saved_levels
from frontend.roadmap import load as roadmap
from frontend.shell import icon

ROOT = Path(__file__).resolve().parent.parent
# Pipeline order of the engines; E06 feeds the next capture back to E01.
PIPELINE = ("E01", "E02", "E03", "E07", "E04", "E05", "E08")
OWNER_PHOTOS = "Owner's own photos; private, not committed or published"


def _known(refs: Iterable[str]) -> str:
    """Links to saved levels by short ID; a level missing from this build is left out."""
    levels = {short_id(ident): ident for ident in saved_levels()}
    return level_links(levels[ref] for ref in refs if ref in levels)


def _levels_panel(title: str, note: str, refs: Sequence[str]) -> str:
    """Saved levels that hold the evidence of a page."""
    levels = {short_id(ident): level for ident, level in saved_levels().items()}
    rows = [
        (
            f'<a href="/ai/evolution#level-{escape(levels[ref]["id"], quote=True)}">{ref}</a>',
            escape(levels[ref]["title"]),
            evidence(levels[ref]["classification"]),
            status(levels[ref]["outcome"]),
        )
        for ref in refs
        if ref in levels
    ]
    if not rows:
        return ""
    return panel(
        title,
        f"<p>{escape(note)}</p>"
        + table(title, ("Level", "What was saved", "Evidence", "Outcome"), rows),
    )


# ------------------------------------------------------------------ Project Management


def stage_track(data: dict) -> str:
    gates = {gate["after"]: gate for gate in data["gates"]}

    def cell(kind: str, name: str, value: str) -> str:
        label, tone = state_of(value)
        text = escape(f"{name}: {label.lower()}", quote=True)
        return (
            f'<li class="{kind} {kind}--{tone}" title="{text}">'
            f'<span class="visually-hidden">{text}</span></li>'
        )

    cells = []
    for stage in data["stages"]:
        cells.append(cell("track-cell", f"{stage['id']} {stage['name']}", stage["status"]))
        if gate := gates.get(stage["id"]):
            cells.append(cell("track-gate", f"{gate['id']} gate, {gate['scope']}", gate["status"]))
    legend = "".join(
        f'<li><span class="track-cell track-cell--{tone}" aria-hidden="true"></span>{name}</li>'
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


def _progress(data: dict) -> str:
    counts = Counter(stage["status"] for stage in data["stages"])
    passed = sum(gate["status"] == "passed" for gate in data["gates"])
    return stats(
        (
            (str(counts["accepted"]), "of 35 stages accepted", "good"),
            (str(counts["open"]), "stage open", "warn"),
            (str(counts["registered"]), "registered", "info"),
            (str(counts["provisional"]), "provisional", "neutral"),
            (str(counts["not_started"]), "not started", "neutral"),
            (f"{passed} / 7", "gates passed", "neutral"),
        )
    )


def tasks() -> str:
    data, rows = roadmap(), queue.load()
    progress = panel(
        "Progress through 35 stages and 7 gates",
        f'<p>Status as of {escape(data["as_of"])}. <a href="/control/roadmap">Open every stage</a>.</p>'
        + stage_track(data),
    )
    if not rows:
        missing = state(
            "empty",
            "The execution queue is not in this build",
            "Open NEXT_WORK.md in a repository checkout, or run "
            "<code>python -m scripts.resume</code>.",
        )
        return progress + panel("Tasks", missing)
    counts = Counter(item["state"] for item in rows)
    columns = ("ID", "Work", "State", "Depends on", "Condition or evidence")
    body = [
        row(
            columns,
            (
                f'<a rel="noreferrer" aria-label="{item["id"]} open pull requests on GitHub" '
                f'href="{REPOSITORY}/pulls?q=is%3Apr+is%3Aopen+in%3Atitle+{item["id"]}">'
                f"{escape(item['id'])}</a>",
                escape(item["work"]),
                status(item["state"]),
                escape(item["depends"]),
                f"<small>{escape(item['entry'])}</small>",
            ),
            f' id="{escape(item["id"], quote=True)}"'
            + entry(
                item["id"],
                state=item["state"].lower().replace(" ", "-"),
                position=position,
                number=item["id"][1:],
            ),
        )
        for position, item in enumerate(rows)
    ]
    listed = collection(
        "tasks",
        table("Tasks in priority order", columns, body),
        noun="tasks",
        total=len(rows),
        filters=(
            Filter(
                "state",
                "State",
                tuple(
                    (name.lower().replace(" ", "-"), f"{name} ({n})") for name, n in counts.items()
                ),
                chips=True,
            ),
        ),
        orders=(("position", "Priority"), ("number", "ID"), ("state", "State")),
    )
    return progress + panel(
        "Tasks",
        f"<p>{len(rows)} tasks from <code>NEXT_WORK.md</code> in priority order. "
        f'<a rel="noreferrer" href="{REPOSITORY}/issues/189">Team assignments</a> on GitHub. '
        f"Select an ID to see open pull requests.</p>{listed}",
    )


def _task_links(idents: Iterable[str], states: dict[str, str]) -> str:
    """Links to the queue rows of a stage or gate, each with its state."""
    return ", ".join(
        f'<a href="/control#{ident}">{ident}</a> {escape(states.get(ident, "not listed").lower())}'
        for ident in idents
    )


def _tracks(data: dict, states: dict[str, str]) -> str:
    """The eight tracks that work side by side, with the tasks each one still has."""
    rows = []
    for track in data["tracks"]:
        members = [stage for stage in data["stages"] if stage["track"] == track["number"]]
        needed = {ident for stage in members for ident in stage["tasks"]}
        done = sum(states.get(ident) == "Done" for ident in needed)
        active = [ident for ident in states if ident in needed and states[ident] == "In progress"]
        rows.append(
            (
                f"{track['number']}. {escape(track['name'])}",
                " ".join(f'<a href="#{stage["id"]}">{stage["id"]}</a>' for stage in members),
                escape(track["result"]),
                f"{done} of {len(needed)} done",
                ", ".join(f'<a href="/control#{ident}">{ident}</a>' for ident in active) or "—",
            )
        )
    columns = ("Track", "Stages", "Final result", "Tasks", "In progress")
    return panel(
        "Eight tracks that work side by side",
        "<p>A gate holds back acceptance and claims, not development. "
        f"{document('docs/00-project/CR-019-PARALLEL-FRAMEWORK.md', 'Approved framework')}.</p>"
        + table("Tracks", columns, rows),
    )


def stages() -> str:
    data = roadmap()
    gates = {gate["after"]: gate for gate in data["gates"]}
    states = {row["id"]: row["state"] for row in queue.load()}
    phases: dict[str, list[str]] = {}

    def item(record: dict, name: str, kind: str, saved: str = "") -> str:
        attributes = entry(record["id"], status=record["status"], type=kind)
        return (
            f'<li class="{kind}" id="{record["id"]}"{attributes}><span class="stage-id">{record["id"]}</span>'
            f"<span>{escape(name)}</span>{status(record['status'])}{saved}</li>"
        )

    for stage in data["stages"]:
        saved = level_links(stage["levels"])
        listed = phases.setdefault(stage["phase"], [])
        listed.append(
            item(
                stage,
                stage["name"],
                "stage",
                f"<small>Tasks: {_task_links(stage['tasks'], states)}</small>"
                + (f"<small>Saved levels: {saved}</small>" if saved else ""),
            )
        )
        if gate := gates.get(stage["id"]):
            detail = (
                f"<small>Passes when: {escape(gate['condition'])}. "
                f"If not: {escape(gate['fallback'])}.</small>"
                f"<small>Needs: {_task_links(gate['tasks'], states)}</small>"
            )
            listed.append(item(gate, f"Gate · {gate['scope']}", "gate", detail))
    html = "".join(
        f'<section class="phase"><h3>{escape(name)}</h3><ol class="stage-list">{"".join(items)}</ol></section>'
        for name, items in phases.items()
    )
    used = Counter(stage["status"] for stage in data["stages"])
    listing = collection(
        "stages",
        f'<div class="phase-grid">{html}</div>',
        noun="stages and gates",
        total=len(data["stages"]) + len(data["gates"]),
        filters=(
            Filter(
                "status",
                "Status",
                (
                    *((name, f"{STATUS[name][0]} ({count})") for name, count in used.items()),
                    ("not_reached", f"Gates not reached ({len(gates)})"),
                ),
                chips=True,
            ),
        ),
    )
    source = (
        f"<p>Status from {document('configs/roadmap.json')} as of {escape(data['as_of'])}. Names and "
        "order follow the "
        f"{document('docs/00-project/stage-01/01.06-MASTER-BACKLOG.md', 'Master backlog')}. The MVP is "
        "a bounded engineering milestone and does not skip gates.</p>"
    )
    return (
        _progress(data) + _tracks(data, states) + panel("35 stages and 7 gates", source + listing)
    )


COMPUTE = {
    "local_cpu": ("Local CPU", "Runs on this computer."),
    "local_gpu": ("Local GPU", "Not dispatched by this workspace."),
    "cloud": ("Cloud compute", "No dispatch path exists."),
    "paid_api": ("Paid API", "No dispatch path exists."),
}


def costs() -> str:
    """The spending rule that the code enforces, asked of the code itself."""
    rows = []
    for kind, (name, detail) in COMPUTE.items():
        allowed = estimate_cost(CostRequest(compute=kind)).spending == "no_spending"
        rows.append(
            (
                name,
                badge("Allowed", "good") if allowed else badge("Blocked", "bad"),
                detail,
            )
        )
    policy = table("Spending rule by kind of compute", ("Compute", "Rule", "Detail"), rows)
    return panel(
        "What may run",
        f"<p>Only local CPU work without a rate is admitted. An estimate never authorizes spending.</p>{policy}",
    ) + panel(
        "Estimates and actual cost",
        "<p>Offline estimates require an explicit duration, rate and currency. No actual cost is "
        "recorded, so none is shown.</p>"
        '<ul class="doc-list">'
        f"<li>{document('docs/02-architecture/stage-08/OPERATIONS.md', 'Budgets and cost policy')}</li>"
        f"<li>{document('backend/operations.py', 'The rule in code')}</li></ul>",
    )


DOCUMENTS = (
    (
        "Scope and requirements",
        (
            ("docs/00-project/PROJECT_SCOPE.md", "Project scope"),
            ("docs/00-project/stage-01/01.02-REQUIREMENTS.md", "Stage 01 requirements"),
            ("docs/00-project/stage-01/01.06-MASTER-BACKLOG.md", "Master backlog"),
            ("docs/00-project/CR-007-UNIFIED-EXECUTION-PLAN.md", "Unified execution plan"),
        ),
    ),
    (
        "Architecture",
        (
            ("docs/02-architecture/EVOLVABLE-ARCHITECTURE.md", "Evolvable architecture"),
            ("docs/02-architecture/stage-04/PLATFORM-ROUTES.md", "Platform access and routes"),
            ("docs/02-architecture/stage-07/DESIGN-AND-ROUTES.md", "Interface design and routes"),
            ("docs/02-architecture/stage-05/STORAGE-AND-ACCESS.md", "Storage and access"),
        ),
    ),
    (
        "Verification and operation",
        (
            ("docs/00-project/stage-06/VERIFICATION.md", "Stage 06 verification"),
            ("docs/02-architecture/stage-08/OPERATIONS.md", "Operations and recovery"),
            ("docs/00-project/cr-017/DEVELOPMENT.md", "Development runbook"),
            ("docs/00-project/cr-017/RECOVERY.md", "Recovery"),
        ),
    ),
    (
        "Team and current work",
        (
            ("docs/handoff/START_HERE.md", "Start here"),
            ("PROJECT_STATUS.md", "Project status"),
            ("NEXT_WORK.md", "Execution queue"),
            ("docs/handoff/WHERE_THINGS_LIVE.md", "Where things live"),
        ),
    ),
)


def documents() -> str:
    groups = "".join(
        f'<section class="panel"><h2>{escape(title)}</h2><ul class="doc-list">'
        + "".join(f"<li>{document(path, label)}</li>" for path, label in items)
        + "</ul></section>"
        for title, items in DOCUMENTS
    )
    issues = related(
        "Decisions on GitHub",
        (
            (f"{REPOSITORY}/issues/189", "Project Home", "Owner decisions and approvals", "home"),
            (f"{REPOSITORY}/issues/165", "Stage 07 scope", "Scope and authorization", "shield"),
            (f"{REPOSITORY}/pulls", "Open pull requests", "Work in review", "workflow"),
        ),
    )
    return f'<div class="panel-grid">{groups}</div>{issues}'


# ------------------------------------------------------------------ AI Engines


def _pipeline(engines: dict[str, dict]) -> str:
    def node(ident: str) -> str:
        engine = engines[ident]
        return (
            f'<a class="pipe-node pipe-node--{state_of(engine["status"])[1]}" href="#engine-{ident}" '
            f'data-engine="{ident}"><span class="stage-id">{ident}</span>'
            f"<strong>{escape(engine['name'])}</strong>{status(engine['status'])}</a>"
        )

    arrow = f'<li class="pipe-arrow" aria-hidden="true">{icon("arrow")}</li>'
    nodes = arrow.join(f"<li>{node(ident)}</li>" for ident in PIPELINE)
    details = json.dumps(
        {
            ident: {
                "name": engine["name"],
                "status": state_of(engine["status"])[0],
                "summary": engine["summary"],
                "stages": engine["stages"],
                "levels": [[short_id(level), level] for level in engine["levels"]],
            }
            for ident, engine in engines.items()
        }
    ).replace("<", "\\u003c")
    return panel(
        "Pipeline",
        f"""<p class="hint">Select an engine for its state, stages and saved evidence.</p>
      <div class="pipe-track" tabindex="0" role="region" aria-label="Engine pipeline"><ol class="pipeline">{nodes}</ol></div>
      <p class="pipe-loop"><span class="pipe-return" aria-hidden="true">{icon("refresh")}</span>
        {node("E06")}<span class="hint">chooses the next view and feeds it back to E01 capture.</span></p>
      <div class="pipe-detail" id="pipe-detail" role="status" aria-live="polite"></div>
      <script type="application/json" id="engine-data">{details}</script>
      <script type="module" src="{ASSETS}/pipeline.js"></script>""",
    )


def engines() -> str:
    """The one full list of the eight engines: state, saved evidence and how to try each now."""
    items = {engine["id"]: engine for engine in roadmap()["engines"]}
    cards = []
    for ident, engine in items.items():
        trial = engine.get("try") or {}
        if trial.get("href"):
            action = link(trial["href"], trial["label"])
        elif trial.get("command"):
            action = f"Run locally: <code>{escape(trial['command'])}</code>"
        else:
            action = "Not available to try yet."
        saved = level_links(engine["levels"])
        used = ", ".join(
            f'<a href="/ai/evolution#version-{version.id}">{escape(version.title)}</a>'
            for version in versions.catalogue()
            if ident in version.engines
        )
        cards.append(
            f'<li class="engine" id="engine-{ident}"><div class="engine-head"><span class="stage-id">{ident}</span> '
            f"<strong>{escape(engine['name'])}</strong> {status(engine['status'])}</div>"
            f"<p>{escape(engine['summary'])}</p>"
            f"<small>Stages: {escape(', '.join(engine['stages']))}"
            f"{f' · Saved levels: {saved}' if saved else ' · No saved level yet'}</small>"
            f"{f'<small>Used by engine versions: {used}</small>' if used else ''}"
            f"<small>{action}</small></li>"
        )
    working = Counter(state_of(engine["status"])[0] for engine in items.values())
    summary = ", ".join(f"{count} {name.lower()}" for name, count in working.items())
    return _pipeline(items) + panel(
        "Engines: actual state",
        f"<p>{escape(summary)}. Results come from saved evidence in "
        f'<a href="/ai/evolution">AI Evolution</a>.</p><ul class="engine-list">{"".join(cards)}</ul>',
    )


def model_registry() -> str:
    rows = (
        (
            f'<a href="/ai/evolution#version-{escape(item.id)}">{escape(item.title)}</a>'
            f"<br><small><code>{escape(item.id)}</code></small>",
            escape(versions.output(item)),
            commit(item.commit),
            " ".join(document(name, commit=item.commit) for name in item.sources),
        )
        for item in versions.catalogue()
    )
    return panel(
        "Pinned engine versions",
        "<p>Each version runs from its own commit, so an earlier version stays runnable. These "
        "versions use no trained weights. Model promotion and rollback remain unavailable.</p>"
        + table("Pinned engine versions", ("Version", "Output", "Commit", "Source files"), rows),
    )


def pipelines() -> str:
    def flow(item) -> str:
        steps = "".join(
            f'<li class="step"><span class="step-number">{number}</span><div><strong>{escape(name)}</strong>'
            f"<p>{escape(detail)}</p></div></li>"
            for number, (name, detail) in enumerate(item.steps, 1)
        )
        steps = (
            f'<ol class="stepper">{steps}</ol>'
            if steps
            else '<p class="hint">No steps are recorded for this version.</p>'
        )
        files = " · ".join(document(name, commit=item.commit) for name in item.sources)
        return (
            f'<section class="panel"><div class="section-head"><h2>{escape(item.title)}</h2>'
            f"{link(f'/ai/evolution#version-{item.id}', 'Results')}</div>"
            f"<p>{escape(item.summary)}</p>{steps}"
            f'<p class="hint">Source files at {commit(item.commit)}: {files}</p></section>'
        )

    return "".join(flow(item) for item in versions.catalogue())


FILES = (
    ("configs/roadmap.json", "Status of the 35 stages, 7 gates and 8 engines"),
    ("configs/drive-deliveries.json", "Hashes of the approved Google Drive deliveries"),
    ("evaluation/levels.json", "Saved levels with their results and commits"),
    ("uv.lock", "Exact Python packages"),
    ("compose.yaml", "Workspace and engine containers with their limits"),
)


def configurations() -> str:
    packages = table(
        "Pinned engine packages",
        ("Package", "Pinned version"),
        (
            (f"<code>{escape(name)}</code>", escape(pin))
            for name, pin in limits.ENGINE_VERSIONS.items()
        ),
    )
    settings = table(
        "Generation limits",
        ("Setting", "Value"),
        (
            ("Photos per run", f"{limits.MIN_IMAGES} to {limits.MAX_IMAGES} JPEGs"),
            ("Largest photo", f"{limits.MAX_IMAGE_BYTES // 1024**2} MiB"),
            ("All photos of a run", f"{limits.MAX_PHOTO_BYTES // 1024**2} MiB"),
            ("Time limit of Generate 3D", f"{limits.TIMEOUT // 60} minutes"),
        ),
    )
    files = table(
        "Committed configuration files",
        ("File", "What it fixes"),
        ((document(path), escape(detail)) for path, detail in FILES),
    )
    return (
        f'<div class="panel-pair">{panel("Pinned engine packages", packages)}'
        f"{panel('Generation limits', settings)}</div>"
        + panel(
            "Configuration files",
            "<p>Settings change through a reviewed commit, not from this page.</p>" + files,
        )
    )


# ------------------------------------------------------------------ Data Center


def _sources() -> list[dict]:
    """Data sources named in committed evaluation files, with their recorded licence."""
    found: dict[str, dict] = {}
    for path in sorted((ROOT / "evaluation").glob("*/*.json")):
        try:
            data = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        dataset, source = data.get("dataset"), data.get("source")
        name = licence = None
        if isinstance(dataset, dict):
            name, licence = dataset.get("name"), dataset.get("license")
        elif isinstance(source, dict):
            name, licence = source.get("dataset"), source.get("license")
        elif isinstance(dataset, str):
            # "Nutrition5k side_angles dish_… (CC BY 4.0, Google Research)"
            name, _, rest = dataset.partition("(")
            licence = rest.rstrip(") ").split(",")[0] or None
        elif isinstance(data.get("license"), str):
            # "CC BY 4.0 (Nutrition5k, Google Research)"
            licence, _, rest = data["license"].partition("(")
            name = rest.rstrip(") ").split(",")[0] or None
        elif "capture" in data:
            name, licence = "Owner phone photos", OWNER_PHOTOS
        # One dataset is written with its paper or with one dish in some files.
        short = "Nutrition5k" if (name or "").startswith("Nutrition5k") else (name or "").strip()
        key = short or path.name
        item = found.setdefault(
            key,
            {
                "name": short or "Unnamed source",
                "licence": (licence or "No licence recorded").strip(),
                "classes": [],
                "files": [],
            },
        )
        kind = data.get("data_class") or data.get("classification") or "unknown"
        if kind not in item["classes"]:
            item["classes"].append(kind)
        item["files"].append(path.relative_to(ROOT).as_posix())
    return list(found.values())


def datasets() -> str:
    rows = _sources()
    if not rows:
        body = state(
            "empty",
            "No evaluation files in this build",
            "Run the workspace from a repository checkout to see recorded sources.",
        )
    else:
        body = (
            "<p>From the committed evaluation files. Raw images, videos and private photos are never "
            "stored in the repository; Locked Test material stays under separate custody.</p>"
            + table(
                "Data sources and licences",
                ("Source", "Licence", "Class", "Saved files"),
                (
                    (
                        escape(item["name"]),
                        escape(item["licence"]),
                        " ".join(evidence(kind) for kind in item["classes"]),
                        "<br>".join(document(path) for path in item["files"]),
                    )
                    for item in rows
                ),
            )
        )
    return (
        panel("Data sources and licences", body)
        + _levels_panel(
            "Saved levels that used this data",
            "Replica controls are not food evidence.",
            ("L10", "L11", "L12", "L13", "L14"),
        )
        + panel(
            "What a dataset record holds",
            record_fields(
                (
                    "Dataset version and exact parent",
                    "Source rights and declared split",
                    "Reference eligibility and provenance",
                )
            ),
        )
    )


def sessions() -> str:
    return records.sessions("/control/sessions") + related(
        "Related pages",
        (
            ("/ai/studio", "AI Studio", "Capture photos and save a session", "camera"),
            ("/control/capture-scale", "Capture & Scale", "What the checks can state", "ruler"),
            ("/control/quality", "Quality & Evidence", "How evidence is classed", "shield"),
        ),
    )


def capture_scale() -> str:
    engine = next(item for item in roadmap()["engines"] if item["id"] == "E04")
    rows = (
        (
            "Overlap between photos",
            status("available"),
            "Every new photo is matched against every kept photo in AI Studio.",
        ),
        (
            "Next view",
            status("heuristic"),
            "The session asks for the view that links weak photos.",
        ),
        (
            "Printed marker",
            status("unverified"),
            "Local surface runs can read a printed marker of known size. No size claim is verified.",
        ),
        ("Metric scale", status(engine["status"]), escape(engine["summary"])),
    )
    return panel(
        "What can be stated today",
        "<p>Capture and processing status are readable. Metric scale values and scientific "
        "confidence require research evidence.</p>"
        + table("Capture and scale checks", ("Check", "State", "Detail"), rows),
    ) + _levels_panel(
        "Saved capture evidence",
        "Failed overlap is kept, because it shows which views do not work.",
        ("L07", "L08", "L12", "L13"),
    )


def quality() -> str:
    levels = saved_levels()
    counts = Counter(level["classification"] for level in levels.values())
    outcomes = Counter(level["outcome"] for level in levels.values())
    engine = next(item for item in roadmap()["engines"] if item["id"] == "E05")
    rows = (
        (evidence(kind), str(counts[kind]), escape(item.meaning)) for kind, item in EVIDENCE.items()
    )
    figures = stats(
        (
            (
                str(outcomes["positive"]),
                "positive levels",
                "good",
                "/ai/evolution?outcome=positive",
            ),
            (str(outcomes["mixed"]), "mixed levels", "warn", "/ai/evolution?outcome=mixed"),
            (
                str(outcomes["negative"]),
                "negative levels, kept",
                "bad",
                "/ai/evolution?outcome=negative",
            ),
        )
    )
    return figures + panel(
        "How saved evidence is classed",
        "<p>The class says what a result was measured on, not how good it is. Private evidence "
        "payloads and scientific verification stay outside this view.</p>"
        + table("Evidence classes", ("Class", "Saved levels", "Meaning"), rows)
        + f"<p>{status(engine['status'])} {escape(engine['id'])} · {escape(engine['summary'])}</p>",
    )


# ------------------------------------------------------------------ Experiments and research


METHODS = (
    ("rootsift_dense", "RootSIFT-dense"),
    ("affine_sift", "Affine-SIFT"),
    ("sift", "SIFT"),
    ("orb", "ORB"),
    ("p03", "P03"),
)


def support_matrix(levels: dict[str, dict]) -> str:
    """Saved 'k of N pairs' support, one row per set of photos and one column per method."""
    found: dict[tuple[str, str, int], dict[str, float]] = {}
    for ident, level in levels.items():
        for name, metric in level["metrics"].items():
            total = re.fullmatch(r"of (\d+) pairs", metric.get("unit") or "")
            if not total or not name.endswith("_supported"):
                continue
            base = name.removesuffix("_supported")
            method = next((key for key, _ in METHODS if base.endswith(f"_{key}")), None)
            if method:
                views = base.removesuffix(f"_{method}").replace("_", " ")
                found.setdefault((ident, views, int(total[1])), {})[method] = metric["value"]
    rows = []
    for (ident, views, total), values in found.items():
        cells = []
        for key, _ in METHODS:
            if key not in values:
                cells.append('<span class="heat heat--none">Not tried</span>')
                continue
            share = max(0, min(100, round(values[key] / total * 100)))
            cells.append(
                f'<span class="heat heat--{min(4, share // 20)}">{values[key]} of {total}'
                f"<small>{share}%</small></span>"
            )
        rows.append(
            (
                f'<a href="/ai/evolution#level-{escape(ident, quote=True)}">{escape(short_id(ident))}</a> '
                f"{escape(views)}<br><small>{evidence(levels[ident]['classification'])}</small>",
                *cells,
            )
        )
    if not rows:
        return ""
    return panel(
        "Linked photo pairs by matching method",
        "<p>Saved counts of photo pairs that share supported matches. A linked pair shows overlap, "
        "not a reconstruction. Counts from different photos are not interchangeable.</p>"
        + table(
            "Linked photo pairs by method",
            ("Photos", *(label for _, label in METHODS)),
            rows,
            phone="compact",
        ),
    )


def experiments() -> str:
    levels = saved_levels()
    if not levels:
        return panel("Saved metrics as charts", NO_LEDGER)
    blocks = []
    for position, (ident, level) in enumerate(reversed(levels.items())):
        ratios = sum(
            bool(RATIO.match((metric.get("unit") or "") + " "))
            for metric in level["metrics"].values()
        )
        attributes = entry(
            ident,
            evidence=evidence_group(level["classification"]),
            outcome=level["outcome"],
            position=position,
            title=level["title"],
        )
        blocks.append(
            f'<details class="level-card level-card--row"{attributes}{" open" if not position else ""}>'
            f'<summary><span class="result-id">{escape(short_id(ident))}</span>'
            f'<h3 class="level-title">{escape(level["title"])}</h3><span class="level-badges">'
            f"{evidence(level['classification'])} {status(level['outcome'])}</span>"
            f"<small>{len(level['metrics'])} values{f', {ratios} as k of N' if ratios else ''}</small></summary>"
            f'<div class="level-chart">{metric_bars(level["metrics"])}'
            f"<p>{link(f'/ai/evolution#level-{ident}', 'Full record')}</p></div></details>"
        )
    groups = {evidence_group(level["classification"]) for level in levels.values()}
    outcomes = sorted({level["outcome"] for level in levels.values()})
    charts = collection(
        "charts",
        f'<div class="version-list">{"".join(blocks)}</div>',
        noun="saved levels",
        total=len(blocks),
        filters=(
            Filter(
                "evidence",
                "Evidence",
                tuple((key, label) for key, label in EVIDENCE_GROUPS if key in groups),
                chips=True,
            ),
            Filter("outcome", "Outcome", tuple((name, STATUS[name][0]) for name in outcomes)),
        ),
        orders=(("position", "Newest first"), ("-position", "Oldest first"), ("title", "Title")),
    )
    fields = more(
        "What an experiment record holds",
        record_fields(
            (
                "Protocol, run and evaluation report",
                "Failure and missing-evidence notes",
                "Reviewer and evidence references",
            )
        ),
    )
    return (
        support_matrix(levels)
        + '<section class="section"><div class="section-head"><h2>Saved metrics as charts</h2>'
        + link("/ai/compare", "Compare two levels")
        + '</div><p class="hint">Bars show saved values recorded as k of N; other saved numbers are '
        f"shown as values. Negative results are kept.</p>{charts}{fields}</section>"
    )


def training() -> str:
    ahead = [
        stage
        for stage in roadmap()["stages"]
        if stage["phase"] == "Training and research decisions"
    ]
    rows = ((stage["id"], escape(stage["name"]), status(stage["status"])) for stage in ahead)
    return (
        _levels_panel(
            "Saved training evidence",
            "Synthetic fixtures that prove interruption, resume and restore. They train no food model.",
            ("L01", "L02", "L03"),
        )
        + panel(
            "Training stages ahead",
            "<p>No training starts without the release of its stage and gate.</p>"
            + table("Training stages", ("Stage", "Scope", "Status"), rows),
        )
        + panel(
            "What a training record holds",
            record_fields(
                (
                    "Model, dataset, code and configuration pins",
                    "Attempt and resource evidence",
                    "Checkpoint and resume lineage",
                )
            ),
        )
    )


def paused(name: str, docs: Iterable[tuple[str, str]]) -> str:
    links = "".join(f"<li>{document(path, label)}</li>" for label, path in docs)
    return (
        f'<p class="notice notice--paused">{badge("Not in active development", "warn")} {escape(name)} '
        "is kept as research and future work (owner decision, 2026-12-16). Nothing is deleted; the "
        "documents and any saved results stay available here.</p>"
        + panel("Research records", f'<ul class="doc-list">{links}</ul>')
    )


def rdls() -> str:
    return paused(
        "RDLS",
        (
            (
                "Stage 11 reuse and build options",
                "docs/01-research/stage-11/REUSE-AND-BUILD-OPTIONS.md",
            ),
            ("Stage 11 research handoff", "docs/01-research/stage-11/HANDOFF.md"),
        ),
    ) + panel(
        "What a learning record holds",
        record_fields(
            (
                "Manual result and original provenance",
                "Reference pairing and uncertainty",
                "Task target, mask and review status",
            )
        ),
    )


def faar() -> str:
    stage = next(item for item in roadmap()["stages"] if item["id"] == "S30")
    return paused(
        "FAAR",
        (
            (
                "Stage 03 feasibility: supporting FAAR",
                "docs/01-research/stage-03/FEASIBILITY.md",
            ),
            ("Stage 03 open questions (OQ-07)", "docs/01-research/stage-03/OPEN-QUESTIONS.md"),
            (
                "Stage 11 reuse and build options",
                "docs/01-research/stage-11/REUSE-AND-BUILD-OPTIONS.md",
            ),
        ),
    ) + panel(
        "Planned stage",
        f'<p><a href="/control/roadmap#S30">{escape(stage["id"])} · {escape(stage["name"])}</a> '
        f"{status(stage['status'])}</p>",
    )


# ------------------------------------------------------------------ 3D & AR records


def assets(phone) -> str:
    """Models that a phone can open right now. The saved library belongs to the research scope."""
    entries = getattr(phone, "entries", None) or {}
    items = [item for item in entries.values() if getattr(item, "kind", "") == "model"]
    if items:
        body = table(
            "Shared 3D models",
            ("Model", "Class", "Scale", "Detail"),
            (
                (
                    escape(item.title),
                    badge(item.label, item.tone),
                    escape(item.scale or "unknown"),
                    escape(item.detail),
                )
                for item in items
            ),
        )
    else:
        body = state(
            "off",
            "No packaged 3D model is being shared",
            "Packaged phone AR models (display-only scale) are listed while the workspace runs with "
            "<code>--phone-ar</code>. Package one with "
            "<code>python -m scripts.phone_ar import-ply</code>.",
        )
    return panel("3D models on the phone", body) + panel(
        "What a registered result can show",
        "<p>Its recorded evidence status is readable below. Interactive inspection, AR exports and "
        "physical verification are unavailable for registered results.</p>"
        f'<p class="actions">{button("/ai/3d-ar", "Saved 3D results", "cube")}'
        f"{button('/ai/qr', 'QR & Sharing', 'qr')}</p>",
    )


# ------------------------------------------------------------------ Project Control


def infrastructure() -> str:
    readiness = panel(
        "Local readiness",
        '<div data-readiness aria-busy="true"><p role="status">Checking readiness…</p>'
        '<button class="button button--secondary" type="button" data-retry hidden>Retry</button></div>',
    )
    files = (
        ("Dockerfile", "Workspace image", "Read-only container with the pages and the API"),
        (
            "docker/engines.Dockerfile",
            "Engines image",
            "pycolmap, Blender and CPU PyTorch, on demand",
        ),
        ("compose.yaml", "Local composition", "No network, dropped capabilities, memory limits"),
        ("docs/00-project/cr-017/DEVELOPMENT.md", "Development runbook", "Setup on each computer"),
    )
    built = table(
        "How the workspace is built",
        ("Part", "What it holds", "File"),
        ((escape(name), escape(detail), document(path)) for path, name, detail in files),
    )
    return (
        readiness
        + panel("How the workspace is built", built)
        + related(
            "Related pages",
            (
                (
                    "/control/project-control",
                    "Health",
                    "Services, engines and packages now",
                    "activity",
                ),
                ("/control/monitoring", "Monitoring", "Process and request measurements", "gauge"),
                ("/control/backup", "Backup & Recovery", "Deliveries and package checks", "cloud"),
            ),
        )
    )


def monitoring() -> str:
    return panel(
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


BOUNDARIES = (
    ("Page access", "Fixed read-only grants for Research and Control, renewed on every start."),
    (
        "Page context",
        "Each page carries the context of its workspace. A changed context clears it.",
    ),
    ("Address", "Only the configured local address is served. Other host names are refused."),
    ("Browser", "No outside scripts, framing or referrer, and no stored responses."),
    ("Phone sharing", "Off by default. Links expire and nothing is published."),
    ("Locked Test", "Under separate custody. No page can read it."),
)


def security() -> str:
    rows = ((escape(name), escape(detail)) for name, detail in BOUNDARIES)
    return panel(
        "Local access boundary",
        "<p>The server uses fixed read-only grants for Research and Control. Locked Test remains "
        "under separate custody.</p>" + table("Access rules", ("Boundary", "Rule"), rows),
    ) + related(
        "Related pages",
        (
            (
                "/control/project-control",
                "Live security state",
                "Checks of the running workspace",
                "shield",
            ),
            (
                f"{REPOSITORY}/blob/main/docs/02-architecture/stage-04/PLATFORM-ROUTES.md",
                "Platform access and routes",
                "The rules behind these grants",
                "doc",
            ),
        ),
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
        body = state(
            "empty",
            "No pinned deliveries in this build",
            "Pinned Google Drive deliveries are listed in configs/drive-deliveries.json.",
        )
        return panel("Sync and deliveries", body)
    rows = []
    for item in items:
        restores = item.get("verified_restores") or []
        rows.append(
            (
                escape(str(item.get("version", "?"))),
                escape(str(item.get("drive_folder", ""))),
                escape(str(_delivery_count(item))),
                badge(f"{len(restores)} verified", "good") if restores else badge("None recorded"),
                escape(str(item.get("scope", ""))),
            )
        )
    return panel(
        "Sync and deliveries",
        "<p>Approved Google Drive deliveries pinned by hash. Both computers restore the same pinned "
        "delivery with <code>python -m scripts.resume --drive-dir &lt;folder&gt; --restore-into "
        "&lt;new folder&gt;</code>; pins are never edited.</p>"
        + table(
            "Pinned deliveries",
            ("Version", "Drive folder", "Artifacts", "Restores", "Scope"),
            rows,
        ),
    )


def backup() -> str:
    return (
        panel(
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
        + deliveries()
    )


PAGES = {
    "": tasks,
    "roadmap": stages,
    "costs": costs,
    "docs": documents,
    "engines": engines,
    "models": model_registry,
    "pipelines": pipelines,
    "configurations": configurations,
    "datasets": datasets,
    "sessions": sessions,
    "capture-scale": capture_scale,
    "quality": quality,
    "experiments": experiments,
    "training": training,
    "rdls": rdls,
    "faar": faar,
    "infrastructure": infrastructure,
    "project-control": observability.page,
    "monitoring": monitoring,
    "security": security,
    "backup": backup,
}


def content(page: Page, phone=None) -> str:
    """One page body, then its synthetic run evidence and its record lookup when it has them."""
    body = assets(phone) if page.slug == "assets" else PAGES[page.slug]()
    if page.path in records.INTEGRATION:
        body += records.integration(page.path)
    return body + (records.lookup(page.record) if page.record else "")
