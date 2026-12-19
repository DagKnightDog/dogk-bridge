import os
import tempfile
import unittest
from dataclasses import replace

from bridge.deposits import Deposit, DepositError, parse_tx
from bridge.ledger import Ledger
from bridge.service import Bridge
from tests.test_bridge import NOW, FakeIndexer, FakeMinter, burn, config, route

DEP_ADDR = "kaspatest:bridgedeposit"
ALICE = "kaspatest:alice"


class FakeDeposits:
    def __init__(self, deposits=None, fail=False):
        self.deposits, self.fail = list(deposits or []), fail

    def deposits_to(self, address, since):
        if self.fail:
            raise DepositError("down")
        assert address == DEP_ADDR
        return [d for d in self.deposits if d.timestamp >= since]


def dep(txid="d1", sender=ALICE, amount=50_000_000, age=600):
    return Deposit(txid=txid, sender=sender, amount=amount, timestamp=NOW - age)


class DepositBridge:
    def __init__(self, burns, deposits, need=50_000_000):
        self.tmp = tempfile.TemporaryDirectory()
        db = os.path.join(self.tmp.name, "b.sqlite")
        self.cfg = replace(config(db, [route(deposit_sompi=need)]), deposit_address=DEP_ADDR,
                           kaspa_api="https://api-tn10.kaspa.org")
        self.ledger = Ledger(db)
        self.source = FakeDeposits(deposits)
        self.minter = FakeMinter()
        self.alerts = []
        self.bridge = Bridge(self.cfg, self.ledger, [FakeIndexer("a", burns), FakeIndexer("b", burns)],
                             self.minter, self.alerts.append, clock=lambda: NOW, deposits=self.source)
        # the clock is frozen here, so lift the once-a-minute deposit throttle before each poll
        run = self.bridge.run_once
        def run_once():
            self.bridge._dep_next = 0.0
            return run()
        self.bridge.run_once = run_once


class DepositTests(unittest.TestCase):
    def test_burn_waits_for_its_deposit_then_pays(self):
        h = DepositBridge([burn()], [])
        s = h.bridge.run_once()
        self.assertEqual((s["minted"], s["waiting_deposit"]), (0, 1))
        self.assertEqual(h.minter.calls, [])
        h.source.deposits.append(dep())
        s = h.bridge.run_once()
        self.assertEqual(s["minted"], 1)
        self.assertEqual(h.ledger.get("tx1")["deposit_txid"], "d1")

    def test_one_deposit_pays_for_one_burn_only(self):
        h = DepositBridge([burn("tx1"), burn("tx2", age=500)], [dep()])
        s = h.bridge.run_once()
        self.assertEqual((s["minted"], s["waiting_deposit"]), (1, 1))
        h.source.deposits.append(dep("d2", age=400))
        self.assertEqual(h.bridge.run_once()["minted"], 1)
        rows = {r["claimed_by"] for r in h.ledger.db.execute("SELECT claimed_by FROM deposits")}
        self.assertEqual(rows, {"tx1", "tx2"})

    def test_deposit_from_another_address_or_too_small_does_not_count(self):
        h = DepositBridge([burn()], [dep(sender="kaspatest:mallory"), dep("d2", amount=49_999_999)])
        self.assertEqual(h.bridge.run_once()["minted"], 0)

    def test_too_fresh_deposit_waits_for_confirmation(self):
        h = DepositBridge([burn()], [dep(age=10)])
        self.assertEqual(h.bridge.run_once()["minted"], 0)

    def test_deposit_api_down_pays_nothing_new_but_keeps_running(self):
        h = DepositBridge([burn()], [dep()])
        h.source.fail = True
        s = h.bridge.run_once()
        self.assertEqual(s["minted"], 0)
        self.assertIsNone(s["paused"])

    def test_a_failed_mint_keeps_its_deposit_for_the_retry(self):
        from bridge.minter import MintResult
        h = DepositBridge([burn()], [dep()])
        h.minter.results = [MintResult("failed", error="node busy")]
        h.bridge.run_once()
        self.assertEqual(h.ledger.get("tx1")["deposit_txid"], "d1")
        self.assertEqual(h.bridge.run_once()["minted"], 1)
        self.assertEqual(len(h.minter.calls), 2)


class ParseTests(unittest.TestCase):
    def tx(self, **kw):
        base = {"transaction_id": "t", "is_accepted": True, "block_time": 1_700_000_000_000,
                "inputs": [{"previous_outpoint_address": ALICE}, {"previous_outpoint_address": ALICE}],
                "outputs": [{"script_public_key_address": DEP_ADDR, "amount": 30_000_000},
                            {"script_public_key_address": DEP_ADDR, "amount": 20_000_000},
                            {"script_public_key_address": ALICE, "amount": 7}]}
        base.update(kw)
        return base

    def test_reads_sender_amount_time(self):
        self.assertEqual(parse_tx(self.tx(), DEP_ADDR), Deposit("t", ALICE, 50_000_000, 1_700_000_000))

    def test_rejects(self):
        self.assertIsNone(parse_tx(self.tx(is_accepted=False), DEP_ADDR))
        mixed = [{"previous_outpoint_address": ALICE}, {"previous_outpoint_address": "kaspatest:bob"}]
        self.assertIsNone(parse_tx(self.tx(inputs=mixed), DEP_ADDR))
        self.assertIsNone(parse_tx(self.tx(inputs=[{"previous_outpoint_address": DEP_ADDR}]), DEP_ADDR))
        self.assertIsNone(parse_tx(self.tx(outputs=[{"script_public_key_address": ALICE, "amount": 5}]), DEP_ADDR))


if __name__ == "__main__":
    unittest.main()


class DepositThrottleTests(unittest.TestCase):
    def test_rate_limited_api_backs_off_then_recovers(self):
        from bridge.service import DEPOSIT_POLL_SECONDS
        h = DepositBridge(burns=[], deposits=[])
        calls = []
        real = h.source.deposits_to
        def flaky(address, since):
            calls.append(since)
            if len(calls) == 1:
                from bridge.deposits import DepositError
                raise DepositError("deposit API: HTTP Error 429: Too Many Requests")
            return real(address, since)
        h.source.deposits_to = flaky
        b = h.bridge
        b._discover_deposits()                 # 429 -> back off
        self.assertEqual(len(calls), 1)
        b._discover_deposits()                 # still backing off: no call
        self.assertEqual(len(calls), 1)
        b._dep_next = 0.0
        b._discover_deposits()                 # recovers
        self.assertEqual(len(calls), 2)
        self.assertGreaterEqual(b._dep_next - NOW, DEPOSIT_POLL_SECONDS)
