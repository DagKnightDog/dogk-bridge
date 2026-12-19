"""KAS deposits from holders: each burn is paid only once its holder's deposit has arrived.

The holder sends `deposit_sompi` KAS from the same address that burns the KRC-20 tokens to the
bridge's deposit address (the issuer address, so deposits fund the payouts). The bridge matches
one unclaimed deposit to one burn by sender address; a deposit can never pay for two burns.

A deposit counts when:
  - the transaction is accepted,
  - all of its inputs come from one address (the sender is then unambiguous),
  - its outputs to the deposit address add up to at least `deposit_sompi`,
  - it arrived inside the swap window.

Source: the Kaspa REST API (api.kaspa.org / api-tn10.kaspa.org),
GET /addresses/{address}/full-transactions?limit&offset&resolve_previous_outpoints=light.
Field names checked against the API's openapi.json on 16 Dec 2026.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class Deposit:
    txid: str
    sender: str
    amount: int        # sompi to the deposit address in this transaction
    timestamp: int     # unix seconds


class DepositError(Exception):
    pass


def parse_tx(tx: dict, deposit_address: str) -> Deposit | None:
    """A deposit from one API transaction, or None when it does not qualify as one."""
    if not tx.get("is_accepted"):
        return None
    senders = {i.get("previous_outpoint_address") for i in tx.get("inputs") or []}
    if len(senders) != 1 or None in senders:
        return None
    (sender,) = senders
    if sender == deposit_address:
        return None  # the bridge's own change, not a deposit
    amount = sum(int(o.get("amount") or 0) for o in tx.get("outputs") or []
                 if o.get("script_public_key_address") == deposit_address)
    if amount <= 0:
        return None
    stamp = tx.get("block_time") or tx.get("accepting_block_time") or 0
    return Deposit(txid=tx["transaction_id"], sender=sender, amount=amount, timestamp=int(stamp) // 1000)


class KaspaRestDeposits:
    PAGE = 50
    MAX_PAGES = 100

    def __init__(self, base_url: str, timeout: float = 20.0):
        self.base = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, address: str, offset: int) -> list:
        query = urllib.parse.urlencode({"limit": self.PAGE, "offset": offset, "resolve_previous_outpoints": "light"})
        url = f"{self.base}/addresses/{urllib.parse.quote(address)}/full-transactions?{query}"
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "dogk-bridge"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.load(resp)
        except Exception as e:
            raise DepositError(f"deposit API: {e}") from e
        if not isinstance(data, list):
            raise DepositError("deposit API: unexpected answer")
        return data

    def deposits_to(self, address: str, since: int) -> list[Deposit]:
        """Qualifying deposits to `address` newer than `since` (unix seconds), newest first."""
        found = []
        for page in range(self.MAX_PAGES):
            txs = self._get(address, page * self.PAGE)
            for tx in txs:
                d = parse_tx(tx, address)
                if d is not None and d.timestamp >= since:
                    found.append(d)
            stamps = [int(t.get("block_time") or 0) // 1000 for t in txs]
            if len(txs) < self.PAGE or (stamps and min(stamps) < since):
                break
        return found
