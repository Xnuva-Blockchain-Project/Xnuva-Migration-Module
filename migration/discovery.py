# SPDX-License-Identifier: MIT
"""Read-only discovery of known local installation paths; no database opens."""
import os
from pathlib import Path
import stat

PROFILES = {"aurzola": (".europa", ".aurzola", "europa.conf", "aurzola.conf")}

def kind(path):
    try:
        mode = path.lstat().st_mode
    except FileNotFoundError:
        return "absent"
    except OSError:
        return "unavailable"
    if stat.S_ISLNK(mode): return "symlink"
    if stat.S_ISDIR(mode): return "directory"
    if stat.S_ISREG(mode): return "file"
    return "unsupported"

def inspect(root, conf):
    result = {"path":str(root),"status":kind(root),"wallet_candidates":[],
              "config_candidate":False,"block_archive_candidate":False}
    if result["status"]!="directory":
        return result
    if kind(root/"wallet.dat")=="file":
        result["wallet_candidates"].append(str(root/"wallet.dat"))
    wallets=root/"wallets"
    if kind(wallets)=="directory":
        try:
            for entry in sorted(wallets.iterdir()):
                if kind(entry)=="directory" and kind(entry/"wallet.dat")=="file":
                    result["wallet_candidates"].append(str(entry/"wallet.dat"))
                elif kind(entry)=="file" and entry.suffix==".dat":
                    result["wallet_candidates"].append(str(entry))
        except OSError:
            result["status"]="incomplete"
    result["config_candidate"]=kind(root/conf)=="file"
    result["block_archive_candidate"]=(kind(root/"blocks")=="directory"
                                      and kind(root/"blocks/blk00000.dat")=="file")
    return result

def discover(coin, *, home=None, legacy_root=None):
    if coin not in PROFILES:
        raise ValueError("currency adapter not implemented")
    home=Path.home() if home is None else Path(home)
    old,new,oldconf,newconf=PROFILES[coin]
    legacy=Path(legacy_root) if legacy_root is not None else home/old
    modern=home/new
    if not legacy.is_absolute() or not modern.is_absolute():
        raise ValueError("absolute local paths required")
    # Reject aliased paths rather than guessing which installation is legacy.
    if legacy.resolve()==modern.resolve():
        raise ValueError("legacy and modern paths overlap")
    return {"coin":coin,"legacy":inspect(legacy,oldconf),
            "modern":inspect(modern,newconf),"read_only":True,
            "wallet_identity_verified":False,"offline_verified":False,
            "production_approved":False}
