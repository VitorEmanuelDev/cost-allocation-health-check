# White Paper — A Governed DataOps Control Plane for Finance Reporting

| | |
|---|---|
| Document type | White paper (architecture narrative) |
| Purpose | Explain the problem, the architectural thesis, the reference design and the trade-offs behind the LoanVision DataOps POC |
| Audience | Engineering leadership, architects, data platform teams, reviewers |
| Status | Proposed |

---

## Abstract

Modernising financial reporting is rarely limited by the reporting tool; it is limited by the
**operational backbone** around it — environments, infrastructure-as-code, CI/CD, identity and secrets,
warehouse and lakehouse administration, orchestration, observability, cost control and auditability.
This paper describes the architecture of a **DataOps control plane** for a finance reporting platform
that consolidates loan-servicing and general-ledger data from a SaaS source (LoanVision 365 / Business
Central) through a Microsoft Fabric lakehouse into Snowflake, and serves reporting and self-service
analytics.

The central thesis is that **operational concerns must be designed as first-class architecture, not
bolted on after go-live**. The paper presents the reference design, the forces that shaped it, and the
trade-offs chosen — so that the decisions can be reviewed, defended and reused.

---

## 1. The problem

A mortgage lender's finance reporting estate typically accretes over years: an on-premises
loan-servicing system (LoanVision on SQL Server), a patchwork of Excel/Jet/Power BI reports, and a
legacy cloud data warehouse. The modernisation goals are familiar:

- Move the system of record to a **managed SaaS** (LoanVision 365 on Business Central) and extract data
  through **APIs and custom functions** rather than direct database access.
- Land data in a **lakehouse** (Microsoft Fabric / OneLake, Delta tables) and curate it through a
  **medallion** (bronze → silver → gold).
- Expose curated data to **Snowflake** for modelling, reconciliation and self-service **without
  duplicating** the data — using **dynamic tables** — while BI reads the gold layer directly on lake
  compute.
- Protect **PII** (borrower names, national IDs, account numbers) with classification and masking.
- Bridge to a **legacy AWS EDW** without cross-cloud replication.

The hard part is not any single one of these. The hard part is that **all of them must be reproducible,
governed, observable and auditable**, continuously, across multiple environments, for a regulated
financial institution. That is a DataOps problem, and it is where most modernisation efforts either
succeed quietly or fail loudly.

---

## 2. Design thesis and guiding principles

### 2.1 Thesis

> Treat the operational backbone as a **product with its own architecture**: versioned, tested,
> observable and governed, with clear seams between business logic and the systems it runs on.

This leads to nine principles that appear throughout the design:

1. **Operational concerns are architecture.** Environments, IaC, CI/CD, secrets, monitoring and audit
   are designed up front, not retrofitted.
2. **Same shape across environments.** The same modules, DDL, pipelines and CI stages run in every
   environment; only variables and guardrails differ. This eliminates "works in dev, fails in prod."
3. **Ports and adapters at every external boundary.** Every platform (Azure, Fabric, Snowflake, Key
   Vault, Data Factory) sits behind a narrow interface, so backends are swappable and business logic is
   backend-agnostic.
4. **Least privilege by construction.** Default-deny for network, grants and secret access; every
   permission is explicit and justified by a tag or policy.
5. **Evidence over assertion.** Every control emits an artefact — a plan, a policy result, a grant
   snapshot, a masking proof, a drift report. "It works" means "here is the evidence."
6. **Fail closed on money and PII.** Budget breaches, reconciliation breaks and masking failures stop
   the pipeline rather than warn and continue.
7. **Idempotent and reproducible.** Re-running converges to the same state; outputs are deterministic
   and diffable.
8. **Environment parity through profiles.** The system runs identically against a local reference
   profile, an instrumented local profile with real engines, and a managed-cloud profile, without code
   changes.
9. **Green-by-default automation.** A clean checkout validates and tests itself without privileged
   credentials; anything needing elevated access is a separately gated, auditable job.

### 2.2 What "good" looks like

