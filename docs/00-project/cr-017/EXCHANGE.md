# Artifact exchange protocol and authorization review

CR-017 v1 is an operator-mediated synthetic transport. It uses existing authenticated research/development operator grants, canonical artifact upload/download, scoped storage, and the idempotency table. It creates no public endpoints, secondary registry, service identity, or shared database. The receiver stores local artifact IDs and retains the original scope, sender identity, source IDs, hashes and lineage in the import receipt.

## Packet and workflow

An exporter first prepares a small reviewed JSON selection with export_id and recipient_scope (32 lowercase hex characters each), source Git code_revision (40 lowercase hex), cpu_lock_sha256, browser_lock_sha256, purpose set to synthetic_development, rights set to reviewed_synthetic_exchange, and one to eight items. Each item has an owned canonical artifact_id, a role, and one to eight lineage pins. A lineage pin has role, identifier, and sha256. The roles are manifest, dataset_reference, model_reference, checkpoint_reference, experiment_receipt, geometry, research_evidence, and approved_result. Reference roles carry JSON metadata only. A geometry entry carries a GLB v2 JSON chunk and an optional aligned BIN chunk. Scope and sender are derived from the authenticated export session.

Use the canonical admin workflow to initialize each private local store and provision a separate operator grant. Set MENUAR_DATA_DIR and load MENUAR_ACCESS_TOKEN from the approved local vault without echoing either credential. Keep the inbox, export path and local store private and use a new output filename.

~~~text
uv run --locked --no-sync python -m backend.exchange --scope SOURCE_SCOPE export selection.json packet.json
uv run --locked --no-sync python -m backend.exchange --scope DEST_SCOPE import inbox/packet.json --sha256 APPROVED_DIGEST --sender SOURCE_IDENTITY --source-scope SOURCE_SCOPE
~~~

Use the export receipt's exact SHA-256 and the separately authenticated sender and scope, delivered through an approved channel after review of the exact bytes, recipient, synthetic classification, lineage and rights. Do not accept a digest or a sender identity supplied only by the packet itself. Treat the packet as untrusted and keep it in the private inbox. The operator may authorize synthetic GLB and research/test evidence only. Checkpoint and dataset references are metadata, with no weights, raw private data or Locked Test rights. An approval applies to the intended recipient scope. Every other transfer needs a separate decision.

## Interrupted export

The exporter writes a unique hidden .exchange-*.pending file beside the target, flushes and fsyncs it, then publishes through a same-directory hard link that fails if the target exists. Use a private local filesystem that supports hard links, such as NTFS or ext4. An interrupted write leaves the pending file for custody and publishes no partial packet or approval receipt. Import rejects pending paths. Retry to the same target if it is absent. If a failure occurred after the final link, preserve that completed file and retry under a new target name. Obtain approval only from a successful export receipt. This is not a workflow for replacing existing evidence or working on synchronized folders.

## Controls and recovery

| Control | Contract |
| --- | --- |
| Bounds and parsing | One regular file, at most 12 MiB, no archive extraction or remote fetch. Maximum 8 items, 1 MiB of decoded bytes per item, and a 32 KiB export specification. Strict canonical packet encoding, unique source IDs, fixed role/media pairs, SHA-256 and size checks. JSON artifacts must be UTF-8 objects. GLB gets header, chunk framing and JSON asset-version checks. These checks do not establish glTF schema or geometry validity. |
| Authorization | The operator needs a current research/development writer grant at both ends. The sender can only select owned artifacts. The destination validates sender, source and recipient scopes and exact approved digest. No local token is transported. |
| Lineage | Code and lock identities and source pins travel unchanged. The receive receipt records the local mapping. External lineage claims are copied and tied to the approved packet, and are not independently fetched or declared scientifically verified. |
| Replay and conflicts | Repeat imports return the existing same-operator receipt after rechecking the local blobs. Reusing a packet ID with changed bytes is rejected. A previously imported source-scope/artifact ID maps to the same local artifact only for the same owner and unchanged artifact/lineage metadata. Attempts to overwrite any prior mapping are rejected. |
| Quarantine | A bounded rejection receipt marks the digest and fault code in the protected store. The operator retains rejected original bytes in the separate inbox. No rejected bytes enter the committed store. If a failure leaves an unreferenced staged/renamed blob after a rollback, the trusted local operator uses the existing canonical recover command to quarantine it. Keep receipts and quarantine in an authorized location with applicable retention limits. |
| Restore | Start with an empty path, initialize the canonical schema and provision new local credentials. Verify trusted packet and sender pins, replay into the intended scope and recheck artifact bytes and original lineage. Local IDs can differ after restoration. Never copy live SQLite or its sidecars. |

This scheme depends on a trusted local operator and protected filesystem roots. A hash proves integrity relative to independently trusted approval. It gives no rights, signature, malware clearance, or guarantee that a declaring party supplied genuinely synthetic content. Do not execute, render, forward, or publish incoming bytes as part of import. In particular leave model binaries, private records and executable content outside this protocol. Future shared storage, cryptographic principal binding and revocation are separate reviews. Preserve CR-008 manual external tool use and the existing Research and Control boundaries.
