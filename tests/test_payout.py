import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bridge import payout
from bridge.kaspa_address import AddressError, decode, encode, p2pk_script_hex, x_only_owner

ISSUER = bytes(range(1, 33))
HOLDER = bytes(range(101, 133))
ISSUER_ADDR = encode("kaspatest", 0, ISSUER)
HOLDER_ADDR = encode("kaspatest", 0, HOLDER)
COV = "cc" * 32
SUPPLY = 227_000_000_000_000_000


def reserve_coin(txid="aa" * 32, index=1, amount=SUPPLY, script="r0"):
    return {"transaction_id": txid, "index": index, "value": 50_000_000, "amount": amount,
            "script_public_key_version": 0, "script_public_key": script}


def node_entry(coin, covenant=None, script=None):
    return {"outpoint": {"transactionId": coin["transaction_id"], "index": coin["index"]},
            "utxoEntry": {"amount": coin["value"], "covenantId": covenant,
                          "scriptPublicKey": {"version": 0, "script": script or coin["script_public_key"]}}}


def fake_result(request, state, fee=40_000):
    """What the Rust builder writes, made consistent with the request."""
    txid = format(abs(hash(request["burn_txid"])), "x").rjust(64, "0")[:64]
    r = state["reserve"]
    cv = request["coin_value"]
    payer = request["payer"]
    left = r["amount"] - request["amount"]
    after_script = f"r{left}"
    holder_script = f"h{request['recipient'][:6]}"
    sweep = request.get("sweep") or []
    change = r["value"] + payer["value"] + sum(c["value"] for c in sweep) - 2 * cv - fee
    issuer_script = p2pk_script_hex(ISSUER)
    return {
        "format": payout.RESULT_FORMAT, "network": request["network"], "burn_txid": request["burn_txid"],
        "covenant_id": request["covenant_id"], "issuer": ISSUER.hex(), "recipient": request["recipient"],
        "recipient_scheme": request.get("recipient_scheme", "schnorr"),
        "amount": request["amount"], "fee": fee,
        "reserve_before": dict(r),
        "holder_coin": {"transaction_id": txid, "index": 0, "value": cv, "amount": request["amount"],
                        "script_public_key_version": 0, "script_public_key": holder_script},
        "reserve_after": {"transaction_id": txid, "index": 1, "value": cv, "amount": left,
                          "script_public_key_version": 0, "script_public_key": after_script},
        "payer_after": {"transaction_id": txid, "index": 2, "value": change,
                        "script_public_key_version": 0, "script_public_key": issuer_script},
        "transaction": {
            "transaction_id": txid, "version": 1, "lock_time": 0, "subnetwork_id": "00" * 20, "gas": 0,
            "payload": "", "mass": 1000,
            "inputs": [
                {"transaction_id": r["transaction_id"], "index": r["index"], "sequence": 0, "sig_op_count": 0,
                 "compute_budget": 10, "signature_script": "00",
                 "spends": {"value": r["value"], "script_public_key_version": 0,
                            "script_public_key": r["script_public_key"], "covenant_id": request["covenant_id"]}},
                {"transaction_id": payer["transaction_id"], "index": payer["index"], "sequence": 0,
                 "sig_op_count": 0, "compute_budget": 1, "signature_script": "00",
                 "spends": {"value": payer["value"], "script_public_key_version": 0,
                            "script_public_key": issuer_script, "covenant_id": None}},
            ] + [
                {"transaction_id": c["transaction_id"], "index": c["index"], "sequence": 0, "sig_op_count": 0,
                 "compute_budget": 1, "signature_script": "00",
                 "spends": {"value": c["value"], "script_public_key_version": 0,
                            "script_public_key": issuer_script, "covenant_id": None}} for c in sweep
            ],
            "outputs": [
                {"value": cv, "script_public_key_version": 0, "script_public_key": holder_script,
                 "covenant_binding": {"authorizing_input": 0, "covenant_id": request["covenant_id"]}},
                {"value": cv, "script_public_key_version": 0, "script_public_key": after_script,
                 "covenant_binding": {"authorizing_input": 0, "covenant_id": request["covenant_id"]}},
                {"value": change, "script_public_key_version": 0, "script_public_key": issuer_script,
                 "covenant_binding": None},
            ],
        },
    }


