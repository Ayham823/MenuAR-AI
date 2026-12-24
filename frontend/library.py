"""3D & AR: the viewer, the library of saved 3D packages, their comparison and phone sharing.

Only packages whose files match the hashes in their manifest reach these pages. Geometry, scale and
source are shown as recorded; nothing is measured here.
"""

from collections import Counter
from collections.abc import Sequence
from html import escape

from frontend import versions
from frontend.components import (
    ASSETS,
    Filter,
    badge,
    button,
    collection,
    entry,
    evidence,
    facts,
    level_address,
    link,
    more,
    panel,
    short_id,
    state,
    status,
    table,
)
from frontend.evolution import VIEWER, model_address, preview, saved_levels
from frontend.shell import icon

SOURCES = {
    "real_reconstruction": ("Real food", "warn"),
    "synthetic": ("Synthetic fixture", "neutral"),
    "mock": ("Mock", "bad"),
    "preview": ("Preview", "warn"),
}
KINDS = {"points": "Points", "surface": "Textured surface"}
NO_MODELS = state(
    "empty",
    "No saved 3D models attached",
    "Start the workspace with <code>--models &lt;folder&gt;</code> pointing at a folder made by "
    "<code>python -m scripts.phone_ar import-ply</code>. Packages are checked against their "
    "recorded hashes before they are shown.",
)
DISPLAY_ONLY = "Scale is display-only."


def kind(manifest: dict) -> str:
    return "surface" if manifest.get("representation") == "textured_mesh" else "points"


def model_badges(manifest: dict) -> str:
    label, tone = SOURCES.get(manifest.get("class"), ("Unknown", "neutral"))
    return f"{badge(label, tone)} {badge(KINDS[kind(manifest)], 'info')}"


def geometry(manifest: dict) -> tuple[str, str]:
    """Points for point packages; triangles, texture and photos for textured surfaces."""
    source = manifest.get("input", {})
    mesh = manifest.get("mesh")
    if kind(manifest) == "surface" and mesh:
        photos = f"{source.get('registered', '—')} of {source.get('photos', '—')} photos"
        if manifest.get("level") == "burger-profile-v1":
            photos = "1 mapped photo · manual shape · rear repeated · no camera poses"
        return (
            "Surface",
            f"{int(mesh.get('triangles', 0)):,} triangles · {mesh.get('texture_px', '—')} px "
            f"photo texture · {photos}",
        )
    return "Points", f"{source.get('points_kept', '—')} kept of {source.get('points', '—')}"


def _size(manifest: dict) -> int:
    value = (
        manifest.get("mesh", {}).get("triangles")
        if kind(manifest) == "surface"
        else manifest.get("input", {}).get("points_kept")
    )
    return int(value or 0)


def _origin(item, levels: dict) -> tuple[str, str]:
    """Plain name and linked name of the level or version that made a package."""
    level = levels.get(item.level or "")
    if level:
        name = f"{short_id(item.level)} · {level['title']}"
        return (
            name,
            f'<a href="{escape(level_address(item.level), quote=True)}">{escape(name)}</a> '
            f"{evidence(level['classification'])}",
        )
    if item.level in versions.KNOWN:
        name = versions.title(item.level)
        return name, f'<a href="/ai/evolution#version-{escape(item.level)}">{escape(name)}</a>'
    name = item.level or "Not recorded"
    return name, escape(name)


def _share(item, phone, lab, share) -> str:
    """How this model reaches a phone: a running share, the 15-minute share, or how to start one."""
    found = phone.model_qr(item.ident) if hasattr(phone, "model_qr") else None
    if found is not None:
        address, svg = found
        return (
            f'<div class="phone-inline"><div class="qr-code">{svg}</div><p class="hint">Scan with '
            "the phone camera on the same Wi-Fi to turn it in 3D or place it in AR. "
            f'<a href="{escape(address, quote=True)}">Phone page</a></p></div>'
        )
    if lab is not None and not lab.read_only:
        from frontend.playground import button as share_button

        return (
            f'<div class="phone-share">{share_button(item.ident, share)}<p class="hint">Anyone with '
            "the link on this trusted Wi-Fi can open this one model for 15 minutes. Starting "
            'another share closes the first.</p><p id="feedback" role="status"></p></div>'
            f'<script type="module" src="{ASSETS}/playground.js"></script>'
        )
    return f'<p class="actions">{button("/ai/qr", "Phone AR", "qr")}</p>'


def trial_address(ident: str) -> str:
    """The Playground run that made a ``trial-<run>-<version>`` model, on whichever page it is."""
    return f"/ai/playground/runs?run={ident.split('-')[1]}#{ident}"


