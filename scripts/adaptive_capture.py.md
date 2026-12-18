# Adaptive capture replay

`plan <run.json>` prints the plan of a saved run. `replay` runs the adaptive loop with the real
local generation: start photos, plan, add the recorded frame nearest each shot (same session,
lineage `added`), generate again, for up to `--rounds` rounds. The frame positions come from one
reference reconstruction of the whole recording, aligned to each run through the photos both
contain. A shot is taken only if a recorded frame lies within 10° of azimuth and 12° of height;
otherwise it is reported `not_in_recording`. `--baseline random` adds as many random unused frames
per round instead. The report (`replay.json`) keeps the frame hashes, the reference summary hash,
every round's numbers, the shots and how each was taken. Results:
[ADAPTIVE-CAPTURE](../evaluation/real_food/ADAPTIVE-CAPTURE.md).
