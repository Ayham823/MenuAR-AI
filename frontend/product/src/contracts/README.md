# Product API

Types are in [types.ts](types.ts), operations in [services.ts](services.ts). Names and values follow the Python contracts where one exists. [services/mock](../services/mock/index.ts) and [services/http](../services/http/index.ts) implement the same interface, so a page never knows which one it uses.

JSON over HTTPS, camelCase fields, 32-character hex ids, prices in whole cents, times in ISO 8601 UTC. Errors use the existing envelope `{"error": {"code", "request_id"}}`, plus an optional `field` and `reason`. The app reads the HTTP status: 400 and 422 invalid, 401 and 403 unauthorized, 404 not found, 409 conflict, 413 too large, 429 too many attempts, anything else unavailable. Cookies carry the session, so state-changing requests need CSRF protection on the server.

| Service | Requests |
|---|---|
| AccountService | `GET /account` (200 with `null` when signed out) · `POST /account/sign-in`, `/sign-up`, `/sign-out`, `/password` (409 when the current one is wrong), `/sign-out-everywhere` |
| RestaurantService | `GET`, `PUT /restaurant` · `POST /restaurant/cover` (multipart `image`) · `GET /storage` |
| MenuService | `GET`, `POST /categories` · `PATCH`, `DELETE /categories/{id}` (409 while in use) · `PUT /categories/order` |
| DishService | `GET`, `POST /dishes` · `PATCH /dishes` with `ids` and any of `available`, `published`, `categoryId` (all change, or none) · `GET`, `PATCH`, `DELETE /dishes/{id}` · `POST /dishes/{id}/images` (multipart `image`, `alt`) · `DELETE /dishes/{id}/images/{imageId}` · `PUT /dishes/{id}/cover` |
| CaptureSessionService | `GET`, `POST /capture-sessions` · `GET`, `PATCH`, `DELETE /capture-sessions/{id}` · `POST /capture-sessions/{id}/frames` (multipart `image`, returns the session with its new counts; `decisionId` and `pose` say that it carries out a research decision; the same `Idempotency-Key` never stores a photo twice) · `POST /capture-sessions/{id}/decision-events` (what became of a decision) · `GET /capture-sessions/{id}/frames` (owner only) · `POST /capture-sessions/{id}/frames/{position}/withdraw` (409 when a build used the photo) · `POST /capture-sessions/{id}/continue` (more photos after the end) · `POST /capture-sessions/{id}/experiment` (consent and setup) · `POST /capture-sessions/{id}/records` (at most 200, only with that consent) |
| CaptureGuidanceService | WebSocket `/capture-sessions/{id}/guidance`, or `GET` of the same address with `after=` the last `mark` (200 with `mark` and `event`, 204 when nothing changed) |
| ReconstructionService | `GET`, `POST /jobs` · `GET /jobs/{id}` · `POST /jobs/{id}/retry`, `/cancel` · `GET /engines` |
| ModelService | `GET /models?dishId=` · `GET /models/{id}` · `POST /models/{id}/review` with `approve`, `note` and `defects` (409 unless the check passed) · `POST /models/{id}/poster` (multipart `image`) · `PUT /models/{id}/measurement` with `lengthM` (422 `length_range`, 409 `no_size_card`), returns the model with new file addresses |
| PublishingService | `GET`, `PUT /publication` · `PUT /dishes/{id}/publication` (409 when blocked) · `GET /public/menus/{slug}` (no sign-in) |
| Research results | `GET /research/e06` (404 unless the server was started for it, 404 `no_data` without a file) |

`POST /capture-sessions` takes `dishId`, an optional `engine` and an optional `sizeCardMm` (422 `size_card_range` or `size_card_not_supported`). The answer gives the engine back in `scenario`.

## Guidance socket

One `GuidanceEvent` for each change. `sequence` grows for the whole session, also after a reconnect: the app drops anything not newer than the last event. `photo` is the answer to the newest photo and explains a refusal. The app can send a `GuidanceCommand`; a real capture needs none, since photos go through `/frames`. With research on, `research`, `stateRevision`, `capturesSha256` and `serverTime` follow [integration/e06/contract.py](../../../../integration/e06/contract.py); `e06.ts` holds the parts this app uses.

After a break the app first asks `GET /capture-sessions/{id}`. It reconnects (0.5 to 8 seconds apart) unless the session is gone, cancelled or signed out. If the socket never opened but that request succeeds, it goes on with plain `GET` requests. Photos can still be sent while the socket is away.
