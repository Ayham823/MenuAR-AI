"""One result page per experiment, the page of each runnable version and run comparison.

A result id is either a saved ledger record (``L14-...``) or a private local generation run
(``run-<hex>``). Every other page links here instead of keeping its own copy of the history.
Values come from the committed ledger or from each run's saved receipt; nothing is recomputed
except the coverage guidance, which only reads the saved camera poses (``backend.capture_coverage``).
"""

from html import escape
from uuid import UUID

from backend import capture_plan
from backend.capture_coverage import advice, coverage
from frontend import research, versions, views
from frontend.catalog import Platform
from frontend.shell import icon

STATUS = {
    "processing": ("Processing", "info"),
    "succeeded": ("3D result ready", "good"),
    "failed": ("Failed", "bad"),
    "interrupted": ("Interrupted", "warn"),
}
FAILURES = {
    "no_registered_model": "The engine could not register a model. Try more overlapping views.",
    "insufficient_geometry": "Too few registered views or points to package a result.",
    "engine_timeout": "The CPU run reached its five-minute limit.",
    "processing_failed": "Generation or model packaging failed. See the local engine log.",
}
# (label, receipt metric key, format, better): better is "up", "down" or None (no direction).
RUN_METRICS = (
    ("Photos linked", "registered", "{:,}", "up"),
    ("Distinct viewpoints", "distinct_views", "{:,}", "up"),
    ("3D points", "points", "{:,}", None),
    ("Mean reprojection error", "mean_reprojection_px", "{:.3f} px", "down"),
    ("Mean track length", "mean_track_length", "{:.2f}", "up"),
)
# Food-separation measures saved by masked versions (receipt ``food_metrics``):
# (label, better) in display order; unknown keys are still shown with their raw name.
FOOD_METRICS = {
    "points_before_filter": ("3D points before food filter", None),
    "food_points_kept": ("Food points kept", None),
    "plate_points_removed": ("Plate points removed", None),
    "background_points_removed": ("Background points removed", None),
    "non_food_share_removed": ("Share of points removed as non-food", None),
    "mask_seconds": ("Mask time", "down"),
}


def _food_label(key: str) -> str:
    return FOOD_METRICS.get(key, (key.replace("_", " "), None))[0]


def _food_value(key: str, value) -> str:
    if key == "non_food_share_removed" and isinstance(value, int | float):
        return f"{value:.1%}"
    if key == "mask_seconds" and isinstance(value, int | float):
        return f"{value:.1f} s"
    return f"{value:,}" if isinstance(value, int) else str(value)


def _masked(receipt: dict) -> bool:
    return bool((receipt.get("mask") or {}).get("images"))


def with_views(receipt: dict) -> dict:
    """Run metrics plus distinct viewpoints read from the saved camera poses."""
    metrics = dict(receipt.get("metrics") or {})
    found = coverage(receipt)
    if found and found.get("distinct") is not None:
        metrics["distinct_views"] = found["distinct"]
    return metrics


def run_id(receipt: dict) -> str:
    return f"run-{receipt['id']}"


def link(ident: str) -> str:
    return f"/ai/results/{escape(ident, quote=True)}"


def _badge(label: str, tone: str = "neutral") -> str:
    return f'<span class="badge badge--{escape(tone)}">{escape(label)}</span>'


def _photo(version: str, receipt: dict, kind: str, index: int, label: str, **attrs) -> str:
    extra = "".join(
        f' {key.replace("_", "-")}="{escape(value, quote=True)}"' for key, value in attrs.items()
    )
    return (
        f'<img loading="lazy" src="/ai/generate/{escape(version)}/{receipt["id"]}/photo/{kind}/{index}" '
        f'alt="{escape(label, quote=True)}"{extra}>'
    )


def _viewer(entry, label: str) -> str:
    """The interactive 3D canvas (wired by model-viewer.js) for one verified package."""
    return f"""<div class="viewer-frame flow-3d" tabindex="0" role="group"
        aria-label="3D viewer of {escape(label, quote=True)}. Drag or use arrow keys to rotate.">
        <canvas id="model-view" class="model-canvas" data-model="{escape(entry.ident, quote=True)}"
          data-interactive="true" width="720" height="540" aria-hidden="true"></canvas>
        <p class="viewer-status" role="status" data-viewer-status>Loading saved points…</p>
      </div>
      <div class="viewer-toolbar">
        <button type="button" class="button button--secondary" data-view="reset">{icon("refresh")} Reset</button>
        <button type="button" class="button button--secondary" data-view="spin" aria-pressed="false">{icon("play")} Turn</button>
        <button type="button" class="button button--secondary" data-view="in" aria-label="Zoom in">+</button>
        <button type="button" class="button button--secondary" data-view="out" aria-label="Zoom out">−</button>
      </div>"""


