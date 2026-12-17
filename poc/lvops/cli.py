"""lvops command-line interface (reference profile)."""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import fabric, landing, lake, state
from .config import ENVS, FABRIC_ENV_WORKSPACES, POC_ROOT, STATE_DIR, lakehouse_dir


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def _degraded() -> list[str]:
    missing = []
    if not shutil.which("terraform"):
        missing.append("terraform")
    if not shutil.which("az"):
        missing.append("az")
    if importlib.util.find_spec("fabric_cicd") is None:
        missing.append("fabric-cicd")
    return missing


def _profile() -> str:
    return "instrumented" if not _degraded() else "reference"


def cmd_up(_args) -> int:
    envs = state.ensure_all()
    tpl = fabric.export_templates()
    _print({"status": "up", "environments": envs, "profile": _profile(),
            "degraded": _degraded(), "templates": tpl})
    return 0


def cmd_down(_args) -> int:
    if STATE_DIR.exists():
        shutil.rmtree(STATE_DIR)
    _print({"status": "down", "removed": str(STATE_DIR)})
    return 0


def cmd_health(_args) -> int:
    summary = state.state_summary()
    for env in ENVS:
        bronze = lakehouse_dir(env, "bronze") / "bronze_loans"
        summary[env]["bronze_loans_rows"] = lake.count(bronze) if bronze.exists() else 0
    _print({
        "profile": _profile(),
        "degraded": _degraded(),
        "environments": summary,
        "fabric": {"workspace_ids": dict(FABRIC_ENV_WORKSPACES),
                   "items": fabric.status()["items"]},
    })
    return 0


def cmd_demo(args) -> int:
    try:
        result = landing.land(args.env, scenario=args.scenario)
    except ValueError as exc:
        _print({"status": "failed", "env": args.env, "scenario": args.scenario, "error": str(exc)})
        return 1
    run_id = f"landing-{args.env}-{result['batch_id']}"
    state.write_run(args.env, run_id, result)
    _print({"status": "succeeded", "run_id": run_id, **result})
    return 0


# --- fabric subcommands ----------------------------------------------------------------
def cmd_fabric_export(_args) -> int:
    _print({"status": "exported", **fabric.export_templates()})
    return 0


def cmd_fabric_validate(args) -> int:
    targets = [Path(args.path)] if args.path else list(fabric.workspace_folders().values())
    results = [fabric.validate_workspace_folder(p) for p in targets]
    issues = [i for r in results for i in r["issues"]]
    _print({"status": "ok" if not issues else "issues", "results": results, "issues": issues})
    return 0 if not issues else 1


def cmd_fabric_status(_args) -> int:
    _print(fabric.status())
    return 0


# --- ci simulate -----------------------------------------------------------------------
def _run(cmd: list[str], cwd: Path) -> int:
    print("$", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(cwd))


def cmd_ci(args) -> int:
    stage = args.stage
    if stage == "lint":
        return _run([sys.executable, "-m", "compileall", "-q", str(POC_ROOT / "lvops")], POC_ROOT)
    if stage == "test":
        return _run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"], POC_ROOT)
    if stage in ("validate", "policy"):
        rc = 0
        for p in fabric.workspace_folders().values():
            if p.exists():
                res = fabric.validate_workspace_folder(p)
                if res["issues"]:
                    rc = 1
                    print(json.dumps(res, indent=2))
        fabric.export_templates()
        _print({"stage": stage, "status": "ok" if rc == 0 else "issues",
                "note": "workspace folders are validated when present (Fabric Git integration)"})
        return rc
    if stage == "plan":
        _print({"stage": "plan", "fabric": fabric.status(), "profile": _profile()})
        return 0
    _print({"stage": stage, "status": "unknown stage"})
    return 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lvops", description="LoanVision DataOps control plane (POC)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("up", help="initialise runtime + export Fabric templates").set_defaults(fn=cmd_up)
    pd = sub.add_parser("down", help="remove runtime state")
    pd.add_argument("--keep-data", action="store_true")
    pd.set_defaults(fn=cmd_down)
    sub.add_parser("health", help="show profile/adapters/environment status").set_defaults(fn=cmd_health)

    pdemo = sub.add_parser("demo", help="run landing -> bronze")
    pdemo.add_argument("--env", choices=ENVS, default="dev")
    pdemo.add_argument("--scenario", choices=["normal", "bad_schema"], default="normal")
    pdemo.set_defaults(fn=cmd_demo)

    pf = sub.add_parser("fabric", help="Fabric landing bundle helpers")
    fsub = pf.add_subparsers(dest="fcmd", required=True)
    fsub.add_parser("export", help="write paste-into-Fabric templates").set_defaults(fn=cmd_fabric_export)
    fv = fsub.add_parser("validate", help="validate Fabric Git workspace folder(s)")
    fv.add_argument("--path", default="")
    fv.set_defaults(fn=cmd_fabric_validate)
    fsub.add_parser("status", help="show Fabric paths/ids/items").set_defaults(fn=cmd_fabric_status)

    pci = sub.add_parser("ci", help="run CI stages locally")
    csub = pci.add_subparsers(dest="ccmd", required=True)
    cs = csub.add_parser("simulate")
    cs.add_argument("stage", choices=["lint", "test", "validate", "policy", "plan"])
    cs.set_defaults(fn=cmd_ci)
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
