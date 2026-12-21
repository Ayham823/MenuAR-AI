# DEV-03 local data catalog

Run from the checkout with the locked Python environment. Set MENUAR_DATA to the
private data root for this workstation. The default is .local/menuar-data.

    python -m scripts.sync_data --verify-local
    python -m scripts.data_catalog
    python -m scripts.data_catalog --source project=C:/private/results --source previews=C:/private/previews
    docker compose exec -T workspace python -m scripts.data_catalog --output /data/catalog

Use stable labels and give only trusted, static, private source directories.
The Docker example reads /deliveries and writes its index in the named volume.
The volume and Windows workspace have independent databases and login identities.
Inspect the printed file with a read-only SQLite client. Never publish it or raw
paths. No automatic selection, cleanup, deletion or synchronization occurs.

## Authority and storage

| Category | Owner and location |
| --- | --- |
| Original and processed images | Authorized capture store and explicitly selected source roots. Ambiguous images remain image-unresolved. |
| Datasets and weights | Approved dataset manifests and separately authorized model custody. Review rights before use. A matching digest does not grant permission. |
| Experiments, metrics and results | Original run records and the reviewed evaluation ledger. Keep failed attempts. |
| 3D | GLB, USDZ and companion files in versioned restores or explicit legacy roots. |
| Metadata | Private recovery receipts and registry. The catalog is a derived index. |
| Backups | Separate private snapshots plus pinned inbox archives. Keep an independent offline copy. |
| Cache | Disposable derived files. Never treat a cache as the sole copy. |
| Runtime | Local workspace SQLite, blobs and identity. Preserve the device store separately. Never exchange a live database. |

Keep the existing physical layout. Sources in recovered/VERSION require payload,
SHA256SUMS.txt and wsl-recovery-receipt.csv. For an earlier SQLite copy error,
a matching successful wsl-sqlite-verification.csv entry is required as well.
The checks detect drift against local receipts. Authenticate the receipts
independently before trusting a new device. Run the pinned inbox comparison
separately for restored/VERSION. Files marked observed have no independent
content assertion. Explicit sources are recursive. Do not select a home folder,
credentials, the index directory or a live database tree.

## Identity, verification and recovery

Schema v2 is rebuilt from scratch under a fresh name on a hard-link capable
filesystem (NTFS or Linux). Existing databases are never migrated in place.
Use a new build for a new schema. Recheck the old and new row counts and IDs
before using the new file. Keep original receipts and delivery versions.
Data IDs hash the label and relative path separated by NUL. Artifact IDs
identify bytes by SHA-256 across locations. File birth time, when available,
is local copy time. Unknown rights and dates are intentionally unresolved.
Job links use a verified database plus matching job directory. A job is not a
research experiment. Explicit experiment and run IDs stay distinct from AI
levels. Level links require an exact ledger source. Digest references can
include configs and restricted weights outside the inventory.

    SELECT category, availability, count(*) FROM assets GROUP BY 1,2;
    SELECT * FROM gaps;
    SELECT * FROM duplicates;
    SELECT * FROM databases;
    SELECT * FROM unresolved;
    SELECT path, target FROM assets JOIN relationships USING(data_id) WHERE kind='job';

A nonzero exit signals an incomplete audit or an error. Preserve all files on
mismatch and restore into a separate location. Live-excluded means a database
was not opened. Inventory gaps cannot establish that a whole absent collection
ever existed. Compare with previous snapshots and the pinned delivery list.
The private Windows runtime needs an independent SQLite online backup and
matching committed blobs, plus separately protected device identity. Use the
existing Stage 08 rehearsal for authored fixtures only. Rebuilding this catalog
cannot recover runtime state. Do not promote a delivery until the second-device
receipt and project release requirements are satisfied.

DEV-04 may consume content IDs, pinned versions and manifests after approval.
This step does not configure DVC or write to Drive.

## Reconciliation

Rebuild beside v1, then compare data IDs, paths, sizes and hashes. The private
views below keep one row per occurrence. A representative is a stable grouping
key for the same inventory. It never grants permission to discard other paths.

    SELECT * FROM duplicate_members ORDER BY sha256, location, path;
    SELECT evidence, kind, count(*) FROM digest_review GROUP BY 1,2;
    SELECT * FROM level_sources;
    SELECT * FROM declarations;

The unresolved view retains raw digest targets without local file bytes.
Use digest_review to distinguish metadata from missing bytes. The sequence
listing follows scripts.compare_sequence and the sorted input array follows
scripts.surface. Verified metadata does not prove original media availability.
The view also captures named hashes in dictionaries. A new count can include
previously unindexed masks and video references.

Image roles describe the local layout. Unknown authorship stays unknown.
A license declaration is associated only by matching digest inside one verified
recovery collection. Conflicts remain unknown. Declarations are not clearances.
Declared level links are claims from packages. Verify each GLB and USDZ against
the package separately before using it. The authoritative research ledger
uses full IDs. Numeric prefixes alone can collide across branches.
