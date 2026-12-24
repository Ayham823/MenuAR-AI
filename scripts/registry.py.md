# One registry of levels, trials and files (DEV-05, DEV-06, DEV-08)

`python -m scripts.registry` joins the records the project already keeps. It copies no values, so
the ledger, the trials and the version records stay the only sources.

| Command | Effect |
| --- | --- |
| `list` | Every level, report, engine version, Playground trial, Drive delivery and data version, failures included |
| `show ID` | One record. A level that exists only on a branch is read from its own commit |
| `verify [--fetch]` | Checks that every recorded commit is available and still holds the record |
| `bundle` | Saves all branches and tags as one file in `<data>/git-history`. Refuses unpushed commits, unpushed tags and shallow clones |

## Levels on unmerged branches

`evaluation/branch-records.json` lists them by full ID and exact commit. It is empty since
24 December 2026, when every level reached main. L15 and L16 are each used by two different levels,
so always use the full ID. Listing a level is not acceptance. When its
branch merges, the level is in `evaluation/levels.json` or `evaluation/levels`: remove the entry
here. The registry reads both places at the recorded commit.

`verify` marks commits that are not in main. Do not delete their branches. Some engine versions
also start from such commits.

## Getting an old version back

1. Code: `git worktree add <new folder> <commit>`.
2. Result: `python -m scripts.levels reproduce ID --into <new folder>`. Only levels with a saved
   command can be rebuilt (L01 to L04). The others keep their results, inputs and commit.
3. Data: `python -m scripts.data_versions restore NAME --version V`.
4. If a branch disappears from GitHub: restore the `git-history` collection. In a new folder run
   `git init -b restore`, then `git fetch <file>.bundle "refs/remotes/origin/*:refs/heads/*"`. That brings back
   every branch; `git clone <file>.bundle` shows only the few that were local on the saving computer.

`tests/test_registry.py` covers lost commits, missing records and a restore from the history file.
