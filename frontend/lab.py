"""AI Playground page: set up a comparison, then read the history of recorded local trials.

The runner, its records and the photo route stay in ``backend.playground`` and
``frontend.playground``. This page only arranges them: runs are cut into pages on the server, a
closed run fetches no photo, and every trial uses the same rows whether it succeeded or failed.
"""

import json
from collections import Counter
from collections.abc import Mapping
from html import escape
from urllib.parse import urlencode
from uuid import UUID

from fastapi import Request
from fastapi.responses import HTMLResponse

from backend.errors import Fault
from backend.playground import BURGER, VERSIONS
from frontend import versions, views
from frontend.access import read
from frontend.catalog import Platform, pages
from frontend.components import (
    ASSETS,
    STATUS,
    button,
    facts,
    link,
    more,
    pager,
    panel,
    state,
    state_of,
    status,
    table,
)
from frontend.library import model_address
from frontend.playground import LOCK, stop
from frontend.playground import button as share_button
from scripts.playground_backup import BACKUPS

ADDRESS = "/ai/playground/runs"
SCRIPT = f'<script type="module" src="{ASSETS}/playground.js"></script>'
RUNS_PER_PAGE = 6
FIRST_PHOTOS = 6
PHOTOS = {"burger": "Burger photos", "upload": "Uploaded photos", "replica": "NU FOOD replica"}
REASONS = {
    "insufficient_linked_views": "Link at least four overlapping views for the outline hull.",
    "insufficient_table_points": "Keep more textured table surface visible around the food.",
    "outlines_do_not_agree": "Check the food outlines and retake inconsistent views.",
    "no_registered_model": "Camera poses could not be recovered. Capture more overlapping views.",
    "insufficient_geometry": "Too few registered views or points to package a result.",
    "no_surface": "No surface could be built from these photos.",
    "engine_error": "The engine stopped with an error. See the log in the trial folder.",
    "mask_error": "The food mask could not be made for these photos.",
    "timeout": "The run reached its time limit.",
    "revision_unavailable": "The pinned source of this version is not in this checkout.",
}
METRICS = (
    ("registered", "Registered views"),
    ("points", "Points"),
    ("sparse_points", "Sparse points"),
    ("triangles", "Triangles"),
    ("mean_reprojection_px", "Reprojection error (px)"),
)


def photo_set(record: Mapping) -> str:
    sources = (
        str(trial.get("options", {}).get("source", ""))
        for level, trial in record["trials"].items()
        if versions.outlined(level)
    )
    if any(source.startswith("NU FOOD") for source in sources):
        return "replica"
    return "burger" if record["dish"] == "Burger" else "upload"


def _dish(record: Mapping) -> str:
    if photo_set(record) == "replica":
        return "NU FOOD 360x10 · cheeseburger replica · CC BY-SA 4.0"
    return record["dish"]


def _reason(level: str, trial: Mapping) -> str:
    if versions.outlined(level) and trial.get("model"):
        return versions.find(level).limits
    reason = str(trial.get("reason") or "")
    return REASONS.get(reason, reason.replace("_", " "))


def _measured(trial: Mapping) -> str:
    metrics = trial.get("metrics") or {}
    values = [
        f"{label} <b>{value:,.3g}</b>" if isinstance(value, float) else f"{label} <b>{value:,}</b>"
        for key, label in METRICS
        if isinstance(value := metrics.get(key), (int, float)) and not isinstance(value, bool)
    ]
    resources = trial.get("resources") or {}
    if isinstance(cpu := resources.get("cpu_seconds"), (int, float)):
        values.append(f"CPU time (s) <b>{cpu:,.1f}</b>")
    if isinstance(peak := resources.get("peak_rss_bytes"), (int, float)):
        values.append(f"Peak memory (MiB) <b>{peak / 1024**2:,.0f}</b>")
    return "<br>".join(values) or "None recorded"


def _result(trial: Mapping, share, read_only: bool) -> str:
    model = trial.get("model")
    if not model:
        return "No 3D result"
    ident = escape(model, quote=True)
    view = (
        f'<a id="{ident}" class="card-action" href="{escape(model_address(model), quote=True)}">'
        "Open in 3D</a>"
    )
    return view if read_only else f"{view} {share_button(model, share)}"


def _trials(record: Mapping, share, read_only: bool) -> str:
    rows = []
    for level, trial in record["trials"].items():
        seconds = trial.get("seconds")
        note = _reason(level, trial)
        rows.append(
            (
                f"{escape(versions.title(level))}<br><small><code>{escape(level)}</code></small>",
                status(str(trial.get("status"))) + (f"<br>{escape(note)}" if note else ""),
                f'<span class="nowrap">{seconds:,.1f} s</span>'
                if isinstance(seconds, (int, float))
                else "—",
                _measured(trial),
                _result(trial, share, read_only),
            )
        )
    return table(
        "Trials of this run", ("Version", "Outcome", "Time", "Measured", "3D result"), rows
    )


