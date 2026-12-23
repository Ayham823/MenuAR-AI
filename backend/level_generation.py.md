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

Only the existing same-origin Research workspace can access a run. The owner running the workspace
selects images cleared for local use. Its photos and generated packages are local and excluded from
the existing saved-result LAN share. Use the existing delivery process for authorized sharing.