A reviewer should be able to answer, from the artefacts alone: *What is deployed? Who can change it?
Was the change approved? Is it within budget? Is PII protected? Is the data fresh and reconciled? If the
cloud drifts from Git, who finds out, and how fast?* If the answer requires a person instead of a
document, the architecture is incomplete.

---

## 3. Reference architecture

### 3.1 Planes

The design is easiest to reason about as **horizontal planes** (concerns) crossed by **vertical data
flows**. Separation of planes keeps responsibilities clean: a change to how data is transformed should
not require touching how secrets are stored, and vice versa.

```
                         ┌───────────────────────────────────────────────────────┐
                         │                CONTROL PLANE (DataOps)                 │
                         │  IaC · CI/CD · identity · secrets · policy · audit     │
                         └───────────────┬───────────────┬───────────────┬───────┘
                                         │               │               │
┌──────────────┐   ┌──────────────────────▼───┐   ┌───────▼────────┐  ┌───▼─────────────┐
│ SOURCE PLANE │   │      LAKE PLANE           │   │ WAREHOUSE PLANE │  │ SERVING PLANE   │
│ LoanVision   │──►│  Fabric OneLake (Delta)   │──►│ Snowflake       │  │ BI / semantic   │
│ 365 + BC APIs│   │  bronze → silver → gold   │   │ dynamic tables  │  │ models / NL Q&A │
│ custom funcs │   │  shortcuts → legacy EDW   │   │ marts, masking  │  │ reads gold      │
└──────────────┘   └───────────────────────────┘   └────────────────┬─┘  └───────┬─────────┘
                                                                      │           ▲
                    ┌───────────────────────────┐                    │           │
                    │       ODS PLANE           │◄───────────────────┘           │
                    │  operational data store    │────────────────────────────────┘
                    │  outside the warehouse     │
                    └───────────────────────────┘
        ┌──────────────────────────────────────────────────────────────────────────┐
        │ OBSERVABILITY & FINOPS: logs · metrics · SLOs · alerts · credits/CU        │
        └──────────────────────────────────────────────────────────────────────────┘
```

| Plane | Responsibility | Key technologies | Detailed in |
|---|---|---|---|
| **Source** | System of record exposure via APIs and functions; never direct DB coupling | Business Central APIs, custom Azure Functions | `data-architecture.md` |
| **Lake** | Durable, open storage; medallion curation; read-only bridge to legacy | Fabric OneLake, Delta, shortcuts | `data-architecture.md` |
| **Warehouse** | Modelling, reconciliation, self-service, PII masking, dynamic consumption of the lake | Snowflake | `architecture.md`, `data-architecture.md` |
| **Serving** | Reporting and self-service directly on the gold layer to keep BI compute off the warehouse | Power BI semantic models, NL query guardrail | `data-architecture.md` |
| **ODS** | Operational reconciliation/landing for non-warehouse consumers, deliberately outside the warehouse | lake-backed schemas | `data-architecture.md` |
| **Control** | Everything that makes the above reproducible and governed | Terraform, GitLab/GitHub CI, Key Vault, policy engine | `architecture.md`, `operations.md` |
| **Observability/FinOps** | Know whether it is healthy and what it costs | logs, metrics, SLIs/SLOs, credit/CU meters | `operations.md` |

### 3.2 Vertical data flows

**Flow A — Ingest → curate → publish.** Extracts land in *bronze* (append-only, lineage-stamped),
are typed/deduplicated/masked into *silver*, and are shaped into star-schema and report marts in
*gold*. Quality gates and contracts sit between layers and **quarantine** bad rows rather than silently
dropping them.

**Flow B — Lake → warehouse consumption.** Snowflake **dynamic tables** read the lake and materialise
results on a target lag. This is *consumption*, not *copying*: the lake remains the system of record for
lake-resident data, and the dynamic table is a declarative materialisation with an explicit refresh
budget.

**Flow C — Serving.** BI and natural-language queries read the **gold** layer directly on lake compute,
so analytical read load does not consume warehouse credits. Snowflake holds the modelling and
reconciliation marts; the two read paths share the same gold contracts.

