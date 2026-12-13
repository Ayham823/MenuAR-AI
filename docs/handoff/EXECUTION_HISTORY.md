# Execution history and reference inventory

**Navigation, not an execution queue.** Snapshot 13 December 2026. [Project Home](https://github.com/Ayham823/MenuAR-AI/issues/189) records the owner hold. Nothing below authorizes development, merge, closure, deletion, capture, training or resource release. Historical task status labels are preserved as recorded, not verified current progress.

## Inventory at the organization snapshot

- 50 branches, 18 open PRs, 147 open issues (excluding PRs).
- Only main is the shared code baseline. The existing organization PR is the only management change; both contributor PRs are paused. Old PRs/branches remain readable for attribution and later selective reuse.
- Branch ancestry is verified below; no claim that every historical issue is complete. No deletion or closure is necessary to use the organized view.

### Open pull requests

| PR | Plain title | Classification |
| --- | --- | --- |
| [#196](https://github.com/Ayham823/MenuAR-AI/pull/196) | Organize the project — clear start page, status and pending work | Organization only |
| [#194](https://github.com/Ayham823/MenuAR-AI/pull/194) | Check P03 view suggestions against a shared synthetic pair | Paused; negative research evidence; separate review |
| [#187](https://github.com/Ayham823/MenuAR-AI/pull/187) | Review teammate capture thumbnails and local image diagnostics | Paused; correction required |
| [#143](https://github.com/Ayham823/MenuAR-AI/pull/143) | Validate food reconstruction and preserve versioned AR evidence | Historical reference; no bulk merge |
| [#142](https://github.com/Ayham823/MenuAR-AI/pull/142) | Connect gallery and authenticated photo upload in one local preview | Historical reference; no bulk merge |
| [#141](https://github.com/Ayham823/MenuAR-AI/pull/141) | Use measured plate diameters and require physical AR evidence | Historical reference; no bulk merge |
| [#140](https://github.com/Ayham823/MenuAR-AI/pull/140) | Prioritize AR and package new reconstructions for iPhone | Historical reference; no bulk merge |
| [#139](https://github.com/Ayham823/MenuAR-AI/pull/139) | Build a presentation showcase with a QR for each result | Historical reference; no bulk merge |
| [#138](https://github.com/Ayham823/MenuAR-AI/pull/138) | Add a private project dashboard and visual experiment evidence | Historical reference; no bulk merge |
| [#137](https://github.com/Ayham823/MenuAR-AI/pull/137) | Run pretrained TripoSR in the local worker | Historical reference; no bulk merge |
| [#136](https://github.com/Ayham823/MenuAR-AI/pull/136) | Add public menus, QR codes and customer 3D views | Historical reference; no bulk merge |
| [#135](https://github.com/Ayham823/MenuAR-AI/pull/135) | Run matched uniform and FAAR decoder pilots on CPU | Historical reference; no bulk merge |
| [#134](https://github.com/Ayham823/MenuAR-AI/pull/134) | Add a living MenuAR AI study guide | Historical reference; no bulk merge |
| [#133](https://github.com/Ayham823/MenuAR-AI/pull/133) | Run TripoSR on CPU and add data preparation and view evaluation | Historical reference; no bulk merge |
| [#132](https://github.com/Ayham823/MenuAR-AI/pull/132) | [P2] Enforce dish ownership and approval before publication | Historical reference; no bulk merge |
| [#131](https://github.com/Ayham823/MenuAR-AI/pull/131) | [P2] Add image uploads, a separate worker and mock GLB previews | Historical reference; no bulk merge |
| [#130](https://github.com/Ayham823/MenuAR-AI/pull/130) | [P1] Add the data manifest and split integrity checker | Historical reference; no bulk merge |
| [#127](https://github.com/Ayham823/MenuAR-AI/pull/127) | [G0] Establish the project and define two independent workstreams | Historical reference; no bulk merge |

### Branches

Verified ancestry against all 87 reachable commits of main `f62cd5b0315dc576fc500e2b383e22d2702eea88`: the returned graph is parent-complete. 31 retained branches already have their exact tips in main. The 15 legacy PR heads, 2 contributor heads and organization head are not ancestors of that main. Ancestry does not prove feature parity, scientific acceptance or safe deletion. No branch was deleted or renamed.

<details>
<summary>Shared baseline (1)</summary>

| Branch | Tip at snapshot | Linked open PR |
| --- | --- | --- |
| `main` | [`f62cd5b0315d`](https://github.com/Ayham823/MenuAR-AI/commit/f62cd5b0315dc576fc500e2b383e22d2702eea88) | — |

</details>

<details>
<summary>Organization only (1)</summary>

| Branch | Tip at snapshot | Linked open PR |
| --- | --- | --- |
| `docs/p03-integrated-baseline` | [`060c6cb79b41`](https://github.com/Ayham823/MenuAR-AI/commit/060c6cb79b41b29cec3efea84c78de18894c3df8) | [#196](https://github.com/Ayham823/MenuAR-AI/pull/196) |

</details>

<details>
<summary>Contributor work — paused, not integrated (2)</summary>

| Branch | Tip at snapshot | Linked open PR |
| --- | --- | --- |
| `mohanad/image-thumbnails` | [`a752a1aab2e9`](https://github.com/Ayham823/MenuAR-AI/commit/a752a1aab2e9286d86c22607f15652e6f6ea1c9c) | [#187](https://github.com/Ayham823/MenuAR-AI/pull/187) |
| `mohanad/p03-layered-view-trial` | [`dc2c8bccbfd8`](https://github.com/Ayham823/MenuAR-AI/commit/dc2c8bccbfd8d06d0e4fa938715e8b471f3ba153) | [#194](https://github.com/Ayham823/MenuAR-AI/pull/194) |

</details>

<details>
<summary>Legacy PR — reference only, not integrated by ancestry (15)</summary>

| Branch | Tip at snapshot | Linked open PR |
| --- | --- | --- |
| `chore/g0-foundation` | [`8f9679c2ef48`](https://github.com/Ayham823/MenuAR-AI/commit/8f9679c2ef48607e9af357e95db6207f95022141) | [#127](https://github.com/Ayham823/MenuAR-AI/pull/127) |
| `docs/study-guide` | [`59adaddff4fb`](https://github.com/Ayham823/MenuAR-AI/commit/59adaddff4fbfbb917785f90e219d73c095d05d3) | [#134](https://github.com/Ayham823/MenuAR-AI/pull/134) |
| `feat/data-manifest-contract` | [`47d033b9ebb3`](https://github.com/Ayham823/MenuAR-AI/commit/47d033b9ebb3cce14824e34a2f4e4a6f6cbc91ad) | [#130](https://github.com/Ayham823/MenuAR-AI/pull/130) |
| `feat/dish-review-ownership` | [`fcc9c6e5285c`](https://github.com/Ayham823/MenuAR-AI/commit/fcc9c6e5285c90015afcdd9a4679e0a1014affe6) | [#132](https://github.com/Ayham823/MenuAR-AI/pull/132) |
| `feat/faar-development-pilot` | [`13bf5d2f3c91`](https://github.com/Ayham823/MenuAR-AI/commit/13bf5d2f3c913c866a25279f2d2cc9e5cb27b90f) | [#135](https://github.com/Ayham823/MenuAR-AI/pull/135) |
| `feat/food-evolution-validation` | [`0621f7d51cea`](https://github.com/Ayham823/MenuAR-AI/commit/0621f7d51cea7240fe4b9b94c077d6e66eb0cc3f) | [#143](https://github.com/Ayham823/MenuAR-AI/pull/143) |
| `feat/generated-quick-look` | [`d0d1e3a13346`](https://github.com/Ayham823/MenuAR-AI/commit/d0d1e3a1334634256925f2576c59edf7e8dfad1a) | [#140](https://github.com/Ayham823/MenuAR-AI/pull/140) |
| `feat/measured-plate-scale` | [`3f63287efb8f`](https://github.com/Ayham823/MenuAR-AI/commit/3f63287efb8f219917738e356c7b8cef85815482) | [#141](https://github.com/Ayham823/MenuAR-AI/pull/141) |
| `feat/mock-upload-pipeline` | [`2ed02e9de5d3`](https://github.com/Ayham823/MenuAR-AI/commit/2ed02e9de5d394245b244d9687fe408403819d32) | [#131](https://github.com/Ayham823/MenuAR-AI/pull/131) |
| `feat/project-control` | [`b5a595505059`](https://github.com/Ayham823/MenuAR-AI/commit/b5a59550505907af829c922cf7835d2571eb1ed4) | [#138](https://github.com/Ayham823/MenuAR-AI/pull/138) |
| `feat/project-showcase` | [`10dae6680cff`](https://github.com/Ayham823/MenuAR-AI/commit/10dae6680cff050b6df3ac5c5464c89c010df20a) | [#139](https://github.com/Ayham823/MenuAR-AI/pull/139) |
| `feat/public-menu-qr` | [`ed702eb7f8de`](https://github.com/Ayham823/MenuAR-AI/commit/ed702eb7f8decafefd9acde83216de06fe46be84) | [#136](https://github.com/Ayham823/MenuAR-AI/pull/136) |
| `feat/research-phases-0-11` | [`a58ed96d54bc`](https://github.com/Ayham823/MenuAR-AI/commit/a58ed96d54bc6ae725658dcb387a1172b2c9fff7) | [#133](https://github.com/Ayham823/MenuAR-AI/pull/133) |
| `feat/triposr-worker` | [`c27a8394e27e`](https://github.com/Ayham823/MenuAR-AI/commit/c27a8394e27ed2d7eb91816b768f896f47ed8f92) | [#137](https://github.com/Ayham823/MenuAR-AI/pull/137) |
| `feat/unified-upload-preview` | [`e61967e1d67d`](https://github.com/Ayham823/MenuAR-AI/commit/e61967e1d67dc9adab4d2bce9b71bfc4c8f627f5) | [#142](https://github.com/Ayham823/MenuAR-AI/pull/142) |

</details>

<details>
<summary>Merged history — exact tips already reachable from main (31)</summary>

| Branch | Tip at snapshot | Linked open PR |
| --- | --- | --- |
| `chore/cr-017-multi-device-readiness` | [`6ceb0ed95a11`](https://github.com/Ayham823/MenuAR-AI/commit/6ceb0ed95a1168dc11b0bb006a3f3369fdf6cad0) | — |
| `chore/stage-02-foundation` | [`49a1fe99a5e1`](https://github.com/Ayham823/MenuAR-AI/commit/49a1fe99a5e11231831176b515b693a1ff6fa653) | — |
| `docs/cr-005-result-driven-learning` | [`f01491bb7586`](https://github.com/Ayham823/MenuAR-AI/commit/f01491bb75869203f03363148b9eaf5c651d683d) | — |
| `docs/cr-006-evolvable-architecture` | [`b9bbd2974868`](https://github.com/Ayham823/MenuAR-AI/commit/b9bbd297486887dc67f07b53d9ff5ad3e7b36fa7) | — |
| `docs/cr-007-unified-stage-06-handoff` | [`c338ae2b98d9`](https://github.com/Ayham823/MenuAR-AI/commit/c338ae2b98d907d7d2f4b05659e8522d8fe8b0db) | — |
| `docs/cr-008-external-ai-results-only` | [`3ae5bce0c0c8`](https://github.com/Ayham823/MenuAR-AI/commit/3ae5bce0c0c8599b624dd84f54e9943e550a5fc0) | — |
| `docs/stage-01-baseline` | [`88c44c2c4396`](https://github.com/Ayham823/MenuAR-AI/commit/88c44c2c439606404a2677130a79aa29c23f9d47) | — |
| `docs/stage-01-planning` | [`b085c62e15e9`](https://github.com/Ayham823/MenuAR-AI/commit/b085c62e15e909052fcdb5b8a37ddf460695e29c) | — |
| `docs/stage-03-early-research` | [`39cfab37e243`](https://github.com/Ayham823/MenuAR-AI/commit/39cfab37e243748e68b76b0622dfe4b344cc1645) | — |
| `docs/stage-10-literature-research-gap` | [`675ce0281598`](https://github.com/Ayham823/MenuAR-AI/commit/675ce02815981687189578b178e9083b34073848) | — |
| `docs/stage-11-open-source-assessment` | [`a2e8f28608bc`](https://github.com/Ayham823/MenuAR-AI/commit/a2e8f28608bcfee81acc41d0279703516c8763ca) | — |
| `docs/stage-12-model-technology-research` | [`17d47fabf86d`](https://github.com/Ayham823/MenuAR-AI/commit/17d47fabf86dd626591b628b6e7c012af24676d3) | — |
| `docs/stage-13-data-protocol-licensing` | [`634bcc80a46f`](https://github.com/Ayham823/MenuAR-AI/commit/634bcc80a46fee300093f73f694d17b4b5905820) | — |
| `docs/stage-14-dataset-execution-plan` | [`a818808c3010`](https://github.com/Ayham823/MenuAR-AI/commit/a818808c3010b52f75bf410805b520a815c42450) | — |
| `docs/stage-14-exploratory-evidence` | [`59ff39fe85cf`](https://github.com/Ayham823/MenuAR-AI/commit/59ff39fe85cfe03bf0ba4fc38d2b281c74cd21cd) | — |
| `docs/team-coordination-entrypoint` | [`f32dfaac17d8`](https://github.com/Ayham823/MenuAR-AI/commit/f32dfaac17d8c11f71fa8edf31cf5e5d9649e96d) | — |
| `feat/p01-integrated-engine-execution` | [`5aca129bd750`](https://github.com/Ayham823/MenuAR-AI/commit/5aca129bd75099027e0996af63c61e0b7663284a) | — |
| `feat/p02-recovery-p03-spatial` | [`6002fe071517`](https://github.com/Ayham823/MenuAR-AI/commit/6002fe071517444b17bb7d50ef567b0c56cdab27) | — |
| `feat/p02-triposr-comparator` | [`efeda9cd5b05`](https://github.com/Ayham823/MenuAR-AI/commit/efeda9cd5b05fc808a47ea72947752a4f319bb27) | — |
| `feat/p03-incremental-coverage` | [`9676f86a7cda`](https://github.com/Ayham823/MenuAR-AI/commit/9676f86a7cda21ad8aa22ea9d91b7d3d08cbb2eb) | — |
| `feat/stage-04-provisional-contracts` | [`76a0cb4280ef`](https://github.com/Ayham823/MenuAR-AI/commit/76a0cb4280efa5d65b13dfe9a5f97c2249a9f19f) | — |
| `feat/stage-05-backend-foundation` | [`0d82613663ac`](https://github.com/Ayham823/MenuAR-AI/commit/0d82613663ac6eac04c72980e1fe7cc64fe7e2e0) | — |
| `feat/stage-06-rdls-foundation` | [`f2b4e39a3eb4`](https://github.com/Ayham823/MenuAR-AI/commit/f2b4e39a3eb46c603e7e052897920c5aa069f9be) | — |
| `feat/stage-07-design-control-center` | [`531da3cf1d5c`](https://github.com/Ayham823/MenuAR-AI/commit/531da3cf1d5c860fff4d44fd5750f87eda68c742) | — |
| `feat/stage-08-testing-security-operations` | [`0ffeeb902865`](https://github.com/Ayham823/MenuAR-AI/commit/0ffeeb902865b2221b7ddc1075c1d72412b8584b) | — |
| `feat/stage-09-foundation-integration` | [`83edd8ea5461`](https://github.com/Ayham823/MenuAR-AI/commit/83edd8ea5461913b00a9bfd22773b831a1db0e0f) | — |
| `feat/stage-14-blender-automation` | [`5f68607590ab`](https://github.com/Ayham823/MenuAR-AI/commit/5f68607590ab2df38419e6ce379d6e6c9282d173) | — |
| `feat/stage-14-data-pipeline` | [`421bcee292a7`](https://github.com/Ayham823/MenuAR-AI/commit/421bcee292a7cbf47bfacf30edb1cbfa5783b26c) | — |
| `feat/stage-14-external-datasets` | [`caefb221f26d`](https://github.com/Ayham823/MenuAR-AI/commit/caefb221f26d510e7fa8f866f9e290dce7775943) | — |
| `feat/stage-14-qualified-intake` | [`4900c1d1b876`](https://github.com/Ayham823/MenuAR-AI/commit/4900c1d1b876d588998deb1b2906a65e6e1499ca) | — |
| `integration/p01-p03-premerge` | [`6a2e49ff2457`](https://github.com/Ayham823/MenuAR-AI/commit/6a2e49ff24572712037226080fc987bba673e5a0) | — |

</details>

### Issues

The old gate labels G0–G6 are a historical numbering system, not the formal G01–G07 gates. All 147 open issue IDs are indexed below. Original labels and bodies remain unchanged; only Project Home has been reorganized. These groupings do not decide whether any obligation is complete.

<details>
<summary>Project Home (1)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#189](https://github.com/Ayham823/MenuAR-AI/issues/189) | MenuAR AI — Project Home \| Development paused for organization | status:blocked |

</details>

<details>
<summary>Current stage — paused (1)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#180](https://github.com/Ayham823/MenuAR-AI/issues/180) | [CR-018] Register Stage 13; Stage 14 dataset execution planning only | Not labelled |

</details>

<details>
<summary>Open readiness obligations — paused (1)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#177](https://github.com/Ayham823/MenuAR-AI/issues/177) | [CR-017] Pre-Stage 13 engineering readiness and multi-device collaboration | Not labelled |

</details>

<details>
<summary>Decision history and unresolved obligations (16)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#146](https://github.com/Ayham823/MenuAR-AI/issues/146) | [CR-001] Stage 01 acceptance and limited Stage 02 entry exception | Not labelled |
| [#148](https://github.com/Ayham823/MenuAR-AI/issues/148) | [CR-002] Stage 02 technical acceptance and limited Stage 03 research entry | Not labelled |
| [#150](https://github.com/Ayham823/MenuAR-AI/issues/150) | [CR-003] Stage 03 preliminary research registration and limited Stage 04 entry | Not labelled |
| [#152](https://github.com/Ayham823/MenuAR-AI/issues/152) | [CR-004] Stage 04 provisional contract registration and limited Stage 05 entry | Not labelled |
| [#154](https://github.com/Ayham823/MenuAR-AI/issues/154) | [CR-005] Result-Driven Learning System (RDLS) — reference-aware learning and evaluation | Not labelled |
| [#156](https://github.com/Ayham823/MenuAR-AI/issues/156) | [CR-006] Evolvable architecture and evidence-constrained hybrid AI design | Not labelled |
| [#158](https://github.com/Ayham823/MenuAR-AI/issues/158) | [CR-007] Register Stage 05 and approved provisional extensions; limited Stage 06 entry | Not labelled |
| [#160](https://github.com/Ayham823/MenuAR-AI/issues/160) | [CR-008] External AI results only — no direct GPT or Claude integration | Not labelled |
| [#163](https://github.com/Ayham823/MenuAR-AI/issues/163) | [CR-009] Register CR-008 and Stage 06; bounded Stage 07 entry | Not labelled |
| [#165](https://github.com/Ayham823/MenuAR-AI/issues/165) | [CR-010] Research-first scope — defer accounts and restaurant development | Not labelled |
| [#166](https://github.com/Ayham823/MenuAR-AI/issues/166) | [CR-011] Register Stage 07 and CR-010; bounded Stage 08 entry | Not labelled |
| [#168](https://github.com/Ayham823/MenuAR-AI/issues/168) | [CR-012] Register Stage 08; bounded Stage 09 foundation integration | Not labelled |
| [#170](https://github.com/Ayham823/MenuAR-AI/issues/170) | [CR-013] Register Stage 09; bounded Stage 10 literature review and research gap | Not labelled |
| [#172](https://github.com/Ayham823/MenuAR-AI/issues/172) | [CR-014] Register Stage 10; bounded Stage 11 open-source project assessment | Not labelled |
| [#174](https://github.com/Ayham823/MenuAR-AI/issues/174) | [CR-015] Register Stage 11; bounded Stage 12 model and technology research | Not labelled |
| [#176](https://github.com/Ayham823/MenuAR-AI/issues/176) | [CR-016] Register Stage 12; bounded Stage 13 data protocol and licensing | Not labelled |

</details>

<details>
<summary>Historical coordination (3)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#1](https://github.com/Ayham823/MenuAR-AI/issues/1) | [TEAM] Two-person execution and coordination | Not labelled |
| [#128](https://github.com/Ayham823/MenuAR-AI/issues/128) | [P1] Data, model training and FAAR | Not labelled |
| [#129](https://github.com/Ayham823/MenuAR-AI/issues/129) | [P2] Platform and independent evaluation | Not labelled |

</details>

<details>
<summary>Old gate G6 (18)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#109](https://github.com/Ayham823/MenuAR-AI/issues/109) | [G6-01] Document the final architecture as implemented | status:todo |
| [#110](https://github.com/Ayham823/MenuAR-AI/issues/110) | [G6-02] Document FAAR and the limits of its contribution | status:todo |
| [#111](https://github.com/Ayham823/MenuAR-AI/issues/111) | [G6-03] Document the dataset, rights and splits | status:todo |
| [#112](https://github.com/Ayham823/MenuAR-AI/issues/112) | [G6-04] Write the experimental methodology and settings | status:todo |
| [#113](https://github.com/Ayham823/MenuAR-AI/issues/113) | [G6-05] Write the literature review with precise references | status:todo |
| [#114](https://github.com/Ayham823/MenuAR-AI/issues/114) | [G6-06] Write the abstract, problem and contribution | status:todo |
| [#115](https://github.com/Ayham823/MenuAR-AI/issues/115) | [G6-07] Report H1 and H2 results and statistical analysis | status:todo |
| [#116](https://github.com/Ayham823/MenuAR-AI/issues/116) | [G6-08] Report limitations and negative results | status:todo |
| [#117](https://github.com/Ayham823/MenuAR-AI/issues/117) | [G6-09] Write complete installation and operating instructions | status:todo |
| [#118](https://github.com/Ayham823/MenuAR-AI/issues/118) | [G6-10] Complete source documentation and CI audit | status:todo |
| [#119](https://github.com/Ayham823/MenuAR-AI/issues/119) | [G6-11] Package the experiment reproduction materials | status:in-progress |
| [#120](https://github.com/Ayham823/MenuAR-AI/issues/120) | [G6-12] Audit evidence links and hashes | status:todo |
| [#121](https://github.com/Ayham823/MenuAR-AI/issues/121) | [G6-13] Prepare the full user workflow demo | status:in-progress |
| [#122](https://github.com/Ayham823/MenuAR-AI/issues/122) | [G6-14] Test network and processing failure recovery | status:todo |
| [#123](https://github.com/Ayham823/MenuAR-AI/issues/123) | [G6-15] Prepare the Hebrew presentation with original results | status:todo |
| [#124](https://github.com/Ayham823/MenuAR-AI/issues/124) | [G6-16] Conduct an independent handoff test | status:todo |
| [#125](https://github.com/Ayham823/MenuAR-AI/issues/125) | [G6-17] Confirm submission requirements and deadline | status:todo |
| [#126](https://github.com/Ayham823/MenuAR-AI/issues/126) | [G6-18] Review G6 and create a documented release | status:todo |

</details>

<details>
<summary>Old gate G5 (18)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#91](https://github.com/Ayham823/MenuAR-AI/issues/91) | [G5-01] Freeze checkpoints, configuration and renderer | status:todo |
| [#92](https://github.com/Ayham823/MenuAR-AI/issues/92) | [G5-02] Audit exposure to the locked test set | status:todo |
| [#93](https://github.com/Ayham823/MenuAR-AI/issues/93) | [G5-03] Run the locked test for the original E0 model | status:todo |
| [#94](https://github.com/Ayham823/MenuAR-AI/issues/94) | [G5-04] Run the locked test for standard fine-tuning E1 | status:todo |
| [#95](https://github.com/Ayham823/MenuAR-AI/issues/95) | [G5-05] Run the locked test for FAAR E1-F | status:todo |
| [#96](https://github.com/Ayham823/MenuAR-AI/issues/96) | [G5-06] Analyze H1 using paired comparisons by object | status:todo |
| [#97](https://github.com/Ayham823/MenuAR-AI/issues/97) | [G5-07] Analyze H2 as the secondary comparison | status:todo |
| [#98](https://github.com/Ayham823/MenuAR-AI/issues/98) | [G5-08] Summarize E3 and the isolated component effect | status:todo |
| [#99](https://github.com/Ayham823/MenuAR-AI/issues/99) | [G5-09] Evaluate geometry when valid ground truth exists | status:todo |
| [#100](https://github.com/Ayham823/MenuAR-AI/issues/100) | [G5-10] Conduct blinded human evaluation using a rubric | status:todo |
| [#101](https://github.com/Ayham823/MenuAR-AI/issues/101) | [G5-11] Analyze failures and bias by food category | status:todo |
| [#102](https://github.com/Ayham823/MenuAR-AI/issues/102) | [G5-12] Measure runtime, VRAM, GLB size and device performance | status:in-progress |
| [#103](https://github.com/Ayham823/MenuAR-AI/issues/103) | [G5-13] Complete Android and iOS AR verification | status:todo |
| [#104](https://github.com/Ayham823/MenuAR-AI/issues/104) | [G5-14] Restore the checkpoint in a fresh environment | status:in-progress |
| [#105](https://github.com/Ayham823/MenuAR-AI/issues/105) | [G5-15] Audit licensing, privacy and secrets | status:todo |
| [#106](https://github.com/Ayham823/MenuAR-AI/issues/106) | [G5-16] Independently review results and calculations | status:todo |
| [#107](https://github.com/Ayham823/MenuAR-AI/issues/107) | [G5-17] Lock results and prevent tuning on test outcomes | status:todo |
| [#108](https://github.com/Ayham823/MenuAR-AI/issues/108) | [G5-18] Review G5 and document negative results | status:todo |

</details>

<details>
<summary>Old gate G4 (24)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#67](https://github.com/Ayham823/MenuAR-AI/issues/67) | [G4-01] Build the image upload interface and error handling | status:in-progress |
| [#68](https://github.com/Ayham823/MenuAR-AI/issues/68) | [G4-02] Build the upload API and validate files and limits | status:in-progress |
| [#69](https://github.com/Ayham823/MenuAR-AI/issues/69) | [G4-03] Create jobs and track their states | status:in-progress |
| [#70](https://github.com/Ayham823/MenuAR-AI/issues/70) | [G4-04] Run the worker outside the HTTP request | status:in-progress |
| [#71](https://github.com/Ayham823/MenuAR-AI/issues/71) | [G4-05] Store manifests and GLB assets with access controls | status:in-progress |
| [#72](https://github.com/Ayham823/MenuAR-AI/issues/72) | [G4-06] Design the database and implement migrations | status:in-progress |
| [#73](https://github.com/Ayham823/MenuAR-AI/issues/73) | [G4-07] Implement preprocessing and food masks | status:in-progress |
| [#74](https://github.com/Ayham823/MenuAR-AI/issues/74) | [G4-08] Export meshes and textures to GLB | status:in-progress |
| [#75](https://github.com/Ayham823/MenuAR-AI/issues/75) | [G4-09] Validate GLB and enforce file size limits | status:in-progress |
| [#76](https://github.com/Ayham823/MenuAR-AI/issues/76) | [G4-10] Build a browser 3D viewer | status:in-progress |
| [#77](https://github.com/Ayham823/MenuAR-AI/issues/77) | [G4-11] Build the QR menu with approval before publication | status:in-progress |
| [#78](https://github.com/Ayham823/MenuAR-AI/issues/78) | [G4-12] Test AR on an Android device | status:todo |
| [#79](https://github.com/Ayham823/MenuAR-AI/issues/79) | [G4-13] Test AR on an iPhone | status:in-progress |
| [#80](https://github.com/Ayham823/MenuAR-AI/issues/80) | [G4-14] Run full E1 training with pinned settings | status:todo |
| [#81](https://github.com/Ayham823/MenuAR-AI/issues/81) | [G4-15] Run full E1-F training under matched conditions | status:todo |
| [#82](https://github.com/Ayham823/MenuAR-AI/issues/82) | [G4-16] Run the E3 ablation on development data | status:in-progress |
| [#83](https://github.com/Ayham823/MenuAR-AI/issues/83) | [G4-17] Run the E2 preprocessing comparison | status:in-progress |
| [#84](https://github.com/Ayham823/MenuAR-AI/issues/84) | [G4-18] Implement paired evaluation for E0, E1 and E1-F | status:todo |
| [#85](https://github.com/Ayham823/MenuAR-AI/issues/85) | [G4-19] Implement experiment and run manifests | status:todo |
| [#86](https://github.com/Ayham823/MenuAR-AI/issues/86) | [G4-20] Verify the workflow from upload to viewing | status:in-progress |
| [#87](https://github.com/Ayham823/MenuAR-AI/issues/87) | [G4-21] Prepare a quality report for human review | status:todo |
| [#88](https://github.com/Ayham823/MenuAR-AI/issues/88) | [G4-22] Enforce ownership and asset access controls | status:review |
| [#89](https://github.com/Ayham823/MenuAR-AI/issues/89) | [G4-23] Test the application with clearly marked mock outputs | status:todo |
| [#90](https://github.com/Ayham823/MenuAR-AI/issues/90) | [G4-24] Review G4 and independently reproduce a small run | status:todo |

</details>

<details>
<summary>Old gate G3 (16)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#51](https://github.com/Ayham823/MenuAR-AI/issues/51) | [G3-01] Implement a reproducible data loader | status:todo |
| [#52](https://github.com/Ayham823/MenuAR-AI/issues/52) | [G3-02] Run the standard fine-tuning pilot E1 | status:in-progress |
| [#53](https://github.com/Ayham823/MenuAR-AI/issues/53) | [G3-03] Compute difficulty features from training data | status:todo |
| [#54](https://github.com/Ayham823/MenuAR-AI/issues/54) | [G3-04] Implement difficulty and category balanced sampling | status:review |
| [#55](https://github.com/Ayham823/MenuAR-AI/issues/55) | [G3-05] Smooth and update difficulty scores | status:todo |
| [#56](https://github.com/Ayham823/MenuAR-AI/issues/56) | [G3-06] Test category balance and rare-category behavior | status:todo |
| [#57](https://github.com/Ayham823/MenuAR-AI/issues/57) | [G3-07] Run the FAAR fine-tuning pilot | status:in-progress |
| [#58](https://github.com/Ayham823/MenuAR-AI/issues/58) | [G3-08] Match the training budget for E1 and E1-F | status:todo |
| [#59](https://github.com/Ayham823/MenuAR-AI/issues/59) | [G3-09] Evaluate both pilots on development data | status:todo |
| [#60](https://github.com/Ayham823/MenuAR-AI/issues/60) | [G3-10] Check training stability, crashes and NaNs | status:todo |
| [#61](https://github.com/Ayham823/MenuAR-AI/issues/61) | [G3-11] Choose one component for the E3 ablation | status:todo |
| [#62](https://github.com/Ayham823/MenuAR-AI/issues/62) | [G3-12] Estimate the full training budget | status:todo |
| [#63](https://github.com/Ayham823/MenuAR-AI/issues/63) | [G3-13] Pin configuration, seeds and dataset hashes | status:todo |
| [#64](https://github.com/Ayham823/MenuAR-AI/issues/64) | [G3-14] Resolve remaining camera and LPIPS issues | status:todo |
| [#65](https://github.com/Ayham823/MenuAR-AI/issues/65) | [G3-15] Decide whether to start full training | status:todo |
| [#66](https://github.com/Ayham823/MenuAR-AI/issues/66) | [G3-16] Review the two pilot runs and close G3 | status:todo |

</details>

<details>
<summary>Old gate G2 (16)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#35](https://github.com/Ayham823/MenuAR-AI/issues/35) | [G2-01] Decide whether reconstruction includes the plate | status:in-progress |
| [#36](https://github.com/Ayham823/MenuAR-AI/issues/36) | [G2-02] Select the model and trainable stage | status:todo |
| [#37](https://github.com/Ayham823/MenuAR-AI/issues/37) | [G2-03] Define a separate development pilot | status:todo |
| [#38](https://github.com/Ayham823/MenuAR-AI/issues/38) | [G2-04] Define data identities, hashes and provenance | status:in-progress |
| [#39](https://github.com/Ayham823/MenuAR-AI/issues/39) | [G2-05] Split the dataset by dish or object identity | status:in-progress |
| [#40](https://github.com/Ayham823/MenuAR-AI/issues/40) | [G2-06] Audit duplicates and split leakage | status:in-progress |
| [#41](https://github.com/Ayham823/MenuAR-AI/issues/41) | [G2-07] Define difficulty scoring using training data only | status:todo |
| [#42](https://github.com/Ayham823/MenuAR-AI/issues/42) | [G2-08] Define rendering cameras, masks and alignment | status:todo |
| [#43](https://github.com/Ayham823/MenuAR-AI/issues/43) | [G2-09] Validate LPIPS as a primary metric candidate | status:in-progress |
| [#44](https://github.com/Ayham823/MenuAR-AI/issues/44) | [G2-10] Define supplemental and geometry metrics | status:todo |
| [#45](https://github.com/Ayham823/MenuAR-AI/issues/45) | [G2-11] Fix H1, H2, E2 and the E3 ablation component | status:in-progress |
| [#46](https://github.com/Ayham823/MenuAR-AI/issues/46) | [G2-12] Define seeds, failure policy and paired analysis | status:todo |
| [#47](https://github.com/Ayham823/MenuAR-AI/issues/47) | [G2-13] Freeze the mock API contract and job states | status:review |
| [#48](https://github.com/Ayham823/MenuAR-AI/issues/48) | [G2-14] Verify the end-to-end mock workflow | status:review |
| [#49](https://github.com/Ayham823/MenuAR-AI/issues/49) | [G2-15] Record the algorithm decision and optional loss alternative | status:todo |
| [#50](https://github.com/Ayham823/MenuAR-AI/issues/50) | [G2-16] Review G2 and freeze the data and protocol | status:todo |

</details>

<details>
<summary>Old gate G1 (15)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#20](https://github.com/Ayham823/MenuAR-AI/issues/20) | [G1-01] Select a licensed feasibility data sample | status:in-progress |
| [#21](https://github.com/Ayham823/MenuAR-AI/issues/21) | [G1-02] Inspect mesh, texture and camera files | status:in-progress |
| [#22](https://github.com/Ayham823/MenuAR-AI/issues/22) | [G1-03] Run Pixal3D inference and measure resources | status:todo |
| [#23](https://github.com/Ayham823/MenuAR-AI/issues/23) | [G1-04] Pin the Pixal3D branch, commit and weights | status:todo |
| [#24](https://github.com/Ayham823/MenuAR-AI/issues/24) | [G1-05] Run InstantMesh inference and measure resources | status:todo |
| [#25](https://github.com/Ayham823/MenuAR-AI/issues/25) | [G1-06] Verify input and camera compatibility | status:todo |
| [#26](https://github.com/Ayham823/MenuAR-AI/issues/26) | [G1-07] Identify a trainable stage or adapter | status:in-progress |
| [#27](https://github.com/Ayham823/MenuAR-AI/issues/27) | [G1-08] Verify forward and backward passes on a real model | status:todo |
| [#28](https://github.com/Ayham823/MenuAR-AI/issues/28) | [G1-09] Verify parameter changes after an optimizer step | status:todo |
| [#29](https://github.com/Ayham823/MenuAR-AI/issues/29) | [G1-10] Save a checkpoint and resume training | status:todo |
| [#30](https://github.com/Ayham823/MenuAR-AI/issues/30) | [G1-11] Measure memory and time for a training step | status:todo |
| [#31](https://github.com/Ayham823/MenuAR-AI/issues/31) | [G1-12] Inspect mesh, texture and GLB quality | status:in-progress |
| [#32](https://github.com/Ayham823/MenuAR-AI/issues/32) | [G1-13] Compare candidate models in a decision record | status:review |
| [#33](https://github.com/Ayham823/MenuAR-AI/issues/33) | [G1-14] Define a fallback if feasibility fails | status:todo |
| [#34](https://github.com/Ayham823/MenuAR-AI/issues/34) | [G1-15] Review G1 evidence and record the gate decision | status:todo |

</details>

<details>
<summary>Old gate G0 (18)</summary>

| Issue | Original title | Recorded status label |
| --- | --- | --- |
| [#2](https://github.com/Ayham823/MenuAR-AI/issues/2) | [G0-01] Document supervisor approval status and meeting topics | status:todo |
| [#3](https://github.com/Ayham823/MenuAR-AI/issues/3) | [G0-02] Define the MVP scope and deferred features | status:in-progress |
| [#4](https://github.com/Ayham823/MenuAR-AI/issues/4) | [G0-03] Define H1, H2 and the role of FAAR | status:in-progress |
| [#5](https://github.com/Ayham823/MenuAR-AI/issues/5) | [G0-04] Verify the independent repository and project baseline | status:in-progress |
| [#6](https://github.com/Ayham823/MenuAR-AI/issues/6) | [G0-05] Define branches, pull requests and main protection | status:in-progress |
| [#7](https://github.com/Ayham823/MenuAR-AI/issues/7) | [G0-06] Adopt adjacent documentation for source files | status:review |
| [#8](https://github.com/Ayham823/MenuAR-AI/issues/8) | [G0-07] Run the source documentation check in CI | status:review |
| [#9](https://github.com/Ayham823/MenuAR-AI/issues/9) | [G0-08] Record team skills and learning gaps | status:todo |
| [#10](https://github.com/Ayham823/MenuAR-AI/issues/10) | [G0-09] Assign workstream leads and peer reviewers | status:todo |
| [#11](https://github.com/Ayham823/MenuAR-AI/issues/11) | [G0-10] Link learning objectives to exercises and evidence | status:todo |
| [#12](https://github.com/Ayham823/MenuAR-AI/issues/12) | [G0-11] Set up GitHub Issues and the definition of done | status:review |
| [#13](https://github.com/Ayham823/MenuAR-AI/issues/13) | [G0-12] Inspect MetaFood3D access and license terms | status:blocked |
| [#14](https://github.com/Ayham823/MenuAR-AI/issues/14) | [G0-13] Check model, weight and dependency licenses | status:todo |
| [#15](https://github.com/Ayham823/MenuAR-AI/issues/15) | [G0-14] Record available hardware and assess GPU options | status:in-progress |
| [#16](https://github.com/Ayham823/MenuAR-AI/issues/16) | [G0-15] Estimate compute and storage costs and budget | status:todo |
| [#17](https://github.com/Ayham823/MenuAR-AI/issues/17) | [G0-16] Prepare reproducible Python, Node and Docker environments | status:in-progress |
| [#18](https://github.com/Ayham823/MenuAR-AI/issues/18) | [G0-17] Establish risk, decision and evidence logs | status:in-progress |
| [#19](https://github.com/Ayham823/MenuAR-AI/issues/19) | [G0-18] Review G0 with the supervisor and record the outcome | status:todo |

</details>

## Earlier execution history (preserved)

<details>
<summary>Original execution history</summary>

# Execution history — evidence index

Keep earlier decisions and artifacts intact. Use live Git history and exact-head PR/CI receipts, not this index as a certificate.

- [Unified execution plan and registered earlier stages](../00-project/CR-007-UNIFIED-EXECUTION-PLAN.md).
- [Stage 09 integration #169](https://github.com/Ayham823/MenuAR-AI/pull/169); [Stage 10 #171](https://github.com/Ayham823/MenuAR-AI/pull/171); [Stage 11 #173](https://github.com/Ayham823/MenuAR-AI/pull/173); [Stage 12 #175](https://github.com/Ayham823/MenuAR-AI/pull/175); [CR-017 #178](https://github.com/Ayham823/MenuAR-AI/pull/178); [Stage 13 #179](https://github.com/Ayham823/MenuAR-AI/pull/179).
- [Stage 14 planning #181](https://github.com/Ayham823/MenuAR-AI/pull/181), [authored pipeline #182](https://github.com/Ayham823/MenuAR-AI/pull/182), [Blender #183](https://github.com/Ayham823/MenuAR-AI/pull/183), [external adapters #184](https://github.com/Ayham823/MenuAR-AI/pull/184), [native qualification #185](https://github.com/Ayham823/MenuAR-AI/pull/185), [exploratory evidence #186](https://github.com/Ayham823/MenuAR-AI/pull/186). See exact [merge CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/47547237806).
- [CR-017 #177](https://github.com/Ayham823/MenuAR-AI/issues/177) and [Stage 14 #180](https://github.com/Ayham823/MenuAR-AI/issues/180) contain current decisions and teammate reports. [Draft #187](https://github.com/Ayham823/MenuAR-AI/pull/187) preserves teammate work, not accepted implementation.
- Historical ZIP contains approved orientation snapshot and local evidence inventory; original private archives and raw receipts remain with designated custodians. Do not publish them as part of this index.

Update accepted status and next work rather than repeating the entire history.


</details>
