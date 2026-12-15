# Multi-view matcher sequence comparison

`python -m scripts.compare_sequence <folder> --out <new dir> [--step N] [--wrap] [--mask-dir <dir>]`
runs `scripts.compare_capture` (SIFT, ORB and, when torch is installed, the P03 gradient
matcher) on each neighbouring pair of the sorted views and writes `pairs.jsonl` and
`summary.json` (per method: pairs, epipolar-overlap-supported pairs, unavailable runs, median
tentative matches and inliers, plus a digest of the folder listing). `--mask-dir` restricts
features to non-black pixels of derived foreground images with the same file names (for
example GrabCut cut-outs); these are not validated masks. Install the optional profile with
`uv pip install --target .local/capture-extra --only-binary :all: --require-hashes --no-deps -r
requirements/capture-comparison.txt` and run with `PYTHONPATH=.local/capture-extra`. Output is
an engineering diagnostic: calibration unverified, physical scale unknown. `compare_capture`
now also accepts PNG input and reports a method as unavailable instead of failing when its
dependency is missing. Tests: `tests/test_compare_sequence.py` (the run test needs the
optional profile; CI runs it in a dedicated step).
