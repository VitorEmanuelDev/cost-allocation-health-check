# Fabric CI/CD POC — Landing Data with Git Integration + Deployment Pipelines

| | |
|---|---|
| Document type | Implementation runbook / demo script |
| Scope | Apply the Fabric slice of `SPEC.md`: version landing items in Git (CI) and promote them across workspaces (CD), then land data into a bronze lakehouse |
| Status | Ready to run |

This runbook turns the **Fabric landing slice** into a live, demoable POC in your tenant. It uses
**Fabric Git integration** as the CI backbone (workspace ↔ GitHub, item definitions as code) and
**deployment pipelines** as the CD path (Dev → Test → Prod), plus an optional **GitHub Actions**
deployment with `fabric-cicd` for teams that want fully automated CD.

---

## 1. What the POC demonstrates

```
  you edit / PR                GitHub Actions (CI)                 Fabric
 ┌───────────────┐   push   ┌──────────────────────┐   sync   ┌──────────────────────────┐
 │ notebook /    │────────► │ fabric-ci.yml        │◄────────►│ ws-lv-dev (Git connected)│
 │ pipeline code │          │ lint · test · validate│  commit  │  lh_bronze                │
 └───────────────┘          └──────────────────────┘          │  nb_land_loans           │
                                                               │  pl_land_loans           │
                                                               └───────────┬──────────────┘
                                                                           │ deployment pipeline
                                                                           ▼ (CD)
                                                        ws-lv-test ──► ws-lv-prod
                                                        (run landing → bronze_loans = 120 rows)
```

**CI** = versioned item definitions + PR checks (`fabric-ci.yml` runs lint, unit tests, Fabric folder
validation).
**CD** = promotion of the same items to Test/Prod via a Fabric **deployment pipeline** (no SPN needed),
or via GitHub Actions `fabric-deploy.yml` + `fabric-cicd` (needs a service principal).
**Landing** = `pl_land_loans` runs `nb_land_loans`, which writes deterministic loan rows to
`lh_bronze.bronze_loans` (idempotent by `_batch_id`).

---

## 2. Your Fabric context (from the shared URL)

| Item | Value |
|---|---|
| Tenant id | `5934cfcf-cf05-48be-b633-aa2f139333f2` (CI&T Software S/A) |
| Shared workspace id | `034c3474-e099-4915-ab2e-6adb995fbefa` |
| Shared workspace | **Data Practice** (CI&T DAX) |
| Subfolder in the URL | `240646` (the `GuildMortgage` folder inside the workspace) |
| Your account | `vitorl@ciandt.com` — profile shows **Conta gratuita** |

### 2.1 Two things to check before you start

1. **Capacity.** Fabric items (Lakehouse/Notebook/Pipeline) need a workspace backed by a Fabric
   capacity. Open **Data Practice → Configurações do workspace (Workspace settings)** and check the
   license/capacity info.
   - If the workspace already shows a Fabric capacity and you have **Admin** (or Contributor) on it,
     you can create items there.
   - If not, click **Iniciar avaliação (Start trial)** in your profile menu (60-day Fabric trial) and
     create the PoC workspaces on the trial capacity. If the trial is blocked by tenant settings, ask
     your tech lead to add you to a capacity-backed workspace as **Admin**.
2. **Role for Git integration.** Connecting a workspace to Git requires **Workspace Admin**. If you
   are only Contributor on `Data Practice`, create your own workspace (`ws-lv-dev`) and be its Admin,
   or ask the owner to make you Admin.

> **Recommendation for this PoC:** create **three dedicated workspaces** — `ws-lv-dev`, `ws-lv-test`,
> `ws-lv-prod` — on the same Fabric capacity. Deployment pipelines promote between *different*
> workspaces, so separate workspaces are required for a clean CD demo. You can still use the Data
> Practice workspace for a first smoke test.

---

## 3. Prerequisites checklist

- [ ] Fabric capacity available to your workspaces (trial or shared capacity).
- [ ] You are **Admin** on `ws-lv-dev`, `ws-lv-test`, `ws-lv-prod` (or on the workspace you use).
- [ ] Tenant setting **Git integration** is enabled (Admin portal → Tenant settings). If disabled, ask
      the Fabric admin.
