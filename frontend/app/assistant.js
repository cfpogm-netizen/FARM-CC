/* Assistant hors ligne : coque du tiroir, rendu du fil & envoi.
 * Sous-modules chargés avant ce fichier :
 *   - app/assistant/conversations.js (conversations, conseils, historique & decks)
 *   - app/assistant/viewer_actions.js (visionneuse plein écran, impression & actions rapides)
 * Noms partagés via globalThis.AppCommon (AC).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const {
    $, GT, fmt, html, raw, t,
    assistantState,
    sortAssistantConversations,
    saveAssistantConversations,
    ensureAssistantConversation,
    selectAssistantConversation,
    newAssistantConversation,
    syncAssistantConversation,
    renameAssistantConversation,
    deleteAssistantConversation,
    openAdvicesInAssistant,
    buildAssistantChartHTML,
    openFsViewer,
    executeAssistantQuickAction,
    applyAssistantEffects,
    assistantHistoryHTML,
    bindAssistantDecks,
  } = AC;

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

  Object.assign(AC, { ensureAssistantDrawer, renderAssistantDrawer, sendAssistantMessage, resolveAssistantPending });
})();
