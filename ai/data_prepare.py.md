# Prepare verified images and split assignments

`python -m ai.data_prepare INPUT_JSON NEW_DIRECTORY [--data-root DIR] [--size 256] [--split-seed 47]` validates a version 0.1 asset catalog and exports a revalidated derived manifest and RGBA PNGs. A new directory is assembled in temporary storage and only renamed after validation. Source assets are not modified.

Optional split assignment ranks complete object identities deterministically within each category. Each category needs at least three independent objects. Roughly ten percent (minimum one) go into validation and another ten percent into the locked set. Existing development/real-world holdouts are preserved. An already assigned research pool cannot be mixed with unassigned records. Source hashes are audited for integrity across splits, including locked records, while preprocessing skips the locked records entirely. A separate custodian is still required to enforce access isolation.

EXIF orientation is applied before an optional supplied mask. Otherwise alpha is used, or all pixels are treated as foreground for opaque images. The foreground is cropped, resized with preserved aspect ratio, and centered on a transparent square canvas. The output keeps image provenance and drops geometry/camera paths that no longer apply after the crop. The original assignment file retains source-relative paths and must be audited against the original root.

Dependencies: Pillow and the manifest validator. Checks: `test_phase11_research.py`, demonstration commands in the phase status document. No learned segmentation or visual near-duplicate detection. Catalog metadata does not itself grant rights.
