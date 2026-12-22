/* DagKnight Dog Chess - rules engine (no dependencies).
   Squares: 0 = a8 ... 63 = h1. Pieces: 'wP','wN','wB','wR','wQ','wK' / 'b..'. */
(function (root) {
  'use strict';
  var FILES = 'abcdefgh';
  var START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  var KN = [[-2,-1],[-2,1],[-1,-2],[-1,2],[1,-2],[1,2],[2,-1],[2,1]];
  var KG = [[-1,-1],[-1,0],[-1,1],[0,-1],[0,1],[1,-1],[1,0],[1,1]];
  var DIAG = [[-1,-1],[-1,1],[1,-1],[1,1]];
  var ORTH = [[-1,0],[1,0],[0,-1],[0,1]];

  function sqName(s) { return FILES[s & 7] + (8 - (s >> 3)); }
  function sqIndex(n) { return (8 - parseInt(n[1], 10)) * 8 + FILES.indexOf(n[0]); }
  function other(c) { return c === 'w' ? 'b' : 'w'; }

  function Chess(fen) {
    this.load(fen || START);
  }

  Chess.prototype.load = function (fen) {
    var p = fen.trim().split(/\s+/);
    if (p.length < 4) return false;
    var b = new Array(64).fill(null), rows = p[0].split('/');
    if (rows.length !== 8) return false;
    for (var r = 0; r < 8; r++) {
      var f = 0;
      for (var i = 0; i < rows[r].length; i++) {
        var ch = rows[r][i];
        if (/\d/.test(ch)) { f += +ch; continue; }
        var col = ch === ch.toUpperCase() ? 'w' : 'b';
        if (f > 7 || 'pnbrqk'.indexOf(ch.toLowerCase()) < 0) return false;
        b[r * 8 + f] = col + ch.toUpperCase();
        f++;
      }
      if (f !== 8) return false;
    }
    this.board = b;
    this.turn = p[1] === 'b' ? 'b' : 'w';
    this.castling = { wK: p[2].indexOf('K') >= 0, wQ: p[2].indexOf('Q') >= 0, bK: p[2].indexOf('k') >= 0, bQ: p[2].indexOf('q') >= 0 };
    this.ep = p[3] && p[3] !== '-' ? sqIndex(p[3]) : -1;
    this.half = p[4] ? +p[4] : 0;
    this.full = p[5] ? +p[5] : 1;
    this.stack = [];
    this.hist = [];
    this.reps = {};
    this.reps[this.key()] = 1;
    return true;
  };

  Chess.prototype.key = function () {
    var c = this.castling, cs = (c.wK ? 'K' : '') + (c.wQ ? 'Q' : '') + (c.bK ? 'k' : '') + (c.bQ ? 'q' : '');
    return this.placement() + ' ' + this.turn + ' ' + (cs || '-') + ' ' + (this.ep >= 0 && this.epCapturable() ? sqName(this.ep) : '-');
  };

  Chess.prototype.epCapturable = function () {
    // en passant only matters for repetition if a pawn can actually take it
    var s = this.ep, pc = this.turn + 'P', dr = this.turn === 'w' ? 1 : -1, r = (s >> 3) + dr, f = s & 7;
    if (r < 0 || r > 7) return false;
    return (f > 0 && this.board[r * 8 + f - 1] === pc) || (f < 7 && this.board[r * 8 + f + 1] === pc);
  };

  Chess.prototype.placement = function () {
    var out = '';
    for (var r = 0; r < 8; r++) {
      var e = 0;
      for (var f = 0; f < 8; f++) {
        var pc = this.board[r * 8 + f];
        if (!pc) { e++; continue; }
        if (e) { out += e; e = 0; }
        out += pc[0] === 'w' ? pc[1] : pc[1].toLowerCase();
      }
      if (e) out += e;
      if (r < 7) out += '/';
    }
    return out;
  };

  Chess.prototype.fen = function () {
    var c = this.castling, cs = (c.wK ? 'K' : '') + (c.wQ ? 'Q' : '') + (c.bK ? 'k' : '') + (c.bQ ? 'q' : '');
    return this.placement() + ' ' + this.turn + ' ' + (cs || '-') + ' ' + (this.ep >= 0 ? sqName(this.ep) : '-') + ' ' + this.half + ' ' + this.full;
  };

  Chess.prototype.attacked = function (s, by) {
    var b = this.board, r = s >> 3, f = s & 7, i, d, rr, ff, pc;
    // pawns
    var pr = by === 'w' ? r + 1 : r - 1;
    if (pr >= 0 && pr < 8) {
      if (f > 0 && b[pr * 8 + f - 1] === by + 'P') return true;
      if (f < 7 && b[pr * 8 + f + 1] === by + 'P') return true;
    }
    for (i = 0; i < 8; i++) {
      rr = r + KN[i][0]; ff = f + KN[i][1];
      if (rr >= 0 && rr < 8 && ff >= 0 && ff < 8 && b[rr * 8 + ff] === by + 'N') return true;
      rr = r + KG[i][0]; ff = f + KG[i][1];
      if (rr >= 0 && rr < 8 && ff >= 0 && ff < 8 && b[rr * 8 + ff] === by + 'K') return true;
    }
    for (i = 0; i < 4; i++) {
      d = DIAG[i]; rr = r + d[0]; ff = f + d[1];
      while (rr >= 0 && rr < 8 && ff >= 0 && ff < 8) {
        pc = b[rr * 8 + ff];
        if (pc) { if (pc === by + 'B' || pc === by + 'Q') return true; break; }
        rr += d[0]; ff += d[1];
      }
      d = ORTH[i]; rr = r + d[0]; ff = f + d[1];
      while (rr >= 0 && rr < 8 && ff >= 0 && ff < 8) {
        pc = b[rr * 8 + ff];
        if (pc) { if (pc === by + 'R' || pc === by + 'Q') return true; break; }
        rr += d[0]; ff += d[1];
      }
    }
    return false;
  };

  Chess.prototype.kingSq = function (c) {
    var k = c + 'K';
    for (var i = 0; i < 64; i++) if (this.board[i] === k) return i;
    return -1;
  };

  Chess.prototype.inCheck = function (c) {
    c = c || this.turn;
    var k = this.kingSq(c);
    return k >= 0 && this.attacked(k, other(c));
  };

  Chess.prototype.pseudo = function () {
    var b = this.board, us = this.turn, them = other(us), out = [], s, pc, r, f, i, d, rr, ff, t;
    function add(from, to, extra) {
      var m = { from: from, to: to, piece: b[from][1], color: us, captured: b[to] ? b[to][1] : null };
      if (extra) for (var k in extra) m[k] = extra[k];
      out.push(m);
    }
    for (s = 0; s < 64; s++) {
      pc = b[s];
      if (!pc || pc[0] !== us) continue;
      r = s >> 3; f = s & 7;
      var type = pc[1];
      if (type === 'P') {
        var dir = us === 'w' ? -1 : 1, start = us === 'w' ? 6 : 1, last = us === 'w' ? 0 : 7;
        rr = r + dir;
        if (rr >= 0 && rr < 8) {
          t = rr * 8 + f;
          if (!b[t]) {
            if (rr === last) ['Q', 'R', 'B', 'N'].forEach(function (p) { add(s, t, { promotion: p }); });
            else {
              add(s, t);
              if (r === start && !b[(r + 2 * dir) * 8 + f]) add(s, (r + 2 * dir) * 8 + f, { double: true });
            }
          }
          for (i = -1; i <= 1; i += 2) {
            ff = f + i;
            if (ff < 0 || ff > 7) continue;
            t = rr * 8 + ff;
            if (b[t] && b[t][0] === them) {
              if (rr === last) ['Q', 'R', 'B', 'N'].forEach(function (p) { add(s, t, { promotion: p }); });
              else add(s, t);
            } else if (t === this.ep) {
              add(s, t, { enpassant: true, captured: 'P' });
            }
          }
        }
      } else if (type === 'N' || type === 'K') {
        var J = type === 'N' ? KN : KG;
        for (i = 0; i < 8; i++) {
          rr = r + J[i][0]; ff = f + J[i][1];
          if (rr < 0 || rr > 7 || ff < 0 || ff > 7) continue;
          t = rr * 8 + ff;
          if (!b[t] || b[t][0] === them) add(s, t);
        }
        if (type === 'K') {
          var home = us === 'w' ? 60 : 4, cr = this.castling;
          if (s === home && !this.attacked(home, them)) {
            if (cr[us + 'K'] && !b[home + 1] && !b[home + 2] && b[home + 3] === us + 'R' &&
                !this.attacked(home + 1, them) && !this.attacked(home + 2, them)) add(s, home + 2, { castle: 'K' });
            if (cr[us + 'Q'] && !b[home - 1] && !b[home - 2] && !b[home - 3] && b[home - 4] === us + 'R' &&
                !this.attacked(home - 1, them) && !this.attacked(home - 2, them)) add(s, home - 2, { castle: 'Q' });
          }
        }
      } else {
        var dirs = type === 'B' ? DIAG : type === 'R' ? ORTH : DIAG.concat(ORTH);
        for (i = 0; i < dirs.length; i++) {
          d = dirs[i]; rr = r + d[0]; ff = f + d[1];
          while (rr >= 0 && rr < 8 && ff >= 0 && ff < 8) {
            t = rr * 8 + ff;
            if (b[t]) { if (b[t][0] === them) add(s, t); break; }
            add(s, t);
            rr += d[0]; ff += d[1];
          }
        }
      }
    }
    return out;
  };

  Chess.prototype._make = function (m) {
    var b = this.board, us = this.turn;
    this.stack.push({ m: m, castling: { wK: this.castling.wK, wQ: this.castling.wQ, bK: this.castling.bK, bQ: this.castling.bQ }, ep: this.ep, half: this.half, full: this.full, cap: b[m.to] });
    var pc = b[m.from];
    b[m.to] = m.promotion ? us + m.promotion : pc;
    b[m.from] = null;
    if (m.enpassant) b[m.to + (us === 'w' ? 8 : -8)] = null;
    if (m.castle === 'K') { b[m.to - 1] = b[m.to + 1]; b[m.to + 1] = null; }
    if (m.castle === 'Q') { b[m.to + 1] = b[m.to - 2]; b[m.to - 2] = null; }
    var c = this.castling;
    if (pc[1] === 'K') { c[us + 'K'] = false; c[us + 'Q'] = false; }
    [[63, 'wK'], [56, 'wQ'], [7, 'bK'], [0, 'bQ']].forEach(function (x) { if (m.from === x[0] || m.to === x[0]) c[x[1]] = false; });
    this.ep = m.double ? (m.from + m.to) / 2 : -1;
    this.half = (pc[1] === 'P' || m.captured) ? 0 : this.half + 1;
    if (us === 'b') this.full++;
    this.turn = other(us);
  };

  Chess.prototype._unmake = function () {
    var u = this.stack.pop(); if (!u) return null;
    var m = u.m, b = this.board;
    this.turn = other(this.turn);
    var us = this.turn;
    b[m.from] = m.promotion ? us + 'P' : b[m.to];
    b[m.to] = u.cap;
    if (m.enpassant) b[m.to + (us === 'w' ? 8 : -8)] = other(us) + 'P';
    if (m.castle === 'K') { b[m.to + 1] = b[m.to - 1]; b[m.to - 1] = null; }
    if (m.castle === 'Q') { b[m.to - 2] = b[m.to + 1]; b[m.to + 1] = null; }
    this.castling = u.castling; this.ep = u.ep; this.half = u.half; this.full = u.full;
    return m;
  };

  Chess.prototype.legal = function () {
    var us = this.turn, res = [], ps = this.pseudo();
    for (var i = 0; i < ps.length; i++) {
      this._make(ps[i]);
      if (!this.inCheck(us)) res.push(ps[i]);
      this._unmake();
    }
    return res;
  };

  Chess.prototype.san = function (m, legalList) {
    var s;
    if (m.castle) s = m.castle === 'K' ? 'O-O' : 'O-O-O';
    else {
      var p = m.piece;
      s = '';
      if (p === 'P') {
        if (m.captured) s = FILES[m.from & 7] + 'x';
        s += sqName(m.to);
        if (m.promotion) s += '=' + m.promotion;
      } else {
        s = p;
        var amb = (legalList || this.legal()).filter(function (o) { return o.piece === p && o.to === m.to && o.from !== m.from; });
        if (amb.length) {
          var sameFile = amb.some(function (o) { return (o.from & 7) === (m.from & 7); });
          var sameRank = amb.some(function (o) { return (o.from >> 3) === (m.from >> 3); });
          if (!sameFile) s += FILES[m.from & 7];
          else if (!sameRank) s += (8 - (m.from >> 3));
          else s += sqName(m.from);
        }
        if (m.captured) s += 'x';
        s += sqName(m.to);
      }
    }
    this._make(m);
    if (this.inCheck()) s += this.legal().length ? '+' : '#';
    this._unmake();
    return s;
  };

  // Public: list of legal moves with names, optionally from one square
  Chess.prototype.moves = function (fromName) {
    var list = this.legal(), self = this;
    return list.filter(function (m) { return !fromName || sqName(m.from) === fromName; }).map(function (m) {
      return { from: sqName(m.from), to: sqName(m.to), piece: m.piece, color: m.color, captured: m.captured || null,
        promotion: m.promotion || null, castle: m.castle || null, enpassant: !!m.enpassant, san: self.san(m, list) };
    });
  };

  // Public: play a move {from:'e2', to:'e4', promotion:'Q'} or SAN string
  Chess.prototype.move = function (mv) {
    var list = this.legal(), found = null, i;
    if (typeof mv === 'string') {
      var clean = mv.replace(/[+#!?]/g, '');
      for (i = 0; i < list.length; i++) if (this.san(list[i], list).replace(/[+#]/g, '') === clean) { found = list[i]; break; }
    } else {
      var f = sqIndex(mv.from), t = sqIndex(mv.to), promo = (mv.promotion || 'Q').toUpperCase();
      for (i = 0; i < list.length; i++) {
        var m = list[i];
        if (m.from === f && m.to === t && (!m.promotion || m.promotion === promo)) { found = m; break; }
      }
    }
    if (!found) return null;
    var san = this.san(found, list);
    var rec = { from: sqName(found.from), to: sqName(found.to), piece: found.piece, color: found.color, captured: found.captured || null,
      promotion: found.promotion || null, castle: found.castle || null, enpassant: !!found.enpassant, san: san };
    this._make(found);
    this.hist.push(rec);
    var k = this.key();
    this.reps[k] = (this.reps[k] || 0) + 1;
    return rec;
  };

  Chess.prototype.undo = function () {
    if (!this.stack.length) return null;
    var k = this.key();
    if (this.reps[k]) this.reps[k]--;
    this._unmake();
    return this.hist.pop() || null;
  };

  Chess.prototype.insufficient = function () {
    var minors = { w: [], b: [] }, others = 0;
    for (var s = 0; s < 64; s++) {
      var pc = this.board[s]; if (!pc || pc[1] === 'K') continue;
      if (pc[1] === 'B' || pc[1] === 'N') minors[pc[0]].push({ t: pc[1], c: ((s >> 3) + (s & 7)) % 2 });
      else others++;
    }
    if (others) return false;
    var all = minors.w.concat(minors.b);
    if (all.length <= 1) return true;
    // only bishops all on the same colour squares
    return all.every(function (x) { return x.t === 'B' && x.c === all[0].c; });
  };

  Chess.prototype.status = function () {
    var n = this.legal().length, chk = this.inCheck();
    if (!n) return chk ? { over: true, result: 'checkmate', winner: other(this.turn) } : { over: true, result: 'stalemate', winner: null };
    if (this.insufficient()) return { over: true, result: 'insufficient', winner: null };
    if (this.half >= 100) return { over: true, result: 'fifty', winner: null };
    if ((this.reps[this.key()] || 0) >= 3) return { over: true, result: 'repetition', winner: null };
    return { over: false, check: chk };
  };

  Chess.prototype.get = function (name) { return this.board[sqIndex(name)]; };
  Chess.prototype.history = function () { return this.hist.slice(); };

  Chess.START = START;
  Chess.sqName = sqName;
  Chess.sqIndex = sqIndex;
  root.DogChess = Chess;
  if (typeof module !== 'undefined') module.exports = Chess;
})(typeof self !== 'undefined' ? self : this);
