# SPDX-License-Identifier: MIT
from pathlib import Path
import tempfile
import unittest
from migration.discovery import discover

class DiscoveryTests(unittest.TestCase):
    def test_legacy_and_modern_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            old=home/".europa"; old.mkdir()
            (old/"wallet.dat").write_bytes(b"fixture")
            (old/"europa.conf").write_text("fixture")
            new=home/".aurzola"; new.mkdir()
            (new/"wallets"/"test").mkdir(parents=True)
            (new/"wallets"/"test"/"wallet.dat").write_bytes(b"fixture")
            (old/"blocks").mkdir()
            (old/"blocks"/"blk00000.dat").write_bytes(b"fixture")
            report=discover("aurzola",home=home)
            self.assertEqual(report["legacy"]["wallet_candidates"],[str(old/"wallet.dat")])
            self.assertEqual(report["modern"]["wallet_candidates"],[str(new/"wallets/test/wallet.dat")])
            self.assertTrue(report["legacy"]["config_candidate"])
            self.assertTrue(report["legacy"]["block_archive_candidate"])
            self.assertFalse(report["offline_verified"])
            self.assertFalse(report["wallet_identity_verified"])
    def test_symlink_not_followed(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            target=home/"unrelated"; target.mkdir()
            (target/"wallet.dat").write_bytes(b"fixture")
            (home/".europa").symlink_to(target,target_is_directory=True)
            report=discover("aurzola",home=home)
            self.assertEqual(report["legacy"]["status"],"symlink")
            self.assertEqual(report["legacy"]["wallet_candidates"],[])
    def test_no_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            report=discover("aurzola",home=home)
            self.assertEqual(report["legacy"]["status"],"absent")
            self.assertEqual(list(home.iterdir()),[])
