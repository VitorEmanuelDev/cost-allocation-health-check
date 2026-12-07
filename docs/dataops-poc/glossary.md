# Glossary and Concepts Primer

| | |
|---|---|
| Document type | Concepts primer / glossary |
| Purpose | Plain-language definitions of every term used in this design set, with the "why it matters" or the common gotcha |
| Status | Reference |

Terms are grouped by domain. Each entry is deliberately short and opinionated: the goal is that you can
*explain the concept and its trade-off* in a meeting, not just recognise the word.

---

## 1. Data platform and lakehouse

| Term | Plain definition | Why it matters / gotcha |
|---|---|---|
| **Data lake** | Cheap, scalable storage of raw files | Without governance it becomes a "data swamp" |
| **Lakehouse** | A lake with warehouse-like tables (schema, transactions, SQL) on top | Combines cheap storage with query/manageability |
| **Delta Lake** | An open table format: Parquet files + a transaction log (`_delta_log`) giving ACID, schema, time travel | The transaction log is the point; files alone are just Parquet |
| **Parquet** | Columnar file format optimised for analytical reads | Efficient compression/scan, but not a table on its own |
| **Apache Iceberg** | An open table format (like Delta) with strong schema evolution and engine interoperability | Often used for the serving/interop layer; readers matter |
| **Open table format** | A spec that makes files behave like a managed table across engines | Avoids vendor lock-in; enables multi-engine reads |
| **Medallion (bronze/silver/gold)** | Layered curation: raw → conformed → business-ready | Each layer has a contract; skipping bronze loses replayability |
| **Time travel** | Query a table as of a version/timestamp | Essential for reproducing past reports and debugging |
| **Schema evolution** | Changing a table's schema safely (add/rename columns) | Additive is safe; breaking changes need versioning |
| **Compaction** | Merging many small files into fewer large ones | Without it, small-file sprawl kills read performance and cost |
| **OneLake** | Microsoft's unified lake storage for Fabric | The "one lake" underneath all Fabric workloads |
| **Shortcut (OneLake)** | A pointer that makes external data appear local without copying | The mechanism for the legacy bridge without replication |

---

## 2. Snowflake

| Term | Plain definition | Why it matters / gotcha |
|---|---|---|
| **Virtual warehouse** | The compute cluster that runs queries | Separates compute from storage; you pay for compute time |
| **Credit** | The billing unit for warehouse compute | Warehouse size × time = credits; auto-suspend saves money |
| **Resource monitor** | A quota + actions on warehouse credits | Can notify and **suspend** at a ceiling — the hard stop |
| **Role** | A named privilege container you activate for a session | Everything in Snowflake is granted to roles, then users/roles to roles |
| **Functional vs access role** | Functional = by job (loader/transformer/reporter); access = owns privileges on objects | Keeps least privilege auditable; avoids "everyone is SYSADMIN" |
| **Future grant** | A grant that applies to objects created later | New tables are automatically exposed correctly; prevents "forgot to grant" |
| **Dynamic table** | A declarative materialisation refreshed on a **target lag** | Consumes source data without a separate copy pipeline |
| **Target lag** | How stale a dynamic table is allowed to be | Freshness vs cost dial; shorter lag = more refresh compute |
| **Masking policy** | Rewrites sensitive column values per role at query time | PII protection without per-role copies |
| **Row access policy** | Filters rows per caller (e.g., by region) | Row-level entitlement, not just column-level |
| **Secure view** | A view that hides its definition and enforces policies | Useful when you must expose logic safely |
| **Zero-copy clone** | A metadata-level clone of a database/schema/table | Cheap environment seeding; no data copy |
| **External table** | A table that reads files outside the warehouse (e.g., the lake) | Lets the warehouse query lake data |
| **External function / UDF** | Code executed outside the warehouse from SQL | Extensibility, but mind latency/security |
| **Key-pair auth** | Public/private key authentication for a user | Standard for service users; no shared password |
| **PrivateLink** | Private network connectivity to Snowflake | Avoids public internet exposure |
| **Tri-Secret Secure** | A Business-Critical feature combining Snowflake + customer keys | Extra key control for regulated data |

---

## 3. Microsoft Fabric

