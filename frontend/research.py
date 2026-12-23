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


CLASS_GROUPS = {
    "real_reported": "real",
    "real_verified": "real",
    "public_real_food": "real",
    "external_replica": "replica",
    "authored": "synthetic",
}


def thumb(level: dict, model=None) -> str:
    """3D preview of the level's saved package, or an honest tile when none was saved."""
    if model is not None:
        return (
            f'<div class="result-thumb"><canvas class="model-canvas model-canvas--thumb" '
            f'data-model="{escape(model.ident, quote=True)}" width="320" height="180" '
            f'role="img" aria-label="3D points of {escape(level["title"], quote=True)}"></canvas>'
            f'<span class="thumb-tag">{icon("cube")} 3D</span></div>'
        )
    group = CLASS_GROUPS.get(level["classification"], "other")
    return (
        f'<div class="result-thumb result-thumb--{group}" aria-hidden="true">'
        f'<span class="thumb-id">{escape(short_id(level["id"]))}</span></div>'
    )


def level_card(level: dict, *, compact: bool = False, model=None, gallery: bool = False) -> str:
    metrics = list(level["metrics"].items())[: 2 if compact else 3]
    rows = "".join(
        f"<li><span>{escape(name.replace('_', ' '))}</span><b>{escape(_metric(metric))}</b></li>"
        for name, metric in metrics
    )
    engines = ", ".join(level["engines"]) or "no engine"
    group = CLASS_GROUPS.get(level["classification"], "other")
    extra = (
        f' data-group="{group}" data-outcome="{escape(level["outcome"], quote=True)}"'
        if gallery
        else ""
    )
    view = (
        f'<a class="card-action" href="/ai/3d-ar?model={escape(model.ident, quote=True)}">'
        f"{icon('cube')} Open in 3D</a>"
        if model is not None
        else ""
    )
    if gallery:
        view += (
            f'<a class="card-action" href="#level-{escape(level["id"], quote=True)}">'
            "View results and evidence</a>"
        )
    return f"""<article class="result-card"{extra}>{thumb(level, model)}
      <header><span class="result-id">{escape(short_id(level["id"]))}</span>
        {data_class(level["classification"])} {outcome(level["outcome"])}</header>
      <h3><a href="/ai/evolution#level-{escape(level["id"], quote=True)}">{escape(level["title"])}</a></h3>
      <p class="result-meta">{escape(level["stage"])} · {escape(engines)}</p>
      <ul class="result-metrics">{rows}</ul>{view}</article>"""


def engine_strip() -> str:
    chips = "".join(
        f'<li><a href="/ai/research#engine-{escape(e["id"])}"><span class="stage-id">{escape(e["id"])}</span>'
        f"<span>{escape(e['name'])}</span>{_badge(e['status'], ENGINE_TONES.get(e['status'], 'neutral'))}</a></li>"
        for e in _roadmap()["engines"]
    )
    return f'<ul class="engine-strip">{chips}</ul>'


def _model_script(saved) -> str:
    return (
        '<script type="module" src="/workspace-static/model-viewer.js"></script>' if saved else ""
    )


def home(sessions: str, current_stage: str, saved=()) -> str:
    from frontend.models import by_level

    levels = _levels()
    linked = by_level(saved)
    if levels:
        latest = list(levels.values())[-3:][::-1]
        results = (
            '<div class="result-grid">'
            + "".join(level_card(level, model=linked.get(level["id"])) for level in latest)
            + "</div>"
            + _model_script(saved)
        )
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
        f'<li class="mini-step mini-step--{escape(tone)}"><span class="step-number">{n}</span>'
        f"<span>{escape(title)}</span>{_badge(state, tone)}</li>"
        for n, (title, _detail, tone, state) in enumerate(STUDIO_STEPS, 1)
    )
    return f'<ol class="mini-steps" aria-label="AI Studio workflow">{steps}</ol>'


