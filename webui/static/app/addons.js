/* Runtime client des addons Lego (`Addons/<id>/`) — isolation & montage dynamique.
 * Noms partagés via globalThis.AppCommon (AC). Doit être chargé après app/router.js
 * et avant app/startup.js. Fonctionne aussi bien sous Qt QWebChannel (file://)
 * qu'en HTTP grâce au transport Bridge.call('addon_asset', ...).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return;
  const { $, GT, esc, html, t } = AC;

  const registry = Object.create(null);
  const loadedAssets = Object.create(null);
  const brokenAddons = Object.create(null);
  let cachedList = [];

  function removeAddonStyle(id) {
    const prev = document.querySelector(`style[data-addon-css="${id}"]`);
    if (prev) prev.remove();
  }

  function applyAddonStyle(id, cssText) {
    removeAddonStyle(id);
    if (!cssText) return;
    const style = document.createElement('style');
    style.setAttribute('data-addon-css', id);
    style.textContent = String(cssText);
    document.head.appendChild(style);
  }

  async function loadAddonFrontend(addon) {
    if (!addon || !addon.id || !addon.enabled || addon.status === 'error') {
      if (addon && addon.id) removeAddonStyle(addon.id);
      return;
    }
    const id = String(addon.id);
    const sig = `${addon.version || '1.0.0'}::${addon.theme || 'glass'}::${addon.entry_js || ''}::${addon.entry_css || ''}`;
    try {
      if (addon.entry_css && loadedAssets[`css:${id}`] !== sig) {
        const cssRes = await Bridge.call('addon_asset', id, addon.entry_css);
        applyAddonStyle(id, (cssRes && cssRes.content) || '');
        loadedAssets[`css:${id}`] = sig;
      } else if (!addon.entry_css) {
        removeAddonStyle(id);
      }

      if (addon.entry_js && (loadedAssets[`js:${id}`] !== sig || !registry[id])) {
        const jsRes = await Bridge.call('addon_asset', id, addon.entry_js);
        const code = String((jsRes && jsRes.content) || '');
        if (code.trim()) {
          const fn = new Function('GT', 'AC', 'Bridge', 'I18N', `${code}\n//# sourceURL=addon_${id}.js`);
          fn(GT, AC, Bridge, I18N);
        }
        loadedAssets[`js:${id}`] = sig;
      }
      delete brokenAddons[id];
    } catch (err) {
      brokenAddons[id] = (err && err.message) || String(err || 'Addon frontend error');
      delete registry[id];
      removeAddonStyle(id);
    }
  }

  async function refresh() {
    try {
      const res = await Bridge.call('addon_list');
      const list = (res && Array.isArray(res.addons)) ? res.addons : [];
      cachedList = list;
      const presentIds = new Set(list.filter(Boolean).map(a => a.id));
      const activeIds = new Set(list.filter(a => a && a.enabled && a.status !== 'error').map(a => a.id));
      Object.keys(registry).forEach(id => { if (!activeIds.has(id)) delete registry[id]; });
      Object.keys(brokenAddons).forEach(id => { if (!presentIds.has(id)) delete brokenAddons[id]; });
      Object.keys(loadedAssets).forEach(key => {
        const colon = key.indexOf(':');
        const id = colon >= 0 ? key.slice(colon + 1) : '';
        if (id && !activeIds.has(id)) delete loadedAssets[key];
      });
      document.querySelectorAll('style[data-addon-css]').forEach(el => {
        const aid = el.getAttribute('data-addon-css');
        if (!activeIds.has(aid)) el.remove();
      });
      await Promise.all(list.filter(a => a && a.enabled && a.status !== 'error').map(loadAddonFrontend));
      return cachedList;
    } catch (e) {
      return cachedList;
    }
  }

  function register(id, def) {
    if (!id || !def || typeof def !== 'object') return;
    registry[String(id)] = def;
  }

  function list() {
    return cachedList.slice();
  }

  function get(id) {
    return cachedList.find(a => a && a.id === id) || null;
  }

  function clientError(id) {
    return brokenAddons[id] || '';
  }

  async function call(addonId, action, params) {
    const res = await Bridge.call('addon_call', String(addonId || ''), String(action || 'summary'), params || {});
    if (res && typeof res === 'object' && 'result' in res) return res.result;
    return res;
  }

  function makeCtx(meta, data) {
    const id = meta ? meta.id : '';
    const fnCall = (act, prm) => call(id, act, prm);
    const preload = GT.preload || globalThis.PreloadUI || {};
    const preloadBackend = GT.preloadBackend || globalThis.PreloadBackend || {};
    return {
      meta: meta,
      addon: meta,
      data: data,
      Bridge: Bridge,
      GT: GT,
      I18N: I18N,
      preload: preload,
      preloadBackend: preloadBackend,
      t: t,
      call: fnCall,
      callAddon: fnCall,
    };
  }

  function addonTitle(addon) {
    if (!addon) return t('Addon');
    return (typeof I18N !== 'undefined' && I18N.lang === 'ar')
      ? (addon.name_ar || addon.name || addon.id)
      : (addon.name || addon.name_ar || addon.id);
  }

  const WIDGET_THEMES = (globalThis.PreloadUI && globalThis.PreloadUI.WIDGET_THEMES) || ['glass', 'forest', 'surface'];
  function normalizeTheme(th, fallback) {
    if (globalThis.PreloadUI && typeof globalThis.PreloadUI.normalizeTheme === 'function') {
      return globalThis.PreloadUI.normalizeTheme(th, fallback);
    }
    const clean = String(th || '').trim().toLowerCase();
    if (WIDGET_THEMES.indexOf(clean) >= 0) return clean;
    const fb = String(fallback || 'glass').trim().toLowerCase();
    return WIDGET_THEMES.indexOf(fb) >= 0 ? fb : 'glass';
  }

  function prefersReducedMotion() {
    try {
      return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    } catch (e) { return false; }
  }

  function animateCard(container, index) {
    if (!container) return;
    const reduced = prefersReducedMotion();
    const cards = container.querySelectorAll
      ? container.querySelectorAll('.gt-wcard.is-animated, .gt-fn-panel')
      : [];
    const list = cards && cards.length ? cards : ((container.classList && (container.classList.contains('gt-wcard') || container.classList.contains('gt-fn-panel'))) ? [container] : []);
    Array.prototype.forEach.call(list, (card, i) => {
      if (!card || !card.style) return;
      if (!reduced) {
        const idx = typeof index === 'number' ? index : i;
        card.style.animationDelay = Math.min(idx, 6) * 45 + 'ms';
      } else {
        card.style.animationDelay = '';
      }
    });
    const toggles = container.querySelectorAll ? container.querySelectorAll('[data-fn-toggle]') : [];
    Array.prototype.forEach.call(toggles, btn => {
      if (btn.dataset.gtFnBound === '1') return;
      btn.dataset.gtFnBound = '1';
      btn.addEventListener('click', () => {
        const panelEl = btn.closest('.gt-fn-panel');
        if (!panelEl) return;
        const collapsed = panelEl.classList.toggle('is-collapsed');
        btn.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
      });
    });
  }

  function renderWidget(opts, maybeOpts) {
    let o = opts;
    if (
      arguments.length >= 2
      && maybeOpts && typeof maybeOpts === 'object'
      && (!o || typeof o !== 'object' || o.nodeType || (!('addon' in o) && !('heroValue' in o) && !('metrics' in o) && !('bodyHtml' in o)))
    ) {
      o = maybeOpts;
    }
    o = (o && typeof o === 'object') ? o : {};
    if (globalThis.PreloadUI && typeof globalThis.PreloadUI.widgetCard === 'function') {
      const addon = o.addon || null;
      const rendered = globalThis.PreloadUI.widgetCard({
        addon: addon,
        theme: o.theme,
        icon: o.icon,
        title: o.title != null ? o.title : addonTitle(addon),
        subtitle: o.subtitle != null ? o.subtitle : ((addon && ((typeof I18N !== 'undefined' && I18N.lang === 'ar' ? (addon.description_ar || addon.description) : addon.description))) || ''),
        headerHtml: o.headerHtml,
        heroValue: o.heroValue,
        heroUnit: o.heroUnit,
        heroNote: o.heroNote,
        metrics: o.metrics,
        bodyHtml: o.bodyHtml,
        actionsHtml: o.actionsHtml,
        footerHtml: o.footerHtml,
        footLeft: o.footLeft,
        pageRoute: o.pageRoute,
        openLabel: t('Ouvrir'),
        animated: o.animated,
        focusable: o.focusable,
        emptySlots: o.emptySlots,
      });
      return rendered && typeof rendered.s === 'string' ? rendered.s : String(rendered || '');
    }
    const addon = o.addon || null;
    const theme = normalizeTheme(o.theme || (addon && addon.theme), 'glass');
    const iconName = String(o.icon || (addon && addon.icon) || 'dashboard');
    const title = String(o.title != null ? o.title : addonTitle(addon));
    const subtitle = String(o.subtitle != null ? o.subtitle : ((addon && ((typeof I18N !== 'undefined' && I18N.lang === 'ar' ? (addon.description_ar || addon.description) : addon.description))) || ''));
    const headerHtml = o.headerHtml ? String(o.headerHtml) : '';
    const heroVal = o.heroValue != null ? String(o.heroValue) : '';
    const heroUnit = o.heroUnit != null ? String(o.heroUnit) : '';
    const heroNote = o.heroNote != null ? String(o.heroNote) : '';
    const metrics = Array.isArray(o.metrics) ? o.metrics : [];
    const bodyHtml = o.bodyHtml ? String(o.bodyHtml) : '';
    const footerHtml = o.footerHtml ? String(o.footerHtml) : '';
    const actionsHtml = o.actionsHtml ? String(o.actionsHtml) : '';
    const footLeft = o.footLeft != null ? String(o.footLeft) : '';
    const pageRoute = o.pageRoute ? String(o.pageRoute) : (addon && Array.isArray(addon.slots) && addon.slots.indexOf('nav') >= 0 ? `#/addon/${addon.id}` : '');
    const icSvg = (typeof GT.icon === 'function') ? GT.icon(iconName).s : '';
    const animatedCls = o.animated === false ? '' : ' is-animated';
    const tabAttr = o.focusable === false ? '' : ' tabindex="0"';

    const heroBlock = (heroVal !== '' || heroNote !== '')
      ? `<div class="gt-wcard-hero">${heroVal !== '' ? `<span class="gt-wcard-val">${esc(heroVal)}</span>` : ''}${heroUnit ? `<span class="gt-wcard-unit">${esc(heroUnit)}</span>` : ''}${heroNote ? `<span class="gt-wcard-note">${esc(heroNote)}</span>` : ''}</div>`
      : '';

    const metricsBlock = metrics.length
      ? `<div class="gt-wcard-metrics">${metrics.map(m => {
        const lbl = esc((m && m.label) || '');
        const val = esc((m && m.value != null) ? m.value : '—');
        const unit = (m && m.unit) ? ` <small>${esc(m.unit)}</small>` : '';
        return `<div class="gt-wcard-stat"><span class="gt-wcard-stat-lbl">${lbl}</span><strong class="gt-wcard-stat-val">${val}${unit}</strong></div>`;
      }).join('')}</div>`
      : '';

    const openBtn = pageRoute
      ? `<button type="button" class="btn small" data-go="${esc(pageRoute)}">${esc(t('Ouvrir'))}</button>`
      : '';

    const footBlock = (footLeft || openBtn || footerHtml || o.emptySlots)
      ? `<div class="gt-wcard-foot" data-wcard-slot="footer"><span>${esc(footLeft)}</span>${footerHtml ? `<div class="gt-wcard-foot-custom">${footerHtml}</div>` : ''}<div>${openBtn}</div></div>`
      : '';

    return `<section class="gt-wcard is-theme-${esc(theme)}${animatedCls}" data-widget-theme="${esc(theme)}"${tabAttr}>`
      + `<div>`
      + `<div class="gt-wcard-head" data-wcard-slot="header"><div class="gt-wcard-id"><span class="gt-wcard-ic">${icSvg}</span><div class="gt-wcard-titles"><h3 class="gt-wcard-title">${esc(title)}</h3>${subtitle ? `<p class="gt-wcard-sub">${esc(subtitle)}</p>` : ''}</div></div>${actionsHtml ? `<div class="gt-wcard-acts">${actionsHtml}</div>` : ''}</div>`
      + (headerHtml ? `<div class="gt-wcard-head-slot">${headerHtml}</div>` : (o.emptySlots ? `<div class="gt-wcard-head-slot" data-wcard-slot="header-extra"></div>` : ''))
      + heroBlock
      + metricsBlock
      + ((bodyHtml || o.emptySlots) ? `<div class="gt-wcard-body" data-wcard-slot="body">${bodyHtml}</div>` : '')
      + `</div>`
      + footBlock
      + `</section>`;
  }

  function renderFunctionPanel(opts) {
    const o = (opts && typeof opts === 'object') ? opts : {};
    if (globalThis.PreloadUI && typeof globalThis.PreloadUI.functionPanel === 'function') {
      const rendered = globalThis.PreloadUI.functionPanel(o);
      return rendered && typeof rendered.s === 'string' ? rendered.s : String(rendered || '');
    }
    const addon = o.addon || null;
    const theme = normalizeTheme(o.theme || (addon && addon.theme), 'surface');
    const title = String(o.title != null ? o.title : addonTitle(addon));
    const body = o.body != null ? (typeof o.body === 'object' && typeof o.body.s === 'string' ? o.body.s : esc(o.body)) : '';
    return `<section class="gt-fn-panel is-theme-${esc(theme)}"><header class="gt-fn-panel-head"><div class="gt-fn-panel-titles"><h3 class="gt-fn-panel-title">${esc(title)}</h3></div></header><div class="gt-fn-panel-body">${body}</div></section>`;
  }

  function mountDashboard(slot, root) {
    if (!slot) return;
    const widgets = cachedList.filter(a =>
      a && a.enabled && a.status !== 'error' && !brokenAddons[a.id]
      && Array.isArray(a.slots) && a.slots.indexOf('dashboard') >= 0
      && registry[a.id] && typeof registry[a.id].renderDashboard === 'function'
    );
    if (!widgets.length) {
      slot.innerHTML = '';
      return;
    }
    slot.innerHTML = '';
    widgets.forEach((addon, idx) => {
      const def = registry[addon.id];
      const wrap = document.createElement('div');
      wrap.className = 'gt-addon-dash-card';
      wrap.setAttribute('data-addon-dash', addon.id);
      slot.appendChild(wrap);
      const runRender = async () => {
        try {
          let payload = null;
          if (typeof def.load === 'function') {
            payload = def.load.length <= 1
              ? await def.load(makeCtx(addon, null))
              : await def.load(addon, makeCtx(addon, null));
          }
          const ctx = Object.assign(makeCtx(addon, payload), { root: root });
          const out = def.renderDashboard.length <= 1
            ? def.renderDashboard(ctx)
            : def.renderDashboard(wrap, ctx);
          if (out && typeof out === 'object' && typeof out.s === 'string') {
            wrap.innerHTML = out.s;
          } else if (typeof out === 'string' && !wrap.innerHTML) {
            wrap.innerHTML = out;
          }
          animateCard(wrap, idx);
          if (typeof def.bind === 'function') {
            await def.bind(wrap, ctx);
          }
        } catch (err) {
          brokenAddons[addon.id] = (err && err.message) || String(err);
          wrap.innerHTML = `<div class="panel"><div class="panel-body"><span class="pill red">${esc(addonTitle(addon))}</span> <span class="muted">${esc(brokenAddons[addon.id])}</span></div></div>`;
        }
      };
      runRender();
    });
  }

  function mountSlot(slotName, slotEl, context) {
    if (!slotEl || !slotName) return;
    const sname = String(slotName).trim().toLowerCase();
    const matched = cachedList.filter(a =>
      a && a.enabled && a.status !== 'error' && !brokenAddons[a.id]
      && Array.isArray(a.slots) && a.slots.indexOf(sname) >= 0
      && registry[a.id] && (
        typeof registry[a.id].renderPanel === 'function'
        || typeof registry[a.id].renderSpecies === 'function'
        || typeof registry[a.id].renderSlot === 'function'
        || typeof registry[a.id].renderDashboard === 'function'
        || typeof registry[a.id].render === 'function'
      )
    );
    if (!matched.length) {
      slotEl.innerHTML = '';
      return;
    }
    slotEl.innerHTML = '';
    matched.forEach((addon, idx) => {
      const def = registry[addon.id];
      const wrap = document.createElement('div');
      wrap.className = 'gt-addon-slot-card';
      wrap.setAttribute('data-addon-slot', sname);
      wrap.setAttribute('data-addon-id', addon.id);
      slotEl.appendChild(wrap);
      const runRender = async () => {
        try {
          let payload = null;
          if (typeof def.load === 'function') {
            const ctxInit = Object.assign(makeCtx(addon, null), context || {});
            payload = def.load.length <= 1 ? await def.load(ctxInit) : await def.load(addon, ctxInit);
          }
          const ctx = Object.assign(makeCtx(addon, payload), context || {});
          let out = null;
          if (typeof def.renderPanel === 'function') {
            out = await def.renderPanel(sname, ctx, wrap);
          } else if (typeof def.renderSpecies === 'function') {
            out = def.renderSpecies.length <= 1 ? await def.renderSpecies(ctx) : await def.renderSpecies(wrap, ctx);
          } else if (typeof def.renderSlot === 'function') {
            out = await def.renderSlot(sname, ctx, wrap);
          } else if (typeof def.renderDashboard === 'function') {
            out = def.renderDashboard.length <= 1 ? def.renderDashboard(ctx) : def.renderDashboard(wrap, ctx);
          } else if (typeof def.render === 'function') {
            out = def.render(ctx);
          }
          if (out && typeof out === 'object' && typeof out.s === 'string') {
            wrap.innerHTML = out.s;
          } else if (typeof out === 'string' && !wrap.innerHTML) {
            wrap.innerHTML = out;
          }
          animateCard(wrap, idx);
          if (typeof def.bind === 'function') {
            await def.bind(wrap, ctx);
          }
        } catch (err) {
          brokenAddons[addon.id] = (err && err.message) || String(err);
          wrap.innerHTML = `<div class="panel"><div class="panel-body"><span class="pill red">${esc(addonTitle(addon))}</span> <span class="muted">${esc(brokenAddons[addon.id])}</span></div></div>`;
        }
      };
      runRender();
    });
  }

  function mountPagePanels(pageRoot, routeInfo, pageData) {
    if (!pageRoot || !routeInfo || !routeInfo.name) return;
    const pageName = String(routeInfo.name || '').trim().toLowerCase();
    if (!pageName || pageName === 'addon') return;
    const args = Array.isArray(routeInfo.args) ? routeInfo.args : [];
    const arg0 = args[0] ? String(args[0]).trim().toLowerCase() : '';
    const candidates = ['page:' + pageName];
    if (pageName !== 'dashboard' && pageName !== 'species') {
      candidates.push(pageName);
    }
    if (arg0) {
      candidates.push('page:' + pageName + '/' + arg0);
      candidates.push(pageName + ':' + arg0);
    }

    const alreadyMounted = new Set();
    pageRoot.querySelectorAll('[data-addon-dash], [data-addon-id]').forEach(el => {
      const aid = el.getAttribute('data-addon-dash') || el.getAttribute('data-addon-id');
      if (aid) alreadyMounted.add(aid);
    });

    const matched = cachedList.filter(a => {
      if (!a || !a.enabled || a.status === 'error' || brokenAddons[a.id]) return false;
      if (alreadyMounted.has(a.id)) return false;
      const slots = Array.isArray(a.slots) ? a.slots : [];
      const hitSlot = slots.find(s => candidates.indexOf(String(s || '').trim().toLowerCase()) >= 0);
      if (!hitSlot) return false;
      const def = registry[a.id];
      return !!(def && (
        typeof def.renderPanel === 'function'
        || typeof def.renderSlot === 'function'
        || typeof def.renderDashboard === 'function'
        || typeof def.render === 'function'
      ));
    });

    let host = pageRoot.querySelector('#gt-addons-page-slot');
    if (!matched.length) {
      if (host && host.getAttribute('data-fn-auto') === '1') host.remove();
      return;
    }

    if (!host) {
      host = document.createElement('section');
      host.id = 'gt-addons-page-slot';
      host.className = 'gt-fn-slots';
      host.setAttribute('data-fn-auto', '1');
      host.setAttribute('data-fn-page', pageName);
      host.setAttribute('aria-label', t('Panneaux complémentaires'));
      const headEl = pageRoot.querySelector('.page-head');
      let anchor = headEl;
      if (headEl && headEl.nextElementSibling) {
        const nextEl = headEl.nextElementSibling;
        if (nextEl.classList && nextEl.classList.contains('toolbar') && nextEl.querySelector('.tabs, .sp-quick-bar')) {
          anchor = nextEl;
        }
      }
      if (anchor && anchor.parentNode) {
        anchor.parentNode.insertBefore(host, anchor.nextSibling);
      } else {
        pageRoot.insertBefore(host, pageRoot.firstChild);
      }
    } else if (!host.classList.contains('gt-fn-slots')) {
      host.classList.add('gt-fn-slots');
    }

    host.innerHTML = '';
    matched.forEach((addon, idx) => {
      const slots = Array.isArray(addon.slots) ? addon.slots : [];
      const hitSlot = slots.find(s => candidates.indexOf(String(s || '').trim().toLowerCase()) >= 0) || candidates[0];
      const def = registry[addon.id];
      const wrap = document.createElement('div');
      wrap.className = 'gt-addon-slot-card';
      wrap.setAttribute('data-addon-slot', hitSlot);
      wrap.setAttribute('data-addon-id', addon.id);
      host.appendChild(wrap);
      const runRender = async () => {
        try {
          let payload = null;
          const ctxInit = Object.assign(makeCtx(addon, null), { root: pageRoot, page: pageName, route: routeInfo, pageData: pageData });
          if (typeof def.load === 'function') {
            payload = def.load.length <= 1 ? await def.load(ctxInit) : await def.load(addon, ctxInit);
          }
          const ctx = Object.assign(makeCtx(addon, payload), { root: pageRoot, page: pageName, route: routeInfo, pageData: pageData });
          let out = null;
          if (typeof def.renderPanel === 'function') {
            out = await def.renderPanel(hitSlot, ctx, wrap);
          } else if (typeof def.renderSlot === 'function') {
            out = await def.renderSlot(hitSlot, ctx, wrap);
          } else if (typeof def.renderDashboard === 'function') {
            out = def.renderDashboard.length <= 1 ? def.renderDashboard(ctx) : def.renderDashboard(wrap, ctx);
          } else if (typeof def.render === 'function') {
            out = def.render(ctx);
          }
          if (out && typeof out === 'object' && typeof out.s === 'string') {
            wrap.innerHTML = out.s;
          } else if (typeof out === 'string' && !wrap.innerHTML) {
            wrap.innerHTML = out;
          }
          animateCard(wrap, idx);
          if (typeof def.bind === 'function') {
            await def.bind(wrap, ctx);
          }
        } catch (err) {
          brokenAddons[addon.id] = (err && err.message) || String(err);
          wrap.innerHTML = `<div class="panel"><div class="panel-body"><span class="pill red">${esc(addonTitle(addon))}</span> <span class="muted">${esc(brokenAddons[addon.id])}</span></div></div>`;
        }
      };
      runRender();
    });
  }

  GT.addons = {
    init: refresh,
    refresh: refresh,
    register: register,
    list: list,
    get: get,
    clientError: clientError,
    call: call,
    mountDashboard: mountDashboard,
    mountSlot: mountSlot,
    mountPagePanels: mountPagePanels,
    animateCard: animateCard,
    titleOf: addonTitle,
    THEMES: WIDGET_THEMES,
    normalizeTheme: normalizeTheme,
    renderWidget: renderWidget,
    renderFunctionPanel: renderFunctionPanel,
  };

  /* Route dynamique #/addon/<addon_id> (aucun fichier cœur touché pour un nouvel addon). */
  GT.pages.addon = {
    title: (_d, addonId) => addonTitle(get(addonId) || { id: addonId }),
    async load(addonId) {
      if (!cachedList.length) await refresh();
      const meta = get(addonId);
      if (!meta) return { missing: true, addon_id: addonId };
      if (!meta.enabled || meta.status === 'error') {
        return { disabled: true, meta: meta, addon_id: addonId };
      }
      if (!registry[addonId]) await loadAddonFrontend(meta);
      const def = registry[addonId];
      let payload = null;
      if (def && typeof def.load === 'function') {
        const ctx = makeCtx(meta, null);
        payload = def.load.length <= 1 ? await def.load(ctx) : await def.load(meta, ctx);
      }
      return { meta: meta, addon_id: addonId, payload: payload, clientError: brokenAddons[addonId] || '' };
    },
    view(d, addonId) {
      if (!d || d.missing) {
        return GT.empty(t('Addon introuvable'), html`<p>${esc(addonId || '')}</p><a class="btn dark" href="#/addons">${t('Gérer les addons')}</a>`);
      }
      if (d.disabled) {
        return GT.empty(
          addonTitle(d.meta),
          html`<p>${d.meta.error ? esc(d.meta.error) : t('Cet addon est actuellement désactivé.')}</p><a class="btn primary" href="#/addons">${t('Ouvrir le gestionnaire d’addons')}</a>`
        );
      }
      if (d.clientError) {
        return GT.empty(addonTitle(d.meta), html`<p>${esc(d.clientError)}</p><a class="btn" href="#/addons">${t('Gérer les addons')}</a>`);
      }
      const def = registry[addonId];
      if (!def || (typeof def.renderPage !== 'function' && typeof def.render !== 'function')) {
        return GT.empty(
          addonTitle(d.meta),
          html`<p>${esc(d.meta.description || t('Addon actif sans vue dédiée.'))}</p><a class="btn" href="#/addons">${t('Gérer les addons')}</a>`
        );
      }
      if (typeof def.render === 'function' && typeof def.renderPage !== 'function') {
        try {
          const out = def.render(makeCtx(d.meta, d.payload));
          if (out && typeof out === 'object' && typeof out.s === 'string') return out;
          return html`<div class="gt-addon-page" data-addon-page="${addonId}"></div>`;
        } catch (err) {
          return GT.empty(addonTitle(d.meta), html`<p>${esc((err && err.message) || String(err))}</p>`);
        }
      }
      return html`<div class="gt-addon-page" data-addon-page="${addonId}"></div>`;
    },
    bind(root, d, addonId) {
      if (!d || d.missing || d.disabled || d.clientError) return;
      const def = registry[addonId];
      if (!def) return;
      const ctx = makeCtx(d.meta, d.payload);
      try {
        if (typeof def.renderPage === 'function') {
          const host = $(`[data-addon-page="${addonId}"]`, root);
          if (host) def.renderPage(host, d.payload, ctx);
        } else if (typeof def.bind === 'function') {
          def.bind(root, ctx);
        }
      } catch (err) {
        const host = $(`[data-addon-page="${addonId}"]`, root) || root;
        host.innerHTML = `<div class="panel"><div class="panel-body"><b>${esc(t('Erreur'))}</b><p class="muted">${esc((err && err.message) || String(err))}</p></div></div>`;
      }
    },
  };
})();