def _downloads(entry) -> str:
    return "".join(
        f'<a class="button button--secondary" href="/ai/models/{escape(entry.ident, quote=True)}/download/{kind}" download>'
        f"{icon('download')} {label}</a>"
        for kind, label in (("glb", "GLB · Android"), ("usdz", "USDZ · iPhone"))
        if kind in entry.files
    )


SHARE_STEPS = (
    '<details class="more"><summary>How to turn on phone sharing</summary><ol>'
    "<li>Start <code>python -m scripts.launch_workspace --phone-ar</code>.</li>"
    "<li>Put the phone and this computer on the same trusted Wi-Fi.</li>"
    "<li>Open this result again. Its QR code appears here.</li></ol>"
    '<p class="hint">Links expire and nothing is published. Scale is display-only.</p></details>'
)


def phone_block(found) -> str:
    """The QR of this one result while its share runs; otherwise only how to turn it on."""
    if found is None:
        return f'<p class="hint">Phone sharing is off for this result.</p>{SHARE_STEPS}'
    target, svg = found
    return (
        f'<div class="phone-inline"><div class="qr-code">{svg}</div><p class="hint">Scan with the '
        "phone camera on the same Wi-Fi to turn it in 3D or place it in AR. "
        f'<a class="button button--secondary" href="{escape(target, quote=True)}">{icon("qr")} '
        "Open on phone</a></p></div>"
    )


def _flow(original: str, processed: str, model: str, processed_note: str) -> str:
    return f"""<section class="flow" aria-label="Original, processing and 3D">
      <figure class="flow-step"><figcaption><span class="step-number">1</span> Original</figcaption>{original}</figure>
      <span class="flow-arrow" aria-hidden="true">{icon("arrow")}</span>
      <figure class="flow-step"><figcaption><span class="step-number">2</span> Processed for the engine</figcaption>
        {processed}<p class="hint">{processed_note}</p></figure>
      <span class="flow-arrow" aria-hidden="true">{icon("arrow")}</span>
      <figure class="flow-step flow-step--3d"><figcaption><span class="step-number">3</span> 3D result</figcaption>{model}</figure>
    </section>"""


# ---------------------------------------------------------------- run results


def _same_photos(a: dict, b: dict) -> bool:
    return [p["sha256"] for p in a.get("photos", [])] == [p["sha256"] for p in b.get("photos", [])]


def _shared(a: dict, b: dict) -> int:
    return len(
        {p["sha256"] for p in a.get("photos", [])} & {p["sha256"] for p in b.get("photos", [])}
    )


def counterparts(receipt: dict, runs) -> list[tuple[str, dict, str]]:
    """Other runs worth comparing with this one: same photos first, then this session."""
    found = []
    for version, other in runs:
        if other["id"] == receipt["id"]:
            continue
        lineage = receipt.get("lineage") or {}
        theirs = other.get("lineage") or {}
        if _same_photos(receipt, other):
            reason = "same photos"
        elif lineage.get("run") == other["id"]:
            reason = "before adding photos"
        elif theirs.get("run") == receipt["id"] and theirs.get("kind") == "added":
            reason = "after adding photos"
        else:
            continue
        found.append((version, other, reason))
    return found


def _run_stats(receipt: dict) -> str:
    metrics = with_views(receipt)
    items = []
    if "registered" in metrics:
        total = len(receipt.get("photos", []))
        tone = "good" if metrics["registered"] == total else "warn"
        items.append((f"{metrics['registered']}/{total}", "photos linked", tone))
    if "distinct_views" in metrics:
        tone = "good" if metrics["distinct_views"] == metrics.get("registered") else "warn"
        items.append((str(metrics["distinct_views"]), "distinct viewpoints", tone))
    if "points" in metrics:
        items.append((f"{metrics['points']:,}", "3D points", "neutral"))
    if "mean_reprojection_px" in metrics:
        items.append((f"{metrics['mean_reprojection_px']:.3f} px", "reprojection error", "neutral"))
    if receipt.get("elapsed_seconds") is not None:
        items.append((f"{receipt['elapsed_seconds']:.1f} s", "processing time", "neutral"))
    for name, value in (receipt.get("food_metrics") or {}).items():
        label = _food_label(name)
        items.append((_food_value(name, value), label[0].lower() + label[1:], "info"))
    return research.stats(items) if items else ""


KIND_LABELS = {
    "retake": ("retake", "bad"),
    "fill": ("open side", "warn"),
    "extend": ("walk on", "info"),
    "height": ("new height", "info"),
}


def _degrees(value) -> str:
    return "—" if value is None else f"{value:.0f}°"


