# SPDX-License-Identifier: MIT
import argparse
import json
import os
from pathlib import Path
import sys
from .staging import stage
from .discovery import discover
from .native import convert
from .chain_recovery import stage_chain, recover
from .reconcile import compare
from .staging import write_manifest

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description="Offline XNUVA wallet conversion; never deploys wallets")
    subs=p.add_subparsers(dest="action",required=True)
    d=subs.add_parser("discover")
    d.add_argument("--coin",choices=["aurzola"],required=True)
    d.add_argument("--legacy-root",type=Path)
    s=subs.add_parser("stage")
    s.add_argument("--source",type=Path,required=True)
    s.add_argument("--workspace",type=Path,required=True)
    s.add_argument("--name",default="migration-test")
    s.add_argument("--confirm-offline-backup",action="store_true",required=True)
    c=subs.add_parser("convert")
    c.add_argument("--coin",choices=["aurzola"],required=True)
    c.add_argument("--workspace",type=Path,required=True)
    c.add_argument("--daemon",type=Path,required=True)
    c.add_argument("--encrypted",action="store_true")
    r=subs.add_parser("reconcile")
    r.add_argument("--legacy",type=Path,required=True)
    r.add_argument("--modern",type=Path,required=True)
    r.add_argument("--report",type=Path,required=True)
    cs=subs.add_parser("chain-stage")
    cs.add_argument("--source",type=Path,required=True)
    cs.add_argument("--workspace",type=Path,required=True)
    cs.add_argument("--confirm-offline-backup",action="store_true",required=True)
    cr=subs.add_parser("chain-recover")
    cr.add_argument("--coin",choices=["aurzola"],required=True)
    cr.add_argument("--workspace",type=Path,required=True)
    cr.add_argument("--daemon",type=Path,required=True)
    cr.add_argument("--height",type=int,required=True)
    cr.add_argument("--tip",required=True)
    cr.add_argument("--chainwork",required=True)
    cr.add_argument("--timeout",type=int,default=7200)
    a=p.parse_args()
    if a.action=="discover":
        print(json.dumps(discover(a.coin,legacy_root=a.legacy_root),indent=2))
    elif a.action=="stage":
        stage(a.source,a.workspace,a.name)
        print("Staged verified copy; original preserved.")
    elif a.action=="convert":
        convert(a.workspace,a.daemon,encrypted=a.encrypted)
        print("Native conversion complete; independent balance and ownership qualification required.")
    elif a.action=="chain-stage":
        stage_chain(a.source,a.workspace,confirmed_offline=a.confirm_offline_backup)
        print("Block archive staged; original preserved.")
    elif a.action=="chain-recover":
        recover(a.workspace,a.daemon,a.height,a.tip,a.chainwork,timeout=a.timeout)
        print("Native replay verified at expected tip; live qualification still required.")
    else:
        report=compare(json.loads(a.legacy.read_text()),json.loads(a.modern.read_text()))
        write_manifest(a.report,report)
        print("Inventory comparison:", "MATCH" if report["inventories_match"] else "MISMATCH")
        if not report["inventories_match"]:
            sys.exit(1)

if __name__=="__main__":
    try:
        main()
    except (Exception,KeyboardInterrupt) as exc:
        # Do not echo RPC payloads, paths, credentials or wallet data.
        print("Migration stopped:",type(exc).__name__,"; retain the private workspace for recovery.",file=sys.stderr)
        sys.exit(1)
