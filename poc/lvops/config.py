"""Configuration for lvops: paths, environments, seeds and Fabric integration defaults."""
from __future__ import annotations

import os
from pathlib import Path

# repo/poc/lvops/config.py -> parents: [0]=lvops, [1]=poc, [2]=repo root
POC_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = POC_ROOT.parent

STATE_DIR = POC_ROOT / ".lvops"
ENVS = ("dev", "stg", "prod")

# Deterministic synthetic data
SEED = 42
N_BORROWERS = 40
N_LOANS = 120
N_GL_ENTRIES = 400
N_SERVICING_EVENTS = 180

# DQ thresholds (zero for key/FK; bounded for soft rules)
ALLOWED_ORPHAN_FK = 0

# --- Fabric integration (override with env vars) ---------------------------------------
# Source workspace shared by the tech lead (CI&T DAX tenant). Used only as a default so
# the preflight script can show what it is pointed at; the PoC uses its own workspaces.
FABRIC_TENANT_ID = os.environ.get(
    "LVOPS_FABRIC_TENANT_ID", "5934cfcf-cf05-48be-b633-aa2f139333f2"
)
FABRIC_SOURCE_WORKSPACE_ID = os.environ.get(
    "LVOPS_FABRIC_SOURCE_WORKSPACE_ID", "034c3474-e099-4915-ab2e-6adb995fbefa"
)
FABRIC_SOURCE_WORKSPACE_NAME = os.environ.get(
    "LVOPS_FABRIC_SOURCE_WORKSPACE_NAME", "Data Practice"
)
# Workspaces used by the CI/CD PoC (create these in the tenant; set ids via env/secrets).
FABRIC_ENV_WORKSPACES = {
    "dev": os.environ.get("LVOPS_FABRIC_WS_DEV", ""),
    "test": os.environ.get("LVOPS_FABRIC_WS_TEST", ""),
    "prod": os.environ.get("LVOPS_FABRIC_WS_PROD", ""),
}

# Fabric REST base (used by optional live scripts)
FABRIC_API_BASE = "https://api.fabric.microsoft.com/v1"

# Item names used by the landing PoC (single source of truth)
FABRIC_ITEMS = {
    "lakehouse": "lh_bronze",
    "notebook": "nb_land_loans",
    "pipeline": "pl_land_loans",
}
FABRIC_LANDING_TABLE = "bronze_loans"


def env_dir(env: str) -> Path:
    """Runtime directory for one environment (reference profile)."""
    return STATE_DIR / env


def lakehouse_dir(env: str, layer: str = "bronze") -> Path:
    """OneLake-style lakehouse path for an environment/layer."""
    return env_dir(env) / "lakehouse" / f"lh_{layer}" / "Tables"
