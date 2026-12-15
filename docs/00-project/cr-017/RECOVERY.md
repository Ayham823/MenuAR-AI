# Backup and recovery runbook

Use the [Drive handoff](DRIVE-HANDOFF.md) for the portable authored fixture. Keep the historical
transfer and human witness obligations below in effect for protected archives.

## Preserved material and proof

Keep the original computer available with its original checkout, local-only history, historical branches and worktrees, local uncommitted/untracked files, and archive evidence. Preserve the original Stage 02 tar byte-for-byte and keep the complete encrypted recovery package and its two manifests under restricted custody. Existing historical copies are source evidence, including the incomplete restore. The offline GitHub mirror and clean development branch are separate from historical local history.

The Windows restoration verified the outer SHA-256 `63a9558dc33bdc34c5b9c4ddc2e30f76e5b80431c0a9d4d99400f842742dd56c`, independent inner SHA-256, 11 payload checksums, per-file content and metadata records, and the original Stage 02 checksum list. All 389 Stage 11/12 raw source receipts matched, including 300 Git blob IDs where specified. The source Git inventory separately maintains seven legacy local-only commit objects. Keep their object set in restricted custody and compare it against the verified offline mirror. The Windows restoration checked 14 archived indexes, 13 linked relationships, and preserved 19 tracked working-file differences in the current legacy capture. The original Stage 02 evidence is a different snapshot. Do not infer discardability from a clean development clone.

## Independent copy and witness

The owner selects a distinct approved storage device or off-host destination, names the custodian and independent human restore witness, and records in restricted custody who can read, restore, revoke, retain or release each class. Prefer an independently protected location. Use fresh encryption keys via the approved vault, enter them locally and keep them out of Git, records, logs and chat. Preserve all original archives. Verify the new package's SHA-256 by full readback, test extraction into a fresh protected scratch parent, and compare file manifests against approved scope before recording the witness's signed disposition. Record timestamps, checksums, size, storage identity, tool versions and limits. An AI report is technical evidence and supplies no human witnessing.

## Native Linux

Use an existing authorized native Linux filesystem or WSL native filesystem. Confirm free space and access, use GNU tar with the recorded PAX/ACL/xattr/sparse/numeric-owner options in the included restoration instructions, and preserve old Git pointers until the raw manifest and checked path relationships match. Review absolute symlinks without following them. Relink only the verified isolated copy into its own restored Git common directory, then compare refs, status, worktree mappings and full Git integrity again. Keep the original archive closed if custody or rights do not permit opening its embedded material. Native extraction and worktree relinking remain blocked on an authorized Linux destination. No WSL installation is in scope.

## Rights holds

Four unique binaries remain on hold: model.safetensors, model.ckpt, squeezenet1_1-b8a52dc0.pth, and u2netp.onnx. Three have duplicated paths in the Linux capture hold list. Retain the original hold metadata offline. For each exact revision and digest require a named rights decision covering use, transfer, archive retention, device, scope and custodian. Until then keep binaries and embedded copies in their existing custody. Preserve all 389 source receipts independently of weight access.
