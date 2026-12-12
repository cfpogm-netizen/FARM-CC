/* Gestion des conversations, conseils, historique et decks tactiles de l'assistant.
 * Chargé après app/core.js et avant app/assistant.js ; expose ses symboles sur globalThis.AppCommon (AC).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return;
  const { GT, fmt, html, t } = AC;

  const ASST_CONV_KEY = 'gt_asst_conversations_v1';
  const ASST_CONV_MAX = 60;
  const ASST_MSG_MAX = 300;
  const assistantState = {
    open: false, fullPage: false, messages: [], suggestions: [], busy: false, advices: [], unreadAdvices: 0,
    conversations: [], activeId: null, historyOpen: false, renamingId: null,
  };

  function assistantConversationTitle(conv) {
    return (conv && conv.title) ? conv.title : t('Nouvelle conversation');
  }

  function sortAssistantConversations(list) {
    return list.slice().sort((a, b) =>
      (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0) || (b.updatedAt || 0) - (a.updatedAt || 0));
  }

  function activeAssistantConversation() {
    return assistantState.conversations.find(c => c.id === assistantState.activeId) || null;
  }

  function sanitizeAssistantMessages(list) {
    if (!Array.isArray(list)) return [];
    return list.filter(m => m && typeof m === 'object').map(m => ({
      role: m.role === 'user' ? 'user' : 'bot',
      text: String(m.text == null ? '' : m.text),
      action: m.action || null,
      confidence: m.confidence == null ? null : m.confidence,
      data: (m.data && typeof m.data === 'object') ? m.data : {},
      resolved: !!m.resolved,
    })).slice(-ASST_MSG_MAX);
  }

  function sanitizeAssistantConversation(c, idx) {
    if (!c || typeof c !== 'object') return null;
    const rawCreated = Number(c.createdAt);
    const createdAt = Number.isFinite(rawCreated) && rawCreated > 0 ? rawCreated : Date.now();
    const rawUpdated = Number(c.updatedAt);
    const updatedAt = Number.isFinite(rawUpdated) && rawUpdated > 0 ? rawUpdated : createdAt;
    return {
      id: String(c.id || ('c' + createdAt + '_' + idx)),
      title: String(c.title || '').slice(0, 120),
      pinned: !!c.pinned,
      createdAt,
      updatedAt,
      messages: sanitizeAssistantMessages(c.messages),
      aiSession: c.aiSession ? String(c.aiSession).slice(0, 120) : '',
      aiProvider: c.aiProvider ? String(c.aiProvider).slice(0, 40) : '',
    };
  }

  function loadAssistantConversations() {
    try {
      const saved = JSON.parse(localStorage.getItem(ASST_CONV_KEY) || 'null');
      const list = saved && Array.isArray(saved.conversations) ? saved.conversations : Array.isArray(saved) ? saved : [];
      const conversations = list.map(sanitizeAssistantConversation).filter(Boolean).slice(0, ASST_CONV_MAX);
      const activeId = saved && saved.activeId && conversations.some(c => c.id === saved.activeId) ? saved.activeId : null;
      return { conversations, activeId };
    } catch (e) {
      return { conversations: [], activeId: null };
    }
  }

  function saveAssistantConversations() {
    try {
      const ordered = sortAssistantConversations(assistantState.conversations);
      const active = activeAssistantConversation();
      let list = ordered.slice(0, ASST_CONV_MAX);
      if (active && !list.includes(active)) {
        list = list.slice(0, Math.max(0, ASST_CONV_MAX - 1));
        list.push(active);
      }
      localStorage.setItem(ASST_CONV_KEY, JSON.stringify({
        activeId: assistantState.activeId,
        conversations: list,
      }));
    } catch (e) { /* stockage indisponible */ }
  }

  function createAssistantConversation() {
    const now = Date.now();
    const conv = {
      id: 'c' + now.toString(36) + Math.random().toString(36).slice(2, 7),
      title: '', pinned: false, createdAt: now, updatedAt: now, messages: [],
    };
    assistantState.conversations.unshift(conv);
    return conv;
  }

  function ensureAssistantConversation() {
    let conv = activeAssistantConversation();
    if (!conv) {
      conv = createAssistantConversation();
      conv.messages = assistantState.messages;
      assistantState.activeId = conv.id;
    }
    assistantState.messages = conv.messages;
    return conv;
  }

  function selectAssistantConversation(id) {
    const conv = assistantState.conversations.find(c => c.id === id);
    if (!conv) return;
    assistantState.activeId = conv.id;
    assistantState.messages = conv.messages;
    assistantState.renamingId = null;
    saveAssistantConversations();
  }

  function newAssistantConversation() {
    const conv = createAssistantConversation();
    assistantState.activeId = conv.id;
    assistantState.messages = conv.messages;
    assistantState.historyOpen = false;
    assistantState.renamingId = null;
    if (typeof AC.onAssistantNewConversation === 'function') {
      try { AC.onAssistantNewConversation(conv); } catch (e) { /* non bloquant */ }
    }
    saveAssistantConversations();
    return conv;
  }

  function assistantTitleFromText(text) {
    const s = String(text || '').replace(/\s+/g, ' ').trim();
    return s.length > 60 ? s.slice(0, 60).trim() + '…' : s;
  }

  function syncAssistantConversation() {
    const conv = ensureAssistantConversation();
    conv.messages = assistantState.messages;
    conv.updatedAt = Date.now();
    if (!conv.title) {
      const firstUser = assistantState.messages.find(m => m.role === 'user' && m.text);
      if (firstUser) conv.title = assistantTitleFromText(firstUser.text);
    }
    if (conv.messages.length > ASST_MSG_MAX) conv.messages.splice(0, conv.messages.length - ASST_MSG_MAX);
    saveAssistantConversations();
    return conv;
  }

  function renameAssistantConversation(id, title) {
    const conv = assistantState.conversations.find(c => c.id === id);
    if (!conv) return;
    conv.title = String(title || '').replace(/\s+/g, ' ').trim().slice(0, 120);
    assistantState.renamingId = null;
    saveAssistantConversations();
    if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
  }

  async function deleteAssistantConversation(id) {
    const conv = assistantState.conversations.find(c => c.id === id);
    if (!conv) return;
    const ok = await GT.confirm(t('Supprimer cette conversation ?'), { danger: true, ok: t('Supprimer') });
    if (!ok) return;
    if (typeof AC.onAssistantDeleteConversation === 'function') {
      try { await AC.onAssistantDeleteConversation(conv); } catch (er) {
        GT.error((er && er.message) || t('Erreur lors de l’opération'));
        return;
      }
    }
    assistantState.conversations = assistantState.conversations.filter(c => c.id !== id);
    if (assistantState.renamingId === id) assistantState.renamingId = null;
    if (assistantState.activeId === id) {
      const next = sortAssistantConversations(assistantState.conversations)[0];
      if (next) {
        assistantState.activeId = next.id;
        assistantState.messages = next.messages;
      } else {
        assistantState.activeId = null;
        assistantState.messages = [];
      }
    }
    saveAssistantConversations();
    if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
    GT.toast(t('Effacé.'), { type: 'info' });
  }

  (function restoreAssistantConversations() {
    const restored = loadAssistantConversations();
    assistantState.conversations = restored.conversations;
    assistantState.activeId = restored.activeId;
    if (!assistantState.activeId && assistantState.conversations.length) {
      assistantState.activeId = sortAssistantConversations(assistantState.conversations)[0].id;
    }
    const active = activeAssistantConversation();
    if (active) assistantState.messages = active.messages;
  })();

  function adviceKey(al) {
    if (!al) return '';
    if (al.id != null) return 'id:' + al.id;
    return [al.rule_id || al.id_rule || '', al.trigger_point || '', al.title || '', al.body || al.message || ''].join('|');
  }

  function recordAssistantAdvice(al) {
    if (!al) return;
    const item = {
      id: al.id != null ? al.id : null,
      key: adviceKey(al),
      title: al.title || t('Conseil'),
      body: al.body || al.message || '',
      severity: al.severity || 'info',
      created_at: al.created_at || '',
      ask_query: al.ask_query || '',
      cow_id: al.cow_id || null,
      navigate_to: al.navigate_to || '',
      is_read: !!al.is_read,
    };
    const idx = assistantState.advices.findIndex(x => x.key === item.key);
    if (idx >= 0) assistantState.advices[idx] = Object.assign({}, assistantState.advices[idx], item);
    else assistantState.advices.unshift(item);
    if (assistantState.advices.length > 40) assistantState.advices.length = 40;
    refreshAssistantAdviceBadge();
  }

  function refreshAssistantAdviceBadge() {
    const drawer = document.getElementById('gt-assistant-drawer');
    if (!drawer) return;
    const badge = drawer.querySelector('.gt-asst-adv-badge');
    if (!badge) return;
    const count = Math.max(Number(assistantState.unreadAdvices || 0), assistantState.advices.filter(a => !a.is_read).length);
    badge.textContent = count > 99 ? '99+' : (count ? String(count) : '');
    badge.hidden = !count;
  }

  async function openAdvicesInAssistant() {
    let items = [];
    const seen = new Set();
    const pushItem = rawItem => {
      if (!rawItem) return;
      const key = adviceKey(rawItem);
      if (seen.has(key)) return;
      seen.add(key);
      items.push({
        id: rawItem.id != null ? rawItem.id : null,
        title: rawItem.title || t('Conseils & Alertes'),
        body: rawItem.body || rawItem.message || '',
        severity: rawItem.severity || 'info',
        created_at: rawItem.created_at || '',
        ask_query: rawItem.ask_query || '',
        cow_id: rawItem.cow_id || null,
        navigate_to: rawItem.navigate_to || '',
      });
    };
    try {
      const a = await Bridge.call('alerts');
      (a && Array.isArray(a.heartbeat_alerts) ? a.heartbeat_alerts : []).forEach(pushItem);
    } catch (e) { /* non bloquant */ }
    assistantState.advices.forEach(pushItem);

    if (!items.length) {
      try {
        const poll = await Bridge.call('heartbeat_poll', true);
        (poll && Array.isArray(poll.recent) ? poll.recent : []).forEach(pushItem);
      } catch (e) { /* non bloquant */ }
    }

    if (items.length) {
      assistantState.messages.push({
        role: 'bot',
        text: t('{n} conseil(s) et alerte(s) disponible(s)', { n: items.length }),
        action: 'advices',
        confidence: null,
        data: {
          card: {
            badge: t('Conseils & Alertes'),
            title: t('Conseils et alertes de l’assistant'),
            summary: t("Cliquez sur un conseil ci-dessous pour obtenir l'analyse complète dans le chat."),
          },
          advices: items,
        },
      });
      assistantState.advices.forEach(a => { a.is_read = true; });
      assistantState.unreadAdvices = 0;
      const stack = document.getElementById('gt-hb-stack');
      if (stack) stack.innerHTML = '';
      try { await Bridge.call('mark_heartbeat_read', null); } catch (e) { /* non bloquant */ }
      GT.loadBadge();
    } else {
      assistantState.messages.push({
        role: 'bot',
        text: t('Aucun nouveau conseil ou alerte pour le moment.'),
        action: 'advices',
        confidence: null,
        data: {
          card: {
            badge: t('Conseils & Alertes'),
            title: t('Conseils et alertes de l’assistant'),
            summary: t('Aucun nouveau conseil ou alerte pour le moment.') + '\n' + t('Vous pouvez lancer une analyse complète du troupeau à tout moment.'),
          },
          quick_actions: [
            { label: t('Analyser la ferme maintenant'), kind: 'ask', target: I18N.lang === 'ar' ? 'قيّم مزرعتي' : 'évalue ma ferme', primary: true },
          ],
        },
      });
    }
    assistantState.historyOpen = false;
    syncAssistantConversation();
    if (AC.renderAssistantDrawer) AC.renderAssistantDrawer();
  }

  function assistantHistoryHTML() {
    const list = sortAssistantConversations(assistantState.conversations);
    return html`
      <div class="gt-asst-history">
        <div class="gt-asst-history-head">
          <strong>${t('Conversations')}</strong>
          <button type="button" class="btn small primary" data-asst-new>${GT.icon('plus')}<span>${t('Nouvelle conversation')}</span></button>
        </div>
        ${list.length ? html`
          <div class="gt-asst-history-list">
            ${list.map(c => {
              const renaming = assistantState.renamingId === c.id;
              const count = c.messages.length;
              return html`
                <div class="gt-asst-conv ${c.id === assistantState.activeId ? 'is-active' : ''} ${c.pinned ? 'is-pinned' : ''}">
                  ${renaming ? html`
                    <div class="gt-asst-conv-rename">
                      <input type="text" data-asst-rename-input="${c.id}" value="${c.title || ''}"
                        placeholder="${t('Nouvelle conversation')}" maxlength="120" aria-label="${t('Renommer')}">
                      <button type="button" class="btn small primary" data-asst-rename-save="${c.id}"
                        title="${t('Enregistrer')}" aria-label="${t('Enregistrer')}">${GT.icon('check')}</button>
                      <button type="button" class="btn small ghost" data-asst-rename-cancel="${c.id}"
                        title="${t('Annuler')}" aria-label="${t('Annuler')}">${GT.icon('winclose')}</button>
                    </div>
                  ` : html`
                    <button type="button" class="gt-asst-conv-main" data-asst-open-conv="${c.id}"
                      title="${t('Ouvrir la conversation')}">
                      <span class="gt-asst-conv-title">${c.pinned ? GT.icon('pin') : ''}${assistantConversationTitle(c)}</span>
                      <span class="gt-asst-conv-meta">${count ? t('{n} message(s)', { n: count }) : t('Vide')} · ${fmt.date(new Date(c.updatedAt).toISOString().slice(0, 10))}</span>
                    </button>
                    <div class="gt-asst-conv-acts">
                      <button type="button" class="${c.pinned ? 'is-on' : ''}" data-asst-pin-conv="${c.id}"
                        title="${t(c.pinned ? 'Désépingler' : 'Épingler')}" aria-label="${t(c.pinned ? 'Désépingler' : 'Épingler')}"
                        aria-pressed="${c.pinned ? 'true' : 'false'}">${GT.icon('pin')}</button>
                      <button type="button" data-asst-edit-conv="${c.id}"
                        title="${t('Renommer')}" aria-label="${t('Renommer')}">${GT.icon('edit')}</button>
                      <button type="button" data-asst-del-conv="${c.id}"
                        title="${t('Supprimer')}" aria-label="${t('Supprimer')}">${GT.icon('trash')}</button>
                    </div>
                  `}
                </div>
              `;
            })}
          </div>
        ` : html`<div class="gt-asst-history-empty">${t('Aucune conversation.')}</div>`}
      </div>`;
  }

  function bindAssistantDecks(root) {
    if (!root) return;
    if (!assistantState._deckIdx) assistantState._deckIdx = {};
    root.querySelectorAll('[data-gt-deck]').forEach(deck => {
      const deckKey = deck.dataset.gtDeck || '';
      const count = Number(deck.dataset.count || 0);
      if (count < 2) return;
      const slides = Array.from(deck.querySelectorAll('.gt-deck-slide'));
      const tabs = Array.from(deck.querySelectorAll('[data-deck-goto]'));
      const counter = deck.querySelector('[data-deck-counter]');
      const stage = deck.querySelector('.gt-deck-stage');
      let active = ((Number(deck.dataset.active || 0) % count) + count) % count;

      const applyActive = (nextIdx) => {
        active = ((nextIdx % count) + count) % count;
        assistantState._deckIdx[deckKey] = active;
        deck.dataset.active = String(active);
        slides.forEach((sl, sIdx) => {
          const rel = (sIdx - active + count) % count;
          sl.setAttribute('data-depth', String(Math.min(rel, 3)));
          sl.style.transform = '';
          sl.style.opacity = '';
          sl.classList.remove('is-dragging');
        });
        tabs.forEach(btn => {
          const targetIdx = Number(btn.dataset.deckGoto);
          const isOn = targetIdx === active;
          btn.classList.toggle('is-active', isOn);
          if (btn.getAttribute('role') === 'tab') {
            btn.setAttribute('aria-selected', isOn ? 'true' : 'false');
          }
        });
        if (counter) counter.textContent = `${active + 1} / ${count}`;
      };

      tabs.forEach(btn => {
        btn.onclick = () => applyActive(Number(btn.dataset.deckGoto));
      });
      deck.querySelectorAll('[data-deck-step]').forEach(btn => {
        btn.onclick = () => applyActive(active + Number(btn.dataset.deckStep || 1));
      });

      if (!stage) return;
      stage.addEventListener('keydown', ev => {
        const isRtl = getComputedStyle(deck).direction === 'rtl';
        if (ev.key === 'ArrowRight') {
          ev.preventDefault();
          applyActive(active + (isRtl ? -1 : 1));
        } else if (ev.key === 'ArrowLeft') {
          ev.preventDefault();
          applyActive(active + (isRtl ? 1 : -1));
        }
      });

      let startX = 0;
      let startY = 0;
      let startTime = 0;
      let dragging = false;
      let lockedVertical = false;
      let pointerId = null;

      const resetDragStyles = () => {
        slides.forEach(sl => {
          sl.classList.remove('is-dragging');
          sl.style.transform = '';
          sl.style.opacity = '';
        });
      };

      stage.addEventListener('pointerdown', ev => {
        if (ev.button && ev.button !== 0) return;
        const targetEl = ev.target && ev.target.closest ? ev.target : null;
        if (targetEl && targetEl.closest('button, a, input, select, textarea')) return;
        const tw = targetEl ? targetEl.closest('.table-wrap') : null;
        if (tw && tw.scrollWidth > tw.clientWidth + 4) return;
        startX = ev.clientX;
        startY = ev.clientY;
        startTime = Date.now();
        dragging = false;
        lockedVertical = false;
        pointerId = ev.pointerId;
      });

      stage.addEventListener('pointermove', ev => {
        if (pointerId !== ev.pointerId || lockedVertical) return;
        const dx = ev.clientX - startX;
        const dy = ev.clientY - startY;
        if (!dragging) {
          if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) {
            lockedVertical = true;
            return;
          }
          if (Math.abs(dx) < 10) return;
          dragging = true;
          try { stage.setPointerCapture(ev.pointerId); } catch (e) {}
        }
        const topSlide = slides[active];
        const nextSlide = slides[(active + 1) % count];
        const progress = Math.min(1, Math.abs(dx) / 140);
        if (topSlide) {
          topSlide.classList.add('is-dragging');
          const tilt = Math.max(-5, Math.min(5, dx * 0.025));
          topSlide.style.transform = `translate3d(${dx}px, ${-Math.abs(dx) * 0.04}px, 0) rotate(${tilt}deg)`;
          topSlide.style.opacity = String(Math.max(0.55, 1 - progress * 0.38));
        }
        if (nextSlide && nextSlide !== topSlide) {
          nextSlide.classList.add('is-dragging');
          const sc = 0.966 + progress * 0.034;
          const ty = 9 * (1 - progress);
          nextSlide.style.transform = `translate3d(0, ${ty}px, 0) scale(${sc})`;
          nextSlide.style.opacity = String(0.88 + progress * 0.12);
        }
      });

      const endDrag = ev => {
        if (pointerId !== ev.pointerId) return;
        const dx = ev.clientX - startX;
        const dt = Date.now() - startTime;
        const wasDragging = dragging;
        pointerId = null;
        dragging = false;
        lockedVertical = false;
        try { stage.releasePointerCapture(ev.pointerId); } catch (e) {}
        if (!wasDragging) return;

        const isFastFlick = Math.abs(dx) >= 26 && dt < 240;
        if (Math.abs(dx) >= 44 || isFastFlick) {
          if (count === 2) {
            applyActive((active + 1) % count);
          } else {
            const isRtl = getComputedStyle(deck).direction === 'rtl';
            const step = dx < 0 ? (isRtl ? -1 : 1) : (isRtl ? 1 : -1);
            applyActive(active + step);
          }
        } else {
          resetDragStyles();
        }
      };

      stage.addEventListener('pointerup', endDrag);
      stage.addEventListener('pointercancel', endDrag);
    });
  }

  Object.assign(AC, {
    ASST_CONV_KEY,
    ASST_CONV_MAX,
    ASST_MSG_MAX,
    assistantState,
    assistantConversationTitle,
    sortAssistantConversations,
    activeAssistantConversation,
    sanitizeAssistantMessages,
    sanitizeAssistantConversation,
    loadAssistantConversations,
    saveAssistantConversations,
    createAssistantConversation,
    ensureAssistantConversation,
    selectAssistantConversation,
    newAssistantConversation,
    assistantTitleFromText,
    syncAssistantConversation,
    renameAssistantConversation,
    deleteAssistantConversation,
    adviceKey,
    recordAssistantAdvice,
    refreshAssistantAdviceBadge,
    openAdvicesInAssistant,
    assistantHistoryHTML,
    bindAssistantDecks,
  });
})();
