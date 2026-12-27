# Closed model from outlines (`outline-hull-v1`)

Input: linked photos (a saved sparse model with one `SIMPLE_RADIAL` camera), and one food mask for
each photo. A point is food if it falls inside the food outline of the photos that look at it; three
photos may disagree. The table plane comes from the points around the food and closes the model
underneath. Colour comes from up to 40 photos spread over the directions.

| Part | Meaning |
| --- | --- |
| `build` | Mesh, texture and summary. Photos in `held_out` shape and colour nothing, but their masks help to label the linked points |
| `score` | Outline overlap and colour difference on the held-out photos |
| `inside_by` | Distance from the linked food points to the surface, as a share of the width |

Limits: it is the outer hull. Hollows are filled in, and the underside is invented. Without photos
from above, the top ends in a point that the food does not have. The held-out
photos did take part in linking the cameras, so they do not test the cameras. There is no real size
without a reference. Command: [`scripts.outline_hull`](../scripts/outline_hull.py.md). Tests:
`tests/test_outline_hull.py`.
