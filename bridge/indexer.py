"""Read KRC-20 burn transfers from Kasplex-style indexer APIs.

All knowledge of the indexer's response format lives in this file
(`_normalise`), so a change in the API only touches one place.

Expected API shape (Kasplex v1):
    GET {base}/v1/krc20/oplist?tick=DOGK&address=<addr>&next=<cursor>
    -> {"message": "successful", "next": "...", "prev": "...",
        "result": [{"op": "transfer", "tick": "DOGK", "amt": "123",
                    "from": "kaspa:...", "to": "kaspa:...",
                    "hashRev": "<txid>", "opAccept": "1", "opError": "",
                    "opScore": "...", "mtsAdd": "<ms>"} ...]}
VERIFY these field names against the live testnet API before mainnet.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Iterable, Protocol


@dataclass(frozen=True)
class Burn:
    txid: str          # KRC-20 transfer reveal tx id (hashRev); unique per burn
    tick: str
    sender: str        # address that burned; KCC-20 is minted back to it
    amount: int        # smallest units
    accepted: bool     # indexer says the op was accepted (not failed)
    timestamp: int     # unix seconds the op was added


class Indexer(Protocol):
    name: str

    def burns_to(self, tick: str, burn_address: str, max_pages: int = 20) -> list[Burn]:
        ...


class IndexerError(RuntimeError):
    pass


def _normalise(op: dict) -> Burn | None:
    """Turn one raw API op into a Burn, or None if it isn't a usable transfer."""
    if str(op.get("op", "")).lower() != "transfer":
        return None
    try:
        amount = int(str(op["amt"]))
        txid = str(op["hashRev"])
        sender = str(op["from"])
        ts_ms = int(str(op.get("mtsAdd") or "0"))
    except (KeyError, ValueError):
        return None
    if amount <= 0 or not txid or not sender:
        return None
    return Burn(
        txid=txid,
        tick=str(op.get("tick", "")).upper(),
        sender=sender,
        amount=amount,
        accepted=str(op.get("opAccept")) == "1" and not op.get("opError"),
        timestamp=ts_ms // 1000,
    )


class KasplexIndexer:
    def __init__(self, name: str, base_url: str, timeout: float = 15.0):
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, params: dict) -> dict:
        url = f"{self.base_url}{path}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url, headers={"User-Agent": "dogk-bridge/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode())
        except Exception as e:  # network, HTTP or JSON error
            raise IndexerError(f"{self.name}: {e}") from e

    def burns_to(self, tick: str, burn_address: str, max_pages: int = 20) -> list[Burn]:
        out: list[Burn] = []
        cursor = None
        for _ in range(max_pages):
            params = {"tick": tick, "address": burn_address}
            if cursor:
                params["next"] = cursor
            data = self._get("/v1/krc20/oplist", params)
            result = data.get("result") or []
            for op in result:
                b = _normalise(op)
                if b and str(op.get("to")) == burn_address and b.tick == tick.upper():
                    out.append(b)
            cursor = data.get("next")
            if not cursor or not result:
                break
        return out


def cross_check(per_indexer: dict[str, Iterable[Burn]]) -> tuple[list[Burn], list[str]]:
    """Return burns every indexer agrees on, plus a list of disagreements.

    A burn only counts if *all* indexers report the same txid with the same
    sender, amount and accepted status. Anything one indexer has that another
    doesn't is reported as a disagreement (often just lag, so the caller
    decides whether it's serious).
    """
    names = list(per_indexer)
    maps = {n: {b.txid: b for b in per_indexer[n]} for n in names}
    all_txids = set().union(*(m.keys() for m in maps.values())) if maps else set()
    agreed: list[Burn] = []
    problems: list[str] = []
    for txid in sorted(all_txids):
        seen = [maps[n].get(txid) for n in names]
        if any(s is None for s in seen):
            missing = [n for n, s in zip(names, seen) if s is None]
            problems.append(f"lag:{txid}: missing on {','.join(missing)}")
            continue
        first = seen[0]
        if any((s.sender, s.amount, s.accepted, s.tick) != (first.sender, first.amount, first.accepted, first.tick) for s in seen):
            problems.append(f"conflict:{txid}: indexers disagree on details")
            continue
        agreed.append(first)
    return agreed, problems
