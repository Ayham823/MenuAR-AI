# What happens to the old pull requests and issues (Q20)

The owner approved closing them on 25 December 2026 after the useful parts are moved, and confirmed it
on 26 December. The issues closed with #260 that day, and the pull requests after #261. Closing
deletes nothing: every branch, comment and file stays and can be reopened.

## Pull requests

| Pull request | Decision | What is still useful, and where it goes |
| --- | --- | --- |
| [#127](https://github.com/Ayham823/MenuAR-AI/pull/127) | Replaced | Two fixed workstreams. Replaced by one queue with claims. |
| [#130](https://github.com/Ayham823/MenuAR-AI/pull/130) | Later | Check that no dish is in both training and validation: Q30. |
| [#131](https://github.com/Ayham823/MenuAR-AI/pull/131) | Replaced | Upload, worker and preview exist in main. |
| [#132](https://github.com/Ayham823/MenuAR-AI/pull/132) | Later | Approve a dish before customers see it: Q57. Accounts: Q65. |
| [#133](https://github.com/Ayham823/MenuAR-AI/pull/133) | Later | TripoSR from one photo, for unseen parts: Q42. |
| [#134](https://github.com/Ayham823/MenuAR-AI/pull/134) | Replaced | Old study guide. The current one is internal. |
| [#135](https://github.com/Ayham823/MenuAR-AI/pull/135) | Later | FAAR pilot with its nine runs: Q53. |
| [#136](https://github.com/Ayham823/MenuAR-AI/pull/136) | Later | Public menu and QR: Q57. |
| [#137](https://github.com/Ayham823/MenuAR-AI/pull/137) | Later | TripoSR in the worker: Q42. |
| [#138](https://github.com/Ayham823/MenuAR-AI/pull/138) | Replaced | Project dashboard. Replaced by the Master Control Center. |
| [#139](https://github.com/Ayham823/MenuAR-AI/pull/139) | Later | A page and QR for each presented result: Q56. |
| [#140](https://github.com/Ayham823/MenuAR-AI/pull/140) | Later | USDZ export exists in main. The AR checks go to Q54. |
| [#141](https://github.com/Ayham823/MenuAR-AI/pull/141) | Later | Real size from a measured plate: Q44. |
| [#142](https://github.com/Ayham823/MenuAR-AI/pull/142) | Replaced | Gallery and upload in one address exist in main. |
| [#143](https://github.com/Ayham823/MenuAR-AI/pull/143) | Later | Size from a known reference and the plate outline: Q44. |
| [#233](https://github.com/Ayham823/MenuAR-AI/pull/233) | Later | A result page for each run and a comparison of two runs: Q66. |
| [#234](https://github.com/Ayham823/MenuAR-AI/pull/234) | Moved | Two food separation methods and their comparison are in main with #261: Q34. |
| [#237](https://github.com/Ayham823/MenuAR-AI/pull/237) | Moved | The same methods: Q34. The mask view on the result page: Q66. |
| [#238](https://github.com/Ayham823/MenuAR-AI/pull/238) | Later | Surface v2 is in main. Its shading in the page viewer: Q66. |
| [#239](https://github.com/Ayham823/MenuAR-AI/pull/239) | In main | Everything, as level L16. |
| [#240](https://github.com/Ayham823/MenuAR-AI/pull/240) | Moved | Adaptive capture, fitted to the current pages with this page: Q7. |
| [#245](https://github.com/Ayham823/MenuAR-AI/pull/245) | Replaced | Newer version in main: [DevOps plan](../handoff/DEVOPS_MASTER_PLAN_V1.md). |

## Issues of the November plan

128 issues: #1 to #126, #128 and #129.

| Goes to | Issues |
| --- | --- |
| Done in main | #3 #5 #7 #12 #17 #18 #20 #21 #38 #47 #48 #67 #68 #69 #70 #72 #74 #75 #76 #85 #89 |
| Q4 Second computer | #104 #117 |
| Q21 Protection of main | #6 #8 |
| Q24 Stronger computer and cost | #15 #16 #62 #102 |
| Q28 Data and licences | #13 #14 |
| Q30 Development dishes and their split | #37 #39 #40 #51 |
| Q34 Food separation | #35 #73 |
| Q37 Measurement tool | #43 #44 |
| Q38 Ways to link photos | #25 #32 #33 #42 #64 |
| Q40 Final model | #31 |
| Q42 Models from one photo, for unseen parts | #22 #23 #24 #26 #27 #28 #29 #30 #36 |
| Q53 FAAR and its comparison with standard training | #4 #41 #45 #49 #52 #53 #54 #55 #56 #57 #58 #59 #60 #61 #63 #65 #66 #80 #81 #82 #83 #84 |
| Q54 AR on real phones | #78 #79 #103 |
| Q55 Whole session and recovery | #71 #86 #122 |
| Q57 Customer page | #77 |
| Q59 Supervisor | #2 #19 #34 #125 |
| Q60 Literature | #113 |
| Q61 Protocol | #46 #50 |
| Q62 Locked test | #91 #92 #93 #94 #95 #96 #97 #98 #99 #100 #101 #107 #108 |
| Q63 Independent rerun | #90 #106 #124 |
| Q64 Report and release | #105 #109 #110 #111 #112 #114 #115 #116 #118 #119 #120 #121 #123 #126 |
| Q65 Accounts, held by CR-010 | #88 |
| Q66 Complete the two platforms | #87 |
| Not continued: fixed teams, skills lists and a documentation gate | #1 #9 #10 #11 #128 #129 |

Requirements that the number alone does not show:

- **#71 Stored results with access control:** hashes, paths and access are checked in main. No test
  covers deletion, so Q55 takes it.
- **#43 and #64 LPIPS, a measure of visual likeness:** Q61 decides on it or on an alternative with a
  reason, before the test dishes are photographed.
- **#100 Blinded human rating:** Q62 includes it, in random order and without method names.
- **#31 Mesh and texture quality:** real results open in the viewer (L22), and a failed one is recorded
  (L26). Q40 checks mesh and texture quality when it compares the final models.
- **#87 Quality report for a person:** Q66 shows the result, its reference and its failures for each
  dish. Q62 uses it for the blinded rating.
- **#99 Shape measures in the final evaluation:** Q62 uses them only where the model is validly aligned
  with a reference. Q45 brings the measured dishes.
- **#102 Performance:** the tool records the time of each step. Q24 adds memory, graphics memory, file
  size, hardware and system version. Q54 adds loading and stability on phones.
- **#8 Documentation check in CI:** the rule stays in [CONTRIBUTING](../../CONTRIBUTING.md), and
  reviewers check it. Q21 adds the automatic check for new source files.

The 18 change requests (#146 to #180) and [#189](https://github.com/Ayham823/MenuAR-AI/issues/189) stay
open: they hold decisions, not tasks.
