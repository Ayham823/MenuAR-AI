# Research and application scope

Study food adaptation for an existing image-to-3D model and compare FAAR with standard fine-tuning. The application demonstrates image upload, a separate worker, GLB preview, owner approval, publication, QR and supported 3D/AR viewing.

| ID | Comparison or experiment | Purpose |
|---|---|---|
| H1 | E1-F vs E1 | Test the effect of FAAR |
| H2 | E1 vs E0 | Test food fine-tuning |
| E0 | Original model | Untuned baseline |
| E1 | Standard fine-tuning | Baseline for FAAR |
| E1-F | FAAR fine-tuning | Difficulty- and category-based sampling |
| E2 | One preprocessing change | Isolate preprocessing impact |
| E3 | Drop one preselected FAAR component | Isolate its effect |

Use licensed, object-disjoint assets, a manifest, matched budgets and traceable runs. FAAR runs during training. Select metrics with validated camera and alignment metadata. LPIPS is a candidate primary metric with SSIM and silhouette IoU as complements. Chamfer and F-score need suitable geometry and scale. Aggregate by object and report failures separately. Freeze settings before the locked test. Consider 15–20 self-captured dishes for an independent holdout and exclude objects used in development. Accept negative findings.

Orders, payments, stock, subscriptions, training a foundation model from scratch and a required multiview or meta-learning product are deferred. Single-view reconstruction does not establish exact physical dimensions or hidden geometry. Supervisor approval, team appointments and funding remain open.