**Flow D — Legacy bridge.** A read-only **shortcut** presents legacy EDW data where it is needed without
replicating it across clouds; a policy forbids copy/replicate verbs against the shortcut.

### 3.3 Why planes, not a monolith

Alternatives considered: a single warehouse-centric design (simpler, but couples BI cost to warehouse
cost and duplicates lake data), and a lake-only design (cheap reads, but weaker governance and SQL
modelling for finance users). The chosen **hybrid** keeps the lake as the storage and serving foundation
while using the warehouse for the modelling, reconciliation and masking that finance requires — and it
keeps each plane independently scalable and governable.

---

## 4. Architectural pillars

Each pillar has a dedicated chapter in the design set; this section states the **shape** and the
**trade-off** in one paragraph each.

### 4.1 Environments and infrastructure-as-code

Three environments (`dev`, `stg`, `prod`) share one structure and differ only by variables, state and
guardrails. Terraform is organized as small composable modules plus thin environment compositions;
state is isolated per environment (remote state in managed storage in production, a faithful local
backend layout otherwise). Brownfield resources are adopted declaratively (`import` blocks) and drift is
a first-class signal (`plan -detailed-exitcode`).
**Trade-off:** more modules and more environments cost upfront effort and review time, but they are
what make promotions safe and prod behaviour predictable. *Detail: `operations.md` §2, `decisions.md`
ADR-002/003/004.*

### 4.2 CI/CD and release

A plan → approve → apply pipeline with manual gates and protected environments for `stg`/`prod`, policy
and security scanning, approved-plan applies (apply what you planned), and a scheduled drift job. CI runs
on hosted runners for validation and tests; anything requiring privileged access is a separate,
gated, auditable job.
**Trade-off:** gating slows the inner loop but shrinks the blast radius of change — the correct bias for
regulated data. *Detail: `operations.md` §3, `decisions.md` ADR-005.*

### 4.3 Identity, secrets and trust

Workload identity federation (OIDC) replaces long-lived cloud credentials; the vault holds keys
(Snowflake key-pairs) and short-lived tokens are minted per job. Access is granted to groups, not
individuals, and every secret access is audited.
**Trade-off:** OIDC and federation are more setup than a static secret, but they remove the most common
breach vector — a leaked long-lived credential. *Detail: `security-architecture.md` §3.*

### 4.4 Snowflake administration

Two orthogonal role sets (functional roles that map to jobs, access roles that own privileges), future
grants so new objects are correctly exposed, right-sized warehouses with resource monitors, network
policies, key-pair auth for service users, dynamic tables for lake consumption, and masking/row-access
policies applied to classified columns.
**Trade-off:** a richer role model is more to administer, but it makes least privilege auditable and
prevents "everyone is SYSADMIN." *Detail: `architecture.md` §5, `decisions.md` ADR-006/007.*

### 4.5 Fabric administration

Domains, workspaces bound to capacity, lakehouses for the three medallion layers, item definitions
versioned as code (Git integration), and a deployment pipeline that promotes items with an explicit
diff. Capacity is metered per activity and guarded by a budget that can pause.
**Trade-off:** binding workspaces to a shared capacity is more governance than per-team capacities, but
it makes cost attributable and prevents an unbounded spend surface. *Detail: `architecture.md` §5,
`operations.md` §5.*

### 4.6 Orchestration and data pipelines

Pipelines are parameterised, dependency-aware units with retries, timeouts, run history and a replay
path for failed runs; the data flow is split into independently runnable, idempotent steps
(ingest → curate → publish → consume → serve). Contracts and quality gates sit between steps.
**Trade-off:** more, smaller pipelines are more to operate than one monolith, but they isolate failures
and make each step reproducible and observable. *Detail: `data-architecture.md`, `operations.md` §4.*

### 4.7 Observability and SLOs

Structured events feed SLIs (success rate, freshness lag, quality pass rate, masking compliance, drift,
cost per run) evaluated against SLOs, with alert rules as code and an operational dashboard. No PII in
logs, enforced by a redaction filter and a test.
**Trade-off:** instrumenting from day one adds payload, but it is the only way to answer "is it healthy?"
without asking a person. *Detail: `operations.md` §6, `quality-attributes.md`.*

