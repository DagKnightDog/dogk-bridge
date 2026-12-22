/* DagKnight Dog Chess - page logic */
(function () {
  'use strict';
  var V = (document.currentScript && (document.currentScript.src.split('v=')[1] || '')) || '1';
  var NAME = { w: 'Teal', b: 'Shadow' };
  var LEVEL = { easy: 'Pup', medium: 'Knight', hard: 'Guardian' };
  var REASON = { checkmate: 'by checkmate', resign: 'by resignation', stalemate: 'Stalemate', insufficient: 'Not enough pieces left to checkmate', fifty: '50 moves without a capture or pawn move', repetition: 'Same position three times' };
  var $ = function (id) { return document.getElementById(id); };
  var boardEl = $('board'), wrapEl = $('boardwrap');

  var S = {
    mode: 'ai', human: 'w', level: 'medium', orient: 'w', game: new DogChess(), sel: null, targets: [],
    botBusy: false, botReq: 0, over: null, online: null, overlayShown: false
  };

  // ---------- helpers ----------
  function store(k, v) { try { if (v === undefined) return JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify(v)); } catch (e) { return null; } }
  function api(body, get) {
    var opt = get ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    var url = 'api.php' + (get ? '?' + new URLSearchParams(body).toString() : '');
    return fetch(url, opt).then(function (r) { return r.json().then(function (j) { j._status = r.status; return j; }); });
  }
  function sqEl(name) { return boardEl.querySelector('[data-sq="' + name + '"]'); }
  function img(code, cls) { var i = document.createElement('img'); i.src = DogPieces.url(code); i.alt = NAME[code[0]] + ' ' + DogPieces.NAMES[code[1]]; i.draggable = false; if (cls) i.className = cls; return i; }

  // ---------- sound ----------
  var actx = null;
  function beep(kind) {
    if (!$('soundOn').checked) return;
    try {
      actx = actx || new (window.AudioContext || window.webkitAudioContext)();
      var notes = kind === 'capture' ? [[330, 0], [220, .06]] : kind === 'check' ? [[660, 0], [880, .08]] : kind === 'end' ? [[523, 0], [659, .12], [784, .24]] : [[520, 0]];
      notes.forEach(function (n) {
        var o = actx.createOscillator(), g = actx.createGain(), t = actx.currentTime + n[1];
        o.type = 'triangle'; o.frequency.value = n[0];
        g.gain.setValueAtTime(.0001, t); g.gain.exponentialRampToValueAtTime(.18, t + .01); g.gain.exponentialRampToValueAtTime(.0001, t + .14);
        o.connect(g); g.connect(actx.destination); o.start(t); o.stop(t + .16);
      });
    } catch (e) {}
  }

  // ---------- who can move ----------
  function myTurn() {
    var g = S.game;
    if (S.over) return false;
    if (S.mode === 'local') return true;
    if (S.mode === 'ai') return !S.botBusy && g.turn === S.human;
    var o = S.online;
    return !!(o && o.color && o.state && o.state.joined.w && o.state.joined.b && !o.sending && g.turn === o.color);
  }

  // ---------- rendering ----------
  function render() {
    var g = S.game, hist = g.history(), last = hist[hist.length - 1], html = [];
    var checkSq = null;
    if (g.inCheck()) checkSq = DogChess.sqName(g.kingSq(g.turn));
    boardEl.innerHTML = '';
    if (typeof hideTip === 'function') hideTip();
    for (var i = 0; i < 64; i++) {
      var s = S.orient === 'w' ? i : 63 - i, name = DogChess.sqName(s), row = i >> 3, col = i & 7;
      var d = document.createElement('div');
      d.className = 'sq ' + (((s >> 3) + (s & 7)) % 2 ? 'd' : 'l');
      d.dataset.sq = name;
      if (last && (last.from === name || last.to === name)) d.classList.add('last');
      if (name === checkSq) d.classList.add('check');
      if (name === S.sel) d.classList.add('sel');
      var pc = g.board[s];
      if (S.targets.indexOf(name) >= 0) d.classList.add(pc ? 'ring' : 'dot');
      if (col === 0) { var r = document.createElement('span'); r.className = 'co r'; r.textContent = name[1]; d.appendChild(r); }
      if (row === 7) { var f = document.createElement('span'); f.className = 'co f'; f.textContent = name[0]; d.appendChild(f); }
      if (pc) {
        d.appendChild(img(pc, 'pc'));
        d.dataset.name = NAME[pc[0]] + ' ' + DogPieces.NAMES[pc[1]];
        if (pc[1] !== 'P' && $('lettersOn').checked) { var bd = document.createElement('span'); bd.className = 'badge ' + pc[0]; bd.textContent = pc[1] === 'N' ? 'Kn' : pc[1]; d.appendChild(bd); }
        if (pc[0] === g.turn && myTurn()) d.classList.add('mine');
      }
      boardEl.appendChild(d);
    }
    renderBars(); renderMoves(); renderStatus(); renderButtons();
  }

  function material() {
    var startN = { P: 8, N: 2, B: 2, R: 2, Q: 1 }, cnt = { w: {}, b: {} }, val = { P: 1, N: 3, B: 3, R: 5, Q: 9 }, score = { w: 0, b: 0 };
    S.game.board.forEach(function (pc) { if (pc && pc[1] !== 'K') { cnt[pc[0]][pc[1]] = (cnt[pc[0]][pc[1]] || 0) + 1; score[pc[0]] += val[pc[1]]; } });
    var taken = { w: [], b: [] }; // pieces captured BY colour
    ['w', 'b'].forEach(function (c) {
      var opp = c === 'w' ? 'b' : 'w';
      'QRBNP'.split('').forEach(function (t) { var miss = Math.max(0, startN[t] - (cnt[opp][t] || 0)); for (var k = 0; k < miss; k++) taken[c].push(opp + t); });
    });
    return { taken: taken, diff: score.w - score.b };
  }

  function label(c) {
    if (S.mode === 'local') return { n: NAME[c], s: c === 'w' ? 'moves first' : '' };
    if (S.mode === 'ai') return c === S.human ? { n: 'You', s: NAME[c] } : { n: 'DagKnight Bot', s: NAME[c] + ' · ' + LEVEL[S.level] };
    var o = S.online, st = o && o.state;
    if (!o || !o.color) return { n: NAME[c], s: st ? (st.online[c] ? 'online' : 'away') : '' };
    if (c === o.color) return { n: 'You', s: NAME[c] };
    var s = !st || !st.joined[c] ? 'waiting to join' : st.online[c] ? 'online' : 'away';
    return { n: 'Opponent', s: NAME[c] + ' · ' + s };
  }

  function renderBars() {
    var m = material();
    [['topBar', S.orient === 'w' ? 'b' : 'w'], ['botBar', S.orient]].forEach(function (x) {
      var el = $(x[0]), c = x[1], l = label(c), adv = c === 'w' ? m.diff : -m.diff;
      el.className = 'player' + (S.game.turn === c && !S.over ? ' turn' : '');
      el.innerHTML = '';
      var who = document.createElement('div'); who.className = 'who';
      who.appendChild(img(c + 'N'));
      var t = document.createElement('div'); t.textContent = l.n;
      var sm = document.createElement('small'); sm.textContent = l.s; t.appendChild(sm); who.appendChild(t);
      var caps = document.createElement('div'); caps.className = 'caps';
      m.taken[c].forEach(function (code) { caps.appendChild(img(code)); });
      if (adv > 0) { var b = document.createElement('b'); b.textContent = '+' + adv; caps.appendChild(b); }
      el.appendChild(who); el.appendChild(caps);
    });
  }

  function renderMoves() {
    var h = S.game.history(), el = $('moves');
    if (!h.length) { el.innerHTML = '<div class="empty">No moves yet. Teal moves first.</div>'; return; }
    var out = '';
    for (var i = 0; i < h.length; i += 2) {
      out += '<div class="row"><span class="n">' + (i / 2 + 1) + '.</span><span' + (i === h.length - 1 ? ' class="cur"' : '') + '>' + h[i].san + '</span><span' + (i + 1 === h.length - 1 ? ' class="cur"' : '') + '>' + (h[i + 1] ? h[i + 1].san : '') + '</span></div>';
    }
    el.innerHTML = out;
    el.scrollTop = el.scrollHeight;
  }

  function setStatus(text, kind) { var el = $('status'); el.className = 'status ' + (kind || ''); el.lastElementChild.textContent = text; }

  function renderStatus() {
    var g = S.game, chk = g.inCheck() ? ' Check!' : '';
    if (S.over) { setStatus(resultText(S.over).title + ' ' + resultText(S.over).sub, 'end'); return; }
    if (S.mode === 'local') return setStatus(NAME[g.turn] + ' to move.' + chk, 'go');
    if (S.mode === 'ai') return S.botBusy ? setStatus('DagKnight Bot is thinking…', 'think') : setStatus('Your move.' + chk, 'go');
    var o = S.online;
    if (!o) return setStatus('Create a game to get an invite link.', '');
    if (o.error) return setStatus(o.error, 'end');
    if (!o.state) return setStatus('Connecting…', 'think');
    if (!o.color) return setStatus('Watching this game. ' + NAME[g.turn] + ' to move.', '');
    var oppC = o.color === 'w' ? 'b' : 'w';
    if (!o.state.joined[oppC]) return setStatus('Waiting for your friend to open the link…', 'think');
    if (g.turn === o.color) return setStatus('Your move.' + chk, 'go');
    setStatus("Opponent's move…" + chk, 'think');
  }

  function renderButtons() {
    var h = S.game.history().length;
    $('undoBtn').disabled = S.mode === 'online' || !h || (S.mode === 'ai' && h < 1);
    $('resignBtn').disabled = !!S.over || !h || (S.mode === 'online' && !(S.online && S.online.color));
    $('undoBtn').classList.toggle('hidden', S.mode === 'online');
  }

  function resultText(o) {
    if (o.winner) {
      var who = NAME[o.winner] + ' wins';
      if (S.mode === 'ai') who = o.winner === S.human ? 'You win' : 'DagKnight Bot wins';
      if (S.mode === 'online' && S.online && S.online.color) who = o.winner === S.online.color ? 'You win' : 'Your opponent wins';
      return { title: o.result === 'checkmate' ? 'Checkmate!' : 'Game over', sub: who + ' ' + (REASON[o.result] || '') + '.' };
    }
    return { title: 'Draw', sub: (REASON[o.result] || 'Draw') + '.' };
  }

  // ---------- overlays ----------
  function overlay(inner) {
    closeOverlay();
    var ov = document.createElement('div'); ov.className = 'overlay'; ov.id = 'overlay';
    var m = document.createElement('div'); m.className = 'modal'; m.appendChild(inner);
    ov.appendChild(m); wrapEl.appendChild(ov);
    return ov;
  }
  function closeOverlay() { var o = $('overlay'); if (o) o.remove(); }

  function showResult() {
    var t = resultText(S.over), f = document.createDocumentFragment();
    var winnerCode = S.over.winner ? S.over.winner + 'K' : 'wN';
    var mi = img(winnerCode, 'mascot'); f.appendChild(mi);
    var h = document.createElement('h2'); h.textContent = t.title; f.appendChild(h);
    var p = document.createElement('p'); p.textContent = t.sub; f.appendChild(p);
    var row = document.createElement('div'); row.style.cssText = 'display:flex;gap:8px;justify-content:center;flex-wrap:wrap';
    var again = document.createElement('button'); again.className = 'btn';
    if (S.mode === 'online') {
      var o = S.online;
      if (o && o.color) {
        var asked = o.state && o.state.rematch && o.state.rematch[o.color];
        again.textContent = asked ? 'Waiting for opponent…' : 'Rematch';
        again.disabled = !!asked;
        again.onclick = function () { again.disabled = true; again.textContent = 'Waiting for opponent…'; api({ action: 'rematch', id: o.id, token: o.token }).then(onlineState); };
        row.appendChild(again);
      }
    } else {
      again.textContent = 'Play again';
      again.onclick = function () { closeOverlay(); newGame(S.mode); };
      row.appendChild(again);
    }
    var cl = document.createElement('button'); cl.className = 'btn ghostb'; cl.textContent = 'View board'; cl.onclick = closeOverlay;
    row.appendChild(cl); f.appendChild(row);
    overlay(f);
  }

  function askPromotion(color, cb) {
    var f = document.createDocumentFragment();
    var h = document.createElement('h2'); h.textContent = 'Promote your pawn'; f.appendChild(h);
    var p = document.createElement('p'); p.textContent = 'Choose a piece'; f.appendChild(p);
    var row = document.createElement('div'); row.className = 'promo';
    'QRBN'.split('').forEach(function (t) {
      var b = document.createElement('button'); b.title = DogPieces.NAMES[t]; b.appendChild(img(color + t));
      b.onclick = function () { closeOverlay(); cb(t); };
      row.appendChild(b);
    });
    f.appendChild(row);
    var ov = overlay(f);
    ov.addEventListener('click', function (e) { if (e.target === ov) { closeOverlay(); cb(null); } });
  }

  // ---------- moving ----------
  function select(name) {
    S.sel = name;
    S.targets = name ? S.game.moves(name).map(function (m) { return m.to; }) : [];
    render();
  }

  function attempt(from, to) {
    var opts = S.game.moves(from).filter(function (m) { return m.to === to; });
    if (!opts.length) return false;
    if (opts[0].promotion) {
      var color = S.game.turn;
      askPromotion(color, function (t) { if (t) commit({ from: from, to: to, promotion: t }, false); else select(null); });
      return true;
    }
    commit({ from: from, to: to }, false);
    return true;
  }

  function commit(mv, animate, done) {
    var code = S.game.get(mv.from);
    var go = function () {
      var rec = S.game.move(mv);
      if (!rec) { if (done) done(false); return; }
      S.sel = null; S.targets = [];
      var st = S.game.status();
      beep(st.over ? 'end' : st.check ? 'check' : rec.captured ? 'capture' : 'move');
      if (st.over) S.over = st;
      render();
      save();
      if (done) done(true, rec, st);
      afterMove(rec, st, !animate);
    };
    if (animate) slide(mv.from, mv.to, code, go); else go();
  }

  function slide(from, to, code, cb) {
    var a = sqEl(from), b = sqEl(to);
    if (!a || !b || !code) return cb();
    var wr = wrapEl.getBoundingClientRect(), ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
    var p = a.querySelector('.pc'); if (p) p.style.visibility = 'hidden';
    var i = img(code, 'anim');
    i.style.cssText = 'width:' + ra.width + 'px;height:' + ra.height + 'px;left:' + (ra.left - wr.left) + 'px;top:' + (ra.top - wr.top) + 'px';
    wrapEl.appendChild(i);
    requestAnimationFrame(function () { requestAnimationFrame(function () { i.style.left = (rb.left - wr.left) + 'px'; i.style.top = (rb.top - wr.top) + 'px'; }); });
    setTimeout(function () { i.remove(); cb(); }, 200);
  }

  function afterMove(rec, st, byHuman) {
    if (S.mode === 'online' && byHuman) sendOnline(rec, st);
    if (st.over) { setTimeout(showResult, 350); return; }
    if (S.mode === 'ai' && S.game.turn !== S.human) botMove();
  }

  // ---------- bot ----------
  var worker = null;
  function botMove() {
    if (!worker) {
      try { worker = new Worker('ai.js?v=' + V); worker.onmessage = onBot; }
      catch (e) { setStatus('The bot could not start in this browser.', 'end'); return; }
    }
    S.botBusy = true; S.botReq++;
    render();
    worker.postMessage({ id: S.botReq, fen: S.game.fen(), level: S.level });
  }
  function onBot(e) {
    if (e.data.id !== S.botReq || S.mode !== 'ai') return;
    S.botBusy = false;
    if (!e.data.move) { render(); return; }
    commit(e.data.move, true);
  }

  // ---------- pointer input ----------
  var drag = null;
  boardEl.addEventListener('pointerdown', function (e) {
    var sq = e.target.closest('.sq'); if (!sq) return;
    var name = sq.dataset.sq, pc = S.game.get(name);
    if (S.sel && S.targets.indexOf(name) >= 0) { attempt(S.sel, name); return; }
    if (pc && pc[0] === S.game.turn && myTurn()) {
      e.preventDefault();
      if (S.sel !== name) select(name);
      var el = sqEl(name), r = el.getBoundingClientRect();
      drag = { from: name, x: e.clientX, y: e.clientY, moved: false, size: r.width, code: pc, ghost: null, id: e.pointerId };
      return;
    }
    select(null);
  });
  window.addEventListener('pointermove', function (e) {
    if (!drag || e.pointerId !== drag.id) return;
    if (!drag.moved && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;
    if (!drag.moved) {
      drag.moved = true;
      drag.ghost = img(drag.code, 'ghost'); drag.ghost.style.width = drag.ghost.style.height = drag.size + 'px';
      document.body.appendChild(drag.ghost);
      var el = sqEl(drag.from); if (el) el.classList.add('drag');
    }
    drag.ghost.style.left = e.clientX + 'px'; drag.ghost.style.top = e.clientY + 'px';
  });
  window.addEventListener('pointerup', function (e) {
    if (!drag || e.pointerId !== drag.id) return;
    var d = drag; drag = null;
    if (d.ghost) d.ghost.remove();
    var el = sqEl(d.from); if (el) el.classList.remove('drag');
    if (!d.moved) return;
    var under = document.elementFromPoint(e.clientX, e.clientY), sq = under && under.closest && under.closest('.sq');
    if (sq && sq.dataset.sq !== d.from && S.targets.indexOf(sq.dataset.sq) >= 0) attempt(d.from, sq.dataset.sq);
  });
  window.addEventListener('pointercancel', function () { if (drag && drag.ghost) drag.ghost.remove(); drag = null; render(); });

  // ---------- hover labels: name the piece under the mouse ----------
  var tip = document.createElement('div'); tip.className = 'tip hidden'; wrapEl.appendChild(tip);
  var tipSq = null;
  function hideTip() { tip.classList.add('hidden'); tipSq = null; }
  boardEl.addEventListener('pointermove', function (e) {
    if (e.pointerType !== 'mouse' || drag) { hideTip(); return; }
    var sq = e.target.closest('.sq');
    if (!sq || !sq.dataset.name) { hideTip(); return; }
    if (tipSq === sq.dataset.sq && !tip.classList.contains('hidden')) return;
    tipSq = sq.dataset.sq;
    var wr = wrapEl.getBoundingClientRect(), r = sq.getBoundingClientRect();
    tip.textContent = sq.dataset.name;
    tip.style.left = (r.left - wr.left + r.width / 2) + 'px';
    tip.style.top = (r.top - wr.top) + 'px';
    tip.classList.toggle('below', r.top - wr.top < 30);
    if (tip.classList.contains('below')) tip.style.top = (r.bottom - wr.top) + 'px';
    tip.classList.remove('hidden');
  });
  boardEl.addEventListener('pointerleave', hideTip);
  boardEl.addEventListener('pointerdown', hideTip);

  // ---------- games ----------
  function save() {
    if (S.mode === 'online') return;
    store('dogkChess', { mode: S.mode, human: S.human, level: S.level, orient: S.orient, moves: S.game.history().map(function (h) { return { from: h.from, to: h.to, promotion: h.promotion }; }) });
  }

  function stopOnline() {
    if (S.online && S.online.timer) clearTimeout(S.online.timer);
    S.online = null;
    $('inviteBox').classList.add('hidden'); $('onlineSetup').classList.remove('hidden');
    if (location.search.indexOf('game=') >= 0) history.replaceState(null, '', location.pathname);
  }

  function newGame(mode) {
    closeOverlay();
    if (mode !== 'online') stopOnline();
    S.mode = mode; S.game = new DogChess(); S.over = null; S.sel = null; S.targets = []; S.botBusy = false; S.botReq++;
    if (mode === 'ai') {
      var side = segVal('segSideAi');
      S.human = side === 'r' ? (Math.random() < .5 ? 'w' : 'b') : side;
      S.level = segVal('segLevel');
      S.orient = S.human;
    } else if (mode === 'local') S.orient = 'w';
    showTab(mode);
    render(); save();
    if (mode === 'ai' && S.human === 'b') botMove();
  }

  // ---------- online ----------
  function sendOnline(rec, st) {
    var o = S.online; if (!o) return;
    o.sending = true;
    var body = { action: 'move', id: o.id, token: o.token, ver: o.state.ver, move: { from: rec.from, to: rec.to, promotion: rec.promotion } };
    if (st.over) { body.result = st.winner || 'draw'; body.reason = st.result; }
    api(body).then(function (j) {
      o.sending = false;
      if (j.state) onlineState(j);
      else { o.error = j.error || 'Could not send your move.'; render(); }
    }).catch(function () { o.sending = false; o.error = 'Connection lost. Retrying…'; render(); setTimeout(function () { o.error = null; poll(true); }, 2500); });
  }

  function onlineState(j) {
    var o = S.online; if (!o || !j || !j.state) return;
    var st = j.state;
    if (st.id !== o.id) return;
    o.error = null;
    if (st.next && st.next !== o.id) { switchGame(st.next); return; }
    o.state = st;
    var mine = S.game.history(), theirs = st.moves;
    var prefixOk = mine.length <= theirs.length && mine.every(function (h, i) { return h.from === theirs[i].from && h.to === theirs[i].to; });
    if (!prefixOk) {
      // rebuild from scratch
      S.game = new DogChess(st.start);
      for (var i = 0; i < theirs.length; i++) if (!S.game.move(theirs[i])) { o.error = 'This game has an invalid move recorded.'; break; }
      S.over = null; var s = S.game.status(); if (s.over) S.over = s;
    } else if (theirs.length > mine.length) {
      var next = theirs.slice(mine.length);
      if (next.length === 1) { commit(next[0], true, function () { applyServerResult(st); finishSync(); }); return; }
      next.forEach(function (m) { if (!S.game.move(m)) o.error = 'Your opponent sent an invalid move.'; });
      var s2 = S.game.status(); if (s2.over) S.over = s2;
      beep('move');
    }
    applyServerResult(st);
    finishSync();
  }

  function applyServerResult(st) {
    if (st.result && !S.over) {
      S.over = { over: true, result: st.reason || 'resign', winner: st.result === 'draw' ? null : st.result };
      beep('end');
      setTimeout(showResult, 300);
    } else if (S.over && $('overlay') && st.rematch && S.online && S.online.color && st.rematch[S.online.color === 'w' ? 'b' : 'w']) {
      setStatus('Your opponent wants a rematch!', 'go');
    }
    render();
  }

  function finishSync() {
    var o = S.online; if (!o) return;
    var oppC = o.color === 'w' ? 'b' : 'w';
    $('inviteBox').classList.toggle('hidden', !(o.color && o.state && !o.state.joined[oppC]));
    render();
  }

  function poll(now) {
    var o = S.online; if (!o) return;
    clearTimeout(o.timer);
    o.timer = setTimeout(function () {
      if (S.online !== o) return;
      api({ action: 'state', id: o.id, token: o.token || '', since: o.state ? o.state.ver : 0 }, true).then(function (j) {
        if (S.online !== o) return;
        if (j.error) { o.error = j.error; render(); }
        else if (j.same) { if (o.state) { var before = JSON.stringify(o.state.online); o.state.online = j.online; if (before !== JSON.stringify(j.online)) renderBars(); } }
        else if (!o.sending) onlineState(j);
        poll();
      }).catch(function () { poll(); });
    }, now ? 0 : (document.hidden ? 5000 : 1500));
  }

  function startOnline(id, token, color, state) {
    if (S.online && S.online.timer) clearTimeout(S.online.timer);
    S.mode = 'online'; S.game = new DogChess(); S.over = null; S.sel = null; S.targets = []; S.botBusy = false; S.botReq++;
    S.online = { id: id, token: token, color: color, state: null };
    S.orient = color || 'w';
    if (token) store('dogkChessTok_' + id, token);
    history.replaceState(null, '', location.pathname + '?game=' + id);
    $('inviteUrl').value = location.origin + location.pathname + '?game=' + id;
    $('onlineSetup').classList.add('hidden');
    showTab('online');
    closeOverlay();
    if (state) onlineState({ state: state }); else render();
    poll(true);
  }

  function joinGame(id) {
    var token = store('dogkChessTok_' + id) || '';
    S.mode = 'online'; S.online = { id: id, token: token, color: null, state: null };
    showTab('online'); render();
    api({ action: 'join', id: id, token: token }).then(function (j) {
      if (j.error) { S.online.error = j.error; render(); return; }
      startOnline(id, j.token, j.color, j.state);
    }).catch(function () { S.online.error = 'Could not reach the game server.'; render(); });
  }

  function switchGame(nid) {
    var tok = S.online && S.online.token;
    if (tok) store('dogkChessTok_' + nid, tok);
    joinGame(nid);
  }

  $('createOnline').onclick = function () {
    var btn = this; btn.disabled = true; btn.textContent = 'Creating…';
    var side = segVal('segSideOn');
    api({ action: 'create', color: side === 'r' ? '' : side }).then(function (j) {
      btn.disabled = false; btn.textContent = 'Create game & get invite link';
      if (j.error) { setStatus(j.error, 'end'); return; }
      startOnline(j.id, j.token, j.color, j.state);
    }).catch(function () { btn.disabled = false; btn.textContent = 'Create game & get invite link'; setStatus('Could not reach the game server. Try again.', 'end'); });
  };
  $('copyInvite').onclick = function () {
    var inp = $('inviteUrl'), b = this;
    (navigator.clipboard ? navigator.clipboard.writeText(inp.value) : Promise.reject()).catch(function () { inp.select(); document.execCommand('copy'); });
    b.textContent = 'Copied!'; setTimeout(function () { b.textContent = 'Copy'; }, 1600);
  };

  // ---------- controls ----------
  function segVal(id) { var b = document.querySelector('#' + id + ' .on'); return b ? b.dataset.v : null; }
  document.querySelectorAll('.seg').forEach(function (seg) {
    seg.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      seg.querySelectorAll('button').forEach(function (x) { x.classList.toggle('on', x === b); });
      if (seg.id === 'segLevel' && S.mode === 'ai') { S.level = b.dataset.v; save(); render(); }
    });
  });
  function showTab(mode) {
    document.querySelectorAll('.tabs button').forEach(function (b) { b.classList.toggle('on', b.dataset.mode === mode); });
    $('optsAi').classList.toggle('hidden', mode !== 'ai');
    $('optsLocal').classList.toggle('hidden', mode !== 'local');
    $('optsOnline').classList.toggle('hidden', mode !== 'online');
  }
  document.querySelector('.tabs').addEventListener('click', function (e) { var b = e.target.closest('button'); if (b) showTab(b.dataset.mode); });
  $('startAi').onclick = function () { newGame('ai'); };
  $('startLocal').onclick = function () { newGame('local'); };
  $('flipBtn').onclick = function () { S.orient = S.orient === 'w' ? 'b' : 'w'; render(); save(); };
  $('undoBtn').onclick = function () {
    if (S.mode === 'online') return;
    closeOverlay(); S.over = null; S.sel = null; S.targets = [];
    if (S.mode === 'ai') {
      S.botBusy = false; S.botReq++;
      S.game.undo();
      if (S.game.turn !== S.human && S.game.history().length) S.game.undo();
      if (S.game.turn !== S.human) { render(); save(); botMove(); return; }
    } else S.game.undo();
    render(); save();
  };
  var resignArmed = null;
  $('resignBtn').onclick = function () {
    var b = this;
    if (!resignArmed) { b.textContent = 'Sure?'; resignArmed = setTimeout(function () { resignArmed = null; b.textContent = 'Resign'; }, 3000); return; }
    clearTimeout(resignArmed); resignArmed = null; b.textContent = 'Resign';
    if (S.mode === 'online') { var o = S.online; api({ action: 'resign', id: o.id, token: o.token }).then(onlineState); return; }
    var loser = S.mode === 'ai' ? S.human : S.game.turn;
    S.botBusy = false; S.botReq++;
    S.over = { over: true, result: 'resign', winner: loser === 'w' ? 'b' : 'w' };
    beep('end'); render(); showResult();
  };

  // ---------- start ----------
  DogPieces.ready(start);
  function start() {
  $('lettersOn').checked = store('dogkChessLetters') !== false;
  $('lettersOn').onchange = function () { store('dogkChessLetters', this.checked); render(); };
  // meet the pack
  'KQRBNP'.split('').forEach(function (t) { $('cast').appendChild(img('w' + t)); });

  var q = new URLSearchParams(location.search).get('game');
  if (q && /^[a-z0-9]{8}$/.test(q)) { joinGame(q); return; }
  var saved = store('dogkChess');
  if (saved && (saved.mode === 'ai' || saved.mode === 'local') && saved.moves) {
    S.mode = saved.mode; S.human = saved.human || 'w'; S.level = saved.level || 'medium'; S.orient = saved.orient || 'w';
    saved.moves.forEach(function (m) { S.game.move(m); });
    var st = S.game.status(); if (st.over) S.over = st;
    document.querySelectorAll('#segLevel button').forEach(function (b) { b.classList.toggle('on', b.dataset.v === S.level); });
    showTab(S.mode); render();
    if (S.mode === 'ai' && !S.over && S.game.turn !== S.human) botMove();
  } else {
    newGame('ai');
  }
  }
})();
