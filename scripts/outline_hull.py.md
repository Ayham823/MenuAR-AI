# Outline model command

Runs [`ai.outline_hull`](../ai/outline_hull.py.md) and writes `summary.json` (inputs with SHA-256,
options, scores, time), GLB, USDZ and a manifest into a new folder. Every fourth photo is held out
for scoring by default. Masks are named `<photo name>.png`, white on food. Exit code 2 means the
outlines gave no model.