def _guidance(receipt: dict) -> str:
    """The next round of photos: a top-view map and a lettered list (``backend.capture_plan``)."""
    found = capture_plan.plan(receipt)
    repeated = [tip for tip in advice(coverage(receipt)) if "same spot" in tip]
    if found is None:
        return ""
    if (
        receipt.get("reason") in ("no_registered_model", "insufficient_geometry")
        and not (found["geometry"])
    ):
        found["shots"] = [
            {
                "kind": "extend",
                "label": "A",
                "text": "The engine could not link enough of these photos into one model. Add "
                "photos taken between the existing ones, so each new photo shows most of the "
                "dish seen in its neighbours, then generate again.",
            }
        ]
    if found["status"] == "complete":
        heading = "Capture complete"
        intro = (
            f"Every photo is linked, no open side is wider than {capture_plan.OPEN:.0f}° and the "
            "photos have more than one height. More photos are optional."
        )
    elif found["status"] == "full":
        heading = "This session is full"
        intro = (
            f"A run takes at most {capture_plan.MAX_SESSION} photos. Start a new session with "
            "the linked photos that matter most, then add the shots below."
        )
    else:
        count = len(found["shots"])
        heading = f"Next {count} photo{'s' if count != 1 else ''} to take"
        intro = "Take them in this order, add them below and generate again."
        if found["more"]:
            intro += f" {found['more']} more will follow in the next round."
    numbers = ""
    if found["span_degrees"] is not None:
        numbers = (
            f'<p class="capture-plan__now">Now: {found["linked"]} of {found["total"]} photos linked, '
            f"{found['distinct']} distinct viewpoints, {_degrees(found['span_degrees'])} around the "
            f"dish, largest open side {_degrees(found['largest_gap_degrees'])}, heights spread "
            f"{_degrees(found['elevation_spread_degrees'])}.</p>"
        )
    items = "".join(
        f'<li><span class="capture-plan__label">{escape(shot.get("label", ""))}</span> '
        f"{_badge(*KIND_LABELS[shot['kind']])} {escape(shot['text'])}</li>"
        for shot in found["shots"]
    )
    items += "".join(f"<li>{escape(tip)}</li>" for tip in repeated)
    listing = f'<ol class="capture-plan__shots">{items}</ol>' if items else ""
    return (
        f'<div class="guidance capture-plan" data-plan-status="{found["status"]}">'
        f"<h3>{escape(heading)}</h3><p>{escape(intro)}</p>{numbers}"
        f'<div class="capture-plan__body">{capture_plan.svg(found)}{listing}</div>'
        '<p class="hint">Top view: numbered dots are your linked photos (photo 1 at the bottom), '
        "letters are the planned shots, the inner ring is a new height. Read from the saved "
        "camera positions of this run, in the model's own frame; a heuristic, not a measured "
        "coverage.</p></div>"
    )


def _progress(store, receipt: dict) -> str:
    """Before and after for a run made by adding photos to an earlier run of this session."""
    lineage = receipt.get("lineage") or {}
    if lineage.get("kind") != "added" or receipt["status"] == "processing":
        return ""
    try:
        parent = store.read(UUID(hex=lineage["run"]))
    except (KeyError, ValueError):
        return ""
    found = capture_plan.progress(parent, receipt) if parent else None
    if found is None:
        return ""
    before, after = found["before"], found["after"]
    rows = (
        ("Photos", "photos", None),
        ("Linked", "linked", "up"),
        ("Distinct viewpoints", "distinct", "up"),
        ("Around the dish", "span_degrees", "up"),
        ("Largest open side", "largest_gap_degrees", "down"),
        ("Heights spread", "elevation_spread_degrees", "up"),
        ("3D points", "points", "up"),
        ("Photos still planned", "shots_planned", "down"),
    )
    body = "".join(
        f'<tr><th scope="row">{label}</th><td>{_value(before[key], key)}</td>'
        f"<td>{_value(after[key], key)}</td><td>{_delta(before[key], after[key], better) if better is not None else ''}</td></tr>"
        for label, key, better in rows
    )
    shots = "".join(
        f"<li>{_badge('filled', 'good') if shot['filled_by'] is not None else _badge('still open', 'warn')} "
        + escape(shot["text"])
        + (
            f' <span class="hint">(photo {shot["filled_by"] + 1})</span>'
            if isinstance(shot["filled_by"], int)
            else ""
        )
        + "</li>"
        for shot in found["shots"]
    )
    alignment = found["alignment"]
    caution = ""
    if alignment is None or not alignment["reliable"]:
        caution = (
            '<p class="notice">The two runs share too few linked photos to place the earlier plan '
            "in this model reliably, so filled shots are uncertain.</p>"
        )
    return f"""<section class="panel" id="capture-progress" aria-labelledby="progress-title">
      <h2 id="progress-title">What the added photos changed</h2>
      <p>{found["added_linked"]} of {found["added"]} added photos linked{f" ({found['added_weak']} weakly, asked again)" if found["added_weak"] else ""}. They filled
      {found["filled"]} of the {len(found["shots"])} shots the earlier run asked for.</p>
      {caution}
      <table class="compare-table"><thead><tr><th></th><th scope="col">Before</th><th scope="col">After</th><th scope="col">Change</th></tr></thead>
      <tbody>{body}</tbody></table>
      {f'<ol class="plain-list">{shots}</ol>' if shots else ""}
      <p class="hint">The earlier plan is placed in this model through the photos both runs linked
      (mean mismatch {alignment["residual_degrees"] if alignment else "—"}°); a shot counts as
      filled when an added photo landed within {capture_plan.FILLED:g}° of it.</p>
    </section>"""