def studio_model(saved) -> str:
    """Latest saved reconstruction beside the capture; this session's photos are not rebuilt here."""
    if not saved:
        return empty(
            "No saved 3D model yet",
            "A model appears here once a reconstruction is packaged and the workspace is started "
            "with <code>--models</code>.",
        )
    entry = sorted(
        saved, key=lambda item: (item.manifest or {}).get("class") != "real_reconstruction"
    )[0]
    return f"""<div class="result-thumb studio-thumb"><canvas class="model-canvas model-canvas--thumb"
      data-model="{escape(entry.ident, quote=True)}" width="480" height="270" role="img"
      aria-label="3D points of {escape(entry.title, quote=True)}"></canvas></div>
      <p><strong>{escape(entry.title)}</strong> {_model_badge(entry)}</p>
      <p class="hint">Latest saved reconstruction. Photos checked here are not reconstructed in the
      browser; that needs a calibrated study.</p>
      <p class="actions"><a class="button button--secondary" href="/ai/3d-ar?model={escape(entry.ident, quote=True)}">{icon("cube")} Open in 3D</a></p>
      <script type="module" src="/workspace-static/model-viewer.js"></script>"""


def studio(context: str, saved=()) -> str:
    from frontend.views import capture_workbench

    return f"""<div id="food-pair" class="studio-workbench" data-context="{escape(context, quote=True)}">
    {capture_workbench(studio_model(saved), studio_steps())}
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


MODEL_CLASSES = {
    "real_reconstruction": ("Real food · sparse points", "warn"),
    "synthetic": ("Synthetic fixture", "neutral"),
    "mock": ("Mock", "bad"),
    "preview": ("Preview", "warn"),
}


def _model_badge(entry) -> str:
    manifest = entry.manifest or {}
    label, tone = MODEL_CLASSES.get(manifest.get("class"), ("Unknown", "neutral"))
    if manifest.get("representation") == "textured_mesh" and manifest.get("class") == (
        "real_reconstruction"
    ):
        label, tone = "Real food · textured surface", "good"
    return _badge(label, tone)


def _geometry_fact(manifest: dict) -> str:
    """Points for point packages; triangles, texture and photos for textured surfaces."""
    source = manifest.get("input", {})
    mesh = manifest.get("mesh")
    if manifest.get("representation") == "textured_mesh" and mesh:
        photos = f"{source.get('registered', '—')} of {source.get('photos', '—')} photos"
        if manifest.get("level") == "burger-profile-v1":
            photos = "1 mapped photo · manual shape · rear repeated · no camera poses"
        return (
            f"<div><dt>Surface</dt><dd>{int(mesh.get('triangles', 0)):,} triangles · "
            f"{escape(str(mesh.get('texture_px', '—')))} px photo texture · {escape(photos)}</dd></div>"
        )
    return (
        f"<div><dt>Points</dt><dd>{escape(str(source.get('points_kept', '—')))} kept of "
        f"{escape(str(source.get('points', '—')))}</dd></div>"
    )


def _phone_block(entry, phone) -> str:
    """QR for the model's phone page while the opt-in share runs; otherwise how to start it."""
    found = (
        phone.model_qr(entry.ident) if phone is not None and hasattr(phone, "model_qr") else None
    )
    if found is None and entry.ident.startswith("trial-"):
        return f'<a class="button" href="/ai/playground/runs#{escape(entry.ident, quote=True)}">Share in AR · QR in Playground</a>'
    if found is None:
        return (
            f'<p class="actions"><a class="button button--secondary" href="/ai/qr">{icon("qr")} '
            "Phone AR</a></p>"
        )
    link, svg = found
    return (
        f'<div class="phone-inline"><div class="qr-code">{svg}</div><p class="hint">Scan with the '
        f"phone camera on the same Wi-Fi to turn it in 3D or place it in AR. "
        f'<a href="{escape(link, quote=True)}">Phone page</a></p></div>'
    )


