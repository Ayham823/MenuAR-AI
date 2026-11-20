# Manifest contract validation

Scope: JSON data contract v0.1, integrity checker, development fixtures and tests.
CPU-only, Python standard library. No Dataset downloaded or real model executed.

Observed before publication:
- Bundled manifest: valid=true, records_checked=2, errors=[].
- Documentation policy: passed.
- Standard-library policy/manifest suite: 29 tests passed.
- Full pytest suite: 30 passed, including existing CPU smoke test.
- Intentional negative tests cover leakage, changed bytes, missing assets,
  symlink/path escape, malformed schema and duplicate JSON keys.

Fixtures are two generated 1x1 PNGs under CC0-1.0 for one development object.
No image decoder, semantic duplicate detector, license approval or geometry
validator is included. Source tasks G2-04/05/06 remain open for real data and
independent review. Hosted CI will verify this branch after publication.
