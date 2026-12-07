/* GT, gabarits HTML sûrs, formats, composants communs (GT.head/section/icon) — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  globalThis.AppCommon = {};
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé

  const GT = window.GT = { meta: null, pages: {}, ui: {}, cache: {}, route: null };

  /* ------------------------------------------------------------ gabarits HTML sûrs */
  const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ESC[c]);
  class Raw { constructor(s) { this.s = s; } toString() { return this.s; } }
  const raw = s => new Raw(s);
  const val = v => (v instanceof Raw || (v && typeof v === 'object' && typeof v.s === 'string')) ? v.s : Array.isArray(v) ? v.map(val).join('') : esc(v);
  const html = (strs, ...vals) => new Raw(strs.reduce((o, s, i) => o + s + (i < vals.length ? val(vals[i]) : ''), ''));
  const t = (k, v) => I18N.t(k, v);
  /* titre bilingue « français — arabe » (relevés laitiers…) */
  const dual = k => (I18N.dual ? I18N.dual(k) : t(k));
  Object.assign(GT, { esc, raw, html, t, dual });

  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  GT.$ = $; GT.$$ = $$;

  /* ------------------------------------------------------------------- formats */
  const loc = () => I18N.lang === 'ar' ? 'ar-DZ-u-nu-latn' : 'fr-FR';
  const parse = iso => { if (!iso) return null; const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso); return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null; };
  const fmt = {
    parse,
    today: () => parse(GT.meta.today),
    days: iso => { const d = parse(iso); return d ? Math.round((d - fmt.today()) / 864e5) : null; },
    date: (iso, o) => { const d = parse(iso); return d ? d.toLocaleDateString(loc(), o || { day: 'numeric', month: 'short', year: 'numeric' }) : '—'; },
    dayMonth: iso => fmt.date(iso, { day: 'numeric', month: 'short' }),
    long: iso => fmt.date(iso, { weekday: 'long', day: 'numeric', month: 'long' }),
    num: (n, d) => n == null || isNaN(n) ? '—' : Number(n).toLocaleString(loc(), { maximumFractionDigits: d == null ? 1 : d, minimumFractionDigits: 0 }),
    int: n => fmt.num(n, 0),
    rel: n => n == null ? '—' : n === 0 ? t("aujourd'hui") : n > 0 ? t('dans {n} j', { n }) : t('il y a {n} j', { n: -n }),
    late: n => t('en retard de {n} j', { n: -n }),
  };
  GT.fmt = fmt;

  /* ----------------------------------------------------------- composants communs */
  const PHASE = { pregnant: 'Gestante', inseminated: 'Inséminée', heat: 'En chaleur', open: 'Vide', dry: 'Tarie', calf: 'Veau' };
  const ALERT = { 'TARISSEMENT': 'À tarir', 'VÊLAGE PROCHE': 'Vêlage proche', 'ALERTE INSÉMINATION': 'À inséminer',
                  'À DIAGNOSTIQUER': 'À diagnostiquer', 'SEVRAGE PROCHE': 'Sevrage proche',
                  'ALERTE 4 INSÉMINATIONS': '4+ IA sans gestation : véto ou changer la paillette' };
  const KIND = { cow: 'Vache', heifer: 'Génisse', calf: 'Veau', herd: 'Troupeau' };
  Object.assign(GT, { PHASE, ALERT, KIND });

  GT.tag = (r, o) => {
    o = o || {};
    const n = String(r.number), fs = n.length > 7 ? 12 : n.length > 5 ? (o.size === 'lg' ? 26 : 15) : null;
    const tip = [r.number, t(PHASE[r.phase] || ''), ...(r.alerts || []).map(a => t(ALERT[a] || a))].filter(Boolean).join('|');
    const style = [fs ? `font-size:${fs}px` : '', o.style || ''].filter(Boolean).join(';');
    return html`<a class="tag p-${r.phase || 'open'} ${o.size || ''} ${(r.alerts || []).length && !o.plain ? 'alert' : ''} ${o.cls || ''}"
      href="#/animal/${r.kind}/${r.id}" data-tip="${tip}" ${o.attrs ? raw(o.attrs) : ''} ${style ? raw(`style="${esc(style)}"`) : ''}
      aria-label="${t(KIND[r.kind] || '')} ${r.number}">${n}</a>`;
  };
  GT.phasePill = p => html`<span class="pill ${p}">${t(PHASE[p] || p)}</span>`;
  GT.alertPills = list => (list || []).map(a => html`<span class="pill red">${t(ALERT[a] || a)}</span> `);
  const PreloadUI = globalThis.PreloadUI || {};
  const PreloadBackend = globalThis.PreloadBackend || {};
  GT.preload = PreloadUI;
  GT.preloadBackend = PreloadBackend;

  GT.empty = (title, text) => (typeof PreloadUI.emptyState === 'function')
    ? PreloadUI.emptyState({ title, text })
    : html`<div class="empty-state"><b>${title}</b>${text || ''}</div>`;
  /* Composants de page partagés (utilisés par pages.js et les modules d'espèces). */
  GT.head = (title, subline, actions) => (typeof PreloadUI.head === 'function')
    ? PreloadUI.head({ title, subline, actions })
    : html`<div class="page-head"><div><h1>${title}</h1>${subline ? html`<div class="sub">${subline}</div>` : ''}</div><div class="actions">${actions || ''}</div></div>`;
  GT.section = (title, body, aside) => (typeof PreloadUI.section === 'function')
    ? PreloadUI.section({ title, body, aside })
    : html`<section class="section"><h2>${title}${aside ? html`<span class="aside">${aside}</span>` : ''}</h2>${body}</section>`;

  Object.assign(AC, { GT, ESC, esc, Raw, raw, val, html, t, dual, $, $$, loc, parse, fmt, PHASE, ALERT, KIND, PreloadUI, PreloadBackend });
})();
