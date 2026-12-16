import json
import os
import tempfile
import unittest

from bridge.indexer import Burn
from bridge.kaspa_address import encode
from bridge.l1verify import BAD, OK, UNAVAILABLE, ScriptError, check_burn_tx, p2sh_address, parse_envelope
from bridge.ledger import Ledger
from bridge.service import Bridge
from tests.test_bridge import NOW, FakeIndexer, FakeMinter, burn, config, route

NET = "testnet-10"
KEY = bytes(range(1, 33))
SENDER = encode("kaspatest", 0, KEY)
BURN_ADDR = "kaspatest:qq" + "q" * 58


def push(data: bytes) -> bytes:
    if len(data) <= 75:
        return bytes([len(data)]) + data
    if len(data) <= 255:
        return b"\x4c" + bytes([len(data)]) + data
    return b"\x4d" + len(data).to_bytes(2, "little") + data


def op_json(**kw):
    doc = {"p": "krc-20", "op": "transfer", "tick": "DOGK", "amt": "500", "to": BURN_ADDR}
    doc.update(kw)
    return json.dumps(doc, separators=(",", ":")).encode()


def redeem(payload: bytes, key=KEY, middle=b"", extra=b"") -> bytes:
    return b"\x20" + key + b"\xac" + middle + b"\x00\x63" + push(b"kasplex") + extra + b"\x00" + push(payload) + b"\x68"


def sigscript(red: bytes, sig=b"\x11" * 65, tail=b"") -> str:
    return (push(sig) + push(red) + tail).hex()


def tx(red=None, sig_hex=None, accepted=True, address=None):
    red = red if red is not None else redeem(op_json())
    return {"is_accepted": accepted, "inputs": [
        {"signature_script": sig_hex if sig_hex is not None else sigscript(red),
         "previous_outpoint_address": address or p2sh_address(red, NET)},
        {"signature_script": push(b"\x22" * 65).hex(), "previous_outpoint_address": SENDER},
    ]}


def check(t, amount=500, sender=SENDER, tick="DOGK"):
    return check_burn_tx(t, NET, tick, BURN_ADDR, sender, amount)


class EnvelopeTests(unittest.TestCase):
    def test_the_standard_transfer_passes(self):
        self.assertIsNone(check(tx()))

    def test_long_payloads_and_the_optional_marker_pass(self):
        red = redeem(op_json(), extra=b"\x51" + push(b"x"))
        self.assertIsNone(check(tx(red)))
        self.assertIsNone(check(tx(redeem(op_json(pad="y" * 300)))))

    def test_the_september_forgery_shapes_fail(self):
        # OP_NOT right after the signature check, inside the redeem script
        self.assertTrue(check(tx(redeem(op_json(), middle=b"\x91"))))
        # an extra opcode after the redeem script push
        red = redeem(op_json())
        self.assertTrue(check(tx(red, sig_hex=sigscript(red, tail=b"\x91"))))
        # an empty signature
        self.assertTrue(check(tx(red, sig_hex=sigscript(red, sig=b""))))

    def test_wrong_details_fail(self):
        self.assertIn("ticker", check(tx(redeem(op_json(tick="NACHO")))))
        self.assertIn("burn address", check(tx(redeem(op_json(to=SENDER)))))
        self.assertIn("amount", check(tx(), amount=501))
        self.assertIn("amount", check(tx(redeem(op_json(amt="5e2")))))
        self.assertIn("signed by", check(tx(), sender=encode("kaspatest", 0, bytes(32))))
        self.assertIn("transfer", check(tx(redeem(op_json(op="mint")))))
        self.assertIn("accepted", check(tx(accepted=False)))
        self.assertIn("script hash", check(tx(address=SENDER)))

    def test_repeated_keys_and_two_inscriptions_fail(self):
        dup = b'{"p":"krc-20","op":"transfer","tick":"DOGK","amt":"500","to":"x","to":"' + BURN_ADDR.encode() + b'"}'
        self.assertIn("repeated", check(tx(redeem(dup))))
        t = tx()
        t["inputs"].append(dict(t["inputs"][0]))
        self.assertIn("2 Kasplex", check(t))

    def test_non_inscription_inputs_are_ignored(self):
        self.assertIsNone(parse_envelope(push(b"\x22" * 65)))
        with self.assertRaises(ScriptError):
            parse_envelope(push(b"\x11" * 65) + push(redeem(op_json(), key=KEY + b"\x00")[:-1]))


