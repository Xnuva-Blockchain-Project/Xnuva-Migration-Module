# SPDX-License-Identifier: MIT
"""Copy-only block-file recovery and native reindex in an isolated workspace."""
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time
from .native import RPC, RpcError, GENESIS
from .staging import copy_exclusive, fingerprint, write_manifest

BLOCK = re.compile(r"blk([0-9]{5})\.dat")
HEX64 = re.compile(r"[0-9a-f]{64}")

def inventory(source):
    if source.is_symlink() or not source.is_dir():
        raise ValueError("expected offline blocks directory")
    blocks = []
    for p in source.iterdir():
        match = BLOCK.fullmatch(p.name)
        if match:
            if p.is_symlink() or not p.is_file() or p.stat().st_size == 0:
                raise ValueError("invalid block file")
            blocks.append((int(match[1]),p))
    blocks.sort()
    if not blocks or [n for n,_ in blocks] != list(range(len(blocks))):
        raise ValueError("missing block file or pruned history; use fresh network sync")
    key = source / "xor.dat"
    if key.exists() or key.is_symlink():
        if key.is_symlink() or not key.is_file() or key.stat().st_size != 8:
            raise ValueError("unsupported block obfuscation key")
        return [p for _,p in blocks]+[key]
    return [p for _,p in blocks]

def stage_chain(source, workspace, *, confirmed_offline=False):
    if not confirmed_offline:
        raise ValueError("cleanly closed full block archive required")
    source,workspace=source.absolute(),workspace.absolute()
    if workspace.resolve().is_relative_to(source.resolve()):
        raise ValueError("workspace must be outside source directory")
    items=inventory(source)
    required=sum(p.stat().st_size for p in items)
    if shutil.disk_usage(workspace.parent).free < 2*required+256*1024*1024:
        raise ValueError("insufficient staging space (additional chainstate space may be required)")
    workspace.mkdir(mode=0o700,exist_ok=False)
    original=workspace/"preserved-blocks"
    original.mkdir(mode=0o700)
    node=workspace/"node"
    blocks=node/"blocks"
    blocks.mkdir(mode=0o700,parents=True)
    records={}
    for p in items:
        checksum=copy_exclusive(p,original/p.name)
        if copy_exclusive(original/p.name,blocks/p.name)!=checksum:
            raise ValueError("working copy differs")
        (original/p.name).chmod(0o400)
        records[p.name]=checksum
    if [p.name for p in inventory(source)] != list(records):
        raise ValueError("source inventory changed")
    if any(fingerprint(source/name)!=sha for name,sha in records.items()):
        raise ValueError("source changed after copy")
    write_manifest(workspace/"chain-staging.json",{
        "status":"STAGED_ONLY","files":records,"source_offline_asserted":True,
        "production_approved":False})
    return records

def recover(workspace, daemon, height, tip, work, *, timeout=7200):
    if type(height) is not int or height<1 or not HEX64.fullmatch(tip) or not HEX64.fullmatch(work):
        raise ValueError("independent expected height, tip and chainwork required")
    if not 60<=timeout<=86400:
        raise ValueError("invalid recovery timeout")
    workspace=workspace.resolve()
    original=workspace/"preserved-blocks"
    datadir=workspace/"node"
    manifest=json.loads((workspace/"chain-staging.json").read_text())
    records=manifest["files"]
    if set(records)!={p.name for p in inventory(original)} or set(records)!={p.name for p in inventory(datadir/"blocks")}:
        raise ValueError("block inventory changed")
    for name,sha in records.items():
        if fingerprint(original/name)!=sha or fingerprint(datadir/"blocks"/name)!=sha:
            raise ValueError("staged block checksum mismatch")
    if set(p.name for p in datadir.iterdir())!={"blocks"}:
        raise ValueError("working datadir not fresh; use new workspace")
    if set(p.name for p in (datadir/"blocks").iterdir())!=set(records):
        raise ValueError("unexpected block directory contents")
    write_manifest(workspace/"chain-attempt.json",{"status":"STARTED"})
    conf=datadir/"aurzola.conf"
    with conf.open("x") as f:
        f.write("# Isolated chain recovery\n")
    conf.chmod(0o600)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    cookie=datadir/".cookie"
    rpc=RPC(port,cookie)
    args=[str(daemon.resolve()),"-datadir="+str(datadir),"-conf="+str(conf),
          "-server=1","-listen=0","-connect=0","-networkactive=0","-dnsseed=0",
          "-fixedseeds=0","-disablewallet=1","-rpcbind=127.0.0.1",
          "-rpcallowip=127.0.0.1","-rpcport="+str(port),"-daemon=0",
          "-reindex=1","-prune=0","-txindex=1","-assumevalid=0",
          "-blocksxor="+("1" if "xor.dat" in records and any((original/"xor.dat").read_bytes()) else "0")]
    with (workspace/"chain-recovery.log").open("xb") as log:
        os.chmod(log.name,0o600)
        proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+timeout
            while time.monotonic()<deadline:
                if proc.poll() is not None:
                    raise RuntimeError("native reindex exited")
                if cookie.is_file():
                    try:
                        info=rpc.call("getblockchaininfo",timeout=5)
                        net=rpc.call("getnetworkinfo",timeout=5)
                        indexes=rpc.call("getindexinfo",timeout=5)
                        genesis=rpc.call("getblockhash",0,timeout=5)
                    except (OSError,RpcError,json.JSONDecodeError):
                        time.sleep(2)
                        continue
                    if net.get("networkactive") is not False or net.get("connections")!=0:
                        raise RuntimeError("network isolation failed")
                    if info["chain"]!="main" or genesis!=GENESIS:
                        raise RuntimeError("wrong chain identity")
                    if info["blocks"]>height:
                        raise RuntimeError("archive tip exceeds independently recorded height")
                    if info["blocks"]==height:
                        if info["bestblockhash"]!=tip or info["chainwork"]!=work:
                            raise RuntimeError("canonical tip or chainwork mismatch")
                        idx=indexes.get("txindex",{})
                        if idx.get("synced") is True and idx.get("best_block_height")==height:
                            break
                time.sleep(2)
            else:
                raise RuntimeError("native reindex or transaction index incomplete")
            if rpc.call("verifychain",4,0,timeout=timeout) is not True:
                raise RuntimeError("native full-depth database verification failed")
            after=rpc.call("getblockchaininfo")
            if (after["blocks"],after["bestblockhash"],after["chainwork"])!=(height,tip,work):
                raise RuntimeError("tip changed during verification")
        finally:
            if proc.poll() is None:
                try:
                    rpc.call("stop",timeout=15)
                except Exception:
                    pass
                try:
                    proc.wait(timeout=120)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                    raise RuntimeError("clean shutdown not verified")
            if proc.returncode!=0:
                raise RuntimeError("native daemon did not exit cleanly")
    if any(fingerprint(original/name)!=sha for name,sha in records.items()):
        raise RuntimeError("preserved block copy changed")
    write_manifest(workspace/"chain-recovery.json",{
        "status":"NATIVE_REPLAY_VERIFIED_AT_EXPECTED_TIP","height":height,
        "tip":tip,"chainwork":work,"genesis":GENESIS,"verifychain":True,
        "txindex_synced":True,"live_sync_verified":False,"production_approved":False})
