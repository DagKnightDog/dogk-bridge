/* DOGK Poker: free Texas Hold'em vs bots. Play chips only, no real value. */
(function () {
  "use strict";
  const LOGO = "/assets/kSJZN1wS3sEUt7eftzx5CRtlI.webp";
  const SUITS = ["s", "h", "d", "c"], SYM = { s: "♠", h: "♥", d: "♦", c: "♣" };
  const RN = { 11: "J", 12: "Q", 13: "K", 14: "A", 10: "10" };
  const START = 1000, SB = 10, BB = 20;
  const BOTS = [
    { name: "Kaspy", tight: 0.05, aggr: 0.55, bluff: 0.06 },
    { name: "GhostDAG", tight: 0.12, aggr: 0.35, bluff: 0.03 },
    { name: "Block Rex", tight: -0.04, aggr: 0.75, bluff: 0.12 },
    { name: "Hashpup", tight: 0.0, aggr: 0.45, bluff: 0.08 },
    { name: "Sir Knightly", tight: 0.08, aggr: 0.6, bluff: 0.05 },
    { name: "Miner Max", tight: -0.02, aggr: 0.5, bluff: 0.1 },
    { name: "Lady Lumen", tight: 0.1, aggr: 0.4, bluff: 0.04 },
  ];
  const $ = (id) => document.getElementById(id);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} },
  };

  /* ---------- hand evaluation ---------- */
  const HAND_NAMES = ["High card", "Pair", "Two pair", "Three of a kind", "Straight", "Flush", "Full house", "Four of a kind", "Straight flush"];
  function eval5(c) {
    const r = c.map((x) => x.r).sort((a, b) => b - a);
    const flush = c.every((x) => x.s === c[0].s);
    let uniq = [...new Set(r)], straightHi = 0;
    if (uniq.length === 5) {
      if (r[0] - r[4] === 4) straightHi = r[0];
      else if (r[0] === 14 && r[1] === 5) straightHi = 5;
    }
    const cnt = {}; r.forEach((x) => (cnt[x] = (cnt[x] || 0) + 1));
    const groups = Object.keys(cnt).map(Number).sort((a, b) => cnt[b] - cnt[a] || b - a);
    const shape = groups.map((g) => cnt[g]).join("");
    let cat, ks;
    if (straightHi && flush) { cat = 8; ks = [straightHi]; }
    else if (shape === "41") { cat = 7; ks = groups; }
    else if (shape === "32") { cat = 6; ks = groups; }
    else if (flush) { cat = 5; ks = r; }
    else if (straightHi) { cat = 4; ks = [straightHi]; }
    else if (shape === "311") { cat = 3; ks = groups; }
    else if (shape === "221") { cat = 2; ks = groups; }
    else if (shape === "2111") { cat = 1; ks = groups; }
    else { cat = 0; ks = r; }
    let v = cat; for (let i = 0; i < 5; i++) v = v * 15 + (ks[i] || 0);
    return v;
  }
  const COMB7 = []; (function () { for (let a = 0; a < 7; a++) for (let b = a + 1; b < 7; b++) COMB7.push([a, b]); })();
  function best(cards) { // 5-7 cards
    if (cards.length === 5) return eval5(cards);
    let top = -1;
    if (cards.length === 6) { for (let i = 0; i < 6; i++) { const v = eval5(cards.filter((_, j) => j !== i)); if (v > top) top = v; } return top; }
    for (const [a, b] of COMB7) { const v = eval5(cards.filter((_, j) => j !== a && j !== b)); if (v > top) top = v; }
    return top;
  }
  const catOf = (v) => Math.floor(v / 759375); // 15^5

  /* ---------- deck ---------- */
  function deck() { const d = []; for (const s of SUITS) for (let r = 2; r <= 14; r++) d.push({ r, s }); for (let i = d.length - 1; i > 0; i--) { const j = (Math.random() * (i + 1)) | 0; [d[i], d[j]] = [d[j], d[i]]; } return d; }

  function equity(hole, board, opps, sims) {
    const used = new Set([...hole, ...board].map((c) => c.r + c.s));
    const rest = []; for (const s of SUITS) for (let r = 2; r <= 14; r++) if (!used.has(r + s)) rest.push({ r, s });
    let win = 0;
    for (let n = 0; n < sims; n++) {
      const need = 5 - board.length + opps * 2;
      for (let i = 0; i < need; i++) { const j = i + ((Math.random() * (rest.length - i)) | 0); [rest[i], rest[j]] = [rest[j], rest[i]]; }
      const b = board.concat(rest.slice(0, 5 - board.length));
      const mine = best(hole.concat(b));
      let k = 5 - board.length, lost = false, ties = 0;
      for (let o = 0; o < opps; o++) { const v = best([rest[k], rest[k + 1]].concat(b)); k += 2; if (v > mine) { lost = true; break; } if (v === mine) ties++; }
      if (!lost) win += 1 / (ties + 1);
    }
    return win / sims;
  }

  /* ---------- state ---------- */
  let P = [], dealer = -1, board = [], dk = [], street = 0, curBet = 0, minRaise = BB, handNo = 0, busy = false, waiting = null;
  const stats = store.get("dk_pk_stats", { hands: 0, won: 0, biggest: 0 });
  const youSeat = 0;

  function newBot(seat, avoid) {
    const pool = BOTS.filter((b) => !avoid.includes(b.name));
    const b = pool[(Math.random() * pool.length) | 0];
    return { seat, name: b.name, bot: b, chips: START, hand: [], bet: 0, total: 0, folded: false, allin: false, acted: false, out: false, label: "" };
  }
  function init() {
    const chips = store.get("dk_pk_chips", START);
    P = [{ seat: 0, name: "You", bot: null, chips: chips > 0 ? chips : START, hand: [], bet: 0, total: 0, folded: false, allin: false, acted: false, out: false, label: "" }];
    for (let i = 1; i < 6; i++) P.push(newBot(i, P.map((p) => p.name)));
    dealer = (Math.random() * 6) | 0;
    buildSeats(); render(); updateStats();
  }
  const live = () => P.filter((p) => !p.out);
  const inHand = () => P.filter((p) => !p.out && !p.folded);
  const nextIdx = (i, pred) => { for (let k = 1; k <= 6; k++) { const j = (i + k) % 6; if (pred(P[j])) return j; } return -1; };
  const potTotal = () => P.reduce((a, p) => a + p.total, 0);

  /* ---------- rendering ---------- */
  function cardHTML(c, opts) {
    opts = opts || {};
    if (!c || opts.back) return `<div class="pc back"><img src="${LOGO}" alt=""></div>`;
    const red = c.s === "h" || c.s === "d";
    return `<div class="pc${red ? " red" : ""}${opts.win ? " win" : ""}${opts.dim ? " dim" : ""}"><b>${RN[c.r] || c.r}</b><i>${SYM[c.s]}</i><span>${SYM[c.s]}</span></div>`;
  }
  function buildSeats() {
    const t = $("seats"); t.innerHTML = "";
    P.forEach((p, i) => {
      const d = document.createElement("div"); d.className = "seat s" + i; d.id = "seat" + i;
      d.innerHTML = `<div class="hole" id="hole${i}"></div><div class="plate"><img src="${LOGO}" alt=""><div><div class="nm" id="nm${i}"></div><div class="ch" id="ch${i}"></div></div></div><div class="bet" id="bet${i}"></div><div class="lbl" id="lbl${i}"></div><div class="dbtn" id="d${i}">D</div>`;
      t.appendChild(d);
    });
  }
  function render(showdown, winners) {
    winners = winners || [];
    P.forEach((p, i) => {
      $("nm" + i).textContent = p.name;
      $("ch" + i).textContent = p.out ? "Out" : p.chips.toLocaleString();
      const seat = $("seat" + i);
      seat.classList.toggle("folded", p.folded || p.out);
      seat.classList.toggle("turn", waiting === i || seat.dataset.think === "1");
      seat.classList.toggle("winner", winners.includes(i));
      let hole = "";
      if (p.hand.length && !p.out && !(p.folded && i !== youSeat)) {
        const show = i === youSeat || (showdown && !p.folded);
        hole = p.hand.map((c) => cardHTML(c, { back: !show, dim: p.folded && i === youSeat })).join("");
      }
      $("hole" + i).innerHTML = hole;
      $("bet" + i).textContent = p.bet ? p.bet.toLocaleString() : "";
      $("bet" + i).style.visibility = p.bet ? "visible" : "hidden";
      $("lbl" + i).textContent = p.label;
      $("lbl" + i).style.visibility = p.label ? "visible" : "hidden";
      $("d" + i).style.visibility = i === dealer ? "visible" : "hidden";
    });
    let bh = ""; for (let k = 0; k < 5; k++) bh += board[k] ? cardHTML(board[k]) : '<div class="pc slot"></div>';
    $("board").innerHTML = bh;
    $("pot").textContent = potTotal() ? "Pot " + potTotal().toLocaleString() : "";
    $("myChips").textContent = P[0].chips.toLocaleString();
  }
  function updateStats() {
    $("hands").textContent = stats.hands; $("won").textContent = stats.won; $("biggest").textContent = stats.biggest.toLocaleString();
  }
  function msg(t) { $("msg").textContent = t; }

  /* ---------- hand flow ---------- */
  async function startHand() {
    if (busy) return; busy = true;
    $("dealBtn").hidden = true; $("rebuyBtn").hidden = true;
    // replace busted bots
    P.forEach((p, i) => { if (i && p.chips <= 0) { const nb = newBot(i, P.map((q) => q.name)); P[i] = nb; } });
    if (P[0].chips <= 0) { busy = false; msg("You're out of chips. Rebuy to keep playing."); $("rebuyBtn").hidden = false; return; }
    handNo++; board = []; dk = deck(); street = 0;
    P.forEach((p) => { p.hand = []; p.bet = 0; p.total = 0; p.folded = false; p.allin = false; p.acted = false; p.label = ""; p.out = p.chips <= 0; });
    dealer = nextIdx(dealer, (p) => !p.out);
    const n = live().length;
    const sbI = n === 2 ? dealer : nextIdx(dealer, (p) => !p.out);
    const bbI = nextIdx(sbI, (p) => !p.out);
    post(sbI, SB, "SB"); post(bbI, BB, "BB");
    curBet = BB; minRaise = BB;
    for (let r = 0; r < 2; r++) { let i = sbI; do { if (!P[i].out) P[i].hand.push(dk.pop()); i = (i + 1) % 6; } while (i !== sbI); }
    msg(`Hand #${handNo}. Blinds ${SB}/${BB}.`);
    render();
    await betting(nextIdx(bbI, (p) => !p.out));
    busy = false;
  }
  function post(i, amt, lbl) { const p = P[i]; const a = Math.min(amt, p.chips); p.chips -= a; p.bet += a; p.total += a; if (!p.chips) p.allin = true; p.label = lbl; }

  async function betting(first) {
    for (;;) {
      // round loop
      let i = first;
      for (;;) {
        if (inHand().length === 1) return finish();
        const canAct = (p) => !p.out && !p.folded && !p.allin;
        const pending = P.filter((p) => canAct(p) && (!p.acted || p.bet < curBet));
        if (!pending.length) break;
        if (!canAct(P[i]) || (P[i].acted && P[i].bet >= curBet)) { i = (i + 1) % 6; continue; }
        // only one player able to act and already matched -> done
        const actors = P.filter(canAct);
        if (actors.length === 1 && P[i].bet >= curBet && inHand().length > 1) break;
        const act = i === youSeat ? await humanAct() : await botAct(i);
        apply(i, act);
        render();
        i = (i + 1) % 6;
      }
      // end of street
      P.forEach((p) => { p.bet = 0; p.acted = false; if (!p.folded && !p.allin && !p.out) p.label = ""; });
      curBet = 0; minRaise = BB;
      if (street === 3) return finish();
      street++;
      dk.pop();
      if (street === 1) board.push(dk.pop(), dk.pop(), dk.pop()); else board.push(dk.pop());
      render(); await sleep(550);
      const actors = P.filter((p) => !p.out && !p.folded && !p.allin);
      if (actors.length <= 1) { continue; } // run it out
      first = nextIdx(dealer, (p) => !p.out && !p.folded && !p.allin);
    }
  }

  function apply(i, a) {
    const p = P[i]; const toCall = curBet - p.bet;
    if (a.type === "fold") { p.folded = true; p.label = "Fold"; }
    else if (a.type === "check") { p.label = "Check"; }
    else if (a.type === "call") { const amt = Math.min(toCall, p.chips); p.chips -= amt; p.bet += amt; p.total += amt; p.label = p.chips ? "Call" : "All-in"; }
    else if (a.type === "raise") {
      let to = Math.min(a.to, p.bet + p.chips);
      const amt = to - p.bet; p.chips -= amt; p.bet = to; p.total += amt;
      if (to - curBet >= minRaise) { minRaise = to - curBet; P.forEach((q) => { if (q !== p) q.acted = false; }); }
      else if (to > curBet) { P.forEach((q) => { if (q !== p && q.bet < to) q.acted = false; }); }
      p.label = p.chips ? (curBet ? "Raise " : "Bet ") + to.toLocaleString() : "All-in";
      if (to > curBet) curBet = to;
    }
    if (!p.chips && !p.folded) p.allin = true;
    p.acted = true;
  }

  /* ---------- human ---------- */
  function humanAct() {
    return new Promise((resolve) => {
      const p = P[0]; waiting = 0; render();
      const toCall = curBet - p.bet;
      const maxTo = p.bet + p.chips;
      const minTo = Math.min(maxTo, curBet ? curBet + minRaise : BB);
      const box = $("actions"); box.hidden = false;
      $("foldBtn").hidden = toCall === 0;
      $("callBtn").textContent = toCall === 0 ? "Check" : (toCall >= p.chips ? "All-in " + p.chips.toLocaleString() : "Call " + toCall.toLocaleString());
      const canRaise = maxTo > curBet && P.some((q, j) => j && !q.out && !q.folded && !q.allin);
      $("raiseWrap").hidden = !canRaise;
      const sl = $("raiseAmt"); sl.min = minTo; sl.max = maxTo; sl.step = 10; sl.value = minTo;
      const lab = () => { const v = +sl.value; $("raiseBtn").textContent = (v >= maxTo ? "All-in " : (curBet ? "Raise to " : "Bet ")) + v.toLocaleString(); };
      sl.oninput = lab; lab();
      const pot = potTotal();
      document.querySelectorAll("[data-q]").forEach((b) => {
        b.onclick = () => { const q = b.dataset.q; let v = q === "max" ? maxTo : Math.round((curBet + toCall + pot * (+q)) / 10) * 10; sl.value = Math.max(minTo, Math.min(maxTo, v)); lab(); };
      });
      const done = (a) => { box.hidden = true; waiting = null; resolve(a); };
      $("foldBtn").onclick = () => done({ type: "fold" });
      $("callBtn").onclick = () => done(toCall === 0 ? { type: "check" } : { type: "call" });
      $("raiseBtn").onclick = () => done({ type: "raise", to: +sl.value });
    });
  }

  /* ---------- bots ---------- */
  async function botAct(i) {
    const p = P[i], b = p.bot;
    $("seat" + i).dataset.think = "1"; render();
    await sleep(450 + Math.random() * 500);
    $("seat" + i).dataset.think = "";
    const opps = inHand().length - 1;
    const eq = equity(p.hand, board, Math.max(1, opps), board.length ? 260 : 180);
    const toCall = curBet - p.bet;
    const pot = potTotal();
    const odds = toCall / (pot + toCall || 1);
    const maxTo = p.bet + p.chips;
    const minTo = Math.min(maxTo, curBet ? curBet + minRaise : BB);
    const strength = eq - b.tight - (opps > 2 ? 0.02 * (opps - 2) : 0) * 0;
    const fair = 1 / (opps + 1); // equity of a random hand
    const edge = strength - fair;
    const r = Math.random();
    const raiseTo = (frac) => { let t = Math.round((curBet + toCall + pot * frac) / 10) * 10; return Math.max(minTo, Math.min(maxTo, t)); };
    const canRaise = maxTo > curBet && P.some((q, j) => j !== i && !q.out && !q.folded && !q.allin);
    // strong
    if (edge > 0.32 && canRaise && r < 0.5 + b.aggr / 2) return { type: "raise", to: raiseTo(edge > 0.45 && r < 0.25 ? 1.2 : 0.7) };
    if (edge > 0.15 && canRaise && r < b.aggr * 0.6) return { type: "raise", to: raiseTo(0.5) };
    if (toCall === 0) {
      if (canRaise && r < b.bluff * (board.length ? 1.5 : 1)) return { type: "raise", to: raiseTo(0.55) };
      return { type: "check" };
    }
    // facing a bet
    const commitShare = toCall / (p.chips + p.bet || 1);
    let need = odds * (board.length < 5 ? 0.72 : 1) + b.tight * 0.6 + (commitShare > 0.5 ? 0.12 : 0);
    if (strength >= need) return { type: "call" };
    if (r < b.bluff * 0.5 && toCall <= BB * 2) return { type: "call" };
    return { type: "fold" };
  }

  /* ---------- showdown ---------- */
  async function finish() {
    const contenders = inHand();
    const winnersAll = new Set(); let summary = [];
    P.forEach((p) => { p.bet = 0; });
    if (contenders.length === 1) {
      const w = contenders[0], amt = potTotal(); w.chips += amt; winnersAll.add(w.seat);
      summary.push(`${w.name} ${w.seat === 0 ? "win" : "wins"} ${amt.toLocaleString()}`);
      if (w.seat === 0) { stats.won++; stats.biggest = Math.max(stats.biggest, amt); }
      P.forEach((p) => (p.total = 0));
      render(false, [...winnersAll]);
    } else {
      while (board.length < 5) board.push(dk.pop());
      const score = {}; contenders.forEach((p) => (score[p.seat] = best(p.hand.concat(board))));
      // side pots
      let youWon = 0;
      const levels = [...new Set(P.filter((p) => p.total > 0).map((p) => p.total))].sort((a, b) => a - b);
      let prev = 0;
      for (const lv of levels) {
        let pot = 0; P.forEach((p) => { pot += Math.max(0, Math.min(p.total, lv) - prev); });
        let elig = contenders.filter((p) => p.total >= lv);
        if (!elig.length) { const mx = Math.max(...contenders.map((p) => p.total)); elig = contenders.filter((p) => p.total === mx); }
        prev = lv;
        if (!pot) continue;
        const top = Math.max(...elig.map((p) => score[p.seat]));
        const ws = elig.filter((p) => score[p.seat] === top);
        const share = Math.floor(pot / ws.length);
        const rem = pot - share * ws.length;
        ws.forEach((w, k) => { const amt = share + (k === 0 ? rem : 0); w.chips += amt; winnersAll.add(w.seat); if (w.seat === 0) youWon += amt; });
      }
      P.forEach((p) => (p.total = 0));
      const ws = [...winnersAll].map((s) => P[s]);
      summary.push(ws.map((w) => w.name).join(" & ") + (ws.length === 1 && ws[0].seat !== 0 ? " wins" : " win") + " with " + HAND_NAMES[catOf(score[ws[0].seat])].toLowerCase());
      if (youWon) { stats.won++; stats.biggest = Math.max(stats.biggest, youWon); }
      P.forEach((p) => { if (!p.folded && !p.out) p.label = HAND_NAMES[catOf(score[p.seat])]; });
      render(true, [...winnersAll]);
    }
    stats.hands++; store.set("dk_pk_stats", stats); store.set("dk_pk_chips", P[0].chips); updateStats();
    msg(summary.join(". ") + ".");
    if (P[0].chips <= 0) { $("rebuyBtn").hidden = false; }
    else { $("dealBtn").hidden = false; $("dealBtn").focus({ preventScroll: true }); }
  }

  /* ---------- wire up ---------- */
  $("dealBtn").onclick = startHand;
  $("rebuyBtn").onclick = () => { P[0].chips = START; store.set("dk_pk_chips", START); render(); startHand(); };
  $("resetBtn").onclick = () => {
    if (busy && !confirmReset()) return;
    store.set("dk_pk_chips", START); location.reload();
  };
  function confirmReset() { return true; }
  document.addEventListener("keydown", (e) => {
    if ($("actions").hidden) { if (e.key === "Enter" && !$("dealBtn").hidden) startHand(); return; }
    if (e.target.tagName === "INPUT" && e.target.type !== "range") return;
    if (e.key === "f" && !$("foldBtn").hidden) $("foldBtn").click();
    if (e.key === "c") $("callBtn").click();
    if (e.key === "r" && !$("raiseWrap").hidden) $("raiseBtn").click();
  });
  init();
  msg("Press Deal to start. You have " + P[0].chips.toLocaleString() + " play chips.");
  $("dealBtn").hidden = false;
  window.__pk = { P: () => P, board: () => board, best, eval5 };
})();
