/* DOGK migration bar + live counter (sitewide).
   - Top bar on every page: official KCC-20 token ID (copy + verify), swap countdown, migrate link.
   - Live counter on the home page (/ and /zh/): DOGK migrated, % of supply, wallets, NFT spots.
   Data comes straight from the Kasplex API (burns to the bridge burn address), same as /swap/. */
(function () {
  "use strict";
  var TOKEN = "9ce23bf7b73a24e288e6b61f55a4097f4bb17ab3e0df66d720163ca58df4a045";
  var KRON = "https://kascov.io/#/mainnet/token/" + TOKEN;
  var BURN = "kaspa:qzzylvjcu09vwf5nehpqjg3ze7mlkawvjg605xpfhrzm6xlk3vsxuf7f87j83";
  var API = "https://api.kasplex.org/v1/krc20/oplist?tick=DOGK&address=" + BURN;
  var OPENS = 1797483600, CLOSES = 1805259600; // 17 Dec 2026 / 17 Mar 2027, 4:00 pm AEDT
  var SUPPLY = 2.27e9;
  var zh = (document.documentElement.lang || "").toLowerCase().indexOf("zh") === 0 || location.pathname.indexOf("/zh/") === 0;
  var T = zh ? {
    official: "官方 KCC-20 DOGK", copy: "复制", copied: "已复制", verify: "核验", closes: "兑换截止还剩", closed: "兑换已结束",
    migrate: "立即迁移 →", d: "天", h: "小时", m: "分",
    head: "实时迁移进度", sub: "KRC-20 DOGK 正在 1:1 迁移到 KCC-20。数据直接来自链上。",
    amt: "已迁移 DOGK", pct: "占总供应量", wallets: "已迁移钱包", spots: "NFT 名额已领", of: "/ 200",
    note: "未迁移的 DOGK 将在 2027 年 3 月 17 日兑换结束后销毁（其中一部分留作 NFT 质押奖励）。", cta: "迁移我的 DOGK", swap: "/zh/swap/"
  } : {
    official: "Official KCC-20 DOGK", copy: "Copy", copied: "Copied", verify: "Verify", closes: "Swap closes in", closed: "The swap has closed",
    migrate: "Migrate now →", d: "d", h: "h", m: "m",
    head: "Live migration", sub: "KRC-20 DOGK is moving 1:1 to KCC-20. Numbers come straight from the chain.",
    amt: "DOGK migrated", pct: "of total supply", wallets: "wallets migrated", spots: "NFT spots taken", of: "/ 200",
    note: "DOGK that isn't migrated by 17 March 2027 will be burned, minus a share set aside for NFT staking rewards.", cta: "Migrate my DOGK", swap: "/swap/"
  };

  var css = "" +
    ".dk-bar{position:relative;z-index:60;background:#0b1f1c;border-bottom:1px solid rgba(73,234,203,.25);color:#d8f5ee;font:500 13px/1.3 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}" +
    ".dk-bar .in{max-width:1200px;margin:0 auto;padding:7px 16px;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;justify-content:center}" +
    ".dk-bar code{font:600 12px ui-monospace,SFMono-Regular,Menlo,monospace;color:#49eacb}" +
    ".dk-bar button,.dk-bar a.v{background:none;border:1px solid rgba(73,234,203,.45);color:#49eacb;border-radius:6px;padding:2px 8px;font:600 12px system-ui,sans-serif;cursor:pointer;text-decoration:none}" +
    ".dk-bar button:hover,.dk-bar a.v:hover{background:rgba(73,234,203,.12)}" +
    ".dk-bar .cd b{color:#fff}.dk-bar a.go{color:#0b1f1c;background:#49eacb;border-radius:6px;padding:3px 10px;font-weight:700;text-decoration:none}" +
    ".dk-bar .sep{opacity:.35}@media(max-width:720px){.dk-bar .sep{display:none}.dk-bar code{font-size:11px}}" +
    ".dk-live{max-width:1100px;margin:48px auto;padding:28px 22px;border:1px solid rgba(73,234,203,.3);border-radius:18px;background:linear-gradient(180deg,rgba(73,234,203,.08),rgba(73,234,203,.02));text-align:center;font-family:inherit}" +
    ".dk-live h2{margin:0 0 6px;font-size:clamp(26px,3.4vw,38px)}.dk-live .sub{margin:0 auto 22px;opacity:.8;max-width:640px}" +
    ".dk-live .grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}@media(max-width:760px){.dk-live .grid{grid-template-columns:repeat(2,1fr)}}" +
    ".dk-live .cell{background:rgba(0,0,0,.18);border-radius:14px;padding:16px 10px}.dk-live .cell b{display:block;font-size:clamp(22px,3vw,32px);color:#49eacb}.dk-live .cell small{opacity:.75}" +
    ".dk-live .bar{height:10px;border-radius:6px;background:rgba(255,255,255,.08);margin:22px 0 10px;overflow:hidden}.dk-live .bar i{display:block;height:100%;width:0;background:linear-gradient(90deg,#49eacb,#2bb3ff);transition:width .8s}" +
    ".dk-live .note{font-size:14px;opacity:.8;margin:8px auto 18px;max-width:680px}.dk-live a.cta{display:inline-block;background:#49eacb;color:#0b1f1c;font-weight:800;padding:12px 22px;border-radius:12px;text-decoration:none}" +
    ".dk-live .cd2{margin-top:12px;font-size:14px;opacity:.85}";
  var st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);

  function left() {
    var s = CLOSES - Date.now() / 1000;
    if (s <= 0) return null;
    var d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60);
    return "<b>" + d + T.d + " " + h + T.h + " " + m + T.m + "</b>";
  }

  // ---- top bar
  var bar = document.createElement("div");
  bar.className = "dk-bar"; bar.setAttribute("role", "region"); bar.setAttribute("aria-label", T.official);
  bar.innerHTML = '<div class="in"><span>🔒 ' + T.official + ': <code title="' + TOKEN + '">' + TOKEN.slice(0, 8) + "…" + TOKEN.slice(-6) + "</code></span>" +
    '<button type="button" class="cp">' + T.copy + "</button>" +
    '<a class="v" href="' + KRON + '" target="_blank" rel="noopener">' + T.verify + " ↗</a>" +
    '<span class="sep">|</span><span class="cd"></span>' +
    '<a class="go" href="' + T.swap + '">' + T.migrate + "</a></div>";
  document.body.insertBefore(bar, document.body.firstChild);
  if (/\/swap\//.test(location.pathname)) { var g0 = bar.querySelector(".go"); if (g0) g0.remove(); }
  var cp = bar.querySelector(".cp");
  cp.addEventListener("click", function () {
    (navigator.clipboard ? navigator.clipboard.writeText(TOKEN) : Promise.reject()).then(function () {
      cp.textContent = T.copied; setTimeout(function () { cp.textContent = T.copy; }, 1500);
    }, function () { window.prompt(T.official, TOKEN); });
  });
  function tick() {
    var l = left(), cd = bar.querySelector(".cd");
    cd.innerHTML = l ? T.closes + " " + l : T.closed;
    if (!l) { var g = bar.querySelector(".go"); if (g) g.remove(); }
    var c2 = document.querySelector(".dk-live .cd2"); if (c2) c2.innerHTML = l ? T.closes + " " + l : T.closed;
  }
  tick(); setInterval(tick, 30000);

  // ---- live counter on the home page
  var p = location.pathname.replace(/index\.html$/, "");
  if (p !== "/" && p !== "/zh/") return;
  var sec = document.createElement("section");
  sec.className = "dk-live"; sec.id = "migration-live";
  sec.innerHTML = "<h2>" + T.head + "</h2><p class=\"sub\">" + T.sub + "</p>" +
    '<div class="grid"><div class="cell"><b id="dkAmt">…</b><small>' + T.amt + '</small></div><div class="cell"><b id="dkPct">…</b><small>' + T.pct + "</small></div>" +
    '<div class="cell"><b id="dkWal">…</b><small>' + T.wallets + '</small></div><div class="cell"><b id="dkSpots">…</b><small>' + T.spots + " " + T.of + "</small></div></div>" +
    '<div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-label="' + T.pct + '"><i id="dkFill"></i></div>' +
    '<p class="note">' + T.note + '</p><a class="cta" href="' + T.swap + '">' + T.cta + '</a><div class="cd2"></div>';
  var anchor = document.getElementById("bridge");
  if (anchor && anchor.parentNode) anchor.parentNode.insertBefore(sec, anchor.nextSibling);
  else { var main = document.querySelector("main") || document.body; main.insertBefore(sec, main.firstChild ? main.firstChild.nextSibling : null); }
  tick();

  function fmt(n) { return n >= 1e9 ? (n / 1e9).toFixed(2) + "B" : n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? (n / 1e3).toFixed(1) + "K" : String(Math.round(n)); }
  function load() {
    var total = 0, wallets = {}, n = 0, next = "", pages = 0;
    function page() {
      fetch(API + (next ? "&next=" + next : ""), { headers: { Accept: "application/json" } }).then(function (r) { return r.json(); }).then(function (d) {
        (d.result || []).forEach(function (op) {
          if (String(op.op).toLowerCase() === "transfer" && op.to === BURN && op.opAccept === "1" && !op.opError && Number(op.mtsAdd) >= OPENS * 1000) {
            total += Number(op.amt) / 1e8; if (!wallets[op.from]) { wallets[op.from] = 1; n++; }
          }
        });
        next = d.next; pages++;
        if (next && (d.result || []).length && pages < 40) return page();
        var pct = total / SUPPLY * 100;
        document.getElementById("dkAmt").textContent = fmt(total);
        document.getElementById("dkPct").textContent = (pct < 10 ? pct.toFixed(2) : pct.toFixed(1)) + "%";
        document.getElementById("dkWal").textContent = n.toLocaleString();
        document.getElementById("dkSpots").textContent = Math.min(200, n);
        document.getElementById("dkFill").style.width = Math.min(100, pct) + "%";
      }).catch(function () { /* keep last numbers */ });
    }
    page();
  }
  load(); setInterval(load, 120000);
})();
