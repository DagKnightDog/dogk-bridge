(function () {
  'use strict';
  var SUITS = ['♠', '♥', '♦', '♣'], RED = { '♥': 1, '♦': 1 };
  var RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];
  var LOGO = '/assets/kSJZN1wS3sEUt7eftzx5CRtlI.webp';
  var board = document.getElementById('board');
  var S, undo = [], drawN = 1, timer = null, started = 0, elapsed = 0, won = false, cw = 90, ch = 126, gap = 12;
  var els = {};

  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  drawN = store('dk_sol_draw') === '3' ? 3 : 1;

  function deal() {
    var deck = [], id = 0;
    SUITS.forEach(function (s) { for (var r = 1; r <= 13; r++) deck.push({ id: id++, s: s, r: r, up: false }); });
    for (var i = deck.length - 1; i > 0; i--) { var j = Math.floor(Math.random() * (i + 1)); var t = deck[i]; deck[i] = deck[j]; deck[j] = t; }
    S = { stock: [], waste: [], f: [[], [], [], []], t: [[], [], [], [], [], [], []], moves: 0 };
    for (var c = 0; c < 7; c++) for (var k = 0; k <= c; k++) { var card = deck.pop(); card.up = (k === c); S.t[c].push(card); }
    S.stock = deck;
    undo = []; won = false; elapsed = 0; started = 0; stopTimer(); hideWin();
    build(); layout(); stats();
  }

  // ---------- rendering ----------
  function faceHTML(c) {
    var r = RANKS[c.r - 1], s = c.s, center;
    if (c.r >= 11) center = '<div class="fc"><img src="' + LOGO + '" alt=""><b>' + r + '</b></div>';
    else if (c.r === 1) center = '<div class="ace">' + s + '</div>';
    else center = '<div class="pip">' + s + '</div>';
    return '<div class="cr tl"><b>' + r + '</b><i>' + s + '</i></div>' + center + '<div class="cr br"><b>' + r + '</b><i>' + s + '</i></div>';
  }
  function build() {
    board.querySelectorAll('.card').forEach(function (e) { e.remove(); });
    els = {};
    allCards().forEach(function (c) {
      var e = document.createElement('div');
      e.className = 'card' + (RED[c.s] ? ' red' : '');
      e.dataset.id = c.id;
      e.innerHTML = '<div class="face">' + faceHTML(c) + '</div><div class="back"><img src="' + LOGO + '" alt=""></div>';
      e.setAttribute('aria-label', RANKS[c.r - 1] + ' ' + c.s);
      board.appendChild(e); els[c.id] = e;
    });
  }
  function allCards() { var a = S.stock.concat(S.waste); S.f.forEach(function (p) { a = a.concat(p); }); S.t.forEach(function (p) { a = a.concat(p); }); return a; }
  function size() {
    var w = board.clientWidth; gap = Math.max(6, Math.min(16, w * 0.014));
    cw = Math.min(110, (w - gap * 6) / 7); ch = cw * 1.4;
    board.style.setProperty('--cw', cw + 'px'); board.style.setProperty('--ch', ch + 'px');
  }
  function colX(i) { return i * (cw + gap); }
  function tabY() { return ch + gap * 2; }
  function place(c, x, y, z) { var e = els[c.id]; e.style.transform = 'translate(' + x + 'px,' + y + 'px)'; e.style.zIndex = z; e.classList.toggle('up', !!c.up); }
  function tabOffsets(col) {
    var p = S.t[col], down = ch * 0.11, up = ch * 0.26;
    var avail = Math.max(window.innerHeight * 0.92 - board.getBoundingClientRect().top - tabY() - ch, ch * 2);
    var need = 0; p.forEach(function (c, i) { if (i < p.length - 1) need += c.up ? up : down; });
    var k = need > avail ? avail / need : 1;
    return { down: down * Math.max(k, 0.55), up: up * Math.max(k, 0.45) };
  }
  function layout() {
    size();
    var z = 1, maxY = tabY() + ch;
    S.stock.forEach(function (c, i) { place(c, colX(0), 0, z++); });
    var w = S.waste, show = drawN === 3 ? 3 : 1;
    w.forEach(function (c, i) { var k = Math.max(0, i - (w.length - show)); place(c, colX(1) + (i >= w.length - show ? k * cw * 0.26 : 0), 0, z++); });
    S.f.forEach(function (p, fi) { p.forEach(function (c) { place(c, colX(3 + fi), 0, z++); }); });
    S.t.forEach(function (p, ci) {
      var o = tabOffsets(ci), y = tabY();
      p.forEach(function (c) { place(c, colX(ci), y, z++); y += c.up ? o.up : o.down; });
      if (p.length) maxY = Math.max(maxY, y - (p[p.length - 1].up ? o.up : o.down) + ch);
    });
    board.style.height = (maxY + gap) + 'px';
    slots();
  }
  function slots() {
    board.querySelectorAll('.slot').forEach(function (e) { e.remove(); });
    var mk = function (x, y, cls, html) { var d = document.createElement('div'); d.className = 'slot ' + (cls || ''); d.style.transform = 'translate(' + x + 'px,' + y + 'px)'; d.innerHTML = html || ''; board.insertBefore(d, board.firstChild); return d; };
    var st = mk(colX(0), 0, 'stock-slot', S.stock.length ? '' : '<span>↻</span>'); st.onclick = clickStock;
    for (var i = 0; i < 4; i++) mk(colX(3 + i), 0, 'f-slot', '<span>' + SUITS[i] + '</span>');
    for (var c = 0; c < 7; c++) mk(colX(c), tabY(), 't-slot', '<span>K</span>');
  }
  function stats() {
    document.getElementById('moves').textContent = S.moves;
    document.getElementById('time').textContent = fmt(elapsed);
    document.getElementById('undoBtn').disabled = !undo.length;
    document.getElementById('drawBtn').textContent = drawN === 3 ? 'Draw 3' : 'Draw 1';
    var auto = !S.stock.length && !S.waste.length && S.t.every(function (p) { return p.every(function (c) { return c.up; }); }) && !won;
    document.getElementById('autoBtn').hidden = !auto;
    var best = store('dk_sol_best');
    document.getElementById('best').textContent = best ? best : '–';
  }
  function fmt(s) { return Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2); }
  function startTimer() { if (timer || won) return; started = Date.now() - elapsed * 1000; timer = setInterval(function () { elapsed = Math.floor((Date.now() - started) / 1000); document.getElementById('time').textContent = fmt(elapsed); }, 500); }
  function stopTimer() { clearInterval(timer); timer = null; }

  // ---------- rules ----------
  function snap() { undo.push(JSON.stringify(S)); if (undo.length > 300) undo.shift(); }
  function top(p) { return p[p.length - 1]; }
  function canFound(c, fi) { var p = S.f[fi]; return p.length ? (top(p).s === c.s && top(p).r === c.r - 1) : c.r === 1; }
  function canTab(c, ci) { var p = S.t[ci]; if (!p.length) return c.r === 13; var t = top(p); return t.up && !!RED[t.s] !== !!RED[c.s] && t.r === c.r + 1; }
  function locate(id) {
    var i;
    if ((i = idx(S.waste, id)) >= 0) return { pile: 'w', p: S.waste, i: i };
    for (var f = 0; f < 4; f++) if ((i = idx(S.f[f], id)) >= 0) return { pile: 'f', n: f, p: S.f[f], i: i };
    for (var t = 0; t < 7; t++) if ((i = idx(S.t[t], id)) >= 0) return { pile: 't', n: t, p: S.t[t], i: i };
    if ((i = idx(S.stock, id)) >= 0) return { pile: 's', p: S.stock, i: i };
    return null;
  }
  function idx(p, id) { for (var i = 0; i < p.length; i++) if (p[i].id == id) return i; return -1; }
  function movable(L) {
    if (!L || L.pile === 's') return false;
    if (L.pile === 'w' || L.pile === 'f') return L.i === L.p.length - 1;
    return L.p[L.i].up;
  }
  function doMove(L, dest, dn) {
    snap();
    var cards = L.p.splice(L.i);
    var to = dest === 'f' ? S.f[dn] : S.t[dn];
    Array.prototype.push.apply(to, cards);
    if (L.pile === 't' && L.p.length && !top(L.p).up) top(L.p).up = true;
    S.moves++; startTimer(); after();
  }
  function after() { layout(); stats(); checkWin(); }
  function clickStock() {
    if (won) return;
    if (!S.stock.length && !S.waste.length) return;
    snap();
    if (S.stock.length) { for (var i = 0; i < drawN && S.stock.length; i++) { var c = S.stock.pop(); c.up = true; S.waste.push(c); } }
    else { while (S.waste.length) { var w = S.waste.pop(); w.up = false; S.stock.push(w); } }
    S.moves++; startTimer(); layout(); stats();
  }
  function autoMove(L) {
    var c = L.p[L.i];
    if (L.i === L.p.length - 1 && L.pile !== 'f') for (var f = 0; f < 4; f++) if (canFound(c, f)) return doMove(L, 'f', f), true;
    var order = [0, 1, 2, 3, 4, 5, 6].filter(function (t) { return !(L.pile === 't' && L.n === t); });
    order.sort(function (a, b) { return (S.t[a].length ? 0 : 1) - (S.t[b].length ? 0 : 1); });
    for (var k = 0; k < order.length; k++) { var t = order[k]; if (canTab(c, t)) { if (!S.t[t].length && L.pile === 't' && L.i === 0) continue; return doMove(L, 't', t), true; } }
    return false;
  }
  function checkWin() {
    if (S.f.every(function (p) { return p.length === 13; })) {
      won = true; stopTimer();
      var best = store('dk_sol_best'), mine = S.moves + ' moves · ' + fmt(elapsed);
      if (!best || S.moves < parseInt(best, 10)) store('dk_sol_best', mine);
      stats(); showWin(mine);
    }
  }
  function autoComplete() {
    var step = function () {
      for (var t = 0; t < 7; t++) { var p = S.t[t]; if (!p.length) continue; var c = top(p); for (var f = 0; f < 4; f++) if (canFound(c, f)) { doMove({ pile: 't', n: t, p: p, i: p.length - 1 }, 'f', f); if (!won) setTimeout(step, 90); return; } }
    };
    step();
  }

  // ---------- drag & tap ----------
  var drag = null;
  board.addEventListener('pointerdown', function (e) {
    var el = e.target.closest('.card'); if (!el || won) return;
    var L = locate(el.dataset.id); if (!L) return;
    if (L.pile === 's') { clickStock(); return; }
    if (!movable(L)) return;
    e.preventDefault();
    var group = L.p.slice(L.i).map(function (c) { return els[c.id]; });
    var r = board.getBoundingClientRect();
    drag = { L: L, group: group, x0: e.clientX, y0: e.clientY, moved: false, base: group.map(function (g) { var m = /translate\(([-\d.]+)px,\s*([-\d.]+)px\)/.exec(g.style.transform); return [parseFloat(m[1]), parseFloat(m[2])]; }), r: r };
    el.setPointerCapture(e.pointerId);
  });
  board.addEventListener('pointermove', function (e) {
    if (!drag) return;
    var dx = e.clientX - drag.x0, dy = e.clientY - drag.y0;
    if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 6) return;
    if (!drag.moved) { drag.moved = true; drag.group.forEach(function (g, i) { g.classList.add('drag'); g.style.zIndex = 1000 + i; }); }
    drag.group.forEach(function (g, i) { g.style.transform = 'translate(' + (drag.base[i][0] + dx) + 'px,' + (drag.base[i][1] + dy) + 'px)'; });
  });
  board.addEventListener('pointerup', function (e) {
    if (!drag) return;
    var d = drag; drag = null;
    d.group.forEach(function (g) { g.classList.remove('drag'); });
    if (!d.moved) { if (!autoMove(d.L)) { shake(d.group[0]); layout(); } return; }
    var x = e.clientX - d.r.left, y = e.clientY - d.r.top, c = d.L.p[d.L.i], single = d.L.i === d.L.p.length - 1;
    var cx = (d.base[0][0] + (e.clientX - d.x0)) + cw / 2;
    var col = Math.max(0, Math.min(6, Math.floor((cx + gap / 2) / (cw + gap))));
    if (y < tabY() - gap / 2 && col >= 3 && single && canFound(c, col - 3)) return doMove(d.L, 'f', col - 3);
    if (y >= tabY() - ch * 0.4 && canTab(c, col) && !(d.L.pile === 't' && d.L.n === col)) return doMove(d.L, 't', col);
    layout();
  });
  function shake(el) { el.classList.remove('shake'); void el.offsetWidth; el.classList.add('shake'); }

  // ---------- win ----------
  function showWin(txt) { document.getElementById('winTxt').textContent = txt; document.getElementById('win').hidden = false; confetti(); }
  function hideWin() { document.getElementById('win').hidden = true; }
  function confetti() {
    var wrap = document.getElementById('win');
    for (var i = 0; i < 60; i++) { var p = document.createElement('i'); p.className = 'cf'; p.style.left = Math.random() * 100 + '%'; p.style.animationDelay = Math.random() * 1.2 + 's'; p.style.background = ['#49eacb', '#f6c453', '#ff8a7a', '#eafffa'][i % 4]; wrap.appendChild(p); setTimeout(function (n) { n.remove(); }.bind(null, p), 4000); }
  }

  // ---------- controls ----------
  document.getElementById('newBtn').onclick = function () { if (S.moves && !won && !confirm('Start a new game?')) return; deal(); };
  document.getElementById('again').onclick = deal;
  document.getElementById('undoBtn').onclick = function () { if (!undo.length || won) return; S = JSON.parse(undo.pop()); build(); layout(); stats(); };
  document.getElementById('drawBtn').onclick = function () { drawN = drawN === 1 ? 3 : 1; store('dk_sol_draw', String(drawN)); stats(); layout(); };
  document.getElementById('autoBtn').onclick = autoComplete;
  window.addEventListener('resize', function () { layout(); });
  document.addEventListener('keydown', function (e) { if ((e.ctrlKey || e.metaKey) && e.key === 'z') { e.preventDefault(); document.getElementById('undoBtn').click(); } });
  deal();
})();
