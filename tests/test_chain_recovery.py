# SPDX-License-Identifier: MIT
from pathlib import Path
import tempfile
import unittest
from migration.chain_recovery import inventory, stage_chain
from migration.staging import fingerprint

class ChainRecoveryTests(unittest.TestCase):
    def test_preserves_original_and_copies_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"blocks"
            source.mkdir()
            block=source/"blk00000.dat"
            block.write_bytes(b"synthetic block fixture")
            (source/"xor.dat").write_bytes(bytes(range(8)))
            (source/"rev00000.dat").write_bytes(b"do not copy")
            (source/"index").mkdir()
            workspace=root/"recovery"
            records=stage_chain(source,workspace,confirmed_offline=True)
            self.assertEqual(set(records),{"blk00000.dat","xor.dat"})
            self.assertEqual(records[block.name],fingerprint(block))
            self.assertEqual(fingerprint(workspace/"preserved-blocks"/block.name),fingerprint(block))
            self.assertEqual(fingerprint(workspace/"node/blocks"/block.name),fingerprint(block))
            self.assertFalse((workspace/"node/blocks/index").exists())
            self.assertFalse((workspace/"node/blocks/rev00000.dat").exists())
            with self.assertRaises(FileExistsError):
                stage_chain(source,workspace,confirmed_offline=True)
    def test_missing_file_and_invalid_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)
            (source/"blk00001.dat").write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                inventory(source)
            (source/"blk00000.dat").write_bytes(b"fixture")
            (source/"xor.dat").write_bytes(b"bad")
            with self.assertRaises(ValueError):
                inventory(source)
    def test_offline_confirmation_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(ValueError):
                stage_chain(root,root/"test")
