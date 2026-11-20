# Local foundation validation

Date: 2026-11-20 (Asia/Jerusalem). Repository: /home/win11/MenuAR-AI.
Branch: chore/g0-foundation. Baseline commit: 43e57e2.

## Observed results

| Check | Result |
|---|---|
| Original tests before change | 1 passed |
| python scripts/check_code_docs.py | exit 0; source companions present and nonempty |
| python -m unittest discover -s tests/unit -p 'test_check_code_docs.py' -v | 12 tests, OK |
| python -m pytest -q | 13 passed, 4 subtests passed in 5.62s |
| git diff --check | exit 0 |
| Backlog source import | 125 unique IDs; 749 hours; P0 619 and P1 130 |
| Backlog dependencies | All referenced IDs exist |

The CLI regression creates an isolated temporary Git repository, verifies exit 1
for an undocumented new source, adds its companion and verifies exit 0. Another
case verifies exit 2 outside a repository. These are intentional negative cases
and do not damage the working tree.

The hosted workflow has been written using official checkout/setup-python v7
usage; it has not run on GitHub. No push, remote Issue creation or branch
protection update has been performed. Its initial scope is the documentation
gate and standard-library tests. The PyTorch smoke test was run locally only.

The 125-task source backlog is retained in Hebrew with Arabic operational
guides. None of the tasks is marked done; independent review and human decisions
remain required. No model inference, dataset download, training, GPU provisioning
or paid service has been performed. The user's no-other-GPU reply is recorded
in ADR 0002.

## Next executable work

Inspect candidate model code/data contracts and dataset access/license conditions
on CPU. Define a small lawful data sample and compute acceptance limits before
running a real-model feasibility experiment. Assign independent reviewers and
team availability. G0 as a whole remains open.
