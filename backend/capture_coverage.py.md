# Coverage guidance for the next photo

Reads a run's saved engine summary: which photos were registered, each camera centre and
viewing direction, and points seen per photo. Reports unlinked and weakly linked photos and
the widest open angle around the dish (centre = point nearest all viewing rays; orbit plane
from the camera spread). It is a heuristic in the model's own frame, not a measured coverage.

`distinct` counts linked photos whose direction from that centre differs by at least 0.5°;
`repeated` names the rest, and the advice says to move the camera between photos. This applies
the L15 matching-sweep finding: Nutrition5k frames 24–52 have no camera motion, so the 14
bread frames link 14/14 but give only 7 viewpoints.
