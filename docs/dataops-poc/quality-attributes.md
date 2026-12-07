# Non-Functional Requirements and Quality-Attribute Scenarios

| | |
|---|---|
| Document type | NFRs / quality-attribute scenarios |
| Purpose | Turn the "ilities" into testable scenarios with measures, so quality is verified not asserted |
| Status | Proposed |

Functional requirements say *what* the system does; quality attributes say *how well*. This document
expresses them in the standard **quality-attribute scenario** form so each can be tested and reviewed.

**Scenario template:** *Source → Stimulus → Artifact → Environment → Response → Response measure.*

---

## 1. Scenario catalogue

| # | Attribute | Stimulus | Response | Measure (target) |
|---|---|---|---|---|
| Q1 | **Freshness** | Source publishes new data | Pipeline ingests and refreshes serving layer within SLA | freshness lag ≤ SLA (e.g., ≤ 60 min) |
| Q2 | **Correctness** | A bad batch arrives | Bad rows quarantined; run fails closed if threshold exceeded | 0 key/FK violations served; DQ pass ≥ 99.5% |
| Q3 | **Reconciliation** | Posting batch doesn't balance | Dependent marts blocked; alert raised | 0 breaks served; block within 1 run |
| Q4 | **Security** | Reporter queries PII column | Output masked per policy | 100% of redaction tests pass |
| Q5 | **Security** | PR-context token requests prod apply | Request denied | 100% denial; logged |
| Q6 | **Auditability** | Auditor requests last 30 days of change | Bundle produced with approver + plan checksum | bundle complete in ≤ 5 min |
| Q7 | **Availability** | A component fails mid-run | Run fails visibly; no partial serve; replay possible | 0 silent partials; replay success |
| Q8 | **Performance** | Report query over gold | Query returns within interactive budget | p95 ≤ target (workload-specific) |
| Q9 | **Scalability** | Data volume grows 10× | Throughput maintained with right-sizing | pipeline within window; cost within budget after review |
| Q10 | **Operability** | On-call investigates an alert | One dashboard gives SLI + run + cost + evidence | triage start ≤ 2 min |
| Q11 | **Testability** | Engineer changes a transform | Unit + contract + parity tests catch regressions | suite runs offline; blocks merge on failure |
| Q12 | **Portability** | Swap reference profile for managed cloud | No business-logic change | 0 changes outside adapters/config |
| Q13 | **Maintainability** | Provider/engine upgrade | Change isolated to adapter + pin | module/interface unchanged |
| Q14 | **Cost control** | Runaway refresh/query | Guard notifies then stops at ceiling | 0 uncapped overruns |
| Q15 | **Reproducibility** | Clean checkout rebuild | Whole stack reproduced deterministically | 1 command; identical outputs |

---

## 2. Detailed scenarios (representative)

**Q3 — Reconciliation fail-closed**
- *Source:* nightly GL load. *Stimulus:* Σ debit − Σ credit = +4,120 for one posting batch.
- *Artifact:* gold marts depending on the batch. *Environment:* prod, month-end.
- *Response:* reconciliation gate blocks dependent marts; alert fires with batch id and delta; run marked
  failed. *Measure:* no report serves the broken batch; alert within one run; resolution replayable.

**Q4 — PII masking by role**
- *Source:* analyst with `LV_REPORTER`. *Stimulus:* `SELECT full_name, ssn FROM dim_borrower`.
- *Artifact:* gold `dim_borrower`. *Environment:* prod, interactive.
- *Response:* columns returned masked; access audited. *Measure:* masked output matches expected pattern;
  raw values never returned; test suite green for every role.

**Q9 — 10× volume growth**
- *Source:* data volume increases 10×. *Stimulus:* full monthly load.
- *Artifact:* ingest → silver → gold pipeline. *Environment:* prod.
- *Response:* pipeline completes within the batch window after right-sizing; cost within approved budget
  after review; no code change beyond configuration. *Measure:* window met; budget respected; what-if
  projection reviewed before scaling.

