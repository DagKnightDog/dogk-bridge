"""The bridge loop: find burns, check them, mint, and stop on anything odd.

Safety rules, in order of importance:
 1. A burn tx id is minted at most once (unique key in the ledger, and a
    crash mid-mint parks the burn for review instead of retrying).
 2. Total minted never exceeds total burned, or the route's mint allowance.
    If either would be broken, the bridge pauses itself.
 3. A burn only counts if every indexer agrees on it, it was accepted, it
    is older than the confirmation delay, and it falls inside the swap window,
    and the bridge's own on-chain check (l1verify) confirms the transfer
    exists and was signed by the sender. A failed on-chain check pauses.
 4. Tokens always go back to the address that burned.
 5. When a route asks for a deposit, a burn is only paid once one KAS deposit
    from the same address is tied to it; a deposit is tied to one burn only.
"""

from __future__ import annotations

import logging
import time
from typing import Callable

from .config import Config, TokenRoute
from .deposits import DepositError
from .l1verify import BAD, OK
from .indexer import Burn, Indexer, IndexerError, cross_check
from .ledger import Ledger
from .minter import Minter

log = logging.getLogger("bridge")

# How long an indexer may lag behind the others before we treat it as a fault.
UNKNOWN_RETRIES = 4          # unknown mint outcomes for one burn before pausing
UNKNOWN_RETRY_SECONDS = 120   # wait this long before retrying after an unknown outcome
DEPOSIT_POLL_SECONDS = 60     # poll the deposit API at most once a minute
DEPOSIT_BACKOFF_MAX = 600     # after errors (e.g. HTTP 429) back off up to 10 minutes
DEPOSIT_LOOKBACK = 3600       # re-scan the last hour of deposits each poll
LAG_GRACE_SECONDS = 600


