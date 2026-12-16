"""Kaspa addresses, standard library only.

A Kaspa address is `<prefix>:<payload>` in the bech32 alphabet with a
40-bit cashaddr-style checksum. The payload is one version byte and then:

    0  Schnorr public key (32-byte x-only key)  -> KasWare's normal address
    1  ECDSA public key (33 bytes)
    8  script hash (32 bytes)

A KCC-20 token coin is owned by a 32-byte x-only key, so only version-0
addresses can receive bridged tokens directly.
"""

from __future__ import annotations

from dataclasses import dataclass

CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
PREFIXES = {"mainnet": "kaspa", "testnet-10": "kaspatest"}
VERSION_SCHNORR = 0
VERSION_ECDSA = 1
VERSION_SCRIPT_HASH = 8
PAYLOAD_SIZES = {VERSION_SCHNORR: 32, VERSION_ECDSA: 33, VERSION_SCRIPT_HASH: 32}


class AddressError(ValueError):
    pass


@dataclass(frozen=True)
class Address:
    prefix: str
    version: int
    payload: bytes

    def __str__(self) -> str:
        return encode(self.prefix, self.version, self.payload)


def _polymod(values) -> int:
    c = 1
    for d in values:
        c0 = c >> 35
        c = ((c & 0x07FFFFFFFF) << 5) ^ d
        if c0 & 0x01:
            c ^= 0x98F2BC8E61
        if c0 & 0x02:
            c ^= 0x79B76D99E2
        if c0 & 0x04:
            c ^= 0xF33E5FB3C4
        if c0 & 0x08:
            c ^= 0xAE2EABE2A8
        if c0 & 0x10:
            c ^= 0x1E4F43E470
    return c ^ 1


def _checksum(prefix: str, data5: list[int]) -> list[int]:
    value = _polymod([ord(ch) & 0x1F for ch in prefix] + [0] + data5 + [0] * 8)
    return [(value >> (5 * (7 - i))) & 0x1F for i in range(8)]


def _convert(data, from_bits: int, to_bits: int, pad: bool) -> list[int]:
    acc = bits = 0
    out = []
    maxv = (1 << to_bits) - 1
    for value in data:
        acc = (acc << from_bits) | value
        bits += from_bits
        while bits >= to_bits:
            bits -= to_bits
            out.append((acc >> bits) & maxv)
    if pad:
        if bits:
            out.append((acc << (to_bits - bits)) & maxv)
    elif bits >= from_bits or ((acc << (to_bits - bits)) & maxv):
        raise AddressError("bad padding")
    return out


def encode(prefix: str, version: int, payload: bytes) -> str:
    data5 = _convert(bytes([version]) + payload, 8, 5, pad=True)
    return prefix + ":" + "".join(CHARSET[d] for d in data5 + _checksum(prefix, data5))


def decode(text: str) -> Address:
    if not isinstance(text, str) or text != text.strip() or ":" not in text:
        raise AddressError("not a Kaspa address")
    if text.lower() != text and text.upper() != text:
        raise AddressError("mixed case")
    text = text.lower()
    prefix, rest = text.split(":", 1)
    if prefix not in PREFIXES.values():
        raise AddressError(f"unknown prefix {prefix!r}")
    try:
        values = [CHARSET.index(ch) for ch in rest]
    except ValueError:
        raise AddressError("character outside the address alphabet") from None
    if len(values) < 9:
        raise AddressError("too short")
    data5, check = values[:-8], values[-8:]
    if _checksum(prefix, data5) != check:
        raise AddressError("checksum does not match")
    raw = bytes(_convert(data5, 5, 8, pad=False))
    version, payload = raw[0], raw[1:]
    if PAYLOAD_SIZES.get(version) != len(payload):
        raise AddressError(f"version {version} with a payload of {len(payload)} bytes")
    return Address(prefix, version, payload)


def x_only_owner(text: str, network: str) -> bytes:
    """The 32-byte key a KCC-20 coin for this address must be owned by."""
    address = decode(text)
    want = PREFIXES.get(network)
    if address.prefix != want:
        raise AddressError(f"address is for {address.prefix!r}, the bridge runs on {network!r}")
    if address.version != VERSION_SCHNORR:
        kind = {VERSION_ECDSA: "an ECDSA", VERSION_SCRIPT_HASH: "a script-hash"}.get(address.version, "an unknown")
        raise AddressError(f"{kind} address cannot own KCC-20 tokens here; a normal (Schnorr) address is needed")
    return address.payload


def owner_of(text: str, network: str) -> tuple[str, bytes]:
    """("schnorr", 32-byte x-only key) or ("ecdsa", 33-byte compressed key) for a holder's
    address; KCC-20 coins can be owned by either (KCC-2 schemes 0x00 and 0x02)."""
    address = decode(text)
    want = PREFIXES.get(network)
    if address.prefix != want:
        raise AddressError(f"address is for {address.prefix!r}, the bridge runs on {network!r}")
    if address.version == VERSION_SCHNORR:
        return "schnorr", address.payload
    if address.version == VERSION_ECDSA:
        return "ecdsa", address.payload
    raise AddressError("a script-hash address cannot receive bridged tokens; use a normal wallet address")


def p2pk_script_hex(x_only: bytes) -> str:
    """Version-0 pay-to-public-key script of an x-only key: OP_DATA_32 <key> OP_CHECKSIG."""
    if len(x_only) != 32:
        raise AddressError("an x-only key is 32 bytes")
    return "20" + x_only.hex() + "ac"
