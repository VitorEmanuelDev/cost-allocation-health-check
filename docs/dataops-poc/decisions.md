# Architecture Decision Records and Trade-off Analysis

| | |
|---|---|
| Document type | Decision log (MADR-style ADRs) + trade-off analysis |
| Scope | The significant, hard-to-reverse decisions behind the DataOps platform |
| Status | Proposed |

Architecture is the set of decisions that are **expensive to change later**. This document records those
decisions so they can be reviewed, defended and revisited deliberately rather than rediscovered by
accident. Decisions are **immutable**: if reasoning changes, we add a new ADR that supersedes the old one.

**Format per ADR:** Context → Options → Decision → Consequences (+/−) → *revisit trigger*.

---

## Decision index

| ID | Decision | Status |
|---|---|---|
| ADR-001 | Modular monorepo for the control plane, not microservices | Accepted |
| ADR-002 | Three structurally identical environments (dev/stg/prod) | Accepted |
| ADR-003 | Terraform: small modules + thin per-environment composition | Accepted |
| ADR-004 | Remote state in managed storage, isolated per environment | Accepted |
| ADR-005 | Plan → approve → apply with **approved-plan** applies | Accepted |
| ADR-006 | Snowflake functional roles vs access roles (two-tier RBAC) | Accepted |
| ADR-007 | Warehouse-per-workload with resource monitors | Accepted |
| ADR-008 | Consume the lake with **dynamic tables**, don't copy it | Accepted |
| ADR-009 | Serve BI on lake compute, reserve warehouse for modelling | Accepted |
| ADR-010 | Ports & adapters with selectable execution profiles | Accepted |
| ADR-011 | Workload identity federation (OIDC) over static secrets | Accepted |
| ADR-012 | Mask at read, driven by a single classification source | Accepted |
| ADR-013 | Fail-closed guards for money, PII and budget | Accepted |
| ADR-014 | Contract-first, versioned schemas at layer boundaries | Accepted |
| ADR-015 | Quarantine failing rows instead of dropping them | Accepted |
| ADR-016 | Trunk-based development with short-lived branches | Accepted |
| ADR-017 | Open table format (Delta/Parquet) for the lake | Accepted |
| ADR-018 | ODS outside the warehouse; legacy access via read-only bridge | Accepted |

---

## ADR-001 — Modular monorepo for the control plane, not microservices

**Context.** The control plane spans IaC, CI/CD, policy, secrets, warehouse/lake administration,
orchestration and observability. These are tightly related and change together during early adoption.

**Options.** (A) One monorepo with clear module boundaries; (B) many small services/repos per concern;
(C) a single monolith with no internal boundaries.

**Decision.** **A** — a monorepo organized by concern with enforced internal boundaries (ports for
external systems, one folder per capability).

**Consequences.** (+) One change can update IaC + pipeline + tests atomically; easier review and
reuse. (−) Requires discipline to keep boundaries clean; CI must scope work to affected areas.
*Revisit if* independent teams need independent release cadences and the monorepo bottlenecks them.

---

## ADR-002 — Three structurally identical environments

**Context.** Environment drift is the most common cause of "worked in dev, failed in prod."

**Options.** (A) `dev`/`stg`/`prod` identical in structure, differ by variables/guardrails; (B) only dev
and prod; (C) per-team or per-feature ad-hoc environments.

**Decision.** **A**. Same modules, same DDL shape, same pipeline definitions; only sizing, thresholds,
approvals and data volume differ.

**Consequences.** (+) Promotions are trustworthy; prod behaviour is rehearsed; tests are meaningful.
(−) More environments to pay for and maintain. *Revisit if* a concern (e.g., performance) can only be
validated in a dedicated environment.

---

## ADR-003 — Terraform: small modules + thin per-environment composition

**Context.** Infrastructure must be reusable across environments and reviewable in small changes.

**Options.** (A) Small reusable modules + thin `envs/*` roots; (B) one large root module per env
(copy-paste); (C) Terragrunt-heavy layering; (D) Terraform workspaces only.

**Decision.** **A**. Modules own a capability and expose a narrow interface; environments wire modules
with variables and separate state.

**Consequences.** (+) A module change propagates everywhere; envs are readable; blast radius is small.
(−) More files and indirection than copy-paste. *Revisit if* environment count explodes and composition
duplication justifies a generator (e.g., Terragrunt).

---

## ADR-004 — Remote state in managed storage, isolated per environment

**Context.** State is the source of truth for what exists; losing or sharing it breaks everything.

**Options.** (A) Remote state in managed object storage with a per-env key + locking; (B) local state;
(C) Terraform Cloud workspaces; (D) a shared state for all envs.

**Decision.** **A**. Separate state key per environment, locking, identity-based access (no storage keys).

