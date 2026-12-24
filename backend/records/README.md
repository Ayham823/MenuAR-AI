# Records

What a route or worker can do inside one transaction, one module per responsibility. `Records`
joins them. `backend.services` still exports `Records` and `public_row`, so callers do not change.

| Module | Holds |
| --- | --- |
| `base.py` | Transaction state and artifact checks |
| `artifacts.py` | Upload, custody and download |
| `capture.py` | Sessions, images and assessments |
| `reconstruction.py` | Revisions and spatial snapshots |
| `registry.py` | Models, configurations, jobs and attempts |
| `evidence.py` | Image evidence and session coverage |
| `results.py` | Preview results and releases |

Every referenced file is hashed once per transaction, and again in the next one.
