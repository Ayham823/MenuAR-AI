"""Generate 3D: start one run of the packaged sparse version, follow it, and open earlier runs."""

from html import escape

from backend.level_generation import LEVEL
from frontend import versions, views
from frontend.catalog import Platform, pages
from frontend.components import (
    ASSETS,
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
    "engine_timeout": "The CPU run reached its five-minute limit.",
    "processing_failed": "Generation or model packaging failed. See the local engine log.",
}
ROOT = f"/ai/generate/{LEVEL}"
NO_VALUE = "—"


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
    version = versions.KNOWN[LEVEL]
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
