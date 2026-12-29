# AR on real phones

**No real phone has been tested yet.** Emulated browsers only prove which AR path is chosen.

## What a phone needs

| | iPhone or iPad | Android |
|---|---|---|
| Browser | Safari | Chrome |
| AR | Quick Look with the USDZ file | WebXR where Chrome offers it, otherwise Scene Viewer with the GLB file |
| Address | https | https with a publicly trusted certificate: Scene Viewer downloads the file itself |

The product server answers `localhost` only, so a phone cannot reach it. Until there is a public https address, `npm --prefix frontend/product start -- --phone` opens the **demo dishes** on the same Wi-Fi with a self-signed certificate. That is enough to try WebXR. Quick Look and Scene Viewer may refuse it.

## Steps

1. Open `/device-check` on the phone (or `/device-check/<menu address>` for a real menu) and type the phone model and system.
2. Choose a dish and press **View on your table**.
3. Answer each question. Leave "Not tried" if you did not try it.
   - The camera opens and the dish appears
   - It sits upright on the table, not above or below it
   - It stays in place when you walk around it
   - Its colours match the 3D view
   - You can move and turn it
   - The page said clearly whether the size is real or a preview
   - Closing AR brings you back to this page
   - After refusing the camera, the page explains what to do
4. Press **Download report** and send the file to the team. It holds no pictures and no location.
5. Repeat on one more dish, and once on mobile data.

Size cannot be judged yet: no model has a verified measurement.

## Results

| Date | Phone and system | Path | Result | Report |
|---|---|---|---|---|
| | iPhone | | Not tested | |
| | Android | | Not tested | |
