"""Fabric landing bundle: templates, workspace folder validation and status.

The managed-cloud profile uses Fabric Git integration (workspace -> repo folder) as the
source of truth for item definitions (`.platform` v2 + item content files). These helpers
emit the copy-paste templates used to create items in the Fabric UI, and validate a
Fabric-connected workspace folder in CI.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .config import FABRIC_ENV_WORKSPACES, FABRIC_ITEMS, POC_ROOT

TEMPLATES_DIR = POC_ROOT / "fabric" / "templates"
WORKSPACES_DIR = POC_ROOT / "fabric" / "workspaces"

# Folders Fabric writes for a workspace connected to Git: "<name>.<Type>"
SUPPORTED_TYPES = {"Lakehouse", "Notebook", "DataPipeline", "Environment", "Warehouse"}
REQUIRED_CONTENT = {
    "Notebook": "notebook-content.py",
    "DataPipeline": "pipeline-content.json",
}
GUID_RE = re.compile(r"^[0-9a-fA-F-]{36}$")

# --- Templates (plain, paste-into-Fabric content) --------------------------------------

NOTEBOOK_TEMPLATE = '''# Fabric notebook — nb_land_loans (landing -> bronze)
# Attach lakehouse: lh_bronze (default lakehouse), runtime: default PySpark.
# Landing is deterministic and idempotent by _batch_id.

from datetime import date, timedelta
import hashlib
import random

WATERMARK = "2026-12-16"
BATCH_ID = hashlib.sha256(f"bc-api|loans|{WATERMARK}|42".encode()).hexdigest()[:16]

TARGET_TABLE = "bronze_loans"
N_LOANS = 120
N_BORROWERS = 40
PRODUCTS = ["FIXED_30", "FIXED_15", "ARM_5_1", "FHA_30", "VA_30"]
STATUSES = ["CURRENT", "CURRENT", "CURRENT", "DELINQUENT", "PAID_OFF", "CHARGED_OFF"]
REGIONS = ["WEST", "EAST", "CENTRAL"]

rnd = random.Random(42)
base = date(2026, 1, 1)
rows = []
for i in range(1, N_LOANS + 1):
    orig = base + timedelta(days=rnd.randint(0, 330))
    rows.append({
        "loan_id": f"L-{i:05d}",
        "borrower_id": f"B-{rnd.randint(1, N_BORROWERS):04d}",
        "branch_code": f"BR-{rnd.randint(1, 12):02d}",
        "product": rnd.choice(PRODUCTS),
        "principal": round(rnd.uniform(50000, 600000), 2),
        "rate": round(rnd.uniform(3.0, 7.5), 3),
        "origination_date": orig.isoformat(),
        "status": rnd.choice(STATUSES),
        "region": rnd.choice(REGIONS),
        "_ingest_ts": f"{WATERMARK}T00:00:00Z",
        "_batch_id": BATCH_ID,
        "_source": "bc-api:/loans",
    })

df = spark.createDataFrame(rows)
(df.write.format("delta").mode("overwrite").option("overwriteSchema", "true")
   .saveAsTable(TARGET_TABLE))

print(f"landed {len(rows)} rows into {TARGET_TABLE} (batch {BATCH_ID})")
display(spark.table(TARGET_TABLE).limit(10))
'''

PIPELINE_TEMPLATE = {
    "name": "pl_land_loans",
    "properties": {
        "description": "Land Business Central loans into lh_bronze (pl_land_loans)",
        "activities": [
            {
                "name": "Notebook_LandLoans",
                "type": "TridentNotebook",
                "dependsOn": [],
                "policy": {"timeout": "0:30:00", "retry": 1, "retryIntervalInSeconds": 30},
                "typeProperties": {
                    "notebookId": "<nb_land_loans item id>",
                    "workspaceId": "<target workspace id>",
                    "parameters": {"env": "@pipeline().parameters.env"},
                },
            }
        ],
        "parameters": {"env": {"type": "String", "defaultValue": "dev"}},
    },
}


def template_paths() -> tuple[Path, Path]:
    return TEMPLATES_DIR / "nb_land_loans.py", TEMPLATES_DIR / "pl_land_loans.template.json"


def export_templates() -> dict:
    """Write the copy-paste templates into poc/fabric/templates/."""
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    nb, pl = template_paths()
    nb.write_text(NOTEBOOK_TEMPLATE, encoding="utf-8", newline="\n")
    pl.write_text(json.dumps(PIPELINE_TEMPLATE, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"notebook": str(nb), "pipeline": str(pl), "items": dict(FABRIC_ITEMS)}


# --- Validation of a Fabric Git-connected workspace folder -----------------------------
def _platform_errors(item_dir: Path) -> list[str]:
    errs: list[str] = []
    p = item_dir / ".platform"
    if not p.exists():
        return [f"{item_dir.name}: missing .platform"]
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        return [f"{item_dir.name}: .platform is not valid JSON ({e})"]
    md = data.get("metadata", {})
    cfg = data.get("config", {})
    if not md.get("type"):
        errs.append(f"{item_dir.name}: metadata.type missing")
    if not md.get("displayName"):
        errs.append(f"{item_dir.name}: metadata.displayName missing")
    lid = cfg.get("logicalId", "")
    if not lid or not GUID_RE.match(str(lid)):
        errs.append(f"{item_dir.name}: config.logicalId must be a GUID")
    return errs


def validate_workspace_folder(path: Path) -> dict:
    """Validate one Fabric Git workspace folder (or a directory of item folders)."""
    path = Path(path)
    issues: list[str] = []
    items: list[str] = []
    if not path.exists():
        return {"path": str(path), "exists": False, "items": [], "issues": [f"path not found: {path}"]}
    for child in sorted(p for p in path.iterdir() if p.is_dir()):
        if "." not in child.name:
            continue
        _name, _, typ = child.name.rpartition(".")
        if typ not in SUPPORTED_TYPES:
            continue
        items.append(child.name)
        issues += _platform_errors(child)
        req = REQUIRED_CONTENT.get(typ)
        if req and not (child / req).exists():
            issues.append(f"{child.name}: missing required content file {req}")
        if typ == "DataPipeline" and (child / "pipeline-content.json").exists():
            try:
                json.loads((child / "pipeline-content.json").read_text(encoding="utf-8"))
            except Exception as e:  # noqa: BLE001
                issues.append(f"{child.name}: pipeline-content.json invalid JSON ({e})")
    return {"path": str(path), "exists": True, "items": items, "issues": issues}


def workspace_folders() -> dict[str, Path]:
    return {
        "dev": WORKSPACES_DIR / "ws-lv-dev",
        "test": WORKSPACES_DIR / "ws-lv-test",
        "prod": WORKSPACES_DIR / "ws-lv-prod",
    }


def status() -> dict:
    folders = workspace_folders()
    return {
        "templates_dir": str(TEMPLATES_DIR),
        "workspace_folders": {k: str(v) for k, v in folders.items()},
        "workspace_ids": dict(FABRIC_ENV_WORKSPACES),
        "items": dict(FABRIC_ITEMS),
    }
