# MenuAR AI product interface

Restaurant workspace, guest menu, 3D and AR viewer, and guided-capture screen. All wording is English. It is separate from the existing pages in `frontend/` and changes none of them.

## Start

From the repository root, with Node 22.12 or newer:

```powershell
npm --prefix frontend/product start
```

The first run installs packages into this folder only. Open <http://127.0.0.1:5180/sign-in> and press **Fill in demo details**. The guest menu is at `/m/copper-fig`.

For a phone on the same Wi-Fi, which needs https for the camera:

```powershell
npm --prefix frontend/product start -- --phone
```

It opens the app to your local network with a self-signed certificate, so the phone shows a warning first. Android Scene Viewer downloads the model itself and refuses such a certificate; it needs a public https address.

## Check

Run in this folder. `npm test` does all of it.

| Command | What it does |
|---|---|
| `npm run typecheck` | TypeScript, tests included |
| `npm run test:unit` | Rules, services, scripted guidance, HTTP adapter, demo files |
| `npm run build` then `npm run test:e2e` | The production build in Chromium at 360, 390, 430, 768 and 1440 px, on port 5181 |

Tests are in [tests/product_ui](../../tests/product_ui). A new computer needs `npx playwright install chromium` once.

## Where things are

| Folder | Content |
|---|---|
| `src/contracts` | Types and service interfaces: the [proposed API](src/contracts/README.md) |
| `src/services` | `mock` (this browser's storage), `http` (a real server), and the switch between them |
| `src/features` | `account`, `studio`, `customer`, `viewer`, `capture` |
| `src/design` | Tokens and shared components |
| `src/i18n` | All wording. Another language is another file with the same keys |
| `public/demo` | Synthetic sample dishes, made by `npm run assets` |

What is real, simulated or untested is in [docs/product-ui](../../docs/product-ui/README.md). What the shared code must provide is in [INTEGRATION.md](../../docs/product-ui/INTEGRATION.md).
