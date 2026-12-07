/* Page Addons & Matériel — gestionnaire d'extensions Lego, sonde matérielle et approbations Agent IA. */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, icon, P, call, head, panel } = PageCommon;

  P.addons = {
    title: () => t('Addons & Matériel'),
    _hardware: null,
    _verifyResult: null,
    async load() {
      const [addonRes, harnessRes] = await Promise.all([
        call('addon_list'),
        call('ai_harness_state', null, 15).catch(() => ({ turns: [], approvals: [] })),
      ]);
      return {
        addons: (addonRes && addonRes.addons) || [],
        harness: harnessRes || { turns: [], approvals: [] },
        hardware: P.addons._hardware,
        verifyResult: P.addons._verifyResult,
      };
    },
    view(d) {
      const addons = d.addons || [];
      const approvals = ((d.harness && d.harness.approvals) || []).filter(a => a.status === 'pending');
      const hw = d.hardware;
      const ver = d.verifyResult;

      return html`
        ${head(t('Addons & Matériel'),
          t('Modules Lego isolés dans Addons/, pilotes d’équipements et approbations de l’agent IA.'),
          html`<div class="gt-tpl-bar">
            <select id="gt-add-tpl-theme" class="gt-theme-sel" aria-label="${t('Thème du widget')}">
              <option value="glass">${t('Thème Verre (Glass)')}</option>
              <option value="forest">${t('Thème Forêt')}</option>
              <option value="surface">${t('Thème Surface')}</option>
            </select>
            <button type="button" class="btn primary" data-add-new-widget>${icon('plus')}${t('Modèle widget vide')}</button>
          </div><button type="button" class="btn" data-hw-probe>${icon('tools')}${t('Analyser le matériel')}</button><button type="button" class="btn" data-add-refresh>${t('Actualiser')}</button>`)}

        ${approvals.length ? html`
          <div class="panel gt-apr-panel" style="margin-bottom:16px">
            <div class="panel-head"><h2>${t('Approbations en attente ({n})', { n: approvals.length })}</h2></div>
            <div class="panel-body">
              ${approvals.map(a => html`<div class="gt-apr-row">
                <div class="gt-apr-info">
                  <strong>${a.summary || a.tool_name}</strong>
                  <span class="muted">${a.tool_name} · ${fmt.short ? fmt.short(a.created_at) : (a.created_at || '')}</span>
                </div>
                <div class="gt-apr-acts">
                  <button type="button" class="btn small primary" data-apr-ok="${a.id}">${t('Approuver')}</button>
                  <button type="button" class="btn small danger" data-apr-no="${a.id}">${t('Rejeter')}</button>
                </div>
              </div>`)}
            </div>
          </div>
        ` : ''}

        ${ver ? html`
          <div class="panel" style="margin-bottom:16px">
            <div class="panel-head">
              <h2>${t('Vérification : {id}', { id: ver.addon_id })}</h2>
              <span class="pill ${ver.ok ? 'green' : 'red'}">${ver.ok ? t('Valide') : t('Erreurs')}</span>
            </div>
            <div class="panel-body">
              ${(ver.errors || []).length ? html`<ul class="gt-err-list">${ver.errors.map(e => html`<li>${e}</li>`)}</ul>` : ''}
              <div class="gt-chk-row">${(ver.checks || []).map(c => html`<span class="gt-ai-chip2">${c.check}: ${c.ok ? 'OK' : 'KO'}</span>`)}</div>
            </div>
          </div>
        ` : ''}

        <div class="gt-addons-grid">
          ${addons.length ? addons.map(a => {
            const clientErr = (GT.addons && GT.addons.clientError) ? GT.addons.clientError(a.id) : '';
            const isErr = a.status === 'error' || !!clientErr;
            const title = (GT.addons && GT.addons.titleOf) ? GT.addons.titleOf(a) : (a.name || a.id);
            const pillCls = isErr ? 'red' : (a.enabled ? 'green' : '');
            const pillTxt = isErr ? t('Erreur') : (a.enabled ? t('Actif') : t('Inactif'));
            const isWidget = a.category === 'widget' || (Array.isArray(a.slots) && a.slots.indexOf('dashboard') >= 0);
            const curTheme = a.theme || 'glass';
            return html`<div class="panel gt-addon-card ${a.enabled ? 'is-enabled' : ''}">
              <div class="panel-head">
                <h2>${title}</h2>
                <span class="pill ${pillCls}">${pillTxt}</span>
              </div>
              <div class="panel-body">
                <p class="muted" style="margin:0 0 8px">${a.description || a.id}</p>
                <div class="gt-addon-meta">
                  <span class="gt-ai-chip2">v${a.version || '1.0.0'}</span>
                  <span class="gt-ai-chip2">${a.category || 'tool'}</span>
                  <span class="gt-ai-chip2">${(a.slots || []).join(', ') || 'nav'}</span>
                  ${isWidget ? html`<span class="gt-ai-chip2">${curTheme}</span>` : ''}
                  ${(a.permissions || a.scopes || []).map(s => html`<span class="gt-ai-chip2">${s}</span>`)}
                </div>
                ${(a.error || clientErr) ? html`<p class="gt-addon-err">${a.error || clientErr}</p>` : ''}
                <div class="gt-ai-actions" style="margin-top:10px">
                  ${isWidget ? html`<select class="gt-theme-sel" data-add-theme="${a.id}" aria-label="${t('Thème du widget')}">
                    <option value="glass" ${curTheme === 'glass' ? raw('selected') : ''}>${t('Glass')}</option>
                    <option value="forest" ${curTheme === 'forest' ? raw('selected') : ''}>${t('Forêt')}</option>
                    <option value="surface" ${curTheme === 'surface' ? raw('selected') : ''}>${t('Surface')}</option>
                  </select>` : ''}
                  ${isErr ? html`<button type="button" class="btn small primary" data-add-fix="${a.id}" data-addon-title="${title}" data-addon-err="${a.error || clientErr}" data-addon-en="${a.enabled ? '1' : '0'}">${t('Corriger avec l’agent')}</button>` : ''}
                  ${a.enabled && !isErr && (a.slots || []).indexOf('nav') >= 0 ? html`<a class="btn small primary" href="#/addon/${a.id}">${t('Ouvrir')}</a>` : ''}
                  <button type="button" class="btn small ${a.enabled ? '' : 'primary'}" data-add-toggle="${a.id}" data-next="${a.enabled ? '0' : '1'}">${a.enabled ? t('Désactiver') : t('Activer')}</button>
                  <button type="button" class="btn small" data-add-verify="${a.id}">${t('Vérifier')}</button>
                  <button type="button" class="btn small danger" data-add-remove="${a.id}">${icon('trash')}</button>
                </div>
              </div>
            </div>`;
          }) : html`<div class="panel"><div class="panel-body"><p class="muted">${t('Aucun addon installé dans Addons/.')}</p></div></div>`}
        </div>

        ${hw ? html`
          <div class="panel" style="margin-top:18px">
            <div class="panel-head"><h2>${t('Diagnostic matériel (lecture seule)')}</h2><span class="muted">${hw.platform || ''}</span></div>
            <div class="panel-body">
              <p><b>${t('Paquets Python détectés :')}</b>
                ${Object.keys(hw.driver_packages || {}).map(k => html`<span class="gt-ai-chip2" style="margin-inline-end:6px">${k}: ${hw.driver_packages[k] ? 'OK' : '—'}</span>`)}
              </p>
              ${(hw.serial_ports || []).length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Port')}</th><th>${t('Description')}</th><th>${t('HWID')}</th></tr></thead><tbody>
                ${hw.serial_ports.map(p => html`<tr class="static"><td><code>${p.device}</code></td><td>${p.description || ''}</td><td><code>${p.hwid || ''}</code></td></tr>`)}
              </tbody></table></div>` : html`<p class="muted">${t('Aucun port série / USB détecté sur cette machine pour le moment.')}</p>`}
            </div>
          </div>
        ` : ''}`;
    },
    bind(root) {
      const newTplBtn = $('[data-add-new-widget]', root);
      if (newTplBtn) newTplBtn.onclick = async () => {
        const sel = $('#gt-add-tpl-theme', root);
        const theme = (sel && sel.value) || 'glass';
        try {
          await call('addon_create_widget_template', theme, '', '', true);
          if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
          GT.buildNav();
          GT.toast(t('Modèle widget créé ({th}).', { th: theme }), { type: 'info' });
          GT.refresh();
        } catch (err) { GT.error(err.message); }
      };

      const refBtn = $('[data-add-refresh]', root);
      if (refBtn) refBtn.onclick = async () => {
        if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
        GT.buildNav();
        GT.refresh();
      };

      const hwBtn = $('[data-hw-probe]', root);
      if (hwBtn) hwBtn.onclick = async () => {
        try {
          P.addons._hardware = await call('hardware_probe');
          GT.refresh();
        } catch (err) { GT.error(err.message); }
      };

      $$('[data-add-verify]', root).forEach(b => {
        b.onclick = async () => {
          try {
            P.addons._verifyResult = await call('addon_test', b.dataset.addVerify);
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        };
      });

      $$('[data-add-toggle]', root).forEach(b => {
        b.onclick = async () => {
          const en = b.dataset.next === '1';
          try {
            await call('addon_toggle', b.dataset.addToggle, en);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.toast(en ? t('Addon activé.') : t('Addon désactivé.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        };
      });

      $$('[data-add-fix]', root).forEach(b => {
        b.onclick = async () => {
          const fnFix = (window.GT && GT.fixAddonWithAgent) || (window.AppCommon && AppCommon.fixAddonWithAgent);
          if (fnFix) {
            await fnFix({
              id: b.dataset.addFix,
              name: b.dataset.addonTitle || b.dataset.addFix,
              error: b.dataset.addonErr || '',
              enabled: b.dataset.addonEn === '1',
            });
          }
        };
      });

      $$('[data-add-remove]', root).forEach(b => {
        b.onclick = async () => {
          const id = b.dataset.addRemove;
          const ok = await GT.confirm(t('Supprimer définitivement l’addon {id} ?', { id: id }), { danger: true, ok: t('Supprimer') });
          if (!ok) return;
          try {
            await call('addon_remove', id);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.toast(t('Supprimé.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        };
      });

      $$('[data-add-theme]', root).forEach(sel => {
        sel.onchange = async () => {
          const th = sel.value || 'glass';
          try {
            await call('addon_set_theme', sel.dataset.addTheme, th);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.toast(t('Thème appliqué ({th}).', { th: th }), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        };
      });

      $$('[data-apr-ok], [data-apr-no]', root).forEach(b => {
        b.onclick = async () => {
          const approveId = b.dataset.aprOk || b.dataset.aprNo;
          const decision = b.dataset.aprOk ? 'approve' : 'reject';
          try {
            await call('ai_harness_approve', approveId, decision);
            if (GT.addons && GT.addons.refresh) await GT.addons.refresh();
            GT.buildNav();
            GT.toast(decision === 'approve' ? t('Action approuvée.') : t('Action rejetée.'), { type: 'info' });
            GT.refresh();
          } catch (err) { GT.error(err.message); }
        };
      });
    },
  };
})();
