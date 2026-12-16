"""SQLite ledger: every burn is recorded exactly once, keyed by its tx id.

Burn status flow:
    verified -> minting -> minted
                        -> failed        (mint command reported failure; safe to retry)
                        -> needs_review  (outcome unknown; a human must check the chain)

`minting` is written *before* the mint command runs. If the service dies
mid-mint, the row is left in `minting` and is moved to `needs_review` on the
next start instead of being retried, so a crash can never double-mint.
"""

from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from .indexer import Burn

SCHEMA = """
CREATE TABLE IF NOT EXISTS burns (
    burn_txid   TEXT PRIMARY KEY,
    tick        TEXT NOT NULL,
    sender      TEXT NOT NULL,
    amount      INTEGER NOT NULL CHECK (amount > 0),
    burned_at   INTEGER NOT NULL,
    status      TEXT NOT NULL,
    mint_txid   TEXT UNIQUE,
    attempts    INTEGER NOT NULL DEFAULT 0,
    last_error  TEXT,
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS burns_status ON burns(status);
CREATE TABLE IF NOT EXISTS deposits (
    txid        TEXT PRIMARY KEY,
    sender      TEXT NOT NULL,
    amount      INTEGER NOT NULL CHECK (amount > 0),
    received_at INTEGER NOT NULL,
    claimed_by  TEXT UNIQUE REFERENCES burns(burn_txid),
    created_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS deposits_sender ON deposits(sender, claimed_by);
CREATE TABLE IF NOT EXISTS state (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class Ledger:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self.db = sqlite3.connect(self.path, isolation_level=None, timeout=30)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)
        columns = {r["name"] for r in self.db.execute("PRAGMA table_info(burns)")}
        if "deposit_txid" not in columns:
            self.db.execute("ALTER TABLE burns ADD COLUMN deposit_txid TEXT")

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise

    # ---- burns ------------------------------------------------------------
    def record(self, burn: Burn) -> bool:
        """Insert a verified burn. Returns False if it was already recorded."""
        now = int(time.time())
        cur = self.db.execute(
            "INSERT OR IGNORE INTO burns (burn_txid, tick, sender, amount, burned_at, status, created_at, updated_at)"
            " VALUES (?,?,?,?,?, 'verified', ?, ?)",
            (burn.txid, burn.tick, burn.sender, burn.amount, burn.timestamp, now, now),
        )
        return cur.rowcount == 1

    def get(self, burn_txid: str) -> sqlite3.Row | None:
        return self.db.execute("SELECT * FROM burns WHERE burn_txid=?", (burn_txid,)).fetchone()

    def pending(self, tick: str) -> list[sqlite3.Row]:
        return self.db.execute(
            "SELECT * FROM burns WHERE tick=? AND status IN ('verified','failed') ORDER BY burned_at, burn_txid",
            (tick,),
        ).fetchall()

    def claim_for_mint(self, burn_txid: str) -> bool:
        """Atomically move verified/failed -> minting. False if someone else has it."""
        now = int(time.time())
        cur = self.db.execute(
            "UPDATE burns SET status='minting', attempts=attempts+1, updated_at=?"
            " WHERE burn_txid=? AND status IN ('verified','failed')",
            (now, burn_txid),
        )
        return cur.rowcount == 1

    def mark_minted(self, burn_txid: str, mint_txid: str) -> None:
        self.db.execute(
            "UPDATE burns SET status='minted', mint_txid=?, last_error=NULL, updated_at=? WHERE burn_txid=? AND status='minting'",
            (mint_txid, int(time.time()), burn_txid),
        )

    def mark_failed(self, burn_txid: str, error: str) -> None:
        self.db.execute(
            "UPDATE burns SET status='failed', last_error=?, updated_at=? WHERE burn_txid=? AND status='minting'",
            (error[:500], int(time.time()), burn_txid),
        )

    def mark_needs_review(self, burn_txid: str, error: str) -> None:
        self.db.execute(
            "UPDATE burns SET status='needs_review', last_error=?, updated_at=? WHERE burn_txid=?",
            (error[:500], int(time.time()), burn_txid),
        )

    def recover_interrupted(self) -> list[str]:
        """On startup: anything stuck in 'minting' has an unknown outcome."""
        rows = self.db.execute("SELECT burn_txid FROM burns WHERE status='minting'").fetchall()
        for r in rows:
            self.mark_needs_review(r["burn_txid"], "service stopped during mint; check chain before resolving")
        return [r["burn_txid"] for r in rows]

    # ---- deposits ---------------------------------------------------------
    def record_deposit(self, txid: str, sender: str, amount: int, received_at: int) -> bool:
        cur = self.db.execute(
            "INSERT OR IGNORE INTO deposits (txid, sender, amount, received_at, created_at) VALUES (?,?,?,?,?)",
            (txid, sender, amount, received_at, int(time.time())),
        )
        return cur.rowcount == 1

    def attach_deposit(self, burn_txid: str, sender: str, min_amount: int) -> str | None:
        """Ties the oldest unclaimed deposit of `sender` worth at least `min_amount` to the burn.
        Returns the deposit's txid; the same one again if the burn already has one."""
        with self.tx():
            row = self.db.execute("SELECT deposit_txid FROM burns WHERE burn_txid=?", (burn_txid,)).fetchone()
            if row is None:
                return None
            if row["deposit_txid"]:
                return row["deposit_txid"]
            dep = self.db.execute(
                "SELECT txid FROM deposits WHERE sender=? AND claimed_by IS NULL AND amount>=?"
                " ORDER BY received_at, txid LIMIT 1",
                (sender, min_amount),
            ).fetchone()
            if dep is None:
                return None
            self.db.execute("UPDATE deposits SET claimed_by=? WHERE txid=? AND claimed_by IS NULL", (burn_txid, dep["txid"]))
            self.db.execute("UPDATE burns SET deposit_txid=?, updated_at=? WHERE burn_txid=?",
                            (dep["txid"], int(time.time()), burn_txid))
            return dep["txid"]

    def unclaimed_deposits(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM deposits WHERE claimed_by IS NULL ORDER BY received_at").fetchall()

    # ---- totals -----------------------------------------------------------
    def totals(self, tick: str) -> dict[str, int]:
        row = self.db.execute(
            "SELECT"
            " COALESCE(SUM(amount),0) AS burned,"
            " COALESCE(SUM(CASE WHEN status='minted' THEN amount END),0) AS minted,"
            " COALESCE(SUM(CASE WHEN status IN ('minting','needs_review') THEN amount END),0) AS in_doubt,"
            " COUNT(*) AS swaps,"
            " COALESCE(SUM(CASE WHEN status='minted' THEN 1 END),0) AS swaps_done"
            " FROM burns WHERE tick=?",
            (tick,),
        ).fetchone()
        return dict(row)

    def counts_by_status(self) -> dict[str, int]:
        return {r["status"]: r["n"] for r in self.db.execute("SELECT status, COUNT(*) AS n FROM burns GROUP BY status")}

    # ---- pause switch -----------------------------------------------------
    def paused(self) -> str | None:
        row = self.db.execute("SELECT value FROM state WHERE key='paused'").fetchone()
        return row["value"] if row else None

    def pause(self, reason: str) -> None:
        self.db.execute(
            "INSERT INTO state(key,value) VALUES('paused',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (f"{time.strftime('%Y-%m-%d %H:%M:%S')} {reason}",),
        )

    def resume(self) -> None:
        self.db.execute("DELETE FROM state WHERE key='paused'")
