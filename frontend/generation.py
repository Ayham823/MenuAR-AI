"""Generate 3D: start one run of the packaged sparse version, follow it, and open earlier runs."""

from html import escape
from uuid import UUID

from backend import capture_plan
from backend.level_generation import LEVEL
from frontend import versions, views
from frontend.catalog import Platform, pages
from frontend.components import (
    ASSETS,
    badge,
    button,
    collection,
    entry,
    facts,
    link,
    more,
    panel,
    row,
    state,
    status,
    table,
)
from frontend.library import viewer

FAILURES = {
    "no_registered_model": "The engine could not register a model. Try more overlapping views.",
    "insufficient_geometry": "Too few registered views or points to package a result.",
    "engine_timeout": "The run reached its time limit. Use fewer or smaller photos.",
    "processing_failed": "Generation or model packaging failed. See the local engine log.",
}
ROOT = f"/ai/generate/{LEVEL}"
NO_VALUE = "—"
SHOTS = {
    "retake": ("Retake", "bad"),
    "fill": ("Fill a gap", "warn"),
    "extend": ("Go further", "info"),
    "height": ("New height", "neutral"),
}


def _seconds(receipt: dict) -> str:
    elapsed = receipt.get("elapsed_seconds")
    return NO_VALUE if elapsed is None else f"{elapsed:.1f} s"


def _measured(receipt: dict) -> str:
    metrics = receipt.get("metrics")
    if not metrics:
        return NO_VALUE
    return (
        f"{metrics['registered']} registered views · {metrics['points']} points · "
        f"{metrics['mean_reprojection_px']:.3f} px mean reprojection error"
    )


def _about() -> str:
    version = versions.find(LEVEL)
    return (
        f"<p>{escape(version.summary)}</p><p class='hint'>{escape(version.limits)}</p>"
        f"<p>{link(f'/ai/evolution#version-{LEVEL}', 'This version in AI Evolution')} "
        f"{link('/ai/playground/runs', 'Compare it with other versions')}</p>"
    )


def _start(store) -> str:
    if store is None:
        off = state(
            "off",
            "Generation is off",
            "Start the local workspace with <code>--enable-generation</code> and the optional "
            "locked engines group to start new runs.",
            f'<p class="actions">{button("/ai/studio", "Check photo overlap first", "camera")}'
            f"{button('/ai/3d-ar', 'Saved 3D results', 'cube')}</p>",
        )
        return f'<section class="panel">{off}</section>'
    return f"""<section class="panel" id="generation" data-level="{LEVEL}">
      <h2>Generate from photos</h2>
      <div class="field"><label for="generation-photos">Choose JPEG photos you can use on this computer</label>
        <input id="generation-photos" type="file" accept="image/jpeg" multiple aria-describedby="generation-limit">
        <small id="generation-limit">4 to 24 photos of one still dish from the same camera. Up to 8 MiB per photo and 40 MiB total.</small></div>
      <p class="actions"><button class="button" type="button" id="start-generation">Generate</button></p>
      <p role="status" id="generation-status"></p>
    </section>"""


def _history(store) -> str:
    if store is None:
        return ""
    runs = store.recent()
    if not runs:
        nothing = state("empty", "No runs recorded yet", "Failed runs are kept here too.")
        return panel("Generation history", nothing)
    columns = ("Run", "Started (UTC)", "Status", "Photos", "Time", "Measured")
    rows = [
        row(
            columns,
            (
                f'<a href="{ROOT}/{run["id"]}">{run["id"][:8]}</a>',
                escape(str(run.get("created_at", ""))[:16].replace("T", " ")) or NO_VALUE,
                status(run["status"]),
                str(len(run.get("photos", ()))) if run.get("photos") else NO_VALUE,
                _seconds(run),
                escape(_measured(run)),
            ),
            entry(run["id"], status=run["status"], position=position),
        )
        for position, run in enumerate(runs)
    ]
    listed = collection(
        "runs",
        table("Generation runs", columns, rows),
        noun="runs",
        total=len(rows),
        page_size=12,
    )
    return panel("Generation history", listed)


