"""Preflight: show what the Fabric token can see (workspace, items, capacity).

Usage:
  python poc/scripts/fabric_preflight.py --workspace-id <guid>
  python poc/scripts/fabric_preflight.py            # uses LVOPS_FABRIC_SOURCE_WORKSPACE_ID
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from _fabric_rest import api, get_token, list_items  # noqa: E402

DEFAULT_WS = os.environ.get(
    "LVOPS_FABRIC_SOURCE_WORKSPACE_ID", "034c3474-e099-4915-ab2e-6adb995fbefa"
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace-id", default=os.environ.get("LVOPS_FABRIC_WS", DEFAULT_WS))
    args = ap.parse_args()
    ws = args.workspace_id
    token = get_token()

    st, _h, ws_body = api("GET", f"/workspaces/{ws}", token)
    out: dict = {"workspace_id": ws, "workspace_status": st}
    if st == 200 and isinstance(ws_body, dict):
        out["workspace"] = {k: ws_body.get(k) for k in ("displayName", "type", "capacityId", "id")}
    else:
        out["workspace_error"] = ws_body

    items = []
    if st == 200:
        try:
            items = list_items(token, ws)
        except SystemExit as exc:
            out["items_error"] = str(exc)
    out["items"] = sorted(
        ({"name": i.get("displayName"), "type": i.get("type"), "id": i.get("id")} for i in items),
        key=lambda x: (str(x["type"]), str(x["name"])),
    )
    out["wanted_items"] = ["lh_bronze", "nb_land_loans", "pl_land_loans"]
    out["found_wanted"] = {
        n: any(i.get("displayName") == n for i in items) for n in out["wanted_items"]
    }

    cst, _ch, cbody = api("GET", "/capacities", token)
    out["capacities_status"] = cst
    if cst == 200 and isinstance(cbody, dict):
        out["capacities"] = [
            {"id": c.get("id"), "displayName": c.get("displayName"), "sku": c.get("sku"),
             "state": c.get("state")}
            for c in cbody.get("value", [])
        ]
    else:
        out["capacities_note"] = "GET /capacities not accessible (normal for non-admin identities)"

    print(json.dumps(out, indent=2))
    return 0 if st == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
