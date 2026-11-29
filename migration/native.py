# SPDX-License-Identifier: MIT
"""Native conversion adapter for a separately verified Aurzola binary."""
import base64
import getpass
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from urllib.parse import quote
from .staging import check_sqlite, fingerprint, write_manifest, copy_exclusive

GENESIS = "3371d05fac15f3aa5ceb494538e736ea3b9fcb5c78613ef57c0abe3205ac44a3"

class RpcError(RuntimeError):
    pass

class RPC:
    def __init__(self, port, cookie):
        self.port, self.cookie = port, cookie
    def call(self, method, *params, wallet=None, timeout=30):
        auth = base64.b64encode(self.cookie.read_bytes().strip()).decode("ascii")
        body = json.dumps({"jsonrpc":"1.0","id":"migration","method":method,"params":params})
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            c.request("POST", "/" if wallet is None else "/wallet/"+quote(wallet,safe=""),
                      body, {"Authorization":"Basic "+auth,"Content-Type":"application/json"})
            r = c.getresponse()
            raw = r.read(8*1024*1024+1)
            if len(raw)>8*1024*1024 or r.status in (401,403):
                raise RpcError("RPC authentication or response size failure")
            v = json.loads(raw)
            if v.get("error") is not None:
                raise RpcError(method+" failed, code "+str(v["error"].get("code")))
            return v["result"]
        finally:
            c.close()

def convert(workspace, daemon, *, encrypted=False):
    workspace = workspace.resolve()
    datadir = workspace / "node"
    manifest = json.loads((workspace / "staging.json").read_text())
    name = manifest["wallet_name"]
    original = workspace / "original.bdb"
    if fingerprint(original) != manifest["source_sha256"]:
        raise ValueError("original backup checksum mismatch")
    staged = datadir / "wallets" / name / "wallet.dat"
    if fingerprint(staged) != manifest["source_sha256"]:
        raise ValueError("staging wallet changed")
    if (workspace / "conversion-attempt.json").exists():
        raise ValueError("workspace already used; prepare a fresh workspace")
    write_manifest(workspace / "conversion-attempt.json", {"status":"STARTED"})
    cookie = datadir / ".cookie"
    if cookie.exists():
        raise ValueError("unexpected existing cookie")
    conf = datadir / "aurzola.conf"
    with conf.open("x") as f:
        f.write("# Isolated native conversion; no inherited configuration\n")
    os.chmod(conf,0o600)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
    command = [str(daemon.resolve()), "-datadir="+str(datadir), "-conf="+str(conf),
               "-server=1","-listen=0","-connect=0","-dnsseed=0","-networkactive=0",
               "-walletbroadcast=0","-rpcbind=127.0.0.1","-rpcallowip=127.0.0.1",
               "-rpcport="+str(port),"-daemon=0","-printtoconsole=0"]
    rpc = RPC(port,cookie)
    converted = []
    with (workspace / "daemon-output.log").open("xb") as log:
        os.chmod(log.name,0o600)
        proc = subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic()+120
            while time.monotonic()<deadline:
                if proc.poll() is not None:
                    raise RuntimeError("isolated daemon exited")
                try:
                    if cookie.is_file():
                        info = rpc.call("getnetworkinfo",timeout=2)
                        break
                except (OSError,RpcError,http.client.HTTPException,json.JSONDecodeError):
                    pass
                time.sleep(0.25)
            else:
                raise RuntimeError("isolated daemon readiness timeout")
            if info.get("networkactive") is not False or info.get("connections") != 0:
                raise RuntimeError("network isolation not established")
            if rpc.call("getblockchaininfo")["chain"] != "main" or rpc.call("getblockhash",0)!=GENESIS:
                raise RuntimeError("Aurzola chain identity mismatch")
            if rpc.call("listwallets"):
                raise RuntimeError("unexpected automatically loaded wallets")
            args = [name]
            if encrypted:
                args.append(getpass.getpass("Legacy wallet passphrase (local only): "))
            try:
                result = rpc.call("migratewallet",*args,timeout=1800)
            finally:
                args.clear()
            if result.get("wallet_name") != name:
                raise RuntimeError("unexpected primary migrated wallet")
            for key in ("wallet_name","watchonly_name","solvables_name"):
                if key not in result:
                    continue
                n = result[key]
                if n not in (name,name+"_watchonly",name+"_solvables"):
                    raise RuntimeError("unexpected migrated wallet name")
                wi = rpc.call("getwalletinfo",wallet=n)
                if wi.get("format") != "sqlite" or wi.get("descriptors") is not True:
                    raise RuntimeError("native descriptor migration not verified")
                converted.append({"name":n,"private_keys_enabled":wi.get("private_keys_enabled"),
                                  "txcount":wi.get("txcount"),"format":"sqlite"})
            native_backup = Path(result["backup_path"]).resolve()
            if not native_backup.is_relative_to(datadir.resolve()) or not native_backup.is_file():
                raise RuntimeError("missing native backup")
            native_backup_digest = fingerprint(native_backup)
            if rpc.call("getnetworkinfo").get("networkactive") is not False:
                raise RuntimeError("network isolation lost")
        finally:
            if proc.poll() is None:
                try:
                    rpc.call("stop",timeout=10)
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
                    raise RuntimeError("clean daemon shutdown not verified")
            if proc.returncode != 0:
                raise RuntimeError("daemon shutdown unsuccessful")
    if fingerprint(original)!=manifest["source_sha256"]:
        raise RuntimeError("original backup changed")
    output = workspace / "converted"
    output.mkdir(mode=0o700,exist_ok=False)
    for wallet in converted:
        source = datadir / "wallets" / wallet["name"] / "wallet.dat"
        digest = check_sqlite(source)
        target = output / (wallet["name"]+".dat")
        if copy_exclusive(source,target)!=digest:
            raise RuntimeError("converted export verification failed")
        wallet["sha256"]=digest
    write_manifest(workspace / "conversion.json", {
        "status":"NATIVE_CONVERSION_AND_STRUCTURAL_CHECK_ONLY",
        "source_sha256":manifest["source_sha256"],"native_backup_sha256":native_backup_digest,
        "wallets":converted,"chain_reconciliation":False,"ownership_verified":False,
        "production_approved":False})
