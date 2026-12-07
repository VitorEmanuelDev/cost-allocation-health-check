# Meeting Talking-Points and Discussion Guide

| | |
|---|---|
| Document type | Discussion guide / review aid |
| Purpose | Help you explain the architecture and defend its trade-offs clearly and confidently |
| Status | Reference |

This guide is structured for real conversations: a pitch you can deliver, the "why" statements behind each
decision, an anticipated-question bank, and a whiteboard script. Use the glossary for definitions and
`decisions.md` for the full trade-off analysis.

---

## 1. The pitches

**30 seconds.**
> "We're building the operational backbone for the finance reporting platform — environments, IaC, CI/CD,
> identity, warehouse and lakehouse administration, monitoring, cost and audit. The key idea is that the
> lake is the durable, open store; Snowflake consumes it with dynamic tables instead of copying it; BI
> serves off the gold layer on lake compute; and every change is planned, approved, observed and
> evidenced. It's a hybrid design that keeps cost and correctness controllable."

**2 minutes.**
> "The data flows from LoanVision 365 through Business Central APIs into a Fabric lakehouse, curated
> bronze → silver → gold. Snowflake consumes the lake with dynamic tables rather than duplicating it, and
> BI reads gold directly on lake compute, which keeps warehouse credits for modelling and reconciliation.
> Around that data plane sits a control plane: Terraform modules with per-environment state, a
> plan-approve-apply pipeline with protected environments, OIDC instead of long-lived secrets, functional
> and access roles in the warehouse, masking and row-access driven by one classification source, and SLOs
> plus cost guards that fail closed. The design choices are deliberate — for example we choose 'consume,
> don't copy' and 'fail closed on reconciliation' because in finance two divergent numbers is the worst
> outcome."

---

## 2. The architecture in one paragraph (for a doc or a call)

> "Five planes: **source** (APIs/functions), **lake** (OneLake medallion), **warehouse** (Snowflake
> dynamic tables and marts), **serving** (BI and NL on gold), and **ODS** outside the warehouse, with a
> read-only bridge to legacy. Cross-cutting them is the **control plane** (IaC, CI/CD, identity, secrets,
> policy, audit) and **observability/FinOps** (SLIs, SLOs, alerts, credits/CU). Each external system sits
> behind a port, so we can run the same logic against a reference profile, an instrumented profile, or the
> managed cloud without changing business code."

---

## 3. "Why" statements (one line each, for quick answers)

- **Why hybrid lake + warehouse?** Cheap scalable storage and open formats, plus the SQL modelling,
  reconciliation and masking that finance requires — each plane scales and costs independently.
- **Why dynamic tables instead of copying?** One copy of the truth, declarative freshness, attributable
  refresh cost; copying creates drift and double cost.
- **Why BI on lake compute?** It keeps analytical concurrency from inflating warehouse spend and gives a
  clean cost boundary between serving and modelling.
- **Why functional vs access roles?** It makes "who can read gold?" answerable without reading every
  grant, and it prevents role explosion and accidental SYSADMIN.
- **Why future grants?** So a new gold table is correctly exposed read-only the moment it's created —
  no "forgot to grant" incident.
- **Why OIDC instead of secrets?** Removes the most commonly leaked credential and gives short-lived,
  scoped, auditable tokens.
- **Why classification-once?** Masking, tests and audit all read the same source, so they can't drift.
- **Why fail closed?** A wrong number or an overspend is worse than a paused pipeline; guards stop, alert
  and record.
- **Why approved-plan apply?** What the reviewers approved is exactly what runs — no surprises between
  approval and apply.
- **Why ports & adapters?** The core stays testable and portable; swapping a backend is wiring, not a
  rewrite.
- **Why contract-first?** Upstream schema changes otherwise silently break reports; contracts make change
  explicit and versioned.
- **Why quarantine?** In finance you investigate rejected rows; you never silently drop them.

---

## 4. Anticipated questions (with crisp answers)

**Q: Isn't copying lake data into Snowflake simpler and faster?**
> "Faster to start, riskier to operate. Two copies drift, and you pay to store and refresh both. We
> consume with dynamic tables and reserve explicit copies for a specific latency need — an explicit,
> documented decision, not a default."

**Q: Why two systems — why not everything in Snowflake or everything in Fabric?**
> "Because the concerns are different. The lake is the durable open store and serves BI cheaply; the
> warehouse gives us the SQL modelling, reconciliation and masking finance needs. A single-system choice
> either duplicates data or weakens governance. The plane split lets each scale and cost independently."

**Q: How do you keep dev/stg/prod from diverging?**
> "Identical structure, different variables. Same modules, same DDL shape, same pipeline definitions; only
> sizing, thresholds, approvals and data volume differ. Promotions are rehearsals, not surprises."

**Q: How do you prevent PII from leaking?**
> "Classify once, mask at read, tokenise in silver, expose surrogates in gold, redact telemetry, and run
> per-role redaction tests in CI. A report never *needs* raw PII, so the exposure surface is small."

**Q: What happens if the GL doesn't balance?**
> "We fail closed. The reconciliation gate blocks dependent marts and alerts. Serving a report from
> numbers that don't tie is worse than serving nothing."

**Q: How do you control cost?**
> "Two meters — warehouse credits and lake capacity units — attributed by tags, with guards that notify
> and then hard-stop. Cost is enforced before work runs, not discovered on the invoice."

