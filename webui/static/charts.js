/* Graphiques SVG légers, sans dépendance (hors ligne, Chromium 87).
 * Charts.line({...}) / Charts.bars({...}) retournent une chaîne HTML ;
 * Charts.bind(racine) branche les infobulles au survol. */
(function () {
  'use strict';
  var W0 = 720;

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  function niceScale(min, max, ticks) {
    if (min === max) { max = min + 1; }
    var span = max - min, raw = span / Math.max(1, ticks), mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    var norm = raw / mag, step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
    var lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step, out = [];
    for (var v = lo; v <= hi + step / 2; v += step) out.push(Math.round(v * 1e6) / 1e6);
    return { lo: lo, hi: hi, ticks: out };
  }

  /* opts: points [{x:number, y:number, tip:string}], height, color, area, markers, yFmt, xLabels [{x,label}],
           yMin (force), band {from,to,color} (zone de référence), dashedFrom (index) */
  function line(o) {
    var W = o.w || W0, H = o.height || 220, L = 44, R = 14, T = 12, B = 26;
    var pts = (o.points || []).filter(function (p) { return p.y != null && isFinite(p.y); });
    if (!pts.length) return '<div class="empty-state muted">' + esc(o.empty || '') + '</div>';
    var xs = pts.map(function (p) { return p.x; }), ys = pts.map(function (p) { return p.y; });
    var xmin = Math.min.apply(null, xs), xmax = Math.max.apply(null, xs);
    if (xmin === xmax) { xmin -= 1; xmax += 1; }
    var ymin = o.yMin != null ? o.yMin : Math.min.apply(null, ys), ymax = Math.max.apply(null, ys);
    if (o.yMin == null) { var pad = (ymax - ymin) * 0.15 || 1; ymin = Math.max(0, ymin - pad); ymax += pad; }
    var sc = niceScale(ymin, ymax, 4);
    function X(x) { return L + (x - xmin) / (xmax - xmin) * (W - L - R); }
    function Y(y) { return T + (1 - (y - sc.lo) / (sc.hi - sc.lo)) * (H - T - B); }
    var yFmt = o.yFmt || function (v) { return String(v); };
    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.label || '') + '">';
    s += '<g class="grid">';
    sc.ticks.forEach(function (t) { s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(t) + '" y2="' + Y(t) + '"/><text x="' + (L - 8) + '" y="' + (Y(t) + 4) + '" text-anchor="end">' + esc(yFmt(t)) + '</text>'; });
    s += '</g>';
    if (o.band) {
      var y1 = Y(Math.min(sc.hi, o.band.to)), y2 = Y(Math.max(sc.lo, o.band.from));
      s += '<rect x="' + L + '" y="' + y1 + '" width="' + (W - L - R) + '" height="' + Math.max(0, y2 - y1) + '" fill="' + (o.band.color || '#4c9a3a') + '" opacity=".12"/>';
    }
    (o.xLabels || []).forEach(function (l) { var ax = X(l.x), an = ax > W - R - 22 ? 'end' : ax < L + 22 ? 'start' : 'middle'; s += '<text x="' + (an === 'end' ? W - R : an === 'start' ? L : ax) + '" y="' + (H - 6) + '" text-anchor="' + an + '">' + esc(l.label) + '</text>'; });
    var d = pts.map(function (p, i) { return (i ? 'L' : 'M') + X(p.x).toFixed(1) + ' ' + Y(p.y).toFixed(1); }).join('');
    var c = o.color || '#2c74a7';
    if (o.area) s += '<path d="' + d + 'L' + X(pts[pts.length - 1].x).toFixed(1) + ' ' + Y(sc.lo) + 'L' + X(pts[0].x).toFixed(1) + ' ' + Y(sc.lo) + 'Z" fill="' + c + '" opacity=".13"/>';
    s += '<path d="' + d + '" fill="none" stroke="' + c + '" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>';
    if (o.markers) pts.forEach(function (p) { s += '<circle cx="' + X(p.x).toFixed(1) + '" cy="' + Y(p.y).toFixed(1) + '" r="4" fill="var(--paper)" stroke="' + c + '" stroke-width="2.5"/>'; });
    s += '<line class="cursor" x1="0" x2="0" y1="' + T + '" y2="' + (H - B) + '" stroke="var(--ink)" stroke-width="1" opacity="0"/>';
    s += '<circle class="dot" r="5.5" cx="0" cy="0" fill="' + c + '" stroke="#fff" stroke-width="2" opacity="0"/>';
    s += '<rect class="hit" x="' + L + '" y="0" width="' + (W - L - R) + '" height="' + H + '" fill="transparent"/></svg>';
    var geo = pts.map(function (p) { return [+X(p.x).toFixed(1), +Y(p.y).toFixed(1), p.tip || yFmt(p.y)]; });
    return '<div class="chart" data-kind="line" data-w="' + W + '" data-geo="' + esc(JSON.stringify(geo)) + '">' + s + '</div>';
  }

  /* opts: items [{label, values:[...]}], colors [...], height, valueFmt */
  function bars(o) {
    var W = o.w || 460, H = o.height || 200, L = 30, R = 8, T = 22, B = 26, items = o.items || [];
    if (!items.length) return '';
    var totals = items.map(function (it) { return it.values.reduce(function (a, b) { return a + (b || 0); }, 0); });
    var sc = niceScale(0, Math.max.apply(null, totals.concat([3])), 3);
    var bw = (W - L - R) / items.length, w = Math.min(54, bw * 0.62);
    function Y(v) { return T + (1 - v / sc.hi) * (H - T - B); }
    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.label || '') + '"><g class="grid">';
    sc.ticks.forEach(function (t) { s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(t) + '" y2="' + Y(t) + '"/><text x="' + (L - 6) + '" y="' + (Y(t) + 4) + '" text-anchor="end">' + t + '</text>'; });
    s += '</g>';
    items.forEach(function (it, i) {
      var x = L + bw * i + (bw - w) / 2, acc = 0;
      it.values.forEach(function (v, k) {
        if (!v) return;
        var y1 = Y(acc + v), y2 = Y(acc);
        s += '<rect x="' + x.toFixed(1) + '" y="' + y1.toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + Math.max(1, y2 - y1 - 1).toFixed(1) + '" rx="3" fill="' + o.colors[k] + '"/>';
        acc += v;
      });
      if (totals[i]) s += '<text x="' + (x + w / 2).toFixed(1) + '" y="' + (Y(totals[i]) - 6).toFixed(1) + '" text-anchor="middle" style="fill:var(--ink);font-weight:800;font-family:var(--display);font-size:13px">' + totals[i] + '</text>';
      s += '<text x="' + (x + w / 2).toFixed(1) + '" y="' + (H - 7) + '" text-anchor="middle">' + esc(it.label) + '</text>';
    });
    return '<div class="chart">' + s + '</svg></div>';
  }

  function bind(root) {
    var nodes = (root || document).querySelectorAll('.chart[data-kind="line"]');
    Array.prototype.forEach.call(nodes, function (el) {
      if (el._bound) return; el._bound = true;
      var geo = JSON.parse(el.getAttribute('data-geo')), svg = el.querySelector('svg'), hit = el.querySelector('.hit');
      var cur = el.querySelector('.cursor'), dot = el.querySelector('.dot'), tip = document.createElement('div');
      tip.className = 'tip'; tip.hidden = true; el.appendChild(tip);
      var vw = +el.getAttribute('data-w');
      function move(ev) {
        var r = svg.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width * vw, best = 0, bd = 1e9;
        for (var i = 0; i < geo.length; i++) { var dd = Math.abs(geo[i][0] - x); if (dd < bd) { bd = dd; best = i; } }
        var g = geo[best];
        cur.setAttribute('x1', g[0]); cur.setAttribute('x2', g[0]); cur.setAttribute('opacity', '.35');
        dot.setAttribute('cx', g[0]); dot.setAttribute('cy', g[1]); dot.setAttribute('opacity', '1');
        tip.hidden = false; tip.innerHTML = g[2];
        tip.style.left = (g[0] / vw * r.width) + 'px'; tip.style.top = (g[1] / (svg.viewBox.baseVal.height) * r.height) + 'px';
      }
      function leave() { cur.setAttribute('opacity', '0'); dot.setAttribute('opacity', '0'); tip.hidden = true; }
      hit.addEventListener('mousemove', move); hit.addEventListener('mouseleave', leave);
    });
  }

  window.Charts = { line: line, bars: bars, bind: bind };
})();
