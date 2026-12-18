# Adaptive capture plan

After a run, `plan(receipt)` turns the saved camera poses into the next round of photos. It
places the dish at the point nearest every viewing ray and takes "up" from the table plane that
the engine now saves per model (`ground`: deterministic RANSAC on the sparse points, used when it
holds at least 15 % of the points and every camera is on one side of it). Without it, "up" is the
axis of the cone the cameras lie on. Every linked photo gets an azimuth (photo 1 = 0°, positive in
the direction the photos were taken) and an elevation above the table.

Shots, at most eight per round, in this order: `retake` (unlinked or weak photos), `fill` (points
inside an open side wider than 30°, every 20°), `extend` (past both ends of a one-sided arc) and
`height` (a ring at 25° or 65° when all photos are within 10° of one height). Each shot names the
photos it lies between or beside, and carries a model-frame position for 3D overlays. The plan
is `complete` when every photo links, no side is open, there are two heights and at least 18
distinct viewpoints. `svg` draws the top view used on the result page.

`progress(parent, child)` reads a run made by adding photos (`lineage.kind == "added"`). It maps
the parent plan into the child model with a circular fit on the photos both runs linked, and
marks each shot filled when an added linked photo lies within 10° (and, for height shots, 10° of
elevation). The page shows the before/after numbers and the filled and open shots.

Limits: geometry in each model's own frame, not measured surface coverage. It cannot see food
that every photo hides; a "complete" plan is a capture heuristic, not a quality claim.
