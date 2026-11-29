# SPDX-License-Identifier: MIT
from copy import deepcopy
import unittest
from migration.reconcile import compare

def fixture():
    return {"schema":1,"genesis":"1"*64,"tip":"2"*64,"height":100,
            "complete":True,"scanning":False,"txids":["3"*64],
            "owned_script_hashes":["4"*64],
            "utxos":[{"txid":"3"*64,"vout":0,"atomic":1000,
                      "category":"mature","script_hash":"4"*64,"spendable":True}],
            "balances_atomic":{"mature":1000,"immature":0,"unconfirmed":0,"watchonly":0}}

class ReconcileTests(unittest.TestCase):
    def test_equal(self):
        a=fixture()
        report=compare(a,deepcopy(a))
        self.assertTrue(report["inventories_match"])
        self.assertFalse(report["production_approved"])
    def test_same_balance_different_ownership(self):
        a,b=fixture(),fixture()
        b["owned_script_hashes"]=["5"*64]
        b["utxos"][0]["script_hash"]="5"*64
        report=compare(a,b)
        self.assertTrue(report["balances_match"])
        self.assertFalse(report["inventories_match"])
    def test_tip_and_completeness(self):
        a,b=fixture(),fixture()
        b["tip"]="6"*64
        with self.assertRaises(ValueError):
            compare(a,b)
        b=fixture()
        b["complete"]=False
        with self.assertRaises(ValueError):
            compare(a,b)
    def test_balance_mismatch(self):
        a,b=fixture(),fixture()
        b["balances_atomic"]["mature"]=999
        with self.assertRaises(ValueError):
            compare(a,b)

if __name__=="__main__":
    unittest.main()