def _degrees(value) -> str:
    return NO_VALUE if value is None else f"{value:.0f}°"


def _heading(found: dict) -> tuple[str, str]:
    count = len(found["shots"])
    if found["status"] == "complete":
        return "Capture complete", (
            f"Every photo is linked, no open side is wider than {capture_plan.OPEN:.0f}° and the "
            "photos have more than one height. More photos are optional."
        )
    if found["status"] == "full":
        return "This session is full", (
            f"A session holds at most {capture_plan.MAX_SESSION} photos. Start a new run with the "
            "linked photos that matter most."
        )
    more = f" {found['more']} more follow in the next round." if found["more"] else ""
    return (
        f"Next {count} photos to take" if count != 1 else "Next photo to take",
        f"Take them in this order and add them below.{more}",
    )


def _plan(found: dict) -> tuple[str, str]:
    """The next round of photos: its heading, then a map seen from above and a lettered list."""
    heading, intro = _heading(found)
    shots = "".join(
        f'<li><span class="capture-plan__label">{escape(shot["label"])}</span>'
        f"<span>{badge(*SHOTS[shot['kind']])} {escape(shot['text'])}</span></li>"
        for shot in found["shots"]
    )
    now, repeated = "", (found["geometry"] or {}).get("repeated")
    if found["span_degrees"] is not None:
        now = facts(
            (
                ("Linked photos", f"{found['linked']} of {found['total']}"),
                ("Different viewpoints", str(found["distinct"])),
                ("Around the dish", _degrees(found["span_degrees"])),
                ("Largest open side", _degrees(found["largest_gap_degrees"])),
            )
        )
    if repeated:
        listed = ", ".join(str(index + 1) for index in repeated)
        now += (
            f"<p>Taken from the same spot as an earlier photo: {listed}. "
            "Move the phone between photos.</p>"
        )
    legend = (
        '<p class="hint">Seen from above. Numbers are your linked photos, letters are the photos '
        "to take, and letters inside the ring are at a new height. It is worked out from the "
        "camera positions of this run. It does not measure which parts of the food are visible.</p>"
        if found["geometry"]
        else ""
    )
    return heading, (
        f'<p>{escape(intro)}</p><div class="capture-plan">'
        f'{capture_plan.svg(found)}<div>{now}<ol class="capture-plan__shots">{shots}</ol></div>'
        f"</div>{legend}"
    )


def _add_photos(receipt: dict) -> str:
    """The plan for the next photos, and the form that adds them to the same session."""
    if receipt["status"] == "processing":
        return ""
    found, count = capture_plan.plan(receipt), len(receipt["photos"])
    form = f"""<div class="field"><label for="added-photos">Photos to add</label>
        <input id="added-photos" type="file" accept="image/jpeg" multiple aria-describedby="added-limit">
        <small id="added-limit">JPEG photos of the same dish in the same place. The {count} earlier photos are used again, and this result stays as it is.</small></div>
      <p class="actions"><button class="button" type="button" id="add-photos" data-parent="{receipt["id"]}">Add and run again</button></p>
      <p role="status" id="add-status"></p>"""
    if count >= capture_plan.MAX_SESSION:
        form = ""
    heading, shots = _plan(found) if found else ("Add photos", "")
    return panel(heading, shots + form, ident="next-photos")


