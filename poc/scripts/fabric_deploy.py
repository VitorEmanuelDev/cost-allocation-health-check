"""Deploy Fabric items from a Git-connected workspace folder using microsoft/fabric-cicd.

Usage:
  python poc/scripts/fabric_deploy.py --workspace-id <guid> --environment test \
      --repo-dir poc/fabric/workspaces/ws-lv-dev

Auth:
  * Service principal: set AZURE_CLIENT_ID, AZURE_TENANT_ID, AZURE_CLIENT_SECRET
  * Local: Azure CLI (`az login`) -> AzureCliCredential
The repository directory must contain items committed via Fabric source control
(<name>.Notebook, <name>.DataPipeline, <name>.Lakehouse, ... and optional parameter.yml).
"""
from __future__ import annotations

import argparse
import json
import os
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace-id", required=True)
    ap.add_argument("--environment", required=True, help="target environment key (e.g. test, prod)")
    ap.add_argument("--repo-dir", default="poc/fabric/workspaces/ws-lv-dev")
    ap.add_argument("--item-types", default="Lakehouse,Notebook,DataPipeline")
    ap.add_argument("--prune", action="store_true", help="remove orphan items in target")
    args = ap.parse_args()

    try:
        from fabric_cicd import FabricWorkspace, publish_all_items, unpublish_all_orphan_items
        from azure.identity import AzureCliCredential, ClientSecretCredential
    except ImportError as exc:  # pragma: no cover - optional dependency
        print(json.dumps({
            "status": "error",
            "error": "fabric-cicd / azure-identity not installed",
            "hint": "pip install fabric-cicd azure-identity",
            "detail": str(exc),
        }, indent=2))
        return 2

    cid = os.environ.get("AZURE_CLIENT_ID", "").strip()
    tid = os.environ.get("AZURE_TENANT_ID", "").strip()
    secret = os.environ.get("AZURE_CLIENT_SECRET", "").strip()
    if cid and tid and secret:
        credential = ClientSecretCredential(tid, cid, secret)
        auth_mode = "service_principal"
    else:
        credential = AzureCliCredential()
        auth_mode = "azure_cli"

    repo_dir = os.path.abspath(args.repo_dir)
    if not os.path.isdir(repo_dir):
        print(json.dumps({"status": "error", "error": f"repo dir not found: {repo_dir}"}, indent=2))
        return 2
    item_types = [t.strip() for t in args.item_types.split(",") if t.strip()]

    print(json.dumps({
        "status": "deploying",
        "workspace_id": args.workspace_id,
        "environment": args.environment,
        "repo_dir": repo_dir,
        "item_types": item_types,
        "auth_mode": auth_mode,
    }, indent=2))

    ws = FabricWorkspace(
        workspace_id=args.workspace_id,
        environment=args.environment,
        repository_directory=repo_dir,
        item_type_in_scope=item_types,
        token_credential=credential,
    )
    publish_all_items(ws)
    if args.prune:
        unpublish_all_orphan_items(ws)

    print(json.dumps({"status": "published", "workspace_id": args.workspace_id,
                      "pruned": bool(args.prune)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
