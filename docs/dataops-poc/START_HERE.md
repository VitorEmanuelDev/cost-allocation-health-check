# START HERE — current state & next steps

> One-page recap of what exists and what you need to do next. No need to scroll chat history.

## Branch / commits

- Branch: `spec/dataops-platform-poc` (pushed to GitHub)
- Commits (newest first):
  - `a916406` — Fabric landing slice + CI/CD (`poc/lvops`, scripts, workflows, runbook)
  - `3a1fdb2` — architecture white paper + system design documentation set
  - `cb2d25a` — the spec (`docs/dataops-poc/SPEC.md`)

GitHub:
- Branch: https://github.com/VitorEmanuelDev/cost-allocation-health-check/tree/spec/dataops-platform-poc
- Open PR: https://github.com/VitorEmanuelDev/cost-allocation-health-check/pull/new/spec/dataops-platform-poc
- Last CI run (green): https://github.com/VitorEmanuelDev/cost-allocation-health-check/actions/runs/50144560080

## What exists in the repo

| Path | What it is |
|---|---|
| `docs/dataops-poc/SPEC.md` | The spec (normative requirements) |
| `docs/dataops-poc/README.md` | Documentation index |
| `docs/dataops-poc/whitepaper.md`, `architecture.md`, `data-architecture.md`, `security-architecture.md`, `operations.md`, `decisions.md`, `quality-attributes.md`, `risk-register.md`, `test-strategy.md`, `glossary.md`, `meeting-talking-points.md` | Architecture/design study set |
| **`docs/dataops-poc/FABRIC_CICD_POC.md`** | **Runbook for the Fabric CI/CD demo (follow this)** |
| `poc/lvops/` | Offline reference implementation (`up`, `demo`, `health`, `fabric`, `ci`) |
| `poc/fabric/templates/nb_land_loans.py` | PySpark landing notebook (paste into Fabric) |
| `poc/fabric/templates/pl_land_loans.template.json` | Reference pipeline shape |
| `poc/fabric/workspaces/ws-lv-{dev,test,prod}/` | Folders Fabric Git integration will own |
| `poc/scripts/fabric_preflight.py`, `fabric_run_landing.py`, `fabric_deploy.py` | Optional live Fabric REST / fabric-cicd scripts |
| `.github/workflows/fabric-ci.yml` | CI checks on PR/push (no credentials) |
| `.github/workflows/fabric-deploy.yml` | Manual, environment-gated CD with `fabric-cicd` |

## Prove it offline (2 minutes)

```powershell
cd poc
python -m lvops up
python -m lvops demo      # 120 rows -> local bronze (Delta-like)
python -m lvops demo      # idempotent: skipped, total stays 120
python -m lvops health
python -m lvops ci simulate test
```

Verified: 7/7 tests pass, lint OK, `ci simulate validate` OK.

## What you must do in Fabric (I cannot access it)

Your profile shows **Conta gratuita** → Fabric items need a **capacity**.

1. **Capacity check:** `Data Practice → Configurações do workspace` → is it on a Fabric capacity?
   If not: **Iniciar avaliação** (60-day trial), or ask the tech lead to make you **Admin** on a
   capacity-backed workspace.
2. **Create workspaces** `ws-lv-dev`, `ws-lv-test`, `ws-lv-prod` on that capacity.
3. **Create items in `ws-lv-dev`:**
   - Lakehouse `lh_bronze`
   - Notebook `nb_land_loans` → default lakehouse `lh_bronze` → paste `poc/fabric/templates/nb_land_loans.py` → Run all (expect 120 rows in `bronze_loans`)
   - Data pipeline `pl_land_loans` → Notebook activity → select `nb_land_loans` → Save
4. **Connect Git:** Workspace settings → Git integration → GitHub → repo
   `VitorEmanuelDev/cost-allocation-health-check`, branch `spec/dataops-platform-poc`,
   folder `/poc/fabric/workspaces/ws-lv-dev` → **Commit all**.
5. **Prove CI:** branch → edit `N_LOANS` in `notebook-content.py` → PR (Actions `fabric-ci`) →
   merge → Fabric **Update all**.
6. **Prove CD:** deployment pipeline `dp-lv-landing`: Dev=`ws-lv-dev`, Test=`ws-lv-test`,
   Prod=`ws-lv-prod` → Compare → Deploy → run `pl_land_loans` in Test → verify rows.

Full detail, demo script, troubleshooting: `docs/dataops-poc/FABRIC_CICD_POC.md`.

## Tenant / workspace facts (from your Fabric URL)

- Tenant id: `5934cfcf-cf05-48be-b633-aa2f139333f2` (CI&T Software S/A)
- Shared workspace: `Data Practice` — id `034c3474-e099-4915-ab2e-6adb995fbefa`
- URL `subfolderId=240646` is the `GuildMortgage` folder inside that workspace

## Notes

- Fabric writes item serialization (`.platform`, `notebook-content.py`, `pipeline-content.json`) when you
  connect + commit; do not hand-edit `.platform` / `logicalId`.
- `.gitkeep` in the workspace folders is harmless.
- Automated GitHub→Fabric CD needs a service principal + tenant setting *Allow service principals to use
  Fabric APIs*; the deployment-pipeline path needs neither.
- Live scripts need Azure CLI (`az login --tenant 5934cfcf-…`) or `FABRIC_TOKEN`.
