# Data & Integration Architecture

| | |
|---|---|
| Document type | Data architecture + integration architecture |
| Scope | How loan/GL/servicing data is modelled, moved, curated, governed and served across the lake, warehouse and serving planes |
| Status | Proposed |

This document explains the **data** dimension of the LoanVision data platform: the domain and its
ownership, the medallion layers and their contracts, how data moves between planes without duplication,
how lineage and quality are handled, and how PII is protected. Security mechanics are in
`security-architecture.md`; runtime operations are in `operations.md`.

---

## 1. Data domains and ownership

| Domain | Example entities | Business owner (accountable) | Platform steward | Sensitivity |
|---|---|---|---|---|
| **Lending** | `loan`, `servicing_event` | Head of Lending Ops | Data engineering | Internal |
| **Borrower** | `borrower` (PII) | Compliance | Security + data engineering | Restricted |
| **Finance/GL** | `gl_entry`, `chart_of_accounts` | Controller | Data engineering | Confidential |
| **Reference** | `report_catalog`, `product_dim` | FP&A | Analytics engineering | Internal |

**Ownership principle:** the domain owner is accountable for *meaning and fitness of use*; the platform
team is accountable for *integrity, security and availability*. Separating these avoids the classic
failure where "the data team" is blamed for a business definition it never owned.

---

## 2. Conceptual → logical → physical

| Level | What it captures | Artifact |
|---|---|---|
| **Conceptual** | Domain entities and relationships, in business terms | this section + `glossary.md` |
| **Logical** | Normalised tables, keys, types, nullability, PII, DQ rules | `contracts/*.schema.json`, `contracts/classification.yaml` |
| **Physical** | Delta tables (lake), star schema/marts (gold), warehouse tables | `sql/ddl`, lake item definitions |

The **logical model is the contract**. Physical representations (Delta vs warehouse tables vs cached
snapshots) must conform to it; the physical layer may be re-implemented without breaking consumers.

---

## 3. The medallion and its contracts

| Layer | Purpose | Guarantees it must uphold | Consumers |
|---|---|---|---|
| **Bronze** | Raw landing with lineage; append-only | Immutable raw copy; `_batch_id`, `_watermark`, `_source`; conforms to extract contract | Silver transforms, replay/backfill |
| **Silver** | Conformed, deduplicated, typed, PII-protected | Business keys unique; referential + domain checks pass; tokens/masked PII | Gold transforms, ODS reconciliation |
| **Gold** | Business marts and star schema for serving | Star schema + report marts; masking policies on read; stable column contracts | BI, NL guardrail, snapshot emitter |

**Contract per boundary (not per table):** the extract contract governs bronze; the conformance contract
governs silver; the serving contract governs gold. A change to a gold column is a *contract change* and
must follow the schema-evolution rules below — not a silent edit.

| Contract | Versioned | Additive change | Breaking change |
|---|---|---|---|
| `bc-extract/v1` | yes | new nullable column allowed | requires `v2` + backfill plan |
| `silver-conform/v1` | yes | new derived column allowed | requires migration |
| `gold-serving/v1` | yes | new nullable measure allowed | deprecation window + consumer sign-off |

---

## 4. Lineage and metadata

Every row that lands carries provenance, and every transformation records its inputs:

- **Row-level lineage:** `_source`, `_batch_id`, `_watermark`, `_ingest_ts` on bronze; propagated keys
  through silver/gold.
- **Column-level lineage:** each gold column maps to a silver/bronze source and a transformation rule
  (maintained alongside the marts, so "where does this number come from?" is answerable).
- **Run lineage:** each mart refresh references the run id and input snapshot, so a number can be traced
  to the exact batch and code version.

**Why it matters:** for financial reporting, "the number is wrong" is only actionable if you can trace it
to the source row and the code that transformed it. Lineage is a requirement, not a nicety.

---

## 5. Plane boundaries and the non-duplication rule

The architecture's defining data decision is **where each type of processing happens**:

| Concern | Where it happens | Why not elsewhere |
|---|---|---|
| Raw retention & replay | Lake (bronze) | Warehouse storage is expensive for raw/append-heavy data |
| Conformance & PII tokenisation | Lake (silver) | Keep PII close to a single curated layer; reduce exposure surface |
| Business marts | Lake (gold) & warehouse marts | Gold is the serving contract; warehouse adds reconciliation/self-service |
| Lake → warehouse consumption | **Dynamic tables** | Avoid physical duplication and drift; declarative refresh |
| Analytical reads (BI) | **Gold on lake compute** | Keeps warehouse credits for modelling; scales reads independently |
| Operational reconciliation | **ODS**, outside warehouse | Different access patterns, consumers and SLAs than analytical warehouse |
| Legacy history | **Read-only shortcut** | No cross-cloud replication; single source stays legacy |

**Non-duplication rule:** lake-resident data is *not* copied into the warehouse by default. If a
duplicate is ever needed (e.g., a latency-sensitive internal table), it is an **explicit, documented
decision** with a refresh strategy and cost owner — never an accidental `CREATE TABLE AS SELECT`.

**Trade-off:** consumption-via-dynamic-tables trades _full control of refresh timing/compute placement_
for _no duplication and declarative freshness_. For finance, avoiding two divergent copies of the same
number is worth giving up manual control.

---

## 6. Integration patterns

### 6.1 Extraction options

