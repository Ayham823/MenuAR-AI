# Product UI

The app is in [frontend/product](../../frontend/product/README.md). Requirements for the shared code are in [INTEGRATION.md](INTEGRATION.md).

## What is real and what is not

The app has two modes. **Demo** keeps everything in this browser. **Server** uses the real product server.

| Part | Demo | Server |
|---|---|---|
| Sign-in | Mock. Accepts any password and protects nothing | Real accounts on this computer |
| Restaurant, menu, photos, publishing | This browser's storage | SQLite on this computer |
| Capture | Scripted story. No camera frame is read | One photo for each press, or picture files, after consent. Checked for brightness, detail and repeats only. A drawn plan of even steps, not the real position. For an engine whose `walk` is set: a photo every half second on a timer after Start walking, until Pause, Finish or the full count. The app does not know where the phone is. `outline-hull-v2` uses it with 90 photos. No real phone has tried it |
| Guided capture | Not offered | Only when the server runs with research (`start_product.ps1 -Research`) and the engine has no fixed order. See [Guided capture](#guided-capture) |
| Deleting | This browser's storage | A capture with its photos, builds and models, or a whole dish. Not while its own model is being built |
| Processing | Simulated. Every result is a sample model | Real engines, one build at a time. The engine's own step is shown (3 of 6, for example), never a percentage |
| Model review | The nine questions are real, the automatic check is labelled "Simulated" | A person answers the same questions. Approval also needs the server's own check |
| QR and print | Real files with this computer's address | Real files with the configured public address |
| Diagnostics | From the simulated builds | From the builds the server lists. Nothing is estimated |
| Size | Always "Preview size" | An estimate from a printed size card, for the restaurant only. "True size" only after a ruler agrees with it and the server says `verified`. No printed card has been photographed yet |
| Research results | Not offered | `/studio/research`, without a menu link: the E06 results file, unchanged, with its limits. Only when the server was started with `MENUAR_E06=1` |
| Direct capture | In a build with the switch | `/start`, only in a build made with `VITE_DIRECT_CAPTURE=1`: one tap agrees to save the photos and opens the walk, with no account, restaurant, dish or engine to fill in. The browser gets a hidden workspace of its own through the ordinary API (`src/lib/direct.ts`), builds by itself and shows the model. For phone tests, not for guests. |

Both modes are checked in desktop Chromium with a test-pattern camera, and the demo also in Playwright's Firefox and WebKit builds (WebKit is not Safari on an iPhone). **No real phone camera and no real AR session has been tried**: see [DEVICE-TESTS.md](DEVICE-TESTS.md).

## Guided capture

Research names the next view, the browser finds the phone from the printed sheet `menuar-sheet-v1`, and the page shows one instruction until the phone is there. Then it takes the photo by itself, or waits for the shutter in Manual. The browser never picks a view, and shows coverage, unseen areas and reasons only when research sends them. Otherwise it says "Coverage assessment unavailable".

The same page can take back the last accepted photo, go on with a capture after its build and compare the two models. It never says that more photos are needed. The end screen tells apart whether research, the person or a technical limit ended the capture.

| File in `frontend/product/src` | Job |
|---|---|
| `lib/sheet/` | Finds the markers, the lens and the phone's place, in a worker. No library |
| `lib/follow.ts` | One instruction, arrival, and every condition of the automatic shutter. All limits are in `LIMITS` |
| `features/capture/GuidedCapture.tsx` | The page, and the reports to the server |
| `lib/motion.ts` | Compares the turn of the motion sensors with the sheet. It never serves as a place |
| `features/capture/recorder.ts` | Places, instructions and interruptions for the experiment, only after a separate consent |
| `lib/meter.ts`, `lib/capability.ts` | The phone report: counts and times, no pictures or names |

Live pictures stay in the browser. A photo is sent with its decision and place, and the server checks both again.

**Measured on 2027-01-01:**

- Against the finished builds of the owner's two pizza captures, with the sheet as printed: 87 of 90 walk photos and 12 of 12 still photos within 10 degrees of direction, median 1.9 and 1.6 degrees. With marker places solved from the same photos: median 0.6 and 0.3, most 2.1. Photos read afterwards are not live tracking.
- Chromium on this computer with a drawn camera, in three runs under different load: 12 to 34 pictures a second, 95 % answered within 37 to 135 ms. After the sheet was uncovered, the instruction was back in 0.12 to 0.17 s (three times).
- The markers agree with each other about five times better than the place is right, because a crooked page moves all of its markers together. The reported uncertainty includes that factor. It comes from one sheet.

- Five minutes without a stop, on 2027-01-02 in Chromium with the drawn camera: 13.6 pictures a second, memory from 3.9 to 5.2 MB and level in the last two minutes, and no growing number of page elements.

**When the live connection is refused:** the page tries a WebSocket first. If that never opens but the server answers, it asks over plain HTTPS requests instead. Safari is reported to refuse a WebSocket to a self-signed certificate; this was not tried on an iPhone. With every WebSocket blocked, Chromium reached two made-up targets and took both photos by itself.

**Tracking without the sheet, measured on 2027-01-02** with [markerless.py](../../tests/product_ui/sheet/markerless.py): each of the owner's 90 walk photos was linked to the one before it by image features, with the printed squares hidden. The finished build is the reference, so this is an evaluation afterwards and no live tracking.

| Photos in a row without the sheet | Within 10 degrees | Chain broken | Median drift |
|---|---|---|---|
| 4 | 78 of 86 | 7 | 3.4 |
| 10 | 66 of 80 | 13 | 5.1 |
| 20 | 38 of 70 | 23 | 8.7 |
| 40 | 9 of 50 | 25 | 10.6 |

It could bridge a short gap, gives no distance, and cannot replace the sheet for a whole walk. The 12 still photos lie too far apart (78 degrees) for it. It is not built into the page. A live camera has more pictures closer together, which was not measured. If a capture without a sheet is wanted, the next thing to measure is ARKit in an iPhone app, which needs the owner's decision first.

**Without the sheet:** Safari on iPhone has no WebXR, and motion sensors give turning but no place. There the page says that the position is unknown. A phone that tracks itself needs an app on iPhone, or WebXR on Android, which is not built.

## Decisions

- **React, TypeScript and Vite**: a static build that any server can host.
- **[`<model-viewer>`](https://modelviewer.dev/docs/)** instead of Three.js or React Three Fiber: it already covers orbit, touch, lighting, shadows and all three AR paths. It uses WebGL. WebGPU adds nothing for one dish at a time. It loads only when a dish with a model is opened.
- **AR path**: Quick Look on iPhone and iPad (USDZ), WebXR on Android when the browser offers it, otherwise Scene Viewer. `ar-scale` is `fixed` only for a verified size.
- **Speed of the guest menu**: its script is requested by the page itself and the menu while the script still loads, and every built file has a Brotli copy (`.br`) that the server prefers. Median of three runs with an emulated 10 Mbit/s connection on a busy computer: menu shown after 1.20 s instead of 1.66 s, 573 kB instead of 898 kB.
- **Size card**: four cards on an A4 page, each with a 50 mm marker (OpenCV `DICT_4X4_50`, number 0). A test reads the saved PDF back with OpenCV and checks the number and the size on paper.
- **Print sheets** are drawn as SVG in millimetres and saved as SVG, PNG or PDF (300 dots per inch, exact A4). Before a file is saved, every code in the finished picture is read back with [jsQR](https://github.com/cozmo/jsQR), which shares no code with the generator. That proves the file, not the paper or a certain phone.
- **3D on a weak connection**: when the browser reports data saving, slower than 4G, less than 2 Mbit/s or 2 GB of memory, a dish opens with its photo and a button that names the size of the model. Safari and Firefox report nothing, so there the model loads at once.
- **Nothing is filled in for the restaurant**: missing nutrition, photos or measurements are left out or named as missing.
- **Port 5180**, and 5181 for tests. 8765 and 8767 belong to the existing platform.

## Demo dishes

All models and pictures are generated by [tools/assets](../../frontend/product/tools/assets/foods.js) in this repository. They are not photographs, scans or reconstructions, use no third-party files, and are labelled `synthetic_demo` in [manifest.json](../../frontend/product/public/demo/manifest.json) with their hashes. They say nothing about reconstruction quality.

## What is left

State of 2027-01-02.

| Work | State | Waits for |
|---|---|---|
| Direct capture (`/start`) | Written and tested with a drawn camera. Off in every ordinary build | The phone test. The owner lifted the hold on 2027-01-02 for development and local tests |
| Capture on a real phone | Page, walk and upload are ready. Never tried on a phone | A phone test by the owner |
| AR on a real iPhone and Android phone | All three paths are built. Never tried on a phone | A phone test, for Scene Viewer from an address the phone trusts |
| Real size | The card is drawn, its PDF was read back, and a ruler check exists | A printed card beside a real dish, and a ruler |
| Guided capture on a phone | Tested with a drawn camera and made-up decisions. Never tried on a phone | A phone test by the owner, see [DEVICE-TESTS.md](DEVICE-TESTS.md#guided-capture) |
| Guidance during a walk | A timer only. The page says that it does not know where the camera is | Later: the sheet reader could serve the walk too |
| Safari | Playwright's WebKit passes, but its camera cannot be tested | A Mac or an iPhone |
| Public address | QR codes work, and warn while the address is local | A decision on hosting |

## Before a release

Try AR on a real iPhone (Safari) and a real Android phone (Chrome) from a public https address; try the camera screen on both; check with a screen reader; test Safari on a computer.