def _progress(store, receipt: dict) -> str:
    """What the added photos changed, against the run they were added to."""
    lineage = receipt.get("lineage")
    if not lineage or receipt["status"] == "processing":
        return ""
    before = f'<a href="{ROOT}/{lineage["run"]}">run {lineage["run"][:8]}</a>'
    parent = store.read(UUID(hex=lineage["run"]))
    found = capture_plan.progress(parent, receipt) if parent else None
    if found is None:
        return panel("What the added photos changed", f"<p>Photos were added to {before}.</p>")
    columns = ("Result", "Before", "Now")
    rows = [
        (label, *(shown(found[side][key]) for side in ("before", "after")))
        for label, key, shown in (
            ("Photos", "photos", str),
            ("Linked photos", "linked", str),
            ("Around the dish", "span_degrees", _degrees),
            ("Largest open side", "largest_gap_degrees", _degrees),
            ("Difference in height", "elevation_spread_degrees", _degrees),
            ("3D points", "points", lambda value: NO_VALUE if value is None else str(value)),
        )
    ]
    shots = "".join(
        f"<li><span>{badge('Done', 'good') if shot['filled_by'] is not None else badge('Still open', 'warn')} "
        f"{escape(shot['text'])}</span></li>"
        for shot in found["shots"]
    )
    fit = found["alignment"]
    unsure = (
        ""
        if fit and fit["reliable"]
        else "<p>The two runs share too few linked photos, so this list is uncertain.</p>"
    )
    weak = f", {found['added_weak']} of them weakly" if found["added_weak"] else ""
    return panel(
        "What the added photos changed",
        f"<p>{found['added_linked']} of {found['added']} added photos were linked{weak}. They cover "
        f"{found['filled']} of the {len(found['shots'])} photos that {before} asked for.</p>{unsure}"
        + table("Before and now", columns, rows, phone="compact")
        + (more("Photos the earlier run asked for", f"<ol>{shots}</ol>") if shots else ""),
    )


def _run(store, receipt: dict) -> str:
    """One run: outcome, 3D result, then the original and processed photo of every view."""
    ident = receipt["id"]
    photos = "".join(
        '<div class="photo-pair">'
        + "".join(
            f'<figure><img loading="lazy" width="280" '
            f'src="{ROOT}/{ident}/photo/{kind}/{index}" alt="{label} {index + 1}">'
            f"<figcaption>{label} {index + 1}</figcaption></figure>"
            for kind, label in (("original", "Original"), ("input", "Processed input"))
        )
        + "</div>"
        for index, _ in enumerate(receipt["photos"])
    )
    running = f' data-run="{ident}"' if receipt["status"] == "processing" else ""
    verified = store.model(receipt["model"]) if "model" in receipt else None
    engine = receipt.get("engine", {}).get("pycolmap")
    settings = (
        more(
            "Engine and settings",
            f"<p>PyCOLMAP {escape(engine)} · exhaustive SIFT · single camera · CPU</p>"
            f"<p>Engine source SHA-256 <code>{escape(receipt['engine_source_sha256'])}</code></p>",
        )
        if engine
        else ""
    )
    reason = FAILURES.get(receipt.get("reason"), "")
    details = facts(
        (
            ("Measured", escape(_measured(receipt))),
            ("Processing and packaging", _seconds(receipt)),
            (
                "Photos",
                f'<a href="#run-images">{len(receipt["photos"])} original and processed</a>',
            ),
        )
    )
    return f"""<section class="panel" id="generation" data-level="{LEVEL}"{running}>
      <h2>Outcome</h2><p role="status" id="generation-status">{status(receipt["status"])}</p>
      {f"<p>{escape(reason)}</p>" if reason else ""}{details}{settings}</section>
      {viewer([verified], local_run=True) if verified else ""}
      {_progress(store, receipt)}{_add_photos(receipt)}
      <section class="section" id="run-images"><h2>Original and processed images</h2>
      <div class="photo-pairs">{photos}</div></section>"""


def page(context: str, store, receipt=None) -> str:
    entry_page = pages(Platform.RESEARCH)["generate"]
    script = f'<script type="module" src="{ASSETS}/generation.js"></script>'
    if receipt is None:
        start = _start(store) + panel("What this version does", _about())
        return views.framed(
            entry_page,
            f'<div class="panel-pair">{start}</div>{_history(store)}{script}',
            context=context,
        )
    return views.framed(
        entry_page,
        _run(store, receipt) + script,
        context=context,
        title=f"Run {receipt['id'][:8]}",
        summary=f"{versions.title(LEVEL)} on {len(receipt['photos'])} photos.",
        action=button(ROOT, "New run or history", "plus"),
    )
