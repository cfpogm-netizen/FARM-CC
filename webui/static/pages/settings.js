/* Page Réglages (globaux + catalogues + ferme/impression) — sous-vues déléguées aux modules settings_*.js. */
(function () {
  'use strict';
  const { html, raw, esc, t, fmt, $, $$, icon, P, call, head, section, SETTINGS_TABS, MOVED_TO_SPECIES_TABS } = PageCommon;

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
    view(d, argTab) {
      if (argTab && typeof argTab === 'string') {
        const cleanArg = argTab.trim();
        if (cleanArg && (SETTINGS_TABS.some(([id]) => id === cleanArg) || MOVED_TO_SPECIES_TABS.has(cleanArg))) {
          P.settings._tab = cleanArg;
        }
      }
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
      else if (tab === 'print') tabBody = P.settings._printView(d.print || {});
      else if (tab === 'notify') tabBody = html`
        ${section(t('Notifications et alertes'), html`<div class="switch-list">${notifSwitches.map(s => html`<label class="switch-line"><input type="checkbox" data-sw="${s.key}" ${s.value ? raw('checked') : ''}><span>${t(s.label)}</span></label>`)}</div>
          <div class="form-foot"><button class="btn" data-test-notify>${t('Tester la notification')}</button><button class="btn" data-act="backup">${t('Sauvegarder maintenant')}</button></div>`)}
        ${assistantSw ? section(t('Assistant de ferme'), html`<div class="switch-list"><label class="switch-line"><input type="checkbox" data-sw="${assistantSw.key}" ${assistantSw.value ? raw('checked') : ''}><span>${t(assistantSw.label)}</span></label></div>
          <p class="muted">${t('Assistant local hors ligne basé sur asstant/bot_knowledge.json pour interroger la production, les coûts, les rapports et les réglages.')}</p>`) : ''}
        ${section(t('Mode Développeur'), html`<p class="muted">${t('Gérez la base de connaissances bilingue FR/AR, les règles d’intervention, les déclencheurs Heartbeat et recompilez assistant.bin hors ligne.')}</p>
          <div class="form-foot"><button type="button" class="btn" data-go="#/developer">${icon('developer')}${t('Ouvrir Studio Développeur')}</button></div>`)}`;
      else if (tab === 'connectivity') tabBody = P.settings._connectivityViewSimple ? P.settings._connectivityViewSimple(d.connectivity || {}) : '';
      else if (tab === 'ai_agent') tabBody = P.settings._aiAgentView ? P.settings._aiAgentView(d.ai_agent || {}) : '';
      else if (tab === 'addons') tabBody = P.settings._addonsView ? P.settings._addonsView(d.addons_state || {}, d.harness_state || {}) : '';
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
      else if (tab === 'developer') tabBody = P.settings._developerView ? P.settings._developerView(d.training || {}) : '';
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
    bind(root, d) {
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
      const openSpeciesModal = (existing) => {
        const cur = Object.assign({ icon: 'paw', habitat_type: 'pen', unit_label: 'tête', template_key: '', clone_from: '' }, existing || {});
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
        const tabBtn = e.target.closest('[data-set-tab]');
        if (tabBtn) { P.settings._tab = tabBtn.dataset.setTab; GT.rerender(); }
      });

      if (typeof P.settings._bindConnectivity === 'function') P.settings._bindConnectivity(root, d);
      if (typeof P.settings._bindAiAgent === 'function') P.settings._bindAiAgent(root, d);
      if (typeof P.settings._bindAddons === 'function') P.settings._bindAddons(root, d);
      if (typeof P.settings._bindDeveloper === 'function') P.settings._bindDeveloper(root, d);

      const saveBtn = $('[data-save]', root);
      if (saveBtn) saveBtn.onclick = async e => {
        if ((P.settings._tab || 'farm') === 'developer') {
          const saveTrBtn = $('[data-tr-save]', root);
          if (saveTrBtn) { saveTrBtn.click(); return; }
        }
        if ((P.settings._tab || 'farm') === 'connectivity') {
          await GT.withSaving(e.currentTarget, async () => {
            if (typeof P.settings._saveConnectivity === 'function') await P.settings._saveConnectivity(root);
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
        } catch (err) { GT.error(err.message); }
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