- [ ] You can access the GitHub repo `VitorEmanuelDev/cost-allocation-health-check` (branch used for
      the POC) — or fork/point to a repo you control.
- [ ] For the optional automated CD: tenant setting **Allow service principals to use Fabric APIs** is
      enabled and you can create an Entra app registration (or ask the admin); otherwise use the
      deployment pipeline CD path.
- [ ] Locally: Python 3.12 and Git (both already present). Optional live scripts use Azure CLI
      (`winget install Microsoft.AzureCLI`) for a Fabric token.

---

## 4. Step 0 — Run the reference profile locally (2 min)

```
cd poc
python -m lvops up        # initialises dev/stg/prod runtime + exports Fabric templates
python -m lvops demo      # lands 120 synthetic loans into the local bronze Delta-like table
python -m lvops demo      # run again: idempotent (skipped, rows_total stays 120)
python -m lvops health    # shows bronze_loans_rows = 120
python -m lvops ci simulate test
```

`up` writes the copy-paste templates to:
- `poc/fabric/templates/nb_land_loans.py` — the PySpark landing notebook.
- `poc/fabric/templates/pl_land_loans.template.json` — reference shape for the pipeline activity.

This proves the landing logic offline before touching Fabric.

---

## 5. Step 1 — Create the workspaces

In Fabric (left nav → **Workspaces / Workspaces**):

1. **New workspace** → name `ws-lv-dev`.
2. Expand **Advanced / Avançado** → assign the **capacity** (the Fabric trial capacity or the CI&T
   capacity the tech lead provided).
3. Repeat for `ws-lv-test` and `ws-lv-prod` (all on the same capacity).
4. Add yourself as **Admin** (you are the creator, so you already are).

> If you cannot create workspaces, use `Data Practice` as the **dev** workspace and ask the tech lead
> to create at least one `ws-lv-test` workspace on the same capacity for the promotion demo.

---

## 6. Step 2 — Create the landing items in `ws-lv-dev`

Open `ws-lv-dev` and use **+ Novo item (New item)**.

### 6.1 Lakehouse — `lh_bronze`

- **+ Novo item → Lakehouse**, name `lh_bronze`, create.
- This is the bronze lakehouse. Fabric creates the OneLake storage, a default schema, and a SQL
  endpoint automatically.

### 6.2 Notebook — `nb_land_loans`

- **+ Novo item → Notebook**, name `nb_land_loans`.
- In the notebook's left pane, open **Lakehouses**, add **`lh_bronze`** and click **Set as default**
  (this attaches the lakehouse so `saveAsTable` writes into it).
- Paste the entire content of `poc/fabric/templates/nb_land_loans.py` into the first code cell.
- Click **Run all (Executar tudo)**.
- Expected output: `landed 120 rows into bronze_loans (batch 7099223764324d78)` and a preview of 10
  rows.
- Open `lh_bronze` → refresh → you should see the table **`bronze_loans`** (Delta) with 120 rows.

### 6.3 Data pipeline — `pl_land_loans`

- **+ Novo item → Data pipeline / Pipeline de dados**, name `pl_land_loans`.
- **Add activity (Adicionar atividade) → Notebook**.
  - Name: `Notebook_LandLoans`.
  - Notebook: select `nb_land_loans` from `ws-lv-dev`.
  - (Optional) add a parameter `env = dev`.
- **Save**. You can click **Run** to confirm the pipeline runs the notebook.

> Optional pipeline JSON shape (for reference only — the UI builds the real definition):
> `poc/fabric/templates/pl_land_loans.template.json`.

---

## 7. Step 3 — Connect `ws-lv-dev` to GitHub (the CI backbone)

Fabric Git integration stores each item as files in the repo, so every change is versioned and can be
reviewed in a PR.

