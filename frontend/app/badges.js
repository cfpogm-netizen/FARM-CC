/* Badges de notification, recherche, surveillance de la barre de titre — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, $$, GT, KIND, currentNavTarget, esc, t } = AC;

  let reportTimer = null;
  const scheduleReport = () => { if (!GT.host) return; clearTimeout(reportTimer); reportTimer = setTimeout(GT.reportTitlebar, 60); };
  function observeTitlebar() {
    if (!GT.host || GT._tbObserved) return;
    GT._tbObserved = true;
    window.addEventListener('resize', scheduleReport);
    if (window.ResizeObserver) new ResizeObserver(scheduleReport).observe($('#titlebar'));
  }

  GT.updateNav = function (opts) {
    const target = currentNavTarget();
    $$('#nav [data-nav]').forEach(b => {
      const active = b.dataset.nav === target;
      if (active) {
        b.setAttribute('aria-current', 'page');
        // Pas d'auto-expansion de la page active pendant la phase de démarrage
        // (GT.navStartCollapsed) : les sections du menu restent fermées.
        if (!(opts && opts.skipAutoExpand) && !GT.navStartCollapsed) {
          const grp = b.closest('.nav-group');
          if (grp && grp.classList.contains('is-collapsed')) {
            GT.toggleNavSection(grp.dataset.section, true);
          }
          const sub = b.closest('.nav-subgroup');
          if (sub && sub.classList.contains('is-collapsed') && GT.toggleNavSubgroup) {
            GT.toggleNavSubgroup(sub.dataset.subgroup, true);
          }
        }
      } else {
        b.removeAttribute('aria-current');
      }
    });
  };
  GT.paintBadge = function () {
    const nav = $('#nav-alerts');
    if (nav) { const old = $('.nav-badge', nav); if (old) old.remove(); if (GT.badge) nav.insertAdjacentHTML('beforeend', `<span class="nav-badge">${GT.badge}</span>`); }
    const bell = $('#tb-alerts');
    if (bell) { const badge = $('.tb-badge', bell); if (badge) { badge.textContent = GT.badge || ''; badge.hidden = !GT.badge; } }
  };
  GT.loadBadge = async function () {
    try {
      const a = await Bridge.call('alerts');
      const n = (typeof a.badge_count === 'number')
        ? a.badge_count
        : (a.groups.reduce((s, g) => s + g.animals.length, 0) + a.tasks.filter(x => x.overdue).length + a.withdrawals.length + (a.unread_heartbeat || 0));
      if (typeof a.unread_heartbeat === 'number') {
        AC.assistantState.unreadAdvices = a.unread_heartbeat;
        AC.refreshAssistantAdviceBadge();
      }
      if (n !== GT.badge) { GT.badge = n; GT.paintBadge(); }
    } catch (e) { /* le badge est facultatif */ }
  };

  /* Surveillance globale des notifications : alerte animée quand une tâche
     (ex. collecte du lait par un worker) arrive, quel que soit l'écran affiché. */
  GT._notifSeenId = 0;
  GT.watchNotifications = async function () {
    try {
      const a = await Bridge.call('alerts');
      const list = (a && a.notifications) || [];
      if (!list.length) { return; }
      const newest = list[0];                       // trié par date de réception décroissante
      const nid = newest.id || 0;
      if (!GT._notifSeenId) { GT._notifSeenId = nid; return; }  // amorçage : ne pas rejouer l'historique
      if (nid <= GT._notifSeenId) { return; }
      GT._notifSeenId = nid;
      const cat = String(newest.category || '').toLowerCase();
      const text = (newest.title || '') + ' ' + (newest.message || '');
      const isMilk = cat === 'milk' || cat === 'collecte' || /milk|la collect|collecte| جمع|حليب/i.test(text);
      const isTask = isMilk || cat === 'task' || /tâche|مهمة|خاصة/i.test(text);
      if (isTask) {
        GT.toast(`${newest.title || t('Collecte du lait')} — ${newest.message || ''}`, { type: 'success', close: true, timer: 7000 });
      }
      GT.loadBadge();
    } catch (e) { /* best-effort */ }
  };

  function bindSearch() {
    const input = $('#gsearch'), box = $('.results');
    if (!input || !box) return;
    let timer = null;
    const close = () => { box.hidden = true; box.innerHTML = ''; scheduleReport(); };
    input.addEventListener('input', () => {
      clearTimeout(timer);
      timer = setTimeout(async () => {
        const q = input.value.trim(); if (!q) return close();
        try {
          const hits = await Bridge.call('search', q);
          box.innerHTML = hits.length ? hits.map(h => `<button data-go="#/animal/${h.kind}/${h.id}"><span class="tag sm p-${h.phase}" style="pointer-events:none">${esc(h.number)}</span><span>${esc(t(KIND[h.kind]))}</span></button>`).join('')
            : `<div class="empty">${esc(t('Aucun animal avec ce numéro'))}</div>`;
          box.hidden = false;
          scheduleReport();
        } catch (e) { close(); }
      }, 120);
    });
    input.addEventListener('keydown', e => {
      if (e.key === 'Escape') { input.value = ''; close(); input.blur(); }
      if (e.key === 'Enter') { const b = $('button', box); if (b) b.click(); }
    });
    if (GT._searchGlobal) return;
    GT._searchGlobal = true;
    document.addEventListener('keydown', e => { if (e.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); const f = $('#gsearch'); if (f) f.focus(); } });
    document.addEventListener('click', e => {
      if (e.target.closest('.tb-search')) return;
      let changed = false;
      $$('.results').forEach(b => { if (!b.hidden) { b.hidden = true; b.innerHTML = ''; changed = true; } });
      if (changed) scheduleReport();
    });
  }


  Object.assign(AC, { scheduleReport, observeTitlebar, bindSearch });
})();