def _value(value, key: str) -> str:
    if value is None:
        return "—"
    return _degrees(value) if key.endswith("_degrees") else str(value)


def _add_photos(version: str, receipt: dict) -> str:
    if receipt["status"] in ("processing",):
        return ""
    count = len(receipt.get("photos", []))
    return f"""<section class="panel" id="add-photos" aria-labelledby="add-title">
      <h2 id="add-title">Add photos to this session</h2>
      <p>The new run uses these {count} photos plus the ones you add. This result stays as it is,
      so you can compare before and after.</p>
      {_guidance(receipt)}
      <div class="add-form" data-add data-level="{escape(version, quote=True)}" data-parent="{receipt["id"]}">
        <label for="add-photos-input">JPEG photos of the same dish</label>
        <input id="add-photos-input" type="file" accept="image/jpeg" multiple>
        <button class="button" type="button" data-add-start>{icon("plus")} Generate with the added photos</button>
        <p role="status" data-add-status></p>
      </div>
    </section>"""


def _rerun(version: str, receipt: dict, state_stores: dict) -> str:
    """Buttons that run this run's photos with every other available version."""
    buttons = "".join(
        f'<button type="button" class="button button--secondary" data-rerun data-level="{escape(other.ident, quote=True)}" '
        f'data-source-level="{escape(version, quote=True)}" data-source="{receipt["id"]}">'
        f"{icon('play')} Run these photos with {escape(other.short)}</button>"
        for other in versions.VERSIONS
        if other.ident != version and other.ident in state_stores
    )
    return buttons


def _processed_note(version_id: str, receipt: dict) -> str:
    if _masked(receipt):
        mask = receipt["mask"]
        where = "post" if str(mask.get("variant", "")).endswith("_post") else "pre"
        how = (
            "The engine still received the full photo, so the plate and table help link the "
            "cameras; afterwards each 3D point seen mostly outside the food was removed."
            if where == "post"
            else "Features outside the mask were dropped before matching."
        )
        return escape(
            f"Food in full colour, plate dimmed, background dark: the {mask.get('method', '')} "
            f"mask saved with this run ({len(mask['images'])} photos in "
            f"{mask.get('seconds', 0):.1f} s, no learned weights). {how}"
        )
    if version_id == "colmap-sparse-v1":
        return (
            "Rotated upright from the camera tag and resized to at most 1600 px. "
            "Nothing is masked in v1."
        )
    return "Prepared by this version before the engine; see what changed above."


def _paired(version_id: str, ident: str, others) -> str:
    """A direct link to the same photos run with another version, the main comparison."""
    for other_version, other, reason in others:
        if reason != "same photos" or other_version == version_id:
            continue
        mine, theirs = versions.get(version_id), versions.get(other_version)
        if mine is None or theirs is None:
            continue
        left, right = (theirs, mine) if mine.baseline == theirs.ident else (mine, theirs)
        a, b = (f"run-{other['id']}", ident) if left is theirs else (ident, f"run-{other['id']}")
        return (
            f'<a class="button" href="/ai/compare?a={escape(a)}&amp;b={escape(b)}">'
            f"{icon('compare')} Compare {escape(left.short)} vs {escape(right.short)} on these photos</a>"
        )
    return ""


