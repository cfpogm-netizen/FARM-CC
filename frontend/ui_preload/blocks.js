/* Preload Empty / Blank UI Building Blocks (frontend/ui_preload/blocks.js).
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
    const headerHtml = o.headerHtml ? unwrap(o.headerHtml) : '';
    const bodyHtml = o.bodyHtml ? unwrap(o.bodyHtml) : '';
    const footerHtml = o.footerHtml ? unwrap(o.footerHtml) : '';
    const actionsHtml = o.actionsHtml ? unwrap(o.actionsHtml) : '';
    const footLeft = o.footLeft != null ? String(o.footLeft) : '';
    const pageRoute = o.pageRoute ? String(o.pageRoute) : (addon && Array.isArray(addon.slots) && addon.slots.indexOf('nav') >= 0 ? ('#/addon/' + addon.id) : '');
    const openLabel = o.openLabel != null ? String(o.openLabel) : translate('Ouvrir');
    const icSvg = renderIcon(iconName);
    const animated = o.animated !== false;
    const focusable = o.focusable !== false;
    const emptySlots = !!o.emptySlots;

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
    const hasFoot = Boolean(footLeft || openBtn || footerHtml || emptySlots);
    const footBlock = hasFoot
      ? '<div class="gt-wcard-foot" data-wcard-slot="footer">'
        + (footLeft ? '<span>' + esc(footLeft) + '</span>' : (footerHtml ? '' : '<span></span>'))
        + (footerHtml ? '<div class="gt-wcard-foot-custom">' + footerHtml + '</div>' : '')
        + (openBtn ? '<div>' + openBtn + '</div>' : '')
        + '</div>'
      : '';

    const clsParts = ['gt-wcard', 'is-theme-' + esc(theme)];
    if (animated) clsParts.push('is-animated');
    if (o.cls) clsParts.push(esc(o.cls));
    const tabAttr = focusable ? ' tabindex="0"' : '';

    return wrapRaw(
      '<section class="' + clsParts.join(' ') + '" data-widget-theme="' + esc(theme) + '"' + tabAttr + '>'
      + '<div>'
      + '<div class="gt-wcard-head" data-wcard-slot="header"><div class="gt-wcard-id"><span class="gt-wcard-ic">' + icSvg + '</span>'
      + '<div class="gt-wcard-titles"><h3 class="gt-wcard-title">' + esc(title) + '</h3>'
      + (subtitle ? '<p class="gt-wcard-sub">' + esc(subtitle) + '</p>' : '')
      + '</div></div>'
      + (actionsHtml ? '<div class="gt-wcard-acts">' + actionsHtml + '</div>' : '')
      + '</div>'
      + (headerHtml ? '<div class="gt-wcard-head-slot">' + headerHtml + '</div>' : (emptySlots ? '<div class="gt-wcard-head-slot" data-wcard-slot="header-extra"></div>' : ''))
      + heroBlock
      + metricsBlock
      + ((bodyHtml || emptySlots) ? '<div class="gt-wcard-body" data-wcard-slot="body">' + bodyHtml + '</div>' : '')
      + '</div>'
      + footBlock
      + '</section>'
    );
  }

  /* ------------------------------------------------------------ functionPanel */
  function functionPanel(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const addon = o.addon || null;
    const id = String(o.id || (addon && addon.id) || '');
    const theme = normalizeTheme(o.theme || (addon && addon.theme), 'surface');
    const iconName = String(o.icon || (addon && addon.icon) || 'tools');
    const lang = (root.I18N && root.I18N.lang === 'ar') ? 'ar' : 'fr';
    const defaultTitle = addon
      ? (lang === 'ar' ? (addon.name_ar || addon.name || addon.id) : (addon.name || addon.name_ar || addon.id))
      : '';
    const defaultSub = addon
      ? ((lang === 'ar' ? (addon.description_ar || addon.description) : addon.description) || '')
      : '';
    const title = String(o.title != null ? o.title : defaultTitle);
    const subtitle = String(o.subtitle != null ? o.subtitle : defaultSub);
    const badgeHtml = o.badge != null && o.badge !== '' ? '<span class="pill">' + unwrap(o.badge) + '</span>' : '';
    const actionsHtml = o.actions != null && o.actions !== '' ? unwrap(o.actions) : '';
    const bodyHtml = o.body != null ? unwrap(o.body) : '';
    const footHtml = o.foot != null && o.foot !== '' ? unwrap(o.foot) : '';
    const collapsible = o.collapsible !== false;
    const collapsed = !!o.collapsed;
    const compact = !!o.compact;
    const icSvg = renderIcon(iconName);
    const clsParts = ['gt-fn-panel', 'is-theme-' + esc(theme)];
    if (compact) clsParts.push('is-compact');
    if (collapsed) clsParts.push('is-collapsed');
    if (o.cls) clsParts.push(esc(o.cls));
    const toggleBtn = collapsible
      ? '<button type="button" class="btn small ghost gt-fn-toggle" data-fn-toggle aria-expanded="' + (collapsed ? 'false' : 'true') + '" aria-label="' + esc(translate('Réduire ou développer')) + '">'
        + (renderIcon('chevron') || (collapsed ? '+' : '−'))
        + '</button>'
      : '';

    return wrapRaw(
      '<section class="' + clsParts.join(' ') + '" data-fn-panel="' + esc(id) + '" data-widget-theme="' + esc(theme) + '">'
      + '<header class="gt-fn-panel-head">'
      + '<div class="gt-fn-panel-id">'
      + (icSvg ? '<span class="gt-fn-panel-ic">' + icSvg + '</span>' : '')
      + '<div class="gt-fn-panel-titles">'
      + (title ? '<h3 class="gt-fn-panel-title">' + esc(title) + '</h3>' : '')
      + (subtitle ? '<p class="gt-fn-panel-sub">' + esc(subtitle) + '</p>' : '')
      + '</div></div>'
      + '<div class="gt-fn-panel-acts">' + badgeHtml + actionsHtml + toggleBtn + '</div>'
      + '</header>'
      + '<div class="gt-fn-panel-body" data-fn-slot="body">' + bodyHtml + '</div>'
      + (footHtml ? '<div class="gt-fn-panel-foot" data-fn-slot="foot">' + footHtml + '</div>' : '')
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

  /* ------------------------------------------------------------ modeSelector */
  function modeSelector(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const options = Array.isArray(o.options) ? o.options : [];
    const name = String(o.name || 'display_mode');
    const selected = o.selectedValue != null ? String(o.selectedValue) : '';
    const radioAttr = String(o.radioAttr || 'data-mode-opt').replace(/[^a-z0-9_-]/gi, '') || 'data-mode-opt';
    const gridCls = 'sp-mode-grid' + (o.gridCls ? ' ' + esc(o.gridCls) : '');
    const cardsHtml = options.map(function (item) {
      const it = item || {};
      const valStr = String(it.value != null ? it.value : '');
      const isSel = it.selected != null ? !!it.selected : (valStr === selected);
      const cls = 'panel sp-mode-card' + (isSel ? ' is-selected' : '') + (o.cardCls ? ' ' + esc(o.cardCls) : '');
      const badgeHtml = it.badge ? ' <span class="pill dry">' + unwrap(it.badge) + '</span>' : '';
      const descHtml = it.description
        ? '<small class="muted" style="display:block">' + unwrap(it.description) + '</small>'
        : '';
      return '<label class="' + cls + '">'
        + '<input type="radio" name="' + esc(name) + '" value="' + esc(valStr) + '" ' + radioAttr + (isSel ? ' checked' : '') + '>'
        + '<span><b>' + unwrap(it.label != null ? it.label : valStr) + '</b>' + badgeHtml + descHtml + '</span>'
        + '</label>';
    }).join('');

    let toggleHtml = '';
    if (o.toggle && typeof o.toggle === 'object') {
      const tg = o.toggle;
      const tAttr = String(tg.attr || 'data-mode-toggle').replace(/[^a-z0-9_-]/gi, '') || 'data-mode-toggle';
      const tDesc = tg.description
        ? '<small class="muted" style="display:block">' + unwrap(tg.description) + '</small>'
        : '';
      toggleHtml = '<div class="switch-list" style="margin-top:12px">'
        + '<label class="switch-line">'
        + '<input type="checkbox" ' + tAttr + (tg.checked ? ' checked' : '') + '>'
        + '<span><b>' + unwrap(tg.label || '') + '</b>' + tDesc + '</span>'
        + '</label></div>';
    }

    const cls = o.cls ? ' class="' + esc(o.cls) + '"' : '';
    return wrapRaw('<div' + cls + '><div class="' + gridCls + '">' + cardsHtml + '</div>' + toggleHtml + '</div>');
  }

  /* ------------------------------------------------------------ headcountCard */
  function headcountCard(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const labelStr = o.label != null ? unwrap(o.label) : '';
    const countVal = o.formattedCount != null ? unwrap(o.formattedCount) : esc(o.count != null ? o.count : 0);
    const unitHtml = o.unit ? ' <small>' + unwrap(o.unit) + '</small>' : '';
    const noteHtml = o.note ? '<div class="muted" style="margin-top:4px">' + unwrap(o.note) + '</div>' : '';
    const displayAttr = String(o.displayAttr || 'data-hc-display').replace(/[^a-z0-9_-]/gi, '') || 'data-hc-display';
    const deltaAttr = String(o.deltaAttr || 'data-hc-delta').replace(/[^a-z0-9_-]/gi, '') || 'data-hc-delta';
    const inputAttr = String(o.inputAttr || 'data-hc-input').replace(/[^a-z0-9_-]/gi, '') || 'data-hc-input';
    const applyAttr = String(o.applyAttr || 'data-hc-apply').replace(/[^a-z0-9_-]/gi, '') || 'data-hc-apply';
    const deltas = Array.isArray(o.deltas) ? o.deltas : [-10, -1, 1, 10];
    const quickBtns = deltas.map(function (d) {
      const n = Number(d);
      const lbl = n > 0 ? ('+' + n) : String(n);
      return '<button type="button" class="btn" ' + deltaAttr + '="' + esc(n) + '">' + esc(lbl) + '</button>';
    }).join('');
    const inVal = o.inputValue != null ? o.inputValue : (o.count != null ? o.count : 0);
    const ariaLbl = o.inputLabel ? ' aria-label="' + esc(o.inputLabel) + '"' : '';
    const applyLbl = o.applyLabel != null ? unwrap(o.applyLabel) : 'OK';
    const settingsBtn = o.settingsRoute
      ? '<button type="button" class="btn ghost small" data-go="#/' + esc(String(o.settingsRoute).replace(/^#?\//, '')) + '">'
        + renderIcon('settings') + unwrap(o.settingsLabel || '') + '</button>'
      : '';
    const cls = 'sp-headcount-card' + (o.cls ? ' ' + esc(o.cls) : '');
    return wrapRaw(
      '<div class="' + cls + '">'
      + '<div class="sp-hc-main">'
      + (labelStr ? '<div class="sp-hc-label">' + labelStr + '</div>' : '')
      + '<div class="sp-hc-value"><span ' + displayAttr + '>' + countVal + '</span>' + unitHtml + '</div>'
      + noteHtml
      + '</div>'
      + '<div class="sp-hc-controls">'
      + (quickBtns ? '<div class="sp-hc-quick">' + quickBtns + '</div>' : '')
      + '<div class="sp-hc-set">'
      + '<input class="field-in in-sm" type="number" min="0" step="1" ' + inputAttr + ' value="' + esc(inVal) + '"' + ariaLbl + '>'
      + '<button type="button" class="btn primary" ' + applyAttr + '>' + applyLbl + '</button>'
      + settingsBtn
      + '</div>'
      + '</div>'
      + '</div>'
    );
  }

  /* ------------------------------------------------------------ groupPartitionView */
  function groupPartitionView(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const buckets = Array.isArray(o.buckets) ? o.buckets : [];
    const mode = String(o.groupingMode || 'none');
    const activeId = o.activeBucketId != null ? String(o.activeBucketId) : '';
    const unit = o.unit != null ? String(o.unit) : '';
    const batchLbl = o.batchLabel != null ? String(o.batchLabel) : 'lots';
    const filterAttr = String(o.filterAttr || 'data-group-filter').replace(/[^a-z0-9_-]/gi, '') || 'data-group-filter';
    const clearAttr = String(o.clearFilterAttr || 'data-group-clear').replace(/[^a-z0-9_-]/gi, '') || 'data-group-clear';
    const createAttr = String(o.createAttr || 'data-group-create').replace(/[^a-z0-9_-]/gi, '') || 'data-group-create';
    const headModePill = o.modeLabel
      ? '<span class="pill ok">' + unwrap(o.modeLabel) + '</span>'
      : '';
    const clearBtn = activeId
      ? '<button type="button" class="btn small ghost" ' + clearAttr + '>' + unwrap(o.clearLabel || 'Tout afficher') + '</button>'
      : '';
    const createBtn = o.createLabel
      ? '<button type="button" class="btn small" ' + createAttr + '>' + renderIcon('plus') + unwrap(o.createLabel) + '</button>'
      : '';
    const settingsBtn = o.settingsRoute
      ? '<button type="button" class="btn small ghost" data-go="#/' + esc(String(o.settingsRoute).replace(/^#?\//, '')) + '">'
        + renderIcon('settings') + unwrap(o.settingsLabel || '') + '</button>'
      : '';

    const headerHtml = (headModePill || clearBtn || createBtn || settingsBtn || o.summaryText)
      ? '<div class="sp-group-head">'
        + '<div class="sp-group-meta">' + headModePill
        + (o.summaryText ? '<span class="muted">' + unwrap(o.summaryText) + '</span>' : '')
        + '</div>'
        + '<div class="sp-group-actions">' + clearBtn + createBtn + settingsBtn + '</div>'
        + '</div>'
      : '';

    let bodyHtml = '';
    if (!buckets.length) {
      bodyHtml = unwrap(emptyState({
        title: o.emptyTitle || 'Aucun groupe actif',
        text: o.emptyText || '',
      }));
    } else {
      const cards = buckets.map(function (b) {
        const item = b || {};
        const bid = String(item.id || item.name || '');
        const isSel = !!(activeId && activeId === bid);
        const hc = Number(item.headcount || 0);
        const bc = Number(item.batch_count || 0);
        const pills = typeof o.criteriaFormatter === 'function'
          ? (o.criteriaFormatter(item) || [])
          : (item.dimension ? [String(item.dimension)] : []);
        const pillsHtml = Array.isArray(pills) && pills.length
          ? '<div class="sp-group-pills">' + pills.map(function (p) {
              return '<span class="pill dry">' + unwrap(p) + '</span>';
            }).join('') + '</div>'
          : '';
        const members = Array.isArray(item.members) ? item.members : [];
        const previewTags = members.slice(0, 4).map(function (m) {
          return esc((m && (m.tag_or_batch || m.name)) || '');
        }).filter(Boolean).join(', ');
        const moreCount = members.length > 4 ? (' +' + (members.length - 4)) : '';
        return '<button type="button" class="sp-group-card' + (isSel ? ' is-selected' : '') + '" '
          + filterAttr + '="' + esc(bid) + '" '
          + 'data-group-dim="' + esc(item.dimension || '') + '" '
          + 'data-group-val="' + esc(item.value != null ? item.value : (item.name || '')) + '" '
          + 'data-group-custom-key="' + esc(item.custom_key || '') + '">'
          + '<div class="sp-group-card-top">'
          + '<strong class="sp-group-name">' + esc(item.name || bid) + '</strong>'
          + '<span class="sp-group-count">' + esc(hc) + (unit ? ' <small>' + esc(unit) + '</small>' : '') + '</span>'
          + '</div>'
          + '<div class="sp-group-sub muted">' + esc(bc) + ' ' + esc(batchLbl) + '</div>'
          + pillsHtml
          + (previewTags ? '<div class="sp-group-members muted">' + previewTags + esc(moreCount) + '</div>' : '')
          + '</button>';
      }).join('');
      bodyHtml = '<div class="sp-group-grid">' + cards + '</div>';
    }

    const cls = 'sp-group-view is-mode-' + esc(mode) + (o.cls ? ' ' + esc(o.cls) : '');
    return wrapRaw('<div class="' + cls + '">' + headerHtml + bodyHtml + '</div>');
  }

  /* ------------------------------------------------------------ criteriaConfigurator */
  function criteriaConfigurator(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const mode = String(o.groupingMode || 'none');
    const modeName = String(o.modeName || 'grouping_mode');
    const modeAttr = String(o.modeAttr || 'data-gc-mode').replace(/[^a-z0-9_-]/gi, '') || 'data-gc-mode';
    const presetAttr = String(o.scalePresetAttr || 'data-gc-preset').replace(/[^a-z0-9_-]/gi, '') || 'data-gc-preset';
    const dimAttr = String(o.dimensionAttr || 'data-gc-dim').replace(/[^a-z0-9_-]/gi, '') || 'data-gc-dim';

    const scalePresets = Array.isArray(o.scalePresets) ? o.scalePresets : [];
    const presetsHtml = scalePresets.length
      ? '<div class="sp-criteria-presets">'
        + (o.scalePresetLabel ? '<div class="sp-criteria-subhead">' + unwrap(o.scalePresetLabel) + '</div>' : '')
        + '<div class="sp-preset-row">'
        + scalePresets.map(function (sp) {
            const p = sp || {};
            const act = p.active ? ' is-selected' : '';
            return '<button type="button" class="sp-preset-chip' + act + '" ' + presetAttr + '="' + esc(p.key || '') + '">'
              + '<strong>' + unwrap(p.label || p.key || '') + '</strong>'
              + (p.description ? '<small class="muted">' + unwrap(p.description) + '</small>' : '')
              + '</button>';
          }).join('')
        + '</div></div>'
      : '';

    const modeOptions = Array.isArray(o.modeOptions) ? o.modeOptions : [];
    const modesHtml = modeOptions.length
      ? unwrap(modeSelector({
          name: modeName,
          options: modeOptions,
          selectedValue: mode,
          radioAttr: modeAttr,
          cls: 'sp-criteria-modes',
        }))
      : '';

    const showDetails = (o.alwaysShowCriteria || mode === 'conditional');
    const dimensions = Array.isArray(o.dimensions) ? o.dimensions : [];
    const dimsHtml = (showDetails && dimensions.length)
      ? '<div class="sp-criteria-dims">'
        + (o.dimensionsTitle ? '<div class="sp-criteria-subhead">' + unwrap(o.dimensionsTitle) + '</div>' : '')
        + '<div class="sp-dim-checks">'
        + dimensions.map(function (d) {
            const dim = d || {};
            return '<label class="switch-line sp-dim-check">'
              + '<input type="checkbox" ' + dimAttr + '="' + esc(dim.key || '') + '"' + (dim.checked ? ' checked' : '') + '>'
              + '<span><b>' + unwrap(dim.label || dim.key || '') + '</b></span>'
              + '</label>';
          }).join('')
        + '</div></div>'
      : '';

    const optSections = Array.isArray(o.optionSections) ? o.optionSections : [];
    const cl = (o.customLabels && typeof o.customLabels === 'object') ? o.customLabels : {};
    const optEditorsHtml = (showDetails && optSections.length)
      ? '<div class="sp-criteria-opts">'
        + optSections.map(function (sec) {
            const s = sec || {};
            const list = Array.isArray(s.options) ? s.options : [];
            const rowsHtml = list.map(function (opt, idx) {
              const op = opt || {};
              return '<div class="sp-opt-row">'
                + '<input class="field-in in-sm" type="text" data-gc-opt-fr="' + esc(s.dimKey || '') + ':' + idx + '" value="' + esc(op.label_fr || op.key || '') + '" placeholder="' + esc(cl.optFrPlaceholder || 'Nom (FR)') + '">'
                + '<input class="field-in in-sm" type="text" data-gc-opt-ar="' + esc(s.dimKey || '') + ':' + idx + '" value="' + esc(op.label_ar || '') + '" placeholder="' + esc(cl.optArPlaceholder || 'Nom (AR)') + '">'
                + '<button type="button" class="btn small ghost" data-gc-del-opt="' + esc(s.dimKey || '') + ':' + idx + '" title="' + esc(cl.removeLabel || 'Supprimer') + '">×</button>'
                + '</div>';
            }).join('');
            return '<div class="sp-opt-card">'
              + '<div class="sp-opt-card-head">'
              + '<strong>' + unwrap(s.dimLabel || s.dimKey || '') + '</strong>'
              + '<button type="button" class="btn small" data-gc-add-opt="' + esc(s.dimKey || '') + '">' + renderIcon('plus') + unwrap(s.addLabel || cl.addOptLabel || '+') + '</button>'
              + '</div>'
              + (rowsHtml || '<div class="muted" style="font-size:12px">' + unwrap(cl.emptyOptions || '') + '</div>')
              + '</div>';
          }).join('')
        + '</div>'
      : '';

    const customDims = Array.isArray(o.customDimensions) ? o.customDimensions : [];
    const customDimRows = customDims.map(function (cd, idx) {
      const c = cd || {};
      const optsText = Array.isArray(c.options)
        ? c.options.map(function (x) { return (x && (x.label_fr || x.key)) || ''; }).filter(Boolean).join(', ')
        : '';
      return '<div class="sp-opt-row sp-cdim-row">'
        + '<input class="field-in in-sm" type="text" data-gc-cdim-fr="' + idx + '" value="' + esc(c.label_fr || c.key || '') + '" placeholder="' + esc(cl.dimFrPlaceholder || 'Critère (FR)') + '">'
        + '<input class="field-in in-sm" type="text" data-gc-cdim-ar="' + idx + '" value="' + esc(c.label_ar || '') + '" placeholder="' + esc(cl.dimArPlaceholder || 'Critère (AR)') + '">'
        + '<input class="field-in in-sm" type="text" data-gc-cdim-opts="' + idx + '" value="' + esc(optsText) + '" placeholder="' + esc(cl.optsPlaceholder || 'A, B, C') + '">'
        + '<button type="button" class="btn small ghost" data-gc-del-cdim="' + idx + '" title="' + esc(cl.removeLabel || 'Supprimer') + '">×</button>'
        + '</div>';
    }).join('');
    const customHtml = showDetails && o.showCustomBuilder !== false
      ? '<div class="sp-opt-card sp-custom-dims">'
        + '<div class="sp-opt-card-head">'
        + '<strong>' + unwrap(o.customDimensionsTitle || 'Critères personnalisés') + '</strong>'
        + '<button type="button" class="btn small" data-gc-add-cdim>' + renderIcon('plus') + unwrap(cl.addDimLabel || '+') + '</button>'
        + '</div>'
        + (customDimRows || '<div class="muted" style="font-size:12px">' + unwrap(cl.emptyCustom || '') + '</div>')
        + '</div>'
      : '';

    const cls = 'sp-criteria-box' + (o.cls ? ' ' + esc(o.cls) : '');
    return wrapRaw('<div class="' + cls + '">' + presetsHtml + modesHtml + dimsHtml + optEditorsHtml + customHtml + '</div>');
  }

  /* ------------------------------------------------------------ alertBanner */
  function alertBanner(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const sev = String(o.severity || '').trim().toLowerCase();
    const sevCls = sev === 'warn' || sev === 'warning' ? ' is-warn' : (sev === 'info' ? ' is-info' : '');
    const cls = 'alert-band' + sevCls + (o.cls ? ' ' + esc(o.cls) : '');
    const roleAttr = o.role !== false ? ' role="' + esc(String(o.role || 'alert')) + '"' : '';
    const ic = o.icon === false ? '' : renderIcon(String(o.icon || 'warn'));
    const titleHtml = o.title ? '<b>' + unwrap(o.title) + '</b>' : '';
    const msgHtml = o.message ? '<div>' + unwrap(o.message) + '</div>' : '';
    return wrapRaw('<div class="' + cls + '"' + roleAttr + '>' + ic + '<div>' + titleHtml + msgHtml + '</div></div>');
  }

  /* ------------------------------------------------------------ inseminationRecordsPanel */
  function inseminationRecordsPanel(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const alertCfg = (o.alert && typeof o.alert === 'object') ? o.alert : null;
    const alertHtml = (alertCfg && alertCfg.visible !== false && (alertCfg.title || alertCfg.message))
      ? unwrap(alertBanner(Object.assign({ cls: 'ia-alert-banner' }, alertCfg)))
      : '';
    const records = Array.isArray(o.records) ? o.records : [];
    const columns = Array.isArray(o.columns) ? o.columns : [];
    const listHtml = records.length
      ? unwrap(table({
        columns: columns,
        rows: records,
        rowClass: 'static',
        emptyTitle: o.emptyTitle || '',
        emptyText: o.emptyText || '',
      }))
      : unwrap(emptyState({ title: o.emptyTitle || '', text: o.emptyText || '' }));

    const formId = String(o.formId || 'ia-modal-form');
    const errorId = String(o.errorId || 'ia-form-err');
    const fields = Array.isArray(o.fields) ? o.fields : [];
    const values = (o.values && typeof o.values === 'object') ? o.values : {};
    const fieldsHtml = o.fieldsHtml != null
      ? unwrap(o.fieldsHtml)
      : (fields.length ? unwrap(formFields({ fields: fields, values: values, gridCls: o.gridCls || 'grid-2' })) : '');
    const extraHtml = o.extraFieldsHtml ? unwrap(o.extraFieldsHtml) : '';
    const cancelBtn = o.editing && o.cancelLabel
      ? '<button type="button" class="btn" id="' + esc(String(o.cancelId || 'ia-cancel-edit')) + '">' + unwrap(o.cancelLabel) + '</button>'
      : '';
    const submitLbl = unwrap(o.submitLabel || translate('Enregistrer'));
    const formHtml = '<form id="' + esc(formId) + '" class="ia-form-box" novalidate>'
      + (o.formTitle ? '<h3>' + unwrap(o.formTitle) + '</h3>' : '')
      + '<div class="form-error" id="' + esc(errorId) + '" hidden></div>'
      + fieldsHtml
      + extraHtml
      + '<div class="ia-form-actions">' + cancelBtn + '<button type="submit" class="btn primary">' + submitLbl + '</button></div>'
      + '</form>';
    const cls = 'ia-records-shell' + (o.cls ? ' ' + esc(o.cls) : '');
    return wrapRaw('<div class="' + cls + '">' + alertHtml + listHtml + formHtml + '</div>');
  }

  /* ------------------------------------------------------------ subjectTag */
  function subjectTag(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    const numStr = String(o.number != null ? o.number : (o.code != null ? o.code : '—'));
    const phase = String(o.phase || 'open').replace(/[^a-z0-9_-]/gi, '') || 'open';
    const size = String(o.size || '').replace(/[^a-z0-9_-]/gi, '');
    const autoW = numStr.length > 5 ? 'auto-w' : '';
    const hasAlert = Number(o.alertCount || 0) > 0 && !o.plain;
    const cls = ['tag', 'p-' + phase, size, autoW, hasAlert ? 'alert' : '', o.cls ? esc(o.cls) : '']
      .filter(Boolean).join(' ');
    const fs = numStr.length > 7 ? 12 : (numStr.length > 5 ? (size === 'lg' ? 24 : 13.5) : null);
    const styleAttr = fs ? ' style="font-size:' + fs + 'px"' : '';
    const tipAttr = o.tip ? ' data-tip="' + esc(o.tip) + '"' : '';
    const ariaAttr = o.ariaLabel ? ' aria-label="' + esc(o.ariaLabel) + '"' : '';
    const goAttr = o.dataGo ? ' data-go="' + esc(o.dataGo) + '"' : '';
    const extraAttrs = o.attrs ? (' ' + String(o.attrs)) : '';
    if (o.href) {
      return wrapRaw('<a class="' + cls + '" href="' + esc(o.href) + '"' + goAttr + tipAttr + ariaAttr + styleAttr + extraAttrs + '>' + esc(numStr) + '</a>');
    }
    const tagEl = o.tagName === 'button' ? 'button type="button"' : 'span';
    const closeEl = o.tagName === 'button' ? 'button' : 'span';
    return wrapRaw('<' + tagEl + ' class="' + cls + '"' + goAttr + tipAttr + ariaAttr + styleAttr + extraAttrs + '>' + esc(numStr) + '</' + closeEl + '>');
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
    widgetCard: { options: ['addon', 'theme', 'icon', 'title', 'subtitle', 'headerHtml', 'heroValue', 'heroUnit', 'heroNote', 'metrics', 'bodyHtml', 'actionsHtml', 'footerHtml', 'footLeft', 'pageRoute', 'animated', 'focusable', 'emptySlots'], description: 'Empty animated widget / dashboard card shell (.gt-wcard)' },
    functionPanel: { options: ['addon', 'id', 'theme', 'icon', 'title', 'subtitle', 'badge', 'actions', 'body', 'foot', 'collapsible', 'collapsed', 'compact', 'cls'], description: 'Dynamic responsive function panel shell for embedding into existing pages (.gt-fn-panel)' },
    shapeBadge: { options: ['shape', 'containerType', 'label', 'length_m', 'width_m', 'depth_m', 'dimParts'], description: 'Neutral enclosure / container geometry SVG shell (.shape-badge)' },
    modeSelector: { options: ['name', 'options', 'selectedValue', 'radioAttr', 'toggle', 'gridCls', 'cardCls', 'cls'], description: 'Neutral radio card selector shell with optional switch (.sp-mode-grid)' },
    headcountCard: { options: ['label', 'formattedCount', 'count', 'unit', 'note', 'deltas', 'deltaAttr', 'inputAttr', 'inputValue', 'inputLabel', 'applyAttr', 'applyLabel', 'settingsRoute', 'settingsLabel', 'displayAttr', 'cls'], description: 'Neutral count display and quick adjustment card (.sp-headcount-card)' },
    groupPartitionView: { options: ['buckets', 'groupingMode', 'modeLabel', 'activeBucketId', 'unit', 'batchLabel', 'summaryText', 'emptyTitle', 'emptyText', 'filterAttr', 'clearFilterAttr', 'clearLabel', 'createAttr', 'createLabel', 'settingsRoute', 'settingsLabel', 'criteriaFormatter', 'cls'], description: 'Neutral unconditional & conditional group cards view (.sp-group-view)' },
    criteriaConfigurator: { options: ['groupingMode', 'modeName', 'modeOptions', 'modeAttr', 'scalePresets', 'scalePresetLabel', 'scalePresetAttr', 'dimensions', 'dimensionAttr', 'dimensionsTitle', 'optionSections', 'customDimensionsTitle', 'customDimensions', 'customLabels', 'alwaysShowCriteria', 'showCustomBuilder', 'cls'], description: 'Neutral grouping criteria & option configurator (.sp-criteria-box)' },
    alertBanner: { options: ['title', 'message', 'severity', 'icon', 'role', 'cls'], description: 'Neutral alert banner shell (.alert-band)' },
    inseminationRecordsPanel: { options: ['alert', 'records', 'columns', 'emptyTitle', 'emptyText', 'formId', 'formTitle', 'errorId', 'fields', 'values', 'fieldsHtml', 'extraFieldsHtml', 'gridCls', 'submitLabel', 'cancelLabel', 'cancelId', 'editing', 'cls'], description: 'Neutral breeding attempt records table, alert slot, and entry form shell (.ia-records-shell)' },
    subjectTag: { options: ['number', 'href', 'dataGo', 'phase', 'size', 'plain', 'alertCount', 'tip', 'ariaLabel', 'cls', 'attrs', 'tagName'], description: 'Neutral identification tag icon shell (.tag)' },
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
    functionPanel,
    shapeBadge,
    modeSelector,
    headcountCard,
    groupPartitionView,
    criteriaConfigurator,
    alertBanner,
    inseminationRecordsPanel,
    subjectTag,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = root.PreloadUI;
  }
})(typeof globalThis !== 'undefined' ? globalThis : this);