1. In `ws-lv-dev` → **Configurações do workspace (Workspace settings)** → **Git integration**.
2. **Connect** → choose **GitHub** → sign in/authorize.
3. Repository: `VitorEmanuelDev/cost-allocation-health-check`.
4. Branch: `spec/dataops-platform-poc` (or create a dedicated branch `fabric/poc` first and use it).
5. Folder: `/poc/fabric/workspaces/ws-lv-dev` — the folder Fabric will own for this workspace.
6. Connect. Open **Source control (Controle de código-fonte)** in the workspace and **Commit / Commit
   all** the three items with a message like `feat(fabric): landing items lh_bronze nb_land_loans
   pl_land_loans`.

Verify in GitHub that the folder now contains Fabric's **own** serialization:

```
poc/fabric/workspaces/ws-lv-dev/
├─ lh_bronze.Lakehouse/                 (.platform, ... )
├─ nb_land_loans.Notebook/             (.platform, notebook-content.py, ...)
└─ pl_land_loans.DataPipeline/         (.platform, pipeline-content.json)
```

> These files are written by Fabric, so the `.platform` / `notebook-content.py` / `pipeline-content.json`
> formats are guaranteed correct. **Do not hand-edit `.platform` or `logicalId`** — Fabric needs them.

---

## 8. Step 4 — Prove CI with a pull request

The workspace is now Git-connected, so a change flows: **branch → PR → checks → merge → sync**.

1. Create a branch from the Git-connected branch, e.g. `feature/landing-watermark`.
2. Edit `poc/fabric/workspaces/ws-lv-dev/nb_land_loans.Notebook/notebook-content.py` — for example
   change `N_LOANS = 120` to `N_LOANS = 150` (or change `WATERMARK`). This is a real change to a
   Fabric item definition.
3. Commit and push, open a **pull request**.
4. GitHub Actions **`fabric-ci`** runs on the PR:
   - `python -m lvops ci simulate lint` — compiles the `lvops` package.
   - `python -m lvops ci simulate test` — 7 offline unit tests (landing determinism, Delta-like
     idempotency, Fabric validator).
   - `python -m lvops ci simulate validate` — validates every Fabric workspace folder that exists
     (`.platform` schema, `logicalId` GUID, required content files, `pipeline-content.json` JSON).
5. Merge the PR.
6. In Fabric `ws-lv-dev` → **Source control → Update all** (pull the merged change). The notebook now
   shows the new value; run it and `bronze_loans` reflects `N_LOANS`.

> **What CI proves here:** item definitions are versioned, reviewable and validated before they reach a
> workspace — and no credentials are needed for the checks.

---

## 9. Step 5 — Prove CD with a deployment pipeline (no service principal needed)

Promote the same items from Dev to Test and Prod.

1. Confirm `ws-lv-test` and `ws-lv-prod` exist on the same capacity (Step 1).
2. In Fabric left nav → **Deployment pipelines** → **New pipeline** → name `dp-lv-landing`.
   Keep the three stages **Development / Test / Production**.
3. Assign workspaces:
   - **Development** → `ws-lv-dev`
   - **Test** → `ws-lv-test`
   - **Production** → `ws-lv-prod`
   (A workspace belongs to only one stage of a deployment pipeline.)
4. In the **Test** stage, click **Compare / View changes** (or the badge). You should see the three
   items: `lh_bronze` (Lakehouse), `nb_land_loans` (Notebook), `pl_land_loans` (Data Pipeline).
5. Select all three and **Deploy**. Fabric copies them to `ws-lv-test`.
6. **Notebook ↔ lakehouse binding:** Fabric auto-binds the notebook to the corresponding lakehouse via
   logicalId when they are deployed together. If `nb_land_loans` in Test is not bound, open the Test
   stage → **Deployment rules** on `nb_land_loans` → **Default lakehouse** → *Other* → choose the
   `lh_bronze` lakehouse in `ws-lv-test` (the pane asks for lakehouse id/name/workspace id; the lakehouse
   id is in the item URL).
7. Open `ws-lv-test` → run `pl_land_loans` (or `nb_land_loans`). Verify `lh_bronze.bronze_loans` has
   120 (or 150) rows.
8. Repeat **Compare → Deploy** from Test to Production to promote to `ws-lv-prod`.

> **What CD proves here:** the same reviewed items are promoted across environments with an explicit
> diff and a recorded deployment history — the Fabric-native CD path.

