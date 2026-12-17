"""Delta-like lake table writer/reader for the reference profile.

Each table is a directory with:
  _delta_log/00000000000000000000.json  (commit log: schema, version, add actions)
  data/part-<batch_id>.jsonl            (one data file per commit)

This preserves the Delta mental model (schema, history, idempotent append by _batch_id)
without third-party dependencies. The same logical tables are written as real Delta by the
managed-cloud profile (OneLake).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .state import now_utc


def batch_id(*parts: str) -> str:
    """Deterministic batch identity: same source+entity+watermark => same batch."""
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def _log_dir(table_dir: Path) -> Path:
    return table_dir / "_delta_log"


def _commits(table_dir: Path) -> list[Path]:
    d = _log_dir(table_dir)
    if not d.exists():
        return []
    return sorted(d.glob("*.json"))


def version(table_dir: Path) -> int:
    return len(_commits(table_dir))


def latest_manifest(table_dir: Path) -> dict | None:
    commits = _commits(table_dir)
    if not commits:
        return None
    return json.loads(commits[-1].read_text(encoding="utf-8"))


def append(table_dir: Path, rows: list[dict], schema: dict, batch: str) -> dict:
    """Idempotent append: if this batch is already committed, it is a no-op.

    Returns a small manifest describing the operation.
    """
    table_dir = Path(table_dir)
    data_dir = table_dir / "data"
    log_dir = _log_dir(table_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    existing = latest_manifest(table_dir) or {}
    if any(a.get("batch") == batch for a in existing.get("add", [])):
        return {"table": table_dir.name, "batch": batch, "rows": 0, "skipped": True,
                "version": version(table_dir)}

    data_file = data_dir / f"part-{batch}.jsonl"
    with data_file.open("w", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")

    v = version(table_dir)
    commit = {
        "version": v,
        "timestamp": now_utc(),
        "schema": schema,
        "add": [{"path": f"data/{data_file.name}", "batch": batch, "rows": len(rows)}],
    }
    commit_path = log_dir / f"{v:020d}.json"
    commit_path.write_text(json.dumps(commit, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"table": table_dir.name, "batch": batch, "rows": len(rows), "skipped": False,
            "version": v + 1}


def read_rows(table_dir: Path, as_of_version: int | None = None) -> list[dict]:
    """Read all rows from the table (optionally at a past version for time travel)."""
    table_dir = Path(table_dir)
    commits = _commits(table_dir)
    if as_of_version is not None:
        commits = commits[: as_of_version + 1]
    rows: list[dict] = []
    for c in commits:
        manifest = json.loads(c.read_text(encoding="utf-8"))
        for add in manifest.get("add", []):
            p = table_dir / add["path"]
            if p.exists():
                rows.extend(json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line)
    return rows


def count(table_dir: Path) -> int:
    return len(read_rows(table_dir))


def history(table_dir: Path) -> list[dict]:
    out = []
    for c in _commits(table_dir):
        m = json.loads(c.read_text(encoding="utf-8"))
        out.append({"version": m["version"], "timestamp": m["timestamp"],
                    "batches": [a.get("batch") for a in m.get("add", [])],
                    "rows": sum(a.get("rows", 0) for a in m.get("add", []))})
    return out
