# Levels

One JSON file per new development level, named by its number: `L20.json` holds `L20-short-name`. If
two branches use the same number, Git reports a conflict, and the later branch takes a new number
before it merges. Earlier levels stay in [`levels.json`](../levels.json), where branches made before
this folder may still add theirs. All tools and pages read both places.

L15 and L16 were each used by two early branches. Both IDs of each pair stay valid. Tests refuse any
other shared number, including numbers in [`branch-records.json`](../branch-records.json).

Add a level with [`python -m scripts.levels`](../../scripts/levels.py.md#add-a-level). Never edit or
rename a saved level.
