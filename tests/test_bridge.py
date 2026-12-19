import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bridge.config import Config, IndexerConfig, TokenRoute, ConfigError, validate  # noqa: E402
from bridge.indexer import Burn, IndexerError, _normalise, cross_check  # noqa: E402
from bridge.ledger import Ledger  # noqa: E402
from bridge.minter import CommandMinter, MintResult  # noqa: E402
from bridge.service import Bridge  # noqa: E402

NOW = 2_000_000_000
BURN_ADDR = "kaspatest:burnaddressxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"


def route(**kw):
    base = dict(tick="DOGK", burn_address=BURN_ADDR, kcc20_covenant_id="cov123", decimals=8,
                mint_allowance=1_000, opens_at=NOW - 10_000, closes_at=NOW + 10_000)
    base.update(kw)
    return TokenRoute(**base)


def config(db, routes=None):
    return Config(network="testnet-10", db_path=Path(db), poll_seconds=1, confirm_seconds=60,
                  indexers=(IndexerConfig("a", "http://a"), IndexerConfig("b", "http://b")),
                  routes=tuple(routes or [route()]), mint_command=("echo",))


def burn(txid="tx1", amount=100, sender="kaspatest:alice", age=600, accepted=True, tick="DOGK"):
    return Burn(txid=txid, tick=tick, sender=sender, amount=amount, accepted=accepted, timestamp=NOW - age)


class FakeIndexer:
    def __init__(self, name, burns=None, fail=False):
        self.name, self.burns, self.fail = name, list(burns or []), fail

    def burns_to(self, tick, burn_address, max_pages=20):
        if self.fail:
            raise IndexerError(f"{self.name} down")
        return list(self.burns)


class FakeMinter:
    def __init__(self, results=None):
        self.calls = []
        self.results = list(results or [])

    def mint(self, covenant_id, to, amount, burn_txid):
        self.calls.append((covenant_id, to, amount, burn_txid))
        if self.results:
            return self.results.pop(0)
        return MintResult("minted", txid=f"mint-{burn_txid}")


class Harness:
    def __init__(self, burns_a, burns_b=None, minter=None, routes=None, fail_b=False):
        self.tmp = tempfile.TemporaryDirectory()
        db = os.path.join(self.tmp.name, "b.sqlite")
        self.cfg = config(db, routes)
        self.ledger = Ledger(db)
        self.ix = [FakeIndexer("a", burns_a), FakeIndexer("b", burns_a if burns_b is None else burns_b, fail=fail_b)]
        self.minter = minter or FakeMinter()
        self.alerts = []
        self.bridge = Bridge(self.cfg, self.ledger, self.ix, self.minter, self.alerts.append, clock=lambda: NOW)


class BridgeTests(unittest.TestCase):
    def test_happy_path_mints_once_to_sender(self):
        h = Harness([burn()])
        s = h.bridge.run_once()
        self.assertEqual(s["minted"], 1)
        self.assertEqual(h.minter.calls, [("cov123", "kaspatest:alice", 100, "tx1")])
        # second poll sees the same burn again: no second mint
        s = h.bridge.run_once()
        self.assertEqual(s["minted"], 0)
        self.assertEqual(len(h.minter.calls), 1)
        self.assertEqual(h.ledger.get("tx1")["status"], "minted")

    def test_too_fresh_burn_waits(self):
        h = Harness([burn(age=10)])
        self.assertEqual(h.bridge.run_once()["minted"], 0)
        self.assertEqual(h.minter.calls, [])

    def test_rejected_op_ignored(self):
        h = Harness([burn(accepted=False)])
        h.bridge.run_once()
        self.assertEqual(h.minter.calls, [])

    def test_outside_window_ignored(self):
        h = Harness([burn(age=20_000)])
        h.bridge.run_once()
        self.assertEqual(h.minter.calls, [])

    def test_indexer_conflict_pauses(self):
        h = Harness([burn(amount=100)], [burn(amount=999)])
        h.bridge.run_once()
        self.assertTrue(h.ledger.paused())
        self.assertEqual(h.minter.calls, [])
        self.assertTrue(any("PAUSED" in a for a in h.alerts))

    def test_burn_on_one_indexer_only_is_not_minted(self):
        h = Harness([burn()], [])
        h.bridge.run_once()
        self.assertEqual(h.minter.calls, [])

    def test_indexer_down_does_nothing(self):
        h = Harness([burn()], fail_b=True)
        h.bridge.run_once()
        self.assertEqual(h.minter.calls, [])

    def test_failed_mint_retries_then_succeeds(self):
        h = Harness([burn()], minter=FakeMinter([MintResult("failed", error="node busy")]))
        h.bridge.run_once()
        self.assertEqual(h.ledger.get("tx1")["status"], "failed")
        h.bridge.run_once()
        self.assertEqual(h.ledger.get("tx1")["status"], "minted")
        self.assertEqual(len(h.minter.calls), 2)

    def test_unknown_mint_outcome_retries_the_same_burn_after_a_cool_down(self):
        h = Harness([burn("tx1"), burn("tx2")], minter=FakeMinter([MintResult("unknown", error="timeout")]))
        h.bridge.run_once()
        self.assertEqual(h.ledger.get("tx1")["status"], "failed")
        self.assertFalse(h.ledger.paused())
        h.bridge.run_once()                      # still cooling down: no new mint
        self.assertEqual(len(h.minter.calls), 1)
        h.bridge._mint_next = 0.0                # cool-down over
        h.bridge.run_once()
        self.assertEqual([c[3] for c in h.minter.calls], ["tx1", "tx1", "tx2"])  # tx1 retried first
        self.assertEqual(h.ledger.get("tx1")["status"], "minted")
        self.assertEqual(h.ledger.get("tx2")["status"], "minted")

    def test_unknown_mint_outcome_pauses_after_repeated_tries(self):
        from bridge.service import UNKNOWN_RETRIES
        h = Harness([burn("tx1")], minter=FakeMinter([MintResult("unknown", error="timeout")] * UNKNOWN_RETRIES))
        for _ in range(UNKNOWN_RETRIES):
            h.bridge._mint_next = 0.0
            h.bridge.run_once()
        self.assertEqual(h.ledger.get("tx1")["status"], "needs_review")
        self.assertTrue(h.ledger.paused())
        h.bridge._mint_next = 0.0
        h.bridge.run_once()
        self.assertEqual(len(h.minter.calls), UNKNOWN_RETRIES)

    def test_hand_check_from_the_payout_tool_pauses_at_once(self):
        err = "the reserve coin is spent but the pending payout's coin is not there; check by hand"
        h = Harness([burn("tx1")], minter=FakeMinter([MintResult("unknown", error=err)]))
        h.bridge.run_once()
        self.assertEqual(h.ledger.get("tx1")["status"], "needs_review")
        self.assertTrue(h.ledger.paused())

    def test_crash_mid_mint_parks_burn_on_restart(self):
        h = Harness([burn()])
        h.bridge._discover(h.cfg.routes[0])
        self.assertTrue(h.ledger.claim_for_mint("tx1"))  # simulate: claimed, then process died
        h.bridge.startup()
        self.assertEqual(h.ledger.get("tx1")["status"], "needs_review")
        self.assertTrue(h.ledger.paused())
        h.bridge.run_once()
        self.assertEqual(h.minter.calls, [])

    def test_allowance_cap_pauses(self):
        h = Harness([burn("tx1", amount=600), burn("tx2", amount=600)])
        h.bridge.run_once()
        self.assertEqual(len(h.minter.calls), 1)
        self.assertTrue(h.ledger.paused())
        self.assertEqual(h.ledger.get("tx2")["status"], "verified")

    def test_wrong_tick_ignored(self):
        h = Harness([burn(tick="NACHO")])
        h.bridge.run_once()
        self.assertEqual(h.minter.calls, [])

    def test_manual_pause_stops_minting(self):
        h = Harness([burn()])
        h.ledger.pause("test")
        h.bridge.run_once()
        self.assertEqual(h.minter.calls, [])
        h.ledger.resume()
        h.bridge.run_once()
        self.assertEqual(len(h.minter.calls), 1)

    def test_multi_token_routes(self):
        r2 = route(tick="NACHO", kcc20_covenant_id="cov-nacho")
        h = Harness([burn("tx1")], routes=[route(), r2])
        h.bridge.run_once()
        # the fake indexer returns the same DOGK burn for both routes; only the DOGK route accepts it
        self.assertEqual(h.minter.calls, [("cov123", "kaspatest:alice", 100, "tx1")])