---

## 10. Step 6 — (Optional) Automated CD from GitHub Actions with `fabric-cicd`

Use this when you want the deployment triggered by GitHub instead of a manual pipeline. It needs a
**service principal** (SPN); if you cannot create one, keep the deployment-pipeline path above.

1. **Create the SPN** (Entra ID → App registrations → New registration, e.g. `sp-lv-fabric-deploy`) and a
   client secret.
2. **Give it Fabric access:** in `ws-lv-test` (and `ws-lv-prod`) → **Manage access** → **Add people or
   groups** → search the SPN → role **Admin** (or Member for deploy-only).
3. **Enable the tenant setting** *Allow service principals to use Fabric APIs* (Fabric admin portal →
   Tenant settings → Developer settings). Without it the SPN calls return 401/403.
4. **Configure GitHub:**
   - Settings → **Environments** → create `test` and `prod`; add **required reviewers** (approval gate).
   - Settings → **Secrets and variables** → Actions → add `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`,
     `AZURE_CLIENT_SECRET` (scoped to the environments).
5. Run the workflow **`fabric-deploy`** (Actions → Run workflow) with:
   - `environment` = `test`
   - `workspace_id` = the GUID of `ws-lv-test`
   It installs `fabric-cicd`, then runs
   `python poc/scripts/fabric_deploy.py --workspace-id … --environment test --repo-dir poc/fabric/workspaces/ws-lv-dev`.
   Approve the environment gate and watch items publish.
6. Promote to prod the same way once Test is validated.

`fabric-cicd` deploys the item folders that Fabric committed in Step 3 (`<name>.Notebook`,
`<name>.DataPipeline`, `<name>.Lakehouse`, …) into the target workspace using the Fabric REST APIs as
the SPN.

> **OIDC alternative:** instead of a client secret, use `azure/login@v2` with GitHub OIDC federated
> credentials and `AzureCliCredential` in `fabric_deploy.py` (the script already falls back to
> `AzureCliCredential` when no client-secret env vars are set).

---

## 11. Step 7 — Run and verify landing via the Fabric REST API (optional)

A token lets you check the workspace and trigger the landing pipeline from the terminal.

```powershell
# one-time: install Azure CLI and sign in to the CI&T tenant
winget install Microsoft.AzureCLI
az login --tenant 5934cfcf-cf05-48be-b633-aa2f139333f2

# preflight: what can this identity see?
python poc\scripts\fabric_preflight.py --workspace-id <ws-lv-dev GUID>

# trigger pl_land_loans on demand and poll until it completes
python poc\scripts\fabric_run_landing.py --workspace-id <ws-lv-dev GUID> --pipeline-name pl_land_loans
```

- The scripts request a token for `https://api.fabric.microsoft.com` via
  `az account get-access-token`. Alternatively set `FABRIC_TOKEN` in the environment.
- `fabric_run_landing.py` finds `pl_land_loans`, calls
  `POST /v1/workspaces/{ws}/items/{id}/jobs/instances?jobType=Pipeline`, then polls the job instance
  until `Completed`/`Failed`.
- Verify the result in the lakehouse: `bronze_loans` should have 120 rows (150 after the Step 4 PR),
  with `_batch_id` populated and no duplicates when re-run.

---

## 12. Demo script (10–12 minutes, for the tech lead)

| # | Show | Say |
|---|---|---|
| 1 | `python -m lvops demo` twice | "Landing is deterministic and **idempotent** — second run skips the same batch (`_batch_id`)." |
| 2 | Fabric `ws-lv-dev` → `lh_bronze.bronze_loans` | "The same landing code writes Delta into the lakehouse; 120 rows." |
| 3 | Workspace → **Source control** | "Every Fabric item is versioned in Git — `.platform`, `notebook-content.py`, `pipeline-content.json`." |
| 4 | GitHub PR on the notebook → Actions `fabric-ci` | "CI validates item definitions offline: lint, tests, `.platform`/content validation — no credentials." |
| 5 | Merge → Fabric **Update all** | "Change flows from code review into the workspace." |
| 6 | Deployment pipeline `dp-lv-landing` compare + deploy Dev→Test | "CD promotes the reviewed items across workspaces with an explicit diff." |
| 7 | Run `pl_land_loans` in Test → lakehouse rows | "Same pipeline runs in Test against its own lakehouse." |
| 8 | (if enabled) `fabric-deploy` workflow + environment approval | "Optional fully automated CD with `fabric-cicd`, gated by GitHub Environments." |
| 9 | `fabric_preflight.py` / `fabric_run_landing.py` output | "Operable via Fabric REST API — workspace/items/job status are scriptable." |