class Bridge:
    def __init__(
        self,
        cfg: Config,
        ledger: Ledger,
        indexers: list[Indexer],
        minter: Minter,
        alert: Callable[[str], None],
        clock: Callable[[], float] = time.time,
        deposits=None,
        verifier=None,
    ):
        self.cfg = cfg
        self.ledger = ledger
        self.indexers = indexers
        self.minter = minter
        self.alert = alert
        self.clock = clock
        self.deposits = deposits
        self.verifier = verifier
        # deposit polling is throttled: the public REST API rate-limits (HTTP 429)
        self._dep_next = 0.0
        self._dep_backoff = 0.0
        self._dep_since: int | None = None
        self._mint_next = 0.0

    # ------------------------------------------------------------------ start
    def startup(self) -> None:
        stuck = self.ledger.recover_interrupted()
        if stuck:
            self.ledger.pause(f"{len(stuck)} mint(s) interrupted; check chain, then resolve and resume")
            self.alert(f"PAUSED on start: {len(stuck)} mint(s) were interrupted: {', '.join(stuck)}")

    # ------------------------------------------------------------------ cycle
    def run_once(self) -> dict:
        """One poll: discover + verify burns for every route, then mint."""
        summary = {"new_burns": 0, "new_deposits": 0, "minted": 0, "waiting_deposit": 0, "paused": None}
        summary["new_deposits"] = self._discover_deposits()
        for route in self.cfg.routes:
            summary["new_burns"] += self._discover(route)
        reason = self.ledger.paused()
        if reason:
            summary["paused"] = reason
            return summary
        for route in self.cfg.routes:
            if not self._invariants_ok(route):
                break
            minted, waiting = self._mint_pending(route)
            summary["minted"] += minted
            summary["waiting_deposit"] += waiting
        summary["paused"] = self.ledger.paused()
        return summary

    def run_forever(self) -> None:
        self.startup()
        while True:
            try:
                s = self.run_once()
                if s["new_burns"] or s["minted"] or s["new_deposits"]:
                    log.info("cycle: %s", s)
            except Exception as e:  # keep running; repeated errors will alert
                log.exception("cycle failed")
                self.alert(f"cycle error: {e}")
            time.sleep(self.cfg.poll_seconds)

    # -------------------------------------------------------------- discovery
    def _discover(self, route: TokenRoute) -> int:
        per: dict[str, list[Burn]] = {}
        for ix in self.indexers:
            try:
                per[ix.name] = ix.burns_to(route.tick, route.burn_address)
            except IndexerError as e:
                log.warning("indexer unavailable: %s", e)
                return 0  # never act on a partial view
        agreed, problems = cross_check(per)
        now = self.clock()
        for p in problems:
            if p.startswith("conflict:"):
                self.ledger.pause(f"indexers disagree: {p}")
                self.alert(f"PAUSED: {p}")
            # "lag:" is normal for a few seconds; only alert if it persists
            elif self._lag_too_long(p, per, now):
                self.alert(f"indexer lag: {p}")
        new = 0
        for b in agreed:
            if not self._eligible(route, b, now):
                continue
            if self.ledger.get(b.txid) is not None:
                continue
            if self.verifier is not None:
                status, why = self.verifier.verify(b, route.burn_address)
                if status == BAD:
                    self.ledger.pause(f"on-chain check failed for burn {b.txid}: {why}")
                    self.alert(f"PAUSED: indexer reports burn {b.txid} but the chain says: {why}")
                    continue
                if status != OK:
                    log.info("burn %s not checkable on chain yet: %s", b.txid, why)
                    continue
            if self.ledger.record(b):
                new += 1
                log.info("burn verified %s %s %s from %s", b.txid, b.amount, b.tick, b.sender)
        return new

    def _discover_deposits(self) -> int:
        if self.deposits is None or not any(r.deposit_sompi > 0 for r in self.cfg.routes):
            return 0
        now = self.clock()
        if now < self._dep_next:
            return 0
        opens = min(r.opens_at for r in self.cfg.routes if r.deposit_sompi > 0)
        since = max(opens, self._dep_since or opens)
        try:
            found = self.deposits.deposits_to(self.cfg.deposit_address, since)
        except DepositError as e:
            self._dep_backoff = min(DEPOSIT_BACKOFF_MAX, max(DEPOSIT_POLL_SECONDS, self._dep_backoff * 2))
            self._dep_next = now + self._dep_backoff
            log.warning("deposits unavailable (retry in %ds): %s", self._dep_backoff, e)
            return 0
        self._dep_backoff = 0.0
        self._dep_next = now + DEPOSIT_POLL_SECONDS
        new = 0
        for d in found:
            if now - d.timestamp < self.cfg.confirm_seconds:
                continue  # too fresh; a later poll records it
            if self.ledger.record_deposit(d.txid, d.sender, d.amount, d.timestamp):
                new += 1
                log.info("deposit %s of %s sompi from %s", d.txid, d.amount, d.sender)
        if found:
            # next time only look back an hour from the newest deposit seen: one small page
            self._dep_since = max(since, max(d.timestamp for d in found) - DEPOSIT_LOOKBACK)
        return new

    def _eligible(self, route: TokenRoute, b: Burn, now: float) -> bool:
        if b.tick != route.tick or not b.accepted:
            return False
        if not (route.opens_at <= b.timestamp <= route.closes_at):
            return False
        if now - b.timestamp < self.cfg.confirm_seconds:
            return False  # too fresh; pick it up on a later poll
        return True

    def _lag_too_long(self, problem: str, per: dict[str, list[Burn]], now: float) -> bool:
        txid = problem.split(":", 2)[1]
        stamps = [b.timestamp for bs in per.values() for b in bs if b.txid == txid]
        return bool(stamps) and now - min(stamps) > LAG_GRACE_SECONDS

    # ------------------------------------------------------------- invariants
    def _invariants_ok(self, route: TokenRoute) -> bool:
        t = self.ledger.totals(route.tick)
        if t["minted"] + t["in_doubt"] > t["burned"]:
            self.ledger.pause(f"{route.tick}: minted exceeds burned ({t})")
            self.alert(f"PAUSED: {route.tick} minted {t['minted']} + in doubt {t['in_doubt']} > burned {t['burned']}")
            return False
        if t["minted"] + t["in_doubt"] > route.mint_allowance:
            self.ledger.pause(f"{route.tick}: over mint allowance ({t})")
            self.alert(f"PAUSED: {route.tick} over allowance")
            return False
        return True

    # ------------------------------------------------------------------- mint
    def _mint_pending(self, route: TokenRoute) -> tuple[int, int]:
        done = waiting = 0
        if self.clock() < self._mint_next:
            return done, waiting  # cooling down after an unknown outcome
        for row in self.ledger.pending(route.tick):
            if self.ledger.paused():
                break
            t = self.ledger.totals(route.tick)
            if t["minted"] + t["in_doubt"] + row["amount"] > route.mint_allowance:
                self.ledger.pause(f"{route.tick}: next mint would pass allowance")
                self.alert(f"PAUSED: {route.tick} allowance reached; burn {row['burn_txid']} waiting")
                break
            if row["attempts"] >= 5:
                self.ledger.mark_needs_review(row["burn_txid"], "5 failed attempts")
                self.alert(f"burn {row['burn_txid']} failed 5 times; needs review")
                continue
            if route.deposit_sompi > 0 and not self.ledger.attach_deposit(
                    row["burn_txid"], row["sender"], route.deposit_sompi):
                waiting += 1  # paid once the holder's deposit arrives
                continue
            if not self.ledger.claim_for_mint(row["burn_txid"]):
                continue
            res = self.minter.mint(route.kcc20_covenant_id, row["sender"], row["amount"], row["burn_txid"])
            if res.status == "minted":
                self.ledger.mark_minted(row["burn_txid"], res.txid)
                done += 1
                log.info("minted %s %s to %s (burn %s, mint %s)", row["amount"], route.tick, row["sender"], row["burn_txid"], res.txid)
            elif res.status == "failed":
                self.ledger.mark_failed(row["burn_txid"], res.error or "failed")
                log.warning("mint failed (will retry) %s: %s", row["burn_txid"], res.error)
            else:
                # Outcome unknown (a timeout, a slow node). Retrying the same burn is safe: the
                # payout tool keeps the signed transaction as "pending" and, on the next call,
                # finishes or resubmits exactly that transaction before anything else. It spends
                # the one reserve coin, so it can never pay twice. Only pause when that can't
                # settle it after several tries, or when the tool asks for a hand check.
                err = res.error or "unknown outcome"
                tries = row["attempts"] + 1
                if "by hand" in err or tries >= UNKNOWN_RETRIES:
                    self.ledger.mark_needs_review(row["burn_txid"], err)
                    self.ledger.pause(f"unknown mint outcome for {row['burn_txid']}")
                    self.alert(f"PAUSED: unknown mint outcome for burn {row['burn_txid']} after {tries} tries: {err}")
                else:
                    self.ledger.mark_failed(row["burn_txid"], f"unknown outcome, will retry: {err}")
                    self._mint_next = self.clock() + UNKNOWN_RETRY_SECONDS
                    log.warning("mint outcome unknown for %s (try %d); retrying in %ds: %s",
                                row["burn_txid"], tries, UNKNOWN_RETRY_SECONDS, err)
                break
        return done, waiting
