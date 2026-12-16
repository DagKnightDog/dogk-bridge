"""Create the DOGK KCC-20 token with its details on chain, and make it the bridge reserve.

    python3 -m bridge.genesis --config /etc/dogk-bridge/payout.toml \
        --metadata /opt/dogk-bridge/assets/dogk-metadata.json --supply 227000000000000000

Two transactions, built and judged by the genesis builder (payout/dogk_genesis.rs):
  1. details: an issuer coin back to the issuer, payload 0x00 + the metadata JSON (KCC-23 draft)
  2. genesis: spends output 0 of (1) and creates the reserve, the whole supply in one KCC-20
     coin of the issuer key.

Both are saved to a record file before anything is sent. Sending is idempotent: a step whose
output is already on chain is skipped, so `--resume <record>` after an interruption re-sends the
same signed transactions and nothing else. When both are on chain the payout state file is
written for the new token (an older state file is kept with a date suffix).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

from .kaspa_address import p2pk_script_hex, x_only_owner
from .payout import (KaspaNode, NoAnswer, PayoutConfig, PayoutError, choose_feerate, entry_matches,
                     find_entry, init_state, load_config, locked, pick_payer, wait_for)
import subprocess
import os

REQUEST_FORMAT = "dogk-genesis-request/1"
RESULT_FORMAT = "dogk-genesis/1"
TEST_NAME = "a_genesis_with_details_is_built_and_judged_by_the_node_rules"


def metadata_text(path: Path) -> str:
    """The exact JSON that goes on chain: compact, keys in the file's order, ASCII only."""
    meta = json.loads(path.read_text())
    if not isinstance(meta, dict) or not (meta.get("name") or meta.get("symbol")):
        raise PayoutError("the metadata needs a name or a symbol")
    if len(str(meta.get("name", ""))) > 48 or len(str(meta.get("symbol", ""))) > 12:
        raise PayoutError("name over 48 or symbol over 12 characters")
    if "decimals" in meta and not (isinstance(meta["decimals"], int) and 0 <= meta["decimals"] <= 18):
        raise PayoutError("decimals must be a whole number from 0 to 18")
    return json.dumps(meta, separators=(",", ":"), ensure_ascii=True)


def builder_path(cfg: PayoutConfig) -> Path:
    return cfg.builder.with_name("dogk-genesis-builder")


def run_builder(cfg: PayoutConfig, request: dict, workdir: Path) -> dict:
    req, out = workdir / "genesis-request.json", workdir / "genesis.json"
    req.write_text(json.dumps(request, indent=2) + "\n")
    env = dict(os.environ, DOGK_GENESIS_INPUT=str(req), DOGK_GENESIS_OUTPUT=str(out),
               DOGK_ISSUER_KEY_FILE=str(cfg.key_file))
    cmd = [str(builder_path(cfg)), "--exact", TEST_NAME, "--nocapture", "--test-threads=1"]
    try:
        proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, timeout=cfg.build_timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PayoutError(f"the genesis builder did not run: {e}") from None
    if proc.returncode != 0 or not out.exists():
        lines = [l for l in (proc.stdout + proc.stderr).splitlines() if "no genesis was written" in l or "panicked" in l]
        raise PayoutError("the genesis builder refused: " + (" | ".join(lines[-3:]) or f"exit {proc.returncode}"))
    return json.loads(out.read_text())


def check_result(g: dict, request: dict, issuer: bytes) -> list[str]:
    wrong = []

    def need(cond, what):
        if not cond:
            wrong.append(what)

    script = p2pk_script_hex(issuer)
    d, gen, r = g.get("details", {}), g.get("genesis", {}), g.get("reserve", {})
    need(g.get("format") == RESULT_FORMAT and g.get("network") == request["network"], "format or network")
    need(g.get("issuer") == issuer.hex(), "issuer")
    need(g.get("metadata") == request["metadata"], "metadata")
    need(d.get("payload") == "00" + request["metadata"].encode().hex(), "details payload")
    f = request["funding"]
    ins, outs = d.get("inputs", []), d.get("outputs", [])
    need(len(ins) == 1 and (ins[0]["transaction_id"], ins[0]["index"]) == (f["transaction_id"], f["index"]),
         "details spends the funding coin")
    need(len(outs) == 1 and outs[0]["script_public_key"] == script and outs[0]["covenant_binding"] is None,
         "details has one output, to the issuer")
    gi, go = gen.get("inputs", []), gen.get("outputs", [])
    need(len(gi) == 1 and (gi[0]["transaction_id"], gi[0]["index"]) == (d.get("transaction_id"), 0),
         "genesis spends details output 0")
    need(len(go) == 2, "genesis has two outputs")
    if len(go) == 2:
        b = go[0].get("covenant_binding") or {}
        need(b.get("authorizing_input") == 0 and b.get("covenant_id") == g.get("covenant_id"), "reserve binding")
        need(go[0]["script_public_key"] == r.get("script_public_key"), "reserve script")
        need(go[1]["script_public_key"] == script and go[1]["covenant_binding"] is None, "genesis change")
    need(r.get("amount") == request["supply"] and r.get("transaction_id") == gen.get("transaction_id")
         and r.get("index") == 0 and r.get("value") == request["coin_value"], "reserve coin")
    need(isinstance(g.get("fees"), int) and g["fees"] <= request["fee_cap"], "fees within the cap")
    for tx in (d, gen):
        need(sum(i["spends"]["value"] for i in tx.get("inputs", [])) - sum(o["value"] for o in tx.get("outputs", []))
             == tx.get("fee"), "inputs minus outputs is the fee")
    return wrong


