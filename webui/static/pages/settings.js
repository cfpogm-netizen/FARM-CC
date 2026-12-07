/* Page Réglages (globaux + connectivité) — extrait de pages.js (comportement inchangé). */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, icon, P, call, num, head, btn, section, SETTINGS_TABS, MOVED_TO_SPECIES_TABS } = PageCommon;

  P.settings = {
    title: () => t('Paramètres'),
    _tab: 'farm',
    _aiAgentSel: '',
    _aiModels: {},
    _devLangFilter: 'all',
    _devSelectedId: null,
    _devDraft: null,
    _devFocusField: 'content',
    _devTestQuery: '',
    _devTestRes: null,
    async load() {
      const [s, conn, training, catalog, aiAgent, addonRes, harnessRes] = await Promise.all([
        call('settings'),
        call('mobile_connectivity_state').catch(() => null),
        call('assistant_training_state', P.settings._devLangFilter || 'all').catch(() => null),
        call('catalog_state').catch(() => ({ animal_types: [], crop_types: [], icon_catalog: [] })),
        call('ai_provider_status').catch(() => null),
        call('addon_list').catch(() => ({ addons: [] })),
        call('ai_harness_state', null, 10).catch(() => ({ approvals: [] })),
      ]);
      return Object.assign({}, s, {
        connectivity: conn,
        training,
        catalog,
        ai_agent: aiAgent,
        addons_state: addonRes || { addons: [] },
        harness_state: harnessRes || { approvals: [] },
      });
    },
    unmount() {
      P.settings._aiAgentSel = '';
      P.settings._aiModels = {};
      if (P.settings._aiKeyHandler) {
        document.removeEventListener('keydown', P.settings._aiKeyHandler);
        P.settings._aiKeyHandler = null;
      }
      const modal = document.querySelector('.gt-ag-modal');
      if (modal) modal.remove();
    },
    view(d) {
      let tab = P.settings._tab || 'farm';
      if (MOVED_TO_SPECIES_TABS.has(tab)) {
        tab = 'animals';
        P.settings._tab = 'animals';
      }
      const notifSwitches = (d.switches || []).filter(s => s.key !== 'assistant_enabled' && s.key !== 'dry_mandatory_vl14');
      const assistantSw = (d.switches || []).find(s => s.key === 'assistant_enabled');

      let tabBody;
      if (tab === 'farm') tabBody = P.settings._farmView(d.farm || {});
      else if (tab === 'animals') tabBody = P.settings._animalsCatalogView(d.catalog || {});
      else if (tab === 'crops') tabBody = P.settings._cropsCatalogView(d.catalog || {});
      else if (tab === 'shapes') tabBody = P.settings._shapesGuideView();
      else if (tab === 'print') tabBody = P.settings._printView(d.print || {});
      else if (tab === 'notify') tabBody = html`
        ${section(t('Notifications et alertes'), html`<div class="switch-list">${notifSwitches.map(s => html`<label class="switch-line"><input type="checkbox" data-sw="${s.key}" ${s.value ? raw('checked') : ''}><span>${t(s.label)}</span></label>`)}</div>
          <div class="form-foot"><button class="btn" data-test-notify>${t('Tester la notification')}</button><button class="btn" data-act="backup">${t('Sauvegarder maintenant')}</button></div>`)}
        ${assistantSw ? section(t('Assistant de ferme'), html`<div class="switch-list"><label class="switch-line"><input type="checkbox" data-sw="${assistantSw.key}" ${assistantSw.value ? raw('checked') : ''}><span>${t(assistantSw.label)}</span></label></div>
          <p class="muted">${t('Assistant local hors ligne basé sur asstant/bot_knowledge.json pour interroger la production, les coûts, les rapports et les réglages.')}</p>`) : ''}
        ${section(t('Mode Développeur'), html`<p class="muted">${t('Gérez la base de connaissances bilingue FR/AR, les règles d’intervention, les déclencheurs Heartbeat et recompilez assistant.bin hors ligne.')}</p>
          <div class="form-foot"><button type="button" class="btn" data-go="#/developer">${icon('developer')}${t('Ouvrir Studio Développeur')}</button></div>`)}`;
      else if (tab === 'connectivity') tabBody = P.settings._connectivityViewSimple(d.connectivity || {});
      else if (tab === 'ai_agent') tabBody = P.settings._aiAgentView(d.ai_agent || {});
      else if (tab === 'addons') tabBody = P.settings._addonsView(d.addons_state || {}, d.harness_state || {});
      else if (tab === 'appearance') tabBody = section(t('Apparence'), html`<div class="fld"><span class="lbl">${t('Thème')}</span><div class="tabs" role="group" aria-label="${t('Thème')}"><button type="button" data-theme-choice="light">${t('Clair')}</button><button type="button" data-theme-choice="dark">${t('Sombre')}</button></div></div><p class="muted">${t('Le thème est conservé sur cet appareil.')}</p>`);
      else if (tab === 'language') tabBody = section(t('Langue et sauvegardes'), html`<div class="settings-grid">
          <div class="fld"><label for="set-lang">${t('Langue')}</label><select id="set-lang"><option value="fr" ${d.language === 'fr' ? raw('selected') : ''}>Français</option><option value="ar" ${d.language === 'ar' ? raw('selected') : ''}>العربية</option></select></div>
          <div class="fld"><label for="set-backup">${t('Dossier de copie supplémentaire')}</label><div class="input-row"><input id="set-backup" type="text" value="${d.backup_copy_dir || ''}" placeholder="${t('Chemin facultatif')}"><button type="button" class="btn" data-browse>${t('Parcourir')}</button></div></div>
        </div>
        <div class="form-foot" style="margin-top:12px">
          <button type="button" class="btn" data-act="backup">${icon('save')}${t('Sauvegarder maintenant (.db)')}</button>
        </div>
        <div class="fld" style="margin-top:18px;padding-top:14px;border-top:1px solid var(--line)">
          <label for="restore-db-file">${t('Restaurer une sauvegarde (.db)')}</label>
          <div class="input-row">
            <input type="file" id="restore-db-file" accept=".db,.sqlite,.sqlite3">
            <button type="button" class="btn danger" id="btn-restore-db">${icon('upload')}${t('Restaurer la base')}</button>
          </div>
          <p class="muted">${t('Une copie automatique de sécurité de votre base actuelle est créée avant toute restauration.')}</p>
        </div>
        <p class="muted">${t('La sauvegarde quotidienne reste dans le dossier backups de la base de données.')}</p>`);
      else if (tab === 'developer') tabBody = P.settings._developerView(d.training || {});
      else tabBody = P.settings._farmView(d.farm || {});

      const headActions = (tab === 'ai_agent' || tab === 'addons') ? '' : html`
        <button class="btn primary" data-save>${t('Enregistrer')}</button><button class="btn" data-reset>${t('Valeurs par défaut')}</button>`;
      return html`${head(t('Paramètres'), t('Identité de la ferme, catalogue espèces & cultures, connectivité, sauvegardes et langue.'), headActions)}
        <div class="tabs" role="tablist" style="margin-bottom:16px">${SETTINGS_TABS.map(([id, lbl]) => html`
          <button type="button" role="tab" aria-selected="${tab === id ? 'true' : 'false'}" data-set-tab="${id}">${t(lbl)}</button>`)}</div>
        ${tabBody}`;
    },
    _animalsCatalogView(cat) {
      const list = cat.animal_types || [];
      return section(t('Catalogue des animaux'), html`
        <div class="toolbar">
          <span class="muted grow">${t('Activez ou masquez les espèces dans la barre latérale. Désactiver ou retirer une espèce ne supprime pas ses données existantes.')}</span>
          <button type="button" class="btn primary" data-cat-add-animal>${icon('plus')}${t('Ajouter une espèce')}</button>
        </div>
        <div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Icône')}</th><th>${t('Nom')}</th><th>${t('Habitat')}</th><th>${t('Unité')}</th><th>${t('Origine')}</th><th>${t('Actif')}</th><th></th></tr></thead>
          <tbody>
            ${list.map(sp => html`<tr class="static">
              <td><span class="sp-title-ic">${icon(sp.icon || 'paw')}</span></td>
              <td><b>${I18N.lang === 'ar' ? (sp.name_ar || sp.name_fr) : sp.name_fr}</b><div class="muted" style="font-size:12px">${sp.code}</div></td>
              <td>${t(sp.habitat_type === 'pond' ? 'Bassin (Poissons)' : 'Enclos')}</td>
              <td>${sp.unit_label || 'tête'}</td>
              <td><span class="pill ${sp.is_preset ? '' : 'blue'}">${sp.is_preset ? t('Prédéfini') : t('Personnalisé')}</span></td>
              <td><label class="switch-line"><input type="checkbox" data-toggle-sp="${sp.code}" ${sp.enabled ? raw('checked') : ''}><span>${sp.enabled ? t('Visible') : t('Masqué')}</span></label></td>
              <td class="n"><div class="row-actions">
                ${sp.enabled ? html`<button type="button" class="btn small" data-go="#/species/${sp.code}/settings">${t('Paramètres')}</button>` : ''}
                <button type="button" class="btn small" data-edit-sp="${sp.code}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-sp="${sp.code}">${t('Supprimer')}</button>
              </div></td>
            </tr>`)}
          </tbody>
        </table></div>
      `);
    },
    _cropsCatalogView(cat) {
      const list = cat.crop_types || [];
      return section(t('Catalogue des cultures'), html`
        <div class="toolbar">
          <span class="muted grow">${t('Sélectionnez les cultures suivies sur vos parcelles ou ajoutez une culture personnalisée.')}</span>
          <button type="button" class="btn primary" data-cat-add-crop>${icon('plus')}${t('Ajouter une culture')}</button>
        </div>
        <div class="table-wrap"><table class="t">
          <thead><tr><th>${t('Icône')}</th><th>${t('Culture')}</th><th class="n">${t('Cycle (j)')}</th><th class="n">${t('Rendement estimé (kg/ha)')}</th><th>${t('Origine')}</th><th>${t('Actif')}</th><th></th></tr></thead>
          <tbody>
            ${list.map(cr => html`<tr class="static">
              <td><span class="sp-title-ic">${icon(cr.icon || 'sprout')}</span></td>
              <td><b>${I18N.lang === 'ar' ? (cr.name_ar || cr.name_fr) : cr.name_fr}</b><div class="muted" style="font-size:12px">${cr.code}</div></td>
              <td class="n">${fmt.int(cr.growth_days || 90)}</td>
              <td class="n">${fmt.num(cr.expected_yield_per_ha || 0, 0)}</td>
              <td><span class="pill ${cr.is_preset ? '' : 'blue'}">${cr.is_preset ? t('Prédéfini') : t('Personnalisé')}</span></td>
              <td><label class="switch-line"><input type="checkbox" data-toggle-cr="${cr.code}" ${cr.enabled ? raw('checked') : ''}><span>${cr.enabled ? t('Visible') : t('Masqué')}</span></label></td>
              <td class="n">${!cr.is_preset ? html`<div class="row-actions"><button type="button" class="btn small" data-edit-cr="${cr.code}">${t('Modifier')}</button><button type="button" class="btn small ghost" data-del-cr="${cr.code}">${t('Supprimer')}</button></div>` : ''}</td>
            </tr>`)}
          </tbody>
        </table></div>
      `);
    },
    _shapesGuideView() {
      const shapes = [
        ['rectangle', 'pen', { length_m: 20, width_m: 10 }, 'Adapté aux étables, parcs ovins et bassins rectangulaires.'],
        ['square', 'coop', { length_m: 8, width_m: 8 }, 'Idéal pour poulaillers, pigeonniers et lots moyens.'],
        ['l_shape', 'corral', { length_m: 15, width_m: 12 }, 'Bâtiments en angle ou séparation d’accès alimentation.'],
        ['circle_oval', 'pond', { length_m: 14, width_m: 10, depth_m: 2.2 }, 'Bassins aquacoles (poissons) avec calcul automatique du volume m³.'],
      ];
      return section(t('Formes géométriques des enclos & bassins'), html`
        <p class="muted">${t('Chaque espèce utilise une forme par défaut modifiable lors de la création de ses enclos ou bassins. Les poissons utilisent exclusivement des bassins aquacoles.')}</p>
        <div class="shape-grid">
          ${shapes.map(([sh, htype, dims, desc]) => html`<div class="shape-card ${htype === 'pond' ? 'is-pond' : ''}">
            ${GT.renderHabitatShape ? GT.renderHabitatShape(sh, htype, dims) : ''}
            <p class="muted" style="margin:8px 0 0">${t(desc)}</p>
          </div>`)}
        </div>
      `);
    },
    _farmView(farm) {
      const f = farm || {};
      return section(t('Identité de la ferme'), html`
        <div class="settings-grid">
          <div class="fld"><label for="farm-name">${t('Nom de la ferme')}</label><input id="farm-name" data-farm="farm_name" type="text" maxlength="80" value="${f.name || 'Animals farm'}"></div>
          <div class="fld"><label for="farm-phone">${t('Téléphone')}</label><input id="farm-phone" data-farm="farm_phone" type="tel" maxlength="40" value="${f.phone || ''}"></div>
          <div class="fld"><label for="farm-phone2">${t('Téléphone 2')}</label><input id="farm-phone2" data-farm="farm_phone2" type="tel" maxlength="40" value="${f.phone2 || ''}"></div>
          <div class="fld"><label for="farm-email">${t('E-mail')}</label><input id="farm-email" data-farm="farm_email" type="email" maxlength="120" value="${f.email || ''}"></div>
          <div class="fld" style="grid-column:1/-1"><label for="farm-address">${t('Adresse')}</label><textarea id="farm-address" data-farm="farm_address" rows="3" maxlength="300">${f.address || ''}</textarea></div>
        </div>
        <div class="fld" style="margin-top:14px">
          <label>${t('Logo de la ferme')}</label>
          <div class="input-row">
            <input type="file" id="farm-logo-file" accept="image/*">
            <button type="button" class="btn small" data-farm-logo-remove>${t('Supprimer')}</button>
          </div>
          <input type="hidden" id="farm-logo-data" data-farm="farm_logo" value="${f.logo || ''}">
          <div id="farm-logo-preview-wrap" style="margin-top:8px">${f.logo ? html`<img id="farm-logo-preview" src="${f.logo}" alt="${t('Logo de la ferme')}" style="max-height:80px;border-radius:8px">` : ''}</div>
          <p class="muted">${t('Image PNG/JPG, 2 Mo maximum. Le logo apparaît sur les impressions si activé.')}</p>
        </div>
        <div class="fld" style="margin-top:14px">
          <label for="farm-id">${t('Identifiant de la ferme')}</label>
          <div class="input-row">
            <input id="farm-id" type="text" value="${f.id || ''}" readonly>
            ${f.id ? html`<button type="button" class="btn small" data-copy-text="${f.id}">${t('Copier')}</button>` : ''}
          </div>
          <p class="muted">${t('Identifiant stable utilisé par l’application téléphone pour distinguer les fermes. Il est conservé lors de la réinitialisation des paramètres.')}</p>
        </div>
      `);
    },
    _printView(p) {
      const rawCfg = p || {};
      const cfg = { ...rawCfg, landscape: rawCfg.landscape ? 1 : 0, margin_mm: Number(rawCfg.margin_mm) || 6 };
      const sel = (key, value, label) => html`<option value="${value}" ${String(cfg[key]) === String(value) ? raw('selected') : ''}>${label}</option>`;
      return section(t('Impression & rapports'), html`
        <div class="settings-grid">
          <div class="fld"><label for="print-paper">${t('Format papier')}</label><select id="print-paper" data-print-set="paper">
            ${sel('paper', 'A4', 'A4')}${sel('paper', 'Letter', 'Letter')}${sel('paper', 'Legal', 'Legal')}${sel('paper', 'A5', 'A5')}
          </select></div>
          <div class="fld"><label for="print-orient">${t('Orientation')}</label><select id="print-orient" data-print-set="landscape">
            ${sel('landscape', 0, t('Portrait'))}${sel('landscape', 1, t('Paysage'))}
          </select></div>
          <div class="fld"><label for="print-margin">${t('Marges')}</label><select id="print-margin" data-print-set="margin_mm">
            ${sel('margin_mm', 4, t('Minimales (4 mm)'))}${sel('margin_mm', 6, t('Pleine largeur (6 mm)'))}${sel('margin_mm', 10, t('Standard (10 mm)'))}${sel('margin_mm', 14, t('Confort (14 mm)'))}
          </select></div>
          <div class="fld"><label for="print-position">${t('Position de l’identité')}</label><select id="print-position" data-print-set="position">
            ${sel('position', 'header', t('En-tête'))}${sel('position', 'footer', t('Pied de page'))}
          </select></div>
        </div>
        <div class="switch-list" style="margin-top:12px">
          <label class="switch-line"><input type="checkbox" data-print-sw="show_name" ${cfg.show_name ? raw('checked') : ''}><span>${t('Afficher le nom de la ferme')}</span></label>
          <label class="switch-line"><input type="checkbox" data-print-sw="show_phone" ${cfg.show_phone ? raw('checked') : ''}><span>${t('Afficher les numéros de téléphone')}</span></label>
          <label class="switch-line"><input type="checkbox" data-print-sw="show_address" ${cfg.show_address ? raw('checked') : ''}><span>${t('Afficher l’adresse')}</span></label>
          <label class="switch-line"><input type="checkbox" data-print-sw="show_email" ${cfg.show_email ? raw('checked') : ''}><span>${t('Afficher l’e-mail')}</span></label>
          <label class="switch-line"><input type="checkbox" data-print-sw="show_logo" ${cfg.show_logo ? raw('checked') : ''}><span>${t('Afficher le logo')}</span></label>
        </div>
        <div class="form-foot"><button type="button" class="btn" data-print-preview>${t('Aperçu avant impression')}</button></div>
        <p class="muted">${t('Ces réglages s’appliquent aux rapports imprimés et aux exports PDF.')}</p>
      `);
    },
    _connectivityView(conn) {
      const srv = conn.server || {};
      const ep = srv.endpoints || {};
      const hs = conn.hotspot || {};
      const pairing = conn.pairing || null;
      const clients = conn.clients || [];
      const workers = conn.workers || [];
      const tablets = clients.filter(c => String(c.platform || '').toLowerCase().includes('tablet'))
        .concat(workers.map(w => ({ ...w })));
      const urls = (ep.all || []);
      const safeQr = (pairing && typeof pairing.qr_svg === 'string' && pairing.qr_svg.startsWith('<svg ') && !/<script/i.test(pairing.qr_svg))
        ? raw(pairing.qr_svg) : '';
      const expMins = pairing ? Math.max(1, Math.ceil(Number(pairing.ttl_seconds || 0) / 60)) : 5;
      const expTime = pairing && pairing.expires_at ? new Date(pairing.expires_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';

      return html`
        ${section(t('Pont Companion Mobile'), html`
          <div class="gt-conn-bar">
            <div class="gt-conn-bar-info">
              <span class="pill ${srv.running ? 'ok' : 'warn'}">${srv.running ? t('En ligne') : t('Arrêté')}</span>
              <strong>${srv.running ? `${srv.bind_host || '0.0.0.0'}:${srv.port || conn.port || 8766}` : `Port ${conn.port || 8766}`}</strong>
            </div>
            <div class="gt-conn-bar-acts">
              <button type="button" class="btn small" data-bridge-act="start">${t('Démarrer le serveur')}</button>
              <button type="button" class="btn small" data-bridge-act="stop">${t('Arrêter le serveur')}</button>
              <button type="button" class="btn small ghost" data-bridge-act="status">${t('Actualiser')}</button>
              <button type="button" class="btn primary" data-conn-save>${t('Enregistrer & redémarrer le pont')}</button>
            </div>
          </div>
          <div class="switch-list" style="margin-bottom:12px">
            <label class="switch-line"><input type="checkbox" id="conn-enabled" ${conn.enabled ? raw('checked') : ''}><span>${t("Activer le serveur compagnon pour l'application téléphone")}</span></label>
            <label class="switch-line"><input type="checkbox" id="conn-agent-enabled" ${conn.agent_enabled !== false ? raw('checked') : ''}><span>${t("Autoriser l'accès complet aux données de la ferme pour l'Agent IA")}</span></label>
          </div>
          <div class="gt-conn-farm" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:12px">
            <span class="lbl">${t('Identité de la ferme')}</span>
            <strong>${conn.farm_name || 'Animals farm'}</strong>
            ${conn.farm_id ? html`<code>${conn.farm_id}</code><button type="button" class="btn small ghost" data-copy-text="${conn.farm_id}">${t('Copier')}</button>` : ''}
            <span class="muted" style="font-size:11.5px">${t('Utilisée par le téléphone pour distinguer plusieurs fermes.')}</span>
          </div>
          <div class="settings-grid">
            <div class="fld"><label for="conn-port">${t('Port réseau')}</label><input id="conn-port" type="number" min="1024" max="65535" step="1" value="${conn.port || 8766}"></div>
            <div class="fld"><label for="conn-bind">${t("Mode d'écoute")}</label>
              <select id="conn-bind">
                <option value="lan" ${conn.bind_mode !== 'localhost' ? raw('selected') : ''}>${t('Réseau local & Hotspot Wi-Fi')}</option>
                <option value="localhost" ${conn.bind_mode === 'localhost' ? raw('selected') : ''}>${t('Cet ordinateur uniquement (127.0.0.1)')}</option>
              </select>
            </div>
            <div class="fld"><label for="conn-public">${t('URL publique / Tunnel HTTPS (facultatif)')}</label><input id="conn-public" type="url" value="${conn.public_url || ''}" placeholder="${t('Ex : https://ferme.exemple.com')}"></div>
            <div class="fld"><label for="conn-gateway">${t('URL passerelle Internet (facultatif)')}</label><input id="conn-gateway" type="url" value="${conn.gateway_url || ''}" placeholder="${t('Ex : https://ferme.exemple.com')}"><span class="muted" style="font-size:11.5px">${t('Utilisée pour le QR « Internet ». Sinon, l’URL publique est réutilisée.')}</span></div>
          </div>
          ${srv.last_error ? html`<div class="gt-conn-err">${srv.last_error}</div>` : ''}
          ${urls.length ? html`<div style="margin-top:14px">
            <div class="lbl">${t('Adresses disponibles pour le téléphone')}</div>
            <div class="gt-conn-urls">${urls.map(u => html`
              <div class="gt-conn-url-row"><code>${u}</code><button type="button" class="btn small" data-copy-text="${u}">${t('Copier')}</button></div>`)}
            </div>
          </div>` : ''}
        `)}
        ${section(t("Point d'accès Wi-Fi Windows (Hotspot)"), html`
          <div class="gt-conn-bar">
            <div class="gt-conn-bar-info">
              <span class="pill ${hs.active ? 'ok' : (hs.supported === false ? 'warn' : '')}">${hs.active ? t('Hotspot actif') : (hs.supported === false ? t('Pilotage automatique non disponible') : t('Hotspot arrêté'))}</span>
              ${hs.ip ? html`<code>${hs.ip}</code>` : ''}
              ${hs.message ? html`<span class="muted">${hs.message}</span>` : ''}
            </div>
          </div>
          <div class="settings-grid">
            <div class="fld"><label for="hs-ssid">${t('Nom Wi-Fi (SSID)')}</label><input id="hs-ssid" type="text" maxlength="32" value="${conn.hotspot_ssid || 'AnimalsFarm_WiFi'}"></div>
            <div class="fld"><label for="hs-pass">${t('Mot de passe Wi-Fi (min. 8 car.)')}</label>
              <div class="input-row">
                <input id="hs-pass" type="password" maxlength="63" value="${conn.hotspot_password || ''}" autocomplete="new-password">
                <button type="button" class="btn small" data-toggle-vis="hs-pass" title="${t('Afficher / masquer')}">${t('Afficher / masquer')}</button>
                <button type="button" class="btn small" data-hs-gen>${t('Générer')}</button>
              </div>
            </div>
          </div>
          <div class="form-foot">
            <button type="button" class="btn primary" data-hs-act="start">${t('Démarrer Hotspot')}</button>
            <button type="button" class="btn" data-hs-act="stop">${t('Arrêter Hotspot')}</button>
            <button type="button" class="btn" data-hs-act="status">${t('Actualiser')}</button>
          </div>
        `)}
        ${section(t('Appairage & Accès par mot de passe'), html`
          <div class="gt-conn-pair-grid">
            <div>
              <div class="lbl" style="margin-bottom:8px">${t("Code d'appairage temporaire (QR / 6 chiffres)")}</div>
              <div class="fld" style="margin-bottom:10px">
                <label for="pair-ctype">${t('Type de connexion')}</label>
                <select id="pair-ctype">
                  <option value="both" ${!pairing || pairing.connection_type === 'both' ? raw('selected') : ''}>${t('Local Wi-Fi + Internet')}</option>
                  <option value="local" ${pairing && pairing.connection_type === 'local' ? raw('selected') : ''}>${t('Local Wi-Fi uniquement')}</option>
                  <option value="internet" ${pairing && pairing.connection_type === 'internet' ? raw('selected') : ''}>${t('Internet uniquement')}</option>
                </select>
              </div>
              ${pairing ? html`
                <div class="gt-conn-qr-box">
                  ${safeQr ? html`<div class="gt-conn-qr-svg">${safeQr}</div>` : ''}
                  <div>
                    <div class="gt-conn-pin">${pairing.code}</div>
                    <p class="muted">${t('Code valable environ {m} min — expire à {t}', { m: expMins, t: expTime })}</p>
                    <p class="muted">${t('Connexion')}: <b>${t(pairing.connection_type === 'internet' ? 'Internet' : pairing.connection_type === 'local' ? 'Local Wi-Fi' : 'Local Wi-Fi + Internet')}</b></p>
                    ${pairing.gateway_url ? html`<p class="muted">${t('Passerelle Internet')}: <code>${pairing.gateway_url}</code></p>` : ''}
                    ${(pairing.urls || []).length ? html`<p class="muted">${t('Adresses du QR')}: ${(pairing.urls || []).map(u => html`<code>${u}</code> `)}</p>` : ''}
                    <button type="button" class="btn" data-gen-pair>${t('Générer un code (5 min)')}</button>
                  </div>
                </div>
              ` : html`
                <p class="muted" style="margin-bottom:10px">${t('Aucun code actif. Générez un code pour appairer un nouveau téléphone par QR ou code PIN.')}</p>
                <button type="button" class="btn primary" data-gen-pair>${t('Générer un code (5 min)')}</button>
              `}
            </div>
            <div>
              <div class="lbl" style="margin-bottom:8px">${t("Mot de passe d'accès manuel")}
                <span class="pill ${conn.has_access_password ? 'ok' : 'warn'}" style="margin-inline-start:8px">${conn.has_access_password ? t('Configuré') : t('Non configuré')}</span>
              </div>
              <div class="fld" style="margin-bottom:10px">
                <label for="conn-pwd">${t('Nouveau mot de passe (min. 4 car.)')}</label>
                <input id="conn-pwd" type="password" autocomplete="new-password" placeholder="${conn.has_access_password ? t("Laissez vide pour conserver l'actuel") : ''}">
              </div>
              <div class="form-foot">
                <button type="button" class="btn primary" data-conn-save>${t('Enregistrer & redémarrer le pont')}</button>
                ${conn.has_access_password ? html`<button type="button" class="btn" data-clear-pwd>${t('Effacer le mot de passe')}</button>` : ''}
              </div>
            </div>
          </div>
        `)}
        ${section(t('Téléphones appairés'), html`
          <div class="gt-conn-bar">
            <div class="gt-conn-bar-info">
              <span class="pill ${clients.length ? 'ok' : ''}">${t('{n} appareil(s)', { n: clients.length })}</span>
            </div>
            <button type="button" class="btn small" data-conn-refresh>${t('Actualiser la liste')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr>
              <th>${t('Appareil')}</th><th>${t('Utilisateur')}</th><th>${t('Mode')}</th><th>${t('Dernière IP')}</th>
              <th>${t('Dernière activité')}</th><th>${t('Agent IA')}</th><th>${t('Statut')}</th><th></th>
            </tr></thead>
            <tbody>
              ${clients.length ? clients.map(c => {
                const scopes = Array.isArray(c.agent_scopes) && c.agent_scopes.length ? c.agent_scopes : ['full'];
                const scopeVal = scopes.includes('full') ? 'full' : scopes.join(',');
                const agentOn = c.agent_enabled !== false;
                return html`<tr class="static">
                <td><b>${c.device_name}</b><div class="muted" style="font-size:11.5px">${c.platform}</div></td>
                <td>${c.user_name || '—'}</td>
                <td>${c.pairing_mode}</td>
                <td><code>${c.last_ip || '—'}</code></td>
                <td>${c.last_seen_at ? fmt.date(String(c.last_seen_at).slice(0, 10)) + ' ' + String(c.last_seen_at).slice(11, 16) : '—'}</td>
                <td>
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                    <label class="switch-line" style="margin:0"><input type="checkbox" data-agent-toggle="${c.id}" ${agentOn ? raw('checked') : ''}><span>${t('Actif')}</span></label>
                    <select class="field-in" style="min-width:130px;padding:3px 6px;font-size:12px" data-agent-scope="${c.id}">
                      <option value="full" ${scopeVal === 'full' ? raw('selected') : ''}>${t('Complet (toutes données)')}</option>
                      <option value="operational" ${scopeVal === 'operational' ? raw('selected') : ''}>${t('Opérationnel')}</option>
                      <option value="operational,financial" ${scopeVal === 'operational,financial' ? raw('selected') : ''}>${t('Opérationnel + Finances')}</option>
                      <option value="operational,financial,personnel" ${scopeVal === 'operational,financial,personnel' ? raw('selected') : ''}>${t('Opérationnel + Finances + Personnel')}</option>
                    </select>
                  </div>
                </td>
                <td><span class="pill ${c.revoked ? 'warn' : 'ok'}">${c.revoked ? t('Révoqué') : t('Actif')}</span></td>
                <td class="n"><div class="row-actions">
                  ${!c.revoked ? html`<button type="button" class="btn small" data-revoke-client="${c.id}" data-client-name="${c.device_name}">${t('Révoquer')}</button>` : ''}
                  <button type="button" class="btn small ghost" data-del-client="${c.id}" data-client-name="${c.device_name}">${t('Supprimer')}</button>
                </div></td>
              </tr>`;
              }) : html`<tr class="static"><td colspan="8"><div class="empty-state">${t("Aucun téléphone appairé pour l'instant.")}</div></td></tr>`}
            </tbody>
          </table></div>
          <div class="lbl" style="margin:16px 0 8px">${t('Worker connecté (tablette)')}</div>
          <div class="table-wrap"><table class="t">
            <thead><tr>
              <th>${t('Appareil')}</th><th>${t('Utilisateur')}</th><th>${t('Dernière IP')}</th>
              <th>${t('Dernière activité')}</th><th>${t('Statut')}</th>
            </tr></thead>
            <tbody>
              ${tablets.length ? tablets.map(c => html`<tr class="static">
                <td><b>${c.device_name}</b></td>
                <td>${c.user_name || '—'}</td>
                <td><code>${c.last_ip || '—'}</code></td>
                <td>${c.last_seen_at ? fmt.date(String(c.last_seen_at).slice(0, 10)) + ' ' + String(c.last_seen_at).slice(11, 16) : '—'}</td>
                <td><span class="pill ${c.revoked ? 'warn' : 'ok'}">${c.revoked ? t('Révoqué') : t('Actif')}</span></td>
              </tr>`) : html`<tr class="static"><td colspan="5"><div class="empty-state">${t('Aucun worker connecté (tablette).')}</div></td></tr>`}
            </tbody>
          </table></div>
        `)}
      `;
    },
    /* ---------------------------------------------- vue connectivité simplifiée */
    _connectivityViewSimple(conn) {
      const srv = conn.server || {};
      const ep = srv.endpoints || {};
      const hs = conn.hotspot || {};
      const pairing = conn.pairing || null;
      const clients = conn.clients || [];
      const workers = conn.workers || [];
      const tablets = clients.filter(c => String(c.platform || '').toLowerCase().includes('tablet'))
        .concat(workers.map(w => ({ ...w })));
      const lanUrls = ep.lan || [];
      const hotspotUrl = ep.hotspot || '';
      const hasLocal = lanUrls.length > 0 || !!hotspotUrl;
      const gateway = conn.gateway_url || conn.public_url || conn.auto_gateway_url || '';
      const localPairing = pairing && pairing.connection_type !== 'internet' ? pairing : null;
      const internetPairing = pairing && pairing.connection_type === 'internet' ? pairing : null;

      const safeQrFor = (p) => (p && typeof p.qr_svg === 'string' && p.qr_svg.startsWith('<svg ') && !/<script/i.test(p.qr_svg))
        ? raw(p.qr_svg) : '';
      const qrBox = (p) => {
        const expMins = Math.max(1, Math.ceil(Number(p.ttl_seconds || 0) / 60));
        const expTime = p.expires_at ? new Date(p.expires_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '';
        const safeQr = safeQrFor(p);
        return html`
          <div class="gt-conn-qr-box">
            ${safeQr ? html`<div class="gt-conn-qr-svg">${safeQr}</div>` : ''}
            <div>
              <div class="gt-conn-pin">${p.code}</div>
              <p class="muted">${t('Code valable environ {m} min — expire à {t}', { m: expMins, t: expTime })}</p>
              <p class="muted">${t('Connexion')}: <b>${t(p.connection_type === 'internet' ? 'Internet' : p.connection_type === 'local' ? 'Local Wi-Fi' : 'Local Wi-Fi + Internet')}</b></p>
              ${p.gateway_url ? html`<p class="muted">${t('Passerelle Internet')}: <code>${p.gateway_url}</code></p>` : ''}
              ${(p.urls || []).length ? html`<p class="muted">${t('Adresses du QR')}: ${(p.urls || []).map(u => html`<code>${u}</code> `)}</p>` : ''}
              <button type="button" class="btn small" data-copy-text="${p.code}">${t('Copier le code')}</button>
            </div>
          </div>`;
      };

      return html`
        ${section(t('1. Connexion locale (Wi-Fi / Hotspot)'), html`
          <div class="gt-conn-status">
            <span class="pill ${hasLocal ? 'ok' : 'warn'}">${hasLocal ? (lanUrls.length ? t('PC connecté au Wi-Fi local') : t('Hotspot actif')) : t('Aucune connexion locale')}</span>
            ${lanUrls.length ? html`<span class="muted">${t('IP locale')}: <code>${lanUrls[0]}</code></span>` : ''}
            ${hotspotUrl ? html`<span class="muted">${t('Hotspot')}: <code>${hotspotUrl}</code></span>` : ''}
          </div>
          <div class="gt-conn-actions">
            <button type="button" class="btn primary" data-local-qr>${t('Créer le QR local')}</button>
            ${!hasLocal ? html`<button type="button" class="btn" data-hs-act="start">${t('Démarrer le hotspot')}</button>` : ''}
            ${hs.active ? html`<button type="button" class="btn" data-hs-act="stop">${t('Arrêter le hotspot')}</button>` : ''}
            <button type="button" class="btn small ghost" data-bridge-act="status">${t('Actualiser')}</button>
          </div>
          ${conn.bind_mode === 'localhost' ? html`<p class="muted">${t('Mode « Cet ordinateur uniquement » actif : choisissez « Réseau local & Hotspot Wi-Fi » dans les réglages du serveur pour créer un QR local.')}</p>` : ''}
          ${localPairing ? qrBox(localPairing) : html`<p class="muted">${t('Cliquez sur « Créer le QR local » puis scannez le code avec l’application téléphone.')}</p>`}
          <details class="gt-conn-manual">
            <summary>${t('Réglages manuels (local)')}</summary>
            <div class="settings-grid">
              <div class="fld"><label for="hs-ssid">${t('Nom Wi-Fi (SSID)')}</label><input id="hs-ssid" type="text" maxlength="32" value="${conn.hotspot_ssid || 'AnimalsFarm_WiFi'}"></div>
              <div class="fld"><label for="hs-pass">${t('Mot de passe Wi-Fi (min. 8 car.)')}</label>
                <div class="input-row">
                  <input id="hs-pass" type="password" maxlength="63" value="${conn.hotspot_password || ''}" autocomplete="new-password">
                  <button type="button" class="btn small" data-toggle-vis="hs-pass">${t('Afficher / masquer')}</button>
                  <button type="button" class="btn small" data-hs-gen>${t('Générer')}</button>
                </div>
              </div>
            </div>
            <div class="form-foot">
              <button type="button" class="btn primary" data-hs-act="start">${t('Démarrer le hotspot')}</button>
              <button type="button" class="btn" data-hs-act="stop">${t('Arrêter le hotspot')}</button>
            </div>
          </details>
        `)}
        ${section(t('2. Connexion Internet'), html`
          <div class="gt-conn-status">
            <span class="pill ${gateway ? 'ok' : 'warn'}">${gateway ? t('URL Internet configurée') : t('URL Internet manquante')}</span>
            ${gateway ? html`<code>${gateway}</code>` : ''}
          </div>
          <div class="gt-conn-actions">
            ${gateway
              ? html`<button type="button" class="btn primary" data-internet-qr>${t('Créer le QR Internet')}</button>`
              : html`<button type="button" class="btn primary" data-save-gateway>${t('Enregistrer l’URL et créer le QR')}</button>`}
          </div>
          <div class="fld" style="margin-top:10px">
            <label for="conn-gateway">${t('URL publique / passerelle Internet')}</label>
            <input id="conn-gateway" type="url" value="${gateway}" placeholder="${t('Ex : https://ferme.exemple.com')}">
            ${conn.auto_gateway_url && !conn.gateway_url ? html`<span class="muted" style="font-size:11.5px">${t('Adresse détectée automatiquement depuis la passerelle du modem.')}</span>` : ''}
          </div>
          ${internetPairing ? qrBox(internetPairing) : html`<p class="muted">${t('Renseignez l’URL Internet puis cliquez sur « Créer le QR Internet ».')}</p>`}
          <details class="gt-conn-manual">
            <summary>${t('Réglages manuels (Internet)')}</summary>
            <div class="settings-grid">
              <div class="fld"><label for="conn-public">${t('URL publique / Tunnel HTTPS (facultatif)')}</label><input id="conn-public" type="url" value="${conn.public_url || ''}" placeholder="${t('Ex : https://ferme.exemple.com')}"></div>
            </div>
          </details>
        `)}
        ${section(t('Serveur & accès manuel'), html`
          <div class="gt-conn-bar">
            <div class="gt-conn-bar-info">
              <span class="pill ${srv.running ? 'ok' : 'warn'}">${srv.running ? t('En ligne') : t('Arrêté')}</span>
              <strong>${srv.running ? `${srv.bind_host || '0.0.0.0'}:${srv.port || conn.port || 8766}` : `Port ${conn.port || 8766}`}</strong>
            </div>
            <div class="gt-conn-bar-acts">
              <button type="button" class="btn small" data-bridge-act="start">${t('Démarrer le serveur')}</button>
              <button type="button" class="btn small" data-bridge-act="stop">${t('Arrêter le serveur')}</button>
              <button type="button" class="btn primary" data-conn-save>${t('Enregistrer')}</button>
            </div>
          </div>
          ${srv.last_error ? html`<div class="gt-conn-err">${srv.last_error}</div>` : ''}
          <div class="switch-list" style="margin-bottom:12px">
            <label class="switch-line"><input type="checkbox" id="conn-enabled" ${conn.enabled ? raw('checked') : ''}><span>${t("Activer le serveur compagnon pour l'application téléphone")}</span></label>
            <label class="switch-line"><input type="checkbox" id="conn-agent-enabled" ${conn.agent_enabled !== false ? raw('checked') : ''}><span>${t("Autoriser l'accès complet aux données de la ferme pour l'Agent IA")}</span></label>
          </div>
          <div class="settings-grid">
            <div class="fld"><label for="conn-port">${t('Port réseau')}</label><input id="conn-port" type="number" min="1024" max="65535" step="1" value="${conn.port || 8766}"></div>
            <div class="fld"><label for="conn-bind">${t("Mode d'écoute")}</label>
              <select id="conn-bind">
                <option value="lan" ${conn.bind_mode !== 'localhost' ? raw('selected') : ''}>${t('Réseau local & Hotspot Wi-Fi')}</option>
                <option value="localhost" ${conn.bind_mode === 'localhost' ? raw('selected') : ''}>${t('Cet ordinateur uniquement (127.0.0.1)')}</option>
              </select>
            </div>
            <div class="fld"><label for="conn-pwd">${t('Nouveau mot de passe (min. 4 car.)')}</label>
              <input id="conn-pwd" type="password" autocomplete="new-password" placeholder="${conn.has_access_password ? t("Laissez vide pour conserver l'actuel") : ''}">
            </div>
          </div>
          <div class="form-foot">
            <button type="button" class="btn primary" data-conn-save>${t('Enregistrer & redémarrer le pont')}</button>
            ${conn.has_access_password ? html`<button type="button" class="btn" data-clear-pwd>${t('Effacer le mot de passe')}</button>` : ''}
          </div>
        `)}
        ${section(t('Téléphones appairés'), html`
          <div class="gt-conn-bar">
            <div class="gt-conn-bar-info">
              <span class="pill ${clients.length ? 'ok' : ''}">${t('{n} appareil(s)', { n: clients.length })}</span>
            </div>
            <button type="button" class="btn small" data-conn-refresh>${t('Actualiser la liste')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr>
              <th>${t('Appareil')}</th><th>${t('Utilisateur')}</th><th>${t('Mode')}</th><th>${t('Clé API')}</th><th>${t('Dernière IP')}</th>
              <th>${t('Dernière activité')}</th><th>${t('Agent IA')}</th><th>${t('Statut')}</th><th></th>
            </tr></thead>
            <tbody>
              ${clients.length ? clients.map(c => {
                const scopes = Array.isArray(c.agent_scopes) && c.agent_scopes.length ? c.agent_scopes : ['full'];
                const scopeVal = scopes.includes('full') ? 'full' : scopes.join(',');
                const agentOn = c.agent_enabled !== false;
                return html`<tr class="static">
                <td><b>${c.device_name}</b><div class="muted" style="font-size:11.5px">${c.platform}</div></td>
                <td>${c.user_name || '—'}</td>
                <td>${c.pairing_mode}</td>
                <td>${c.has_api_key ? html`<code>${c.api_key_prefix || '…'}</code>` : html`<span class="muted">${t('Manquante')}</span>`}</td>
                <td><code>${c.last_ip || '—'}</code></td>
                <td>${c.last_seen_at ? fmt.date(String(c.last_seen_at).slice(0, 10)) + ' ' + String(c.last_seen_at).slice(11, 16) : '—'}</td>
                <td>
                  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
                    <label class="switch-line" style="margin:0"><input type="checkbox" data-agent-toggle="${c.id}" ${agentOn ? raw('checked') : ''}><span>${t('Actif')}</span></label>
                    <select class="field-in" style="min-width:130px;padding:3px 6px;font-size:12px" data-agent-scope="${c.id}">
                      <option value="full" ${scopeVal === 'full' ? raw('selected') : ''}>${t('Complet (toutes données)')}</option>
                      <option value="operational" ${scopeVal === 'operational' ? raw('selected') : ''}>${t('Opérationnel')}</option>
                      <option value="operational,financial" ${scopeVal === 'operational,financial' ? raw('selected') : ''}>${t('Opérationnel + Finances')}</option>
                      <option value="operational,financial,personnel" ${scopeVal === 'operational,financial,personnel' ? raw('selected') : ''}>${t('Opérationnel + Finances + Personnel')}</option>
                    </select>
                  </div>
                </td>
                <td><span class="pill ${c.revoked ? 'warn' : 'ok'}">${c.revoked ? t('Révoqué') : t('Actif')}</span></td>
                <td class="n"><div class="row-actions">
                  ${!c.revoked ? html`<button type="button" class="btn small" data-revoke-client="${c.id}" data-client-name="${c.device_name}">${t('Révoquer')}</button>` : ''}
                  <button type="button" class="btn small ghost" data-del-client="${c.id}" data-client-name="${c.device_name}">${t('Supprimer')}</button>
                </div></td>
              </tr>`;
              }) : html`<tr class="static"><td colspan="9"><div class="empty-state">${t("Aucun téléphone appairé pour l'instant.")}</div></td></tr>`}
            </tbody>
          </table></div>
          <div class="lbl" style="margin:16px 0 8px">${t('Worker connecté (tablette)')}</div>
          <div class="table-wrap"><table class="t">
            <thead><tr>
              <th>${t('Appareil')}</th><th>${t('Utilisateur')}</th><th>${t('Dernière IP')}</th>
              <th>${t('Dernière activité')}</th><th>${t('Statut')}</th>
            </tr></thead>
            <tbody>
              ${tablets.length ? tablets.map(c => html`<tr class="static">
                <td><b>${c.device_name}</b></td>
                <td>${c.user_name || '—'}</td>
                <td><code>${c.last_ip || '—'}</code></td>
                <td>${c.last_seen_at ? fmt.date(String(c.last_seen_at).slice(0, 10)) + ' ' + String(c.last_seen_at).slice(11, 16) : '—'}</td>
                <td><span class="pill ${c.revoked ? 'warn' : 'ok'}">${c.revoked ? t('Révoqué') : t('Actif')}</span></td>
              </tr>`) : html`<tr class="static"><td colspan="5"><div class="empty-state">${t('Aucun worker connecté (tablette).')}</div></td></tr>`}
            </tbody>
          </table></div>
        `)}
      `;
    },
    /* --------------------------------------------- onglet « AI Agent »
     * Fournisseurs de l'agent IA (style de l'app phone : cartes de statut +
     * formulaire BYO par fournisseur). Les préréglages (modèle + URL par
     * défaut) sont préremplis côté serveur : il suffit de saisir la clé API
     * puis « Vérifier & connecter » pour activer automatiquement le moteur.
     * Les clés sont chiffrées côté serveur ; seules des valeurs masquées
     * (masked_key) arrivent ici. */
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
    /* ------------------------------------------- Addons (cartes compactes + désinstallation) */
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
    /* ------------------------------------------------------ règles de phase */
    _phaseRulesView(rr, dryVl14Sw) {
      const rules = (rr && rr.rules) || {};
      const days = rules.days || {};
      const phases = rules.phases || {};
      const vl14Checked = (rr && rr.dry_mandatory_vl14 != null) ? !!rr.dry_mandatory_vl14 : !!(dryVl14Sw && dryVl14Sw.value);
      const template = ((rr && rr.defaults && rr.defaults.phases && rr.defaults.phases['4'])
        || { pdin_ufl: [62, 130], ufl_per_kg_dm: 0.4, concentrate_pct: 20, hay_pct: 60 });
      const added = P.settings._addedPhases || [];
      const drafts = P.settings._drafts || {};
      const coreKeys = ['1', '2', '3', '4'].filter(k => phases[k] || drafts[k]);
      const savedCustom = Object.keys(phases).filter(k => !coreKeys.includes(k));
      const deletedKeys = P.settings._deletedKeys || [];
      const keys = coreKeys.concat(savedCustom).concat(added.filter(k => !phases[k] && !deletedKeys.includes(k)))
        .filter(k => !deletedKeys.includes(k))
        .sort((a, b) => Number(a) - Number(b));
      P.settings._phaseKeys = keys;
      const row = (k) => {
        const p = phases[k] || drafts[k] || template;
        const val = (f) => (f === 'pdin_min' ? p.pdin_ufl[0]
          : f === 'pdin_max' ? p.pdin_ufl[1]
          : f === 'ufl' ? p.ufl_per_kg_dm
          : f === 'conc' ? p.concentrate_pct
          : f === 'hay' ? p.hay_pct : '');
        const remainder = Math.round((100 - Number(p.concentrate_pct || 0) - Number(p.hay_pct || 0)) * 10) / 10;
        return html`<tr>
          <td><b>${k in phases ? t('Phase {n}', { n: k }) : t('Phase {n} (nouvelle)', { n: k })}</b>
            <div class="muted" style="font-weight:400">${k === '1' ? t('0 à {a} j', { a: days.peak_max }) : k === '2' ? t('{a} à {b} j', { a: (Number(days.peak_max) || 90) + 1, b: days.declining_max }) : k === '3' ? t('{a} j et +', { a: (Number(days.declining_max) || 225) + 1 }) : k === '4' ? t('{a} j avant vêlage', { a: days.dry_before_calving }) : t('personnalisée')}</div></td>
          <td class="n"><input class="field-in in-sm" data-rule-phase="${k}" data-rule-field="pdin_min" type="number" step="any" value="${val('pdin_min') == null ? '' : val('pdin_min')}"></td>
          <td class="n"><input class="field-in in-sm" data-rule-phase="${k}" data-rule-field="pdin_max" type="number" step="any" value="${val('pdin_max') == null ? '' : val('pdin_max')}"></td>
          <td class="n"><input class="field-in in-sm" data-rule-phase="${k}" data-rule-field="ufl" type="number" step="0.01" value="${val('ufl') == null ? '' : val('ufl')}"></td>
          <td class="n"><input class="field-in in-sm" data-rule-phase="${k}" data-rule-field="conc" type="number" step="any" value="${val('conc') == null ? '' : val('conc')}"></td>
          <td class="n"><input class="field-in in-sm" data-rule-phase="${k}" data-rule-field="hay" type="number" step="any" value="${val('hay') == null ? '' : val('hay')}"></td>
          <td class="n muted">${fmt.num(remainder, 1)} %</td>
          <td class="n"><div class="row-actions">${!['1', '2', '3', '4'].includes(k) ? html`<button class="btn small" data-rule-del="${k}">${t('Supprimer')}</button>` : ''}</div></td>
        </tr>`;
      };
      return html`${section(t('Règles de ration par phase'), html`
        <p class="muted" style="margin-bottom:10px">${t('Le calcul de ration (page Rationnement) applique automatiquement ces règles au groupe selon sa période, ou la règle personnalisée choisie dans le formulaire du groupe. En cas de conflit, les écarts sont signalés avec une proposition d’ajustement, appliquée uniquement après confirmation.')}</p>
        <div class="settings-grid" style="margin-bottom:14px">
          ${[['peak_max', 'Fin de la phase 1 (jours)'], ['declining_max', "Fin de la phase 2 (jours)"], ['late_max', "Fin de la phase 3 (jours)"], ['dry_before_calving', 'Tarissement (jours avant vêlage)']].map(([k, lbl]) => html`<div class="fld"><label for="rule-day-${k}">${t(lbl)}</label><input id="rule-day-${k}" data-rule-day="${k}" type="number" step="1" value="${days[k] == null ? '' : days[k]}"></div>`)}
          <div class="fld"><label for="rule-tol">${t('Tolérance UFL/kg MS')}</label><input id="rule-tol" data-rule-tol type="number" step="0.01" min="0" value="${rules.ufl_per_kg_dm_tolerance == null ? '' : rules.ufl_per_kg_dm_tolerance}"></div>
        </div>
        <div class="switch-list" style="margin-bottom:12px">
          <label class="switch-line"><input type="checkbox" data-rule-vl14 ${vl14Checked ? raw('checked') : ''}><span>${t('Vaches taries (−60 j) : VL14 obligatoire dans la ration')}</span></label>
        </div>
        <div class="table-wrap" style="margin-bottom:12px"><table class="t"><thead><tr>
          <th>${t('Phase')}</th><th class="n">${t('PDIN/UFL min')}</th><th class="n">${t('PDIN/UFL max')}</th><th class="n">${t('UFL/kg MS')}</th>
          <th class="n">${t('Concentré (% MS)')}</th><th class="n">${t('Foin (% MS)')}</th><th class="n">${t('Reste (% MS)')}</th><th></th>
        </tr></thead><tbody>${keys.map(row)}</tbody></table></div>
        <div class="form-foot">
          <button class="btn" data-add-rule>+ ${t('Ajouter une règle de phase')}</button>
          <button class="btn" data-reset-rules>${t('Règles par défaut')}</button>
          <button class="btn primary" data-save-rules>${t('Enregistrer les règles')}</button>
        </div>
        <p class="muted">${t('« Reste » = 100 % − concentré − foin (complété par les autres aliments disponibles). UFL/kg MS = concentration énergétique de la ration complète par kg de matière sèche.')}`)}${section(t('Comment affecter une règle personnalisée à un groupe ?'), html`<p class="muted">${t('Modifiez le groupe (formulaire « Groupes » ou bouton « Modifier le groupe » de la page Rationnement) et saisissez le numéro de la règle dans « Règle de phase (facultatif) ». Laissez vide pour garder l’attribution automatique d’après la période physiologique.')}</p>`)}`;
    },
    /* ------------------------------------------- Développeur : Entraînement de l'assistant */
    _defaultDevDraft() {
      return {
        id: null,
        entry_type: 'fact',
        lang: I18N.lang === 'ar' ? 'ar' : 'fr',
        title: '',
        triggers: '',
        content: '',
        else_content: '',
        condition_expr: '',
        formula_expr: '',
        unit: '',
        enabled: true,
      };
    },
    _developerView(training) {
      const tr = training || {};
      const entries = tr.entries || [];
      const counts = tr.counts || { all: entries.length, ar: 0, fr: 0, en: 0 };
      const vars = tr.variables || [];
      const ops = tr.operators || ['>', '>=', '<', '<=', '==', '!='];
      const filter = P.settings._devLangFilter || 'all';
      let draft = P.settings._devDraft;
      if (!draft) {
        if (P.settings._devSelectedId === '__new__' || !entries.length) {
          draft = P.settings._defaultDevDraft();
        } else {
          const picked = entries.find(x => x.id === P.settings._devSelectedId) || entries[0];
          P.settings._devSelectedId = picked.id;
          draft = {
            ...picked,
            triggers: Array.isArray(picked.triggers) ? picked.triggers.join('\n') : (picked.triggers || ''),
          };
        }
        P.settings._devDraft = draft;
      }
      const isNew = !draft.id;
      const entryDir = draft.lang === 'ar' ? 'rtl' : 'ltr';
      const typeLabel = (tp) => tp === 'condition' ? t('Condition') : tp === 'calculation' ? t('Calcul') : t('Fait');
      const langBadge = (lg) => lg === 'ar' ? 'العربية' : lg === 'en' ? 'EN' : 'FR';
      const testRes = P.settings._devTestRes;
      const testResp = testRes && testRes.response ? testRes.response : null;
      const testRespDir = (testResp && testResp.data && testResp.data.lang === 'ar') ? 'rtl' : 'ltr';

      return html`
        ${section(t('Entraînement & connaissances de l’assistant'), html`
          <p class="muted" style="margin-bottom:12px">${t('Ajoutez des faits, des conditions ou des calculs pour entraîner l’assistant. Chaque élément est enregistré individuellement dans sa langue (si vous l’ajoutez en arabe, il reste en arabe sans traduction).')}</p>
          <div class="gt-dev-bar" style="margin-bottom:14px">
            <div class="tabs" role="tablist">
              ${[['all', t('Tous')], ['ar', 'العربية'], ['fr', 'Français'], ['en', 'English']].map(([lg, lbl]) => html`
                <button type="button" role="tab" aria-selected="${filter === lg ? 'true' : 'false'}" data-tr-filter="${lg}">${lbl} (${counts[lg] || 0})</button>
              `)}
            </div>
            <div class="gt-dev-bar-acts">
              <button type="button" class="btn small primary" data-tr-new>+ ${t('Nouvel entraînement')}</button>
              <button type="button" class="btn small" data-go="#/developer">${icon('developer')}${t('Studio Développeur avancé')}</button>
            </div>
          </div>

          <div class="gt-dev-split">
            <div>
              <div class="gt-dev-list">
                ${entries.length ? entries.map(item => html`
                  <button type="button" class="gt-dev-item ${!isNew && draft.id === item.id ? 'is-selected' : ''}" data-tr-pick="${item.id}" dir="${item.lang === 'ar' ? 'rtl' : 'ltr'}">
                    <div class="gt-train-item-top">
                      <span class="pill ${item.entry_type === 'calculation' ? 'green' : item.entry_type === 'condition' ? 'warn' : ''}">${typeLabel(item.entry_type)}</span>
                      <span class="pill">${langBadge(item.lang)}</span>
                      ${!item.enabled ? html`<span class="pill">${t('Inactif')}</span>` : ''}
                    </div>
                    <strong>${item.title}</strong>
                    <span>${(item.triggers || []).slice(0, 2).join(' · ')}</span>
                  </button>
                `) : html`<div class="gt-dev-box"><p class="muted" style="margin:0">${t('Aucun élément d’entraînement pour cette langue. Créez-en un avec le bouton ci-dessus.')}</p></div>`}
              </div>
            </div>

            <div class="stack">
              <div class="gt-dev-box">
                <div class="gt-train-head">
                  <h4>${isNew ? t('Nouvel élément d’entraînement') : t('Modifier : {name}', { name: draft.title || ('#' + draft.id) })}</h4>
                  <label class="switch-line"><input id="tr-enabled" type="checkbox" ${draft.enabled !== false ? raw('checked') : ''}><span>${t('Actif')}</span></label>
                </div>

                <div class="gt-dev-form-row">
                  <div class="fld">
                    <label>${t('Langue de cet élément (individuelle)')}</label>
                    <div class="tabs" role="group" aria-label="${t('Langue')}">
                      <button type="button" aria-selected="${draft.lang === 'ar' ? 'true' : 'false'}" data-tr-lang="ar">العربية (AR)</button>
                      <button type="button" aria-selected="${draft.lang === 'fr' ? 'true' : 'false'}" data-tr-lang="fr">Français (FR)</button>
                      <button type="button" aria-selected="${draft.lang === 'en' ? 'true' : 'false'}" data-tr-lang="en">English (EN)</button>
                    </div>
                  </div>
                  <div class="fld">
                    <label>${t('Type d’entraînement')}</label>
                    <div class="tabs" role="group" aria-label="${t('Type d’entraînement')}">
                      <button type="button" aria-selected="${draft.entry_type === 'fact' ? 'true' : 'false'}" data-tr-type="fact">${t('Fait / Connaissance')}</button>
                      <button type="button" aria-selected="${draft.entry_type === 'condition' ? 'true' : 'false'}" data-tr-type="condition">${t('Condition')}</button>
                      <button type="button" aria-selected="${draft.entry_type === 'calculation' ? 'true' : 'false'}" data-tr-type="calculation">${t('Calcul')}</button>
                    </div>
                  </div>
                </div>

                <div class="stack" dir="${entryDir}">
                  <div class="fld">
                    <label for="tr-title">${t('Titre / Sujet')} *</label>
                    <input id="tr-title" class="field-in" dir="${entryDir}" value="${draft.title || ''}" placeholder="${draft.lang === 'ar' ? 'مثال: حساب مدخول الحليب اليومي' : draft.lang === 'en' ? 'Example: Daily milk revenue' : 'Ex : Revenu laitier du jour'}">
                  </div>

                  <div class="fld">
                    <label for="tr-triggers">${t('Questions ou mots-clés déclencheurs (1 par ligne)')}</label>
                    <textarea id="tr-triggers" class="field-in" dir="${entryDir}" rows="3" placeholder="${draft.lang === 'ar' ? 'كم مدخول الحليب اليوم؟\nمدخول الحليب اليومي\nاحسب عائد الحليب' : draft.lang === 'en' ? 'what is today milk revenue\ncalculate daily milk income' : 'quel est le revenu du lait aujourd’hui\ncalculer la recette lait'}">${draft.triggers || ''}</textarea>
                  </div>

                  ${draft.entry_type === 'condition' ? html`
                    <div class="gt-train-subbox" dir="ltr">
                      <div class="lbl" style="margin-bottom:6px">${t('Constructeur rapide de condition')}</div>
                      <div class="gt-dev-form-row" style="grid-template-columns:1.4fr 80px 1fr auto;margin-bottom:8px">
                        <select id="tr-cond-var" class="field-in">
                          ${vars.map(v => html`<option value="${v.name}">${v.name} (${I18N.lang === 'ar' ? v.label_ar : v.label_fr} = ${v.current})</option>`)}
                        </select>
                        <select id="tr-cond-op" class="field-in">
                          ${ops.map(op => html`<option value="${op}">${op}</option>`)}
                        </select>
                        <input id="tr-cond-val" class="field-in" type="number" step="any" placeholder="0">
                        <button type="button" class="btn small" data-tr-cond-apply>${t('Insérer')}</button>
                      </div>
                      <div class="fld">
                        <label for="tr-cond">${t('Condition à évaluer')} *</label>
                        <input id="tr-cond" class="field-in" dir="ltr" data-tr-focus="cond" value="${draft.condition_expr || ''}" placeholder="milk_avg_7d < 15 or scc_max > 250000">
                      </div>
                    </div>
                    <div class="fld">
                      <label for="tr-content">${t('Réponse si la condition est VRAIE')} *</label>
                      <textarea id="tr-content" class="field-in" dir="${entryDir}" data-tr-focus="content" rows="3" placeholder="${draft.lang === 'ar' ? 'تنبيه: متوسط الحليب منخفض ({milk_avg_7d} ل/يوم).' : 'Alerte : la moyenne de lait est basse ({milk_avg_7d} L/j).'}">${draft.content || ''}</textarea>
                    </div>
                    <div class="fld">
                      <label for="tr-else">${t('Réponse si la condition est FAUSSE (optionnel)')}</label>
                      <textarea id="tr-else" class="field-in" dir="${entryDir}" data-tr-focus="else" rows="2" placeholder="${draft.lang === 'ar' ? 'الإنتاج طبيعي ({milk_avg_7d} ل/يوم).' : 'Production normale ({milk_avg_7d} L/j).'}">${draft.else_content || ''}</textarea>
                    </div>
                  ` : draft.entry_type === 'calculation' ? html`
                    <div class="gt-train-subbox" dir="ltr">
                      <div class="gt-dev-form-row" style="grid-template-columns:2fr 1fr;margin-bottom:0">
                        <div class="fld">
                          <label for="tr-formula">${t('Formule de calcul')} *</label>
                          <input id="tr-formula" class="field-in" dir="ltr" data-tr-focus="formula" value="${draft.formula_expr || ''}" placeholder="milk_today * milk_price">
                        </div>
                        <div class="fld">
                          <label for="tr-unit">${t('Unité (optionnelle)')}</label>
                          <input id="tr-unit" class="field-in" dir="auto" value="${draft.unit || ''}" placeholder="${draft.lang === 'ar' ? 'دج / لتر' : 'DA / L'}">
                        </div>
                      </div>
                    </div>
                    <div class="fld">
                      <label for="tr-content">${t('Modèle de réponse (optionnel — {result} et {unit})')}</label>
                      <textarea id="tr-content" class="field-in" dir="${entryDir}" data-tr-focus="content" rows="3" placeholder="${draft.lang === 'ar' ? 'النتيجة المحسوبة هي {result} {unit} (بناءً على {milk_today} لتر).' : 'Le résultat calculé est {result} {unit} (pour {milk_today} L).'}">${draft.content || ''}</textarea>
                    </div>
                  ` : html`
                    <div class="fld">
                      <label for="tr-content">${t('Fait / Réponse de l’assistant')} *</label>
                      <textarea id="tr-content" class="field-in" dir="${entryDir}" data-tr-focus="content" rows="4" placeholder="${draft.lang === 'ar' ? 'اكتب المعلومة أو القاعدة هنا كما تريد أن يجيب بها المساعد…' : 'Écrivez le fait ou la consigne que l’assistant doit donner…'}">${draft.content || ''}</textarea>
                    </div>
                  `}

                  <details class="gt-conn-manual" style="margin-top:4px">
                    <summary>${t('Variables en direct de la ferme (cliquez pour insérer)')}</summary>
                    <div class="gt-train-vars">
                      ${vars.map(v => html`
                        <button type="button" class="gt-train-var" data-tr-var="${v.name}" title="${(I18N.lang === 'ar' ? v.label_ar : v.label_fr)} (${v.current})">
                          <code>${v.name}</code>
                          <span>${I18N.lang === 'ar' ? v.label_ar : v.label_fr}: <b>${v.current}</b></span>
                        </button>
                      `)}
                    </div>
                  </details>
                </div>

                <div class="form-foot" style="margin-top:12px">
                  ${!isNew ? html`<button type="button" class="btn small danger" data-tr-del="${draft.id}">${t('Supprimer')}</button>` : ''}
                  ${!isNew ? html`<button type="button" class="btn small" data-tr-test-entry="${draft.id}">${t('Tester cet élément')}</button>` : ''}
                  <span class="grow"></span>
                  <button type="button" class="btn small primary" data-tr-save>${t('Enregistrer l’entraînement')}</button>
                </div>
              </div>

              <div class="gt-dev-box">
                <h4>${t('Testeur en direct de l’assistant')}</h4>
                <div class="gt-dev-form-row" style="grid-template-columns:minmax(0,1fr) auto;margin-bottom:8px">
                  <input id="tr-test-q" class="field-in" dir="auto" type="text" value="${P.settings._devTestQuery || ''}" placeholder="${t('Posez une question dans la langue entraînée…')}">
                  <button type="button" class="btn small primary" data-tr-test-run>${t('Tester')}</button>
                </div>
                ${testResp ? html`
                  <div class="gt-train-test-out" dir="${testRespDir}">
                    <div class="gt-dev-bar-info" style="margin-bottom:6px">
                      <span class="pill ${testRes.matched ? 'green' : 'warn'}">${testResp.action || 'fallback'}</span>
                      <span class="pill">${t('Langue')} : ${langBadge((testResp.data && testResp.data.lang) || testRes.lang)}</span>
                      <span class="pill">${t('Confiance')} : ${Math.round((testResp.confidence || 0) * 100)}%</span>
                    </div>
                    <div style="white-space:pre-line">${testResp.reply}</div>
                  </div>
                ` : html`<p class="muted" style="margin:0">${t('Enregistrez un fait, une condition ou un calcul puis testez-le ici ou directement dans le chat de l’assistant.')}</p>`}
              </div>
            </div>
          </div>
        `)}`;
    },
    bind(root, d) {
      const refreshAIChatProvider = async () => {
        const AC = globalThis.AppCommon;
        if (AC && typeof AC.aiRefreshStatus === 'function') await AC.aiRefreshStatus();
      };
      const collect = () => {
        const values = {}, switches = {}, farm = {}, printCfg = {};
        $$('[data-set]', root).forEach(el => { values[el.dataset.set] = el.value; });
        $$('[data-sw]', root).forEach(el => { switches[el.dataset.sw] = el.checked; });
        $$('[data-farm]', root).forEach(el => { farm[el.dataset.farm] = el.value; });
        $$('[data-print-set]', root).forEach(el => { printCfg[el.dataset.printSet] = el.value; });
        $$('[data-print-sw]', root).forEach(el => { printCfg[el.dataset.printSw] = el.checked; });
        const lang = $('#set-lang', root), backup = $('#set-backup', root);
        const payload = {
          values, switches,
          language: lang ? lang.value : d.language,
          backup_copy_dir: backup ? backup.value : (d.backup_copy_dir || ''),
        };
        if (Object.keys(farm).length) payload.farm = farm;
        if (Object.keys(printCfg).length) payload.print = printCfg;
        return payload;
      };
      /* -------- navigation par onglet & catalogue espèces/cultures */
      const openSpeciesModal = (existing) => {
        const cur = Object.assign({ icon: 'paw', habitat_type: 'pen', default_shape: 'rectangle', unit_label: 'tête', template_key: '', clone_from: '' }, existing || {});
        const templates = (GT.meta && GT.meta.species_templates) || [];
        const existingSpecies = (GT.meta && GT.meta.animal_types) || [];
        const doOpen = (iconKey) => {
          const fields = [
            { name: 'name_fr', label: t('Nom (français)'), required: true },
            { name: 'name_ar', label: t('Nom (arabe)') },
            { name: 'icon', label: t('Icône SVG (clé catalogue)') },
            { name: 'habitat_type', type: 'choice', label: t('Type d’habitat'), choices: [
              { value: 'pen', label: t('Enclos') },
              { value: 'coop', label: t('Poulailler') },
              { value: 'loft', label: t('Pigeonnier') },
              { value: 'corral', label: t('Parc / Corral') },
              { value: 'pond', label: t('Bassin aquacole') },
            ] },
            { name: 'default_shape', type: 'choice', label: t('Forme par défaut'), choices: [
              { value: 'rectangle', label: t('Rectangle') },
              { value: 'square', label: t('Carré') },
              { value: 'l_shape', label: t('Forme en L') },
              { value: 'circle_oval', label: t('Cercle / Ovale') },
            ] },
            { name: 'unit_label', label: t('Unité de comptage (tête, lot, banc…)') },
          ];
          if (!existing) {
            fields.push(
              { name: 'template_key', type: 'choice', label: t('Modèle de configuration initial'), choices: [
                { value: '', label: t('Standard (vierge — 6 onglets)') },
              ].concat(templates.map(tp => ({ value: tp.key, label: I18N.lang === 'ar' ? (tp.label_ar || tp.label_fr) : tp.label_fr }))) },
              { name: 'clone_from', type: 'choice', label: t('Cloner depuis une espèce existante (optionnel)'), choices: [
                { value: '', label: t('Aucun') },
              ].concat(existingSpecies.map(s => ({ value: s.code, label: I18N.lang === 'ar' ? (s.name_ar || s.name_fr) : s.name_fr }))) },
            );
          }
          GT.form({
            title: existing ? t('Modifier l’espèce') : t('Ajouter une espèce'),
            values: Object.assign({}, cur, { icon: iconKey }),
            fields,
            onSubmit: async v => {
              const payload = Object.assign({}, v, existing ? { code: existing.code } : {});
              if (!payload.template_key) delete payload.template_key;
              if (!payload.clone_from) delete payload.clone_from;
              await call('save_animal_type', payload);
              if (GT.refreshMeta) await GT.refreshMeta();
            },
            done: t('Espèce enregistrée.'),
          });
        };
        if (GT.openIconPickerModal && !existing) {
          GT.openIconPickerModal('animal', cur.icon, key => doOpen(key));
        } else {
          doOpen(cur.icon);
        }
      };

      const openCropModal = (existing) => {
        const cur = Object.assign({ icon: 'sprout', growth_days: 90, expected_yield_per_ha: 5000, unit: 'kg' }, existing || {});
        const doOpen = (iconKey) => GT.form({
          title: existing ? t('Modifier la culture') : t('Ajouter une culture'),
          values: Object.assign({}, cur, { icon: iconKey }),
          fields: [
            { name: 'name_fr', label: t('Nom (français)'), required: true },
            { name: 'name_ar', label: t('Nom (arabe)') },
            { name: 'icon', label: t('Icône SVG (clé catalogue)') },
            { name: 'growth_days', type: 'number', step: '1', label: t('Cycle de croissance (jours)') },
            { name: 'expected_yield_per_ha', type: 'number', step: '10', label: t('Rendement attendu (kg/ha)') },
            { name: 'unit', label: t('Unité par défaut') },
          ],
          onSubmit: async v => {
            await call('save_crop_type', Object.assign({}, v, existing ? { code: existing.code } : {}));
            if (GT.refreshMeta) await GT.refreshMeta();
          },
          done: t('Culture enregistrée.'),
        });
        if (GT.openIconPickerModal && !existing) {
          GT.openIconPickerModal('crop', cur.icon, key => doOpen(key));
        } else {
          doOpen(cur.icon);
        }
      };

      root.addEventListener('change', async e => {
        const spCb = e.target.closest('[data-toggle-sp]');
        if (spCb) {
          try {
            await call('toggle_animal_type', spCb.dataset.toggleSp, !!spCb.checked);
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.toast(t('Catalogue mis à jour.'));
            GT.rerender();
          } catch (err) {
            spCb.checked = !spCb.checked;
            GT.toast(err.message, { error: true });
          }
          return;
        }
        const crCb = e.target.closest('[data-toggle-cr]');
        if (crCb) {
          try {
            await call('toggle_crop_type', crCb.dataset.toggleCr, !!crCb.checked);
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.toast(t('Catalogue mis à jour.'));
            GT.rerender();
          } catch (err) {
            crCb.checked = !crCb.checked;
            GT.toast(err.message, { error: true });
          }
          return;
        }
        const agentToggle = e.target.closest('[data-agent-toggle]');
        const agentScope = e.target.closest('[data-agent-scope]');
        if (agentToggle || agentScope) {
          const id = Number((agentToggle || agentScope).dataset.agentToggle || (agentToggle || agentScope).dataset.agentScope);
          const togEl = $(`[data-agent-toggle="${id}"]`, root);
          const scEl = $(`[data-agent-scope="${id}"]`, root);
          const enabled = togEl ? !!togEl.checked : true;
          const scopes = scEl ? String(scEl.value || 'full').split(',').filter(Boolean) : ['full'];
          try {
            await call('mobile_set_client_agent_permissions', id, enabled, scopes);
            GT.toast(t('Permissions Agent IA mises à jour.'));
            GT.rerender();
          } catch (err) {
            GT.error(err.message);
            GT.rerender();
          }
        }
      });

      root.addEventListener('click', async e => {
        if (e.target.closest('[data-cat-add-animal]')) { openSpeciesModal(null); return; }
        if (e.target.closest('[data-cat-add-crop]')) { openCropModal(null); return; }
        const editSp = e.target.closest('[data-edit-sp]');
        if (editSp) {
          const item = ((d.catalog && d.catalog.animal_types) || []).find(x => x.code === editSp.dataset.editSp);
          if (item) openSpeciesModal(item);
          return;
        }
        const delSp = e.target.closest('[data-del-sp]');
        if (delSp) {
          if (!await GT.confirm(t('Supprimer cette espèce du catalogue ? Les données existantes sont conservées dans la base.'), { danger: true, ok: t('Supprimer') })) return;
          try {
            await call('delete_animal_type', delSp.dataset.delSp);
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.toast(t('Espèce supprimée.'));
            GT.rerender();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const editCr = e.target.closest('[data-edit-cr]');
        if (editCr) {
          const item = ((d.catalog && d.catalog.crop_types) || []).find(x => x.code === editCr.dataset.editCr);
          if (item) openCropModal(item);
          return;
        }
        const delCr = e.target.closest('[data-del-cr]');
        if (delCr) {
          if (!await GT.confirm(t('Supprimer cette culture personnalisée ?'), { danger: true, ok: t('Supprimer') })) return;
          try {
            await call('delete_crop_type', delCr.dataset.delCr);
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.toast(t('Culture supprimée.'));
            GT.rerender();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('#btn-restore-db')) {
          const inp = $('#restore-db-file', root);
          const file = inp && inp.files && inp.files[0];
          if (!file) { GT.alert(t('Fichier requis'), t('Sélectionnez un fichier .db ou .sqlite à restaurer.'), 'warning'); return; }
          if (!await GT.confirm(t('Restaurer cette sauvegarde ? Une copie de sécurité de la base actuelle sera créée avant remplacement.'), { danger: true, ok: t('Restaurer') })) return;
          const b64 = await new Promise((resolve, reject) => {
            const reader = new FileReader();
            reader.onload = () => {
              const s = String(reader.result || ''), idx = s.indexOf(',');
              resolve(idx >= 0 ? s.slice(idx + 1) : s);
            };
            reader.onerror = () => reject(new Error(t('Lecture du fichier impossible.')));
            reader.readAsDataURL(file);
          });
          try {
            await call('backup_restore', b64);
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.toast(t('Base de données restaurée avec succès.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const tabBtn = e.target.closest('[data-set-tab]');
        if (tabBtn) { P.settings._tab = tabBtn.dataset.setTab; GT.rerender(); return; }
      });
      /* ---------------------------- onglet « AI Agent » : fournisseurs ---------------------------- */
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
              // Conserver la saisie (sans activer), tester avec les préréglages,
              // puis activer le fournisseur seulement si la connexion réussit.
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
      const saveConnectivity = async (opts) => {
        const extra = opts || {};
        const payload = {
          enabled: !!($('#conn-enabled', root) && $('#conn-enabled', root).checked),
          agent_enabled: $('#conn-agent-enabled', root) ? !!$('#conn-agent-enabled', root).checked : true,
          port: Number($('#conn-port', root) ? $('#conn-port', root).value : 8766),
          bind_mode: $('#conn-bind', root) ? $('#conn-bind', root).value : 'lan',
          public_url: $('#conn-public', root) ? $('#conn-public', root).value.trim() : '',
          gateway_url: $('#conn-gateway', root) ? $('#conn-gateway', root).value.trim() : '',
          hotspot_ssid: $('#hs-ssid', root) ? $('#hs-ssid', root).value.trim() : 'AnimalsFarm_WiFi',
          hotspot_password: $('#hs-pass', root) ? $('#hs-pass', root).value : '',
          new_access_password: $('#conn-pwd', root) ? $('#conn-pwd', root).value : '',
          clear_access_password: !!extra.clear_access_password,
        };
        await call('mobile_save_connectivity', payload);
      };
      root.addEventListener('click', async e => {
        const copyBtn = e.target.closest('[data-copy-text]');
        if (copyBtn) {
          const text = copyBtn.dataset.copyText || '';
          try {
            if (navigator.clipboard && navigator.clipboard.writeText) await navigator.clipboard.writeText(text);
            else {
              const ta = document.createElement('textarea');
              ta.value = text;
              ta.style.position = 'fixed';
              ta.style.opacity = '0';
              document.body.appendChild(ta);
              ta.select();
              document.execCommand('copy');
              ta.remove();
            }
            GT.toast(t('Copié dans le presse-papiers.'));
          } catch (_) {}
          return;
        }
        const visBtn = e.target.closest('[data-toggle-vis]');
        if (visBtn) {
          const inp = $('#' + visBtn.dataset.toggleVis, root);
          if (inp) inp.type = inp.type === 'password' ? 'text' : 'password';
          return;
        }
        const hsGenBtn = e.target.closest('[data-hs-gen]');
        if (hsGenBtn) {
          try {
            await call('mobile_hotspot_action', 'generate_password');
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const hsBtn = e.target.closest('[data-hs-act]');
        if (hsBtn) {
          const act = hsBtn.dataset.hsAct;
          try {
            const ssid = $('#hs-ssid', root) ? $('#hs-ssid', root).value : undefined;
            const pwd = $('#hs-pass', root) ? $('#hs-pass', root).value : undefined;
            const res = await call('mobile_hotspot_action', act, ssid, pwd);
            if (act === 'start' && res && res.hotspot && res.hotspot.active) GT.toast(t('Hotspot Wi-Fi démarré.'));
            else if (act === 'stop') GT.toast(t('Hotspot Wi-Fi arrêté.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const localQrBtn = e.target.closest('[data-local-qr]');
        if (localQrBtn) {
          try {
            await call('mobile_bridge_action', 'start');
            await call('mobile_generate_pairing', 300, 'local');
            GT.toast(t('QR local créé.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const internetQrBtn = e.target.closest('[data-internet-qr]');
        if (internetQrBtn) {
          try {
            await saveConnectivity();
            await call('mobile_bridge_action', 'start');
            await call('mobile_generate_pairing', 300, 'internet');
            GT.toast(t('QR Internet créé.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const saveGatewayBtn = e.target.closest('[data-save-gateway]');
        if (saveGatewayBtn) {
          const gw = $('#conn-gateway', root) ? $('#conn-gateway', root).value.trim() : '';
          if (!gw) { GT.error(t('Renseignez l’URL Internet.')); return; }
          try {
            await saveConnectivity();
            await call('mobile_bridge_action', 'start');
            await call('mobile_generate_pairing', 300, 'internet');
            GT.toast(t('QR Internet créé.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const bridgeBtn = e.target.closest('[data-bridge-act]');
        if (bridgeBtn) {
          const act = bridgeBtn.dataset.bridgeAct;
          try {
            await call('mobile_bridge_action', act);
            GT.toast(t(act === 'start' ? 'Serveur démarré.' : act === 'stop' ? 'Serveur arrêté.' : 'Statut actualisé.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const connRefreshBtn = e.target.closest('[data-conn-refresh]');
        if (connRefreshBtn) {
          try {
            await call('mobile_connectivity_state');
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const genPairBtn = e.target.closest('[data-gen-pair]');
        if (genPairBtn) {
          try {
            const ctype = $('#pair-ctype', root) ? $('#pair-ctype', root).value : 'both';
            await call('mobile_generate_pairing', 300, ctype);
            GT.toast(t("Nouveau code d'appairage généré."));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const connSaveBtn = e.target.closest('[data-conn-save]');
        if (connSaveBtn) {
          await GT.withSaving(connSaveBtn, async () => {
            await saveConnectivity();
            GT.toast(t('Connectivité enregistrée.'));
            GT.rerender();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const clearPwdBtn = e.target.closest('[data-clear-pwd]');
        if (clearPwdBtn) {
          await GT.withSaving(clearPwdBtn, async () => {
            await saveConnectivity({ clear_access_password: true });
            GT.toast(t('Connectivité enregistrée.'));
            GT.rerender();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const revBtn = e.target.closest('[data-revoke-client]');
        if (revBtn) {
          const id = Number(revBtn.dataset.revokeClient);
          const name = revBtn.dataset.clientName || '';
          if (!await GT.confirm(t('Révoquer l\'accès de {name} ?', { name }), { danger: true })) return;
          try {
            await call('mobile_revoke_client', id, false);
            GT.toast(t('Accès révoqué.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const delClientBtn = e.target.closest('[data-del-client]');
        if (delClientBtn) {
          const id = Number(delClientBtn.dataset.delClient);
          const name = delClientBtn.dataset.clientName || '';
          if (!await GT.confirm(t('Supprimer définitivement {name} ?', { name }), { danger: true })) return;
          try {
            await call('mobile_revoke_client', id, true);
            GT.toast(t('Appareil supprimé.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        /* -------- Développeur : Entraînement de l'assistant */
        const syncDevDraft = () => {
          const cur = P.settings._devDraft || P.settings._defaultDevDraft();
          const titleEl = $('#tr-title', root);
          const trigEl = $('#tr-triggers', root);
          const contEl = $('#tr-content', root);
          const elseEl = $('#tr-else', root);
          const condEl = $('#tr-cond', root);
          const formEl = $('#tr-formula', root);
          const unitEl = $('#tr-unit', root);
          const enEl = $('#tr-enabled', root);
          const testQEl = $('#tr-test-q', root);
          if (titleEl) cur.title = titleEl.value;
          if (trigEl) cur.triggers = trigEl.value;
          if (contEl) cur.content = contEl.value;
          if (elseEl) cur.else_content = elseEl.value;
          if (condEl) cur.condition_expr = condEl.value;
          if (formEl) cur.formula_expr = formEl.value;
          if (unitEl) cur.unit = unitEl.value;
          if (enEl) cur.enabled = !!enEl.checked;
          if (testQEl) P.settings._devTestQuery = testQEl.value;
          P.settings._devDraft = cur;
          return cur;
        };
        const trFilter = e.target.closest('[data-tr-filter]');
        if (trFilter) {
          P.settings._devLangFilter = trFilter.dataset.trFilter;
          P.settings._devSelectedId = null;
          P.settings._devDraft = null;
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-tr-new]')) {
          const f = P.settings._devLangFilter;
          const draft = P.settings._defaultDevDraft();
          if (f && f !== 'all') draft.lang = f;
          P.settings._devSelectedId = '__new__';
          P.settings._devDraft = draft;
          GT.rerender();
          return;
        }
        const trPick = e.target.closest('[data-tr-pick]');
        if (trPick) {
          const id = Number(trPick.dataset.trPick);
          const entries = (d.training && d.training.entries) || [];
          const found = entries.find(x => x.id === id);
          if (found) {
            P.settings._devSelectedId = found.id;
            P.settings._devDraft = {
              ...found,
              triggers: Array.isArray(found.triggers) ? found.triggers.join('\n') : (found.triggers || ''),
            };
            GT.rerender();
          }
          return;
        }
        const trLang = e.target.closest('[data-tr-lang]');
        if (trLang) {
          const cur = syncDevDraft();
          cur.lang = trLang.dataset.trLang;
          GT.rerender();
          return;
        }
        const trType = e.target.closest('[data-tr-type]');
        if (trType) {
          const cur = syncDevDraft();
          cur.entry_type = trType.dataset.trType;
          P.settings._devFocusField = cur.entry_type === 'calculation' ? 'formula' : (cur.entry_type === 'condition' ? 'cond' : 'content');
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-tr-cond-apply]')) {
          const cur = syncDevDraft();
          const v = ($('#tr-cond-var', root) || {}).value || 'milk_avg_7d';
          const op = ($('#tr-cond-op', root) || {}).value || '>';
          const rawVal = ($('#tr-cond-val', root) || {}).value;
          const val = (rawVal === '' || rawVal == null) ? '0' : rawVal;
          const clause = `${v} ${op} ${val}`;
          const condInput = $('#tr-cond', root);
          const prev = (condInput ? condInput.value : cur.condition_expr || '').trim();
          const next = prev ? `${prev} and ${clause}` : clause;
          cur.condition_expr = next;
          if (condInput) condInput.value = next;
          return;
        }
        const trVar = e.target.closest('[data-tr-var]');
        if (trVar) {
          const vname = trVar.dataset.trVar;
          const focusKey = P.settings._devFocusField || 'content';
          const targetMap = {
            cond: $('#tr-cond', root),
            formula: $('#tr-formula', root),
            else: $('#tr-else', root),
            content: $('#tr-content', root),
          };
          const el = targetMap[focusKey] || $('#tr-formula', root) || $('#tr-cond', root) || $('#tr-content', root);
          if (el) {
            const isExpr = el.id === 'tr-cond' || el.id === 'tr-formula';
            const snippet = isExpr ? vname : `{${vname}}`;
            const start = el.selectionStart != null ? el.selectionStart : el.value.length;
            const end = el.selectionEnd != null ? el.selectionEnd : el.value.length;
            el.value = el.value.slice(0, start) + snippet + el.value.slice(end);
            el.focus();
            const pos = start + snippet.length;
            el.setSelectionRange(pos, pos);
            syncDevDraft();
          }
          return;
        }
        const trSave = e.target.closest('[data-tr-save]');
        if (trSave) {
          const cur = syncDevDraft();
          await GT.withSaving(trSave, async () => {
            const res = await call('assistant_training_save', cur);
            const saved = res && res.entry ? res.entry : null;
            if (saved) {
              P.settings._devSelectedId = saved.id;
              P.settings._devDraft = {
                ...saved,
                triggers: Array.isArray(saved.triggers) ? saved.triggers.join('\n') : (saved.triggers || ''),
              };
            }
            GT.toast(t('Entraînement enregistré.'));
            GT.rerender();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const trDel = e.target.closest('[data-tr-del]');
        if (trDel) {
          const id = Number(trDel.dataset.trDel);
          if (!await GT.confirm(t('Supprimer cet élément d’entraînement ?'), { danger: true })) return;
          try {
            await call('assistant_training_delete', id);
            P.settings._devSelectedId = null;
            P.settings._devDraft = null;
            GT.toast(t('Élément supprimé.'));
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        const trTestEntry = e.target.closest('[data-tr-test-entry]');
        if (trTestEntry) {
          syncDevDraft();
          try {
            const id = Number(trTestEntry.dataset.trTestEntry);
            const res = await call('assistant_training_test', '', id);
            P.settings._devTestQuery = res.query || '';
            P.settings._devTestRes = res;
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        if (e.target.closest('[data-tr-test-run]')) {
          syncDevDraft();
          const q = String(P.settings._devTestQuery || '').trim();
          try {
            const res = await call('assistant_training_test', q, null);
            P.settings._devTestRes = res;
            GT.rerender();
          } catch (err) { GT.error(err.message); }
          return;
        }
        /* -------- Addons dans Paramètres */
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
          return;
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
      root.addEventListener('focusin', e => {
        const f = e.target && e.target.dataset && e.target.dataset.trFocus;
        if (f) P.settings._devFocusField = f;
      });
      const trTestInput = $('#tr-test-q', root);
      if (trTestInput) {
        trTestInput.onkeydown = async ev => {
          if (ev.key === 'Enter') {
            ev.preventDefault();
            P.settings._devTestQuery = trTestInput.value;
            try {
              P.settings._devTestRes = await call('assistant_training_test', trTestInput.value, null);
              GT.rerender();
            } catch (err) { GT.error(err.message); }
          }
        };
      }
      const saveBtn = $('[data-save]', root);
      if (saveBtn) saveBtn.onclick = async e => {
        if ((P.settings._tab || 'farm') === 'developer') {
          const saveTrBtn = $('[data-tr-save]', root);
          if (saveTrBtn) { saveTrBtn.click(); return; }
        }
        if ((P.settings._tab || 'farm') === 'connectivity') {
          await GT.withSaving(e.currentTarget, async () => {
            await saveConnectivity();
            GT.toast(t('Connectivité enregistrée.'));
            GT.rerender();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const ageEl = $('[data-set="nursrie_max_age_days"]', root);
        if (ageEl && ageEl.value !== '') {
          const nAge = Number(ageEl.value);
          if (!Number.isInteger(nAge) || nAge < 1) {
            GT.alert(t('Vérification requise'), t("NURSRIE : l'âge maximum doit être un entier positif (>= 1 jour)."), 'warning');
            return;
          }
        }
        await GT.withSaving(e.currentTarget, async () => {
          const payload = collect();
          const saved = await call('save_settings', payload);
          if (saved && saved.farm) { GT.meta.farm = saved.farm; GT.meta.farm_id = saved.farm.id; }
          if (saved && saved.print) GT.meta.print = saved.print;
          const sw = (saved && saved.switches || []).find(s => s.key === 'assistant_enabled');
          if (sw && GT.setAssistantEnabled) GT.setAssistantEnabled(!!sw.value);
          GT.toast(t('Paramètres enregistrés.'));
          if (payload.language !== I18N.lang) await GT.setLanguage(payload.language); else GT.rerender();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
      };
      const resetBtn = $('[data-reset]', root);
      if (resetBtn) resetBtn.onclick = async e => {
        const btnEl = e.currentTarget;
        if (!await GT.confirm(t('Rétablir tous les paramètres par défaut ?'), { danger: true })) return;
        await GT.withSaving(btnEl, async () => {
          const resetRes = await call('reset_settings');
          if (resetRes && resetRes.farm) { GT.meta.farm = resetRes.farm; GT.meta.farm_id = resetRes.farm.id; }
          if (resetRes && resetRes.print) GT.meta.print = resetRes.print;
          const sw = (resetRes && resetRes.switches || []).find(s => s.key === 'assistant_enabled');
          if (sw && GT.setAssistantEnabled) GT.setAssistantEnabled(!!sw.value);
          GT.toast(t('Paramètres réinitialisés.'));
          GT.rerender();
        }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
      };
      const testNotify = $('[data-test-notify]', root);
      if (testNotify) testNotify.onclick = async () => {
        try {
          await call('test_notification');
          await GT.alert(t('Informations'), GT.meta.can_notify ? t('Notification de test envoyée.') : t('Notification de test envoyée dans le navigateur.'), 'success');
        } catch (e) { GT.error(e.message); }
      };
      const browse = $('[data-browse]', root);
      if (browse) browse.onclick = async () => {
        const folder = await GT.pickFolder($('#set-backup', root).value);
        if (folder) $('#set-backup', root).value = folder;
      };
      const logoFile = $('#farm-logo-file', root);
      if (logoFile) logoFile.onchange = () => {
        const file = logoFile.files && logoFile.files[0];
        if (!file) return;
        if (file.size > 2_000_000) { GT.error(t('Logo trop volumineux (2 Mo maximum).')); return; }
        const reader = new FileReader();
        reader.onload = () => {
          const data = String(reader.result || '');
          const hidden = $('#farm-logo-data', root);
          if (hidden) hidden.value = data;
          const wrap = $('#farm-logo-preview-wrap', root);
          if (wrap) wrap.innerHTML = html`<img id="farm-logo-preview" src="${data}" alt="${t('Logo de la ferme')}" style="max-height:80px;border-radius:8px">`;
        };
        reader.readAsDataURL(file);
      };
      const logoRemove = $('[data-farm-logo-remove]', root);
      if (logoRemove) logoRemove.onclick = () => {
        const hidden = $('#farm-logo-data', root); if (hidden) hidden.value = '';
        const wrap = $('#farm-logo-preview-wrap', root); if (wrap) wrap.innerHTML = '';
      };
      const printPreview = $('[data-print-preview]', root);
      if (printPreview) printPreview.onclick = () => {
        const farm = (GT.meta && GT.meta.farm) || {};
        const printCfg = {};
        $$('[data-print-set]', root).forEach(el => {
          printCfg[el.dataset.printSet] = el.dataset.printSet === 'landscape' ? Number(el.value) : el.value;
        });
        $$('[data-print-sw]', root).forEach(el => { printCfg[el.dataset.printSw] = el.checked; });
        const lines = [farm.name, [farm.phone, farm.phone2].filter(Boolean).join(' · '), farm.email, farm.address]
          .filter(Boolean).join('\n');
        GT.openPrintPreview({
          title: t('Aperçu avant impression'),
          subtitle: t('Exemple de rapport'),
          bodyHTML: `<p>${esc(lines).replace(/\n/g, '<br>')}</p>`,
          farm,
          print: printCfg,
          paper: printCfg.paper,
          landscape: !!Number(printCfg.landscape),
          marginMm: Number(printCfg.margin_mm) || 6,
        });
      };
      GT.updateThemeButtons();
    },
  };

})();