**Consequences.** (+) Safe concurrency, clean isolation, auditable access. (−) Requires a bootstrap
storage account and correct identity wiring. *Revisit if* a managed state service offers materially
better governance for the org.

---

## ADR-005 — Plan → approve → apply with approved-plan applies

**Context.** Infrastructure changes must be reviewed before they hit production, and the reviewed change
must be the executed change.

**Options.** (A) CI produces a saved plan; humans approve; apply the **saved plan**; (B) auto-apply on
merge (GitOps); (C) manual `terraform apply` from an engineer's laptop.

**Decision.** **A**. Plan artefacts (`plan.out`, `plan.json`) are produced once, reviewed, approved, then
applied; `stg`/`prod` require approvals.

**Consequences.** (+) No surprise changes between approval and apply; strong audit trail. (−) Plan
artefacts can go stale if the world changes; requires re-plan discipline. *Revisit if* fully automated
low-risk changes warrant a GitOps controller for specific resource classes.

---

## ADR-006 — Snowflake functional roles vs access roles (two-tier RBAC)

**Context.** Least privilege must be auditable: "who can read gold?" should be answerable without reading
every grant.

**Options.** (A) Two orthogonal sets — functional (by job) and access (by privilege), functional granted
access; (B) one role per team with mixed privileges; (C) mostly `SYSADMIN`/`ACCOUNTADMIN` for convenience.

**Decision.** **A**. Functional roles map to jobs; access roles own privileges; humans/services get
functional roles only; future grants keep new objects correctly exposed.

**Consequences.** (+) Least privilege is explicit and reviewable; role explosion is controlled. (−) More
roles to reason about initially. *Revisit if* the org consolidates to a mandatory-access-control model that
maps cleanly to fewer roles.

---

## ADR-007 — Warehouse-per-workload with resource monitors

**Context.** One warehouse shared by load, transform and BI lets one workload starve the others and
obscures credit attribution.

**Options.** (A) Dedicated warehouse per workload + resource monitor; (B) one shared warehouse;
(C) warehouse per user.

**Decision.** **A**. Load/transform/BI each get a right-sized warehouse with aggressive auto-suspend and a
resource monitor.

**Consequences.** (+) Isolation, clean cost attribution, hard spend ceiling. (−) Slightly more objects to
manage. *Revisit if* workload patterns converge and a single governed warehouse suffices.

---

## ADR-008 — Consume the lake with dynamic tables, don't copy it

**Context.** Copying lake data into the warehouse creates two copies that drift and double cost.

**Options.** (A) Dynamic tables read the lake and materialise on a target lag; (B) periodic
`CREATE TABLE AS SELECT` copies; (C) query the lake directly with no materialisation.

**Decision.** **A**. Dynamic tables provide declarative, lag-bounded materialisation without a separate
copy pipeline.

**Consequences.** (+) No duplication/drift; freshness is declarative; refresh cost is attributable.
(−) Less manual control of refresh timing; requires understanding target-lag trade-offs. *Revisit if* a
workload needs sub-lag latency that dynamic tables cannot meet (then consider streams/tasks or a deliberate
copy).

---

## ADR-009 — Serve BI on lake compute, reserve warehouse for modelling

**Context.** BI concurrency can quietly dominate warehouse cost.

**Options.** (A) BI reads gold on lake compute; warehouse does modelling/reconciliation; (B) all reads
through the warehouse; (C) BI reads raw lake (no gold contract).

**Decision.** **A**. Gold is the serving contract, read on lake compute; warehouse credits are reserved
for modelling and reconciliation.

**Consequences.** (+) Clean cost boundary; BI scales without inflating warehouse spend; stable serving
contract. (−) Two compute budgets to reason about; BI must be scoped to gold. *Revisit if* lake serving
cannot meet a latency requirement for a specific workload.

---

## ADR-010 — Ports & adapters with selectable execution profiles

**Context.** The design must be testable without privileged infrastructure and portable across platform
versions, without letting vendor specifics leak into business logic.

**Options.** (A) Narrow interfaces (ports) with swappable adapters selected by an execution profile;
(B) call vendor SDKs directly everywhere; (C) abstract *everything* behind a generic layer.

**Decision.** **A**. Each external system has a port (`SecretStore`, `SqlEngine`, `LakeTable`,
`PipelineRunner`, `IdentityProvider`, `MetricsSink`); profiles select adapters (reference / instrumented /
managed cloud).

**Consequences.** (+) Core is testable and portable; backend swap is wiring, not rewrite. (−) Some
indirection; must resist over-abstracting. *Revisit if* it becomes a leaky abstraction that hides important
vendor behaviour; then narrow the port rather than widen it.

---

## ADR-011 — Workload identity federation (OIDC) over static secrets

**Context.** Long-lived cloud credentials are the most commonly leaked secret and the hardest to scope.

