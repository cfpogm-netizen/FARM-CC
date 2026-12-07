/* Module espèces (#/species/<code>/<tab>) — extrait de farm_modules.js (comportement inchangé). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return; // GT absent (app/*.js non chargés) : même garde que farm_modules.js
  const { GT, html, esc, raw, t, fmt, icon, $, $$, P, call, SHAPE_LABELS, HABITAT_LABELS, WAREHOUSE_CATEGORIES, DEFAULT_PROD_CATALOG, SHEEP_LOT_LABELS, spName, isCheckedVal, SP_SETTINGS_TABS } = FMC;
  const BL = globalThis.FarmLegoBlocks || {};

  P.species = {
    title: (d) => (d && d.species
      ? (d.activeTab === 'settings'
        ? `${spName(d.species)} — ${t('Paramètres de l’animal')}`
        : spName(d.species))
      : t('Espèce animale')),
    _lastCode: null,
    _settingsTab: 'general',
    _customTypesDraft: null,
    _stagesDraft: null,
    _menuDraft: null,
    _prodPrefsDraft: null,
    _enabledTypesDraft: null,
    _cowAddedPhases: [],
    _cowDrafts: {},
    _cowDeletedKeys: [],
    _cowPhaseKeys: [],
    async load(code, tab, subKey) {
      const c = String(code || 'chicken');
      /* Onglets standard : les routes normalisées (dashboard, list, food,
       * incomes_consumption) sont ramenées sur les vues existantes, ce qui
       * préserve les pages historiques et les liens profonds. */
      const tabAlias = {
        dashboard: 'overview',
        list: 'list',
        food: 'nutrition',
        incomes_consumption: 'production',
      };
      const activeTab = tabAlias[tab] || tab || (c === 'cows' ? 'settings' : 'overview');
      if (c === 'cows' && activeTab !== 'settings') {
        /* Les vaches gardent leurs écrans dédiés riches tout en autorisant
         * les onglets modulaires (overview, groups, resting_place, genealogy,
         * growth, custom, production non-lait). */
        if (activeTab === 'nutrition') { location.hash = '#/fodder'; return null; }
        if (activeTab === 'rations') { location.hash = '#/ration'; return null; }
        if (activeTab === 'health') { location.hash = '#/health'; return null; }
        if (activeTab === 'list') { location.hash = '#/herd'; return null; }
        if (activeTab === 'habitats') { location.hash = '#/pens'; return null; }
        if (activeTab === 'tasks') { location.hash = '#/herd/tasks'; return null; }
        if (activeTab === 'production' && subKey === 'milk') { location.hash = '#/milk'; return null; }
        const cowModularTabs = ['overview', 'production', 'custom', 'groups', 'resting_place', 'genealogy', 'growth'];
        if (!cowModularTabs.includes(activeTab)) { location.hash = '#/herd'; return null; }
      }
      if (P.species._lastCode !== c) {
        P.species._lastCode = c;
        P.species._settingsTab = 'general';
        P.species._prodFilter = null;
        P.species._listFilter = null;
        P.species._customTypesDraft = null;
        P.species._stagesDraft = null;
        P.species._menuDraft = null;
        P.species._prodPrefsDraft = null;
        P.species._enabledTypesDraft = null;
        P.species._characteristicsDraft = null;
        P.species._modulesDraft = null;
        P.species._cowAddedPhases = [];
        P.species._cowDrafts = {};
        P.species._cowDeletedKeys = [];
      }
      const [overview, spSettings] = await Promise.all([
        call('species_overview', c),
        call('get_species_settings', c).catch(() => null),
      ]);
      if (P.species._prodFilter && P.species._prodFilter.pen) {
        const habIds = new Set(((overview && overview.habitats) || []).map(h => String(h.id)));
        if (!habIds.has(String(P.species._prodFilter.pen))) {
          P.species._prodFilter.pen = '';
        }
      }
      const whItems = (overview && overview.warehouse_feeds) || [];
      let customLogs = [];
      let groupsEval = null;
      let genealogy = null;
      let growthSummary = null;
      if (activeTab === 'custom' && subKey) {
        customLogs = await call('list_species_custom_logs', c, subKey).catch(() => []);
      } else if (activeTab === 'groups') {
        groupsEval = await call('evaluate_animal_groups', c, false).catch(() => null);
      } else if (activeTab === 'genealogy') {
        genealogy = await call('species_genealogy', c, subKey || null).catch(() => null);
      } else if (activeTab === 'growth') {
        growthSummary = await call('species_growth_summary', c).catch(() => null);
      }
      return Object.assign({}, overview, {
        activeTab,
        subKey: subKey || '',
        spSettings: spSettings || (overview && overview.species_settings) || {},
        warehouseItems: whItems,
        customLogs,
        groupsEval,
        genealogy,
        growthSummary,
      });
    },
    _renderSpeciesSettings(d) {
      const sp = d.species || {};
      const isCows = sp.code === 'cows';
      const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
      const ss = d.spSettings || d.species_settings || {};
      const stTab = P.species._settingsTab || 'general';
      const catalog = (d.production_catalog && d.production_catalog.length ? d.production_catalog : null)
        || (GT.meta && GT.meta.production_catalog)
        || DEFAULT_PROD_CATALOG;
      const calcMethods = (d.production_calculation_methods && d.production_calculation_methods.length
        ? d.production_calculation_methods : null)
        || (GT.meta && GT.meta.production_calculation_methods) || [];
      const prodCfg = ss.production || {};
      if (!P.species._enabledTypesDraft) {
        P.species._enabledTypesDraft = (prodCfg.enabled_types || []).map(x => String(x));
      }
      const enabledTypes = P.species._enabledTypesDraft;
      if (!P.species._prodPrefsDraft) {
        P.species._prodPrefsDraft = JSON.parse(JSON.stringify(prodCfg.type_prefs || {}));
      }
      const prodPrefs = P.species._prodPrefsDraft;
      if (!P.species._customTypesDraft) {
        P.species._customTypesDraft = (prodCfg.custom_types || []).map(x => Object.assign({}, x));
      }
      const customTypes = P.species._customTypesDraft;
      const gb = ss.general_breeding || {};
      const at = ss.alert_thresholds || {};
      const fr = ss.feed_rations || {};
      const hr = ss.health_rules || {};
      if (!P.species._stagesDraft) {
        P.species._stagesDraft = (hr.stages || []).map(x => Object.assign({}, x));
      }
      const stages = P.species._stagesDraft;
      const cowGroups = ss.cow_setting_groups || [];
      const cowSwitches = ss.cow_switches || [];

      /* Caractéristiques biologiques / saisonnalité (toutes facultatives). */
      if (!P.species._characteristicsDraft) {
        P.species._characteristicsDraft = JSON.parse(JSON.stringify(ss.characteristics || {}));
      }
      const chars = P.species._characteristicsDraft;
      if (!Array.isArray(chars.traits)) chars.traits = [];
      const charMonths = [
        ['activity_season_months', t('Mois d’activité')],
        ['breeding_season_months', t('Mois de reproduction')],
        ['production_season_months', t('Mois de production')],
      ];
      const monthGrid = (key) => html`<div class="settings-grid" style="grid-template-columns:repeat(6,minmax(0,1fr))">
        ${[1,2,3,4,5,6,7,8,9,10,11,12].map(m => html`<label class="switch-line"><input type="checkbox" data-sp-char-month="${key}:${m}" ${(chars[key] || []).map(Number).includes(m) ? raw('checked') : ''}><span>${t('Mois {n}', { n: m })}</span></label>`)}
      </div>`;
      const characteristicsSection = GT.section(t('Caractéristiques de l’animal'), html`
        <p class="muted" style="margin-bottom:10px">${t('Définissez si l’activité, la reproduction et la production sont saisonnières ou continues, puis ajoutez les traits propres à cet animal. Tous les champs sont facultatifs.')}</p>
        <div class="switch-list" style="margin-bottom:10px">
          <label class="switch-line"><input type="checkbox" data-sp-char="activity_seasonal" ${chars.activity_seasonal ? raw('checked') : ''}><span>${t('Activité saisonnière')}</span></label>
          <label class="switch-line"><input type="checkbox" data-sp-char="breeding_seasonal" ${chars.breeding_seasonal ? raw('checked') : ''}><span>${t('Reproduction saisonnière')}</span></label>
          <label class="switch-line"><input type="checkbox" data-sp-char="production_seasonal" ${chars.production_seasonal ? raw('checked') : ''}><span>${t('Production saisonnière')}</span></label>
        </div>
        ${chars.activity_seasonal ? html`<div style="margin-bottom:10px"><b>${t('Mois d’activité')}</b>${monthGrid('activity_season_months')}</div>` : ''}
        ${chars.breeding_seasonal ? html`<div style="margin-bottom:10px"><b>${t('Mois de reproduction')}</b>${monthGrid('breeding_season_months')}</div>` : ''}
        ${chars.production_seasonal ? html`<div style="margin-bottom:10px"><b>${t('Mois de production')}</b>${monthGrid('production_season_months')}</div>` : ''}
        <div class="toolbar" style="margin-bottom:8px"><b class="grow">${t('Traits / caractéristiques libres')}</b><button type="button" class="btn small" data-sp-add-trait>${icon('plus')}${t('Ajouter un trait')}</button></div>
        ${chars.traits.length ? html`<div class="table-wrap"><table class="t"><thead><tr><th>${t('Nom (FR)')}</th><th>${t('Nom (AR)')}</th><th>${t('Valeur')}</th><th></th></tr></thead><tbody>
          ${chars.traits.map((tr, idx) => html`<tr class="static">
            <td><input class="field-in" type="text" data-sp-trait="${idx}:label_fr" value="${tr.label_fr || ''}" placeholder="${t('Ex : Rusticité')}"></td>
            <td><input class="field-in" type="text" dir="rtl" data-sp-trait="${idx}:label_ar" value="${tr.label_ar || ''}" placeholder="مثال"></td>
            <td><input class="field-in" type="text" data-sp-trait="${idx}:value" value="${tr.value || ''}" placeholder="${t('Ex : élevée')}"></td>
            <td class="n"><button type="button" class="btn small ghost" data-sp-del-trait="${idx}">${t('Supprimer')}</button></td>
          </tr>`)}
        </tbody></table></div>` : html`<p class="muted" style="margin:0">${t('Aucun trait ajouté.')}</p>`}
        <div class="fld" style="margin-top:10px"><label>${t('Notes sur les caractéristiques')}</label><textarea class="field-in" rows="2" data-sp-char="notes">${chars.notes || ''}</textarea></div>
      `);

      /* Modules optionnels : activables/désactivables sans silo codé en dur. */
      const moduleCatalog = (d.module_catalog && d.module_catalog.length ? d.module_catalog : null)
        || (GT.meta && GT.meta.module_catalog) || [];
      if (!P.species._modulesDraft) {
        P.species._modulesDraft = Object.assign({}, ss.modules || {});
      }
      const moduleDraft = P.species._modulesDraft;
      const moduleRoute = (key) => {
        const c = sp.code;
        if (key === 'sheep_program') return 'sheep_program';
        if (c === 'cows') {
          return {
            resting_place: 'species/cows/resting_place', habitats: 'pens', growth: 'milk/growth',
            rations: 'ration', tasks: 'herd/tasks', phase_rules: 'species/cows/settings',
            genealogy: 'herd/genealogy', groups: 'species/cows/groups',
          }[key] || `species/cows/${key}`;
        }
        return {
          resting_place: `species/${c}/resting_place`, habitats: `species/${c}/habitats`,
          growth: `species/${c}/growth`, genealogy: `species/${c}/genealogy`, groups: `species/${c}/groups`,
          rations: `species/${c}/nutrition`, phase_rules: `species/${c}/health`,
          tasks: `species/${c}/tasks`,
        }[key] || `species/${c}/${key}`;
      };
      const modulesSection = GT.section(t('Autres modules (activer / désactiver)'), html`
        <p class="muted" style="margin-bottom:10px">${t('Activez uniquement les modules utiles à cet animal. Les six onglets standard restent toujours disponibles ; ces modules ajoutent des capacités dans les onglets concernés.')}</p>
        <div class="settings-grid">
          ${moduleCatalog.map(mod => html`<div class="panel" style="padding:10px">
            <label class="switch-line"><input type="checkbox" data-sp-module="${mod.key}" ${moduleDraft[mod.key] ? raw('checked') : ''}>
              <span><b>${t(mod.label_fr)}</b><small class="muted" style="display:block">${t(mod.description_fr || '')}</small></span>
            </label>
            ${moduleDraft[mod.key] ? html`<div style="margin-top:8px"><button type="button" class="btn small" data-go="#/${moduleRoute(mod.key)}">${t('Ouvrir le module')}</button></div>` : ''}
          </div>`)}
        </div>
      `);

      const cowGridHtml = (groupTitle, extraFields) => {
        const g = cowGroups.find(x => x.title === groupTitle);
        const list = ((g && g.fields) || []).concat(extraFields || []);
        if (!list.length) return '';
        return html`<div class="settings-grid">${list.map(f => {
          const isIntDays = f.key === 'nursrie_max_age_days';
          const minAttr = isIntDays ? '1' : f.key === 'vl14_min_inclusion_dm' ? '0.01' : f.key === 'over_coverage_pct' ? '100' : '';
          const stepAttr = isIntDays ? '1' : 'any';
          return html`<div class="fld">
            <label for="cs_${f.key.replace(/[^a-z0-9]/gi, '_')}">${t(f.label)}</label>
            <input id="cs_${f.key.replace(/[^a-z0-9]/gi, '_')}" data-cow-set="${f.key}" type="number" step="${stepAttr}" ${minAttr ? raw(`min="${minAttr}"`) : ''} value="${f.value == null ? '' : f.value}">
          </div>`;
        })}</div>`;
      };

      const iconPickBtn = (name, attr) => html`<button type="button" class="btn small" ${raw(attr)} title="${t('Choisir une icône')}">${icon(name || 'paw')}</button>`;

      const prodTypesSection = GT.section(t('Types de production (9 types + personnalisé)'), html`
        <p class="muted" style="margin-bottom:10px">${t('Activez ou désactivez les produits suivis pour cette espèce. Chaque produit activé apparaît séparément dans le menu latéral, avec son propre nom et sa propre icône.')}</p>
        <div class="settings-grid" style="margin-bottom:14px">
          ${catalog.filter(pt => pt.key !== 'other').map(pt => {
            const pref = prodPrefs[pt.key] || {};
            const label = I18N.lang === 'ar' ? (pref.label_ar || pt.name_ar || pt.name_fr) : (pref.label_fr || pt.name_fr);
            const on = enabledTypes.includes(pt.key);
            return html`<div class="panel" style="padding:10px">
              <div class="toolbar" style="margin-bottom:6px">
                <label class="switch-line grow"><input type="checkbox" data-prod-type="${pt.key}" ${on ? raw('checked') : ''}>
                  <span><b>${label}</b> <small class="muted">(${pt.default_unit})</small></span>
                </label>
                ${iconPickBtn(pref.icon || pt.icon || 'other', `data-sp-prodpref-icon="${pt.key}"`)}
              </div>
              <div class="settings-grid">
                <div class="fld"><label>${t('Nom (FR)')}</label><input class="field-in" type="text" data-sp-prodpref="${pt.key}:label_fr" value="${pref.label_fr || pt.name_fr}"></div>
                <div class="fld"><label>${t('Nom (AR)')}</label><input class="field-in" type="text" dir="rtl" data-sp-prodpref="${pt.key}:label_ar" value="${pref.label_ar || pt.name_ar}"></div>
                <div class="fld"><label>${t('Règle de calcul')}</label><select class="field-in" data-sp-prodpref="${pt.key}:calculation_method">
                  ${calcMethods.map(m => html`<option value="${m.key}" ${(pref.calculation_method || pt.default_method) === m.key ? raw('selected') : ''}>${t(m.label_fr)}</option>`)}
                </select></div>
                <div class="fld"><label>${t('Unité / poids')}</label><input class="field-in" type="text" data-sp-prodpref="${pt.key}:unit" value="${pref.unit || pt.default_unit || 'kg'}" placeholder="${t('kg, L, tête…')}"></div>
                <div class="fld"><label>${t('Poids par unité (facultatif)')}</label><input class="field-in" type="number" step="0.001" data-sp-prodpref="${pt.key}:unit_weight" value="${pref.unit_weight == null ? '' : pref.unit_weight}" placeholder="${t('Laisser vide si non applicable')}"></div>
                <div class="fld"><label>${t('Afficher dans le menu')}</label><label class="switch-line"><input type="checkbox" data-sp-prodpref-visible="${pt.key}" ${pref.show_in_menu !== false ? raw('checked') : ''}><span>${t('Visible dans le menu latéral')}</span></label></div>
              </div>
            </div>`;
          })}
        </div>
        <div class="panel" style="margin-bottom:14px">
          <div class="toolbar" style="margin-bottom:8px">
            <b class="grow">${t('Types personnalisés (Autre)')}</b>
            <button type="button" class="btn small" data-sp-add-custom-prod>${icon('plus')}${t('Ajouter un type personnalisé')}</button>
          </div>
          ${customTypes.length ? html`<div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Icône')}</th><th>${I18N.lang === 'ar' ? t('Nom (AR)') : t('Nom (FR)')}</th><th>${I18N.lang === 'ar' ? t('Nom (FR)') : t('Nom (AR)')}</th><th>${t('Unité')}</th><th>${t('Règle de calcul')}</th><th>${t('Poids/unité')}</th><th class="n">${t('Afficher')}</th><th></th></tr></thead>
            <tbody>
              ${customTypes.map((ct, idx) => html`<tr class="static">
                <td>${iconPickBtn(ct.icon || 'other', `data-sp-custom-prod-icon="${idx}"`)}</td>
                ${I18N.lang === 'ar'
                  ? html`<td><input class="field-in" type="text" dir="rtl" data-custom-prod="${idx}:label_ar" value="${ct.label_ar || ct.label_fr || ''}" placeholder="مثال"></td>
                    <td><input class="field-in" type="text" data-custom-prod="${idx}:label_fr" value="${ct.label_fr || ''}" placeholder="${t('Ex : Compost')}"></td>`
                  : html`<td><input class="field-in" type="text" data-custom-prod="${idx}:label_fr" value="${ct.label_fr || ''}" placeholder="${t('Ex : Compost')}"></td>
                    <td><input class="field-in" type="text" dir="rtl" data-custom-prod="${idx}:label_ar" value="${ct.label_ar || ''}" placeholder="مثال"></td>`}
                <td><input class="field-in in-sm" type="text" data-custom-prod="${idx}:unit" value="${ct.unit || 'kg'}"></td>
                <td><select class="field-in in-md" data-custom-prod="${idx}:calculation_method">
                  ${calcMethods.map(m => html`<option value="${m.key}" ${(ct.calculation_method || 'manual') === m.key ? raw('selected') : ''}>${t(m.label_fr)}</option>`)}
                </select></td>
                <td><input class="field-in in-sm" type="number" step="0.001" data-custom-prod="${idx}:unit_weight" value="${ct.unit_weight == null ? '' : ct.unit_weight}" placeholder="${t('Facultatif')}"></td>
                <td class="n"><input type="checkbox" data-custom-prod-visible="${idx}" ${ct.show_in_menu !== false ? raw('checked') : ''}></td>
                <td class="n"><button type="button" class="btn small ghost" data-sp-del-custom-prod="${idx}">${t('Supprimer')}</button></td>
              </tr>`)}
            </tbody>
          </table></div>` : html`<p class="muted" style="margin:0">${t('Aucun type personnalisé ajouté.')}</p>`}
        </div>
        <div class="settings-grid">
          <div class="fld"><label>${t('Prix moyen par défaut (DA/unité)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="production:default_price_per_unit" value="${prodCfg.default_price_per_unit == null ? '' : prodCfg.default_price_per_unit}"></div>
          <div class="fld"><label>${t('Objectif journalier')}</label><input class="field-in" type="number" step="0.1" data-sp-field="production:daily_target_qty" value="${prodCfg.daily_target_qty == null ? '' : prodCfg.daily_target_qty}"></div>
          <div class="fld"><label>${t('Standard de qualité')}</label><input class="field-in" type="text" data-sp-field="production:quality_standard" value="${prodCfg.quality_standard || ''}"></div>
        </div>
      `);

      /* Personnalisation du menu de l'espèce : éléments de base (renommer,
       * masquer, réordonner, changer l'icône), produits suivis et sections
       * de suivi libres. Tout est enregistré dans menu_config / type_prefs. */
      const buildMenuPersonalization = () => {
        const menuCfg = ss.menu_config || {};
        if (!P.species._menuDraft) {
          P.species._menuDraft = {
            base_items: (menuCfg.base_items || []).map(x => Object.assign({}, x)),
            custom_sections: (menuCfg.custom_sections || []).map(x => Object.assign({}, x)),
          };
        }
        if (!P.species._prodPrefsDraft) {
          P.species._prodPrefsDraft = JSON.parse(JSON.stringify(prodCfg.type_prefs || {}));
        }
        const menuDraft = P.species._menuDraft;
        return GT.section(t('Personnalisation du menu de l’animal'), html`
          <p class="muted" style="margin-bottom:10px">${t('Choisissez les sections affichées dans le menu latéral de cette espèce : renommez-les, masquez-les, réordonnez-les ou ajoutez vos propres fiches de suivi.')}</p>
          <div class="toolbar" style="margin-bottom:8px"><b class="grow">${t('Sections de base')}</b></div>
          <div class="table-wrap" style="margin-bottom:16px"><table class="t">
            <thead><tr><th>${t('Icône')}</th><th>${t('Nom (FR)')}</th><th>${t('Nom (AR)')}</th><th class="n">${t('Afficher')}</th><th class="n">${t('Ordre')}</th></tr></thead>
            <tbody>
              ${menuDraft.base_items.map((it, idx) => html`<tr class="static">
                <td>${iconPickBtn(it.icon, `data-sp-menu-icon="${idx}"`)}</td>
                <td><input class="field-in" type="text" data-sp-menu="${idx}:label_fr" value="${it.label_fr || ''}"></td>
                <td><input class="field-in" type="text" dir="rtl" data-sp-menu="${idx}:label_ar" value="${it.label_ar || ''}"></td>
                <td class="n"><input type="checkbox" data-sp-menu-visible="${idx}" ${it.visible !== false ? raw('checked') : ''} ${it.locked ? raw('disabled') : ''}></td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small" data-sp-menu-move="${idx}:-1" ${idx === 0 ? raw('disabled') : ''} aria-label="${t('Monter')}">↑</button>
                  <button type="button" class="btn small" data-sp-menu-move="${idx}:1" ${idx === menuDraft.base_items.length - 1 ? raw('disabled') : ''} aria-label="${t('Descendre')}">↓</button>
                </div></td>
              </tr>`)}
            </tbody>
          </table></div>
          <div class="toolbar" style="margin-bottom:8px">
            <b class="grow">${t('Sections de suivi personnalisées')}</b>
            <button type="button" class="btn small" data-sp-add-section>${icon('plus')}${t('Ajouter une section')}</button>
          </div>
          ${menuDraft.custom_sections.length ? html`<div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Icône')}</th><th>${t('Nom (FR)')}</th><th>${t('Nom (AR)')}</th><th>${t('Unité')}</th><th>${t('Modèle')}</th><th class="n">${t('Afficher')}</th><th></th></tr></thead>
            <tbody>
              ${menuDraft.custom_sections.map((sec, idx) => html`<tr class="static">
                <td>${iconPickBtn(sec.icon || 'tag', `data-sp-section-icon="${idx}"`)}</td>
                <td><input class="field-in" type="text" data-sp-section="${idx}:label_fr" value="${sec.label_fr || ''}" placeholder="${t('Ex : Inspection des ruches')}"></td>
                <td><input class="field-in" type="text" dir="rtl" data-sp-section="${idx}:label_ar" value="${sec.label_ar || ''}" placeholder="مثال"></td>
                <td><input class="field-in in-sm" type="text" data-sp-section="${idx}:unit" value="${sec.unit || ''}" placeholder="${t('kg, L…')}"></td>
                <td><select class="field-in in-md" data-sp-section="${idx}:template">
                  <option value="log" ${sec.template !== 'notes' ? raw('selected') : ''}>${t('Fiche chiffrée')}</option>
                  <option value="notes" ${sec.template === 'notes' ? raw('selected') : ''}>${t('Notes libres')}</option>
                </select></td>
                <td class="n"><input type="checkbox" data-sp-section-visible="${idx}" ${sec.show_in_menu !== false ? raw('checked') : ''}></td>
                <td class="n"><button type="button" class="btn small ghost" data-sp-del-section="${idx}">${t('Supprimer')}</button></td>
              </tr>`)}
            </tbody>
          </table></div>` : html`<p class="muted" style="margin:0">${t('Aucune section personnalisée. Ajoutez-en une pour suivre ce qui compte pour cette espèce.')}</p>`}
        `);
      };

      const templates = (GT.meta && GT.meta.species_templates) || [];
      const otherSpecies = ((GT.meta && GT.meta.animal_types) || []).filter(s => s && s.code !== sp.code);
      const templateSection = GT.section(t('Modèle Lego & Clonage'), html`
        <p class="muted" style="margin-bottom:10px">${t('Appliquez un modèle prêt à l’emploi ou clonez la configuration d’une autre espèce (remplacer ou fusionner sans effacer les animaux).')}</p>
        <div class="settings-grid">
          <div class="fld"><label>${t('Modèle prédéfini')}</label><select class="field-in" data-sp-template-select>
            <option value="">${t('Aucun')}</option>
            ${templates.map(tp => html`<option value="${tp.key}">${I18N.lang === 'ar' ? (tp.label_ar || tp.label_fr) : tp.label_fr}</option>`)}
          </select></div>
          <div class="fld"><label>${t('Cloner depuis une espèce')}</label><select class="field-in" data-sp-clone-select>
            <option value="">${t('Aucun')}</option>
            ${otherSpecies.map(s => html`<option value="${s.code}">${spName(s)}</option>`)}
          </select></div>
          <div class="fld"><label>${t('Mode')}</label><select class="field-in" data-sp-template-mode>
            <option value="replace">${t('Remplacer')}</option>
            <option value="merge">${t('Fusionner')}</option>
          </select></div>
        </div>
        <div class="form-foot" style="margin-top:10px">
          <button type="button" class="btn" data-sp-apply-template>${t('Appliquer le modèle')}</button>
        </div>
      `);

      let inner = '';
      if (stTab === 'general') {
        /* La personnalisation du menu (sections de base, productions activées,
         * fiches de suivi libres) est commune à toutes les espèces, vaches
         * comprises : elle est rendue dans le 1er onglet pour les vaches et
         * dans le dernier pour les autres espèces. */
        const menuPersonalization = buildMenuPersonalization();
        if (isCows) {
          const alGrp = cowGroups.find(x => x.title === "Seuils d'alerte");
          const weaningFld = alGrp ? alGrp.fields.find(f => f.key === 'weaning_age') : null;
          const rtGrp = cowGroups.find(x => x.title === 'Rationnement');
          const nursrieFld = rtGrp ? rtGrp.fields.find(f => f.key === 'nursrie_max_age_days') : null;
          inner = html`${templateSection}${GT.section(t('Général & reproduction'), cowGridHtml('Gestation & reproduction', [weaningFld, nursrieFld].filter(Boolean)))}${characteristicsSection}${modulesSection}${menuPersonalization}`;
        } else {
          inner = html`${templateSection}${GT.section(t('Général & reproduction'), html`
            <div class="settings-grid">
              <div class="fld"><label>${isFish ? t('Incubation (jours)') : t('Gestation / Incubation (jours)')}</label><input class="field-in" type="number" step="1" data-sp-field="general_breeding:gestation_or_incubation_days" value="${gb.gestation_or_incubation_days == null ? '' : gb.gestation_or_incubation_days}"></div>
              <div class="fld"><label>${t('Âge min. reproduction (jours)')}</label><input class="field-in" type="number" step="1" data-sp-field="general_breeding:breeding_min_age_days" value="${gb.breeding_min_age_days == null ? '' : gb.breeding_min_age_days}"></div>
              <div class="fld"><label>${t('Intervalle entre cycles (jours)')}</label><input class="field-in" type="number" step="1" data-sp-field="general_breeding:breeding_interval_days" value="${gb.breeding_interval_days == null ? '' : gb.breeding_interval_days}"></div>
              <div class="fld"><label>${isFish ? t('Alevinage (jours)') : t('Sevrage / Élevage jeunes (jours)')}</label><input class="field-in" type="number" step="1" data-sp-field="general_breeding:weaning_or_brooding_days" value="${gb.weaning_or_brooding_days == null ? '' : gb.weaning_or_brooding_days}"></div>
              <div class="fld"><label>${t('Portée / Ponte moyenne')}</label><input class="field-in" type="number" step="0.1" data-sp-field="general_breeding:avg_offspring_or_clutch" value="${gb.avg_offspring_or_clutch == null ? '' : gb.avg_offspring_or_clutch}"></div>
              <div class="fld"><label>${t('Durée du cycle productif (jours)')}</label><input class="field-in" type="number" step="1" data-sp-field="general_breeding:productive_cycle_days" value="${gb.productive_cycle_days == null ? '' : gb.productive_cycle_days}"></div>
              <div class="fld" style="grid-column:1/-1"><label>${t('Notes')}</label><textarea class="field-in" rows="2" data-sp-field="general_breeding:notes">${gb.notes || ''}</textarea></div>
            </div>
          `)}${characteristicsSection}${modulesSection}${buildMenuPersonalization()}`;
        }
      } else if (stTab === 'alerts') {
        if (isCows) {
          const g = cowGroups.find(x => x.title === "Seuils d'alerte");
          const fields = ((g && g.fields) || []).filter(f => f.key !== 'weaning_age');
          inner = GT.section(t('Seuils d’alerte'), html`<div class="settings-grid">${fields.map(f => html`<div class="fld">
            <label>${t(f.label)}</label><input data-cow-set="${f.key}" type="number" step="any" value="${f.value == null ? '' : f.value}">
          </div>`)}</div>`);
        } else {
          inner = GT.section(t('Seuils d’alerte'), html`
            <div class="settings-grid">
              <div class="fld"><label>${isFish ? t('Température eau min (°C)') : t('Température min (°C)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="alert_thresholds:temp_alert_min" value="${at.temp_alert_min == null ? '' : at.temp_alert_min}"></div>
              <div class="fld"><label>${isFish ? t('Température eau max (°C)') : t('Température max (°C)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="alert_thresholds:temp_alert_max" value="${at.temp_alert_max == null ? '' : at.temp_alert_max}"></div>
              <div class="fld"><label>${t('Seuil mortalité (%)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="alert_thresholds:mortality_alert_pct" value="${at.mortality_alert_pct == null ? '' : at.mortality_alert_pct}"></div>
              <div class="fld"><label>${t('Alerte stock aliments bas (jours)')}</label><input class="field-in" type="number" step="1" data-sp-field="alert_thresholds:low_feed_alert_days" value="${at.low_feed_alert_days == null ? '' : at.low_feed_alert_days}"></div>
              <div class="fld"><label>${t('Rappel délai d’attente (jours)')}</label><input class="field-in" type="number" step="1" data-sp-field="alert_thresholds:withdrawal_alert_days" value="${at.withdrawal_alert_days == null ? '' : at.withdrawal_alert_days}"></div>
              <div class="fld"><label>${t('Alerte densité max enclos (%)')}</label><input class="field-in" type="number" step="1" data-sp-field="alert_thresholds:stocking_density_alert_pct" value="${at.stocking_density_alert_pct == null ? '' : at.stocking_density_alert_pct}"></div>
              ${isFish ? html`
                <div class="fld"><label>${t('pH eau min')}</label><input class="field-in" type="number" step="0.1" data-sp-field="alert_thresholds:water_ph_min" value="${at.water_ph_min == null ? '' : at.water_ph_min}"></div>
                <div class="fld"><label>${t('pH eau max')}</label><input class="field-in" type="number" step="0.1" data-sp-field="alert_thresholds:water_ph_max" value="${at.water_ph_max == null ? '' : at.water_ph_max}"></div>
                <div class="fld"><label>${t('Oxygène dissous min (mg/L)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="alert_thresholds:min_dissolved_oxygen" value="${at.min_dissolved_oxygen == null ? '' : at.min_dissolved_oxygen}"></div>
              ` : ''}
            </div>
          `);
        }
      } else if (stTab === 'production') {
        inner = html`
          ${isCows ? GT.section(t('Paramètres laitiers'), cowGridHtml('Production laitière')) : ''}
          ${prodTypesSection}
        `;
      } else if (stTab === 'rations') {
        if (isCows) {
          const g = cowGroups.find(x => x.title === 'Rationnement');
          const fields = ((g && g.fields) || []).filter(f => f.key !== 'nursrie_max_age_days');
          const drySw = cowSwitches.find(s => s.key === 'dry_mandatory_vl14');
          inner = html`
            ${GT.section(t('Rationnement (Vaches)'), html`
              <div class="settings-grid">${fields.map(f => {
                const minAttr = f.key === 'vl14_min_inclusion_dm' ? '0.01' : f.key === 'over_coverage_pct' ? '100' : '';
                return html`<div class="fld"><label>${t(f.label)}</label><input data-cow-set="${f.key}" type="number" step="any" ${minAttr ? raw(`min="${minAttr}"`) : ''} value="${f.value == null ? '' : f.value}"></div>`;
              })}</div>
              ${drySw ? html`<div class="switch-list" style="margin-top:12px"><label class="switch-line"><input type="checkbox" data-cow-sw="${drySw.key}" ${drySw.value ? raw('checked') : ''}><span>${t(drySw.label)}</span></label></div>` : ''}
              <div class="form-foot" style="margin-top:10px"><button type="button" class="btn" data-go="#/ration">${icon('ration')}${t('Ouvrir le calculateur de rationnement')}</button></div>
            `)}
          `;
        } else {
          inner = GT.section(t('Hors-sol & Hisses / Rationnement'), html`
            <div class="settings-grid">
              <div class="fld"><label>${t('Ration journalière / tête (kg)')}</label><input class="field-in" type="number" step="0.01" data-sp-field="feed_rations:daily_ration_per_head_kg" value="${fr.daily_ration_per_head_kg == null ? '' : fr.daily_ration_per_head_kg}"></div>
              <div class="fld"><label>${t('Fréquence / jour (repas)')}</label><input class="field-in" type="number" step="1" min="1" data-sp-field="feed_rations:feeding_frequency_per_day" value="${fr.feeding_frequency_per_day == null ? 2 : fr.feeding_frequency_per_day}"></div>
              <div class="fld"><label>${t('Protéines cibles (%)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="feed_rations:protein_target_pct" value="${fr.protein_target_pct == null ? '' : fr.protein_target_pct}"></div>
              <div class="fld"><label>${t('Énergie cible (kcal ou UFL)')}</label><input class="field-in" type="number" step="0.01" data-sp-field="feed_rations:energy_target" value="${fr.energy_target == null ? '' : fr.energy_target}"></div>
              <div class="fld"><label>${t('Matière sèche (%)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="feed_rations:dry_matter_pct" value="${fr.dry_matter_pct == null ? '' : fr.dry_matter_pct}"></div>
              ${!isFish ? html`<div class="fld"><label>${t('Besoin eau / tête / jour (L)')}</label><input class="field-in" type="number" step="0.1" data-sp-field="feed_rations:water_liters_per_day" value="${fr.water_liters_per_day == null ? '' : fr.water_liters_per_day}"></div>` : ''}
              <div class="fld" style="grid-column:1/-1"><label>${t('Notes')}</label><textarea class="field-in" rows="2" data-sp-field="feed_rations:notes">${fr.notes || ''}</textarea></div>
            </div>
          `);
        }
      } else {
        if (isCows && ss.cow_phase_rules) {
          const rr = ss.cow_phase_rules;
          const rules = (rr && rr.rules) || {};
          const days = rules.days || {};
          const phases = rules.phases || {};
          const vl14Checked = rr && rr.dry_mandatory_vl14 != null ? !!rr.dry_mandatory_vl14 : true;
          const template = (rr.defaults && rr.defaults.phases && rr.defaults.phases['4'])
            || { pdin_ufl: [62, 130], ufl_per_kg_dm: 0.4, concentrate_pct: 20, hay_pct: 60 };
          const added = P.species._cowAddedPhases || [];
          const drafts = P.species._cowDrafts || {};
          const deleted = P.species._cowDeletedKeys || [];
          const core = ['1', '2', '3', '4'].filter(k => phases[k] || drafts[k]);
          const custom = Object.keys(phases).filter(k => !core.includes(k));
          const keys = core.concat(custom).concat(added.filter(k => !phases[k] && !deleted.includes(k)))
            .filter(k => !deleted.includes(k))
            .sort((a, b) => Number(a) - Number(b));
          P.species._cowPhaseKeys = keys;
          inner = GT.section(t('Règles de santé & ration par phase'), html`
            <div class="settings-grid" style="margin-bottom:14px">
              ${[['peak_max', 'Fin de la phase 1 (jours)'], ['declining_max', 'Fin de la phase 2 (jours)'], ['late_max', 'Fin de la phase 3 (jours)'], ['dry_before_calving', 'Tarissement (jours avant vêlage)']].map(([k, lbl]) => html`<div class="fld">
                <label>${t(lbl)}</label><input data-cow-rule-day="${k}" type="number" step="1" value="${days[k] == null ? '' : days[k]}">
              </div>`)}
              <div class="fld"><label>${t('Tolérance UFL/kg MS')}</label><input data-cow-rule-tol type="number" step="0.01" min="0" value="${rules.ufl_per_kg_dm_tolerance == null ? '' : rules.ufl_per_kg_dm_tolerance}"></div>
            </div>
            <div class="switch-list" style="margin-bottom:12px">
              <label class="switch-line"><input type="checkbox" data-cow-rule-vl14 ${vl14Checked ? raw('checked') : ''}><span>${t('Vaches taries (−60 j) : VL14 obligatoire dans la ration')}</span></label>
            </div>
            <div class="table-wrap" style="margin-bottom:12px"><table class="t"><thead><tr>
              <th>${t('Phase')}</th><th class="n">${t('PDIN/UFL min')}</th><th class="n">${t('PDIN/UFL max')}</th><th class="n">${t('UFL/kg MS')}</th>
              <th class="n">${t('Concentré (% MS)')}</th><th class="n">${t('Foin (% MS)')}</th><th class="n">${t('Reste (% MS)')}</th><th></th>
            </tr></thead><tbody>
              ${keys.map(k => {
                const p = phases[k] || drafts[k] || template;
                const rem = Math.round((100 - Number(p.concentrate_pct || 0) - Number(p.hay_pct || 0)) * 10) / 10;
                return html`<tr>
                  <td><b>${t('Phase {n}', { n: k })}</b></td>
                  <td class="n"><input class="field-in in-sm" data-cow-rp="${k}" data-cow-rf="pdin_min" type="number" step="any" value="${p.pdin_ufl[0]}"></td>
                  <td class="n"><input class="field-in in-sm" data-cow-rp="${k}" data-cow-rf="pdin_max" type="number" step="any" value="${p.pdin_ufl[1]}"></td>
                  <td class="n"><input class="field-in in-sm" data-cow-rp="${k}" data-cow-rf="ufl" type="number" step="0.01" value="${p.ufl_per_kg_dm}"></td>
                  <td class="n"><input class="field-in in-sm" data-cow-rp="${k}" data-cow-rf="conc" type="number" step="any" value="${p.concentrate_pct}"></td>
                  <td class="n"><input class="field-in in-sm" data-cow-rp="${k}" data-cow-rf="hay" type="number" step="any" value="${p.hay_pct}"></td>
                  <td class="n muted">${fmt.num(rem, 1)} %</td>
                  <td class="n">${!['1', '2', '3', '4'].includes(k) ? html`<button type="button" class="btn small" data-cow-rule-del="${k}">${t('Supprimer')}</button>` : ''}</td>
                </tr>`;
              })}
            </tbody></table></div>
            <div class="form-foot">
              <button type="button" class="btn" data-cow-add-rule>+ ${t('Ajouter une règle de phase')}</button>
            </div>
          `);
        } else {
          inner = GT.section(t('Règles de santé par phase'), html`
            <div class="toolbar">
              <span class="muted grow">${t('Définissez les protocoles sanitaires, vaccins, quarantaines et délais d’attente selon l’âge ou la phase.')}</span>
              <button type="button" class="btn small" data-sp-sync-stage-tasks>${icon('tasks')}${t('Synchroniser les tâches d’âge')}</button>
              <button type="button" class="btn primary small" data-sp-add-stage>${icon('plus')}${t('Ajouter une étape')}</button>
            </div>
            <div class="table-wrap"><table class="t">
              <thead><tr><th>${t('Phase / Étape')}</th><th>${t('Tranche d’âge')}</th><th>${t('Protocole / Vaccin')}</th><th class="n">${t('Isolement (j)')}</th><th class="n">${t('Attente (j)')}</th><th>${t('Notes')}</th><th></th></tr></thead>
              <tbody>
                ${stages.length ? stages.map((st, idx) => html`<tr class="static">
                  <td><input class="field-in" type="text" data-sp-stage="${idx}:stage" value="${st.stage || ''}"></td>
                  <td><input class="field-in in-md" type="text" data-sp-stage="${idx}:age_range_days" value="${st.age_range_days || ''}"></td>
                  <td><input class="field-in" type="text" data-sp-stage="${idx}:vaccine_or_protocol" value="${st.vaccine_or_protocol || ''}"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="1" min="0" data-sp-stage="${idx}:isolation_days" value="${st.isolation_days == null ? 0 : st.isolation_days}"></td>
                  <td class="n"><input class="field-in in-sm" type="number" step="1" min="0" data-sp-stage="${idx}:withdrawal_days" value="${st.withdrawal_days == null ? 0 : st.withdrawal_days}"></td>
                  <td><input class="field-in" type="text" data-sp-stage="${idx}:notes" value="${st.notes || ''}"></td>
                  <td class="n"><button type="button" class="btn small ghost" data-sp-del-stage="${idx}">${t('Supprimer')}</button></td>
                </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucune règle configurée'), '')}</td></tr>`}
              </tbody>
            </table></div>
          `);
        }
      }

      return html`
        <div class="toolbar" style="margin-bottom:14px">
          <div class="tabs grow" role="tablist">
            ${SP_SETTINGS_TABS.map(([id, lbl]) => html`<button type="button" role="tab" aria-selected="${stTab === id ? 'true' : 'false'}" data-sp-set-tab="${id}">${t(lbl)}</button>`)}
          </div>
          <button type="button" class="btn" data-sp-reset-settings>${t('Valeurs par défaut')}</button>
          <button type="button" class="btn primary" data-sp-save-settings>${icon('save')}${t('Enregistrer')}</button>
        </div>
        ${inner}
      `;
    },
    view(d) {
      if (!d || !d.species) return GT.empty(t('Espèce introuvable'), '');
      const sp = d.species;
      const isCows = sp.code === 'cows';
      const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
      const habTitle = isFish ? t('Bassins') : t('Enclos');
      const tab = d.activeTab || (isCows ? 'settings' : 'overview');
      const s = d.kpis || {};
      const animals = d.animals || [];
      const habitats = d.habitats || [];
      const nutrition = d.nutrition_logs || [];
      const health = d.health_logs || [];
      const production = d.production_logs || [];
      const linkedFeeds = d.linked_feeds || [];
      const name = spName(sp);
      const spSet = d.spSettings || d.species_settings || {};
      const prodViewCfg = spSet.production || {};
      const tasks = d.tasks || [];
      const customLogs = d.customLogs || [];
      const subKey = d.subKey || '';
      /* La barre des 6 onglets a été retirée : la navigation latérale
       * affiche déjà ces mêmes entrées pour chaque animal. */
      const taskSubjectLabel = (id) => {
        const a = animals.find(x => String(x.id) === String(id));
        return a ? a.tag_or_batch : '—';
      };

      const showTopKpis = tab === 'overview' || (!isCows && tab === 'list');
      const kpisHtml = showTopKpis ? html`<dl class="kpi-strip">
        <div><dt>${t('Effectif actif')}</dt><dd>${fmt.int(s.total_count || 0)}</dd></div>
        <div><dt>${habTitle}</dt><dd>${fmt.int(s.habitats_count || 0)}<small>${s.total_capacity ? `/ ${fmt.int(s.total_capacity)}` : ''}</small></dd></div>
        <div><dt>${isCows ? t('Coût alim. & soins (annexes)') : t('Coût alimentaire & soins')}</dt><dd>${fmt.int((s.feed_cost || 0) + (s.health_cost || 0))}<small>${t('DA')}</small></dd></div>
        <div><dt>${isCows ? t('Autres recettes') : t('Recettes production')}</dt><dd style="color:var(--green)">${fmt.int(s.total_revenue || 0)}<small>${t('DA')}</small></dd></div>
      </dl>` : '';

      const ageLabel = (birthIso) => {
        if (!birthIso) return '—';
        const dms = Date.parse(String(birthIso).slice(0, 10) + 'T00:00:00');
        if (Number.isNaN(dms)) return '—';
        const days = Math.max(0, Math.floor((Date.now() - dms) / 86400000));
        if (days < 60) return `${days} ${t('j')}`;
        return `${Math.floor(days / 30.4)} ${t('mois')}`;
      };

      const renderSubjectAction = (a) => (a.is_legacy_cattle && a.legacy_kind && a.legacy_id)
        ? html`<button type="button" class="btn small" data-go="#/animal/${a.legacy_kind}/${a.legacy_id}">${t('Ouvrir fiche')}</button>`
        : html`<div class="row-actions">
            <button type="button" class="btn small" data-edit-animal="${a.id}">${t('Modifier')}</button>
            <button type="button" class="btn small ghost" data-del-animal="${a.id}">${t('Supprimer')}</button>
          </div>`;

      let tabBody = '';
      if (tab === 'settings') {
        tabBody = P.species._renderSpeciesSettings(d);
      } else if (tab === 'overview') {
        const activeAnimals = animals.filter(a => a.status === 'active');
        const previewAnimals = (activeAnimals.length ? activeAnimals : animals).slice(0, 8);
        const groupsList = (d.groups_summary && d.groups_summary.groups) || [];
        const openTasks = tasks.filter(x => !x.completed).slice(0, 5);
        const recentHealth = health.slice(0, 4);
        tabBody = html`
          ${BL.renderCharacteristicsBanner ? BL.renderCharacteristicsBanner(d.characteristics_summary, sp, spSet) : ''}
          <div id="gt-addons-species-overview-slot"></div>
          ${(groupsList.length || openTasks.length || recentHealth.length) ? html`
            <div class="cols two">
              ${GT.section(t('Groupes & segmentation'), groupsList.length ? html`
                <div class="table-wrap"><table class="t">
                  <thead><tr><th>${t('Nom du groupe')}</th><th>${t('Mode')}</th><th class="n">${t('Effectif')}</th></tr></thead>
                  <tbody>${groupsList.slice(0, 6).map(g => html`<tr class="static">
                    <td><b>${g.name}</b></td>
                    <td><span class="pill ${g.is_manual ? 'dry' : 'green'}">${t(g.is_manual ? 'Manuel' : 'Conditionnel')}</span></td>
                    <td class="n"><b>${fmt.int(g.headcount || 0)}</b></td>
                  </tr>`)}</tbody>
                </table></div>
              ` : html`<p class="muted">${t('Aucun groupe enregistré')}</p>`)}
              ${GT.section(t('Activité récente (santé & tâches)'), html`
                ${openTasks.length ? html`<div style="margin-bottom:8px">${openTasks.map(tk => html`
                  <div class="row-line">
                    <div class="grow"><b>${tk.title}</b><div class="sub">${tk.due_date ? fmt.date(tk.due_date) : '—'}</div></div>
                    <span class="pill ${(!tk.completed && fmt.days(tk.due_date) < 0) ? 'red' : 'dry'}">${t(tk.completed ? 'Terminée' : 'À faire')}</span>
                  </div>`)}</div>` : ''}
                ${recentHealth.length ? html`<div>${recentHealth.map(hl => html`
                  <div class="row-line">
                    <div class="grow"><b>${hl.title || t(hl.event_type)}</b><div class="sub">${fmt.date(hl.event_date)} · ${t(hl.event_type)}</div></div>
                    ${hl.withdrawal_until ? html`<span class="pill red">${fmt.date(hl.withdrawal_until)}</span>` : ''}
                  </div>`)}</div>` : (!openTasks.length ? html`<p class="muted">${t('Aucun groupe ou aucune tâche à afficher.')}</p>` : '')}
              `)}
            </div>
          ` : ''}
          ${habitats.length ? GT.section(habTitle, html`
            <div class="shape-grid">
              ${habitats.map(h => html`<div class="shape-card ${isFish ? 'is-pond' : ''}">
                <div class="shape-card-head">
                  <div><b>${h.code}</b>${h.name ? html` — ${h.name}` : ''}</div>
                  <span class="pill ${h.capacity && h.occupied >= h.capacity ? 'red' : 'green'}">${fmt.int(h.occupied || 0)}${h.capacity ? ` / ${fmt.int(h.capacity)}` : ''}</span>
                </div>
                ${GT.renderHabitatShape(h.shape, h.habitat_type, h)}
                ${isFish ? html`<div class="pond-metrics">
                  <span>${t('Volume')}: <b>${fmt.num(h.volume_m3 || 0, 1)} m³</b></span>
                  ${h.water_temp_c != null ? html`<span>${t('Temp.')}: <b>${fmt.num(h.water_temp_c, 1)} °C</b></span>` : ''}
                  ${h.water_ph != null ? html`<span>pH: <b>${fmt.num(h.water_ph, 2)}</b></span>` : ''}
                  ${h.dissolved_oxygen != null ? html`<span>O₂: <b>${fmt.num(h.dissolved_oxygen, 1)} mg/L</b></span>` : ''}
                </div>` : ''}
              </div>`)}
            </div>
          `) : ''}
          ${GT.section(t('Aperçu des sujets & lots récents'), html`
            <div class="toolbar">
              <span class="muted grow">${t('{n} lot(s) ou sujet(s) actif(s)', { n: activeAnimals.length })}</span>
              <button type="button" class="btn small" data-go="#/${isCows ? 'herd' : `species/${sp.code}/list`}">${t('Voir toute la liste')}</button>
              ${isCows ? '' : html`<button type="button" class="btn primary" data-add-animal>${icon('plus')}${t('Ajouter un sujet / lot')}</button>`}
            </div>
            <div class="table-wrap"><table class="t">
              <thead><tr><th>${t('Boucle / Lot')}</th><th>${t('Nom')}</th><th>${t('Race')}</th><th>${t('Groupe / Lot')}</th><th>${habTitle}</th><th class="n">${t('Effectif')}</th><th class="n">${t('Poids moyen (kg)')}</th><th>${t('Statut')}</th><th></th></tr></thead>
              <tbody>
                ${previewAnimals.length ? previewAnimals.map(a => html`<tr class="static">
                  <td><b>${a.tag_or_batch}</b></td>
                  <td>${a.name || '—'}</td>
                  <td>${a.breed || '—'}</td>
                  <td>${a.group_name || (a.lot ? t(SHEEP_LOT_LABELS[a.lot] || a.lot) : '—')}</td>
                  <td>${a.habitat_label || '—'}</td>
                  <td class="n">${fmt.int(a.count || 1)}</td>
                  <td class="n">${a.avg_weight_kg != null ? fmt.num(a.avg_weight_kg, 1) : '—'}</td>
                  <td><span class="pill ${a.status === 'active' ? 'green' : ''}">${t(a.status === 'active' ? 'Actif' : a.status === 'sold' ? 'Vendu' : a.status === 'deceased' ? 'Décédé' : (a.status || 'Actif'))}</span></td>
                  <td class="n">${renderSubjectAction(a)}</td>
                </tr>`) : html`<tr class="static"><td colspan="9">${GT.empty(t('Aucun sujet ou lot enregistré'), t('Ajoutez un sujet ou un lot pour commencer le suivi.'))}</td></tr>`}
              </tbody>
            </table></div>
          `)}
          ${((spSet.menu_config && spSet.menu_config.custom_sections) || []).length ? GT.section(t('Sections de suivi'), html`
            <div class="toolbar" style="flex-wrap:wrap">
              ${(spSet.menu_config.custom_sections || []).filter(s => s.show_in_menu !== false).map(sec => {
                const lbl = I18N.lang === 'ar' ? (sec.label_ar || sec.label_fr) : (sec.label_fr || sec.label_ar);
                return html`<button type="button" class="btn small" data-go="#/species/${sp.code}/custom/${sec.key}">${icon(sec.icon || 'tag')}${lbl || sec.key}</button>`;
              })}
            </div>
          `) : ''}
        `;
      } else if (tab === 'groups') {
        tabBody = BL.renderGroupsTab ? BL.renderGroupsTab(d) : '';
      } else if (tab === 'resting_place') {
        tabBody = BL.renderRestingPlaceTab ? BL.renderRestingPlaceTab(d) : '';
      } else if (tab === 'genealogy') {
        tabBody = BL.renderGenealogyTab ? BL.renderGenealogyTab(d) : '';
      } else if (tab === 'growth') {
        tabBody = BL.renderGrowthTab ? BL.renderGrowthTab(d) : '';
      } else if (tab === 'list') {
        const lf = P.species._listFilter || (P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '' });
        const listPenOptions = habitats.map(h => [String(h.id), `${h.code}${h.name ? ' — ' + h.name : ''}`]);
        const listGroupNames = Array.from(new Set(animals.map(a => String(a.group_name || '').trim()).filter(Boolean))).sort();
        const filterAnimals = (rows) => rows.filter(a => {
          if (lf.status !== 'all' && String(a.status || 'active') !== lf.status) return false;
          if (lf.sex && String(a.sex || '') !== lf.sex) return false;
          if (lf.pen && String(a.pen_id == null ? '' : a.pen_id) !== String(lf.pen)) return false;
          if (lf.group && String(a.group_name || '') !== lf.group) return false;
          const q = String(lf.q || '').trim().toLowerCase();
          if (q) {
            const hay = [a.tag_or_batch, a.name, a.breed, a.group_name, a.habitat_label, a.notes].join(' ').toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        });
        const listRowsHtml = (rows) => (rows.length ? rows.map(a => html`<tr class="static">
          <td><b>${a.tag_or_batch}</b></td>
          <td>${a.name || '—'}</td>
          <td>${a.breed || '—'}</td>
          <td>${a.sex ? t(a.sex) : '—'}</td>
          <td>${a.group_name || (a.lot ? t(SHEEP_LOT_LABELS[a.lot] || a.lot) : '—')}</td>
          <td>${ageLabel(a.birth_or_stock_date)}</td>
          <td>${a.habitat_label || '—'}</td>
          <td class="n">${fmt.int(a.count || 1)}</td>
          <td class="n">${a.avg_weight_kg != null ? fmt.num(a.avg_weight_kg, 1) : '—'}</td>
          <td><span class="pill ${a.status === 'active' ? 'green' : ''}">${t(a.status === 'active' ? 'Actif' : a.status === 'sold' ? 'Vendu' : a.status === 'deceased' ? 'Décédé' : (a.status || 'Actif'))}</span></td>
          <td class="n">${renderSubjectAction(a)}</td>
        </tr>`).map(x => x.s).join('') : html`<tr class="static"><td colspan="11">${GT.empty(t('Aucun sujet ou lot enregistré'), t('Ajustez les filtres ou ajoutez un sujet / lot.'))}</td></tr>`.s);
        const visibleAnimals = filterAnimals(animals);
        P.species._listRedraw = () => {
          const tb = $('[data-list-tbody]');
          if (tb) tb.innerHTML = listRowsHtml(filterAnimals(animals));
          const cntEl = $('[data-list-count]');
          if (cntEl) cntEl.textContent = t('{n} lot(s) ou sujet(s) affiché(s)', { n: filterAnimals(animals).length });
        };
        tabBody = html`
          ${GT.section(t('{name} — liste des sujets et lots', { name }), html`
            <div class="toolbar" style="margin-bottom:8px">
              <input class="field-in in-md" type="search" data-list-q placeholder="${t('Rechercher (boucle, nom, race…)')}" value="${esc(lf.q)}">
              <select class="field-in in-sm" data-list-status>
                <option value="all" ${lf.status === 'all' ? raw('selected') : ''}>${t('Tous statuts')}</option>
                <option value="active" ${lf.status === 'active' ? raw('selected') : ''}>${t('Actif')}</option>
                <option value="sold" ${lf.status === 'sold' ? raw('selected') : ''}>${t('Vendu')}</option>
                <option value="deceased" ${lf.status === 'deceased' ? raw('selected') : ''}>${t('Décédé')}</option>
              </select>
              <select class="field-in in-sm" data-list-sex>
                <option value="">${t('Tous sexes')}</option>
                <option value="Femelle" ${lf.sex === 'Femelle' ? raw('selected') : ''}>${t('Femelle')}</option>
                <option value="Mâle" ${lf.sex === 'Mâle' ? raw('selected') : ''}>${t('Mâle')}</option>
                <option value="Mixte" ${lf.sex === 'Mixte' ? raw('selected') : ''}>${t('Mixte')}</option>
              </select>
              <select class="field-in in-sm" data-list-pen>
                <option value="">${t('Tous les enclos')}</option>
                ${listPenOptions.map(([id, lbl]) => html`<option value="${id}" ${String(lf.pen) === String(id) ? raw('selected') : ''}>${esc(lbl)}</option>`)}
              </select>
              ${listGroupNames.length ? html`<select class="field-in in-sm" data-list-group>
                <option value="">${t('Tous groupes')}</option>
                ${listGroupNames.map(gn => html`<option value="${esc(gn)}" ${lf.group === gn ? raw('selected') : ''}>${esc(gn)}</option>`)}
              </select>` : ''}
              <button type="button" class="btn small ghost" data-list-reset>${t('Réinitialiser')}</button>
            </div>
            <div class="toolbar">
              <span class="muted grow" data-list-count>${t('{n} lot(s) ou sujet(s) affiché(s)', { n: visibleAnimals.length })}</span>
              <button type="button" class="btn primary" data-add-animal>${icon('plus')}${t('Ajouter un sujet / lot')}</button>
            </div>
            <div class="table-wrap"><table class="t">
              <thead><tr><th>${t('Boucle / Lot')}</th><th>${t('Nom')}</th><th>${t('Race')}</th><th>${t('Sexe')}</th><th>${t('Groupe / Lot')}</th><th>${t('Âge')}</th><th>${habTitle}</th><th class="n">${t('Effectif')}</th><th class="n">${t('Poids moyen (kg)')}</th><th>${t('Statut')}</th><th></th></tr></thead>
              <tbody data-list-tbody>${listRowsHtml(visibleAnimals)}</tbody>
            </table></div>
          `)}
        `;
      } else if (tab === 'habitats') {
        tabBody = html`
          <div class="toolbar">
            <span class="muted grow">${isFish ? t('Gestion des bassins aquacoles : volume d’eau, profondeur, température, pH, oxygène dissous et forme.') : t('Gestion des enclos avec formes géométriques et dimensions.')}</span>
            ${(spSet.modules && spSet.modules.resting_place) ? html`<button type="button" class="btn small" data-go="#/species/${sp.code}/resting_place">${icon('pens')}${t('Lieux de repos')}</button>` : ''}
            <button type="button" class="btn primary" data-add-habitat>${icon('plus')}${isFish ? t('Nouveau bassin') : t('Nouvel enclos')}</button>
          </div>
          ${habitats.length ? html`<div class="shape-grid">
            ${habitats.map(h => html`<article class="shape-card ${isFish ? 'is-pond' : ''}">
              <div class="shape-card-head">
                <div><b>${h.code}</b>${h.name ? html` — ${h.name}` : ''}</div>
                <span class="pill ${h.capacity && h.occupied >= h.capacity ? 'red' : 'green'}">${fmt.int(h.occupied || 0)} / ${fmt.int(h.capacity || 0)} (${fmt.num(h.occupancy_pct || 0, 0)}%)</span>
              </div>
              ${GT.renderHabitatShape(h.shape, h.habitat_type, h)}
              ${isFish ? html`<div class="pond-metrics">
                <span>${t('Volume')}: <b>${fmt.num(h.volume_m3 || 0, 1)} m³</b></span>
                <span>${t('Profondeur')}: <b>${h.depth_m != null ? fmt.num(h.depth_m, 2) + ' m' : '—'}</b></span>
                <span>${t('Temp. eau')}: <b>${h.water_temp_c != null ? fmt.num(h.water_temp_c, 1) + ' °C' : '—'}</b></span>
                <span>pH: <b>${h.water_ph != null ? fmt.num(h.water_ph, 2) : '—'}</b></span>
                <span>O₂: <b>${h.dissolved_oxygen != null ? fmt.num(h.dissolved_oxygen, 1) + ' mg/L' : '—'}</b></span>
              </div>` : html`<div class="pond-metrics">
                <span>${t('Type')}: <b>${t(HABITAT_LABELS[h.habitat_type] || h.habitat_type)}</b></span>
                <span>${t('Surface approx.')}: <b>${h.length_m && h.width_m ? fmt.num(h.length_m * h.width_m, 1) + ' m²' : '—'}</b></span>
              </div>`}
              ${h.notes ? html`<p class="muted" style="margin:6px 0 0">${h.notes}</p>` : ''}
              <div class="row-actions" style="margin-top:10px">
                <button type="button" class="btn small" data-edit-habitat="${h.id}">${t('Modifier')}</button>
                <button type="button" class="btn small ghost" data-del-habitat="${h.id}">${t('Supprimer')}</button>
              </div>
            </article>`)}
          </div>` : GT.empty(isFish ? t('Aucun bassin enregistré') : t('Aucun enclos enregistré'), t('Cliquez sur le bouton ci-dessus pour en créer un.'))}
        `;
      } else if (tab === 'nutrition') {
        tabBody = html`
          ${GT.section(t('Aliments liés depuis l’Entrepôt central'), html`
            <div class="toolbar">
              <span class="muted grow">${t('Seuls les aliments liés à cette espèce apparaissent ici. Les déductions mettent à jour l’entrepôt central en temps réel.')}</span>
              <button type="button" class="btn primary" data-link-wh-feed>${icon('plus')}${t('Lier un aliment de l’entrepôt')}</button>
            </div>
            <div class="table-wrap"><table class="t">
              <thead><tr><th>${t('Aliment')}</th><th>${t('Catégorie')}</th><th class="n">${t('Stock disponible')}</th><th class="n">${t('Seuil min')}</th><th class="n">${t('Coût unit. (DA)')}</th><th>${t('Emplacement')}</th><th></th></tr></thead>
              <tbody>
                ${linkedFeeds.length ? linkedFeeds.map(lf => html`<tr class="static">
                  <td><b>${lf.display_name || lf.name}</b>${lf.batch_id ? html` <small class="muted">(${lf.batch_id})</small>` : ''}${lf.is_low ? html` <span class="pill red">${t('Stock bas')}</span>` : ''}</td>
                  <td>${t(Object.fromEntries(WAREHOUSE_CATEGORIES)[lf.category] || lf.category)}</td>
                  <td class="n"><b>${fmt.num(lf.quantity, 1)}</b> ${lf.unit || 'kg'}</td>
                  <td class="n">${fmt.num(lf.min_stock_threshold || 0, 1)}</td>
                  <td class="n">${fmt.num(lf.unit_cost || 0, 2)}</td>
                  <td>${lf.location || '—'}</td>
                  <td class="n"><div class="row-actions">
                    <button type="button" class="btn small primary" data-feed-from-link="${lf.warehouse_item_id}">${t('Distribuer')}</button>
                    <button type="button" class="btn small ghost" data-unlink-wh-feed="${lf.link_id}">${t('Délier')}</button>
                  </div></td>
                </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucun aliment lié pour cette espèce'), t('Cliquez sur « Lier un aliment de l’entrepôt » pour assigner un aliment du stock central.'))}</td></tr>`}
              </tbody>
            </table></div>
          `)}
          ${GT.section(t('Historique des distributions alimentaires'), html`
            <div class="toolbar">
              <span class="muted grow">${t('Distributions alimentaires (avec déduction automatique du stock Entrepôt lié).')}</span>
              <button type="button" class="btn primary" data-add-nutrition>${icon('plus')}${t('Nouvelle distribution')}</button>
            </div>
            <div class="table-wrap"><table class="t">
              <thead><tr><th>${t('Date')}</th><th>${t('Aliment')}</th><th class="n">${t('Quantité')}</th><th class="n">${t('Coût (DA)')}</th><th>${t('Entrepôt')}</th><th>${t('Notes')}</th><th></th></tr></thead>
              <tbody>
                ${nutrition.length ? nutrition.map(n => html`<tr class="static">
                  <td>${fmt.date(n.log_date)}</td>
                  <td><b>${n.feed_name}</b></td>
                  <td class="n">${fmt.num(n.quantity, 2)} ${n.unit || 'kg'}</td>
                  <td class="n">${fmt.int(n.cost || 0)}</td>
                  <td>${n.deduct_stock ? html`<span class="pill green">${n.warehouse_item_name || t('Stock déduit')}</span>` : '—'}</td>
                  <td>${n.notes || '—'}</td>
                  <td class="n"><button type="button" class="btn small ghost" data-del-nutrition="${n.id}">${t('Supprimer')}</button></td>
                </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucune distribution saisie'), '')}</td></tr>`}
              </tbody>
            </table></div>
          `)}
        `;
      } else if (tab === 'health') {
        tabBody = html`
          <div class="toolbar">
            <span class="muted grow">${t('Soins, vaccins, mortalité ou contrôles sanitaires.')}</span>
            <button type="button" class="btn primary" data-add-health>${icon('plus')}${t('Nouvelle intervention')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Date')}</th><th>${t('Libellé')}</th><th>${t('Type')}</th><th>${t('Traitement')}</th><th>${t('Délai d’attente')}</th><th class="n">${t('Coût (DA)')}</th><th></th></tr></thead>
            <tbody>
              ${health.length ? health.map(h => html`<tr class="static">
                <td>${fmt.date(h.event_date)}</td>
                <td><b>${h.title || '—'}</b></td>
                <td>${t(h.event_type)}</td>
                <td>${h.treatment || h.warehouse_item_name || '—'}</td>
                <td>${h.withdrawal_until ? html`<span class="pill red">${fmt.date(h.withdrawal_until)}</span>` : '—'}</td>
                <td class="n">${fmt.int(h.cost || 0)}</td>
                <td class="n"><button type="button" class="btn small ghost" data-del-health="${h.id}">${t('Supprimer')}</button></td>
              </tr>`) : html`<tr class="static"><td colspan="7">${GT.empty(t('Aucune intervention enregistrée'), '')}</td></tr>`}
            </tbody>
          </table></div>
        `;
      } else if (tab === 'production') {
        const catalog = (d.production_catalog && d.production_catalog.length ? d.production_catalog : null)
          || (GT.meta && GT.meta.production_catalog)
          || DEFAULT_PROD_CATALOG;
        const prodKey = subKey;
        const typePrefs = prodViewCfg.type_prefs || {};
        const matchedPt = prodKey ? catalog.find(x => x.key === prodKey) : null;
        const matchedCt = prodKey ? (prodViewCfg.custom_types || []).find(x => x.key === prodKey) : null;
        const prefFor = prodKey ? (typePrefs[prodKey] || {}) : {};
        const prodLabel = prodKey
          ? (matchedCt ? matchedCt.label_fr : (matchedPt ? matchedPt.name_fr : prodKey))
          : '';
        const prodUnit = matchedCt ? (matchedCt.unit || 'kg') : (matchedPt ? matchedPt.default_unit : 'kg');
        const prodIconKey = prefFor.icon || (matchedCt ? matchedCt.icon : (matchedPt ? matchedPt.icon : 'other'));
        const prodDisplayName = I18N.lang === 'ar'
          ? (prefFor.label_ar || (matchedCt ? matchedCt.label_ar : (matchedPt ? matchedPt.name_ar : prodLabel)))
          : (prefFor.label_fr || prodLabel);
        const labelsToMatch = prodKey
          ? [prodKey, prodLabel, prodDisplayName, prefFor.label_fr, prefFor.label_ar,
             matchedPt && matchedPt.name_fr, matchedPt && matchedPt.name_ar,
             matchedCt && matchedCt.label_fr, matchedCt && matchedCt.label_ar,
             matchedCt && matchedCt.key].filter(Boolean)
          : [];
        const baseList = prodKey
          ? production.filter(p => labelsToMatch.includes(p.metric_type))
          : production;
        /* Libellé d'un relevé dans la langue active, y compris pour les clés
         * brutes renvoyées par le serveur (« live_production », anciens
         * libellés français…) : catalogue → type_prefs → types personnalisés
         * → t(clé) en dernier recours. */
        const metricLabel = (mt) => {
          const key = String(mt == null ? '' : mt);
          const pt = catalog.find(x => x.key === key);
          const ct = (prodViewCfg.custom_types || []).find(x => x.key === key);
          const pf = typePrefs[key] || {};
          if (I18N.lang === 'ar') {
            return pf.label_ar || (ct && ct.label_ar) || (pt && pt.name_ar) || t(key);
          }
          return pf.label_fr || (ct && ct.label_fr) || (pt && pt.name_fr) || t(key);
        };
        /* --- État des filtres (conservé d'un rendu à l'autre) --- */
        const filter = P.species._prodFilter
          || (P.species._prodFilter = { q: '', disp: 'all', pen: '', from: '', to: '' });
        const matches = (p) => {
          if (filter.disp !== 'all' && String(p.disposition || 'sold') !== filter.disp) return false;
          if (filter.pen && String(p.pen_id == null ? '' : p.pen_id) !== String(filter.pen)) return false;
          const day = String(p.log_date || '');
          if (filter.from && day < filter.from) return false;
          if (filter.to && day > filter.to) return false;
          const q = String(filter.q || '').trim().toLowerCase();
          if (q) {
            const hay = [p.notes, p.quality_notes, p.lot_or_batch, p.metric_type,
              metricLabel(p.metric_type)].join(' ').toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        };
        const rowsOf = (list) => list.filter(matches);
        const visibleProduction = rowsOf(baseList);
        const sumQty = (list, disp) => list
          .filter(p => String(p.disposition || 'sold') === disp)
          .reduce((s, p) => s + Number(p.quantity || 0), 0);
        const totalQty = visibleProduction.reduce((s, p) => s + Number(p.quantity || 0), 0);
        const soldQty = sumQty(visibleProduction, 'sold');
        const storedQty = sumQty(visibleProduction, 'stored');
        const totalRevenue = visibleProduction.reduce((s, p) => s + Number(p.revenue_amount || 0), 0);
        const dailyTarget = Number(prefFor.daily_target || (matchedCt && matchedCt.daily_target) || 0) || 0;
        const todayQty = baseList
          .filter(p => String(p.log_date || '') === GT.today())
          .reduce((s, p) => s + Number(p.quantity || 0), 0);
        const targetPct = dailyTarget > 0 ? Math.round((todayQty / dailyTarget) * 100) : null;

        const dispCls = { sold: 'green', stored: 'calf', used: 'dry' };
        const dispLbl = { sold: t('Vendu'), stored: t('Stocké'), used: t('Usage interne') };
        const habLabel = (pid) => {
          const h = (d.habitats || []).find(x => String(x.id) === String(pid));
          if (!h) return '—';
          return (h.code || '') + (h.name ? ' — ' + h.name : '');
        };
        const calcMethods = (d.production_calculation_methods && d.production_calculation_methods.length
          ? d.production_calculation_methods : null)
          || (GT.meta && GT.meta.production_calculation_methods) || [];
        const calcMethodLabel = (mk) => {
          const m = calcMethods.find(x => x.key === mk);
          return m ? t(m.label_fr) : t(mk || 'Manuel');
        };
        /* Lignes du tableau : renvoyées en chaîne pour permettre le
         * rafraîchissement partiel lors d'un changement de filtre. */
        const prodRowsHtml = (list) => (list.length
          ? list.map(p => {
            const disp = String(p.disposition || 'sold');
            return html`<tr class="static">
              <td>${fmt.date(p.log_date)}</td>
              ${!prodKey ? html`<td><b>${esc(metricLabel(p.metric_type))}</b></td>` : ''}
              <td>${p.pen_id ? esc(habLabel(p.pen_id)) : '—'}</td>
              <td>${p.lot_or_batch ? esc(p.lot_or_batch) : (p.head_count ? t('{n} têtes', { n: p.head_count }) : '—')}</td>
              <td><span class="pill ${dispCls[disp] || ''}">${dispLbl[disp] || t('Vendu')}</span></td>
              <td class="n">${fmt.num(p.quantity, 2)}</td>
              <td>${p.unit || 'kg'}</td>
              <td><span class="pill dry">${calcMethodLabel(p.calculation_method || 'manual')}</span></td>
              <td class="n">${p.computed_value != null ? fmt.num(p.computed_value, 2) : '—'}</td>
              <td class="n">${p.unit_price ? fmt.num(p.unit_price, 2) : '—'}</td>
              <td>${p.quality_notes || '—'}</td>
              <td class="n">${fmt.int(p.revenue_amount || 0)}</td>
              <td class="n">
                <button type="button" class="btn small ghost" data-edit-production="${p.id}">${t('Modifier')}</button>
                ${disp === 'stored' && !p.warehouse_item_id ? html`<button type="button" class="btn small ghost" data-export-prod-wh="${p.id}">${t('→ Entrepôt')}</button>` : ''}
                <button type="button" class="btn small ghost" data-del-production="${p.id}">${t('Supprimer')}</button>
              </td>
            </tr>`;
          }).map(x => x.s).join('')
          : html`<tr class="static"><td colspan="${!prodKey ? 13 : 12}">${GT.empty(t('Aucun relevé de production'), '')}</td></tr>`.s);

        const costsTotal = (s.feed_cost || 0) + (s.health_cost || 0);
        const kpiHtmlFor = (list) => {
          const rev = list.reduce((acc, p) => acc + Number(p.revenue_amount || 0), 0);
          if (!prodKey) {
            const net = rev - costsTotal;
            return html`<dl class="kpi-strip" id="prod-kpi">
              <div><dt>${t('Relevés')}</dt><dd>${fmt.int(list.length)}<small>${t('sur {n}', { n: baseList.length })}</small></dd></div>
              <div><dt>${t('Recettes production')}</dt><dd style="color:var(--green)">${fmt.int(rev)}<small>${t('DA')}</small></dd></div>
              <div><dt>${t('Coût alimentaire & soins')}</dt><dd>${fmt.int(costsTotal)}<small>${t('DA')}</small></dd></div>
              <div><dt>${t('Solde net')}</dt><dd style="color:${net < 0 ? 'var(--red)' : 'var(--green)'}">${fmt.int(net)}<small>${t('DA')}</small></dd></div>
            </dl>`;
          }
          const q = list.reduce((acc, p) => acc + Number(p.quantity || 0), 0);
          const sld = sumQty(list, 'sold');
          const st = sumQty(list, 'stored');
          return html`<dl class="kpi-strip" id="prod-kpi">
            <div><dt>${t('Type de production')}</dt><dd>${icon(prodIconKey || 'other')} ${prodDisplayName}</dd></div>
            <div><dt>${t('Quantité totale')}</dt><dd>${fmt.num(q, 2)}<small>${prodUnit}</small>
              ${st > 0 ? html`<small>${t('Vendu {a} · Stocké {b}', { a: fmt.num(sld, 2), b: fmt.num(st, 2) })}</small>` : ''}
              ${targetPct != null ? html`<small>${t('Objectif {v} {u} — {p} %', { v: fmt.num(dailyTarget, 2), u: prodUnit, p: targetPct })}</small>` : ''}
            </dd></div>
            <div><dt>${t('Recettes production')}</dt><dd style="color:var(--green)">${fmt.int(rev)}<small>${t('DA')}</small></dd></div>
            <div><dt>${t('Relevés')}</dt><dd>${fmt.int(list.length)}<small>${t('sur {n}', { n: baseList.length })}</small></dd></div>
          </dl>`;
        };
        const kpiHtml = kpiHtmlFor(visibleProduction);
        const prodLinks = [];
        catalog.forEach(pt => {
          if (pt.key === 'other' || !(prodViewCfg.enabled_types || []).includes(pt.key)) return;
          const pref = typePrefs[pt.key] || {};
          const lbl = I18N.lang === 'ar'
            ? (pref.label_ar || pt.name_ar || pt.name_fr)
            : (pref.label_fr || pt.name_fr);
          const route = sp.code === 'cows' && pt.key === 'milk' ? 'milk' : `species/${sp.code}/production/${pt.key}`;
          prodLinks.push({ route, label: lbl, icon: pref.icon || pt.icon || 'other' });
        });
        (prodViewCfg.custom_types || []).forEach(ct => {
          if (!ct.key) return;
          const lbl = I18N.lang === 'ar' ? (ct.label_ar || ct.label_fr) : (ct.label_fr || ct.label_ar);
          prodLinks.push({ route: `species/${sp.code}/production/${ct.key}`, label: lbl || ct.key, icon: ct.icon || 'other' });
        });
        P.species._prodAll = baseList;
        P.species._prodMetricLabel = metricLabel;
        P.species._prodRedraw = () => {
          const list = rowsOf(baseList);
          const tb = $('[data-prod-tbody]');
          if (tb) tb.innerHTML = prodRowsHtml(list);
          const kpi = $('#prod-kpi');
          if (kpi) kpi.outerHTML = kpiHtmlFor(list).s;
        };

        const penOptions = (d.habitats || []).map(h => [h.id,
          (h.code || '') + (h.name ? ' — ' + h.name : '')]);
        tabBody = html`
          ${prodLinks.length ? html`<div class="toolbar" style="margin-bottom:10px;flex-wrap:wrap">
            ${prodLinks.map(pl => html`<button type="button" class="btn small ${prodKey && pl.route.endsWith('/' + prodKey) ? 'primary' : ''}" data-go="#/${pl.route}">${icon(pl.icon)}${pl.label}</button>`)}
          </div>` : ''}
          ${kpiHtml}
          <div class="toolbar" style="margin-bottom:8px">
            <input class="field-in in-md" type="search" data-prod-q placeholder="${t('Rechercher (notes, qualité, lot…)')}" value="${esc(filter.q)}">
            <select class="field-in in-sm" data-prod-disp>
              <option value="all" ${filter.disp === 'all' ? raw('selected') : ''}>${t('Toutes destinations')}</option>
              <option value="sold" ${filter.disp === 'sold' ? raw('selected') : ''}>${t('Vendu')}</option>
              <option value="stored" ${filter.disp === 'stored' ? raw('selected') : ''}>${t('Stocké')}</option>
              <option value="used" ${filter.disp === 'used' ? raw('selected') : ''}>${t('Usage interne')}</option>
            </select>
            <select class="field-in in-sm" data-prod-pen>
              <option value="">${t('Tous les enclos')}</option>
              ${penOptions.map(([id, lbl]) => html`<option value="${id}" ${String(filter.pen) === String(id) ? raw('selected') : ''}>${esc(lbl)}</option>`)}
            </select>
            <input class="field-in in-sm" type="date" data-prod-from value="${esc(filter.from)}" aria-label="${t('Du')}" title="${t('Du')}">
            <input class="field-in in-sm" type="date" data-prod-to value="${esc(filter.to)}" aria-label="${t('Au')}" title="${t('Au')}">
            <button type="button" class="btn small ghost" data-prod-reset>${t('Réinitialiser')}</button>
          </div>
          <div class="toolbar">
            <span class="muted grow">${prodKey ? t('Relevés de production : {name}', { name: prodDisplayName }) : t('Suivi de la production et des recettes selon les types configurés dans Paramètres de l’animal.')}</span>
            ${prodKey ? html`<button type="button" class="btn small" data-prod-settings data-prod-settings-key="${prodKey}">${icon('settings')}${t('Paramètres du produit')}</button>` : ''}
            <button type="button" class="btn small" data-prod-print>${icon('print')}${t('Imprimer / Export')}</button>
            <button type="button" class="btn primary" data-add-production ${prodKey ? raw(`data-prod-key="${prodKey}"`) : ''}>${icon('plus')}${t('Nouvelle production')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr>
              <th>${t('Date')}</th>${!prodKey ? html`<th>${t('Type de produit')}</th>` : ''}<th>${t('Enclos / Habitat')}</th><th>${t('Lot / Client')}</th>
              <th>${t('Destination')}</th><th class="n">${t('Quantité')}</th><th>${t('Unité')}</th>
              <th>${t('Méthode')}</th><th class="n">${t('Volume calculé')}</th>
              <th class="n">${t('Prix unitaire (DA)')}</th><th>${t('Qualité')}</th>
              <th class="n">${t('Recette (DA)')}</th><th></th>
            </tr></thead>
            <tbody data-prod-tbody>${prodRowsHtml(visibleProduction)}</tbody>
          </table></div>
        `;
      } else if (tab === 'tasks') {
        tabBody = html`
          <div class="toolbar">
            <span class="muted grow">${t('Tâches de suivi de l’espèce : soins, contrôles et échéances.')}</span>
            <button type="button" class="btn primary" data-add-task>${icon('plus')}${t('Nouvelle tâche')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Échéance')}</th><th>${t('Sujet / lot')}</th><th>${t('Tâche')}</th><th>${t('Détails')}</th><th>${t('Statut')}</th><th></th></tr></thead>
            <tbody>
              ${tasks.length ? tasks.map(task => html`<tr class="static">
                <td>${fmt.date(task.due_date)}${(!task.completed && fmt.days(task.due_date) < 0) ? html` <span class="pill red">${t('En retard')}</span>` : ''}</td>
                <td>${task.animal_id ? taskSubjectLabel(task.animal_id) : html`<span class="muted">${t('Toute l’espèce')}</span>`}</td>
                <td><b>${task.title}</b></td>
                <td>${task.details || '—'}</td>
                <td><span class="pill ${task.completed ? 'green' : ''}">${t(task.completed ? 'Terminée' : 'À faire')}</span></td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small" data-toggle-task="${task.id}" data-task-done="${task.completed ? '1' : '0'}">${t(task.completed ? 'Rouvrir' : 'Terminer')}</button>
                  <button type="button" class="btn small" data-edit-task="${task.id}">${t('Modifier')}</button>
                  <button type="button" class="btn small ghost" data-del-task="${task.id}">${t('Supprimer')}</button>
                </div></td>
              </tr>`) : html`<tr class="static"><td colspan="6">${GT.empty(t('Aucune tâche enregistrée'), t('Ajoutez une tâche pour suivre les soins et échéances de cette espèce.'))}</td></tr>`}
            </tbody>
          </table></div>
        `;
      } else if (tab === 'custom') {
        const sections = (spSet.menu_config && spSet.menu_config.custom_sections) || [];
        const section = sections.find(s => s.key === subKey)
          || { key: subKey, label_fr: subKey, label_ar: subKey, icon: 'tag', unit: '' };
        const secLabel = I18N.lang === 'ar' ? (section.label_ar || section.label_fr) : (section.label_fr || section.label_ar);
        const secUnit = section.unit || '';
        const totalValue = customLogs.reduce((sum, cl) => sum + Number(cl.value_num || 0), 0);
        const totalCost = customLogs.reduce((sum, cl) => sum + Number(cl.cost || 0), 0);
        const totalRevenue = customLogs.reduce((sum, cl) => sum + Number(cl.revenue || 0), 0);
        tabBody = html`
          <dl class="kpi-strip">
            <div><dt>${t('Section de suivi')}</dt><dd>${icon(section.icon || 'tag')} ${secLabel}</dd></div>
            <div><dt>${t('Fiches')}</dt><dd>${fmt.int(customLogs.length)}</dd></div>
            <div><dt>${t('Valeur totale')}</dt><dd>${fmt.num(totalValue, 2)}${secUnit ? html`<small>${secUnit}</small>` : ''}</dd></div>
            <div><dt>${t('Coût (DA)')}</dt><dd>${fmt.int(totalCost)}</dd></div>
            <div><dt>${t('Recette (DA)')}</dt><dd style="color:var(--green)">${fmt.int(totalRevenue)}</dd></div>
          </dl>
          <div class="toolbar">
            <span class="muted grow">${icon(section.icon || 'tag')} ${secLabel}${secUnit ? ` (${secUnit})` : ''}</span>
            <button type="button" class="btn primary" data-add-custom-log>${icon('plus')}${t('Nouvelle fiche')}</button>
          </div>
          <div class="table-wrap"><table class="t">
            <thead><tr><th>${t('Date')}</th><th>${t('Libellé')}</th><th class="n">${t('Valeur')}</th><th>${t('Unité')}</th><th>${t('Statut')}</th><th class="n">${t('Coût (DA)')}</th><th class="n">${t('Recette (DA)')}</th><th>${t('Notes')}</th><th></th></tr></thead>
            <tbody>
              ${customLogs.length ? customLogs.map(cl => html`<tr class="static">
                <td>${fmt.date(cl.log_date)}</td>
                <td><b>${cl.title || '—'}</b></td>
                <td class="n">${cl.value_num != null ? fmt.num(cl.value_num, 3) : '—'}</td>
                <td>${cl.unit || section.unit || '—'}</td>
                <td>${cl.status || '—'}</td>
                <td class="n">${fmt.int(cl.cost || 0)}</td>
                <td class="n">${fmt.int(cl.revenue || 0)}</td>
                <td>${cl.notes || '—'}</td>
                <td class="n"><div class="row-actions">
                  <button type="button" class="btn small" data-edit-custom-log="${cl.id}">${t('Modifier')}</button>
                  <button type="button" class="btn small ghost" data-del-custom-log="${cl.id}">${t('Supprimer')}</button>
                </div></td>
              </tr>`) : html`<tr class="static"><td colspan="9">${GT.empty(t('Aucune fiche enregistrée'), t('Ajoutez une fiche pour cette section de suivi.'))}</td></tr>`}
            </tbody>
          </table></div>
        `;
      }

      const quickBarKey = (tab === 'production' && subKey) ? `prod:${subKey}` : (tab === 'custom' && subKey ? `custom:${subKey}` : tab);
      return html`
        ${GT.head(html`<span class="sp-title-ic">${icon(sp.icon || 'paw')}</span> ${name}`,
          isCows ? t('Configuration complète des vaches : reproduction, alertes, production, rations et règles par phase.') : (isFish ? t('Suivi aquacole complet : lots, bassins, qualité de l’eau, alimentation, santé, production et paramètres.') : t('Suivi multi-espèces : sujets/lots, enclos, stock des aliments, santé, production et paramètres.')),
          isCows ? '' : html`<button type="button" class="btn primary" data-add-animal>${icon('plus')}${t('Sujet / Lot')}</button><button type="button" class="btn" data-add-habitat>${icon('plus')}${isFish ? t('Bassin') : t('Enclos')}</button>`)}
        ${BL.renderModuleQuickBar ? BL.renderModuleQuickBar(sp, spSet, quickBarKey) : ''}
        ${kpisHtml}
        <div id="gt-addons-species-tab-slot"></div>
        ${tabBody}
        <div id="gt-addons-species-slot"></div>
      `;
    },
    bind(root, d) {
      if (!d || !d.species) return;
      const sp = d.species;
      const isCows = sp.code === 'cows';
      const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
      const habitats = d.habitats || [];
      const linkedFeeds = d.linked_feeds || [];
      const availFeeds = d.available_warehouse_feeds || [];
      const medItems = d.warehouse_meds || [];
      const ss = d.spSettings || d.species_settings || {};

      const openAnimalModal = (existing) => {
        if (existing && existing.is_legacy_cattle && existing.legacy_kind && existing.legacy_id) {
          location.hash = `#/animal/${existing.legacy_kind}/${existing.legacy_id}`;
          return;
        }
        const cur = existing ? Object.assign({}, existing, {
          pen_id: existing.pen_id == null ? '' : String(existing.pen_id),
          dam_id: existing.dam_id == null ? '' : String(existing.dam_id),
          sire_id: existing.sire_id == null ? '' : String(existing.sire_id),
        }) : { count: 1, status: 'active', pen_id: '', dam_id: '', sire_id: '' };
        const fields = [
            { name: 'tag_or_batch', label: t('N° boucle / code lot'), required: true },
            { name: 'name', label: t('Nom / Désignation') },
            { name: 'breed', label: t('Race / Souche') },
            { name: 'sex', type: 'choice', label: t('Sexe'), choices: [{ value: '', label: '—' }, { value: 'Femelle', label: t('Femelle') }, { value: 'Mâle', label: t('Mâle') }, { value: 'Mixte', label: t('Mixte') }] },
            { name: 'birth_or_stock_date', type: 'date', label: t('Naissance / Entrée') },
            { name: 'count', type: 'number', step: '1', label: t('Effectif'), required: true },
            { name: 'avg_weight_kg', type: 'number', step: '0.1', label: t('Poids moyen (kg)') },
            { name: 'pen_id', type: 'choice', label: isFish ? t('Bassin') : t('Enclos'), choices: [{ value: '', label: '—' }].concat(habitats.map(h => ({ value: String(h.id), label: `${h.code}${h.name ? ' — ' + h.name : ''}` }))) },
            { name: 'status', type: 'choice', label: t('Statut'), choices: [{ value: 'active', label: t('Actif') }, { value: 'sold', label: t('Vendu') }, { value: 'deceased', label: t('Décédé') }] },
            { name: 'color', label: t('Couleur') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
        ];
        const mods = ss.modules || {};
        const hasSheepProgram = !!(mods.sheep_program || (ss.sheep_program && ss.sheep_program.cycle_days));
        if (hasSheepProgram || mods.genealogy) {
          if (hasSheepProgram) {
            fields.push({ name: 'lot', type: 'choice', label: t('Lot / Catégorie ovin'), choices: [{ value: '', label: '—' }].concat(Object.entries(SHEEP_LOT_LABELS).map(([k, l]) => ({ value: k, label: t(l) }))) });
          }
          fields.push(
            { name: 'sire_ref', label: t('Père (N° animal)') },
            { name: 'dam_ref', label: t('Mère (N° animal)') },
          );
        }
        if (hasSheepProgram || mods.growth) {
          fields.push(
            { name: 'bw_kg', type: 'number', step: '0.1', label: t('Poids naissance (kg)') },
            { name: 'w30_kg', type: 'number', step: '0.1', label: t('Poids 30 j (kg)') },
            { name: 'w90_kg', type: 'number', step: '0.1', label: t('Poids 90 j (kg)') },
            { name: 'milk_yield', type: 'number', step: '0.1', label: t('Lait de la mère / production (kg/j)') },
          );
        }
        const availGroups = (d.groups_summary && d.groups_summary.groups) || (d.groupsEval && d.groupsEval.groups) || [];
        if (mods.groups) {
          if (availGroups.length) {
            fields.push({ name: 'group_name', type: 'choice', label: t('Groupe'), choices: [{ value: '', label: '—' }].concat(availGroups.map(g => ({ value: g.name, label: g.name }))) });
          } else {
            fields.push({ name: 'group_name', label: t('Groupe') });
          }
        }
        if (mods.genealogy) {
          const allAnimals = (d.animals || []).filter(a => !a.is_legacy_cattle && (!existing || a.id !== existing.id));
          const damChoices = [{ value: '', label: '—' }].concat(
            allAnimals.filter(a => !a.sex || a.sex === 'Femelle').map(a => ({ value: String(a.id), label: `${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}` }))
          );
          const sireChoices = [{ value: '', label: '—' }].concat(
            allAnimals.filter(a => !a.sex || a.sex === 'Mâle').map(a => ({ value: String(a.id), label: `${a.tag_or_batch}${a.name ? ' — ' + a.name : ''}` }))
          );
          fields.push(
            { name: 'dam_id', type: 'choice', label: t('Mère (généalogie)'), choices: damChoices },
            { name: 'sire_id', type: 'choice', label: t('Père (généalogie)'), choices: sireChoices },
          );
        }
        GT.form({
          title: existing ? t('Modifier le sujet / lot') : t('Nouveau sujet / lot'),
          wide: true,
          values: cur,
          fields,
          onSubmit: v => call('save_species_animal', { ...v, id: existing ? existing.id : undefined, animal_type_code: sp.code }),
          done: t('Enregistrement sauvegardé.'),
        });
      };

      const openHabitatModal = (existing) => {
        const shapes = (GT.meta && GT.meta.habitat_shapes) || ['rectangle', 'square', 'l_shape', 'circle_oval'];
        const cur = existing || {
          habitat_type: isFish ? 'pond' : (sp.habitat_type || 'pen'),
          shape: isFish ? 'circle_oval' : (sp.default_shape || 'rectangle'),
          status: 'available',
          capacity: 20,
        };
        const fields = [
          { name: 'code', label: t('Code'), required: true },
          { name: 'name', label: t('Nom') },
          { name: 'shape', type: 'choice', label: t('Forme'), choices: shapes.map(s => ({ value: s, label: t(SHAPE_LABELS[s] || s) })) },
          { name: 'capacity', type: 'number', step: '1', label: t('Capacité maximale'), required: true },
          { name: 'length_m', type: 'number', step: '0.1', label: t('Longueur (m)') },
          { name: 'width_m', type: 'number', step: '0.1', label: t('Largeur (m)') },
        ];
        if (isFish) {
          fields.push(
            { name: 'depth_m', type: 'number', step: '0.1', label: t('Profondeur (m)') },
            { name: 'volume_m3', type: 'number', step: '0.1', label: t('Volume d’eau (m³, auto si vide)') },
            { name: 'water_temp_c', type: 'number', step: '0.1', label: t('Température eau (°C)') },
            { name: 'water_ph', type: 'number', step: '0.01', label: 'pH' },
            { name: 'dissolved_oxygen', type: 'number', step: '0.1', label: t('Oxygène dissous (mg/L)') },
          );
        } else {
          const hTypes = ((GT.meta && GT.meta.habitat_types) || ['pen', 'coop', 'loft', 'corral']).filter(h => h !== 'pond');
          fields.push({ name: 'habitat_type', type: 'choice', label: t('Type d’enclos'), choices: hTypes.map(h => ({ value: h, label: t(HABITAT_LABELS[h] || h) })) });
        }
        fields.push({ name: 'notes', type: 'textarea', label: t('Notes') });
        GT.form({
          title: existing ? (isFish ? t('Modifier le bassin') : t('Modifier l’enclos')) : (isFish ? t('Nouveau bassin') : t('Nouvel enclos')),
          wide: true,
          values: cur,
          fields,
          onSubmit: v => call('save_habitat', {
            ...v,
            id: existing ? existing.id : undefined,
            animal_type_code: sp.code,
            habitat_type: isFish ? 'pond' : (v.habitat_type || sp.habitat_type || 'pen'),
          }),
          done: isFish ? t('Bassin enregistré.') : t('Enclos enregistré.'),
        });
      };

      const openLinkFeedModal = () => {
        if (!availFeeds.length) {
          GT.alert(t('Aucun aliment disponible'), t('Tous les aliments disponibles de l’entrepôt sont déjà liés, ou ajoutez d’abord un aliment dans Entrepôt & Stocks.'), 'info');
          return;
        }
        GT.form({
          title: t('Lier un aliment de l’entrepôt'),
          values: { warehouse_item_id: availFeeds[0].id, custom_name: '', ration_share_note: '' },
          fields: [
            {
              name: 'warehouse_item_id',
              type: 'choice',
              label: t('Aliment de l’entrepôt central'),
              required: true,
              choices: availFeeds.map(i => ({ value: i.id, label: `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit || 'kg'})` })),
            },
            { name: 'custom_name', label: t('Libellé local pour cette espèce (optionnel)') },
            { name: 'ration_share_note', label: t('Note ration / dosage (optionnel)') },
          ],
          onSubmit: v => call('link_species_feed', sp.code, Number(v.warehouse_item_id), v.custom_name || '', v.ration_share_note || ''),
          done: t('Aliment lié à cette espèce.'),
        });
      };

      const openNutritionModal = (preWhId) => {
        if (!linkedFeeds.length) {
          GT.alert(t('Aucun aliment lié à cette espèce'), t('Ajoutez d’abord un aliment dans Entrepôt & Stocks, puis liez-le à cette espèce (bouton « Lier un aliment de l’entrepôt ») avant de saisir une distribution.'), 'info');
          return;
        }
        const chosen = preWhId ? linkedFeeds.find(i => String(i.warehouse_item_id) === String(preWhId)) : null;
        const first = chosen || linkedFeeds[0];
        GT.form({
          title: t('Nouvelle distribution alimentaire'),
          wide: true,
          values: {
            log_date: GT.today(),
            warehouse_item_id: first.warehouse_item_id,
            unit: first.unit || 'kg',
            deduct_stock: 1,
          },
          fields: [
            { name: 'log_date', type: 'date', label: t('Date'), required: true },
            { name: 'pen_id', type: 'choice', label: isFish ? t('Bassin (optionnel)') : t('Enclos (optionnel)'), choices: [{ value: '', label: t('Tout le groupe') }].concat(habitats.map(h => ({ value: h.id, label: `${h.code}${h.name ? ' — ' + h.name : ''}` }))) },
            { name: 'warehouse_item_id', type: 'choice', label: t('Aliment lié (Entrepôt)'), required: true, choices: linkedFeeds.map(i => ({ value: i.warehouse_item_id, label: `${i.display_name || i.name} (${fmt.num(i.quantity, 1)} ${i.unit})` })) },
            { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité'), required: true },
            { name: 'unit', label: t('Unité') },
            { name: 'cost', type: 'number', step: '1', label: t('Coût total (DA)') },
            { name: 'deduct_stock', type: 'bool', label: t('Déduire automatiquement du stock Entrepôt') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onSubmit: v => call('save_species_nutrition', {
            ...v,
            animal_type_code: sp.code,
            deduct_stock: isCheckedVal(v.deduct_stock),
          }),
          done: t('Distribution enregistrée.'),
        });
      };

      const openHealthModal = () => {
        GT.form({
          title: t('Nouvelle intervention sanitaire'),
          wide: true,
          values: { event_date: GT.today(), event_type: 'treatment', unit: 'dose', deduct_stock: 1 },
          fields: [
            { name: 'event_date', type: 'date', label: t('Date'), required: true },
            { name: 'title', label: t('Libellé du soin'), required: true },
            { name: 'event_type', type: 'choice', label: t('Type'), choices: [
              { value: 'treatment', label: t('Traitement') },
              { value: 'vaccination', label: t('Vaccination') },
              { value: 'vet_visit', label: t('Visite vétérinaire') },
              { value: 'disease', label: t('Maladie') },
              { value: 'water_check', label: t('Contrôle qualité eau') },
            ] },
            { name: 'warehouse_item_id', type: 'choice', label: t('Produit vétérinaire en stock (optionnel)'), choices: [{ value: '', label: '—' }].concat(medItems.map(i => ({ value: i.id, label: `${i.name} (${fmt.num(i.quantity, 1)} ${i.unit})` }))) },
            { name: 'dosage_qty', type: 'number', step: '0.1', label: t('Quantité consommée du stock') },
            { name: 'deduct_stock', type: 'bool', label: t('Déduire du stock Entrepôt') },
            { name: 'treatment', label: t('Traitement / Protocole') },
            { name: 'withdrawal_until', type: 'date', label: t('Délai d’attente jusqu’au') },
            { name: 'cost', type: 'number', step: '1', label: t('Coût (DA)') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onSubmit: v => call('save_species_health', {
            ...v,
            animal_type_code: sp.code,
            deduct_stock: isCheckedVal(v.deduct_stock),
          }),
          done: t('Intervention sanitaire enregistrée.'),
        });
      };

      const openProductionModal = (fixedKey, existing) => {
        const catalog = (d.production_catalog && d.production_catalog.length ? d.production_catalog : null)
          || (GT.meta && GT.meta.production_catalog)
          || DEFAULT_PROD_CATALOG;
        const calcMethods = (d.production_calculation_methods && d.production_calculation_methods.length
          ? d.production_calculation_methods : null)
          || (GT.meta && GT.meta.production_calculation_methods) || [];
        const prodCfg = ss.production || {};
        const enabledKeys = prodCfg.enabled_types || [];
        const customList = prodCfg.custom_types || [];
        const typePrefs = prodCfg.type_prefs || {};
        const choices = [];
        const pushChoice = (value, lbl, unit) => {
          const v = String(value || '').trim();
          if (!v) return;
          if (!choices.some(c => c.value === v)) choices.push({ value: v, label: `${lbl || v} (${unit || 'kg'})` });
        };
        catalog.forEach(pt => {
          if (pt.key !== 'other' && enabledKeys.includes(pt.key)) {
            const pref = typePrefs[pt.key] || {};
            const lbl = I18N.lang === 'ar' ? (pref.label_ar || pt.name_ar || pt.name_fr) : (pref.label_fr || pt.name_fr);
            const canonicalVal = I18N.lang === 'ar'
              ? (pref.label_ar || pt.name_ar || pt.name_fr)
              : (pref.label_fr || pt.name_fr);
            pushChoice(canonicalVal, lbl, pref.unit || pt.default_unit);
          }
        });
        customList.forEach(ct => {
          const lbl = I18N.lang === 'ar' ? (ct.label_ar || ct.label_fr) : (ct.label_fr || ct.label_ar);
          const canonicalVal = I18N.lang === 'ar'
            ? (ct.label_ar || ct.label_fr || ct.key)
            : (ct.label_fr || ct.label_ar || ct.key);
          pushChoice(canonicalVal, lbl, ct.unit);
        });
        if (!choices.length) choices.push({ value: 'Production', label: t('Production') });
        let defType = choices[0].value;
        if (fixedKey) {
          const pt = catalog.find(x => x.key === fixedKey);
          const ct = customList.find(x => x.key === fixedKey);
          const pref = typePrefs[fixedKey] || {};
          const candidates = [
            I18N.lang === 'ar' ? pref.label_ar : pref.label_fr,
            pref.label_fr, pref.label_ar,
            pt && pt.name_fr, pt && pt.name_ar,
            ct && ct.label_fr, ct && ct.label_ar, ct && ct.key,
          ].filter(Boolean);
          const hit = candidates.find(v => choices.some(c => c.value === v));
          if (hit) defType = hit;
        }
        const matchedPt = catalog.find(x => x.key !== 'other' && (
          x.key === fixedKey || x.name_fr === defType || x.name_ar === defType
          || (typePrefs[x.key] && (typePrefs[x.key].label_fr === defType || typePrefs[x.key].label_ar === defType))
        )) || null;
        const matchedCt = customList.find(x => x.label_fr === defType || x.label_ar === defType || x.key === defType)
          || null;
        const src = existing || {};
        const isEdit = !!src.id;
        if (src.metric_type && !choices.some(c => c.value === src.metric_type)) {
          choices.push({ value: src.metric_type, label: src.metric_type });
        }
        const pref = typePrefs[fixedKey || (matchedPt && matchedPt.key) || ''] || {};
        const defPrice = pref.default_price != null ? pref.default_price : ((matchedCt && matchedCt.default_price != null) ? matchedCt.default_price : '');
        const defQuality = pref.quality_standard || (matchedCt && matchedCt.quality_standard) || '';
        const defMethod = pref.calculation_method || (matchedCt && matchedCt.calculation_method)
          || (matchedPt && matchedPt.default_method) || 'manual';
        const defUnitWeight = pref.unit_weight != null ? pref.unit_weight
          : (matchedCt && matchedCt.unit_weight != null ? matchedCt.unit_weight : '');
        const penChoices = [{ value: '', label: t('Aucun') }].concat(
          (d.habitats || []).map(h => ({
            value: String(h.id),
            label: (h.code || '') + (h.name ? ' — ' + h.name : ''),
          }))
        );
        GT.form({
          title: isEdit ? t('Modifier la production') : t('Nouveau relevé de production'),
          wide: true,
          values: {
            log_date: src.log_date || GT.today(),
            metric_type: src.metric_type || defType,
            pen_id: src.pen_id == null ? '' : String(src.pen_id),
            disposition: src.disposition || 'sold',
            lot_or_batch: src.lot_or_batch || '',
            quantity: src.quantity == null ? '' : src.quantity,
            unit: src.unit || pref.unit || (matchedCt && matchedCt.unit) || (matchedPt && (matchedPt.default_unit || matchedPt.unit)) || 'kg',
            unit_price: src.unit_price == null ? defPrice : src.unit_price,
            head_count: src.head_count == null ? '' : src.head_count,
            quality_notes: src.quality_notes || defQuality,
            revenue_amount: src.revenue_amount == null ? '' : src.revenue_amount,
            calculation_method: src.calculation_method || defMethod,
            unit_weight: src.unit_weight == null ? defUnitWeight : src.unit_weight,
            notes: src.notes || '',
          },
          fields: [
            { name: 'log_date', type: 'date', label: t('Date'), required: true },
            { name: 'metric_type', type: 'choice', label: t('Type de production'), required: true, choices },
            { name: 'pen_id', type: 'choice', label: t('Enclos / Habitat'), choices: penChoices },
            { name: 'disposition', type: 'choice', label: t('Destination'), choices: [
              { value: 'sold', label: t('Vendu') },
              { value: 'stored', label: t('Stocké') },
              { value: 'used', label: t('Usage interne') },
            ] },
            { name: 'lot_or_batch', label: t('Lot / Client') },
            { name: 'quantity', type: 'number', step: '0.1', label: t('Quantité'), required: true },
            { name: 'unit', label: t('Unité') },
            { name: 'calculation_method', type: 'choice', label: t('Règle de calcul'), choices: calcMethods.map(m => ({ value: m.key, label: t(m.label_fr) })) },
            { name: 'unit_weight', type: 'number', step: '0.001', label: t('Poids par unité (facultatif — laisser vide pour effacer)') },
            { name: 'unit_price', type: 'number', step: '0.01', label: t('Prix unitaire (DA)') },
            { name: 'head_count', type: 'number', step: '1', label: t('Têtes vendues (optionnel — p. ex. agneaux au poids vif)') },
            { name: 'quality_notes', label: t('Qualité / Calibre') },
            { name: 'revenue_amount', type: 'number', step: '1', label: t('Recette estimée / reçue (DA)') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onFieldChange: (name, val, ctx) => {
            if (isEdit || name !== 'metric_type') return;
            const vStr = String(val || '').trim();
            const pt = catalog.find(x => x.key !== 'other' && (
              x.name_fr === vStr || x.name_ar === vStr || x.key === vStr
              || (typePrefs[x.key] && (typePrefs[x.key].label_fr === vStr || typePrefs[x.key].label_ar === vStr))
            )) || null;
            const ct = !pt ? (customList.find(x => x.label_fr === vStr || x.label_ar === vStr || x.key === vStr) || null) : null;
            const pf = pt ? (typePrefs[pt.key] || {}) : {};
            ctx.setValue('unit', pf.unit || (ct && ct.unit) || (pt && (pt.default_unit || pt.unit)) || 'kg');
            ctx.setValue('unit_weight', pf.unit_weight != null ? pf.unit_weight : (ct && ct.unit_weight != null ? ct.unit_weight : ''));
            ctx.setValue('unit_price', pf.default_price != null ? pf.default_price : (ct && ct.default_price != null ? ct.default_price : ''));
            ctx.setValue('calculation_method', pf.calculation_method || (ct && ct.calculation_method) || (pt && pt.default_method) || 'manual');
            ctx.setValue('quality_notes', pf.quality_standard || (ct && ct.quality_standard) || '');
          },
          preview: v => (BL.computeProductionPreviewHtml ? BL.computeProductionPreviewHtml(v, calcMethods) : ''),
          onSubmit: v => call('save_species_production',
            isEdit ? { ...v, id: src.id, animal_type_code: sp.code } : { ...v, animal_type_code: sp.code }),
          done: t('Production enregistrée.'),
        });
      };

      /* Réglages propres à un produit (prix indicatif, objectif journalier,
       * méthode de calcul, unité/poids, standard de qualité) — sans quitter la page. */
      const openProdSettingsModal = (prodKey) => {
        const catalog = (d.production_catalog && d.production_catalog.length ? d.production_catalog : null)
          || (GT.meta && GT.meta.production_catalog) || DEFAULT_PROD_CATALOG;
        const calcMethods = (d.production_calculation_methods && d.production_calculation_methods.length
          ? d.production_calculation_methods : null)
          || (GT.meta && GT.meta.production_calculation_methods) || [];
        const prodCfg = ss.production || {};
        const prefs = prodCfg.type_prefs || {};
        const cur = prefs[prodKey] || {};
        const pt = catalog.find(x => x.key === prodKey) || null;
        const ct = (prodCfg.custom_types || []).find(x => x.key === prodKey) || null;
        const num = (v) => (v === '' || v == null ? null : +v);
        const pick = (fld) => (cur[fld] != null && cur[fld] !== '' ? cur[fld] : (ct && ct[fld] != null && ct[fld] !== '' ? ct[fld] : ''));
        GT.form({
          title: t('Paramètres du produit'),
          values: {
            calculation_method: pick('calculation_method') || (pt && pt.default_method) || 'manual',
            unit: pick('unit') || (pt && pt.default_unit) || 'kg',
            unit_weight: pick('unit_weight'),
            default_price: pick('default_price'),
            daily_target: pick('daily_target'),
            quality_standard: pick('quality_standard'),
          },
          fields: [
            { name: 'calculation_method', type: 'choice', label: t('Règle de calcul'), choices: calcMethods.map(m => ({ value: m.key, label: t(m.label_fr) })) },
            { name: 'unit', label: t('Unité / poids') },
            { name: 'unit_weight', type: 'number', step: '0.001', label: t('Poids par unité (facultatif)') },
            { name: 'default_price', type: 'number', step: '0.01', label: t('Prix unitaire par défaut (DA)') },
            { name: 'daily_target', type: 'number', step: '0.1', label: t('Objectif journalier') },
            { name: 'quality_standard', label: t('Standard de qualité') },
          ],
          onSubmit: v => {
            const patch = {
              calculation_method: v.calculation_method || 'manual',
              unit: v.unit || 'kg',
              unit_weight: num(v.unit_weight),
              default_price: num(v.default_price),
              daily_target: num(v.daily_target),
              quality_standard: v.quality_standard || '',
            };
            if (ct) {
              const list = (prodCfg.custom_types || []).map(x =>
                (x.key === prodKey ? { ...x, ...patch } : x));
              return call('save_species_settings', sp.code, { production: { custom_types: list } });
            }
            return call('save_species_settings', sp.code, {
              production: { type_prefs: { [prodKey]: patch } },
            });
          },
          done: t('Paramètres du produit enregistrés.'),
        });
      };

      const openTaskModal = (existing) => {
        const cur = existing || { due_date: GT.today(), animal_id: 0, details: '' };
        const animals = (d.animals || []).filter(a => a.status !== 'sold' && a.status !== 'deceased');
        const fields = [
          { name: 'title', label: t('Tâche'), required: true, placeholder: t('Parage, contrôle, traitement…') },
          { name: 'due_date', type: 'date', label: t('Échéance'), required: true },
          { name: 'animal_id', type: 'choice', label: t('Sujet / lot'), choices: [{ value: 0, label: t('Toute l’espèce') }].concat(animals.map(a => ({ value: a.id, label: a.tag_or_batch }))) },
          { name: 'details', type: 'textarea', label: t('Détails') },
        ];
        GT.form({
          title: existing ? t('Modifier la tâche') : t('Nouvelle tâche'),
          wide: true,
          values: cur,
          fields,
          onSubmit: v => call('save_species_task', { ...v, animal_type: sp.code, id: existing ? existing.id : undefined }),
          done: t('Tâche enregistrée.'),
        });
      };

      const openCustomLogModal = (existing) => {
        const sections = (ss.menu_config && ss.menu_config.custom_sections) || [];
        const section = sections.find(s => s.key === (d.subKey || ''))
          || { key: d.subKey || '', label_fr: d.subKey || '', unit: '', template: 'log' };
        const cur = existing || {
          log_date: GT.today(),
          unit: section.unit || '',
          value_num: 0,
        };
        GT.form({
          title: existing ? t('Modifier la fiche') : t('Nouvelle fiche'),
          wide: true,
          values: cur,
          fields: [
            { name: 'log_date', type: 'date', label: t('Date'), required: true },
            { name: 'title', label: t('Libellé') },
            { name: 'value_num', type: 'number', step: '0.01', label: t('Valeur') },
            { name: 'unit', label: t('Unité') },
            { name: 'status', label: t('Statut') },
            { name: 'cost', type: 'number', step: '1', label: t('Coût (DA)') },
            { name: 'revenue', type: 'number', step: '1', label: t('Recette (DA)') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onSubmit: v => call('save_species_custom_log', {
            ...v,
            id: existing ? existing.id : undefined,
            animal_type_code: sp.code,
            section_key: section.key || d.subKey || '',
          }),
          done: t('Fiche enregistrée.'),
        });
      };

      const collectSpeciesSettingsPayload = () => {
        const payload = {};
        const stTab = P.species._settingsTab || 'general';
        $$('[data-sp-field]', root).forEach(el => {
          const [sec, key] = el.dataset.spField.split(':');
          if (!sec || sec === 'production') return;
          if (!payload[sec]) payload[sec] = {};
          payload[sec][key] = el.value;
        });
        /* Les cases à cocher « type de production » et le tableau des types
         * personnalisés sont conservés dans des brouillons : ils doivent être
         * envoyés même si l'utilisateur a changé d'onglet avant d'enregistrer. */
        const hasProdDraft = !!P.species._enabledTypesDraft || !!P.species._customTypesDraft;
        if (stTab === 'production' || hasProdDraft) {
          const enabled = P.species._enabledTypesDraft
            ? P.species._enabledTypesDraft.slice()
            : [];
          if (stTab === 'production') {
            enabled.length = 0;
            $$('[data-prod-type]', root).forEach(cb => { if (cb.checked) enabled.push(cb.dataset.prodType); });
            P.species._enabledTypesDraft = enabled.slice();
          }
          const customList = (P.species._customTypesDraft || [])
            .filter(ct => String(ct.label_fr || ct.label_ar || '').trim());
          payload.production = {
            enabled_types: enabled,
            custom_types: customList,
          };
          if (stTab === 'production') {
            $$('[data-sp-field^="production:"]', root).forEach(el => {
              const key = el.dataset.spField.split(':')[1];
              payload.production[key] = el.value;
            });
          }
        }
        if (!isCows && (stTab === 'health_rules' || P.species._stagesDraft)) {
          payload.health_rules = {
            stages: (P.species._stagesDraft || []).filter(s => String(s.stage || '').trim()),
          };
        }
        /* Caractéristiques : saisonnalité, traits libres et notes. */
        if (P.species._characteristicsDraft) {
          const ch = P.species._characteristicsDraft;
          payload.characteristics = {
            activity_seasonal: !!ch.activity_seasonal,
            breeding_seasonal: !!ch.breeding_seasonal,
            production_seasonal: !!ch.production_seasonal,
            activity_season_months: ch.activity_season_months || [],
            breeding_season_months: ch.breeding_season_months || [],
            production_season_months: ch.production_season_months || [],
            traits: (ch.traits || []).filter(tr => String(tr.label_fr || tr.label_ar || '').trim()),
            notes: ch.notes || '',
          };
        }
        /* Modules optionnels activés/désactivés. */
        if (P.species._modulesDraft) {
          payload.modules = Object.assign({}, P.species._modulesDraft);
        }
        /* La personnalisation du menu (sections de base renommées / masquées,
         * fiches de suivi libres) existe aussi pour les vaches : elle est
         * affichée dans l'onglet « Général » et doit être enregistrée. */
        if (P.species._menuDraft) {
          payload.menu_config = {
            base_items: P.species._menuDraft.base_items.map((it, idx) => ({
              key: it.key,
              label_fr: it.label_fr || '',
              label_ar: it.label_ar || '',
              icon: it.icon || 'paw',
              visible: it.visible !== false,
              order: it.order == null ? idx * 10 : it.order,
            })),
            custom_sections: (P.species._menuDraft.custom_sections || [])
              .filter(s => String(s.label_fr || s.label_ar || '').trim()),
          };
        }
        if (P.species._prodPrefsDraft && Object.keys(P.species._prodPrefsDraft).length) {
          payload.production = payload.production || {};
          payload.production.type_prefs = P.species._prodPrefsDraft;
        }
        if (isCows) {
          const cowVals = {};
          const cowSw = {};
          $$('[data-cow-set]', root).forEach(el => { cowVals[el.dataset.cowSet] = el.value; });
          $$('[data-cow-sw]', root).forEach(el => { cowSw[el.dataset.cowSw] = !!el.checked; });
          if (Object.keys(cowVals).length) payload.cow_values = cowVals;
          if (Object.keys(cowSw).length) payload.cow_switches = cowSw;
          if (stTab === 'health_rules') {
            const num = (v) => (v === '' || v == null ? null : Number(v));
            const daysPayload = {};
            ['peak_max', 'declining_max', 'late_max', 'dry_before_calving'].forEach(k => {
              const el = $(`[data-cow-rule-day="${k}"]`, root);
              if (el && el.value !== '') daysPayload[k] = el.value;
            });
            const tolEl = $('[data-cow-rule-tol]', root);
            const vl14El = $('[data-cow-rule-vl14]', root);
            const deleted = P.species._cowDeletedKeys || [];
            const phasesPayload = {};
            (P.species._cowPhaseKeys || []).filter(k => !deleted.includes(k)).forEach(k => {
              const g = (f) => num($(`[data-cow-rp="${k}"][data-cow-rf="${f}"]`, root).value);
              phasesPayload[k] = {
                pdin_ufl: [g('pdin_min'), g('pdin_max')],
                ufl_per_kg_dm: g('ufl'),
                concentrate_pct: g('conc'),
                hay_pct: g('hay'),
              };
            });
            payload.cow_phase_rules = {
              days: daysPayload,
              ufl_per_kg_dm_tolerance: tolEl && tolEl.value !== '' ? tolEl.value : null,
              phases: phasesPayload,
              ...(vl14El ? { dry_mandatory_vl14: !!vl14El.checked } : {}),
            };
          }
        }
        return payload;
      };

      $$('[data-add-animal]', root).forEach(b => { b.onclick = () => openAnimalModal(null); });
      $$('[data-add-habitat]', root).forEach(b => { b.onclick = () => openHabitatModal(null); });
      const addNut = $('[data-add-nutrition]', root); if (addNut) addNut.onclick = () => openNutritionModal(null);
      const linkFeedBtn = $('[data-link-wh-feed]', root); if (linkFeedBtn) linkFeedBtn.onclick = openLinkFeedModal;
      const addHl = $('[data-add-health]', root); if (addHl) addHl.onclick = openHealthModal;
      const addPr = $('[data-add-production]', root); if (addPr) addPr.onclick = () => openProductionModal(addPr.dataset.prodKey || '');
      /* Filtres de la liste sujets & lots : rafraîchissement partiel. */
      const onListFilter = (el, key) => {
        if (!el) return;
        const ev = el.tagName === 'SELECT' ? 'onchange' : 'oninput';
        el[ev] = () => {
          if (!P.species._listFilter) P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '' };
          P.species._listFilter[key] = el.value;
          if (P.species._listRedraw) P.species._listRedraw();
        };
      };
      onListFilter($('[data-list-q]', root), 'q');
      onListFilter($('[data-list-status]', root), 'status');
      onListFilter($('[data-list-sex]', root), 'sex');
      onListFilter($('[data-list-pen]', root), 'pen');
      onListFilter($('[data-list-group]', root), 'group');
      const listReset = $('[data-list-reset]', root);
      if (listReset) listReset.onclick = () => {
        P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '' };
        const f = P.species._listFilter;
        [['data-list-q', 'q'], ['data-list-status', 'status'], ['data-list-sex', 'sex'],
         ['data-list-pen', 'pen'], ['data-list-group', 'group']].forEach(([attr, key]) => {
          const el = $(`[${attr}]`, root);
          if (el) el.value = f[key];
        });
        if (P.species._listRedraw) P.species._listRedraw();
      };
      /* Filtres de la vue produit : rafraîchissement partiel (tableau + KPI). */
      const onProdFilter = (el, key) => {
        if (!el) return;
        const ev = el.tagName === 'SELECT' ? 'onchange' : 'oninput';
        el[ev] = () => {
          if (!P.species._prodFilter) P.species._prodFilter = { q: '', disp: 'all', pen: '', from: '', to: '' };
          P.species._prodFilter[key] = el.value;
          if (P.species._prodRedraw) P.species._prodRedraw();
        };
      };
      onProdFilter($('[data-prod-q]', root), 'q');
      onProdFilter($('[data-prod-disp]', root), 'disp');
      onProdFilter($('[data-prod-pen]', root), 'pen');
      onProdFilter($('[data-prod-from]', root), 'from');
      onProdFilter($('[data-prod-to]', root), 'to');
      const prodReset = $('[data-prod-reset]', root);
      if (prodReset) prodReset.onclick = () => {
        P.species._prodFilter = { q: '', disp: 'all', pen: '', from: '', to: '' };
        const f = P.species._prodFilter;
        [['data-prod-q', 'q'], ['data-prod-disp', 'disp'], ['data-prod-pen', 'pen'],
         ['data-prod-from', 'from'], ['data-prod-to', 'to']].forEach(([attr, key]) => {
          const el = $(`[${attr}]`, root);
          if (el) el.value = f[key];
        });
        if (P.species._prodRedraw) P.species._prodRedraw();
      };
      const prodSet = $('[data-prod-settings]', root);
      if (prodSet) prodSet.onclick = () => openProdSettingsModal(prodSet.dataset.prodSettingsKey || '');
      const prodPrint = $('[data-prod-print]', root);
      if (prodPrint) prodPrint.onclick = () => {
        const list = (P.species._prodAll || []).filter(p => {
          const f = P.species._prodFilter || {};
          if (f.disp && f.disp !== 'all' && String(p.disposition || 'sold') !== f.disp) return false;
          if (f.pen && String(p.pen_id == null ? '' : p.pen_id) !== String(f.pen)) return false;
          const day = String(p.log_date || '');
          if (f.from && day < f.from) return false;
          if (f.to && day > f.to) return false;
          const q = String(f.q || '').trim().toLowerCase();
          if (q) {
            const mLbl = P.species._prodMetricLabel ? P.species._prodMetricLabel(p.metric_type) : p.metric_type;
            const hay = [p.notes, p.quality_notes, p.lot_or_batch, p.metric_type, mLbl].join(' ').toLowerCase();
            if (!hay.includes(q)) return false;
          }
          return true;
        });
        GT.printTable(
          t('Suivi de la production'),
          t('Relevés de production'),
          [t('Date'), t('Lot / Client'), t('Destination'), t('Quantité'), t('Unité'), t('Prix unitaire (DA)'), t('Recette (DA)')],
          list.map(p => [p.log_date, p.lot_or_batch || '—', t(p.disposition === 'stored' ? 'Stocké' : p.disposition === 'used' ? 'Usage interne' : 'Vendu'),
            p.quantity, p.unit || 'kg', p.unit_price || '—', p.revenue_amount || 0]),
        );
      };
      const addTask = $('[data-add-task]', root); if (addTask) addTask.onclick = () => openTaskModal(null);
      const addCustomLog = $('[data-add-custom-log]', root); if (addCustomLog) addCustomLog.onclick = () => openCustomLogModal(null);

      /* Un seul gestionnaire pour `input` et `change` : certains WebView ne
       * déclenchent pas `input` sur les cases à cocher, d'autres pas `change`
       * sur les champs texte. Les deux événements passent par la même logique
       * (idempotente) pour que l'état soit toujours capturé. */
      const handleSettingsField = (e) => {
        const charEl = e.target.closest('[data-sp-char]');
        if (charEl && P.species._characteristicsDraft) {
          const key = charEl.dataset.spChar;
          if (charEl.type === 'checkbox') P.species._characteristicsDraft[key] = !!charEl.checked;
          else P.species._characteristicsDraft[key] = charEl.value;
          return;
        }
        const charMonth = e.target.closest('[data-sp-char-month]');
        if (charMonth && P.species._characteristicsDraft) {
          const [key, monthStr] = charMonth.dataset.spCharMonth.split(':');
          const month = Number(monthStr);
          const list = new Set((P.species._characteristicsDraft[key] || []).map(Number));
          if (charMonth.checked) list.add(month); else list.delete(month);
          P.species._characteristicsDraft[key] = Array.from(list).sort((a, b) => a - b);
          return;
        }
        const traitEl = e.target.closest('[data-sp-trait]');
        if (traitEl && P.species._characteristicsDraft) {
          const [idxStr, fld] = traitEl.dataset.spTrait.split(':');
          const item = (P.species._characteristicsDraft.traits || [])[Number(idxStr)];
          if (item) item[fld] = traitEl.value;
          return;
        }
        const modEl = e.target.closest('[data-sp-module]');
        if (modEl && P.species._modulesDraft) {
          P.species._modulesDraft[modEl.dataset.spModule] = !!modEl.checked;
          return;
        }
        const ptCb = e.target.closest('[data-prod-type]');
        if (ptCb) {
          const key = ptCb.dataset.prodType;
          const cur = (P.species._enabledTypesDraft || []).filter(x => x !== key);
          if (ptCb.checked) cur.push(key);
          P.species._enabledTypesDraft = cur;
          return;
        }
        const mi = e.target.closest('[data-sp-menu]');
        if (mi && P.species._menuDraft) {
          const [idxStr, fld] = mi.dataset.spMenu.split(':');
          const item = P.species._menuDraft.base_items[Number(idxStr)];
          if (item) item[fld] = mi.value;
          return;
        }
        const miv = e.target.closest('[data-sp-menu-visible]');
        if (miv && P.species._menuDraft) {
          const item = P.species._menuDraft.base_items[Number(miv.dataset.spMenuVisible)];
          if (item) item.visible = !!miv.checked;
          return;
        }
        const pp = e.target.closest('[data-sp-prodpref]');
        if (pp && P.species._prodPrefsDraft) {
          const [key, fld] = pp.dataset.spProdpref.split(':');
          const pref = P.species._prodPrefsDraft[key] = P.species._prodPrefsDraft[key] || {};
          pref[fld] = pp.value;
          return;
        }
        const ppv = e.target.closest('[data-sp-prodpref-visible]');
        if (ppv && P.species._prodPrefsDraft) {
          const key = ppv.dataset.spProdprefVisible;
          const pref = P.species._prodPrefsDraft[key] = P.species._prodPrefsDraft[key] || {};
          pref.show_in_menu = !!ppv.checked;
          return;
        }
        const sc = e.target.closest('[data-sp-section]');
        if (sc && P.species._menuDraft) {
          const [idxStr, fld] = sc.dataset.spSection.split(':');
          const item = P.species._menuDraft.custom_sections[Number(idxStr)];
          if (item) item[fld] = sc.value;
          return;
        }
        const scv = e.target.closest('[data-sp-section-visible]');
        if (scv && P.species._menuDraft) {
          const item = P.species._menuDraft.custom_sections[Number(scv.dataset.spSectionVisible)];
          if (item) item.show_in_menu = !!scv.checked;
          return;
        }
        const cpv = e.target.closest('[data-custom-prod-visible]');
        if (cpv && P.species._customTypesDraft) {
          const item = P.species._customTypesDraft[Number(cpv.dataset.customProdVisible)];
          if (item) item.show_in_menu = !!cpv.checked;
          return;
        }
        const cp = e.target.closest('[data-custom-prod]');
        if (cp && P.species._customTypesDraft) {
          const [idxStr, fld] = cp.dataset.customProd.split(':');
          const item = P.species._customTypesDraft[Number(idxStr)];
          if (item) item[fld] = cp.value;
          return;
        }
        const stEl = e.target.closest('[data-sp-stage]');
        if (stEl && P.species._stagesDraft) {
          const [idxStr, fld] = stEl.dataset.spStage.split(':');
          const item = P.species._stagesDraft[Number(idxStr)];
          if (item) item[fld] = stEl.value;
        }
      };
      root.addEventListener('input', handleSettingsField);
      root.addEventListener('change', handleSettingsField);

      root.addEventListener('click', async (e) => {
        const spSetTab = e.target.closest('[data-sp-set-tab]');
        if (spSetTab) {
          P.species._settingsTab = spSetTab.dataset.spSetTab;
          GT.rerender();
          return;
        }
        const menuIconBtn = e.target.closest('[data-sp-menu-icon]');
        if (menuIconBtn && P.species._menuDraft) {
          const item = P.species._menuDraft.base_items[Number(menuIconBtn.dataset.spMenuIcon)];
          if (item) GT.openIconPickerModal('', item.icon || 'paw', (key) => { item.icon = key; GT.rerender(); });
          return;
        }
        const menuMove = e.target.closest('[data-sp-menu-move]');
        if (menuMove && P.species._menuDraft) {
          const [idxStr, dirStr] = menuMove.dataset.spMenuMove.split(':');
          const idx = Number(idxStr);
          const j = idx + Number(dirStr);
          const items = P.species._menuDraft.base_items;
          if (j >= 0 && j < items.length) {
            const a = items[idx], b = items[j];
            const oa = a.order == null ? idx * 10 : a.order;
            const ob = b.order == null ? j * 10 : b.order;
            a.order = ob; b.order = oa;
            items[idx] = b; items[j] = a;
            GT.rerender();
          }
          return;
        }
        const customProdIconBtn = e.target.closest('[data-sp-custom-prod-icon]');
        if (customProdIconBtn && P.species._customTypesDraft) {
          const item = P.species._customTypesDraft[Number(customProdIconBtn.dataset.spCustomProdIcon)];
          if (item) GT.openIconPickerModal('', item.icon || 'other', (key) => { item.icon = key; GT.rerender(); });
          return;
        }
        const prodPrefIconBtn = e.target.closest('[data-sp-prodpref-icon]');
        if (prodPrefIconBtn && P.species._prodPrefsDraft) {
          const key = prodPrefIconBtn.dataset.spProdprefIcon;
          const pref = P.species._prodPrefsDraft[key] = P.species._prodPrefsDraft[key] || {};
          GT.openIconPickerModal('', pref.icon || 'other', (iconKey) => { pref.icon = iconKey; GT.rerender(); });
          return;
        }
        const sectionIconBtn = e.target.closest('[data-sp-section-icon]');
        if (sectionIconBtn && P.species._menuDraft) {
          const section = P.species._menuDraft.custom_sections[Number(sectionIconBtn.dataset.spSectionIcon)];
          if (section) GT.openIconPickerModal('', section.icon || 'tag', (key) => { section.icon = key; GT.rerender(); });
          return;
        }
        if (e.target.closest('[data-sp-add-trait]')) {
          if (!P.species._characteristicsDraft) P.species._characteristicsDraft = { traits: [] };
          if (!Array.isArray(P.species._characteristicsDraft.traits)) P.species._characteristicsDraft.traits = [];
          P.species._characteristicsDraft.traits.push({ label_fr: '', label_ar: '', value: '' });
          GT.rerender();
          return;
        }
        const delTrait = e.target.closest('[data-sp-del-trait]');
        if (delTrait && P.species._characteristicsDraft) {
          const idx = Number(delTrait.dataset.spDelTrait);
          P.species._characteristicsDraft.traits = (P.species._characteristicsDraft.traits || []).filter((_, i) => i !== idx);
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-sp-add-section]')) {
          if (!P.species._menuDraft) P.species._menuDraft = { base_items: [], custom_sections: [] };
          P.species._menuDraft.custom_sections.push({
            key: '', label_fr: '', label_ar: '', icon: 'tag', unit: '', template: 'log', show_in_menu: true,
          });
          GT.rerender();
          return;
        }
        const delSection = e.target.closest('[data-sp-del-section]');
        if (delSection && P.species._menuDraft) {
          const idx = Number(delSection.dataset.spDelSection);
          P.species._menuDraft.custom_sections = P.species._menuDraft.custom_sections.filter((_, i) => i !== idx);
          GT.rerender();
          return;
        }
        const editTask = e.target.closest('[data-edit-task]');
        if (editTask) {
          const row = (d.tasks || []).find(x => String(x.id) === editTask.dataset.editTask);
          if (row) openTaskModal(row);
          return;
        }
        const toggleTask = e.target.closest('[data-toggle-task]');
        if (toggleTask) {
          const done = toggleTask.dataset.taskDone === '1';
          try {
            await call('toggle_species_task', +toggleTask.dataset.toggleTask, !done);
            GT.toast(t(!done ? 'Tâche terminée.' : 'Tâche rouverte.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const delTask = e.target.closest('[data-del-task]');
        if (delTask) {
          if (!await GT.confirm(t('Supprimer cette tâche ?'), { danger: true })) return;
          try { await call('delete_species_task', +delTask.dataset.delTask); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const editCustomLog = e.target.closest('[data-edit-custom-log]');
        if (editCustomLog) {
          const row = (d.customLogs || []).find(x => String(x.id) === editCustomLog.dataset.editCustomLog);
          if (row) openCustomLogModal(row);
          return;
        }
        const delCustomLog = e.target.closest('[data-del-custom-log]');
        if (delCustomLog) {
          if (!await GT.confirm(t('Supprimer cette fiche ?'), { danger: true })) return;
          try { await call('delete_species_custom_log', +delCustomLog.dataset.delCustomLog); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('[data-sp-add-custom-prod]')) {
          P.species._customTypesDraft = (P.species._customTypesDraft || []).concat({
            key: '', label_fr: '', label_ar: '', unit: 'kg', icon: 'other', show_in_menu: true,
          });
          GT.rerender();
          return;
        }
        const delCp = e.target.closest('[data-sp-del-custom-prod]');
        if (delCp) {
          const idx = Number(delCp.dataset.spDelCustomProd);
          P.species._customTypesDraft = (P.species._customTypesDraft || []).filter((_, i) => i !== idx);
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-sp-add-stage]')) {
          P.species._stagesDraft = (P.species._stagesDraft || []).concat({
            stage: '', age_range_days: '', vaccine_or_protocol: '', isolation_days: 7, withdrawal_days: 0, notes: '',
          });
          GT.rerender();
          return;
        }
        const delSt = e.target.closest('[data-sp-del-stage]');
        if (delSt) {
          const idx = Number(delSt.dataset.spDelStage);
          P.species._stagesDraft = (P.species._stagesDraft || []).filter((_, i) => i !== idx);
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-cow-add-rule]')) {
          const rr = ss.cow_phase_rules && ss.cow_phase_rules.rules && ss.cow_phase_rules.rules.phases;
          const maxKey = Math.max(4, ...Object.keys(rr || {}).map(x => Number(x) || 0), ...(P.species._cowAddedPhases || []).map(x => Number(x) || 0));
          const nextKey = String(maxKey + 1);
          P.species._cowAddedPhases = (P.species._cowAddedPhases || []).concat(nextKey);
          P.species._cowDrafts[nextKey] = { pdin_ufl: [62, 130], ufl_per_kg_dm: 0.4, concentrate_pct: 20, hay_pct: 60 };
          GT.rerender();
          return;
        }
        const delCowRule = e.target.closest('[data-cow-rule-del]');
        if (delCowRule) {
          const k = delCowRule.dataset.cowRuleDel;
          P.species._cowDeletedKeys = (P.species._cowDeletedKeys || []).concat(k);
          P.species._cowAddedPhases = (P.species._cowAddedPhases || []).filter(x => x !== k);
          delete P.species._cowDrafts[k];
          GT.rerender();
          return;
        }
        const saveSpBtn = e.target.closest('[data-sp-save-settings]');
        if (saveSpBtn) {
          await GT.withSaving(saveSpBtn, async () => {
            const payload = collectSpeciesSettingsPayload();
            await call('save_species_settings', sp.code, payload);
            P.species._customTypesDraft = null;
            P.species._stagesDraft = null;
            P.species._menuDraft = null;
            P.species._prodPrefsDraft = null;
            P.species._enabledTypesDraft = null;
            P.species._characteristicsDraft = null;
            P.species._modulesDraft = null;
            P.species._cowAddedPhases = [];
            P.species._cowDrafts = {};
            P.species._cowDeletedKeys = [];
            GT.toast(t('Paramètres de l’animal enregistrés.'));
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.refresh();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const resetSpBtn = e.target.closest('[data-sp-reset-settings]');
        if (resetSpBtn) {
          if (!await GT.confirm(t('Rétablir les paramètres par défaut pour cette espèce ?'), { danger: true })) return;
          await GT.withSaving(resetSpBtn, async () => {
            await call('reset_species_settings', sp.code);
            P.species._customTypesDraft = null;
            P.species._stagesDraft = null;
            P.species._menuDraft = null;
            P.species._prodPrefsDraft = null;
            P.species._enabledTypesDraft = null;
            P.species._characteristicsDraft = null;
            P.species._modulesDraft = null;
            P.species._cowAddedPhases = [];
            P.species._cowDrafts = {};
            P.species._cowDeletedKeys = [];
            GT.toast(t('Paramètres de l’animal réinitialisés.'));
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.refresh();
          }, { label: t('Enregistrement…'), savedLabel: t('Enregistré') });
          return;
        }
        const feedLinkBtn = e.target.closest('[data-feed-from-link]');
        if (feedLinkBtn) {
          openNutritionModal(feedLinkBtn.dataset.feedFromLink);
          return;
        }
        const unlinkBtn = e.target.closest('[data-unlink-wh-feed]');
        if (unlinkBtn) {
          if (!await GT.confirm(t('Délier cet aliment de l’espèce (sans supprimer le stock de l’entrepôt) ?'), { danger: true })) return;
          try { await call('unlink_species_feed', sp.code, +unlinkBtn.dataset.unlinkWhFeed); GT.toast(t('Aliment délié.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const ea = e.target.closest('[data-edit-animal]');
        if (ea) {
          const row = d.animals.find(x => String(x.id) === ea.dataset.editAnimal);
          if (row) openAnimalModal(row);
          return;
        }
        const da = e.target.closest('[data-del-animal]');
        if (da) {
          if (!await GT.confirm(t('Supprimer ce sujet / lot ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_species_animal', +da.dataset.delAnimal); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const eh = e.target.closest('[data-edit-habitat]');
        if (eh) {
          const row = habitats.find(x => String(x.id) === eh.dataset.editHabitat);
          if (row) openHabitatModal(row);
          return;
        }
        const dh = e.target.closest('[data-del-habitat]');
        if (dh) {
          if (!await GT.confirm(t('Supprimer cet habitat ?'), { danger: true, ok: t('Supprimer') })) return;
          try { await call('delete_habitat', +dh.dataset.delHabitat); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const dn = e.target.closest('[data-del-nutrition]');
        if (dn) {
          if (!await GT.confirm(t('Supprimer cette entrée alimentaire ?'), { danger: true })) return;
          try { await call('delete_species_nutrition', +dn.dataset.delNutrition); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const dhl = e.target.closest('[data-del-health]');
        if (dhl) {
          if (!await GT.confirm(t('Supprimer cette intervention sanitaire ?'), { danger: true })) return;
          try { await call('delete_species_health', +dhl.dataset.delHealth); GT.toast(t('Supprimer') ? t('Supprimé.') : 'OK'); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const editPr = e.target.closest('[data-edit-production]');
        if (editPr) {
          const row = (P.species._prodAll || []).find(x => String(x.id) === editPr.dataset.editProduction);
          openProductionModal(d.subKey || '', row || null);
          return;
        }
        const expWh = e.target.closest('[data-export-prod-wh]');
        if (expWh) {
          try {
            await call('export_species_production_to_warehouse', +expWh.dataset.exportProdWh);
            GT.toast(t('Produit envoyé à l’entrepôt.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const dp = e.target.closest('[data-del-production]');
        if (dp) {
          if (!await GT.confirm(t('Supprimer ce relevé de production ?'), { danger: true })) return;
          try { await call('delete_species_production', +dp.dataset.delProduction); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('[data-sp-apply-template]')) {
          const tplEl = $('[data-sp-template-select]', root);
          const cloneEl = $('[data-sp-clone-select]', root);
          const modeEl = $('[data-sp-template-mode]', root);
          const templateKey = tplEl ? tplEl.value : '';
          const sourceCode = cloneEl ? cloneEl.value : '';
          const mode = modeEl ? modeEl.value : 'replace';
          if (!templateKey && !sourceCode) {
            GT.toast(t('Sélectionnez un modèle ou une espèce à cloner.'), { error: true });
            return;
          }
          try {
            await call('apply_species_template', sp.code, templateKey, mode, sourceCode);
            P.species._customTypesDraft = null;
            P.species._stagesDraft = null;
            P.species._menuDraft = null;
            P.species._prodPrefsDraft = null;
            P.species._enabledTypesDraft = null;
            P.species._characteristicsDraft = null;
            P.species._modulesDraft = null;
            GT.toast(t('Modèle appliqué.'));
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('[data-sp-sync-stage-tasks]')) {
          try {
            const res = await call('sync_stage_health_tasks', sp.code);
            GT.toast(t('{n} tâche(s) générée(s).', { n: (res && res.created) || 0 }));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('[data-add-group]')) {
          if (BL.openGroupModal) BL.openGroupModal(d, null);
          return;
        }
        const editGrp = e.target.closest('[data-edit-group]');
        if (editGrp) {
          const grps = (d.groupsEval && d.groupsEval.groups) || (d.groups_summary && d.groups_summary.groups) || [];
          const grp = grps.find(x => String(x.id) === editGrp.dataset.editGroup);
          if (grp && BL.openGroupModal) BL.openGroupModal(d, grp);
          return;
        }
        const delGrp = e.target.closest('[data-del-group]');
        if (delGrp) {
          if (!await GT.confirm(t('Supprimer ce groupe ?'), { danger: true })) return;
          try { await call('delete_animal_group', sp.code, +delGrp.dataset.delGroup); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('[data-eval-groups]')) {
          try {
            await call('evaluate_animal_groups', sp.code, true);
            GT.toast(t('Groupes réévalués.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const moreRest = e.target.closest('[data-more-resting]');
        if (moreRest) {
          const hid = moreRest.dataset.moreResting;
          const hab = (d.habitats || []).find(x => String(x.id) === String(hid));
          const list = (d.animals || []).filter(a => a.status === 'active' && String(a.pen_id) === String(hid));
          const title = hab ? `${hab.code}${hab.name ? ' — ' + hab.name : ''}` : t('Lieux de repos');
          GT.openListModal(title, html`<div class="tag-row">${list.map(a => a.is_legacy_cattle && a.legacy_kind && a.legacy_id
            ? html`<a class="tag sm p-open" href="#/animal/${a.legacy_kind}/${a.legacy_id}">${a.tag_or_batch}</a>`
            : html`<span class="tag sm p-open">${a.tag_or_batch}${Number(a.count || 1) > 1 ? ` ×${a.count}` : ''}</span>`)}</div>`.s, true);
          return;
        }
        if (e.target.closest('[data-add-weight]')) {
          if (BL.openWeightModal) BL.openWeightModal(d);
        }
      });

      const genSel = $('[data-gen-animal-select]', root);
      if (genSel) {
        genSel.addEventListener('change', () => {
          const val = genSel.value;
          location.hash = val ? `#/species/${sp.code}/genealogy/${val}` : `#/species/${sp.code}/genealogy`;
        });
      }

      if (GT.addons && typeof GT.addons.mountSlot === 'function') {
        const slotCtx = { species: sp, species_settings: ss, tab: d.activeTab, subKey: d.subKey, data: d };
        GT.addons.mountSlot('species', $('#gt-addons-species-slot', root), slotCtx);
        GT.addons.mountSlot('species_overview', $('#gt-addons-species-overview-slot', root), slotCtx);
        GT.addons.mountSlot('species_tab', $('#gt-addons-species-tab-slot', root), slotCtx);
      }
    },
  };

})();