def run_page(context: str, state, version_id: str, store, receipt: dict) -> str:
    version = versions.get(version_id)
    title = version.title if version else version_id
    label, tone = STATUS[receipt["status"]]
    ident = run_id(receipt)
    entry = store.model(receipt["model"]) if "model" in receipt else None
    found = coverage(receipt)
    linked = set(found["linked"]) if found else None
    photos = receipt.get("photos", [])
    runs = versions.all_runs(state)
    others = counterparts(receipt, runs)

    if photos:
        original = _photo(
            version_id, receipt, "original", 0, "Original photo 1", data_flow="original"
        )
        processed = _photo(
            version_id,
            receipt,
            "mask" if _masked(receipt) else "input",
            0,
            "Processed photo 1",
            data_flow="input",
        )
    else:
        original = processed = '<p class="hint">No photos recorded.</p>'
    if entry is not None:
        model = _viewer(entry, title)
    elif receipt["status"] == "processing":
        model = '<p class="hint">The engine is running. This page refreshes when it finishes.</p>'
    else:
        model = (
            f'<p class="hint">No 3D result. {escape(FAILURES.get(receipt.get("reason"), ""))}</p>'
        )
    strip = "".join(
        f'<li><button type="button" class="photo-pick" data-photo="{index}" aria-pressed="{"true" if index == 0 else "false"}">'
        + _photo(version_id, receipt, "input", index, f"Photo {index + 1}")
        + f"<span>{index + 1}</span>"
        + (
            ""
            if linked is None
            else (_badge("linked", "good") if index in linked else _badge("not linked", "bad"))
        )
        + "</button></li>"
        for index in range(len(photos))
    )
    flow = _flow(original, processed, model, _processed_note(version_id, receipt))
    lineage = receipt.get("lineage") or {}
    session = ""
    if lineage.get("run"):
        kind = "Added photos to" if lineage.get("kind") == "added" else "Same photos as"
        session = (
            f'<p class="notice">{kind} the earlier result '
            f'<a href="{link("run-" + lineage["run"])}">{escape(lineage["run"][:8])}</a>, which is kept. '
            f'<a href="/ai/compare?a=run-{escape(lineage["run"])}&amp;b={escape(ident)}">Compare before and after</a></p>'
        )
    compare_links = "".join(
        f'<li><a href="/ai/compare?a={escape(ident)}&amp;b=run-{other["id"]}">'
        f"{escape(versions.get(v).short if versions.get(v) else v)} · run {other['id'][:8]}</a> {_badge(reason, 'info')}</li>"
        for v, other, reason in others
    )
    compare = (
        f'<ul class="plain-list">{compare_links}</ul>'
        if compare_links
        else '<p class="hint">No other run on these photos yet. Use the button above to run them with another version.</p>'
    )
    changed = ""
    if version:
        baseline = versions.get(version.baseline) if version.baseline else None
        changed = (
            f'<details class="more" open><summary>What this version changes</summary><p>{escape(version.changed)}</p>'
            + (f"<p>Compared with {escape(baseline.title)}.</p>" if baseline else "")
            + f'<p class="hint">{escape(version.recipe)}</p></details>'
        )
    reason = FAILURES.get(receipt.get("reason"), "")
    processing = (
        f' data-run="{receipt["id"]}" data-level="{escape(version_id, quote=True)}"'
        if receipt["status"] == "processing"
        else ""
    )
    engine = (receipt.get("engine") or {}).get("pycolmap")
    details = (
        f'<details class="more wrap-code"><summary>Engine, settings and files</summary>'
        f"<p>PyCOLMAP {escape(engine)} · options {escape(str(receipt.get('options', {})))}</p>"
        f"<p>Engine source SHA-256 <code>{escape(receipt.get('engine_source_sha256', ''))}</code></p>"
        f"<p>Run folder <code>generation/{escape(version_id)}/{receipt['id']}</code> on this computer.</p></details>"
        if engine
        else ""
    )
    phone = getattr(state, "phone_share", None)
    found_qr = (
        phone.model_qr(entry.ident)
        if entry is not None and phone is not None and hasattr(phone, "model_qr")
        else None
    )
    content = f"""<div class="page-intro result-head" id="generation"{processing}>
        <p class="eyebrow"><span></span><a href="/ai/evolution#versions">AI Evolution</a> · {escape(title)}</p>
        <h1>Run {receipt["id"][:8]} {_badge(label, tone)}</h1>
        <p role="status" id="generation-status">{escape(reason)}</p>
        <p class="hint">{escape(receipt.get("created_at", "")[:16].replace("T", " "))} UTC · {len(photos)} photos · private to this computer</p>
      </div>
      {session}
      <div class="result-actions actions">
        <a class="button" href="/ai/generate/{escape(version_id)}">{icon("plus")} Generate with this version</a>
        {_paired(version_id, ident, others)}
        {_rerun(version_id, receipt, versions.stores(state))}
        <a class="button button--secondary" href="#add-photos">{icon("plus")} Add photos</a>
        <a class="button button--secondary" href="#compare">{icon("compare")} Compare</a>
        <p role="status" data-rerun-status></p>
      </div>
      {_run_stats(receipt)}
      {_progress(store, receipt)}
      {changed}
      {flow}
      <section class="panel"><h2>All photos</h2><p class="hint">Choose a photo to see its original and processed version above.</p>
        <ul class="photo-strip">{strip}</ul></section>
      <div class="dashboard-grid">
        <section class="panel" id="compare"><h2>Compare</h2>{compare}</section>
        <section class="panel"><h2>Phone and files</h2>
          {'<p class="actions">' + _downloads(entry) + "</p>" if entry is not None else ""}
          {phone_block(found_qr) if entry is not None else '<p class="hint">A phone view needs a 3D result.</p>'}
          {details}</section>
      </div>
      {_add_photos(version_id, receipt)}
      <script type="module" src="/workspace-static/results.js"></script>
      {'<script type="module" src="/workspace-static/model-viewer.js"></script>' if entry is not None else ""}"""
    return views._layout(
        f"Run {receipt['id'][:8]}", content, Platform.RESEARCH, active="evolution", context=context
    )