class FakeVerifier:
    def __init__(self, status=OK, why=""):
        self.status, self.why, self.calls = status, why, []

    def verify(self, b, burn_address):
        self.calls.append(b.txid)
        return self.status, self.why


class BridgeWithVerifierTests(unittest.TestCase):
    def make(self, status):
        self.tmp = tempfile.TemporaryDirectory()
        db = os.path.join(self.tmp.name, "b.sqlite")
        self.ledger = Ledger(db)
        self.minter = FakeMinter()
        self.alerts = []
        self.verifier = FakeVerifier(status, "forged")
        ix = [FakeIndexer("kasplex", [burn()])]
        return Bridge(config(db), self.ledger, ix, self.minter, self.alerts.append, clock=lambda: NOW,
                      verifier=self.verifier)

    def test_ok_burn_is_paid_and_checked_once(self):
        b = self.make(OK)
        self.assertEqual(b.run_once()["minted"], 1)
        b.run_once()
        self.assertEqual(self.verifier.calls, ["tx1"])

    def test_bad_burn_pauses_and_pays_nothing(self):
        b = self.make(BAD)
        s = b.run_once()
        self.assertEqual(s["minted"], 0)
        self.assertIn("on-chain check failed", s["paused"])
        self.assertEqual(self.minter.calls, [])

    def test_unavailable_waits(self):
        b = self.make(UNAVAILABLE)
        s = b.run_once()
        self.assertEqual((s["minted"], s["paused"]), (0, None))
        self.verifier.status = OK
        self.assertEqual(b.run_once()["minted"], 1)


if __name__ == "__main__":
    unittest.main()


class RealPayloadBurnTests(unittest.TestCase):
    def setUp(self):
        from pathlib import Path
        self.f = json.loads((Path(__file__).parent / "fixtures" / "tn10_payload_burn.json").read_text())

    def run_check(self, tx=None, **kw):
        f = self.f
        args = dict(tick=f["tick"], burn_address=f["burn_address"], sender=f["sender"], amount=f["amount"])
        args.update(kw)
        return check_burn_tx(tx or f["tx"], NET, args["tick"], args["burn_address"], args["sender"], args["amount"])

    def test_the_real_burn_passes(self):
        self.assertIsNone(self.run_check())

    def test_tampered_copies_fail(self):
        import copy
        self.assertIn("amount", self.run_check(amount=self.f["amount"] + 1))
        self.assertIn("ticker", self.run_check(tick="DOGK"))
        self.assertIn("belongs to", self.run_check(sender=SENDER))
        t = copy.deepcopy(self.f["tx"])
        t["inputs"][0]["signature_script"] = t["inputs"][0]["signature_script"][:-2] + "02"
        self.assertIn("SIGHASH_ALL", self.run_check(t))
        t = copy.deepcopy(self.f["tx"])
        t["inputs"][0]["previous_outpoint_address"] = p2sh_address(b"x", NET)
        self.assertIn("normal (Schnorr or ECDSA)", self.run_check(t))
        t = copy.deepcopy(self.f["tx"])
        t["payload"] = json.dumps({"p": "krc-20", "op": "transfer", "tick": "TFMVV", "amt": "10000000000",
                                   "to": "kaspatest:x"}).encode().hex()
        self.assertIn("burn address", self.run_check(t))


class EcdsaTests(unittest.TestCase):
    def test_ecdsa_payload_burn_passes(self):
        from pathlib import Path
        f = json.loads((Path(__file__).parent / "fixtures" / "tn10_payload_burn.json").read_text())
        key = b"\x03" + bytes(range(40, 72))
        sender = encode("kaspatest", 1, key)
        t = json.loads(json.dumps(f["tx"]))
        t["inputs"][0]["previous_outpoint_address"] = sender
        self.assertIsNone(check_burn_tx(t, NET, f["tick"], f["burn_address"], sender, f["amount"]))

    def test_ecdsa_envelope_burn_passes_and_mixed_forms_fail(self):
        key = b"\x02" + KEY
        red = b"\x21" + key + b"\xab" + b"\x00\x63" + push(b"kasplex") + b"\x00" + push(op_json()) + b"\x68"
        self.assertIsNone(check(tx(red), sender=encode("kaspatest", 1, key)))
        bad = b"\x21" + key + b"\xac" + b"\x00\x63" + push(b"kasplex") + b"\x00" + push(op_json()) + b"\x68"
        self.assertTrue(check(tx(bad), sender=encode("kaspatest", 1, key)))
