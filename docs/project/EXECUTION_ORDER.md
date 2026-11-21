# MenuAR AI work index

Use [team coordination](https://github.com/Ayham823/MenuAR-AI/issues/1) for
priorities and [GitHub Issues](https://github.com/Ayham823/MenuAR-AI/issues)
for task status, evidence, peer review and assignments. The [roadmap](WORK_PLAN_AR.md)
defines the 26 steps. The internal dashboard reads the 125 original tasks and
their open prerequisites from GitHub. The [showcase](SHOWCASE.md) presents
recorded experiments and their evidence.

## Current order of work

| Workstream | First action | Evidence required to advance | Follow-up |
|---|---|---|---|
| P1 · Data and model | Confirm [authorized dataset access](https://github.com/Ayham823/MenuAR-AI/issues/13), then [select a feasibility sample](https://github.com/Ayham823/MenuAR-AI/issues/20). | Document permission, dataset version, object IDs and the available mesh and camera references. | [Inspect the files](https://github.com/Ayham823/MenuAR-AI/issues/21), verify one real training step and checkpoint resume, then record the [full-training decision](https://github.com/Ayham823/MenuAR-AI/issues/65). |
| P2 · Platform and independent testing | Test the [iPhone flow](https://github.com/Ayham823/MenuAR-AI/issues/79). Open saved evidence and run uploads separately so the recording identifies which output was observed. | A device model, software version, build or commit, and a screenshot or recording. Record QR, browser 3D and native AR as separate outcomes. | [Android](https://github.com/Ayham823/MenuAR-AI/issues/78), then the [delivery demo](https://github.com/Ayham823/MenuAR-AI/issues/121). |
| Shared · Integration and acceptance | Review the foundation and each dependent PR in the order below. | Peer approval, a passing check on the reviewed revision, and linked evidence for the related issue. | [Confirm submission requirements](https://github.com/Ayham823/MenuAR-AI/issues/125) and assemble the reviewed presentation. |

Use P1/P2 ownership until teammate handles are available. Retain the existing
two-person distribution and the other contributor as reviewer. A successful
desktop check records desktop evidence. Phone acceptance requires a physical
device observation. The synthetic sampling pilot remains a development result.

## Review and integration order

Start with [foundation #127](https://github.com/Ayham823/MenuAR-AI/pull/127).
Next review [data contract #130](https://github.com/Ayham823/MenuAR-AI/pull/130).
After those bases are ready, the study, research and platform reviews can
progress independently.

| Path | Review order |
|---|---|
| Study | [Study guide #134](https://github.com/Ayham823/MenuAR-AI/pull/134) from the foundation |
| Research | [CPU runner and evaluation #133](https://github.com/Ayham823/MenuAR-AI/pull/133) → [adaptive sampling pilot #135](https://github.com/Ayham823/MenuAR-AI/pull/135) |
| Platform and presentation | [Upload prototype #131](https://github.com/Ayham823/MenuAR-AI/pull/131) → [ownership #132](https://github.com/Ayham823/MenuAR-AI/pull/132) → [public menu #136](https://github.com/Ayham823/MenuAR-AI/pull/136) → [TripoSR worker #137](https://github.com/Ayham823/MenuAR-AI/pull/137) → [control center #138](https://github.com/Ayham823/MenuAR-AI/pull/138) → [showcase #139](https://github.com/Ayham823/MenuAR-AI/pull/139) |

GitHub lists the current states. When a parent is integrated, verify the
child's base and diff before reviewing it. The worker smoke test used the
pinned runner documented in the research path. Keep its pinned provenance
through integration.

## Versions and evidence

| Need | Open |
|---|---|
| Run an earlier application snapshot | Use its Git commit in a separate worktree. Start it on its own port with its own database. See the [mock build instructions](https://github.com/Ayham823/MenuAR-AI/blob/feat/mock-upload-pipeline/backend/README.md) or the [TripoSR worker instructions](https://github.com/Ayham823/MenuAR-AI/blob/feat/triposr-worker/backend/README.md). |
| Compare saved experiments | [Showcase guide](SHOWCASE.md), the recorded [CPU worker run](../evidence/TRIPOSR_WORKER_CPU.md), and the [sampling pilot](https://github.com/Ayham823/MenuAR-AI/blob/feat/faar-development-pilot/docs/evidence/phase15/README.md). |
| See missing references and open prerequisites | [Control center guide](CONTROL_CENTER.md). The coverage scan checks links, and peer review establishes sufficiency. |
| Reproduce a milestone | Generate the showcase ZIP and release manifest from a known commit. Preserve run settings, inputs, versions and hashes. See [the archive instructions](SHOWCASE.md#academic-review-and-milestone-archive). |

In a task's evidence record, include the commit, run ID, input source and
version, settings, measured values, the visual or failure when applicable, and
the independent review. Keep issue state and the review decision in GitHub.
