# System Architecture Document — LoanVision DataOps Control Plane

| | |
|---|---|
| Document type | Software/System Architecture Document (SAD), IEEE 42010-style |
| Views | C4 Context, Container, Component + runtime scenarios |
| Status | Proposed |

This document describes the system's **structure**: who cares about it, what concerns they have, and
the views that address those concerns. It is the "how is it built" companion to the white paper's
"why", and the structural counterpart to `SPEC.md`'s "what it must do".

---

## 1. Purpose and scope

**In scope:** the DataOps control plane and the data platform it operates — source extraction, lakehouse
curation, warehouse modelling/consumption, serving, orchestration, identity/secrets, CI/CD, observability
and cost. **Out of scope:** the internal implementation of Business Central/LoanVision, the mortgage
business rules, and the full 150-report migration (a representative subset is modelled).

---

## 2. Stakeholders and concerns

Architecture exists to satisfy stakeholders' concerns; naming them prevents "architecture for its own
sake".

| Stakeholder | Primary concerns | Addressed by |
|---|---|---|
| **Finance leadership** | Reliable numbers, timely reporting, predictable cost | White paper, `operations.md` (SLOs, cost) |
| **Data engineers** | Clear interfaces, reproducible pipelines, fast feedback | `architecture.md` (this), `data-architecture.md` |
| **Platform/DataOps engineers** | Safe change, least privilege, drift control, operability | `operations.md`, `decisions.md` |
| **Security & compliance** | PII protection, access control, audit evidence | `security-architecture.md` |
| **Auditors** | Who changed what, when, with whose approval | `security-architecture.md`, `operations.md` |
| **BI/report developers** | Trustworthy, well-modelled, masked data with stable contracts | `data-architecture.md` |
| **SRE / on-call** | Detect and resolve incidents quickly | `operations.md` |

---

## 3. Viewpoints and views

| Viewpoint | Concern addressed | View in this document |
|---|---|---|
| Context | System boundary and external dependencies | §4 (C4 Level 1) |
| Container | Major runtime/deployable units and responsibilities | §5 (C4 Level 2) |
| Component | Internal building blocks and interfaces | §6 (C4 Level 3) |
| Runtime/scenario | How the pieces behave for key flows | §7 |
| Crosscutting | Data, security, deployment, operations | §8 (links to dedicated docs) |

---

## 4. Context view (C4 Level 1)

```
        ┌───────────────┐        ┌────────────────────┐        ┌────────────────────┐
        │  Data engineers│        │   Finance analysts  │        │  Security/Auditor  │
        └───────┬────────┘        └─────────┬──────────┘        └─────────┬──────────┘
                │ author pipelines/IaC       │ consume reports/NL          │ review access/evidence
                ▼                            ▼                             ▼
┌──────────────────────────────┐   ┌───────────────────────┐   ┌────────────────────────┐
│   LoanVision DataOps Control  │◄──┤  BI / Self-service     │   │  Audit & governance     │
│   Plane (this system)         │   │  (Power BI, NL query)  │   │  (policy, evidence)     │
└───┬───────────┬───────────┬──┘   └───────────▲───────────┘   └────────────▲───────────┘
    │           │           │                  │ reads gold                 │ pulls evidence
    ▼           ▼           ▼                  │                            │
┌────────┐ ┌─────────┐ ┌──────────┐   ┌─────────┴──────────┐         (same system)
│LoanVis.│ │ Fabric  │ │Snowflake │   │ Gold lake layer    │
│365 API │ │ OneLake │ │(warehouse)│  │ (served on lake    │
│+ funcs │ │ (lake)  │ │          │   │  compute)          │
└────────┘ └─────────┘ └──────────┘   └────────────────────┘
                              ▲
                              │ read-only bridge (no replication)
                       ┌──────┴───────┐
                       │ Legacy AWS EDW│
                       └───────────────┘
```

**External systems:** LoanVision 365 / Business Central APIs and custom functions (source), Fabric
OneLake (storage/compute), Snowflake (warehouse), legacy AWS EDW (bridge), the identity provider and
Key Vault (security), the Git host and CI runner (delivery).

