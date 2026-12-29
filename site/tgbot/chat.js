(function () {
  if (window.__dogkChat) return; window.__dogkChat = 1;
  var ZH = (document.documentElement.lang || '').toLowerCase().indexOf('zh') === 0 || location.pathname.indexOf('/zh/') === 0;
  var T = ZH ? {
    launch: '问问 DOGK', sub: 'AI 小助手', title: 'DOGK 小助手', tagline: 'Kaspa 上的第一只狗',
    hi: '你好！我是 DOGK 小助手 🐾 关于 KCC-20 兑换、官方代币 ID、NFT 空投或 DOGK 的问题都可以问我。',
    ph: '输入你的问题…', send: '发送', foot: 'AI 回答仅供参考，不构成投资建议。管理员绝不会主动私信你，也绝不会索要助记词。',
    starters: ['如何兑换 KCC-20？', '官方代币 ID 是什么？', '兑换什么时候截止？', 'NFT 空投怎么领？'],
    err: '抱歉，暂时无法连接。请到 Telegram 提问：https://t.me/DagKnightDogZH'
  } : {
    launch: 'Ask DOGK', sub: 'AI helper', title: 'DOGK Helper', tagline: 'The first dog on Kaspa',
    hi: "Woof! I'm the DOGK helper 🐾 Ask me about the KCC-20 swap, the official token ID, the DOGK NFT airdrop or anything DOGK.",
    ph: 'Ask a question…', send: 'Send', foot: 'AI answers, not financial advice. Admins never DM first or ask for your seed phrase.',
    starters: ['How do I swap to KCC-20?', "What's the official token ID?", 'When does the swap close?', 'How does the NFT airdrop work?'],
    err: "Sorry, I couldn't connect. Ask in Telegram: https://t.me/dagknightdog"
  };
  var KEY = 'dogk_chat_v1', st;
  try { st = JSON.parse(sessionStorage.getItem(KEY) || 'null'); } catch (e) {}
  st = st || { m: [] };
  function save() { try { sessionStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {} }

  var css = '#dk-launch{position:fixed;right:20px;bottom:20px;z-index:2147483000;display:flex;align-items:center;gap:10px;padding:8px 18px 8px 8px;border:2px solid #49EACB;border-radius:999px;background:linear-gradient(135deg,#0d3b36,#0a2723);color:#fff;font:700 15px/1.15 system-ui,-apple-system,"Segoe UI",sans-serif;cursor:pointer;box-shadow:0 10px 30px rgba(0,0,0,.45),0 0 0 0 rgba(73,234,203,.6);animation:dkp 2.4s ease-out 2s 3;text-align:left}'
   + '#dk-launch img{width:40px;height:40px;border-radius:50%;background:#0d3b36}#dk-launch small{display:block;font-weight:500;font-size:12px;color:#9ff0e2}#dk-launch:hover{transform:translateY(-2px)}#dk-launch.dk-hide{display:none}'
   + '@keyframes dkp{70%{box-shadow:0 10px 30px rgba(0,0,0,.45),0 0 0 16px rgba(73,234,203,0)}100%{box-shadow:0 10px 30px rgba(0,0,0,.45),0 0 0 0 rgba(73,234,203,0)}}'
   + '#dk-box{position:fixed;right:20px;bottom:20px;z-index:2147483001;width:380px;height:min(600px,calc(100vh - 40px));display:none;flex-direction:column;background:#071f1c;color:#e9fffb;border:1px solid #1d5a52;border-radius:18px;overflow:hidden;box-shadow:0 20px 60px rgba(0,0,0,.55);font:15.5px/1.5 system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}'
   + '#dk-box.dk-open{display:flex}#dk-box *{box-sizing:border-box}'
   + '.dk-head{display:flex;align-items:center;gap:10px;padding:12px 14px;background:linear-gradient(90deg,#0d3b36,#145c53);border-bottom:1px solid #1d5a52}.dk-head img{width:38px;height:38px;border-radius:50%}.dk-head div{flex:1;line-height:1.2}.dk-head b{font-size:16.5px}.dk-head span{display:block;font-size:12.5px;color:#9ff0e2}'
   + '.dk-x{background:none;border:0;color:#fff;font-size:26px;cursor:pointer;padding:0 4px;line-height:1}'
   + '.dk-msgs{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:9px}.dk-m{max-width:88%;padding:9px 13px;border-radius:15px;white-space:pre-wrap;word-wrap:break-word}.dk-b{align-self:flex-start;background:#10332e;border-bottom-left-radius:4px}.dk-u{align-self:flex-end;background:#49EACB;color:#062a24;border-bottom-right-radius:4px;font-weight:500}.dk-b a{color:#49EACB;font-weight:600;word-break:break-all}'
   + '.dk-typing{display:flex;gap:5px;padding:13px 15px}.dk-typing i{width:7px;height:7px;border-radius:50%;background:#49EACB;opacity:.4;animation:dkb 1.1s infinite}.dk-typing i:nth-child(2){animation-delay:.15s}.dk-typing i:nth-child(3){animation-delay:.3s}@keyframes dkb{40%{opacity:1;transform:translateY(-3px)}}'
   + '.dk-st{display:flex;flex-wrap:wrap;gap:7px;padding:0 14px 10px}.dk-st:empty{display:none}.dk-st button{border:1px solid #49EACB;background:transparent;color:#bff7ec;border-radius:999px;padding:6px 11px;font:inherit;font-size:13.5px;cursor:pointer}.dk-st button:hover{background:#10332e}'
   + '.dk-form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid #1d5a52;margin:0}.dk-form textarea{flex:1;resize:none;border:1px solid #2a6b62;border-radius:12px;background:#0b2925;color:#fff;padding:10px 12px;font:inherit;min-height:44px;max-height:110px}.dk-form textarea:focus{outline:none;border-color:#49EACB}'
   + '.dk-send{border:0;border-radius:12px;background:#49EACB;color:#062a24;font-weight:800;padding:0 14px;cursor:pointer}.dk-foot{font-size:11.5px;color:#7fb8ae;padding:0 14px 10px;line-height:1.35}.dk-hp{position:absolute;left:-9999px}'
   + '@media(max-width:600px){#dk-box{inset:0;width:auto;height:auto;border-radius:0;right:0;bottom:0}#dk-launch{right:12px;bottom:12px}}';
  var s = document.createElement('style'); s.textContent = css; document.head.appendChild(s);
  var LOGO = '/dogk-logo.jpg';

  var btn = document.createElement('button');
  btn.id = 'dk-launch'; btn.type = 'button'; btn.setAttribute('aria-label', T.launch);
  btn.innerHTML = '<img src="' + LOGO + '" alt=""><span>' + T.launch + '<small>' + T.sub + '</small></span>';
  var box = document.createElement('div');
  box.id = 'dk-box'; box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', T.title);
  box.innerHTML = '<div class="dk-head"><img src="' + LOGO + '" alt=""><div><b>' + T.title + '</b><span>' + T.tagline + '</span></div><button class="dk-x" type="button" aria-label="Close">&times;</button></div>'
    + '<div class="dk-msgs" aria-live="polite"></div><div class="dk-st"></div>'
    + '<form class="dk-form"><textarea rows="1" maxlength="1500" placeholder="' + T.ph + '"></textarea><input class="dk-hp" name="website" tabindex="-1" autocomplete="off"><button class="dk-send" type="submit">' + T.send + '</button></form>'
    + '<div class="dk-foot">' + T.foot + '</div>';
  document.body.appendChild(btn); document.body.appendChild(box);
  var msgs = box.querySelector('.dk-msgs'), sts = box.querySelector('.dk-st'), ta = box.querySelector('textarea'), hp = box.querySelector('.dk-hp'), busy = false;

  function esc(t) { return t.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function link(t) { return esc(t).replace(/(https?:\/\/[^\s<]+[^\s<.,;:!?)）。，])/g, '<a href="$1" target="_blank" rel="noopener">$1</a>'); }
  function add(role, t) { var d = document.createElement('div'); d.className = 'dk-m ' + (role === 'user' ? 'dk-u' : 'dk-b'); d.innerHTML = role === 'user' ? esc(t) : link(t); msgs.appendChild(d); msgs.scrollTop = msgs.scrollHeight; }
  function render() {
    msgs.innerHTML = ''; add('assistant', T.hi); st.m.forEach(function (m) { add(m.role, m.content); });
    sts.innerHTML = ''; if (!st.m.length) T.starters.forEach(function (q) { var b = document.createElement('button'); b.type = 'button'; b.textContent = q; b.onclick = function () { ask(q); }; sts.appendChild(b); });
  }
  function ask(q) {
    q = (q || '').trim(); if (!q || busy) return; busy = true; sts.innerHTML = '';
    st.m.push({ role: 'user', content: q }); save(); add('user', q); ta.value = '';
    var t = document.createElement('div'); t.className = 'dk-m dk-b dk-typing'; t.innerHTML = '<i></i><i></i><i></i>'; msgs.appendChild(t); msgs.scrollTop = msgs.scrollHeight;
    fetch('/tgbot/web.php', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ messages: st.m, zh: ZH, website: hp.value }) })
      .then(function (r) { return r.json(); })
      .then(function (j) { t.remove(); var a = (j && j.reply) || T.err; if (j && j.ok) { st.m.push({ role: 'assistant', content: a }); save(); } add('assistant', a); })
      .catch(function () { t.remove(); add('assistant', T.err); })
      .then(function () { busy = false; ta.focus(); });
  }
  function open() { render(); box.classList.add('dk-open'); btn.classList.add('dk-hide'); ta.focus(); try { sessionStorage.setItem('dogk_chat_open', '1'); } catch (e) {} }
  function close() { box.classList.remove('dk-open'); btn.classList.remove('dk-hide'); try { sessionStorage.removeItem('dogk_chat_open'); } catch (e) {} }
  btn.onclick = open; box.querySelector('.dk-x').onclick = close;
  box.querySelector('form').addEventListener('submit', function (e) { e.preventDefault(); ask(ta.value); });
  ta.addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(ta.value); } });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && box.classList.contains('dk-open')) close(); });
  try { if (sessionStorage.getItem('dogk_chat_open')) open(); } catch (e) {}
})();

/* sitewide: official token ID bar, swap countdown, live migration counter */
(function () { if (window.__dkMig) return; window.__dkMig = 1; var s = document.createElement('script'); s.src = '/tgbot/migration.js?v=1'; s.defer = true; document.head.appendChild(s); })();
