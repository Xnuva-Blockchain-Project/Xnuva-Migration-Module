# SPDX-License-Identifier: MIT
import argparse
import json
import os
from pathlib import Path
import sys
from .staging import stage
from .native import convert
from .reconcile import compare
from .staging import write_manifest

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description="Offline XNUVA wallet conversion; never deploys wallets")
    subs=p.add_subparsers(dest="action",required=True)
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
    a=p.parse_args()
    if a.action=="stage":
        stage(a.source,a.workspace,a.name)
        print("Staged verified copy; original preserved.")
    elif a.action=="convert":
        convert(a.workspace,a.daemon,encrypted=a.encrypted)
        print("Native conversion complete; independent balance and ownership qualification required.")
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
