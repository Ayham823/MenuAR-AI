# P02 comparator and posed sparse geometry

P02 stacks on draft PR #190. The existing Research & AI grant protects comparator receipts and the original image and GLB pair. The TripoSR worker adapts the pinned CPU runner from [PR #133](https://github.com/Ayham823/MenuAR-AI/pull/133) and isolated process pattern from [PR #137](https://github.com/Ayham823/MenuAR-AI/pull/137). It creates one durable claim per release digest in the canonical store. It validates indexed triangles, finite positions, digests and measured counts before storing a GLB. TripoSR serves as a single-view comparator in model coordinates.

## Local operations

[The owner release request](https://github.com/Ayham823/MenuAR-AI/issues/189#issuecomment-7674513221) separates runtime readback, one comparator invocation and independent multiview capture. Store external documents and weights in the approved private runtime root. The independently supplied approval digests and existing scope credential are loaded from the local vault.

~~~sh
uv run --locked --no-sync python -m backend.triposr_comparator runtime-approval.json /private/approved-runtime --qualify-only
uv run --locked --no-sync python -m backend.triposr_comparator inference-release.json /private/approved-runtime
~~~

Use `MENUAR_TRIPOSR_RUNTIME_APPROVED_SHA256` for readback and `MENUAR_TRIPOSR_APPROVED_SHA256` for inference. The latter additionally requires a matching Research & AI development operator and previously ingested capture. The machine, scope, original image, release interval, runtime, model rights, source rights and runner must match the recorded approval. Open the job link `/ai/studio/comparators/{job_id}` on the existing authorized loopback research workspace to inspect the original and rotate the model. An expired view or missing scope yields no artifact.

The runtime manifest pins each sealed file, optional dependency lock, exact upstream source, original weights/configuration and the installed `bwrap` binary. Admission requires Linux x86-64 and the owner-nominated host in an existing cgroup-v2 memory pool at or below 4 GiB, swap disabled, and at most four effective CPU slots. The worker mounts only prescribed system/runtime/input paths, uses a fresh network namespace and bounded scratch/output, and has a 300 s parent deadline. Runtime readback does not install tools, start the worker or qualify any untested host. [bubblewrap options](https://github.com/containers/bubblewrap/blob/main/bubblewrap.c) · [Linux cgroup v2](https://github.com/torvalds/linux/blob/master/Documentation/admin-guide/cgroup-v2.rst)

### Output cap and interrupted attempts

An inference release defaults to a 1 MiB GLB. With separate approval for a larger output, set `MENUAR_COMPARATOR_OUTPUT_SCOPE` to the exact released research scope and `MENUAR_COMPARATOR_OUTPUT_BYTES` to the approved ceiling, at most 16777216. Set `max_output_bytes` to the released size in the pinned inference packet. Configure the same scope and cap in the CLI and loopback Research & AI service. A mismatch stops the CLI before it consumes the release. Generic uploads keep their existing limits. Synthetic backup rejects private comparator claims.

If the worker exits with an error or receives a keyboard interrupt the job records a terminal failure. After a hard stop the committed claim remains visible. When the worker deadline and the 120-second finalization grace have elapsed, the job shows that recovery is required. The existing operator can close the attempt using the same local vault credential. Recovery creates a terminal failure, publishes no GLB and keeps the approval consumed. The first terminal transaction wins if recovery and a late result race.

~~~sh
uv run --locked --no-sync python -m backend.triposr_comparator --recover-job JOB_ID --scope SCOPE_ID
~~~

The earlier Ubuntu WSL2 read-only bubblewrap probe reported absent host mounts and interop, loopback-only networking, and a read-only root with bounded scratch. On 13 December 2026 the approved qualification stopped in the temporary user service at missing `cpuset.cpus.effective`. It did not establish the combined memory, swap, CPU, deadline or isolation controls. Cleanup verified no remaining probe units, transient files or cgroups. Execution requires a separately approved, verified host. [WSL configuration reference](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)

After separate approval of the control-only WSL2 scope, run the authored probe from Windows PowerShell. It uses a transient user service and checks cgroup readback, the isolated namespace, and a separate short watchdog exercise. The existing inference host gate still requires a separately released runtime and host. [systemd resource controls](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control)

~~~powershell
Get-Content -LiteralPath scripts/wsl2_control_probe.py -Raw |
  wsl.exe --distribution Ubuntu --cd / --exec /usr/bin/python3 -I - --approved-control-only
~~~

### P03 authored sparse reconstruction

`ai.multiview` uses the locked CPU Torch runtime, the E02 camera frames and intrinsics, and existing sparse-point lineage. It matches bounded grayscale patches, estimates a calibrated two-view pose, triangulates and rejects geometrically inconsistent points, and registers one additional calibrated image against existing tracks. Updated points retain all three original and calibration pins. P03 uses a one-baseline scene gauge. Real images, real-world measurements, and adaptive capture require separate evidence. The patch matcher assumes rectified, consistently oriented images with modest viewpoint and appearance changes.

~~~sh
uv run --locked --no-sync python -m ai.multiview_fixture .local/p03-authored
~~~

Create the parent directory first and use a fresh output path. The fixture produces three authored PNGs, two PLY clouds, a visual report and independent analytic error measurements with file digests.

### Incremental private study

`uv run --locked --no-sync python -m backend.spatial_study_demo` starts a loopback Research & AI authored study. Open the printed origin plus study path. Supply a fresh directory argument to retain the local study store. To run the browser checks locally, use `npm --prefix frontend test` with the locked Python environment active or its interpreter set in `MENUAR_TEST_PYTHON`.

For released food, `uv run --locked --no-sync python -m backend.spatial_study path/to/reviewed-release.json` reads an exact SHA-256 in `MENUAR_P03_APPROVED_SHA256` and the existing scope operator credential from the local vault. The release binds 4–8 ordered originals and their rectified pinhole calibration. Use an RGB8 or grayscale8 PNG with verified calibration, or release a specifically pinned rectified PNG derivative alongside its original. The study records accepted revisions, rejected views, source pins and estimated camera poses. Gauge and physical scale remain distinct.

For authorized uncalibrated JPEGs, open **AI Studio → Check two food photos** in the normal local workspace. Choose two JPEGs and screen the overlap before adding another view. The summary can be saved locally without rerunning feature matching. Pixels and summaries remain subject to the applicable private handling and transfer decisions. The two-view screen records image measurements and provisional image-space correspondence. A calibrated P03 release is still required for camera reconstruction.

An initial reconstruction from exactly two views uses a separately approved packet with schema ID `menuar.p03.pair-preview-release.v1` and the same scope, rights receipt, calibrated image pins and approval SHA-256. It produces one development revision with unknown physical scale. The ordinary study schema still requires four to eight released views.

Run `uv run --locked --no-sync python -m backend.spatial_study path/to/reviewed-release.json --check-only` once the exact release and scoped inputs are in place. It checks current authorization, original and derivative digests, capture order, calibration and PNG decoding. It reports the checked image grids without reconstructing or publishing. Both commands reject repeated decoded pixels at the same dimensions and color profile, even if the files have different PNG metadata. A passing check verifies inputs and leaves registration, calibration accuracy and physical scale to their own evidence.

For the first private food study, keep the bread roll stationary and take four overlapping views with one fixed lens and resolution after capture approval. Use the calibration for that camera configuration. Any rectification, crop or resize changes the pixel grid and needs the matching intrinsics and a pinned derivative. Keep images and calibration receipts in the approved private store. After the study, compare each accepted revision with the initial pair in Research & AI. Review failed attempts, fitted pixel reprojection error and projected sparse support alongside the source images and estimated camera positions.

The locked CPU matcher supports bounded patch rotations, scales and exposure differences. Consider a separately qualified [SIFT](https://docs.opencv.org/4.x/da/df5/tutorial_py_sift_intro.html) profile for stronger scale or rotation changes and [ORB](https://docs.opencv.org/4.x/d1/d89/tutorial_py_orb.html) as a lower-cost comparator. Performance on calibrated food remains pending. The next-view heuristic ranks six candidate poses by angular gap, weak tracks and visible sparse support. It leaves full FA-MONBV utility and unseen surfaces unknown.

Focused checks use authored GLB bytes, fixture pose observations, and a test double at the offline inference boundary.

~~~sh
uv run --locked --no-sync python -m unittest discover -s tests -p 'test_p02.py' -v
~~~
