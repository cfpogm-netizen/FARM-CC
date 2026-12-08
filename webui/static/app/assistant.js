/* Assistant hors ligne : conversations, conseils, drawer, effets — extrait de app.js (comportement inchangé).
 * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre
 * de définition d'origine (app/core.js en premier).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, esc, fmt, html, raw, t } = AC;

  /* ------------------------------------------------------ Assistant hors ligne
   * AGENT / DEVELOPER GUIDE — UI CONTRACT FOR ASSISTANT QUICK ACTIONS:
   *   1. Knowledge & templates live in /asstant/bot_knowledge.json (auto-reloaded on mtime).
   *   2. Action handlers live in /asstant/farm_actions.py and return `(reply, data)`.
   *   3. Optional rich keys inside `res.data` rendered automatically here:
   *      - `data.chart`        : `{kind:'line'|'bars', title, subtitle, unit, color|colors, points|items}`
   *      - `data.print_doc`    : `{title, subtitle, body_html, chart?, landscape}` (replaces `{CHART_SVG}`)
   *      - `data.auto_print`   : `true` opens GT.printDoc preview immediately after reply
   *      - `data.quick_actions`: `[{label, kind:'print'|'nav'|'qr'|'ask'|'backup', target, primary?}]`
   *      - `data.navigate`     : `{kind:'hash'|'qr', target}` executes immediate navigation
   *      - `data.requires_confirmation`: `true` renders Yes/No confirm buttons
   * ------------------------------------------------------------------------ */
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

  /* Persiste la conversation active : titre automatique au premier message,
   * date de mise à jour et plafonnement de l'historique. */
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
    renderAssistantDrawer();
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
    renderAssistantDrawer();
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
    renderAssistantDrawer();
  }

  function ensureAssistantDrawer() {
    let drawer = document.getElementById('gt-assistant-drawer');
    if (drawer) return drawer;
    drawer = document.createElement('aside');
    drawer.id = 'gt-assistant-drawer';
    drawer.className = 'gt-asst';
    drawer.hidden = true;
    drawer.setAttribute('aria-label', t('Assistant de ferme'));
    document.body.appendChild(drawer);
    return drawer;
  }

  function buildAssistantChartHTML(spec, opts) {
    if (!spec || !window.Charts) return '';
    const o = opts || {};
    const unit = spec.unit || 'L';
    if (spec.kind === 'line' && Array.isArray(spec.points) && spec.points.length) {
      const pts = spec.points.map((p, idx) => ({
        x: idx,
        y: Number(p.value || 0),
        tip: `<b>${esc(p.day || p.label || '')}</b><br>${fmt.num(p.value, 1)} ${esc(unit)}`,
      }));
      const xLabels = [];
      const n = spec.points.length;
      if (n === 1) {
        xLabels.push({ x: 0, label: String(spec.points[0].label || '') });
      } else {
        const step = Math.max(1, Math.floor((n - 1) / 3));
        for (let i = 0; i < n; i += step) {
          xLabels.push({ x: i, label: String(spec.points[i].label || '') });
        }
        if (xLabels[xLabels.length - 1].x !== n - 1) {
          xLabels.push({ x: n - 1, label: String(spec.points[n - 1].label || '') });
        }
      }
      return Charts.line({
        w: o.w || 540,
        height: o.height || 170,
        color: spec.color || '#2c74a7',
        area: true,
        markers: n <= 20,
        points: pts,
        xLabels,
        label: spec.title || '',
      });
    }
    if (spec.kind === 'bars' && Array.isArray(spec.items) && spec.items.length) {
      return Charts.bars({
        w: o.w || 460,
        height: o.height || 175,
        mode: spec.mode || 'stacked',
        seriesLabels: spec.seriesLabels || null,
        colors: spec.colors || ['#4c9a3a'],
        items: spec.items,
        label: spec.title || '',
      });
    }
    return '';
  }

  function closeFsViewer() {
    const ov = document.getElementById('gt-fs-overlay');
    if (ov) {
      document.removeEventListener('keydown', ov._fsKey);
      ov.remove();
    }
  }

  function openFsViewer(kind, payload) {
    closeFsViewer();
    const isChart = kind === 'chart';
    const title = isChart
      ? String((payload && payload.title) || t('Graphique'))
      : String((payload && payload.title) || t('Tableau'));
    const ov = document.createElement('div');
    ov.id = 'gt-fs-overlay';
    ov.className = 'gt-fs-overlay';
    ov.setAttribute('dir', I18N.lang === 'ar' ? 'rtl' : 'ltr');
    ov.innerHTML = html`
      <div class="gt-fs-head">
        <span class="gt-fs-title">${title}</span>
        <button type="button" class="gt-fs-btn" data-fs-rotate aria-label="${t('Pivoter')}" title="${t('Pivoter')}">
          <svg viewBox="0 0 24 24"><path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/></svg>
        </button>
        <button type="button" class="gt-fs-btn" data-fs-close aria-label="${t('Fermer')}" title="${t('Fermer')}">
          <svg viewBox="0 0 24 24"><path d="M18 6 6 18M6 6l12 12"/></svg>
        </button>
      </div>
      <div class="gt-fs-stage"><div class="gt-fs-content"></div></div>`;
    document.body.appendChild(ov);
    const body = ov.querySelector('.gt-fs-content');
    if (isChart) {
      body.innerHTML = buildAssistantChartHTML(payload, { w: 800, height: 440 }) || html`<div class="empty-state muted">${t('Aucun graphique')}</div>`;
      if (window.Charts && Charts.bind) Charts.bind(body);
    } else if (payload && payload.rows) {
      const tbl = payload;
      body.innerHTML = html`
        <div class="gt-asst-table">
          ${tbl.title ? html`<div class="gt-asst-table-title">${tbl.title}</div>` : ''}
          <div class="table-wrap"><table class="t">
            <thead><tr>${(tbl.columns || []).map(col => html`<th>${col}</th>`)}</tr></thead>
            <tbody>${(tbl.rows && tbl.rows.length)
              ? tbl.rows.map(row => html`<tr class="static">${(row || []).map(cell => html`<td>${cell == null ? '—' : cell}</td>`)}</tr>`)
              : html`<tr class="static"><td colspan="${Math.max(1, (tbl.columns || []).length)}">—</td></tr>`}</tbody>
          </table></div>
        </div>`;
    } else {
      body.innerHTML = html`<div class="empty-state muted">${t('Aucun contenu')}</div>`;
    }
    ov.addEventListener('click', ev => {
      if (ev.target === ov || (ev.target.closest && ev.target.closest('[data-fs-close]'))) closeFsViewer();
      else if (ev.target.closest && ev.target.closest('[data-fs-rotate]')) body.classList.toggle('is-rotated');
    });
    ov._fsKey = ev => { if (ev.key === 'Escape') closeFsViewer(); };
    document.addEventListener('keydown', ov._fsKey);
  }

  function openAssistantPrintDoc(printDoc) {
    if (!printDoc || !GT.printDoc) return;
    let bodyHTML = String(printDoc.body_html || '');
    if (bodyHTML.indexOf('{CHART_SVG}') !== -1) {
      const chartHTML = printDoc.chart ? buildAssistantChartHTML(printDoc.chart, { w: 720, height: 220 }) : '';
      bodyHTML = bodyHTML.replace(/\{CHART_SVG\}/g, chartHTML ? `<div class="section">${chartHTML}</div>` : '');
    }
    return GT.printDoc(printDoc.title || '', printDoc.subtitle || '', bodyHTML, !!printDoc.landscape);
  }

  function executeAssistantQuickAction(kind, target, msgIndex, qaObj) {
    if (kind === 'save_health_note') {
      const msg = assistantState.messages[msgIndex];
      if (!msg || msg.noteSaved || msg.noteSaving) return;
      const payload = (qaObj && qaObj.params) || (msg.data && msg.data.health_note_payload) || {};
      msg.noteSaving = true;
      renderAssistantDrawer();
      Bridge.call('save_assistant_health_note', payload)
        .then(() => {
          msg.noteSaving = false;
          msg.noteSaved = true;
          saveAssistantConversations();
          renderAssistantDrawer();
          GT.toast(t('Note d’observation sanitaire enregistrée.'));
        })
        .catch(er => {
          msg.noteSaving = false;
          renderAssistantDrawer();
          GT.error((er && er.message) || t('Erreur lors de l’opération'));
        });
      return;
    }
    if (kind === 'print') {
      const msg = assistantState.messages[msgIndex];
      const pd = msg && msg.data && msg.data.print_doc;
      if (pd) openAssistantPrintDoc(pd);
      return;
    }
    if (kind === 'nav' && target) {
      location.hash = target;
      if (assistantState.fullPage) {
        assistantState.fullPage = false;
        renderAssistantDrawer();
      } else if (window.innerWidth < 840) {
        GT.toggleAssistant(false);
      }
      return;
    }
    if (kind === 'qr') {
      if (window.EarTagQR && EarTagQR.openScanner) EarTagQR.openScanner();
      return;
    }
    if (kind === 'ask' && target) {
      sendAssistantMessage(target);
      return;
    }
    if (kind === 'backup') {
      GT.saveBackup({ toastOnly: true })
        .catch(er => GT.error((er && er.message) || t('Erreur lors de l’opération')));
    }
  }

  function applyAssistantEffects(res) {
    const data = (res && res.data) || {};
    if (data.navigate && data.navigate.kind === 'hash' && data.navigate.target) {
      location.hash = data.navigate.target;
      if (assistantState.fullPage) {
        assistantState.fullPage = false;
        renderAssistantDrawer();
      } else if (window.innerWidth < 840) {
        GT.toggleAssistant(false);
      }
    } else if (data.navigate && data.navigate.kind === 'qr') {
      if (window.EarTagQR && EarTagQR.openScanner) EarTagQR.openScanner();
    }
    if (data.auto_print && data.print_doc) {
      setTimeout(() => openAssistantPrintDoc(data.print_doc), 80);
    }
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

  function renderAssistantDrawer() {
    const drawer = ensureAssistantDrawer();
    const dir = I18N.lang === 'ar' ? 'rtl' : 'ltr';
    drawer.setAttribute('dir', dir);
    drawer.setAttribute('lang', I18N.lang);
    drawer.classList.toggle('is-page', !!assistantState.fullPage);
    const advCount = Math.max(Number(assistantState.unreadAdvices || 0), assistantState.advices.filter(a => !a.is_read).length);
    const msgs = assistantState.messages.length ? assistantState.messages : [{
      role: 'bot',
      text: t('Posez une question sur la production de lait, le coût des aliments, le rapport du troupeau ou un réglage.'),
      action: 'ready',
      confidence: null,
      data: {},
    }];
    const chartDims = assistantState.fullPage ? { w: 860, height: 260 } : {};
    const isNewConversation = !assistantState.messages.length;
    drawer.innerHTML = html`
      <div class="gt-asst-head">
        <div class="gt-asst-head-tools">
          <button type="button" class="btn small ghost gt-asst-icon-btn ${assistantState.historyOpen ? 'is-active' : ''}" data-asst-history
            title="${t('Historique des conversations')}"
            aria-label="${t('Historique des conversations')}"
            aria-pressed="${assistantState.historyOpen ? 'true' : 'false'}">${GT.icon('history')}</button>
          <button type="button" class="btn small ghost gt-asst-icon-btn" data-asst-new
            title="${t('Nouvelle conversation')}"
            aria-label="${t('Nouvelle conversation')}">${GT.icon('plus')}</button>
          <button type="button" class="btn small ghost gt-asst-icon-btn ${assistantState.fullPage ? 'is-active' : ''}" data-asst-zoom
            title="${t(assistantState.fullPage ? 'Réduire la vue' : 'Agrandir en pleine page')}"
            aria-label="${t(assistantState.fullPage ? 'Réduire la vue' : 'Agrandir en pleine page')}"
            aria-pressed="${assistantState.fullPage ? 'true' : 'false'}">${GT.icon(assistantState.fullPage ? 'compress' : 'expand')}</button>
          <button type="button" class="btn small ghost gt-asst-icon-btn" data-asst-advices
            title="${t('Conseils et alertes de l’assistant')}"
            aria-label="${t('Conseils et alertes de l’assistant')}">${GT.icon('alerts')}<span class="gt-asst-adv-badge" ${advCount ? raw('') : raw('hidden')}>${advCount > 99 ? '99+' : (advCount || '')}</span></button>
        </div>
        <div class="gt-asst-head-acts">
          <button type="button" class="btn small ghost" data-asst-clear title="${t('Effacer la conversation')}">${t('Effacer')}</button>
          <button type="button" class="btn small ghost" data-asst-close aria-label="${t('Fermer')}">✕</button>
        </div>
      </div>
      ${assistantState.historyOpen ? assistantHistoryHTML() : html`
      ${isNewConversation && (assistantState.suggestions || []).length ? html`
      <div class="gt-asst-chips">
        ${(assistantState.suggestions || []).map(s => html`<button type="button" class="gt-asst-chip" data-asst-chip="${s}">${s}</button>`)}
      </div>` : ''}
      <div class="gt-asst-log" id="gt-asst-log">
        ${msgs.map((m, idx) => {
          const card = (m.role === 'bot' && m.data && m.data.card) ? m.data.card : null;
          const cardFields = (card && Array.isArray(card.fields)) ? card.fields : [];
          const cardSteps = (card && Array.isArray(card.steps)) ? card.steps : [];
          const chartHTML = (m.role === 'bot' && m.data && m.data.chart) ? buildAssistantChartHTML(m.data.chart, chartDims) : '';
          const tables = (m.role === 'bot' && m.data && Array.isArray(m.data.tables)) ? m.data.tables : [];
          const advices = (m.role === 'bot' && m.data && Array.isArray(m.data.advices)) ? m.data.advices : [];
          const qas = (m.role === 'bot' && m.data && Array.isArray(m.data.quick_actions)) ? m.data.quick_actions : [];
          const msgLang = m.data && m.data.lang;
          const msgDir = msgLang === 'ar' ? 'rtl' : ((msgLang === 'fr' || msgLang === 'en') ? 'ltr' : 'auto');
          const deckLabels = {
            card: msgLang === 'ar' ? 'الملخص' : 'Résumé',
            advices: msgLang === 'ar' ? 'التنبيهات' : 'Conseils',
            chart: msgLang === 'ar' ? 'المخطط' : 'Graphique',
            table: msgLang === 'ar' ? 'الجدول' : 'Tableau',
            swipeHint: msgLang === 'ar' ? 'اسحب للتبديل ↔' : 'Glisser pour changer ↔',
            prev: msgLang === 'ar' ? 'السابق' : 'Précédent',
            next: msgLang === 'ar' ? 'التالي' : 'Suivant',
          };
          const hr = (m.role === 'bot' && m.data && m.data.health_report) ? m.data.health_report : null;
          const hrCauses = (hr && Array.isArray(hr.possible_causes)) ? hr.possible_causes : [];
          const hrRisk = (hr && hr.herd_risk) ? hr.herd_risk : null;
          const hrSteps = (hr && Array.isArray(hr.immediate_steps)) ? hr.immediate_steps : [];
          const hrMeds = (hr && Array.isArray(hr.available_meds)) ? hr.available_meds : [];
          const hrVet = (hr && hr.vet_note) ? hr.vet_note : null;
          const hrLabels = {
            causes: msgLang === 'ar' ? 'الأسباب المحتملة (مرتبة)' : (msgLang === 'fr' ? 'Causes possibles (classées)' : 'Possible Causes (Ranked)'),
            risk: msgLang === 'ar' ? 'خطر الحظيرة / القطيع' : (msgLang === 'fr' ? 'Risque enclos / troupeau' : 'Enclosure / Herd Risk'),
            steps: msgLang === 'ar' ? 'الخطوات الفورية' : (msgLang === 'fr' ? 'Actions immédiates' : 'Immediate Next Steps'),
            meds: msgLang === 'ar' ? 'المتوفر في المستودع' : (msgLang === 'fr' ? 'Stock pharmacie' : 'Warehouse Stock'),
            vet: msgLang === 'ar' ? 'ملاحظة بيطرية وعلامات الخطر' : (msgLang === 'fr' ? 'Note vétérinaire & signes d’alerte' : 'Veterinary Note & Red Flags'),
          };
          const resultCards = [];
          if (card) {
            resultCards.push({
              icon: 'dashboard',
              label: String(card.badge || card.title || deckLabels.card).slice(0, 24),
              node: html`
                <div class="gt-asst-card">
                  ${card.badge ? html`<div class="gt-asst-card-badge">${card.badge}</div>` : ''}
                  ${card.title ? html`<div class="gt-asst-card-title">${card.title}</div>` : ''}
                  ${card.subtitle ? html`<div class="gt-asst-card-sub">${card.subtitle}</div>` : ''}
                  ${card.summary ? html`<div class="gt-asst-card-sum">${card.summary}</div>` : ''}
                  ${cardFields.length ? html`
                    <div class="gt-asst-card-fields">
                      ${cardFields.map(f => html`
                        <div class="gt-asst-card-field">
                          <span>${f.label || ''}</span>
                          <strong>${f.value || ''}</strong>
                        </div>
                      `)}
                    </div>
                  ` : ''}
                  ${hr ? html`
                    <div class="gt-asst-hr">
                      ${hrCauses.length ? html`
                        <div class="gt-asst-hr-sec">
                          <div class="gt-asst-hr-h">${hrLabels.causes}</div>
                          <div class="gt-asst-hr-causes">
                            ${hrCauses.map(c => html`
                              <div class="gt-asst-hr-cause">
                                <div class="gt-asst-hr-cause-top">
                                  <strong>${c.rank ? `${c.rank}. ` : ''}${c.name || ''}</strong>
                                  <span class="gt-asst-hr-cause-meta">${[c.likelihood, c.urgency_label].filter(Boolean).join(' · ')}</span>
                                </div>
                                ${c.reason ? html`<div class="gt-asst-hr-cause-reason">${c.reason}</div>` : ''}
                              </div>
                            `)}
                          </div>
                        </div>
                      ` : ''}
                      ${hrRisk && hrRisk.summary ? html`
                        <div class="gt-asst-hr-sec">
                          <div class="gt-asst-hr-h">${hrLabels.risk}</div>
                          <div class="gt-asst-hr-risk ${hrRisk.level === 'high' ? 'is-high' : (hrRisk.level === 'medium' ? 'is-medium' : '')}">${hrRisk.summary}</div>
                        </div>
                      ` : ''}
                      ${hrSteps.length || hrMeds.length ? html`
                        <div class="gt-asst-hr-sec">
                          <div class="gt-asst-hr-h">${hrLabels.steps}</div>
                          ${hrSteps.length ? html`
                            <ol class="gt-asst-card-steps">
                              ${hrSteps.map(step => html`<li>${step}</li>`)}
                            </ol>
                          ` : ''}
                          ${hrMeds.length ? html`
                            <div class="gt-asst-hr-meds" title="${hrLabels.meds}">
                              ${hrMeds.map(med => html`<span class="gt-asst-hr-med">${med.name || ''}${med.quantity != null ? ` (${med.quantity} ${med.unit || ''})` : ''}</span>`)}
                            </div>
                          ` : ''}
                        </div>
                      ` : ''}
                      ${hrVet && hrVet.red_flags ? html`
                        <div class="gt-asst-hr-sec">
                          <div class="gt-asst-hr-h">${hrLabels.vet}</div>
                          <div class="gt-asst-hr-vet">${hrVet.red_flags}</div>
                        </div>
                      ` : ''}
                    </div>
                  ` : ''}
                  ${cardSteps.length ? html`
                    <ol class="gt-asst-card-steps">
                      ${cardSteps.map(step => html`<li>${step}</li>`)}
                    </ol>
                  ` : ''}
                  ${card.footer ? html`<div class="gt-asst-card-foot">${card.footer}</div>` : ''}
                </div>
              `,
            });
          }
          if (advices.length) {
            resultCards.push({
              icon: 'alerts',
              label: deckLabels.advices,
              node: html`
                <div class="gt-asst-advices">
                  ${advices.map((al, aIdx) => html`
                    <div class="gt-asst-advice-item ${al.severity === 'critical' ? 'sev-critical' : al.severity === 'warning' ? 'sev-warning' : ''}">
                      <div class="gt-asst-advice-head">
                        <div>
                          <span class="pill ${al.severity === 'critical' ? 'red' : al.severity === 'warning' ? 'warn' : ''}">${t(al.severity === 'critical' ? 'Critique' : al.severity === 'warning' ? 'Attention' : 'Info')}</span>
                          <strong>${al.title || t('Conseils & Alertes')}</strong>
                        </div>
                        ${al.created_at ? html`<span class="muted">${fmt.date(String(al.created_at).slice(0, 10))}</span>` : ''}
                      </div>
                      <div class="gt-asst-advice-body">${al.body || ''}</div>
                      <div class="gt-asst-advice-acts">
                        ${al.ask_query ? html`<button type="button" class="btn small primary" data-asst-adv-msg="${idx}" data-asst-adv-idx="${aIdx}" data-asst-adv-act="ask">${t('Inspecter')}</button>` : ''}
                        ${al.cow_id || al.navigate_to ? html`<button type="button" class="btn small" data-asst-adv-msg="${idx}" data-asst-adv-idx="${aIdx}" data-asst-adv-act="nav">${t('Ouvrir')}</button>` : ''}
                      </div>
                    </div>
                  `)}
                </div>
              `,
            });
          }
          if (chartHTML) {
            resultCards.push({
              icon: 'growth',
              label: String((m.data.chart && m.data.chart.title) || deckLabels.chart).slice(0, 24),
              node: html`
                <div class="gt-asst-chart">
                  <div class="gt-asst-chart-head">
                    <strong>${m.data.chart.title || ''}</strong>
                    ${m.data.chart.subtitle ? html`<span>${m.data.chart.subtitle}</span>` : ''}
                  </div>
                  ${raw(chartHTML)}
                </div>
              `,
            });
          }
          tables.forEach((tbl, tIdx) => {
            resultCards.push({
              icon: 'data',
              label: String(tbl.title || (tables.length > 1 ? `${deckLabels.table} ${tIdx + 1}` : deckLabels.table)).slice(0, 24),
              node: html`
                <div class="gt-asst-table">
                  ${tbl.title ? html`<div class="gt-asst-table-title">${tbl.title}</div>` : ''}
                  <div class="table-wrap"><table class="t">
                    <thead><tr>${(tbl.columns || []).map(col => html`<th>${col}</th>`)}</tr></thead>
                    <tbody>${(tbl.rows && tbl.rows.length)
                      ? tbl.rows.map(row => html`<tr class="static">${(row || []).map(cell => html`<td>${cell == null ? '—' : cell}</td>`)}</tr>`)
                      : html`<tr class="static"><td colspan="${Math.max(1, (tbl.columns || []).length)}">—</td></tr>`}</tbody>
                  </table></div>
                </div>
              `,
            });
          });
          const deckKey = `${assistantState.activeId || 'default'}:${idx}`;
          const savedSlide = Number((assistantState._deckIdx && assistantState._deckIdx[deckKey]) || 0);
          const activeSlide = resultCards.length ? ((savedSlide % resultCards.length) + resultCards.length) % resultCards.length : 0;
          return html`
            <div class="gt-asst-msg ${m.role === 'user' ? 'is-user' : 'is-bot'}" dir="${m.role === 'user' ? 'auto' : msgDir}">
              ${!card ? html`<div class="gt-asst-bubble">${m.text}</div>` : ''}
              ${resultCards.length >= 2 ? html`
                <div class="gt-deck" data-gt-deck="${deckKey}" data-count="${resultCards.length}" data-active="${activeSlide}">
                  <div class="gt-deck-bar">
                    <div class="gt-deck-tabs" role="tablist">
                      ${resultCards.map((rc, sIdx) => html`
                        <button type="button" role="tab" class="gt-deck-tab ${sIdx === activeSlide ? 'is-active' : ''}"
                          data-deck-goto="${sIdx}" aria-selected="${sIdx === activeSlide ? 'true' : 'false'}">
                          ${GT.icon(rc.icon)}<span>${rc.label}</span>
                        </button>
                      `)}
                    </div>
                    <div class="gt-deck-controls">
                      <button type="button" class="gt-deck-nav" data-deck-step="-1" aria-label="${deckLabels.prev}" title="${deckLabels.prev}">
                        <svg viewBox="0 0 24 24"><path d="M15 18l-6-6 6-6"/></svg>
                      </button>
                      <span class="gt-deck-count" data-deck-counter>${activeSlide + 1} / ${resultCards.length}</span>
                      <button type="button" class="gt-deck-nav" data-deck-step="1" aria-label="${deckLabels.next}" title="${deckLabels.next}">
                        <svg viewBox="0 0 24 24"><path d="M9 18l6-6-6-6"/></svg>
                      </button>
                    </div>
                  </div>
                  <div class="gt-deck-stage" tabindex="0">
                    <div class="gt-deck-stack">
                      ${resultCards.map((rc, sIdx) => {
                        const rel = (sIdx - activeSlide + resultCards.length) % resultCards.length;
                        const depth = Math.min(rel, 3);
                        return html`<div class="gt-deck-slide" data-slide-idx="${sIdx}" data-depth="${depth}">${rc.node}</div>`;
                      })}
                    </div>
                  </div>
                  <div class="gt-deck-foot">
                    <div class="gt-deck-dots">
                      ${resultCards.map((_rc, sIdx) => html`
                        <button type="button" class="gt-deck-dot ${sIdx === activeSlide ? 'is-active' : ''}"
                          data-deck-goto="${sIdx}" aria-label="${sIdx + 1} / ${resultCards.length}"></button>
                      `)}
                    </div>
                    <span class="gt-deck-hint">${deckLabels.swipeHint}</span>
                  </div>
                </div>
              ` : (resultCards.length === 1 ? resultCards[0].node : '')}
              ${qas.length ? html`
                <div class="gt-asst-qacts">
                  ${qas.map((qa, qaIdx) => {
                    const isSaveNote = qa.kind === 'save_health_note';
                    const isSaved = isSaveNote && !!m.noteSaved;
                    const isSaving = isSaveNote && !!m.noteSaving;
                    const label = isSaved ? t('Note enregistrée') : (isSaving ? '…' : qa.label);
                    return html`
                      <button type="button" class="btn small ${qa.primary && !isSaved ? 'primary' : ''} gt-asst-qbtn"
                        data-asst-qa-msg="${idx}" data-asst-qa-idx="${qaIdx}" ${(isSaved || isSaving) ? raw('disabled') : ''}>${label}</button>
                    `;
                  })}
                </div>
              ` : ''}
              ${m.role === 'bot' && m.data && m.data.requires_confirmation && !m.resolved ? html`
                <div class="gt-asst-confirm">
                  <button type="button" class="btn small primary" data-asst-confirm="${idx}">${t('Oui')}</button>
                  <button type="button" class="btn small" data-asst-cancel="${idx}">${t('Non')}</button>
                </div>
              ` : ''}
              ${m.role === 'bot' && m.confidence != null ? html`
                <div class="gt-asst-meta">${m.action} · ${Math.round(m.confidence * 100)}%</div>
              ` : ''}
            </div>
          `;
        })}
      </div>
      <form class="gt-asst-form" id="gt-asst-form">
        <input type="text" id="gt-asst-input" dir="auto" autocomplete="off" placeholder="${t('Posez une question…')}" ${assistantState.busy ? raw('disabled') : ''}>
        <button type="submit" class="btn primary small" ${assistantState.busy ? raw('disabled') : ''}>${t('Envoyer')}</button>
      </form>`}`;

    if (window.Charts && Charts.bind) Charts.bind(drawer);
    bindAssistantDecks(drawer);
    if (window.matchMedia && matchMedia('(max-width: 840px)').matches) {
      drawer.querySelectorAll('.gt-asst-msg').forEach(msgEl => {
        const msgIdx = Array.prototype.indexOf.call(drawer.querySelectorAll('.gt-asst-msg'), msgEl);
        const m = assistantState.messages[msgIdx];
        if (!m || m.role !== 'bot' || !m.data) return;
        const chartEl = msgEl.querySelector('.gt-asst-chart');
        if (chartEl && m.data.chart) chartEl.addEventListener('click', () => openFsViewer('chart', m.data.chart));
        msgEl.querySelectorAll('.gt-asst-table').forEach((tEl, tIdx) => {
          const tbl = (m.data.tables || [])[tIdx];
          if (tbl) tEl.addEventListener('click', () => openFsViewer('table', tbl));
        });
      });
    }
    const logEl = $('#gt-asst-log', drawer);
    if (logEl) logEl.scrollTop = logEl.scrollHeight;

    $('[data-asst-zoom]', drawer).onclick = () => {
      assistantState.fullPage = !assistantState.fullPage;
      renderAssistantDrawer();
    };
    $('[data-asst-advices]', drawer).onclick = () => openAdvicesInAssistant();
    $('[data-asst-close]', drawer).onclick = () => GT.toggleAssistant(false);
    $('[data-asst-history]', drawer).onclick = () => {
      assistantState.historyOpen = !assistantState.historyOpen;
      assistantState.renamingId = null;
      if (assistantState.historyOpen && typeof AC.onAssistantHistoryOpened === 'function') {
        try { AC.onAssistantHistoryOpened(); } catch (e) { /* non bloquant */ }
      }
      renderAssistantDrawer();
    };
    drawer.querySelectorAll('[data-asst-new]').forEach(b => {
      b.onclick = () => {
        if (assistantState.busy) return;
        newAssistantConversation();
        renderAssistantDrawer();
        const inp = $('#gt-asst-input', drawer);
        if (inp) setTimeout(() => inp.focus(), 30);
      };
    });
    $('[data-asst-clear]', drawer).onclick = async () => {
      if (assistantState.busy) return;
      const conv = ensureAssistantConversation();
      if (typeof AC.onAssistantClearConversation === 'function') {
        try { await AC.onAssistantClearConversation(conv); } catch (er) {
          GT.error((er && er.message) || t('Erreur lors de l’opération'));
          return;
        }
      }
      assistantState.messages.length = 0;
      conv.messages = assistantState.messages;
      conv.title = '';
      conv.updatedAt = Date.now();
      saveAssistantConversations();
      renderAssistantDrawer();
      GT.toast(t('Effacé.'), { type: 'info' });
    };
    drawer.querySelectorAll('[data-asst-open-conv]').forEach(b => {
      b.onclick = () => {
        if (assistantState.busy) return;
        selectAssistantConversation(b.dataset.asstOpenConv);
        assistantState.historyOpen = false;
        renderAssistantDrawer();
        const inp = $('#gt-asst-input', drawer);
        if (inp) setTimeout(() => inp.focus(), 30);
      };
    });
    drawer.querySelectorAll('[data-asst-pin-conv]').forEach(b => {
      b.onclick = () => {
        const conv = assistantState.conversations.find(c => c.id === b.dataset.asstPinConv);
        if (!conv) return;
        conv.pinned = !conv.pinned;
        saveAssistantConversations();
        renderAssistantDrawer();
      };
    });
    drawer.querySelectorAll('[data-asst-edit-conv]').forEach(b => {
      b.onclick = () => {
        assistantState.renamingId = b.dataset.asstEditConv;
        renderAssistantDrawer();
        const inp = $('[data-asst-rename-input]', drawer);
        if (inp) { inp.focus(); inp.select(); }
      };
    });
    drawer.querySelectorAll('[data-asst-del-conv]').forEach(b => {
      b.onclick = () => {
        if (assistantState.busy) return;
        deleteAssistantConversation(b.dataset.asstDelConv);
      };
    });
    drawer.querySelectorAll('[data-asst-rename-save]').forEach(b => {
      b.onclick = () => {
        const inp = $('[data-asst-rename-input]', drawer);
        renameAssistantConversation(b.dataset.asstRenameSave, inp ? inp.value : '');
      };
    });
    drawer.querySelectorAll('[data-asst-rename-cancel]').forEach(b => {
      b.onclick = () => { assistantState.renamingId = null; renderAssistantDrawer(); };
    });
    const renameInput = $('[data-asst-rename-input]', drawer);
    if (renameInput) {
      renameInput.onkeydown = ev => {
        if (ev.key === 'Enter') {
          ev.preventDefault();
          renameAssistantConversation(renameInput.dataset.asstRenameInput, renameInput.value);
        } else if (ev.key === 'Escape') {
          ev.preventDefault();
          assistantState.renamingId = null;
          renderAssistantDrawer();
        }
      };
    }
    drawer.querySelectorAll('[data-asst-chip]').forEach(b => {
      b.onclick = () => sendAssistantMessage(b.dataset.asstChip);
    });
    drawer.querySelectorAll('[data-asst-adv-act]').forEach(b => {
      b.onclick = () => {
        const mIdx = +b.dataset.asstAdvMsg;
        const aIdx = +b.dataset.asstAdvIdx;
        const msg = assistantState.messages[mIdx];
        const al = msg && msg.data && msg.data.advices && msg.data.advices[aIdx];
        if (!al) return;
        if (b.dataset.asstAdvAct === 'ask' && al.ask_query) {
          sendAssistantMessage(al.ask_query);
        } else if (al.cow_id || al.navigate_to) {
          const target = al.cow_id ? ('#/animal/cow/' + al.cow_id) : al.navigate_to;
          executeAssistantQuickAction('nav', target, mIdx);
        }
      };
    });
    drawer.querySelectorAll('[data-asst-qa-msg]').forEach(b => {
      b.onclick = () => {
        const mIdx = +b.dataset.asstQaMsg;
        const qIdx = +b.dataset.asstQaIdx;
        const msg = assistantState.messages[mIdx];
        const qa = msg && msg.data && msg.data.quick_actions && msg.data.quick_actions[qIdx];
        if (qa) executeAssistantQuickAction(qa.kind, qa.target, mIdx, qa);
      };
    });
    drawer.querySelectorAll('[data-asst-confirm]').forEach(b => {
      b.onclick = () => resolveAssistantPending(+b.dataset.asstConfirm, true);
    });
    drawer.querySelectorAll('[data-asst-cancel]').forEach(b => {
      b.onclick = () => resolveAssistantPending(+b.dataset.asstCancel, false);
    });
    const form = $('#gt-asst-form', drawer);
    if (form) {
      form.onsubmit = ev => {
        ev.preventDefault();
        const inp = $('#gt-asst-input', drawer);
        const valText = (inp ? inp.value : '').trim();
        if (!valText) return;
        sendAssistantMessage(valText);
      };
    }
    if (typeof AC.onAssistantRendered === 'function') AC.onAssistantRendered(drawer);
  }

  async function sendAssistantMessage(text) {
    if (assistantState.busy || !text) return;
    if (AC.aiChatSend && typeof AC.aiChatSend.useEngine === 'function' && AC.aiChatSend.useEngine()) {
      return AC.aiChatSend(text);
    }
    assistantState.messages.push({ role: 'user', text });
    syncAssistantConversation();
    assistantState.historyOpen = false;
    assistantState.renamingId = null;
    assistantState.busy = true;
    renderAssistantDrawer();
    let replyRes = null;
    try {
      const res = await Bridge.call('assistant_ask', text, false, false, null, 'desktop', assistantState.activeId || 'default');
      replyRes = res;
      assistantState.messages.push({
        role: 'bot',
        text: (res && res.reply) || t('Aucune réponse.'),
        action: (res && res.action) || 'fallback',
        confidence: res ? res.confidence : null,
        data: (res && res.data) || {},
      });
    } catch (er) {
      assistantState.messages.push({
        role: 'bot',
        text: (er && er.message) || t('Erreur lors de l’opération'),
        action: 'error',
        confidence: null,
        data: {},
      });
    } finally {
      assistantState.busy = false;
      syncAssistantConversation();
      renderAssistantDrawer();
      if (replyRes) applyAssistantEffects(replyRes);
      const inp = $('#gt-asst-input');
      if (inp) inp.focus();
    }
  }

  async function resolveAssistantPending(idx, accepted) {
    const msg = assistantState.messages[idx];
    if (!msg || msg.resolved || assistantState.busy) return;
    msg.resolved = true;
    assistantState.busy = true;
    renderAssistantDrawer();
    try {
      const res = await Bridge.call('assistant_ask', '', !!accepted, !accepted, msg.data || {}, 'desktop', assistantState.activeId || 'default');
      assistantState.messages.push({
        role: 'bot',
        text: (res && res.reply) || t('Enregistré.'),
        action: (res && res.action) || 'update_setting',
        confidence: res ? res.confidence : 1,
        data: (res && res.data) || {},
      });
      if (accepted && res && res.data && res.data.committed) {
        GT.toast(t('Paramètres enregistrés.'));
        if (GT.route && GT.route.name === 'settings') GT.rerender();
      }
    } catch (er) {
      GT.error((er && er.message) || t('Erreur lors de l’opération'));
    } finally {
      assistantState.busy = false;
      syncAssistantConversation();
      renderAssistantDrawer();
    }
  }

  GT.setAssistantEnabled = function (enabled) {
    const on = !!enabled;
    if (GT.meta) GT.meta.assistant_enabled = on;
    const btn = $('#tb-assistant');
    if (btn) btn.hidden = !on;
    if (!on) {
      assistantState.open = false;
      const drawer = document.getElementById('gt-assistant-drawer');
      if (drawer) drawer.hidden = true;
    }
    if (GT.host) GT.reportTitlebar();
  };

  GT.toggleAssistant = async function (force) {
    if (GT.meta && GT.meta.assistant_enabled === false) {
      GT.toast(t('L’assistant de ferme est désactivé dans les Paramètres.'), { type: 'info' });
      return;
    }
    const next = typeof force === 'boolean' ? force : !assistantState.open;
    assistantState.open = next;
    const drawer = ensureAssistantDrawer();
    drawer.hidden = !next;
    const btn = $('#tb-assistant');
    if (btn) btn.setAttribute('aria-pressed', next ? 'true' : 'false');
    if (next) {
      ensureAssistantConversation();
      assistantState.historyOpen = false;
      assistantState.renamingId = null;
      try {
        const res = await Bridge.call('assistant_suggestions');
        if (res && Array.isArray(res.suggestions)) assistantState.suggestions = res.suggestions;
        if (res && res.enabled === false) { GT.setAssistantEnabled(false); return; }
      } catch (e) { /* suggestions facultatives */ }
      renderAssistantDrawer();
      const inp = $('#gt-asst-input', drawer);
      if (inp) setTimeout(() => inp.focus(), 30);
    }
  };

  GT.askAssistant = async function (query) {
    if (!query) return;
    if (!assistantState.open) await GT.toggleAssistant(true);
    if (GT.meta && GT.meta.assistant_enabled === false) return;
    return sendAssistantMessage(query);
  };


  Object.assign(AC, { ASST_CONV_KEY, ASST_CONV_MAX, ASST_MSG_MAX, assistantState, assistantConversationTitle, sortAssistantConversations, activeAssistantConversation, sanitizeAssistantMessages, sanitizeAssistantConversation, loadAssistantConversations, saveAssistantConversations, createAssistantConversation, ensureAssistantConversation, selectAssistantConversation, newAssistantConversation, assistantTitleFromText, syncAssistantConversation, renameAssistantConversation, deleteAssistantConversation, adviceKey, recordAssistantAdvice, refreshAssistantAdviceBadge, openAdvicesInAssistant, ensureAssistantDrawer, buildAssistantChartHTML, closeFsViewer, openFsViewer, openAssistantPrintDoc, executeAssistantQuickAction, applyAssistantEffects, assistantHistoryHTML, bindAssistantDecks, renderAssistantDrawer, sendAssistantMessage, resolveAssistantPending });
})();
