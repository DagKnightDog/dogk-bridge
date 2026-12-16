"""The payout command: pays one burn out of the KCC-20 bridge reserve.

This is the `mint_command` of the bridge (contract in bridge/minter.py):

    python3 -m bridge.payout --config /etc/dogk-bridge/payout.toml \
        --covenant <id> --to <kaspa address> --amount <int> --burn-txid <txid>

Last line of stdout, JSON:
    {"ok": true,  "txid": ...}                    paid (the reserve's next coin is on chain)
    {"ok": false, "sent": false, "error": ...}    nothing was broadcast
    {"ok": false, "sent": true,  "error": ...}    outcome unknown: the bridge pauses

How one payout goes:

 1. Lock the state file; one payout at a time.
 2. Finish any earlier payout that was signed but not seen on chain. The same
    signed transaction is submitted again; it is the only transaction that can
    spend that reserve coin, so this can never pay twice.
 3. Read the reserve coin and a plain issuer coin (fees and deposit) from a node.
 4. Have the Rust builder (payout/dogk_payout.rs, compiled) build, sign and judge the
    transaction by the node rules. The issuer key is only read by the builder.
 5. Check the builder's result again here, against the request and the node's
    own UTXO entries.
 6. Save it as "pending" BEFORE submitting.
 7. Submit, wait for the reserve's next coin, then save it as the new reserve.

The state file (`dogk-reserve/1`) holds the covenant id, the current reserve
coin, at most one pending payout, and a short history.
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .kaspa_address import AddressError, PREFIXES, decode, owner_of, p2pk_script_hex, x_only_owner

STATE_FORMAT = "dogk-reserve/1"
REQUEST_FORMAT = "dogk-payout-request/1"
RESULT_FORMAT = "dogk-payout/1"
MIN_FEERATE = 100  # sompi per gram: the least a node relays for, mainnet and testnet alike
HARD_FEE_CAP = 2 * 100_000_000
HISTORY_KEEP = 50
TEST_NAME = "a_payout_is_built_and_judged_by_the_node_rules"


class PayoutError(Exception):
    """A payout that stopped. `sent` says whether anything may have been broadcast."""

    def __init__(self, message: str, sent: bool = False):
        super().__init__(message)
        self.sent = sent


class NoAnswer(Exception):
    """A submission whose answer was lost: it may or may not have been accepted."""


# --------------------------------------------------------------------------
# Config and state
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PayoutConfig:
    network: str
    builder: Path             # the compiled payout builder (deploy/install.sh makes it)
    key_file: Path            # issuer key, 64 hex; readable only by the bridge user
    state_file: Path
    issuer_address: str
    coin_value: int           # sompi in each KCC-20 coin (the holder's deposit)
    max_feerate: int
    fee_cap: int
    build_timeout: int = 900
    wait_seconds: int = 120


def load_config(path: str | Path) -> PayoutConfig:
    raw = tomllib.loads(Path(path).read_text())["payout"]
    cfg = PayoutConfig(
        network=raw["network"],
        builder=Path(raw["builder"]),
        key_file=Path(raw["key_file"]),
        state_file=Path(raw["state_file"]),
        issuer_address=raw["issuer_address"],
        coin_value=int(raw["coin_value"]),
        max_feerate=int(raw.get("max_feerate", 1000)),
        fee_cap=int(raw.get("fee_cap", 100_000_000)),
        build_timeout=int(raw.get("build_timeout", 900)),
        wait_seconds=int(raw.get("wait_seconds", 120)),
    )
    if cfg.network not in PREFIXES:
        raise PayoutError(f"unknown network {cfg.network!r}")
    x_only_owner(cfg.issuer_address, cfg.network)
    if cfg.coin_value <= 0 or not 0 < cfg.fee_cap <= HARD_FEE_CAP:
        raise PayoutError("coin_value must be positive and fee_cap between 1 and 2 KAS in sompi")
    if cfg.max_feerate < MIN_FEERATE:
        raise PayoutError(f"max_feerate below {MIN_FEERATE}")
    return cfg


def load_state(path: Path) -> dict:
    state = json.loads(path.read_text())
    if state.get("format") != STATE_FORMAT:
        raise PayoutError(f"{path} is not a {STATE_FORMAT} file")
    return state


def save_state(path: Path, state: dict) -> None:
    """Atomic: write a temporary file, flush it to disk, rename it over the old one."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(state, indent=2) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


