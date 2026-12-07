# Operational Architecture and Runbook

| | |
|---|---|
| Document type | Operational architecture + runbook (SRE/DevOps view) |
| Scope | Environments, release, orchestration ops, capacity, observability/SLOs, cost controls, incident runbooks |
| Status | Proposed |

This document explains **how the platform is operated**: how environments are structured and promoted,
how releases are gated and verified, how pipelines are scheduled and recovered, how capacity and cost are
controlled, how health is measured, and what to do when something breaks.

---

## 1. Operating philosophy

1. **Everything is code, and code is reviewed.** No click-ops in `stg`/`prod`.
2. **Fail closed on correctness and spend.** Broken reconciliation or budget breach stops the pipeline.
3. **Detect fast, recover faster.** Every failure has an alert and a replay path.
4. **Promote artefacts, not hope.** The plan that was approved is the plan that is applied.
5. **Measure the four SLOs that matter:** *fresh, correct, secure, on-budget.*

---

## 2. Environments and promotion

| Concern | `dev` | `stg` | `prod` |
|---|---|---|---|
| Purpose | fast iteration | integration & rehearsal | live reporting |
| Blast radius | none | contained | business-critical |
| Approvals | none (auto) | 1 reviewer | 2 reviewers + change window |
| Warehouse size | XS | S | M (tuned) |
| Capacity | smallest | medium | largest |
| Data | 1 month sample | 3 months | full (scaled) |
| Guards | lenient thresholds | strict | strictest, hard-stop |

```
branch ─PR─► main ─(tag v*)─► stg (approve) ─► prod (2 approvals + window) ─► verify
   plan-only CI        full CI + plan      gated apply          gated apply      smoke+masking+cost
```

Environments are **structurally identical**; only variables and guardrails differ. This is the single
biggest predictor of a safe promotion: if it worked in `stg`, it is the same shape in `prod`.

---

## 3. CI/CD and release

| Stage | What runs | Gate |
|---|---|---|
| **lint/validate** | format, syntax, IaC/pipeline lint | fail |
| **test** | unit, contract, parity, policy tests | fail |
| **plan** | produce `plan.json` + human diff | fail on error; artefact kept |
| **deploy:dev** | apply saved plan | auto on main |
| **deploy:stg** | apply + promote items | **1 approval** |
| **deploy:prod** | apply + promote items | **2 approvals + window** |
| **verify** | health, DQ, masking, cost assertions | fail |
| **drift** | scheduled `plan -detailed-exitcode` | ticket/alert on drift |

**Principles:** apply the **saved plan** (what was approved is what runs); keep `plan.json` as evidence;
anything requiring privileged cloud access is a separate, gated, audited job; a clean checkout validates
and tests itself.

**Rollback:** because change is planned and versioned, rollback is re-applying the previous known-good
plan/commit. Data changes follow the schema-evolution rules (no destructive migration without a
compatible window and consumer sign-off).

---

## 4. Orchestration and scheduling operations

**Triggers.** Pipelines are scheduled by declarative triggers (tumbling/schedule). Scheduling respects
business constraints: no heavy jobs during the first business week of the month or during month-end
close windows; freshness SLAs are defined around business consumption, not vanity.

| Concern | Approach |
|---|---|
| **Concurrency** | A pipeline's runs never overlap; a new trigger waits or skips (declared policy) |
| **Backfill** | Replay a watermark window; idempotent writes prevent double-counting |
| **Replay** | Re-run a failed run from the failed activity with the same parameters |
| **Dependencies** | DAG by activity; downstream blocked if upstream fails (fail-closed) |
| **Failure routing** | `onFailure` activity raises an alert with activity, error and input reference |
| **Timeouts** | Per-activity timeout prevents a hung job from blocking the window |
| **Retries** | Bounded retries with backoff; non-retryable errors fail immediately |

**Operational rule:** a run is either *succeeded*, *failed* (with evidence), or *skipped* (with reason).
There is no "probably fine." Ambiguous state is itself an incident.

---