### 4.8 Cost governance (FinOps)

Two meters (warehouse credits and lakehouse capacity units) plus storage, attributed to workload and
environment via tags, with **enforced** guardrails: notification thresholds and hard stops that fail
closed at the budget ceiling. Showback turns "what does this report cost?" into a query.
**Trade-off:** hard stops can interrupt work if misconfigured, so thresholds are tuned per environment;
the alternative (unbounded spend) is worse in a finance context. *Detail: `operations.md` §7.*

### 4.9 Security, least privilege and audit

Classification drives masking; grants are scoped and policy-checked; private connectivity is the default;
change control is enforced by approved-plan applies; and a single **audit bundle** assembles who changed
what, when, with whose approval, plus proof the controls held.
**Trade-off:** assembling evidence continuously is overhead, but reconstructing it after an incident (or
an audit) costs far more. *Detail: `security-architecture.md`.*

---

## 5. Trade-offs at a glance

Full analysis (options, scoring, consequences) is in `decisions.md`; this is the executive summary of
the forces.

| Tension | Left option | Right option | Chosen posture |
|---|---|---|---|
| Speed vs safety of change | Direct applies / ad-hoc | Plan → approve → apply, approved-plan | **Right**, with fast `dev` and gated `stg`/`prod` |
| Simplicity vs least privilege | Few broad roles | Functional+access roles, future grants | **Right**, because "who can read gold" must be auditable |
| Duplicate vs consume | Copy lake data into warehouse | Dynamic tables consume lake in place | **Consume**, to avoid duplication and drift |
| Warehouse vs lake compute | All modelling in warehouse (BI included) | BI reads gold on lake compute | **Hybrid**: warehouse models/reconciles, lake serves |
| Coupling vs portability | Code calls cloud SDKs directly | Ports & adapters per platform | **Portability**, so backends are swappable and testable |
| Observability cost vs blindness | Log later | Instrument from day one | **Instrument**, redacted, SLO-driven |
| Default-open vs default-deny | Convenient network/grants | Default-deny + explicit, tagged openings | **Default-deny**, policy-enforced |
| Long-lived vs short-lived creds | Static secrets | OIDC + key-pair rotation | **Short-lived**, audited |
| Cost visibility vs enforcement | Dashboard only | Notify **and** hard-stop | **Enforce**, tuned per environment |

---

## 6. Quality attributes and how the architecture meets them

Expressed as scenario → mechanism (testable targets live in `quality-attributes.md`).

| Attribute | Scenario | Mechanism |
|---|---|---|
| **Reproducibility** | A new engineer rebuilds the whole stack from Git | IaC + deterministic seeds + one-command bring-up |
| **Auditability** | An auditor asks who changed prod and who approved it | Approved-plan apply + deployment record + audit bundle |
| **Security** | A new table is added to gold | Future grants expose it read-only; masking follows classification automatically |
| **Reliability** | A bad batch arrives | Contract + DQ gate quarantines and fails closed; alert fires |
| **Recoverability** | A pipeline fails mid-run | Idempotent steps + replay from failed activity |
| **Performance/scalability** | Data volume grows 10× | Lake/compute separation; right-sized warehouses; cost what-if |
| **Maintainability** | A provider/engine changes | Ports isolate vendor specifics; thin mapping layer |
| **Portability** | Move from reference profile to managed cloud | Profiles select adapters; no business-logic change |
| **Cost control** | A runaway query or refresh | Resource monitor / capacity guard hard-stops at ceiling |
| **Compliance** | PII must never reach a reporter | Classification → masking → redaction tests |

---

## 7. Anti-patterns this design deliberately avoids

- **Snowflake as a glorified file store** — duplicating lake data into internal tables "just in case."
  Instead, dynamic tables consume the lake; duplication is an explicit, exceptional decision.
- **"Everyone is SYSADMIN"** — convenience roles that erase least privilege. Instead, functional roles
  grant access roles; admin is break-glass.
- **Click-ops drift** — changes made in a UI with no trace. Instead, everything is code and drift is
  alerted.
