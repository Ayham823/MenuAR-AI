# Stage 08 technical debt register

**Register version 1 · CR-011 provisional**

| ID | Area and current evidence | Risk or obligation | Proposed resolution |
| --- | --- | --- | --- |
| S08-D01 | The workspace supports direct loopback with pinned reader grants. | Same-host processes share access. Production identity, proxy trust and key custody need independent design and security review. | Stage 16 selection and Stage 17 foundation. Independent review remains open. |
| S08-D02 | HTTP intake and committed blob bytes have enforced application bounds. | Request execution, SQLite growth, quarantine and per-scope disk ownership need host and worker isolation, quotas and sustained-load measurement. | Stage 17 worker and storage integration. |
| S08-D03 | Stage 06 records cooperative deadlines, RSS and process CPU for synthetic runs. | Blocking I/O can exceed a cooperative check interval. Multi-job attribution and OS CPU/RAM limits need real workload validation. | Stage 17 worker controls and Stages 24–29 training. |
| S08-D04 | Read-only monitoring has a bounded in-process request ring. | Restart clears events. Retention, cross-process attribution, audit access and alerting require approved designs. | Stages 17 and 32. |
| S08-D05 | Locked packages and the tracked Git tree receive advisory and secret checks. | Scanner databases can lag. Package-level data may omit embedded libraries and locally installed tools. Historical releases and host hardening require separate review. | Reassess at Gate 01, Stage 17 and release verification. |
| S08-D06 | The synthetic backup captures a bounded ordinary development store. | Real stores need approved custody, off-host copies, scale tests, service interruption planning and signed restore evidence. | Stage 02 custody and independently witnessed legacy restore acceptance remain open. Reassess forward recovery in Stages 17 and 35. |
| S08-D07 | Offline cost records use operator-provided rates and block paid execution. | Actual invoices, approved currencies, forecast accuracy, GPU compatibility and spend governance require later evidence and authorization. | Stage 16 feasibility and Stage 17 policy integration. |
| S08-D08 | Synthetic lineage and candidate eligibility remain review-only. | Real dataset rights, physical grouping, independent references, scientific acceptance and external-result eligibility require independent checks. | Stages 13–16 and Gates 04–06. |
| S08-D09 | Browser controls cover both local workspaces. | Physical devices, screen readers and real operator workflows need independent accessibility and usability review. | Stage 32 and Stage 34. |

Open decisions require recorded review. The existing 35 stages, eight engines and seven gates govern future work. Accounts, restaurant development and public deployment remain deferred.
