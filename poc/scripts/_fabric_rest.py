"""Minimal stdlib Fabric REST helper used by the optional live scripts.

Token: set FABRIC_TOKEN, or install Azure CLI and run `az login` once. The token is
requested for the Fabric API resource (https://api.fabric.microsoft.com).
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request

FABRIC_BASE = "https://api.fabric.microsoft.com/v1"
FABRIC_RESOURCE = "https://api.fabric.microsoft.com"


def get_token() -> str:
    tok = os.environ.get("FABRIC_TOKEN", "").strip()
    if tok:
        return tok
    try:
        out = subprocess.check_output(
            ["az", "account", "get-access-token", "--resource", FABRIC_RESOURCE,
             "--query", "accessToken", "-o", "tsv"],
            text=True,
        )
        tok = out.strip()
        if not tok:
            raise SystemExit("az returned an empty token. Run `az login`.")
        return tok
    except FileNotFoundError:
        raise SystemExit(
            "No Fabric token. Either set FABRIC_TOKEN or install Azure CLI and run `az login`."
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"az failed ({exc}). Run `az login` and retry.")


def api(method: str, path: str, token: str, body: dict | None = None) -> tuple[int, dict, object]:
    url = path if path.startswith("http") else FABRIC_BASE + path
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            raw = resp.read().decode() or "{}"
            headers = {k.lower(): v for k, v in resp.headers.items()}
            try:
                parsed = json.loads(raw) if raw.strip().startswith("{") else raw
            except ValueError:
                parsed = raw
            return resp.status, headers, parsed
    except urllib.error.HTTPError as err:
        raw = err.read().decode(errors="replace")
        try:
            parsed = json.loads(raw)
        except ValueError:
            parsed = raw
        return err.code, {k.lower(): v for k, v in err.headers.items()}, parsed


def list_items(token: str, workspace_id: str) -> list[dict]:
    status, _h, body = api("GET", f"/workspaces/{workspace_id}/items", token)
    if status != 200:
        raise SystemExit(f"GET items failed ({status}): {body}")
    return body.get("value", []) if isinstance(body, dict) else []
