/* DagKnight Dog Chess - computer opponent (runs in a Web Worker). */
importScripts('engine.js?v=202612221813');

var VAL = { P: 100, N: 320, B: 330, R: 500, Q: 900, K: 0 };
// piece-square tables from White's view, index 0 = a8
var PST = {
  P: [0,0,0,0,0,0,0,0, 50,50,50,50,50,50,50,50, 10,10,20,30,30,20,10,10, 5,5,10,25,25,10,5,5, 0,0,0,20,20,0,0,0, 5,-5,-10,0,0,-10,-5,5, 5,10,10,-20,-20,10,10,5, 0,0,0,0,0,0,0,0],
  N: [-50,-40,-30,-30,-30,-30,-40,-50, -40,-20,0,0,0,0,-20,-40, -30,0,10,15,15,10,0,-30, -30,5,15,20,20,15,5,-30, -30,0,15,20,20,15,0,-30, -30,5,10,15,15,10,5,-30, -40,-20,0,5,5,0,-20,-40, -50,-40,-30,-30,-30,-30,-40,-50],
  B: [-20,-10,-10,-10,-10,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,10,10,5,0,-10, -10,5,5,10,10,5,5,-10, -10,0,10,10,10,10,0,-10, -10,10,10,10,10,10,10,-10, -10,5,0,0,0,0,5,-10, -20,-10,-10,-10,-10,-10,-10,-20],
  R: [0,0,0,0,0,0,0,0, 5,10,10,10,10,10,10,5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, 0,0,0,5,5,0,0,0],
  Q: [-20,-10,-10,-5,-5,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,5,5,5,0,-10, -5,0,5,5,5,5,0,-5, 0,0,5,5,5,5,0,-5, -10,5,5,5,5,5,0,-10, -10,0,5,0,0,0,0,-10, -20,-10,-10,-5,-5,-10,-10,-20],
  K: [-30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30, -20,-30,-30,-40,-40,-30,-30,-20, -10,-20,-20,-20,-20,-20,-20,-10, 20,20,0,0,0,0,20,20, 20,30,10,0,0,10,30,20],
  KE: [-50,-40,-30,-20,-20,-30,-40,-50, -30,-20,-10,0,0,-10,-20,-30, -30,-10,20,30,30,20,-10,-30, -30,-10,30,40,40,30,-10,-30, -30,-10,30,40,40,30,-10,-30, -30,-10,20,30,30,20,-10,-30, -30,-30,0,0,0,0,-30,-30, -50,-30,-30,-30,-30,-30,-30,-50]
};

function evaluate(g) {
  var b = g.board, score = 0, mat = 0, s, pc;
  for (s = 0; s < 64; s++) { pc = b[s]; if (pc && pc[1] !== 'K' && pc[1] !== 'P') mat += VAL[pc[1]]; }
  var endgame = mat <= 2600;
  for (s = 0; s < 64; s++) {
    pc = b[s]; if (!pc) continue;
    var t = pc[1], idx = pc[0] === 'w' ? s : (7 - (s >> 3)) * 8 + (s & 7);
    var tab = t === 'K' && endgame ? PST.KE : PST[t];
    var v = VAL[t] + tab[idx];
    score += pc[0] === 'w' ? v : -v;
  }
  return g.turn === 'w' ? score : -score;
}

var nodes, deadline, stopped;
function order(ms) {
  return ms.sort(function (a, b) {
    var sa = (a.captured ? 10 * VAL[a.captured] - VAL[a.piece] : 0) + (a.promotion ? 800 : 0);
    var sb = (b.captured ? 10 * VAL[b.captured] - VAL[b.piece] : 0) + (b.promotion ? 800 : 0);
    return sb - sa;
  });
}

function quiesce(g, alpha, beta, qd) {
  nodes++;
  var stand = evaluate(g);
  if (stand >= beta) return beta;
  if (alpha < stand) alpha = stand;
  if (qd <= 0) return alpha;
  var ms = order(g.legal().filter(function (m) { return m.captured || m.promotion; }));
  for (var i = 0; i < ms.length; i++) {
    g._make(ms[i]);
    var sc = -quiesce(g, -beta, -alpha, qd - 1);
    g._unmake();
    if (sc >= beta) return beta;
    if (sc > alpha) alpha = sc;
  }
  return alpha;
}

function search(g, depth, alpha, beta, ply, useQ) {
  if ((++nodes & 1023) === 0 && Date.now() > deadline) stopped = true;
  if (stopped) return 0;
  var ms = g.legal();
  if (!ms.length) return g.inCheck() ? -100000 + ply : 0;
  if (g.half >= 100) return 0;
  if (depth <= 0) return useQ ? quiesce(g, alpha, beta, 4) : evaluate(g);
  order(ms);
  for (var i = 0; i < ms.length; i++) {
    g._make(ms[i]);
    var sc = -search(g, depth - 1, -beta, -alpha, ply + 1, useQ);
    g._unmake();
    if (stopped) return 0;
    if (sc >= beta) return beta;
    if (sc > alpha) alpha = sc;
  }
  return alpha;
}

function best(fen, level) {
  var g = new DogChess(fen), ms = order(g.legal());
  if (!ms.length) return null;
  var cfg = level === 'easy' ? { depth: 1, q: false, noise: 160, time: 400 }
          : level === 'medium' ? { depth: 2, q: true, noise: 25, time: 1500 }
          : { depth: 5, q: true, noise: 0, time: 2500 };
  nodes = 0; stopped = false; deadline = Date.now() + cfg.time;
  var bestMove = ms[0], scores = [];
  for (var d = 1; d <= cfg.depth; d++) {
    var cur = [], alpha = -1e9, curBest = null;
    for (var i = 0; i < ms.length; i++) {
      g._make(ms[i]);
      var sc = -search(g, d - 1, -1e9, -alpha + cfg.noise + 1, 1, cfg.q);
      g._unmake();
      if (stopped) break;
      sc += cfg.noise ? Math.floor(Math.random() * cfg.noise) : 0;
      cur.push({ m: ms[i], s: sc });
      if (sc > alpha) { alpha = sc; curBest = ms[i]; }
    }
    if (stopped) break;
    if (curBest) bestMove = curBest;
    scores = cur;
    // search the best move first next time
    ms = cur.sort(function (a, b) { return b.s - a.s; }).map(function (x) { return x.m; });
  }
  return { from: DogChess.sqName(bestMove.from), to: DogChess.sqName(bestMove.to), promotion: bestMove.promotion || null };
}

onmessage = function (e) {
  var d = e.data;
  var t0 = Date.now(), mv = best(d.fen, d.level);
  // feel natural: never answer instantly
  var wait = Math.max(0, (d.level === 'easy' ? 450 : 300) - (Date.now() - t0));
  setTimeout(function () { postMessage({ id: d.id, move: mv }); }, wait);
};
