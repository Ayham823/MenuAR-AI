# Product UI: what the shared code must provide

For Codex and anyone who connects `frontend/product` to the backend, E06 and reconstruction. Everything here is a **proposal**; nothing outside `frontend/product`, `tests/product_ui` and `docs/product-ui` was changed. The endpoint table and message format are in [contracts/README.md](../../frontend/product/src/contracts/README.md).

## Switching the app to a real server

Build with `VITE_SERVICES=http` and `VITE_API_BASE_URL=/product/v1` (or another base). [createServices](../../frontend/product/src/services/index.tsx) is the only place that picks the adapter. With `http`, the simulator, the demo notices and the demo controls disappear. `VITE_PUBLIC_MENU_ORIGIN` is the public https address printed in QR codes.

## Needed changes, most important first

1. **Page headers.** `backend/security.py` sends `camera=()`, `X-Frame-Options: DENY` and `default-src 'none'`. Those block the capture camera, the studio's menu preview and the app itself. The product pages need these (checked by `tests/product_ui/e2e/headers.spec.ts`, which reads them from this file):

   ```text
Content-Security-Policy: default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' data: blob:; media-src 'self' blob:; worker-src 'self' blob:; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'
Permissions-Policy: camera=(self), xr-spatial-tracking=(self), fullscreen=(self), microphone=(), geolocation=(), payment=(), usb=()
X-Frame-Options: SAMEORIGIN
   ```

2. **Static hosting.** Serve `frontend/product/dist` with a fallback to `index.html` for unknown paths. Send `.usdz` as `model/vnd.usdz+zip` and `.glb` as `model/gltf-binary`. If it is not hosted at `/`, build with `vite build --base=/product/`.
3. **Restaurant, menu, dish and publishing storage.** The backend has no such records yet. The rules the mock enforces must move to the server: a dish needs a price and a confirmed allergen list before it is published, and `GET /public/menus/{slug}` returns only published dishes and approved models.
4. **Real sign-in and authorization.** The interface sends credentials to the server and trusts its answer. It never decides access. The mock accepts any password and must not be deployed.
5. **Capture guidance (E06).** One socket per session that sends `GuidanceEvent`. Mapping from `ai/contracts/decision.py`:

   | `DecisionOutput` | `GuidanceEvent` |
   |---|---|
   | `selected.action` | `action` (same six values) |
   | `selected.view_id` and that candidate's `pose` | `target` |
   | `capture.disposition`, `capture.reason` | `photo.disposition`, `photo.code` |
   | not in the contract | `code`, `pose`, the four levels, `countdown`, `viewpoints` |

   The last row needs a small live-guidance adapter beside E06. The interface maps `code` to wording and never works out a direction, a score or a next view itself. If no pose is known, send `pose.value: null` with `knowledge: "unknown"`.
6. **Photos.** The app only previews the camera: it does not read, store or send a frame. Uploading needs the owner's capture authorization, then an endpoint and a frame format from the camera engine. The `shutter` command is where it connects.
7. **Processing and models.** Jobs report the stages `prepare, align, shape, texture, package`, progress from 0 to 1, and an error code with `retryable`. `backend/engine_catalog.py` can supply `ModelVersion.engine`.
8. **Size.** Send `scale: "metric"`, `status: "verified"`, the named reference and `knowledge: "measured"` together, or the app shows "Preview size". GLB and USDZ must then hold the same measured size, since AR locks resizing.
9. **Model files.** No Draco or KTX2 compression: the viewer fetches those decoders from `gstatic.com`, which the policy above blocks. Aim for under 6 MB for GLB and under 15 MB for USDZ.

## Continuous integration

To run these checks on GitHub, a job needs Node 22.12 or newer, then `npm ci`, `npx playwright install --with-deps chromium` and `npm test`, all in `frontend/product`. `.github/` is outside this work package, so the job is not added.
