# CR-019: parallel framework

**Approved by the owner (Ayham) on 25 December 2026.** The 35 stages, 8 engines, 7 gates and 24 domains keep their numbers and names. What changes is the order, the conditions and the content, so that the parts of the project can move together instead of waiting for each other. Supervisor acceptance of stages and of G01, G04 and G06 is still required.

The live data is in [`configs/roadmap.json`](../../configs/roadmap.json) (tracks, tasks, gate conditions) and [NEXT_WORK](../../NEXT_WORK.md) (55 tasks and their state).

## What changed

| Place | Before | Now |
| --- | --- | --- |
| Order of stages | One chain: 21 stages waited for data collection (S14) | Eight tracks side by side. A gate holds back acceptance and claims, not development |
| Data collection, S14 | One large stage | Three waves: five pilot dishes, about 40 development dishes, 26 to 46 locked test dishes |
| Measurement, S22 | After incremental updates (S21) | Together with reconstruction (S20) |
| Training data, S25 | Its own collection | Each dish is photographed once from all sides, and many choices are tried on those photos |
| Learned scale, S27 | Waited for the FA-MONBV data | Waits for S14 and S22 only |
| Final model, S31 | After G04 | After G02 and S22, so it does not wait for training to succeed |
| Platforms S17 and S32, AR S33 | Late stages | S17 and S32 are continuous work. S33 follows S22 and S31 |
| Evaluation, S15 and S34 | Formal evaluation at the end | One measurement tool from S15 to S34, and a protocol fixed before the locked test |
| Supporting algorithms, S30 | Training after G04 | One small experiment for each, then a written decision. RDLS stays on hold |
| Seven gates | No numbers | A condition with numbers, the evidence, and what happens if it is not met |
| Engine E07 | Waited for a single-photo generator | Built from all photos. A generator only completes unseen parts, marked as estimated |
| Domains D04, D07, D08, D24 | Open or deferred | D04: publish or close. D07 and D24: second computer. D08: one package that moves heavy work to a stronger computer |
| New content | — | A phone capture assistant in S18, a trial with people who are not experts in S32, and a rights and publication package in S35 |

## Predecessors

| Stage | Before | Now |
| --- | --- | --- |
| S17 | G01 | S09 |
| S20 | S19 | S19, G01 |
| S22 | S21 | S20 |
| S27 | S22, S25 | S14, S22 |
| S30 | G04 | S29 |
| S31 | G04 | G02, S22 |
| S32 | S31 | S17 |
| S33 | S32 | S22, S31 |
| S34 | G05 | G04, G05 |

They say what acceptance needs. Development of a stage may start earlier, as soon as the tasks it depends on are done.

## What did not change

- The numbers in the gate conditions are proposals. They are fixed after the first five dishes, because only one dish has been measured so far. Changing one later is a recorded decision.
- Training, new data, publication, the locked test and each merge still need their own approval.
- Observed and estimated parts stay separate on screen and in the report. Locked test dishes never enter training or tuning.
- No paid services, no accounts and no restaurant orders in this version, and no direct GPT or Claude connection inside the product.