| Term | Plain definition | Why it matters / gotcha |
|---|---|---|
| **Capacity** | The shared compute pool that powers Fabric workloads | Metered in Capacity Units; a shared, bounded resource |
| **Capacity Unit (CU)** | The unit of Fabric compute consumption | Per-activity consumption; needs guarding to avoid starvation/overspend |
| **Workspace** | A container for Fabric items (lakehouse, notebook, pipeline, report) | The unit of collaboration and access control |
| **Domain** | A logical grouping of workspaces by business area | Governance/organisation without changing workspaces |
| **Tenant setting** | Org-wide switches controlling feature availability | Deny-by-default reduces exposure surface |
| **Lakehouse** | A Fabric item combining file storage (OneLake) with managed Delta tables | The table interface over OneLake data |
| **Data Factory pipeline** | A parameterised, dependency-aware workflow (copy/notebook/etc.) | Orchestration with retries, scheduling, monitoring |
| **Deployment pipeline** | A mechanism to promote items across Dev/Test/Prod workspaces | Promotion with an explicit diff, like a release pipeline |
| **Git integration** | Versioning Fabric item definitions in a Git repo | Item-as-code; enables review and drift detection |

---

## 4. Azure and security

| Term | Plain definition | Why it matters / gotcha |
|---|---|---|
| **Entra ID** | Microsoft's identity provider (formerly Azure AD) | The source of identity for humans and workloads |
| **Managed identity** | An automatically managed identity for a workload | No secrets to store for that workload's access |
| **Service principal** | An app identity used by services/automation | Still needs credentials unless federated |
| **OIDC / workload identity federation** | CI exchanges a signed token for cloud credentials | Removes long-lived secrets — the preferred pattern |
| **Key Vault** | Managed secret/key/certificate store with RBAC and audit | Versioning, rotation, soft-delete, private access |
| **RBAC** | Role-based access control: assign roles on scopes | Prefer built-in least-privilege roles; grant to groups |
| **Private endpoint** | A private IP for a service inside your network | Disables public exposure; the baseline for sensitive data |
| **Conditional access** | Policy that adds conditions (device, location, risk) to auth | Strong human-side control; complements least privilege |
| **Least privilege** | Giving the minimum access needed to do the job | The single most important security principle in the design |
| **Defence in depth** | Multiple independent controls | No single control is trusted alone |

---

## 5. Infrastructure-as-code and CI/CD

| Term | Plain definition | Why it matters / gotcha |
|---|---|---|
| **IaC** | Managing infrastructure through versioned definitions | Reproducible, reviewable, reversible |
| **Terraform module** | A reusable, parameterised bundle of resources | Composition over copy-paste; small blast radius |
| **Provider** | Terraform plugin that talks to an API (azure, snowflake) | Pin versions; upgrade deliberately |
| **State** | Terraform's record of what it manages | Must be isolated, locked and protected |
| **Remote state / backend** | State stored in shared storage with locking | Prevents corruption and enables team work |
| **drift** | Real infrastructure differing from code | Detected with `plan -detailed-exitcode`; should be alerted |
| **`terraform plan` / `apply`** | Compute the change / execute it | Apply the **saved plan** so approval = execution |
| **import block** | Declarative adoption of an existing resource | Brownfield adoption without breaking state |
| **moved block** | Declares a resource was renamed/relocated | Safe refactors without state surgery |
| **OPA / conftest** | Policy-as-code engine / CLI to evaluate it | Enforces org rules (no public net, no wildcard grants) |
| **checkov / tflint** | Static IaC security / lint tools | Catch misconfig and provider issues before apply |
| **Protected environment** | A deploy target with required approvals | Gates prod with humans + audit trail |
| **Masked variable** | A CI variable hidden in logs | Fallback only; federation is preferred |
| **Idempotency** | Re-running produces the same result | The foundation of safe re-runs and replay |

---

## 6. Data engineering patterns

