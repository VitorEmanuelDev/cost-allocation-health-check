"""Deterministic synthetic source data and the landing step (bronze).

Mirrors ``pl_land_loans`` / ``nb_land_loans`` in the managed Fabric profile: extract loans
from the (mock) Business Central API and append them to the bronze lakehouse table.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from . import lake, state
from .config import (
    FABRIC_LANDING_TABLE,
    N_BORROWERS,
    N_LOANS,
    SEED,
    env_dir,
    lakehouse_dir,
)

PRODUCTS = ["FIXED_30", "FIXED_15", "ARM_5_1", "FHA_30", "VA_30"]
STATUSES = ["CURRENT", "CURRENT", "CURRENT", "DELINQUENT", "PAID_OFF", "CHARGED_OFF"]
REGIONS = ["WEST", "EAST", "CENTRAL"]

LOAN_SCHEMA = {
    "loan_id": "string",
    "borrower_id": "string",
    "branch_code": "string",
    "product": "string",
    "principal": "decimal(18,2)",
    "rate": "decimal(6,3)",
    "origination_date": "string",
    "status": "string",
    "region": "string",
    "_ingest_ts": "string",
    "_batch_id": "string",
    "_source": "string",
}

WATERMARK = "2026-12-16"


def generate_loans(n: int = N_LOANS, seed: int = SEED, watermark: str = WATERMARK) -> list[dict]:
    """Deterministic loan records (same seed => byte-identical output)."""
    rnd = random.Random(seed)
    base = date(2026, 1, 1)
    rows: list[dict] = []
    for i in range(1, n + 1):
        orig = base + timedelta(days=rnd.randint(0, 330))
        rows.append(
            {
                "loan_id": f"L-{i:05d}",
                "borrower_id": f"B-{rnd.randint(1, N_BORROWERS):04d}",
                "branch_code": f"BR-{rnd.randint(1, 12):02d}",
                "product": rnd.choice(PRODUCTS),
                "principal": round(rnd.uniform(50_000, 600_000), 2),
                "rate": round(rnd.uniform(3.0, 7.5), 3),
                "origination_date": orig.isoformat(),
                "status": rnd.choice(STATUSES),
                "region": rnd.choice(REGIONS),
                "_ingest_ts": f"{watermark}T00:00:00Z",
                "_source": "bc-api:/loans",
            }
        )
    return rows


def generate_borrowers(n: int = N_BORROWERS, seed: int = SEED) -> list[dict]:
    """Borrower records (PII). PII is tokenised in the silver layer (managed profile)."""
    rnd = random.Random(seed + 1)
    rows = []
    for i in range(1, n + 1):
        rows.append(
            {
                "borrower_id": f"B-{i:04d}",
                "full_name": f"Borrower {i:03d}",
                "ssn": f"{rnd.randint(100, 999)}-{rnd.randint(10, 99)}-{rnd.randint(1000, 9999)}",
                "region": rnd.choice(REGIONS),
            }
        )
    return rows


def landing_batch_id(watermark: str = WATERMARK) -> str:
    return lake.batch_id("bc-api", "loans", watermark, str(SEED))


def land(env: str = "dev", scenario: str = "normal") -> dict:
    """Land loans into bronze (idempotent by _batch_id). Returns a manifest."""
    state.ensure_env(env)
    table_dir = lakehouse_dir(env, "bronze") / FABRIC_LANDING_TABLE
    rows = generate_loans()
    batch = landing_batch_id()
    for r in rows:
        r["_batch_id"] = batch

    if scenario == "bad_schema":
        # drop a required column to demonstrate contract rejection
        for r in rows:
            r.pop("loan_id", None)
        state.audit(env, "landing.rejected", {"reason": "contract violation: loan_id missing"})
        raise ValueError("contract violation: required column 'loan_id' missing")

    res = lake.append(table_dir, rows, LOAN_SCHEMA, batch)
    state.audit(
        env,
        "landing.append",
        {"table": FABRIC_LANDING_TABLE, "batch": batch, "rows": res["rows"], "skipped": res["skipped"]},
    )
    return {
        "env": env,
        "table": FABRIC_LANDING_TABLE,
        "table_dir": str(table_dir),
        "batch_id": batch,
        "watermark": WATERMARK,
        "rows_written": res["rows"],
        "rows_total": lake.count(table_dir),
        "skipped_idempotent": res["skipped"],
        "delta_version": res["version"],
        "scenario": scenario,
    }