## 5. Capacity and platform administration

### 5.1 Fabric lakehouse capacity

- **Shared, metered capacity** per environment, with per-activity CU accounting (copy, notebook,
  refresh). Capacity is a shared resource; a runaway activity can starve others, so it is policed.
- **Guardrail:** a configured CU budget with notification thresholds and an **auto-pause** at the
  ceiling. A deploy/activity that would exceed the budget is refused with a clear error.
- **Right-sizing:** start small, measure CU per workload, grow only with evidence. What-if projections
  estimate cost at higher volume before scaling.

### 5.2 Snowflake warehouses

- **Per-workload warehouses** (load, transform, BI) so one workload cannot starve another, and so credit
  attribution is clean.
- **Aggressive auto-suspend** (e.g., 60s for load/transform, 120s for BI) and `auto_resume`.
- **Resource monitors** with quota + actions (notify at %, **suspend** at ceiling). Hard stop is the
  point; a finance platform must not silently overspend.
- **Scaling:** warehouse size is a tunable; multi-cluster for BI concurrency only when measured, because
  it multiplies cost.

### 5.3 Lake/compute split

Reads for BI run on **lake compute**; the warehouse is reserved for modelling/reconciliation. This
prevents analytical spikes from consuming warehouse credits and keeps a clean cost boundary: lake CU vs
warehouse credits are two separate meters in showback.

**Trade-off:** the split adds a design constraint (BI must read gold on lake) but prevents the most
common finance-platform cost surprise: BI concurrency quietly inflating warehouse spend.

---

## 6. Observability and SLOs

**Signals.** Every run and activity emits a structured event (`run_id`, `pipeline`, `activity`, `env`,
`correlation_id`, `outcome`, durations, rows, cost). No PII is emitted; a redaction filter strips
sensitive patterns and a test fails the build if PII appears in telemetry.

| SLI | Definition | Example SLO | Alert |
|---|---|---|---|
| **Freshness** | now − latest source watermark | within SLA | warn 80%, page 100% |
| **Correctness** | DQ pass rate / reconciliation holds | ≥ 99.5%, 0 breaks | page on break |
| **Success rate** | successful runs / runs (24h) | ≥ 99% | page < 95% |
| **Security** | redaction tests passing; drift = 0 | 100% / 0 | page immediately |
| **On-budget** | spend vs budget per workload | ≤ budget | notify 80%, **stop 100%** |
| **Latency** | p95 pipeline duration | within window | warn on trend |

**Dashboards.** A single operational dashboard shows SLO cards, a run timeline, cost trend, drift list,
recent alerts and links to evidence — so on-call answers "is it healthy and why?" in one screen.

**Error budgets (optional maturity step).** Once SLOs are stable, an error budget governs how aggressively
the team can ship: if the budget is exhausted, change slows until reliability recovers. This connects
reliability to delivery cadence with a number instead of an argument.

---

## 7. Cost governance (FinOps)

Cost is **metered, attributed and enforced**, not observed after the invoice.

| Meter | Basis | Attribution | Guard |
|---|---|---|---|
| **Warehouse credits** | active seconds × credits/hour (by warehouse size) | warehouse + workload + env | resource monitor notify → **suspend** |
| **Lake capacity units** | activity CU × duration | capacity + workspace + activity + env | budget → **auto-pause** |
| **Storage** | bytes × price per zone | lakehouse + zone + env | soft budget + compaction advisory |

- **Attribution** flows from tags (`cost_center`, `owner`, `workload`, `env`) so the cost of a specific
  refresh or report is a query, not a guess.
- **Showback** reports cost by workload/month to the owning team; **chargeback** is a later maturity step
  if finance wants it.
- **Enforcement** happens *before* work runs: at the ceiling the operation is refused with a clear error
  and recorded. This is the difference between "knowing" and "governing" cost.
- **What-if** (`cost simulate --scale N`) projects spend at higher volume, making sizing decisions (XS→S,
  capacity upgrade) evidence-based.