**Key boundary decision:** the system *owns* the operational backbone and the data contracts; it does
**not** own the source systems or the BI tools. It exposes stable interfaces (extract contracts, gold
tables, semantic models) so those can evolve independently.

---

## 5. Container view (C4 Level 2)

A "container" here means a separately deployable/runnable unit or a distinct managed service with its
own responsibility and lifecycle.

```
┌────────────────────────────────────────────────────────────────────────────────────┐
│                                 CONTROL PLANE                                        │
│  [IaC pipeline]   [CI/CD runner]   [Secret store]   [Identity/STS]   [Policy engine] │
│  [Audit/evidence] [Cost meters]    [Observability]                                   │
└───────┬───────────────────┬────────────────────┬───────────────────┬────────────────┘
        │ provisions        │ deploys            │ supplies creds     │ enforces
        ▼                   ▼                    ▼                   ▼
┌───────────────┐   ┌───────────────┐   ┌──────────────────┐   ┌───────────────┐
│  EXTRACT      │   │   LAKEHOUSE   │   │   WAREHOUSE       │   │  SERVING      │
│  service      │──►│  (OneLake)    │──►│   (Snowflake)     │──►│  (BI + NL)    │
│  (ingest)     │   │  bronze/silver│   │  dynamic tables   │   │  reads gold   │
│  + scheduler  │   │  /gold items  │   │  marts, masking   │   │  semantic     │
└───────┬───────┘   └───────┬───────┘   └──────────────────┘   └───────────────┘
        │ pulls             │ stores               ▲                     ▲
        ▼                   │                      │ consumes           │ reads
┌───────────────┐           │              ┌───────┴────────┐   ┌────────┴───────┐
│ LoanVision 365│           └─────────────►│ ORCHESTRATOR    │   │ ODS            │
│ BC APIs/funcs │                          │ (Data Factory)  │   │ (outside wh.)  │
└───────────────┘                          └─────────────────┘   └────────────────┘
```

| Container | Responsibility | Tech (managed profile) | Critical interfaces |
|---|---|---|---|
| **Extract service** | Pull entities via APIs with watermarks; validate against contracts; land bronze | Functions + pipeline activities | `bc-extract/v1` contract; bronze table writes |
| **Lakehouse** | Durable open storage; medallion tables; item definitions; legacy shortcut | Fabric OneLake + Delta | `LakeTable` port; item-as-code |
| **Orchestrator** | Run parameterised pipelines; scheduling; retry; run history | Fabric Data Factory | `PipelineRunner` port; run metadata |
| **Warehouse** | Dynamic-table consumption, modelling, reconciliation, masking, self-service | Snowflake | `SqlEngine` port; masking/RAP; grants |
| **Serving** | Semantic models + NL guardrail over gold (lake compute) | Power BI + query gateway | Gold contracts; caller-role execution |
| **ODS** | Operational reconciliation/landing outside the warehouse | lake-backed schemas | read/write lake interfaces |
| **Secret store** | Versioned keys/secrets; RBAC; audit | Azure Key Vault | `SecretStore` port |
| **Identity/STS** | Workload identity, short-lived tokens, actor scopes | Entra ID + OIDC | `IdentityProvider` port |
| **CI/CD runner** | Validate, test, plan, apply, verify | GitLab CI (primary) + GitHub mirror | artifacts: `plan.json`, test reports |
| **IaC** | Declare environments, RBAC, warehouses, workspaces | Terraform modules | provider APIs (mocked in reference profile) |
| **Policy engine** | Enforce no-public-network, no-wildcard-grant, tag schema | OPA/conftest + checkov/tflint | reads `plan.json` / resource graph |
| **Observability** | Collect events, compute SLIs/SLOs, alert | logs + metrics store + dashboard | `MetricsSink`/`AlertSink` ports |
| **Cost meters** | Attribute credits/CU, enforce budgets | FinOps meters + guards | run/activity spans |

**Why these containers?** Each has a distinct **rate of change** and **failure mode**. The extract service
changes when sources change; the warehouse changes when models change; the control plane changes when
policy changes. Separating them means a source change doesn't force a warehouse redeploy, and a policy
change doesn't touch data code.

---

## 6. Component view (C4 Level 3)

