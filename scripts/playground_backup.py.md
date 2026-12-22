
## Private trial recovery

Each finished run creates a separate verified snapshot in MENUAR_DATA/backups/playground/<id>. Snapshot contents cover JPEG inputs, JSON reports, PNG previews, PLY geometry and AR packages. Engine work databases, Python modules and logs stay on the source machine. Backups on the same disk still require a separate private copy for disaster recovery.

Run python -m scripts.playground_backup --backup <id> to obtain its digest. Send only authorized copies through approved private storage. On the receiving computer run python -m scripts.playground_backup --restore <folder> --sha256 <trusted-digest>. The restore checks inputs, versions and output hashes, stages the copy, and refuses conflicts. The UI reads the restored record on refresh.
