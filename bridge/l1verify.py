"""The bridge's own check of each burn, read straight from Kaspa (not from a KRC-20 indexer).

Kasplex decides whether a KRC-20 transfer is valid under the token rules (balances). This
module checks independently that the transfer really exists on chain and really was signed by
the address that gets paid, so a fault in an indexer (like the September 2026 forged-transfer
bug, where an extra opcode flipped a failed signature check) cannot make the bridge pay.

Kasplex reads a transfer from one of two places, and so does this check:

 1. Payload form (what KasWare sends today): the JSON is the transaction's payload and the
    sender is the address of the coin spent by input 0 (go-krc20d parsePayloadOpData). The
    burn passes when input 0 spends a normal Schnorr or ECDSA pay-to-public-key coin of the sender and
    its signature script is exactly one SIGHASH_ALL signature (so the owner signed this whole
    transaction, payload included), and no input also carries an inscription.

 2. Commit-reveal form (older wallets). A burn passes only when its reveal transaction:
  - has exactly one input that carries a Kasplex inscription, and that input's signature script
    is exactly  <one signature push> <redeem script push>  and nothing else;
  - the redeem script is exactly the standard single-key form
        OP_DATA_32 <x-only key> OP_CHECKSIG OP_FALSE OP_IF "kasplex" [OP_1 <data>] OP_0 <json> [OP_1 <data>] OP_ENDIF
    so the script's result is the result of the signature check and nothing can flip it;
  - the coin it spends is the pay-to-script-hash of that redeem script;
  - the JSON is a single transfer of the route's ticker, of the burned amount, to the burn
    address, with no repeated keys;
  - the address of the key is the sender the indexer reported.
The network accepted the transaction, so the signature check passed: the key's owner signed.
"""

from __future__ import annotations

import hashlib
import json
import urllib.parse
import urllib.request

from .kaspa_address import (PREFIXES, VERSION_ECDSA, VERSION_SCHNORR, VERSION_SCRIPT_HASH, AddressError, decode,
                            encode)

OK, BAD, UNAVAILABLE = "ok", "bad", "unavailable"
HEADER = b"kasplex"


class ScriptError(ValueError):
    pass


def _pushes(script: bytes) -> list[tuple[int, bytes | None]]:
    """The script as (opcode, data) pairs; data is None for a non-push opcode."""
    out, i = [], 0
    while i < len(script):
        op = script[i]
        i += 1
        if 0x01 <= op <= 0x4b:
            n = op
        elif op == 0x4c:
            if i + 1 > len(script):
                raise ScriptError("truncated push")
            n = script[i]
            i += 1
        elif op == 0x4d:
            if i + 2 > len(script):
                raise ScriptError("truncated push")
            n = int.from_bytes(script[i:i + 2], "little")
            i += 2
        else:
            out.append((op, None))
            continue
        if i + n > len(script):
            raise ScriptError("truncated push")
        out.append((op, script[i:i + n]))
        i += n
    return out


def parse_envelope(signature_script: bytes) -> tuple[bytes, bytes, dict] | None:
    """(x-only key, redeem script, operation JSON) of a strict single-key Kasplex input;
    None when the input is no Kasplex inscription at all. Raises ScriptError when it looks like
    one but is not exactly the standard form."""
    parts = _pushes(signature_script)
    if len(parts) != 2 or any(data is None for _, data in parts):
        if any(data and HEADER in data for _, data in parts if data):
            raise ScriptError("signature script is not exactly <signature> <redeem script>")
        return None
    (_, sig), (_, redeem) = parts
    if HEADER not in redeem:
        return None
    if len(sig) not in (64, 65):
        raise ScriptError("the signature push is not a Schnorr signature")
    r = _pushes(redeem)
    single = (r[0][0] == 0x20 and r[1:2] == [(0xac, None)]) or (r[0][0] == 0x21 and r[1:2] == [(0xab, None)])
    if (len(r) < 7 or not single or r[2] != (0x00, None)
            or r[3] != (0x63, None) or r[4] != (0x07, HEADER) or r[-1] != (0x68, None)):
        raise ScriptError("redeem script is not <key> CHECKSIG(ECDSA) FALSE IF 'kasplex' ... ENDIF")
    key = r[0][1]
    body = r[5:-1]
    payload, i = None, 0
    while i < len(body):
        op, _ = body[i]
        if i + 1 >= len(body) or body[i + 1][1] is None:
            raise ScriptError("unexpected opcode in the inscription")
        if op == 0x00 and payload is None:
            payload = body[i + 1][1]
        elif op != 0x51:
            raise ScriptError("unexpected opcode in the inscription")
        i += 2
    if payload is None or len(body) > 4:
        raise ScriptError("no single JSON payload")

    doc = _strict_json(payload)
    return key, redeem, doc


