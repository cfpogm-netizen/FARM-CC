/* Page Réglages — Agent IA & Addons (extrait de pages/settings.js). */
(function () {
  'use strict';
  const { html, raw, t, $, $$, icon, P, call, section } = PageCommon;

  const refreshAIChatProvider = async () => {
    const AC = globalThis.AppCommon;
    if (AC && typeof AC.aiRefreshStatus === 'function') await AC.aiRefreshStatus();
  };

  Object.assign(P.settings, {
    _aiAgentHints() {
      return {
        openai: t('OpenAI : clé API (platform.openai.com). Le modèle et l’URL par défaut sont préremplis — saisissez la clé pour connecter.'),
        gemini: t('Google Gemini : clé API (Google AI Studio / Cloud). Le modèle et l’URL par défaut sont préremplis — saisissez la clé pour connecter.'),
        claude: t('Anthropic Claude : clé API (console.anthropic.com). Le modèle et l’URL par défaut sont préremplis — saisissez la clé pour connecter.'),
      };
    },
    _aiAgentInnerHTML(agent) {
      const st = agent || {};
      const provs = Array.isArray(st.providers) ? st.providers : [];
      const active = st.active_provider || '';
      const farmReady = !!(st.farm_data && st.farm_data.datasets_discovered);
      const sel = P.settings._aiAgentSel && provs.some(x => x.id === P.settings._aiAgentSel)
        ? P.settings._aiAgentSel : '';
      const byId = (id) => provs.find(x => x.id === id) || {};
      const activeP = byId(active);
      const activeLt = activeP.last_test || {};
      const overall = !active ? ['off', t('Hors ligne')]
        : activeLt.status === 'error' ? ['err', t('Erreur')]
        : activeP.configured ? ['on', t('Connecté')]
        : ['ready', activeP.name || active];
      const stateDesc = active
        ? t('L’agent IA du chat de ferme utilise {n}. Sans fournisseur actif, l’assistant local hors ligne répond.', { n: activeP.name || active })
        : t('Aucun fournisseur actif — l’assistant local hors ligne répond. Saisissez une clé API ci-dessous puis « Vérifier & connecter » pour activer le moteur IA.');

      const card = (p) => {
        const id = p.id;
        const lt = p.last_test || {};
        let badge;
        if (p.configured) {
          badge = lt.status === 'connected'
            ? html`<span class="pill green">${t('Connecté')}${lt.verified_model ? ' · ' + lt.verified_model : ''}</span>`
            : lt.status === 'error'
              ? html`<span class="pill red">${t('Erreur')}${lt.reason ? ' · ' + lt.reason : ''}</span>`
              : html`<span class="pill blue">${t('Prêt')}</span>`;
        } else {
          badge = html`<span class="pill">${t('Aucune clé')}</span>`;
        }
        return html`
          <div class="gt-ag-card ${sel === id ? 'is-open' : ''}" data-ag-open="${id}">
            <div class="gt-ag-card-head">
              <strong>${p.name || id}</strong>
              ${p.active ? html`<span class="pill green">${t('Actif')}</span>` : ''}
              ${badge}
              <div class="gt-ag-card-btns">
                <button type="button" class="btn small" data-ag-open-models="${id}">${t('Modèles')}</button>
                <button type="button" class="btn small" data-ag-open="${id}">${t('Configurer')}</button>
              </div>
            </div>
            <div class="gt-ag-card-meta">
              ${p.masked_key ? html`<code class="gt-ai-mask">${p.masked_key}</code>` : html`<span class="muted">${t('Aucune clé configurée')}</span>`}
              <span class="muted">${p.model || p.default_model || ''}</span>
            </div>
            ${p.configured && !p.active ? html`<button type="button" class="btn small primary gt-ag-card-act" data-ag-activate="${id}">${t('Utiliser')} ${p.name || id}</button>` : ''}
            ${p.active ? html`<button type="button" class="btn small ghost gt-ag-card-act" data-ag-deactivate="${id}">${t('Désactiver')} ${p.name || id}</button>` : ''}
          </div>`;
      };

      return html`
        <div class="gt-ag-status">
          <span class="gt-ai-status ${overall[0]}"><i></i>${overall[1]}</span>
          ${active ? html`<span class="pill green">${activeP.name || active}</span>` : ''}
          <span class="pill ${farmReady ? 'ok' : 'warn'}">${farmReady ? t('Données de la ferme prêtes') : t('Collecteur de données de ferme indisponible')}</span>
          <span class="gt-ag-spacer"></span>
          <button type="button" class="btn small" data-ag-refresh>${t('Actualiser')}</button>
        </div>
        <p class="muted">${stateDesc}</p>
        ${active ? html`<div class="form-foot" style="margin-bottom:12px"><button type="button" class="btn small" data-ag-offline>${t('Revenir en mode hors ligne (assistant local)')}</button></div>` : ''}
        <div class="gt-ag-cards">${provs.length ? provs.map(card) : html`<div class="empty-state">${t('Aucun fournisseur disponible.')}</div>`}</div>
      `;
    },
    _aiAgentView(agent) {
      return html`
        ${section(t('Fournisseurs de l’agent IA'), html`<div class="gt-ag-wrap">${P.settings._aiAgentInnerHTML(agent)}</div>`)}
      `;
    },
    _aiAgentModalPanelHTML(p, hint) {
      const id = p.id;
      const name = p.name || id;
      return html`
        <div class="gt-ag-modal-panel">
          <div class="gt-ag-modal-head">
            <div class="gt-ag-modal-title">
              <strong>${name}</strong>
              <span class="muted">${p.model || p.default_model || ''}</span>
            </div>
            <button type="button" class="gt-ag-close" data-ag-close aria-label="${t('Fermer')}">${icon('winclose')}</button>
          </div>
          ${P.settings._aiAgentFormHTML(p, hint)}
        </div>`;
    },
    _aiAgentModalHTML(p, hint) {
      const id = p.id;
      const name = p.name || id;
      return html`
        <div class="gt-ag-modal" role="dialog" aria-modal="true" aria-label="${name}">
          ${P.settings._aiAgentModalPanelHTML(p, hint)}
        </div>`;
    },
    _aiAgentModelsBoxHTML(p, curModel) {
      const id = p.id;
      const mState = P.settings._aiModels && P.settings._aiModels[id];
      if (!mState) return '';
      const list = Array.isArray(mState.models) ? mState.models : [];
      const freeCount = list.filter(m => m && m.free).length;
      const activeModel = String(curModel || p.model || p.default_model || '');
      let body;
      if (mState.loading) {
        body = html`<p class="muted" style="margin:4px 0 0">${t('Chargement des modèles disponibles…')}</p>`;
      } else {
        body = html`
          ${mState.error ? html`<div class="gt-ai-testline is-err" style="margin-top:0;margin-bottom:8px">${String(mState.error)}</div>` : ''}
          ${mState.needs_key ? html`<p class="muted gt-ag-models-note">${t('Aperçu du catalogue par défaut. Saisissez votre clé API ci-dessus puis cliquez sur « Voir les modèles » pour charger toute la liste en direct.')}</p>` : ''}
          ${list.length ? html`<div class="gt-ag-models-list">
            ${list.map(m => {
              const isFree = !!m.free;
              const isSelected = activeModel === m.id;
              const showName = m.name && m.name !== m.id;
              return html`<button type="button" class="gt-ag-model-item ${isFree ? 'is-free' : 'is-paid'} ${isSelected ? 'is-selected' : ''}" data-ag-pick-model="${id}" data-model-id="${m.id}">
                <span class="gt-ag-model-info">
                  <span class="gt-ag-model-id"><code>${m.id}</code>${m.default ? html` <span class="muted">(${t('défaut')})</span>` : ''}</span>
                  ${showName ? html`<span class="gt-ag-model-name muted">${m.name}</span>` : ''}
                </span>
                <span class="gt-ag-model-badges">
                  ${isFree ? html`<span class="pill green">${t('Gratuit')}</span>` : html`<span class="pill">${t('Payant')}</span>`}
                  ${isSelected ? html`<span class="pill blue" data-ag-sel-badge>${t('Sélectionné')}</span>` : ''}
                </span>
              </button>`;
            })}
          </div>` : html`<p class="muted" style="margin:4px 0 0">${t('Aucun modèle disponible.')}</p>`}
        `;
      }
      return html`
        <div class="gt-ag-models-box">
          <div class="gt-ag-models-head">
            <strong>${t('{n} modèle(s) disponible(s)', { n: list.length })}</strong>
            ${freeCount ? html`<span class="pill green">${t('{n} gratuit(s)', { n: freeCount })}</span>` : ''}
            <button type="button" class="btn small ghost gt-ag-models-close" data-ag-models-close="${id}">${t('Masquer')}</button>
          </div>
          ${body}
        </div>`;
    },
    _aiAgentFormHTML(p, hint) {
      const id = p.id;
      const models = Array.isArray(p.models) && p.models.length ? p.models.slice() : [];
      if (p.model && models.indexOf(p.model) < 0) models.push(p.model);
      const selModel = p.model && models.indexOf(p.model) >= 0 ? p.model : '__custom__';
      const customVal = selModel === '__custom__' ? (p.model || '') : '';
      const lt = p.last_test || {};
      const mState = P.settings._aiModels && P.settings._aiModels[id];
      const loadingModels = !!(mState && mState.loading);
      const keyPh = p.masked_key
        ? p.masked_key + ' · ' + t('clé enregistrée — laissez vide pour conserver')
        : t('Clé API du fournisseur');
      const testLine = lt.status === 'connected'
        ? html`<div class="gt-ai-testline is-ok">${t('Connexion réussie')}${lt.verified_model ? ' · ' + lt.verified_model : ''}</div>`
        : lt.status === 'error'
          ? html`<div class="gt-ai-testline is-err">${t('Erreur de connexion au fournisseur')}${lt.error ? ' · ' + String(lt.error) : ''}</div>`
          : '';
      return html`
        <div class="gt-ag-form">
          <label class="gt-ai-field">
            <span>${t('Clé API')}</span>
            <input type="password" data-ag-key="${id}" placeholder="${keyPh}" autocomplete="off" spellcheck="false">
          </label>
          <div class="settings-grid">
            <div class="fld">
              <div class="gt-ag-model-row-head">
                <label>${t('Modèle (préréglé)')}</label>
                <button type="button" class="btn small" data-ag-models="${id}" ${loadingModels ? raw('disabled') : ''}>${loadingModels ? t('Chargement…') : t('Voir les modèles')}</button>
              </div>
              <select data-ag-model="${id}">
                ${models.map(m => html`<option value="${m}" ${m === selModel ? raw('selected') : ''}>${m}${m === p.default_model ? ' (' + t('défaut') + ')' : ''}</option>`)}
                <option value="__custom__" ${selModel === '__custom__' ? raw('selected') : ''}>${t('Personnalisé')}</option>
              </select>
              <input type="text" data-ag-model-custom="${id}" value="${customVal}" placeholder="${t('Modèle personnalisé')}" spellcheck="false" dir="auto" style="margin-top:6px" ${selModel === '__custom__' ? '' : raw('disabled')}>
            </div>
            <div class="fld">
              <details>
                <summary class="lbl" style="cursor:pointer">${t('Options de l’endpoint')}</summary>
                <label style="margin-top:6px">${t('Adresse de l’API (optionnel)')}</label>
                <input type="text" data-ag-baseurl="${id}" value="${p.base_url || ''}" placeholder="${p.default_base_url || ''}" spellcheck="false" dir="ltr" style="margin-top:4px">
                <p class="muted" style="font-size:11.5px">${t('Laisser vide pour utiliser l’adresse par défaut du fournisseur.')}</p>
              </details>
            </div>
          </div>
          ${P.settings._aiAgentModelsBoxHTML(p, p.model)}
          <p class="muted">${hint}</p>
          <div class="gt-ai-actions">
            <button type="button" class="btn small primary" data-ag-verify="${id}">${t('Vérifier & connecter')}</button>
            ${p.configured ? html`<button type="button" class="btn small ghost" data-ag-disconnect="${id}">${t('Dissocier')}</button>` : ''}
          </div>
          ${testLine}
        </div>`;
    },
    _addonsView(addonsState, harnessState) {
      const addons = (addonsState && addonsState.addons) || [];
      const approvals = ((harnessState && harnessState.approvals) || []).filter(a => a.status === 'pending');
      return html`
        ${approvals.length ? html`
          <div class="panel gt-apr-panel" style="margin-bottom:14px">
            <div class="panel-head"><h2>${t('Approbations en attente ({n})', { n: approvals.length })}</h2></div>
            <div class="panel-body">
              ${approvals.map(apr => html`<div class="gt-apr-row">
                <div class="gt-apr-info">
                  <strong>${apr.summary || apr.tool_name}</strong>
                  <span class="muted">${apr.tool_name}</span>
                </div>
                <div class="gt-apr-acts">
                  <button type="button" class="btn small primary" data-set-apr-ok="${apr.id}">${t('Approuver')}</button>
                  <button type="button" class="btn small danger" data-set-apr-no="${apr.id}">${t('Rejeter')}</button>
                </div>
              </div>`)}
            </div>
          </div>
        ` : ''}
        ${section(t('Addons installés'), html`
          <div class="toolbar">
            <span class="muted grow">${t('Modules créés par l’agent IA ou ajoutés dans Addons/.')}</span>
            <div class="gt-tpl-bar">
              <select id="gt-set-tpl-theme" class="gt-theme-sel" aria-label="${t('Thème du widget')}">
                <option value="glass">${t('Thème Verre (Glass)')}</option>
                <option value="forest">${t('Thème Forêt')}</option>
                <option value="surface">${t('Thème Surface')}</option>
              </select>
              <button type="button" class="btn small primary" data-set-new-widget>${icon('plus')}${t('Modèle widget vide')}</button>
            </div>
            <button type="button" class="btn small" data-set-addons-refresh>${t('Actualiser')}</button>
            <button type="button" class="btn small" data-go="#/addons">${icon('tools')}${t('Ouvrir Addons & Matériel')}</button>
          </div>
          ${addons.length ? html`
            <div class="gt-set-addon-grid">
              ${addons.map(a => {
                const clientErr = (GT.addons && GT.addons.clientError) ? GT.addons.clientError(a.id) : '';
                const isErr = a.status === 'error' || !!clientErr;
                const title = (GT.addons && GT.addons.titleOf)
                  ? GT.addons.titleOf(a)
                  : (I18N.lang === 'ar' ? (a.name_ar || a.name || a.id) : (a.name || a.id));
                const desc = (I18N.lang === 'ar' ? (a.description_ar || a.description) : a.description) || a.id;
                const pillCls = isErr ? 'red' : (a.enabled ? 'green' : '');
                const pillTxt = isErr ? t('Erreur') : (a.enabled ? t('Actif') : t('Inactif'));
                const canOpen = !!(a.enabled && !isErr && (a.slots || []).indexOf('nav') >= 0);
                const isWidget = a.category === 'widget' || (Array.isArray(a.slots) && a.slots.indexOf('dashboard') >= 0);
                const curTheme = a.theme || 'glass';
                return html`
                  <div class="gt-set-addon-card ${isErr ? 'is-err' : (a.enabled ? 'is-enabled' : '')}">
                    <div>
                      <div class="gt-set-addon-head">
                        <strong class="gt-set-addon-title">${title}</strong>
                        <span class="pill ${pillCls}">${pillTxt}</span>
                      </div>
                      <p class="gt-set-addon-desc muted">${desc}</p>
                      ${(a.error || clientErr) ? html`<p class="gt-addon-err">${a.error || clientErr}</p>` : ''}
                    </div>
                    <div class="gt-set-addon-foot">
                      <span class="gt-set-addon-ver muted">v${a.version || '1.0.0'}</span>
                      <div class="gt-set-addon-acts">
                        ${isWidget ? html`<select class="gt-theme-sel" data-set-addon-theme="${a.id}" aria-label="${t('Thème du widget')}">
                          <option value="glass" ${curTheme === 'glass' ? raw('selected') : ''}>${t('Glass')}</option>
                          <option value="forest" ${curTheme === 'forest' ? raw('selected') : ''}>${t('Forêt')}</option>
                          <option value="surface" ${curTheme === 'surface' ? raw('selected') : ''}>${t('Surface')}</option>
                        </select>` : ''}
                        ${isErr ? html`<button type="button" class="btn small primary" data-set-addon-fix="${a.id}" data-addon-title="${title}" data-addon-err="${a.error || clientErr}" data-addon-en="${a.enabled ? '1' : '0'}">${t('Corriger avec l’agent')}</button>` : ''}
                        ${canOpen ? html`<a class="btn small" href="#/addon/${a.id}">${t('Ouvrir')}</a>` : ''}
                        <button type="button" class="btn small" data-set-addon-toggle="${a.id}" data-next="${a.enabled ? '0' : '1'}">${a.enabled ? t('Désactiver') : t('Activer')}</button>
                        <button type="button" class="btn small danger" data-set-addon-uninstall="${a.id}" data-addon-title="${title}">${icon('trash')}${t('Désinstaller')}</button>
                      </div>
                    </div>
                  </div>`;
              })}
            </div>
          ` : html`<p class="muted" style="margin:6px 0 0">${t('Aucun addon installé pour le moment.')}</p>`}
        `)}`;
    },
    _bindAiAgent(root, d) {
      const updateAIModelSelectionUI = (scope, id, mid) => {
        if (!scope) return;
        const titleMuted = $('.gt-ag-modal-title .muted', scope);
        if (titleMuted) titleMuted.textContent = mid || '';
        $$('.gt-ag-model-item', scope).forEach(item => {
          const match = (item.dataset.modelId || '') === (mid || '');
          item.classList.toggle('is-selected', match);
          const badges = item.querySelector('.gt-ag-model-badges');
          if (!badges) return;
          const curBadge = badges.querySelector('[data-ag-sel-badge]');
          if (match && !curBadge) {
            const b = document.createElement('span');
            b.className = 'pill blue';
            b.setAttribute('data-ag-sel-badge', '');
            b.textContent = t('Sélectionné');
            badges.appendChild(b);
          } else if (!match && curBadge) {
            curBadge.remove();
          }
        });
      };
      const handleAIProviderChange = e => {
        const selEl = e.target.closest('[data-ag-model]');
        if (selEl) {
          const id = selEl.dataset.agModel;
          const scope = e.target.closest('.gt-ag-modal') || root;
          const custom = $(`[data-ag-model-custom="${id}"]`, scope);
          if (custom) {
            custom.disabled = selEl.value !== '__custom__';
            if (!custom.disabled) {
              try { custom.focus({ preventScroll: true }); } catch (_) { custom.focus(); }
            }
          }
          const activeMid = selEl.value === '__custom__' ? String(custom && custom.value || '').trim() : selEl.value;
          updateAIModelSelectionUI(scope, id, activeMid);
        }
      };
      root.addEventListener('change', handleAIProviderChange);
      const closeAIModal = () => {
        P.settings._aiAgentSel = '';
        if (P.settings._aiKeyHandler) {
          document.removeEventListener('keydown', P.settings._aiKeyHandler);
          P.settings._aiKeyHandler = null;
        }
        const m = document.querySelector('.gt-ag-modal');
        if (m) m.remove();
        $$('.gt-ag-card.is-open', root).forEach(c => c.classList.remove('is-open'));
      };
      const syncAIModalPanel = (st, id, opts) => {
        const modal = document.querySelector('.gt-ag-modal');
        if (!modal) return;
        const p = (Array.isArray(st && st.providers) ? st.providers : []).find(x => x.id === id);
        if (!p) { closeAIModal(); return; }
        const keepInputs = !!(opts && opts.keepInputs);
        const keyInput = $(`[data-ag-key="${id}"]`, modal);
        const modelSel = $(`[data-ag-model="${id}"]`, modal);
        const customInput = $(`[data-ag-model-custom="${id}"]`, modal);
        const urlInput = $(`[data-ag-baseurl="${id}"]`, modal);
        const detailsEl = $('details', modal);
        const listEl = modal.querySelector('.gt-ag-models-list');
        const listScroll = listEl ? listEl.scrollTop : 0;
        const draftKey = keepInputs && keyInput ? keyInput.value : '';
        const draftModel = keepInputs && modelSel ? modelSel.value : null;
        const draftCustom = keepInputs && customInput ? customInput.value : null;
        const draftUrl = keepInputs && urlInput ? urlInput.value : null;
        const detailsOpen = !!(detailsEl && detailsEl.open);

        const tmp = document.createElement('div');
        tmp.innerHTML = P.settings._aiAgentModalPanelHTML(p, P.settings._aiAgentHints()[id] || '').s;
        const nextPanel = tmp.firstElementChild;
        const oldPanel = modal.querySelector('.gt-ag-modal-panel');
        if (nextPanel && oldPanel) {
          oldPanel.replaceWith(nextPanel);
          if (detailsOpen) {
            const nextDetails = nextPanel.querySelector('details');
            if (nextDetails) nextDetails.open = true;
          }
          let activeMid = p.model || p.default_model || '';
          if (keepInputs) {
            const nk = $(`[data-ag-key="${id}"]`, nextPanel);
            const nm = $(`[data-ag-model="${id}"]`, nextPanel);
            const nc = $(`[data-ag-model-custom="${id}"]`, nextPanel);
            const nu = $(`[data-ag-baseurl="${id}"]`, nextPanel);
            if (nk && draftKey) nk.value = draftKey;
            if (nm && draftModel != null) {
              nm.value = draftModel;
              if (nc) nc.disabled = draftModel !== '__custom__';
            }
            if (nc && draftCustom != null) nc.value = draftCustom;
            if (nu && draftUrl != null) nu.value = draftUrl;
            if (nm) {
              activeMid = nm.value === '__custom__' ? String(nc && nc.value || '').trim() : nm.value;
            }
          }
          updateAIModelSelectionUI(nextPanel, id, activeMid);
          const nextListEl = nextPanel.querySelector('.gt-ag-models-list');
          if (nextListEl && listScroll) nextListEl.scrollTop = listScroll;
        }
      };
      const refreshAIAgentSection = async (nextStatus, opts) => {
        const st = nextStatus || await call('ai_provider_status');
        d.ai_agent = st;
        const wrap = $('.gt-ag-wrap', root);
        if (wrap) wrap.innerHTML = P.settings._aiAgentInnerHTML(st).s;
        if (opts && opts.syncModal && P.settings._aiAgentSel) {
          syncAIModalPanel(st, P.settings._aiAgentSel, opts);
        }
        return st;
      };
      const loadAIModels = async (id) => {
        const modal = document.querySelector('.gt-ag-modal');
        const keyEl = modal ? $(`[data-ag-key="${id}"]`, modal) : null;
        const urlEl = modal ? $(`[data-ag-baseurl="${id}"]`, modal) : null;
        const key = String(keyEl && keyEl.value || '').trim() || null;
        const url = urlEl ? (String(urlEl.value || '').trim() || null) : null;
        if (!P.settings._aiModels) P.settings._aiModels = {};
        P.settings._aiModels[id] = { loading: true, models: [] };
        syncAIModalPanel(d.ai_agent, id, { keepInputs: true });
        try {
          const res = await call('ai_provider_models', id, key, url);
          P.settings._aiModels[id] = Object.assign({ loading: false }, res || {});
        } catch (err) {
          P.settings._aiModels[id] = { loading: false, error: err && err.message ? err.message : t('Erreur de connexion au fournisseur'), models: [] };
        }
        syncAIModalPanel(d.ai_agent, id, { keepInputs: true });
      };
      const openAIModal = (id) => {
        const st = (d && d.ai_agent) || {};
        const p = (Array.isArray(st.providers) ? st.providers : []).find(x => x.id === id);
        if (!p) return;
        P.settings._aiAgentSel = id;
        $$('.gt-ag-card', root).forEach(c => c.classList.toggle('is-open', c.dataset.agOpen === id));
        const oldModal = document.querySelector('.gt-ag-modal');
        if (oldModal) oldModal.remove();
        if (P.settings._aiKeyHandler) {
          document.removeEventListener('keydown', P.settings._aiKeyHandler);
          P.settings._aiKeyHandler = null;
        }
        const host = document.createElement('div');
        host.innerHTML = P.settings._aiAgentModalHTML(p, P.settings._aiAgentHints()[id] || '').s;
        const modal = host.firstElementChild;
        if (modal) {
          modal.addEventListener('change', handleAIProviderChange);
          modal.addEventListener('click', handleAIProviderClick);
          document.body.appendChild(modal);
          P.settings._aiKeyHandler = ev => {
            if (ev.key === 'Escape' && (!window.Swal || !window.Swal.isVisible())) closeAIModal();
          };
          document.addEventListener('keydown', P.settings._aiKeyHandler);
          const k = $('[data-ag-key]', modal);
          if (k) {
            try { k.focus({ preventScroll: true }); } catch (_) { k.focus(); }
          }
        }
      };
      const handleAIProviderClick = async e => {
        const agClose = e.target.closest('[data-ag-close]');
        const agVerify = e.target.closest('[data-ag-verify]');
        const agActivate = e.target.closest('[data-ag-activate]');
        const agDeactivate = e.target.closest('[data-ag-deactivate]');
        const agOffline = e.target.closest('[data-ag-offline]');
        const agDisconnect = e.target.closest('[data-ag-disconnect]');
        const agRefresh = e.target.closest('[data-ag-refresh]');
        const agModels = e.target.closest('[data-ag-models]');
        const agModelsClose = e.target.closest('[data-ag-models-close]');
        const agPickModel = e.target.closest('[data-ag-pick-model]');
        const agOpenModels = e.target.closest('[data-ag-open-models]');
        const agOpen = e.target.closest('[data-ag-open]');
        if (agVerify) {
          const id = agVerify.dataset.agVerify;
          const scope = e.target.closest('.gt-ag-modal') || root;
          const keyEl = $(`[data-ag-key="${id}"]`, scope);
          const modelEl = $(`[data-ag-model="${id}"]`, scope);
          const customEl = $(`[data-ag-model-custom="${id}"]`, scope);
          const urlEl = $(`[data-ag-baseurl="${id}"]`, scope);
          const key = String(keyEl && keyEl.value || '').trim();
          const model = modelEl && modelEl.value === '__custom__'
            ? String(customEl && customEl.value || '').trim()
            : (modelEl ? modelEl.value : '');
          const url = urlEl ? String(urlEl.value || '').trim() : null;
          let name = id;
          let verifyRes = null;
          let latestSt = null;
          let verifyErr = null;
          await GT.withSaving(agVerify, async () => {
            try {
              if (key || model || url !== null) {
                await call('ai_provider_save', id, key || null, model || null, url, false);
              }
              verifyRes = await call('ai_provider_test', id);
              if (verifyRes && verifyRes.status === 'connected') await call('ai_provider_activate', id);
              latestSt = await call('ai_provider_status');
              const ent = latestSt && Array.isArray(latestSt.providers) ? latestSt.providers.find(x => x.id === id) : null;
              if (ent && ent.name) name = ent.name;
              await refreshAIChatProvider();
            } catch (err) { verifyErr = err; }
          }, { label: t('Vérification…'), savedLabel: t('Connecté'), silentError: true });
          if (verifyErr) {
            GT.error(verifyErr.message);
            await refreshAIAgentSection(latestSt, { syncModal: true, keepInputs: true }).catch(() => {});
          } else {
            const ok = !!(verifyRes && verifyRes.status === 'connected');
            await refreshAIAgentSection(latestSt, { syncModal: true, keepInputs: !ok });
            if (ok) GT.toast(t('{n} — connecté, moteur IA activé', { n: name }), { type: 'success' });
            else GT.toast((verifyRes && (verifyRes.message || verifyRes.reason)) || t('Erreur de connexion au fournisseur'), { type: 'error' });
          }
          return;
        }
        if (agActivate) {
          e.stopPropagation();
          try {
            const res = await call('ai_provider_activate', agActivate.dataset.agActivate);
            const ent = res && Array.isArray(res.providers) ? res.providers.find(x => x.id === agActivate.dataset.agActivate) : null;
            await refreshAIChatProvider();
            await refreshAIAgentSection(res);
            GT.toast(t('{n} — moteur IA activé', { n: (ent && ent.name) || agActivate.dataset.agActivate }), { type: 'success' });
          } catch (err) { GT.error(err.message); }
          return;
        }
        if (agDeactivate || agOffline) {
          e.stopPropagation();
          try {
            const res = await call('ai_provider_activate', null);
            await refreshAIChatProvider();
            await refreshAIAgentSection(res);
            GT.toast(t('Moteur IA désactivé — repli sur l’assistant local.'), { type: 'info' });
          } catch (err) { GT.error(err.message); }
          return;
        }
        if (agDisconnect) {
          const id = agDisconnect.dataset.agDisconnect;
          const st = (d && d.ai_agent) || {};
          const ent = (Array.isArray(st.providers) ? st.providers : []).find(x => x.id === id);
          const name = (ent && ent.name) || id;
          if (!await GT.confirm(t('Dissocier {n} ? La clé API et les réglages de ce fournisseur seront supprimés.', { n: name }), { danger: true, ok: t('Dissocier') })) return;
          try {
            const res = await call('ai_provider_disconnect', id);
            if (P.settings._aiModels) delete P.settings._aiModels[id];
            await refreshAIChatProvider();
            closeAIModal();
            await refreshAIAgentSection(res);
            GT.toast(t('{n} dissocié.', { n: name }), { type: 'info' });
          } catch (err) { GT.error(err.message); }
          return;
        }
        if (agRefresh) {
          try {
            await refreshAIAgentSection(null);
          } catch (err) { GT.error(err.message); }
          return;
        }
        if (agModels) {
          await loadAIModels(agModels.dataset.agModels);
          return;
        }
        if (agModelsClose) {
          const id = agModelsClose.dataset.agModelsClose;
          if (P.settings._aiModels) delete P.settings._aiModels[id];
          syncAIModalPanel(d.ai_agent, id, { keepInputs: true });
          return;
        }
        if (agPickModel) {
          const id = agPickModel.dataset.agPickModel;
          const mid = agPickModel.dataset.modelId || '';
          const scope = e.target.closest('.gt-ag-modal') || root;
          const selEl = $(`[data-ag-model="${id}"]`, scope);
          const customEl = $(`[data-ag-model-custom="${id}"]`, scope);
          if (selEl && mid) {
            const hasOpt = Array.from(selEl.options).some(o => o.value === mid);
            if (hasOpt) {
              selEl.value = mid;
              if (customEl) { customEl.disabled = true; customEl.value = ''; }
            } else {
              selEl.value = '__custom__';
              if (customEl) { customEl.disabled = false; customEl.value = mid; }
            }
          }
          updateAIModelSelectionUI(scope, id, mid);
          return;
        }
        if (agClose) {
          closeAIModal();
          return;
        }
        if (agOpenModels) {
          e.preventDefault();
          e.stopPropagation();
          const id = agOpenModels.dataset.agOpenModels;
          openAIModal(id);
          await loadAIModels(id);
          return;
        }
        if (agOpen) {
          e.preventDefault();
          openAIModal(agOpen.dataset.agOpen);
        }
      };
      root.addEventListener('click', handleAIProviderClick);
      if ((P.settings._tab || 'farm') === 'ai_agent' && P.settings._aiAgentSel) {
        openAIModal(P.settings._aiAgentSel);
      }
    },
    _bindAddons(root) {
      root.addEventListener('click', async e => {
        if (e.target.closest('[data-set-new-widget]')) {
          const sel = $('#gt-set-tpl-theme', root);
          const theme = (sel && sel.value) || 'glass';
          try {
            await call('addon_create_widget_template', theme, '', '', true);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.toast(t('Modèle widget créé ({th}).', { th: theme }), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
          return;
        }
        if (e.target.closest('[data-set-addons-refresh]')) {
          try {
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.refresh();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const addToggleBtn = e.target.closest('[data-set-addon-toggle]');
        if (addToggleBtn) {
          const id = addToggleBtn.dataset.setAddonToggle;
          const en = addToggleBtn.dataset.next === '1';
          try {
            await call('addon_toggle', id, en);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.toast(en ? t('Addon activé.') : t('Addon désactivé.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const addUninstallBtn = e.target.closest('[data-set-addon-uninstall]');
        if (addUninstallBtn) {
          const id = addUninstallBtn.dataset.setAddonUninstall;
          const title = addUninstallBtn.dataset.addonTitle || id;
          const ok = await GT.confirm(t('Désinstaller définitivement l’addon « {name} » ?', { name: title }), { danger: true, ok: t('Désinstaller') });
          if (!ok) return;
          try {
            await call('addon_remove', id);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.toast(t('Addon désinstallé.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const addFixBtn = e.target.closest('[data-set-addon-fix]');
        if (addFixBtn) {
          const fnFix = (window.GT && GT.fixAddonWithAgent) || (window.AppCommon && AppCommon.fixAddonWithAgent);
          if (fnFix) {
            await fnFix({
              id: addFixBtn.dataset.setAddonFix,
              name: addFixBtn.dataset.addonTitle || addFixBtn.dataset.setAddonFix,
              error: addFixBtn.dataset.addonErr || '',
              enabled: addFixBtn.dataset.addonEn === '1',
            });
          }
          return;
        }
        const setAprBtn = e.target.closest('[data-set-apr-ok], [data-set-apr-no]');
        if (setAprBtn) {
          const approveId = setAprBtn.dataset.setAprOk || setAprBtn.dataset.setAprNo;
          const decision = setAprBtn.dataset.setAprOk ? 'approve' : 'reject';
          try {
            await call('ai_harness_approve', approveId, decision);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.toast(decision === 'approve' ? t('Action approuvée.') : t('Action rejetée.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        }
      });
      root.addEventListener('change', async e => {
        const themeSel = e.target.closest('[data-set-addon-theme]');
        if (themeSel) {
          const id = themeSel.dataset.setAddonTheme;
          const th = themeSel.value || 'glass';
          try {
            await call('addon_set_theme', id, th);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.toast(t('Thème appliqué ({th}).', { th: th }), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        }
      });
    },
  });
})();
