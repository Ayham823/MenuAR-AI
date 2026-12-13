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

The existing Ubuntu WSL2 guest passed a read-only bubblewrap probe for absent host mounts and Windows interop, loopback-only networking, and read-only root with bounded scratch inside the worker namespace. Its current cgroup exposed six CPU slots and unlimited memory and swap. Execution requires a separately approved, verified host. [WSL configuration reference](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)

### P03 authored sparse reconstruction

`ai.multiview` uses the locked CPU Torch runtime, the E02 camera frames and intrinsics, and existing sparse-point lineage. It matches bounded grayscale patches, estimates a calibrated two-view pose, triangulates and rejects geometrically inconsistent points, and registers one additional calibrated image against existing tracks. Updated points retain all three original and calibration pins. P03 uses a one-baseline scene gauge. Real images, real-world measurements, and adaptive capture require separate evidence. The patch matcher assumes rectified, consistently oriented images with modest viewpoint and appearance changes.

~~~sh
uv run --locked --no-sync python -m ai.multiview_fixture .local/p03-authored
~~~

Create the parent directory first and use a fresh output path. The fixture produces three authored PNGs, two PLY clouds, a visual report and independent analytic error measurements with file digests.

Focused checks use authored GLB bytes, fixture pose observations, and a test double at the offline inference boundary.

~~~sh
uv run --locked --no-sync python -m unittest discover -s tests -p 'test_p02.py' -v
~~~
