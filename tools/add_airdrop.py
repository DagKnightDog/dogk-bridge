import json
PETER="kaspa:qryltc45cpydk8ugtk8g3p3ngzgpgg4f3k9m8zh0qyf5mg5u2tfjy5u3r3gw4"
CSS_A="  .mig .stats small { color: var(--muted); font-size: 12.5px; }\n"
CSS=CSS_A+"""  .drop { margin-top: 18px; padding: 14px 16px; border-radius: 16px; background: linear-gradient(90deg, rgba(246,196,83,.14), rgba(246,196,83,.04)); border: 1px solid rgba(246,196,83,.4); }
  .drop .dt { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; font-weight: 700; color: #f8dc9a; }
  .drop .dt b { font: 800 20px "Bricolage Grotesque", sans-serif; color: var(--text); font-variant-numeric: tabular-nums; }
  .drop .db { height: 10px; margin-top: 10px; border-radius: 999px; background: rgba(234,255,250,.07); overflow: hidden; }
  .drop .db i { display: block; height: 100%; width: 0; min-width: 10px; border-radius: 999px; background: linear-gradient(90deg, #f6c453, #ffe3a1); transition: width 1.6s cubic-bezier(.2,.8,.2,1); }
  .drop .you { margin-top: 10px; font-weight: 700; color: var(--accent); }
  .drop small { display: block; margin-top: 8px; color: var(--muted); font-size: 12.5px; }
"""
T={"en":dict(t="🎁 The first 200 wallets to fully migrate get a free DOGK NFT",spots="spots taken",terms="One DOGK NFT per wallet, sent from the project wallet after the swap closes on 17 March 2027. The wallet must have held KRC-20 DOGK before 9:30 am AEDT, 19 Dec 2026, and swap its full balance. Wallets created after that time don't qualify.",you="🎉 This wallet is #{n} of 200: a DOGK NFT is reserved for you.",late="All 200 NFT spots are taken, but the 1:1 swap is still open."),
   "zh":dict(t="🎁 前 200 个完成全部迁移的钱包可免费获得一枚 DOGK NFT",spots="名额已领",terms="每个钱包一枚 DOGK NFT，将在 2027 年 3 月 17 日兑换结束后由项目钱包发放。钱包须在 2026 年 12 月 19 日上午 9:30（澳东时间）之前持有 KRC-20 DOGK，并兑换全部余额。之后新建的钱包不符合条件。",you="🎉 此钱包排名第 {n} / 200：已为你预留一枚 DOGK NFT。",late="200 个 NFT 名额已满，但 1:1 兑换仍然开放。")}
def html(t): return f"""      <div class="drop" id="dropBox"><div class="dt"><span>{t['t']}</span><span><b id="dropN">…</b> / 200 {t['spots']}</span></div><div class="db"><i id="dropFill"></i></div><div class="you hidden" id="dropYou"></div><small>{t['terms']}</small></div>
"""
H_A='      <div class="sub" style="margin-top:12px">'
J1_A="      const wallets = new Set();\n"
J1=J1_A+"      const first = new Map();\n"
J2_A="total += BigInt(op.amt); swaps++; wallets.add(op.from);"
J2=J2_A+" const ts = Number(op.mtsAdd); if (!first.has(op.from) || first.get(op.from) > ts) first.set(op.from, ts);"
J3_A='      $("migWallets").textContent = wallets.size.toLocaleString();\n'
def j3(t): return J3_A+f"""      const order = [...first.entries()].filter(([a]) => a !== "{PETER}").sort((a, b) => a[1] - b[1]).map(([a]) => a);
      const taken = Math.min(200, order.length);
      $("dropN").textContent = taken; $("dropFill").style.width = (taken / 2) + "%";
      const pos = account ? order.indexOf(account) + 1 : 0;
      if (pos > 0 && pos <= 200) {{ $("dropYou").textContent = {json.dumps(t['you'],ensure_ascii=False)}.replace("{{n}}", pos); show("dropYou"); }}
      else if (taken >= 200) {{ $("dropYou").textContent = {json.dumps(t['late'],ensure_ascii=False)}; show("dropYou"); }}
"""
R_A="      account = accts[0];\n"
R=R_A+"      loadProgress();\n"
out={}
for f,lang,d in (("site/swap/index.html","en","swap"),("site/zh/swap/index.html","zh","zh/swap")):
    t=T[lang]; pairs=[(CSS_A,CSS),(H_A,html(t)+H_A),(J1_A,J1),(J2_A,J2),(J3_A,j3(t)),(R_A,R)]
    h=open(f).read()
    for a,b in pairs:
        assert h.count(a)==1,(f,a[:40],h.count(a)); h=h.replace(a,b)
    open(f,"w").write(h); out[d]=pairs
open("/home/claude/drop.json","w").write(json.dumps(out,ensure_ascii=False)); print("ok")
