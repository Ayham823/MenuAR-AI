# Second computer — viewer, releases and result exchange

Read [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) first. This guide is for approved review only. It does not release data, weights, private evidence or new development.

## Source and viewer

On the second approved device, clone the repository independently and fetch the reviewed revision. Do not overwrite an existing checkout or local changes.

~~~sh
git clone https://github.com/Ayham823/MenuAR-AI.git
cd MenuAR-AI
git fetch origin
git switch --detach VERIFIED_MAIN_SHA
git rev-parse HEAD
uv sync --locked
~~~

Replace VERIFIED_MAIN_SHA with `v0.1.0` or an exact accepted main commit containing scripts/review_viewer.py. The historical organization baseline 0c126dc20086738d030541a067d581ab95c96128 predates this launcher; do not use it for the commands below. Use approved Python 3.12 / uv 0.13.0; see [second computer setup](SECOND_COMPUTER_SETUP.md). No model checkpoints, GPU, training or large data are required for the authored UI preview:

~~~sh
uv run --locked --no-sync python -m scripts.review_viewer fixture
~~~

For the authored incremental spatial study (small CPU fixture computation, not real inference):

~~~sh
uv run --locked --no-sync python -m scripts.review_viewer study
~~~

For already imported, approved results, use the existing canonical store and provision separate local reader grants for Research and Control according to [frontend README](../../frontend/README.md). Set the listed environment values through the approved vault. Then:

~~~sh
uv run --locked --no-sync python -m scripts.review_viewer stored
~~~

Open the printed loopback URL (and study path for the authored study). The stored launcher uses the canonical app and blocks non-GET/HEAD HTTP requests; it requires an existing local database and two distinct workspace grants. The app can still prepare its local database on startup: use a separate authorized review store, not a live production database or an immutable archive. It does not copy results, call training or download models.

## Transfer results without repeating heavy computation

- Git contains source, locks and reviewed metadata; ignored local outputs do not travel with clone.
- Approved CI artifacts contain authored screenshots and an exact revision receipt only. They expire; use [Actions](https://github.com/Ayham823/MenuAR-AI/actions) to download them without running the project.
- For permitted synthetic result bytes, use the existing [CR-017 exchange](../00-project/cr-017/EXCHANGE.md), independent recipient scope, separately verified SHA-256 and sender. Its 12 MiB packet, 8-item and 1 MiB decoded-item bounds remain unchanged. Do not copy a live database or credentials. Import does not reconstruct a complete session automatically.
- Real-food/private comparator/study packages, restricted weights, data and larger outputs need separate transfer rights and a reviewed private transport and reconstruction/import contract. Do not upload them to Releases, CI, Git LFS or Git by default. No such payload was available to this repository review.
- The [results catalog](RESULTS_CATALOG.md) indexes receipts and links; retain actual results under the approved custody and retention controls.

## Releases

A release is a tag on an accepted main commit whose full CI has passed. It holds source and documents only. Private data stays in the [data versions](../../scripts/data_versions.py.md) and in the pinned Drive deliveries that the tagged commit names. Never move a tag, and never attach data, weights or databases.

| Version | What it is |
| --- | --- |
| `v0.1.0` | The stable version that closed development on 24 December 2026. It is an engineering baseline, not MVP v1.0, and claims no accuracy on real food |

To make the next one: merge everything, run `foundation.yml` by hand on main (a push to main runs only the lock, lint and format checks), check that all six jobs pass, set the version in `pyproject.toml` and `CHANGELOG.md` in a pull request, and tag that merge commit. Publishing needs the owner's approval.

To go back to a release, use `git switch --detach v0.1.0` in a clean checkout, or a [worktree](../../scripts/registry.py.md#getting-an-old-version-back) beside your work.

## Team and GitHub settings

Use [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189), existing labels and [open PRs](https://github.com/Ayham823/MenuAR-AI/pulls) for the live board until an owner creates a private GitHub Project. Suggested fields: status, owner, stage/engine, dependency, review and evidence link. One active writer per task; preserve historical branches in the existing [history index](EXECUTION_HISTORY.md). Close superseded PRs only after checking attribution, exact integration and owner disposition; do not mass-delete branches. Protect main with PR-only changes, required exact-head Windows/Ubuntu and security checks, independent review and no force pushes if the plan permits. Keep the manual gates until branch protection is set. On 24 December 2026 anyone could read the repository without signing in; whether it stays public is the owner's decision, so commit nothing private.