- **Secret sprawl** — credentials in CI variables and wikis. Instead, OIDC and vault-held keys.
- **Silent data loss** — dropping rows that fail validation. Instead, quarantine with evidence.
- **Dashboard-after-the-fact cost** — knowing the spend after the invoice. Instead, enforcement at the
  budget ceiling.
- **Environment snowflakes** — dev, stg and prod diverging until promotions are unsafe. Instead,
  identical structure, different variables.
- **Monolithic pipeline** — one job that does everything and fails opaquely. Instead, small observable
  steps.

---

## 8. Operating model and evolution

### 8.1 How change flows

```
 idea → short-lived branch → PR (checks: fmt, tests, policy) → plan artefact + review
      → merge to main → dev auto-deploy → tag/release → stg (1 approver) → prod (2 approvers, window)
      → verify (smoke + masking + cost assertions) → drift job keeps reality honest
```

The same lifecycle applies to infrastructure, data pipelines, warehouse administration and lakehouse
items. A change is never "done" until it has: a plan, an approval, a deployment record, a verification,
and (if it touched data) a quality result.

### 8.2 Team responsibilities (RACI-style)

| Activity | Platform/DataOps | Data engineering | Security | Finance |
|---|---|---|---|---|
| IaC modules, environments | **A/R** | C | C | I |
| Pipeline authoring | C | **A/R** | C | I |
| Role/grant & masking design | R | C | **A** | I |
| Cost budgets & thresholds | C | I | I | **A** |
| Release approval (prod) | R | R | C | I |
| Audit evidence | R | C | **A** | C |

*(A = accountable, R = responsible, C = consulted, I = informed.)*

### 8.3 Maturity progression

The architecture is designed to be adopted in stages, each independently valuable:

1. **Reproducible** — everything is code; a clean checkout rebuilds the stack; CI validates.
2. **Governed** — least privilege, masking, policy gates, approved-plan applies, audit bundle.
3. **Observable** — SLIs/SLOs, alerting, drift detection, run history and replay.
4. **Optimised** — cost showback and enforcement, capacity right-sizing, what-if projections.

You do not need stage 4 to get value from stage 1; but each stage assumes the previous one. This
staging is why the design is decomposed into milestones and independent pillars.

### 8.4 Profile evolution

The system is deployed through **execution profiles** that share the same business logic and interfaces:
a **local reference profile** (fast, deterministic, testable without privileged infrastructure), an
**instrumented profile** that substitutes real engines where available, and a **managed-cloud profile**
that targets the live platforms. Profiles are selected by configuration and adapter binding; they exist
so the same design can be validated at increasing fidelity and so that backend substitution is a
wiring change, not a rewrite. This is an application of the ports-and-adapters principle, not a shortcut:
it keeps vendor coupling at the edges and makes the core testable.

---

## 9. Conclusion

The LoanVision DataOps control plane is not a reporting tool; it is the **operational substrate** that
makes finance reporting reproducible, governed, observable and auditable. Its key ideas are simple to
state and hard to do consistently:

- Design operational concerns as architecture, with the same rigor as business logic.
- Keep environments identical; vary only variables and guardrails.
- Put every external system behind an interface, and make least privilege the default.
- Consume the lake instead of duplicating it; serve BI on lake compute to keep warehouse cost clean.
- Fail closed on money and PII; produce evidence instead of promises.
- Instrument and enforce cost, rather than observing it after the invoice.

Everything else — Terraform modules, Snowflake role hierarchies, Fabric workspaces, OIDC — is a concrete
instantiation of those ideas. When you can defend the ideas and name the trade-offs, the technologies
follow.

### Where to read next

- **Architecture views and structure:** `architecture.md`
- **Data and integration specifics:** `data-architecture.md`
- **Security and threat model:** `security-architecture.md`
- **Operate and release:** `operations.md`
- **The decisions and their alternatives:** `decisions.md`
- **Testable quality targets:** `quality-attributes.md`
- **Vocabulary and meeting framing:** `glossary.md`, `meeting-talking-points.md`

---

*End of white paper.*