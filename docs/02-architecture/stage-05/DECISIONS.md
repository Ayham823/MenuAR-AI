# Stage 05 provisional decisions

These decisions refine the [Stage 04 ADRs](../stage-04/DECISIONS.md) for the scoped implementation under [CR-004](https://github.com/Ayham823/MenuAR-AI/issues/152). Final model and architecture selection remain S16 and Gate 01.

| ADR | Stage 05 choice | Tradeoff and follow-up |
| --- | --- | --- |
| 05-01 · JSON compatibility | Keep exact v1.0 envelopes for seven persisted Stage 04 shapes. Decode strictly and validate domain invariants before SQL. Expose machine-readable schemas. | New minor versions need explicit compatibility policy, mapping and migrations. This resolves the encoding portion of D04-01 for the implemented scope. R-02/05/13/18/24. |
| 05-02 · SQLite write boundaries | Serialize mutations, verify scope and lineage, compare exact reconstruction predecessors and record idempotency with committed rows. Use digest-pinned forward migrations. | Lock contention and worker fencing require later integration. Keep private read transactions short and measure larger workloads later. D04-02, R-06/18/19/23/24. |
| 05-03 · File publication | Verify and rename local files before committing references. A failed write may leave private orphans. Reconcile by quarantine and preserve immutable live metadata. | Cross-system durability, network storage, multi-host failover, archive acceptance and power-loss testing remain open. D04-02, R-18/19/23. |
| 05-04 · Scope enforcement | Bind each synthetic bearer grant to one scope, isolate custody purpose and scope all queries and foreign keys. Block private endpoints for restaurant grants. | Production authentication, audit/rotation policy, delegated sharing, worker credentials and customer publishing need their own acceptance. D04-06, R-18/20/21/22. |
| 05-05 · Research boundaries | Save attempt, evidence and private release metadata with explicit pins. Keep actual scientific validation, preview criteria, physical AR and model selection governed by later stages. | Preserve independent supervision, Locked Test custody and every applicable gate. D04-03/04/05/07, R-07/11/12/16/17/22/24. |

The initial API exposes only synthetic development operations. Its evidence assertions preserve lineage and carry the limits recorded by each source. Stage 05 acceptance does not resolve independent archive or research obligations.
