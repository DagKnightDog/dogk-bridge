"""Command line.

    python -m bridge --config /etc/dogk-bridge/config.toml run      # the service
    python -m bridge --config ... once                              # one poll, then exit
    python -m bridge --config ... status                            # totals and pause state
    python -m bridge --config ... pause "reason"
    python -m bridge --config ... resume
    python -m bridge --config ... resolve <burn_txid> minted <mint_txid>
    python -m bridge --config ... resolve <burn_txid> retry
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from . import config as config_mod
from .alerts import Alerter
from .deposits import KaspaRestDeposits
from .l1verify import KaspaRestVerifier
from .indexer import KasplexIndexer
from .ledger import Ledger
from .minter import CommandMinter
from .service import Bridge


def build(cfg_path: str) -> tuple[Bridge, Ledger]:
    cfg = config_mod.load(cfg_path)
    ledger = Ledger(cfg.db_path)
    indexers = [KasplexIndexer(i.name, i.base_url) for i in cfg.indexers]
    deposits = KaspaRestDeposits(cfg.kaspa_api)
    verifier = KaspaRestVerifier(cfg.kaspa_api, cfg.network)
    bridge = Bridge(cfg, ledger, indexers, CommandMinter(cfg.mint_command), Alerter(cfg.alert_webhook),
                    deposits=deposits, verifier=verifier)
    return bridge, ledger


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bridge")
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    sub.add_parser("once")
    sub.add_parser("status")
    sp = sub.add_parser("pause"); sp.add_argument("reason", nargs="?", default="manual pause")
    sub.add_parser("resume")
    rs = sub.add_parser("resolve")
    rs.add_argument("burn_txid")
    rs.add_argument("outcome", choices=["minted", "retry"])
    rs.add_argument("mint_txid", nargs="?")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    bridge, ledger = build(args.config)

    if args.cmd == "run":
        bridge.run_forever()
    elif args.cmd == "once":
        bridge.startup()
        print(json.dumps(bridge.run_once(), indent=2))
    elif args.cmd == "status":
        out = {
            "paused": ledger.paused(),
            "by_status": ledger.counts_by_status(),
            "routes": {r.tick: ledger.totals(r.tick) | {"allowance": r.mint_allowance} for r in bridge.cfg.routes},
            "waiting_for_deposit": [
                {"burn": row["burn_txid"], "from": row["sender"], "amount": row["amount"]}
                for r in bridge.cfg.routes if r.deposit_sompi > 0
                for row in ledger.pending(r.tick) if not row["deposit_txid"]
            ],
            "unused_deposits": [
                {"deposit": d["txid"], "from": d["sender"], "sompi": d["amount"]} for d in ledger.unclaimed_deposits()
            ],
            "recent": [
                {"burn": row["burn_txid"], "status": row["status"], "amount": row["amount"], "payout": row["mint_txid"],
                 "error": row["last_error"]}
                for row in ledger.db.execute("SELECT * FROM burns ORDER BY updated_at DESC LIMIT 5")
            ],
        }
        print(json.dumps(out, indent=2))
    elif args.cmd == "pause":
        ledger.pause(args.reason)
        print("paused")
    elif args.cmd == "resume":
        ledger.resume()
        print("resumed")
    elif args.cmd == "resolve":
        row = ledger.get(args.burn_txid)
        if not row or row["status"] != "needs_review":
            print("only burns in needs_review can be resolved", file=sys.stderr)
            return 1
        if args.outcome == "minted":
            if not args.mint_txid:
                print("give the mint txid you found on chain", file=sys.stderr)
                return 1
            ledger.db.execute(
                "UPDATE burns SET status='minted', mint_txid=?, last_error=NULL WHERE burn_txid=?",
                (args.mint_txid, args.burn_txid),
            )
        else:
            ledger.db.execute("UPDATE burns SET status='failed', attempts=0 WHERE burn_txid=?", (args.burn_txid,))
        print(f"{args.burn_txid}: resolved as {args.outcome}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