**Trade-off:** hard stops can interrupt work. Thresholds are tuned per environment, and the guard is
tested, so the interruption is predictable and recoverable — far better than an unbounded overrun on a
finance platform.

---

## 8. Incident runbooks

Each runbook follows **Detect → Triage → Act → Verify → Record**.

### 8.1 Freshness SLA breach
- **Detect:** freshness SLI below SLA; alert fires.
- **Triage:** is the source stale (API down/slow) or the pipeline stuck (queued/failed)?
- **Act:** check source watermark; if source is late, notify owner and hold; if pipeline, inspect run
  history and replay from the failed activity.
- **Verify:** freshness back within SLA; dependent marts refreshed.
- **Record:** incident note + timeline in the evidence log.

### 8.2 Data-quality spike / quarantine surge
- **Detect:** quarantine count above threshold; run fails.
- **Triage:** inspect quarantine rows and failing rules (bad batch? upstream schema change?).
- **Act:** if schema change, evaluate contract version bump; if bad batch, request source correction.
  Do **not** lower thresholds to make it pass.
- **Verify:** quarantine within threshold; DQ pass rate restored.
- **Record:** rule, root cause, source batch id.

### 8.3 Reconciliation break
- **Detect:** `Σ debit − Σ credit ≠ 0`; dependent marts blocked.
- **Triage:** which posting batch, which account/entry breaks the invariant?
- **Act:** correct the source or apply a documented adjustment; **never** serve through the break.
- **Verify:** invariant holds; marts resume.
- **Record:** break, cause, resolution, affected reports.

### 8.4 Drift detected
- **Detect:** scheduled drift job exit=2.
- **Triage:** `plan -refresh-only` to classify provider drift vs config drift.
- **Act:** if unexpected, revert the out-of-band change or codify it via PR; re-apply.
- **Verify:** plan is clean (exit=0).
- **Record:** what drifted, who/why, resolution.

### 8.5 Budget breach (warehouse or capacity)
- **Detect:** resource monitor auto-suspend / capacity auto-pause; `BUDGET_EXCEEDED`.
- **Triage:** which workload crossed; runaway query vs legitimate growth?
- **Act:** kill/optimize the query or raise the budget after review; never silently disable the guard.
- **Verify:** workload within budget; spend recorded.
- **Record:** cost driver + decision.

### 8.6 Failed deploy / failed verification
- **Detect:** deploy or post-deploy verify fails.
- **Triage:** plan diff, test reports, verification assertion that failed.
- **Act:** roll back to previous known-good plan, or forward-fix with a re-reviewed change.
- **Verify:** health + masking + cost assertions pass.
- **Record:** deployment record + rollback reason.

### 8.7 Secret/key rotation issue
- **Detect:** service auth failures after rotation.
- **Triage:** is the new key published and the old key still valid during grace?
- **Act:** re-run rotation with overlap; verify authN as the service user; retire old key only after
  confirmed.
- **Verify:** service authenticates; no stale key remains.
- **Record:** rotation event + verification.

---

## 9. Operational readiness checklist

Before a workload is considered "operable":

- [ ] Ownership, runbook and escalation path defined.
- [ ] SLOs and alert rules implemented and **tested** with a synthetic breach.
- [ ] Pipeline is idempotent; replay path proven.
- [ ] DQ + reconciliation gates active and fail-closed.
- [ ] Masking/redaction verified per role.
- [ ] Cost meter + budget guard attached; what-if reviewed.
- [ ] Grants follow least privilege; policy checks pass.
- [ ] Drift detection covers the workload.
- [ ] Audit evidence produced for the latest change.
- [ ] Dashboards show the workload's SLIs.

---

## 10. Closing notes

Operational maturity is measurable: **fresh, correct, secure, on-budget**, with evidence. The runbooks and
readiness checklist exist so that "is it healthy?" is answered by a dashboard and "what happened?" is
answered by a timeline — not by the person who happened to be online. This is what makes the platform
boring in the best possible way.

---

*End of Operational Architecture and Runbook.*