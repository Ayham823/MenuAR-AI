# MenuAR AI project showcase

The presentation opens with three recorded exhibits: the original-image
TripoSR result, the preprocessed-input result and the synthetic adaptive
sampling pilot. Open any exhibit for its input, visual output, development step,
method, metrics and provenance. Reconstruction pages show the original image,
reproduced RGB preprocessing and the recorded GLB in that order. The comparison
page places both recorded GLBs side by side. Each exhibit detail includes a QR
code for that specific evidence page.
The rendered mesh stills illustrate the output. The viewer lets the audience
rotate a model when WebGL and the module host are available.

## Build and serve

From the showcase checkout in Ubuntu, use the existing research environment
with Pillow, NumPy and Trimesh. Add the same QR package used by the backend
to a local dependency directory when needed:

```bash
MENUAR_ROOT=/home/win11/MenuAR-AI
"$MENUAR_ROOT/.venv/bin/python" -m pip install --target "$MENUAR_ROOT/.local/showcase-deps" qrcode==8.2
PYTHONPATH="$MENUAR_ROOT/.local/showcase-deps" "$MENUAR_ROOT/.venv/bin/python" \
  tools/project_control/showcase/build_showcase.py \
  --run-root "$MENUAR_ROOT/.local" --output /tmp/menuar-showcase \
  --base-url http://127.0.0.1:8472/
python3 -m http.server 8472 --bind 127.0.0.1 --directory /tmp/menuar-showcase
```

Use a new output directory. For phone QR scans use the actual directory URL
reachable from the phone. Match the URL to the address bound by the host
server, and regenerate if it changes. Serve only the generated directory.
The exhibit pages contain the selected, reviewed development outputs. Keep
the build output, raw datasets, private task data and credentials out of Git.

