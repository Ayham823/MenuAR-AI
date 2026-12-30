# E06 experimental bridge

Run from the repository root using the product Python environment. No research checkout or research environment is used. The two original NBV-04 modules are loaded in a separate interpreter from Git commit efdff4b08433233aa51470ecdad79e5731876f2d. The Git objects must be available. No PoC-01 changes are included.

PowerShell replay and reference checks:
```
.venv/Scripts/python.exe -I -B integration/e06/check.py
```

Opt-in loopback service, in a dedicated terminal:
```
$env:MENUAR_E06="1"
.venv/Scripts/python.exe -I -B integration/e06/bridge.py
```

GET /health, POST /e06/compare on 127.0.0.1:5196. Stop with Ctrl+C. Disabled by default. The product server is unchanged. Call shadow.observe on a background task with a single session's pose context. Keep the original decision. Never supply frames, user IDs or credentials. No live steering.

Each pose uses object-relative azimuth from +X toward +Y and elevation above the XY plane, in degrees. +Z is up. IDs in history must be unique and ordered. Supply the union of history and unused candidates. Shape uses h in [0,1] with beta=1. Without h its score equals Support. Scores are method-specific and not confidence values.

Recorded replay reads the local uCO3D burger benchmark trace files (Meta, CC BY 4.0, https://github.com/facebookresearch/uco3d). Convert reconstructed camera centres to display coordinates, take display origin as the estimated object reference, then rotate (X,Y,Z) to (X,-Z,Y). Exclude below-plane views. The candidate set uses future reconstructed poses, so these checks only demonstrate interoperability. They do not evaluate prediction or reconstruction gains. No images are exported. Local reports are split under .local/e06/efdff4b0/{simulation,recorded}.
