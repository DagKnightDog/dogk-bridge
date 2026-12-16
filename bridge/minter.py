"""Pay out KCC-20 tokens by calling an external command.

Model proven on testnet-10 on 21 Nov 2026 (/root/dogk/dogk_run.rs): genesis
creates the whole 2.27B DOGK supply in one standard KCC-20 balance owned by
the issuer key (the "bridge reserve"). Each swap is an ordinary KCC-20
transfer from the reserve: recipient gets the burned amount, the rest goes
back to the reserve. So "mint" here means "pay out from the reserve", and the
reserve balance itself is the on-chain cap.

The bridge never builds KCC-20 transactions itself. It calls one small,
separately tested program built on the same reference code, and only trusts
what that program reports.

Contract with the mint command:
    <mint_command...> --covenant <id> --to <address> --amount <int> --burn-txid <txid>
  stdout, last line, JSON:
    {"ok": true,  "txid": "<kcc20 mint txid>"}                       -> minted
    {"ok": false, "error": "...", "sent": false}                    -> nothing broadcast, safe to retry
    anything else, a crash, a timeout, or "sent": true with ok false -> outcome unknown

The mint key lives only with the mint command (e.g. read from a file that
only its user can read). It is never in this repo or in the bridge config.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class MintResult:
    status: str        # "minted" | "failed" | "unknown"
    txid: str | None = None
    error: str | None = None


class Minter(Protocol):
    def mint(self, covenant_id: str, to: str, amount: int, burn_txid: str) -> MintResult:
        ...


class CommandMinter:
    def __init__(self, command: tuple[str, ...], timeout: float = 180.0):
        self.command = list(command)
        self.timeout = timeout

    def mint(self, covenant_id: str, to: str, amount: int, burn_txid: str) -> MintResult:
        args = self.command + [
            "--covenant", covenant_id,
            "--to", to,
            "--amount", str(amount),
            "--burn-txid", burn_txid,
        ]
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            return MintResult("unknown", error="mint command timed out")
        except OSError as e:
            # Could not start the program at all: nothing was sent.
            return MintResult("failed", error=f"could not run mint command: {e}")
        lines = [l for l in proc.stdout.strip().splitlines() if l.strip()]
        try:
            report = json.loads(lines[-1]) if lines else None
        except json.JSONDecodeError:
            report = None
        if not isinstance(report, dict):
            return MintResult("unknown", error=f"unreadable mint output (exit {proc.returncode}): {proc.stderr[-300:]}")
        if report.get("ok") is True and report.get("txid"):
            return MintResult("minted", txid=str(report["txid"]))
        if report.get("ok") is False and report.get("sent") is False:
            return MintResult("failed", error=str(report.get("error", "mint failed")))
        return MintResult("unknown", error=str(report.get("error", "unclear mint result")))
