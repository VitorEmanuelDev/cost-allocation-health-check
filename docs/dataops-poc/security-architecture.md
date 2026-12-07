# Security Architecture and Threat Model

| | |
|---|---|
| Document type | Security architecture + STRIDE threat model |
| Scope | Identity, secrets, least privilege, network, data protection, auditability for the DataOps control plane and data platform |
| Status | Proposed |

This document describes **how the platform protects data and change** in a regulated financial context,
and the threats it is designed to resist. It complements `data-architecture.md` (what is classified) and
`operations.md` (how controls are operated).

---

## 1. Security objectives

| Objective | Meaning here |
|---|---|
| **Confidentiality** | PII and financial data are visible only to entitled roles; no leakage via logs, artefacts or analytics |
| **Integrity** | Data and configuration change only through reviewed, approved, recorded paths; drift is detected |
| **Availability** | Guardrails fail safe; broken data fails closed rather than serving wrong numbers |
| **Accountability** | Every access and change is attributable (who, what, when, approval) |
| **Least privilege** | Default deny; every permission explicit and justified |
| **Non-repudiation** | Approvals and applies are recorded as evidence |

---

## 2. Trust boundaries

```
 ┌─────────────────┐   ┌────────────────────┐   ┌──────────────────────────┐
 │  User zone       │   │  CI/CD zone         │   │  Control/data plane      │
 │  (analysts,      │   │  (pipelines, runners)│   │  (lake, warehouse,       │
 │   engineers)     │   │                     │   │   secret store, identity) │
 └────────┬─────────┘   └─────────┬──────────┘   └────────────┬─────────────┘
          │  SSO, MFA, groups      │  OIDC, short-lived token  │  private endpoints only
          ▼                       ▼                           ▼
     [identity provider] ─── issues tokens ───► [resource access under least privilege]
          │                                                    │
          └──────────── every access audited ─────────────────┘

 Trust boundaries crossed: user→system, CI→cloud, lake↔warehouse, warehouse↔source-saas, system→legacy
```

Each crossing is a place where authentication, authorization and audit must hold. The design assumes
**zero trust between planes**: the lake does not implicitly trust the warehouse, CI does not implicitly
trust the cloud, and a human does not implicitly trust a report.

---

## 3. Identity and access model

### 3.1 Actors

| Actor type | Authenticates via | Gets | Never gets |
|---|---|---|---|
| **Human** (analyst, engineer, admin) | SSO + MFA → group membership | functional role(s) | object privileges directly, shared accounts |
| **Service** (loader, transformer, BI) | service principal / managed identity + key-pair | one functional role | interactive login, broad admin |
| **CI workload** | OIDC workload identity federation | short-lived token scoped to env + purpose | long-lived cloud credentials |

### 3.2 The secretless CI flow

```
CI job (id-token: write) → requests OIDC JWT (issuer, audience, subject=repo:ref)
   → STS/policy validates issuer, audience, subject against allow-list
   → mints short-TTL access token scoped to (environment, role)
   → adapters use it; nothing persisted to disk
```

**Policy-bound subject:** only `refs/heads/main` / protected environment contexts may obtain a `prod`
token; PR/feature contexts get **plan-only** scopes. This is enforced and tested (a PR-scoped token
requesting `prod:apply` is denied).

**Trade-off:** federation is more setup than a static secret; it eliminates the most common cloud breach
vector (a leaked long-lived key) and gives automatic, granular revocation by removing a subject.

### 3.3 Authorization model

Two orthogonal role sets in the warehouse and equivalent scoping elsewhere:

- **Functional roles** map to job function (`loader`, `transformer`, `reporter`, `auditor`, `admin`).
- **Access roles** own privileges on objects (`read_gold`, `write_silver`, `usage_bi`, …).

Humans and services get **functional** roles only; object privileges are never granted directly to them.
Access is granted to **groups**, not individuals, so joiners/leavers are a membership change, not a
grant change. This makes "who can read gold?" answerable from one matrix, and prevents role explosion.

---

## 4. Secrets and key management

| Requirement | Implementation |
|---|---|
| No secrets in code, IaC, CI variables or artifacts | Secret references resolved at runtime from the vault; secret scan in CI |
| Versioning and rotation | Every secret has versions; rotation is scheduled (key-pair: publish second key → cut over → retire) |
| Least-privilege access to the vault | Data-plane RBAC (reader vs officer); only the brokers that need a secret can read it |
| Recoverability | Soft-delete + purge protection; accidental deletion is recoverable within a window |
| Auditability | Every `get`/`set`/`delete` logged with caller identity |
| Service authentication | Key-pair auth for service users (no passwords for automation) |

**Key-pair rotation pattern:** publish the new public key as `key_2`, switch the service's private key,
verify authentication, then remove `key_1` after a grace window. The overlap means rotation never causes
an outage, and a compromised key can be retired without downtime.

---

## 5. Data protection

**Defence in depth**, applied in order:

1. **Classify** — every column has a classification (public/internal/confidential/restricted) declared
   once and stored with the schema.
2. **Minimise** — silver tokenises borrower PII; gold exposes masked + surrogate columns; reports use
   surrogates. Raw PII is never *needed* by a report.
3. **Mask on read** — masking policies rewrite sensitive columns for non-privileged roles; row-access
   policies scope rows (e.g., by region) to the caller's entitlements.
