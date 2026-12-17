"""Trigger the landing pipeline on demand and poll until it finishes.

Usage:
  python poc/scripts/fabric_run_landing.py --workspace-id <guid> --pipeline-name pl_land_loans

Auth: FABRIC_TOKEN or Azure CLI (`az login`). Live REST calls; requires the workspace id.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
from _fabric_rest import api, get_token, list_items  # noqa: E402

TERMINAL = {"Completed", "Failed", "Cancelled", "Deduped"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace-id", required=True)
    ap.add_argument("--pipeline-name", default="pl_land_loans")
    ap.add_argument("--job-type", default="Pipeline")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--poll-interval", type=int, default=10)
    args = ap.parse_args()

    token = get_token()
    items = list_items(token, args.workspace_id)
    match = [i for i in items if i.get("displayName") == args.pipeline_name
             and i.get("type") in ("DataPipeline", "Data pipeline")]
    if not match:
        print(json.dumps({"error": f"pipeline not found: {args.pipeline_name}",
                          "available": [(i.get("displayName"), i.get("type")) for i in items]}, indent=2))
        return 2
    item_id = match[0]["id"]

    st, headers, body = api(
        "POST",
        f"/workspaces/{args.workspace_id}/items/{item_id}/jobs/instances?jobType={args.job_type}",
        token,
        body={},
    )
    if st not in (200, 202):
        print(json.dumps({"error": "run request failed", "status": st, "body": body}, indent=2))
        return 1
    location = headers.get("location", "")
    job_id = location.rstrip("/").split("/")[-1] if location else (body or {}).get("id")
    if not job_id:
        print(json.dumps({"error": "no job instance id returned", "status": st, "body": body}, indent=2))
        return 1

    out = {"pipeline": args.pipeline_name, "item_id": item_id, "job_instance_id": job_id,
           "started": True}
    print(json.dumps(out, indent=2))

    deadline = time.time() + args.timeout
    status = "Unknown"
    while time.time() < deadline:
        pst, _ph, pbody = api(
            "GET",
            f"/workspaces/{args.workspace_id}/items/{item_id}/jobs/instances/{job_id}",
            token,
        )
        if pst == 200 and isinstance(pbody, dict):
            status = pbody.get("status", status)
            if status in TERMINAL:
                print(json.dumps({"status": status, "job": pbody}, indent=2))
                return 0 if status == "Completed" else 1
        time.sleep(args.poll_interval)
    print(json.dumps({"status": status, "error": "timeout waiting for job"}, indent=2))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
