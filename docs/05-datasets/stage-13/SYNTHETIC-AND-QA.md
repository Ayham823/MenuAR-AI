# Blender fixtures, annotation and quality assurance

Author synthetic food geometry under an approved asset ledger after Stage 14 entry. This plan contains no renders or generated assets. Synthetic truth qualifies fixture and domain-transfer studies. Conclusions about real food require the separately measured real stratum.

## Blender design

- **Scene provenance.** Pin Blender version/build, renderer, versioned script and scene configuration, seeds, source mesh/material/HDRI/add-on hashes and author/rights notices, intentional scale in metres, camera rigs, lighting, backgrounds, resolution, color management and compute limits. Author assets or secure component-level rights before use. Group all variants from the same source geometry, procedural template, external scan or rendered derivative where they share information. [Blender license](https://www.blender.org/about/license/)
- **Geometry and sensors.** Use known solid shapes to check scale and closed-volume integration, then controlled editable food-like meshes with explicit component IDs and observed/hidden masks. Keep immutable author geometry separate from raster observations. For Blender camera coordinates, document local right/up/backward and apply right/up/backward to right/down/forward using the proper rotation `diag(1,-1,-1)`, plus a versioned scene basis to project Y-up. Confirm orientation and scale using projected fiducials and a known-length object, not visual similarity. Log pixel aspect, sensor fit, shift, render percentage, image origin and any post-render crop.
- **Render outputs.** Plan source RGB, object and visible component masks, visibility and occlusion masks, depth/validity, per-camera intrinsics/extrinsics, authored geometry and measured-from-authored dimensions. Pin the depth pass semantics by Blender version and verify against both an on-axis and off-axis analytic plane before labeling camera Z versus ray range. Keep background, antialiasing/alpha, transparency and edge handling explicit. Use Cryptomatte or object IDs with a validated map. Record whether a layer is hard instance ID or fractional coverage. [Blender render passes](https://docs.blender.org/manual/en/latest/render/layers/passes.html) · [Canonical spatial fields](../../../ai/contracts/spatial.py)
- **Controlled variation.** Predefine geometry, color/material, specularity, lighting, background, clutter, camera deviations, occlusion and missing view scenarios. Log seeds and intentionally injected failures without sharing maps with causal predictors. Preserve a clean paired reference. Split by source family before rendering; never assign transformed copies of an asset to another split.
- **Verification.** Check transform round trips, metric dimensions, projection of the calibration object, mask registration, depth alignment, closure and independent renderer sanity checks. Store unsupported regions as unknown. Keep filter tolerances and pass definitions versioned. No synthetic pass demonstrates an independent real measurement.

## Annotation and segmentation

Use the canonical registered image and grid. Preserve scene masks, visible food foreground, component instance and class IDs, plate, background, ignore and occluder regions. Define separate codes for unknown ingredient, occluded region, ambiguous boundary, and ineligible image. Visible-only segmentation does not assert an amodal component behind an occluder. Where supported, pin an independent instance correspondence map across views. Teacher masks are separate proposals and carry source model, version and uncertainty. [Capture contract](../../../ai/contracts/capture.py)

1. Pin label taxonomy, definition and examples for each class/group. Record job, annotator and reviewer aliases, image hash, transform, resolution, overlay and allowed formats.
2. Annotate visible food and components, preserving overlap/occlusion and confidence/ambiguity. Double-label a preselected stratified subset with comparable examples of hard edges, shiny food and small or mixed components. Keep annotators blind to evaluator results and prior labels during agreement measurement.
3. Record component agreement and per-class overlap (e.g., IoU/Dice), boundary/instance disagreement and ignored pixels. Adjudicate disputes without deleting originals. Pin prior and replacement artifacts, reviewer, reason, affected region and classification. Preserve unresolvable disagreements as masked.
4. Compare visible instance consistency across views within verified registrations. Flag drift or mismatched identity. Preserve both the original label and reviewed correction as immutable artifacts. Keep reference and training eligibility per region and purpose. [Human correction and evidence](../../../ai/contracts/evidence.py)

## Data QA and disposition

| Check | Evidence before eligibility |
| --- | --- |
| Rights/consent/identity | Approved source and operation, pseudonymous IDs, correct scope, complete lineage and permitted data paths. Hold conflicting or missing records. |
| File and schema | Digest, size, format, finite values, version, grid, frame IDs, units and foreign keys. Archive safe paths, no executable content or active external links. |
| Exposures, geometry and labels | Inspect blur, clipping, repeat pose, overlap, drift, reprojection, depth alignment, missing faces, topology and mask registration using pre-approved limits. Keep unsupported units and inferred surfaces distinct. |
| Reference integrity | Traceable calibration, repeatability/uncertainty, matching food state and independent measurements. Review partial eligibility and record missing targets explicitly. |
| Split and evidence | Compare ancestry, overlap and duplicates across project/external datasets and every derivative. Confirm attempt/cost completeness, matching participant scope, and recoverable manifests. |

Use draft disposition labels eligible, limited, rejected or quarantined in the review record. The custodian controls later ingest. Review outcomes may narrow a file's eligible task, mask an attribute or require an independently reviewed superseding revision. Report failure rates separately from quality on surviving cases. Retain withdrawn or held metadata only as permitted by the rights and retention decision. [Rights and lineage](RIGHTS-AND-LINEAGE.md)
