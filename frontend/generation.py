"""Render the opt-in version page, original inputs and private run history."""

from html import escape

from backend.level_generation import LEVEL
from frontend import research, views
from frontend.catalog import Platform

STATUS = {
    "processing": "Processing",
    "succeeded": "3D result ready",
    "failed": "Failed",
    "interrupted": "Interrupted",
}
FAILURES = {
    "no_registered_model": "The engine could not register a model. Try more overlapping views.",
    "insufficient_geometry": "Too few registered views or points to package a result.",
    "engine_timeout": "The CPU run reached its five-minute limit.",
    "processing_failed": "Generation or model packaging failed. See the local engine log.",
}


def page(context: str, store, receipt=None) -> str:
    root = f"/ai/generate/{LEVEL}"
    description = (
        "<h1>COLMAP sparse reconstruction v1</h1>"
        "<p>Use 4–24 overlapping JPEGs of one stationary dish, all taken with the same camera. "
        "This version estimates a sparse point cloud on CPU. Display scale and orientation are unverified.</p>"
    )
    if store is None:
        body = (
            '<section class="panel"><h2>Generation is off</h2>'
            "<p>Start the local workspace with <code>--enable-generation</code> "
            "and the optional locked engines group to start new runs.</p></section>"
        )
    elif receipt is None:
        history = "".join(
            f'<li><a href="{root}/{run["id"]}">{run["id"][:8]}</a> · {STATUS[run["status"]]}</li>'
            for run in store.recent()
        )
        body = f"""
        <section class="panel" id="generation" data-level="{LEVEL}">
          <h2>Generate from photos</h2>
          <label for="generation-photos">Choose JPEG photos you can use on this computer</label>
          <input id="generation-photos" type="file" accept="image/jpeg" multiple>
          <p>Up to 8 MiB per photo and 40 MiB total.</p>
          <button class="button" type="button" id="start-generation">Generate</button>
          <p role="status" id="generation-status"></p>
        </section>
        <section class="panel"><h2>Generation history</h2>
          {"<ul>" + history + "</ul>" if history else "<p>No runs recorded yet.</p>"}</section>"""
    else:
        status = STATUS[receipt["status"]]
        reason = FAILURES.get(receipt.get("reason"), "")
        photos = "".join(
            '<div class="panel">'
            + "".join(
                f'<figure><img loading="lazy" width="280" '
                f'src="{root}/{receipt["id"]}/photo/{kind}/{index}" alt="{label} {index + 1}">'
                f"<figcaption>{label} {index + 1}</figcaption></figure>"
                for kind, label in (("original", "Original"), ("input", "Processed input"))
            )
            + "</div>"
            for index, _ in enumerate(receipt["photos"])
        )
        data = f' data-run="{receipt["id"]}"' if receipt["status"] == "processing" else ""
        metrics = receipt.get("metrics", {})
        numbers = ""
        if metrics:
            numbers = (
                f"<p>{metrics['registered']} registered views · {metrics['points']} points · "
                f"{metrics['mean_reprojection_px']:.3f} px mean reprojection error.</p>"
            )
        elapsed = receipt.get("elapsed_seconds")
        if elapsed is not None:
            numbers += f"<p>Processing and packaging · {elapsed:.1f} s</p>"
        verified = store.model(receipt["model"]) if "model" in receipt else None
        result = research.viewer([verified], local_run=True) if verified else ""
        engine = receipt.get("engine", {}).get("pycolmap")
        details = ""
        if engine:
            details = (
                f"<details><summary>Engine and settings</summary>"
                f"<p>PyCOLMAP {escape(engine)} · exhaustive SIFT · single camera · CPU</p>"
                f"<p>Engine source SHA-256 <code>{escape(receipt['engine_source_sha256'])}</code></p>"
                f"</details>"
            )
        body = (
            f'<a href="{root}">New run or history</a><section class="panel" id="generation" '
            f'data-level="{LEVEL}"{data}><h2>Run {receipt["id"][:8]}</h2>'
            f'<p role="status" id="generation-status">{status}</p>'
            f"<p>{escape(reason)}</p>{numbers}{details}"
            '<p><a href="#run-images">See original and processed images</a></p></section>'
            + result
            + '<section id="run-images"><h2>Original and processed images</h2><div class="result-grid">'
            f"{photos}</div></section>"
        )
    return views._layout(
        "Versioned generation",
        description
        + body
        + '<script type="module" src="/workspace-static/generation.js"></script>',
        Platform.RESEARCH,
        active="evolution",
        context=context,
    )
