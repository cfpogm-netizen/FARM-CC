/* Routeur (#/...), transitions de pages, GT.refresh / GT.rerender — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, enhanceTables, ensureTableObserver, html, nextPaint, t, tableSortState } = AC;

  /* --------------------------------------------------------------------- routeur */
  const ROUTE_ALIASES = {
    'financial-management': 'finance',
    financial_management: 'finance',
  };
  function parseRoute() {
    const h = (location.hash || '#/dashboard').replace(/^#\/?/, '').split('?')[0].split('/');
    const rawName = h[0] || 'dashboard';
    return { name: ROUTE_ALIASES[rawName] || rawName, args: h.slice(1) };
  }
  let renderToken = 0;
  let activePage = null;
  function unmountActive(main) {
    if (GT.addons && typeof GT.addons.unmountAll === 'function') {
      try { GT.addons.unmountAll(main); } catch (e) { /* non bloquant */ }
    }
    if (activePage && activePage.unmount) {
      try { activePage.unmount(main); } catch (e) { /* non bloquant */ }
    }
    activePage = null;
  }

  /* ------------------------------------------------------- chargement entre pages */
  let pageLoadSeq = 0;
  let pageLoadDelay = null;
  let pageLoadHide = null;
  function ensurePageLoading() {
    let bar = document.getElementById('gt-progress');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'gt-progress';
      bar.setAttribute('aria-hidden', 'true');
      bar.innerHTML = '<i></i>';
      document.body.appendChild(bar);
    }
    let veil = document.getElementById('gt-page-loading');
    if (!veil) {
      veil = document.createElement('div');
      veil.id = 'gt-page-loading';
      veil.className = 'gt-page-loading';
      veil.setAttribute('role', 'status');
      veil.setAttribute('aria-live', 'polite');
      veil.innerHTML = '<div class="gt-page-loading-card"><span class="gt-page-spinner" aria-hidden="true"></span><span data-gt-loading-text></span></div>';
      document.body.appendChild(veil);
    }
    return { bar: bar, veil: veil };
  }
  function pageSkeleton() {
    return '<div class="gt-skeleton-page" aria-hidden="true">'
      + '<div class="skeleton sk-head"></div>'
      + '<div class="sk-cards"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>'
      + '<div class="skeleton sk-block"></div>'
      + '</div>';
  }
  function beginPageLoad(label, quiet) {
    const seq = ++pageLoadSeq;
    const els = ensurePageLoading();
    const text = els.veil.querySelector('[data-gt-loading-text]');
    if (text) text.textContent = label || t('Chargement…');
    els.bar.classList.add('is-active');
    els.veil.classList.remove('is-visible');
    els.veil.setAttribute('aria-hidden', 'true');
    if (pageLoadDelay) { clearTimeout(pageLoadDelay); pageLoadDelay = null; }
    if (pageLoadHide) { clearTimeout(pageLoadHide); pageLoadHide = null; }
    // Voile affiché quasi immédiatement : une page qui n'est pas rendue dans la
    // même frame ne doit jamais donner l'impression que l'application est figée.
    // (140 ms pour laisser une chance aux rendus instantanés de rester invisibles.)
    pageLoadDelay = setTimeout(() => {
      if (seq !== pageLoadSeq) return;
      els.veil.classList.add('is-visible');
      els.veil.setAttribute('aria-hidden', 'false');
    }, 140);
    const started = Date.now();
    return {
      end: function () {
        if (seq !== pageLoadSeq) return;
        if (pageLoadDelay) { clearTimeout(pageLoadDelay); pageLoadDelay = null; }
        const finish = () => {
          if (seq !== pageLoadSeq) return;
          els.bar.classList.remove('is-active');
          els.veil.classList.remove('is-visible');
          els.veil.setAttribute('aria-hidden', 'true');
        };
        const elapsed = Date.now() - started;
        if (elapsed < 240) pageLoadHide = setTimeout(finish, 240 - elapsed);
        else finish();
      },
    };
  }

  async function render(keepScroll) {
    const r = GT.route = parseRoute(), page = GT.pages[r.name] || GT.pages.dashboard, main = $('#main'), token = ++renderToken;
    const scroll = keepScroll ? main.scrollTop : 0;
    // Laisse le navigateur peindre le bandeau de progression + le squelette avant
    // tout travail bloquant : sans cette frame, une page lente semblait « figée ».
    await nextPaint();
    if (token !== renderToken) return;
    const loading = beginPageLoad(keepScroll ? t('Mise à jour…') : t('Chargement…'), keepScroll);
    if (!keepScroll) {
      unmountActive(main);
      main.innerHTML = pageSkeleton();
      await nextPaint();
      if (token !== renderToken) return;
    }
    try {
      const data = await page.load(...r.args);
      if (token !== renderToken) return;
      unmountActive(main);
      GT.data = data;
      const bodyStr = page.view(data, ...r.args).s;
      const pageRoot = document.createElement('div');
      if (!keepScroll) pageRoot.className = 'page-enter';
      pageRoot.innerHTML = bodyStr;
      main.innerHTML = '';
      main.appendChild(pageRoot);
      Charts.bind(main);
      activePage = page;
      if (page.bind) page.bind(pageRoot, data, ...r.args);
      if (GT.addons && typeof GT.addons.mountPagePanels === 'function') {
        GT.addons.mountPagePanels(pageRoot, r, data);
      }
      enhanceTables(main);
      ensureTableObserver(main);
      main.scrollTop = scroll;
      if (!keepScroll) document.title = (page.title ? page.title(data, ...r.args) + ' — ' : '') + ((GT.meta && GT.meta.farm && GT.meta.farm.name) || t('Animals farm'));
    } catch (e) {
      if (token !== renderToken) return;
      unmountActive(main);
      main.innerHTML = GT.empty(t('Impossible de charger cette page'), html`<p>${e.message}</p><button class="btn dark" data-retry>${t('Réessayer')}</button>`).s;
      const b = $('[data-retry]', main); if (b) b.onclick = () => render();
    } finally {
      loading.end();
    }
    GT.updateNav();
  }
  GT.refresh = () => { GT.forgetAnimals(); return render(true); };
  GT.rerender = () => render(true);
  window.addEventListener('hashchange', () => {
    const curRoute = (location.hash || '#/dashboard').split('?')[0];
    Array.from(tableSortState.keys()).forEach(k => {
      if (!k.startsWith(curRoute + '::')) tableSortState.delete(k);
    });
    $('#dlg').open && $('#dlg').close();
    render();
  });

  Object.assign(AC, { parseRoute, unmountActive, ensurePageLoading, pageSkeleton, beginPageLoad, render });
})();