async def send(cfg: PayoutConfig, node, record: dict) -> None:
    """Sends what is not on chain yet, in order. Safe to run again."""
    g = record["result"]
    d, gen, r = g["details"], g["genesis"], g["reserve"]
    issuer_addr = cfg.issuer_address
    born = {"transaction_id": d["transaction_id"], "index": 0, "value": d["outputs"][0]["value"]}
    reserve_addr = node.address_of(r["script_public_key_version"], r["script_public_key"])

    if find_entry(await node.utxos(reserve_addr), r) is not None:
        print("genesis : already on chain")
        return
    born_entry = find_entry(await node.utxos(issuer_addr), born)
    if born_entry is None:
        f = record["request"]["funding"]
        funding_entry = find_entry(await node.utxos(issuer_addr), f)
        if funding_entry is None:
            raise PayoutError("neither the funding coin nor the details output is on chain; check by hand")
        print("details : sending", d["transaction_id"])
        await submit(node, d, [funding_entry])
        born_entry = await wait_for(node, issuer_addr, born, cfg.wait_seconds)
        if born_entry is None:
            raise PayoutError("details sent but not seen yet; run again with --resume", sent=True)
    print("details : on chain", d["transaction_id"])
    print("genesis : sending", gen["transaction_id"])
    await submit(node, gen, [born_entry])
    entry = await wait_for(node, reserve_addr, r, cfg.wait_seconds)
    if entry is None:
        raise PayoutError("genesis sent but not seen yet; run again with --resume", sent=True)
    wrong = entry_matches(entry, r, g["covenant_id"])
    if wrong:
        raise PayoutError("the reserve on chain differs: " + ", ".join(wrong), sent=True)
    print("genesis : on chain", gen["transaction_id"])


async def submit(node, tx: dict, entries: list) -> None:
    try:
        accepted, answer = await node.submit(tx, entries)
    except NoAnswer as e:
        raise PayoutError(f"no answer from the node ({e}); run again with --resume", sent=True) from None
    if not accepted and "already" not in answer.lower():
        raise PayoutError(f"the node refused it: {answer[:300]}")


def write_state(cfg: PayoutConfig, record: dict) -> None:
    g = record["result"]
    if cfg.state_file.exists():
        old = cfg.state_file.with_name(cfg.state_file.name + time.strftime(".%Y%m%d-%H%M%S"))
        cfg.state_file.rename(old)
        print(f"state   : previous state kept as {old}")
    init_state(cfg.state_file, cfg.network, g["covenant_id"], g["reserve"])
    print(f"state   : {cfg.state_file} now pays out of token {g['covenant_id']}")


async def main_async(args) -> int:
    cfg = load_config(args.config)
    node = KaspaNode(cfg.network)
    try:
        with locked(cfg.state_file):
            await node.open()
            if args.resume:
                record = json.loads(Path(args.resume).read_text())
            else:
                meta = metadata_text(Path(args.metadata))
                issuer = x_only_owner(cfg.issuer_address, cfg.network)
                need = cfg.coin_value + 2 * cfg.fee_cap
                coin = pick_payer(await node.utxos(cfg.issuer_address), p2pk_script_hex(issuer), need)
                if coin is None:
                    raise PayoutError(f"no plain issuer coin of at least {need / 1e8} KAS")
                request = {
                    "format": REQUEST_FORMAT, "network": cfg.network,
                    "feerate": choose_feerate(await node.fee_estimate(), cfg.max_feerate),
                    "fee_cap": cfg.fee_cap, "coin_value": cfg.coin_value, "supply": args.supply,
                    "metadata": meta,
                    "funding": {k: coin[k] for k in ("transaction_id", "index", "value")},
                }
                with tempfile.TemporaryDirectory(prefix="dogk-genesis-", dir=cfg.state_file.parent) as work:
                    result = run_builder(cfg, request, Path(work))
                wrong = check_result(result, request, issuer)
                if wrong:
                    raise PayoutError("the genesis builder's result does not match: " + ", ".join(wrong))
                record = {"request": request, "result": result}
                path = cfg.state_file.with_name(f"genesis-{result['covenant_id'][:16]}.json")
                path.write_text(json.dumps(record, indent=2) + "\n")
                print(f"record  : {path} (use with --resume if interrupted)")
                print(f"token   : {result['covenant_id']}")
                print(f"details : {meta}")
            await send(cfg, node, record)
            write_state(cfg, record)
        return 0
    except PayoutError as e:
        print(f"STOPPED : {e}" + (" (something may have been sent)" if e.sent else " (nothing was sent)"))
        return 1
    finally:
        if node.client is not None:
            await node.close()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python3 -m bridge.genesis")
    p.add_argument("--config", required=True)
    p.add_argument("--metadata")
    p.add_argument("--supply", type=int)
    p.add_argument("--resume", help="a genesis record file from an interrupted run")
    args = p.parse_args(argv)
    if not args.resume and not (args.metadata and args.supply and args.supply > 0):
        p.error("give --metadata and --supply, or --resume")
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    sys.exit(main())
