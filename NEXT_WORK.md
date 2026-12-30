# Pending work / العمل المتبقي

> **Continuous development within approved scope.** [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) is the live authority for decisions and approvals. This file holds the **single execution queue**. Any agent on any authorized computer starts with `uv run --locked --no-sync python -m scripts.resume` (see [AGENTS](AGENTS.md#continue-work--أكمل-العمل)). No data acquisition, weight use, training, Locked Test, publication or stage transition without the applicable recorded release.

## Where to resume

The owner resumed development on 25 December 2026, on the whole project and without dates. [CR-019](docs/00-project/CR-019-PARALLEL-FRAMEWORK.md) holds the approved framework: eight tracks work side by side, and a gate holds back acceptance and claims, not development.

- **Product first.** On 30 December 2026 the owner resumed the product work. What is left of it is in order at the top of the queue, Q67 onwards; the older tasks follow. The pause of 27 December still holds for the older tasks until the owner says otherwise. After it, begin with the restore on another computer (Q4).
- **Phone test on hold.** The owner asked on 30 December 2026 to wait with the direct capture page and the phone trial. Do not start them without a new word from the owner.
- Take the first unclaimed task whose dependencies are done. One writer and one pull request per task.
- Training, new data and each merge need the owner's yes.
- Earlier evidence of the queue items is kept word for word in the [queue history](docs/handoff/QUEUE_HISTORY.md).

## Execution queue

| ID | Work | State | Depends on | Done when / evidence |
| --- | --- | --- | --- | --- |
| Q67 | First real phone capture: walk around one dish, about 90 photos, then build, check and view in AR | Awaiting owner | — | Never tested on a real phone. Everything so far used public clips, drawn photos or an emulated phone. Also the first test of the sheet poses and the E06 observer on real photos. A refusal by the check is kept as a result. The owner said to wait on 30 December 2026; the direct capture page is on hold with it. |
| Q68 | Independent food for `outline-hull-v2` and the geometry check | Awaiting owner | Q67 | No food outside the tuning burgers was ever tested. 4 of 5 public burgers pass from 90 frames, twice each ([benchmark](evaluation/product/BENCHMARK.md)), but engine and check were tuned on them. Done when dishes nobody tuned on are built and the failures are counted. Needs the owner's photos. |
| Q69 | Real size from the printed 50 mm card | Awaiting owner | Q67 | Simulated only: 0.3% to 0.9% too large on a drawn card, without camera error. No printed card was ever photographed, so no accuracy may be claimed. Done when at least one dish is compared with a ruler or caliper. The product shows a size as verified only if a ruler agrees within 5%. |
| Q78 | Product interface on real phones and in Safari | Awaiting owner | Q67 | Never tested on a real iPhone or Android phone: camera, the 90 photo walk, AR and the size card. Chromium passes; Firefox and Playwright's WebKit ran once and are not in CI. Safari needs an iPhone or a Mac ([device tests](docs/product-ui/DEVICE-TESTS.md)). AR size itself is Q54. |
| Q79 | Direct capture page `/start` | Held | — | Written and off by default: opens straight on the capture without names, prices or an account form. On hold by the owner since 30 December 2026. |
| Q70 | Default engine of the product | Awaiting owner | Q68 | `outline-hull-v1` is the default, `outline-hull-v2` can be chosen. The owner decides after independent food. |
| Q71 | Faster builds | Ready | — | A real burger took 310 s on the server, 281 s of it in the engine. A draft that runs the model step on four cores gave the same mesh and texture on one burger. Missing: the other burgers, a clean timing and a new engine version. |
| Q72 | Food whose photos do not link, and builds from 12 or 24 photos | Ready | — | Burger 16 links 16 of 90 frames, and no real burger was accepted from 12 to 24 photos without known cameras. Next: the local Depth Anything 3 BASE experiment. The owner approved its download on 30 December 2026; nothing is downloaded yet, the weights stay out of Git, and use in the product needs a new decision. |
| Q73 | Known shape faults of the outline engine | Ready | — | Burger 9 has a pointed top because it has no low photos, a strip of tablecloth stays under burger 20, and hollows are always filled. |
| Q74 | E06 live advice in the product | Blocked | Q67, Q75 | Works on the server and on the page for single photos, only with the printed sheet and off by default. Not on the walk. Tested with drawn photos only. |
| Q75 | Camera position without the printed sheet | Awaiting owner | — | A restaurant will not use a sheet. Android offers AR tracking in Chrome, Safari on the iPhone does not ([findings](integration/e06/README.md)). Waits for the owner's start of the Android trial and a choice for the iPhone. Nothing is built. |
| Q76 | Proof that the E06 guidance helps | Blocked | Q68, Q74 | Not shown. In a replay on four public burgers Support beat random, was level with MAD, and an even walk was about as good. Next: 12 complete builds on the chosen frames, then more foods and one real guided capture. |
| Q77 | Deployment beyond the owner's network | Awaiting owner | — | The container builds and runs on the owner's computer, and a dish built in it survived a replaced container. A 90 photo build in it was not tried. A public address, a certificate, a mail service for lost passwords and a second computer are open. Needs the owner's approval. |
| Q19 | One reference for the state: #189, roadmap, README, status and handoff documents | In progress | — | Done when every source gives the same state and the Stages page shows it. |
| Q20 | Sort the 22 old pull requests and the 128 November issues | Done | — | Done when each has a recorded decision, useful work is in main and every branch is kept. The owner approved closing the rest on 25 December 2026, and they were closed on 26 December. [Decisions](docs/00-project/CR-019-OLD-WORK.md). |
| Q28 | Bring in the approved public data and record licences | Done | — | uCO3D burgers, Food Portion burgers and one HILO scene, about 1 GB, approved on 25 December 2026. Done when every file has a source, licence and checksum. The 1,130 catalogued files and FoodKit without a recorded licence are marked and not used. |
| Q25 | Capture kit: marker sheet around the plate, one-page guide, measurement form and an automatic session check | In progress | — | Done when a person who did not prepare it photographs a dish with it and the check accepts the session. The tools are in main ([#257](https://github.com/Ayham823/MenuAR-AI/pull/257)). Open until that trial. |
| Q37 | One measurement tool: accuracy, completeness, dimensions, volume and processing time | Done | — | Done when it repeats the 1.57 mm steak result and finds an error put into a known model on purpose. Both hold: level L23 ([record](evaluation/real_food/GEOMETRY-SCORE.md)). |
| Q7 | Adaptive capture in the platform: ask for an angle, accept the photo, update the same session | Done | — | Code from #240 fitted to the current pages ([plan](backend/capture_plan.py.md)). Level L17 worked on recorded photos ([record](evaluation/real_food/ADAPTIVE-CAPTURE.md)), and L22 on a real burger: 92° to 346° around. |
| Q21 | Protect main, add a rights file and review the Drive folder permissions | Awaiting owner | — | Direct pushes refused, the file visible, permissions approved. The rights file is in main ([LICENSE](LICENSE)). The owner switches the protection on from their account. CI also refuses a new source file without its `.md`. |
| Q3 | First burger session and a check of how its photos link | Blocked | Q25 | The report is kept, successful or not, and photo rights are recorded. A second person measures the burger. |
| Q54 | AR size and stability on a table: a 10 cm cube, then a food model, with resizing locked | Awaiting owner | — | Error of 5% or less with a ruler on an iPhone and an Android phone. Loading time and stability are recorded with the phone model and system version. |
| Q59 | Acceptance of stages S01 to S13 with the supervisor | Awaiting owner | Q19 | A written decision for each stage. The owner sets the meeting. |
| Q26 | Calibrate the phone camera and check the sheet on an object of known size | In progress | Q25 | Size error of 1% or less on the known object. The tools are in main: 0.28% error on synthetic photos. Open until a real phone measures the known box. |
| Q38 | Compare ways to link photos: SIFT, ALIKED, LoMa, Depth Anything 3 and the marker sheet | Ready | Q37, Q28 | One table on the same photos with link rate, error and time. The burger session joins it when it exists. |
| Q49 | Comparison of four view choices: fixed, random, coverage and uncertainty | In progress | Q37 | Every method starts from the same photos with the same budget, and the result repeats. The runs on all four public burgers finished and their raw results are saved. They are not analysed, so there is no conclusion yet. The tool is in main ([next-photo benchmark](scripts/view_benchmark.py.md)). The runs are in the shared `engine-runs` collection. Next step: check that all of them were made with `c4f7a23` and hold all four burgers and three random seeds, because the files don't record the commit and `report` doesn't warn about gaps. Then run `report` and record the result as a level. |
| Q6 | Main reconstruction path on an accepted real session | Blocked | Q3 | One connected model in real size, or a report that explains the failure. Four public burgers are complete models without real size ([L22](evaluation/real_food/BURGER-FROM-OUTLINES.md)). Earlier evidence: levels L12 to L21 ([history](docs/handoff/QUEUE_HISTORY.md)). |
| Q27 | Rest of the pilot wave: four dishes with different surfaces | Blocked | Q3, Q26 | Five dishes photographed, and measured by someone other than the photographer. |
| Q32 | Move Rawad's camera guidance into main | Awaiting owner | — | In main under his name after review and tests. Decision 6: he pushes it, or it is moved from Drive in his name. |
| Q33 | Phone capture page: live angle, blur and light warnings, next shot | Blocked | Q25, Q32 | Finishes a whole session in the browser on iPhone and Android. |
| Q34 | Separate food from plate and background | In progress | — | Accuracy recorded on hand-drawn photos. The best method becomes the default. `box-cut-v3` is the default for now: 38 of 60 plate photos and 36 of 36 clip frames are good, on public burgers only ([L25](evaluation/real_food/FOOD-MASK-V3.md)). Hand-drawn masks are missing, and the pilot wave (Q27) still decides the default. |
| Q35 | Tell the components of a dish apart, the fifth FA-MONBV objective | Blocked | Q34 | Coverage of each component visible on the model. |
| Q36 | Correct the food outline with a touch | Blocked | Q34 | The correction rebuilds the model and the earlier version is kept. |
| Q39 | Fast preview after each photo, separate from the final model | Blocked | Q6 | Updates in about 15 seconds on the owner's computer. Median and slowest 5% are recorded. |
| Q43 | Limits with shiny, transparent and liquid dishes | Blocked | Q27 | An illustrated list of what works and what does not. |
| Q44 | Scale from a known reference: marker sheet and plate diameter | Blocked | Q3, Q26 | Size error of 3% or less on the pilot wave. |
| Q45 | Length, width, height and volume from the model | Blocked | Q37, Q44 | Each dish compared with caliper and measured volume. Each measured dish has a reference shape aligned with its model, for Q62. |
| Q46 | Confidence map on the model: observed, weak, estimated | Blocked | Q6, Q45 | The weak areas really have the larger error. |
| Q24 | Heavy work as one package that moves to a stronger computer (D08) | Awaiting owner | — | The same job gives a close result on two computers and returns to the registry. Decision 8: which computer. Each run records time, memory, graphics memory, file size, hardware and system version. |
| Q40 | Final model: current surface against Gaussian and OpenMVS | Blocked | Q24, Q27, Q37 | The best by the measurement tool becomes the default, with its time recorded. RealityScan is an outside comparison only. Mesh and texture quality are checked too. |
| Q41 | Realistic material and light (PBR) | Blocked | Q40 | Model colour closer to photos that were not used, and no shadows baked into the material. |
| Q42 | Complete unseen parts (optional) | Blocked | Q40 | Each completed part is marked estimated and never measured. Needs a card with 24 GB. |
| Q22 | Second copy of the 943 files that exist only on the owner's computer, a look into WSL and the 4 December backup, and room for new dish photos | Awaiting owner | — | A full restore into an empty folder gives the same checksums. Needs an external disk or Drive space. |
| Q30 | Development wave: about 40 dishes | Blocked | Q27, Q38, Q22 | Starts after G01. Dishes are split into training and validation, and no dish is in both. |
| Q29 | Rendered photos of scanned food models, to start training early | Blocked | Q28 | Each model has full coverage with known cameras and a synthetic label. Needs the owner's yes. |
| Q50 | Real value of each photo: shape, scale, texture, coverage, components, and cost in time and effort | Blocked | Q49, Q29, Q30, Q35 | Six values for each candidate photo. The full capture is a training reference only. |
| Q51 | Train FA-MONBV: a small model, then one that reads photos | Blocked | Q50 | Compared with the four methods on validation dishes, with each objective removed in turn. Training needs its own approval. |
| Q47 | Learned scale without the marker sheet | Blocked | Q30, Q44 | Error of 7% or less on validation dishes, compared with each depth model alone. Training needs its own approval. |
| Q48 | Make the stated error margin true | Blocked | Q46, Q47 | A 90% margin holds on about 90% of validation dishes. |
| Q52 | Next action and stopping | Blocked | Q46, Q51 | Asks for an angle, a retake or a size reference, or stops, and gives the reason. |
| Q53 | Supporting algorithms: FAAR and adaptive correction | Blocked | Q52 | One small experiment for each, then a written decision to continue or stop. |
| Q55 | A whole session in the browser that resumes after an interruption | Blocked | Q7, Q33 | From capture to AR without a command line, covered by an automatic test. A session and its files can be deleted, with a test. |
| Q56 | Show every new result on both platforms: level, comparison, confidence map and QR | In progress | — | Continues with every task. No accepted result stays outside the platform, and earlier levels stay viewable. |
| Q66 | Complete the two platforms: a result page for each run, thumbnails, faster loading, tools inside Project Control | Blocked | Q20 | Each item has a browser test and the items deferred on 24 December are closed. The result page shows the result, its reference and its failures for a person to review. |
| Q57 | Customer page: choose a dish, turn it and place it on the table | Blocked | Q40, Q54 | Works on both phones without accounts, and shows the model in the page when the phone has no AR. |
| Q58 | Trial with people who are not experts | Blocked | Q55 | At least five people. Problems are recorded and fixed. |
| Q4 | Second computer: run, restore and sync from the documents alone (D07, D24) | Ready | Q1 | Follow [the guide](docs/handoff/SECOND_COMPUTER_SETUP.md) and post the receipt to [#177](https://github.com/Ayham823/MenuAR-AI/issues/177). |
| Q9 | Retention policy for old data versions on Drive | Awaiting owner | Q14 | The policy is recorded, with no automatic deletion. The Drive upload itself is confirmed ([data versions](scripts/data_versions.py.md)). |
| Q18 | Publish Docker images or close the item (D04) | Awaiting owner | Q14 | Images are published, or the item is closed with its reason. |
| Q23 | Pillow security exception, which ends on 22 January 2027 | Blocked | — | Waits for Pillow 13.1.0, planned for 2 January 2027. CI passes without the exception, or the owner extends it in a recorded decision. |
| Q10 | MVP v1.0: first complete version, a stop on the way | Blocked | Q4, Q6, Q7, Q9 | An accepted real session that also runs on a second computer. |
| Q60 | Update the literature and the research question | Awaiting owner | — | Newer work is added and the difference from ours is written. The text is in main ([#259](https://github.com/Ayham823/MenuAR-AI/pull/259)). Its proposals wait for the owner's decision. |
| Q61 | Fix the comparison protocol | Blocked | Q27, Q49, Q60 | Measures (with LPIPS or a stated alternative), photo count, processing time, number of dishes and analysis are fixed before the test dishes are photographed. |
| Q31 | Locked test dishes: 26 to 46 | Blocked | Q61 | Sealed by checksum with a person who does not develop the models. |
| Q62 | The locked test, once | Blocked | Q31, Q48, Q52 | Needs G04 and G05. A result and an error margin for each hypothesis H-01 to H-05, and a blinded human rating. Shape measures count only with a valid reference and alignment. |
| Q63 | Independent rerun | Blocked | Q4, Q62 | Another person gets the same numbers. |
| Q64 | Report, presentation, study guide, final release, and rights and publication package | Blocked | Q63 | The G07 condition is met. The study guide stays outside the public repository. |
| Q65 | Extensions: live video, multi-task model, restaurants, commercial project | Held | Q64 | A written decision for each after G07. |
| Q1 | Merge Drive recovery handoff #205 | Done | — | Merged `c3b7d6b`. |
| Q2 | Unified resume workflow and agent instructions | Done | Q1 | PR #206, `scripts.resume`. |
| Q5 | Experiment and Evolution Center | Done | Q2 | Levels L01 to L23, L25 and L26 in main, one file for each new level in [`evaluation/levels`](evaluation/levels/README.md). |
| Q8 | Research & AI and Master Control Center UX on both platforms | Done | Q2 | Eleven slices, the last in #251. New platform work is Q56 and Q66. |
| Q12 | Pinned processing-engines Docker image | Done | Q13 | Merged #244. See [runtime](scripts/container_bridge.py.md). |
| Q13 | DEV-01: CI, CPU packaging, engine checks and workspace smoke coverage | Done | Q2 | Merged #243. |
| Q14 | DEV-03: local data architecture and independent SQLite catalog | Done | Q12 | Merged #246, #247 and #248. [Closing record](docs/handoff/DEVOPS_MASTER_PLAN_V1.md#dev-03-closing-record). |
| Q15 | DEV-11: observability, performance, error diagnosis and local security | Done | Q2 | Merged #249. [Plan and results](docs/handoff/DEV-11-OBSERVABILITY.md). |
| Q16 | DEV-05, DEV-06 and DEV-08: one registry of levels, trials and files | Done | Q14 | Merged #250 and #252. [`scripts.registry`](scripts/registry.py.md). |
| Q17 | DEV-09: `start.ps1` status, doctor and sync | Done | Q14 | Merged #250. [`scripts.workspace`](scripts/workspace.py.md). |
| Q11 | Formal stages S14 to S35 under their gates | Done | — | Replaced on 25 December 2026 by the tasks above ([CR-019](docs/00-project/CR-019-PARALLEL-FRAMEWORK.md)). |

Gates and the tasks each one needs are in [`configs/roadmap.json`](configs/roadmap.json) and on the Stages page of the Master Control Center.

RDLS is on hold by the owner's decision of 24 December 2026. Its code, research and levels stay. TripoSR stays a reference for unseen parts (Q42) and is not the final-model path.
