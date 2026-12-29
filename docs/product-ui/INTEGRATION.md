# Product UI: what the product server still needs

For Codex. Checked on 2026-12-30 against `backend/product_server.py`, `product_capture.py` and `product_rebuild.py` of `69925b4`. The request table is in [contracts/README.md](../../frontend/product/src/contracts/README.md). What the server cannot do is listed once in the app, as `FEATURES` in [services/http](../../frontend/product/src/services/http/index.ts): when one of these is added, change the flag there.

## 1. Switch on native capture

The app now takes camera photos itself and sends them to `POST /capture-sessions/{id}/frames`. It stays off while `/capture-upload.js` is on the page, so no photo is sent twice.

**To switch it on, stop adding that script to `index.html`** in `product_server.py`. Nothing else is needed: the app checks for the tag. Then `backend/capture-upload.js` and its route can go. Tests cover both states.

## 2. Problems that stop a person

| Problem | Today | Needed |
|---|---|---|
| A cancelled build is a dead end | `retry` needs `failed`, and `POST /jobs` needs a session without a job, so the photos can't be used again | Allow a retry of `cancelled` |
| A cancelled build keeps running | The engine is not stopped and holds the lock, so later builds wait up to 20 minutes | Stop the process |
| A build is lost when the server restarts | The job stays `queued` or `running` for ever | Mark such jobs `failed` at start |
| Photos can't be deleted | No endpoint for frames, sessions or a dish with captures. The app says so before it asks for consent | Delete for a session with its frames, and for a dish with everything it owns |
| Phones can't connect | Only `127.0.0.1` and `localhost` are answered, over http | A public https address with its host in the list, and `Secure` cookies |

**Engine crash found on 2026-12-30.** One real run of `outline-hull-v1` through the app, with 12 rendered pictures of a sample burger on a patterned table, failed after 97 seconds. All 12 photos were linked (893 points) and the first food mask looked right, but no linked point fell on the smooth food. `table_up` in `ai/outline_hull.py` then stops with an `AxisError` on the empty list, and `outline_trial.py` only catches the "too few points around the food" message. The person sees "The 3D engine stopped". Needed: a clean failure with its own code. Smooth real food may meet the same crash.

## 3. Information that is missing or misleading

| Field | Today | Needed |
|---|---|---|
| `distance`, `height`, `sharpness` | Always `warn`, though nothing is measured. The app hides them | Leave out, or add `unknown`, until something measures them |
| `viewpoints[].azimuthDeg` | Even steps by photo count, not where the camera was. The app shows a count instead | Real positions with `pose`, or none |
| Session status | A full capture ends as `incomplete`, with the code `not_enough_views`. The app shows "Ready to build" when the engine's minimum is met | A status for "enough to build", without judging coverage |
| Job `stage` and `progress` | `align` and 0.1 for the whole run. The app shows elapsed time only | Real steps, then set `detailedProgress` |
| Job `error.code` | A timeout and an engine crash are both `engine_unavailable`; `photos_not_linked` says `retryable: true` though the same photos usually fail again | `timeout` as its own code |
| Guidance | No direction, blur check or automatic photo | E06 with a pose. The app then needs a `target` and `code`, and never works them out itself |
| `coverImageUrl` | Anything but `null` is refused, so the cover picker is hidden | Accept one of the restaurant's own `/images/{id}` |
| Engines | The app repeats their ids and photo counts | `GET /engines` with id, minimum and count |

## 4. Headers

The app works under the server's current policy. This stricter one is tested too (`tests/product_ui/e2e/headers.spec.ts` reads it from here):

```text
Content-Security-Policy: default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self' data: blob:; media-src 'self' blob:; worker-src 'self' blob:; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'
Permissions-Policy: camera=(self), xr-spatial-tracking=(self), fullscreen=(self), microphone=(), geolocation=(), payment=(), usb=()
X-Frame-Options: SAMEORIGIN
```

`Cache-Control: no-store` also covers the app's own files and the 3D models, so a guest downloads them again on every visit. Files under `/assets/` have unique names and can be cached for a year; models and photos can use `private` with a short time.

## 5. Size and files

Send `scale: "metric"`, `status: "verified"`, a named reference and `knowledge: "measured"` together, or the app shows "Preview size". Do not use Draco or KTX2: the viewer would fetch their decoders from another host, which the policy blocks.

## 6. Continuous integration

`npm test` in `frontend/product` runs everything. The server tests also need the repository's `.venv` and the packages in `requirements/product-http.txt` under `.local/product/deps`.