**Q10 — On-call triage**
- *Source:* freshness alert. *Stimulus:* page at 08:00.
- *Artifact:* ops dashboard. *Environment:* prod.
- *Response:* dashboard shows the stale source, last good run, failing activity, cost impact and link to
  the batch. *Measure:* root cause identified without querying the source team; triage start ≤ 2 min.

---

## 3. NFR catalog (constraints and targets)

| Category | Requirement | Notes |
|---|---|---|
| **Availability** | Serving layer available during business hours; batch pipelines resilient to single failures | Run fails visibly; replayable |
| **Recovery** | RPO ≤ last successful batch; RTO ≤ one batch cycle for data; config recoverable from Git | State versioned; lake time travel |
| **Performance** | Interactive reports within agreed per-workload budget; batch within its window | No global latency SLO; per-report |
| **Scalability** | Scale to 10× volume via configuration and right-sizing | Validated with what-if, then measured |
| **Retention** | Bronze retained per policy; PII purge on request; audit logs retained longer | Retention is policy-driven, not default-infinite |
| **Data residency** | Data stored in approved regions | Constrained by managed platform config |
| **Privacy** | Restricted data minimised, masked, purgeable, audited | Ties to classification |
| **Security** | Default-deny network; least privilege; no long-lived secrets | Enforced by policy + tests |
| **Auditability** | Every production change attributable and evidenced | Bundle from one command |
| **Portability** | No business-logic change to switch execution profile | Ports & adapters |
| **Maintainability** | Provider/engine changes isolated to adapters + pins | Thin vendor layer |
| **Testability** | Core logic and guarantees testable offline | Deterministic fixtures + fault injection |
| **Cost** | Spend attributable and bounded per workload | Meters + guards |

---

## 4. Where quality attributes conflict

Quality attributes trade against each other; naming the conflict is how a team avoids arguing past each
other.

| Conflict | Tension | Resolution in this design |
|---|---|---|
| **Freshness vs cost** | Lower lag = more frequent refresh = more compute | Target lag chosen per workload; not everything is real-time |
| **Security vs operability** | Strict least privilege slows humans down | Group-based roles + break-glass admin + automation on functional roles |
| **Consistency vs availability** | Fail-closed improves correctness, hurts availability | Finance biases to **correctness**; broken data never served |
| **Performance vs portability** | Vendor-native features are fastest but lock you in | Keep vendor SQL thin; accept small portability cost |
| **Auditability vs velocity** | Every change evidenced slows shipping | Automate the evidence (plan.json, bundle) so it is a by-product |
| **Retention vs privacy** | Keep history vs minimise/purge PII | Role-aware masking + policy-driven retention/purge |
| **Flexibility vs simplicity** | Many options vs few | Deliberate defaults; options exist per adapter, not everywhere |

**Rule of thumb:** when attributes conflict, the tie-breakers are the principles in the white paper —
*money and PII fail closed; default-deny; one source of truth; evidence over assertion.*

---

## 5. Verification map

| Quality | How it is verified |
|---|---|
| Freshness | Freshness SLI computed; SLA breach test fires alert |
| Correctness | Contract + DQ tests; quarantine threshold test |
| Reconciliation | Invariant test with a synthetic break; dependent marts blocked |
| Security | Per-role redaction tests; OIDC scope-denial test; policy scan |
| Auditability | `evidence bundle` produces complete, redacted output |
| Availability/recovery | Fault-injection + replay test; run fails without partial serve |
| Performance | Benchmarks against the interactive budget per workload |
| Scalability | What-if projection + measured run within window |
| Operability | Dashboard completeness check; alert → dashboard → evidence link |
| Testability | Suite runs offline from a clean checkout |
| Portability | Parity test: same output across execution profiles |
| Maintainability | Adapter-only change for a provider upgrade |
| Cost | Budget-breach test; cost report attribution check |
| Reproducibility | Two runs on same seed produce identical output hash |

---

## 6. Closing notes

NFRs are where architecture earns its keep: they are the constraints that eliminate whole classes of
design and force explicit trade-offs. By expressing them as **scenarios with measures**, "the system
should be fast and secure" becomes "interactive report p95 within budget, and 100% of redaction tests
pass" — statements a reviewer can accept or challenge.

---

*End of Non-Functional Requirements and Quality-Attribute Scenarios.*