def _compare(record: Mapping) -> str:
    """The first two 3D results of a run, side by side in the viewer."""
    made = [trial["model"] for trial in record["trials"].values() if trial.get("model")]
    if len(made) < 2:
        return ""
    address = f"{model_address(made[0])}&compare={made[1]}#viewer"
    return f'<p class="actions">{button(address, "Compare the first two in 3D", "compare")}</p>'


def _run(record: Mapping, share, *, read_only: bool, opened: bool) -> str:
    ident = UUID(hex=record["id"]).hex
    count = len(record["photos"])

    def photo(index: int) -> str:
        address = f"/ai/playground/photo/{ident}/{index}"
        return (
            f'<a href="{address}" target="_blank" rel="noopener"><img loading="lazy" '
            f'src="{address}" alt="Original {index + 1}"></a>'
        )

    first = "".join(photo(index) for index in range(min(count, FIRST_PHOTOS)))
    rest = "".join(photo(index) for index in range(FIRST_PHOTOS, count))
    photos = f'<div class="photo-strip">{first}</div>' + (
        more(f"All {count} photos", f'<div class="photo-strip">{rest}</div>') if rest else ""
    )
    ended = Counter(str(trial.get("status")) for trial in record["trials"].values())
    badges = " ".join(f"{status(name)}<b>{number}</b>" for name, number in ended.items())
    backup = (
        "Verified backup created" if (BACKUPS / ident / "trial.json").is_file() else "Local record"
    )
    kept = {key: value for key, value in record.items() if key != "trials"}
    raw = "".join(
        more(name, f"<pre>{escape(json.dumps(value, indent=2))}</pre>")
        for name, value in (
            *((f"Settings and provenance · {level}", t) for level, t in record["trials"].items()),
            ("Run ID, inputs and environment", kept),
        )
    )
    created = escape(record["created"][:16].replace("T", " "))
    return f"""<details class="run-card" id="run-{ident}"{" open" if opened else ""}>
      <summary><h3>{escape(_dish(record))}</h3><span class="result-meta">{created} UTC · {count} photos</span>
        <span class="run-outcomes">{badges}</span></summary>
      <div class="run-body"><h4>Original photos</h4>{photos}<h4>Results</h4>{_trials(record, share, read_only)}{_compare(record)}
        {facts((("Record", backup), ("Run", f"<code>{ident[:8]}</code>")))}{raw}</div></details>"""


def _filters(records: list, chosen: Mapping[str, str]) -> str:
    """Links rather than a form: the page's content policy allows no form submission."""

    def group(name: str, label: str, options: Mapping[str, str]) -> str:
        links = "".join(
            f'<a class="chip" href="{escape(_address({**chosen, name: value}), quote=True)}"'
            f"{' aria-current="true"' if chosen.get(name, '') == value else ''}>{escape(text)}</a>"
            for value, text in {"": "All", **options}.items()
        )
        return (
            f'<div class="filter-row"><span id="filter-{name}">{label}</span>'
            f'<div class="chips" role="group" aria-labelledby="filter-{name}">{links}</div></div>'
        )

    outcomes = {str(t.get("status")): 1 for r in records for t in r["trials"].values()}
    used = {level: 1 for r in records for level in r["trials"]}
    sets = {photo_set(record): 1 for record in records}
    return (
        '<nav class="run-filters" aria-label="Filter trials">'
        + group("version", "Version", {name: versions.title(name) for name in used})
        + group("outcome", "Outcome", {name: state_of(name)[0] for name in outcomes})
        + group("photos", "Photos", {name: PHOTOS[name] for name in sets})
        + "</nav>"
    )


def _address(query: Mapping[str, object]) -> str:
    kept = urlencode({key: value for key, value in query.items() if value})
    return f"{ADDRESS}?{kept}#history" if kept else f"{ADDRESS}#history"


def _matches(record: Mapping, chosen: Mapping[str, str]) -> bool:
    trials = record["trials"]
    if chosen["photos"] and photo_set(record) != chosen["photos"]:
        return False
    wanted = [trials.get(chosen["version"])] if chosen["version"] else list(trials.values())
    return any(
        trial is not None and (not chosen["outcome"] or trial.get("status") == chosen["outcome"])
        for trial in wanted
    )


