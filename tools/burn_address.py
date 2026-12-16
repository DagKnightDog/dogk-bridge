"""Derive the DOGK burn address. Anyone can rerun this and get the same address.

The address's key is a point whose x-coordinate is a SHA-256 hash of a public phrase (the first
counter value that lands on the curve). Nobody knows a private key for such a point, so nobody,
the project included, can ever move KRC-20 tokens sent to it: they are burned for good.

    python3 tools/burn_address.py
"""

import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge.kaspa_address import encode  # noqa: E402

P = 2**256 - 2**32 - 977  # secp256k1 field size
SEED = b"DagKnight Dog (DOGK) KRC-20 burn address for the KRC-20 to KCC-20 bridge"


def burn_key() -> tuple[int, bytes]:
    i = 0
    while True:
        x = int.from_bytes(hashlib.sha256(SEED + b"/" + str(i).encode()).digest(), "big")
        if x < P and pow((pow(x, 3, P) + 7) % P, (P - 1) // 2, P) == 1:
            return i, x.to_bytes(32, "big")
        i += 1


if __name__ == "__main__":
    counter, key = burn_key()
    print(f"phrase  : {SEED.decode()}")
    print(f"counter : {counter}")
    print(f"key     : {key.hex()}")
    print(f"mainnet : {encode('kaspa', 0, key)}")
    print(f"testnet : {encode('kaspatest', 0, key)}")
