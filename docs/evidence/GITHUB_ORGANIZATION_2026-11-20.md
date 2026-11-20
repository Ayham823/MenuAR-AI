# GitHub organization record

Date: 2026-11-20. User explicitly requested publishing all project work and
organizing it for a three-person team. Repository: Ayham823/MenuAR-AI (private).

Created seven G0–G6 milestones without official due dates, twenty project labels,
125 task issues with Arabic titles, source acceptance criteria, estimates,
dependencies and role labels, and coordination issue #1. Source IDs and 749-hour
estimate are preserved. Task numbers and links are in TASK_INDEX_AR.md and CSV.

The GitHub connector was used for issues and labels on those issues. GitHub CLI
was used for label/milestone creation because the connector exposes no creation
tool for those objects. Git is used to publish the existing local branch and its
exact history; PR and CI inspection use the connector.

The authenticated account is Ayham823 with repository admin permissions. Only
that account appeared in the collaborator list during inspection. The user said
teammate handles are unavailable; no invitations or personal task assignments
were made. Role ownership remains A/B/C/ALL and independent reviewers are open.

Local foundation checks previously passed: 13 pytest tests, 12 documentation
policy tests, source explanation gate and whitespace check. This record does
not claim a GitHub CI result before a workflow run is inspected. The publication
PR and hosted validation will be recorded after creation and completion.

Reference DOCX and supplied planning texts are included for team access. No
virtual environment, secret, raw dataset, model weight or generated asset is
intended for publication. No issue or gate was marked complete without review.


## Observed publication and hosted validation

Published commit: 331da13d6664af04816ee401f76667d447a51a53 on
chore/g0-foundation; working tree was clean after push.

- PR: https://github.com/Ayham823/MenuAR-AI/pull/127 (open, awaiting team review).
- Pull-request CI: https://github.com/Ayham823/MenuAR-AI/actions/runs/44759453482
  completed with conclusion success for the published commit.
- Push CI: https://github.com/Ayham823/MenuAR-AI/actions/runs/44759347592
  completed with conclusion success for the same commit.
- Actions is enabled for this repository.
- Paginated REST inspection verified all 125 task issues, unique source IDs,
  role/gate/priority/status labels, milestone assignment and every dependency URL.
- Track counts: A=29, B=33, C=33, ALL=30. Gate counts: 18/15/16/16/24/18/18.
- All personal assignee lists are empty because handles remain unavailable.

This documentation follow-up records those already-observed runs; its own head
will receive another workflow run. CI success is not independent research review
and does not close G0. No merge, invitation or branch-protection change was made.
