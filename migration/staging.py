# SPDX-License-Identifier: MIT
"""Copy-only staging. Never operate on an active wallet database."""
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

SQLITE = b"SQLite format 3\x00"
BDB_BTREE_MAGIC = {b"\x00\x05\x31\x62", b"\x62\x31\x05\x00"}

def fingerprint(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def format_of(path):
    with path.open("rb") as f:
        header = f.read(16)
    if header == SQLITE:
        return "sqlite"
    if len(header) == 16 and header[12:16] in BDB_BTREE_MAGIC:
        return "bdb-candidate"
    return "unknown"

def copy_exclusive(source, dest):
    # Source is an offline backup or a verified cleanly closed wallet.
    # O_NOFOLLOW and O_EXCL prevent source symlink and destination overwrite.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(source, flags), "rb") as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("source must be a regular file")
        h = hashlib.sha256()
        with os.fdopen(os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
                out.write(chunk)
            out.flush()
            os.fsync(out.fileno())
        after = os.fstat(f.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("source changed while copying")
    digest = h.hexdigest()
    if fingerprint(dest) != digest or fingerprint(source) != digest:
        raise ValueError("copy checksum mismatch")
    return digest

def write_manifest(path, data):
    # Manifest contains sensitive local evidence; never publish automatically.
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())

def stage(source, workspace, name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
        raise ValueError("invalid wallet name")
    source = source.absolute()
    if source.is_symlink() or not source.is_file() or format_of(source) != "bdb-candidate":
        raise ValueError("expected regular offline Berkeley DB wallet backup")
    # Detection is deliberately only a hint; native conversion is authoritative.
    if any(source.with_name(source.name+s).exists() for s in ("-wal","-shm","-journal")):
        raise ValueError("database sidecar files present")
    workspace = workspace.absolute()
    workspace.mkdir(mode=0o700, parents=False, exist_ok=False)
    backup = workspace / "original.bdb"
    digest = copy_exclusive(source, backup)
    datadir = workspace / "node"
    wallet_dir = datadir / "wallets" / name
    wallet_dir.mkdir(mode=0o700, parents=True)
    if copy_exclusive(backup, wallet_dir / "wallet.dat") != digest:
        raise ValueError("staging checksum mismatch")
    os.chmod(backup, 0o400)
    write_manifest(workspace / "staging.json", {
        "status":"STAGED_ONLY", "source_sha256":digest, "wallet_name":name,
        "source_format":"bdb-candidate", "offline_source_asserted":True,
        "ownership_verified":False, "production_approved":False})
    return digest

def check_sqlite(path):
    if path.is_symlink() or not path.is_file() or format_of(path) != "sqlite":
        raise ValueError("expected closed SQLite wallet file")
    if any(path.with_name(path.name+s).exists() for s in ("-wal","-shm","-journal")):
        raise ValueError("SQLite sidecar present; native clean shutdown required")
    # Never inspect descriptor/key data. SQLite read-only structural check only.
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro&immutable=1", uri=True) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQLite integrity check failed")
    return fingerprint(path)
