# dogk-bridge

Swap bridge for DOGK on Kaspa: a holder burns their KRC-20 DOGK, and the bridge
mints the same amount of KCC-20 DOGK back to the address that burned. 1:1, full
balance, open for one year.

Built so one service can run several token routes. DOGK is the first; any other
KRC-20 token can be added as another `[[route]]` in the config.

## How it works

1. **Watch.** Every 20 seconds, read KRC-20 transfers *to the burn address* from
   two independent indexers.
2. **Check.** A burn counts only if both indexers agree on it (same tx id, sender,
   amount, accepted), it is at least 2 minutes old, and it falls inside the swap
   window.
3. **Record.** Each burn is stored once, keyed by its transaction id.
4. **Mint.** The bridge calls the separate KCC-20 minter to send the same amount
   to the burner's address.
5. **Guard.** The bridge pauses itself and alerts if:
   - the indexers disagree about a burn
   - a mint's outcome is unknown (timeout, crash, unreadable reply)
   - the service stopped part-way through a mint
   - total minted would exceed total burned, or the route's mint allowance

## Safety rules

- A burn is minted **at most once**. A crash mid-mint parks that burn as
  `needs_review` for a human to check on chain. It is never retried blindly.
- The mint key **is not in this repo or the config**. Only the mint command can
  read it.
- Tokens always go back to the address that burned. Nobody can redirect a swap.

## Status: what's done and what's next

- [x] Bridge service: watcher, cross-check, ledger, guards, CLI, tests
- [x] Server setup: systemd unit and install script
- [x] Payout builder `payout/dogk_payout.rs`: one transfer out of the bridge
      reserve per burn, built, signed and judged by testnet-10 node rules.
      GitHub compiles it on every push and runs its self-test (two payouts in
      a row; wrong signer and over-payment both refused by the contract)
- [x] Payout command `bridge/payout.py` (the bridge's `mint_command`): reads the
      reserve and a fee coin from a node, runs the builder, re-checks its result,
      saves it as pending before sending, submits, waits, moves the reserve on.
      A lost answer re-sends the same signed transaction, so a burn can't be paid twice
- [x] First real payout on testnet (16 Dec 2026): 1,000 test DOGK from the
      21 Nov reserve to a KasWare testnet wallet, transaction
      a518886d08f241d16756c559dce765324125f25bcc0374d35487289a2d110aba
- [x] Holder deposit: a burn is paid only once a KAS deposit (deposit_sompi,
      0.5 KAS) from the same address has reached the bridge address; one
      deposit pays for one burn (bridge/deposits.py, Kaspa REST API)
- [x] Service runs the payout as its own user with its own Kaspa SDK
      (/opt/dogk-bridge/venv); the installer hands the data folder to that user
- [ ] Token name, ticker, decimals and logo on chain (KCC-23): a version-1
      "preparation" transaction whose payload is 0x00 + JSON
      {"name", "symbol": "DOGK", "decimals": 8, "image", "image_hash"}
      (assets/dogk-metadata.json; logo at https://dagknightdog.com/dogk-logo.jpg,
      which must never move or change); the
      genesis spends its output, so the details are tied to the token ID for
      good. The 21 Nov test token has none, which is why KasWare shows a random
      name and raw base units. Rehearsed on testnet 16 Dec 2026: token
      fdbda302b2774fe6c980b32f38ec9f10405ef2ae328050ed335364014d750b45
      (details tx 6392892e…3b29c, genesis f88a30df…7de828), then a payout
      9749b6d9…99c5a57 of 1,000 DOGK to a KasWare testnet wallet
- [ ] Decide who funds the small KAS deposit each new KCC-20 coin needs (design
      doc: the holder pays about 0.5 KAS as part of the swap)
- [x] Kasplex field names checked against live testnet (16 Dec 2026)
- [x] Second check, independent of any KRC-20 indexer: every burn is read
      straight from the chain (bridge/l1verify.py) and must be exactly the
      standard signed Kasplex transfer by the sender, to the burn address, of
      the burned amount. This closes the September 2026 forged-transfer hole
      (an extra opcode that flipped a failed signature check). A mismatch pauses
- [x] Burn address with no possible owner (tools/burn_address.py):
      mainnet kaspa:qzzylvjcu09vwf5nehpqjg3ze7mlkawvjg605xpfhrzm6xlk3vsxuf7f87j83
      testnet kaspatest:qzzylvjcu09vwf5nehpqjg3ze7mlkawvjg605xpfhrzm6xlk3vsxugc0u3vk4
- [x] First end-to-end swap on testnet (16 Dec 2026): 100 TFMVV burned from
      KasWare (payload form, d03efc49…5e12e) + 0.5 KAS deposit (588054a8…13b67);
      the bridge verified both and paid 100 DOGK (KCC-20) back automatically.
      KRC-20 DOGK does not exist on testnet, so the test route uses TFMVV
- [x] Always-on service on testnet (systemd, 16 Dec 2026). Live attack tests:
      a burn with no deposit was verified and held (969213e0…ea51); a 0.3 KAS
      deposit (below the 0.5 minimum) did not release it; a 0.5 KAS deposit
      did, and the service paid 50 DOGK by itself. Other cases (deposit from
      another address, one deposit for two burns, repeated burn ids, forged
      transfers) are covered by the unit tests
- [x] Swap page at dagknightdog.com/swap/ (site/swap/index.html), testnet preview,
      noindex. Connect KasWare, burn the full KRC-20 balance, send the 0.5 KAS
      deposit, then progress; resumes a burn that is waiting for its deposit.
      Full swap through the page on 16 Dec 2026: 850 TFMVV burned, 850 DOGK
      paid by the service. At launch: set ACTIVE = "mainnet" and fill in the
      mainnet bridge address and swap dates
- [x] Final testnet run with the launch settings (16 Dec 2026): 0.7 KAS deposit,
      0.2 KAS fee cap, deposit sweeping; 1,000 TFMVV swapped through the page and
      paid by the service in seconds (553cbf4e…0997). ECDSA holders and mainnet
      rules are covered by the GitHub self-tests
- [ ] Launch: Thu 17 Dec 2026, 4:00 pm AEDT; swap closes Wed 17 Mar 2027, 4:00 pm AEDT
- [ ] Independent review of the minter setup and bridge code
- [ ] Mainnet deploy from the fresh DOGK-only wallet

## Running it

```bash
# on the server, as root
git clone https://github.com/DagKnightDog/dogk-bridge /root/dogk-bridge
bash /root/dogk-bridge/deploy/install.sh
nano /etc/dogk-bridge/config.toml        # fill in addresses, covenant id, indexers

cd /opt/dogk-bridge
sudo -u dogk-bridge python3 -m bridge --config /etc/dogk-bridge/config.toml once     # one test poll
systemctl enable --now dogk-bridge                                                    # run for real
```

Day-to-day:

```bash
python3 -m bridge --config /etc/dogk-bridge/config.toml status    # totals, pause state
python3 -m bridge --config /etc/dogk-bridge/config.toml pause "reason"
python3 -m bridge --config /etc/dogk-bridge/config.toml resume
# a burn parked as needs_review, after checking the chain:
python3 -m bridge --config ... resolve <burn_txid> minted <mint_txid>   # it did go through
python3 -m bridge --config ... resolve <burn_txid> retry                # it didn't; try again
```

To update after new commits: `cd /root/dogk-bridge && git pull && bash deploy/install.sh && systemctl restart dogk-bridge`

## Tests

```bash
python3 -m unittest discover -s tests -v
```

No third-party packages are needed: Python 3.11+ standard library only.
