# Multi-view matcher sequence comparison

`python -m scripts.compare_sequence <folder> --out <new dir> [--step N] [--wrap | --all-pairs] [--select A:B] [--mask-dir <dir> [--mask-prefix P]] [--methods ...]`
runs `scripts.compare_capture` on each neighbouring pair of the naturally sorted views (or,
with `--all-pairs`, every unordered pair, for handheld views without ring order) and
writes `pairs.jsonl` and `summary.json`. Per method the summary holds: pairs,
epipolar-overlap-supported pairs, unavailable runs, median tentative matches and inliers,
the number of linked view groups and the size of the largest group (views joined by
supported pairs), plus a digest of the folder listing.

- **Methods:** default `sift`, `orb`, `p03_gradient` (needs torch). Opt-in `rootsift_dense`
  (SIFT, 4000 features, contrast threshold 0.02, RootSIFT descriptors) and `affine_sift`
  (ASIFT: SIFT 500 per simulated view, tilts up to 2, about 2 s per 720×480 pair). All use
  the same mutual ratio test and the same acceptance gates in `compare_capture.verify`.
- **Masks:** `--mask-dir` restricts features to non-black pixels of derived foreground
  images named `<prefix><stem>`, for example GrabCut cut-outs. These are not validated masks.
- **Install:** `uv pip install --target .local/capture-extra --only-binary :all: --require-hashes --no-deps -r requirements/capture-comparison.txt`,
  then run with `PYTHONPATH=.local/capture-extra`.

Output is an engineering diagnostic: calibration unverified, physical scale unknown. Linked
views mean overlap support, not reconstruction success. Tests: `tests/test_compare_sequence.py`
(the run test needs the optional profile; CI runs it in a dedicated step).
