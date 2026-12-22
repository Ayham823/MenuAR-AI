# Local workspace launcher

The launcher preserves independently generated Research and Control identities in a dedicated root.
Reader secrets stay in memory and the corresponding grants are revoked on orderly shutdown. The
server only binds to IPv4 loopback and uses the existing origin and workspace checks. Unknown
existing stores are rejected before migrations or provisioning. The standard Python server
socket permits a prompt POSIX restart after closed connections enter TIME_WAIT.

3D packages for the viewer come from `--models`, else `<state>/ar-models`, else
`--phone-ar-models`, else every delivery restored by `scripts.sync_data` (newest first; a
repeated package id keeps the first). Every package is re-checked against its manifest hashes
when loaded. The startup lines say how many packages were loaded and from where.
`--enable-generation` opts in to the local versioned reconstruction workspace
using the locked engines group and a workspace-owned generation directory.

The default desktop viewer also reads verified packages in MENUAR_DATA/local-results. Use a dedicated folder with unique package IDs and flat JSON, GLB and USDZ files. Explicit model folders take precedence. Local results require explicit selection for phone sharing.