| Pattern | How | Pros | Cons | Chosen? |
|---|---|---|---|---|
| **API pull (watermark)** | Query source API by `updated_at ≥ watermark` | Loosely coupled; supported interface; incremental | API rate limits; eventual consistency | **Yes** (primary) |
| CDC / change streams | Subscribe to source change feed | Near-real-time; minimal load | Depends on source support; operational complexity | Future, if source supports |
| File drop (SFTP/blob) | Batch files on a schedule | Simple; batch-friendly | Filename/format fragility; no schema contract | Legacy only |
| Direct DB read | Query source SQL Server | Simple today | Tight coupling; bypasses managed service; breaks on migration | **No** |

The migration explicitly moves away from direct DB coupling toward **APIs + custom functions**, so the
extract contract (`bc-extract/v1`) is the durable interface.

### 6.2 Incremental load and idempotency

- **Watermark:** each extract carries the last-seen watermark; pulls are bounded by it.
- **Batch identity:** `_batch_id = hash(source, entity, watermark)`; re-running the same batch is a no-op
  (deduplicated by key) at bronze and silver.
- **Backfill:** replay a window by issuing a batch with an explicit watermark range; because writes are
  idempotent, backfills don't double-count.
- **Late/duplicate records:** silver resolves by business key; conflicts are quarantined, not silently
  overwritten, unless a deterministic "latest-wins by `updated_at`" rule is declared.

### 6.3 The legacy bridge (no replication)

The legacy AWS EDW is exposed to the lake as a **read-only shortcut**. Reads appear local; a policy
forbids `COPY`/`REPLICATE` against the shortcut. This satisfies "access legacy data without cross-cloud
data replication" and keeps the legacy system authoritative for its own history.
**Trade-off:** reads pay cross-cloud latency; in exchange there are no duplication, egress and
consistency problems that replication would introduce.

---

## 7. Data quality and reconciliation

Quality is enforced at **layer boundaries**, with rules driven from the same logical model that defines
the schema — so a rule cannot drift out of sync with a column.

| Rule class | Examples | On failure |
|---|---|---|
| **Schema/contract** | type, nullability, enum membership | reject the batch (hard fail) |
| **Key integrity** | business-key uniqueness, no null keys | quarantine rows; fail if count > 0 |
| **Referential** | `loan.borrower_id` exists; `gl_entry.loan_id` exists (nullable) | quarantine orphans; fail on threshold |
| **Domain** | `status ∈ {…}`, `principal ≥ 0`, `debit ≥ 0`, `debit XOR credit` | quarantine; bounded threshold |
| **Reconciliation** | `Σ debit − Σ credit = 0` per posting batch; payoffs tie to servicing events | **block dependent marts (fail-closed)** |
| **Freshness** | latest watermark within SLA | fail the freshness check; alert |

**Quarantine, not discard:** failing rows are written to a quarantine store with the failing rule and
evidence. This is essential in finance: a rejected row is a signal to investigate, not data to throw
away. The pipeline only "succeeds" if quarantine volume is within threshold (zero for keys/FKs).

**Why fail closed on reconciliation:** a trial-balance break means debits and credits don't tie —
serving a report from broken data is worse than serving nothing. The dependent marts are blocked until
the break is resolved.

---

## 8. PII classification and masking (data lens)

| Column | Classification | Masked form (non-admin roles) | Notes |
|---|---|---|---|
| `borrower.full_name` | Restricted (NAME) | `****`-style, or tokenised | never in logs/snapshots |
| `borrower.ssn` | Restricted (SSN) | `***-**-1234` | last-4 only |
| `loan.loan_id`/account | Confidential (ACCOUNT) | join-safe surrogate | reports use surrogate, re-id audited |
| `servicing_event.amount` | Confidential | visible | financial value, not PII |

**Design rule:** classification is declared **once** (in `contracts/classification.yaml`) and consumed by
masking policies, redaction tests and the audit bundle. Silver tokenises borrower PII; gold exposes
masked + surrogate columns; re-identification requires an audited join governed by policy. This means a
report never *needs* raw PII, which dramatically shrinks exposure.

---

## 9. Report catalogue and self-service data products

The "150 reports" inventory is a first-class catalogue with a lifecycle:

```
catalogued → in_progress → converted → retired
```

Each entry declares legacy format (Excel/Jet/Power BI), target format, owner, priority and the gold
mart(s) it depends on. Converting a report means: define its semantic model against gold, parameterise
its query, and register it as a data product — not rebuilding logic ad hoc. Self-service (including the
NL guardrail) is **scoped to these registered products and their semantics**, so answers are consistent
and governed.

---

## 10. Data trade-offs

| Tension | Options | Chosen | Rationale |
|---|---|---|---|
| Normalise vs star | 3NF warehouse vs star schema | **Star for serving**, normalised inside transforms | Predictable, performant analytics without duplicating source semantics |
| One big table vs star | OBT vs dimensions/facts | **Star**, with report marts on top | Reusability, clearer lineage, better masking targeting |
| History (SCD) | Full history vs current snapshot | **Current snapshot by default**, history where regulated (audited) | Simplicity unless a regulation/analysis needs history |
| Delete vs soft-delete | Hard delete vs soft-delete | **Soft-delete with retention** | Recoverability, auditability; hard purge only via policy |
| Late-arriving facts | Reject vs accept-with-correction | **Accept + deterministic correction**, quarantined when ambiguous | Finance data is often late; rejecting causes month-end gaps |
| Single source of truth | Lake vs warehouse copy | **Lake is SoR**, warehouse consumes | Avoids divergence and double cost |

---

## 11. Closing notes

Data architecture succeeds when **contracts, lineage and classification are designed once and reused
everywhere**. The medallion layers, the non-duplication rule and the fail-closed reconciliation are not
just cleanliness — they are what let a finance team trust the numbers and let security reason about
exposure. The mechanics of masking, identity and audit are detailed in `security-architecture.md`.

---

*End of Data & Integration Architecture.*