class IndexerTests(unittest.TestCase):
    def test_normalise(self):
        b = _normalise({"op": "transfer", "tick": "dogk", "amt": "5000", "from": "kaspa:a", "to": "kaspa:b",
                        "hashRev": "h1", "opAccept": "1", "opError": "", "mtsAdd": "1700000000000"})
        self.assertEqual((b.txid, b.tick, b.amount, b.accepted, b.timestamp), ("h1", "DOGK", 5000, True, 1700000000))
        self.assertIsNone(_normalise({"op": "mint", "amt": "1", "hashRev": "x", "from": "a"}))
        self.assertFalse(_normalise({"op": "transfer", "amt": "1", "hashRev": "x", "from": "a", "opAccept": "-1"}).accepted)

    def test_cross_check(self):
        agreed, problems = cross_check({"a": [burn("t1"), burn("t2")], "b": [burn("t1")]})
        self.assertEqual([b.txid for b in agreed], ["t1"])
        self.assertTrue(problems[0].startswith("lag:t2"))


class MinterTests(unittest.TestCase):
    def _run(self, script):
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(script)
        return CommandMinter((sys.executable, f.name)).mint("cov", "kaspa:x", 1, "tx")

    def test_ok(self):
        r = self._run('print("log line")\nprint(\'{"ok": true, "txid": "abc"}\')')
        self.assertEqual((r.status, r.txid), ("minted", "abc"))

    def test_failed_not_sent(self):
        r = self._run('print(\'{"ok": false, "sent": false, "error": "no utxo"}\')')
        self.assertEqual(r.status, "failed")

    def test_garbage_is_unknown(self):
        self.assertEqual(self._run('print("boom")').status, "unknown")

    def test_crash_is_unknown(self):
        self.assertEqual(self._run('raise SystemExit(3)').status, "unknown")


class ConfigTests(unittest.TestCase):
    def test_needs_an_indexer_and_the_on_chain_check(self):
        cfg = Config(**{**config("/tmp/x.sqlite").__dict__, "kaspa_api": "https://api-tn10.kaspa.org"})
        validate(Config(**{**cfg.__dict__, "indexers": cfg.indexers[:1]}))
        with self.assertRaises(ConfigError):
            validate(Config(**{**cfg.__dict__, "indexers": ()}))
        with self.assertRaises(ConfigError):
            validate(Config(**{**cfg.__dict__, "kaspa_api": None}))

    def test_burn_address_network(self):
        cfg = config("/tmp/x.sqlite", [route(burn_address="kaspa:mainnetaddr")])
        cfg = Config(**{**cfg.__dict__, "kaspa_api": "https://api-tn10.kaspa.org"})
        with self.assertRaises(ConfigError):
            validate(cfg)


if __name__ == "__main__":
    unittest.main()
