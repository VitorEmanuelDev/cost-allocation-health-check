# Test Strategy

| | |
|---|---|
| Document type | Test strategy / quality engineering plan |
| Purpose | Define how the platform's guarantees are proven, and how CI enforces them |
| Status | Proposed |

The strategy is **guarantee-driven**, not coverage-driven. We do not test "to reach 80%"; we test to prove
specific operational promises (money is right, PII is masked, budgets stop, drift is caught). Coverage is
a by-product, not the goal.

---

## 1. Testing philosophy

1. **Every guarantee has a test that fails if the guarantee breaks.**
2. **Test offline by default** — the core suite runs without privileged infrastructure.
3. **Deterministic** — seeded data and fixtures make results reproducible and diffable.
4. **Parity across execution profiles** — the same logic must produce the same output regardless of
   backend.
5. **Faults are first-class** — failure modes are injected on demand, not hoped away.

---

## 2. The test pyramid (for a data platform)

| Layer | What it verifies | Speed | Runs |
|---|---|---|---|
| **Unit** | Money math (`Decimal`), expression parser, JWT/STS validation, masking regex, cost formulas, cron/trigger parsing | very fast | every push |
| **Contract** | `bc-extract/v1`, silver/gold schema, pipeline JSON schema | fast | every push |
| **Component** | Each component in isolation against a test double of its ports | fast | every push |
| **Adapter parity** | Same pipeline output at reference vs instrumented profile (row-set hash) | medium | every push / nightly |
| **Integration** | ingest → curate → gold → dynamic refresh → serve, end-to-end | medium | every push |
| **Policy** | OPA/conftest/checkov/tflint over IaC; `terraform test` with mocks | medium | every push |
| **Security** | Per-role redaction, network-policy deny, key-pair tamper, OIDC scope denial | medium | every push |
| **Resilience** | Fault fixtures (bad schema, dup key, orphan FK, stale source, budget breach) | medium | every push |
| **Drift** | Mutate state/item store → drift detected | medium | scheduled |
| **Snapshot/golden** | Expected outputs for seeded dataset; diff on change | fast | every push |
| **End-to-end demo** | `up → demo → down` green on clean checkout | medium | every push/nightly |

**Why this shape:** data platforms fail in *contracts* and *edges*, not in loops. Contract and integration
tests carry more weight here than in a typical web app; UI-style coverage is replaced by **output
correctness and operational guarantees**.

---

## 3. Execution-profile matrix

The same suite runs against each profile; parity is the bridge between them.

| Test class | Reference profile | Instrumented profile | Managed-cloud profile |
|---|---|---|---|
| Unit / contract | ✓ | ✓ | ✓ |
| Adapter parity | ✓ | ✓ | ✓ (nightly) |
| Integration | ✓ | ✓ | ✓ (staging) |
| Policy | simulated graph | `terraform test` (mocks) | real plan + policy |
| Security | simulated policies | real engine where present | real providers |
| Resilience | ✓ | ✓ | ✓ (staging) |
| Drift | simulated | real plan | real plan |

**Rule:** a behaviour that differs across profiles is a bug in the port boundary or a
`not_exercised_local` gap that must be documented — never silently ignored. This is how the design stays
honest about what has actually been proven.

---

## 4. Fault injection (named scenarios)

Each fault is a **selectable scenario** so it can be demonstrated on demand and asserted in CI.

| Scenario | Injected fault | Expected behaviour |
|---|---|---|
| `bad_schema` | source batch missing a required column | contract rejects batch; run fails; no partial land |
| `dup_key` | duplicate business key in silver input | quarantine rows; fail if count > 0 |
| `orphan_fk` | `loan.borrower_id` with no borrower | quarantine; bounded threshold |
| `stale_source` | watermark older than SLA | freshness check fails; alert fires |
| `recon_break` | debit ≠ credit for a batch | reconciliation gate blocks dependent marts; alert |
| `budget_breach` | synthetic spend over ceiling | resource monitor / capacity guard stops; `BUDGET_EXCEEDED` |
| `drift` | mutate materialised item/state | drift job reports exit=2 |
| `pii_leak` | attempt to log an SSN | redaction filter strips; log-scan test fails build |
| `tamper_key` | wrong private key for service | authN rejected (`key invalid`) |
| `ota_apply` | PR-scoped token requests prod apply | denied and logged |

**Why named scenarios:** a failure mode you can demonstrate in a review is worth ten you can only describe
in prose. They double as **training material** and **regression tests**.

---

## 5. Quality gates in CI

A merge is blocked unless:

1. **Format/lint** pass (code, IaC, pipeline definitions).
2. **Unit + contract + component** tests pass.
3. **Policy scan** passes (no public network, no wildcard/account-wide grants, tag schema).
4. **`terraform validate` + `terraform test`** (mock providers) pass for all environments.
5. **Security tests** pass (redaction per role, OIDC scope denial, key-pair tamper).
6. **Integration + resilience** for changed areas pass.
7. **Parity** between profiles holds.
8. **Snapshot** differences are intentional and reviewed.

Post-deploy verification adds: **health**, **masking**, **cost** assertions, and a smoke run.

**Gate philosophy:** gates that matter are **fast and deterministic**; slow or flaky checks are moved to
nightly and cannot block a small change unless they find a real defect. A gate that is regularly bypassed
is a broken gate — fix it or remove it.

---

## 6. Test data management

- **Deterministic seeds** — the synthetic dataset is generated from a fixed seed; two runs produce the
  same data.
- **Fixtures** — small, purpose-built inputs per scenario (bad schema, dup key, etc.), committed and
  versioned.
- **Golden outputs** — expected mart/report outputs for the seed, so any change in results is visible in a
  diff.
- **No real PII** — synthetic by construction; the redaction tests still use PII-shaped strings to prove
  masking works.

**Timestamp handling:** run metadata contains real timestamps (excluded from golden hashes); everything
else is deterministic, so the diff is signal, not noise.

---

## 7. Coverage philosophy

Coverage percentage is reported but **not a target**. Instead we track **guarantee coverage**: for each
guarantee in `quality-attributes.md`, is there a test that fails when it breaks? A feature is "done" when
its guarantees are covered — not when a line counter turns green.

| Guarantee | Covered by |
|---|---|
| Money reconciliation | resilience (`recon_break`) + integration |
| PII masking | security (`pii_leak`, per-role redaction) |
| Budget enforcement | resilience (`budget_breach`) |
| Drift detection | drift (`drift`) |
| Idempotent replay | idempotency test (double-run hash) |
| Least privilege | policy scan + grant snapshot test |
| Determinism | snapshot + double-run equality |

---

## 8. Closing notes

The test strategy is the mechanism that turns architecture claims into verified facts. In a finance
platform, the most valuable tests are the ones that prove **you cannot silently serve a wrong number, leak
PII, or overspend** — everything else supports those. When a reviewer asks "how do you know it works?",
the answer is a named test and its evidence, not an opinion.

---

*End of Test Strategy.*