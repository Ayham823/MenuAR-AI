# Multi-device architecture and development guide

Git owns source revisions and reviewed manifests. Each authorized device has a local canonical store, its own SQLite writer, scoped credentials and an isolated environment. An operator-approved transport packet carries immutable data and provenance among independent stores. No live SQLite database, sidecar, checkout, environment, or browser preview is shared. Adding a device repeats onboarding without changing the topology or a configured device count.

1. Confirm the person, device, scope, patch eligibility and rights. Record its [capability profile](DEVICE-PROFILES.md) and select a supported CPU baseline. Use separately provisioned Git and MenuAR credentials in the approved vault.
2. Clone the private repository independently and verify the accepted commit and both lock hashes. Use a task branch assigned to one writer. Build the locked environment and run the [development gates](DEVELOPMENT.md).
3. Allocate a new local MENUAR_DATA_DIR for development, with separate ignored scratch, output, and inbox directories. Initialize and provision the research grant with the canonical operator workflow. Keep the database and the local blob store on the same local device.
4. Publish code through the PR workflow. Hand off data through the [exchange protocol](EXCHANGE.md) with separately authenticated approval. Each device checks digests, retains immutable receipts, and resolves conflicts through the owner or custodian.
5. For a task handoff, stop writes on the first checkout, push the reviewed branch head, supply the head and manifest receipt to the new writer, then fetch in the second checkout. Resolve code conflicts through Git and data conflicts by issuing a separately reviewed immutable version.

## Later shared infrastructure

A future private blob service may store immutable digest-addressed content and issue scoped, expiring access to approved objects. Publish and verify blobs before registering a versioned manifest. Keep stable project registry IDs and lineage in the current model, config, dataset, and experiment contracts. A later central experiment view can index append-only attempts and approvals, subject to its audience and purpose. It must keep research evidence separate from the Control projection and from Locked Test custody.

Future distributed workers can claim authorized jobs through an approved service, use local scratch, and publish pinned completion or failure receipts with idempotency and a single publication owner. Reconcile exact attempt and parent IDs on reconnect. Shared database technology, worker isolation, identity federation, quotas, and infrastructure selection require later review. The present implementation is a local transport, uses the existing registry and store, and adds no fleet service.
