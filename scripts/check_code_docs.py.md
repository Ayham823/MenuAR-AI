# Source documentation check

Purpose: enforce the adjacent `file.ext.md` policy for handwritten source,
including tests. Inputs: Git repository root and optional exact-file exemptions
in `.code-docs-exemptions.json`. Outputs: diagnostics and exit code 0 for pass,
1 for policy violations, or 2 when configuration or Git inspection fails.

`repository_files` uses NUL-separated Git output to include tracked and untracked
nonignored files, with support for spaces and Unicode. `load_exemptions` validates
exact paths, a reason and a generated/vendor/build/lock classification.
`check_files` requires a nonempty UTF-8 regular companion for `.py`, `.ts`, `.tsx`,
`.js`, `.jsx`, `.go`, `.sql` and `.sh`. Deleted tracked files are skipped.
Source and companion symlinks do not satisfy this policy.

Dependencies: Python standard library and Git. No GPU or network access.

Run from the repository root:

```bash
python scripts/check_code_docs.py
python -m unittest discover -s tests/unit -p 'test_check_code_docs.py' -v
```

Errors include absent or blank companions, invalid UTF-8, malformed exemptions
and unavailable Git. The checker reads filenames and Markdown only; it does not
execute source files. Git-ignored files are outside its inventory unless tracked.

Limitations: presence and nonempty text do not establish explanation quality or
that documentation is current. Reviewers must verify both. YAML/configuration
files are reviewed in PRs but are outside the stated source-extension policy.

Tracking: G0-06, G0-07; ADR-0001. Tests: `tests/unit/test_check_code_docs.py`.
Last verified: 2026-11-20; documentation checker and 12 policy tests passed. See docs/evidence/FOUNDATION_VALIDATION_2026-11-20.md.