def _downloads(item) -> str:
    return "".join(
        f'<a class="button button--secondary" href="/ai/models/{escape(item.ident, quote=True)}/download/{form}" download>'
        f"{icon('download')} {label}</a>"
        for form, label in (("glb", "GLB · Android"), ("usdz", "USDZ · iPhone"))
        if form in item.files
    )


def _notes(manifest: dict) -> str:
    return more(
        "Source and limitations",
        f"<p>{escape(manifest.get('note', ''))}</p>"
        f"<p><small>{escape(manifest.get('source', ''))}</small></p>",
    )


def _info(item, levels: dict, phone, lab, share, local_run: bool) -> str:
    manifest = item.manifest or {}
    label, text = geometry(manifest)
    placing = (
        '<p class="hint">Phone placement has not been recorded for this local run.</p>'
        if local_run
        else _share(item, phone, lab, share)
    )
    trial = (
        f'<p class="actions">{button(trial_address(item.ident), "Open trial in Playground", "flask")}</p>'
        if item.ident.startswith("trial-")
        else ""
    )
    return f"""<div class="model-info" data-model-info="{escape(item.ident, quote=True)}">
      <h3>{escape(item.title)}</h3><p>{model_badges(manifest)}</p>
      {
        facts(
            (
                ("Made by", _origin(item, levels)[1]),
                (label, escape(text)),
                ("Scale", escape(manifest.get("scale", {}).get("meaning", "Unknown"))),
            )
        )
    }<p class="actions">{_downloads(item)}</p>{placing}{trial}{_notes(manifest)}</div>"""


def _frame(item, ident: str) -> str:
    return f"""<div class="viewer-frame" tabindex="0" role="group"
          aria-label="3D viewer of {escape(item.title, quote=True)}. Drag or use arrow keys to rotate, plus and minus to zoom.">
          <canvas id="{ident}" class="model-canvas" data-model="{escape(item.ident, quote=True)}"
            data-interactive="true" width="960" height="600" aria-hidden="true"></canvas>
          <p class="viewer-status" role="status" data-viewer-status>Loading saved points…</p>
        </div>"""


def _pair(first, second, levels: dict) -> str:
    """Recorded facts of two packages side by side."""
    left, right = first.manifest or {}, second.manifest or {}

    def scale(manifest: dict) -> str:
        return escape(manifest.get("scale", {}).get("meaning", "Unknown"))

    def shape(manifest: dict) -> str:
        label, text = geometry(manifest)
        return f"{label}: {escape(text)}"

    rows = (
        ("Data", model_badges(left), model_badges(right)),
        ("Made by", _origin(first, levels)[1], _origin(second, levels)[1]),
        ("Geometry", shape(left), shape(right)),
        ("Scale", scale(left), scale(right)),
        ("Source", escape(left.get("source", "—")), escape(right.get("source", "—"))),
        ("Files", _downloads(first), _downloads(second)),
    )
    columns = ("Recorded", first.title, second.title)
    return table("Compared 3D results", columns, rows, phone="pair")


def ranked(saved: Sequence) -> list:
    """Real reconstructions first, otherwise in saved order."""
    return sorted(
        saved, key=lambda item: (item.manifest or {}).get("class") != "real_reconstruction"
    )


def viewer(
    saved: Sequence,
    selected: str | None = None,
    phone=None,
    *,
    second: str | None = None,
    lab=None,
    share=None,
    local_run: bool = False,
) -> str:
    """The interactive viewer of one saved package, or of two that turn together."""
    if not saved:
        return f'<section class="panel" id="library">{NO_MODELS}</section>'
    levels = saved_levels()
    found = {item.ident: item for item in saved}
    current = found.get(selected or "") or ranked(saved)[0]
    other = found.get(second or "")
    if other is current:
        other = None
    toolbar = f"""<div class="viewer-toolbar">
          <button type="button" class="button button--secondary" data-view="reset">{icon("refresh")} Reset</button>
          <button type="button" class="button button--secondary" data-view="spin" aria-pressed="false">{icon("play")} Turn</button>
          <button type="button" class="button button--secondary" data-view="in" aria-label="Zoom in">+</button>
          <button type="button" class="button button--secondary" data-view="out" aria-label="Zoom out">−</button>
          <span class="viewer-hint">{"Both models turn together" if other else "Drag to rotate · scroll or pinch to zoom"}</span>
        </div>"""
    if other:
        return f"""<section class="viewer-pair" id="viewer" aria-labelledby="viewer-title">
      <div class="section-head"><h2 id="viewer-title">Two saved 3D results</h2>
        {link(f"{model_address(current.ident)}#viewer", "Stop comparing")}</div>
      <div class="viewer-frames">{_frame(current, "model-view")}{_frame(other, "model-view-second")}</div>
      {toolbar}
      <p class="hint">Each model is framed to its own size, so size and position are not comparable.</p>
      {_pair(current, other, levels)}</section>{VIEWER}"""
    return f"""<section class="viewer-stage" id="viewer" aria-labelledby="viewer-title">
      <h2 id="viewer-title" class="visually-hidden">3D viewer</h2>
      <div class="viewer-main">{_frame(current, "model-view")}{toolbar}</div>
      <aside class="viewer-side" aria-label="Selected 3D result">{_info(current, levels, phone, lab, share, local_run)}</aside>
    </section>{VIEWER}"""