@contextmanager
def locked(path: Path):
    with open(path.with_name(path.name + ".lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise PayoutError("another payout is running") from None
        yield


def init_state(path: Path, network: str, covenant_id: str, reserve: dict) -> dict:
    """The first state, from the genesis run's reserve coin. Refuses to overwrite."""
    for key in ("transaction_id", "index", "value", "amount", "script_public_key_version", "script_public_key"):
        if key not in reserve:
            raise PayoutError(f"reserve.{key} is missing")
    state = {
        "format": STATE_FORMAT,
        "network": network,
        "covenant_id": covenant_id,
        "reserve": reserve,
        "pending": None,
        "history": [],
    }
    with open(path, "x", encoding="utf-8") as f:
        f.write(json.dumps(state, indent=2) + "\n")
    return state


# --------------------------------------------------------------------------
# Request and the check of the builder's result (pure, unit-tested)
# --------------------------------------------------------------------------


def make_request(cfg: PayoutConfig, state: dict, payer: dict, recipient: bytes, amount: int,
                 burn_txid: str, feerate: int, scheme: str = "schnorr", sweep: list | None = None) -> dict:
    r = state["reserve"]
    return {
        "format": REQUEST_FORMAT,
        "network": cfg.network,
        "burn_txid": burn_txid,
        "feerate": feerate,
        "fee_cap": cfg.fee_cap,
        "coin_value": cfg.coin_value,
        "covenant_id": state["covenant_id"],
        "reserve": {k: r[k] for k in ("transaction_id", "index", "value", "amount")},
        "payer": {k: payer[k] for k in ("transaction_id", "index", "value")},
        "sweep": [{k: c[k] for k in ("transaction_id", "index", "value")} for c in (sweep or [])],
        "recipient": recipient.hex(),
        "recipient_scheme": scheme,
        "amount": amount,
    }


def check_result(result: dict, request: dict, state: dict, issuer_x_only: bytes) -> list[str]:
    """Everything that is wrong with the builder's result; empty when it is the payout asked for."""
    wrong = []

    def need(cond: bool, what: str) -> None:
        if not cond:
            wrong.append(what)

    need(result.get("format") == RESULT_FORMAT, "format")
    need(result.get("network") == request["network"], "network")
    need(result.get("burn_txid") == request["burn_txid"], "burn txid")
    need(result.get("covenant_id") == request["covenant_id"], "covenant id")
    need(result.get("issuer") == issuer_x_only.hex(), "issuer key")
    need(result.get("recipient") == request["recipient"], "recipient")
    need(result.get("recipient_scheme") == request.get("recipient_scheme", "schnorr"), "recipient scheme")
    need(result.get("amount") == request["amount"], "amount")
    fee = result.get("fee")
    need(isinstance(fee, int) and 0 < fee <= min(request["fee_cap"], HARD_FEE_CAP), "fee within the cap")

    r = state["reserve"]
    before = result.get("reserve_before", {})
    for key in ("transaction_id", "index", "value", "amount", "script_public_key_version", "script_public_key"):
        need(before.get(key) == r.get(key), f"reserve_before.{key}")
    after = result.get("reserve_after", {})
    need(after.get("amount") == r["amount"] - request["amount"], "reserve_after.amount")
    need(after.get("index") == 1 and after.get("value") == request["coin_value"], "reserve_after coin")
    holder = result.get("holder_coin", {})
    need(holder.get("index") == 0 and holder.get("amount") == request["amount"]
         and holder.get("value") == request["coin_value"], "holder coin")

    tx = result.get("transaction", {})
    txid = tx.get("transaction_id")
    need(isinstance(txid, str) and len(txid) == 64, "transaction id")
    for part in (after, holder, result.get("payer_after", {})):
        need(part.get("transaction_id") == txid, "outputs belong to the transaction")
    ins, outs = tx.get("inputs", []), tx.get("outputs", [])
    sweep = request.get("sweep") or []
    need(len(ins) == 2 + len(sweep) and len(outs) == 3, "reserve, payer and swept inputs; three outputs")
    if len(ins) == 2 + len(sweep) and len(outs) == 3:
        for n, c in enumerate(sweep, start=2):
            need((ins[n]["transaction_id"], ins[n]["index"], ins[n]["spends"]["value"])
                 == (c["transaction_id"], c["index"], c["value"]), f"input {n} is swept coin {n - 2}")
            need(ins[n]["spends"]["covenant_id"] is None
                 and ins[n]["spends"]["script_public_key"] == p2pk_script_hex(issuer_x_only), f"input {n} is the issuer's")
        need((ins[0]["transaction_id"], ins[0]["index"]) == (r["transaction_id"], r["index"]), "input 0 is the reserve")
        need((ins[1]["transaction_id"], ins[1]["index"]) == (request["payer"]["transaction_id"], request["payer"]["index"]),
             "input 1 is the payer")
        need(ins[0]["spends"]["script_public_key"] == r["script_public_key"], "input 0 spends the reserve script")
        need(ins[0]["spends"]["covenant_id"] == request["covenant_id"], "input 0 carries the covenant")
        need(ins[1]["spends"]["covenant_id"] is None, "input 1 is a plain coin")
        need(ins[1]["spends"]["script_public_key"] == p2pk_script_hex(issuer_x_only), "input 1 is the issuer's")
        for i in (0, 1):
            b = outs[i].get("covenant_binding") or {}
            need(b.get("authorizing_input") == 0 and b.get("covenant_id") == request["covenant_id"],
                 f"output {i} bound to the covenant")
            need(outs[i]["value"] == request["coin_value"], f"output {i} value")
        need(outs[0]["script_public_key"] == holder.get("script_public_key"), "output 0 script")
        need(outs[1]["script_public_key"] == after.get("script_public_key"), "output 1 script")
        need(outs[2].get("covenant_binding") is None
             and outs[2]["script_public_key"] == p2pk_script_hex(issuer_x_only), "output 2 is change to the issuer")
        total_in = sum(i["spends"]["value"] for i in ins)
        total_out = sum(o["value"] for o in outs)
        need(total_in - total_out == fee, "inputs minus outputs is the fee")
        need(ins[1]["spends"]["value"] == request["payer"]["value"], "payer value")
    need(tx.get("payload") == "" and tx.get("gas") == 0 and tx.get("lock_time") == 0, "no payload, gas or lock time")
    return wrong


MAX_SWEEP = 10


def _plain_issuer_coins(entries: list, issuer_script: str) -> list:
    coins = []
    for e in entries:
        u = e["utxoEntry"]
        if u.get("covenantId") or u.get("isCoinbase") or entry_script(e) != (0, issuer_script):
            continue
        coins.append({"transaction_id": e["outpoint"]["transactionId"], "index": e["outpoint"]["index"],
                      "value": u["amount"], "entry": e})
    return sorted(coins, key=lambda c: (c["value"], c["transaction_id"], c["index"]))


def pick_coins(entries: list, issuer_script: str, need_sompi: int) -> tuple[dict, list] | None:
    """(payer, coins to sweep) that together cover `need_sompi`.

    Holders' 0.5 KAS deposits arrive as small coins. Each payout sweeps up to MAX_SWEEP of them
    into its change, so the deposits pay for the holders' new coins instead of piling up.
    """
    coins = _plain_issuer_coins(entries, issuer_script)
    big = [c for c in coins if c["value"] >= need_sompi]
    if big:
        payer = big[0]
        sweep = [c for c in coins if c["value"] < need_sompi][:MAX_SWEEP]
        return payer, sweep
    chosen = []
    for c in reversed(coins):
        chosen.append(c)
        if sum(x["value"] for x in chosen) >= need_sompi:
            break
        if len(chosen) > MAX_SWEEP:
            return None
    if sum(x["value"] for x in chosen) < need_sompi:
        return None
    return chosen[0], chosen[1:]


def pick_payer(entries: list, issuer_script: str, need_sompi: int) -> dict | None:
    picked = pick_coins(entries, issuer_script, need_sompi)
    return picked[0] if picked else None


def entry_script(entry: dict) -> tuple:
    """(version, script hex) of a node's UTXO entry."""
    script = entry["utxoEntry"]["scriptPublicKey"]
    if isinstance(script, str):
        return int(script[:4], 16), script[4:]
    if isinstance(script, dict):
        return script["version"], script["script"]
    return script.version, script.script


def find_entry(entries: list, coin: dict) -> dict | None:
    for e in entries:
        if (e["outpoint"]["transactionId"], e["outpoint"]["index"]) == (coin["transaction_id"], coin["index"]):
            return e
    return None


def entry_matches(entry: dict, coin: dict, covenant_id: str | None) -> list[str]:
    u = entry["utxoEntry"]
    wrong = []
    if u["amount"] != coin["value"]:
        wrong.append(f"value {u['amount']} not {coin['value']}")
    if (u.get("covenantId") or None) != covenant_id:
        wrong.append("covenant id")
    if entry_script(entry) != (coin["script_public_key_version"], coin["script_public_key"]):
        wrong.append("script")
    return wrong


def choose_feerate(estimate: dict, max_feerate: int) -> int:
    rate = math.ceil(estimate["priorityBucket"]["feerate"])
    return max(MIN_FEERATE, min(rate, max_feerate))


# --------------------------------------------------------------------------
# The builder
# --------------------------------------------------------------------------


def run_builder(cfg: PayoutConfig, request: dict, workdir: Path) -> dict:
    req_path = workdir / "request.json"
    out_path = workdir / "result.json"
    req_path.write_text(json.dumps(request, indent=2) + "\n")
    env = dict(os.environ)
    env.update({
        "DOGK_PAYOUT_INPUT": str(req_path),
        "DOGK_PAYOUT_OUTPUT": str(out_path),
        "DOGK_ISSUER_KEY_FILE": str(cfg.key_file),
    })
    cmd = [str(cfg.builder), "--exact", TEST_NAME, "--nocapture", "--test-threads=1"]
    try:
        proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True,
                              timeout=cfg.build_timeout)
    except subprocess.TimeoutExpired:
        raise PayoutError("the builder timed out") from None
    except OSError as e:
        raise PayoutError(f"the builder could not be started: {e}") from None
    if proc.returncode != 0 or not out_path.exists():
        lines = [l for l in (proc.stdout + proc.stderr).splitlines() if "no payout was written" in l or "panicked" in l]
        raise PayoutError("the builder refused: " + (" | ".join(lines[-3:]) or f"exit {proc.returncode}"))
    return json.loads(out_path.read_text())


# --------------------------------------------------------------------------
# The node (kaspa SDK, only on the server)
# --------------------------------------------------------------------------


class KaspaNode:
    REFUSAL_MARK = "Rejected transaction"

    def __init__(self, network: str):
        import kaspa  # noqa: F401  (fails clearly when the SDK is missing)
        self.network = network
        self.client = None

    async def open(self):
        from kaspa import Resolver, RpcClient
        self.client = RpcClient(resolver=Resolver(), network_id=self.network)
        await asyncio.wait_for(self.client.connect(), timeout=60)
        await self.check()

    async def check(self):
        info = await asyncio.wait_for(self.client.get_server_info(), timeout=60)
        if info.get("networkId") != self.network:
            raise PayoutError(f"node is on {info.get('networkId')!r}, not {self.network!r}")
        if not info.get("isSynced"):
            raise PayoutError("node is not synced")

    async def close(self):
        try:
            await self.client.disconnect()
        except Exception:
            pass

    async def utxos(self, address: str) -> list:
        last = None
        for attempt in range(4):
            try:
                result = await asyncio.wait_for(
                    self.client.get_utxos_by_addresses({"addresses": [address]}), timeout=60)
                return list(result["entries"])
            except Exception as e:  # public nodes drop connections now and then
                last = e
                await asyncio.sleep(2 + attempt)
                try:
                    await asyncio.wait_for(self.client.connect(), timeout=60)
                    await self.check()
                except PayoutError:
                    raise
                except Exception:
                    pass
        raise PayoutError(f"node could not be read: {last}")

    async def fee_estimate(self) -> dict:
        return (await asyncio.wait_for(self.client.get_fee_estimate(), timeout=60))["estimate"]

    def address_of(self, version: int, script: str) -> str:
        from kaspa import ScriptPublicKey, address_from_script_public_key
        net = "mainnet" if self.network == "mainnet" else "testnet"
        return address_from_script_public_key(ScriptPublicKey(version, script), net).to_string()

    async def submit(self, tx: dict, entries: list) -> tuple[bool, str]:
        built = build_sdk_transaction(tx, entries)
        if built.id != tx["transaction_id"]:
            raise PayoutError(f"the SDK builds id {built.id}, the builder says {tx['transaction_id']}")
        await self.check()
        try:
            result = await asyncio.wait_for(
                self.client.submit_transaction({"transaction": built, "allowOrphan": False}), timeout=60)
            return True, str(result["transactionId"])
        except Exception as e:
            reason = str(e) or type(e).__name__
            if self.REFUSAL_MARK in reason:
                return False, reason
            raise NoAnswer(reason) from e


def build_sdk_transaction(tx: dict, entries: list):
    """The transaction as a kaspa SDK object, from the builder's entry (as launch_send.py does)."""
    from kaspa import (CovenantBinding, Hash, ScriptPublicKey, Transaction, TransactionInput,
                       TransactionOutpoint, TransactionOutput, UtxoEntryReference)
    inputs = []
    for n, item in enumerate(tx["inputs"]):
        inputs.append(TransactionInput(
            TransactionOutpoint(Hash(item["transaction_id"]), item["index"]),
            bytes.fromhex(item["signature_script"]),
            sequence=item["sequence"],
            sig_op_count=item["sig_op_count"],
            compute_budget=item["compute_budget"],
            utxo=UtxoEntryReference.from_dict(entries[n]),
        ))
    outputs = []
    for item in tx["outputs"]:
        b = item["covenant_binding"]
        binding = CovenantBinding(b["authorizing_input"], Hash(b["covenant_id"])) if b else None
        outputs.append(TransactionOutput(
            item["value"], ScriptPublicKey(item["script_public_key_version"], item["script_public_key"]), binding))
    built = Transaction(tx["version"], inputs, outputs, lock_time=tx["lock_time"],
                        subnetwork_id=bytes.fromhex(tx["subnetwork_id"]), gas=tx["gas"],
                        payload=bytes.fromhex(tx["payload"]), mass=tx["mass"])
    built.finalize()
    return built


# --------------------------------------------------------------------------
# The payout
# --------------------------------------------------------------------------


async def wait_for(node, address: str, coin: dict, seconds: int) -> dict | None:
    deadline = time.monotonic() + seconds
    while True:
        entry = find_entry(await node.utxos(address), coin)
        if entry is not None or time.monotonic() >= deadline:
            return entry
        await asyncio.sleep(2)


def finish(state: dict, pending: dict) -> None:
    """The pending payout is on chain: its reserve coin becomes the reserve."""
    state["reserve"] = pending["reserve_after"]
    state["history"] = (state.get("history", []) + [{
        "burn_txid": pending["burn_txid"], "txid": pending["transaction"]["transaction_id"],
        "to": pending["to"], "amount": pending["amount"], "fee": pending["fee"],
        "done_at": int(time.time()),
    }])[-HISTORY_KEEP:]
    state["pending"] = None


async def settle_pending(cfg: PayoutConfig, node, state: dict) -> str | None:
    """Brings an earlier signed payout to an end. Returns its txid when it is on chain."""
    pending = state.get("pending")
    if not pending:
        return None
    after = pending["reserve_after"]
    after_addr = node.address_of(after["script_public_key_version"], after["script_public_key"])
    if find_entry(await node.utxos(after_addr), after) is None:
        r = state["reserve"]
        reserve_addr = node.address_of(r["script_public_key_version"], r["script_public_key"])
        reserve_entry = find_entry(await node.utxos(reserve_addr), r)
        if reserve_entry is None:
            raise PayoutError("the reserve coin is spent but the pending payout's coin is not there; "
                              "check by hand before anything else", sent=True)
        entries = [reserve_entry] + pending.get("plain_entries", [pending.get("payer_entry")])
        try:
            await node.submit(pending["transaction"], entries)
        except NoAnswer as e:
            raise PayoutError(f"resubmitting the pending payout got no answer: {e}", sent=True) from None
        if await wait_for(node, after_addr, after, cfg.wait_seconds) is None:
            raise PayoutError("the pending payout is still not on chain", sent=True)
    txid = pending["transaction"]["transaction_id"]
    finish(state, pending)
    save_state(cfg.state_file, state)
    return txid


async def pay(cfg: PayoutConfig, node, covenant: str, to: str, amount: int, burn_txid: str) -> str:
    state = load_state(cfg.state_file)
    if state["network"] != cfg.network:
        raise PayoutError("the state file is for another network")
    if covenant != state["covenant_id"]:
        raise PayoutError("unknown covenant id for this reserve")
    if amount <= 0 or amount > state["reserve"]["amount"]:
        raise PayoutError(f"amount {amount} is not payable from a reserve of {state['reserve']['amount']}")
    try:
        scheme, recipient = owner_of(to, cfg.network)
    except AddressError as e:
        raise PayoutError(f"cannot pay {to}: {e}") from None
    issuer = x_only_owner(cfg.issuer_address, cfg.network)
    if recipient == issuer:
        raise PayoutError("the recipient is the bridge's own key")

    # An earlier signed payout first. If it was this very burn, it is done.
    pending = state.get("pending")
    done = await settle_pending(cfg, node, state)
    if done is not None and pending["burn_txid"] == burn_txid:
        return done
    for item in state.get("history", []):
        if item["burn_txid"] == burn_txid:
            return item["txid"]

    r = state["reserve"]
    reserve_addr = node.address_of(r["script_public_key_version"], r["script_public_key"])
    reserve_entry = find_entry(await node.utxos(reserve_addr), r)
    if reserve_entry is None:
        raise PayoutError("the reserve coin is not on chain (spent, or not yet confirmed)")
    wrong = entry_matches(reserve_entry, r, state["covenant_id"])
    if wrong:
        raise PayoutError("the reserve coin on chain differs: " + ", ".join(wrong))

    issuer_script = p2pk_script_hex(issuer)
    picked = pick_coins(await node.utxos(cfg.issuer_address), issuer_script, cfg.coin_value + cfg.fee_cap)
    payer, sweep = picked if picked else (None, [])
    if payer is None:
        raise PayoutError(f"no plain coin of at least {cfg.coin_value + cfg.fee_cap} sompi at the issuer address")
    feerate = choose_feerate(await node.fee_estimate(), cfg.max_feerate)

    request = make_request(cfg, state, payer, recipient, amount, burn_txid, feerate, scheme, sweep)
    with tempfile.TemporaryDirectory(prefix="dogk-payout-", dir=cfg.state_file.parent) as work:
        result = run_builder(cfg, request, Path(work))
    wrong = check_result(result, request, state, issuer)
    if wrong:
        raise PayoutError("the builder's result does not match the request: " + ", ".join(wrong))

    tx = result["transaction"]
    state["pending"] = {
        "burn_txid": burn_txid, "to": to, "amount": amount, "fee": result["fee"],
        "transaction": tx, "reserve_after": result["reserve_after"],
        "plain_entries": [payer["entry"]] + [c["entry"] for c in sweep], "signed_at": int(time.time()),
    }
    save_state(cfg.state_file, state)

    try:
        accepted, answer = await node.submit(tx, [reserve_entry, payer["entry"]] + [c["entry"] for c in sweep])
    except NoAnswer as e:
        raise PayoutError(f"no answer to the submission: {e}", sent=True) from None
    if not accepted:
        # The node's own refusal: nothing went out. This signed transaction is dropped.
        state["pending"] = None
        save_state(cfg.state_file, state)
        raise PayoutError(f"the node refused the payout: {answer[:300]}")
    after = result["reserve_after"]
    after_addr = node.address_of(after["script_public_key_version"], after["script_public_key"])
    if await wait_for(node, after_addr, after, cfg.wait_seconds) is None:
        raise PayoutError("submitted, but the new reserve coin was not seen in time", sent=True)
    finish(state, state["pending"])
    save_state(cfg.state_file, state)
    return tx["transaction_id"]


def reserve_from_chain(chain: dict, issuer_x_only: bytes) -> tuple[str, dict]:
    """(covenant id, reserve coin) from a `kcc20-launch-chain/1` file: the unspent KCC-20
    coin owned by the issuer after the last accepted step. Probes never went on chain."""
    covenant = chain["covenant_id"]
    spent = {(i["transaction_id"], i["index"]) for step in chain["steps"] for i in step["inputs"]}
    found = []
    for step in chain["steps"]:
        for index, out in enumerate(step["outputs"]):
            state = out.get("state") or {}
            if (state.get("contract") == "KCC20" and state.get("owner") == issuer_x_only.hex()
                    and (step["transaction_id"], index) not in spent):
                found.append({
                    "transaction_id": step["transaction_id"], "index": index, "value": out["value"],
                    "amount": state["amount"],
                    "script_public_key_version": out["script_public_key_version"],
                    "script_public_key": out["script_public_key"],
                })
    if len(found) != 1:
        raise PayoutError(f"expected one unspent issuer token coin in the chain file, found {len(found)}")
    return covenant, found[0]


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------


async def _main_check(cfg: PayoutConfig) -> int:
    """Read-only: is the reserve coin on chain, and can the issuer pay a payout?"""
    state = load_state(cfg.state_file)
    node = KaspaNode(cfg.network)
    try:
        await node.open()
        r = state["reserve"]
        addr = node.address_of(r["script_public_key_version"], r["script_public_key"])
        entry = find_entry(await node.utxos(addr), r)
        print(f"covenant : {state['covenant_id']}")
        print(f"reserve  : {r['amount']} units at {r['transaction_id']}:{r['index']}")
        if entry is None:
            print("           NOT on chain (spent or unknown)")
        else:
            wrong = entry_matches(entry, r, state["covenant_id"])
            print("           on chain" + (" BUT differs: " + ", ".join(wrong) if wrong else ", matches"))
        issuer = x_only_owner(cfg.issuer_address, cfg.network)
        coins = await node.utxos(cfg.issuer_address)
        plain = [e["utxoEntry"]["amount"] for e in coins if not e["utxoEntry"].get("covenantId")]
        need = cfg.coin_value + cfg.fee_cap
        print(f"issuer   : {cfg.issuer_address}")
        print(f"           {len(plain)} plain coins, {sum(plain) / 1e8:.8f} KAS; largest {max(plain, default=0) / 1e8:.8f}")
        print(f"           a payout needs one coin of at least {need / 1e8:.8f} KAS: "
              + ("OK" if pick_payer(coins, p2pk_script_hex(issuer), need) else "MISSING"))
        print(f"pending  : {'yes, ' + state['pending']['burn_txid'] if state.get('pending') else 'none'}")
        est = await node.fee_estimate()
        print(f"feerate  : {choose_feerate(est, cfg.max_feerate)} sompi/gram would be used")
        return 0
    finally:
        await node.close()


def report(obj: dict) -> None:
    print(json.dumps(obj), flush=True)


async def _main_pay(args) -> int:
    cfg = load_config(args.config)
    node = KaspaNode(cfg.network)
    try:
        with locked(cfg.state_file):
            await node.open()
            txid = await pay(cfg, node, args.covenant, args.to, args.amount, args.burn_txid)
        report({"ok": True, "txid": txid})
        return 0
    except PayoutError as e:
        report({"ok": False, "sent": e.sent, "error": str(e)})
        return 1
    except Exception as e:  # anything unforeseen: assume it may have been sent
        report({"ok": False, "sent": True, "error": f"{type(e).__name__}: {e}"})
        return 2
    finally:
        if node.client is not None:
            await node.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m bridge.payout")
    p.add_argument("--config", required=True)
    sub = p.add_subparsers(dest="cmd")
    init = sub.add_parser("init", help="write the first state file from the genesis reserve coin")
    init.add_argument("--covenant", required=True)
    init.add_argument("--reserve-json", required=True,
                      help='{"transaction_id","index","value","amount","script_public_key_version","script_public_key"}')
    from_chain = sub.add_parser("init-from-chain", help="write the first state file from a run's chain.json")
    from_chain.add_argument("--chain", required=True)
    sub.add_parser("show", help="print the state file")
    sub.add_parser("check", help="read-only: reserve on chain, issuer funds, fee rate")
    # The bridge calls it without a sub-command, with these flags:
    p.add_argument("--covenant")
    p.add_argument("--to")
    p.add_argument("--amount", type=int)
    p.add_argument("--burn-txid")
    args = p.parse_args(argv)

    if args.cmd == "init":
        cfg = load_config(args.config)
        init_state(cfg.state_file, cfg.network, args.covenant, json.loads(args.reserve_json))
        print(f"state written to {cfg.state_file}")
        return 0
    if args.cmd == "init-from-chain":
        cfg = load_config(args.config)
        covenant, reserve = reserve_from_chain(json.loads(Path(args.chain).read_text()),
                                               x_only_owner(cfg.issuer_address, cfg.network))
        init_state(cfg.state_file, cfg.network, covenant, reserve)
        print(f"reserve: {reserve['amount']} units at {reserve['transaction_id']}:{reserve['index']}")
        print(f"covenant: {covenant}")
        print(f"state written to {cfg.state_file}")
        return 0
    if args.cmd == "check":
        return asyncio.run(_main_check(load_config(args.config)))
    if args.cmd == "show":
        cfg = load_config(args.config)
        print(json.dumps(load_state(cfg.state_file), indent=2))
        return 0
    if not (args.covenant and args.to and args.amount is not None and args.burn_txid):
        report({"ok": False, "sent": False, "error": "need --covenant --to --amount --burn-txid"})
        return 1
    return asyncio.run(_main_pay(args))


if __name__ == "__main__":
    sys.exit(main())
