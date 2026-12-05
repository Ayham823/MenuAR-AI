# Stage 14 Blender geometric pilot

The owner authorized a bounded authored development pilot under CR-018. The approved CPU dependency locks remain the baseline. This branch provides a separate Blender worker for installed Blender 4.5 LTS. [Owner authorization](https://github.com/Ayham823/MenuAR-AI/issues/180#issuecomment-7423396236) Ã‚Â· [Stage 14 implementation](IMPLEMENTATION.md)

## Execution status

The earlier audit found no installed Blender. The owner subsequently approved only the official Windows x64 portable Blender 4.5.17 archive. The official checksum for the 398,351,060-byte ZIP is `282b9bfc14065d6341c0d70d83992f80bde09d99e0099bff260c94bbec93803d`. The local verified executable digest is `069aa91b6ecd38a3ff3c817ffb342f75dace53c757634c659e05b0349469c2d1`. The approval receipt and attempt ledger live in the private tools folder. Refer to PR #183 for the actual pilot outcome and measurements, and distinguish those records from the earlier analytic planning outputs. [Portable runtime approval](https://github.com/Ayham823/MenuAR-AI/pull/183#issuecomment-7425269545) Â· [Official checksum manifest](https://download.blender.org/release/Blender4.5/blender-4.5.17.sha256)

## Run on an approved host

Use one isolated stable checkout, the existing locked CPU environment, and a private writable local destination. Provide a fresh destination under an existing directory for each attempt. Choose one of the two pilot commands for an authorized run. The default pilot qualifies the convex family. Use the expanded command from a zero-attempt ledger if all four families are required. It reserves room for all 32 views before creating a run root and executes the convex family first and proceeds only after its views, analytics, canonical publication, replay and restore pass. Record any follow-up render count against the approved pilot budget before retrying or expanding.

```text
uv sync --locked
uv run --locked --no-sync python -c "from pathlib import Path; Path('.local').mkdir(exist_ok=True)"
uv run --locked --no-sync python -m backend.blender_pilot audit --blender APPROVED_BLENDER_PATH
uv run --locked --no-sync python -m backend.blender_pilot plan .local/stage14-camera-plan
uv run --locked --no-sync python -m backend.blender_pilot pilot PRIVATE_TOOLS_ROOT/stage14-blender-convex --blender APPROVED_BLENDER_PATH --approval PRIVATE_TOOLS_APPROVAL_JSON
uv run --locked --no-sync python -m backend.blender_pilot pilot PRIVATE_TOOLS_ROOT/stage14-blender-four --blender APPROVED_BLENDER_PATH --approval PRIVATE_TOOLS_APPROVAL_JSON --all-families
uv run --locked --no-sync python -m unittest discover -s tests -p test_stage14_blender.py -v
```

Discovery also checks PATH and the conventional Blender 4.5 Windows installation directory when the path is omitted. The worker records the executable version and SHA-256, the worker hash, the repository and lock pins, and observed CPU device, threads, poses and projections. GPU libraries, Blender packages and host environment settings are outside this change. The pilot loads factory settings, disables automatic scripts from Blender files and uses a bounded internal worker script with an allowlisted environment. The worker opens no network connections. Host networking permissions remain an operating-system boundary. [Blender 4.5 command-line reference](https://docs.blender.org/manual/en/4.5/advanced/command_line/arguments.html)

## Scientific scope

| Family | Independently specified geometry | Analytic volume |
| --- | --- | ---: |
| Convex | Closed 0.28 Ãƒâ€” 0.18 Ãƒâ€” 0.22 m block | 0.011088 mÃ‚Â³ |
| Thin | Closed 0.38 Ãƒâ€” 0.024 Ãƒâ€” 0.26 m slab | 0.0023712 mÃ‚Â³ |
| Multiple | Two disjoint blocks with distinct instance IDs | 0.00835245 mÃ‚Â³ |
| Concave | One closed L-shaped surface formed from two touching cells | 0.00785563 mÃ‚Â³ |

The versioned authored registry defines boxes, materials, procedural texture and lights. Boundary meshes remove the internal faces between touching cells. The verifier checks opposite edge orientation, matched evaluated vertices and topology, and signed mesh volume against independently summed cell volumes. A seeded camera ring provides six disclosed and two held camera positions at 256 Ãƒâ€” 256. Camera centers, directions and lens parameters are stored using the canonical Y-up session and right/down/forward camera conventions. The worker transforms them into Blender Z-up and local Ã¢Ë†â€™Z camera coordinates.

RGB uses Cycles CPU with fixed samples and one render thread. The evaluated Blender scene is ray-cast at the same pixel centers for axial camera-Z depth in integer millimetres, a binary validity layer, one foreground semantic class and stable instance IDs. Background uses zero instance and depth. Masks represent center-ray visibility and can have hard edges where RGB is antialiased. The worker decodes the RGB8 PNG to binary PPM. The verifier checks the PNG chunks and CRCs, bounds inflation and unfiltering to the expected grid, and verifies exact byte equality with the PPM. The checked renderer reports projected anchors using Blender's camera API. Independent pinhole projection checks those anchors and the camera transform. A separate analytic box-slab calculation checks visibility and depth on 1,024 fixed pixel probes per view within 1 mm. Foreground, validity and instance labels are checked across the full grid. Meshes and measurements are authored synthetic references. These tests exercise the declared geometry and conventions and supply no physical food measurements. [Blender world-space ray casting](https://docs.blender.org/api/4.5/bpy.types.Scene.html#bpy.types.Scene.ray_cast) Ã‚Â· [Blender normalized camera projection](https://docs.blender.org/api/5.2/bpy_extras.object_utils.html#bpy_extras.object_utils.world_to_camera_view)

## Pilot outputs and custody

A successful family records immutable job and source receipts, hashes and sizes of each layer, pose/projection observations, extracted evaluated geometry, a camera SVG, and per-view wall time, sampled CPU seconds, memory, scratch and free-space readings. The family manifest is published after semantic verification of the dataset and its restored copy. Failed attempts retain their logs and partial scratch evidence. A new attempt uses a fresh root, with no overwriting or automatic deletion.

The `blender-geometry-v1` adapter accepts the in-process verified disclosed receipt. It re-derives job descriptors and validates the scoped RGB, depth, masks, instance, preview and observation bindings on ingestion and restored inspection. Each family uses its own canonical development store. The dataset exposes six disclosed rows under the development partition and publishes zero RDLS targets. The two held rasters and their manifest stay outside the dataset store in the private local family directory. The held receipt digest is recorded with the admitted cohort. On Windows the run must inherit the verified current-user-only ACL from a private parent. The pilot verifies the parent, run root, held directories and output digests before publication. Keep held files from tuning, exchange and evaluation. These held fixtures do not constitute Locked Test.

The worker runs one child at a time and polls at 100 ms for 6 GiB worker memory, 2 GiB aggregate scratch, 5 GiB minimum free space and 300 seconds per view. Retained outputs have a 1 GiB application limit. Startup requires extra disk for the planned scratch and retained allocation and 512 MiB host memory headroom above the worker limit. These are sampled process and filesystem checks, with no kernel-level memory, disk or network sandbox. Reported peaks are observations from the direct child and can miss activity between samples. The ledger registers each private run root. The 2 GiB scratch and 1 GiB retained limits apply across all registered roots, including prior failed or partial runs. The pilot checks the aggregate before creating a run root, while rendering, and before and after retention and admission. Missing registered roots and legacy attempts with no recorded root require custody review. Preserve their contents. Pause writers before canonical recovery.

The private SQLite attempt ledger reserves each attempted launch before running the worker and enforces the cumulative 32-attempt ceiling across runs using the approved tool root. It distinguishes rendered completion, successful verification, held verification and failure. Its exclusive lease coordinates the direct CPU worker. An interrupted process may leave a reserved attempt and an active lease. Preserve the ledger and require reviewed recovery before releasing a stale lease. Prior family records remain independently verifiable if a later family fails. Only a finalized pilot receipt describes completed execution, and independent acceptance remains open.

Actual evidence records executable, worker, code and lock pins, the reserved attempt nonce echoed by the worker, successful process measurements, output hashes and the scoped execution binding. The executable, worker and checkout are rechecked before rendering and publication. Oracle evidence is explicitly labeled and receives no actual execution binding. These checks assume control of the local host and do not provide cryptographic attestation against a compromised operator.

The original `pnm-planes-v1` recipe and portable identity remain in place. The CPU tests use explicitly constructed analytic and process doubles. They validate projection, layer/instance corruption checks, held-camera rejection, budget termination, first-family gating, idempotent admission and empty-root restore. Actual Blender image quality, run reproducibility, resource use and renderer compatibility still require the blocked pilot. External data, real capture, training, broader scale, Locked Test and Stage 15 remain outside this release. [CR-017 obligations](../../00-project/cr-017/VERIFICATION.md)