def _library(saved: Sequence, current: str) -> str:
    """Every saved package as a searchable card. Previews load as they come into view."""
    levels = saved_levels()
    cards, origins, sources, kinds = [], {}, Counter(), Counter()
    for position, item in enumerate(ranked(saved)):
        manifest = item.manifest or {}
        origin = _origin(item, levels)[0]
        key = item.level or "none"
        origins[key] = origin
        sources[manifest.get("class") or "unknown"] += 1
        kinds[kind(manifest)] += 1
        address = escape(f"{model_address(item.ident)}#viewer", quote=True)
        label, text = geometry(manifest)
        attributes = entry(
            item.ident,
            kind=kind(manifest),
            version=key,
            source=manifest.get("class") or "unknown",
            title=item.title,
            size=_size(manifest),
            position=position,
        )
        if item.ident == current:
            second = '<span class="hint">Open in the viewer</span>'
        else:
            pair = escape(f"{model_address(current)}&compare={item.ident}#viewer", quote=True)
            second = f'<a class="card-action" href="{pair}">{icon("compare")} Compare</a>'
        cards.append(
            f"""<article class="result-card"{attributes}>{preview(item)}
          <header>{model_badges(manifest)}</header>
          <h3><a href="{address}">{escape(item.title)}</a></h3>
          <p class="result-meta">{escape(origin)}</p>
          <p class="result-meta">{label}: {escape(text)}</p>
          <p class="card-actions"><a class="card-action" href="{address}">{icon("cube")} Open in 3D</a>{second}</p></article>"""
        )
    filters = (
        Filter(
            "kind",
            "Geometry",
            tuple((name, label) for name, label in KINDS.items() if kinds[name]),
            chips=True,
        ),
        Filter("version", "Made by", tuple(sorted(origins.items(), key=lambda pair: pair[1]))),
        Filter(
            "source",
            "Data",
            tuple((name, SOURCES.get(name, (name.title(), ""))[0]) for name in sources),
        ),
    )
    html = collection(
        "models",
        f'<div class="result-grid result-grid--gallery">{"".join(cards)}</div>',
        noun="saved 3D results",
        total=len(cards),
        filters=filters,
        orders=(
            ("position", "Real food first"),
            ("title", "Title"),
            ("version", "Made by"),
            ("-size", "Most geometry"),
        ),
        page_size=12,
    )
    return f'<section class="section" id="library"><h2>Saved 3D results</h2>{html}</section>'


CAPABILITIES = (
    ("Geometry", "prototype", "Sparse points and cameras per accepted revision"),
    ("Confidence", "prototype", "Colour by reprojection error or view count"),
    ("Mesh", "held", "TripoSR single-view comparator, inputs held"),
    ("Materials and texture", "unavailable", "Needs a verified surface"),
    ("Dimensions", "unavailable", "Physical scale is unknown (E04)"),
    ("AR on a phone", "preview", "Display-only preview through QR & Sharing"),
    ("True-scale AR", "unavailable", "Device validation not done (E08)"),
)


def page(saved: Sequence = (), query: dict | None = None, phone=None, lab=None, share=None) -> str:
    query = query or {}
    selected, second = query.get("model"), query.get("compare")
    content = viewer(saved, selected, phone, second=second, lab=lab, share=share)
    if saved:
        idents = {item.ident for item in saved}
        content += _library(saved, selected if selected in idents else ranked(saved)[0].ident)
    states = table(
        "What 3D and AR can show today",
        ("Capability", "State", "Detail"),
        ((escape(name), status(value), escape(detail)) for name, value, detail in CAPABILITIES),
    )
    return f"""{content}
    <details class="panel advanced"><summary>What 3D and AR can show today</summary>{states}
      <ul class="viewer-list">
        <li><a href="/ai/studio">Calibrated study inspector</a>: before and after revisions with cameras,
        opened from AI Studio or with <code>uv run --locked --no-sync python -m scripts.review_viewer study</code>.</li>
        <li><a href="/ai/qr">Phone AR</a>: QR codes open saved levels on a phone while the local share runs. {DISPLAY_ONLY}</li>
        <li><a href="/control/engines">Engines behind 3D and AR</a>: E02, E03, E07 and E08 with their recorded state.</li>
      </ul>
    </details>"""


