# AR on real phones

**No real phone has been tested yet.** Emulated browsers only prove which AR path is chosen.

## What a phone needs

| | iPhone or iPad | Android |
|---|---|---|
| Browser | Safari | Chrome |
| AR | Quick Look with the USDZ file | WebXR where Chrome offers it, otherwise Scene Viewer with the GLB file |
| Address | https | https with a publicly trusted certificate: Scene Viewer downloads the file itself |

Two ways to reach a phone on the same Wi-Fi, both with a self-signed certificate the phone will warn about:

- **Demo dishes:** `npm --prefix frontend/product start -- --phone`
- **Real captures and models:** `scripts/start_product.ps1 -PhoneIP <this computer's private address>` (not tried with a phone yet), then open `https://<address>:5182/device-check`

That may be enough for the camera and WebXR. Quick Look and Scene Viewer may refuse the certificate; they need a public https address.

## Steps

1. Open `/device-check` on the phone and type the phone model and system. Sample dishes are always offered; `/device-check/<menu address>` adds the published dishes of that restaurant.
2. Press **Open the camera**, then **Take a test photo**. Nothing is sent.
   - The back camera opens and its picture moves smoothly
   - The test photo is sharp and the right way up
3. Choose a dish and press **View on your table**.
4. Answer each question. Leave "Not tried" if you did not try it.
   - The camera opens and the dish appears
   - It sits upright on the table, not above or below it
   - It stays in place when you walk around it
   - Its colours match the 3D view
   - You can move and turn it
   - The page said clearly whether the size is real or a preview
   - Closing AR brings you back to this page
   - After refusing the camera, the page explains what to do
5. Print one page from **QR and print** at 100% size and scan it with the phone's own camera, once in dim light. Do this only when the page no longer warns about a local address.
6. Press **Download report** and send the file to the team. It holds no pictures and no location.
7. Repeat on one more dish, and once on mobile data.

Size cannot be judged yet: no model has a verified measurement. To get one: print **Size card** in the studio, measure its black square, lay it beside the plate, start a capture with "Food outline hull v2", and afterwards enter the food's longest side in the model's page.

## A real capture

1. Sign up, add a dish, press **New capture** and choose "Food outline hull v2".
2. Press **Start walking** and go once around the dish in about 45 seconds, part of the way with the phone held low.
3. Note: did the screen stay on, did the photos keep counting, were any refused, and did the walk pause when you left the page?

## Guided capture

Needs the printed sheet, a plate of food and light from more than one side. On the computer: `scripts/start_product.ps1 -PhoneIP <this computer's private address> -DirectCapture -Research`

1. Print the sheet at 100 % and check with a ruler that a black square is 25 mm wide. Lay it flat and put the plate on its middle.
2. Open `https://<address>:5182/start?guided` on the phone, accept the certificate, press **Agree and start** and allow the camera. **Also record this experiment** is optional: it saves where the phone was and what the page said, no video.
3. Wait until **Position** says "Found", then take the first photo with the round button.
4. Follow the one instruction. The photo is taken by itself when you are there and still.
5. On the way, once each: cover the camera for three seconds, move fast, look away from the sheet, lock the phone, turn Wi-Fi off and on.
6. Optional: press **Compare motion sensors**, allow them and walk on for a minute.
7. Press **Phone report** and send the file.

Note: did right and left match, did a photo come at a wrong place or while moving, and did an instruction jump back and forth?

## Results

| Date | Phone and system | Path | Result | Report |
|---|---|---|---|---|
| | iPhone | | Not tested | |
| | Android | | Not tested | |
