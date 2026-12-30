# Product UI: what the product server still needs

For Codex. Checked on 2026-12-30 against `af6008c`. The request table is in [contracts/README.md](../../frontend/product/src/contracts/README.md). What the server cannot do is listed once in the app, as `FEATURES` in [services/http](../../frontend/product/src/services/http/index.ts): when one of these is added, change the flag there.

## 1. Closed

Native capture is the only way photos are sent, now that `capture-upload.js` is gone. The app also uses the new ways to delete a capture or a dish, to build again after a cancel, and the new `error.reason`. It has its own text for `no_food_points`, `server_restarted` and `timeout`; any other reason falls back to `error.code`.

## 2. An empty model counts as a success

One real run of `colmap-surface-v2` through the app, with 12 rendered pictures of a smooth sample burger on a patterned table, ended as `succeeded` after 21 minutes (the computer was in standby for some of them). The model holds 21,816 triangles of table pattern and **no food**. The interface can only ask the person to look. Needed: a check that the result contains the food, with its own `reason`, before a model reaches review.

The same photos stopped `outline-hull-v1` with an `AxisError`. The server now reports `no_food_points` for this. That fix was read, not run again with the real engine.

Deleting is refused with 409 while **any** restaurant's build runs, since `LOCK` is shared. That can be 20 minutes. Checking only the owner's own jobs would be enough.

## 3. Information that is missing or misleading

| Field | Today | Needed |
|---|---|---|
| `distance`, `height`, `sharpness` | Always `warn`, though nothing is measured. The app hides them | Leave out, or add `unknown`, until something measures them |
| `viewpoints[].azimuthDeg` | Even steps by photo count, not where the camera was, and wrong for an engine with two rounds. The app draws its own plan of even steps and says that it is a plan | Real positions with `pose`, or none |
| Session status | A full capture ends as `incomplete`, with the code `not_enough_views`. The app shows "Ready to build" when the engine's minimum is met | A status for "enough to build", without judging coverage |
| Job `stage` and `progress` | `align` and 0.1 for the whole run. The app shows elapsed time only | Real steps, then set `detailedProgress` |
| Guidance | No direction, blur check or automatic photo | E06 with a pose. The app then needs a `target` and `code`, and never works them out itself |
| `coverImageUrl` | Anything but `null` is refused, so the cover picker is hidden | Accept one of the restaurant's own `/images/{id}` |
| Build details | The diagnostics page can show only times, photo counts, triangles, file sizes and the reason | From the engine's receipt: photos connected, reprojection error, and engine seconds without the waiting time |
| Engines | The app repeats their ids and photo counts | `GET /engines` with id, minimum and count |

## 4. Headers

The app works under the server's current policy. This stricter one is tested too (`tests/product_ui/e2e/headers.spec.ts` reads it from here):

```text
Content-Security-Policy: default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self' data: blob:; media-src 'self' blob:; worker-src 'self' blob:; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'
Permissions-Policy: camera=(self), xr-spatial-tracking=(self), fullscreen=(self), microphone=(), geolocation=(), payment=(), usb=()
X-Frame-Options: SAMEORIGIN
```

`Cache-Control: no-store` also covers the app's own files and the 3D models, so a guest downloads them again on every visit. Files under `/assets/` have unique names and can be cached for a year; models and photos can use `private` with a short time.

`/demo/models/*.glb` and `*.usdz` are sent as `application/octet-stream`. iPhone AR needs `model/vnd.usdz+zip`, and the GLB should be `model/gltf-binary`. The phone check works around it for its sample dishes only.

The self-signed certificate of `--phone` should be enough for the camera after the warning is accepted, but Android's Scene Viewer downloads the model itself and may refuse it, and so may Quick Look. Neither has been tried.

## 5. Size and files

Send `scale: "metric"`, `status: "verified"`, a named reference and `knowledge: "measured"` together, or the app shows "Preview size". Do not use Draco or KTX2: the viewer would fetch their decoders from another host, which the policy blocks.

## 6. Continuous integration

`npm test` in `frontend/product` runs everything. The server tests also need the repository's `.venv` and the packages in `requirements/product-http.txt` under `.local/product/deps`.