At this level we look inside the containers that carry the most architectural weight. Each component
declares its responsibility and the **port** it implements, which is the seam that keeps backends
swappable (`SPEC.md` Appendix B.2).

### 6.1 Control-plane components

| Component | Responsibility | Interface |
|---|---|---|
| **Env composer** | Render one environment from modules + variables | `terraform apply` on `envs/<env>` |
| **State manager** | Isolate and lock state per environment | backend config (remote/local profile) |
| **Policy evaluator** | Reject plans violating non-negotiables (public net, wildcard grants, tags) | consumes `plan.json` → pass/fail |
| **Drift detector** | Detect divergence between code and reality | `plan -detailed-exitcode` semantics |
| **Secret broker** | Fetch/rotate secrets; never expose in logs | `SecretStore` |
| **Identity broker** | Mint short-lived scoped tokens for jobs | `IdentityProvider` |
| **Release orchestrator** | Gate → apply approved plan → verify | CI stages + deployment record |
| **Evidence assembler** | Bundle approvals, plans, grants, masking proofs, cost | `evidence bundle` |

### 6.2 Warehouse administration components

| Component | Responsibility | Interface |
|---|---|---|
| **Catalog model** | Databases/schemas/roles/warehouses as data, compiled to DDL | `SqlEngine` (DDL) |
| **Grant engine** | Render and apply the grants matrix + future grants | `SqlEngine`; policy-checked |
| **Masking engine** | Apply column masking + row-access to classified columns | query-path rewrite / native policies |
| **Dynamic-table scheduler** | Refresh dynamic tables on target lag; attribute cost | `SqlEngine` + cost meter |
| **Reconciliation engine** | Enforce money invariants (e.g., Σ debit − Σ credit = 0) | `SqlEngine`; fail-closed |

### 6.3 Lake components

| Component | Responsibility | Interface |
|---|---|---|
| **Table writer** | Idempotent append with schema + lineage columns | `LakeTable` write |
| **Table reader** | Read with time travel and masking-in-read | `LakeTable` read |
| **Item store** | Materialise Fabric item definitions; diff vs Git | item APIs / files |
| **Promotion engine** | Diff dev→stg→prod item definitions | deployment-pipeline semantics |
| **Shortcut guard** | Ensure bridge is read-only (no copy/replicate) | policy evaluation |

### 6.4 Orchestrator components

| Component | Responsibility | Interface |
|---|---|---|
| **Expression engine** | Resolve `@pipeline().parameters.*`, `@activity('X').output.*`, functions | deterministic evaluation |
| **DAG executor** | Execute activities by dependency; bounded parallel | run loop |
| **Retry/timeout policy** | Per-activity retry, timeout, failure routing | activity `policy` |
| **Run store** | Persist run + per-activity status, durations, row counts | `PipelineRunner` history |
| **Replay controller** | Re-run a failed run from the right point | `runs replay` |

### 6.5 Serving components

| Component | Responsibility | Interface |
|---|---|---|
| **Semantic compiler** | Turn semantic-model-as-code into query plans | `reporting/semantic/*` |
| **NL guardrail** | Map NL → read-only, in-scope SQL as caller's role; refuse otherwise | query gateway |
| **Snapshot emitter** | Materialise versioned report snapshots | serving path |

**Component principle:** business logic (transformations, reconciliation, masking policy *intent*) is
kept free of vendor calls. Vendor specifics live in adapters behind the ports, so the same component
runs against the local reference profile, the instrumented profile, and the managed cloud.

---

## 7. Runtime scenarios

These sequence views show how components collaborate for the flows that matter most.

### 7.1 Ingest a source batch

```
Scheduler → Orchestrator: start pl_ingest (params: env, entity, watermark)
Orchestrator → Identity broker: request scoped token (actor=SVC_LOADER)
Identity broker → Secret broker: fetch source credential / key
Extract service → Source API: pull ≤ watermark (paged, retried)
Extract service → Contract validator: validate against bc-extract/v1
  ├─ invalid → Quarantine + DQ finding → fail activity (no silent drop)
  └─ valid   → Table writer: append to bronze with (_batch_id, _watermark, lineage)
Orchestrator → Run store: record activity status, rows, duration
Observability → SLIs; Cost meter → attribute warehouse/CU to this workload
```