**Options.** (A) OIDC federation → short-lived tokens; (B) static service-principal secrets in CI;
(C) personal credentials.

**Decision.** **A**. CI and services obtain short-TTL tokens scoped to environment/role via workload
identity; the vault holds only what genuinely must persist (e.g., key-pairs).

**Consequences.** (+) No long-lived secrets; revocation by removing a subject; strong audit. (−) More
initial identity setup; issuance must be reachable in CI. *Revisit if* a target platform cannot federate
(then a vault-broker fallback, still no static secret in code).

---

## ADR-012 — Mask at read, driven by a single classification source

**Context.** PII must be protected wherever it is exposed, for every role, without maintaining per-role
copies.

**Options.** (A) Classification drives masking/row-access applied **at read**; (B) create per-role masked
copies; (C) rely on application-side filtering.

**Decision.** **A**. One classification source feeds masking policies, redaction tests and the audit
bundle; read-time policies enforce per role.

**Consequences.** (+) Fewer copies, less leakage surface; consistent enforcement. (−) Depends on correct
policy/SQL rewriting and testing. *Revisit if* a consumer cannot support read-time policies (then a
governed, clearly-labelled masked view for that consumer only).

---

## ADR-013 — Fail-closed guards for money, PII and budget

**Context.** In finance, "continue anyway" is often worse than "stop."

**Options.** (A) Fail-closed on reconciliation breaks, DQ key/FK failures and budget ceilings;
(B) warn-only; (C) manual review only.

**Decision.** **A**. Dependent marts block on a trial-balance break; key/FK DQ failures stop the run;
budget ceilings suspend/pause.

**Consequences.** (+) No silent wrong numbers or overspend; failures are visible and actionable. (−) Can
interrupt delivery if thresholds are mis-tuned. *Revisit per rule* only with an explicit, documented risk
acceptance — never globally.

---

## ADR-014 — Contract-first, versioned schemas at layer boundaries

**Context.** Upstream schema changes silently break downstream transforms and reports.

**Options.** (A) Explicit contracts per boundary with versioning and evolution rules; (B) schema-on-read
with best-effort coercion; (C) no contracts (hope).

**Decision.** **A**. `bc-extract/v1`, `silver-conform/v1`, `gold-serving/v1`; additive changes allowed,
breaking changes require a new version + migration.

**Consequences.** (+) Sources can't silently drift; consumers have a stable target. (−) Contract upkeep
and coordination on breaking changes. *Revisit if* contract overhead exceeds its value for a low-risk
internal source — then a lighter contract, still versioned.

---

## ADR-015 — Quarantine failing rows instead of dropping them

**Context.** When a row fails validation, silently dropping it hides a problem; failing everything on one
bad row halts the platform.

**Options.** (A) Quarantine failing rows with rule + evidence, fail the run if volume exceeds threshold;
(B) drop invalid rows; (C) reject the entire batch on any invalid row.

**Decision.** **A**. Quarantine is a first-class store; thresholds distinguish "a few soft violations"
from "the source is broken."

**Consequences.** (+) Nothing is silently lost; investigations have evidence; hard breaches still fail
closed. (−) Requires a quarantine store and review workflow. *Revisit if* quarantine review becomes a
backlog sinkhole — then automate common corrections, don't stop quarantining.

---

## ADR-016 — Trunk-based development with short-lived branches

**Context.** Long-lived branches and complex branching models make integration and audit harder.

**Options.** (A) Trunk-based with short-lived branches, PR checks, squash-merge, tags for release;
(B) GitFlow with long-lived develop/release branches; (C) direct commits to main.

**Decision.** **A**. `main` is protected; changes are small PRs; releases are tags.

**Consequences.** (+) Integrates continuously; linear history is easy to bisect and audit. (−) Demands
strong automated checks and discipline. *Revisit if* a regulated release process requires strict release
branches — then add them narrowly, keeping trunk integration.

---

## ADR-017 — Open table format (Delta/Parquet) for the lake

**Context.** The lake must be durable, portable, and readable by multiple engines (lakehouse compute,
warehouse consumption, BI).

**Options.** (A) Open table format (Delta/Parquet) with transaction log; (B) proprietary store;
(C) plain CSV/JSON only.

**Decision.** **A**. Delta/Parquet gives schema, history, time travel and multi-engine readability. The
reference profile models the same semantics with a lightweight transaction log so the design is
consistent at every fidelity.

**Consequences.** (+) No vendor lock-in; multiple engines; time travel. (−) Requires compaction and format
discipline. *Revisit if* a specific engine mandates an incompatible format — isolate it behind the
`LakeTable` port.

---

## ADR-018 — ODS outside the warehouse; legacy access via read-only bridge

**Context.** Operational reconciliation and legacy history have different consumers/SLAs than analytical
modelling, and cross-cloud replication is undesirable.