def p2sh_address(redeem: bytes, network: str) -> str:
    return encode(PREFIXES[network], VERSION_SCRIPT_HASH, hashlib.blake2b(redeem, digest_size=32).digest())


def _strict_json(raw: bytes) -> dict:
    def no_dupes(pairs):
        keys = [k for k, _ in pairs]
        if len(keys) != len(set(keys)):
            raise ScriptError("repeated key in the JSON")
        return dict(pairs)

    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=no_dupes)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ScriptError(f"payload is not JSON: {e}") from None
    if not isinstance(doc, dict):
        raise ScriptError("payload is not a JSON object")
    return doc


def _check_op(doc: dict, tick: str, burn_address: str, amount: int) -> str | None:
    if str(doc.get("p", "")).lower() != "krc-20" or str(doc.get("op", "")).lower() != "transfer":
        return "not a krc-20 transfer"
    if str(doc.get("tick", "")).upper() != tick.upper():
        return f"ticker {doc.get('tick')!r}, not {tick}"
    if doc.get("to") != burn_address:
        return "not sent to the burn address"
    if not (isinstance(doc.get("amt"), str) and doc["amt"].isdigit() and int(doc["amt"]) == amount):
        return f"amount {doc.get('amt')!r}, the indexer says {amount}"
    return None


def _payload_form(tx: dict, network: str, tick: str, burn_address: str, sender: str, amount: int) -> str | None:
    try:
        doc = _strict_json(bytes.fromhex(tx.get("payload") or ""))
    except (ScriptError, ValueError) as e:
        return f"payload: {e}"
    inputs = tx.get("inputs") or []
    if not inputs:
        return "no inputs"
    first = inputs[0]
    try:
        address = decode(first.get("previous_outpoint_address") or "")
    except AddressError as e:
        return f"input 0: {e}"
    if address.version not in (VERSION_SCHNORR, VERSION_ECDSA) or address.prefix != PREFIXES[network]:
        return "input 0 is not a normal (Schnorr or ECDSA) address coin"
    if str(address) != sender:
        return f"input 0 belongs to {address}, the indexer says {sender}"
    try:
        parts = _pushes(bytes.fromhex(first.get("signature_script") or ""))
    except (ScriptError, ValueError) as e:
        return f"input 0: {e}"
    if len(parts) != 1 or parts[0][1] is None or len(parts[0][1]) != 65 or parts[0][1][-1] != 0x01:
        return "input 0 is not exactly one SIGHASH_ALL signature"
    return _check_op(doc, tick, burn_address, amount)


def check_burn_tx(tx: dict, network: str, tick: str, burn_address: str, sender: str, amount: int) -> str | None:
    """Why this transaction is not the claimed burn; None when it is."""
    if not tx.get("is_accepted"):
        return "not accepted by the network"
    found = []
    for n, inp in enumerate(tx.get("inputs") or []):
        try:
            env = parse_envelope(bytes.fromhex(inp.get("signature_script") or ""))
        except (ScriptError, ValueError) as e:
            return f"input {n}: {e}"
        if env is not None:
            found.append((inp, env))
    if tx.get("payload"):
        if found:
            return "both a payload and an inscription: ambiguous"
        return _payload_form(tx, network, tick, burn_address, sender, amount)
    if len(found) != 1:
        return f"{len(found)} Kasplex inscriptions in the transaction, expected one"
    inp, (key, redeem, doc) = found[0]
    if inp.get("previous_outpoint_address") != p2sh_address(redeem, network):
        return "the spent coin is not the script hash of the redeem script"
    why = _check_op(doc, tick, burn_address, amount)
    if why:
        return why
    signer = encode(PREFIXES[network], VERSION_SCHNORR if len(key) == 32 else VERSION_ECDSA, key)
    if signer != sender:
        return f"signed by {signer}, the indexer says {sender}"
    return None


class KaspaRestVerifier:
    def __init__(self, base_url: str, network: str, timeout: float = 20.0):
        self.base = base_url.rstrip("/")
        self.network = network
        self.timeout = timeout

    def verify(self, burn, burn_address: str) -> tuple[str, str]:
        """(OK | BAD | UNAVAILABLE, reason)."""
        url = f"{self.base}/transactions/{urllib.parse.quote(burn.txid)}?resolve_previous_outpoints=light"
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "dogk-bridge"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                tx = json.load(resp)
        except Exception as e:
            return UNAVAILABLE, f"transaction lookup failed: {e}"
        if not isinstance(tx, dict) or "inputs" not in tx:
            return UNAVAILABLE, "transaction not available yet"
        if not tx.get("is_accepted"):
            return UNAVAILABLE, "not accepted yet"
        why = check_burn_tx(tx, self.network, burn.tick, burn_address, burn.sender, burn.amount)
        return (OK, "") if why is None else (BAD, why)
