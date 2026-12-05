# Blender operational evidence for independent review

The completed Blender 4.5.17 Portable CPU run used the approved 32-attempt ledger. A read-only ledger check confirmed 32 attempted, 32 rendered, 32 verified, eight held and zero failures. The 24 disclosed RGB, metric-depth, validity, semantic and instance views, four evaluated OBJ meshes and camera layouts are project-authored synthetic evidence. Held rasters and private store backups remain in local custody. [Reviewed run and source CI](https://github.com/Ayham823/MenuAR-AI/pull/183) · [Exact run limits](BLENDER-AUTOMATION.md)

| Item | Verified value |
| --- | --- |
| Local execution commit | `158cf915f2dc4c6c43250cf414b6a342c372a983` |
| Reviewed PR head | `5f68607590ab2df38419e6ce379d6e6c9282d173` |
| Verified merge commit | `00a9026c11f1afca89a1b62f9102b85746361fa3` |
| Source tree shared by those three commits | `71bc904e7ec529312e2b529b49e1fa0ede00908b` |
| SHA-256 of preserved local disclosed report | `ed29004bd689353b638214e804e1e0a70c2e9fd4207bf601966a97fce4c95fee` |
| Disclosed bundle pins reverified | 177 files by SHA-256 and size |
| Independent projection anchors in disclosed views | 8 per view, 192 total |
| Independent depth and visibility probes in disclosed views | 1,024 per view, 24,576 total |
| Maximum error across disclosed views | 0.0000544 px projection, 0.500 mm metric depth |
| Maximum evaluated volume error across disclosed views | 7.35 × 10⁻¹⁰ m³ |
| CPU render measurements | 53.47 s summed wall time, 42.09 sampled CPU seconds, 292.28 MiB sampled peak worker memory |
| Final retained data and scratch | 64.80 MiB retained, 17.67 MiB scratch |
| Development admission and fresh-root restoration | Four scoped family datasets with six disclosed views each, 52 restored artifacts each |

Projection compares analytic pinhole results for 3D bounding-box anchors with Blender camera output. The separate sampled rays test visibility and compare depth when both paths observe a surface. The 24,576 counter in the preserved predecessor report denotes only those pixel probes. Full-raster structural and alignment checks apply separately. Authored geometry supplies synthetic ground truth.

For independent review, compare the disclosed bundle's eligible paths, SHA-256s and byte counts with the preserved report. Verify the local execution tree with `git rev-parse 158cf915f2dc4c6c43250cf414b6a342c372a983^{tree}` in the original execution checkout. Compare the GitHub merge and PR tree IDs with the table. The bundle includes a contact sheet and native, disclosed-only layers. Keep the original report immutable and use the corrected probe interpretation in this receipt. Independent acceptance and the pre-existing CR-017 obligations remain open.
