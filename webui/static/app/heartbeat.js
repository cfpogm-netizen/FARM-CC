/* Phase 2 : heartbeat & interventions + GT.setLanguage — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, adviceKey, assistantState, html, recordAssistantAdvice, refreshAssistantAdviceBadge, render, renderAssistantDrawer, t } = AC;

  /* ---------------------------------------------- Phase 2 : Heartbeat & Interventions */
  const seenHeartbeatIds = new Set();
  let hbTimer = null;

  function ensureHeartbeatStack() {
    let st = document.getElementById('gt-hb-stack');
    if (st) return st;
    st = document.createElement('div');
    st.id = 'gt-hb-stack';
    st.className = 'gt-hb-stack';
    document.body.appendChild(st);
    return st;
  }

  GT.openHeartbeatAlert = async function (al) {
    if (!al) return;
    try {
      if (al.id) await Bridge.call('mark_heartbeat_read', al.id);
    } catch (e) { /* non bloquant */ }
    GT.loadBadge();
    if (al.cow_id) {
      location.hash = '#/animal/cow/' + al.cow_id;
    } else if (al.navigate_to) {
      location.hash = al.navigate_to;
    }
    if (al.ask_query) {
      await GT.askAssistant(al.ask_query);
    }
  };

  function showHeartbeatToast(al, opts) {
    if (!al) return;
    recordAssistantAdvice(al);
    const stack = ensureHeartbeatStack();
    stack.setAttribute('dir', I18N.lang === 'ar' ? 'rtl' : 'ltr');
    const key = adviceKey(al);
    const existing = Array.from(stack.children).find(el => el.dataset && el.dataset.advKey === key);
    if (existing) return;
    const card = document.createElement('div');
    card.dataset.advKey = key;
    const sev = al.severity === 'critical' ? 'sev-critical' : al.severity === 'warning' ? 'sev-warning' : '';
    card.className = 'gt-hb-toast ' + sev;
    card.innerHTML = html`
      <div class="gt-hb-toast-head">
        <strong>${al.title || t('Alerte scientifique')}</strong>
        <button type="button" class="btn small ghost" data-hb-dismiss aria-label="${t('Fermer')}">✕</button>
      </div>
      <div class="gt-hb-toast-body">${al.body || al.message || ''}</div>
      <div class="gt-hb-toast-acts">
        ${al.ask_query ? html`<button type="button" class="btn small primary" data-hb-inspect>${t("Inspecter avec l'assistant")}</button>` : ''}
        ${al.cow_id ? html`<button type="button" class="btn small" data-hb-cow>${t('Voir la fiche')}</button>` : (al.navigate_to ? html`<button type="button" class="btn small" data-hb-nav>${t('Ouvrir')}</button>` : '')}
      </div>`.s;
    const dismiss = async () => {
      card.remove();
      if (al.id) {
        try { await Bridge.call('mark_heartbeat_read', al.id); GT.loadBadge(); } catch (e) { /* ignoré */ }
      }
    };
    const btnClose = $('[data-hb-dismiss]', card);
    if (btnClose) btnClose.onclick = dismiss;
    const btnInspect = $('[data-hb-inspect]', card);
    if (btnInspect) btnInspect.onclick = async () => {
      card.remove();
      await GT.openHeartbeatAlert(al);
    };
    const btnCow = $('[data-hb-cow]', card);
    if (btnCow) btnCow.onclick = async () => {
      card.remove();
      if (al.id) { try { await Bridge.call('mark_heartbeat_read', al.id); GT.loadBadge(); } catch (e) { /* ignoré */ } }
      location.hash = '#/animal/cow/' + al.cow_id;
    };
    const btnNav = $('[data-hb-nav]', card);
    if (btnNav) btnNav.onclick = async () => {
      card.remove();
      if (al.id) { try { await Bridge.call('mark_heartbeat_read', al.id); GT.loadBadge(); } catch (e) { /* ignoré */ } }
      location.hash = al.navigate_to;
    };
    stack.appendChild(card);
    if (opts && opts.ttl) {
      setTimeout(() => { if (card.parentNode) card.remove(); }, opts.ttl);
    }
  }

  GT.pollHeartbeat = async function (force) {
    if (GT.meta && GT.meta.assistant_enabled === false) return null;
    try {
      const res = await Bridge.call('heartbeat_poll', !!force);
      const recent = (res && res.recent) || [];
      recent.forEach(al => recordAssistantAdvice(al));
      if (res && typeof res.unread === 'number') {
        assistantState.unreadAdvices = res.unread;
        refreshAssistantAdviceBadge();
      }
      const added = (res && res.new_alerts) || [];
      added.forEach(al => {
        const key = al.id != null ? 'id:' + al.id : (al.rule_id + ':' + (al.subject_key || ''));
        if (seenHeartbeatIds.has(key)) return;
        seenHeartbeatIds.add(key);
        showHeartbeatToast(al);
      });
      GT.loadBadge();
      if (added.length && GT.route && GT.route.name === 'alerts') GT.rerender();
      return res;
    } catch (e) {
      return null;
    }
  };

  GT.runInterventions = async function (triggerPoint, metrics, containerEl) {
    if (GT.meta && GT.meta.assistant_enabled === false) return [];
    let items = [];
    try {
      items = await Bridge.call('evaluate_interventions', triggerPoint, metrics || {});
    } catch (e) {
      return [];
    }
    if (!Array.isArray(items) || !items.length) {
      if (containerEl) containerEl.innerHTML = '';
      return [];
    }
    items.forEach(it => recordAssistantAdvice({
      rule_id: it.id,
      trigger_point: it.trigger_point,
      title: t(it.mode === 'chat_prompt' ? 'Alerte assistant' : 'Recommandation'),
      body: it.message,
      severity: it.severity || 'warning',
      ask_query: it.ask_query,
      navigate_to: it.navigate_to,
      is_read: false,
    }));
    const banners = items.filter(x => x.mode === 'inline_banner');
    const prompts = items.filter(x => x.mode === 'chat_prompt');
    if (containerEl) {
      containerEl.innerHTML = html`${banners.concat(prompts).map((it, idx) => html`
        <div class="gt-intv-band ${it.severity === 'critical' ? 'sev-critical' : it.severity === 'info' ? 'sev-info' : ''}" data-intv-idx="${idx}">
          <div class="gt-intv-copy">
            <b>${t(it.mode === 'chat_prompt' ? 'Alerte assistant' : 'Recommandation')}</b>
            <span>${it.message}</span>
          </div>
          <div class="gt-intv-acts">
            ${it.ask_query ? html`<button type="button" class="btn small primary" data-intv-ask="${idx}">${t("Demander à l'assistant")}</button>` : ''}
            <button type="button" class="btn small ghost" data-intv-close="${idx}" aria-label="${t('Fermer')}">✕</button>
          </div>
        </div>`)}`.s;
      const shownList = banners.concat(prompts);
      containerEl.querySelectorAll('[data-intv-ask]').forEach(b => {
        b.onclick = () => {
          const it = shownList[+b.dataset.intvAsk];
          if (it && it.ask_query) GT.askAssistant(it.ask_query);
        };
      });
      containerEl.querySelectorAll('[data-intv-close]').forEach(b => {
        b.onclick = () => {
          const band = b.closest('.gt-intv-band');
          if (band) band.remove();
        };
      });
    } else if (prompts.length) {
      prompts.forEach(it => showHeartbeatToast({
        rule_id: it.id,
        trigger_point: it.trigger_point,
        title: t('Intervention recommandée'),
        body: it.message,
        severity: it.severity || 'warning',
        ask_query: it.ask_query,
        navigate_to: it.navigate_to,
      }));
    }
    return items;
  };

  GT.setLanguage = async function (lang) {
    try { await Bridge.call('set_language', lang); } catch (e) { /* non bloquant */ }
    I18N.setLang(lang); GT.buildNav(); GT.buildTitlebar(); GT.loadBadge(); GT.reportTitlebar();
    if (assistantState.open) {
      try {
        const res = await Bridge.call('assistant_suggestions');
        if (res && Array.isArray(res.suggestions)) assistantState.suggestions = res.suggestions;
      } catch (e) { /* ignoré */ }
      renderAssistantDrawer();
    }
    render();
  };


  Object.assign(AC, { seenHeartbeatIds, ensureHeartbeatStack, showHeartbeatToast });
  Object.defineProperty(AC, 'hbTimer', { get() { return hbTimer; }, set(v) { hbTimer = v; }, configurable: true });

})();