**Q: How do you handle an upstream schema change?**
> "Contracts. There's a versioned extract contract at ingest; additive changes are allowed, breaking
> changes need a new version and a migration. A bad batch is quarantined and the run fails, so we find out
> immediately, not at month-end."

**Q: How is infrastructure change safe?**
> "Plan → approve → apply, applying the saved plan, with protected environments and approvals for
> stg/prod. Policy scans block public network or wildcard grants before they merge."

**Q: What if someone changes prod in a UI?**
> "Drift detection catches it on a schedule and alerts; we classify provider drift vs config drift, then
> either revert it or codify it via a reviewed change. No silent acceptance."

**Q: How do you test this without the real cloud?**
> "Ports and adapters let us run the same logic against a reference profile, with parity tests proving
> identical outputs. Contracts, fault injection and policy tests run offline. Anything that can only be
> proven on the real platform is explicitly marked and validated at the managed tier — we're honest about
> what's proven where."

---

## 5. Harder questions (and how to handle them)

**Q: Isn't this over-engineered for a POC?**
> "The scope is small; the guarantees aren't optional. We sized the *implementation* small — a
> representative slice — while keeping the *shape* production-real: least privilege, approvals, fail-closed
> gates, evidence. The point is to prove the operating model, not to build all 150 reports."

**Q: Why not just use the managed governance tools and skip OPA/checkov?**
> "We use both. Managed policy catches platform-level misconfig; OPA/checkov encode *our* non-negotiables
> (no wildcard grants, no public network, tag schema) in a form that's versioned and reviewable in a PR.
> The policy is ours; the platform is one place we enforce it."

**Q: Where's the weakest link?**
> "Two honest ones: the fidelity gap between a reference profile and the managed platform, and human
> approval of plans. We mitigate the first with parity and managed-tier validation, and the second with
> diffs, policy gates and small changes. We don't pretend either is zero."

**Q: What would you do differently at 10× scale?**
> "Right-size warehouses and capacity with what-if evidence, add concurrency where measured (not
> assumed), and possibly introduce streaming for the workloads that genuinely need sub-lag latency. The
> architecture doesn't change; the sizing and a few adapters do."

**Q: Why not dbt for transformations?**
> "dbt is a fine modelling layer and may fit the warehouse transforms; here the emphasis is the DataOps
> control plane — environments, identity, orchestration, guards. The transform tool is a local choice we
> could adopt behind the existing contracts without changing the operating model."

---

## 6. Whiteboard script (draw it in 90 seconds)

1. **Two horizontal bands at the top:** "CONTROL PLANE" and "OBSERVABILITY + FINOPS".
2. **Three boxes on the left-to-right data path:** `SOURCE (LoanVision 365)` → `LAKE (OneLake: bronze →
   silver → gold)` → `WAREHOUSE (Snowflake: dynamic tables + marts)`.
3. **A box above/beside the lake:** `SERVING (BI + NL reads gold on lake compute)`.
4. **A small box below:** `ODS (outside warehouse)` and an arrow from `LEGACY AWS EDW` labelled
   "read-only, no replication".
5. **Arrows from the control band down:** labelled "provisions", "deploys", "creds (OIDC)", "policy".
6. **Say the one-liner:** "consume the lake, don't copy it; serve BI on lake compute; fail closed on money
   and PII; every change is planned, approved, observed and evidenced."

If someone asks a detail, point at the relevant band — the drawing is the map, the documents are the
legend.

---

## 7. Language: prefer / avoid

| Prefer | Instead of | Why |
|---|---|---|
| "Consume the lake" | "Copy the lake into Snowflake" | States the principle, not just the tool |
| "Fail closed on reconciliation" | "We try to check totals" | Names the guarantee |
| "Functional and access roles" | "We set up permissions" | Shows the least-privilege model |
| "Approved-plan apply" | "We run Terraform" | Shows the control, not the tool |
| "Short-lived, scoped tokens" | "We use secrets" | Shows the security posture |
| "One classification source" | "We mask some fields" | Shows consistency, not ad-hoc effort |
| "The plan is the evidence" | "Trust me, it works" | Evidence over assertion |
| "Two meters: credits and CU" | "It's cheap/expensive" | Quantifies cost control |

**Phrases to avoid in a review:** "best practice" (say *why*), "scalable" (say *what scales and how you
know*), "secure by default" (say *which default and how it's tested*), "industry standard" (say *which
trade-off it encodes*).

---

## 8. Handling "I don't know" gracefully

- **Name what you do know:** "I know the constraint is X; I haven't measured the exact number."
- **Name how you'd find out:** "That's a parity-test question — I'd validate it at the managed tier."
- **Name the trade-off:** "If it's true that latency can't meet the target, we'd add a materialisation for
  that workload — an explicit copy, not a default."
- Never invent a number or a platform behaviour. **"I'd verify that" is a strong, credible answer** in an
  architecture review; guessing is not.

---

## 9. One-paragraph summary to end on

> "The architecture is a hybrid lake-and-warehouse design wrapped in a real control plane. The lake is the
> durable open store; Snowflake consumes it with dynamic tables; BI serves gold on lake compute. Around it,
> everything is code, least privilege is the default, PII is classified once and masked at read, guards
> fail closed on money and budget, and every change is planned, approved, observed and evidenced. The
> trade-offs are deliberate and recorded, so the design is defensible — and the weakest links are known and
> managed, not hidden."

---

*End of Meeting Talking-Points and Discussion Guide.*