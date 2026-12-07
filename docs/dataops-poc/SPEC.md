# Spec — LoanVision DataOps Control Plane (POC)

| Field | Value |
|---|---|
| Status | Proposed |
| Version | 0.1 (spec-only) |
| Owner | DataOps / Data Platform Engineering |
| Target runtime | Windows 10/11, Python 3.12, Git; works fully offline |
| Cloud spend | **$0 by default** — every paid Azure/Fabric/Snowflake capability is simulated locally; real backends are optional and gated behind a tier switch |
| Deliverable of this document | An implementation-ready design for a small, end-to-end DataOps POC |

> **Context inputs.** This spec operationalises the *Master DataOps Engineer* mandate for the Guild
> LoanVision modernization: own environments, IaC, CI/CD, Snowflake/Fabric administration,
> secrets/identity, orchestration and monitoring for a finance data platform, while working to
> least privilege and producing audit evidence for regulated financial services. It follows the
> architecture agreed in the kickoff notes: **LoanVision 365 (Azure / Business Central) → Microsoft
> Fabric OneLake (Delta) → Snowflake (dynamic tables) → reporting on Iceberg with Fabric capacity**,
> with an ODS that lives *outside* Snowflake, a PII masking design, and a non-replicating bridge to
> the legacy AWS EDW.

---

## Table of contents

