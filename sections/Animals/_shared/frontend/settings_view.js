/* Sections/Animals/_shared/frontend/settings_view.js — Paramètres modulaires d'une espèce animale. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Shared = (Animals.Shared = Animals.Shared || {});

  Shared.renderSpeciesSettings = function renderSpeciesSettings(d) {
    const H = Shared.helpers;
    const { GT, I18N, PUI, html, raw, t, fmt, icon, FMC } = H.getEnv();
    const { resolveUiListMeta, resolveListConfig, resolveGroupsMeta, resolveGroupsConfig } = H;
    const { DEFAULT_PROD_CATALOG, SP_SETTINGS_TABS, spName, P } = FMC;

    const sp = d.species || {};
    const isCows = sp.code === 'cows';
    const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
    const ss = d.spSettings || d.species_settings || {};
    const listMeta = resolveUiListMeta(sp, ss);
    const groupsMeta = resolveGroupsMeta(sp, ss);
    const stTab = P.species._settingsTab || 'general';
    if (!P.species._listConfigDraft) {
      P.species._listConfigDraft = resolveListConfig(ss.list_config, listMeta);
    }
    const listCfg = P.species._listConfigDraft;
    if (!P.species._groupsConfigDraft) {
      P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
    }
    const groupsCfg = P.species._groupsConfigDraft;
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
          resting_place: 'species/cows/groups', habitats: 'pens', growth: 'milk/growth',
          rations: 'ration', tasks: 'herd/tasks', phase_rules: 'species/cows/settings',
          genealogy: 'herd/genealogy', groups: 'species/cows/groups',
        }[key] || `species/cows/${key}`;
      }
      return {
        resting_place: `species/${c}/groups`, habitats: `species/${c}/groups`,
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

    const orgToggle = listMeta.organization_toggle || {};
    const showOrgSwitch = !!(listMeta.show_organization_option || listCfg.organization_enabled || (groupsCfg.grouping_mode && groupsCfg.grouping_mode !== 'none'));
    const modeSelectorHtml = (typeof PUI.modeSelector === 'function')
      ? PUI.modeSelector({
        name: 'sp_list_display_mode',
        selectedValue: listCfg.display_mode,
        radioAttr: 'data-sp-list-mode',
        options: [
          {
            value: 'number',
            label: t('Nombre / Effectif global'),
            description: t('Affiche une carte simple avec le nombre total et des boutons rapides (-1, +1, mise à jour), idéal pour un petit élevage.'),
          },
          {
            value: 'table',
            label: t('Tableau / Liste détaillée'),
            description: t('Affiche le tableau complet ligne par ligne (code, souche, habitat, effectif et statut).'),
          },
          {
            value: 'groups',
            label: t('Groupes & lots'),
            description: t('Affiche la répartition par groupes manuels ou selon vos critères (vocation, stade, sexe, habitat, cycle), avec filtre rapide sur la liste.'),
          },
        ],
        toggle: showOrgSwitch ? {
          attr: 'data-sp-org-enabled',
          checked: !!(listCfg.organization_enabled || (groupsCfg.grouping_mode && groupsCfg.grouping_mode !== 'none')),
          label: t(orgToggle.label_fr || 'Organisation avancée par lots (facultatif)'),
          description: t(orgToggle.description_fr || ''),
        } : null,
      })
      : '';
    const listDisplaySection = !isCows ? GT.section(t('Mode d’affichage de la liste'), html`
      <p class="muted" style="margin-bottom:10px">${t('Choisissez comment afficher et gérer votre effectif dans l’onglet Liste. Le changement s’applique immédiatement sans effacer vos données.')}</p>
      ${modeSelectorHtml}
    `) : '';

    const lang = I18N.lang === 'ar' ? 'ar' : 'fr';
    const dimCatalog = Array.isArray(groupsMeta.dimension_catalog) ? groupsMeta.dimension_catalog : [];
    const enabledDims = Array.isArray(groupsCfg.enabled_dimensions) ? groupsCfg.enabled_dimensions : [];
    const dimOptsMap = (groupsCfg.dimension_options && typeof groupsCfg.dimension_options === 'object') ? groupsCfg.dimension_options : {};
    const editableDimKeys = ['purpose', 'age_stage', 'sex'].filter(k => enabledDims.includes(k));
    const groupsLabels = groupsMeta.labels || {};
    const scalePresets = (Array.isArray(groupsMeta.scale_presets) ? groupsMeta.scale_presets : []).map(pr => ({
      key: pr.key,
      label: lang === 'ar' ? (pr.label_ar || pr.label_fr || pr.key) : (pr.label_fr || pr.label_ar || pr.key),
      description: lang === 'ar' ? (pr.description_ar || pr.description_fr || '') : (pr.description_fr || pr.description_ar || ''),
      active: groupsCfg.scale_preset === pr.key,
    }));
    const optionSections = editableDimKeys.map(dk => {
      const meta = dimCatalog.find(x => x.key === dk) || {};
      const fallbackList = dk === 'purpose'
        ? (listMeta.divisions && listMeta.divisions.purpose) || []
        : (dk === 'age_stage'
          ? (listMeta.divisions && listMeta.divisions.stage) || []
          : (listMeta.divisions && listMeta.divisions.sex) || []);
      const opts = Array.isArray(dimOptsMap[dk]) ? dimOptsMap[dk] : fallbackList;
      return {
        dimKey: dk,
        dimLabel: lang === 'ar' ? (meta.label_ar || meta.label_fr || dk) : (meta.label_fr || meta.label_ar || dk),
        addLabel: t('Ajouter une option'),
        options: opts,
      };
    });
    const criteriaConfigHtml = (!isCows && typeof PUI.criteriaConfigurator === 'function')
      ? PUI.criteriaConfigurator({
        groupingMode: groupsCfg.grouping_mode || 'none',
        modeName: 'sp_grouping_mode',
        modeAttr: 'data-gc-mode',
        scalePresetAttr: 'data-gc-preset',
        scalePresetLabel: t('Profils rapides d’échelle (optionnel)'),
        scalePresets,
        modeOptions: [
          {
            value: 'none',
            label: t(groupsLabels.none_label || 'Aucun groupement (liste ou nombre simple)'),
            description: t('Parfait pour un petit élevage : aucun critère ni sous-groupe affiché.'),
          },
          {
            value: 'unconditional',
            label: t(groupsLabels.unconditional_label || 'Groupes simples (manuels / non conditionnels)'),
            description: t('Regroupe uniquement par groupes nommés librement sans règles automatiques.'),
          },
          {
            value: 'conditional',
            label: t(groupsLabels.conditional_label || 'Groupes conditionnels (selon critères)'),
            description: t('Partitionne automatiquement votre effectif selon les critères cochés ci-dessous.'),
          },
        ],
        dimensionsTitle: t('Critères de répartition activés'),
        dimensionAttr: 'data-gc-dim',
        dimensions: dimCatalog.map(dim => ({
          key: dim.key,
          label: lang === 'ar' ? (dim.label_ar || dim.label_fr || dim.key) : (dim.label_fr || dim.label_ar || dim.key),
          checked: enabledDims.includes(dim.key),
        })),
        optionSections,
        customDimensionsTitle: t('Critères personnalisés'),
        customDimensions: Array.isArray(groupsCfg.custom_dimensions) ? groupsCfg.custom_dimensions : [],
        customLabels: {
          addOptLabel: t('Ajouter'),
          addDimLabel: t('Ajouter un critère'),
          optFrPlaceholder: t('Libellé (FR)'),
          optArPlaceholder: t('Libellé (AR)'),
          dimFrPlaceholder: t('Critère (FR)'),
          dimArPlaceholder: t('Critère (AR)'),
          optsPlaceholder: t('Choix séparés par virgule (ex: A, B, C)'),
          removeLabel: t('Supprimer'),
          emptyOptions: t('Aucune option définie. Ajoutez une option avec le bouton ci-dessus.'),
          emptyCustom: t('Aucun critère personnalisé. Ajoutez un axe libre (ex : Bâtiment, Origine, Programme…).'),
        },
      })
      : '';
    const groupsConfigSection = (!isCows && criteriaConfigHtml)
      ? GT.section(t(groupsLabels.section_title || 'Groupes & critères personnalisés'), html`
        <p class="muted" style="margin-bottom:10px">${t('Adaptez l’organisation des groupes à la taille de votre ferme : sans groupement (simple), groupes manuels ou répartition conditionnelle personnalisable.')}</p>
        ${criteriaConfigHtml}
      `)
      : '';

    let inner = '';
    if (stTab === 'general') {
      const menuPersonalization = buildMenuPersonalization();
      if (isCows) {
        const alGrp = cowGroups.find(x => x.title === "Seuils d'alerte");
        const weaningFld = alGrp ? alGrp.fields.find(f => f.key === 'weaning_age') : null;
        const rtGrp = cowGroups.find(x => x.title === 'Rationnement');
        const nursrieFld = rtGrp ? rtGrp.fields.find(f => f.key === 'nursrie_max_age_days') : null;
        inner = html`${templateSection}${GT.section(t('Général & reproduction'), cowGridHtml('Gestation & reproduction', [weaningFld, nursrieFld].filter(Boolean)))}${characteristicsSection}${modulesSection}${menuPersonalization}`;
      } else {
        inner = html`${listDisplaySection}${groupsConfigSection}${templateSection}${GT.section(t('Général & reproduction'), html`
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
            <div class="fld"><label>${t('Seuil alerte IA répétées (tentatives)')}</label><input class="field-in" type="number" step="1" min="1" data-sp-field="alert_thresholds:insemination_max_attempts" value="${at.insemination_max_attempts == null ? 4 : at.insemination_max_attempts}"></div>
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
              return html`<tr class="static">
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
            <thead><tr><th>${t('Phase / Étape')}</th><th>${t('Tranche d’âge')}</th><th>${t('Protocole / Vaccin')}</th><th class="n">${t('Isolement (j)')}</th><th class="n">${t('Attente (j)')}</th><th class="n">${t('Rappel (j)')}</th><th>${t('Notes')}</th><th></th></tr></thead>
            <tbody>
              ${stages.length ? stages.map((st, idx) => html`<tr class="static">
                <td><input class="field-in" type="text" data-sp-stage="${idx}:stage" value="${st.stage || ''}"></td>
                <td><input class="field-in in-md" type="text" data-sp-stage="${idx}:age_range_days" value="${st.age_range_days || ''}"></td>
                <td><input class="field-in" type="text" data-sp-stage="${idx}:vaccine_or_protocol" value="${st.vaccine_or_protocol || ''}"></td>
                <td class="n"><input class="field-in in-sm" type="number" step="1" min="0" data-sp-stage="${idx}:isolation_days" value="${st.isolation_days == null ? 0 : st.isolation_days}"></td>
                <td class="n"><input class="field-in in-sm" type="number" step="1" min="0" data-sp-stage="${idx}:withdrawal_days" value="${st.withdrawal_days == null ? 0 : st.withdrawal_days}"></td>
                <td class="n"><input class="field-in in-sm" type="number" step="1" min="0" data-sp-stage="${idx}:repeat_days" value="${st.repeat_days == null ? 0 : st.repeat_days}"></td>
                <td><input class="field-in" type="text" data-sp-stage="${idx}:notes" value="${st.notes || ''}"></td>
                <td class="n"><button type="button" class="btn small ghost" data-sp-del-stage="${idx}">${t('Supprimer')}</button></td>
              </tr>`) : html`<tr class="static"><td colspan="8">${GT.empty(t('Aucune règle configurée'), '')}</td></tr>`}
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
  };
})();