def _history(lab, share, query: Mapping[str, str]) -> str:
    records = list(lab.history())
    if not records:
        nothing = state(
            "empty", "No local trials yet", "Each comparison is kept here, including failed ones."
        )
        return panel("Trial history", nothing, ident="history")
    chosen = {
        "version": query.get("version", "") if query.get("version") in VERSIONS else "",
        "outcome": query.get("outcome", "") if query.get("outcome") in STATUS else "",
        "photos": query.get("photos", "") if query.get("photos") in PHOTOS else "",
    }
    found = [record for record in records if _matches(record, chosen)]
    last = max(1, -(-len(found) // RUNS_PER_PAGE))
    asked, named = query.get("page", ""), query.get("run", "")
    place = next((i for i, record in enumerate(found) if record["id"] == named), None)
    if place is not None:  # A link to one run opens the page that holds it now.
        page = place // RUNS_PER_PAGE + 1
    else:
        page = min(max(int(asked), 1), last) if asked.isdecimal() and len(asked) < 6 else 1
    start = (page - 1) * RUNS_PER_PAGE
    first = start if place is None else place
    runs = "".join(
        _run(record, share, read_only=lab.read_only, opened=position == first)
        for position, record in enumerate(found[start : start + RUNS_PER_PAGE], start)
    ) or state(
        "empty",
        "No run matches these filters",
        "Every recorded run is still kept.",
        f'<p class="actions">{button(_address({}), "Show all runs")}</p>',
    )
    trials = sum(len(record["trials"]) for record in found)
    counted = f"{len(found)} of {len(records)} runs · {trials} trials · newest first"
    move = pager(page, last, lambda number: _address({**chosen, "page": number}), "runs")
    return f"""<section class="section" id="history"><div class="section-head"><h2>Trial history</h2>
      {link("/ai/evolution#development", "What each version does")}</div>
      {_filters(records, chosen)}<p class="filter-status">{counted}</p>
      <div class="run-list">{runs}</div>{move}</section>"""


def _setup(lab) -> str:
    """The one place that starts a comparison. Element ids are the contract with playground.js."""
    choices = "".join(
        f'<label class="choice"><input type="checkbox" name="engine" {"checked" if item.selected else ""} '
        f'value="{escape(item.id, quote=True)}"><span><strong>{escape(item.title)}</strong>'
        f"<small>{escape(versions.output(item))} · <code>{escape(item.id)}</code></small></span></label>"
        for item in versions.catalogue()
    )
    ready = len(list(BURGER.glob("tray_*.jpeg"))) == 6
    notes = more(
        "How to read a comparison",
        "<p>Every version gets the same oriented inputs. Time includes engine startup and "
        "packaging. A lower reprojection error is better for matching; visual realism needs a "
        "separate review.</p><dl class='details-list'>"
        + "".join(
            f"<dt>{escape(item.title)}</dt><dd>{escape(item.summary)} {escape(item.limits)}</dd>"
            for item in versions.catalogue()
        )
        + "</dl>",
    )
    missing = (
        ""
        if ready
        else '<p class="hint">The six approved burger photos are not restored on this computer.</p>'
    )
    return f"""<section class="panel" id="playground" data-busy="{int(bool(lab.current))}">
      <h2>Compare on identical photos</h2>
      <div class="lab-setup">
        <fieldset><legend>1. Choose versions</legend><div class="choices">{choices}</div></fieldset>
        <fieldset><legend>2. Choose photos</legend>
          <p><button type="button" class="button" id="burger"{"" if ready else " disabled"}>Run burger · 6 photos</button></p>{missing}
          <label class="file-choice" for="photos">Or choose 4–24 overlapping JPEGs</label>
          <input type="file" id="photos" multiple accept="image/jpeg">
          <p class="hint">Up to 8 MiB per photo and 40 MiB in total.</p>
          <p><button type="button" class="button button--secondary" id="compare">Compare my photos</button></p>
          <p id="feedback" role="status">{"Processing. Results refresh automatically." if lab.current else "Ready"}</p>
          {notes}
        </fieldset>
      </div>
    </section>
    <p class="notice">Phone sharing gives anyone with the link access to one model for 15 minutes on
      trusted Wi-Fi. Starting another share closes the first. Any other saved model can be shared from the
      <a href="/ai/3d-ar#library">3D library</a>.</p>"""


def live_share(app):
    """The running 15-minute share, or None. An expired one is closed as soon as a page sees it."""
    share = getattr(app, "trial_share", None)
    if share and share.expired():
        with LOCK:
            if share is getattr(app, "trial_share", None):
                stop(app)
        return None
    return share


def page(request: Request) -> HTMLResponse:
    from frontend.routes import html

    try:
        context = read(
            request, Platform.RESEARCH, lambda _, binding: binding.context, require_context=False
        )
    except Fault as error:
        return html(views.denied(Platform.RESEARCH, error.status), error.status)
    app = request.app.state
    lab = getattr(app, "playground", None)
    if lab is None:
        content = panel(
            "Comparison is off",
            state(
                "off",
                "The Playground is not running",
                "Start the Windows workspace with <code>start.ps1</code> to compare versions on "
                "your photos and to read saved trials.",
            )
            + f'<p class="actions">{button("/ai/evolution#development", "What each version does", "evolution")}'
            f"{button('/ai/3d-ar', 'Saved 3D results', 'cube')}</p>",
        )
    elif lab.read_only:
        content = (
            '<p class="notice">Saved trials · read-only Docker workspace. Use the native Windows '
            "launcher for generation or phone sharing.</p>"
            + _history(lab, None, request.query_params)
            + SCRIPT
        )
    else:
        content = _setup(lab) + _history(lab, live_share(app), request.query_params) + SCRIPT
    return html(views.framed(pages(Platform.RESEARCH)["playground"], content, context=context))
