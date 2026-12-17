"""Build site/zh/meme/index.html (Simplified Chinese) from site/meme/index.html,
and add the 中文 language switch + hreflang to the English meme page.
Every replacement must match, or the script stops."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zh_common import COMMON  # header + footer pairs shared with the swap page

ROOT = Path(__file__).resolve().parent.parent
EN = ROOT / "site/meme/index.html"
ZH = ROOT / "site/zh/meme/index.html"

SW_CSS = ("  .lang-sw{display:inline-flex;align-items:center;gap:7px;padding:7px 12px;border:1px solid rgba(73,234,203,.35);"
          "border-radius:12px;font-weight:700;font-size:14px;text-decoration:none;color:#eafffa;white-space:nowrap}"
          ".lang-sw:hover{border-color:#49EACB;background:rgba(73,234,203,.08)}"
          "@media (max-width:860px){.lang-sw{margin-left:auto;padding:6px 10px}.lang-sw + .btn{display:none}}\n")
HREFLANG = ('<link rel="alternate" hreflang="en" href="https://dagknightdog.com/meme/">\n'
            '<link rel="alternate" hreflang="zh-CN" href="https://dagknightdog.com/zh/meme/">\n'
            '<link rel="alternate" hreflang="x-default" href="https://dagknightdog.com/meme/">\n')
BUY = '    <a class="btn btn-pri" href="https://kaspa.com/tokens/marketplace/token/DOGK"'
CJK = '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC"'


def sub(s, a, b):
    if a not in s:
        raise SystemExit(f"not found: {a[:90]!r}")
    return s.replace(a, b)


def add_switch(s, zh):
    if 'class="lang-sw"' in s:
        return s
    s = sub(s, "</head>", HREFLANG + "</head>")
    s = sub(s, "  .hidden {", SW_CSS + "  .hidden {")
    link = ('    <a class="lang-sw" href="/meme/" hreflang="en" lang="en">English</a>\n' if zh
            else '    <a class="lang-sw" href="/zh/meme/" hreflang="zh-CN" lang="zh-CN">中文</a>\n')
    return sub(s, BUY, link + BUY)


R = [
    ('<html lang="en">', '<html lang="zh-CN" translate="no">'),
    ('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="google" content="notranslate">'),
    ("<title>DOGK Meme Maker | Make your own DagKnight Dog meme</title>", "<title>DOGK 表情包生成器 | 制作你自己的 DagKnight Dog 表情包</title>"),
    ('content="Make your own DagKnight Dog meme. Pick a scene, add stickers and captions, download it and share it with $DOGK."',
     'content="制作你自己的 DagKnight Dog 表情包。选择场景，添加贴纸和文字，下载后带上 $DOGK 分享。"'),
    ('<meta property="og:title" content="DOGK Meme Maker">', '<meta property="og:title" content="DOGK 表情包生成器">'),
    ('content="Make your own DagKnight Dog meme and share it with $DOGK."', 'content="制作你自己的 DagKnight Dog 表情包，带上 $DOGK 分享。"'),
    ("font:16px/1.5 Inter, system-ui, sans-serif;", f"font:16px/1.5 Inter, {CJK}, system-ui, sans-serif;"),
    # page
    ('<div class="eyebrow">DOGK Meme Maker</div>', '<div class="eyebrow">DOGK 表情包生成器</div>'),
    ("<h1>Make your own DagKnight meme</h1>", "<h1>制作你自己的 DagKnight 表情包</h1>"),
    ('<p>Pick a scene, drop in stickers, add your caption. Download it and post it with <b style="color:var(--gold)">$DOGK</b>.</p>',
     '<p>选择场景，放入贴纸，写上文字。下载后带上 <b style="color:var(--gold)">$DOGK</b> 发布吧。</p>'),
    ('aria-label="Your meme"', 'aria-label="你的表情包"'),
    ('<p class="hint">Drag stickers and the knight to move them. Tap one to resize or rotate it.</p>',
     '<p class="hint">拖动贴纸和骑士即可移动。点击贴纸可以调整大小或旋转。</p>'),
    ('<button class="ghost" id="randomBtn">🎲 Surprise me</button>', '<button class="ghost" id="randomBtn">🎲 随机生成</button>'),
    ('<button class="btn" id="downloadBtn">Download</button>', '<button class="btn" id="downloadBtn">下载</button>'),
    ('<button class="btn" id="shareBtn">Share on X</button>', '<button class="btn" id="shareBtn">分享到 X</button>'),
    ('<h2><span class="n">1</span> Pick a scene</h2>', '<h2><span class="n">1</span> 选择场景</h2>'),
    ('<button class="on" data-tab="scenes">Scenes</button><button data-tab="backdrops">Build your own</button>',
     '<button class="on" data-tab="scenes">场景</button><button data-tab="backdrops">自己搭配</button>'),
    ('<h2><span class="n">2</span> Add stickers</h2>', '<h2><span class="n">2</span> 添加贴纸</h2>'),
    ('<span id="selName">Sticker</span><button id="delBtn">Remove</button>', '<span id="selName">贴纸</span><button id="delBtn">删除</button>'),
    ("<label>Size</label>", "<label>大小</label>"),
    ("<label>Rotate</label>", "<label>旋转</label>"),
    ("<label>Flip</label>", "<label>翻转</label>"),
    ('font-size:13px">Mirror</button>', 'font-size:13px">镜像</button>'),
    ('<h2><span class="n">3</span> Write your caption</h2>', '<h2><span class="n">3</span> 写上文字</h2>'),
    ('<label class="f" for="topTxt">Top text</label>', '<label class="f" for="topTxt">顶部文字</label>'),
    ('value="WHY ISN\'T HE">', 'value="为什么它不是">'),
    ('<label class="f" for="botTxt">Bottom text</label>', '<label class="f" for="botTxt">底部文字</label>'),
    ('value="KASPA\'S MASCOT?">', 'value="KASPA 的吉祥物？">'),
    ('<label class="f" for="txtSize">Text size</label>', '<label class="f" for="txtSize">文字大小</label>'),
    # script: scene / backdrop / sticker names
    ('"Bear fight"]', '"大战空头"]'), ('"Pump"]', '"拉盘"]'), ('"Kaspa orb"]', '"Kaspa 能量球"]'),
    ('"Moon walk"]', '"登月漫步"]'), ('"First dog"]', '"第一只狗"]'), ('"Forbes"]', '"福布斯"]'),
    ('"Rich"]', '"暴富"]'), ('"Dreaming"]', '"做梦"]'), ('"Buff"]', '"肌肉狗"]'), ('"Flying"]', '"起飞"]'),
    ('"Making it rain"]', '"撒钱"]'), ('"Big boss"]', '"大老板"]'), ('"Chill"]', '"躺平"]'),
    ('"Battle"]', '"战斗"]'), ('"City"]', '"城市"]'), ('"Spooky"]', '"惊悚"]'),
    ('name: "Kaspa glow"', 'name: "Kaspa 光芒"'), ('name: "Green candles"', 'name: "绿色K线"'),
    ('name: "Moon night"', 'name: "月夜"'), ('name: "Space"', 'name: "太空"'), ('name: "Red alert"', 'name: "红色警报"'),
    ('name: "Gold"', 'name: "黄金"'), ('name: "Red candles"', 'name: "红色K线"'), ('name: "Plain teal"', 'name: "纯青色"'),
    ('name: "Knight"', 'name: "骑士"'), ('name: "Glowing blade"', 'name: "发光之刃"'), ('name: "Sword up"', 'name: "举剑"'),
    ('name: "Big head"', 'name: "大头"'), ('name: "DOGK coin"', 'name: "DOGK 币"'), ('name: "Spinning coin"', 'name: "旋转硬币"'),
    ('name: "Power aura"', 'name: "能量光环"'), ('name: "Laser eyes"', 'name: "激光眼"'), ('name: "#1 badge"', 'name: "#1 徽章"'),
    ('name: "$DOGK tag"', 'name: "$DOGK 标签"'), ('name: "Rocket"', 'name: "火箭"'), ('name: "Fire"', 'name: "火焰"'),
    ('name: "Crown"', 'name: "皇冠"'), ('name: "Diamond"', 'name: "钻石"'), ('name: "Shades"', 'name: "墨镜"'),
    ('name: "Moon"', 'name: "月亮"'),
    # caption presets
    ('["WHY ISN\'T HE", "KASPA\'S MASCOT?"],', '["为什么它不是", "KASPA 的吉祥物？"],'),
    ('["FIRST DOG", "ON KASPA"],', '["KASPA 链上", "第一只狗"],'),
    ('["BEARS?", "NEVER HEARD OF THEM"],', '["空头？", "没听说过"],'),
    ('["STILL HOLDING", "$DOGK"],', '["依然持有", "$DOGK"],'),
    ('["WEN MOON?", "SOON"],', '["什么时候上月球？", "快了"],'),
    ('["ONE DOES NOT SIMPLY", "SELL $DOGK"],', '["钻石狗爪", "绝不卖出 $DOGK"],'),
    ('["77% BURNED", "100% COMMUNITY"],', '["77% 已销毁", "100% 社区"],'),
    ('["KRC-20 → KCC-20", "ONE FOR ONE"],', '["KRC-20 → KCC-20", "一比一兑换"],'),
    ('["NOT A DOG", "A KNIGHT"],', '["我不是狗", "我是骑士"],'),
    ('["", "GM KASPA"],', '["", "KASPA 早安"],'),
    # drawn #1 badge
    ('c.fillText("FIRST DOG", 0, w * .14); c.fillText("ON KASPA", 0, w * .25);',
     'c.font = `800 ${w * .11}px Inter, ' + CJK.replace('"', "'") + ', sans-serif`; c.fillText("KASPA", 0, w * .14); c.fillText("第一只狗", 0, w * .26);'),
    # caption font: Anton has no Chinese, so fall back to a heavy Chinese face
    ('ctx.font = `${size}px Anton, Impact, "Arial Black", sans-serif`;\n',
     'ctx.font = `900 ${size}px Anton, Impact, "Arial Black", ' + CJK + ', sans-serif`;\n'),
    ('size -= 4; ctx.font = `${size}px Anton, Impact, "Arial Black", sans-serif`;',
     'size -= 4; ctx.font = `900 ${size}px Anton, Impact, "Arial Black", ' + CJK + ', sans-serif`;'),
    # toasts and share text
    ('toast("Saved! Post it with $DOGK 🐶");', 'toast("已保存！带上 $DOGK 发布吧 🐶");'),
    ('"Made my own DagKnight Dog meme 🐶⚔️ $DOGK #Kaspa\\ndagknightdog.com/meme/"', '"我做了一张 DagKnight Dog 表情包 🐶⚔️ $DOGK #Kaspa\\ndagknightdog.com/zh/meme/"'),
    ('toast("Image saved. Attach it to your post on X 📎");', 'toast("图片已保存。发 X 时把它附上 📎");'),
] + COMMON

en = EN.read_text()
zh = en
for a, b in R:
    zh = sub(zh, a, b)
zh = zh.replace('href="/meme/">表情包', 'href="/zh/meme/">表情包')
zh = zh.replace('href="/swap/"', 'href="/zh/swap/"')
zh = add_switch(zh, True)
ZH.parent.mkdir(parents=True, exist_ok=True)
ZH.write_text(zh)
EN.write_text(add_switch(en, False))
print("ok", len(zh))
