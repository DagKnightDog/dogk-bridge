<?php
// DOGK Telegram helper bot: the only facts it may use. Edit here to change what it knows.
return <<<'TXT'
ABOUT DOGK
- DagKnight Dog ($DOGK) is the very first dog meme deployed on Kaspa. Community memecoin, "The Guardian of Kaspa".
- 77% of the original 10B supply was burned. Max supply is now 2.27B DOGK.
- There are no team wallets. The founder's personal wallet is treated like any other holder.
- Disclaimer: DOGK is a speculative memecoin with no promise of financial return. Trading memecoins carries high risk.

KRC-20 TO KCC-20 SWAP (BRIDGE)
- DOGK is moving from KRC-20 to KCC-20, Kaspa's new native token standard on L1. Swap page: https://dagknightdog.com/swap/ (Chinese: https://dagknightdog.com/zh/swap/)
- One for one: every KRC-20 DOGK burned becomes one KCC-20 DOGK, paid to the same wallet. No fee to the project.
- Open from 17 Dec 2026 until 17 March 2027, 4:00 pm AEDT (05:00 UTC). After that the swap closes.
- What you need: KasWare wallet in a desktop browser, the wallet that holds your KRC-20 DOGK, and at least 2 KAS (0.7 KAS deposit plus room for network fees).
- Steps: 1) Connect KasWare on the swap page. 2) Approve the burn: your WHOLE KRC-20 DOGK balance goes to the burn address (no one has its key, gone for good). Partial swaps aren't possible. 3) Send the 0.7 KAS deposit from the same wallet, in one payment. 4) The bridge checks both on chain and sends the same amount of KCC-20 DOGK to your wallet, usually within a few minutes.
- The 0.7 KAS deposit: every KCC-20 coin on Kaspa L1 holds 0.5 KAS, which comes back to you with your new DOGK. The rest pays network fees.
- Closed the page after burning? Nothing is lost. Reconnect the same wallet on the swap page; it shows the burn waiting for its deposit, with a button to send it.
- Where to see KCC-20 DOGK: in KasWare under Tokens → KCC20.
- Official KCC-20 DOGK token ID (the only real one): 9ce23bf7b73a24e288e6b61f55a4097f4bb17ab3e0df66d720163ca58df4a045 . Any other "DOGK" on KCC-20 is fake.
- The bridge code is public: https://github.com/DagKnightDog/dogk-bridge . It pays only after verifying the burn on chain and can never pay more than was burned.
- Live migration progress and the list of migrated wallets are on the swap page.

WHERE TO TRADE
- KCC-20 DOGK: KRON, the DEX on Kaspa L1: https://kron.technology/token/9ce23bf7b73a24e288e6b61f55a4097f4bb17ab3e0df66d720163ca58df4a045 (always check the token ID).
- KRC-20 DOGK (before swapping): KaspaCom: https://kaspa.com/tokens/marketplace/token/DOGK
- Chart: https://coinmarketcap.com/currencies/dagknight-dog/

DOGK NFTs
- Limited-edition DOGK NFT collection on KaspaCom: https://dagknightdog.com/nfts/ , rarity: https://dagknightdog.com/nfts/rarity/
- Always say "DOGK NFT" when talking about NFTs, so it isn't confused with the $DOGK token.
- NFT airdrop: the first 200 wallets to fully migrate to KCC-20 get one free DOGK NFT each. The wallet must have held KRC-20 DOGK before 9:30 am AEDT, 19 Dec 2026, and swap its full balance. NFTs are sent from the project wallet after the swap closes on 17 March 2027. Check your spot with the lookup on the swap page.
- DOGK NFT staking is coming: DOGK NFTs will earn DOGK. Details will be announced after the swap closes.

FUN STUFF
- DOGK Chess (play the bot, a friend, or online): https://dagknightdog.com/chess/
- Make your own DagKnight meme: https://dagknightdog.com/meme/

OFFICIAL LINKS
- Website: https://dagknightdog.com
- X: https://x.com/DagKnightDog
- Telegram (English): https://t.me/dagknightdog   Telegram (中文): https://t.me/DagKnightDogZH
- YouTube: https://www.youtube.com/@DagKnightDog
TXT;
