# Stage 04 Python contract reference

Use [`ai/contracts`](../../../ai/contracts) and [`ai/engine.py`](../../../ai/engine.py) for the proposed in-process Python interface. The contract modules use the Python 3.12 standard library. They provide immutable data classes, constructor validation for critical invariants and artifact references. A future serialization and storage contract must map these shapes explicitly and validate untrusted input and artifact bytes.

## Binding and compatibility

Each engine has a distinct `eNN.input` and `eNN.output` schema. `Envelope` carries an explicit major/minor version. This draft implements exact `1.0` compatibility and rejects other versions before adapter invocation. Versioned translation, mixed-version deployments and deserialization are open decisions. Use `capture.image_evidence@1.0` for per-image records outside the engine call envelope.

A worker passes the selected `EngineContract`, input envelope, adapter, `EngineContext` and `ModelRegistry` to `execute`. The registry resolves an exact `ModelKey` revision. The runner checks schema/type, engine, adapter identity, implementation reference, version and compute device. Context carries a job ID and an immutable config profile/revision/manifest pin. Adapters return typed payloads, and the runner checks type and relationship to the request before assigning the output envelope. Dependency loading and policy authorization belong to the caller.

| ID | Request → response | Compatibility commitments |
| --- | --- | --- |
| E01 | `CaptureEvent` → `CaptureScreen` | Immutable original with UTC timestamp, grid, session/image ID and ordered submission. E01 accepts for screening only. Preprocessing, masks and admission checks carry sources or unavailable reasons. The check artifact can record blur, lighting and redundancy for both outcomes. |
| E02 | `SpatialInput` → `SpatialResult` | Requires E01 screen admission and a named session frame. Earlier accepted view metadata provides multiview context. Final spatial acceptance needs intrinsics and pose. Rejection retains reason and any usable partial observations. Results must tie to the original or explicitly registered processed image. |
| E03 | `ReconstructionInput` → `ReconstructionUpdate` | Requires E02 acceptance, matching frame and a previously unapplied image. An update appends exactly that image, increments one revision and supplies a new checkpoint ref. A collecting checkpoint can advance without preview. A preview requires geometry and a reference to the applied completeness criteria. |
| E04 | `MetricInput` → `MetricAssessment` | Input references and the committed candidate state govern assessment. Dimensions are ordered length, width and height in metres. Volume uses cubic metres. Learned, calibrated depth and known reference sources remain explicit, and verified scale requires independent supporting evidence plus consistency and confidence. |
| E05 | `QualityInput` → `QualityReport` | Metric and reconstruction refer to the same state. Geometry, scale, texture, semantic, camera, observation and model confidence each carry observations. Coverage, component checks, calibration, support regions and OOD state preserve provenance. |
| E06 | `DecisionInput` → `DecisionOutput` | Score only supplied views. Keep separate geometry, scale, texture, coverage and semantic gains plus capture cost. Cost is nonnegative and subtractive under the pinned utility policy. Known utility requires all six terms. Decisions include reason, confidence, evidence, ranked views, policy revision and alternatives. |
| E07 | `FinalizationInput` → `MeshManifest` | Bind geometry and materials to the qualified preview snapshot and completion evidence. Record PBR definition, textures, UV layout, color calibration, region lineage and export validation or its absence. |
| E08 | `MeshManifest` → `ARManifest` | Bind target, format, asset digest, axis and unit conversion, fallback and device evidence to the same mesh. Supply Web 3D fallback. Quick Look uses USDZ. WebXR and Scene Viewer use GLB/glTF. True-scale evidence requires a passed check for the exact target, asset and device profile. |

FA-MONBV gain and cost definitions, calibration, normalization and weights belong to the policy manifest. Gain estimates may be negative. This boundary preserves values and provenance while leaving the scoring algorithm and criteria open. An action refers to the specific capture assessment. A complete stop is a capture decision that requires an accepted preview and policy evidence. A budget stop yields an incomplete outcome. See the [comparison matrices](../../01-research/stage-03/COMPARISON-MATRICES.md) for later policy comparisons.