class FakeNode:
    """UTXO sets by address; address of a script is just 'addr:<script>'."""

    def __init__(self):
        self.coins = {}          # address -> list of entries
        self.submitted = []
        self.answer = "accept"   # accept | refuse | lost | accept-unseen

    def address_of(self, version, script):
        return f"addr:{script}"

    def put(self, address, entry):
        self.coins.setdefault(address, []).append(entry)

    async def utxos(self, address):
        return list(self.coins.get(address, []))

    async def fee_estimate(self):
        return {"priorityBucket": {"feerate": 1.2}}

    async def submit(self, tx, entries):
        self.submitted.append(tx["transaction_id"])
        if self.answer == "refuse":
            return False, "Rejected transaction: fee too low"
        if self.answer == "lost":
            raise payout.NoAnswer("connection reset")
        # Spend the inputs, create the outputs.
        spent = {(i["transaction_id"], i["index"]) for i in tx["inputs"]}
        for addr in self.coins:
            self.coins[addr] = [e for e in self.coins[addr]
                                if (e["outpoint"]["transactionId"], e["outpoint"]["index"]) not in spent]
        if self.answer != "accept-unseen":
            for n, o in enumerate(tx["outputs"]):
                coin = {"transaction_id": tx["transaction_id"], "index": n, "value": o["value"],
                        "script_public_key": o["script_public_key"]}
                cov = o["covenant_binding"]["covenant_id"] if o["covenant_binding"] else None
                addr = ISSUER_ADDR if o["script_public_key"] == p2pk_script_hex(ISSUER) else f"addr:{o['script_public_key']}"
                self.put(addr, node_entry(coin, cov))
        return True, tx["transaction_id"]


class PayoutTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = Path(self.dir.name)
        self.cfg = payout.PayoutConfig(
            network="testnet-10", builder=d / "b", key_file=d / "k", state_file=d / "reserve.json",
            issuer_address=ISSUER_ADDR, coin_value=50_000_000, max_feerate=1000, fee_cap=100_000_000,
            wait_seconds=0)
        payout.init_state(self.cfg.state_file, "testnet-10", COV, reserve_coin())
        self.node = FakeNode()
        r = reserve_coin()
        self.node.put("addr:r0", node_entry(r, COV))
        payer = {"transaction_id": "bb" * 32, "index": 0, "value": 10 * 100_000_000,
                 "script_public_key": p2pk_script_hex(ISSUER)}
        self.node.put(ISSUER_ADDR, node_entry(payer))
        self.builds = []

        def builder(cfg, request, workdir):
            self.builds.append(request)
            return fake_result(request, payout.load_state(cfg.state_file))

        self.patch = mock.patch.object(payout, "run_builder", side_effect=builder)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.dir.cleanup()

    def pay(self, amount=500, burn="11" * 32, to=HOLDER_ADDR):
        return asyncio.run(payout.pay(self.cfg, self.node, COV, to, amount, burn))

    def state(self):
        return payout.load_state(self.cfg.state_file)

    def test_two_payouts_in_a_row_move_the_reserve(self):
        t1 = self.pay(500, "11" * 32)
        s = self.state()
        self.assertIsNone(s["pending"])
        self.assertEqual(s["reserve"]["amount"], SUPPLY - 500)
        self.assertEqual(s["reserve"]["transaction_id"], t1)
        t2 = self.pay(7, "22" * 32)
        self.assertNotEqual(t1, t2)
        self.assertEqual(self.state()["reserve"]["amount"], SUPPLY - 507)
        self.assertEqual(len(self.state()["history"]), 2)
        self.assertEqual(self.builds[0]["recipient"], HOLDER.hex())
        self.assertEqual(self.builds[0]["feerate"], 100)

    def test_an_ecdsa_holder_is_paid_by_key_hash_scheme(self):
        key = b"\x02" + HOLDER
        self.pay(42, "33" * 32, to=encode("kaspatest", 1, key))
        req = self.builds[-1]
        self.assertEqual((req["recipient"], req["recipient_scheme"]), (key.hex(), "ecdsa"))

    def test_holders_deposits_are_swept_into_payouts(self):
        for i in range(12):
            dep = {"transaction_id": f"{i:02x}" * 32, "index": 0, "value": 50_000_000,
                   "script_public_key": p2pk_script_hex(ISSUER)}
            self.node.put(ISSUER_ADDR, node_entry(dep))
        self.pay(500, "11" * 32)
        self.assertEqual(len(self.builds[-1]["sweep"]), payout.MAX_SWEEP)
        self.assertEqual(self.builds[-1]["payer"]["value"], 10 * 100_000_000)
        left = [e for e in self.node.coins[ISSUER_ADDR] if e["utxoEntry"]["amount"] == 50_000_000]
        self.assertEqual(len(left), 2)

    def test_many_small_coins_can_pay_without_a_big_one(self):
        self.node.coins[ISSUER_ADDR] = []
        for i in range(4):
            dep = {"transaction_id": f"{i:02x}" * 32, "index": 0, "value": 50_000_000,
                   "script_public_key": p2pk_script_hex(ISSUER)}
            self.node.put(ISSUER_ADDR, node_entry(dep))
        self.pay(500, "11" * 32)
        req = self.builds[-1]
        self.assertEqual(1 + len(req["sweep"]), 3)

    def test_the_same_burn_is_never_paid_twice(self):
        t1 = self.pay(500, "11" * 32)
        t2 = self.pay(500, "11" * 32)
        self.assertEqual(t1, t2)
        self.assertEqual(len(self.node.submitted), 1)
        self.assertEqual(self.state()["reserve"]["amount"], SUPPLY - 500)

    def test_a_refused_payout_sends_nothing_and_clears_pending(self):
        self.node.answer = "refuse"
        with self.assertRaises(payout.PayoutError) as e:
            self.pay()
        self.assertFalse(e.exception.sent)
        self.assertIsNone(self.state()["pending"])
        self.assertEqual(self.state()["reserve"]["amount"], SUPPLY)

    def test_a_lost_answer_keeps_pending_and_the_retry_resubmits_the_same_transaction(self):
        self.node.answer = "lost"
        with self.assertRaises(payout.PayoutError) as e:
            self.pay(500, "11" * 32)
        self.assertTrue(e.exception.sent)
        pending = self.state()["pending"]
        self.assertIsNotNone(pending)
        self.node.answer = "accept"
        txid = self.pay(500, "11" * 32)
        self.assertEqual(txid, pending["transaction"]["transaction_id"])
        self.assertEqual(self.node.submitted, [txid, txid])
        self.assertEqual(len(self.builds), 1, "no second transaction is ever built")
        self.assertIsNone(self.state()["pending"])

    def test_a_pending_payout_of_another_burn_is_finished_first(self):
        self.node.answer = "lost"
        with self.assertRaises(payout.PayoutError):
            self.pay(500, "11" * 32)
        self.node.answer = "accept"
        self.pay(9, "22" * 32)
        s = self.state()
        self.assertEqual([h["burn_txid"] for h in s["history"]], ["11" * 32, "22" * 32])
        self.assertEqual(s["reserve"]["amount"], SUPPLY - 509)

    def test_accepted_but_not_seen_is_unknown(self):
        self.node.answer = "accept-unseen"
        with self.assertRaises(payout.PayoutError) as e:
            self.pay()
        self.assertTrue(e.exception.sent)
        self.assertIsNotNone(self.state()["pending"])

    def test_missing_reserve_or_payer_sends_nothing(self):
        self.node.coins["addr:r0"] = []
        with self.assertRaises(payout.PayoutError) as e:
            self.pay()
        self.assertFalse(e.exception.sent)
        self.node.coins["addr:r0"] = [node_entry(reserve_coin(), COV)]
        self.node.coins[ISSUER_ADDR] = []
        with self.assertRaises(payout.PayoutError) as e:
            self.pay()
        self.assertFalse(e.exception.sent)
        self.assertEqual(self.builds, [])

    def test_a_reserve_coin_with_another_covenant_is_refused(self):
        self.node.coins["addr:r0"] = [node_entry(reserve_coin(), "dd" * 32)]
        with self.assertRaises(payout.PayoutError):
            self.pay()

    def test_bad_requests_are_refused_before_anything(self):
        for kwargs in ({"amount": 0}, {"amount": SUPPLY + 1}, {"to": ISSUER_ADDR},
                       {"to": encode("kaspa", 0, HOLDER)}, {"to": encode("kaspatest", 8, HOLDER)}):
            with self.assertRaises(payout.PayoutError):
                self.pay(**{"amount": 5, **kwargs})
        with self.assertRaises(payout.PayoutError):
            asyncio.run(payout.pay(self.cfg, self.node, "ee" * 32, HOLDER_ADDR, 5, "11" * 32))
        self.assertEqual(self.builds, [])

    def test_a_builder_result_that_differs_from_the_request_is_not_sent(self):
        def bad(cfg, request, workdir):
            result = fake_result(request, payout.load_state(cfg.state_file))
            result["transaction"]["outputs"][0]["value"] += 1
            return result
        self.patch.stop()
        with mock.patch.object(payout, "run_builder", side_effect=bad):
            with self.assertRaises(payout.PayoutError) as e:
                self.pay()
        self.patch.start()
        self.assertFalse(e.exception.sent)
        self.assertEqual(self.node.submitted, [])
        self.assertIsNone(self.state()["pending"])


