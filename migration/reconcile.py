# SPDX-License-Identifier: MIT
"""Compare independently collected, private wallet snapshots at one chain tip."""
import re

HEX64 = re.compile(r"[0-9a-f]{64}")
def hash64(value):
    if not isinstance(value,str) or not HEX64.fullmatch(value):
        raise ValueError("invalid hash")
    return value

def normalize(snapshot):
    if snapshot.get("schema") != 1:
        raise ValueError("unsupported snapshot schema")
    genesis=hash64(snapshot["genesis"])
    tip=hash64(snapshot["tip"])
    height=snapshot["height"]
    if type(height) is not int or height<0:
        raise ValueError("invalid height")
    if snapshot.get("complete") is not True:
        raise ValueError("collector did not attest completeness")
    if snapshot.get("scanning") is not False:
        raise ValueError("wallet scan incomplete")
    txids=[hash64(t) for t in snapshot["txids"]]
    if len(txids)!=len(set(txids)):
        raise ValueError("duplicate transaction identifiers")
    scripts=snapshot["owned_script_hashes"]
    scripts=[hash64(s) for s in scripts]
    if len(scripts)!=len(set(scripts)):
        raise ValueError("duplicate owned script identifiers")
    utxos={}
    for item in snapshot["utxos"]:
        txid=hash64(item["txid"])
        vout=item["vout"]
        amount=item["atomic"]
        category=item["category"]
        script=hash64(item["script_hash"])
        if (type(vout) is not int or not 0<=vout<=0xffffffff or
            type(amount) is not int or amount<0 or
            category not in ("mature","immature","unconfirmed","watchonly") or
            type(item["spendable"]) is not bool):
            raise ValueError("invalid UTXO entry")
        if txid not in txids or script not in scripts:
            raise ValueError("UTXO not represented in transaction/script inventories")
        key=(txid,vout)
        if key in utxos:
            raise ValueError("duplicate outpoint")
        utxos[key]=(amount,category,script,item["spendable"])
    totals=snapshot["balances_atomic"]
    if set(totals)!={"mature","immature","unconfirmed","watchonly"}:
        raise ValueError("invalid balance categories")
    if any(type(v) is not int or v<0 for v in totals.values()):
        raise ValueError("invalid balance amount")
    for category,value in totals.items():
        if sum(v[0] for v in utxos.values() if v[1]==category)!=value:
            raise ValueError("balance does not reconcile to supplied UTXOs")
    return genesis,tip,height,set(txids),set(scripts),utxos,totals

def compare(legacy,modern):
    a,b=normalize(legacy),normalize(modern)
    if a[:3]!=b[:3]:
        raise ValueError("snapshots must share chain identity, height and tip")
    report={
        "same_chain_tip":True,
        "missing_transactions":len(a[3]-b[3]),
        "extra_transactions":len(b[3]-a[3]),
        "missing_owned_scripts":len(a[4]-b[4]),
        "extra_owned_scripts":len(b[4]-a[4]),
        "missing_outpoints":len(a[5].keys()-b[5].keys()),
        "extra_outpoints":len(b[5].keys()-a[5].keys()),
        "changed_outpoints":sum(a[5][k]!=b[5][k] for k in a[5].keys()&b[5].keys()),
        "balances_match":a[6]==b[6],
        "signing_verified":False,
        "production_approved":False
    }
    report["inventories_match"]=all(report[k]==0 for k in (
        "missing_transactions","extra_transactions","missing_owned_scripts",
        "extra_owned_scripts","missing_outpoints","extra_outpoints","changed_outpoints"
    )) and report["balances_match"]
    return report