def _model_info(entry, levels: dict, selected: bool, phone=None, *, local_run=False) -> str:
    manifest = entry.manifest or {}
    level = levels.get(entry.level or "")
    level_link = (
        f'<a href="/ai/evolution#level-{escape(entry.level, quote=True)}">'
        f"{escape(short_id(entry.level))} · {escape(level['title'])}</a>"
        if level
        else "—"
    )
    if level:
        level_link += " " + data_class(level["classification"])
    elif local_run:
        level_link = escape(entry.level or "Local generation")
    phone_action = (
        '<p class="hint">Phone placement has not been recorded for this local run.</p>'
        if local_run
        else _phone_block(entry, phone)
    )
    downloads = "".join(
        f'<a class="button button--secondary" href="/ai/models/{escape(entry.ident, quote=True)}/download/{kind}" download>'
        f"{icon('download')} {label}</a>"
        for kind, label in (("glb", "GLB · Android"), ("usdz", "USDZ · iPhone"))
        if kind in entry.files
    )
    hidden = "" if selected else " hidden"
    return f"""<div class="model-info" data-model-info="{escape(entry.ident, quote=True)}"{hidden}>
      <h3>{escape(entry.title)}</h3>
      <dl class="facts"><div><dt>Saved level</dt><dd>{level_link}</dd></div>
        {_geometry_fact(manifest)}
        <div><dt>Scale</dt><dd>{escape(manifest.get("scale", {}).get("meaning", "Unknown"))}</dd></div></dl>
      <p class="actions">{downloads}</p>{phone_action}
      <details class="more"><summary>Source and limitations</summary>
        <p>{escape(manifest.get("note", ""))}</p><p><small>{escape(manifest.get("source", ""))}</small></p></details>
    </div>"""


def viewer(saved, selected: str | None = None, phone=None, *, local_run=False) -> str:
    """Interactive viewer for saved 3D packages; empty state when none are attached."""
    if not saved:
        return (
            '<section class="panel">'
            + empty(
                "No saved 3D models attached",
                "Start the workspace with <code>--models &lt;folder&gt;</code> pointing at a folder "
                "made by <code>python -m scripts.phone_ar import-ply</code>. Packages are checked "
                "against their recorded hashes before they are shown.",
            )
            + "</section>"
        )
    levels = _levels() or {}
    ranked = sorted(
        saved, key=lambda entry: (entry.manifest or {}).get("class") != "real_reconstruction"
    )
    current = selected if any(entry.ident == selected for entry in saved) else ranked[0].ident
    picker = "".join(
        f'<li><button type="button" class="model-pick" data-pick="{escape(entry.ident, quote=True)}" '
        f'aria-pressed="{"true" if entry.ident == current else "false"}">'
        f"<span>{escape(short_id(entry.level) if entry.level else entry.ident)}</span> "
        f"<strong>{escape(entry.title)}</strong> {_model_badge(entry)}</button></li>"
        for entry in ranked
    )
    info = "".join(
        _model_info(entry, levels, entry.ident == current, phone, local_run=local_run)
        for entry in ranked
    )
    return f"""<section class="viewer-stage" aria-labelledby="viewer-title">
      <h2 id="viewer-title" class="visually-hidden">3D viewer</h2>
      <div class="viewer-main">
        <div class="viewer-frame" tabindex="0" role="group"
          aria-label="3D viewer. Drag or use arrow keys to rotate, plus and minus to zoom.">
          <canvas id="model-view" class="model-canvas" data-model="{escape(current, quote=True)}"
            data-interactive="true" width="960" height="600" aria-hidden="true"></canvas>
          <p class="viewer-status" role="status" data-viewer-status>Loading saved points…</p>
        </div>
        <div class="viewer-toolbar">
          <button type="button" class="button button--secondary" data-view="reset">{icon("refresh")} Reset</button>
          <button type="button" class="button button--secondary" data-view="spin" aria-pressed="false">{icon("play")} Turn</button>
          <button type="button" class="button button--secondary" data-view="in" aria-label="Zoom in">+</button>
          <button type="button" class="button button--secondary" data-view="out" aria-label="Zoom out">−</button>
          <span class="viewer-hint">Drag to rotate · scroll or pinch to zoom</span>
        </div>
      </div>
      <aside class="viewer-side"><ul class="model-list">{picker}</ul>{info}</aside>
    </section>
    <script type="module" src="/workspace-static/model-viewer.js"></script>"""


