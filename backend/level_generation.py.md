# Local versioned reconstruction

The launcher enables this workspace only with `--enable-generation` and the optional locked
engines dependencies. Version `colmap-sparse-v1` preserves original JPEG bytes and
Exif-oriented derived JPEG inputs with SHA-256, runs the configured CPU preset in a bounded child
process, and writes an atomic receipt under the workspace state's `generation` directory.
Includes at most one CPU job per launcher, source and derived image hashes, metrics or a failure
reason, a private log and a verified downloadable sparse package on success. Keep each launcher on
a separate state directory. This is a prospective level with a single-camera recipe and display-only
scale. The archived L14 multi-camera benchmark retains its original inputs and options.

Only the existing same-origin Research workspace can access a run. The owner running the workspace
selects images cleared for local use. Its photos and generated packages are local and excluded from
the existing saved-result LAN share. Use the existing delivery process for authorized sharing.

`Generation.originals` returns a finished run's original JPEGs after checking each digest, so a
new run can reuse them: adding photos to the same session (`lineage.kind = "added"`) or running
the same photos with another version (`"same_photos"`). The earlier run is never changed. The
engine summary now records each registered photo's camera centre and viewing direction.

Version `colmap-sparse-v2-foodmask` (`RECIPES`) keeps the v1 inputs and engine settings but pins
the engine to one thread, writes `mask/food/<name>.png` and `mask/plate/<name>.png` for every input
(`ai.food_mask`, method `plate-contrast-v1`), reconstructs from the full photos and then drops points whose detections fall
mostly outside the food (`mask_variant food_post`). The receipt adds `mask` (method, parameters,
per-image digests, filter label counts) and flat `food_metrics` for comparison pages. Pre-matching
variants (`food_pre`, `plate_pre`) pass the masks to COLMAP with `sfm --mask-dir`. One process-wide
CPU lock serves every version.

`Generation.mask_view(run, n)` renders one prepared photo with its saved masks
(`ai.food_mask.overlay`) after checking the input and mask digests, for the result pages.

A run that adds photos to an earlier run (`lineage.kind == "added"`) may hold up to 48 photos and
160 MiB in total (`MAX_SESSION_IMAGES`, `MAX_SESSION_BYTES`), because only the new photos are
uploaded; a first upload still takes 4–24. The child process timeout is 900 s. The engine summary
also saves each model's table plane (`ground`), which `backend.capture_plan` uses as "up".
