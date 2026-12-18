import sys
CSS = """  .mig { margin-top: 0; }
  .mig .top { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
  .mig .pct { font: 800 44px/1 "Bricolage Grotesque", sans-serif; color: var(--accent); font-variant-numeric: tabular-nums; }
  .mig .sub { color: var(--muted); font-size: 14px; margin-top: 6px; }
  .mig .bar { position: relative; height: 22px; margin-top: 18px; border-radius: 999px; background: rgba(234,255,250,.06); border: 1px solid var(--line); overflow: hidden; }
  .mig .fill { position: absolute; inset: 0 auto 0 0; width: 0; min-width: 22px; border-radius: 999px; background: linear-gradient(90deg, #2bbfa3, #49eacb 70%, #b8fff0); box-shadow: 0 0 18px rgba(73,234,203,.55); transition: width 1.6s cubic-bezier(.2,.8,.2,1); overflow: hidden; }
  .mig .fill::after { content: ""; position: absolute; inset: 0; background: repeating-linear-gradient(115deg, rgba(255,255,255,.22) 0 10px, transparent 10px 22px); animation: migrun 1.2s linear infinite; }
  @keyframes migrun { to { background-position: 44px 0; } }
  .mig .ticks { display: flex; justify-content: space-between; color: var(--muted); font-size: 12px; margin-top: 6px; }
  .mig .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 18px; }
  .mig .stats div { background: var(--bg2); border: 1px solid var(--line); border-radius: 14px; padding: 12px 14px; }
  .mig .stats b { display: block; font: 800 22px "Bricolage Grotesque", sans-serif; font-variant-numeric: tabular-nums; }
  .mig .stats small { color: var(--muted); font-size: 12.5px; }
  @media (max-width: 600px) { .mig .pct { font-size: 34px; } .mig .stats b { font-size: 18px; } }
"""
T = {
 "en": dict(h="Migration progress", sub="of all DOGK has moved to KCC-20", of="of 2.27B DOGK migrated", dogk="DOGK migrated", swaps="swaps", wallets="wallets", live="Live from the Kaspa chain · updates every minute", load="Loading…"),
 "zh": dict(h="迁移进度", sub="的 DOGK 已迁移到 KCC-20", of="/ 2.27B DOGK 已迁移", dogk="已迁移 DOGK", swaps="次兑换", wallets="个钱包", live="实时链上数据 · 每分钟更新", load="加载中…"),
}
def html(t): return f"""    <!-- Migration progress -->
    <section class="panel mig" id="migPanel">
      <h2>{t['h']}</h2>
      <div class="top"><div><div class="pct" id="migPct">…</div><div class="sub">{t['sub']}</div></div><div class="sub" id="migOf">{t['load']}</div></div>
      <div class="bar" role="progressbar" aria-label="{t['h']}" aria-valuemin="0" aria-valuemax="100" id="migBar"><div class="fill" id="migFill"></div></div>
      <div class="ticks"><span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span></div>
      <div class="stats"><div><b id="migAmt">…</b><small>{t['dogk']}</small></div><div><b id="migSwaps">…</b><small>{t['swaps']}</small></div><div><b id="migWallets">…</b><small>{t['wallets']}</small></div></div>
      <div class="sub" style="margin-top:12px">{t['live']}</div>
    </section>

"""
JS = """
  // ----------------------------------------------------------------------- migration progress
  const SUPPLY = 227000000000000000n; // 2.27B DOGK, 8 decimals
  const short = v => { const n = Number(v) / 1e8; return n >= 1e9 ? (n / 1e9).toFixed(2) + "B" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : n.toFixed(0); };
  async function loadProgress() {
    try {
      let total = 0n, swaps = 0, next = "";
      const wallets = new Set();
      for (let page = 0; page < 40; page++) {
        const d = await getJSON(`${C.kasplex}/v1/krc20/oplist?tick=${C.tick}&address=${C.burn}${next ? `&next=${next}` : ""}`);
        for (const op of d.result || []) {
          if (String(op.op).toLowerCase() === "transfer" && op.to === C.burn && op.opAccept === "1" && !op.opError && Number(op.mtsAdd) >= C.opens * 1000) {
            total += BigInt(op.amt); swaps++; wallets.add(op.from);
          }
        }
        next = d.next;
        if (!next || !(d.result || []).length) break;
      }
      const pct = Number(total * 1000000n / SUPPLY) / 10000;
      $("migPct").textContent = (pct < 10 ? pct.toFixed(2) : pct.toFixed(1)) + "%";
      $("migOf").textContent = `${short(total)} MIGOF`;
      $("migFill").style.width = Math.min(100, pct) + "%";
      $("migBar").setAttribute("aria-valuenow", pct.toFixed(2));
      $("migAmt").textContent = fmt(total).split(".")[0];
      $("migSwaps").textContent = swaps.toLocaleString();
      $("migWallets").textContent = wallets.size.toLocaleString();
    } catch (e) { /* keep the last numbers; try again next minute */ }
  }
  loadProgress(); setInterval(loadProgress, 60000);
"""
for f, lang in (("site/swap/index.html", "en"), ("site/zh/swap/index.html", "zh")):
    h = open(f).read(); t = T[lang]
    assert "migPanel" not in h
    a = "  .status.open {"; assert h.count(a) == 1; h = h.replace(a, CSS + a)
    a = "    <!-- Connect -->\n"; assert h.count(a) == 1; h = h.replace(a, html(t) + a)
    a = "tickStatus(); setInterval(tickStatus, 1000);\n"; assert h.count(a) == 1
    h = h.replace(a, a + JS.replace("MIGOF", t["of"]))
    open(f, "w").write(h); print("ok", f)