### 7.2 Lake → warehouse dynamic-table refresh

```
Dynamic-table scheduler: for each DT, is target_lag exceeded?
  ├─ no  → skip (materialisation still valid)
  └─ yes → SqlEngine (warehouse): refresh DT query reading the lake
             → Reconciliation engine: money invariant holds?
                 ├─ break → block dependent marts (fail-closed) + alert
                 └─ ok    → publish refreshed DT; attribute credits to WH + workload
```

*Property:* the lake remains the system of record; the dynamic table is a declarative materialisation
with a bounded refresh budget — no ad-hoc copying.

### 7.3 BI read (no warehouse compute)

```
Analyst → Semantic model / NL guardrail: question or report
Guardrail → whitelist check (semantic models/tables only)
Guardrail → generate read-only SQL
Query gateway → Lake compute (gold): execute as caller's role
  → Masking/RAP applied at read
  → Cost meter: attribute CU to "serving", **zero** warehouse credits
```

### 7.4 Deploy a change

```
Dev → PR → CI: fmt · tests · policy (plan.json) → review
merge → dev auto-apply (saved plan) → verify (health + masking + cost assertions)
tag → stg apply (1 approver) → verify → prod apply (2 approvers + window) → verify
each apply → deployment record → evidence assembler
```

### 7.5 Detect and triage drift

```
Schedule → Drift detector: plan -detailed-exitcode
  ├─ 0 (no drift) → no action
  ├─ 2 (drift)    → open ticket / alert; refresh-only plan to classify
  └─ 1 (error)    → page; likely credentials/provider issue
Classification: provider drift (cloud changed) vs config drift (code changed)
Resolution: re-apply, import, or codify the intended change — never silent acceptance.
```

### 7.6 Failure and replay

```
Activity fails after retries → Run fails → alert (with activity + error + input ref)
On-call → inspect run history → fix root cause
On-call → runs replay <runId> → re-executes idempotently from the failed step
Idempotency guard: _batch_id dedup prevents double-counting on replay
```

### 7.7 PII access enforcement

```
Query as LV_REPORTER → masking engine applies MASK_SSN/MASK_NAME + RAP (region)
Query as LV_DATAOPS_ADMIN → governed policy permits raw (still audited)
Redaction test suite: for each role, assert masked/unmasked expectations
Evidence assembler: store policy definitions + test results in the audit bundle
```

---

## 8. Crosscutting views and constraints

- **Data view:** `data-architecture.md` (medallion, contracts, lineage, plane boundaries).
- **Security view:** `security-architecture.md` (trust boundaries, STRIDE, least privilege, audit).
- **Deployment/operations view:** `operations.md` (environments, release, SLOs, capacity, cost).
- **Quality view:** `quality-attributes.md` (testable scenarios for the "ilities").

**Architectural constraints (fixed):**
1. Source systems are accessed via their APIs/functions, not direct database coupling.
2. Lake-resident data is consumed by the warehouse, not duplicated, except by explicit decision.
3. BI reads the gold layer on lake compute; warehouse credits are reserved for modelling/reconciliation.
4. ODS is outside the warehouse.
5. The legacy EDW is accessed via a read-only bridge with no cross-cloud replication.
6. PII is classified once and masked wherever it is exposed.
7. All production change is code-reviewed, planned, approved and recorded.

---

## 9. Mapping to the specification and other documents

| Architecture element | Normative detail | Explanation |
|---|---|---|
| Environments & IaC | `SPEC.md` §8, §9 | `decisions.md` ADR-002/003 |
| Snowflake admin | `SPEC.md` §10 | this doc §5–6, `decisions.md` ADR-006/007 |
| Fabric admin | `SPEC.md` §11 | `operations.md` §5 |
| CI/CD | `SPEC.md` §13 | `operations.md` §3 |
| Data flow | `SPEC.md` §14 | `data-architecture.md` |
| Observability/cost | `SPEC.md` §15, §16 | `operations.md` §6–7 |
| Security/audit | `SPEC.md` §17 | `security-architecture.md` |

---

*End of System Architecture Document.*