def view3d(saved=(), selected: str | None = None, phone=None) -> str:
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
    return f"""{viewer(saved, selected, phone)}
    <details class="panel advanced"><summary>What 3D and AR can show today</summary>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Scrollable table"><table class="levels"><thead><tr><th scope="col">Capability</th>
      <th scope="col">State</th><th scope="col">Detail</th></tr></thead><tbody>{rows}</tbody></table></div>
      <ul class="viewer-list">
        <li><a href="/ai/studio">Calibrated study inspector</a>: before and after revisions with cameras,
        opened from AI Studio or with <code>uv run --locked --no-sync python -m scripts.review_viewer study</code>.</li>
        <li><a href="/ai/qr">Phone AR</a>: QR codes open saved levels on a phone while the local share runs. Scale is display-only.</li>
      </ul>
    </details>
    <details class="panel advanced"><summary>Engines behind 3D and AR</summary><ul class="engine-list">{cards}</ul></details>"""


def _phone_kind(level_id: str, linked: dict) -> str:
    return _badge("3D + AR", "good") if level_id in linked else _badge("Result page", "neutral")


def qr(phone, saved=()) -> str:
    from frontend.models import by_level

    levels = _levels() or {}
    linked = by_level(saved)
    if phone is not None and hasattr(phone, "entries"):
        linked = {
            entry.level: entry
            for entry in phone.entries.values()
            if entry.kind == "model" and entry.level
        } or linked
    order = sorted(levels.items(), key=lambda item: item[0] not in linked)
    if phone is None or not hasattr(phone, "level_qr"):
        listed = "".join(
            f"<li><span class='result-id'>{escape(short_id(ident))}</span> "
            f"<span>{escape(level['title'])}</span> {_phone_kind(ident, linked)}</li>"
            for ident, level in order
        )
        steps = (
            (
                "Start the share",
                "<code>python -m scripts.launch_workspace --phone-ar --phone-ar-models &lt;folder&gt;</code>",
            ),
            (
                "Join the same Wi-Fi",
                "Phone and computer on one trusted network. On Windows with WSL, "
                "use mirrored networking or run the workspace with Windows Python.",
            ),
            (
                "Scan a QR code",
                "It opens the result on the phone; levels with a 3D package can be turned "
                "and placed in AR. Scale is display-only.",
            ),
        )
        guide = "".join(
            f'<li class="step step--good"><span class="step-number">{n}</span><div><strong>{title}</strong><p>{detail}</p></div></li>'
            for n, (title, detail) in enumerate(steps, 1)
        )
        return (
            '<section class="panel">'
            + empty(
                "Phone sharing is off",
                "QR codes appear here only while the opt-in local share runs. Links expire and "
                "nothing is uploaded or published.",
            )
            + f'<ol class="stepper" aria-label="Turn on phone sharing">{guide}</ol></section>'
            + f'<section class="panel"><h2>Ready for the phone</h2><ul class="phone-ready">{listed}</ul></section>'
        )
    cards = []
    for ident, level in order:
        found = phone.level_qr(ident)
        if found is None:
            continue
        link, svg = found
        cards.append(
            f'<article class="qr-card" data-qr-card><div class="qr-code">{svg}</div>'
            f"<div><span class='result-id'>{escape(short_id(ident))}</span> {data_class(level['classification'])} "
            f"{_phone_kind(ident, linked)}<h3>{escape(level['title'])}</h3>"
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
    board = escape(phone.url(), quote=True) if hasattr(phone, "url") else ""
    return (
        '<p class="notice">The phone share is running on your local network. Links expire; scale '
        f'is display-only. <a href="{board}">All results on one phone board</a>.</p>'
        f'<div class="qr-grid">{"".join(cards)}</div><script type="module" src="/workspace-static/qr.js"></script>'
    )


def compare(levels_widget: str) -> str:
    return levels_widget


def additional_results(saved, levels, linked):
    """Keep alternative runs and packages outside the ledger accessible by package ID."""
    primary = {entry.ident for key, entry in linked.items() if key in levels}
    surfaces, other = [], []
    for entry in saved:
        if entry.ident in primary:
            continue
        href = "/ai/3d-ar?model=" + escape(entry.ident, quote=True)
        title = escape(entry.title)
        manifest = entry.manifest or {}
        if manifest.get("representation") == "textured_mesh":
            surfaces.append(
                f'<article class="result-card">{thumb({"title": entry.title}, entry)}'
                f'<h3><a href="{href}">{title}</a></h3>'
                f'<p class="result-meta">{escape(manifest.get("source", ""))}</p>'
                f'<a class="card-action" href="{href}">{icon("cube")} Open in 3D</a></article>'
            )
        else:
            other.append(f'<li><a href="{href}">{title}</a> · {escape(entry.ident)}</li>')
    if not surfaces and not other:
        return ""
    tiles = (
        '<h2>Textured models</h2><div class="result-grid result-grid--gallery">'
        + "".join(surfaces)
        + "</div>"
        if surfaces
        else ""
    )
    runs = (
        f'<details class="more"><summary>Additional 3D results ({len(other)})</summary>'
        f"<ul>{''.join(other)}</ul></details>"
        if other
        else ""
    )
    return f'<section aria-label="Saved 3D results">{tiles}{runs}</section>'


def bread_gallery(entries, phone):
    labels = [
        ("Sparse reconstruction", "COLMAP triangulated matching points across the input views."),
        ("Surface v1", "A connected mesh carries a photo texture. Hidden sides are inferred."),
        ("Surface v2", "Hole closure, outline walls, roughness and occlusion maps."),
    ]
    cards = []
    for entry, (title, change) in zip(entries, labels, strict=True):
        ident = escape(entry.ident, quote=True)
        source = f"/ai/models/{ident}/bread-photo/0"
        mesh = entry.manifest.get("mesh")
        metric = (
            f"{mesh['triangles']:,} triangles · {mesh['texture_px']} px texture"
            if mesh
            else f"{entry.manifest['input']['points_kept']:,} displayed points"
        )
        ar = phone.model_qr(entry.ident) if phone and hasattr(phone, "model_qr") else None
        qr = f'<div class="qr-code">{ar[1]}</div>' if ar else ""
        cards.append(f"""<article class="result-card">
          <h3>{title}</h3>
          <div class="dish-pair"><a href="{source}" target="_blank" rel="noopener">
          <img src="{source}" alt="Original bread photo, first of 14"></a>
          {thumb({"title": title}, entry)}</div>
          <p class="result-meta">Original photo · Drag the 3D preview</p>
          <p>{escape(change)}</p><strong>{metric}</strong>
          <a class="card-action" href="/ai/3d-ar?model={ident}">Open in 3D</a>
          <a class="card-action" rel="ar" href="/ai/models/{ident}/download/usdz"><img src="{source}" width="28" height="28" alt=""> iPhone AR · USDZ</a>
          {qr}<p class="hint">Physical AR evidence pending · Display scale</p></article>""")
    photos = "".join(
        f'<a href="/ai/models/{escape(entries[0].ident)}/bread-photo/{i}" target="_blank" rel="noopener">'
        f'<img loading="lazy" src="/ai/models/{escape(entries[0].ident)}/bread-photo/{i}" alt="Bread photo {i + 1}"></a>'
        for i in range(14)
    )
    from frontend.models import bread_phone_capture

    capture = ""
    if bread_phone_capture():
        capture = f"""<details class="more"><summary>iPhone AR photo · Version unconfirmed</summary>
        <img loading="lazy" class="bread-capture" src="/ai/models/{escape(entries[0].ident)}/bread-phone"
        alt="Bread displayed in AR above a laptop on an iPhone">
        <p>Owner capture. The exact model version is unknown.</p></details>"""
    return f"""<h2>One bread dish · 14 shared photos</h2>
        <p>Nutrition5k · Google Research · Camera A ·
        <a href="https://github.com/google-research-datasets/Nutrition5k">Source</a> ·
        <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></p>
        <div class="result-grid bread-grid">{"".join(cards)}</div>
        <details class="more"><summary>All 14 original photos</summary><div class="bread-strip">{photos}</div></details>{capture}"""


def evolution(phone=None, saved=()) -> str:
    from frontend.models import by_level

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
    linked = by_level(saved)
    groups = {CLASS_GROUPS.get(level["classification"], "other") for level in levels.values()}
    chips = "".join(
        f'<button type="button" class="chip" data-filter="{key}" aria-pressed="{"true" if key == "all" else "false"}">{label}</button>'
        for key, label in (
            ("all", "All"),
            ("real", "Real food"),
            ("replica", "Replica"),
            ("synthetic", "Synthetic"),
            ("3d", "With 3D"),
        )
        if key == "all" or key in groups or (key == "3d" and linked)
    )
    cards = "".join(
        level_card(level, model=linked.get(level["id"]), gallery=True).replace(
            "<article ", f'<article data-3d="{"yes" if level["id"] in linked else "no"}" ', 1
        )
        for level in list(levels.values())[::-1]
    )
    from frontend.models import bread_comparison

    comparison = bread_comparison(saved)
    development = bread_gallery(comparison[0], phone) if comparison else ""
    remaining = [entry for entry in saved if not comparison or entry not in comparison[0]]
    return f"""<p><a class="button" href="/ai/playground/runs">AI Playground · Compare photos</a></p><nav class="actions" aria-label="Evolution sections">
        <a class="button button--secondary" href="#development">AI Development</a>
        <a class="button button--secondary" href="#experiments">Research Experiments</a></nav>
    <section id="development"><h2>AI Development</h2>{development}
    <section class="panel">
      <h2>Runnable AI versions</h2>
      <p>Generate from your own photos, then inspect the original images, engine inputs and saved result.</p>
      <p><a class="button button--secondary" href="/ai/generate/colmap-sparse-v1">COLMAP sparse reconstruction v1</a></p>
    </section>
    {additional_results(remaining, levels, linked)}</section>
    <section id="experiments"><h2>Research Experiments</h2>{summary}
    <div class="view-bar">
      <div class="chips" role="group" aria-label="Filter results">{chips}</div>
      <div class="segmented" role="group" aria-label="Layout">
        <button type="button" data-layout="gallery" aria-pressed="true">{icon("grid")} Gallery</button>
        <button type="button" data-layout="timeline" aria-pressed="false">{icon("list")} Timeline</button>
      </div>
    </div>
    <p class="filter-status" role="status" data-filter-status></p>
    <section id="gallery" aria-label="Results gallery"><div class="result-grid result-grid--gallery">{cards}</div></section>
    <section id="timeline" aria-label="Timeline by stage">
      <ol class="timeline">{timeline}</ol>
    </section>
    <details class="more"><summary>About these values</summary><p>Saved values from
    <code>evaluation/levels.json</code>; viewing never recomputes. Synthetic fixtures are engineering
    checks, real-food results were reported locally and are not independently rerun, and replica
    controls use public non-food replicas. <a href="/ai/compare">Compare two levels</a>.</p></details>
    </section><script type="module" src="/workspace-static/gallery.js"></script>{_model_script(saved)}"""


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
