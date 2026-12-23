# Burger comparisons in AI Playground

On a prepared Windows checkout run `.\start.ps1`, then open [the local Playground](http://127.0.0.1:8767/ai/playground/runs).
Select camera engines and use Run burger with the privately restored tray photos. Use overlapping JPEGs for another subject. Do not mix scenes.
For the annotated tray only, select burger-profile-v1 independently. Open in 3D, then Share in AR on a trusted network. The session lasts 15 minutes. Keep photos, recipes, model exports and QR codes out of public Git.
Record phone placement separately, including model ID, device, a physical size reference, stability and failure evidence.

## Observed on Windows

| Input | Sparse v1, Surface v1 and v2 | Food mask before sparse | Manual profile |
| --- | --- | --- | --- |
| Six private tray photos | No registered model | No registered model, 29.438 s | 2.641 s |
| 24 replica views | No registered model | No registered model, 31.313 s | 2.532 s |

[NU FOOD 360x10](https://www.cs.is.i.nagoya-u.ac.jp/opensource/nufood/), Nagoya University, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Plastic cheeseburger control only. Verified 36 PNGs from the private archive. Converted views 1–24 to JPEG at quality 97 before standard preparation. The top ring was excluded from this 24-image batch. Neither the control nor the hand-built surface demonstrates real-food reconstruction. Keep derivatives under the applicable license.

The earlier three-engine trials and later two-path trials have identical photo receipts within each set. The mask path runs plate-contrast-v1 before feature extraction. Although the original tray produced some matches, no stable camera initialization was found. Retain negative trials. Try a continuous orbit with smaller angle increments, uniform indirect light and a textured stationary base next.

## Reproduction and limitations

The optional profile in ai/burger_profile.py revolves a manually annotated contour. It maps only the first prepared photo and repeats the visible front on the back. No weights or recovered camera poses. Both packages have 3,072 triangles and a 1024 square texture. GLB and USDZ parity passed. Scale is for display only. Times include startup and export and exclude manual annotation. Do not rank against camera engines by speed.

Place a reviewed private JSON recipe at the data root under reference/profiles/<first prepared SHA-256>.json. Use fields sha256, source and rings. Each ring is [height, radius, center x, half-width, edge y, front y] with decreasing heights, zero-radius endpoints and image coordinates in pixels. Recipes are copied into private trial folders. To repeat on another computer, verify the backup using scripts.playground_backup and copy its reviewed profile.json into that private location using the recorded hash. Keep pinned Git objects available before going offline.

Local smoke checks restored five runs into an isolated directory with matching receipts, including two accessible model entries. Chromium opened both GLBs. No second physical machine or mobile placement verified here. WSL and backup checkpoint digests matched, without inference. The missing first Commons cohort source manifest is unresolved. Do not substitute another manifest, publish the weights or advance to DEV-04.
