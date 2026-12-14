# Second computer — viewer, releases and result exchange

Read [Project Home #189](https://github.com/Ayham823/MenuAR-AI/issues/189) first. This guide is for approved review only. It does not release data, weights, private evidence or new development.

## Source and viewer

On the second approved device, authenticate with your own GitHub account, independently clone the private repository, and fetch the reviewed revision. Do not overwrite an existing checkout or local changes.

~~~sh
git clone https://github.com/Ayham823/MenuAR-AI.git
cd MenuAR-AI
git fetch origin
git switch --detach VERIFIED_MAIN_SHA
git rev-parse HEAD
uv sync --locked
~~~

Replace VERIFIED_MAIN_SHA with an exact accepted main commit or release containing scripts/review_viewer.py. The historical organization baseline 0c126dc20086738d030541a067d581ab95c96128 predates this launcher; do not use it for the commands below. Use approved Python 3.12 / uv 0.13.0; see [second computer setup](SECOND_COMPUTER_SETUP.md). No model checkpoints, GPU, training or large data are required for the authored UI preview:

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

## First source prerelease

After #199 and this coordination change are independently reviewed, merged, and the exact accepted main CI passes, the owner can create a private **draft prerelease**. Do not use a draft candidate SHA, move an existing tag, or attach data/weights. The connector currently has no release creation operation; use GitHub Releases UI or an authenticated local GitHub CLI.

~~~sh
git fetch origin
git rev-parse origin/main
# Replace VERIFIED_MAIN_SHA with the exact independently reviewed and tested SHA.
gh release create v0.1.0-alpha.1 --repo Ayham823/MenuAR-AI --target VERIFIED_MAIN_SHA --draft --prerelease --title "MenuAR AI — Engineering alpha 1" --notes "Authored engineering baseline only. No verified real-food reconstruction, physical-scale AR, or academic acceptance."
~~~

Check that the tag does not exist beforehand. Owner reviews the exact draft source and notes before publishing inside the private repository. No release is created or approved by this document.

## Team and GitHub settings

Use [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189), existing labels and [open PRs](https://github.com/Ayham823/MenuAR-AI/pulls) for the live board until an owner creates a private GitHub Project. Suggested fields: status, owner, stage/engine, dependency, review and evidence link. One active writer per task; preserve historical branches in the existing [history index](EXECUTION_HISTORY.md). Close superseded PRs only after checking attribution, exact integration and owner disposition; do not mass-delete branches. Protect main with PR-only changes, required exact-head Windows/Ubuntu and security checks, independent review and no force pushes if the plan permits. The observed private-repository ruleset endpoint returned 403 (plan limitation); retain manual gate discipline until protection is available. Keep repository private.
