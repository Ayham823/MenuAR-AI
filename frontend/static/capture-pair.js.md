# Capture session intake

AI Studio checks JPEG headers before allocating full decoded images. The browser honors orientation, caps the derived grids and sends only reduced grayscale samples to the authenticated loopback app. It keeps originals out of the requests.

The operator starts with two photos, then adds one photo at a time. Each new photo is screened against the latest kept photo (shown with pixel metrics and bridge guidance) and then against every other kept photo. The session panel shows:

- a small thumbnail of each photo, drawn from the copy already decoded in the tab (nothing extra is uploaded);
- a matrix of supported correspondences between kept photos;
- linked groups (union of supported checks) and which photos are not linked;
- a requested next view: retake toward the previous photo when the newest photo links to nothing, a bridge view when groups are split, otherwise a further small orbit step;
- a remove action per photo. Removed photos stay listed, and their checks stop counting.

At most 8 kept photos and 16 photos in total. **Save session** downloads `menuar.capture-session.v1` JSON with view numbers, decoded-pixel fingerprints, the sequential check reports, all pair links and groups. It contains no photo bytes or feature coordinates. **Open session** accepts that profile, or the older `menuar.capture-pair-review.v1` summary, only after its SHA-256 matches the separately supplied digest. Opening runs no new matching.

Angular instructions are capture heuristics. Linking is overlap evidence only: the screen produces no surface, camera solution or scale, and a session at its cap remains incomplete. Use the released P03 study path for calibrated reconstruction, updated sparse clouds and next-view scores from an actual reconstruction.
