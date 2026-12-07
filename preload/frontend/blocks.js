/* Preload Empty / Blank UI Building Blocks (preload/frontend/blocks.js).
 * Neutral, reusable UI shells for pages, farm modules, and Lego addons.
 * Zero hardcoded animal, crop, or domain names.
 * Exposed via globalThis.PreloadUI (also supports CommonJS/Node checks).
 */
(function (root) {
  'use strict';

  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  function escFallback(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return ESC[c]; });
  }

  class StandaloneRaw {
    constructor(s) { this.s = String(s == null ? '' : s); }
    toString() { return this.s; }
  }

  function esc(v) {
    if (root.GT && typeof root.GT.esc === 'function') return root.GT.esc(v);
    return escFallback(v);
  }

  function wrapRaw(s) {
    const str = String(s == null ? '' : s);
    if (root.GT && typeof root.GT.raw === 'function') return root.GT.raw(str);
    return new StandaloneRaw(str);
  }

  function unwrap(v) {
    if (v == null) return '';
    if (typeof v === 'object' && typeof v.s === 'string') return v.s;
    if (Array.isArray(v)) return v.map(unwrap).join('');
    return esc(v);
  }

  function translate(k, vars) {
    if (root.GT && typeof root.GT.t === 'function') return root.GT.t(k, vars);
    if (root.I18N && typeof root.I18N.t === 'function') return root.I18N.t(k, vars);
    let s = String(k == null ? '' : k);
    if (vars) s = s.replace(/\{(\w+)\}/g, function (m, n) { return vars[n] == null ? m : vars[n]; });
    return s;
  }

  function renderIcon(name) {
    if (!name) return '';
    if (root.GT && typeof root.GT.icon === 'function') return unwrap(root.GT.icon(name));
    return '';
  }

  /* ------------------------------------------------------------ emptyState */
  function emptyState(optsOrTitle, text) {
    const o = (optsOrTitle && typeof optsOrTitle === 'object' && typeof optsOrTitle.s !== 'string')
      ? optsOrTitle
      : { title: optsOrTitle, text: text };
    const titleStr = o.title != null ? unwrap(o.title) : '';
    const textStr = o.text != null ? unwrap(o.text) : '';
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    return wrapRaw('<div class="empty-state' + cls + '"><b>' + titleStr + '</b>' + textStr + '</div>');
  }

  /* ------------------------------------------------------------ head */
  function head(optsOrTitle, subline, actions) {
    const o = (optsOrTitle && typeof optsOrTitle === 'object' && typeof optsOrTitle.s !== 'string')
      ? optsOrTitle
      : { title: optsOrTitle, subline: subline, actions: actions };
    const titleStr = o.title != null ? unwrap(o.title) : '';
    const subStr = o.subline != null && o.subline !== '' ? '<div class="sub">' + unwrap(o.subline) + '</div>' : '';
    const actStr = o.actions != null ? unwrap(o.actions) : '';
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    return wrapRaw(
      '<div class="page-head' + cls + '"><div><h1>' + titleStr + '</h1>' + subStr + '</div>'
      + '<div class="actions">' + actStr + '</div></div>'
    );
  }

  /* ------------------------------------------------------------ section */
  function section(optsOrTitle, body, aside) {
    const o = (optsOrTitle && typeof optsOrTitle === 'object' && typeof optsOrTitle.s !== 'string')
      ? optsOrTitle
      : { title: optsOrTitle, body: body, aside: aside };
    const titleStr = o.title != null ? unwrap(o.title) : '';
    const asideStr = o.aside != null && o.aside !== '' ? '<span class="aside">' + unwrap(o.aside) + '</span>' : '';
    const bodyStr = o.body != null ? unwrap(o.body) : '';
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    return wrapRaw(
      '<section class="section' + cls + '"><h2>' + titleStr + asideStr + '</h2>' + bodyStr + '</section>'
    );
  }

  /* ------------------------------------------------------------ panel */
  function panel(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const titleStr = o.title != null ? unwrap(o.title) : '';
    const asideStr = o.aside != null && o.aside !== '' ? '<span class="aside">' + unwrap(o.aside) + '</span>' : '';
    const actStr = o.actions != null && o.actions !== '' ? '<div class="actions">' + unwrap(o.actions) + '</div>' : '';
    const hasHead = Boolean(titleStr || asideStr || actStr);
    const headHtml = hasHead
      ? '<div class="panel-head">' + (titleStr ? '<h3>' + titleStr + '</h3>' : '<div></div>') + asideStr + actStr + '</div>'
      : '';
    const bodyHtml = '<div class="panel-body">' + (o.body != null ? unwrap(o.body) : '') + '</div>';
    const footHtml = o.foot != null && o.foot !== '' ? '<div class="panel-foot">' + unwrap(o.foot) + '</div>' : '';
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    return wrapRaw('<div class="panel' + cls + '">' + headHtml + bodyHtml + footHtml + '</div>');
  }

  /* ------------------------------------------------------------ toolbar */
  function toolbar(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    const roleAttr = o.role ? ' role="' + esc(o.role) + '"' : '';
    const ariaAttr = o.ariaLabel ? ' aria-label="' + esc(o.ariaLabel) + '"' : '';
    const leftHtml = o.left != null ? unwrap(o.left) : '';
    const noteHtml = o.note != null && o.note !== '' ? '<span class="muted grow">' + unwrap(o.note) + '</span>' : '';
    const spacer = (!o.note && o.grow !== false && (leftHtml || o.actions)) ? '<span class="grow"></span>' : '';
    const actHtml = o.actions != null ? unwrap(o.actions) : '';
    return wrapRaw('<div class="toolbar' + cls + '"' + roleAttr + ariaAttr + '>' + leftHtml + noteHtml + spacer + actHtml + '</div>');
  }

  /* ------------------------------------------------------------ tabs */
  function tabs(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const items = Array.isArray(o.items) ? o.items : [];
    if (!items.length) return wrapRaw('');
    const attrName = String(o.dataAttr || 'data-tab').replace(/[^a-z0-9_-]/gi, '');
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    const ariaAttr = o.ariaLabel ? ' aria-label="' + esc(o.ariaLabel) + '"' : '';
    const btns = items.map(function (it) {
      const item = it || {};
      const sel = (item.selected || (o.active != null && String(item.key) === String(o.active))) ? 'true' : 'false';
      const cnt = item.count != null ? '<span class="n">' + esc(item.count) + '</span>' : '';
      const ic = item.icon ? renderIcon(item.icon) : '';
      return '<button type="button" role="tab" aria-selected="' + sel + '" ' + attrName + '="' + esc(item.key || '') + '">'
        + ic + unwrap(item.label != null ? item.label : (item.key || '')) + cnt + '</button>';
    }).join('');
    return wrapRaw('<div class="tabs' + cls + '" role="tablist"' + ariaAttr + '>' + btns + '</div>');
  }

  /* ------------------------------------------------------------ quickBar */
  function quickBar(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const items = Array.isArray(o.items) ? o.items : [];
    if (!items.length) return wrapRaw('');
    const ariaAttr = o.ariaLabel ? ' aria-label="' + esc(o.ariaLabel) + '"' : '';
    const btns = items.map(function (it) {
      const item = it || {};
      const active = item.active || (o.active != null && String(item.key) === String(o.active));
      const cls = 'btn small' + (active ? ' primary' : '');
      const route = item.route ? String(item.route) : '';
      const goAttr = route ? ' data-go="#/' + esc(route.replace(/^#?\//, '')) + '"' : '';
      const keyAttr = item.key != null ? ' data-quick-key="' + esc(item.key) + '"' : '';
      const ic = item.icon ? renderIcon(item.icon) : '';
      return '<button type="button" class="' + cls + '"' + goAttr + keyAttr + '>' + ic + unwrap(item.label || item.key || '') + '</button>';
    }).join('');
    return wrapRaw('<div class="toolbar sp-quick-bar" role="navigation"' + ariaAttr + '>' + btns + '</div>');
  }

  /* ------------------------------------------------------------ kpiStrip */
  function kpiStrip(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const items = Array.isArray(o.items) ? o.items : [];
    const clsParts = ['kpi-strip'];
    if (o.three) clsParts.push('three');
    if (o.stack) clsParts.push('stack');
    if (o.cls) clsParts.push(esc(o.cls));
    const cells = items.map(function (it) {
      const m = it || {};
      const valStr = (m.value != null && m.value !== '') ? unwrap(m.value) : '—';
      const unitStr = (m.unit != null && m.unit !== '') ? '<small>' + unwrap(m.unit) + '</small>' : '';
      const ic = m.icon ? renderIcon(m.icon) : '';
      return '<div><dt>' + unwrap(m.label || '') + '</dt><dd>' + ic + valStr + unitStr + '</dd></div>';
    }).join('');
    return wrapRaw('<dl class="' + clsParts.join(' ') + '">' + cells + '</dl>');
  }

  /* ------------------------------------------------------------ kpiCard */
  function kpiCard(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const items = Array.isArray(o.items) ? o.items : [];
    if (!items.length) return wrapRaw('<div class="gt-wcard-metrics"></div>');
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    const cards = items.map(function (it) {
      const m = it || {};
      const valStr = (m.value != null && m.value !== '') ? unwrap(m.value) : '—';
      const unitStr = (m.unit != null && m.unit !== '') ? ' <small>' + unwrap(m.unit) + '</small>' : '';
      return '<div class="gt-wcard-stat"><span class="gt-wcard-stat-lbl">' + unwrap(m.label || '') + '</span>'
        + '<strong class="gt-wcard-stat-val">' + valStr + unitStr + '</strong></div>';
    }).join('');
    return wrapRaw('<div class="gt-wcard-metrics' + cls + '">' + cards + '</div>');
  }

  /* ------------------------------------------------------------ table */
  function table(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const cols = Array.isArray(o.columns) ? o.columns : [];
    const rows = Array.isArray(o.rows) ? o.rows : [];
    if (!rows.length && o.emptyTitle != null && !o.renderEmptyTable) {
      return emptyState({ title: o.emptyTitle, text: o.emptyText || '' });
    }
    const ths = cols.map(function (c) {
      const col = c || {};
      const cls = col.align === 'n' || col.numeric ? ' class="n"' : (col.cls ? ' class="' + esc(col.cls) + '"' : '');
      return '<th' + cls + '>' + unwrap(col.label || col.key || '') + '</th>';
    }).join('');
    let tbody = '';
    if (rows.length) {
      tbody = rows.map(function (r, idx) {
        const row = r || {};
        const rCls = typeof o.rowClass === 'function' ? o.rowClass(row, idx) : (o.rowClass || 'static');
        const trAttr = typeof o.rowAttrs === 'function' ? (' ' + o.rowAttrs(row, idx)) : '';
        const tds = cols.map(function (c) {
          const col = c || {};
          const cls = col.align === 'n' || col.numeric ? ' class="n"' : (col.cls ? ' class="' + esc(col.cls) + '"' : '');
          let cellVal;
          if (typeof col.render === 'function') {
            cellVal = col.render(row, idx);
          } else {
            const rawVal = col.key != null ? row[col.key] : '';
            cellVal = (rawVal != null && rawVal !== '') ? rawVal : (col.fallback != null ? col.fallback : '—');
          }
          return '<td' + cls + '>' + unwrap(cellVal) + '</td>';
        }).join('');
        return '<tr' + (rCls ? ' class="' + esc(rCls) + '"' : '') + trAttr + '>' + tds + '</tr>';
      }).join('');
    } else {
      const span = Math.max(1, cols.length);
      tbody = '<tr class="static"><td colspan="' + span + '">'
        + unwrap(emptyState({ title: o.emptyTitle || '', text: o.emptyText || '' }))
        + '</td></tr>';
    }
    const cls = o.cls ? ' ' + esc(o.cls) : '';
    return wrapRaw('<div class="table-wrap' + cls + '"><table class="t"><thead><tr>' + ths + '</tr></thead><tbody>' + tbody + '</tbody></table></div>');
  }

  /* ------------------------------------------------------------ formFields */
  function formFields(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const fields = Array.isArray(o.fields) ? o.fields : [];
    const values = (o.values && typeof o.values === 'object') ? o.values : {};
    const colsHtml = fields.map(function (f) {
      const fld = f || {};
      const name = String(fld.name || '');
      const id = fld.id ? String(fld.id) : ('pf-' + name.replace(/[^a-z0-9_-]/gi, '_'));
      const val = fld.value !== undefined ? fld.value : (values[name] !== undefined ? values[name] : '');
      const fType = String(fld.type || 'text').toLowerCase();
      const cls = 'fld' + (fld.full ? ' full' : '') + (fld.cls ? ' ' + esc(fld.cls) : '');
      const req = fld.required ? ' required' : '';
      const ph = fld.placeholder != null ? ' placeholder="' + esc(fld.placeholder) + '"' : '';
      let inputHtml = '';
      if (fType === 'choice' || fType === 'select') {
        const optsHtml = (Array.isArray(fld.choices) ? fld.choices : []).map(function (ch) {
          const cv = (ch && typeof ch === 'object') ? ch.value : ch;
          const cl = (ch && typeof ch === 'object') ? (ch.label != null ? ch.label : cv) : ch;
          const sel = String(cv) === String(val) ? ' selected' : '';
          return '<option value="' + esc(cv == null ? '' : cv) + '"' + sel + '>' + unwrap(cl == null ? '' : cl) + '</option>';
        }).join('');
        inputHtml = '<select id="' + esc(id) + '" name="' + esc(name) + '"' + req + '>' + optsHtml + '</select>';
      } else if (fType === 'textarea') {
        const rowsAttr = fld.rows ? ' rows="' + esc(fld.rows) + '"' : '';
        inputHtml = '<textarea id="' + esc(id) + '" name="' + esc(name) + '"' + rowsAttr + ph + req + '>' + esc(val == null ? '' : val) + '</textarea>';
      } else {
        const stepAttr = fld.step != null ? ' step="' + esc(fld.step) + '"' : '';
        const minAttr = fld.min != null ? ' min="' + esc(fld.min) + '"' : '';
        const maxAttr = fld.max != null ? ' max="' + esc(fld.max) + '"' : '';
        inputHtml = '<input id="' + esc(id) + '" type="' + esc(fType) + '" name="' + esc(name) + '" value="' + esc(val == null ? '' : val) + '"'
          + stepAttr + minAttr + maxAttr + ph + req + '>';
      }
      const hintHtml = fld.hint ? '<div class="hint">' + unwrap(fld.hint) + '</div>' : '';
      return '<div class="' + cls + '"><label for="' + esc(id) + '">' + unwrap(fld.label || name) + '</label>' + inputHtml + hintHtml + '</div>';
    }).join('');
    const gridCls = 'settings-grid' + (o.gridCls ? ' ' + esc(o.gridCls) : '');
    const submitHtml = o.submitLabel
      ? '<div class="toolbar" style="margin-top:12px"><button type="submit" class="btn primary">' + unwrap(o.submitLabel) + '</button></div>'
      : '';
    return wrapRaw('<div class="' + gridCls + '">' + colsHtml + '</div>' + submitHtml);
  }

  /* ------------------------------------------------------------ calcPanel */
  function calcPanel(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const fieldsHtml = unwrap(formFields({ fields: o.fields || [], values: o.values || {} }));
    const previewHtml = o.previewHtml != null
      ? '<div class="panel-body" data-calc-preview>' + unwrap(o.previewHtml) + '</div>'
      : '<div class="muted" style="margin-top:10px" data-calc-preview></div>';
    const resultItems = Array.isArray(o.results) ? o.results : [];
    const resultsHtml = resultItems.length
      ? '<div style="margin-top:12px" data-calc-result>' + unwrap(kpiStrip({ items: resultItems })) + '</div>'
      : '<div style="margin-top:12px" data-calc-result></div>';
    const actionsHtml = o.actions != null ? unwrap(o.actions) : '';
    const formCls = o.formCls ? ' ' + esc(o.formCls) : '';
    const formIdAttr = o.id ? ' id="' + esc(o.id) + '"' : '';
    const inner = '<form class="' + formCls.trim() + '"' + formIdAttr + ' data-calc-form>'
      + fieldsHtml
      + previewHtml
      + resultsHtml
      + (actionsHtml ? '<div class="toolbar" style="margin-top:12px">' + actionsHtml + '</div>' : '')
      + '</form>';
    if (o.standaloneForm) return wrapRaw(inner);
    return panel({
      title: o.title || '',
      aside: o.aside || '',
      actions: o.headActions || '',
      body: wrapRaw(inner),
      foot: o.foot || '',
      cls: o.cls || '',
    });
  }

  /* ------------------------------------------------------------ chartShell */
  function chartShell(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const chartsApi = root.Charts;
    const kind = String(o.kind || 'line').toLowerCase();
    if (chartsApi) {
      if (kind === 'bars' && typeof chartsApi.bars === 'function') {
        const rendered = chartsApi.bars(o);
        if (rendered) return wrapRaw(rendered);
      } else if (kind === 'line' && typeof chartsApi.line === 'function') {
        const rendered = chartsApi.line(o);
        if (rendered) return wrapRaw(rendered);
      }
    }
    return emptyState({ title: o.emptyTitle || o.label || '', text: o.empty || o.emptyText || '' });
  }

  /* ------------------------------------------------------------ widgetCard */
  const WIDGET_THEMES = ['glass', 'forest', 'surface'];
  function normalizeTheme(th, fallback) {
    const clean = String(th || '').trim().toLowerCase();
    if (WIDGET_THEMES.indexOf(clean) >= 0) return clean;
    const fb = String(fallback || 'glass').trim().toLowerCase();
    return WIDGET_THEMES.indexOf(fb) >= 0 ? fb : 'glass';
  }

  function widgetCard(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const addon = o.addon || null;
    const theme = normalizeTheme(o.theme || (addon && addon.theme), 'glass');
    const iconName = String(o.icon || (addon && addon.icon) || 'dashboard');
    const lang = (root.I18N && root.I18N.lang === 'ar') ? 'ar' : 'fr';
    const defaultTitle = addon
      ? (lang === 'ar' ? (addon.name_ar || addon.name || addon.id) : (addon.name || addon.name_ar || addon.id))
      : '';
    const defaultSub = addon
      ? ((lang === 'ar' ? (addon.description_ar || addon.description) : addon.description) || '')
      : '';
    const title = String(o.title != null ? o.title : defaultTitle);
    const subtitle = String(o.subtitle != null ? o.subtitle : defaultSub);
    const heroVal = o.heroValue != null ? String(o.heroValue) : '';
    const heroUnit = o.heroUnit != null ? String(o.heroUnit) : '';
    const heroNote = o.heroNote != null ? String(o.heroNote) : '';
    const metrics = Array.isArray(o.metrics) ? o.metrics : [];
    const bodyHtml = o.bodyHtml ? unwrap(o.bodyHtml) : '';
    const actionsHtml = o.actionsHtml ? unwrap(o.actionsHtml) : '';
    const footLeft = o.footLeft != null ? String(o.footLeft) : '';
    const pageRoute = o.pageRoute ? String(o.pageRoute) : (addon && Array.isArray(addon.slots) && addon.slots.indexOf('nav') >= 0 ? ('#/addon/' + addon.id) : '');
    const openLabel = o.openLabel != null ? String(o.openLabel) : translate('Ouvrir');
    const icSvg = renderIcon(iconName);

    const heroBlock = (heroVal !== '' || heroNote !== '')
      ? '<div class="gt-wcard-hero">'
        + (heroVal !== '' ? '<span class="gt-wcard-val">' + esc(heroVal) + '</span>' : '')
        + (heroUnit ? '<span class="gt-wcard-unit">' + esc(heroUnit) + '</span>' : '')
        + (heroNote ? '<span class="gt-wcard-note">' + esc(heroNote) + '</span>' : '')
        + '</div>'
      : '';

    const metricsBlock = metrics.length ? unwrap(kpiCard({ items: metrics })) : '';
    const openBtn = pageRoute
      ? '<button type="button" class="btn small" data-go="' + esc(pageRoute) + '">' + esc(openLabel) + '</button>'
      : '';
    const footBlock = (footLeft || openBtn)
      ? '<div class="gt-wcard-foot"><span>' + esc(footLeft) + '</span><div>' + openBtn + '</div></div>'
      : '';

    return wrapRaw(
      '<section class="gt-wcard is-theme-' + esc(theme) + '" data-widget-theme="' + esc(theme) + '">'
      + '<div>'
      + '<div class="gt-wcard-head"><div class="gt-wcard-id"><span class="gt-wcard-ic">' + icSvg + '</span>'
      + '<div class="gt-wcard-titles"><h3 class="gt-wcard-title">' + esc(title) + '</h3>'
      + (subtitle ? '<p class="gt-wcard-sub">' + esc(subtitle) + '</p>' : '')
      + '</div></div>'
      + (actionsHtml ? '<div class="gt-wcard-acts">' + actionsHtml + '</div>' : '')
      + '</div>'
      + heroBlock
      + metricsBlock
      + (bodyHtml ? '<div class="gt-wcard-body">' + bodyHtml + '</div>' : '')
      + '</div>'
      + footBlock
      + '</section>'
    );
  }

  /* ------------------------------------------------------------ shapeBadge */
  function shapeBadge(optsOrShape, containerType, dims) {
    const o = (optsOrShape && typeof optsOrShape === 'object' && typeof optsOrShape.s !== 'string')
      ? optsOrShape
      : Object.assign({ shape: optsOrShape, containerType: containerType }, dims || {});
    const cType = String(o.containerType || o.habitatType || '');
    const s = String(o.shape || (cType === 'pond' ? 'circle_oval' : 'rectangle'));
    const isPond = cType === 'pond';
    const dim = Array.isArray(o.dimParts) ? o.dimParts.slice() : [];
    if (!dim.length) {
      const fmtNum = (root.GT && root.GT.fmt && typeof root.GT.fmt.num === 'function')
        ? root.GT.fmt.num
        : function (n) { return String(n); };
      if (o.length_m) dim.push(fmtNum(o.length_m, 1) + ' m');
      if (o.width_m) dim.push(fmtNum(o.width_m, 1) + ' m');
      if (isPond && o.depth_m) dim.push(fmtNum(o.depth_m, 1) + ' m ' + (o.depthSuffix || 'prof.'));
    }
    let svgInner = '';
    if (s === 'square') {
      svgInner = '<rect x="26" y="10" width="48" height="48" rx="4" class="shape-stroke"/>';
    } else if (s === 'l_shape') {
      svgInner = '<path d="M16 10h34v22h34v26H16z" class="shape-stroke"/>';
    } else if (s === 'circle_oval') {
      svgInner = '<ellipse cx="50" cy="34" rx="38" ry="24" class="shape-stroke"/>';
    } else {
      svgInner = '<rect x="12" y="12" width="76" height="44" rx="4" class="shape-stroke"/>';
    }
    const labelText = o.label != null ? String(o.label) : s;
    const dimHtml = dim.length ? '<small>' + esc(dim.join(' × ')) + '</small>' : '';
    return wrapRaw(
      '<div class="shape-badge ' + (isPond ? 'is-pond ' : '') + 'shape-' + esc(s) + '">'
      + '<svg viewBox="0 0 100 68" aria-hidden="true">' + svgInner + '</svg>'
      + '<div class="shape-meta"><span>' + esc(labelText) + '</span>' + dimHtml + '</div>'
      + '</div>'
    );
  }

  /* ------------------------------------------------------------ CATALOG */
  const CATALOG = {
    emptyState: { options: ['title', 'text', 'cls'], description: 'Empty neutral state placeholder box' },
    head: { options: ['title', 'subline', 'actions', 'cls'], description: 'Empty page header shell (.page-head)' },
    section: { options: ['title', 'body', 'aside', 'cls'], description: 'Empty bordered section shell (.section)' },
    panel: { options: ['title', 'aside', 'actions', 'body', 'foot', 'cls'], description: 'Empty card panel shell (.panel)' },
    toolbar: { options: ['left', 'note', 'actions', 'grow', 'cls', 'role', 'ariaLabel'], description: 'Empty horizontal toolbar shell (.toolbar)' },
    tabs: { options: ['items', 'active', 'dataAttr', 'cls', 'ariaLabel'], description: 'Empty tab switcher shell (.tabs)' },
    quickBar: { options: ['items', 'active', 'ariaLabel'], description: 'Empty quick navigation strip (.sp-quick-bar)' },
    kpiStrip: { options: ['items', 'three', 'stack', 'cls'], description: 'Empty 4/3-col KPI strip shell (.kpi-strip)' },
    kpiCard: { options: ['items', 'cls'], description: 'Empty stat metrics grid (.gt-wcard-metrics)' },
    table: { options: ['columns', 'rows', 'emptyTitle', 'emptyText', 'rowClass', 'cls'], description: 'Empty data table shell (.table-wrap > table.t)' },
    formFields: { options: ['fields', 'values', 'submitLabel', 'gridCls'], description: 'Empty form fields grid shell (.settings-grid > .fld)' },
    calcPanel: { options: ['title', 'fields', 'values', 'previewHtml', 'results', 'actions', 'standaloneForm'], description: 'Empty calculator panel with inputs, preview, and KPI result slot' },
    chartShell: { options: ['kind', 'points', 'items', 'colors', 'height', 'label', 'emptyTitle', 'emptyText'], description: 'Empty SVG chart shell wrapping Charts.line / Charts.bars' },
    widgetCard: { options: ['addon', 'theme', 'icon', 'title', 'subtitle', 'heroValue', 'heroUnit', 'heroNote', 'metrics', 'bodyHtml', 'actionsHtml', 'footLeft', 'pageRoute'], description: 'Empty widget / dashboard card shell (.gt-wcard)' },
    shapeBadge: { options: ['shape', 'containerType', 'label', 'length_m', 'width_m', 'depth_m', 'dimParts'], description: 'Neutral enclosure / container geometry SVG shell (.shape-badge)' },
  };

  root.PreloadUI = {
    CATALOG,
    WIDGET_THEMES,
    normalizeTheme,
    esc,
    raw: wrapRaw,
    emptyState,
    head,
    section,
    panel,
    toolbar,
    tabs,
    quickBar,
    kpiStrip,
    kpiCard,
    table,
    formFields,
    calcPanel,
    chartShell,
    widgetCard,
    shapeBadge,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = root.PreloadUI;
  }
})(typeof globalThis !== 'undefined' ? globalThis : this);
