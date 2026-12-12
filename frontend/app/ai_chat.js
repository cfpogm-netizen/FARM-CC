/* Assistant IA multi-fournisseurs (OpenAI / Google Gemini / Anthropic Claude) :
 * sélecteur de moteur + bandeau d'état dans le tiroir de chat. La
 * configuration des providers (clés chiffrées côté serveur — seules des
 * valeurs masquées arrivent ici) vit dans l'onglet « AI Agent » de la page
 * Paramètres (pages/settings.js) ; le bouton engrenage du bandeau y renvoie.
 * Inclusion des données de ferme, suggestions, sessions et provenance des
 * réponses. Porté depuis l'app phone dans le web UI du serveur ; l'assistant
 * local hors ligne (app/assistant.js) reste le repli quand aucun moteur
 * n'est actif.
 *
 * Noms partagés via globalThis.AppCommon (AC) ; DOIT être chargé après
 * app/assistant.js (hooks AC.onAssistantRendered / AC.aiChatSend).
 */
(function () {
  'use strict';
  const AC = globalThis.AppCommon;
  if (!AC) return; // app/core.js non chargé
  const { $, GT, esc, raw, html, t } = AC;

  const AI_ENGINE_KEY = 'gt_ai_engine_v1';
  const AI_LAST_PROV_KEY = 'gt_ai_last_provider_v1';
  const AI_FARM_DATA_KEY = 'gt_ai_farm_data_v1';
  const AI_SESSIONS_KEY = 'gt_ai_sessions_v1';
  const PROVIDERS = [
    { id: 'openai', label: 'OpenAI' },
    { id: 'gemini', label: 'Google Gemini' },
    { id: 'claude', label: 'Anthropic Claude' },
  ];
  const AI_PROVIDER_IDS = PROVIDERS.map(p => p.id);

  const aiChatState = {
    engine: null,          // id de fournisseur actif (ou null = local)
    lastProvider: null,    // dernier fournisseur utilisateur connu (pour bascule Local <-> Agent)
    status: null,          // dernière réponse de ai_provider_status
    farmData: true,        // inclure le collecteur de données de ferme
    suggestions: [],       // ai_chat_suggestions (par langue)
    busy: false,
    serverSessions: [],    // ai_chat_sessions (historique serveur)
    _sessLoadedFor: null,
    _sessNeedsRefresh: true,
    sessions: {},          // provider -> session_id (localStorage)
  };

  /* ------------------------------------------------ état persistant local */
  function readJSON(key, fallback) {
    try {
      const v = JSON.parse(localStorage.getItem(key));
      return (v && typeof v === 'object') ? v : fallback;
    } catch (e) { return fallback; }
  }
  function writeJSON(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* stockage indisponible */ }
  }
  function loadAIState() {
    let eng = null;
    let lastP = null;
    try { eng = JSON.parse(localStorage.getItem(AI_ENGINE_KEY) || 'null'); } catch (e) { eng = null; }
    try { lastP = JSON.parse(localStorage.getItem(AI_LAST_PROV_KEY) || 'null'); } catch (e) { lastP = null; }
    aiChatState.engine = AI_PROVIDER_IDS.indexOf(eng) >= 0 ? eng : null;
    aiChatState.lastProvider = AI_PROVIDER_IDS.indexOf(lastP) >= 0 ? lastP : aiChatState.engine;
    try { aiChatState.farmData = localStorage.getItem(AI_FARM_DATA_KEY) !== '0'; } catch (e) { aiChatState.farmData = true; }
    aiChatState.sessions = readJSON(AI_SESSIONS_KEY, {});
  }
  loadAIState();
  function saveAIEngine() { writeJSON(AI_ENGINE_KEY, aiChatState.engine || null); }
  function saveLastProvider() { writeJSON(AI_LAST_PROV_KEY, aiChatState.lastProvider || null); }
  function saveFarmDataPref() { try { localStorage.setItem(AI_FARM_DATA_KEY, aiChatState.farmData ? '1' : '0'); } catch (e) { /* stockage indisponible */ } }
  function saveSessions() { writeJSON(AI_SESSIONS_KEY, aiChatState.sessions); }

  /* ------------------------------------------------------ vues de providers */
  function providerStatus(id) {
    const list = (aiChatState.status && Array.isArray(aiChatState.status.providers)) ? aiChatState.status.providers : [];
    for (let i = 0; i < list.length; i++) if (list[i] && list[i].id === id) return list[i];
    const def = PROVIDERS.find(x => x.id === id);
    return def ? { id: def.id, name: def.label, configured: false, active: false, model: '',
                   masked_key: null, models: [], default_model: '', default_base_url: '', base_url: '', last_test: null } : null;
  }

  function providerName(id) {
    const p = providerStatus(id);
    if (p && p.name) return p.name;
    const def = PROVIDERS.find(x => x.id === id);
    return def ? def.label : String(id || '');
  }

  function resolveUserProvider() {
    const st = aiChatState.status;
    const list = (st && Array.isArray(st.providers)) ? st.providers : [];
    const activeId = st && AI_PROVIDER_IDS.indexOf(st.active_provider) >= 0 ? st.active_provider : null;
    if (activeId) {
      const ap = list.find(x => x.id === activeId);
      if (!list.length || (ap && ap.configured)) return activeId;
    }
    if (aiChatState.lastProvider) {
      const lp = list.find(x => x.id === aiChatState.lastProvider);
      if (lp && lp.configured) return lp.id;
    }
    const connected = list.find(x => x && x.configured && x.last_test && x.last_test.status === 'connected');
    if (connected) return connected.id;
    const configured = list.find(x => x && x.configured);
    if (configured) return configured.id;
    return null;
  }

  function statusInfo() {
    const eng = aiChatState.engine;
    if (!eng) return { cls: 'off', label: t('Local') };
    const p = providerStatus(eng);
    const name = providerName(eng);
    if (!p || !p.configured) return { cls: 'none', label: t('Aucune clé configurée') };
    const lt = p.last_test || {};
    if (lt.status === 'connected') return { cls: 'on', label: name + ' · ' + t('Connecté') };
    if (lt.status === 'error') return { cls: 'err', label: name + ' · ' + t('Erreur') };
    return { cls: 'ready', label: name };
  }

  async function refreshAIStatus() {
    try {
      const res = await Bridge.call('ai_provider_status');
      if (res) {
        aiChatState.status = res;
        // Le serveur est la source de vérité : les réglages peuvent changer le
        // fournisseur actif (y compris le retour à l'assistant local).
        aiChatState.engine = AI_PROVIDER_IDS.indexOf(res.active_provider) >= 0
          ? res.active_provider : null;
        if (aiChatState.engine) {
          aiChatState.lastProvider = aiChatState.engine;
          saveLastProvider();
        }
        saveAIEngine();
      }
      return res;
    } catch (e) { /* non bloquant */ }
    return null;
  }

  async function loadAISuggestions() {
    try {
      const lang = (typeof I18N !== 'undefined' && I18N.lang) ? I18N.lang : 'fr';
      const res = await Bridge.call('ai_chat_suggestions', lang);
      if (res && Array.isArray(res.suggestions)) aiChatState.suggestions = res.suggestions;
    } catch (e) { aiChatState.suggestions = []; }
  }

  async function loadAISessions() {
    try {
      const res = await Bridge.call('ai_chat_sessions', 30);
      aiChatState.serverSessions = (res && Array.isArray(res.sessions)) ? res.sessions : [];
    } catch (e) { aiChatState.serverSessions = []; }
  }

  /* -------------------------------------------------------------- sessions */
  function newSession(prov) {
    const key = prov || 'default';
    aiChatState.sessions[key] = 'ai-' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    saveSessions();
    return aiChatState.sessions[key];
  }

  function currentSessionId(prov) {
    const S = AC.assistantState;
    if (!prov) return (S && S.activeId) || 'default';
    // Une conversation locale liée à une session serveur reprend cette session.
    const convs = (S && Array.isArray(S.conversations)) ? S.conversations : [];
    const active = convs.find(c => c.id === S.activeId) || null;
    if (active && active.aiSession && (!active.aiProvider || active.aiProvider === prov)) {
      return active.aiSession;
    }
    let candidate = aiChatState.sessions[prov];
    if (!candidate || convs.some(c => c !== active && c.aiSession === candidate)) {
      candidate = newSession(prov);
    }
    return candidate;
  }

  /* ------------------------------------------------------------- moteur IA */
  /* La configuration des fournisseurs (clé, modèle, URL, vérification)
   * vit dans l'onglet « AI Agent » de la page Paramètres ; ce module
   * n'en garde que le sélecteur de moteur et l'état du bandeau. */
  function openAIProviderSettings(prov) {
    const PC = globalThis.PageCommon;
    try {
      if (PC && PC.P && PC.P.settings) {
        PC.P.settings._tab = 'ai_agent';
        PC.P.settings._aiAgentSel = (typeof prov === 'string' && prov) ? prov : '';
      }
    } catch (er) { /* PageCommon pas encore chargé */ }
    if (location.hash === '#/settings') AC.render();
    else location.hash = '#/settings';
  }

  async function setEngine(id) {
    const S = AC.assistantState;
    if (S.busy) return;
    let next = null;
    if (id === 'agent') {
      if (!aiChatState.status) await refreshAIStatus();
      next = resolveUserProvider();
      if (!next) {
        GT.toast(t('Aucun fournisseur configuré. Configurez votre clé API dans Agent Settings.'), { type: 'warning' });
        AC.renderAssistantDrawer();
        openAIProviderSettings('');
        return;
      }
    } else if (id === 'local' || !id) {
      if (aiChatState.engine) {
        aiChatState.lastProvider = aiChatState.engine;
        saveLastProvider();
      }
      next = null;
    } else {
      next = AI_PROVIDER_IDS.indexOf(id) >= 0 ? id : null;
    }
    if (next === aiChatState.engine) {
      AC.renderAssistantDrawer();
      return;
    }
    try {
      await Bridge.call('ai_provider_activate', next);
    } catch (er) {
      // Fournisseur non configuré : renvoyer vers l'onglet « AI Agent ».
      if (next) {
        GT.toast(t('Clé API manquante. Saisissez votre clé pour ce fournisseur.'), { type: 'warning' });
        AC.renderAssistantDrawer();
        openAIProviderSettings(next);
      }
      return;
    }
    aiChatState.engine = next;
    if (next) {
      aiChatState.lastProvider = next;
      aiChatState._sessNeedsRefresh = true;
      saveLastProvider();
    }
    saveAIEngine();
    if (next && !aiChatState.suggestions.length) loadAISuggestions();
    if (next) loadAISessions();
    await refreshAIStatus();
    AC.renderAssistantDrawer();
  }

  /* ---------------------------------------------- écran d'attente construction */
  const BUILD_PHASE_LABELS = {
    building: 'Construction en cours',
    scaffolding: 'Préparation',
    writing: 'Écriture du code',
    verifying: 'Vérification',
    testing: 'Tests automatisés du code',
    finalizing: 'Finalisation',
  };
  const BUILD_LOCKED_SELECTORS = ['#app', '#dlg', '#gt-assistant-drawer', '#toasts'];
  let buildOverlayActive = false;
  let buildGuardInstalled = false;

  const BUILD_SVG = raw(
    '<svg class="gt-build-svg" viewBox="0 0 140 120" aria-hidden="true">'
    + '<rect class="gt-build-grid" x="14" y="14" width="112" height="92" rx="14" />'
    + '<g class="gt-build-base"><polygon points="70,66 106,82 70,98 34,82" /></g>'
    + '<g class="gt-build-block gt-bb-1">'
    + '  <polygon class="gt-face-top" points="52,50 70,42 88,50 70,58" />'
    + '  <polygon class="gt-face-l" points="52,50 70,58 70,76 52,68" />'
    + '  <polygon class="gt-face-r" points="88,50 70,58 70,76 88,68" />'
    + '</g>'
    + '<g class="gt-build-block gt-bb-2">'
    + '  <polygon class="gt-face-top" points="36,38 54,30 72,38 54,46" />'
    + '  <polygon class="gt-face-l" points="36,38 54,46 54,62 36,54" />'
    + '  <polygon class="gt-face-r" points="72,38 54,46 54,62 72,54" />'
    + '</g>'
    + '<g class="gt-build-block gt-bb-3">'
    + '  <polygon class="gt-face-top gt-accent-top" points="68,26 86,18 104,26 86,34" />'
    + '  <polygon class="gt-face-l gt-accent-l" points="68,26 86,34 86,50 68,42" />'
    + '  <polygon class="gt-face-r gt-accent-r" points="104,26 86,34 86,50 104,42" />'
    + '</g>'
    + '</svg>'
  );

  function blockKeyEvent(ev) {
    if (!buildOverlayActive) return;
    ev.preventDefault();
    ev.stopPropagation();
  }

  function blockPointerOutsideOverlay(ev) {
    if (!buildOverlayActive) return;
    const ov = document.getElementById('gt-build-overlay');
    if (ov && ov.contains(ev.target)) {
      ev.stopPropagation();
      return;
    }
    ev.preventDefault();
    ev.stopPropagation();
  }

  function setBackgroundInert(locked) {
    BUILD_LOCKED_SELECTORS.forEach(sel => {
      const el = document.querySelector(sel);
      if (!el) return;
      if (locked) {
        if (!el.hasAttribute('data-gt-prev-aria')) {
          el.setAttribute('data-gt-prev-aria', el.getAttribute('aria-hidden') || '');
        }
        el.setAttribute('aria-hidden', 'true');
        if ('inert' in el) el.inert = true;
      } else {
        const prev = el.getAttribute('data-gt-prev-aria');
        el.removeAttribute('data-gt-prev-aria');
        if (prev) el.setAttribute('aria-hidden', prev);
        else el.removeAttribute('aria-hidden');
        if ('inert' in el) el.inert = false;
      }
    });
  }

  function installBuildGuards() {
    if (buildGuardInstalled) return;
    buildGuardInstalled = true;
    ['keydown', 'keypress', 'keyup'].forEach(evt => document.addEventListener(evt, blockKeyEvent, true));
    ['mousedown', 'pointerdown', 'touchstart', 'wheel'].forEach(evt => document.addEventListener(evt, blockPointerOutsideOverlay, { capture: true, passive: false }));
  }

  function removeBuildGuards() {
    if (!buildGuardInstalled) return;
    buildGuardInstalled = false;
    ['keydown', 'keypress', 'keyup'].forEach(evt => document.removeEventListener(evt, blockKeyEvent, true));
    ['mousedown', 'pointerdown', 'touchstart', 'wheel'].forEach(evt => document.removeEventListener(evt, blockPointerOutsideOverlay, { capture: true, passive: false }));
  }

  function ensureBuildOverlayEl() {
    let ov = document.getElementById('gt-build-overlay');
    if (ov) return ov;
    ov = document.createElement('div');
    ov.id = 'gt-build-overlay';
    ov.className = 'gt-build-overlay';
    ov.setAttribute('role', 'alertdialog');
    ov.setAttribute('aria-modal', 'true');
    ov.setAttribute('aria-live', 'assertive');
    ov.setAttribute('aria-labelledby', 'gt-build-msg-text');
    ov.setAttribute('tabindex', '-1');
    ov.hidden = true;
    ov.innerHTML = html`
      <div class="gt-build-stage">
        <div class="gt-build-anim">${BUILD_SVG}</div>
        <p id="gt-build-msg-text" class="gt-build-msg">The client is building your order; please wait.</p>
        <p class="gt-build-sub" data-build-sub></p>
      </div>`.s;
    document.body.appendChild(ov);
    return ov;
  }

  function formatBuildSub(info) {
    const o = (info && typeof info === 'object') ? info : {};
    const phaseKey = BUILD_PHASE_LABELS[String(o.phase || '').toLowerCase()] || 'Construction en cours';
    const lang = (typeof I18N !== 'undefined' && I18N.lang) ? I18N.lang : 'fr';
    const baseTr = t('The client is building your order; please wait.');
    const parts = [];
    if (baseTr && baseTr !== 'The client is building your order; please wait.') parts.push(baseTr);
    else if (lang === 'fr') parts.push('Le client prépare votre demande ; veuillez patienter.');
    parts.push(t(phaseKey));
    if (o.addon_id) parts.push(String(o.addon_id));
    return parts.filter(Boolean).join(' · ');
  }

  function setBuildOverlay(active, info) {
    const on = !!active;
    const ov = ensureBuildOverlayEl();
    const subEl = ov.querySelector('[data-build-sub]');
    if (on) {
      if (subEl) subEl.textContent = formatBuildSub(info);
      if (!buildOverlayActive) {
        buildOverlayActive = true;
        document.documentElement.classList.add('gt-is-building');
        setBackgroundInert(true);
        installBuildGuards();
        ov.hidden = false;
        try {
          if (document.activeElement && typeof document.activeElement.blur === 'function') {
            document.activeElement.blur();
          }
          ov.focus({ preventScroll: true });
        } catch (e) { /* non bloquant */ }
      }
    } else if (buildOverlayActive || !ov.hidden) {
      buildOverlayActive = false;
      ov.hidden = true;
      removeBuildGuards();
      setBackgroundInert(false);
      document.documentElement.classList.remove('gt-is-building');
    }
  }

  /* ---------------------------------------------------------- envoi d'un msg */
  async function sendAIChatMessage(text) {
    const S = AC.assistantState;
    if (S.busy || aiChatState.busy || !text) return;
    const prov = aiChatState.engine;
    S.messages.push({ role: 'user', text, action: 'ai_user', confidence: null, data: { ai_provider: prov || '' } });
    const conv = AC.syncAssistantConversation();
    const sid = currentSessionId(prov);
    if (conv && prov) {
      conv.aiSession = sid;
      conv.aiProvider = prov;
      AC.saveAssistantConversations();
    }
    S.historyOpen = false;
    S.renamingId = null;
    S.busy = true;
    aiChatState.busy = true;
    AC.renderAssistantDrawer();
    const pendingMsg = { role: 'bot', text: t('Vérification…'), action: 'ai_pending', confidence: null, data: { ai_pending: true, ai_provider: prov || '' } };
    S.messages.push(pendingMsg);
    AC.renderAssistantDrawer();
    let firstPollTimer = null;
    let pollTimer = null;
    let pollBusy = false;
    const checkBuildStatus = async () => {
      if (pollBusy || !aiChatState.busy) return;
      pollBusy = true;
      try {
        const st = await Bridge.call('ai_harness_build_status');
        if (!aiChatState.busy) return;
        if (st && st.active) setBuildOverlay(true, st);
        else if (buildOverlayActive) setBuildOverlay(false);
      } catch (e) { /* non bloquant */ } finally {
        pollBusy = false;
      }
    };
    firstPollTimer = setTimeout(checkBuildStatus, 80);
    pollTimer = setInterval(checkBuildStatus, 220);
    try {
      const res = await Bridge.call('ai_chat_send', text, sid, aiChatState.farmData, prov || null);
      const pidx = S.messages.indexOf(pendingMsg);
      if (pidx >= 0) S.messages.splice(pidx, 1);
      if (res && res.error) {
        // Erreur côté fournisseur : l'erreur est affichée + repli hors ligne fourni.
        S.messages.push({ role: 'bot', text: res.error + ' (' + (res.reason || 'ai_error') + ')', action: 'ai_error', confidence: null, data: { ai_provider: prov || '' } });
        if (res.fallback && res.fallback.reply) {
          S.messages.push({
            role: 'bot',
            text: res.fallback.reply,
            action: res.fallback.action || 'fallback',
            confidence: res.fallback.confidence != null ? res.fallback.confidence : null,
            data: Object.assign({}, res.fallback.data || {}, { ai_fallback: true }),
          });
        } else {
          S.messages.push({ role: 'bot', text: t('Réponse IA indisponible — vérifiez la clé ou le modèle configuré.'), action: 'ai_unavailable', confidence: null, data: {} });
        }
      } else if (res && res.engine === 'ai') {
        S.messages.push({
          role: 'bot',
          text: res.reply || t('Réponse IA indisponible — vérifiez la clé ou le modèle configuré.'),
          action: 'ai_reply',
          confidence: null,
          data: {
            ai_provider: res.provider || prov || '',
            ai_model: res.model || '',
            ai_rounds: res.rounds,
            ai_provenance: res.datasets_used || [],
            ai_harness: res.harness || null,
          },
        });
        if (res.session_id && prov) { aiChatState.sessions[prov] = res.session_id; saveSessions(); }
        if (res.harness && ((res.harness.addons_touched || []).length || (res.harness.pending_approvals || []).length)) {
          if (GT.addons && GT.addons.refresh) GT.addons.refresh().then(() => GT.buildNav && GT.buildNav());
        }
      } else {
        // Repli hors ligne automatique (assistant local, comportement existant).
        const off = res || {};
        S.messages.push({
          role: 'bot',
          text: off.reply || t('Aucune réponse.'),
          action: off.action || 'fallback',
          confidence: off.confidence != null ? off.confidence : null,
          data: Object.assign({}, off.data || {}, { ai_offline: true }),
        });
        if (prov) GT.toast(t('Repli hors ligne effectué'), { type: 'info' });
        if (off.session_id && !prov) { aiChatState.sessions.default = off.session_id; saveSessions(); }
      }
    } catch (er) {
      const pidx = S.messages.indexOf(pendingMsg);
      if (pidx >= 0) S.messages.splice(pidx, 1);
      S.messages.push({ role: 'bot', text: (er && er.message) || t('Erreur lors de l’opération'), action: 'error', confidence: null, data: {} });
    } finally {
      if (firstPollTimer) { clearTimeout(firstPollTimer); firstPollTimer = null; }
      if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
      setBuildOverlay(false);
      S.busy = false;
      aiChatState.busy = false;
      aiChatState._sessNeedsRefresh = true;
      AC.syncAssistantConversation();
      AC.renderAssistantDrawer();
      refreshAIStatus();
    }
  }

  /* ---------------------------------------------------------- bandeau moteur */
  const GEAR_SVG = raw('<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3.2"/><path d="M19.4 15a1.7 1.7 0 0 0 .34 1.87l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.7 1.7 0 0 0-1.87-.34 1.7 1.7 0 0 0-1.04 1.55V21a2 2 0 1 1-4 0v-.09a1.7 1.7 0 0 0-1.04-1.55 1.7 1.7 0 0 0-1.87.34l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.7 1.7 0 0 0 .34-1.87v-.08a1.7 1.7 0 0 0-1.55-1H3a2 2 0 1 1 0-4h.09a1.7 1.7 0 0 0 1.55-1.04 1.7 1.7 0 0 0-.34-1.87l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.7 1.7 0 0 0 1.87.34h.08a1.7 1.7 0 0 0 1-1.55V3a2 2 0 1 1 4 0v.09a1.7 1.7 0 0 0 1 1.55 1.7 1.7 0 0 0 1.87-.34l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.7 1.7 0 0 0-.34 1.87v.08a1.7 1.7 0 0 0 1.55 1H21a2 2 0 1 1 0 4h-.09a1.7 1.7 0 0 0-1.51 1.04z"/></svg>');

  function aiStripHTML() {
    const st = statusInfo();
    const isAgent = !!aiChatState.engine;
    const opts = [
      html`<option value="local" ${!isAgent ? raw('selected') : ''}>${t('Local')}</option>`,
      html`<option value="agent" ${isAgent ? raw('selected') : ''}>${t('Agent')}</option>`,
    ];
    return html`
      <div class="gt-ai-strip" role="group" aria-label="${t('Moteur IA')}">
        <span class="gt-ai-label">${t('Moteur IA')}</span>
        <select class="gt-ai-select" data-ai-engine aria-label="${t('Moteur IA')}">${opts}</select>
        <span class="gt-ai-status ${st.cls}" data-ai-status><i></i>${esc(st.label)}</span>
        <label class="gt-ai-farmdata" title="${t('Inclure les données de la ferme dans les réponses')}">
          <input type="checkbox" data-ai-farmdata ${aiChatState.farmData ? raw('checked') : ''}>
          <span>${t('Données de la ferme')}</span>
        </label>
        <span class="gt-ai-spacer"></span>
        <button type="button" class="gt-ai-btn" data-ai-new-session title="${t('Nouvelle session IA')}" aria-label="${t('Nouvelle session IA')}">${GT.icon('plus')}</button>
        <button type="button" class="gt-ai-btn" data-ai-clear title="${t('Effacer l’historique IA')}" aria-label="${t('Effacer l’historique IA')}">${GT.icon('trash')}</button>
        <button type="button" class="gt-ai-btn" data-ai-config title="${t('Paramètres de l’IA (onglet AI Agent)')}" aria-label="${t('Paramètres de l’IA (onglet AI Agent)')}">${GEAR_SVG}</button>
      </div>`;
  }

  function bindAIStrip(strip) {
    const sel = $('[data-ai-engine]', strip);
    if (sel) sel.onchange = () => setEngine(sel.value || 'local');
    const farm = $('[data-ai-farmdata]', strip);
    if (farm) farm.onchange = () => { aiChatState.farmData = !!farm.checked; saveFarmDataPref(); };
    const ns = $('[data-ai-new-session]', strip);
    if (ns) ns.onclick = startNewAIChat;
    const cl = $('[data-ai-clear]', strip);
    if (cl) cl.onclick = clearAIHistory;
    const cfg = $('[data-ai-config]', strip);
    if (cfg) cfg.onclick = () => {
      openAIProviderSettings(aiChatState.engine || resolveUserProvider() || '');
    };
  }

  /* -------------------------------------------- création / effacement / suppr */
  async function purgeBackendSession(sid) {
    if (!sid) return;
    await Bridge.call('ai_chat_clear', sid);
    aiChatState.serverSessions = (aiChatState.serverSessions || []).filter(s => s.id !== sid);
    Object.keys(aiChatState.sessions || {}).forEach(k => {
      if (aiChatState.sessions[k] === sid) newSession(k);
    });
  }

  function startNewAIChat() {
    const S = AC.assistantState;
    if (S.busy || aiChatState.busy) return;
    AC.newAssistantConversation();
    AC.renderAssistantDrawer();
    const inp = document.getElementById('gt-asst-input');
    if (inp) setTimeout(() => inp.focus(), 30);
    GT.toast(t(aiChatState.engine ? 'Nouvelle session IA' : 'Nouvelle conversation'), { type: 'info' });
  }

  async function clearAIHistory() {
    const S = AC.assistantState;
    if (S.busy || aiChatState.busy) return;
    const prov = aiChatState.engine;
    const active = AC.activeAssistantConversation
      ? AC.activeAssistantConversation()
      : (S.conversations || []).find(c => c.id === S.activeId);
    const sid = (active && active.aiSession) || (prov ? currentSessionId(prov) : (active ? active.id : ''));
    const ok = await GT.confirm(t(prov ? 'Effacer l’historique IA ?' : 'Supprimer cette conversation ?'), { danger: true, ok: t('Effacer') });
    if (!ok) return;
    try {
      if (sid && (prov || (active && active.aiSession))) {
        await purgeBackendSession(sid);
      }
      if (prov) newSession(prov);
      if (active) {
        active.messages = [];
        active.title = '';
        active.updatedAt = Date.now();
        active.aiSession = prov ? aiChatState.sessions[prov] : '';
        active.aiProvider = prov || '';
        S.messages = active.messages;
      } else {
        S.messages = [];
      }
      S.historyOpen = false;
      S.renamingId = null;
      AC.saveAssistantConversations();
      AC.renderAssistantDrawer();
      GT.toast(t('Effacé.'), { type: 'info' });
    } catch (er) {
      GT.error((er && er.message) || t('Erreur lors de l’opération'));
    }
  }

  async function deleteAISession(sid) {
    const S = AC.assistantState;
    if (!sid || S.busy || aiChatState.busy) return;
    const ok = await GT.confirm(t('Supprimer cette conversation ?'), { danger: true, ok: t('Supprimer') });
    if (!ok) return;
    try {
      await purgeBackendSession(sid);
      const linked = (S.conversations || []).filter(c => c.id === sid || c.aiSession === sid);
      if (linked.length) {
        const wasActive = linked.some(c => c.id === S.activeId);
        S.conversations = S.conversations.filter(c => c.id !== sid && c.aiSession !== sid);
        if (S.renamingId === sid) S.renamingId = null;
        if (wasActive) {
          const next = AC.sortAssistantConversations(S.conversations)[0];
          if (next) {
            S.activeId = next.id;
            S.messages = next.messages;
          } else {
            S.activeId = null;
            S.messages = [];
          }
        }
        AC.saveAssistantConversations();
      }
      AC.renderAssistantDrawer();
      GT.toast(t('Effacé.'), { type: 'info' });
    } catch (er) {
      GT.error((er && er.message) || t('Erreur lors de l’opération'));
    }
  }

  /* ---------------------------------------------- sessions serveur (lecture) */
  async function openAISession(sess) {
    const S = AC.assistantState;
    if (!sess || S.busy) return;
    try {
      const res = await Bridge.call('ai_chat_history', sess.id, 100);
      const msgs = ((res && res.messages) || []).map(m => ({
        role: m.role === 'user' ? 'user' : 'bot',
        text: String(m.content || ''),
        action: m.role === 'user' ? 'ai_user' : ((m.provider) ? 'ai_reply' : 'offline'),
        confidence: null,
        data: {
          ai_provider: String(m.provider || ''),
          ai_model: String(m.model || ''),
          ai_provenance: Array.isArray(m.datasets_used) ? m.datasets_used : [],
          ai_harness: m.harness || null,
          ai_offline: !m.provider,
          created_at: String(m.created_at || ''),
        },
      }));
      let conv = S.conversations.find(c => c.id === sess.id);
      if (!conv) {
        const now = Date.now();
        conv = { id: sess.id, title: String(sess.title || ''), pinned: false, createdAt: now, updatedAt: now,
                 messages: [], aiSession: sess.id, aiProvider: sess.provider || '' };
        S.conversations.push(conv);
      }
      conv.messages = msgs;
      conv.aiSession = sess.id;
      conv.aiProvider = sess.provider || '';
      if (sess.title) conv.title = String(sess.title);
      AC.selectAssistantConversation(sess.id);
      if (sess.provider && AI_PROVIDER_IDS.indexOf(sess.provider) >= 0) {
        aiChatState.engine = sess.provider;
        saveAIEngine();
      }
      S.historyOpen = false;
      AC.renderAssistantDrawer();
    } catch (er) {
      GT.error((er && er.message) || t('Erreur lors de l’opération'));
    }
  }

  /* ------------------------------------------------------------ rendu hooks */
  function decorateAIBotMessages(drawer) {
    const S = AC.assistantState;
    if (!S) return;
    const msgEls = drawer.querySelectorAll('.gt-asst-msg');
    msgEls.forEach((msgEl, idx) => {
      const m = S.messages[idx];
      if (!m || m.role !== 'bot' || !m.data) return;
      const d = m.data;
      const provs = Array.isArray(d.ai_provenance) ? d.ai_provenance : [];
      const h = (d.ai_harness && typeof d.ai_harness === 'object') ? d.ai_harness : null;
      if (!d.ai_pending && !d.ai_provider && !provs.length && !d.ai_fallback && !d.ai_offline && !h) return;
      const bubble = msgEl.querySelector('.gt-asst-bubble');
      if (d.ai_pending) {
        if (bubble) bubble.classList.add('gt-ai-pending');
        return;
      }
      const oldMeta = msgEl.querySelector('.gt-ai-msg-meta');
      if (oldMeta) oldMeta.remove();
      const parts = [];
      if (d.ai_fallback) parts.push(html`<span class="gt-ai-note">${t('Repli hors ligne effectué')}</span>`);
      const provLabel = d.ai_provider ? providerName(d.ai_provider) : (d.ai_offline ? t('Hors ligne') : '');
      if (provLabel) {
        parts.push(html`<span class="gt-ai-badge">${esc(provLabel)}${d.ai_model ? ' · ' + esc(String(d.ai_model)) : ''}</span>`);
      }
      if (provs.length) {
        parts.push(html`
          <span class="gt-ai-prov">
            <span class="gt-ai-prov-label">${t('Sources de données utilisées')}</span>
            ${provs.map(pv => {
              const id = (pv && pv.dataset_id != null) ? pv.dataset_id : (typeof pv === 'string' ? pv : '');
              const cnt = (pv && pv.record_count != null) ? ' (' + pv.record_count + ')'
                : (pv && pv.dataset_count != null) ? ' (' + pv.dataset_count + ' jds)' : '';
              const bad = (pv && (pv.status === 'error' || pv.error)) ? ' ⚠' : '';
              return html`<span class="gt-ai-chip2">${esc(String(id))}${esc(cnt + bad)}</span>`;
            })}
          </span>`);
      }
      if (h && Array.isArray(h.office_files) && h.office_files.length) {
        parts.push(html`
          <span class="gt-ai-prov">
            <span class="gt-ai-prov-label">${t('Bureau IA')}</span>
            ${h.office_files.map(fp => {
              const rawName = String(fp || '').split('/').pop() || String(fp || '');
              const cleanName = rawName.replace(/\.md$/i, '').replace(/[_-]+/g, ' ').trim();
              return html`<button type="button" class="gt-ai-chip2 is-link" data-chat-office="${fp}">${cleanName || t('Rapport')}</button>`;
            })}
          </span>`);
      }
      if (h && Array.isArray(h.addons_touched) && h.addons_touched.length) {
        parts.push(html`
          <span class="gt-ai-prov">
            <span class="gt-ai-prov-label">${t('Addons')}</span>
            ${h.addons_touched.map(aid => html`<button type="button" class="gt-ai-chip2 is-link" data-chat-addons="${aid}">${aid}</button>`)}
          </span>`);
      }
      if (h && Array.isArray(h.pending_approvals) && h.pending_approvals.length) {
        h.pending_approvals.forEach(apr => {
          const aid = apr.approval_id || apr.id;
          if (!aid) return;
          const resolved = apr._resolved || '';
          parts.push(html`
            <div class="gt-chat-apr">
              <span>${apr.summary || apr.tool_name}</span>
              ${resolved ? html`<span class="gt-ai-badge">${resolved === 'approved' ? t('Approuvé') : t('Rejeté')}</span>` : html`
                <span class="gt-chat-apr-acts">
                  <button type="button" class="btn small primary" data-chat-apr="${aid}" data-dec="approve">${t('Approuver')}</button>
                  <button type="button" class="btn small danger" data-chat-apr="${aid}" data-dec="reject">${t('Rejeter')}</button>
                </span>`}
            </div>`);
        });
      }
      if (!parts.length) return;
      const meta = document.createElement('div');
      meta.className = 'gt-ai-msg-meta';
      meta.innerHTML = parts.join(' ');
      meta.querySelectorAll('[data-chat-office]').forEach(btn => {
        btn.onclick = () => {
          const PC = globalThis.PageCommon;
          if (PC && PC.P && PC.P.office) PC.P.office._selected = btn.dataset.chatOffice;
          if (location.hash === '#/office') AC.render();
          else location.hash = '#/office';
        };
      });
      meta.querySelectorAll('[data-chat-addons]').forEach(btn => {
        btn.onclick = () => {
          if (location.hash === '#/addons') AC.render();
          else location.hash = '#/addons';
        };
      });
      meta.querySelectorAll('[data-chat-apr]').forEach(btn => {
        btn.onclick = async () => {
          const aprId = btn.dataset.chatApr;
          const dec = btn.dataset.dec;
          try {
            const out = await Bridge.call('ai_harness_approve', aprId, dec);
            if (h && Array.isArray(h.pending_approvals)) {
              const target = h.pending_approvals.find(x => (x.approval_id || x.id) === aprId);
              if (target) target._resolved = out.status || (dec === 'approve' ? 'approved' : 'rejected');
            }
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            if (GT.buildNav) GT.buildNav();
            AC.syncAssistantConversation();
            AC.renderAssistantDrawer();
            if (GT.refresh) GT.refresh();
          } catch (err) {
            GT.error((err && err.message) || t('Erreur lors de l’opération'));
          }
        };
      });
      if (bubble) bubble.insertAdjacentElement('afterend', meta);
      else msgEl.insertBefore(meta, msgEl.firstChild);
    });
  }

  function onAssistantRendered(drawer) {
    if (!drawer || drawer.id !== 'gt-assistant-drawer') return;
    const S = AC.assistantState;
    const oldStrip = drawer.querySelector('.gt-ai-strip');
    if (oldStrip) oldStrip.remove();
    const oldChips = drawer.querySelector('.gt-ai-chips');
    if (oldChips) oldChips.remove();
    const oldSess = drawer.querySelector('.gt-ai-sessions');
    if (oldSess) oldSess.remove();

    /* Bandeau moteur. La configuration des fournisseurs vit dans
     * l'onglet « AI Agent » de la page Paramètres (bouton engrenage). */
    const host = document.createElement('div');
    host.innerHTML = html`${aiStripHTML()}`;
    const stripNode = host.querySelector('.gt-ai-strip');
    const head = drawer.querySelector('.gt-asst-head');
    if (head) head.insertAdjacentElement('afterend', stripNode);
    else drawer.insertBefore(stripNode, drawer.firstElementChild || null);
    bindAIStrip(stripNode);

    /* Suggestions rapides (provenance ai_chat_suggestions, par langue). */
    if (aiChatState.engine && aiChatState.suggestions.length && !S.historyOpen) {
      const chipsHost = document.createElement('div');
      chipsHost.className = 'gt-ai-chips';
      chipsHost.innerHTML = html`
        <span class="gt-ai-chips-label">${t('Suggestions IA')}</span>
        ${aiChatState.suggestions.map(s => html`<button type="button" class="gt-asst-chip" data-ai-chip="${s}">${s}</button>`)}`;
      const log = drawer.querySelector('.gt-asst-log');
      const form = drawer.querySelector('.gt-asst-form');
      if (log) log.insertAdjacentElement('beforebegin', chipsHost);
      else if (form) form.insertAdjacentElement('beforebegin', chipsHost);
      else drawer.appendChild(chipsHost);
      chipsHost.querySelectorAll('[data-ai-chip]').forEach(b => {
        b.onclick = () => { if (AC.sendAssistantMessage) AC.sendAssistantMessage(b.dataset.aiChip); };
      });
    }

    /* Historique des sessions serveur (panneau historique ouvert). */
    if (S.historyOpen && (aiChatState.engine || (aiChatState.serverSessions || []).length)) {
      if (aiChatState.engine && (aiChatState._sessNeedsRefresh || aiChatState.engine !== aiChatState._sessLoadedFor)) {
        aiChatState._sessNeedsRefresh = false;
        aiChatState._sessLoadedFor = aiChatState.engine;
        loadAISessions().then(() => {
          if (AC.assistantState.historyOpen) AC.renderAssistantDrawer();
        });
      }
      if ((aiChatState.serverSessions || []).length) {
        const histEl = drawer.querySelector('.gt-asst-history');
        if (histEl) {
          const curSid = currentSessionId(aiChatState.engine);
          const sectionHost = document.createElement('div');
          sectionHost.className = 'gt-ai-sessions';
          sectionHost.innerHTML = html`
            <div class="gt-ai-sessions-head">${t('Conversation IA')}</div>
            <div class="gt-ai-sessions-list">
              ${aiChatState.serverSessions.map(s => html`
                <div class="gt-asst-conv ${s.id === curSid ? 'is-active' : ''}">
                  <button type="button" class="gt-asst-conv-main" data-ai-session="${s.id}" title="${s.title || ''}">
                    <span class="gt-asst-conv-title">${s.title || providerName(s.provider) || t('Session IA')}</span>
                    <span class="gt-asst-conv-meta">${t('{n} message(s)', { n: Number(s.message_count) || 0 })}</span>
                  </button>
                  <div class="gt-asst-conv-acts">
                    <button type="button" data-ai-del-session="${s.id}" title="${t('Supprimer')}" aria-label="${t('Supprimer')}">${GT.icon('trash')}</button>
                  </div>
                </div>`)}</div>`;
          histEl.appendChild(sectionHost);
          sectionHost.querySelectorAll('[data-ai-session]').forEach(b => {
            b.onclick = () => openAISession(aiChatState.serverSessions.find(x => x.id === b.dataset.aiSession));
          });
          sectionHost.querySelectorAll('[data-ai-del-session]').forEach(b => {
            b.onclick = () => deleteAISession(b.dataset.aiDelSession);
          });
        }
      }
    }

    /* Provenance des réponses IA (badges + chips de sources). */
    decorateAIBotMessages(drawer);

    /* Initialisation paresseuse (statut + suggestions). */
    if (!aiChatState.status) {
      refreshAIStatus().then(res => {
        if (res && AC.assistantState.open) AC.renderAssistantDrawer();
      });
    }
    if (aiChatState.engine && !aiChatState.suggestions.length) loadAISuggestions();

    /* Garder le bas du journal visible après les injections. */
    const logEl = drawer.querySelector('#gt-asst-log');
    if (logEl) logEl.scrollTop = logEl.scrollHeight;
  }

  async function fixAddonWithAgent(addon) {
    if (!addon || !addon.id) return;
    const aid = String(addon.id);
    const title = String(addon.name || (GT.addons && GT.addons.titleOf && GT.addons.titleOf(addon)) || aid);
    const errMsg = String(addon.error || (GT.addons && GT.addons.clientError && GT.addons.clientError(aid)) || 'Erreur de validation');
    try {
      if (addon.enabled) {
        await Bridge.call('addon_toggle', aid, false);
        if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
        if (GT.buildNav) GT.buildNav();
        if (GT.refresh) GT.refresh();
      }
    } catch (e) { /* non bloquant */ }
    if (!aiChatState.status) await refreshAIStatus();
    if (!aiChatState.engine) {
      const prov = resolveUserProvider();
      if (!prov) {
        GT.toast(t('Aucun fournisseur configuré. Configurez votre clé API dans Agent Settings.'), { type: 'warning' });
        openAIProviderSettings('');
        return;
      }
      await setEngine('agent');
      if (!aiChatState.engine) return;
    }
    if (GT.toggleAssistant) await GT.toggleAssistant(true);
    AC.newAssistantConversation();
    AC.renderAssistantDrawer();
    const isAr = (typeof I18N !== 'undefined' && I18N.lang === 'ar');
    const prompt = isAr
      ? `الإضافة "${aid}" (${title}) تعرض الخطأ التالي:\n${errMsg}\n\nاستدعِ set_build_mode(building=true, addon_id='${aid}') ثم اقرأ الملفات داخل Addons/${aid}/ عبر addon_read_file (خصوصاً frontend/index.js و config.cfg)، ثم أصلح الكود عبر addon_write_file باستخدام GT.addons.register('${aid}', ...) بدون import أو export، ثم تحقق عبر addon_verify وشغّل اختبارات الكود عبر addon_test، وبعد نجاحها اطلب التفعيل عبر addon_request_enable ثم set_build_mode(building=false).`
      : `L'addon "${aid}" (${title}) affiche l'erreur suivante :\n${errMsg}\n\nAppelle set_build_mode(building=true, addon_id='${aid}'), lis les fichiers dans Addons/${aid}/ avec addon_read_file (notamment frontend/index.js et config.cfg), corrige le code via addon_write_file en utilisant GT.addons.register('${aid}', ...) sans import ni export, vérifie avec addon_verify puis exécute les tests via addon_test, et enfin demande la réactivation avec addon_request_enable avant set_build_mode(building=false).`;
    if (GT.askAssistant) return GT.askAssistant(prompt);
  }

  /* ------------------------------------------------------------- exports */
  function aiChatSend(text) { return sendAIChatMessage(text); }
  aiChatSend.useEngine = function () { return !!aiChatState.engine; };

  GT.fixAddonWithAgent = fixAddonWithAgent;
  GT.setBuildOverlay = setBuildOverlay;

  Object.assign(AC, {
    aiChatState: aiChatState,
    aiChatSend: aiChatSend,
    aiSetEngine: setEngine,
    aiNewSession: newSession,
    aiOpenSession: openAISession,
    aiDeleteSession: deleteAISession,
    fixAddonWithAgent: fixAddonWithAgent,
    setBuildOverlay: setBuildOverlay,
    onAssistantNewConversation: function (conv) {
      if (aiChatState.engine && conv) {
        conv.aiSession = newSession(aiChatState.engine);
        conv.aiProvider = aiChatState.engine;
      }
    },
    onAssistantClearConversation: async function (conv) {
      const prov = aiChatState.engine;
      const sid = (conv && conv.aiSession) || (prov ? currentSessionId(prov) : '');
      if (sid && (prov || (conv && conv.aiSession))) {
        await purgeBackendSession(sid);
      }
      if (prov) {
        const nextSid = newSession(prov);
        if (conv) {
          conv.aiSession = nextSid;
          conv.aiProvider = prov;
        }
      } else if (conv) {
        conv.aiSession = '';
        conv.aiProvider = '';
      }
    },
    onAssistantDeleteConversation: async function (conv) {
      if (!conv) return;
      const sid = conv.aiSession || ((aiChatState.serverSessions || []).some(s => s.id === conv.id) ? conv.id : '');
      if (sid) await purgeBackendSession(sid);
    },
    onAssistantHistoryOpened: function () {
      if (aiChatState.engine) aiChatState._sessNeedsRefresh = true;
    },
    aiRefreshStatus: async function () {
      await refreshAIStatus();
      if (AC.assistantState.open) AC.renderAssistantDrawer();
    },
    onAssistantRendered: onAssistantRendered,
    aiProviders: AI_PROVIDER_IDS,
  });
})();
