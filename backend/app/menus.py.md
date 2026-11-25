# Public menu routes and QR generation

`install_menus` adds public HTML menu and dish routes, a minimal menu JSON response, and a QR PNG endpoint. FastAPI validates the owner and dish UUIDs. `DishStore.public_menu` scopes published assets to one active owner. A dish page rechecks successful publication and existing GLB using the public dish lookup. The existing model route serves the asset independently and rechecks publication on access.

The QR response uses the pinned `qrcode` library and Pillow. `MENUAR_PUBLIC_ORIGIN` specifies the external HTTP(S) origin without a path, credentials, fragment or query. In local development the origin may come from a loopback request only. Other request hosts cannot select the QR destination. The feature stays local unless deliberately configured on a reachable service.

See `backend/README.md` for routes and operating instructions. `backend/tests/test_public_menu.py` checks public visibility, owner separation, QR origin and publication changes. Physical phone scanning and AR device acceptance are follow-up checks.
The per-dish QR points to the published viewer and follows the same
availability and configured-origin rules as the menu QR.
The local preview also generates an owner-authenticated per-job QR. It contains the stable level URL and run ID. It carries no session token; an unpaired device cannot read a private upload from this link.
