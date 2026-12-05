# Stage 14 local authored-fixture pipeline

CR-018 authorizes this bounded implementation for authored fixtures. The existing plan still governs operational releases. The implementation uses the scoped backend artifact store, SQLite transactions, research archive and RDLS registry, with the existing CPU and browser locks. It does not open real-data, protected-evaluation or Blender execution paths. [Authorization](https://github.com/Ayham823/MenuAR-AI/issues/180) · [Execution plan](../../00-project/stage-14/README.md) · [Readiness releases](../../00-project/stage-14/GOVERNANCE-AND-HANDOFF.md#operational-release-sequence)

## Run the fixture

Use an isolated checkout pinned to one commit and the approved locked Python 3.12 CPU environment. Keep that checkout and its environment unchanged for the duration of the command. Choose a fresh private demo destination under an existing directory. The demo initializes a separate local store with an in-memory operator credential, generates the input, ingests and replays it, and verifies a canonical backup into a fresh restore root. It prints report pins and resource measurements. It retains the input, work store, backup and restored store as evidence.

```text
uv sync --locked
uv lock --check
uv run --locked --no-sync python -c "from pathlib import Path; Path('.local').mkdir(exist_ok=True)"
uv run --locked --no-sync python -m backend.dataset_cli sources
uv run --locked --no-sync python -m backend.dataset_cli demo .local/stage14-demo
uv run --locked --no-sync python -m unittest discover -s tests -p "test_stage14*.py" -v
```

For a provisioned private research development store, set `MENUAR_ACCESS_TOKEN` using locally approved credential handling. Replace `SCOPE_ID` with its existing scope. The operator may publish; a scoped research reader may report. The generator writes a fresh directory. Choose a fresh directory for each subsequent fixture or append a version with `--revision 2 --parent ARTIFACT_ID SHA256` from the previous local manifest. The root and proposed seed/split values are explicit. A revision retains the prior validation allocation policy and the original groups' partition assignments.

```text
uv run --locked --no-sync python -m backend.dataset_cli generate .local/stage14-input planes --scope SCOPE_ID --seed 17
uv run --locked --no-sync python -m backend.dataset_cli ingest .local/stage14-input --root .local/research-store --scope SCOPE_ID
uv run --locked --no-sync python -m backend.dataset_cli report planes 1 --root .local/research-store --scope SCOPE_ID --samples
```

The source directory contains `batch.json` and SHA-256-named PNM files. The index is a canonical versioned research envelope. Operator authorization precedes local reads. The pipeline checks index scope, registered adapter and release, then verifies exact lengths, digests and the authored recipe. The recipe yields four authored raster views across two synthetic families. The fixture exercises media validation, camera contracts, and a within-view quantized width compared with a known authored width. Renderer output and real evidence require separate adapters and validation profiles.

## Fixture geometry boundary

`pnm-planes-v1` is a non-reprojective authored fixture. Its view-1 mask shifts one pixel to the right, independently of its +0.01 m camera-X translation. For a fixed point with the declared rotation, the pinhole model instead predicts a left shift of about 0.50 px at 0.40 m or 0.31 px at 0.65 m. The fixture qualifies grid linkage, handedness, unit conversion, mask/validity and scalar evidence plumbing. It supplies no cross-view reprojection, pose accuracy, calibration accuracy, physical measurement or reconstruction ground truth. The original bytes and portable content identity are preserved.

## Architecture and evidence

| Responsibility | Implemented behavior |
| --- | --- |
| Source registry and adapter | Registry reuses the Stage 13 receipt locations for external candidates. Their operational status is pending. The only installed adapter reconstructs the exact `pnm-planes-v1` recipe and verifies byte-for-byte equality after checksum validation. [Source contracts](../../../training/dataset_ingest.py) · [Stage 13 receipts](../stage-13/SOURCE-RECEIPTS.md) |
| Media and normalization | Check strict binary P6 RGB, P5 foreground/validity and 16-bit big-endian P5 camera-Z depth in millimetres. Require aligned image and pose grids, binary masks, zero depth exactly for invalid pixels and valid depth on foreground. Reference pins use canonical camera, depth and mask contracts. Emit a half-open foreground box, class/state metadata in the mask contract, coverage, clipping, luma, edge and metric depth summaries. Bounded quality flags prioritize later review. [Media validators](../../../training/dataset_media.py) |
| Grouping and duplicate screening | Join identical RGB hashes, declared families, stable sample IDs and perceptual matches into transitive components. The authored fixture uses a 64-bit luminance difference hash with Hamming distance at most four. Version-specific seeded allocation keeps components together across Train and Validation. Historical assignments pin new components, and a bridge that joins both assignments fails. Exact and near counts include pairs involving current material against available history. [Split implementation](../../../training/dataset_split.py) |
| Publication and training bridge | Use one writer transaction for immutable media, normalized sample evidence, source and target bundles, dataset revision and registry bindings. Pin input checksum, source, code, locks, partition settings and earlier revision. New revisions have an immutable lineage binding to the version manifest. Each RDLS pair includes the authored input digest and exact normalized sample pin in its pairing digest, binding the specific media, calibration, measurement and dataset revision. The pipeline publishes fixture eligibility only. It runs no learner, produces no T4 gain labels and makes no physical reference claim. [Backend pipeline](../../../backend/dataset_pipeline.py) · [RDLS integration](../../../training/rdls.py) |
| Reproducibility and resources | Compare `portable_content_sha256` for the same logical sample evidence across separate roots. Local artifact IDs and their version pins remain scoped, and backup restoration preserves them. Report bytes, elapsed and process CPU time, traced Python peak allocation and platform. Traced allocation is distinct from process RSS, VRAM and host capacity. |
| Blender interface | `BlenderJob` and `BlenderRenderer` describe scene/profile/asset pins, unique calibrated cameras, disclosed versus held split, depth convention, job seed and limits, plus result and diagnostic pins. They provide no queue, installed Blender integration, execution or scene transfer. [Job specification](../../../training/blender_jobs.py) · [Future generation plan](BLENDER-GENERATION.md) |

## Inspection and recovery evidence

Before issuing a report, the verifier follows each registered revision back to its parent and regenerates the authored descriptors. It downloads the pinned media and checks their roles, sizes, digests and scoped bindings. It re-derives normalization, partitions, summary statistics and portable content identity. It then verifies the exact RDLS dataset ID, revision, parent, rows, source, observation, reference and re-derived target values. The detailed report includes these target values. Digest equality certifies bytes. Correspondence also requires the semantic checks above.

Older immutable receipts have sample-ID pairing. Inspection labels them `legacy_sample_id` and rechecks their reconstructible evidence without granting the new exact normalized-sample binding retroactively. New revisions are labeled `exact_normalized_sample` and identify legacy ancestors. The demo verifies the same evidence after an empty-root restore. After other approved restores, run `report` for each accepted dataset and revision before reuse. Generic storage recovery reconciles bytes and registered rows. The Stage 14 report provides the separate semantic check.

## Runtime identity

The CLI checks the selected Git commit, runtime paths and lock files before execution. It checks index entries for flags that could hide local changes, hashes the committed locks at the selected revision and verifies working lock bytes with checkout line-ending normalization. Ingestion and replay recheck inside the authenticated transaction before it can commit. The CLI checks again before printing a successful receipt, including after the demo's restore and semantic inspection. A precommit mismatch rolls back visible metadata. If the final check fails after a commit, the CLI withholds a success receipt. Keep evidence and use a verified stable checkout to inspect the resulting state before retrying.

These checks sample the checkout state and assume exclusive operational control of the checkout and its parent paths. A temporary switch away and back between observations remains outside their detection boundary. The checked lock identities identify dependency specifications. Use `uv sync --locked` for the approved installation.

## Failure, recovery and open limits

- The input envelope limit is 64 KiB, each media file is at most 256 KiB, the declared unique payload is at most 4 MiB, the media grid is at most 256×256, and the format permits at most 16 samples and eight revisions per dataset. Canonical artifact and store quotas still apply. The current authored recipe is smaller than these ceilings. Use a protected local source directory and trusted local filesystem parents. The release has no archive decoder, network I/O, durable job queue or quota scheduler.
- Invalid inputs leave a bounded diagnostic and preserve the source in place. A failed publication rolls back visible metadata and may leave orphan blobs or staging files. Each notice is at most 4 KiB. Notice and orphan counts can grow without a retention, size or rate quota. Committed-store quotas exclude them. Monitor the staging and quarantine byte/count totals and free space, pause jobs at the approved local budget, and disposition preserved evidence under the existing custody policy. [Storage and access](STORAGE-AND-SECURITY.md)
- Quarantine notices are written outside the database transaction. The recovery write lock coordinates canonical artifact publication, while a concurrently written notice can race staging reconciliation. Pause intake and other writers on that root before running the existing `backend.admin recover`. Check its counters and then inspect the restored or recovered versions. Retry an intact input on the same verified code and locks. Changed content at an occupied identity needs a new revision.
- The hash heuristic can overgroup or miss visual duplicates. A future corpus needs calibrated thresholds, ancestry-aware manual adjudication, perceptual/geometry checks across combined datasets and pretraining overlap review. Present checks cover one dataset's bounded revision lineage. Locked Test allocation and access are excluded.
- External source-specific grants, new media/metadata adapters, real annotation classes, independent physical measurement and Blender release gates remain open. The engine and scientific gates, CR-017 physical-device acceptance, GitHub protection, Windows patch eligibility, native Linux restoration, independent backup/witness and restricted weights remain open. Stage 15 still requires separate authorization. [Governance and handoff](../../00-project/stage-14/GOVERNANCE-AND-HANDOFF.md) · [CR-017 verification](../../00-project/cr-017/VERIFICATION.md)

The [external subset intake](EXTERNAL-DATASETS.md) uses a separate development binding in the same scoped registry. The authored PNM and Blender fixture tools retain their original profiles and evidence.