STEPS = (
    (
        "Start the share",
        "<code>python -m scripts.launch_workspace --phone-ar --phone-ar-models &lt;folder&gt;</code>",
    ),
    (
        "Join the same Wi-Fi",
        "Phone and computer on one trusted network. On Windows with WSL, use mirrored networking "
        "or run the workspace with Windows Python.",
    ),
    (
        "Scan a QR code",
        "It opens the result on the phone; levels with a 3D package can be turned and placed in "
        f"AR. {DISPLAY_ONLY}",
    ),
)


def qr(phone, saved: Sequence = (), lab=None) -> str:
    """Phone sharing. QR codes exist only while the opt-in local share runs."""
    from frontend.models import by_level

    levels = saved_levels()
    linked = by_level(saved)
    if hasattr(phone, "entries"):
        linked = {
            item.level: item
            for item in phone.entries.values()
            if item.kind == "model" and item.level
        } or linked

    def form(ident: str) -> str:
        return badge("3D + AR", "good") if ident in linked else badge("Result page")

    order = sorted(levels.items(), key=lambda pair: pair[0] not in linked)
    if not hasattr(phone, "level_qr"):
        one = (
            panel(
                "Share one model now",
                "<p>Open a saved 3D result and choose <strong>Share in AR · QR</strong>. Only that "
                "model is shared, for 15 minutes, on this trusted Wi-Fi.</p>"
                f'<p class="actions">{button("/ai/3d-ar#library", "Choose a 3D result", "cube", primary=True)}</p>',
            )
            if lab is not None and not lab.read_only and saved
            else ""
        )
        guide = "".join(
            f'<li class="step step--good"><span class="step-number">{number}</span>'
            f"<div><strong>{name}</strong><p>{detail}</p></div></li>"
            for number, (name, detail) in enumerate(STEPS, 1)
        )
        ready = "".join(
            f'<li><span class="result-id">{escape(short_id(ident))}</span> '
            f"<span>{escape(level['title'])}</span> {form(ident)}</li>"
            for ident, level in order
        )
        off = state(
            "off",
            "Phone sharing is off",
            "QR codes appear here only while the opt-in local share runs. Links expire and "
            "nothing is uploaded or published.",
        )
        listed = (
            panel("Ready for the phone", f'<ul class="phone-ready">{ready}</ul>') if ready else ""
        )
        return (
            f'{one}<section class="panel">{off}<ol class="stepper" aria-label="Turn on phone sharing">'
            f"{guide}</ol></section>{listed}"
        )
    cards = []
    for ident, level in order:
        found = phone.level_qr(ident)
        if found is None:
            continue
        address, svg = found
        target, name = escape(address, quote=True), escape(short_id(ident), quote=True)
        attributes = entry(ident, form="ar" if ident in linked else "page", title=level["title"])
        cards.append(
            f'<article class="qr-card" data-qr-card{attributes}><div class="qr-code">{svg}</div>'
            f'<div><span class="result-id">{name}</span> {evidence(level["classification"])} '
            f"{form(ident)}<h3>{escape(level['title'])}</h3>"
            f'<p class="actions"><a class="button button--secondary" href="{target}">Open phone page</a>'
            f'<button type="button" class="button button--secondary" data-qr-download="{name}">Download QR</button>'
            f'<button type="button" class="button button--secondary" data-qr-share="{target}">Copy link</button></p>'
            "</div></article>"
        )
    if not cards:
        nothing = state("empty", "No shareable levels", "The phone share has no entries.")
        return f'<section class="panel">{nothing}</section>'
    board = escape(phone.url(), quote=True) if hasattr(phone, "url") else ""
    html = collection(
        "codes",
        f'<div class="qr-grid">{"".join(cards)}</div>',
        noun="shared levels",
        total=len(cards),
        filters=(
            Filter("form", "Opens as", (("ar", "3D + AR"), ("page", "Result page")), chips=True),
        ),
        page_size=12,
    )
    return (
        '<p class="notice">The phone share is running on your local network. Links expire. '
        f'{DISPLAY_ONLY} <a href="{board}">All results on one phone board</a>.</p>{html}'
        f'<script type="module" src="{ASSETS}/qr.js"></script>'
    )
