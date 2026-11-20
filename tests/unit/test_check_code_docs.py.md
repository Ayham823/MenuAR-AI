# Documentation policy tests

Purpose: prevent the documentation gate from silently accepting undocumented
code or reporting success after Git/configuration failure.

Inputs: temporary repositories and source/Markdown fixtures. Output: unittest
results; pytest also discovers this TestCase. No real project files are modified.

Cases cover exact companion names, empty documentation, Unicode and spaces, all
eight source extensions, deleted/non-source paths, exact justified exemptions,
invalid exemptions, invalid UTF-8, companion symlinks, ignored environment files,
the CLI failure-to-success transition and execution outside a Git repository.

Dependencies: Python standard library, Git and `scripts.check_code_docs`.

```bash
python -m unittest discover -s tests/unit -p 'test_check_code_docs.py' -v
```

Temporary directories are cleaned by unittest. A symlink case is skipped only
when symlink creation is unsupported. A Git failure causes the test to fail.

Limitations: these tests check policy behavior, not the semantic quality of prose
or the GitHub-hosted runner. Tracking: G0-07; last verified: 2026-11-20; all 12 policy tests passed. See
docs/evidence/FOUNDATION_VALIDATION_2026-11-20.md.