**Options.** (A) ODS outside the warehouse; legacy via read-only shortcut (no replication);
(B) ODS inside the warehouse; legacy via replication; (C) no ODS.

**Decision.** **A**. ODS lives outside the warehouse; the legacy EDW is bridged read-only.

**Consequences.** (+) Keeps operational and analytical workloads separate; avoids replication cost and
divergence. (−) Cross-cloud reads pay latency; ODS is another component to operate. *Revisit if* legacy
read latency becomes prohibitive — then a deliberate, governed cache (not a silent copy).

---

## Trade-off analysis

ADRs record *what* was chosen. This section records *how to choose*, so the reasoning is reusable in a
design review even when the specific decision differs.

### A.1 Evaluation criteria

| Criterion | Question it answers | Weight hint |
|---|---|---|
| **Correctness/risk** | Can this produce wrong money/PII/exposure? | highest |
| **Reversibility** | How expensive to undo if wrong? | high |
| **Operability** | Can we run, observe and recover it? | high |
| **Blast radius** | If it fails, how much breaks? | high |
| **Time-to-value** | How soon does it deliver? | medium |
| **Complexity** | Cognitive/operational load it adds | medium |
| **Cost** | Run and change cost | medium |
| **Portability** | Lock-in / migration cost | medium |

### A.2 Worked example — consume the lake vs copy into the warehouse

Scores 1–5 (5 = best), weighted for a finance context (risk/reversibility/operability weigh most).

| Criterion (weight) | Dynamic tables (consume) | Periodic copy | Direct lake query (no materialisation) |
|---|---|---|---|
| Correctness/risk (×3) | 4 — one copy, strong | 2 — two copies drift | 4 |
| Reversibility (×2) | 4 — drop the DT | 3 | 4 |
| Operability (×2) | 4 — declarative lag | 2 — custom copy jobs | 3 — no refresh control |
| Blast radius (×2) | 4 | 3 | 2 — every read hits lake |
| Time-to-value (×1) | 4 | 4 | 5 |
| Complexity (×1) | 3 | 2 | 4 |
| Cost (×1) | 4 — bounded refresh | 2 — duplicate storage+compute | 3 |
| Portability (×1) | 4 | 3 | 4 |
| **Weighted total** | **≈ 3.9** | **≈ 2.5** | **≈ 3.5** |

**Conclusion:** dynamic tables win for a finance context because they minimise the risk of divergent
numbers and are declarative to operate. Direct lake queries are attractive for latency and simplicity but
lack materialisation control; copy is dominated.

### A.3 Worked example — approved-plan apply vs auto-apply (GitOps)

| Criterion (weight) | Approved-plan apply | Auto-apply on merge |
|---|---|---|
| Correctness/risk (×3) | 4 — human gate | 3 |
| Reversibility (×2) | 4 | 4 |
| Operability (×2) | 3 — plan artefacts can stale | 4 — continuous reconcile |
| Blast radius (×2) | 4 — approved blast radius | 2 — merge is the trigger |
| Time-to-value (×1) | 3 | 4 |
| Complexity (×1) | 3 | 3 |
| **Weighted total** | **≈ 3.6** | **≈ 3.2** |

**Conclusion:** for production finance infrastructure, the human gate wins on risk/blast radius. For
low-risk, well-tested resource classes, a GitOps controller could be adopted per-class without changing
the model for everything.

### A.4 How to present a trade-off in a review

1. **Name the force.** "We must choose between duplication and freshness" — not "we must use dynamic
   tables."
2. **State 2–4 real options.** Strawman options make a decision look rigged.
3. **Pick a principle.** e.g., "money and PII fail closed," "one source of truth," "default deny."
4. **State consequences honestly**, including the cost you are accepting.
5. **Define a revisit trigger.** A decision without a trigger becomes dogma.

### A.5 Common pitfalls

- **False dichotomy** — presenting two options when a hybrid exists (e.g., lake serving *and* a
  latency-specific materialisation).
- **Ignoring reversibility** — one-way-door decisions deserve far more scrutiny than reversible ones.
- **Local optimisation** — a cheap choice for one component that raises system-wide cost or risk.
- **Assuming** a platform/provider behaviour instead of testing it (especially network and query-engine
  parity).
- **Decisions without owners or triggers** — nobody revisits them until they hurt.

### A.6 Decision quality checklist

- [ ] The force/tension is stated, not just the chosen technology.
- [ ] Options include the credible alternative you *didn't* pick.
- [ ] The principle used to decide is named and consistent with other ADRs.
- [ ] Negative consequences are recorded, not hidden.
- [ ] A revisit trigger exists (event, metric, or time).
- [ ] The decision is testable or has evidence attached.

---

*End of Architecture Decision Records and Trade-off Analysis.*