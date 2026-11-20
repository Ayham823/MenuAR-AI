# ADR 0001 Continue the existing repository and add a local foundation gate

Date: 2026-11-20. Status: implemented locally, pending independent review.
Tracking: G0-04, G0-06, G0-07, G0-11, G0-17.

The user authorized starting the agreed work plan. Inspection found an existing
clean repository at `/home/win11/MenuAR-AI`, linked to
`https://github.com/Ayham823/MenuAR-AI.git`, with initial commit `43e57e2`.
Its CPU autograd test passed. No AGENTS.md was found in the inspected Linux
ancestry or project. These observations supersede assumptions that setup is absent.

Continue that repository on a work branch. Preserve the smoke test and initial
README text. Add source-documentation enforcement, policy tests, a foundation CI
workflow, a backlog retaining original source IDs and planning/evidence records.
The documentation policy checks file presence and nonempty UTF-8 text; review
still checks content. Exact-file exemptions require a reason and classification.

The initial CI has no package-install step and runs the documentation tests on
Python 3.12 using only the standard library and Git. The existing PyTorch test is
verified locally; a remote PyTorch environment and dependency lock must be chosen
with the model/compute decision. Local success does not establish hosted CI success.

Actions follow the official checkout/setup-python usage checked on 2026-11-20:
https://github.com/actions/checkout and https://github.com/actions/setup-python.
The workflow uses their documented v7 tags with read-only contents permissions.

Alternatives: a duplicate repository would fragment work; installing a GPU/model
stack now would precede hardware and license decisions. No remote publication,
branch protection change or paid resource provisioning is part of this change.

Update on 2026-11-20: the user explicitly authorized GitHub publication.
The branch is published, PR #127 is open, and hosted push/PR CI passed
for commit 331da13. See docs/evidence/GITHUB_ORGANIZATION_2026-11-20.md.