The three input locations come from the recorded original-image reconstruction,
preprocessing comparison and adaptive sampling pilot. Follow the [reproduction guide](https://github.com/Ayham823/MenuAR-AI/blob/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f/docs/research/EXPERIMENT_PROTOCOL.md)
and associated setup to obtain missing artifacts. The page cites the official
TripoSR fixture. Its original capture provenance is undocumented. The preprocessing
display compares inputs and outcomes descriptively. The adaptive sampling exhibit reports
a synthetic experiment without claiming food reconstruction quality.

The device section links to the recorded desktop QR checks and the open physical
device tests. Add an actual recording after a phone run and link its device,
software version, date and observation to the matching GitHub issue. An
experiment is ready to close after its measured outputs, image or applicable
recording, configuration and independent review are attached to the issue.

## Comparison, registry and presentation

Use the Before / After slider in a reconstruction detail to reveal the processed
input. The comparison view shows aligned controls and a table of geometry,
time, size and memory. It reports the two recorded runs. A matched reference
would be needed for a reconstruction quality claim.

The registry lists the starting checkpoint and evidence status per result, and
the measured seeds, checkpoint hashes and synthetic point errors for the
decoder pilot. Individual pages give dataset version, source and runner
commits, seed where recorded, input and artifact hashes, and settings links.

The presentation builder opens with reviewed results only. Select the desired
results and use the browser dialog to print or save a PDF. Draft preview may
explicitly include pending evidence, which stays labeled on the slides.

## Record an independent review

After a teammate reviews the measured run and links their review in a GitHub
issue comment, add the approved record to a local JSON file and pass
`--reviews /path/to/reviews.json` when building. Each exhibit key maps to an
object with `reviewer` (GitHub login), `review_url` (the project issue-comment
permalink) and `run_sha256` (the full digest on the exhibit page). The builder
accepts a review only for a matching run. Pending or mismatched records stay
out of the default presentation. This local record attests to a review already
recorded on GitHub. GitHub issues retain their authoritative status.

## Capture phone evidence

Open Development evidence under Project tools, then open the Phone
checklist and test each
result using its direct link or QR code. Record the device, operating system,
browser, build or date and whether the expected interaction worked. Attach one
screenshot per result or show the error. A screenshot can establish that a
result displayed. A short recording or an explicit test observation is needed
to document gestures or AR placement. Keep the device result distinct from the
experiment's independent scientific review.

## Academic review and milestone archive

The Research Dashboard links the experiment history and measurements. Failure
Analysis displays documented defects and changes tried. The Quality Score page
identifies where measured values apply and where ground truth is missing.
Supervisor Review shows results with independently recorded reviews and
discussion topics. Record actual supervisor feedback in GitHub.

Build from the intended Git commit with a fresh output directory. Add
`--archive /path/to/new-showcase.zip` to store a portable milestone package.
The included `release.json` records the commit, run digests, reproducibility
metadata and all exported asset digests. The ZIP preserves the rendered evidence
and the captured artifact bytes. Follow the linked run instructions to repeat
the model execution. Retain the research runtime and original weights separately.
Regenerate QR codes when moving the showcase to a new address.

## Run the unified website with Docker

Build the gallery with `--quick-look` to include the verified burger USDZ.
Install `usd-core==26.5` alongside the existing gallery build dependencies in
the research environment or in the local dependency directory. Supply the
actual website origin to `--base-url`. Generate a separate Control Center
snapshot. Keep its directory and a random ASCII key file separate from the
gallery. See [the dashboard guide](CONTROL_CENTER.md).

Run Docker Compose from the directory containing the showcase Dockerfile and
Compose configuration. Set `MENUAR_GALLERY`, `MENUAR_CONTROL`, and
`MENUAR_CONTROL_KEY` to the corresponding absolute host paths. Set
`MENUAR_BIND` to the LAN address for phone testing, or use the loopback default.

```bash
docker compose up -d --build --wait
```

Home links to the levels, recorded results and comparisons. The protected Control
Center is under Project management. Use the username `menuar` with your local key.
The phone can open the public showcase and the native Quick Look page from
the same address. The key and generated site stay outside tracked files.
Docker serves the preserved artifacts. Research inference still uses its
pinned environment and weights.

## Edit and preview

Home opens the latest verified generation recipe. **AI Levels** links each version to its saved examples, settings, permanent QR and owner-only upload history. **Compare & AR** pairs the source, working input, model and measurements of selected runs. Earlier My Generations and Project Tools bookmarks remain available. GitHub hosts the team's tasks, branches and roadmap.

### AI quality roadmap

| Level | Scope | Project training |
|---|---|---|
| 1 | TripoSR baseline from one photograph | None |
| 2 | Image preprocessing with the same TripoSR weights | None |
| 3 | Food segmentation using an existing tool | None |
| 4 | Advanced image-to-3D with pretrained weights | None for the pretrained comparison |
| 5 | Geometry refinement | Optional |
| 6 | PBR texturing | Optional |
| 7 | Multi-view reconstruction | Depends on method |
| 8 | Studio 3D reconstruction with controlled capture | Depends on method |
| 9 | Food-specific fine-tuning | Required |
| 10 | FAAR adaptive training | Required |
| 11 | Learned Next-Best-View | Optional extension with a trained agent |
| 12 | Cross-Food Meta-Learning | Optional training extension |
| 13 | Photorealistic Food AR using the best validated components | Depends on the selected components |

Levels 1 and 2 support fresh generation. Level 3 supports a pinned CPU segmentation model when installed. Its private page contains the mask, saved generations and historical paired segmentation pilots. Physical-device evidence is pending. Levels 4–13 remain under development, including the synthetic FAAR pilot. The order
can evolve with the experiments. Keep existing generation routes and saved
runs available and record the model version, settings, and input for each run.
For each new AI level, preserve original and processed images, an inspectable
3D result, and a physical-device AR capture tied to the same run. Record the
device, placement outcome, and any defects. Track AR verification separately
from successful model generation or file export.

Each AR-capable result links to its Quick Look section on the result page.
Use the result QR when moving to iPhone. Earlier AR links redirect to the
same result. Project tools groups experiments, evidence and project management.
See the [AR quality plan](AR_QUALITY.md) for the viewer baseline, matched
model comparisons and device acceptance criteria.
Development evidence links recorded outputs, application setup for new uploads
and older revisions, documented checks, and device tests still pending.
To add or revise a capability and its evidence links, edit
[`development_evidence.py`](../../tools/project_control/showcase/development_evidence.py).
The research,
presentation and development links are grouped under Project tools. Existing
exhibit URLs and QR targets keep their addresses.

| Change | Edit |
|---|---|
| Add a recorded reconstruction or revise its title and provenance | [Exhibit catalog](../../tools/project_control/showcase/exhibits.json) |
| Change the styling | [Shared stylesheet](../../tools/project_control/showcase/showcase.css) |
| Change the home and tool navigation | [Page layout](../../tools/project_control/showcase/showcase_layout.py) |

Pass `--extra-exhibit path/to/record.json` to add one approved public run
using the same fields as a reconstruction in the exhibit catalog. Store the
approved input and assets under the run root. With Quick Look enabled, the
extra run must include the original `model.usdz` and matching checksum in
its result record. The builder links it from Results with its own QR.

After setting up the gallery dependencies, run this in the repository to
preview a change locally. The preview uses a fresh output path.

```bash
MENUAR_ROOT=/home/win11/MenuAR-AI
PYTHONPATH="$MENUAR_ROOT/.local/showcase-deps" MENUAR_PYTHON="$MENUAR_ROOT/.venv/bin/python" \
  bash tools/project_control/showcase/preview_showcase.sh "$MENUAR_ROOT/.local"
```

Open the localhost address printed by the command. To publish a verified build
to the Docker site, generate a fresh gallery with the actual presentation
address and `--quick-look`. Point `MENUAR_GALLERY` to that directory, then
rerun Compose. The previous gallery directory remains a usable snapshot.

The local preview enables experimental Level 3 uploads after verifying the segmentation checkpoint. Compare & AR supports selecting Level 3 generations. The private pilot history distinguishes center seeds, automatic U²-Net and manually assisted plate inclusion.