1. [Summary](#1-summary)
2. [Goals, non-goals and success criteria](#2-goals-non-goals-and-success-criteria)
3. [Context, architecture and constraints](#3-context-architecture-and-constraints)
4. [Design principles](#4-design-principles)
5. [Simulation strategy (the $0 mandate)](#5-simulation-strategy-the-0-mandate)
6. [Repository layout](#6-repository-layout)
7. [Domain and data model](#7-domain-and-data-model)
8. [Environments and promotion](#8-environments-and-promotion)
9. [IaC design — Terraform](#9-iac-design--terraform)
10. [Snowflake administration design](#10-snowflake-administration-design)
11. [Microsoft Fabric administration design](#11-microsoft-fabric-administration-design)
12. [Key Vault, identity and secretless CI](#12-key-vault-identity-and-secretless-ci)
13. [CI/CD design (GitLab + GitHub mirror)](#13-cicd-design-gitlab--github-mirror)
14. [Orchestration and the data pipeline](#14-orchestration-and-the-data-pipeline)
15. [Monitoring, observability and alerting](#15-monitoring-observability-and-alerting)
16. [Cost governance](#16-cost-governance)
17. [Security, least privilege and audit evidence](#17-security-least-privilege-and-audit-evidence)
18. [Testing strategy](#18-testing-strategy)
19. [Acceptance criteria and definition of done](#19-acceptance-criteria-and-definition-of-done)
20. [Delivery plan and demo script](#20-delivery-plan-and-demo-script)
21. [Risks, assumptions and decision log](#21-risks-assumptions-and-decision-log)
22. [Requirements traceability](#22-requirements-traceability)
23. [Appendix A — naming, tagging and grants](#appendix-a--naming-tagging-and-grants)
24. [Appendix B — command reference and ports](#appendix-b--command-reference-and-ports)

---

## 1. Summary

Build a **vertical DataOps slice** that owns the operational backbone of a LoanVision finance data
platform end to end: environments, infrastructure-as-code, CI/CD with approvals, secrets and
identity, Snowflake and Fabric administration, an orchestrated ingestion→curation→serving data flow,
and monitoring/cost/audit controls. The slice is small enough to run on one laptop, yet every layer
is modelled the way it is modelled in production, so the same Terraform modules, SQL DDL, pipeline
definitions and CI stages are the ones you would point at Azure, Fabric and Snowflake.

The distinguishing constraint is **no cloud spend**. The POC therefore runs on a **fidelity ladder**
(§5): a default **Tier L0** that is pure Python standard library + SQLite + file-based emulators and
executes 100% offline; an optional **Tier L1** that swaps in *real free* local engines (Terraform
CLI with mock providers, DuckDB, real Delta via `deltalake`, real RSA key-pairs); and an optional
**Tier L2** that can target real *free-trial* Snowflake/Fabric/Azure accounts **without changing the
POC code** — the trial backends are behind the same interfaces. Tier L0/L1 are the contract; L2 is a
bonus.

One command brings the whole thing up locally, one command tears it down, and CI proves the important
properties (format, validate, plan, tests, policy scan, drift check) on every push using **GitHub
Actions as the free execution environment** for the GitLab-style pipeline.

---

## 2. Goals, non-goals and success criteria

### 2.1 Goals

1. **Environments** — `dev`, `stg`, `prod` modelled with isolated state, isolated secrets, isolated
   warehouse/workspace/capacity, and an explicit, gated promotion path.
2. **Infrastructure as code** — reusable Terraform modules with per-environment composition, remote
   state (Azure Storage in production, local backend emulation offline), `import`/drift handling, and
   the `azurerm` + `snowflake` providers. Every resource carries ownership/cost tags.
3. **CI/CD** — a plan→approve→apply pipeline with manual gates and protected environments, secure
   secret handling (OIDC preferred, masked variables fallback), policy/security scanning, and a
   scheduled drift-detection job. The **GitLab** pipeline is the primary artefact; a **GitHub
   Actions** mirror is runnable for free in this repository.
4. **Snowflake administration** — role hierarchy, functional vs access roles, warehouses and
   resource monitors, network policies, key-pair auth for service users, dynamic tables, masking
   and row-access policies, and environment/warehouse structure — all defined as code.
5. **Fabric administration** — capacity/compute guardrails, domains, workspaces, lakehouses (bronze/
   silver/gold) in a Delta-like OneLake layout, item definitions versioned in Git, and a dev→test→prod
   deployment-pipeline promotion model.
6. **Data Factory pipelines** — parameterized, scheduled pipelines with copy/notebook/foreach
   activities, retries, run history, monitoring and troubleshooting — modelled in an ADF/Fabric-
   compatible JSON schema and executed by a local runner.
7. **Data flow** — Business Central-style API extract → OneLake Delta → Snowflake dynamic tables →
   Iceberg/reporting read path, including PII masking and a non-replicating legacy-EDW bridge design.
8. **Observability** — structured logs, run metadata, SLIs/SLOs (success rate, freshness lag, DQ
   pass rate, cost per run, drift detected), an ops dashboard and alert rules.
9. **Cost governance** — per-run Snowflake credits and Fabric CU attribution, budget guards and
   resource-monitor-style enforcement, with a cost report.
10. **Least privilege + audit evidence** — no long-lived secrets, scoped grants, private-connectivity
    posture, and machine-generated audit artefacts (who changed what, when, with approvals).

### 2.2 Non-goals

- Replacing the real Guild systems, real Business Central, or the real 150-report migration. This is a
  representative slice, not the production platform.
- A pixel-perfect Power BI report. The serving layer proves the *pattern* (semantic model + report
  definition as code) with one or two sample reports.
- Performance/scale benchmarking. Volumes are tiny and synthetic; correctness of the operational
  wiring is the point, not throughput.
- Real Azure tenancy, real Entra ID tenant, or real PrivateLink. Those are modelled and validated by
  policy/Terraform, and are *optionally* exercisable on free trials (§5).

### 2.3 Success criteria (must all be demonstrable)

- `python -m lvops up` brings up all three environments **offline**, with no Docker/Terraform/`az`
  installed, and prints a green health summary.
- `python -m lvops demo` runs ingest→curate→serve, applies masking, emits monitoring + cost reports,
  and produces a passing acceptance report.
- `terraform -chdir=poc/terraform/envs/dev test` passes using **mock providers** (Tier L1) with no
  credentials; `terraform validate` passes for all envs; `checkov`/`tflint` find no high-severity
  issues (Tier L1, also enforced in CI).
- The CI pipeline (GitHub mirror) is green on a clean clone and demonstrates: fmt/validate, unit +
  contract tests, `terraform test`, policy scan, and a `plan -detailed-exitcode` drift check.
- A pull request that introduces a public-network resource, an over-broad grant, or a conflicting
  change is **blocked** by policy/validation with a clear message.
- An intentionally injected fault (bad schema, stale source, duplicate key, cost overrun) produces a
  structured alert and a non-zero exit code, and can be triaged from the monitoring output alone.

---

## 3. Context, architecture and constraints

### 3.1 Target production architecture (what we are a slice of)

```
 LoanVision 365 (SaaS on Azure, inside Business Central)
        │  Business Central APIs + LoanVision custom Azure Functions
        ▼
 Microsoft Fabric — OneLake  (Delta tables)
   bronze ──► silver ──► gold          (lakehouse items, shortcuts to legacy AWS EDW)
        │                                   │
        │ Snowflake dynamic tables          │ reporting reads Iceberg/Delta directly
        │ (no data duplication)             │ on Fabric capacity (no Snowflake compute)
        ▼                                   ▼
 Snowflake (marts, reconciliation,     Power BI semantic models
 self-serve, masking policies)         + natural-language querying
        │
        ▼
 ODS (outside Snowflake)  ·  legacy AWS EDW (bridge: no cross-cloud replication)
```

Operational responsibilities this POC owns: **environments**, **IaC**, **CI/CD**, **Snowflake/Fabric
administration**, **secrets/identity**, **orchestration**, **monitoring**, **cost** and **audit**.

### 3.2 What the kickoff material pins down (design inputs)

| Input | Design consequence in this POC |
|---|---|
| Sources move to **LoanVision 365 / Business Central**; extraction via **BC APIs + custom Azure Functions** | A mock **BC API server** (Tier L0) and an extract contract (`bc-extract/v1`) stand in for the real API; the pipeline is source-agnostic and parameterised by endpoint/schema. |
| **Fabric OneLake + Delta** is the lake; **Snowflake dynamic tables** read it **without duplicating** internal data | Bronze/silver/gold **Delta-like lakehouses**; a `DYNAMIC TABLE`-shaped object (`target_lag`, `warehouse`, `query`) that materialises on schedule from the lake, not a copy job. |
| **Reporting reads Iceberg on Azure using Fabric capacity**, not Snowflake compute | A separate **serving/read path** that queries the gold lake directly (simulated), so BI cost does not hit Snowflake credits. |
| **ODS lives outside Snowflake**; a **bridge** to the **legacy AWS EDW** without cross-cloud replication | An `ods` component in the local topology + a **shortcut/zero-copy** bridge design (no replication); documented and policy-checked. |
| **Security: classification + masking for AWS and Snowflake**; Snowflake must define **env management, access control, warehouse structure** | PII tags + masking/row-access policies as code; three-environment Snowflake model; warehouse sizing + resource monitors. |
| **Private connectivity** Snowflake↔OneLake must be validated; **private endpoints** | Network posture is a first-class, testable property (deny public network, require private endpoint); `checkov`/conftest rules enforce it in CI. |
| **150 reports** (Excel, Jet, Power BI) to convert; **self-serve + NL querying** | A **report catalogue** with a status lifecycle and 2–3 converted samples; a semantic-model-as-code stub and an NL-to-SQL guardrail. |
| Phasing: **4-week discovery**, then build/cutover, then hypercare; **Gate 1** | The delivery plan (§20) is sequenced to mirror discovery → build → hypercare and ends with a Gate-1-style demo. |

### 3.3 Hard constraints

1. **No cloud spend.** Paid services are simulated (`§5`). Real free trials are optional and must not
   be required for any success criterion.
2. **Must run on the current machine with what it has.** Confirmed toolchain: Git, Python 3.12, pip,
   Node/NPM, `pyyaml`. **Not installed:** Docker, Terraform, `az`, Java. Therefore the default tier is
   **stdlib-only Python**; heavier tools are opt-in and installed only when you choose Tier L1/L2.
3. **Cross-platform, but Windows-first.** Commands use `python -m lvops …`; no `make`, no bash-only
   scripts in the critical path (a `Makefile` may be provided as a convenience, but PowerShell/`python`
   is the source of truth).
4. **Reproducible and idempotent.** Re-running any command converges to the same state; runs are keyed
   and versioned; every output is rebuildable from source.
5. **Production-shaped, not production-scale.** Interfaces and code shapes match the real stack so that
   "swap the backend" is a config change, not a rewrite.

### 3.4 The vertical slice in one picture (local)

```
   mock BC API (stdlib http.server)         legacy EDW (files)              report catalogue
            │  bc-extract/v1                      │ (bridge: read-only)             │
            ▼                                     ▼                                │
  ┌───────────────── Fabric (sim) ─────────────────┐                                │
  │  OneLake: lh_bronze → lh_silver → lh_gold       │  Delta-like (JSONL + _delta_log)*
  │  item defs in Git · deployment pipeline d→t→p   │                                │
  └───────────────┬───────────────────────┬─────────┘                                │
                  │ dynamic-table refresh  │ direct read (BI / Iceberg path)         │
                  ▼                        ▼                                        │
  ┌──────── Snowflake (sim) ────────┐   reporting/ (semantic model + NL guardrail) ─┘
  │ roles·warehouses·res monitors   │
  │ masking + row-access policies   │
  │ marts, reconciliation, audit    │
  └───────────────┬─────────────────┘
                  ▼
   monitoring · cost governance · audit evidence · ops dashboard (HTML)
```

\* At Tier L1 this becomes real Parquet-backed Delta (`deltalake`); at Tier L2, real OneLake. The
interfaces and SQL do not change.

---

## 4. Design principles

1. **Same shape as production.** Modules, roles, pipeline JSON, CI stages and DDL should be recognisable
   to anyone who runs the real stack. Simulation happens *behind* interfaces, never by renaming the
   concepts (we still call it a warehouse, a role, a masking policy, a lakehouse).
2. **Ports & adapters.** Every external system is defined by a narrow interface (`SecretStore`,
   `SqlEngine`, `LakeTable`, `PipelineRunner`, `MetricsSink`, `IdentityProvider`). Tiers
   (`L0/L1/L2`) are just different adapter bindings chosen by config. Business logic never imports a
   backend directly.
3. **Offline-by-default, degrade gracefully.** If an optional tool is absent, the system falls back to the
   stdlib adapter and keeps going. Missing optional deps appear as `degraded: [duckdb, terraform]` in the
   health summary, not as a crash.
4. **Least privilege by construction.** Default deny: network, grants and secret access are closed unless
   a module explicitly opens them, and every opening carries a justification tag that policy checks read.
5. **Evidence over assertion.** Every control produces an artefact (plan JSON, policy result, grant
   snapshot, masking proof, drift report, audit event). "It works" means "here is the recorded evidence."
6. **Idempotent and environment-parity.** The same code deploys any environment; only variables, state and
   secrets differ. Environment conditionals live in composition, never in business logic.
7. **Deterministic simulation.** Synthetic data, ids and timestamps are seeded, so runs and snapshots are
   reproducible and diffable in CI.
8. **Money and PII are handled deliberately.** Decimal money, explicit masking, no PII in logs, and
   redaction tests are non-negotiable.
9. **Green-by-default CI.** A clean clone's pipeline is green without credentials; anything needing a
   secret is a separately gated job that *skips* (not fails) when secrets are absent.

---

## 5. Simulation strategy (the $0 mandate)

The POC runs on a **three-tier fidelity ladder**. Tier L0 and L1 need **no paid service and no
credentials**; Tier L2 is optional. The binding is selected by `LVOPS_TIER` (default: `L1` if real local
engines are detected, otherwise `L0`) and may be overridden per adapter.

### 5.1 The ladder

| Tier | What is real | What is simulated | Prereqs | Cost |
|---|---|---|---|---|
| **L0 — Pure local** | Python control-plane logic, SQL semantics (SQLite), each service's state machine, all business logic | Azure, Fabric, Snowflake, Key Vault, Data Factory, Delta/Parquet format, Terraform execution | Python 3.12 + `pyyaml` (already present) | $0, offline |
| **L1 — Real local engines** | + real **Terraform** (fmt/validate/plan/test with mock providers), real **DuckDB** SQL, real **Delta** (`deltalake`/`pyarrow`), real **RSA** key-pairs (`cryptography`), `checkov`/`tflint`/`trivy` | Azure/Fabric/Snowflake control planes; provider API calls (mocked) | `winget install Hashicorp.Terraform`; `pip install duckdb pyarrow deltalake cryptography`; optional `checkov`, `tflint` | $0, offline |
| **L2 — Real cloud (free trials, optional)** | Real Snowflake dynamic tables/masking/key-pair auth; real Fabric OneLake/lakehouse/deployment pipeline; real Azure Key Vault + Storage remote state | Nothing paid; bounded by trial limits | Snowflake 30-day trial, Fabric 60-day trial, Azure free account | Free **within trial credits**, then paid — **never required** |

> Tier selection never changes business logic or the Terraform modules. It changes **adapter wiring**
> and, at L2, credentials/endpoints. A parity test asserts that L0 and L1 produce identical mart outputs.

### 5.2 Capability → local model → real-backend mapping

| Real capability (job / meeting notes) | L0 model (default) | L1 upgrade | L2 (optional real) | What we validate |
|---|---|---|---|---|
| **Azure RG/subscription, tags, RBAC** | `azurerm` Terraform modules + a locally **generated resource graph** checked by policy rules | `terraform validate` + `terraform test` (mock providers) | `azurerm` apply on free account | Module correctness, naming/tag policy, least-privilege role sets |
| **Remote state in Azure Storage + env separation** | `local` backend with per-env state files `envs/<env>/terraform.tfstate` (mirrors state-key separation) | `backend.tf` with `backend "azurerm"` + `-backend-config` per env (runnable at L2) | Real storage container + state locks | State isolation, key layout, import/drift workflow |
| **Entra ID / managed identity / service principal** | Identity model in `identity/*.yaml`; local `IdentityProvider` issues HMAC-JWT actors with scopes | real RS256 key-pairs (`cryptography`) | Real tenant/SPN + GitHub OIDC | Scope checks, no-secret-in-code, token TTL |
| **Azure Key Vault** | File-based `LocalSecretStore` (versions, soft-delete, RBAC, audit log) under `.lvops/state/secrets/` (gitignored) | optional `Lowkey Vault` adapter if Docker/Java exist later | Real `kv-lv-<env>` via `azure-keyvault-secrets` | Versioning, rotation, access policy, audit trail |
| **Private endpoints / no public network** | Network intent declared in Terraform + policy rules forbidding public access | `checkov`/`conftest` enforce it in CI | Real private endpoints | Posture is testable, not a comment |
| **Snowflake role hierarchy / warehouses / resource monitors** | `snowflake/*.yaml` + `sql/ddl` compiled into an emulated catalog on SQLite; `WAREHOUSE`/`RESOURCE MONITOR` enforced by the emulator | DuckDB executes SQL; catalog logic unchanged | Real Snowflake via `snowflake` provider | Grants matrix, credit guard, warehouse sizing, env isolation |
| **Snowflake dynamic tables** | `DYNAMIC TABLE` descriptor (`target_lag`, `warehouse`, `query`, `refresh_mode`) + scheduler materialising a results table from the lake | DuckDB `CREATE TABLE AS` refresh | Real `CREATE DYNAMIC TABLE` | Lag semantics, refresh cost attribution, no duplicate load |
| **Masking / row-access / tags** | SQL-rewriting guard in the query path + policy objects + redaction tests | same | Real masking + tag policies | PII never reaches the reporter role unmasked |
| **Key-pair auth for service users** | HMAC "key-pair" (private/public fingerprint) bound to a service user; login rejected on mismatch | real RSA via `cryptography` | Real `RSA_PUBLIC_KEY` on user | AuthN fails on tamper; rotation |
| **Fabric capacity / CU / domains / workspaces / lakehouses** | `fabric/*.yaml` declarative model; `lh_bronze/silver/gold` written as **Delta-like** dirs; per-run capacity meter | real Delta via `deltalake` | Real Fabric workspace/lakehouse | Medallion layout, CU cost, item-as-code, promotion |
| **Fabric Git integration + deployment pipeline** | Items are files in `poc/fabric/items/**`; promotion = branch/tag + `lvops promote` diffing item definitions d→t→p | same | Real Git integration + deployment pipeline | Item diffing, stage promotion, drift |
| **Fabric Data Factory / ADF pipelines** | ADF-compatible **JSON** pipeline definitions run by a local runner (copy/notebook/foreach/wait/until/if) with params, retries, run history | same | Real Data Factory pipelines | Parameterization, scheduling, monitoring, troubleshooting |
| **Iceberg / BI read path (no Snowflake compute)** | `reporting/` reads gold **Delta-like** directly via a read-only catalog; cost attributed to "Fabric", not "Snowflake" | Parquet/Delta reader | Real Iceberg/OneLake + Power BI | Cost routing correctness, semantic model as code |
| **Legacy AWS EDW bridge (no replication)** | Read-only `shortcut` mount in the lake model + a policy forbidding copy/replicate verbs | same | Real shortcut | No-replication is enforced, not assumed |
| **Azure Monitor / Log Analytics, Fabric capacity metrics** | Structured JSON logs → `MetricsSink` (JSONL) → SLI computation + HTML dashboard + alert rules | optional OTel export | Real Log Analytics | SLIs, alert thresholds, run correlation |
| **Azure Policy / Checkov / tflint** | Rule engine over the generated resource graph | `checkov`/`tflint`/`trivy` in CI | Azure Policy | Policy-as-code blocks bad PRs |
| **GitLab CI/CD → GitHub mirror** | `.gitlab-ci.yml` (primary) + `.github/workflows/*` that runs; local `lvops ci simulate` executes stages offline | real `terraform test` in CI | GitLab runners + cloud creds | Gates, approvals, secretless, drift |

### 5.3 What is explicitly *not* proven locally

- Azure provider **network** behaviour (real data plane for Key Vault/Storage), real Entra token
  issuance and real PrivateLink DNS. Represented by policy + `terraform test` mocks; truly exercised only
  at Tier L2.
- Snowflake **query-engine** exactness (SQLite/DuckDB are close, not identical). Snowflake-specific SQL is
  confined to a thin, documented layer so L2 differences are contained.
- Fabric **capacity throttling** under load. We model CU consumption and a guard, not real smoothing.

---

## 6. Repository layout

The POC is **self-contained under `poc/`** so it does not entangle with the existing challenge code
(`pipeline.py`, `src/`, `outputs/`). Documentation lives in `docs/dataops-poc/`.

```
Candidate_Pack/
├─ docs/dataops-poc/
│  ├─ SPEC.md                     # this document
│  └─ diagrams/                   # (optional) rendered architecture diagrams
├─ .github/workflows/             # GitHub mirror of the GitLab pipeline (runs free)
│  ├─ ci.yml                      # lint + tests + terraform validate/test + policy scan
│  ├─ deploy.yml                  # gated plan/apply via protected Environment
│  └─ drift.yml                   # scheduled drift detection (plan -detailed-exitcode)
├─ .gitlab-ci.yml                 # primary pipeline artefact (job-faithful; runs where a runner exists)
├─ poc/
│  ├─ README.md                   # how to run each tier + command cookbook
│  ├─ pyproject.toml              # package metadata; core = stdlib only; extras = [l1], [l2]
│  ├─ lvops/                      # Python package (control plane + simulators)
│  │  ├─ __main__.py              # enables `python -m lvops`
│  │  ├─ cli.py                   # `up`, `down`, `demo`, `health`, `deploy`, `promote`, `ci`, …
│  │  ├─ config.py                # env/tier/paths; deterministic seeds
│  │  ├─ ports/                   # interfaces (Protocol/ABC): SecretStore, SqlEngine, LakeTable, …
│  │  ├─ adapters/                # L0/L1/L2 implementations of each port
│  │  ├─ azure/                   # identity model, resource-graph, policy engine
│  │  ├─ fabric/                  # capacity, workspaces, lakehouses, deployment pipeline, item model
│  │  ├─ snowflake/               # catalog, roles, warehouses, monitors, dynamic tables, masking
│  │  ├─ datafactory/             # ADF-compatible pipeline model + local runner + scheduler
│  │  ├─ lake/                    # Delta-like writer/reader (L0) & delta adapter (L1)
│  │  ├─ pipelines/               # ingest / curate / serve / reconcile orchestration in Python
│  │  ├─ observability/           # structured logging, MetricsSink, SLIs, alerts, dashboard
│  │  ├─ cost/                    # credit/CU model, budgets, reports
│  │  ├─ governance/              # policies, audit log, evidence bundler
│  │  └─ reporting/               # semantic-model-as-code + NL-to-SQL guardrail (serving)
│  ├─ terraform/
│  │  ├─ modules/                 # network, identity, keyvault, storage(state), snowflake, fabric, obs
│  │  ├─ envs/{dev,stg,prod}/     # composition: main.tf, variables.tf, *.tfvars, backend.hcl, tests/
│  │  └─ policies/                # conftest/OPA + checkov config + custom rules
│  ├─ sql/
│  │  ├─ ddl/                     # roles/grants/warehouses/monitors/masking/dynamic tables
│  │  ├─ marts/                   # gold marts + reconciliation queries
│  │  └─ reporting/               # sample report SQL (Loan TB, Delinquency, Portfolio Summary)
│  ├─ fabric/items/               # item definitions versioned as code (lakehouse, notebook, pipeline, semantic model)
│  ├─ contracts/                  # schema contracts (bc-extract/v1, report-catalog/v1, dq rules)
│  ├─ data/
│  │  ├─ seed/                    # deterministic synthetic source snapshots (small, committed)
│  │  └─ fixtures/                # fault-injection fixtures (bad schema, dup key, stale source)
│  ├─ tests/                      # unit, contract, integration, policy, parity, snapshot
│  └─ .lvops/                     # RUNTIME state (gitignored): state, secrets, lake, logs, runs, cost
└─ (existing challenge files untouched)
```

**Separation rule:** `poc/lvops/**` may import from `poc/lvops/ports` and adapters only; business logic
(`pipelines/`, `reporting/`, `cost/`, `governance/`) must depend on **ports**, never on a concrete adapter.

---

## 7. Domain and data model

### 7.1 Synthetic source domain (LoanVision 365 / Business Central slice)

Synthetic but faithful to a mortgage-finance reporting platform. Data is generated deterministically
(seed in `poc/lvops/config.py`) and snapshotted under `poc/data/seed/` so the repo is self-contained and
CI diffs are stable.

| Source entity | Grain | Key fields | PII? | Served by (mock) |
|---|---|---|---|---|
| `borrower` | 1 / borrower | `borrower_id`, `full_name`, `ssn`, `region` | **Yes** (name, ssn) | BC API `/borrowers` |
| `loan` | 1 / loan | `loan_id`, `borrower_id`, `branch_code`, `product`, `principal`, `rate`, `origination_date`, `status` | No (linkage only) | BC API `/loans` |
| `gl_entry` | 1 / journal line | `entry_id`, `loan_id?`, `account`, `cost_center`, `debit`, `credit`, `posting_date` | No | BC API `/glEntries` |
| `servicing_event` | 1 / event | `event_id`, `loan_id`, `event_type`, `amount`, `event_date` | No | BC custom function |
| `report_catalog` | 1 / report | `report_id`, `name`, `legacy_format`, `target_format`, `owner`, `priority`, `status` | No | Reference file (`contracts/`) |

The **`report_catalog`** encodes the "150 reports" inventory. Lifecycle: `catalogued → in_progress →
converted → retired`. The POC ships **3 converted samples** (Loan Trial Balance, Delinquency Aging,
Portfolio Summary) and leaves the remaining rows `catalogued`, so the conversion pattern is demonstrated
without pretending to have migrated 150 real reports.

### 7.2 Data-quality and classification model

Each column carries metadata: `datatype`, `nullable`, `pii` (none/name/ssn/account), `business_key`,
and `dq` rules. This metadata drives three things at once — **schema enforcement**, **masking**, and
**DQ tests** — so they cannot drift apart.

- **Business keys** (uniqueness): `loan.loan_id`, `gl_entry.entry_id`, `servicing_event.event_id`,
  `report_catalog.report_id`.
- **Referential integrity:** `loan.borrower_id → borrower.borrower_id`, `gl_entry.loan_id → loan.loan_id`
  (nullable), `servicing_event.loan_id → loan.loan_id`.
- **Domain checks:** `loan.status ∈ {CURRENT, DELINQUENT, PAID_OFF, CHARGED_OFF}`,
  `loan.principal ≥ 0`, `gl_entry.debit ≥ 0 && credit ≥ 0`, `debit>0 XOR credit>0` per line.
- **Reconciliation:** `Σ gl_entry.debit − Σ gl_entry.credit = 0` per posting batch (trial-balance
  invariant); loan payoffs tie to servicing events.
- **Freshness:** latest source watermark must be within `freshness_sla` (env-configured; dev 24h).

**PII classification:** `borrower.full_name = NAME`, `borrower.ssn = SSN_NATIONAL_ID`,
`loan.loan_id`/`account` derived account numbers = `ACCOUNT_NUMBER` (join-safe, masked for non-admin
roles). Classification is declared **once** in `contracts/classification.yaml` and consumed by the
masking policies, the redaction tests and the audit bundle.

### 7.3 Lakehouse layers and marts (the medallion)

| Layer | Location (OneLake-style path) | Content | Contract |
|---|---|---|---|
| **bronze** | `lh_bronze/Tables/<entity>_raw` | Append-only raw JSON + ingest metadata (`_ingest_ts`, `_source`, `_batch_id`, `_watermark`) | Mirrors `bc-extract/v1`; no transformations except lineage columns |
| **silver** | `lh_silver/Tables/<entity>` | Typed, deduplicated, `borrower` **tokenised/masked**, conformed names, SCD-free snapshot | Enforced schema; business keys unique; referential + domain checks pass |
| **gold** | `lh_gold/Tables/<mart>` | Star schema + report marts: `dim_loan`, `dim_account`, `dim_branch`, `fact_gl_entry`, `fact_servicing_event`, `mart_loan_trial_balance`, `mart_delinquency_aging`, `mart_portfolio_summary` | Reporting-ready; masking policies apply on read |
| **serving** | `lh_gold` read directly + Snowflake marts | Semantic-model-as-code + NL guardrail reads gold; Snowflake holds reconciliation + self-serve marts | Same gold tables, two read paths |

**Delta-like physical model (L0).** Each table is a directory:
`<table>/_delta_log/00000000000000000000.json …` (commit log with `add`/`remove`, schema, row count) plus
one JSONL data file per commit. This preserves the Delta mental model — **schema, history, time travel
(`VERSION AS OF`), idempotent append by `_batch_id`** — without `pyarrow`. At L1 the same logical table is
written as real Parquet + Delta by `deltalake`; readers select the adapter from `LVOPS_TIER`.

**Idempotency:** every write is keyed by `_batch_id = hash(source, entity, watermark)`. Re-ingesting the
same batch is a no-op (dedup by key) at both bronze and silver. Compaction (`OPTIMIZE`/`VACUUM` analog)
rewrites small files and drops unreferenced versions older than `retention`.

---

## 8. Environments and promotion

### 8.1 Environment matrix

| Concern | `dev` | `stg` | `prod` |
|---|---|---|---|
| Terraform state | `envs/dev/terraform.tfstate` (local) / `tfstate/dev.tfstate` key (Azure) | `…/stg/…` | `…/prod/…` |
| Snowflake database | `LV_DEV` | `LV_STG` | `LV_PROD` |
| Snowflake warehouses | `WH_*_XS` (auto-suspend 60s) | `WH_*_S` | `WH_*_M` + tighter monitors |
| Fabric capacity | `cap-lv-dev` (F2 analog, lowest CU) | `cap-lv-stg` (F4) | `cap-lv-prod` (F8) |
| Fabric workspaces | `ws-lv-dev-{finance,lending,platform}` | `ws-lv-stg-*` | `ws-lv-prod-*` |
| Key Vault | `kv-lv-dev` | `kv-lv-stg` | `kv-lv-prod` |
| Secret strategy | local `.lvops/state/secrets` | local or L2 vault | L2 vault; access via OIDC only |
| Data volume | 1 month, tiny | 3 months | 12 months (simulated scale label only) |
| Approvals | none (auto) | 1 reviewer | 2 reviewers + change window |
| Network posture | private-by-default policy active | same | same, stricter |

Environments are **identical in structure** and differ only by variables (`*.tfvars`, env YAML). "Prod"
behaviour is validated by the same tests as dev, at the same tier — the difference is the approval gate
and the guardrails, not the code.

### 8.2 Promotion path

```
feature branch ──PR──► main ──(tag v*)──► deploy stg ──approval──► deploy prod
        │                 │                    │                        │
   plan-only CI      full CI + plan       gated apply              gated apply
```

Promotion is **artefact-driven**: the Terraform plan and the Fabric item bundle are produced once and
promoted by reference (checksum) so the approved plan is the applied plan. `lvops promote --from stg
--to prod --dry-run` shows the item/environment diff before approval (mirrors a Fabric deployment
pipeline preview, simulated).

---

## 9. IaC design — Terraform

Terraform is the single source of truth for Azure foundations, Snowflake administration and the Fabric
governance objects. It is organised as **small composable modules** + **thin per-environment
compositions**, so a change to a module propagates to all envs and a change to an env is only ever
variables/composition. (Local execution of Terraform is Tier L1; **CI on GitHub runs it for free**, so a
machine without Terraform still exercises it.)

### 9.1 Module catalog

| Module | Responsibility | Key resources (azurerm / snowflake / fabric) | Interface (inputs → outputs) |
|---|---|---|---|
| `modules/network` | VNet/subnet intent, private DNS zones, **private endpoints only**, deny public network | `azurerm_virtual_network`, `azurerm_private_endpoint`, `azurerm_private_dns_zone*`, `azurerm_*_network_rules` | `cidrs`, `env` → `subnet_ids`, `private_dns_zone_ids` |
| `modules/identity` | Managed identities + service principals + federated credentials + role assignments (least privilege) | `azurerm_user_assigned_identity`, `azurerm_federated_identity_credential`, `azurerm_role_assignment` | `actors[]`, `scopes` → `principal_ids` |
| `modules/keyvault` | Key Vault with RBAC auth, soft-delete, purge protection, private endpoint, secret **references only** | `azurerm_key_vault`, `azurerm_key_vault_secret` (refs), `azurerm_private_endpoint` | `name`, `env`, `access[]` → `vault_uri` |
| `modules/storage_state` | Storage account + container for **remote Terraform state**, versioning, private endpoint | `azurerm_storage_account`, `azurerm_storage_container`, `azurerm_private_endpoint` | `env` → `container`, `resource_id` |
| `modules/snowflake` | Databases, schemas, roles hierarchy, grants, warehouses, resource monitors, network policy, masking/row-access policies, dynamic tables | `snowflake_database`, `snowflake_role`, `snowflake_grant_*`, `snowflake_warehouse`, `snowflake_resource_monitor`, `snowflake_network_policy`, `snowflake_dynamic_table`, `snowflake_masking_policy` | `env`, `warehouses[]`, `roles[]`, `grants[]` → `databases`, `role_names` |
| `modules/fabric` | Domains, workspaces bound to capacity, Git integration + deployment pipeline, lakehouse items | `fabric_domain`, `fabric_workspace`, `fabric_*` (or `restapi` provider where M365/Fabric provider lags) | `env`, `domains[]`, `capacity_id` → `workspace_ids` |
| `modules/observability` | Log Analytics / diagnostics settings intent, alert rule stubs, budget + action group | `azurerm_log_analytics_workspace`, `azurerm_monitor_diagnostic_setting`, `azurerm_monitor_metric_alert`, `azurerm_consumption_budget` | `env`, `slos[]` → `workspace_id`, `alert_ids` |
| `modules/tagging` (helper) | Enforce the tag schema and naming | locals only | `env`, `owner`, `cost_center` → `tags` |

> Provider note: `azurerm` and `snowflake` are stable and are the primary modules. The **Fabric/M365
> provider is less mature**, so the Fabric module supports a **`restapi` fallback** (calls to Fabric REST
> endpoints) that is exercised at L1/L2, and a pure data-model fallback at L0. This mirrors real-world
> Terraform: not every SaaS has a mature provider, so the module contract stays stable while the
> implementation strategy changes.

### 9.2 Environment composition, providers and remote state

Each `envs/<env>/` is a small root module that pins provider versions and wires modules with env vars:

```hcl
# envs/prod/main.tf (illustrative)
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    azurerm    = { source = "hashicorp/azurerm",    version = "~> 4.0" }
    snowflake  = { source = "snowflakedb/snowflake", version = "~> 1.0" }
  }
  backend "azurerm" {}                    # configured by -backend-config=backend.hcl (L2)
}

module "tagging"  { source = "../../modules/tagging"  env = "prod" owner = "dataops" cost_center = "Guild.LV" }
module "network"  { source = "../../modules/network"  env = "prod" cidrs = var.cidrs }
module "keyvault" { source = "../../modules/keyvault" env = "prod" name = "kv-lv-prod" access = var.vault_access }
module "snowflake"{ source = "../../modules/snowflake" env = "prod" warehouses = var.warehouses
                    roles = var.roles grants = var.grants network_policy = var.network_policy }
module "fabric"   { source = "../../modules/fabric"   env = "prod" domains = var.domains capacity_id = var.capacity_id }
```

```hcl
# envs/prod/backend.hcl  (Azure remote state — used at L2; the SAME file documents the state-key layout)
resource_group_name  = "rg-lv-tfstate"
storage_account_name = "stlvprodstate"
container_name       = "tfstate"
key                  = "prod.tfstate"     # dev.tfstate / stg.tfstate per env  ⇒ state isolation
use_azuread_auth     = true               # no storage keys; Entra identity only
```

- **Offline (L0/L1):** backend is `local`, state files live under `envs/<env>/terraform.tfstate`
  (gitignored). State isolation and key layout mirror Azure exactly, so moving to `azurerm` is a config
  change.
- **Provider auth (L2):** `azurerm` via **OIDC federated credential** (no client secret); `snowflake`
  via **key-pair** held in Key Vault. Neither ever lives in code or CI variables.
- **Version pinning + lock file:** `.terraform.lock.hcl` committed; `terraform init -upgrade` only via a
  dedicated PR. Provider upgrades are their own reviewable change.

### 9.3 Import, drift handling and safe apply

Real DataOps inherits brownfield resources; the POC proves the workflow even though the "existing" estate
is synthetic.

1. **Adopt existing resources** — `import` blocks (declarative, reviewable) rather than ad-hoc
   `terraform import`:

   ```hcl
   import {
     to = module.keyvault.azurerm_key_vault.this
     id = "/subscriptions/0000.../resourceGroups/rg-lv-prod/providers/Microsoft.KeyVault/vaults/kv-lv-prod"
   }
   ```
   `terraform plan` shows a no-op if the HCL matches reality; anything else is drift you must reconcile
   before the import is trusted.
2. **Detect drift** — the scheduled `drift.yml` job runs
   `terraform plan -detailed-exitcode` (exit `0` = no drift, `2` = drift, `1` = error) and fails/opens a
   ticket on `2`. Local equivalent: `lvops drift --env prod` runs the same semantics against the L0 graph
   or shells out to Terraform at L1.
3. **Change vs configuration** — `terraform plan -refresh-only` distinguishes *provider drift* (someone
   changed the cloud) from *configuration change* (someone changed the code). The runbook always triages
   with refresh-only first.
4. **Approved-plan apply** — CI writes `plan.out` (and `plan.json` for audit), posts the diff as a PR
   comment, and gates on approval; apply uses the **saved plan** so the applied plan equals the approved
   plan. Human-in-the-loop for `stg`/`prod`.
5. **State surgery is explicit** — refactors use `moved {}` blocks (not `state rm`/`state mv`), so the
   change is visible in review and safe across environments.

### 9.4 Testing and policy-as-code for IaC

`terraform test` runs **offline** using `mock_provider`, so CI proves module behaviour without any cloud
account:

```hcl
# envs/dev/tests/snowflake_guard.tftest.hcl
mock_provider "azurerm" {}
mock_provider "snowflake" {}

run "prod_has_resource_monitors_and_no_public_network" {
  command = plan
  variables { env = "prod" /* ... */ }
  assert {
    condition     = length(module.snowflake.resource_monitors) > 0
    error_message = "Every warehouse must have a resource monitor."
  }
  assert {
    condition     = module.network.public_network_access_enabled == false
    error_message = "Public network access must be disabled; use private endpoints."
  }
}
```

Policy gates (CI + local where installed):

| Tool | Checks | Gate |
|---|---|---|
| `terraform fmt -check -recursive` | formatting | fail |
| `terraform validate` | syntax + provider schema | fail |
| `terraform test` | module assertions (mock providers) | fail |
| `tflint` (+ azurerm/snowflake rulesets) | provider-specific lint, deprecated args | fail on warnings |
| `checkov` | security/compliance (encryption, public exposure, missing logs, wildcards) | fail on HIGH |
| `conftest`/OPA (`poc/terraform/policies/*.rego`) | **custom** org rules: tag schema, no `*` grants, private-only, required resource monitors, naming | fail |
| `trivy config` (optional) | IaC misconfig scan (redundant with checkov but cheap) | report |

Custom OPA rules encode the *non-negotiables* this project cares about:

```rego
package lvops.terraform
deny[msg] {                                  # no public network on data services
  some r
  r := input.resource_changes[_]
  r.change.after.public_network_access_enabled == true
  msg := sprintf("%s exposes public network access", [r.address])
}
deny[msg] {                                  # grants must never be account-wide/global roles
  some r
  r := input.resource_changes[_]
  startswith(r.type, "snowflake_grant_")
  r.change.after.privilege == "OWNERSHIP"
  r.change.after.on_account_object_type == "ACCOUNT"
  msg := sprintf("%s grants account-wide ownership", [r.address])
}
```

---

## 10. Snowflake administration design

Snowflake is administered **as code** (Terraform module + versioned SQL DDL). The local emulator
materialises the same role/warehouse/grant/masking objects into a catalog and enforces their semantics;
at L2 the identical DDL runs against a real trial account.

### 10.1 Role hierarchy (functional vs access roles)

Two orthogonal sets, never mixed: **functional roles** map to job functions; **access roles** own
privileges on objects. Functional roles are granted access roles. Services and humans get functional
roles only — never object privileges directly. This makes "who can read gold" answerable without reading
every grant.

```
ACCOUNTADMIN  (break-glass only; MFA; not used by automation)
├─ SECURITYADMIN ─ (user/role admin; policy admins operate here)
├─ SYSADMIN ──────── LV_DATAOPS_ADMIN
│                     ├─ LV_LOADER       ──► [LV_READ_RAW, LV_WRITE_BRONZE, LV_USAGE_WH_LOAD]
│                     ├─ LV_TRANSFORMER  ──► [LV_READ_BRONZE, LV_READ_SILVER, LV_WRITE_SILVER,
│                     │                       LV_WRITE_GOLD, LV_USAGE_WH_TRANSFORM]
│                     ├─ LV_REPORTER     ──► [LV_READ_GOLD, LV_USAGE_WH_BI]
│                     └─ LV_AUDITOR      ──► [LV_READ_AUDIT, LV_READ_GOLD_MASKED]
└─ ...               (no path from functional roles to ACCOUNTADMIN)
```

| Functional role | Used by | Purpose | Access roles |
|---|---|---|---|
| `LV_LOADER` | `SVC_LV_LOADER` (key-pair) | land raw extracts | `LV_WRITE_BRONZE`, `LV_READ_RAW`, `LV_USAGE_WH_LOAD` |
| `LV_TRANSFORMER` | `SVC_LV_TRANSFORMER` (key-pair) | bronze→silver→gold, refresh dynamic tables | `LV_WRITE_SILVER`, `LV_WRITE_GOLD`, `LV_READ_BRONZE`, `LV_USAGE_WH_TRANSFORM` |
| `LV_REPORTER` | `SVC_LV_BI` (key-pair) + BI humans | read gold (masked), build reports | `LV_READ_GOLD`, `LV_USAGE_WH_BI` |
| `LV_AUDITOR` | audit humans, `SVC_LV_AUDITOR` | **read-only** access + audit views | `LV_READ_AUDIT`, `LV_READ_GOLD_MASKED` |
| `LV_DATAOPS_ADMIN` | platform engineers (SSO) | administer warehouses/monitors, not data | inherited by SYSADMIN |

**Future grants** are mandatory so a new table in `GOLD` is automatically readable by `LV_REPORTER`
(no "forgot to grant" incident) while staying read-only. Grants are declared in
`poc/terraform/modules/snowflake/grants.yaml` and rendered to both Terraform and SQL, so the matrix is
single-sourced.

### 10.2 Warehouses, resource monitors, network policy, key-pair auth

**Warehouses** are right-sized per workload and **auto-suspend** aggressively; every warehouse has a
**resource monitor** (credit quota + action). Separate warehouses per workload prevent a heavy load from
starving BI and make credit attribution clean.

```sql
CREATE WAREHOUSE WH_LOAD_XS    WAREHOUSE_SIZE = XSMALL  AUTO_SUSPEND = 60  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE  COMMENT = 'ingest only; cost-center: Guild.LV.Load';
CREATE WAREHOUSE WH_TRANSFORM_S WAREHOUSE_SIZE = SMALL   AUTO_SUSPEND = 60  AUTO_RESUME = TRUE
  COMMENT = 'silver/gold + dynamic tables';
CREATE WAREHOUSE WH_BI_M        WAREHOUSE_SIZE = MEDIUM  AUTO_SUSPEND = 120 AUTO_RESUME = TRUE
  COMMENT = 'reporting; quota-capped';

CREATE RESOURCE MONITOR RM_LOAD_DAILY    WITH CREDIT_QUOTA = 5   FREQUENCY = DAILY
  START_TIMESTAMP = IMMEDIATELY TRIGGERS ON 90 PERCENT DO NOTIFY ON 100 PERCENT DO SUSPEND;
CREATE RESOURCE MONITOR RM_BI_MONTHLY    WITH CREDIT_QUOTA = 200 FREQUENCY = MONTHLY
  TRIGGERS ON 80 PERCENT DO NOTIFY ON 100 PERCENT DO SUSPEND_IMMEDIATE;
ALTER WAREHOUSE WH_LOAD_XS    SET RESOURCE_MONITOR = RM_LOAD_DAILY;
ALTER WAREHOUSE WH_BI_M       SET RESOURCE_MONITOR = RM_BI_MONTHLY;
```

**Network policy** — default deny; only the org egress IPs and (where available) the **PrivateLink**
endpoint may connect. This is the local stand-in for validating *Snowflake → OneLake private
connectivity*: the emulator rejects connections whose source is not on the allow-list, and a test proves a
non-allow-listed origin is refused.

```sql
CREATE NETWORK POLICY NP_LV_PROD ALLOWED_IP_LIST = ('203.0.113.0/24') BLOCKED_IP_LIST = ();
ALTER ACCOUNT SET NETWORK_POLICY = NP_LV_PROD;

-- PrivateLink is represented as an explicit allow of the private endpoint's private IP range
-- (real syntax differs; at L2 this becomes a documented PrivateLink configuration)
```

**Key-pair auth** for every service user; no passwords for automation.

```sql
ALTER USER SVC_LV_LOADER SET RSA_PUBLIC_KEY_2 = 'MIIBIjANBgkqh...';   -- rotation uses _2 then swaps
ALTER USER SVC_LV_LOADER SET DEFAULT_ROLE = LV_LOADER
  DEFAULT_WAREHOUSE = WH_LOAD_XS  NETWORK_POLICY = NP_LV_PROD;
-- RSA_PUBLIC_KEY removed on offboarding; AUTHENTICATION_POLICY enforces key-pair only.
```

At L0 the "key-pair" is an HMAC key whose **fingerprint** is registered on the user; login signs a nonce
with the private key and the emulator verifies the fingerprint. Tampering or a wrong key → `390100
JWT/Key invalid` style error, so the authN failure path is testable without RSA.

### 10.3 Dynamic tables, masking and row access

**Dynamic tables** are how Snowflake consumes the lake *without duplicating internal data*: the query
reads the lake (external table/stage at L2, lake adapter at L0), and Snowflake materialises the result on
a `TARGET_LAG`, refreshing on its own warehouse. Refresh compute is attributed to
`WH_TRANSFORM_S` so it shows up in cost reports, separate from BI.

```sql
CREATE OR REPLACE DYNAMIC TABLE LV_PROD.GOLD.DT_LOAN_BALANCE
  TARGET_LAG = '5 minutes'  WAREHOUSE = WH_TRANSFORM_S  REFRESH_MODE = AUTO
  AS
  SELECT l.loan_id, l.product, l.status, l.principal, SUM(e.debit - e.credit) AS balance
  FROM LV_PROD.RAW.LAKE_GL_ENTRY e            -- external/lake-backed
  JOIN LV_PROD.RAW.LAKE_LOAN     l USING (loan_id)
  GROUP BY 1,2,3,4;
```

**Masking** is applied to classified columns and is **role-aware**; `LV_REPORTER` never sees raw PII,
while an authorised admin role can. Row-access policies scope visibility by region/branch.

```sql
CREATE MASKING POLICY LV_PROD.GOLD.MASK_SSN AS (v STRING) RETURNS STRING ->
  CASE WHEN CURRENT_ROLE() IN ('LV_DATAOPS_ADMIN','SYSADMIN') THEN v
       ELSE CONCAT('***-**-', RIGHT(v,4)) END;

CREATE MASKING POLICY LV_PROD.GOLD.MASK_NAME AS (v STRING) RETURNS STRING ->
  CASE WHEN CURRENT_ROLE() IN ('LV_DATAOPS_ADMIN','SYSADMIN') THEN v
       ELSE REGEXP_REPLACE(v, '\\w', '*') END;

ALTER TABLE LV_PROD.GOLD.DIM_BORROWER MODIFY COLUMN ssn       SET MASKING POLICY MASK_SSN;
ALTER TABLE LV_PROD.GOLD.DIM_BORROWER MODIFY COLUMN full_name SET MASKING POLICY MASK_NAME;
-- tag-based option: ALTER TABLE ... MODIFY COLUMN ssn SET TAG PII='SSN'; (policy bound to the tag)

CREATE ROW ACCESS POLICY LV_PROD.GOLD.RAP_REGION AS (region STRING) RETURNS BOOLEAN ->
  CURRENT_ROLE() IN ('LV_DATAOPS_ADMIN','SYSADMIN','LV_AUDITOR')
  OR region = CURRENT_SESSION_REGION();   -- session context set from the caller's entitlements
ALTER TABLE LV_PROD.GOLD.DIM_LOAN ADD ROW ACCESS POLICY RAP_REGION ON (region);
```

**Proof, not promise:** a redaction test logs in as each functional role, queries the PII columns and
asserts the output matches the masked/unmasked expectation. The audit bundle stores the policy
definitions plus the test result.

### 10.4 Environment management and Business-Critical features

- **Databases per environment** (`LV_DEV`, `LV_STG`, `LV_PROD`) with identical schema; no cross-env
  references. Non-prod seeds from **zero-copy clone** (`CREATE DATABASE LV_DEV CLONE LV_PROD`) where L2
  allows it; at L0 a logical clone of the catalog + data snapshot stands in.
- **Warehouse structure** is identical across envs; only size/monitors change (see §8.1), keeping queries
  portable and avoiding "works in dev, fails in prod" surprises.
- **Business-Critical features** (Tri-Secret Secure, replication/failover) are declared as *intent* and
  validated by policy, but are explicitly marked `not_exercised_local`. At L2 they become real account
  settings; the spec keeps them out of the critical path so their absence doesn't block the POC.

---

## 11. Microsoft Fabric administration design

Fabric is the **lakehouse and BI plane**: OneLake storage, lakehouse items, Data Factory pipelines and the
capacity that pays for it. Everything is declared as **item-as-code** under `poc/fabric/items/` and
materialised by the emulator; the promotion model mirrors a Fabric **deployment pipeline**.

### 11.1 Capacity, tenant settings, domains, workspaces

| Concept | Declared as (code) | Simulated by | Guardrail |
|---|---|---|---|
| **Capacity** (`cap-lv-<env>`) | `fabric/capacity.yaml` (SKU analog, region, admins) | CU meter per run; `capacity_state` | per-env CU budget; **auto-pause** when exhausted |
| **Tenant settings** | `fabric/tenant-settings.yaml` | policy evaluation at deploy time | deny-by-default: only allow-listed connectors/settings |
| **Domains** (`Finance`, `Lending`, `Platform`) | `fabric/domains.yaml` | workspace→domain binding | a workspace belongs to exactly one domain |
| **Workspaces** (`ws-lv-<env>-<domain>`) | `fabric/workspaces.yaml` | logical container for items | principal access via groups, not individuals |
| **Lakehouses** (`lh_bronze/silver/gold`) | `items/lakehouse/*.json` | Delta-like/Delta directory | schema enforced at write |

Capacity is a **shared, metered** resource: the emulator accrues CU-seconds per activity (copy, notebook,
refresh) and a deploy is refused if it would exceed the capacity's configured budget. This is the mechanism
that makes "cost governance for Fabric capacity" real rather than a dashboard after the fact.

### 11.2 OneLake layout, lakehouses, shortcuts and the BI read path

```
OneLake (per capacity)
└─ ws-lv-<env>-<domain>/
   ├─ lh_bronze.Lakehouse/Tables/{borrower,loan,gl_entry,servicing_event}_raw/
   ├─ lh_silver.Lakehouse/Tables/{borrower,loan,gl_entry,servicing_event}/        (PII masked/tokenised)
   ├─ lh_gold.Lakehouse/Tables/{dim_*,fact_*,mart_*}/
   └─ shortcuts/legacy_edw__{portfolio,snapshot}/   ← read-only bridge (no replication)
```

- **Shortcuts** implement the **legacy AWS EDW bridge without cross-cloud replication**: the gold/silver
  logic references `shortcuts/legacy_edw__*` as if local, while a policy forbids `COPY`/`REPLICATE` verbs
  targeting them. A test asserts (a) reads succeed and (b) any copy/replicate activity is rejected.
- **BI / Iceberg read path** — the reporting layer reads `lh_gold` **directly on Fabric capacity**, so BI
  queries do **not** consume Snowflake credits. A cost test asserts the serving queries are attributed to
  `fabric` and **zero** Snowflake credits. At L2 this path is a real OneLake/Iceberg + Power BI connection.
- **PII at rest in the lake** — silver already tokenises the borrower PII; the gold `dim_borrower` holds
  both a masked (`full_name_masked`, `ssn_masked`) and a **vaulted** reference (`borrower_sk`) so reports
  never need raw PII and re-identification requires a separate, audited join.

### 11.3 Git integration and the deployment pipeline (promotion)

Fabric **Git integration** stores each item's definition as files in Git; the **deployment pipeline**
promotes item definitions across Dev → Test → Prod workspaces. The POC reproduces both:

- **Item-as-code:** `poc/fabric/items/<type>/<name>.json` (lakehouse, notebook, Data Factory pipeline,
  semantic model) are the source of truth. A de-serialised `item.yaml` holds the fabric-facing metadata
  (workspace, domain, description, sensitivity label).
- **Deployment pipeline:** `poc/fabric/deployment-pipeline.yaml` declares stages `dev → stg → prod`
  bound to the workspace pairs. `lvops promote --from dev --to stg --dry-run` performs an **item diff**
  (added/changed/removed) exactly like the Fabric "compare" view, then applies on approval.
- **Drift:** if a workspace item is edited out-of-band (simulated by mutating the materialised item
  store), `lvops fabric drift` reports it against Git — the same reconciler used by Terraform drift.

### 11.4 Data Factory pipelines (parameterised, scheduled, monitored)

Pipelines are authored in an **ADF/Fabric-compatible JSON** shape, stored as Fabric items, and executed by
a local runner that implements the subset of activity semantics the platform needs. The same JSON is
importable into Fabric Data Factory at L2.

```jsonc
// poc/fabric/items/pipeline/pl_ingest_bc_api.json (abridged)
{
  "name": "pl_ingest_bc_api",
  "properties": {
    "parameters": {
      "env":        { "type": "string" },
      "entity":     { "type": "string" },
      "watermark":  { "type": "string" }
    },
    "activities": [
      { "name": "CopyBorrowers", "type": "Copy",
        "policy": { "timeout": "0:10:00", "retry": 2, "retryIntervalInSeconds": 30 },
        "typeProperties": {
          "source": { "type": "BcApiSource", "entity": "borrowers",
                      "watermark": "@pipeline().parameters.watermark" },
          "sink":   { "type": "LakehouseSink", "table": "borrower_raw" }
        } },
      { "name": "Notebook_Conform", "type": "Notebook", "dependsOn": [ { "activity": "CopyBorrowers" } ],
        "typeProperties": { "notebook": "nb_conform_borrower", "parameters": { "env": "@pipeline().parameters.env" } } },
      { "name": "RunDQ", "type": "IfCondition", "dependsOn": [ { "activity": "Notebook_Conform" } ],
        "typeProperties": { "expression": "@equals(activity('Notebook_Conform').Status,'Succeeded')", "ifTrueActivities": [ /* dq */ ] } }
    ]
  }
}
```

**Runner semantics (must match Data Factory expectations):**

- **Parameters & expressions** — the tiny expression language resolves `@pipeline().parameters.*`,
  `@activity('X').output.*`, `@utcNow()`, `@formatDateTime()`; unresolvable expressions are a hard error.
- **Dependency graph** — `dependsOn` builds a DAG; the runner executes ready activities (sequential by
  default; `forEach` with `isSequential=false` gives bounded parallelism).
- **Reliability** — per-activity `retry`/`retryInterval`, `timeout`, and a **failure path** (`onFailure`)
  that routes to an alert/compensation activity; a pipeline run fails fast unless an activity opts into
  continue-on-error.
- **Scheduling** — triggers (`tumbling`/`schedule` cron) declared in `items/trigger/*.json`; backfill by
  replaying a window; concurrency policy prevents overlapping runs of the same pipeline.
- **Monitoring** — each run writes `runs/<pipeline>/<runId>.json` (status, durations, per-activity
  status, rows copied, errors). `lvops runs --pipeline pl_ingest_bc_api --last 10` and the ops dashboard
  render this; a failed activity links straight to its error and the offending input.
- **Troubleshooting loop** — a failed run is re-runnable with the same parameters (`lvops runs replay
  <runId>`), which is the local equivalent of "Debug/Rerun from failed activity" in Data Factory.

---

## 12. Key Vault, identity and secretless CI

### 12.1 Secret store (Key Vault model)

No secret lives in code, `.tfvars`, or CI variables (except, at L0, an obviously fake bootstrap value).
The `SecretStore` port models the Key Vault contract the platform relies on:

| Capability | Key Vault behaviour modelled | L0 implementation | L2 |
|---|---|---|---|
| Names + versions | `name`, `version` (GUID), enable/disable | file per secret with versioned records | real vault |
| **Soft-delete + purge protection** | deleted secrets retained N days, undeletable early | tombstone + `recover` command | real |
| **RBAC data-plane** | roles: `Key Vault Secrets User` vs `Officer` | per-principal permission map | real `azurerm_role_assignment` |
| **Access audit** | every `get`/`set` logged with caller identity | append-only `audit.jsonl` | Log Analytics |
| Private endpoint only | public access disabled | enforced by policy | real PE |
| Key material | RSA key for Snowflake key-pair, HMAC for OIDC sign | `.lvops/state/secrets/` (gitignored) | real keys |

Secret naming is centralised (`config.secret_ref(...)`), so a rename is one change and a missing secret is
a clear startup error — never a silent `None`.

### 12.2 Identity model and the OIDC flow (no long-lived cloud creds)

Three actor classes, all least-privilege: **human** (via SSO/group → functional role), **service**
(service principal/managed identity → one functional role), **CI** (workload identity federation via
OIDC → short-lived token). The POC models the CI OIDC flow explicitly:

```
 GitHub Actions job (id-token: write)
        │  requests OIDC JWT: iss=token.actions.githubusercontent.com, sub=repo:…:ref:refs/heads/main
        ▼
 Local STS (adapter)  ── validates issuer/audience/sub against policy ──►  issues short-TTL access token
        │                                                                    (scoped to env + role)
        ▼
 Terraform / Snowflake / Fabric adapters use the token; nothing is stored
```

- **Policy-bound subject:** only `repo:<org>/<repo>:ref:refs/heads/main` (and protected environments) may
  obtain a prod token; feature-branch/PR contexts get **plan-only** scopes. This is enforced *and tested*
  (a PR-context token requesting `prod:apply` is denied).
- **Token TTL** is minutes, not hours; there is no refresh token on disk. Revocation = remove the
  federated subject.
- **Groups over individuals:** workspace/vault access is granted to **groups** (`grp-lv-dataops`,
  `grp-lv-bi`, `grp-lv-audit`), so onboarding/offboarding is a group membership change, not a grant change.
- At L2 the same flow uses GitHub's real OIDC → Azure federated credential and Snowflake
  `WORKLOAD_IDENTITY`; the local STS simply disappears from the wiring.

### 12.3 Rotation and audit

- **Rotation policy** per secret class: Snowflake key-pair every 90 days (publish `RSA_PUBLIC_KEY_2`,
  cut over, drop old), API client secrets every 90 days, OIDC needs none. Rotation is a scheduled
  pipeline (`pl_rotate_secrets`) that (1) creates a new version, (2) cuts over, (3) verifies authN,
  (4) disables the old version after a grace window, (5) records the event.
- **Audit evidence** per control: who read which secret, which principal assumed which role, which
  pipeline applied which plan with whose approval. All written to the same append-only audit log used by
  the governance bundle (§17) so evidence is assembled from one place.

---

## 13. CI/CD design (GitLab + GitHub mirror)

The **GitLab pipeline is the primary artefact** (job-faithful, matching the target environment). A
**GitHub Actions mirror** is committed so the same stages run for free in this repo today. Both share one
logic: `lvops ci simulate <stage>` implements stage semantics offline, and the YAML wrappers call it.
This guarantees "what CI does" is testable on a laptop.

### 13.1 Stages and jobs

| Stage | Jobs | Runs on | Gate |
|---|---|---|---|
| `lint` | `python -m compileall`, `ruff`(opt), `yamllint`(opt), `terraform fmt -check` | MR, main | fail |
| `test` | `pytest`/`unittest` unit + contract + parity; `lvops ci simulate test` | MR, main | fail |
| `validate` | `terraform init -backend=false`, `terraform validate`, `tflint`, `checkov`, `conftest` | MR, main | fail on HIGH |
| `plan` | `terraform plan -out plan.out` per env (dev on MR; stg/prod on main/tag) | MR, main | fail on error; publish `plan.json` |
| `deploy:dev` | `terraform apply plan.out` + `lvops deploy` | main | auto |
| `deploy:stg` | apply + promote item bundle | main/tag | **manual + 1 reviewer** |
| `deploy:prod` | apply + promote item bundle | tag | **manual + 2 reviewers + change window** |
| `verify` | smoke checks (`lvops health`, DQ + masking + cost assertions) | after deploy | fail |
| `drift` | `terraform plan -detailed-exitcode` (scheduled) | schedule | fail on drift |

```yaml
# .gitlab-ci.yml (abridged, the shape CI should have)
stages: [lint, test, validate, plan, deploy, verify]

variables:
  TF_ROOT: "poc/terraform/envs/$ENV"
  TF_IN_AUTOMATION: "true"

.tf_base: &tf_base
  image: hashicorp/terraform:1.9
  before_script:
    - terraform -version

plan:dev:
  stage: plan
  <<: *tf_base
  variables: { ENV: dev }
  id_tokens:
    AZURE_OIDC: { aud: "api://AzureADTokenExchange" }    # secretless; no client secret
  script:
    - cd "$TF_ROOT" && terraform init -input=false
    - terraform plan -input=false -out=plan.out -detailed-exitcode || [ $? -eq 2 ]
    - terraform show -json plan.out > plan.json
  artifacts:
    paths: ["$TF_ROOT/plan.out", "$TF_ROOT/plan.json"]
    expire_in: 1 week
  rules:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"'

deploy:prod:
  stage: deploy
  <<: *tf_base
  variables: { ENV: prod }
  environment:
    name: prod
    action: prepare
  id_tokens:
    AZURE_OIDC: { aud: "api://AzureADTokenExchange" }
  when: manual
  allow_failure: false
  script:
    - cd "$TF_ROOT" && terraform init -input=false && terraform apply -input=false plan.out
    - python -m lvops deploy --env prod --from-plan plan.json
  rules:
    - if: '$CI_COMMIT_TAG =~ /^v.*/'
      when: manual
```

- **Secret handling:** OIDC (`id_tokens`) is the target; **masked + protected variables** are the
  documented fallback only where a workload cannot federate, and they are protected so they only bind to
  protected branches/tags. No secret is echoable (`set +x`, masked) and none is written to artifacts.
- **Protected environments** are configured on `stg`/`prod`; a job running there can only be started by
  the allowed approver groups, and the environment's deployment history is the audit trail.
- **Artifacts carry the evidence:** `plan.json`, `checkov.json`, `conftest` results, test reports and the
  acceptance report are uploaded so a reviewer sees *why* it was allowed.

### 13.2 GitHub Actions mirror (free execution)

| GitLab concept | GitHub equivalent | Notes |
|---|---|---|
| `stages` | job `needs:` DAG | GitHub has no stages; use `needs` for ordering |
| `rules:`/`only` | `on:` + `if:` + `paths:` filters | PR vs push vs tag vs schedule |
| `id_tokens:` (OIDC) | `permissions: { id-token: write }` + `actions/github-script` to fetch token | secretless to the local STS / Azure |
| Protected environment + approvers | `environment:` with **required reviewers** | set in repo settings; blocks prod automatically |
| Masked/protected variables | `secrets.VAR` + environment secrets | never printed; `add-mask` |
| `when: manual` | Environment protection rule (wait for approval) or `workflow_dispatch` | prod deploy = dispatch + reviewer |
| `plan` artifact | `actions/upload-artifact` / `download-artifact` | same `plan.json` travels to deploy |
| Scheduled drift | `on: schedule` + `plan -detailed-exitcode` | opens an issue on drift |

```yaml
# .github/workflows/ci.yml (abridged)
name: ci
on:
  pull_request:
  push: { branches: [main] }
permissions:
  contents: read
  id-token: write          # OIDC for secretless auth
concurrency: ci-${{ github.ref }}
jobs:
  python-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - run: python -m compileall poc/lvops
      - run: python -m unittest discover -s poc/tests -v
      - run: python -m lvops ci simulate validate
  terraform-offline:
    runs-on: ubuntu-latest
    defaults: { run: { working-directory: poc/terraform/envs/dev } }
    steps:
      - uses: actions/checkout@v4
      - uses: hashicorp/setup-terraform@v3
        with: { terraform_version: '1.9.8' }
      - run: terraform fmt -check -recursive ../../
      - run: terraform init -backend=false -input=false
      - run: terraform validate
      - run: terraform test -no-color          # mock_provider → no credentials
      - run: python -m lvops ci simulate policy
```

> The mirror is intentionally **credential-free**: `terraform test` with mock providers, our own `lvops ci
> simulate` stages, and unit tests run on a stock runner. Anything needing a real cloud is a **separate,
> environment-protected, opt-in** job that skips when secrets are absent.

### 13.3 Branching, versioning and review

- **Trunk-based:** short-lived `feature/*`, `fix/*`, `spec/*` branches → PR into `main`. `main` is
  protected (required checks: tests, validate, policy, one review). This spec lives on
  `spec/dataops-platform-poc`.
- **Conventional commits** (`feat:`, `fix:`, `chore:`, `docs:`) drive the changelog; squash-merge keeps a
  linear history that is easy to bisect and to audit.
- **Release = tag** (`v0.1.0`). The tag triggers the `stg`→`prod` promotion flow; the deployment record
  (who approved, which commit, which plan checksum) is the release's audit entry.
- **No direct pushes** to `main`; infra changes only via PR that includes `plan.json` attached by CI.

---

## 14. Orchestration and the data pipeline

### 14.1 Pipeline graph

```
 pl_ingest_bc_api                 pl_refresh_gold                    pl_report_snapshot
 ┌───────────────┐   bronze   ┌──────────────────┐   gold        ┌───────────────────┐
 │ Copy borrowers│──────────►│ nb_silver_conform │─────────────►│ report SQL + emit │
 │ Copy loans    │           │ nb_gold_build     │              │ semantic snapshot │
 │ Copy gl_entries│          │ dt refresh (Snow) │              │ + cost/monitor    │
 │ Copy servicing │          └──────────────────┘              └───────────────────┘
 └───────────────┘                    │ DQ gate                       │
        ▲                             ▼                               ▼
   mock BC API                 quarantine + alert              serving/*.json + dashboard
                                                                  (BI reads gold directly)
```

Five logical steps, each independently runnable and idempotent, orchestrated by Data Factory pipelines:

1. **Ingest** (`pl_ingest_bc_api`) — pull each entity from the mock BC API with a watermark, land to
   `bronze` with lineage (`_batch_id`, `_watermark`, `_source`). Schema-validated against
   `bc-extract/v1`; unknown/new columns are added as nullable **only if** the contract allows.
2. **Curate / conform** (`nb_silver_conform`) — type, dedupe by business key, enforce referential +
   domain rules, **tokenise PII**, land `silver`. Failures go to **quarantine** (never silently dropped)
   and produce a DQ finding.
3. **Build gold** (`nb_gold_build`) — star schema + report marts in `gold`, idempotent upsert by key.
4. **Snowflake dynamic-table refresh** — `DT_LOAN_BALANCE`, `DT_GL_SUMMARY` refresh from the lake on
   `TARGET_LAG`; refresh credits attributed to `WH_TRANSFORM_S`.
5. **Serve** (`pl_report_snapshot`) — execute report SQL against gold (BI path, Fabric cost) and write a
   versioned `serving/report_snapshot/*.parquet|json`; Snowflake self-serve marts built in parallel for
   reconciliation.

### 14.2 Quality gates, quarantine and contracts

- **Contract-first:** `contracts/bc-extract/v1.schema.json` defines types, nullability, enums and PII. The
  ingester refuses a batch that violates the contract (hard fail, not "best effort"), except additive
  nullable columns behind a version bump.
- **Quarantine:** rows failing DQ (null key, orphan FK, bad enum, negative money) are written to
  `quarantine/<table>/<runId>/` with the failing rule and evidence, and counted. The pipeline *succeeds*
  only if quarantine count ≤ threshold (0 for keys/FKs; bounded for soft rules), otherwise it fails the
  run and alerts.
- **Reconciliation:** `Σ debit − Σ credit = 0` per posting batch must hold; `fact_servicing_event` totals
  must tie to loan payoffs. A break blocks the refresh of dependent marts (fail-closed).
- **Freshness SLO:** each source has a watermark SLA; `pl_monitor_freshness` fails if the latest
  watermark is older than the SLA, which is the "stale source" fault the demo injects.

### 14.3 Report conversion, semantic model and self-serve (NL) guardrail

- **Report conversions (3 samples):** `mart_loan_trial_balance` (GL debit/credit by account/branch),
  `mart_delinquency_aging` (buckets by days-past-due), `mart_portfolio_summary` (balance/rate by product).
  Each is parameterised SQL + a semantic-model definition; the other catalogue rows stay `catalogued` with
  owner/priority so the "150 report" inventory and lifecycle are demonstrated without over-claiming.
- **Semantic model as code:** `reporting/semantic/<report>.yaml` declares measures, dimensions, formats and
  **which tables/roles** the model may use. At L0 it drives the snapshot generator; at L2 it maps to a
  Power BI semantic model.
- **Self-serve NL guardrail:** natural-language questions are translated by a **constrained** path:
  (1) restrict to the whitelisted semantic models/tables; (2) generate **read-only** SQL; (3) run it as the
  **caller's role** so masking/row-access still apply; (4) **refuse** out-of-scope/ambiguous questions with
  the reason and the closest valid scope. It never fabricates a number and never bypasses a policy. At L0
  this is a deterministic intent→query mapper (no external LLM); citations are table/row lineage.
- **ODS outside Snowflake:** operational reconciliation/landing for non-warehouse consumers lives in a
  separate `ods/` component (logical schema in the lake), explicitly **not** in Snowflake, matching the
  agreed architecture. Cross-plane reads go through the lake, not through cross-cloud replication.

---

## 15. Monitoring, observability and alerting

### 15.1 Signals and SLIs/SLOs

Every run/activity emits a structured event (`jsonl`). The observability layer derives SLIs and evaluates
SLOs; the same signals would map to **Azure Monitor/Log Analytics** (infra), **Fabric capacity metrics**
(compute) and Snowflake **ACCOUNT_USAGE** (credits) at L2.

| SLI | Definition | SLO (example) | Alert |
|---|---|---|---|
| Pipeline success rate | successful runs / runs (24h) | ≥ 99% | page if < 95% |
| Freshness lag | now − latest source watermark | ≤ SLA | warn at 80%, page at 100% |
| DQ pass rate | passing rows / total rows | ≥ 99.5% | page if < 99% or any key/FK break |
| Quarantine volume | rows quarantined / run | ≤ threshold | warn on trend, page on breach |
| Masking compliance | redaction tests passing | **100%** | page immediately |
| Drift detected | Terraform/Fabric drift | 0 | ticket; page if prod |
| Cost per run | credits + CU per run | ≤ budget | notify 80%, **block** 100% |
| Reconciliation | debit−credit = 0 | 0 breaks | page, fail-closed |

### 15.2 Logs, correlations and the ops dashboard

- **Structured logs** with `run_id`, `pipeline`, `activity`, `env`, `correlation_id`, `rule`, `outcome`;
  **no PII** (enforced by a redaction filter + a test that scans logs for SSN/name patterns).
- **Run metadata** per execution (`runs/<id>.json`): status, duration, rows, cost, git SHA, plan checksum.
  This is the join key between CI, deploy, pipeline and audit.
- **Ops dashboard** — a self-contained `outputs/ops_dashboard.html` (same convention as the existing
  challenge dashboard): SLO cards, run timeline, cost trend, drift list, recent alerts, links to evidence.
- **Alert rules** are code (`observability/alerts.yaml`), evaluated after each run and on a schedule;
  delivery is a pluggable `AlertSink` (console/jsonl now; Slack/email/Teams at L2). A rule is not "active"
  unless it has a test that fires it with a synthetic breach.

---

## 16. Cost governance

Cost is a **first-class, enforced control**, not an after-the-fact chart. Two meters plus storage, each
attributed to a workload and an environment, with guards that can block.

### 16.1 Cost model

| Meter | Formula (simulated) | Attribution key | Guard |
|---|---|---|---|
| **Snowflake credits** | `active_seconds/3600 × credits_per_hour(size)` summed per warehouse; credit price configurable | `warehouse`, `pipeline`, `env` | resource monitor: notify 80/90%, **suspend** at 100% |
| **Fabric CU** | `Σ activity_CU × duration_seconds` per capacity | `capacity`, `workspace`, `activity`, `env` | capacity budget: **refuse deploy/run** at 100%, auto-pause |
| **Storage** | `bytes × price` per lake/zone | `lakehouse`, `zone`, `env` | soft budget; compaction advisory |

```python
CREDITS_PER_HOUR = {"XSMALL": 1, "SMALL": 2, "MEDIUM": 4, "LARGE": 8}
def snowflake_credits(size, active_seconds):
    return CREDITS_PER_HOUR[size] * active_seconds / 3600
```

### 16.2 Enforcement and reporting

- **Attribution:** every activity opens a metered span (`run_id`, `env`, `workload`) and closes it on
  completion; a `cost/` aggregator totals by workload/month and emits `outputs/cost_report.json` +
  a tab on the ops dashboard.
- **Guards are deterministic:** before a warehouse query or a Fabric activity runs, the meter checks the
  remaining budget; at 100% the resource monitor **suspend** (Snowflake) or the capacity **auto-pause**
  (Fabric) is simulated by refusing the operation with a clear `BUDGET_EXCEEDED` error — and a test proves
  it. This is exactly the behaviour Finance wants: cost cannot silently blow past a limit.
- **Showback:** tags `cost_center`, `owner`, `env`, `workload` flow from Terraform/Fabric item metadata into
  the report, so the cost of "the GL dynamic-table refresh" or "the delinquency report" is answerable.
- **Budget drift:** a scenario (`lvops cost simulate --scale 10x`) projects cost at higher volume so sizing
  decisions (XSMALL→SMALL, F2→F4) are data-driven, not guesses.

---

## 17. Security, least privilege and audit evidence

### 17.1 Controls (mapped to regulated-financial-services expectations)

| Control area | Implementation in the POC | Evidence artefact |
|---|---|---|
| **Least privilege** | functional vs access roles; groups not individuals; scoped grants; `*` forbidden by OPA | `grants_snapshot.json` + policy result |
| **Separation of duties** | deploy role ≠ approver; audit role read-only; policy admin ≠ data admin | role matrix + deployment record |
| **No long-lived secrets** | OIDC workload identity; key-pair rotation; no secrets in code/CI | STS token log (TTL), rotation events |
| **Encryption** | TLS + at-rest defaults; Tri-Secret intent (L2) | config + `not_exercised_local` marker |
| **Private connectivity** | deny public network; private endpoints; network policy allow-list | policy + `terraform test` assertion |
| **PII protection** | classification → masking/row-access → redaction tests; no PII in logs | masking test output + log scan |
| **Change control** | PR + required checks + approved-plan apply; prod change window | `plan.json`, approvals, deployment record |
| **Auditability** | append-only audit log across secrets/deploys/runs | `audit_bundle.zip` |
| **Backup / DR** | versioned state, lake time travel, config for replication (L2) | restore test report |

### 17.2 The audit bundle

One command — `lvops evidence bundle --env prod --since 30d` — assembles a time-ordered, machine-readable
bundle: role/grant snapshots, masking-policy definitions + redaction test results, Terraform plan/apply
records with approvers, secret-access log, drift reports, DQ/pipeline summaries, and cost report. It is the
artefact you hand an auditor: **who** changed **what**, **when**, **with whose approval**, and **proof the
controls held**. Secrets are redacted from the bundle by construction.

### 17.3 Threat-model highlights

- **Over-broad grant regression** → blocked by OPA `no account-wide OWNERSHIP` rule (§9.4).
- **Public exposure regression** → blocked by `public_network_access_enabled == false` rule + checkov.
- **Secret leakage** → pre-commit/CI secret scan; logs redaction test; no secrets in artifacts.
- **PII exfiltration via analytics** → NL guardrail runs as caller role; row-access policy scopes rows.
- **Rogue manual cloud change** → scheduled drift detection flags it against Git.

---

## 18. Testing strategy

The POC is **test-first about operational guarantees**: each control has a test that either proves it holds
or proves it fails closed. Tests run offline; the suite is the CI backbone.

| Layer | Tests | Proves |
|---|---|---|
| **Unit** | `Decimal` money math; expression parser; JWT/STS validation; masking regex; cost formulas; cron/trigger parsing | core logic correctness |
| **Contract** | ingest validates `bc-extract/v1`; report catalog schema; pipeline JSON schema | sources cannot silently drift |
| **Adapter parity** | run the same pipeline at L0 and L1; assert identical marts (row-set hash) | the fidelity ladder is honest |
| **Integration** | `up → demo → down` end-to-end: ingest→curate→gold→dynamic refresh→serve | the whole slice works together |
| **Policy** | OPA/conftest/checkov on Terraform; `terraform test` mock providers | guards can't regress |
| **Security** | redaction per role; network-policy deny; key-pair tamper rejection; OIDC scope denial | least privilege + no-secret behaviour |
| **Resilience** | fault fixtures: bad schema, duplicate key, orphan FK, stale source, **budget breach** | fail-closed + alert fires + non-zero exit |
| **Drift** | mutate state/item store, assert drift is detected and reported | reconciliation works |
| **Snapshot/golden** | committed expected outputs for the seeded dataset; diff on change | reviewable, reproducible |
| **Idempotency** | re-run ingest/curate twice; assert no duplicate rows / same state hash | safe re-runs |

**Fault-injection fixtures** (`poc/data/fixtures/`) are first-class: each is a named scenario the demo and
tests select (`LVOPS_SCENARIO=dup_key`) so a failure mode can be shown on demand rather than imagined.

**Green definition:** all of the above pass at Tier L0 with zero external tools. Tier L1 adds the real
engines to the same suite (parity + `terraform test`); Tier L2 is an optional nightly against real trials.

---

## 19. Acceptance criteria and definition of done

### 19.1 Per-workstream acceptance

| Workstream | Done when (demonstrable) |
|---|---|
| Environments | `up` creates dev/stg/prod with isolated state/secrets/warehouse/workspace; `health` shows all green |
| Terraform | `fmt -check`, `validate`, `test` (mock) pass for all envs; `import` + drift demo works; OPA/checkov green |
| Snowflake | role hierarchy + grants materialise; resource monitor **blocks** a breach; masking proven per role; dynamic table refreshes and is cost-attributed |
| Fabric | capacity meter accrues CUs and **blocks** at budget; workspaces/domains/lakehouses materialise; item diff/promotion works; Data Factory pipeline runs, retries, and is monitorable |
| CI/CD | GitHub `ci.yml` green on clean clone with no creds; prod deploy requires a reviewer; drift job detects a mutation; no secret in logs/artifacts |
| Data pipeline | `demo` ingests→curates→serves with contract + DQ gates; a bad batch is quarantined and fails the run; reconciliation holds |
| Observability | SLOs computed; a synthetic breach fires the right alert; dashboard renders evidence links |
| Cost | `cost_report.json` attributes to workload/env; a budget breach is blocked and recorded |
| Security/audit | per-role redaction passes; OIDC scope denial passes; `evidence bundle` produces a redacted, ordered bundle |

### 19.2 Global definition of done

1. A clean clone: `python -m lvops up && python -m lvops demo && python -m lvops down` succeeds **offline**.
2. The committed CI is green on GitHub with **no credentials**.
3. Every guard has a test that fires it; every SLO has a breach test.
4. No secret and no real PII anywhere in Git, logs, artifacts or the audit bundle.
5. README documents L0/L1/L2 commands; `docs/dataops-poc/SPEC.md` matches behaviour (no orphan features).
6. Determinism: two runs on the same seed produce byte-identical `outputs/` (modulo timestamps in run
   metadata, which are excluded from the golden hash).

---

## 20. Delivery plan and demo script

Sequenced to mirror the project's **discovery → build/cutover → hypercare** shape, delivered as small,
independently demonstrable increments. Each milestone ends in something you can *see working*, not a WIP.

| Milestone | Maps to phase | Deliverable | Proof |
|---|---|---|---|
| **M0 — Skeleton** | (pre-discovery) | `poc/` package, CLI (`up/down/health`), config, ports, `.gitignore` for `.lvops/` | `python -m lvops up` prints an empty-but-green env |
| **M1 — Simulators** | discovery | local SecretStore, STS, resource graph, cost meter, Delta-like lake | unit tests green; `health` lists adapters/tier |
| **M2 — Terraform** | discovery | modules + 3 envs; backend layout; `terraform test` mocks; OPA/checkov | plan/validate/test + policy green (CI) |
| **M3 — Snowflake admin** | discovery | roles/grants/warehouses/monitors/policies/dynamic tables as code; emulator enforcing them | resource-monitor + masking + key-pair tests |
| **M4 — Fabric admin** | build | capacity/domains/workspaces/lakehouses; item-as-code; deployment pipeline; Data Factory runner | promotion diff + pipeline run history |
| **M5 — Data flow** | build | ingest→curate→gold→dynamic→serve; contracts; DQ/quarantine; report marts | `lvops demo` green; bad batch fails closed |
| **M6 — CI/CD** | build | `.gitlab-ci.yml` (primary) + `.github/workflows/*` (runs); OIDC/approvals/drift | CI green on clean clone; prod needs reviewer |
| **M7 — Observability & cost** | build | SLIs/SLOs, alerts, ops dashboard, cost report + guards | breach alert + budget block demonstrated |
| **M8 — Audit & hardening** | hypercare | audit bundle, threat-model tests, determinism/snapshot, docs | `evidence bundle` + full suite green |

**Indicative sizing** (single engineer, part-time): M0–M1 ≈ 1–2 days, M2 ≈ 2 days, M3 ≈ 2 days, M4 ≈ 2–3
days, M5 ≈ 3 days, M6 ≈ 1–2 days, M7 ≈ 1 day, M8 ≈ 1 day. The point is *sequencing and independence*, not a
deadline; each milestone is reviewable on its own.

### 20.1 Gate-1-style demo script (the 10-minute walkthrough)

1. **Bring it up:** `python -m lvops up` → three envs green; `health` shows tier + degraded adapters.
2. **Show least privilege:** `lvops snowflake grants --role LV_REPORTER` → gold-read only; as reporter,
   query PII → **masked**; as admin → unmasked (proof table).
3. **Show a guard firing:** `LVOPS_SCENARIO=budget_breach python -m lvops demo` → run halts at 100%,
   resource monitor alert, non-zero exit.
4. **Show the pipeline:** `python -m lvops demo` → ingest/curate/serve; open the ops dashboard; inspect a
   Data Factory run's per-activity status and cost.
5. **Show IaC discipline:** a bad PR (public network / `*` grant) → CI fails with the OPA message; good PR →
   `plan.json` artefact attached.
6. **Show drift:** mutate the item store; `lvops drift --env prod` → drift reported against Git.
7. **Show audit:** `lvops evidence bundle --env prod --since 30d` → ordered, redacted bundle.

---

## 21. Risks, assumptions and decision log

### 21.1 Assumptions

1. The current machine's toolchain (Git, Python 3.12, Node) is the baseline; Terraform/Docker/`az` are
   **optional** and never required for the default path.
2. GitHub is available as the free CI runner; the GitLab pipeline is a **portable artifact** that runs
   where a runner exists.
3. The synthetic domain is representative of LoanVision finance reporting; no real Guild data is used.
4. Trial backends (L2) are strictly optional and time-boxed; the POC must never depend on them.
5. "Latest version" pins are indicative; exact versions are fixed in `.terraform.lock.hcl` /
   `pyproject.toml` at implementation time.

### 21.2 Risks & mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Simulation drifts from real behaviour | false confidence | adapter parity tests, explicit `not_exercised_local` markers, thin vendor-specific SQL layer |
| Domain model too narrow to be meaningful | weak demonstration | cover ingest→serve + security + cost + CI; faults are first-class fixtures |
| Optional tools absent break the build | friction | L0 path is mandatory and complete; presence detected, never assumed |
| Scope creep into "build the real platform" | never finishes | strict non-goals (§2.2), milestone independence, small synthetic data |
| Secrets/PII leak into logs/artifacts | compliance failure | redaction filter + tests + secret scan; bundle built by redaction by construction |
| Terraform provider immaturity (Fabric) | blocked IaC | `restapi` fallback + stable module contract |
| Determinism broken by timestamps/ordering | flaky CI | seeded ids, sorted iteration, timestamp exclusion from golden hash |

### 21.3 Decision log (ADRs in brief)

| # | Decision | Rationale | Alternative rejected |
|---|---|---|---|
| D1 | **Stdlib-first Tier L0** | runs on the actual machine, zero install, matches repo convention | require pandas/duckdb/deltalake up-front |
| D2 | **SQLite as default SQL engine** | already used by the repo; zero deps; enough for the marts | DuckDB-only (kept as L1 upgrade) |
| D3 | **Delta-*like* format at L0** | preserves Delta semantics (log, time travel, idempotent append) without `pyarrow` | CSV-only (loses semantics); real Delta mandatory (heavy dep) |
| D4 | **`terraform test` with mock providers in CI** | proves module behaviour with no cloud/creds | require real Azure for any validation |
| D5 | **GitHub Actions mirror** | the repo can actually run CI free today | GitLab-only (no runner available now) |
| D6 | **File-based secret store at L0** | Docker/Java absent; Key Vault emulator needs them | require Docker/Java for the default path |
| D7 | **Ports & adapters** | tiers are config, business logic stays clean | `if tier==…` scattered through code |
| D8 | **Fail-closed guards (budget, DQ, reconciliation)** | finance platforms must not silently proceed | warn-only guards |
| D9 | **Deterministic synthetic seed + snapshots** | reproducible, diffable, trustworthy CI | random data each run |

### 21.4 Known limitations (honest scope)

- No real Azure/Fabric/Snowflake control-plane calls at L0/L1; provider `network` semantics are mocked.
- Query-engine parity is approximate (SQLite/DuckDB vs Snowflake), contained to a documented SQL layer.
- Capacity throttling under real load is modelled, not reproduced.
- Only 3 sample reports are converted; the remaining catalogue rows demonstrate the lifecycle, not a
  migration of 150 real reports.
- Business-Critical Snowflake features are declared-and-marker-gated, not exercised locally.

---

## 22. Requirements traceability

Every must-have in the mandate is mapped to a concrete component and a way to verify it. Nothing is
"covered by philosophy"; if a row has no verification, it is out of scope and stated as such.

| # | Requirement (must-have) | POC component | How it is verified |
|---|---|---|---|
| R1 | Cloud infra / DevOps / data-platform engineering on Azure | `terraform/modules/*`, `envs/*`, `lvops/azure` resource graph | `terraform validate/test`, policy tests, `lvops health` |
| R2 | Terraform in production: module design | `terraform/modules/{network,identity,keyvault,snowflake,fabric,observability}` | module tests (mock), reusable across 3 envs |
| R3 | Remote state in Azure Storage | `envs/*/backend.hcl` (azurerm) + local-backend emulation | backend config documented; `terraform init -backend-config` at L2 |
| R4 | Environment separation | `envs/{dev,stg,prod}` + per-env state/secrets/warehouse/workspace | isolation test; promotion path |
| R5 | Import of existing resources | `import {}` blocks + runbook | import demo: plan = no-op on match |
| R6 | Drift handling | `drift.yml` + `lvops drift` (`plan -detailed-exitcode`) | mutate state → drift detected |
| R7 | azurerm + Snowflake providers | provider pins + modules | `terraform validate`/`test` for both providers |
| R8 | Azure foundations: sub/RG, Entra ID, RBAC | `modules/identity`, naming/tagging, role sets | OPA role rules; grant/role snapshots |
| R9 | Managed identities & service principals | `identity/*.yaml` + `modules/identity` federated creds | OIDC/no-secret tests |
| R10 | Key Vault | `modules/keyvault` + `LocalSecretStore` | versioning, soft-delete, RBAC, audit-log tests |
| R11 | Private endpoints / private posture | `modules/network` + `public_network_access_enabled == false` rules | OPA + `terraform test` assertion |
| R12 | Snowflake role hierarchy design | `snowflake/roles` functional vs access | grants snapshot; `LV_REPORTER` scoped to gold |
| R13 | Warehouses + resource monitors | DDL + emulator + `modules/snowflake` | budget-breach test suspends warehouse |
| R14 | Network policies | `NP_LV_*` + emulator allow-list | non-allow-listed origin refused |
| R15 | Key-pair auth for service users | `SVC_*` users + `RSA_PUBLIC_KEY_2` + HMAC/RSA adapter | tamper rejection + rotation test |
| R16 | PrivateLink setup | declared intent + allow-list; `not_exercised_local` marker | policy + documented L2 config |
| R17 | Fabric: capacities | `fabric/capacity.yaml` + CU meter | CU accrual + budget block |
| R18 | Fabric: tenant settings | `fabric/tenant-settings.yaml` + deploy-time policy | deny-by-default evaluation test |
| R19 | Fabric: domains | `fabric/domains.yaml` binding | one-domain-per-workspace invariant test |
| R20 | Fabric: workspaces | `fabric/workspaces.yaml` | materialisation + access-group test |
| R21 | Fabric: lakehouses | `items/lakehouse/*` + Delta-like/Delta | medallion layout + schema enforcement tests |
| R22 | Fabric: Git integration | item definitions under `fabric/items/**` | item diff vs materialised store |
| R23 | Fabric: deployment pipelines | `fabric/deployment-pipeline.yaml` + `lvops promote` | dev→stg→prod promotion diff |
| R24 | GitLab CI/CD: plan/apply | `.gitlab-ci.yml` stages | pipeline lint + (runner) execution |
| R25 | Manual approvals / protected environments | `when: manual` + `environment:` | prod job requires approver |
| R26 | Secure secret handling (OIDC/masked) | `id_tokens` + masked/protected vars | no-secret-in-log/artifact scan; OIDC scope denial test |
| R27 | ADF/Fabric Data Factory: build | JSON pipeline model + runner (`datafactory/`) | pipeline JSON schema test |
| R28 | Parameterisation | `parameters` + expression language | expression resolution tests |
| R29 | Scheduling | triggers (`items/trigger/*.json`) | cron parse + backfill test |
| R30 | Monitoring & troubleshooting | run history + dashboard + replay | failed-run replay test |
| R31 | Least privilege | functional vs access roles; groups; OPA | grant snapshot review; `*` grant blocked |
| R32 | Audit evidence | audit log + `lvops evidence bundle` | ordered, redacted bundle produced |
| R33 | (Nice) BC features: Tri-Secret, replication/failover | declared intent + marker-gated config | `not_exercised_local`; L2 runbook |
| R34 | (Nice) Policy/security scanning (Azure Policy, Checkov, tflint) | `policies/`, `checkov`, `tflint`, `conftest` | bad PR blocked in CI |
| R35 | (Nice) Azure Monitor / Log Analytics + Fabric capacity metrics + cost governance | `observability/` + `cost/` | SLO/alert tests + cost report + budget block |
| R36 | (Nice) Python/PowerShell automation against Fabric/Snowflake APIs | `lvops` Python CLI (stdlib); optional PS wrappers | CLI tests; API-adapter contract tests |
| R37 | (Nice) Mortgage/financial-services context | loan/GL/servicing domain; trial-balance + delinquency | reconciliation + report marts |

**Explicitly out of scope / not exercised locally:** real Azure PrivateLink/DNS, real Entra token
issuance, real Snowflake query-engine parity, real capacity throttling, and open-ended AI governance of an
LLM-driven NL layer (the guardrail here is deterministic). These are marked throughout and become
exercisable only at Tier L2 or in the real platform.

---

## Appendix A — naming, tagging and grants

### A.1 Naming conventions (deterministic → policy-enforceable)

| Kind | Pattern | Examples |
|---|---|---|
| Azure resource group | `rg-lv-<env>-<purpose>` | `rg-lv-prod-data`, `rg-lv-prod-tfstate` |
| Key Vault | `kv-lv-<env>` | `kv-lv-prod` |
| State storage | `stlv<env>state` / container `tfstate` | `stlvprodstate/tfstate/prod.tfstate` |
| Managed identity | `id-lv-<env>-<workload>` | `id-lv-prod-loader` |
| Private endpoint | `pe-lv-<env>-<service>` | `pe-lv-prod-kv` |
| Snowflake database/schema | `LV_<ENV>` / uppercase purpose | `LV_PROD.RAW`, `LV_PROD.GOLD` |
| Snowflake warehouse | `WH_<WORKLOAD>_<SIZE>` | `WH_TRANSFORM_S`, `WH_BI_M` |
| Snowflake role | `LV_<FUNCTION>` / `LV_<ACCESS>` | `LV_TRANSFORMER`, `LV_READ_GOLD` |
| Snowflake user | `SVC_LV_<function>` | `SVC_LV_LOADER` |
| Snowflake monitor / policy | `RM_<WORKLOAD>_<PERIOD>` / `MASK_<COL>` / `RAP_<SCOPE>` / `NP_LV_<ENV>` | `RM_BI_MONTHLY`, `MASK_SSN`, `RAP_REGION`, `NP_LV_PROD` |
| Fabric capacity / workspace | `cap-lv-<env>` / `ws-lv-<env>-<domain>` | `cap-lv-prod`, `ws-lv-prod-finance` |
| Fabric item | `lh_<layer>` / `pl_<action>` / `nb_<action>` / `dp-lv` | `lh_gold`, `pl_ingest_bc_api`, `nb_gold_build` |

### A.2 Tag schema (enforced by naming/tagging module + OPA)

Required on every taggable resource: `env`, `owner`, `cost_center`, `workload`, `data_classification`,
`managed_by` (`terraform`), `git_sha`, `change_ticket`. Missing/augmented tags fail policy. Tags flow into
cost showback and the audit bundle.

| Tag | Allowed values / source | Purpose |
|---|---|---|
| `env` | dev, stg, prod | isolation + cost |
| `owner` | team slug | accountability |
| `cost_center` | e.g. `Guild.LV` | finance showback |
| `workload` | load, transform, bi, lake, platform | cost attribution |
| `data_classification` | public, internal, confidential, restricted(PII) | security policy |
| `managed_by` | `terraform` | drift/IAc source of truth |
| `git_sha`, `change_ticket` | CI-injected | change traceability |

### A.3 Grants matrix (functional → access → object)

| Access role | On object | Privileges | Granted to (functional) |
|---|---|---|---|
| `LV_READ_RAW` | `RAW` schema / lake external tables | `SELECT`, `USAGE` | `LV_LOADER` |
| `LV_WRITE_BRONZE` | `RAW` / `LANDING` | `INSERT` (append-only) | `LV_LOADER` |
| `LV_READ_BRONZE` | `RAW` | `SELECT` | `LV_TRANSFORMER` |
| `LV_WRITE_SILVER` | `SILVER` | `INSERT`, `UPDATE`, `DELETE` | `LV_TRANSFORMER` |
| `LV_WRITE_GOLD` | `GOLD` | `INSERT`, `UPDATE`, `DELETE` (dynamic tables owned) | `LV_TRANSFORMER` |
| `LV_READ_GOLD` | `GOLD` | `SELECT` (masking/RAP applied) | `LV_REPORTER` |
| `LV_READ_GOLD_MASKED` | `GOLD` | `SELECT` (masking forced) | `LV_AUDITOR` |
| `LV_READ_AUDIT` | `ADMIN.AUDIT` views | `SELECT` | `LV_AUDITOR` |
| `LV_USAGE_WH_LOAD` / `_TRANSFORM` / `_BI` | warehouse | `USAGE` | loader / transformer / reporter |

Rules: **no `OWNERSHIP` on ACCOUNT; no `*` privileges; no grant to `PUBLIC`; future grants required** for
new `GOLD`/`SILVER` tables. Every rule is a test and an OPA check.

### A.4 Secret names and classification levels

- Secrets: `snowflake-svc-<role>-private-key`, `snowflake-svc-<role>-public-key`,
  `bc-api-client-secret`, `gh-oidc-audience`, `fabric-sp-client-secret`. Names are constant refs in
  `config.secret_ref(...)` — never inline strings.
- Classification: `public` < `internal` < `confidential` < `restricted(PII)`. A column's classification
  determines its masking policy; a table's max classification determines row/column exposure and which roles
  may read it. `restricted` data never appears in logs, snapshots, or the audit bundle (masked by
  construction).

---

## Appendix B — command reference and ports

### B.1 CLI surface (`python -m lvops …`)

| Command | Does | Tier |
|---|---|---|
| `up [--env all\|dev\|stg\|prod]` | materialise env(s): state dirs, secrets, lake, warehouse/workspace catalog, item store | L0+ |
| `down [--keep-data]` | tear down runtime state (idempotent) | L0+ |
| `health` | show tier, adapters, degraded deps, env status, SLO snapshot | L0+ |
| `demo [--scenario <name>]` | run ingest→curate→gold→dynamic→serve + monitoring + cost; `--scenario` injects a fixture | L0+ |
| `deploy --env <env> [--from-plan <json>]` | apply the environment from the approved plan/artifacts | L0+ |
| `promote --from <a> --to <b> [--dry-run]` | item-diff + promote Fabric items across envs | L0+ |
| `drift --env <env>` | detect Terraform/Fabric drift (`plan -detailed-exitcode` semantics) | L0+ |
| `snowflake grants \| roles \| warehouses [--role R]` | inspect materialised Snowflake catalog | L0+ |
| `fabric items \| drift` | inspect item store / diff vs Git | L0+ |
| `runs [--pipeline X] [--last N]` | list run history; `runs replay <runId>` re-runs a failed run | L0+ |
| `cost report \| simulate --scale N` | cost report / what-if projection | L0+ |
| `secrets rotate <name>` | perform a rotation (new version → cut over → verify → retire old) | L0+ |
| `evidence bundle --env <env> --since <dur>` | assemble redacted audit bundle | L0+ |
| `ci simulate <stage>` | run a CI stage's logic offline (lint/test/validate/policy/plan) | L0+ |
| `tier <L0\|L1\|L2>` / env var `LVOPS_TIER` | select adapter bindings | L0+ |

### B.2 Ports (interfaces) — the seam that makes tiers possible

| Port | Responsibility | L0 adapter | L1 adapter | L2 adapter |
|---|---|---|---|---|
| `SecretStore` | get/set/version/recover secrets, audit access | file store | (file) | Azure Key Vault |
| `SqlEngine` | execute DDL/DML, transactions | SQLite | DuckDB | Snowflake |
| `LakeTable` | write/read Delta-like tables, time travel, idempotent append | JSONL + `_delta_log` | `deltalake` (Parquet) | OneLake |
| `IdentityProvider` | issue/validate tokens with scopes, actor model | HMAC-JWT STS | RS256 STS | Entra ID / OIDC |
| `PipelineRunner` | execute ADF-shaped pipelines, retries, history | local runner | local runner | Fabric Data Factory |
| `MetricsSink` | emit structured events + SLIs/alerts | JSONL | JSONL (+OTel) | Log Analytics |
| `AlertSink` | deliver alerts | console/JSONL | webhook | Teams/Slack/email |
| `CloudCli` | run Terraform/cloud ops or fail gracefully | simulate/policy | real Terraform CLI | real Terraform + `az` |

The **contract test suite** runs against every adapter for a port, so a new backend is "done" only when it
passes the same suite as the reference adapter.

### B.3 Implementation entry point

Implementation should start at **M0** (§20): create `poc/lvops` with the CLI skeleton, `config`, `ports`
and pass-through adapters, plus the `.gitignore` for `.lvops/`. Milestones are ordered so each one is
independently verifiable; do not begin a later milestone before its predecessor's proof passes. The
acceptance criteria in §19 are the contract for "this milestone is complete".

---

*End of spec — v0.1.*
