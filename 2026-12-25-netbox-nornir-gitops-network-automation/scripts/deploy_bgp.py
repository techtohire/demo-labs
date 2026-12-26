#!/usr/bin/env python3
"""
Production NetBox + Python Nornir + Jinja2 StrictUndefined + NAPALM deployment script.
Supports:
  --dry-run      Pull Request safe mode: loads candidate config, prints unified diff, zero commits
  --commit       Canary-first production rollout with live BGP Established post-checks & rollback
  --limit HOST   Target a single host for triage
  --verify-only  Run live BGP operational assertions without pushing configuration
"""
import argparse
import sys
from pathlib import Path
from jinja2 import Environment, FileSystemLoader, StrictUndefined

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"


def render_leaf_config(host_name: str, bgp_intent: dict) -> str:
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    tpl = env.get_template("bgp_leaf.j2")
    return tpl.render(host={"name": host_name}, bgp=bgp_intent)


def main():
    parser = argparse.ArgumentParser(description="NetBox + Nornir GitOps BGP deployer")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Compute unified diff without committing")
    parser.add_argument("--commit", action="store_true", help="Run canary-gated atomic commit")
    parser.add_argument("--verify-only", action="store_true", help="Only verify BGP operational state")
    parser.add_argument("--limit", default=None, help="Optional single hostname filter")
    parser.add_argument("--canary", default="leaf-01", help="Canary hostname deployed before Wave 2")
    args = parser.parse_args()

    from nornir import InitNornir
    from nornir_napalm.plugins.tasks import napalm_configure, napalm_get
    from nornir_utils.plugins.functions import print_result

    dry_run = not args.commit

    def deploy_task(task):
        cfg = render_leaf_config(task.host.name, task.host["bgp"])
        if not args.verify_only:
            res = task.run(
                task=napalm_configure,
                configuration=cfg,
                replace=False,
                dry_run=dry_run,
            )
        else:
            res = None

        if not dry_run or args.verify_only:
            state = task.run(task=napalm_get, getters=["bgp_neighbors"])
            peers = state.result["bgp_neighbors"]["global"]["peers"]
            down = [ip for ip, info in peers.items() if not info.get("is_up")]
            if down:
                if not args.verify_only:
                    # Trigger automatic NAPALM rollback on failed post-check
                    conn = task.host.get_connection("napalm", task.nornir.config)
                    conn.rollback()
                raise RuntimeError(f"{task.host.name}: BGP peers down after commit (rolled back): {down}")
        return res

    nr = InitNornir(config_file=args.config)
    if args.limit:
        target = nr.filter(name=args.limit)
        out = target.run(task=deploy_task)
        print_result(out)
        sys.exit(1 if out.failed else 0)

    # Wave 1: Canary gate
    canary_nr = nr.filter(name=args.canary)
    if canary_nr.inventory.hosts:
        print(f"=== Wave 1 (Canary): {args.canary} (dry_run={dry_run}) ===")
        c_res = canary_nr.run(task=deploy_task)
        print_result(c_res)
        if c_res.failed:
            print("ABORTING Wave 2: Canary failed validation!")
            sys.exit(1)

    # Wave 2: Parallel remaining fleet
    wave2_nr = nr.filter(filter_func=lambda h: h.name != args.canary)
    print(f"=== Wave 2 (Fleet): {len(wave2_nr.inventory.hosts)} hosts (dry_run={dry_run}) ===")
    w_res = wave2_nr.run(task=deploy_task)
    print_result(w_res)
    sys.exit(1 if w_res.failed else 0)


if __name__ == "__main__":
    main()