# ---------------------------------------------------------------- ledger records


def level_page(context: str, level: dict, entry, phone) -> str:
    ident = level["id"]
    metrics = "".join(
        f"<tr><th scope='row'>{escape(name.replace('_', ' '))}</th><td>{escape(research._metric(metric))}</td></tr>"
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
    engines = escape(", ".join(level["engines"]) or "no engine")
    model = (
        _viewer(entry, level["title"])
        if entry is not None
        else '<p class="hint">No 3D package was saved for this record.</p>'
    )
    flow = _flow(
        f'<p class="hint">The input photos of this record are not stored in the workspace. {sources}</p>',
        f'<p>Engines: {engines}</p><p class="hint">Commit <code>{escape(level["commit"][:12])}</code></p>',
        model,
        "",
    )
    found = phone.level_qr(ident) if phone is not None and hasattr(phone, "level_qr") else None
    if found is None and entry is not None and phone is not None and hasattr(phone, "model_qr"):
        found = phone.model_qr(entry.ident)
    content = f"""<div class="page-intro result-head">
        <p class="eyebrow"><span></span><a href="/ai/evolution#history">Experiment history</a> · Stage {escape(level["stage"])}</p>
        <h1>{escape(research.short_id(ident))} · {escape(level["title"])}</h1>
        <p>{research.data_class(level["classification"])} {research.outcome(level["outcome"])}</p>
      </div>
      <p class="notice">This is a saved experiment record, not a version you can run.
        <a href="/ai/evolution#versions">Runnable versions</a> generate new results from your photos.</p>
      <div class="result-actions actions">
        <a class="button button--secondary" href="/ai/compare?a={escape(ident, quote=True)}">{icon("compare")} Compare with another record</a>
        <a class="button button--secondary" href="/ai/evolution#level-{escape(ident, quote=True)}">{icon("evolution")} In the history timeline</a>
      </div>
      {flow}
      <div class="dashboard-grid">
        <section class="panel"><h2>Saved results</h2><table class="levels metric-table"><tbody>{metrics}</tbody></table>
          <p class="level-limits">{escape(level["limitations"])}</p></section>
        <section class="panel"><h2>Reproduce, phone and files</h2><p class="wrap-code">{reproduce}</p>
          {'<p class="actions">' + _downloads(entry) + "</p>" if entry is not None else ""}
          {phone_block(found)}</section>
      </div>
      {'<script type="module" src="/workspace-static/model-viewer.js"></script>' if entry is not None else ""}"""
    return views._layout(
        level["title"], content, Platform.RESEARCH, active="evolution", context=context
    )


# ---------------------------------------------------------------- versions


def version_page(context: str, state, version) -> str:
    store = versions.store(state, version.ident)
    baseline = versions.get(version.baseline) if version.baseline else None
    head = f"""<div class="page-intro"><p class="eyebrow"><span></span><a href="/ai/evolution#versions">AI Evolution</a> · Runnable version</p>
      <h1>{escape(version.title)} {_badge(version.status, versions.STATUS_TONES.get(version.status, "neutral"))}</h1>
      <p>{escape(version.changed)}</p>
      <p class="hint">{escape(version.recipe)}{" · compared with " + escape(baseline.title) if baseline else ""}</p></div>"""
    if store is None:
        body = (
            '<section class="panel"><h2>Generation is off</h2>'
            "<p>Start the local workspace with <code>--enable-generation</code> "
            "and the optional locked engines group to start new runs.</p></section>"
        )
    else:
        rows = "".join(
            f'<li><a href="{link(run_id(receipt))}">Run {receipt["id"][:8]}</a> '
            f'{_badge(*STATUS[receipt["status"]])} <span class="hint">{len(receipt.get("photos", []))} photos · '
            f"{escape(receipt.get('created_at', '')[:16].replace('T', ' '))}</span></li>"
            for receipt in store.recent()
        )
        body = f"""<section class="panel" id="generation" data-level="{escape(version.ident, quote=True)}">
          <h2>Generate from photos</h2>
          <p>Use 4–24 overlapping JPEGs of one stationary dish, all taken with the same camera.
          Display scale and orientation are unverified.</p>
          <label for="generation-photos">Choose JPEG photos you can use on this computer</label>
          <input id="generation-photos" type="file" accept="image/jpeg" multiple>
          <p class="hint">Up to 8 MiB per photo and 40 MiB total.</p>
          <button class="button" type="button" id="start-generation">{icon("play")} Generate</button>
          <p role="status" id="generation-status"></p>
        </section>
        <section class="panel"><h2>Runs of this version</h2>
          {'<ul class="plain-list">' + rows + "</ul>" if rows else "<p>No runs recorded yet.</p>"}</section>"""
    return views._layout(
        version.title,
        head + body + '<script type="module" src="/workspace-static/generation.js"></script>',
        Platform.RESEARCH,
        active="evolution",
        context=context,
    )


def versions_section(state) -> str:
    """Runnable versions first on AI Evolution, with their latest runs."""
    available = versions.stores(state)
    runs = versions.all_runs(state)
    cards = []
    for version in versions.VERSIONS:
        own = [receipt for v, receipt in runs if v == version.ident]
        latest = (
            f'<a href="{link(run_id(own[0]))}">Latest run {own[0]["id"][:8]}</a> · {len(own)} saved'
            if own
            else "No runs on this computer yet"
        )
        action = (
            f'<a class="button" href="/ai/generate/{escape(version.ident)}">{icon("play")} Generate with this version</a>'
            if version.ident in available
            else f'<a class="button button--secondary" href="/ai/generate/{escape(version.ident)}">Version page</a>'
        )
        cards.append(
            f"""<article class="version-card"><header><span class="result-id">{escape(version.short)}</span>
              {_badge(version.status, versions.STATUS_TONES.get(version.status, "neutral"))}</header>
              <h3><a href="/ai/generate/{escape(version.ident)}">{escape(version.title)}</a></h3>
              <p>{escape(version.changed)}</p><p class="hint">{latest}</p><p class="actions">{action}</p></article>"""
        )
    recent = "".join(
        f'<li><a href="{link(run_id(receipt))}">{escape(versions.get(v).short if versions.get(v) else v)} · run {receipt["id"][:8]}</a> '
        f'{_badge(*STATUS[receipt["status"]])} <span class="hint">{len(receipt.get("photos", []))} photos</span></li>'
        for v, receipt in runs[:8]
    )
    off = (
        ""
        if available
        else '<p class="hint">Generation is off in this launch. Start the workspace with '
        "<code>--enable-generation</code> to run a version on your photos.</p>"
    )
    return f"""<section class="section" id="versions" aria-labelledby="versions-title">
      <div class="section-head"><h2 id="versions-title">Runnable AI versions</h2></div>{off}
      <div class="version-grid">{"".join(cards)}</div>
      {'<section class="panel"><h3>Latest runs</h3><ul class="plain-list">' + recent + "</ul></section>" if recent else ""}
    </section>"""


# ---------------------------------------------------------------- comparison


def _delta(a, b, better) -> str:
    if not isinstance(a, int | float) or not isinstance(b, int | float):
        return ""
    change = b - a
    if change == 0:
        return _badge("same", "neutral")
    tone = "neutral"
    if better:
        tone = "good" if (change > 0) == (better == "up") else "bad"
    text = (
        f"{change:+,.3f}".rstrip("0").rstrip(".") if isinstance(change, float) else f"{change:+,}"
    )
    return _badge(text, tone)


def compare_runs(context: str, left: tuple, right: tuple) -> str:
    (va, store_a, a), (vb, store_b, b) = left, right
    names = []
    for version_id, receipt in ((va, a), (vb, b)):
        version = versions.get(version_id)
        names.append(f"{version.short if version else version_id} · run {receipt['id'][:8]}")
    if _same_photos(a, b):
        relation = _badge(f"Same {len(a.get('photos', []))} photos", "good")
    else:
        relation = _badge(
            f"{_shared(a, b)} shared photos · {len(a.get('photos', []))} vs {len(b.get('photos', []))}",
            "warn",
        )
    rows = []
    ma, mb = with_views(a), with_views(b)
    for label, key, fmt, better in RUN_METRICS:
        if key not in ma and key not in mb:
            continue
        cell = lambda m: fmt.format(m[key]) if key in m else "—"  # noqa: E731
        rows.append(
            f"<tr><th scope='row'>{label}</th><td>{cell(ma)}</td><td>{cell(mb)}</td><td>{_delta(ma.get(key), mb.get(key), better)}</td></tr>"
        )
    rows.append(
        f"<tr><th scope='row'>Photos used</th><td>{len(a.get('photos', []))}</td><td>{len(b.get('photos', []))}</td>"
        f"<td>{_delta(len(a.get('photos', [])), len(b.get('photos', [])), None)}</td></tr>"
    )
    ea, eb = a.get("elapsed_seconds"), b.get("elapsed_seconds")
    rows.append(
        f"<tr><th scope='row'>Processing time</th><td>{'—' if ea is None else f'{ea:.1f} s'}</td>"
        f"<td>{'—' if eb is None else f'{eb:.1f} s'}</td><td>{_delta(ea, eb, 'down')}</td></tr>"
    )
    fa, fb = a.get("food_metrics") or {}, b.get("food_metrics") or {}
    order = [key for key in FOOD_METRICS if key in fa or key in fb]
    order += sorted((set(fa) | set(fb)) - set(order))
    for key in order:
        better = FOOD_METRICS.get(key, ("", None))[1]
        cell = lambda m: escape(_food_value(key, m[key])) if key in m else "—"  # noqa: E731
        rows.append(
            f"<tr><th scope='row'>{escape(_food_label(key))}</th><td>{cell(fa)}</td>"
            f"<td>{cell(fb)}</td><td>{_delta(fa.get(key), fb.get(key), better)}</td></tr>"
        )
    models = []
    for version_id, store, receipt, name in (
        (va, store_a, a, names[0]),
        (vb, store_b, b, names[1]),
    ):
        entry = store.model(receipt["model"]) if "model" in receipt else None
        status, tone = STATUS[receipt["status"]]
        canvas = (
            f'<div class="result-thumb"><canvas class="model-canvas model-canvas--thumb" data-model="{escape(entry.ident, quote=True)}" '
            f'width="480" height="300" role="img" aria-label="3D points of {escape(name, quote=True)}"></canvas></div>'
            if entry is not None
            else f'<div class="result-thumb"><p class="hint">{escape(FAILURES.get(receipt.get("reason"), status))}</p></div>'
        )
        models.append(
            f'<article class="compare-run">{canvas}<h3><a href="{link(run_id(receipt))}">{escape(name)}</a> {_badge(status, tone)}</h3></article>'
        )
    count = max(len(a.get("photos", [])), len(b.get("photos", [])))
    found_a, found_b = coverage(a), coverage(b)

    def cell(version_id, receipt, found, index):
        if index >= len(receipt.get("photos", [])):
            return '<td class="hint">not in this run</td>'
        state = ""
        if found is not None:
            state = (
                _badge("linked", "good")
                if index in found["linked"]
                else _badge("not linked", "bad")
            )
        kind = "mask" if _masked(receipt) else "input"
        return f"<td>{_photo(version_id, receipt, kind, index, f'Processed photo {index + 1}')}{state}</td>"

    photo_rows = "".join(
        f"<tr><th scope='row'>{index + 1}</th>{cell(va, a, found_a, index)}{cell(vb, b, found_b, index)}</tr>"
        for index in range(count)
    )
    content = f"""<div class="page-intro"><p class="eyebrow"><span></span><a href="/ai/compare">Compare</a></p>
      <h1>{escape(names[0])} vs {escape(names[1])}</h1><p>{relation}</p></div>
      <div class="compare-runs">{"".join(models)}</div>
      <section class="panel"><h2>Measurements</h2>
        <div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels compare-table">
        <thead><tr><th scope="col">Measure</th><th scope="col">{escape(names[0])}</th><th scope="col">{escape(names[1])}</th><th scope="col">Change</th></tr></thead>
        <tbody>{"".join(rows)}</tbody></table></div>
        <p class="hint">Green means better in the stated direction. Point count has no better direction:
        more points can also mean more background.</p></section>
      <section class="panel"><h2>Photos side by side</h2>
        <div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="photo-compare">
        <thead><tr><th scope="col">#</th><th scope="col">{escape(names[0])}</th><th scope="col">{escape(names[1])}</th></tr></thead>
        <tbody>{photo_rows}</tbody></table></div></section>
      <script type="module" src="/workspace-static/model-viewer.js"></script>"""
    return views._layout(
        "Compare runs", content, Platform.RESEARCH, active="compare", context=context
    )


def run_picker(state) -> str:
    """Two run pickers on Compare; the script opens the comparison page."""
    runs = versions.all_runs(state)
    if len(runs) < 2:
        return ""
    options = "".join(
        f'<option value="run-{receipt["id"]}">{escape(versions.get(v).short if versions.get(v) else v)} · run {receipt["id"][:8]} · '
        f"{len(receipt.get('photos', []))} photos · {escape(STATUS[receipt['status']][0])}</option>"
        for v, receipt in runs
    )
    return f"""<section class="panel" id="compare-runs"><h2>Compare two generation runs</h2>
      <div class="compare-pickers" data-run-compare>
        <div class="compare-side"><label for="run-a">First run</label><select id="run-a">{options}</select></div>
        <div class="compare-side"><label for="run-b">Second run</label><select id="run-b">{options.replace("<option ", "<option ", 1)}</select></div>
      </div>
      <p class="actions"><button type="button" class="button" data-run-compare-open>{icon("compare")} Compare these runs</button></p>
      <script type="module" src="/workspace-static/results.js"></script></section>"""
