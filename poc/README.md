# poc — lvops (Fabric landing + CI/CD slice)

Reference implementation of the **Fabric landing slice** of `../docs/dataops-poc/SPEC.md`:
deterministic landing into a bronze lakehouse table, idempotent Delta-like writes, Fabric item
templates + validation, and the CI/CD wiring for Fabric.

## Quickstart (offline, stdlib only)

Run from this folder (`poc/`):

```powershell
cd poc
python -m lvops up         # init dev/stg/prod runtime + export Fabric templates
python -m lvops demo       # land 120 synthetic loans into local bronze (idempotent by _batch_id)
python -m lvops health     # profile, degraded adapters, bronze row counts
python -m lvops fabric export          # (re)write paste-into-Fabric templates
python -m lvops fabric validate        # validate Fabric workspace folders (if present)
python -m lvops ci simulate lint
python -m lvops ci simulate test
python -m lvops ci simulate validate
```

`down` removes the runtime state under `poc/.lvops/` (gitignored).

## Layout

```
poc/
├─ lvops/                 Python package (config, state, lake, landing, fabric, cli)
├─ tests/                 offline unit tests (deterministic landing, idempotency, Fabric validator)
├─ scripts/               optional live Fabric scripts (REST via az, fabric-cicd deploy)
├─ fabric/
│  ├─ templates/          nb_land_loans.py + pl_land_loans.template.json (paste into Fabric UI)
│  └─ workspaces/         Fabric Git integration target folders (ws-lv-dev/test/prod)
├─ .lvops/                runtime state (gitignored)
└─ pyproject.toml
```

## Fabric CI/CD

See **`../docs/dataops-poc/FABRIC_CICD_POC.md`** for the end-to-end runbook:
create `lh_bronze` / `nb_land_loans` / `pl_land_loans`, connect `ws-lv-dev` to GitHub (Git
integration), prove CI with a PR, promote via a deployment pipeline, and optionally automate CD with
`fabric-cicd`.

## Notes

- The reference profile is **deliberately profile-based**: `lvops health` reports `degraded` adapters
  (`terraform`, `az`, `fabric-cicd`) and still works offline. Env vars can point it at Fabric workspaces
  (`LVOPS_FABRIC_WS_DEV`, `LVOPS_FABRIC_WS_TEST`, `LVOPS_FABRIC_WS_PROD`).
- Landing rows are deterministic (seed 42); the batch id is
  `7099223764324d78` for `bc-api|loans|2026-12-16|42`, matching the notebook template.
