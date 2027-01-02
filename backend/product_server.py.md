# Product server

One process serves the interface, the API under `/product/v1`, photos, models and live guidance. Start it with `scripts/start_product.ps1`, or `docker compose --profile product up --build product`. Data lives in `.local/product`.

**Phone test.** `scripts/start_product.ps1 -PhoneIP <address> -DirectCapture` builds the interface with a page that opens straight on the capture. The page makes its own private workspace through the ordinary API, so the server has no way in without a sign-in. Without the switch the page is not part of the build.

| File | Task |
|---|---|
| `product_server.py` | Accounts, menu, publication, headers |
| `product_capture.py` | Photos, covers, captures, live guidance, running one build |
| `product_queue.py` | The build worker. One build at a time; waiting builds survive a restart |
| `product_rebuild.py` | Engine, geometry check and publication of the files of one build |
| `product_engines.py` | `GET /engines`, build measurements, reading the check result. Product facts are in `configs/product-engines.json` |
| `product_size.py` | Real size from a printed card and a ruler |
| `product_quality.py` | Measurements of one photo |
| `product_decision.py` | E06 boundary: provider, time limit, fallback, record |
| `product_records.py` | `record.json` per build and the separation of training, validation and testing |
| `product_store.py` | Tables, limits, storage use, repeated requests |
| `product_lifecycle.py` | Deletion, later cleanup, recovery, one server per data folder |

**Geometry gate.** A build succeeds only when `ai.geometry_check` answers `passed` or `unverified`. Only a `passed` model can be approved or shown to guests. A missing, late or contradictory answer counts as `unverified`.

**Unknown stays unknown.** There is no camera position, so angle, distance, height and coverage are never given, and no photo is taken automatically. Stages come from the engine; there is no percentage.

**Research provider.** Pass `decision_provider` to `create_app`: an object with a `name` that maps `DecisionInput` to `DecisionOutput`. When it fails or needs more than 1.5 seconds, the screening decides and the record says why.

**Pictures.** `GET /images/{id}?w=400` or `w=800` gives a narrower copy under the same access rules. `POST /models/{id}/poster` stores a still picture of a model; guests get it only while that model is shown. `PATCH /dishes` with `ids` and `available`, `published` or `categoryId` changes all named dishes or none.

**Compression.** Interface files are sent as their `.br` copy and models as `.glb.gz` when that copy exists and the client accepts it. USDZ files are always sent as they are.

**Build record.** `record.json` is written before the job shows as ended, so an ended build that reached the engine has one unless writing it failed, which is logged.

**Walk captures.** An engine with `walk` in `configs/product-engines.json` takes up to 100 photos in order from one slow walk; every other engine takes at most 24. The order is the order of arrival, so a client sends one photo at a time.

**Real size.** With `sizeCardMm` on the capture, an engine with `sizeCard` gives an estimated size after a passed check. `PUT /models/{id}/measurement` with the length from a ruler makes it `verified` when both agree within 5%. That limit is a product rule, not a measured accuracy. Guests get verified sizes only. A verified model is served at real size (`scale: metric`) from `-m` files beside the checked ones; another ruler value that disagrees switches back.

**Capture log.** Every capture has a log of its states, photos and the live decisions that were shown, each with the exact text that arrived (`GET capture-sessions/{id}/log`). Entries are chained by hash, and the database refuses to change them. They go only when the owner deletes the capture. Captures from before 1 January 2027 have no log.

**Who stops a capture.** `stop` names the product's own ends: `USER_FINISHED`, `USER_CANCELLED` or `OPERATIONAL_LIMIT_REACHED` (the photo plan is full). None of them says anything about coverage. Advice to stop is logged and ends nothing. `RESEARCH_COMPLETE` is not offered, because no research release gives a validated stop yet.

**Live research decisions.** With `MENUAR_E06=1` the server reads the newest decision for a capture, checks it with the rule in `integration/e06/execution.py`, and shows it in the guidance only while it is valid. Each decision can be followed by one accepted photo. Arrival counts within 10 degrees of the target. Refused decisions stay in the log with their reason and are never shown. Without the E06 files or a provider, capture works as before.

**Food cut off.** When the printed sheet is visible, `quality.foodView` of a photo says `whole` or `cut_off`, and otherwise `unknown`. A photo taken for a research target is refused with `farther` when the food is cut off. An ordinary photo is kept and marked.

**Export and evidence.** `GET capture-sessions/{id}/export` gives one private ZIP with photos, log and decisions, and `python -m backend.product_export FILE.zip` checks it and judges the photos again. `GET jobs/{id}/evidence` gives the measurements of a finished build, also of a refused one, with the complete report of the geometry check. Both answer only the restaurant that owns the capture.

**Checker version.** The geometry check runs from the commit in `checker` of `configs/product-engines.json`, never from the working tree. Each receipt names that commit in `trial.checked_by`. After a change in the check or in `ai/engine_trace.py`, commit it and pin the new commit there. A test fails if the file list or the trace no longer fits.

**Experiment record.** `POST capture-sessions/{id}/experiment` starts or stops a recording that needs its own consent, and `.../records` adds positions, instructions and interruptions of the phone. `product_field.py` keeps only the fields it names. `python -m backend.product_export FILE.zip --timeline` compares each target with where the phone was.

**More photos after a build.** `POST capture-sessions/{id}/continue` opens an ended capture again. The person starts it; the server never says that more photos are needed. Each build stays a version of its own. An engine takes at most `maximumPhotos` in all.

**Operational ends.** `operationalStatus` and `stop` tell a person's finish from a limit (`photo_plan_full`, `capture_too_large`, `storage_full`, or `time_limit` after a day without a touch). Only research can give `RESEARCH_COMPLETE`.

**Guidance without a socket.** `GET capture-sessions/{id}/guidance?after=MARK` gives the same events over HTTP and waits up to 15 seconds for a change.

**Experimental check.** With `experimentalChecker` in `configs/product-engines.json`, a second pinned check runs after the build has ended. Its report stands beside the other one in the evidence and decides nothing.

**E06 advice.** With `MENUAR_E06=1` the guidance event carries the file of the separate observer in `integration/e06` as `experimental`, if it is about the current photos. It changes no other field. Without the variable it is always `null`.

**Private data.** Restaurant photos cannot be assigned to training, validation or testing. A photo with a stored location is not kept as sent.

**Operations.** `python -m scripts.product_check` reports the computer and the stored data. `python -m scripts.product_backup create`, `verify` and `restore` handle copies; restore needs a new folder.
