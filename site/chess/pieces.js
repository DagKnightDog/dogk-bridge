/* DagKnight Dog Chess - piece artwork (SVG, drawn in code). */
(function (root) {
  'use strict';
  var TEAM = {
    w: { fur: '#5fe0d0', furHi: '#c8fbf2', ear: '#f4a3b5', arm: '#e9f1f4', armSh: '#a7bcc6', trim: '#f6c453', eye: '#1f9d55', line: '#0b2422', gem: '#ff6b8b' },
    b: { fur: '#555b70', furHi: '#9aa1b8', ear: '#c97b8e', arm: '#2d3240', armSh: '#1a1e28', trim: '#ff8a5c', eye: '#ffd23f', line: '#07090d', gem: '#49eacb' }
  };

  function head(c, cx, cy, s, ears) {
    var L = c.line, o = '';
    if (ears !== false) {
      o += '<path d="M' + (cx - 21 * s) + ' ' + (cy - 4 * s) + ' L' + (cx - 19 * s) + ' ' + (cy - 30 * s) + ' L' + (cx - 4 * s) + ' ' + (cy - 15 * s) + ' Z" fill="' + c.fur + '"/>';
      o += '<path d="M' + (cx + 21 * s) + ' ' + (cy - 4 * s) + ' L' + (cx + 19 * s) + ' ' + (cy - 30 * s) + ' L' + (cx + 4 * s) + ' ' + (cy - 15 * s) + ' Z" fill="' + c.fur + '"/>';
      o += '<path d="M' + (cx - 17 * s) + ' ' + (cy - 9 * s) + ' L' + (cx - 17.5 * s) + ' ' + (cy - 24 * s) + ' L' + (cx - 9 * s) + ' ' + (cy - 15 * s) + ' Z" fill="' + c.ear + '" stroke="none"/>';
      o += '<path d="M' + (cx + 17 * s) + ' ' + (cy - 9 * s) + ' L' + (cx + 17.5 * s) + ' ' + (cy - 24 * s) + ' L' + (cx + 9 * s) + ' ' + (cy - 15 * s) + ' Z" fill="' + c.ear + '" stroke="none"/>';
    }
    o += '<ellipse cx="' + cx + '" cy="' + cy + '" rx="' + 20 * s + '" ry="' + 17 * s + '" fill="' + c.fur + '"/>';
    o += '<ellipse cx="' + cx + '" cy="' + (cy + 7 * s) + '" rx="' + 11 * s + '" ry="' + 8 * s + '" fill="' + c.furHi + '" stroke="none"/>';
    // eyes
    [-1, 1].forEach(function (d) {
      o += '<ellipse cx="' + (cx + d * 8 * s) + '" cy="' + (cy - 2 * s) + '" rx="' + 4.2 * s + '" ry="' + 4.8 * s + '" fill="' + c.eye + '"/>';
      o += '<circle cx="' + (cx + d * 8 * s + 1.4 * s) + '" cy="' + (cy - 3.6 * s) + '" r="' + 1.5 * s + '" fill="#fff" stroke="none"/>';
    });
    // brows: a determined knight
    o += '<path d="M' + (cx - 12 * s) + ' ' + (cy - 9 * s) + ' L' + (cx - 4 * s) + ' ' + (cy - 7 * s) + ' M' + (cx + 12 * s) + ' ' + (cy - 9 * s) + ' L' + (cx + 4 * s) + ' ' + (cy - 7 * s) + '" fill="none" stroke-width="' + 2.2 * s + '"/>';
    o += '<ellipse cx="' + cx + '" cy="' + (cy + 4 * s) + '" rx="' + 3.4 * s + '" ry="' + 2.4 * s + '" fill="' + L + '"/>';
    o += '<path d="M' + (cx - 4 * s) + ' ' + (cy + 9 * s) + ' Q' + cx + ' ' + (cy + 12 * s) + ' ' + (cx + 4 * s) + ' ' + (cy + 9 * s) + '" fill="none" stroke-width="' + 1.6 * s + '"/>';
    return o;
  }

  function body(c, top, half, bottomHalf) {
    var cx = 50, o = '';
    o += '<path d="M' + (cx - half) + ' ' + top + ' Q' + cx + ' ' + (top - 6) + ' ' + (cx + half) + ' ' + top + ' L' + (cx + bottomHalf) + ' 84 L' + (cx - bottomHalf) + ' 84 Z" fill="' + c.arm + '"/>';
    o += '<path d="M' + (cx - half + 3) + ' ' + (top + 1) + ' L' + cx + ' ' + (top + 12) + ' L' + (cx + half - 3) + ' ' + (top + 1) + '" fill="none" stroke="' + c.trim + '" stroke-width="3.2"/>';
    o += '<path d="M' + (cx - bottomHalf + 4) + ' 76 L' + (cx + bottomHalf - 4) + ' 76" stroke="' + c.armSh + '" stroke-width="3"/>';
    return o;
  }

  function base(c) {
    return '<rect x="17" y="83" width="66" height="11" rx="5" fill="' + c.armSh + '"/>' +
      '<rect x="21" y="85.5" width="58" height="3" rx="1.5" fill="' + c.trim + '" stroke="none"/>';
  }

  function crownPoints(c, cx, y, w, h, n) {
    var pts = [], step = (2 * w) / (2 * n), i;
    pts.push((cx - w) + ',' + y);
    for (i = 0; i < 2 * n + 1; i++) pts.push((cx - w + i * step) + ',' + (i % 2 ? y - h * 0.45 : y - h));
    pts.push((cx + w) + ',' + y);
    return '<polygon points="' + pts.join(' ') + '" fill="' + c.trim + '"/>';
  }

  function draw(type, color) {
    var c = TEAM[color], o = '', cx = 50;
    switch (type) {
      case 'P':
        o += base(c) + body(c, 62, 15, 21);
        o += head(c, cx, 49, 0.82);
        // little bandana
        o += '<path d="M38 61 Q50 67 62 61 L56 70 L50 66 L44 70 Z" fill="' + c.trim + '"/>';
        break;
      case 'N':
        o += base(c) + body(c, 56, 18, 25);
        // knight's hood (the DagKnight look)
        o += '<path d="M24 60 C20 30 34 12 50 11 C66 12 80 30 76 60 Z" fill="' + c.arm + '"/>';
        o += '<path d="M50 11 C47 4 55 -1 60 3 C55 4 54 8 54 12" fill="' + c.fur + '"/>';
        // ears poke out through the hood, like the mascot
        o += '<path d="M30 30 L24 6 L42 20 Z" fill="' + c.fur + '"/><path d="M70 30 L76 6 L58 20 Z" fill="' + c.fur + '"/>';
        o += '<path d="M31 25 L27.5 12 L38 20 Z" fill="' + c.ear + '" stroke="none"/><path d="M69 25 L72.5 12 L62 20 Z" fill="' + c.ear + '" stroke="none"/>';
        o += head(c, cx, 40, 0.92, false);
        o += '<path d="M28 52 C26 30 37 20 50 19 C63 20 74 30 72 52" fill="none" stroke="' + c.trim + '" stroke-width="3.4"/>';
        break;
      case 'B':
        o += base(c) + body(c, 58, 17, 23);
        o += '<path d="M39 28 L50 2 L61 28 Z" fill="' + c.arm + '"/>';
        o += '<path d="M50 6 L50 26 M44 17 L56 17" fill="none" stroke="' + c.trim + '" stroke-width="3"/>';
        o += head(c, cx, 41, 0.95);
        break;
      case 'R':
        o += base(c) + body(c, 58, 20, 26);
        o += head(c, cx, 42, 0.95);
        // castle-tower helmet
        o += '<path d="M30 30 L30 12 L37 12 L37 17 L45 17 L45 12 L55 12 L55 17 L63 17 L63 12 L70 12 L70 30 Z" fill="' + c.arm + '"/>';
        o += '<path d="M30 30 L70 30" stroke="' + c.trim + '" stroke-width="3.4"/>';
        o += '<path d="M40 23 L60 23 M50 17 L50 23" fill="none" stroke="' + c.armSh + '" stroke-width="2"/>';
        break;
      case 'Q':
        o += base(c) + body(c, 56, 19, 26);
        o += head(c, cx, 39, 0.96);
        o += crownPoints(c, cx, 26, 16, 20, 2);
        [-16, -8, 0, 8, 16].forEach(function (d, i) { if (i % 2 === 0) o += '<circle cx="' + (cx + d) + '" cy="' + (i === 2 ? 5 : 6) + '" r="3.2" fill="' + c.gem + '"/>'; });
        break;
      case 'K':
        o += base(c) + body(c, 56, 20, 27);
        // cape behind
        o += '<path d="M29 58 L22 84 L78 84 L71 58 Z" fill="' + c.trim + '" opacity=".9"/>' + body(c, 56, 20, 24);
        o += head(c, cx, 41, 0.96);
        o += '<rect x="34" y="20" width="32" height="9" rx="2" fill="' + c.trim + '"/>';
        o += '<polygon points="34,21 36,10 42,16 50,7 58,16 64,10 66,21" fill="' + c.trim + '"/>';
        o += '<path d="M50 0 L50 9 M46 3.5 L54 3.5" fill="none" stroke="' + c.trim + '" stroke-width="3.2" stroke-linecap="round"/>';
        o += '<circle cx="50" cy="24.5" r="2.6" fill="' + c.gem + '"/>';
        break;
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -2 100 100"><g stroke="' + c.line + '" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round">' + o + '</g></svg>';
  }

  var cache = {};
  function url(code) {
    if (!cache[code]) cache[code] = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(draw(code[1], code[0]));
    return cache[code];
  }
  root.DogPieces = { svg: function (code) { return draw(code[1], code[0]); }, url: url, NAMES: { K: 'King', Q: 'Queen', R: 'Rook', B: 'Bishop', N: 'Knight', P: 'Pawn' } };
  if (typeof module !== 'undefined') module.exports = root.DogPieces;
})(typeof self !== 'undefined' ? self : this);