**One-sentence close:** "Git integration is the CI source of truth for Fabric items, deployment pipelines
(or `fabric-cicd`) are the CD path, and the landing pipeline runs the same way in every workspace."

---

## 13. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| "Can't create items / no capacity" | Workspace has no Fabric capacity | Start the trial or ask the admin to assign the capacity to the workspace |
| Git integration option greyed out | Not Workspace **Admin**, or tenant setting **Git integration** disabled | Ask owner to grant Admin; ask Fabric admin to enable the tenant setting |
| Cannot connect personal GitHub repo | Tenant restricts GitHub / OAuth | Use Azure DevOps (also supported) or a repo approved by the tenant admin |
| `az` returns 401 for Fabric | Token requested for wrong resource or no login | `az login --tenant 5934…`; the scripts request `https://api.fabric.microsoft.com` |
| `fabric-deploy` fails 401/403 | SPN not in workspace or tenant setting **Allow service principals to use Fabric APIs** off | Add SPN as Admin/Member on the workspace; enable the tenant setting |
| Notebook not bound to lakehouse after CD | Default lakehouse not carried to the stage | Set a **Default lakehouse** deployment rule on the target stage for `nb_land_loans` |
| `pl_land_loans` run fails | Notebook/lakehouse missing in the stage or notebook errored | Open the pipeline run, inspect the notebook activity error; verify `lh_bronze` exists in that workspace |
| Deployment pipeline can't assign workspace | Workspace already assigned to another pipeline stage | Use a unique workspace per stage |
| `.gitkeep` appears in the Fabric source-control panel | Placeholder file in the connected folder | Harmless — ignore it, or remove it after Fabric has created item folders |
| Items missing in repo after connect | Not committed yet | Source control → **Commit all** |

---

## 14. What is proven offline vs live

| Capability | Offline (`poc/lvops`, reference profile) | Live Fabric |
|---|---|---|
| Deterministic landing + idempotent append | ✅ `lvops demo` + tests | ✅ notebook / pipeline (Delta) |
| Item-definition validation (`.platform`, content) | ✅ `lvops fabric validate` / CI | ✅ enforced by Fabric sync |
| CI on PRs | ✅ GitHub Actions `fabric-ci` | ➕ Fabric sync on merge |
| CD promotion | ➕ (artifact/plan semantics) | ✅ deployment pipeline + `fabric-cicd` |
| Masking/roles/cost guardrails (full `SPEC.md`) | ✅ reference profile | Later: full platform scope |

---

## 15. Cleanup

- Delete the deployment pipeline `dp-lv-landing` (or leave it for reuse).
- Delete `ws-lv-test` / `ws-lv-prod` if you do not need them (keep `ws-lv-dev` for the demo).
- Remove the `fabric-deploy` service principal and its secrets when done (or rotate the secret).
- Disconnect Git integration only if you no longer want the workspace versioned.

---

## 16. References

- Fabric Git integration source format (`.platform` v2, item folders): `docs/dataops-poc/SPEC.md` §11
  and Microsoft Learn *Git integration source code format*.
- Deployment pipelines (stages, rules, supported items): Microsoft Learn *Introduction to deployment
  pipelines*; notebook deployment rules are configured on the **target** stage.
- `fabric-cicd` (Python deploy library): `microsoft/fabric-cicd` docs — requires a `TokenCredential`,
  deploys from a Fabric Git-serialized directory (`<name>.<Type>`).
- Local reference implementation of the spec: `poc/lvops`, tests in `poc/tests`.

---

*End of Fabric CI/CD POC runbook.*