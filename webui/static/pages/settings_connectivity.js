/* Page Réglages — Connectivité mobile & pont réseau (extrait de pages/settings.js). */
(function () {
  'use strict';
  const { html, raw, t, fmt, $, P, call, section } = PageCommon;

  Object.assign(P.settings, {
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
                  <div class="gt-flex-bar tight">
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
    async _saveConnectivity(root, opts) {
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
    },
    _bindConnectivity(root) {
      root.addEventListener('change', async e => {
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
            await P.settings._saveConnectivity(root);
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
            await P.settings._saveConnectivity(root);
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
            await P.settings._saveConnectivity(root);
            GT.toast(t('Connectivité enregistrée.'));
            GT.rerender();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const clearPwdBtn = e.target.closest('[data-clear-pwd]');
        if (clearPwdBtn) {
          await GT.withSaving(clearPwdBtn, async () => {
            await P.settings._saveConnectivity(root, { clear_access_password: true });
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
        }
      });
    },
  });
})();
