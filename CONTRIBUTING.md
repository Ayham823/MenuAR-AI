# Contributing to MenuAR AI

Link work to the existing G0–G6 task ID. State owner, independent reviewer,
dependencies, priority, estimate, acceptance evidence and actual hours. Use
not_started, in_progress, in_review, done or blocked with a reason. A draft or
passing command alone does not satisfy independent review.

Create a focused branch from the current reviewed baseline. Open a PR containing
the code, matching documentation, relevant checks and evidence. A reviewer checks
research validity as well as implementation. Hosted branch protection is a
separate setting and has not been verified or changed.

Every handwritten `.py`, `.ts`, `.tsx`, `.js`, `.jsx`, `.go`, `.sql` and `.sh`
source, including tests, requires nonempty adjacent `file.ext.md`. Use
`docs/templates/CODE_DOC_TEMPLATE.md`. Directory READMEs supplement companions.
Only generated/vendor/build/lock sources may receive exact-file exemptions with
reasons in `.code-docs-exemptions.json`; review every exemption change.

```bash
source .venv/bin/activate
python scripts/check_code_docs.py
python -m unittest discover -s tests/unit -p 'test_check_code_docs.py' -v
python -m pytest -q
git diff --check
```

The first two commands are also the initial hosted CI contract. The full pytest
suite currently requires the existing local torch/pytest environment. The observed
package freeze is evidence, not an approved model installation manifest.

Keep secrets, raw datasets, weights, checkpoints and generated assets out of Git.
Document data rights before use. Keep every view/crop/render of an object in one
split. Record Commit, configuration, data/split hashes, seed, hardware, runtime,
memory and failures for experimental runs. Do not tune on Locked Test results.

Record changes to model, data, metrics, budget or research scope in an ADR. Report
negative results and limitations. Keep task status in one active system when
GitHub Issues replace the initial local backlog.

Use English for GitHub issue and PR titles and descriptions, comments, commit messages, and maintained documentation. Keep original source references and localized application UI or test fixtures in their source languages.
