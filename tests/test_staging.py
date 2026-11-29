# SPDX-License-Identifier: MIT
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from migration.staging import stage, fingerprint, format_of, check_sqlite

class StagingTests(unittest.TestCase):
    def test_copy_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"wallet.dat"
            source.write_bytes(bytes(12)+b"\x62\x31\x05\x00"+b"synthetic fixture")
            digest=fingerprint(source)
            workspace=root/"stage"
            self.assertEqual(stage(source,workspace,"test"),digest)
            self.assertEqual(fingerprint(source),digest)
            self.assertEqual(fingerprint(workspace/"original.bdb"),digest)
            self.assertEqual(fingerprint(workspace/"node/wallets/test/wallet.dat"),digest)
            with self.assertRaises(FileExistsError):
                stage(source,workspace,"test")
            with self.assertRaises(ValueError):
                stage(source,root/"bad","../escape")
            link=root/"link"
            link.symlink_to(source)
            with self.assertRaises(ValueError):
                stage(link,root/"symlink","test")
    def test_sqlite_structural_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"wallet.dat"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE fixture (x INTEGER)")
            db.close()
            self.assertEqual(format_of(path),"sqlite")
            self.assertEqual(check_sqlite(path),fingerprint(path))
            path.with_name("wallet.dat-wal").touch()
            with self.assertRaises(ValueError):
                check_sqlite(path)

if __name__=="__main__":
    unittest.main()
