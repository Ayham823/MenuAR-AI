# Local versioned reconstruction

The launcher enables this workspace only with `--enable-generation` and the optional locked
engines dependencies. Version `colmap-sparse-v1` preserves original JPEG bytes and
Exif-oriented derived JPEG inputs with SHA-256, runs the configured CPU preset in a bounded child
process, and writes an atomic receipt under the workspace state's `generation` directory.
Includes at most one CPU job per launcher, source and derived image hashes, metrics or a failure
reason, a private log and a verified downloadable sparse package on success. Keep each launcher on
a separate state directory. This is a prospective level with a single-camera recipe and display-only
scale. The archived L14 multi-camera benchmark retains its original inputs and options.

Each run also records engine CPU time and peak memory, and a recognised failure cause, in `run.json`.
The engine gets no standard input: on Windows it stalled at startup when the launcher was reading its own.

`submit(photos, parent)` adds photos to a finished run. The earlier originals are read again and
checked against their SHA-256, everything is reconstructed as a new run with `lineage` in its
`run.json`, and the earlier run stays as it is. A session holds at most 48 photos and 160 MiB and
may run for 15 minutes; a first run keeps its limits of 24 photos, 40 MiB and 5 minutes. Camera
positions and the table plane are saved for the [capture plan](capture_plan.py.md).

Only the existing same-origin Research workspace can access a run. The owner running the workspace
selects images cleared for local use. Its photos and generated packages are local and excluded from
the existing saved-result LAN share. Use the existing delivery process for authorized sharing.
