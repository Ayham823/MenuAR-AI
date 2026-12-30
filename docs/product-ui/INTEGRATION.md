# Product UI: what the product server still needs

For the server's owner. Checked on 2026-12-30 against the working copy of `backend/product_*.py`. The request table is in [contracts/README.md](../../frontend/product/src/contracts/README.md). What the server cannot do is listed once in the app, as `FEATURES` in [services/http](../../frontend/product/src/services/http/index.ts).

## 1. In use now

Geometry check (`model.verification`), defects of a review, capture photos for the reviewer, build measurements, `GET /engines`, cover upload, nutrition, storage, password change, `Idempotency-Key` for photos, small pictures (`?w=400` and `?w=800`), a stored poster for each model, and one request for several dishes.

The studio draws the poster when someone opens a model that has none, and paints a backdrop behind the food because JPEG has no transparency. A guest's phone never uploads one.

The app never decides that a model is good. It shows the server's check, refuses to offer approval unless the check passed, and asks a person nine questions. Every reason in [GEOMETRY-CHECK.md](../../evaluation/product/GEOMETRY-CHECK.md) has its own text, and warnings of a passed model are listed as things to look at. A code the app does not know is left out, so a new one needs a text in `src/i18n/en.ts` and a place in `features/studio/shared.tsx`.

**Deleting while a model is being downloaded.** The old server had already deleted the record when Windows refused to remove the open file, and answered 500. The server now answers 204 and removes the file later. The app also asks for the record after such an error, and never repeats the delete. `tests/product_ui/server` holds a download open to prove it.

## 2. Still missing

| What | Today | Needed |
|---|---|---|
| Capture positions | Not measured, so the app draws only a plan | Positions with `pose`, then `target` and `code` for guidance |
| Job steps | `prepare` until the engine reports a step, and no share of the work | Real steps, then set `detailedProgress` |
| Moving several dishes | `PATCH /dishes` changes `available` and `published`. A move to another category still takes one request for each dish | `categoryId` in the same request |
| Real size | No model has one | `scale: "metric"`, `status: "verified"`, a named reference and `knowledge: "measured"` together. Without all four the app shows "Preview size" |

Do not use Draco or KTX2: the viewer would fetch their decoders from another host, which the policy blocks.

## 3. Public address

QR codes use `VITE_PUBLIC_MENU_ORIGIN` at build time, or else the address of the open page. The app never invents one, and warns while the address is local. It must be set before anything is printed, because a printed code cannot be changed.

## 4. Headers

The server sends this policy. `tests/product_ui/e2e/headers.spec.ts` reads it from here:

```text
Content-Security-Policy: default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self' data: blob:; media-src 'self' blob:; worker-src 'self' blob:; frame-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'
Permissions-Policy: camera=(self), xr-spatial-tracking=(self), fullscreen=(self), microphone=(), geolocation=(), payment=(), usb=()
X-Frame-Options: SAMEORIGIN
```

The self-signed certificate of `--phone` should be enough for the camera after the warning is accepted, but Android's Scene Viewer downloads the model itself and may refuse it, and so may Quick Look. Neither has been tried.

## 5. Continuous integration

`npm test` in `frontend/product` runs everything. The server tests also need the repository's `.venv` and the packages in `requirements/product-http.txt` under `.local/product/deps`.
