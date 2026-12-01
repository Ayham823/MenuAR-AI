# Stage 05 storage and access controls

## Artifact publication and recovery

The rooted development store contains `staging/`, `blobs/` and `quarantine/`. The service chooses the UUID-hex blob name. A client supplies bytes and SHA-256 in the bounded JSON upload. The service validates size and hash, writes and flushes a private staged file, reopens it to verify the persisted bytes, then atomically renames it into the blob directory. SQL artifact metadata and the idempotency result commit only after file publication. A file is visible through the HTTP API only when a committed metadata row and authorization exist.

A request that fails before rename can leave a staging file. A rollback after rename can leave an unreferenced blob. The operator invokes `uv run --locked python -m backend.admin recover` to reconcile managed files while holding the same database write lock. Recovery moves recognized orphan files into quarantine, skips unfamiliar entries and reports unavailable committed files without changing their rows. Recover known missing or corrupt bytes from a verified backup, then rerun reconciliation. Recovery deliberately leaves quarantine retention and disposal to operator policy.

Reads verify exact size and digest, reject symlinks and nonregular files, and serve authorized bytes as attachments. UUID-hex lookup and database ownership prevent request path interpolation. The root, SQLite file and artifact subdirectories reject direct symlinks/junctions. Trust the local operator to keep parent directories, backup media and filesystem permissions protected. Pin the root to a local volume so staging and final paths share rename semantics. File data uses fsync and POSIX platforms also sync directories. Windows directory crash durability and network filesystems require separate evaluation. Multiple hosts, quota policy, encryption, automated backup and supervised archive acceptance remain open.

Result and release lookups recheck the exact geometry and the artifact references in qualifying receipts and spatial snapshots. A missing or corrupt referenced file can make a previously complete result incomplete. Release creation and identical retries remain blocked until recovery restores usable evidence. The existing release row and receipts are retained.

## Enforced audience, role and object boundaries

| Boundary | Stage 05 implementation |
| --- | --- |
| Authentication | Locally provisioned bearer grant bound to one identity, scope, audience, purpose and role. Only token SHA-256 is stored. Disabled identities or grants fail authentication. Every service action authenticates inside its own SQLite transaction. |
| Scope and object | All object lookups and parent references use the authenticated scope. A mismatched or foreign ID returns the same 404 as a missing object. Scoped members can read ordinary metadata within that scope. Session mutations require the owning identity or a permitted scope administrator/custodian. Readers cannot write. |
| Research & AI Platform | Research grants apply within development scopes. Registry, jobs and evidence are private to authorized research or control scopes. |
| Restaurant Platform | Supporting. Restaurant grants apply only within their own restaurant scopes. They can handle restaurant capture metadata and artifacts. The private registry, job, reconstruction and evidence endpoints reject this audience. Other restaurant scopes and research/control resources remain inaccessible. |
| Master Control Center | Administration grants apply within a control administration scope. Administration does not grant custody access. A separate control scope and explicit custodian grant are required for the synthetic Locked Test isolation probe. |
| Dataset purpose | Evidence intake accepts synthetic-fixture dataset pins or an unavailable/not-applicable reason. Array/image payloads remain metadata and bounded blobs. Stage 05 uses no real Locked Test materials. |

These are executable authorization checks for the introduced endpoints. Production identity federation, credential rotation and expiry, per-object sharing, public QR grants, proxy/service identity and worker authorization require later design and acceptance. The API treats artifact contents as opaque bytes. Media type and image dimensions do not replace later image/model validation. Deployment requires more than this loopback development setup.

The [three Stage 04 platform maps](../stage-04/PLATFORM-ROUTES.md) remain the interface plan. The [Stage 05 API](API.md) groups backend routes by resource and applies policy independently of client navigation.
