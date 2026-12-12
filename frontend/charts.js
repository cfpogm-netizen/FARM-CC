/* Graphiques SVG légers, sans dépendance (hors ligne, Chromium 83+).
 * Charts.line({...}) / Charts.bars({...}) / Charts.donut({...}) retournent une chaîne HTML ;
 * Charts.bind(racine) branche les infobulles au survol. */
(function () {
  'use strict';
  var W0 = 720;
  var _gid = 0;

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function niceScale(min, max, ticks) {
    if (!isFinite(min)) min = 0;
    if (!isFinite(max)) max = 1;
    if (min === max) max = min + 1;
    var span = max - min, raw = span / Math.max(1, ticks);
    var mag = Math.pow(10, Math.floor(Math.log(raw) / Math.LN10));
    var norm = raw / mag;
    var step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
    var lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step, out = [];
    for (var v = lo; v <= hi + step / 2; v += step) out.push(Math.round(v * 1e6) / 1e6);
    return { lo: lo, hi: hi, ticks: out };
  }

  function smoothPath(coords, minY, maxY) {
    if (!coords.length) return '';
    if (coords.length === 1) return 'M' + coords[0][0].toFixed(1) + ' ' + coords[0][1].toFixed(1);
    if (coords.length === 2) {
      return 'M' + coords[0][0].toFixed(1) + ' ' + coords[0][1].toFixed(1) +
        'L' + coords[1][0].toFixed(1) + ' ' + coords[1][1].toFixed(1);
    }
    var clamp = function (v) { return Math.max(minY, Math.min(maxY, v)); };
    var d = 'M' + coords[0][0].toFixed(1) + ' ' + coords[0][1].toFixed(1);
    for (var i = 0; i < coords.length - 1; i++) {
      var p0 = coords[i === 0 ? 0 : i - 1];
      var p1 = coords[i];
      var p2 = coords[i + 1];
      var p3 = coords[i + 2 < coords.length ? i + 2 : coords.length - 1];
      var cp1x = p1[0] + (p2[0] - p0[0]) / 6;
      var cp1y = clamp(p1[1] + (p2[1] - p0[1]) / 6);
      var cp2x = p2[0] - (p3[0] - p1[0]) / 6;
      var cp2y = clamp(p2[1] - (p3[1] - p1[1]) / 6);
      d += 'C' + cp1x.toFixed(1) + ' ' + cp1y.toFixed(1) + ',' +
        cp2x.toFixed(1) + ' ' + cp2y.toFixed(1) + ',' +
        p2[0].toFixed(1) + ' ' + p2[1].toFixed(1);
    }
    return d;
  }

  /* opts: points [{x:number, y:number, tip:string}], series? [{label, color, points:[{x,y,tip?}]}],
           height, color, area, smooth, markers,
           yFmt, xLabels [{x,label}], yMin (force), band {from,to,color}, avg {value,label}, empty, emptyHtml */
  function line(o) {
    var W = o.w || W0, H = o.height || 220, L = o.left != null ? o.left : 48, R = 14, T = 14, B = 28;
    var multiSeries = Array.isArray(o.series) && o.series.length ? o.series.map(function (sr, idx) {
      return {
        label: sr.label || ('S' + (idx + 1)),
        color: sr.color || ['#2c74a7', '#4c9a3a', '#d98a1e', '#8b5cf6'][idx % 4],
        points: (sr.points || []).filter(function (p) { return p.y != null && isFinite(p.y); }),
      };
    }).filter(function (sr) { return sr.points.length > 0; }) : null;

    var pts = multiSeries
      ? multiSeries.reduce(function (acc, sr) { return acc.concat(sr.points); }, [])
      : (o.points || []).filter(function (p) { return p.y != null && isFinite(p.y); });

    if (!pts.length) {
      if (o.emptyHtml) return '<div class="empty-state muted">' + o.emptyHtml + '</div>';
      return '<div class="empty-state muted">' + esc(o.empty || '') + '</div>';
    }
    var xs = pts.map(function (p) { return p.x; }), ys = pts.map(function (p) { return p.y; });
    var xmin = Math.min.apply(null, xs), xmax = Math.max.apply(null, xs);
    if (xmin === xmax) { xmin -= 1; xmax += 1; }
    var rawMin = Math.min.apply(null, ys), rawMax = Math.max.apply(null, ys);
    var ymin = o.yMin != null ? o.yMin : rawMin, ymax = rawMax;
    if (o.avg && isFinite(o.avg.value)) {
      ymin = Math.min(ymin, o.avg.value);
      ymax = Math.max(ymax, o.avg.value);
    }
    if (o.yMin == null) {
      var pad = (ymax - ymin) * 0.16 || 1;
      ymin = rawMin < 0 ? (ymin - pad) : Math.max(0, ymin - pad);
      ymax += pad;
    } else if (ymax <= ymin) {
      ymax = ymin + 1;
    }
    var sc = niceScale(ymin, ymax, 4);
    function X(x) { return L + (x - xmin) / (xmax - xmin) * (W - L - R); }
    function Y(y) { return T + (1 - (y - sc.lo) / (sc.hi - sc.lo)) * (H - T - B); }
    var yFmt = o.yFmt || function (v) { return String(v); };
    var gid = 'gt-lg-' + (++_gid);
    var c = o.color || '#2c74a7';

    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.label || '') + '">';
    if (o.area && !multiSeries) {
      s += '<defs><linearGradient id="' + gid + '" x1="0" y1="0" x2="0" y2="1">' +
        '<stop offset="0%" stop-color="' + c + '" stop-opacity="0.28"/>' +
        '<stop offset="100%" stop-color="' + c + '" stop-opacity="0.02"/>' +
        '</linearGradient></defs>';
    }
    s += '<g class="grid">';
    sc.ticks.forEach(function (t) {
      s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(t).toFixed(1) + '" y2="' + Y(t).toFixed(1) + '" stroke-dasharray="3 3"/>' +
        '<text x="' + (L - 8) + '" y="' + (Y(t) + 4).toFixed(1) + '" text-anchor="end">' + esc(yFmt(t)) + '</text>';
    });
    s += '</g>';

    if (o.band) {
      var y1 = Y(Math.min(sc.hi, o.band.to)), y2 = Y(Math.max(sc.lo, o.band.from));
      if (y2 > y1) {
        s += '<rect x="' + L + '" y="' + y1.toFixed(1) + '" width="' + (W - L - R) + '" height="' + (y2 - y1).toFixed(1) + '" fill="' + (o.band.color || '#4c9a3a') + '" opacity=".12"/>';
      }
    }
    if (o.avg && isFinite(o.avg.value)) {
      var ay = Y(o.avg.value);
      s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + ay.toFixed(1) + '" y2="' + ay.toFixed(1) + '" stroke="' + c + '" stroke-width="1.4" stroke-dasharray="5 4" opacity=".62"/>';
      if (o.avg.label) {
        s += '<text x="' + (W - R) + '" y="' + Math.max(T + 10, ay - 5).toFixed(1) + '" text-anchor="end" style="fill:' + c + ';font-size:11px;font-weight:700">' + esc(o.avg.label) + '</text>';
      }
    }

    (o.xLabels || []).forEach(function (l) {
      var ax = X(l.x), an = ax > W - R - 24 ? 'end' : ax < L + 24 ? 'start' : 'middle';
      s += '<text x="' + (an === 'end' ? W - R : an === 'start' ? L : ax).toFixed(1) + '" y="' + (H - 6) + '" text-anchor="' + an + '">' + esc(l.label) + '</text>';
    });

    var strokeCls = o.animated !== false ? ' class="chart-curve"' : '';
    var geo = [];
    if (multiSeries) {
      var byX = {};
      multiSeries.forEach(function (sr) {
        var sCoords = sr.points.map(function (p) { return [X(p.x), Y(p.y)]; });
        var sd = o.smooth
          ? smoothPath(sCoords, T, Y(sc.lo))
          : sCoords.map(function (pt, i) { return (i ? 'L' : 'M') + pt[0].toFixed(1) + ' ' + pt[1].toFixed(1); }).join('');
        s += '<path' + strokeCls + ' d="' + sd + '" fill="none" stroke="' + sr.color + '" stroke-width="' + (o.strokeWidth || 2.4) + '" stroke-linejoin="round" stroke-linecap="round"/>';
        sr.points.forEach(function (p, idx) {
          var cx = sCoords[idx][0], cy = sCoords[idx][1];
          if (o.markers || sr.points.length === 1) {
            s += '<circle cx="' + cx.toFixed(1) + '" cy="' + cy.toFixed(1) + '" r="3.4" fill="var(--paper)" stroke="' + sr.color + '" stroke-width="2"/>';
          }
          var kx = String(p.x);
          if (!byX[kx]) byX[kx] = { cx: cx, cy: cy, parts: [] };
          byX[kx].parts.push('<span style="color:' + sr.color + ';font-weight:700">' + esc(sr.label) + '</span>: ' + (p.tip || esc(yFmt(p.y))));
        });
      });
      Object.keys(byX).sort(function (a, b) { return (+a) - (+b); }).forEach(function (k) {
        var b = byX[k];
        geo.push([+b.cx.toFixed(1), +b.cy.toFixed(1), b.parts.join(' · ')]);
      });
    } else {
      var coords = pts.map(function (p) { return [X(p.x), Y(p.y)]; });
      var d = o.smooth
        ? smoothPath(coords, T, Y(sc.lo))
        : coords.map(function (pt, i) { return (i ? 'L' : 'M') + pt[0].toFixed(1) + ' ' + pt[1].toFixed(1); }).join('');

      if (o.area) {
        var base = Y(sc.lo).toFixed(1);
        s += '<path class="chart-area" d="' + d + 'L' + coords[coords.length - 1][0].toFixed(1) + ' ' + base + 'L' + coords[0][0].toFixed(1) + ' ' + base + 'Z" fill="url(#' + gid + ')"/>';
      }
      s += '<path' + strokeCls + ' d="' + d + '" fill="none" stroke="' + c + '" stroke-width="' + (o.strokeWidth || 2.6) + '" stroke-linejoin="round" stroke-linecap="round"/>';
      if (o.markers) {
        coords.forEach(function (pt) {
          s += '<circle cx="' + pt[0].toFixed(1) + '" cy="' + pt[1].toFixed(1) + '" r="3.8" fill="var(--paper)" stroke="' + c + '" stroke-width="2.2"/>';
        });
      } else if (coords.length > 1) {
        var last = coords[coords.length - 1];
        s += '<circle cx="' + last[0].toFixed(1) + '" cy="' + last[1].toFixed(1) + '" r="4.2" fill="' + c + '" stroke="var(--paper)" stroke-width="2"/>';
      }
      geo = pts.map(function (p, idx) { return [+coords[idx][0].toFixed(1), +coords[idx][1].toFixed(1), p.tip || yFmt(p.y)]; });
    }

    s += '<line class="cursor" x1="0" x2="0" y1="' + T + '" y2="' + (H - B) + '" stroke="var(--ink)" stroke-width="1" stroke-dasharray="3 3" opacity="0"/>';
    s += '<circle class="dot" r="5.5" cx="0" cy="0" fill="' + c + '" stroke="var(--paper)" stroke-width="2.2" opacity="0"/>';
    s += '<rect class="hit" x="' + L + '" y="0" width="' + (W - L - R) + '" height="' + H + '" fill="transparent"/></svg>';
    return '<div class="chart" data-kind="line" data-w="' + W + '" data-geo="' + esc(JSON.stringify(geo)) + '">' + s + '</div>';
  }

  /* opts: items [{label, values:[...], tip?:string}], colors [...], seriesLabels?:[...],
           height, w, left, mode:'stacked'|'grouped', yFmt, valueFmt, showValues, empty, label */
  function bars(o) {
    var items = o.items || [];
    if (!items.length) {
      return o.empty ? '<div class="empty-state muted">' + esc(o.empty) + '</div>' : '';
    }
    var grouped = o.mode === 'grouped';
    var W = o.w || 460, H = o.height || 200, L = o.left != null ? o.left : 36, R = 10, T = 22, B = 28;
    var maxVal = 3;
    var totals = items.map(function (it) {
      var vals = it.values || [];
      if (grouped) {
        var m = Math.max.apply(null, vals.map(function (v) { return v || 0; }).concat([0]));
        if (m > maxVal) maxVal = m;
        return m;
      }
      var sum = vals.reduce(function (a, b) { return a + (b || 0); }, 0);
      if (sum > maxVal) maxVal = sum;
      return sum;
    });
    var sc = niceScale(0, maxVal, 3);
    var yFmt = o.yFmt || function (v) { return String(v); };
    var vFmt = o.valueFmt || yFmt;
    var bw = (W - L - R) / items.length;
    var showValues = o.showValues != null ? o.showValues : !grouped;
    function Y(v) { return T + (1 - Math.max(0, v) / (sc.hi || 1)) * (H - T - B); }

    var s = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="' + esc(o.label || '') + '"><g class="grid">';
    sc.ticks.forEach(function (t) {
      s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + Y(t).toFixed(1) + '" y2="' + Y(t).toFixed(1) + '" stroke-dasharray="3 3"/>' +
        '<text x="' + (L - 7) + '" y="' + (Y(t) + 4).toFixed(1) + '" text-anchor="end">' + esc(yFmt(t)) + '</text>';
    });
    s += '</g>';

    var geo = [];
    items.forEach(function (it, i) {
      var vals = it.values || [];
      var cx = L + bw * i + bw / 2;
      if (grouped) {
        var nSer = Math.max(1, vals.length);
        var groupW = Math.min(64, bw * 0.72);
        var gapW = nSer > 1 ? 3 : 0;
        var sw = Math.max(4, (groupW - gapW * (nSer - 1)) / nSer);
        var sx0 = cx - groupW / 2;
        var tipLines = ['<b>' + esc(it.label) + '</b>'];
        vals.forEach(function (v, k) {
          var val = Math.max(0, v || 0);
          var xk = sx0 + k * (sw + gapW);
          var yk = Y(val);
          var hk = Math.max(val > 0 ? 2 : 0, Y(0) - yk);
          if (hk > 0) {
            s += '<rect class="chart-bar" x="' + xk.toFixed(1) + '" y="' + yk.toFixed(1) + '" width="' + sw.toFixed(1) + '" height="' + hk.toFixed(1) + '" rx="3" fill="' + (o.colors[k] || '#4c9a3a') + '"/>';
          }
          var sLbl = o.seriesLabels && o.seriesLabels[k] ? esc(o.seriesLabels[k]) + ' : ' : '';
          tipLines.push(sLbl + esc(vFmt(val)));
        });
        geo.push([+cx.toFixed(1), +Y(totals[i]).toFixed(1), it.tip || tipLines.join(' · ')]);
      } else {
        var w = Math.min(54, bw * 0.62);
        var x = L + bw * i + (bw - w) / 2, acc = 0;
        var sTip = ['<b>' + esc(it.label) + '</b>'];
        vals.forEach(function (v, k) {
          var val = Math.max(0, v || 0);
          if (!val) return;
          var y1 = Y(acc + val), y2 = Y(acc);
          s += '<rect class="chart-bar" x="' + x.toFixed(1) + '" y="' + y1.toFixed(1) + '" width="' + w.toFixed(1) + '" height="' + Math.max(1, y2 - y1 - 1).toFixed(1) + '" rx="3" fill="' + (o.colors[k] || '#4c9a3a') + '"/>';
          acc += val;
          var lbl = o.seriesLabels && o.seriesLabels[k] ? esc(o.seriesLabels[k]) + ' : ' : '';
          sTip.push(lbl + esc(vFmt(val)));
        });
        if (showValues && totals[i]) {
          s += '<text x="' + cx.toFixed(1) + '" y="' + (Y(totals[i]) - 6).toFixed(1) + '" text-anchor="middle" style="fill:var(--ink);font-weight:800;font-family:var(--display);font-size:13px">' + esc(vFmt(totals[i])) + '</text>';
        }
        geo.push([+cx.toFixed(1), +Y(totals[i]).toFixed(1), it.tip || sTip.join(' · ')]);
      }
      s += '<text x="' + cx.toFixed(1) + '" y="' + (H - 7) + '" text-anchor="middle">' + esc(it.label) + '</text>';
    });

    s += '<line class="cursor" x1="0" x2="0" y1="' + T + '" y2="' + (H - B) + '" stroke="var(--ink)" stroke-width="1" stroke-dasharray="3 3" opacity="0"/>';
    s += '<rect class="hit" x="' + L + '" y="0" width="' + (W - L - R) + '" height="' + H + '" fill="transparent"/></svg>';
    return '<div class="chart" data-kind="bars" data-w="' + W + '" data-geo="' + esc(JSON.stringify(geo)) + '">' + s + '</div>';
  }

  /* opts: segments [{label, value, color, route?, sub?}], centerValue, centerLabel, size, thickness, label, empty */
  function donut(o) {
    var segs = (o.segments || []).filter(function (g) { return (g.value || 0) >= 0; });
    var total = segs.reduce(function (a, g) { return a + (Number(g.value) || 0); }, 0);
    var size = o.size || 176;
    var strokeW = o.thickness || 22;
    var r = (size - strokeW) / 2 - 4;
    var cx = size / 2, cy = size / 2;
    var circ = 2 * Math.PI * r;

    var arcs = '<circle cx="' + cx + '" cy="' + cy + '" r="' + r.toFixed(2) + '" fill="none" stroke="var(--line-2)" stroke-width="' + strokeW + '"/>';
    if (total > 0) {
      var offset = 0;
      var gap = segs.filter(function (g) { return g.value > 0; }).length > 1 ? 2.4 : 0;
      segs.forEach(function (g) {
        var val = Number(g.value) || 0;
        if (val <= 0) return;
        var frac = val / total;
        var dash = Math.max(1.5, frac * circ - gap);
        arcs += '<circle class="chart-donut-seg" cx="' + cx + '" cy="' + cy + '" r="' + r.toFixed(2) + '" ' +
          'fill="none" stroke="' + (g.color || '#4c9a3a') + '" stroke-width="' + strokeW + '" ' +
          'stroke-dasharray="' + dash.toFixed(2) + ' ' + circ.toFixed(2) + '" ' +
          'stroke-dashoffset="' + (-offset).toFixed(2) + '" ' +
          'transform="rotate(-90 ' + cx + ' ' + cy + ')"/>';
        offset += frac * circ;
      });
    }

    var centerVal = o.centerValue != null ? String(o.centerValue) : String(total);
    var centerLbl = o.centerLabel || '';
    var svg = '<div class="chart-donut-ring">' +
      '<svg viewBox="0 0 ' + size + ' ' + size + '" width="' + size + '" height="' + size + '" role="img" aria-label="' + esc(o.label || centerLbl) + '">' +
      arcs +
      '</svg>' +
      '<div class="chart-donut-center">' +
        '<strong class="num">' + esc(centerVal) + '</strong>' +
        (centerLbl ? '<span>' + esc(centerLbl) + '</span>' : '') +
      '</div></div>';

    var legend = '<div class="chart-donut-legend">' + segs.map(function (g) {
      var val = Number(g.value) || 0;
      var pct = total > 0 ? Math.round((val / total) * 100) : 0;
      var tagOpen = g.route
        ? '<button type="button" class="chart-donut-item is-go" data-go="' + esc(g.route) + '">'
        : '<div class="chart-donut-item">';
      var tagClose = g.route ? '</button>' : '</div>';
      return tagOpen +
        '<span class="chart-donut-dot" style="background:' + (g.color || '#4c9a3a') + '"></span>' +
        '<span class="chart-donut-lbl">' + esc(g.label) + '</span>' +
        '<span class="chart-donut-val num">' + esc(g.displayValue != null ? g.displayValue : String(val)) +
          (total > 0 ? '<small> (' + pct + '%)</small>' : '') +
        '</span>' +
        tagClose;
    }).join('') + '</div>';

    return '<div class="chart-donut">' + svg + legend + '</div>';
  }

  function bind(root) {
    var nodes = (root || document).querySelectorAll('.chart[data-kind="line"], .chart[data-kind="bars"]');
    Array.prototype.forEach.call(nodes, function (el) {
      if (el._bound) return;
      el._bound = true;
      var kind = el.getAttribute('data-kind');
      var geoRaw = el.getAttribute('data-geo');
      if (!geoRaw) return;
      var geo = JSON.parse(geoRaw);
      if (!geo.length) return;
      var svg = el.querySelector('svg'), hit = el.querySelector('.hit');
      if (!svg || !hit) return;
      var cur = el.querySelector('.cursor'), dot = el.querySelector('.dot');
      var tip = document.createElement('div');
      tip.className = 'tip';
      tip.hidden = true;
      el.appendChild(tip);
      var vw = +el.getAttribute('data-w') || 720;
      function move(ev) {
        var r = svg.getBoundingClientRect();
        if (!r.width || !r.height) return;
        var x = (ev.clientX - r.left) / r.width * vw, best = 0, bd = 1e9;
        for (var i = 0; i < geo.length; i++) {
          var dd = Math.abs(geo[i][0] - x);
          if (dd < bd) { bd = dd; best = i; }
        }
        var g = geo[best];
        if (cur) { cur.setAttribute('x1', g[0]); cur.setAttribute('x2', g[0]); cur.setAttribute('opacity', '.32'); }
        if (dot && kind === 'line') { dot.setAttribute('cx', g[0]); dot.setAttribute('cy', g[1]); dot.setAttribute('opacity', '1'); }
        tip.hidden = false;
        tip.innerHTML = g[2];
        var leftPx = Math.max(36, Math.min(r.width - 36, g[0] / vw * r.width));
        var vh = (svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.height) || 200;
        var topPx = Math.max(24, g[1] / vh * r.height);
        tip.style.left = leftPx + 'px';
        tip.style.top = topPx + 'px';
      }
      function leave() {
        if (cur) cur.setAttribute('opacity', '0');
        if (dot) dot.setAttribute('opacity', '0');
        tip.hidden = true;
      }
      hit.addEventListener('mousemove', move);
      hit.addEventListener('mouseleave', leave);
    });
  }

  window.Charts = { line: line, bars: bars, donut: donut, bind: bind };
})();
