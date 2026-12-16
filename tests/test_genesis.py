import json
import tempfile
import unittest
from pathlib import Path

from bridge import genesis
from bridge.kaspa_address import p2pk_script_hex
from bridge.payout import PayoutError

ISSUER = bytes(range(1, 33))
META = '{"name":"DagKnight Dog","symbol":"DOGK","decimals":8}'


def request():
    return {"format": genesis.REQUEST_FORMAT, "network": "testnet-10", "feerate": 100, "fee_cap": 10 ** 8,
            "coin_value": 5 * 10 ** 7, "supply": 227 * 10 ** 15, "metadata": META,
            "funding": {"transaction_id": "aa" * 32, "index": 0, "value": 9 * 10 ** 8}}


def result(req):
    s = p2pk_script_hex(ISSUER)
    cov, did, gid = "cc" * 32, "d1" * 32, "e1" * 32
    born = req["funding"]["value"] - 1000
    change = born - req["coin_value"] - 5000
    return {
        "format": genesis.RESULT_FORMAT, "network": "testnet-10", "issuer": ISSUER.hex(), "metadata": META,
        "covenant_id": cov, "fees": 6000,
        "details": {"transaction_id": did, "payload": "00" + META.encode().hex(), "fee": 1000,
                    "inputs": [{"transaction_id": "aa" * 32, "index": 0, "spends": {"value": req["funding"]["value"]}}],
                    "outputs": [{"value": born, "script_public_key": s, "covenant_binding": None}]},
        "genesis": {"transaction_id": gid, "fee": 5000,
                    "inputs": [{"transaction_id": did, "index": 0, "spends": {"value": born}}],
                    "outputs": [{"value": req["coin_value"], "script_public_key": "rr",
                                 "covenant_binding": {"authorizing_input": 0, "covenant_id": cov}},
                                {"value": change, "script_public_key": s, "covenant_binding": None}]},
        "reserve": {"transaction_id": gid, "index": 0, "value": req["coin_value"], "amount": req["supply"],
                    "script_public_key_version": 0, "script_public_key": "rr"},
    }


class GenesisCheckTest(unittest.TestCase):
    def test_honest_result_passes(self):
        req = request()
        self.assertEqual(genesis.check_result(result(req), req, ISSUER), [])

    def test_tampering_is_caught(self):
        req = request()
        for change in (lambda g: g.update(metadata='{"name":"Other"}'),
                       lambda g: g["details"].update(payload="00"),
                       lambda g: g["details"]["outputs"].append({"value": 1, "script_public_key": "x", "covenant_binding": None}),
                       lambda g: g["genesis"]["inputs"][0].update(index=1),
                       lambda g: g["reserve"].update(amount=1),
                       lambda g: g["genesis"]["outputs"][1].update(script_public_key="20" + "00" * 32 + "ac")):
            g = result(req)
            change(g)
            self.assertTrue(genesis.check_result(g, req, ISSUER))

    def test_metadata_rules(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.json"
            p.write_text(json.dumps({"name": "DagKnight Dog", "symbol": "DOGK", "decimals": 8}))
            self.assertEqual(genesis.metadata_text(p), META)
            for bad in ({"decimals": 8}, {"name": "x" * 49}, {"symbol": "DOGK", "decimals": 19}):
                p.write_text(json.dumps(bad))
                with self.assertRaises(PayoutError):
                    genesis.metadata_text(p)


if __name__ == "__main__":
    unittest.main()
