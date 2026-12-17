"""Build site/zh/swap/index.html (Simplified Chinese) from site/swap/index.html,
and add the 中文 language switch + hreflang to the English swap page.
Every replacement must match, or the script stops."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EN = ROOT / "site/swap/index.html"
ZH = ROOT / "site/zh/swap/index.html"

SW_CSS = ("  .lang-sw{display:inline-flex;align-items:center;gap:7px;padding:7px 12px;border:1px solid rgba(73,234,203,.35);"
          "border-radius:12px;font-weight:700;font-size:14px;text-decoration:none;color:#eafffa;white-space:nowrap}"
          ".lang-sw:hover{border-color:#49EACB;background:rgba(73,234,203,.08)}"
          "@media (max-width:860px){.lang-sw{margin-left:auto;padding:6px 10px}.lang-sw + .btn{display:none}}\n")
HREFLANG = ('<link rel="alternate" hreflang="en" href="https://dagknightdog.com/swap/">\n'
            '<link rel="alternate" hreflang="zh-CN" href="https://dagknightdog.com/zh/swap/">\n'
            '<link rel="alternate" hreflang="x-default" href="https://dagknightdog.com/swap/">\n')
BUY = '    <a class="btn btn-pri" href="https://kaspa.com/tokens/marketplace/token/DOGK"'


def sub(s, a, b, count_min=1):
    n = s.count(a)
    if n < count_min:
        raise SystemExit(f"not found ({n}): {a[:80]!r}")
    return s.replace(a, b)


def add_switch(s, zh):
    if 'class="lang-sw"' in s:
        return s
    s = sub(s, "</head>", HREFLANG + "</head>")
    s = sub(s, "  .hidden {", SW_CSS + "  .hidden {")
    link = ('    <a class="lang-sw" href="/swap/" hreflang="en" lang="en">English</a>\n' if zh
            else '    <a class="lang-sw" href="/zh/swap/" hreflang="zh-CN" lang="zh-CN">中文</a>\n')
    return sub(s, BUY, link + BUY)


R = [
    # head
    ('<html lang="en">', '<html lang="zh-CN" translate="no">'),
    ('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="google" content="notranslate">'),
    ("<title>Swap KRC-20 DOGK to KCC-20 | DagKnight Dog</title>", "<title>将 KRC-20 DOGK 兑换为 KCC-20 | DagKnight Dog</title>"),
    ('content="Swap your KRC-20 DOGK for the same amount of KCC-20 DOGK, one for one, straight to your KasWare wallet."',
     'content="将你的 KRC-20 DOGK 一比一兑换为等量的 KCC-20 DOGK，直接发送到你的 KasWare 钱包。"'),
    # header nav
    ('<a href="/#first">First Dog</a>', '<a href="/zh/#first">第一只狗</a>'),
    ('<a href="/#bridge">KCC-20 Bridge</a>', '<a href="/zh/#bridge">KCC-20 跨链桥</a>'),
    ('<a href="/#story">Story</a>', '<a href="/zh/#story">故事</a>'),
    ('<a href="/#tokenomics">Tokenomics</a>', '<a href="/zh/#tokenomics">代币经济</a>'),
    ('<a href="/#gallery">Gallery</a>', '<a href="/zh/#gallery">图库</a>'),
    ('<a href="/meme/">Memes</a>', '<a href="/meme/">表情包</a>'),
    ('<a class="ndrop-t" href="/nfts/">NFTs <span', '<a class="ndrop-t" href="/zh/nfts/">NFT <span'),
    ('<a href="/nfts/">Collection</a><a href="/nfts/rarity/">Rarity</a><a href="/nfts/dex/">NFT Dex</a>',
     '<a href="/zh/nfts/">收藏系列</a><a href="/zh/nfts/rarity/">稀有度</a><a href="/zh/nfts/dex/">NFT 交易所</a>'),
    ('<a href="/#buy">Where to Buy</a>', '<a href="/zh/#buy">购买渠道</a>'),
    ('rel="noopener">Buy $DOGK</a>', 'rel="noopener">购买 $DOGK</a>'),
    ('aria-label="Menu"', 'aria-label="菜单"'),
    ('<a class="brand" href="/">', '<a class="brand" href="/zh/">'),
    # hero
    ('<div class="eyebrow">KRC-20 → KCC-20 · one for one</div>', '<div class="eyebrow">KRC-20 → KCC-20 · 一比一兑换</div>'),
    ("<h1>Swap your DOGK</h1>", "<h1>兑换你的 DOGK</h1>"),
    ("<p>Burn your KRC-20 <span class=\"tk\">DOGK</span> and receive the same amount of KCC-20 DOGK, Kaspa's new native token standard, straight to the same wallet.</p>",
     "<p>销毁你的 KRC-20 <span class=\"tk\">DOGK</span>，即可在同一个钱包中收到等量的 KCC-20 DOGK——Kaspa 全新的原生代币标准。</p>"),
    ("<span>No fee to the project</span><span>Supply capped at 2.27B</span><span>Open until 17 Mar 2027</span>",
     "<span>项目方不收取任何费用</span><span>供应量上限 22.7 亿</span><span>开放至 2027 年 3 月 17 日</span>"),
    ('<span id="statusLbl">Opens in</span>', '<span id="statusLbl">距离开放</span>'),
    ('<span class="tag">KRC-20 · BURN</span>', '<span class="tag">KRC-20 · 销毁</span>'),
    # connect
    ("<h2>Connect your wallet</h2>", "<h2>连接你的钱包</h2>"),
    ('Use KasWare in a desktop browser, with the wallet that holds your KRC-20 <span class="tk">DOGK</span>.',
     '请在电脑浏览器中使用 KasWare 钱包，并选择持有 KRC-20 <span class="tk">DOGK</span> 的账户。'),
    ('<button class="btn" id="connectBtn">Connect KasWare</button>', '<button class="btn" id="connectBtn">连接 KasWare</button>'),
    ('KasWare was not found in this browser. Install it from <a href="https://www.kasware.xyz" target="_blank" rel="noopener">kasware.xyz</a>, then reload this page.',
     '此浏览器中未找到 KasWare。请从 <a href="https://www.kasware.xyz" target="_blank" rel="noopener">kasware.xyz</a> 安装，然后刷新本页面。'),
    # wallet
    ("<h2>Your wallet</h2>", "<h2>你的钱包</h2>"),
    ('<button class="ghost" id="refreshBtn">Refresh</button>', '<button class="ghost" id="refreshBtn">刷新</button>'),
    ('<small>KRC-20 <span class="tk">DOGK</span> to swap</small>', '<small>可兑换的 KRC-20 <span class="tk">DOGK</span></small>'),
    ("<small>KAS in wallet</small>", "<small>钱包中的 KAS</small>"),
    ("<small>Swaps from this wallet</small>", "<small>此钱包的兑换次数</small>"),
    # swap panel
    ("<h2>Swap</h2>", "<h2>兑换</h2>"),
    ('<p class="note">The swap moves your <b>whole</b> KRC-20 balance. Two KasWare pop-ups, both from this page:</p>',
     '<p class="note">兑换会转移你<b>全部</b>的 KRC-20 余额。本页面会弹出两次 KasWare 确认窗口：</p>'),
    ('<b>Burn your KRC-20 <span class="tk">DOGK</span></b><span>Your full balance, <span class="amtTxt">…</span>, goes to the burn address. Nobody holds a key for it, so these tokens are gone for good.</span>',
     '<b>销毁你的 KRC-20 <span class="tk">DOGK</span></b><span>你的全部余额（<span class="amtTxt">…</span>）将发送到销毁地址。没有任何人持有该地址的私钥，因此这些代币将永久销毁。</span>'),
    ("<b>Send the 0.7 KAS deposit</b><span>Pays for your new KCC-20 coin on Kaspa L1 and the network fee of your payout. It must come from this wallet, in one payment of at least 0.7 KAS.</span>",
     "<b>发送 0.7 KAS 押金</b><span>用于支付你在 Kaspa 一层上的新 KCC-20 代币，以及发放时的网络手续费。押金必须从此钱包一次性发送，金额至少 0.7 KAS。</span>"),
    ('<b>Receive KCC-20 DOGK</b><span>The bridge checks both on chain and sends <span class="amtNum">…</span> KCC-20 DOGK to this wallet, usually within a few minutes.</span>',
     '<b>领取 KCC-20 DOGK</b><span>跨链桥会在链上核实这两笔交易，然后将 <span class="amtNum">…</span> 枚 KCC-20 DOGK 发送到此钱包，通常只需几分钟。</span>'),
    ('<span>I understand my entire KRC-20 <span class="tk">DOGK</span> balance will be burned permanently, and that I receive the same amount of KCC-20 DOGK in this wallet once the bridge has checked my burn and my 0.7 KAS deposit.</span>',
     '<span>我了解我全部的 KRC-20 <span class="tk">DOGK</span> 余额将被永久销毁，并且在跨链桥核实我的销毁交易和 0.7 KAS 押金后，我会在此钱包中收到等量的 KCC-20 DOGK。</span>'),
    ('<button class="btn" id="swapBtn" disabled>Swap my DOGK</button>', '<button class="btn" id="swapBtn" disabled>兑换我的 DOGK</button>'),
    ('<button class="btn hidden" id="depositBtn">Send the 0.7 KAS deposit</button>', '<button class="btn hidden" id="depositBtn">发送 0.7 KAS 押金</button>'),
    # history
    ("<h2>Your swaps</h2>", "<h2>你的兑换记录</h2>"),
    ("Read from Kaspa: your burns and your deposits to the bridge.", "数据直接读取自 Kaspa：你的销毁交易，以及你发送给跨链桥的押金。"),
    ("<thead><tr><th>When</th><th>Burned</th><th>Status</th></tr></thead>", "<thead><tr><th>时间</th><th>销毁数量</th><th>状态</th></tr></thead>"),
    ("KCC-20 DOGK shows in KasWare under <b>Tokens → KCC20</b>.", "KCC-20 DOGK 显示在 KasWare 的 <b>代币（Tokens）→ KCC20</b> 中。"),
    # how it works
    ("<h2>How the swap works</h2>", "<h2>兑换流程</h2>"),
    ("<b>1 · Burn</b><small>Your whole KRC-20 balance goes to the burn address, gone for good.</small>",
     "<b>1 · 销毁</b><small>你全部的 KRC-20 余额发送到销毁地址，永久销毁。</small>"),
    ("<b>2 · 0.7 KAS deposit</b><small>0.5 KAS comes back to you with your new DOGK. The rest pays network fees.</small>",
     "<b>2 · 0.7 KAS 押金</b><small>其中 0.5 KAS 会随新的 DOGK 返还给你，其余用于支付网络手续费。</small>"),
    ("<b>3 · Checked on chain</b><small>The bridge verifies your burn and deposit on Kaspa itself.</small>",
     "<b>3 · 链上核验</b><small>跨链桥直接在 Kaspa 链上核实你的销毁和押金。</small>"),
    ("<b>4 · KCC-20 DOGK</b><small>The same amount lands in your wallet, usually within minutes.</small>",
     "<b>4 · KCC-20 DOGK</b><small>等量的代币到达你的钱包，通常只需几分钟。</small>"),
    # FAQ
    ("<h2>Questions</h2>", "<h2>常见问题</h2>"),
    ("<h3>Is the swap one for one?</h3>", "<h3>是一比一兑换吗？</h3>"),
    ("<p>Yes. Every KRC-20 DOGK you burn becomes one KCC-20 DOGK, paid to the same wallet that burned it. The total KCC-20 supply is 2.27B, matching DOGK's max supply.</p>",
     "<p>是的。你销毁的每一枚 KRC-20 DOGK 都会变成一枚 KCC-20 DOGK，发送到执行销毁的同一个钱包。KCC-20 总供应量为 22.7 亿，与 DOGK 的最大供应量一致。</p>"),
    ("<h3>Why the 0.7 KAS deposit?</h3>", "<h3>为什么需要 0.7 KAS 押金？</h3>"),
    ("<p>On Kaspa L1 every KCC-20 coin holds a small amount of KAS (0.5 KAS), and sending it costs a network fee. Your deposit covers both, so each swap pays its own way. There is no fee to the project.</p>",
     "<p>在 Kaspa 一层上，每个 KCC-20 代币都需要附带少量 KAS（0.5 KAS），发送时还需要网络手续费。你的押金正好覆盖这两项，因此每笔兑换都自给自足。项目方不收取任何费用。</p>"),
    ("<h3>What if I close the page after burning?</h3>", "<h3>如果销毁后关闭了页面怎么办？</h3>"),
    ("<p>Nothing is lost. Come back, connect the same wallet, and this page shows the burn waiting for its deposit with a button to send it. The bridge pays as soon as the deposit arrives.</p>",
     "<p>不会有任何损失。回到本页面，连接同一个钱包，页面会显示正在等待押金的销毁记录，并提供发送押金的按钮。押金到账后，跨链桥会立即发放。</p>"),
    ("<h3>How long is the swap open?</h3>", "<h3>兑换开放多久？</h3>"),
    ('<p id="windowTxt">Until 17 March 2027.</p>', '<p id="windowTxt">开放至 2027 年 3 月 17 日。</p>'),
    ("<h3>Which token is the official KCC-20 DOGK?</h3>", "<h3>哪个是官方的 KCC-20 DOGK？</h3>"),
    ("<p>Only this one. Token ID: ", "<p>只有这一个。代币 ID："),
    ('</code>. Any other "DOGK" on KCC-20 is not ours.</p>', '</code>。KCC-20 上任何其他 “DOGK” 都不是我们的。</p>'),
    ("<h3>Can I check the bridge?</h3>", "<h3>我可以核查跨链桥吗？</h3>"),
    ('<p>The bridge code is public at <a href="https://github.com/DagKnightDog/dogk-bridge" target="_blank" rel="noopener">github.com/DagKnightDog/dogk-bridge</a>. It pays a burn only after checking it on chain itself, and it can never pay more than was burned.</p>',
     '<p>跨链桥代码公开在 <a href="https://github.com/DagKnightDog/dogk-bridge" target="_blank" rel="noopener">github.com/DagKnightDog/dogk-bridge</a>。它只会在自行完成链上核实后才发放，而且发放数量永远不会超过销毁数量。</p>'),
    # footer
    ('<p style="margin-top:12px">The Guardian of Kaspa.</p>', '<p style="margin-top:12px">Kaspa 的守护者。</p>'),
    ("<h4>Useful links</h4>", "<h4>实用链接</h4>"),
    ('<li><a href="/#bridge">KCC-20 bridge</a></li>', '<li><a href="/zh/#bridge">KCC-20 跨链桥</a></li>'),
    ('rel="noopener">Buy on KaspaCom</a></li>', 'rel="noopener">在 KaspaCom 购买</a></li>'),
    ('<li><a href="/nfts/">NFT collection</a></li><li><a href="/nfts/rarity/">NFT rarity</a></li><li><a href="/meme/">Meme Maker</a></li>',
     '<li><a href="/zh/nfts/">NFT 收藏系列</a></li><li><a href="/zh/nfts/rarity/">NFT 稀有度</a></li><li><a href="/meme/">表情包生成器</a></li>'),
    ('rel="noopener">Chart</a></li>', 'rel="noopener">行情图表</a></li>'),
    ('rel="noopener">Media Kit</a></li>', 'rel="noopener">媒体资料包</a></li>'),
    ("<h4>Socials</h4>", "<h4>社交媒体</h4>"),
    ("<h4>Disclaimer</h4><p>Dagknight Dog is a speculative memecoin with no promises of financial return and is subject to volatility. Trading memecoins carries high risk.</p>",
     "<h4>免责声明</h4><p>Dagknight Dog 是一种投机性 Meme 币，不承诺任何财务回报，价格可能大幅波动。交易 Meme 币具有高风险。</p>"),
    ("Copyright © 2026 DagKnight Dog | All rights reserved.", "版权所有 © 2026 DagKnight Dog | 保留所有权利。"),
    # ---- script: what the swap shows while it runs (logic untouched)
    ('return d ? `${d}d ${p(h)}h ${p(m)}m` : `${p(h)}:${p(m)}:${p(x)}`;', 'return d ? `${d}天 ${p(h)}小时 ${p(m)}分` : `${p(h)}:${p(m)}:${p(x)}`;'),
    ('$("windowTxt").textContent = `Until ${new Date(C.closes * 1000).toLocaleDateString(undefined, { dateStyle: "long" })}.`;',
     '$("windowTxt").textContent = `开放至 ${new Date(C.closes * 1000).toLocaleDateString("zh-CN", { dateStyle: "long" })}。`;'),
    ('const when = ms => new Date(Number(ms)).toLocaleString(undefined,', 'const when = ms => new Date(Number(ms)).toLocaleString("zh-CN",'),
    ('$("statusLbl").textContent = "Swap opens in";', '$("statusLbl").textContent = "距离开放";'),
    ('$("statusLbl").textContent = "Opening"; $("statusVal").textContent = "any moment";', '$("statusLbl").textContent = "即将"; $("statusVal").textContent = "开放";'),
    ('$("statusLbl").textContent = "Swap is open · closes in";', '$("statusLbl").textContent = "兑换已开放 · 距离关闭";'),
    ('$("statusLbl").textContent = "The swap has"; $("statusVal").textContent = "closed";', '$("statusLbl").textContent = "兑换"; $("statusVal").textContent = "已关闭";'),
    ('const opensTxt = "The swap opens Thursday 17 December 2026 at 4:00 pm AEDT (05:00 UTC).";', 'const opensTxt = "兑换将于 2026 年 12 月 17 日 05:00（UTC）开放。";'),
    ('return "The swap window has closed.";', 'return "兑换窗口已关闭。";'),
    ('fail("connectErr", `KasWare is on ${net}. Switch it to ${C.wallet === "kaspa_mainnet" ? "Mainnet" : "Testnet 10"} in KasWare\'s settings, then connect again.`);',
     'fail("connectErr", `KasWare 当前在 ${net} 网络。请在 KasWare 设置中切换到 ${C.wallet === "kaspa_mainnet" ? "主网（Mainnet）" : "测试网 10"}，然后重新连接。`);'),
    ('fail("connectErr", `Could not connect: ${e && (e.message || e)}`);', 'fail("connectErr", `无法连接：${e && (e.message || e)}`);'),
    (': "your whole balance");', ': "你的全部余额");'),
    (': "the same amount of");', ': "等量的");'),
    ('fail("walletErr", `Swap history could not be read right now (${e.message}). Your balances above are current.`);',
     'fail("walletErr", `暂时无法读取兑换记录（${e.message}）。上方显示的余额是最新的。`);'),
    ('fail("walletErr", `Could not read your balances: ${e.message}`);', 'fail("walletErr", `无法读取你的余额：${e.message}`);'),
    ('<span class="pill p-wait">Checking</span>', '<span class="pill p-wait">核实中</span>'),
    ('<span class="pill p-wait">Waiting for 0.7 KAS deposit</span>', '<span class="pill p-wait">等待 0.7 KAS 押金</span>'),
    ('<span class="pill p-ok">Burn and deposit received · paid within minutes</span>', '<span class="pill p-ok">已收到销毁和押金 · 几分钟内发放</span>'),
    ('<span class="pill p-wait">Not accepted by Kasplex</span>', '<span class="pill p-wait">未被 Kasplex 接受</span>'),
    ('<tr><td colspan="3" class="note">No swaps from this wallet yet.</td></tr>', '<tr><td colspan="3" class="note">此钱包暂无兑换记录。</td></tr>'),
    ('$("swapNote").textContent = `Your burn of ${fmt(waiting.amount)} ${C.tick} is waiting for its 0.7 KAS deposit.`;',
     '$("swapNote").textContent = `你销毁的 ${fmt(waiting.amount)} ${C.tick} 正在等待 0.7 KAS 押金。`;'),
    ('why = `This wallet has no KRC-20 ${C.tick} to swap.`;', 'why = `此钱包没有可兑换的 KRC-20 ${C.tick}。`;'),
    ('why = `You need at least ${fmt(MIN_KAS)} KAS in this wallet: 0.7 KAS for the deposit plus network fees.`;',
     'why = `此钱包至少需要 ${fmt(MIN_KAS)} KAS：0.7 KAS 用于押金，另需支付网络手续费。`;'),
    ('throw new Error(`No KRC-20 ${C.tick} left to swap.`);', 'throw new Error(`没有剩余可兑换的 KRC-20 ${C.tick}。`);'),
    ('$("swapNote").textContent = "Approve the burn in KasWare…";', '$("swapNote").textContent = "请在 KasWare 中确认销毁…";'),
    ('$("swapNote").textContent = `Burn sent (${burnId.slice(0, 10)}…). Now approve the 0.7 KAS deposit in KasWare…`;',
     '$("swapNote").textContent = `销毁已发送（${burnId.slice(0, 10)}…）。现在请在 KasWare 中确认 0.7 KAS 押金…`;'),
    ('fail("swapErr", `Swap stopped: ${e && (e.message || e)}. Nothing is lost: if your burn went through, this page shows it with a button to send the deposit.`);',
     'fail("swapErr", `兑换已中止：${e && (e.message || e)}。不会有任何损失：如果你的销毁已完成，本页面会显示它，并提供发送押金的按钮。`);'),
    ('$("swapNote").textContent = "Approve the 0.7 KAS deposit in KasWare…";', '$("swapNote").textContent = "请在 KasWare 中确认 0.7 KAS 押金…";'),
    ('$("swapNote").textContent = "Done on your side. The bridge waits about two minutes for both to settle, then pays your KCC-20 DOGK. This page updates by itself.";',
     '$("swapNote").textContent = "你这边已完成。跨链桥会等待约两分钟让两笔交易确认，然后发放你的 KCC-20 DOGK。本页面会自动更新。";'),
    ('fail("swapErr", `Deposit not sent: ${e && (e.message || e)}. Your burn is safe; send the deposit whenever you are ready.`);',
     'fail("swapErr", `押金未发送：${e && (e.message || e)}。你的销毁是安全的，随时准备好后再发送押金即可。`);'),
]

en = EN.read_text()
zh = en
for a, b in R:
    zh = sub(zh, a, b)
zh = add_switch(zh, True)
zh = zh.replace('font:16px/1.5 Inter, system-ui, sans-serif', 'font:16px/1.5 Inter, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif')
ZH.parent.mkdir(parents=True, exist_ok=True)
ZH.write_text(zh)
EN.write_text(add_switch(en, False))
print("ok", len(zh))
