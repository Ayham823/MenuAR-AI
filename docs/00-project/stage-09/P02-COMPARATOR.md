# P02 comparator and posed sparse geometry

P02 stacks on draft PR #190. The existing Research & AI grant protects comparator receipts and the original image / GLB pair. The TripoSR worker adapts the pinned CPU runner from [PR #133](https://github.com/Ayham823/MenuAR-AI/pull/133) and isolated process pattern from [PR #137](https://github.com/Ayham823/MenuAR-AI/pull/137). It creates a private comparator job, with one durable claim per release digest in its canonical store. It validates actual indexed triangles, finite positions, provenance digests and measured counts before storing a GLB. A store can impose a lower limit than the 16 MiB worker ceiling. The existing default store limit is 1 MiB. Single-view comparator output does not advance a multiview revision, establish physical scale or qualify scientific results.

## Local operations

[The owner release request](https://github.com/Ayham823/MenuAR-AI/issues/189#issuecomment-7674513221) separates runtime readback, one comparator invocation and independent multiview capture. Store external documents and weights in the approved private runtime root. The independently supplied approval digests and existing scope credential are loaded from the local vault.

~~~sh
uv run --locked --no-sync python -m backend.triposr_comparator runtime-approval.json /private/approved-runtime --qualify-only
uv run --locked --no-sync python -m backend.triposr_comparator inference-release.json /private/approved-runtime
~~~

Use `MENUAR_TRIPOSR_RUNTIME_APPROVED_SHA256` for readback and `MENUAR_TRIPOSR_APPROVED_SHA256` for inference. The latter additionally requires a matching Research & AI development operator and previously ingested capture. The machine, scope, original image, release interval, runtime, model rights, source rights and runner must match the recorded approval. Open the job link `/ai/studio/comparators/{job_id}` on the existing authorized loopback research workspace to inspect the original and rotate the model. An expired view or missing scope yields no artifact.

The runtime manifest pins each sealed file, optional dependency lock, exact upstream source, original weights/configuration and the installed `bwrap` binary. Admission requires Linux x86-64 and the owner-nominated host in an existing cgroup-v2 memory pool at or below 4 GiB, swap disabled, and at most four effective CPU slots. The worker mounts only prescribed system/runtime/input paths, uses a fresh network namespace and bounded scratch/output, and has a 300 s parent deadline. Runtime readback does not install tools, start the worker or qualify any untested host. [bubblewrap options](https://github.com/containers/bubblewrap/blob/main/bubblewrap.c) · [Linux cgroup v2](https://github.com/torvalds/linux/blob/master/Documentation/admin-guide/cgroup-v2.rst)

The separate `ai.sparse_geometry.triangulate` function takes distinct accepted E02 camera observations and matched pixels. It refines a two-view point with a third match and returns per-view reprojection errors and source/calibration references. It rejects weak ray geometry and inconsistent matches. Feature detection, unknown pose recovery, incremental result publication and adaptive capture remain separate work once real views and a calibrated spatial provider are released.

Focused checks use authored GLB bytes, fixture pose observations, and a test double at the offline inference boundary.

~~~sh
uv run --locked --no-sync python -m unittest discover -s tests -p 'test_p02.py' -v
~~~