| Term | Plain definition | Why it matters / gotcha |
|---|---|---|
| **Watermark** | The "last successfully processed" position | Enables incremental loads without re-reading everything |
| **CDC** | Change Data Capture from a source's change log | Near-real-time with low load; depends on source support |
| **SCD** (slowly changing dimension) | How dimension change over time is tracked (Type 1/2) | History vs simplicity trade-off; not always needed |
| **Star schema** | Fact tables + conformed dimensions | Predictable, performant analytics; clear lineage |
| **Data contract** | An explicit, versioned agreement on structure/semantics | Prevents silent upstream breaks |
| **Quarantine** | An isolated store for rows that fail validation | Nothing is silently dropped; evidence for investigation |
| **Reconciliation** | Verifying totals/invariants tie out (e.g., debit = credit) | The core trust mechanism in finance |
| **Lineage** | Traceability from output back to source | Makes "why is this number wrong?" answerable |
| **Backfill** | Reprocessing a historical window | Idempotency makes it safe; re-check downstream |
| **Fan-out / fan-in** | Splitting work across parallel branches then merging | Improves throughput; mind concurrency limits |
| **SLA / SLO / SLI** | Agreement / objective / indicator | SLI measures, SLO targets, SLA is the external promise |
| **Error budget** | Allowed unreliability before slowing change | Links reliability to delivery cadence |

---

## 7. Finance domain (for cross-team conversations)

| Term | Plain definition | Why it matters |
|---|---|---|
| **General Ledger (GL)** | The master record of all financial transactions | The source of truth for financial reporting |
| **Journal entry** | A dated posting with debit/credit lines | The atom of the GL |
| **Debit / credit** | The two sides of double-entry accounting | For any posting set, Σ debits = Σ credits |
| **Trial balance** | A report that debits equal credits per account | The canonical reconciliation invariant |
| **Chart of accounts** | The taxonomy of GL accounts | Maps transactions to financial statement lines |
| **Servicing** | Ongoing administration of a loan (payments, escrow, etc.) | Generates events that must tie to balances |
| **Delinquency / aging** | How overdue a loan is, bucketed by days past due | A core lending risk report |
| **Principal / interest** | Loan amount vs cost of borrowing | The basic decomposition of a payment |
| **PII** | Personally identifiable information | Names, national IDs, account numbers — restricted data |

---

## 8. Commonly confused pairs

| Pair | The difference (in one breath) |
|---|---|
| **View vs materialized view vs dynamic table** | A view computes on read; a materialized view stores a result refreshed on demand; a **dynamic table** stores a result refreshed automatically on a **target lag** and understands source changes. |
| **External table vs Iceberg table vs managed table** | External reads files outside the warehouse; Iceberg is an open format with strong evolution; managed is fully warehouse-owned. |
| **Managed identity vs service principal** | A managed identity is auto-managed by the platform (no secret); a service principal is an app identity that usually needs credentials unless federated. |
| **Data lake vs lakehouse vs warehouse** | Lake = files; lakehouse = files with table semantics; warehouse = fully managed compute+storage for SQL workloads. |
| **Delta vs Iceberg** | Competing open table formats; both give ACID + time travel; the choice depends on engine support. |
| **Role vs user** | A user authenticates; a role carries privileges. You grant to roles, then roles to users/roles. |
| **Masking vs tokenization vs encryption** | Masking hides values per role; tokenization replaces values with surrogates; encryption protects at rest/in transit. They are complementary, not alternatives. |
| **Schema vs contract** | A schema says "what columns"; a contract also says "what they mean, how they may change, and who owns them." |
| **SLO vs SLA** | SLO is an internal target; SLA is the external promise (usually looser than the SLO). |
| **Backup vs replication vs time travel** | Backup is a copy for recovery; replication is a live copy for availability; time travel is querying a past version of the same table. |

---

## 9. How to use this glossary in a meeting

- **Anchor the concept, then the trade-off.** "A dynamic table is a declarative materialisation on a
  target lag; the trade-off is freshness versus refresh cost."
- **Name the failure mode.** "Without future grants, a new gold table silently isn't readable by the
  reporter role."
- **Prefer the principle to the product.** "We fail closed on reconciliation, so a break blocks the marts"
  is stronger than naming a tool.
- **Use the confused-pairs table** when someone conflates two things — clarifying the difference is a
  fast way to look precise without being pedantic.

---

*End of Glossary and Concepts Primer.*