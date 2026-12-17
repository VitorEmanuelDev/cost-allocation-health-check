# DataOps Platform — Architecture & Design Documentation Set

This folder is a **self-contained architecture documentation set** for the LoanVision DataOps POC.
It is organized by *document type* (white paper, architecture document, ADRs, trade-off analysis,
NFRs, threat model, runbook, test strategy, glossary, talking points) so the same material can be read
at different depths and reused in design reviews, onboarding and technical discussions.

`SPEC.md` remains the **normative specification** (what the system must do). Everything else in this
folder is **explanatory architecture documentation**: it explains *why* the system is shaped this way,
*what alternatives were considered*, and *how to reason about the trade-offs*.

---

## Document map

| Document | Type | What it answers | Primary audience |
|---|---|---|---|
| [`whitepaper.md`](whitepaper.md) | White paper | The problem, the architectural thesis, the reference design and its outcomes | Mixed / leadership |
| [`architecture.md`](architecture.md) | System Architecture Document (IEEE 42010 + C4) | Stakeholders, concerns, viewpoints and the Context/Container/Component views | Architects, engineers |
| [`data-architecture.md`](data-architecture.md) | Data + integration architecture | Medallion model, contracts, lineage, plane boundaries, integration patterns | Data architects, engineers |
| [`security-architecture.md`](security-architecture.md) | Security architecture + STRIDE threat model | Trust boundaries, identity, least privilege, masking, audit evidence | Security, architects |
| [`operations.md`](operations.md) | Operational architecture & runbook | Environments, deployment, observability/SLOs, capacity, cost controls | SRE/DevOps, engineers |
| [`decisions.md`](decisions.md) | ADR log + trade-off analysis | Each key decision, options, scoring, consequences (MADR-style) | Everyone |
| [`quality-attributes.md`](quality-attributes.md) | NFRs & quality-attribute scenarios | Concrete, testable quality scenarios (the "ilities") | Architects, QA |
| [`risk-register.md`](risk-register.md) | Risk register | Risks, likelihood/impact, mitigations, owners | Leads, architects |
| [`test-strategy.md`](test-strategy.md) | Test strategy | Test pyramid, contracts, parity, fault injection, quality gates | Engineers, QA |
| [`glossary.md`](glossary.md) | Concepts primer | Plain-language definitions of every term used (Snowflake, Fabric, Iceberg, OIDC, …) | Everyone |
| [`meeting-talking-points.md`](meeting-talking-points.md) | Discussion guide | Elevator pitch, crisp explanations, likely questions and answers, how to frame trade-offs | Presenter |
| [`SPEC.md`](SPEC.md) | Specification | Normative requirements, interfaces, acceptance criteria | Implementers |
| [`FABRIC_CICD_POC.md`](FABRIC_CICD_POC.md) | Implementation runbook + demo script | Live Fabric CI/CD for landing data (Git integration + deployment pipelines + `fabric-cicd`) | Implementers, presenter |

---

## Reading paths

- **10-minute overview:** `whitepaper.md` §1–§4, then the decision summary in `decisions.md`.
- **Design review:** `architecture.md` → `data-architecture.md` → `security-architecture.md` →
  `operations.md`, with `quality-attributes.md` as the checklist.
- **Implementation:** `SPEC.md` → `decisions.md` → `test-strategy.md`.
- **Meeting preparation:** `meeting-talking-points.md` → `glossary.md` → `decisions.md` (trade-offs).
- **Onboarding:** `glossary.md` → `whitepaper.md` → `architecture.md`.

---

## Documentation conventions

- **Architecture description** follows IEEE 42010 ideas: stakeholders → concerns → viewpoints → views.
- **Diagrams** use the C4 model (Context, Container, Component) rendered as ASCII so they stay in
  version control and reviewable in a diff.
- **Decisions** use a lightweight MADR-style ADR
  (`Context → Options → Decision → Consequences`), numbered and immutable; opinion changes are new ADRs.
- **Quality attributes** are expressed as **scenario → measure → target** so they can be tested, not
  asserted.
- **Terms** are defined once in `glossary.md` and used consistently everywhere.

> These documents are intentionally **opinionated**. Where the industry has several valid answers, the
> document states the alternatives and *why this design chose one*, which is the part that makes a
> design defensible in a review.
