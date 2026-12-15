# Retention planner (proposal, dry run)

`python -m scripts.retention` reads `configs/drive-deliveries.json` and prints a keep or
candidate decision with a reason for every versioned package. Proposed policy: keep the three
newest backups with a verified restore receipt, anything newer than the newest verified
backup, anything not yet verified, and every package marked `unique_evidence`. The script has
no delete path. Removing a candidate needs a separate recorded owner approval, independent
recovery of the kept set and the custody checks in `docs/00-project/cr-017/`.
`tests/test_retention.py` covers each rule.
