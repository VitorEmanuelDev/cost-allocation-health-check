"""Reference-profile state: directories, file-based secrets, audit log, run metadata."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets as pysecrets
from datetime import datetime, timezone
from pathlib import Path

from .config import ENVS, STATE_DIR, env_dir


def now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def ensure_env(env: str) -> Path:
    """Create the runtime layout for one environment (idempotent)."""
    if env not in ENVS:
        raise ValueError(f"unknown env: {env}")
    d = env_dir(env)
    for sub in ("secrets", "audit", "runs", "lakehouse", "items"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    return d


def ensure_all() -> list[str]:
    for env in ENVS:
        ensure_env(env)
    return list(ENVS)


# --- Secret store (local reference adapter of the SecretStore port) --------------------
def _secret_file(env: str, name: str) -> Path:
    return env_dir(env) / "secrets" / f"{name}.json"


def put_secret(env: str, name: str, value: str) -> dict:
    """Store a new version of a secret and audit the access."""
    ensure_env(env)
    path = _secret_file(env, name)
    versions = []
    if path.exists():
        versions = json.loads(path.read_text(encoding="utf-8")).get("versions", [])
    versions.append(
        {
            "version": pysecrets.token_hex(8),
            "value_hash": hashlib.sha256(value.encode()).hexdigest(),
            "created_at": now_utc(),
        }
    )
    path.write_text(json.dumps({"name": name, "versions": versions}, indent=2), encoding="utf-8")
    audit(env, "secret.set", {"secret": name, "version": versions[-1]["version"]})
    return versions[-1]


def get_secret(env: str, name: str) -> str | None:
    """Reference profile keeps only hashes/versions; value is never persisted in clear.

    For local demo purposes a caller can pass the value; this accessor verifies presence
    and audits the read (zero-knowledge style) so the audit trail is real.
    """
    path = _secret_file(env, name)
    if not path.exists():
        return None
    audit(env, "secret.get", {"secret": name})
    return "<stored>"


def list_secrets(env: str) -> list[str]:
    d = env_dir(env) / "secrets"
    if not d.exists():
        return []
    return sorted(p.stem for p in d.glob("*.json"))


# --- Audit log (append-only) -----------------------------------------------------------
def audit(env: str, event: str, detail: dict | None = None) -> None:
    ensure_env(env)
    record = {"ts": now_utc(), "env": env, "event": event, "detail": detail or {}}
    p = env_dir(env) / "audit" / "audit.jsonl"
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_run(env: str, run_id: str, payload: dict) -> Path:
    ensure_env(env)
    p = env_dir(env) / "runs" / f"{run_id}.json"
    p.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return p


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def hmac_sign(secret: str, message: str) -> str:
    """Deterministic HMAC (reference profile stand-in for RSA key-pair signing)."""
    return hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()


def state_summary() -> dict:
    summary = {}
    for env in ENVS:
        d = env_dir(env)
        summary[env] = {
            "initialised": d.exists(),
            "secrets": len(list_secrets(env)) if d.exists() else 0,
            "has_state": (STATE_DIR / env).exists(),
        }
    return summary
