# Photorealistic Food AR

The primary delivery path is a food upload, 3D generation, owner review,
publication, QR scan and placement on the customer's table. Keep a browser
3D fallback. The public showcase demonstrates that path using recorded
assets. Private project planning stays in the protected Control Center.

## Core delivery scope

Deliver the complete upload-to-table flow for food and answer one main research
question: does FAAR improve food reconstruction under matched training
conditions? The customer enters from the menu QR and stays in the restaurant
flow. The showcase remains a place to review evidence.

Preserve existing evidence and keep Learned Next-Best-View and cross-food
meta-learning as optional extensions. Defer non-food scenes, commerce,
additional administration pages, and framework or database migrations.
Keep the current frontend and SQLite for the local prototype. Compare
eligible pretrained 3D models before considering training other large models.

## Physical AR evidence for every AI milestone

For each new AI milestone that changes a food model shown to users, record
the milestone's actual output on a physical device. This applies to new
models, input processing, learned weights, geometry and texturing changes.
Keep before and after runs tied to the same reference dish and capture
conditions when possible.

Present the original image, the interactive 3D result and the physical AR
recording together on the corresponding result page. Link to the earlier
result for comparison. Historical evidence that could not be captured
remains labeled as unavailable unless the exact archived asset is retested.

Use the [physical AR evidence record](../templates/AI_AR_EVIDENCE.md) and
attach it to the existing GitHub task and Development evidence links. Record
the iPhone and Android outcomes separately and retain the prior release's
evidence. Keep an AR milestone pending for any required device evidence
that is still missing. Separate scientific measurements, automated export
checks, and physical placement in the project status.

## Implementation order

1. Show both existing burger meshes upright. Compare the two inputs at the
   same view and lighting. Document geometry defects separately from display
   defects. The viewer and Quick Look exporter map TripoSR's observed Z-up
   output onto a Y-up display. The original GLB and its run digest are retained.
2. On physical devices, scan the menu QR from a second screen, open the
   published dish, place it on a table, then move the device around it. Record
   device, operating system, entry URL, job/build IDs and the observed result.
   Test Safari/Quick Look on iPhone and Scene Viewer or an available AR mode
   on Android. Exercise the browser 3D fallback separately.
3. Measure the physical plate and record the diameter with the upload. The
   exporter scales the USDZ's longest horizontal span to the supplied value.
   This approximation requires the plate rim to be present and correctly
   reconstructed. The saved burger uses an illustrative width of 24 cm.
   Measure the apparent size, placement time, rotation and drift on a real
   device. Compare the GLB and USDZ shape, scale, color and material appearance
   under the same defined views and lighting. Test Android size separately.
4. Compare stronger single-image baselines on the same authorized images.
   Measure shape, texture, artifact sizes and generation/transfer times.
   Compare with matched references where available. Document failures and
   report the original image, prepared input, model, run and configuration.
5. Compare a genuine multi-image reconstruction or photogrammetry baseline
   on owned or licensed captures. Keep each
   physical object in a single split. Compare single-view and multi-view on
   the same objects and held-out reference views.
6. Run matched food fine-tuning and FAAR only after the data and training
   feasibility checks. Compare uniform and adaptive sampling under identical
   initialization, trainable parts, splits and training budgets. Report null
   or negative results as observed.

## Research and acceptance workstreams

### Learned Next-Best-View Agent (optional)

Start this extension after the fixed capture and multi-view baseline are
repeatable, the data are authorized, and the main FAAR work is on track.

Build this on the multi-view capture protocol. Given the images collected so
far, rank reachable candidate angles and recommend the next photo. Begin with
recorded image sequences and compare against fixed-angle, random and simple
coverage-based policies. Hold the starter image, candidate angles,
reconstruction model and number of captures constant. Measure improvement in
held-out appearance or geometry as a function of capture count.
Train only on authorized training objects. Any reference-based target used
to train the agent stays off the test-device input path. Log the selected
angle, compute time and reconstruction gain for each step. Evaluate on
different food objects before testing live capture guidance.

### AR Accuracy Testing

Use a measured plate and a marked tabletop as references. On each phone,
record absolute diameter error in centimeters and percent, placement offset
relative to the marked target, orientation error in degrees where observable,
and drift after a fixed walk-around and return. Keep starting position,
lighting, path and elapsed time consistent and record failed placements.
For defensible position or angle errors, document how the physical reference
was calibrated and how the projected asset was measured. If only a screen
recording is available, label these observations as visual checks.
Report device and operating system, model/job ID, browser and AR mode,
repeats, time to first placement, and whether the 3D fallback works.

### Controlled Ablation

Change one component at a time with matched objects and seeds. For FAAR,
compare uniform sampling, difficulty weighting alone, and difficulty
weighting with category balancing under the same update budget. Use a
balancing-only arm if estimating its interaction with difficulty weighting.
For view selection, hold the reconstruction model and capture budget fixed.
For geometry refinement or PBR, compare the same shape and display settings
where applicable. Separate presentation improvements from reconstruction
improvements and retain examples where a change made the outcome worse.

### Statistical Evaluation

Freeze the object-disjoint split, primary metric, practical effect threshold
and failure handling before assessing the held-out set. Treat the physical
food object as the independent unit and pair methods on the same objects.
Aggregate views and repetitions within objects or use a prespecified
hierarchical analysis. Report paired effect sizes and 95% confidence
intervals, per-object results, and failures. Resample whole object pairs for
a paired bootstrap when appropriate. Track run seeds without counting them,
views or repeated placements as independent objects. Mark secondary
comparisons as exploratory unless the analysis has controlled multiplicity.
Use authorized development data to estimate paired variance and choose the
final sample size based on the target effect or confidence-interval
precision. A 12-dish pilot can check feasibility and inform this calculation.
Reserve an independent confirmatory set for the planned final analysis.

## Input modes

These labels describe development targets. Surface a mode in the customer
or owner UI after its generation and device checks pass.

| Mode | Inputs | Current status |
|---|---|---|
| Quick AI | One RGB photo | TripoSR CPU development path is available. Existing meshes use vertex colors. |
| High Quality | Overlapping views of the same dish | Planned. Requires a tested multi-view reconstruction path and paired references. |
| Studio Quality | Organized views under consistent light and a scale reference | Planned high-fidelity target. Validate surface appearance and size in phone AR. |

## Candidate baselines

| Candidate | Compute and scope |
|---|---|
| TripoSR | Current pinned CPU baseline. Preserve its original measured outputs and use it for regression comparisons. |
| TRELLIS.2 | Microsoft documents an NVIDIA GPU with at least 24 GB. Verify the exact checkpoint terms before use. [Official repository](https://github.com/microsoft/TRELLIS.2#prerequisites). |
| Hunyuan3D 2.1 | Tencent documents 10 GB for shape, 21 GB for texture and 29 GB for both. Review territorial and redistribution terms before commercial or hosted use. [Official setup](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1) and [license](https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE). |

MenuAR's current CPU setup supports the baseline. Neither new candidate has
been run on MenuAR food inputs. Source materials and references for the
planned calibrated comparison require authorized access, including
[MetaFood3D](https://lorenz.ecn.purdue.edu/~food3d/) if used.

Use geometric and matched-view scores when reference assets support them.
Record blind side-by-side human ratings for shape, texture and resemblance
to the actual dish. Record physical phone observations separately from
rendered screenshots and automated HTTP tests. Photorealism remains the
target until those comparisons and device tests support the claim.
