# GitHub governance and protection proposal

The repository is private. GitHub reported main at the verified baseline with protected=false. The detailed protection endpoint returned 403 for the connector integration, and the ruleset listing returned 403 with a plan or visibility restriction. Owner/admin access and support for the proposed settings require confirmation through the repository's Settings. Keep the repository private and use the existing subscription.

| Proposed setting for refs/heads/main | Value for owner review |
| --- | --- |
| Require pull requests | On. Protect main from direct writes and require review before merging. |
| Approvals | At least one independent, non-author approving review on the latest reviewable push. Dismiss stale approvals when new commits are pushed. Require conversation resolution. |
| Required GitHub Actions checks | CPU smoke and quality checks (ubuntu-24.04); CPU smoke and quality checks (windows-2025); Locked-dependency and tracked-source scans. Require the latest PR head and an up-to-date base. Confirm the exact contexts shown by GitHub before enabling. |
| Force push and deletion | Both disabled. Apply branch restrictions to administrators where supported. Leave the routine bypass list empty. |
| Access and review ownership | Owner/admin manages protection and membership. Named maintainers merge. Individual developers use their own GitHub credentials with MFA and the least repository access needed. Assign a separate reviewer for migrations, authorization, lockfiles, and rights-sensitive evidence. |

All setting changes require the owner's separate confirmation of the exact settings. Resolve conflicts on the task branch. Review the actual resulting head, re-run all checks, and obtain fresh approval. If a merge queue is ever proposed, assess the workflow's merge-group trigger separately.

## Interim owner-controlled merge process

Assign one task owner and one writer per task branch. Push reviewed changes only to that branch and open a PR against main with issue, exact head, diff, checks and blockers. The owner designates a separate reviewer, verifies all three check contexts on the exact head, verifies the current base and resolved conversations, records the final head and reviewer in the PR, and merges from the PR. Stop when any of these facts cannot be verified. The owner-controlled procedure is manual while server enforcement is unavailable. Do not change collaborators, paid plans, repository visibility, or protection without approval.

[GitHub protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
