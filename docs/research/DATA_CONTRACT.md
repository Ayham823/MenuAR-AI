# Image manifest contract v0.1

P1 owns this input contract. P2 uses it to build mock fixtures and tooling. UTF-8 JSON requires `schema_version: "0.1"`, `purpose` set to `development` or `research`, and a nonempty `records` array. Duplicate JSON keys are invalid.

| Field | Requirement |
|---|---|
| `sample_id` | Unique nonempty sample identifier |
| `object_id` | Dish or mesh identity, reusable for views within one split |
| `category` | Consistent category for each object |
| `source` | Provenance description or link |
| `license` | License identifier or permission description |
| `split` | `development`, `train`, `validation`, `locked_test` or `real_world_holdout` |
| `image_path` | Normalized POSIX path relative to the data root |
| `image_sha256` | 64 lowercase hexadecimal characters matching the file |
| `is_synthetic` | Required JSON boolean |
| `mesh_path` | Optional null or existing file within the data root |

Required strings must be trimmed. An object cannot span splits or categories. Identical file bytes cannot cross splits even under different paths or IDs. Synthetic fixtures require development purpose and split. Paths cannot be absolute, include traversal, use Windows drives or escape the root through symlinks. The validator performs no downloads or writes.

```bash
python scripts/check_manifest.py data/examples/manifest_v0_1/manifest.json
python scripts/check_manifest.py /path/to/manifest.json --data-root /path/to/assets
```

Output contains `valid`, `schema_version`, `records_checked` and `errors` as applicable. Each error has a code, location and message. Exit codes are 0 for valid, 1 for contract violations and 2 for input or JSON failures. Two synthetic PNGs represent one development object and run without GPU or extra dependencies.

Validate rights and visual near-duplicates separately. The validator does not decode imagery, inspect GLB, validate cameras, verify mesh hashes or grant data rights. Extra fields remain experimental. Define prediction/reference paths, cameras, masks and units in the evaluation contract. Keep real dataset acceptance, derivative identity audits and independent review open on G2-04 to G2-06.