## Coordinate, depth and metric conventions

| Field | Draft convention |
| --- | --- |
| Image grid | Origin at the centre of the top-left pixel. Increasing u moves right and increasing v moves down. Focal lengths and principal points use pixels. V1 pinhole projection uses a rectified image. Supply the exact calibration and preprocessing transform behind its registered grid. |
| Camera frame | Right-handed, +X right, +Y down and +Z forward. Depth inputs declare camera Z or ray range. Supply a registration to the specific RGB artifact, matching calibration grid, length unit and validity mask. |
| Session frame | Right-handed, +Y up. +X and +Z follow the recorded session origin and orientation. A frame has an ID and uses metres or explicitly unscaled scene units. Normalize external conventions at the adapter boundary and preserve transform provenance. |
| Extrinsics | Row-major proper 3×3 rotation applied to a column point, followed by translation. `p_session = R_camera_to_session · p_camera + t`. Rotation must be orthonormal with determinant +1. Camera and session share units for a rigid transform. Reflections and implicit scaling are invalid. |
| Unprojection | For camera Z, use `X=(u-cx)Z/fx` and `Y=(v-cy)Z/fy`. For ray range normalize that camera ray first. Convert length units before applying the pose and exclude masked or invalid samples. |
| Capture angle | When a target origin is supported, record azimuth from session +Z toward +X and elevation toward +Y in degrees, using the ray from target to camera. Record unknown when the origin or pose lacks support. |
| Metric values | mm/cm/m convert explicitly. Scene units require a separate positive scale factor with provenance. Metric-native coordinates use a recorded scale of one where the declared source supports it. Comparing measurements, sampled depth and reconstruction requires registration to the same frame and revision. |
| Export | Store the transform to each target's axes and physical-unit metadata with the exported artifact. A unit conversion or accepted asset structure alone does not establish physical scale. A verified metric snapshot, validation report and device-specific placement/scale/drift evidence are required for a true-scale claim. |

The rotation tolerance in the code checks numerical representation. It supplies no reconstruction, measurement or AR performance threshold.

## Provenance, incomplete states and errors

- `Observation[T]` distinguishes **measured** (direct evidence from an instrument or reference), **estimated** (algorithmic result from available evidence), **inferred** (proposed support beyond direct observation), and **unknown** (no value with a reason). A known observation has a method and source refs. `RegionEvidence` describes image support separately. Unknown observations carry no numeric substitute.
- `Evidence[T]` distinguishes records that are available, unavailable, inapplicable or failed. An unavailable field carries a reason and no value. Required available fields depend on phase and outcome. Preserve the attempted stage and reason even when a rejection precedes calibration.
- `ImageEvidence` carries original via the capture event, preprocessed image, masks, camera intrinsics/pose/angle/depth and calibration, before/after reconstruction, dimensions/scale and confidence, coverage/quality/materials, region support, action and reason, resource observations, corrections and outcome. Run lineage pins job/attempt, code, environment, config, model implementations/weights, dataset version/split and experiment ID. Accepted successful records need spatial evidence and before/after states. Rejections or failures cannot advance the committed state.
- Incomplete capture, failed jobs, missing metrics, unsupported regions and out-of-distribution flags are explicit conditions. Human corrections carry actor, reason, previous and replacement refs. Publishing or replacing any artifact requires review and policy outside these data classes.
- Constructors raise `ContractError` on contract violations. Version or declared adapter mismatch yields `CompatibilityError` before execution. `EngineExecutionError` carries job, engine, code and retryability, and preserves the adapter exception cause for protected diagnostics. An unexpected or invalid-adapter output is nonretryable by default. Rejections are valid capture outcomes.

See [architecture](ARCHITECTURE.md) for job and recovery behavior and [Stage 04 verification](../../00-project/stage-04/VERIFICATION.md) for exercised cases.
