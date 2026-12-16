# Phone AR share

Open saved results on a phone in AR by scanning a QR.

```bash
# package models (immutable; refuses to overwrite)
uv run --locked python -m scripts.phone_ar build-authored --out .local/ar-models      # L05, synthetic
uv run --locked python -m scripts.phone_ar import-ply sparse.ply --out .local/ar-models \
  --id <id> --title "<title>" --class real_reconstruction|synthetic|mock|preview \
  --source "<where it came from>" --note "<honest limitation>" [--level <ledger id>]

# QR board on the computer, phone pages on the same Wi-Fi
uv run --locked python -m scripts.phone_ar serve --models .local/ar-models --lan
# or together with the workspace: QR in the AI Evolution table for every level
uv run --locked python -m scripts.launch_workspace --phone-ar --phone-ar-models .local/ar-models
```

- Every ledger level gets a phone page and QR. A level without a saved model says so; nothing
  is shown as a 3D result that does not exist.
- Each model manifest (`menuar.ar-model.v1`) records its class, representation, source, note,
  input SHA-256 and GLB/USDZ SHA-256; files are re-hashed before serving.
- Scale: unknown-scale models are resized to 0.24 m wide and labelled "display size only".
  Only a verified metric scale may be shown as real size.
- Sparse points are drawn as small coloured octahedra. GLB (glTF 2.0, vertex colours, unlit)
  opens in Android Scene Viewer; USDZ (USDA layer, 64-byte aligned, per-colour subsets with
  UsdPreviewSurface) opens in iPhone AR Quick Look. The page also has a drag-to-rotate preview.
- Access: binds 127.0.0.1 unless `--lan` with a private address (0.0.0.0 and public addresses
  are refused); random path token; exact Host header; GET/HEAD only; session expiry
  (default 120 min; 12 h with the workspace); no listing; no-store and no-referrer. It is plain
  HTTP on the local network: do not port-forward or expose it.
- WSL2: a NAT address (172.16/12) is not reachable from a phone. Use mirrored networking
  (`.wslconfig`: `[wsl2] networkingMode=mirrored`) or Windows Python, and allow the port
  (default 8766) in Windows Firewall.
