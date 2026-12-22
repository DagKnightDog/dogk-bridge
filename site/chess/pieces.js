/* DagKnight Dog Chess - piece artwork (SVG, drawn in code). */
(function (root) {
  'use strict';
  var TEAM = {
    w: { fur: '#55d6d8', furHi: '#bdf1ee', ear: '#ee8f97', arm: '#dfe7ee', armSh: '#9fb1be', trim: '#f6c22f', eye: '#2fb34a', eyeDk: '#157a2c', brow: '#1f6b3b', line: '#0b2422', gem: '#ff6b8b' },
    b: { fur: '#5b6178', furHi: '#a3aac0', ear: '#d17a8c', arm: '#353b4b', armSh: '#1c2029', trim: '#ff8a4c', eye: '#ffcc2e', eyeDk: '#c27c00', brow: '#20232d', line: '#07090d', gem: '#49eacb' }
  };

  // DagKnight's face: silver hood with gold trim, big ears, green eyes, little "o" mouth
  function head(c, cx, cy, s, crest) {
    function P(x, y) { return (cx + x * s).toFixed(1) + ' ' + (cy + y * s).toFixed(1); }
    var o = '';
    // ears (behind the hood)
    o += '<path d="M' + P(-13, -25) + ' C' + P(-22, -33) + ' ' + P(-33, -42) + ' ' + P(-38, -45) + ' C' + P(-39, -30) + ' ' + P(-36, -16) + ' ' + P(-29, -4) + ' Z" fill="' + c.fur + '"/>';
    o += '<path d="M' + P(13, -25) + ' C' + P(22, -33) + ' ' + P(33, -42) + ' ' + P(38, -45) + ' C' + P(39, -30) + ' ' + P(36, -16) + ' ' + P(29, -4) + ' Z" fill="' + c.fur + '"/>';
    o += '<path d="M' + P(-20, -24) + ' C' + P(-25, -29) + ' ' + P(-30, -34) + ' ' + P(-33, -37) + ' C' + P(-33.5, -28) + ' ' + P(-32, -20) + ' ' + P(-29, -14) + ' Z" fill="' + c.ear + '" stroke="none"/>';
    o += '<path d="M' + P(20, -24) + ' C' + P(25, -29) + ' ' + P(30, -34) + ' ' + P(33, -37) + ' C' + P(33.5, -28) + ' ' + P(32, -20) + ' ' + P(29, -14) + ' Z" fill="' + c.ear + '" stroke="none"/>';
    // crest of spiky fur on top (the knight's signature)
    if (crest) {
      o += '<path d="M' + P(-9, -26) + ' C' + P(-12, -40) + ' ' + P(-4, -50) + ' ' + P(2, -56) + ' C' + P(2, -48) + ' ' + P(6, -44) + ' ' + P(12, -42) + ' C' + P(8, -38) + ' ' + P(10, -32) + ' ' + P(10, -26) + ' Z" fill="' + c.fur + '"/>';
      o += '<path d="M' + P(-3, -30) + ' C' + P(-4, -40) + ' ' + P(0, -47) + ' ' + P(1, -50) + '" fill="none" stroke="' + c.furHi + '" stroke-width="' + (2 * s).toFixed(1) + '"/>';
    }
    // hood
    o += '<path d="M' + P(-30, 22) + ' C' + P(-34, -4) + ' ' + P(-29, -28) + ' ' + P(0, -31) + ' C' + P(29, -28) + ' ' + P(34, -4) + ' ' + P(30, 22) + ' Q' + P(0, 31) + ' ' + P(-30, 22) + ' Z" fill="' + c.arm + '"/>';
    o += '<path d="M' + P(-27, 6) + ' C' + P(-29, -10) + ' ' + P(-25, -23) + ' ' + P(-11, -28) + '" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="' + (2.2 * s).toFixed(1) + '"/>';
    // face opening, framed in gold
    var face = 'M' + P(-22, -15) + ' L' + P(0, -23) + ' L' + P(22, -15) + ' L' + P(22, 4) + ' Q' + P(21, 21) + ' ' + P(0, 24) + ' Q' + P(-21, 21) + ' ' + P(-22, 4) + ' Z';
    o += '<path d="' + face + '" fill="' + c.fur + '" stroke="' + c.trim + '" stroke-width="' + (6 * s).toFixed(1) + '"/>';
    o += '<path d="' + face + '" fill="' + c.fur + '" stroke-width="' + (1.6 * s).toFixed(1) + '"/>';
    // pale lower face
    o += '<path d="M' + P(-21, 1) + ' Q' + P(0, -3) + ' ' + P(21, 1) + ' L' + P(21, 5) + ' Q' + P(20, 20) + ' ' + P(0, 23) + ' Q' + P(-20, 20) + ' ' + P(-21, 5) + ' Z" fill="' + c.furHi + '" stroke="none"/>';
    // brows
    o += '<rect x="' + (cx - 15.5 * s).toFixed(1) + '" y="' + (cy - 15.5 * s).toFixed(1) + '" width="' + (10 * s).toFixed(1) + '" height="' + (3.4 * s).toFixed(1) + '" rx="' + (1.7 * s).toFixed(1) + '" fill="' + c.brow + '" stroke="none"/>';
    o += '<rect x="' + (cx + 5.5 * s).toFixed(1) + '" y="' + (cy - 15.5 * s).toFixed(1) + '" width="' + (10 * s).toFixed(1) + '" height="' + (3.4 * s).toFixed(1) + '" rx="' + (1.7 * s).toFixed(1) + '" fill="' + c.brow + '" stroke="none"/>';
    // eyes
    [-1, 1].forEach(function (d) {
      var ex = cx + d * 10 * s, ey = cy - 5.5 * s;
      o += '<ellipse cx="' + ex.toFixed(1) + '" cy="' + ey.toFixed(1) + '" rx="' + (6 * s).toFixed(1) + '" ry="' + (7.2 * s).toFixed(1) + '" fill="' + c.eye + '" stroke-width="' + (1.6 * s).toFixed(1) + '"/>';
      o += '<ellipse cx="' + ex.toFixed(1) + '" cy="' + (ey + 1.2 * s).toFixed(1) + '" rx="' + (3.6 * s).toFixed(1) + '" ry="' + (4.6 * s).toFixed(1) + '" fill="' + c.eyeDk + '" stroke="none"/>';
      o += '<circle cx="' + (ex + 1.6 * s).toFixed(1) + '" cy="' + (ey - 2.4 * s).toFixed(1) + '" r="' + (1.9 * s).toFixed(1) + '" fill="#fff" stroke="none"/>';
    });
    // nose
    o += '<path d="M' + P(-4.6, 4) + ' Q' + P(0, 2.4) + ' ' + P(4.6, 4) + ' Q' + P(3, 8.4) + ' ' + P(0, 8.6) + ' Q' + P(-3, 8.4) + ' ' + P(-4.6, 4) + ' Z" fill="#111" stroke="none"/>';
    o += '<circle cx="' + (cx + 1.2 * s).toFixed(1) + '" cy="' + (cy + 4.4 * s).toFixed(1) + '" r="' + (0.9 * s).toFixed(1) + '" fill="#fff" stroke="none"/>';
    // little "o" mouth
    o += '<ellipse cx="' + cx + '" cy="' + (cy + 14 * s).toFixed(1) + '" rx="' + (3 * s).toFixed(1) + '" ry="' + (3.8 * s).toFixed(1) + '" fill="#7d2131" stroke-width="' + (1.3 * s).toFixed(1) + '"/>';
    o += '<ellipse cx="' + cx + '" cy="' + (cy + 15.8 * s).toFixed(1) + '" rx="' + (2 * s).toFixed(1) + '" ry="' + (1.6 * s).toFixed(1) + '" fill="#ff8fa3" stroke="none"/>';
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
    var c = TEAM[color], o = '', cx = 50, s = 0.82, cy = 47;
    switch (type) {
      case 'P':
        o += base(c) + body(c, 66, 14, 20);
        o += head(c, cx, 55, 0.66, false);
        break;
      case 'N':
        o += base(c) + body(c, 64, 18, 25);
        o += head(c, cx, cy, s, true);
        break;
      case 'B':
        o += base(c) + body(c, 64, 17, 23);
        o += '<path d="M40 25 L50 1 L60 25 Z" fill="' + c.arm + '"/><path d="M50 5 L50 22 M44.5 14 L55.5 14" fill="none" stroke="' + c.trim + '" stroke-width="3"/>';
        o += head(c, cx, cy, s, false);
        break;
      case 'R':
        o += base(c) + body(c, 64, 20, 26);
        o += head(c, cx, cy, s, false);
        o += '<path d="M35 24 L35 8 L40.5 8 L40.5 12 L47 12 L47 8 L53 8 L53 12 L59.5 12 L59.5 8 L65 8 L65 24 Z" fill="' + c.arm + '"/>';
        o += '<path d="M34 24 L66 24" stroke="' + c.trim + '" stroke-width="3.4"/><path d="M41 18 L59 18" stroke="' + c.armSh + '" stroke-width="2"/>';
        break;
      case 'Q':
        o += base(c) + body(c, 64, 19, 26);
        o += head(c, cx, cy, s, false);
        o += crownPoints(c, cx, 24, 14, 18, 2);
        [-14, 0, 14].forEach(function (d, i) { o += '<circle cx="' + (cx + d) + '" cy="' + (i === 1 ? 5 : 6.5) + '" r="3" fill="' + c.gem + '"/>'; });
        break;
      case 'K':
        o += '<path d="M30 66 L22 86 L78 86 L70 66 Z" fill="' + c.trim + '"/>';
        o += base(c) + body(c, 64, 20, 25);
        o += head(c, cx, cy, s, false);
        o += '<rect x="36" y="17" width="28" height="8" rx="2" fill="' + c.trim + '"/>';
        o += '<polygon points="36,18 37.5,8 43,13 50,5 57,13 62.5,8 64,18" fill="' + c.trim + '"/>';
        o += '<path d="M50 -1 L50 7 M46.5 2.5 L53.5 2.5" fill="none" stroke="' + c.trim + '" stroke-width="3.2" stroke-linecap="round"/>';
        o += '<circle cx="50" cy="21" r="2.4" fill="' + c.gem + '"/>';
        break;
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -2 100 100"><g stroke="' + c.line + '" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round">' + o + '</g></svg>';
  }

  // ---- logo-based pieces: the real DagKnight Dog logo is each piece's head ----
  var LOGO = '/assets/kSJZN1wS3sEUt7eftzx5CRtlI.webp', HEADS = null;
  function rgb2hsl(r, g, b) { r /= 255; g /= 255; b /= 255; var M = Math.max(r, g, b), m = Math.min(r, g, b), h = 0, s = 0, l = (M + m) / 2; if (M !== m) { var d = M - m; s = l > .5 ? d / (2 - M - m) : d / (M + m); h = M === r ? (g - b) / d + (g < b ? 6 : 0) : M === g ? (b - r) / d + 2 : (r - g) / d + 4; h *= 60; } return [h, s, l]; }
  function hsl2rgb(h, s, l) { h /= 360; function f(p, q, t) { if (t < 0) t += 1; if (t > 1) t -= 1; return t < 1 / 6 ? p + (q - p) * 6 * t : t < 1 / 2 ? q : t < 2 / 3 ? p + (q - p) * (2 / 3 - t) * 6 : p; } if (!s) return [l * 255, l * 255, l * 255]; var q = l < .5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q; return [f(p, q, h + 1 / 3) * 255, f(p, q, h) * 255, f(p, q, h - 1 / 3) * 255]; }
  function makeHeads(img) {
    var w = 240, h = Math.round(img.naturalHeight * w / img.naturalWidth), out = {};
    ['w', 'b'].forEach(function (col) {
      var c = document.createElement('canvas'); c.width = w; c.height = h;
      var x = c.getContext('2d'); x.drawImage(img, 0, 0, w, h);
      if (col === 'b') {
        // Shadow pack: slate fur, gunmetal hood, orange trim, amber eyes
        var d = x.getImageData(0, 0, w, h), a = d.data;
        for (var i = 0; i < a.length; i += 4) {
          if (!a[i + 3]) continue;
          var t = rgb2hsl(a[i], a[i + 1], a[i + 2]), H = t[0], S = t[1], L = t[2], o = null;
          if (H >= 150 && H <= 215 && S > .18) o = hsl2rgb(228, .14, Math.min(.75, L * .62));
          else if (S < .18 && L > .35) o = hsl2rgb(222, .12, L * .42);
          else if (H >= 30 && H <= 60 && S > .45) o = hsl2rgb(22, .95, Math.min(.62, L * .95));
          else if (H >= 85 && H < 150 && S > .25) o = hsl2rgb(44, 1, Math.min(.6, L * 1.15));
          if (o) { a[i] = o[0]; a[i + 1] = o[1]; a[i + 2] = o[2]; }
        }
        x.putImageData(d, 0, 0);
      }
      out[col] = c.toDataURL('image/png');
    });
    out.ratio = h / w;
    return out;
  }

  function sword(c) {
    return '<g transform="rotate(-18 82 60)"><path d="M80 28 L84 28 L84 66 L82 70 L80 66 Z" fill="#e7eef3"/><path d="M74 66 L90 66" stroke="' + c.trim + '" stroke-width="4"/><path d="M82 67 L82 78" stroke="#6b4a2b" stroke-width="4"/><circle cx="82" cy="80" r="2.6" fill="' + c.trim + '"/></g>';
  }

  function drawLogo(type, color) {
    var c = TEAM[color], o = '', H = HEADS, r = H.ratio;
    function headImg(x, y, w) { return '<image href="' + H[color] + '" x="' + x + '" y="' + y + '" width="' + w + '" height="' + (w * r).toFixed(1) + '" stroke="none"/>'; }
    switch (type) {
      case 'P':
        o += base(c) + body(c, 70, 13, 19) + headImg(23, 27, 54);
        break;
      case 'N':
        o += base(c) + body(c, 68, 19, 25) + sword(c) + headImg(14, 10, 70);
        break;
      case 'B':
        o += base(c) + body(c, 68, 18, 24) + headImg(16, 17, 68);
        o += '<path d="M42 24 L52 0 L62 24 Z" fill="' + c.arm + '"/><path d="M52 4 L52 21 M46.5 12.5 L57.5 12.5" fill="none" stroke="' + c.trim + '" stroke-width="3"/>';
        break;
      case 'R':
        o += base(c) + body(c, 68, 20, 26) + headImg(16, 17, 68);
        o += '<path d="M37 24 L37 7 L42.5 7 L42.5 11 L49 11 L49 7 L55 7 L55 11 L61.5 11 L61.5 7 L67 7 L67 24 Z" fill="' + c.arm + '"/>';
        o += '<path d="M36 24 L68 24" stroke="' + c.trim + '" stroke-width="3.4"/><path d="M43 17.5 L61 17.5" stroke="' + c.armSh + '" stroke-width="2"/>';
        break;
      case 'Q':
        o += base(c) + body(c, 68, 19, 26) + headImg(16, 17, 68);
        o += crownPoints(c, 52, 23, 14, 18, 2);
        [-14, 0, 14].forEach(function (d, i) { o += '<circle cx="' + (52 + d) + '" cy="' + (i === 1 ? 4 : 5.5) + '" r="3" fill="' + c.gem + '"/>'; });
        break;
      case 'K':
        o += '<path d="M30 68 L22 86 L78 86 L70 68 Z" fill="' + c.trim + '"/>';
        o += base(c) + body(c, 68, 20, 25) + headImg(16, 17, 68);
        o += '<rect x="38" y="16" width="28" height="8" rx="2" fill="' + c.trim + '"/>';
        o += '<polygon points="38,17 39.5,7 45,12 52,4 59,12 64.5,7 66,17" fill="' + c.trim + '"/>';
        o += '<path d="M52 -2 L52 6 M48.5 1.5 L55.5 1.5" fill="none" stroke="' + c.trim + '" stroke-width="3.2" stroke-linecap="round"/>';
        o += '<circle cx="52" cy="20" r="2.4" fill="' + c.gem + '"/>';
        break;
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -2 100 100"><g stroke="' + c.line + '" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round">' + o + '</g></svg>';
  }

  function ready(cb) {
    if (HEADS || typeof document === 'undefined') return cb();
    var img = new Image(), done = false;
    function fin() { if (!done) { done = true; cb(); } }
    img.onload = function () { try { HEADS = makeHeads(img); cache = {}; } catch (e) {} fin(); };
    img.onerror = fin;
    setTimeout(fin, 4000);
    img.src = LOGO;
  }

  var cache = {};
  function url(code) {
    if (!cache[code]) cache[code] = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(HEADS ? drawLogo(code[1], code[0]) : draw(code[1], code[0]));
    return cache[code];
  }
  root.DogPieces = { ready: ready, svg: function (code) { return draw(code[1], code[0]); }, url: url, NAMES: { K: 'King', Q: 'Queen', R: 'Rook', B: 'Bishop', N: 'Knight', P: 'Pawn' } };
  if (typeof module !== 'undefined') module.exports = root.DogPieces;
})(typeof self !== 'undefined' ? self : this);