class CheckResultTest(unittest.TestCase):
    def setUp(self):
        self.state = {"format": payout.STATE_FORMAT, "network": "testnet-10", "covenant_id": COV,
                      "reserve": reserve_coin(), "pending": None, "history": []}
        cfg = payout.PayoutConfig("testnet-10", Path("."), Path("k"), Path("s"), ISSUER_ADDR, 50_000_000, 1000,
                                  100_000_000)
        payer = {"transaction_id": "bb" * 32, "index": 0, "value": 10 ** 9}
        self.request = payout.make_request(cfg, self.state, payer, HOLDER, 500, "11" * 32, 100)

    def test_the_honest_result_passes(self):
        self.assertEqual(payout.check_result(fake_result(self.request, self.state), self.request, self.state, ISSUER), [])

    def test_each_tampering_is_caught(self):
        def tampered(change):
            result = fake_result(self.request, self.state)
            change(result)
            return payout.check_result(result, self.request, self.state, ISSUER)

        self.assertTrue(tampered(lambda r: r.update(recipient="00" * 32)))
        self.assertTrue(tampered(lambda r: r.update(amount=501)))
        self.assertTrue(tampered(lambda r: r.update(fee=3 * 10 ** 8)))
        self.assertTrue(tampered(lambda r: r["reserve_after"].update(amount=SUPPLY)))
        self.assertTrue(tampered(lambda r: r["transaction"]["outputs"][2].update(script_public_key="20" + "00" * 32 + "ac")))
        self.assertTrue(tampered(lambda r: r["transaction"]["outputs"][1].update(covenant_binding=None)))
        self.assertTrue(tampered(lambda r: r["transaction"]["inputs"][0].update(index=5)))
        self.assertTrue(tampered(lambda r: r["transaction"].update(payload="ff")))


class ReserveFromChainTest(unittest.TestCase):
    def test_the_unspent_issuer_coin_is_found(self):
        def out(owner, amount, script):
            return {"value": 5, "script_public_key_version": 0, "script_public_key": script,
                    "state": {"contract": "KCC20", "owner": owner.hex(), "amount": amount}}
        chain = {"covenant_id": COV, "steps": [
            {"transaction_id": "a1" * 32, "inputs": [], "outputs": [out(ISSUER, SUPPLY, "s1")]},
            {"transaction_id": "a2" * 32, "inputs": [{"transaction_id": "a1" * 32, "index": 0}],
             "outputs": [out(HOLDER, 10, "s2"), out(ISSUER, SUPPLY - 10, "s3")]},
        ]}
        covenant, reserve = payout.reserve_from_chain(chain, ISSUER)
        self.assertEqual(covenant, COV)
        self.assertEqual((reserve["transaction_id"], reserve["index"], reserve["amount"]), ("a2" * 32, 1, SUPPLY - 10))
        chain["steps"][1]["outputs"].append(out(ISSUER, 1, "s4"))
        with self.assertRaises(payout.PayoutError):
            payout.reserve_from_chain(chain, ISSUER)


class AddressTest(unittest.TestCase):
    def test_real_addresses_round_trip(self):
        for a in ["kaspa:qr760ctc2ygmpart0lae90v9hwhzu0klf7dp9x4tgp78mvd89k4c2gsxlf5fj",
                  "kaspatest:qr9qu3z2cfv03506hxwct55hz00acg0wynz2c733cnhy0t9v0d4kg8gzyrlea"]:
            self.assertEqual(str(decode(a)), a)
            self.assertEqual(decode(a).version, 0)

    def test_bad_addresses(self):
        good = "kaspa:qr760ctc2ygmpart0lae90v9hwhzu0klf7dp9x4tgp78mvd89k4c2gsxlf5fj"
        for bad in [good[:-1] + "k", good.replace("kaspa:", "kaspb:"), good + " ", "kaspa:", "nonsense"]:
            with self.assertRaises(AddressError):
                decode(bad)

    def test_network_and_kind(self):
        self.assertEqual(x_only_owner(HOLDER_ADDR, "testnet-10"), HOLDER)
        with self.assertRaises(AddressError):
            x_only_owner(HOLDER_ADDR, "mainnet")
        with self.assertRaises(AddressError):
            x_only_owner(encode("kaspatest", 8, HOLDER), "testnet-10")


if __name__ == "__main__":
    unittest.main()