4. **Encrypt** — in transit (TLS) and at rest (platform defaults; customer-managed keys where required).
   Business-Critical controls (e.g., tri-secret) are declared as intent where the tier supports them.
5. **Keep it out of telemetry** — a redaction filter strips PII from logs/spans; a test scans logs for
   SSN/name patterns and fails the build if found.
6. **Erase on request** — restricted data has a documented deletion path (soft-delete + purge) tied to
   the audit trail.

**Why masking at read rather than copy-time-only:** a single masked view can serve many roles with
different entitlements; copying per-role increases duplication and the chance of an unmasked copy.

---

## 6. Network security

- **Default deny.** Data services disable public network access; access is via **private endpoints**
  inside the network boundary.
- **Warehouse network policy.** Connections allowed only from approved egress ranges (and, where
  available, a private connectivity endpoint). Non-allow-listed origins are rejected, and a test proves
  it — this is how the "validate Snowflake ↔ lake private connectivity" concern is made concrete.
- **Egress control.** Workloads reach only the endpoints they need (source API, lake, warehouse, vault);
  broad internet egress is not assumed.
- **CI → cloud** crosses the network boundary only via short-lived federated tokens, not open credentials.

**Trade-off:** private endpoints and allow-lists add setup and can complicate developer access; they are
the baseline expectation for financial data and remove the largest external attack surface.

---

## 7. STRIDE threat model

| Threat | Scenario | Control | Evidence |
|---|---|---|---|
| **Spoofing** | A rogue CI job or service impersonates the loader | OIDC subject/audience validation; key-pair auth per service user | STS validation log; failed-auth test |
| **Spoofing** | A stolen long-lived key is reused | No long-lived keys; short-TTL tokens; rotation | token TTL record; rotation events |
| **Tampering** | Someone edits a workspace/warehouse in a UI | Drift detection vs Git; change only via code | drift report; plan diffs |
| **Tampering** | Malicious SQL mutates gold for BI | Read-only BI path; write roles isolated | grants snapshot; role tests |
| **Repudiation** | "I didn't approve that prod change" | Deployment record with approver identity + plan checksum | audit bundle |
| **Information disclosure** | Reporter queries raw PII | Masking + row-access; tokenised silver | per-role redaction test |
| **Information disclosure** | PII leaks into logs or artefacts | Redaction filter + log scan test; no secrets/PII in bundles | redaction test; bundle redacted |
| **Information disclosure** | Public network exposure of a data service | Default-deny network; private endpoints; OPA rule | policy result; `terraform test` |
| **Denial of service** | Runaway query/refresh exhausts budget | Resource monitor / capacity guard hard-stop | budget-breach test |
| **Denial of service** | Broken reconciliation silently serves bad data | Fail-closed on money invariants | reconciliation test |
| **Elevation of privilege** | Over-broad grant (`OWNERSHIP`/`*`) merged | OPA rejects wildcard/account-wide grants; functional/access split | policy result; grant snapshot |
| **Elevation of privilege** | Admin role used by automation | Break-glass-only admin; automation uses functional roles | role matrix; usage audit |

**Threat-model method:** start from the trust boundaries in §2, enumerate STRIDE per boundary, and for
each threat record a control and the evidence that the control holds. A threat without testable evidence
is treated as an open risk in §10.

---

## 8. Controls → evidence matrix

| Control | What proves it holds |
|---|---|
| Least privilege | `grants_snapshot.json` + policy result showing no wildcard/account-wide grants |
| Masking | Per-role redaction test output (masked vs unmasked), stored in the bundle |
| Secretless CI | STS token log (short TTL), OIDC subject policy, denial test for PR-scoped apply |
| Private posture | Policy result: no public network; private endpoints present |
| Change control | `plan.json`, approval record, deployment record with checksum |
| Fail-closed | Fault-injection test showing the run halts and alerts on breach |
| Auditability | Append-only audit log + assembled bundle |

---

## 9. The audit bundle

A single command assembles, for a time window and environment: role/grant snapshots, masking-policy
definitions and redaction-test results, approved plans and apply records with approver identities,
secret-access log excerpt, drift reports, DQ/pipeline summaries and the cost report. It answers, without
human reconstruction:

- **Who** changed **what**, **when**, **with whose approval**?
- Do the current grants still match the intended least-privilege matrix?
- Does masking still protect PII for every role?
- Is the environment still in the intended network posture?
- What did it cost, and within which budget?

Secrets are redacted from the bundle by construction, so the evidence can be shared with auditors without
creating a new exposure.

---

## 10. Residual risks and assumptions

| Residual risk | Why it remains | Mitigation / owner |
|---|---|---|
| Real network cryptography/PrivateLink only fully exercised in the managed-cloud profile | Reference profile mocks provider data plane | Validate at managed-cloud tier; policy + `terraform test` in the meantime |
| Query-engine differences could mask a warehouse-specific vulnerability | Local engines are close, not identical | Contain vendor-specific SQL; test at managed tier |
| Human error in approving a bad plan | Approvals are human | Plan diffs, policy gates, small changes; post-apply verification |
| Capacity guard misconfiguration | Hard stops need tuning | Per-env thresholds, canary changes, monitoring |
| Break-glass admin abuse | Admin exists by necessity | MFA, usage alerting, periodic review, no automation use |

**Assumption:** the identity provider, vault and network are correctly configured by the managed platform;
the design governs *how we use them*, not their internal security.

---

*End of Security Architecture and Threat Model.*