# CR-017 engineering plan

Owner authorization and scope are recorded in [issue #177](https://github.com/Ayham823/MenuAR-AI/issues/177). The engineering baseline is fbff8fb8d57660b65bdc374ae1552bfb8caecbf2, with [baseline CI](https://github.com/Ayham823/MenuAR-AI/actions/runs/47208624515). Review branch chore/cr-017-multi-device-readiness. The work is a pre-entry engineering change. CR-016 entry remains held until the owner dispositions the CR-017 evidence.

| Work package | Implementation and review order | Evidence |
| --- | --- | --- |
| 01 Maintenance | Repair active instructions and preserve historical records. Verify both lockfiles and the complete local commands. | [Development runbook](DEVELOPMENT.md), [audit matrix](VERIFICATION.md#audit-findings-and-disposition) |
| 02 Reliability | Instrument and exercise the two fixture modes with one bounded lifecycle. Review exact-head tests before merge. | [Browser reliability](BROWSER-RELIABILITY.md), [verification](VERIFICATION.md) |
| 03 Governance | Inspect current settings and obtain separate owner confirmation before changing enforcement. | [Governance and proposed settings](GOVERNANCE.md) |
| 04 Multi-device | Verify scoped synthetic exchange locally, then qualify two authorized physical devices. | [Architecture](MULTI-DEVICE.md), [exchange protocol and security](EXCHANGE.md), [acceptance](ACCEPTANCE.md) |
| 05 Device profiles | Retain the mandatory CPU lock and document capability and fallback policies. | [Environment profiles](DEVICE-PROFILES.md) |
| 06 Recovery | Verify existing evidence, then witness native Linux restoration and an independent encrypted copy on approved infrastructure. | [Recovery and custody](RECOVERY.md) |

The project retains 35 stages, E01–E08, both existing local workspaces, all seven gates, R01–R24 and H01–H05. T4 and T5 remain the core research contributions, with RDLS and supporting FAAR. GPT and Claude remain manual external tools under CR-008. Restaurant, public QR, and product accounts remain deferred. Stage 13, real data, weight acquisition, training, model benchmarking, production deployment, paid infrastructure, and final selection are outside this change.
