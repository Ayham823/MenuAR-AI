# Proposed product API

Types are in [types.ts](types.ts), operations in [services.ts](services.ts). Names and values follow the Python contracts where one exists. [services/mock](../services/mock/index.ts) and [services/http](../services/http/index.ts) implement the same interface, so a page never knows which one it uses.

JSON over HTTPS, camelCase fields, 32-character hex ids, prices in whole cents, times in ISO 8601 UTC. Errors use the existing envelope `{"error": {"code", "request_id"}}`, plus an optional `field`. The app reads the HTTP status: 400 and 422 invalid, 401 and 403 unauthorized, 404 not found, 409 conflict, 413 too large, anything else unavailable. Cookies carry the session, so state-changing requests need CSRF protection on the server.

| Service | Requests |
|---|---|
| AccountService | `GET /account` (200 with `null` when signed out) · `POST /account/sign-in`, `/sign-up`, `/sign-out` |
| RestaurantService | `GET`, `PUT /restaurant` |
| MenuService | `GET`, `POST /categories` · `PATCH`, `DELETE /categories/{id}` (409 while in use) · `PUT /categories/order` |
| DishService | `GET`, `POST /dishes` · `GET`, `PATCH`, `DELETE /dishes/{id}` · `POST /dishes/{id}/images` (multipart `image`, `alt`) · `DELETE /dishes/{id}/images/{imageId}` · `PUT /dishes/{id}/cover` |
| CaptureSessionService | `GET`, `POST /capture-sessions` · `GET`, `PATCH /capture-sessions/{id}` |
| CaptureGuidanceService | WebSocket `/capture-sessions/{id}/guidance` |
| ReconstructionService | `GET`, `POST /jobs` · `GET /jobs/{id}` · `POST /jobs/{id}/retry`, `/cancel` |
| ModelService | `GET /models?dishId=` · `GET /models/{id}` · `POST /models/{id}/review` |
| PublishingService | `GET`, `PUT /publication` · `PUT /dishes/{id}/publication` (409 when blocked) · `GET /public/menus/{slug}` (no sign-in) |

## Guidance socket

The server sends one `GuidanceEvent` per message, about 5 to 10 a second. `sequence` grows for the whole session, also after a reconnect: the app drops anything not newer than the last event. The app sends `GuidanceCommand`: `shutter`, `set_mode`, `pause`, `resume`, `accept_light`. After a break the app reconnects by itself (0.5 to 8 seconds apart) and expects the accepted views to still be there.
