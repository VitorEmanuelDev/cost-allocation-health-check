# Risk Register

| | |
|---|---|
| Document type | Risk register (project + technical + security) |
| Purpose | Name the things that can hurt the platform, how likely, how bad, and what is being done |
| Status | Living document (reviewed monthly and at each phase gate) |

Risk management is **explicit and owned**. A risk without an owner is a wish. This register scores each
risk by **likelihood × impact**, names a mitigation and a residual position, and is reviewed on a cadence
and whenever the architecture changes.

---

## 1. Scoring

| Likelihood ↓ / Impact → | Low (1) | Medium (2) | High (3) | Critical (4) |
|---|---|---|---|---|
| **High (3)** | 3 | 6 | 9 | 12 |
| **Medium (2)** | 2 | 4 | 6 | 8 |
| **Low (1)** | 1 | 2 | 3 | 4 |

- **≥ 8:** act now / treat as a release blocker.
- **4–6:** active mitigation plan with a target date.
- **≤ 3:** monitor.

Impact dimensions: financial loss, data corruption, security/privacy breach, regulatory/audit exposure,
business disruption, reputational.

---

## 2. Risk register

| ID | Risk | Category | L | I | Score | Mitigation | Residual | Owner |
|---|---|---|---|---|---|---|---|---|
| R-01 | Divergent numbers survive in two copies (lake + warehouse) | Data | M | 4 | 8 | Non-duplication rule; dynamic tables; reconciliation gate | Low | Data architect |
| R-02 | PII exposed to an unentitled role | Security | M | 4 | 8 | Classify-once → mask-at-read; per-role redaction tests | Low | Security |
| R-03 | Environment drift causes a prod-only failure | Operational | M | 3 | 6 | Identical env structure; promotions tested in `stg` | Low | Platform |
| R-04 | Runaway query/refresh blows the budget | Cost | M | 3 | 6 | Resource monitors; capacity guard hard-stop; alerting | Low | Platform/Finance |
| R-05 | Upstream schema change silently breaks pipeline | Data | M | 3 | 6 | Contract-first + versioning; DQ gates | Medium | Data engineering |
| R-06 | Secret/key leakage | Security | L | 4 | 4 | OIDC federation; key-pair rotation; secret scan | Low | Security |
| R-07 | Silent data loss (bad rows dropped) | Data | L | 4 | 4 | Quarantine, not drop; thresholds | Low | Data engineering |
| R-08 | Manual/click-ops change introduces drift | Operational | M | 3 | 6 | Drift detection; everything-as-code; protected branches | Low | Platform |
| R-09 | Simulation/reference profile diverges from managed cloud | Technical | M | 3 | 6 | Parity tests; thin vendor layer; managed-tier validation | Medium | Architect |
| R-10 | Query-engine differences hide a bug | Technical | M | 2 | 4 | Contain vendor SQL; test at managed tier | Medium | Data engineering |
| R-11 | Capacity/warehouse sizing wrong at scale | Performance/Cost | M | 2 | 4 | What-if projections; measure-then-scale | Medium | Platform |
| R-12 | Approver error lets a bad change through | Governance | L | 3 | 3 | Plan diffs; policy gates; post-apply verification; small changes | Low | Eng manager |
| R-13 | Scope creep into a full 150-report migration | Delivery | H | 2 | 6 | Strict non-goals; representative subset; milestone independence | Medium | Project lead |
| R-14 | Vendor/provider immaturity (e.g., Fabric IaC) blocks automation | Technical | M | 2 | 4 | `restapi` fallback; stable module contract | Medium | Platform |
| R-15 | Key-person dependency on platform knowledge | People | M | 3 | 6 | Docs (this set); runbooks; pairing; automation over heroics | Medium | Eng manager |
| R-16 | Audit evidence incomplete at review time | Compliance | L | 3 | 3 | Continuous evidence bundling; bundle as a release artifact | Low | Security |
| R-17 | Retention/privacy conflict (history vs purge) | Compliance | L | 3 | 3 | Policy-driven retention; purge path with audit | Low | Compliance |

---

## 3. Deep dive — the highest-consequence risks

### R-01 — Divergent numbers (two copies drift)
The worst outcome in finance is two plausible, different numbers for the same thing. **Cause:** copying
lake data into the warehouse or into reports. **Mitigation:** the non-duplication rule (ADR-008), dynamic
tables as consumption, and a reconciliation gate that blocks marts on a trial-balance break. **Detection:**
reconciliation SLI; lineage from gold back to source. **Residual:** low, provided no one "just copies it
for speed" — which is why copying requires an explicit, documented decision.

### R-02 — PII exposure
**Cause:** a role gets access to raw PII, or PII leaks via logs/artifacts/analytics. **Mitigation:**
classify-once, mask-at-read, tokenised silver, redaction tests per role, no PII in telemetry, NL guardrail
runs as caller role. **Detection:** per-role redaction tests and a log-PII scan in CI. **Residual:** low,
conditional on the classification source staying authoritative.

### R-05 — Silent upstream schema change
**Cause:** source adds/removes/retypes a field and downstream transforms misbehave. **Mitigation:**
contract-first (`bc-extract/v1`) with explicit evolution rules; DQ gates; quarantine. **Detection:** contract
validation at ingest fails the batch. **Residual:** medium, because breaking changes still require
coordination across teams.

### R-08 — Click-ops drift
**Cause:** an engineer changes a workspace/warehouse in a UI "just this once." **Mitigation:** protected
branches, drift detection (`plan -detailed-exitcode`), everything-as-code, break-glass admin only.
**Detection:** scheduled drift job reports exit=2. **Residual:** low, if drift alerts are actioned.

### R-09 — Reference-profile divergence from managed cloud
**Cause:** the local/reference profile behaves slightly differently from the managed platform, hiding a
problem until production. **Mitigation:** explicit `not_exercised_local` markers, parity tests, thin vendor
layer, and a managed-tier validation step before go-live. **Detection:** parity test mismatch; managed-tier
smoke tests. **Residual:** medium — this is the inherent cost of building/testability without the managed
platform, and it is why validation at the managed tier is a required stage, not an optional one.

---

## 4. Review, escalation and change

- **Cadence:** monthly risk review; ad-hoc on architecture change; mandatory at each phase gate.
- **Escalation:** any risk scoring ≥ 8 is raised to the delivery lead and, if it is a security/privacy
  risk, to the security owner immediately.
- **Change:** risks are added, re-scored or closed with a rationale; closed risks remain in the history
  (never deleted) so the record is auditable.
- **Link to decisions:** a mitigated risk typically maps to an ADR (e.g., R-01 → ADR-008, R-02 → ADR-012,
  R-08 → ADR-005). This keeps risk treatment traceable to design.

---

## 5. Closing notes

A healthy risk register is **short, honest and current** — it names the real ways the platform can fail and
what is being done about them, rather than listing boilerplate. The two risks that deserve the most
attention in any finance platform are **divergent numbers** and **PII exposure**; everything else is
important but secondary to those.

---

*End of Risk Register.*