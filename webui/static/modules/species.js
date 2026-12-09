/* Module espèces (#/species/<code>/<tab>) — extrait de farm_modules.js (comportement inchangé). */
(function () {
  'use strict';
  const FMC = globalThis.FarmModuleCommon;
  if (!FMC) return; // GT absent (app/*.js non chargés) : même garde que farm_modules.js
  const { GT, html, esc, raw, t, fmt, icon, $, $$, P, call, SHAPE_LABELS, HABITAT_LABELS, WAREHOUSE_CATEGORIES, DEFAULT_PROD_CATALOG, SHEEP_LOT_LABELS, spName, isCheckedVal, SP_SETTINGS_TABS } = FMC;
  const BL = globalThis.FarmLegoBlocks || {};

  const PUI = globalThis.PreloadUI || GT.preload || {};
  const PB = globalThis.PreloadBackend || GT.preloadBackend || {};

  const DEFAULT_NEUTRAL_LIST_META = {
    default_display_mode: 'table',
    use_tag_icon: true,
    batch_unit: false,
    show_organization_option: false,
    suppress_individual_growth: false,
    default_sex: '',
    habitat_title: 'Enclos',
    habitat_singular: 'Enclos',
    add_habitat_label: 'Enclos',
    organization_toggle: {
      label_fr: 'Organisation avancée par lots (facultatif)',
      description_fr: 'Active le suivi structuré par lot/bande, objectif, stade et habitat.',
    },
    divisions: { purpose: [], stage: [] },
    labels: {
      list_title: '{name} — liste des sujets et lots',
      org_list_title: '{name} — lots structurés',
      overview_list_title: 'Aperçu des sujets & lots récents',
      org_overview_list_title: 'Aperçu des lots / bandes récents',
      tag_column: 'Boucle / Lot',
      org_tag_column: 'Lot / Bande',
      tag_field: 'N° boucle / code lot',
      name_field: 'Nom / Désignation',
      breed_column: 'Race',
      breed_field: 'Race / Souche',
      date_column: 'Âge',
      org_date_column: 'Mise en place',
      date_field: 'Naissance / Entrée',
      add_item: 'Ajouter un sujet / lot',
      org_add_item: 'Nouveau lot / bande',
      head_add_item: 'Sujet / Lot',
      empty_title: 'Aucun sujet ou lot enregistré',
      empty_text: 'Ajustez les filtres ou ajoutez un sujet / lot.',
      org_empty_title: 'Aucun lot ou bande enregistré',
      org_empty_text: 'Ajustez les filtres ou ajoutez un lot / bande.',
      purpose_column: 'Type / Objectif',
      stage_column: 'Stade / Âge',
      purpose_filter_all: 'Tous types',
      stage_filter_all: 'Tous stades',
      purpose_field: 'Type de production / Objectif',
      stage_field: 'Âge / Stade',
      org_toast: 'Option d’organisation enregistrée.',
    },
  };

  const resolveUiListMeta = (sp, ss) => {
    const rawMeta = (ss && ss.list_meta && typeof ss.list_meta === 'object') ? ss.list_meta : {};
    const merged = Object.assign({}, DEFAULT_NEUTRAL_LIST_META, rawMeta);
    merged.organization_toggle = Object.assign({}, DEFAULT_NEUTRAL_LIST_META.organization_toggle, rawMeta.organization_toggle || {});
    merged.divisions = Object.assign({}, DEFAULT_NEUTRAL_LIST_META.divisions, rawMeta.divisions || {});
    merged.labels = Object.assign({}, DEFAULT_NEUTRAL_LIST_META.labels, rawMeta.labels || {});
    return merged;
  };

  const resolveListConfig = (rawCfg, listMeta) => {
    const fb = {
      display_mode: (listMeta && listMeta.default_display_mode) || 'table',
      poultry_organization: false,
    };
    if (typeof PB.normalizeListConfig === 'function') {
      return PB.normalizeListConfig(rawCfg, fb, { orgKey: 'poultry_organization' });
    }
    const rawMode = String((rawCfg && rawCfg.display_mode) || fb.display_mode).toLowerCase();
    const dm = (rawMode === 'number' || rawMode === 'count')
      ? 'number'
      : ((rawMode === 'groups' || rawMode === 'group' || rawMode === 'grouped' || rawMode === 'flock') ? 'groups' : 'table');
    return {
      display_mode: dm,
      poultry_organization: !!(rawCfg && (rawCfg.poultry_organization != null ? rawCfg.poultry_organization : rawCfg.organization_enabled)),
    };
  };

  const resolveGroupsMeta = (sp, ss) => {
    const rawMeta = (ss && ss.groups_meta && typeof ss.groups_meta === 'object') ? ss.groups_meta : {};
    return Object.assign({
      default_groups_config: {
        grouping_mode: 'none',
        enabled_dimensions: [],
        custom_dimensions: [],
        dimension_options: {},
        scale_preset: '',
      },
      dimension_catalog: [],
      scale_presets: [],
      labels: {},
    }, rawMeta);
  };

  const resolveGroupsConfig = (rawCfg, groupsMeta) => {
    const fb = (groupsMeta && groupsMeta.default_groups_config) || {};
    if (typeof PB.normalizeGroupsConfig === 'function') {
      return PB.normalizeGroupsConfig(rawCfg, fb);
    }
    return Object.assign({
      grouping_mode: 'none',
      enabled_dimensions: [],
      custom_dimensions: [],
      dimension_options: {},
      scale_preset: '',
    }, rawCfg || {});
  };

  const cloneObj = (v) => JSON.parse(JSON.stringify(v == null ? {} : v));

  const buildDivisionHelpers = (listMeta, groupsConfig) => {
    const divs = (listMeta && listMeta.divisions) || {};
    const gc = (groupsConfig && typeof groupsConfig === 'object') ? groupsConfig : {};
    const dimOpts = (gc.dimension_options && typeof gc.dimension_options === 'object') ? gc.dimension_options : {};
    const purposeOpts = Array.isArray(dimOpts.purpose) ? dimOpts.purpose : (Array.isArray(divs.purpose) ? divs.purpose : []);
    const stageOpts = Array.isArray(dimOpts.age_stage) ? dimOpts.age_stage : (Array.isArray(divs.stage) ? divs.stage : []);
    const sexOpts = Array.isArray(dimOpts.sex) && dimOpts.sex.length
      ? dimOpts.sex
      : (Array.isArray(divs.sex) && divs.sex.length
        ? divs.sex
        : [
          { key: 'Femelle', label_fr: 'Femelle', label_ar: 'أنثى' },
          { key: 'Mâle', label_fr: 'Mâle', label_ar: 'ذكر' },
          { key: 'Mixte', label_fr: 'Mixte', label_ar: 'مختلط' },
        ]);
    const customDims = Array.isArray(gc.custom_dimensions)
      ? gc.custom_dimensions
      : (Array.isArray(divs.custom_dimensions) ? divs.custom_dimensions : []);
    const optLabel = (it) => (I18N.lang === 'ar' ? (it.label_ar || it.label_fr || it.key || '') : (it.label_fr || it.label_ar || it.key || ''));
    const purposeMap = Object.fromEntries(purposeOpts.map(it => [String(it.key || ''), optLabel(it)]));
    const stageMap = Object.fromEntries(stageOpts.map(it => [String(it.key || ''), optLabel(it)]));
    const sexMap = Object.fromEntries(sexOpts.map(it => [String(it.key || ''), optLabel(it)]));
    return { purposeOpts, stageOpts, sexOpts, customDims, purposeMap, stageMap, sexMap, optLabel };
  };

  const FEMALE_SEX_SET = new Set(['femelle', 'f', 'female', 'أنثى', 'انثى', 'brebis', 'chamelle', 'chèvre', 'jument', 'vache', 'génisse']);
  const isFemaleSpeciesRow = a => !!(a && (a.is_female === true || FEMALE_SEX_SET.has(String(a.sex || '').trim().toLowerCase())));

  const SP_CHART_COLORS = {
    cow: '#4c9a3a',
    heifer: '#a8cf93',
    blue: '#2c74a7',
    hay: '#c6a05a',
    red: '#c13a29',
    orange: '#de8729',
    purple: '#7a6aa8',
  };

  const ovCompactNum = (v) => {
    const n = Number(v || 0);
    const abs = Math.abs(n);
    if (abs >= 1000000) return (Math.round(n / 100000) / 10) + 'M';
    if (abs >= 10000) return Math.round(n / 1000) + 'k';
    if (abs >= 1000) return (Math.round(n / 100) / 10) + 'k';
    return fmt.int(n);
  };

  const ovSumNums = (arr, getter) => (arr || []).reduce((acc, item) => acc + (Number(getter(item)) || 0), 0);

  const ovChartLine = (o) => (typeof Charts !== 'undefined' && Charts.line) ? raw(Charts.line(o)) : '';
  const ovChartBars = (o) => (typeof Charts !== 'undefined' && Charts.bars) ? raw(Charts.bars(o)) : '';
  const ovChartDonut = (o) => (typeof Charts !== 'undefined' && Charts.donut) ? raw(Charts.donut(o)) : '';

  const ovPanel = (title, body, opts) => {
    const o = opts || {};
    return html`<div class="panel ${o.cls || ''}">${title ? html`<div class="panel-head"><h2>${title}</h2>${o.aside ? html`<span class="aside">${o.aside}</span>` : ''}</div>` : ''}<div class="panel-body">${body}</div>${o.foot ? html`<div class="panel-foot">${o.foot}</div>` : ''}</div>`;
  };

  const ovParseIsoMs = (iso) => {
    const clean = String(iso || '').slice(0, 10);
    if (!clean) return NaN;
    if (fmt && typeof fmt.parse === 'function') {
      const parsed = fmt.parse(clean);
      if (parsed && !Number.isNaN(parsed.getTime())) return parsed.getTime();
    }
    return Date.parse(clean + 'T00:00:00');
  };

  const ovDateLabels = (pts, n) => {
    if (!pts || !pts.length) return [];
    if (pts.length === 1) return [{ x: pts[0].x, label: fmt.dayMonth(pts[0].iso) }];
    const out = [];
    const step = Math.max(1, Math.floor((pts.length - 1) / Math.max(1, (n || 5) - 1)));
    for (let i = 0; i < pts.length; i += step) {
      out.push({ x: pts[i].x, label: fmt.dayMonth(pts[i].iso) });
    }
    return out;
  };

  const ovSeriesDelta = (pts) => {
    if (!pts || pts.length < 6) return null;
    const half = Math.floor(pts.length / 2);
    const prev = ovSumNums(pts.slice(0, half), p => p.y) / half;
    const cur = ovSumNums(pts.slice(pts.length - half), p => p.y) / half;
    if (prev <= 0) return null;
    return Math.round(((cur - prev) / prev) * 100);
  };

  const ovGroupDailyPoints = (rows, dateKey, valFn, opts) => {
    const o = opts || {};
    const buckets = new Map();
    (rows || []).forEach(r => {
      if (!r) return;
      const iso = String(r[dateKey] || '').slice(0, 10);
      const val = Number(valFn(r));
      if (!iso || !Number.isFinite(val)) return;
      const b = buckets.get(iso) || { iso, sum: 0, count: 0, extra: 0 };
      b.sum += val;
      b.count += 1;
      if (o.extraFn) b.extra += Number(o.extraFn(r) || 0);
      buckets.set(iso, b);
    });
    return Array.from(buckets.values())
      .sort((a, b) => a.iso.localeCompare(b.iso))
      .map(b => {
        const y = o.average ? (b.sum / b.count) : b.sum;
        const x = ovParseIsoMs(b.iso);
        if (!Number.isFinite(x)) return null;
        return {
          x,
          y,
          iso: b.iso,
          count: b.count,
          extra: b.extra,
          tip: o.tipFn ? o.tipFn(y, b) : `<b>${esc(fmt.num(y, 1))}</b> · ${esc(fmt.date(b.iso))}`,
        };
      })
      .filter(Boolean);
  };

  P.species = {
    title: (d) => (d && d.species
      ? (d.activeTab === 'settings'
        ? `${spName(d.species)} — ${t('Paramètres de l’animal')}`
        : spName(d.species))
      : t('Espèce animale')),
    _lastCode: null,
    _settingsTab: 'general',
    _ovDonutMode: '',
    _ovTrendMode: '',
    _customTypesDraft: null,
    _stagesDraft: null,
    _menuDraft: null,
    _prodPrefsDraft: null,
    _enabledTypesDraft: null,
    _listConfigDraft: null,
    _groupsConfigDraft: null,
    _activeGroupBucketId: '',
    _activeRuleMemberIds: null,
    _growthAnimalId: '',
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
        P.species._ovDonutMode = '';
        P.species._ovTrendMode = '';
        P.species._prodFilter = null;
        P.species._listFilter = null;
        P.species._activeGroupBucketId = '';
        P.species._activeRuleMemberIds = null;
        P.species._growthAnimalId = '';
        P.species._customTypesDraft = null;
        P.species._stagesDraft = null;
        P.species._menuDraft = null;
        P.species._prodPrefsDraft = null;
        P.species._enabledTypesDraft = null;
        P.species._characteristicsDraft = null;
        P.species._modulesDraft = null;
        P.species._listConfigDraft = null;
        P.species._groupsConfigDraft = null;
        P.species._cowAddedPhases = [];
        P.species._cowDrafts = {};
        P.species._cowDeletedKeys = [];
      }
      const isOverview = activeTab === 'overview';
      const [overview, spSettings, ovGrowth, ovFarmDash, ovCowDash] = await Promise.all([
        call('species_overview', c),
        call('get_species_settings', c).catch(() => null),
        isOverview ? call('species_growth_summary', c).catch(() => null) : Promise.resolve(null),
        isOverview ? call('farm_dashboard', null, null, 'species:' + c).catch(() => null) : Promise.resolve(null),
        (isOverview && c === 'cows') ? call('dashboard').catch(() => null) : Promise.resolve(null),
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
      let growthSummary = ovGrowth;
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
        speciesDash: ovFarmDash,
        cowDash: ovCowDash,
      });
    },
    _renderSpeciesSettings(d) {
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

      const orgToggle = listMeta.organization_toggle || {};
      const showOrgSwitch = !!(listMeta.show_organization_option || listCfg.poultry_organization || (groupsCfg.grouping_mode && groupsCfg.grouping_mode !== 'none'));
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
            attr: 'data-sp-poultry-org',
            checked: !!(listCfg.poultry_organization || (groupsCfg.grouping_mode && groupsCfg.grouping_mode !== 'none')),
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
    },
    view(d) {
      if (!d || !d.species) return GT.empty(t('Espèce introuvable'), '');
      const sp = d.species;
      const isCows = sp.code === 'cows';
      const isFish = sp.code === 'fish' || sp.habitat_type === 'pond';
      const spSet = d.spSettings || d.species_settings || {};
      const iaThreshold = Number((spSet.alert_thresholds && spSet.alert_thresholds.insemination_max_attempts) || (d.kpis && d.kpis.ia_threshold) || 4);
      const listMeta = resolveUiListMeta(sp, spSet);
      const listLabels = listMeta.labels || {};
      const habTitle = t(listMeta.habitat_title || HABITAT_LABELS[sp.habitat_type] || 'Enclos');
      const tab = d.activeTab || (isCows ? 'settings' : 'overview');
      const s = d.kpis || {};
      const animals = d.animals || [];
      const habitats = d.habitats || [];
      const nutrition = d.nutrition_logs || [];
      const health = d.health_logs || [];
      const production = d.production_logs || [];
      const linkedFeeds = d.linked_feeds || [];
      const name = spName(sp);
      const listCfg = resolveListConfig(spSet.list_config, listMeta);
      const groupsMeta = resolveGroupsMeta(sp, spSet);
      const groupsCfg = resolveGroupsConfig(spSet.groups_config, groupsMeta);
      const groupingMode = groupsCfg.grouping_mode || 'none';
      const enabledDims = Array.isArray(groupsCfg.enabled_dimensions) ? groupsCfg.enabled_dimensions : [];
      const displayMode = listCfg.display_mode;
      const hasStructuredDivisions = !!(listCfg.poultry_organization || groupingMode === 'conditional');
      const showGroupView = displayMode === 'groups' || groupingMode !== 'none';
      const showPurposeCol = hasStructuredDivisions && (enabledDims.length === 0 || enabledDims.includes('purpose'));
      const showStageCol = hasStructuredDivisions && (enabledDims.length === 0 || enabledDims.includes('age_stage'));
      const showBatchCycleCol = enabledDims.includes('batch_cycle');
      const { purposeOpts, stageOpts, sexOpts, customDims, purposeMap, stageMap, sexMap, optLabel } = buildDivisionHelpers(listMeta, groupsCfg);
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

      const showTopKpis = !isCows && tab === 'list';
      const kpisHtml = showTopKpis ? html`<dl class="kpi-strip">
        <div><dt>${t('Effectif actif')}</dt><dd>${fmt.int(s.total_count || 0)}</dd></div>
        <div><dt>${habTitle}</dt><dd>${fmt.int(s.habitats_count || 0)}<small>${s.total_capacity ? `/ ${fmt.int(s.total_capacity)}` : ''}</small></dd></div>
        <div><dt>${t('Coût alimentaire & soins')}</dt><dd>${fmt.int((s.feed_cost || 0) + (s.health_cost || 0))}<small>${t('DA')}</small></dd></div>
        <div><dt>${t('Recettes production')}</dt><dd style="color:var(--green)">${fmt.int(s.total_revenue || 0)}<small>${t('DA')}</small></dd></div>
      </dl>` : '';

      const ageLabel = (birthIso) => {
        if (!birthIso) return '—';
        const dms = Date.parse(String(birthIso).slice(0, 10) + 'T00:00:00');
        if (Number.isNaN(dms)) return '—';
        const days = Math.max(0, Math.floor((Date.now() - dms) / 86400000));
        if (days < 60) return `${days} ${t('j')}`;
        return `${Math.floor(days / 30.4)} ${t('mois')}`;
      };

      const statusPill = (st) => {
        const sClean = String(st || 'active').toLowerCase();
        const cls = sClean === 'active' ? 'green' : (sClean === 'sick' || sClean === 'dead' || sClean === 'deceased' ? 'red' : 'dry');
        const lbl = sClean === 'active' ? t('Actif')
          : (sClean === 'closed' ? t('Clôturé')
            : (sClean === 'sold' ? t('Vendu')
              : ((sClean === 'deceased' || sClean === 'dead') ? t('Décédé')
                : (sClean === 'sick' ? t('Malade') : t(st || 'Actif')))));
        return html`<span class="pill ${cls}">${lbl}</span>`;
      };

      const renderSubjectAction = (a, withStatusToggle = false) => (a.is_legacy_cattle && a.legacy_kind && a.legacy_id)
        ? html`<button type="button" class="btn small" data-go="#/animal/${a.legacy_kind}/${a.legacy_id}">${t('Ouvrir fiche')}</button>`
        : html`<div class="row-actions">
            ${isFemaleSpeciesRow(a) ? html`<button type="button" class="btn small ${a.ia_alert_repeat ? 'danger' : ''}" data-species-inseminations="${a.id}">${t('Inséminations')}${a.ia_count ? ` (${fmt.int(a.ia_count)})` : ''}</button>` : ''}
            ${withStatusToggle ? (a.status === 'active'
              ? html`<button type="button" class="btn small" data-toggle-animal-status="${a.id}" data-next-status="closed">${t('Clôturer')}</button>`
              : html`<button type="button" class="btn small" data-toggle-animal-status="${a.id}" data-next-status="active">${t('Réouvrir')}</button>`) : ''}
            <button type="button" class="btn small" data-edit-animal="${a.id}">${t('Modifier')}</button>
            <button type="button" class="btn small ghost" data-del-animal="${a.id}">${t('Supprimer')}</button>
          </div>`;

      let tabBody = '';
      if (tab === 'settings') {
        tabBody = P.species._renderSpeciesSettings(d);
      } else if (tab === 'overview') {
        const todayIso = String((GT.meta && GT.meta.today) || new Date().toISOString().slice(0, 10)).slice(0, 10);
        const listRoute = isCows ? '#/herd' : `#/species/${sp.code}/list`;
        const healthRoute = isCows ? '#/health' : `#/species/${sp.code}/health`;
        const nutritionRoute = isCows ? '#/fodder' : `#/species/${sp.code}/nutrition`;
        const habitatsRoute = isCows ? '#/pens' : `#/species/${sp.code}/groups`;
        const tasksRoute = isCows ? '#/herd/tasks' : `#/species/${sp.code}/tasks`;
        const growthRoute = isCows ? '#/milk/growth' : `#/species/${sp.code}/growth`;

        const cowDash = d.cowDash || null;
        const cowMilkSeries = (cowDash && Array.isArray(cowDash.milk_series)) ? cowDash.milk_series : [];
        const cowBoard = (cowDash && Array.isArray(cowDash.board)) ? cowDash.board : [];
        const cowWithdrawals = (cowDash && Array.isArray(cowDash.withdrawals)) ? cowDash.withdrawals : [];
        const useCowMilkFallback = isCows && !production.length && cowMilkSeries.length > 0;
        const prodRoute = useCowMilkFallback ? '#/milk' : `#/species/${sp.code}/production`;

        const activeAnimals = animals.filter(a => (a.status || 'active') === 'active');
        const inactiveAnimals = animals.filter(a => (a.status || 'active') !== 'active');
        const totalHeadsAll = ovSumNums(animals, a => a.count != null ? a.count : 1);
        const activeHeads = s.total_count != null ? Number(s.total_count) : ovSumNums(activeAnimals, a => a.count != null ? a.count : 1);
        const activeSharePct = totalHeadsAll > 0 ? Math.min(100, Math.round((activeHeads / totalHeadsAll) * 100)) : (activeHeads > 0 ? 100 : 0);

        const openTasks = tasks.filter(tk => !tk.completed);
        const overdueTasks = openTasks.filter(tk => tk.due_date && String(tk.due_date).slice(0, 10) < todayIso);
        const activeWithdrawals = health.filter(hl => hl.withdrawal_until && String(hl.withdrawal_until).slice(0, 10) >= todayIso);
        const totalWithdrawalsCount = activeWithdrawals.length + (isCows ? cowWithdrawals.length : 0);
        const lowFeedsCount = linkedFeeds.filter(f => f.is_low).length;
        const cowRepeatCount = (isCows && cowDash && Array.isArray(cowDash.agenda))
          ? cowDash.agenda.filter(x => x.type === 'ia_repeat' || x.type === 'heifer_ia_repeat').length
          : 0;
        const iaRepeatCount = isCows
          ? cowRepeatCount
          : Number(s.ia_repeat_alerts_count != null ? s.ia_repeat_alerts_count : animals.filter(a => a.ia_alert_repeat).length);
        const vigilanceTotal = openTasks.length + totalWithdrawalsCount + lowFeedsCount + iaRepeatCount;
        const vigilanceCrit = overdueTasks.length + totalWithdrawalsCount + iaRepeatCount;
        const vigilanceRoute = iaRepeatCount > 0
          ? `#/alerts/${sp.code}`
          : (totalWithdrawalsCount > 0 ? healthRoute : (lowFeedsCount > 0 ? nutritionRoute : (openTasks.length ? tasksRoute : healthRoute)));

        const totalOccupied = ovSumNums(habitats, h => h.occupied || 0);
        const occPct = Math.min(100, Math.round(Number(s.occupancy_rate || 0)));
        const fishTemps = isFish ? habitats.map(h => h.water_temp_c).filter(v => v != null && Number.isFinite(Number(v))).map(Number) : [];
        const avgWaterTemp = fishTemps.length ? (ovSumNums(fishTemps, v => v) / fishTemps.length) : null;
        const totalPondVol = isFish ? ovSumNums(habitats, h => h.volume_m3 || 0) : 0;

        // 1. Production & Yield Curve
        const unitFreq = new Map();
        production.forEach(p => {
          const u = String(p.unit || '').trim();
          if (u) unitFreq.set(u, (unitFreq.get(u) || 0) + 1);
        });
        const dominantProdUnit = useCowMilkFallback
          ? 'L'
          : (Array.from(unitFreq.entries()).sort((a, b) => b[1] - a[1])[0]?.[0] || '');
        const prodPts = useCowMilkFallback
          ? cowMilkSeries
            .filter(m => m && m.day && m.liters != null && Number.isFinite(Number(m.liters)))
            .map(m => {
              const y = Number(m.liters);
              const x = ovParseIsoMs(m.day);
              return Number.isFinite(x) ? { x, y, iso: m.day, tip: `<b>${esc(fmt.num(y, 1))} ${esc(t('L'))}</b> · ${esc(fmt.date(m.day))}` } : null;
            })
            .filter(Boolean)
          : ovGroupDailyPoints(
            production,
            'log_date',
            p => (p.computed_value != null && p.computed_value !== '' ? Number(p.computed_value) : Number(p.quantity || 0)),
            {
              extraFn: p => Number(p.revenue_amount || 0),
              tipFn: (val, b) => {
                const uTxt = dominantProdUnit ? ` ${esc(dominantProdUnit)}` : '';
                const revTxt = b.extra > 0 ? ` · ${esc(fmt.int(b.extra))} ${esc(t('DA'))}` : '';
                return `<b>${esc(fmt.num(val, 1))}${uTxt}</b>${revTxt} · ${esc(fmt.date(b.iso))}`;
              },
            }
          );
        const prodTotalVal = ovSumNums(prodPts, p => p.y);
        const prodAvgVal = prodPts.length ? (prodTotalVal / prodPts.length) : 0;
        const prodPeakVal = prodPts.reduce((m, p) => Math.max(m, p.y), 0);
        const prodDelta = ovSeriesDelta(prodPts);

        // 2. Growth & Nutrition Curves
        const grSummary = d.growthSummary || {};
        const grStats = grSummary.summary || {};
        const grEntities = Array.isArray(grSummary.animals) ? grSummary.animals : [];
        const grWeights = Array.isArray(grSummary.weights) ? grSummary.weights : [];
        const weightedEntities = (grEntities.length ? grEntities : animals).filter(a => a && a.avg_weight_kg != null && Number.isFinite(Number(a.avg_weight_kg)));
        const avgWeightVal = weightedEntities.length
          ? (ovSumNums(weightedEntities, a => a.avg_weight_kg) / weightedEntities.length)
          : (grWeights.length ? (ovSumNums(grWeights, w => w.weight) / grWeights.length) : null);
        const gmqCandidates = [grStats.avg_gmq_0_30_g, grStats.avg_gmq_30_90_g].filter(v => v != null && Number.isFinite(Number(v))).map(Number);
        const avgGmqVal = gmqCandidates.length ? (ovSumNums(gmqCandidates, v => v) / gmqCandidates.length) : null;
        const weighedCountVal = grStats.weighed_count != null ? Number(grStats.weighed_count) : weightedEntities.length;
        const weightPts = ovGroupDailyPoints(
          grWeights,
          'day',
          w => Number(w.weight),
          {
            average: true,
            tipFn: (val, b) => `<b>${esc(fmt.num(val, 2))} ${esc(t('kg'))}</b> (${b.count}) · ${esc(fmt.date(b.iso))}`,
          }
        );
        const feedPts = ovGroupDailyPoints(
          nutrition,
          'log_date',
          n => Number(n.quantity_kg || 0),
          {
            extraFn: n => Number(n.cost || 0),
            tipFn: (val, b) => {
              const cTxt = b.extra > 0 ? ` · ${esc(fmt.int(b.extra))} ${esc(t('DA'))}` : '';
              return `<b>${esc(fmt.num(val, 1))} ${esc(t('kg'))}</b>${cTxt} · ${esc(fmt.date(b.iso))}`;
            },
          }
        );
        const totalFeedKg = ovSumNums(nutrition, n => n.quantity_kg || 0);
        const avgFeedDay = feedPts.length ? (totalFeedKg / feedPts.length) : 0;
        const defaultTrendMode = weightPts.length ? 'growth' : (feedPts.length ? 'nutrition' : 'growth');
        const trendMode = (P.species._ovTrendMode === 'growth' || P.species._ovTrendMode === 'nutrition')
          ? P.species._ovTrendMode
          : defaultTrendMode;

        // 3. Monthly Finance Bars (prefer speciesDash.finance.months, fallback to species logs)
        const spFin = (d.speciesDash && d.speciesDash.finance) || null;
        let finMonths = (spFin && Array.isArray(spFin.months) && spFin.months.length) ? spFin.months : [];
        if (!finMonths.length && (production.length || nutrition.length || health.length)) {
          const mMap = new Map();
          const pushMonth = (dayStr, rev, exp) => {
            const ym = String(dayStr || '').slice(0, 7);
            if (!ym || ym.length < 7) return;
            const cur = mMap.get(ym) || { month: ym, revenue: 0, expenses: 0 };
            cur.revenue += Number(rev || 0);
            cur.expenses += Number(exp || 0);
            mMap.set(ym, cur);
          };
          production.forEach(p => pushMonth(p.log_date, p.revenue_amount || 0, 0));
          nutrition.forEach(n => pushMonth(n.log_date, 0, n.cost || 0));
          health.forEach(h => pushMonth(h.event_date, 0, h.cost || 0));
          finMonths = Array.from(mMap.values()).sort((a, b) => a.month.localeCompare(b.month)).slice(-12);
        }
        const finRev = (spFin && spFin.months && spFin.months.length) ? Number(spFin.revenue || 0) : Number(s.total_revenue || 0);
        const finExp = (spFin && spFin.months && spFin.months.length) ? Number(spFin.expenses || 0) : Number((s.feed_cost || 0) + (s.health_cost || 0));
        const finProfit = finRev - finExp;
        const finMarginPct = finRev > 0 ? Math.round((finProfit / finRev) * 1000) / 10 : 0;
        const costSharePct = (finRev + finExp) > 0 ? Math.min(100, Math.round((finExp / (finRev + finExp)) * 100)) : 0;

        // 4. Donut Segments (Status / Cow Cycle / Groups / Habitats)
        const groupsList = (d.groups_summary && d.groups_summary.groups) || [];
        const ungroupedList = (d.groups_summary && d.groups_summary.ungrouped_animals) || [];
        const donutTabs = [];
        if (isCows && cowBoard.length) donutTabs.push(['cycle', t('Cycle')]);
        donutTabs.push(['status', t('Statuts')]);
        if (groupsList.length) donutTabs.push(['groups', t('Groupes')]);
        if (habitats.length) donutTabs.push(['habitats', habTitle]);
        const validDonutKeys = donutTabs.map(x => x[0]);
        const donutMode = validDonutKeys.includes(P.species._ovDonutMode) ? P.species._ovDonutMode : donutTabs[0][0];

        const statusDefs = [
          { key: 'active', label: t('Actif'), color: SP_CHART_COLORS.cow },
          { key: 'closed', label: t('Clôturé'), color: SP_CHART_COLORS.hay },
          { key: 'sold', label: t('Vendu'), color: SP_CHART_COLORS.blue },
          { key: 'sick', label: t('Malade'), color: SP_CHART_COLORS.orange },
          { key: 'deceased', label: t('Décédé'), color: SP_CHART_COLORS.red },
        ];
        const statusBuckets = {};
        animals.forEach(a => {
          let k = String(a.status || 'active').toLowerCase();
          if (k === 'dead') k = 'deceased';
          if (!['active', 'closed', 'sold', 'sick', 'deceased'].includes(k)) k = 'active';
          statusBuckets[k] = (statusBuckets[k] || 0) + Number(a.count != null ? a.count : 1);
        });
        const statusSegs = statusDefs
          .map(sd => ({ label: sd.label, value: statusBuckets[sd.key] || 0, color: sd.color, route: listRoute }))
          .filter((sg, idx) => idx === 0 || sg.value > 0);

        const cycleSegs = (isCows && cowBoard.length) ? [
          { label: t(GT.PHASE.pregnant), value: cowBoard.filter(b => b.phase === 'pregnant').length, color: SP_CHART_COLORS.cow, route: '#/repro' },
          { label: t(GT.PHASE.inseminated), value: cowBoard.filter(b => b.phase === 'inseminated').length, color: SP_CHART_COLORS.blue, route: '#/repro' },
          { label: t(GT.PHASE.heat), value: cowBoard.filter(b => b.phase === 'heat').length, color: SP_CHART_COLORS.orange, route: '#/repro' },
          { label: t(GT.PHASE.open), value: cowBoard.filter(b => b.phase === 'open').length, color: '#f2c316', route: '#/repro' },
          { label: t(GT.PHASE.dry), value: cowBoard.filter(b => b.phase === 'dry').length, color: SP_CHART_COLORS.hay, route: '#/repro' },
        ] : [];

        const palette = [SP_CHART_COLORS.cow, SP_CHART_COLORS.blue, SP_CHART_COLORS.orange, SP_CHART_COLORS.purple, SP_CHART_COLORS.hay, SP_CHART_COLORS.red];
        const groupsRoute = `#/species/${sp.code}/groups`;
        const groupSegs = groupsList.slice(0, 6).map((g, idx) => ({
          label: g.name,
          value: Number(g.headcount || 0),
          color: palette[idx % palette.length],
          route: groupsRoute,
        }));
        const ungroupedHeads = ovSumNums(ungroupedList, u => u.count != null ? u.count : 1);
        if (ungroupedHeads > 0) {
          groupSegs.push({ label: t('Non classés'), value: ungroupedHeads, color: '#8f9b93', route: groupsRoute });
        }
        const habSegs = habitats.slice(0, 6).map((h, idx) => ({
          label: h.name ? `${h.code} · ${h.name}` : h.code,
          value: Number(h.occupied || 0),
          color: palette[idx % palette.length],
          route: habitatsRoute,
        }));

        const activeDonut = donutMode === 'cycle'
          ? { title: t('Cycle du troupeau bovin'), segs: cycleSegs, centerVal: fmt.int(cowBoard.length), centerLbl: t('Vaches'), route: '#/repro' }
          : donutMode === 'groups'
            ? { title: t('Répartition par groupes'), segs: groupSegs, centerVal: fmt.int(groupsList.length), centerLbl: t('Groupes'), route: groupsRoute }
            : donutMode === 'habitats'
              ? { title: t('Occupation par habitat'), segs: habSegs, centerVal: fmt.int(totalOccupied), centerLbl: t('Placés'), route: habitatsRoute }
              : { title: t('Répartition par statut'), segs: statusSegs, centerVal: fmt.int(totalHeadsAll), centerLbl: sp.unit_label || t('Sujets'), route: listRoute };

        // 5. Pulse & Health Breakdown Bar
        const pulseOk = Math.max(0, activeAnimals.length - (statusBuckets.sick || 0));
        const pulseWarn = lowFeedsCount + Math.max(0, openTasks.length - overdueTasks.length);
        const pulseCrit = vigilanceCrit + (statusBuckets.sick || 0);
        const pulseTotal = pulseOk + pulseWarn + pulseCrit;
        const pulseCritW = pulseTotal > 0 ? Math.round((pulseCrit / pulseTotal) * 100) : 0;
        const pulseWarnW = pulseTotal > 0 ? Math.round((pulseWarn / pulseTotal) * 100) : 0;
        const pulseOkW = pulseTotal > 0 ? Math.max(0, 100 - pulseCritW - pulseWarnW) : 100;

        // 6. Optional Modules & Custom Sections Summary Links (clean navigation only)
        const modsCfg = (spSet && spSet.modules) || (sp && sp.modules) || {};
        const optionalLinks = [];
        if (modsCfg.groups || modsCfg.resting_place || (!isCows && modsCfg.habitats)) {
          optionalLinks.push({
            key: 'groups',
            route: `#/species/${sp.code}/groups`,
            icon: 'pens',
            label: t('Groupes & lieux de repos'),
            num: fmt.int(groupsList.length),
            meta: `${t('{n} groupe(s) configuré(s)', { n: groupsList.length })} · ${t('{n} placé(s)', { n: totalOccupied })}`,
            pct: (groupsList.length || totalOccupied) ? Math.min(100, Math.max(occPct, groupsList.length ? 100 : 0)) : 20,
          });
        }
        if (modsCfg.genealogy) {
          const withParents = animals.filter(a => a.dam_id || a.sire_id || a.dam_ref || a.sire_ref || a.dam_animals_id || a.sire_animals_id).length;
          optionalLinks.push({
            key: 'genealogy',
            route: isCows ? '#/herd/genealogy' : `#/species/${sp.code}/genealogy`,
            icon: 'tag',
            label: t('Généalogie'),
            num: fmt.int(withParents),
            meta: t('{n} filiation(s)', { n: withParents }),
            pct: animals.length ? Math.round((withParents / animals.length) * 100) : 0,
          });
        }
        if (modsCfg.growth) {
          optionalLinks.push({
            key: 'growth',
            route: growthRoute,
            icon: 'scale',
            label: t('Croissance & GMQ'),
            num: avgGmqVal != null ? fmt.num(avgGmqVal, 0) : fmt.int(grWeights.length),
            meta: avgGmqVal != null ? t('GMQ moy. (g/j)') : t('{n} pesée(s)', { n: grWeights.length }),
            pct: grWeights.length ? 100 : 20,
          });
        }
        if (modsCfg.sheep_program) {
          optionalLinks.push({
            key: 'sheep_program',
            route: '#/sheep_program',
            icon: 'calendar',
            label: t('Programme agnelage'),
            num: '→',
            meta: t('Luttes & mises bas'),
            pct: 75,
          });
        }
        if (modsCfg.rations) {
          optionalLinks.push({
            key: 'rations',
            route: isCows ? '#/ration' : `#/species/${sp.code}/settings`,
            icon: 'ration',
            label: t('Rations'),
            num: fmt.int(linkedFeeds.length),
            meta: t('{n} aliment(s) lié(s)', { n: linkedFeeds.length }),
            pct: linkedFeeds.length ? 85 : 15,
          });
        }
        const customSecs = ((spSet.menu_config && spSet.menu_config.custom_sections) || []);
        customSecs.forEach(sec => {
          const secLbl = I18N.lang === 'ar' ? (sec.label_ar || sec.label_fr) : (sec.label_fr || sec.label_ar);
          optionalLinks.push({
            key: `custom:${sec.key}`,
            route: `#/species/${sp.code}/custom/${sec.key}`,
            icon: sec.icon || 'tag',
            label: secLbl || sec.key,
            num: '→',
            meta: sec.unit ? `${t('Section de suivi')} (${sec.unit})` : t('Section de suivi'),
            pct: 60,
          });
        });

        const heroProdBig = useCowMilkFallback
          ? html`${cowDash.recent_avg != null ? fmt.num(cowDash.recent_avg, 1) : ovCompactNum(prodTotalVal)}<small>${cowDash.recent_avg != null ? t('L/j') : t('L')}</small>`
          : (Number(s.total_revenue || 0) > 0 || !prodTotalVal
            ? html`${ovCompactNum(s.total_revenue || 0)}<small>${t('DA')}</small>`
            : html`${ovCompactNum(prodTotalVal)}${dominantProdUnit ? html`<small>${esc(dominantProdUnit)}</small>` : ''}`);

        tabBody = html`
          <div class="kpi-strip dash-kpi-hero" role="region" aria-label="${t('Indicateurs clés')}">
            <button type="button" class="dash-kpi-card" data-go="${listRoute}">
              <div class="dash-kpi-top">
                <span class="dash-kpi-lbl">${t('Effectif actif')}</span>
                <span class="dash-kpi-ic">${icon(sp.icon || 'paw')}</span>
              </div>
              <div class="dash-kpi-val num">${fmt.int(activeHeads)}${sp.unit_label ? html`<small>${esc(sp.unit_label)}</small>` : ''}</div>
              <div class="dash-kpi-sub">
                <span>${t('{n} lot(s)', { n: s.batches_count || 0 })} · ${inactiveAnimals.length ? t('{n} inactif(s)', { n: inactiveAnimals.length }) : `${occPct}% ${t('occ.')}`}</span>
              </div>
              <div class="dash-kpi-bar"><i style="width:${activeSharePct}%;background:var(--green)"></i></div>
            </button>

            <button type="button" class="dash-kpi-card" data-go="${prodRoute}">
              <div class="dash-kpi-top">
                <span class="dash-kpi-lbl">${useCowMilkFallback ? t('Lait moyen / vache') : t('Production & revenus')}</span>
                <span class="dash-kpi-ic is-blue">${icon(useCowMilkFallback ? 'milk' : 'finance')}</span>
              </div>
              <div class="dash-kpi-val num">${heroProdBig}</div>
              <div class="dash-kpi-sub">
                <span>${t('Volume')}: <b>${ovCompactNum(prodTotalVal)}${dominantProdUnit ? ` ${esc(dominantProdUnit)}` : ''}</b></span>
                ${prodDelta != null ? html`<span class="dash-delta ${prodDelta >= 0 ? 'is-up' : 'is-down'}">${prodDelta >= 0 ? '+' : ''}${prodDelta}%</span>` : ''}
              </div>
              <div class="dash-kpi-bar"><i style="width:${prodPeakVal > 0 ? Math.min(100, Math.round((prodAvgVal / prodPeakVal) * 100)) : 0}%;background:var(--blue)"></i></div>
            </button>

            <button type="button" class="dash-kpi-card" data-go="${nutritionRoute}">
              <div class="dash-kpi-top">
                <span class="dash-kpi-lbl">${t('Alimentation & soins')}</span>
                <span class="dash-kpi-ic">${icon('ration')}</span>
              </div>
              <div class="dash-kpi-val num">${ovCompactNum((s.feed_cost || 0) + (s.health_cost || 0))}<small>${t('DA')}</small></div>
              <div class="dash-kpi-sub">
                <span>${t('Conso.')}: <b>${ovCompactNum(totalFeedKg)} ${t('kg')}</b> · ${t('{n} alim.', { n: s.linked_feeds_count || 0 })}</span>
              </div>
              <div class="dash-kpi-bar"><i style="width:${lowFeedsCount ? 38 : (nutrition.length ? 82 : 20)}%;background:${lowFeedsCount ? 'var(--orange)' : 'var(--conifer-3)'}"></i></div>
            </button>

            <button type="button" class="dash-kpi-card" data-go="${vigilanceRoute}">
              <div class="dash-kpi-top">
                <span class="dash-kpi-lbl">${t('Vigilance & tâches')}</span>
                <span class="dash-kpi-ic ${vigilanceCrit ? 'is-red' : (vigilanceTotal ? 'is-warn' : 'is-green')}">${icon('warn')}</span>
              </div>
              <div class="dash-kpi-val num" style="color:${vigilanceCrit ? 'var(--red)' : (vigilanceTotal ? 'var(--orange)' : 'var(--green)')}">${fmt.int(vigilanceTotal)}</div>
              <div class="dash-kpi-sub">
                <span>${vigilanceTotal ? t('{a} tâche(s) · {b} alerte(s)', { a: openTasks.length, b: totalWithdrawalsCount + lowFeedsCount + iaRepeatCount }) : t('Tout est à jour')}</span>
              </div>
              <div class="dash-kpi-bar"><i style="width:${vigilanceTotal ? Math.min(100, vigilanceTotal * 16) : 100}%;background:${vigilanceCrit ? 'var(--red)' : (vigilanceTotal ? 'var(--orange)' : 'var(--green)')}"></i></div>
            </button>

            <button type="button" class="dash-kpi-card" data-go="${habitatsRoute}">
              <div class="dash-kpi-top">
                <span class="dash-kpi-lbl">${habTitle}</span>
                <span class="dash-kpi-ic">${icon(isFish ? 'pond' : 'pens')}</span>
              </div>
              <div class="dash-kpi-val num">${fmt.int(s.habitats_count || 0)}${s.total_capacity ? html`<small>/ ${fmt.int(s.total_capacity)}</small>` : ''}</div>
              <div class="dash-kpi-sub">
                <span>${t('Occupation')}: <b>${occPct}%</b></span>
                <span>${isFish && avgWaterTemp != null ? `${fmt.num(avgWaterTemp, 1)} °C` : `${fmt.int(totalOccupied)} ${t('placés')}`}</span>
              </div>
              <div class="dash-kpi-bar"><i style="width:${occPct}%;background:${occPct >= 95 ? 'var(--red)' : (occPct >= 80 ? 'var(--orange)' : 'var(--green)')}"></i></div>
            </button>
          </div>

          <div id="gt-addons-species-overview-slot"></div>
          ${BL.renderCharacteristicsBanner ? BL.renderCharacteristicsBanner(d.characteristics_summary, sp, spSet) : ''}

          <div class="dash-grid-main">
            ${ovPanel(useCowMilkFallback ? t('Courbe de production laitière') : t('Courbe de production & rendement'), html`
              <div class="dash-chart-stats">
                <div class="dash-mini-stat">
                  <span>${t('Volume cumulé')}</span>
                  <strong class="num">${ovCompactNum(prodTotalVal)}${dominantProdUnit ? html` <small>${esc(dominantProdUnit)}</small>` : ''}</strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Moyenne / jour')}</span>
                  <strong class="num">${fmt.num(prodAvgVal, 1)}${dominantProdUnit ? html` <small>${esc(dominantProdUnit)}</small>` : ''}</strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Pic journalier')}</span>
                  <strong class="num">${fmt.num(prodPeakVal, 1)}${dominantProdUnit ? html` <small>${esc(dominantProdUnit)}</small>` : ''}</strong>
                </div>
              </div>
              ${ovChartLine({
                points: prodPts,
                smooth: true,
                area: true,
                markers: prodPts.length <= 12,
                color: SP_CHART_COLORS.blue,
                height: 225,
                xLabels: ovDateLabels(prodPts, 5),
                yFmt: v => fmt.num(v, v >= 10 ? 0 : 1),
                avg: prodAvgVal > 0 ? { value: prodAvgVal, label: `${t('Moy.')} ${fmt.num(prodAvgVal, 1)}${dominantProdUnit ? ' ' + dominantProdUnit : ''}` } : null,
                label: t('Courbe de production & rendement'),
                emptyHtml: `<p class="muted" style="margin:0 0 10px">${esc(t('Aucun relevé de production pour afficher la courbe.'))}</p><button type="button" class="btn small primary" data-go="${prodRoute}">${esc(t('Revenus & conso.'))} →</button>`,
              })}
            `, {
              cls: 'dash-panel',
              aside: html`<a href="${prodRoute}" class="dash-aside-link">${t('Revenus & conso.')} →</a>`,
              foot: html`<span class="muted">${prodPts.length ? t('{n} jour(s) mesuré(s) · Recettes : {r} DA', { n: prodPts.length, r: fmt.int(s.total_revenue || 0) }) : t('Enregistrez la production pour suivre l’évolution dans le temps.')}</span>`,
            })}

            <div class="panel dash-panel">
              <div class="panel-head">
                <h2>${activeDonut.title}</h2>
                ${donutTabs.length > 1 ? html`
                  <div class="tabs dash-mini-tabs" role="tablist">
                    ${donutTabs.map(([dk, dlbl]) => html`<button type="button" role="tab" data-sp-ov-donut="${dk}" aria-selected="${donutMode === dk ? 'true' : 'false'}">${dlbl}</button>`)}
                  </div>
                ` : html`<a href="${listRoute}" class="dash-aside-link">${t('Liste')} →</a>`}
              </div>
              <div class="panel-body dash-donut-body">
                ${ovChartDonut({
                  segments: activeDonut.segs,
                  centerValue: activeDonut.centerVal,
                  centerLabel: activeDonut.centerLbl,
                  size: 174,
                  thickness: 22,
                  label: activeDonut.title,
                })}
              </div>
              <div class="panel-foot">
                <span class="muted">${t('Cliquez sur un segment pour ouvrir la section')}</span>
                <a href="${activeDonut.route}" class="dash-aside-link">${t('Ouvrir')} →</a>
              </div>
            </div>
          </div>

          <div class="dash-grid-split">
            <div class="panel dash-panel">
              <div class="panel-head">
                <h2>${trendMode === 'growth' ? t('Courbe de croissance (poids)') : t('Consommation alimentaire')}</h2>
                <div class="tabs dash-mini-tabs" role="tablist">
                  <button type="button" role="tab" data-sp-ov-trend="growth" aria-selected="${trendMode === 'growth' ? 'true' : 'false'}">${t('Croissance')}</button>
                  <button type="button" role="tab" data-sp-ov-trend="nutrition" aria-selected="${trendMode === 'nutrition' ? 'true' : 'false'}">${t('Alimentation')}</button>
                </div>
              </div>
              <div class="panel-body">
                ${trendMode === 'growth' ? html`
                  <div class="dash-chart-stats">
                    <div class="dash-mini-stat">
                      <span>${t('Poids moyen')}</span>
                      <strong class="num">${avgWeightVal != null ? fmt.num(avgWeightVal, 1) : '—'} <small>${t('kg')}</small></strong>
                    </div>
                    <div class="dash-mini-stat">
                      <span>${t('GMQ moyen')}</span>
                      <strong class="num">${avgGmqVal != null ? fmt.num(avgGmqVal, 0) : '—'} <small>${t('g/j')}</small></strong>
                    </div>
                    <div class="dash-mini-stat">
                      <span>${t('Sujets pesés')}</span>
                      <strong class="num">${fmt.int(weighedCountVal)}</strong>
                    </div>
                  </div>
                  ${ovChartLine({
                    points: weightPts,
                    smooth: true,
                    area: true,
                    markers: weightPts.length <= 12,
                    color: SP_CHART_COLORS.cow,
                    height: 200,
                    xLabels: ovDateLabels(weightPts, 5),
                    yFmt: v => fmt.num(v, 1),
                    avg: avgWeightVal != null ? { value: Number(avgWeightVal), label: `${t('Moy.')} ${fmt.num(avgWeightVal, 1)} ${t('kg')}` } : null,
                    label: t('Courbe de croissance (poids)'),
                    emptyHtml: `<p class="muted" style="margin:0 0 10px">${esc(t('Aucune pesée enregistrée pour tracer la courbe de croissance.'))}</p><button type="button" class="btn small primary" data-go="${modsCfg.growth ? growthRoute : listRoute}">${esc(t(modsCfg.growth ? 'Croissance & GMQ' : 'Liste'))} →</button>`,
                  })}
                ` : html`
                  <div class="dash-chart-stats">
                    <div class="dash-mini-stat">
                      <span>${t('Volume distribué')}</span>
                      <strong class="num">${ovCompactNum(totalFeedKg)} <small>${t('kg')}</small></strong>
                    </div>
                    <div class="dash-mini-stat">
                      <span>${t('Moyenne / jour')}</span>
                      <strong class="num">${fmt.num(avgFeedDay, 1)} <small>${t('kg')}</small></strong>
                    </div>
                    <div class="dash-mini-stat">
                      <span>${t('Coût alim. (DA)')}</span>
                      <strong class="num">${ovCompactNum(s.feed_cost || 0)} <small>${t('DA')}</small></strong>
                    </div>
                  </div>
                  ${ovChartLine({
                    points: feedPts,
                    smooth: true,
                    area: true,
                    markers: feedPts.length <= 12,
                    color: SP_CHART_COLORS.hay,
                    height: 200,
                    xLabels: ovDateLabels(feedPts, 5),
                    yFmt: v => fmt.num(v, 1),
                    avg: avgFeedDay > 0 ? { value: avgFeedDay, label: `${t('Moy.')} ${fmt.num(avgFeedDay, 1)} ${t('kg')}` } : null,
                    label: t('Consommation alimentaire'),
                    emptyHtml: `<p class="muted" style="margin:0 0 10px">${esc(t('Aucune distribution enregistrée pour afficher la courbe.'))}</p><button type="button" class="btn small primary" data-go="${nutritionRoute}">${esc(t('Alimentation'))} →</button>`,
                  })}
                `}
              </div>
              <div class="panel-foot">
                <span class="muted">${trendMode === 'growth' ? t('{n} pesée(s) enregistrée(s)', { n: grWeights.length }) : t('{n} distribution(s) · {k} aliment(s) lié(s)', { n: nutrition.length, k: linkedFeeds.length })}</span>
                <a href="${trendMode === 'growth' ? (modsCfg.growth ? growthRoute : listRoute) : nutritionRoute}" class="dash-aside-link">${trendMode === 'growth' ? t('Voir détail') : t('Alimentation')} →</a>
              </div>
            </div>

            ${ovPanel(t('Flux financiers mensuels'), finMonths.length ? html`
              <div class="dash-chart-stats">
                <div class="dash-mini-stat">
                  <span>${t('Recettes (DA)')}</span>
                  <strong class="num" style="color:var(--green)">${ovCompactNum(finRev)} <small>${t('DA')}</small></strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Dépenses (DA)')}</span>
                  <strong class="num" style="color:var(--red)">${ovCompactNum(finExp)} <small>${t('DA')}</small></strong>
                </div>
                <div class="dash-mini-stat">
                  <span>${t('Solde')}</span>
                  <strong class="num" style="color:${finProfit < 0 ? 'var(--red)' : 'var(--green)'}">${finProfit > 0 ? '+' : ''}${ovCompactNum(finProfit)} <small>${t('DA')}</small></strong>
                </div>
              </div>
              <div class="legend-inline">
                <span><i style="background:${SP_CHART_COLORS.cow}"></i>${t('Recettes (DA)')}</span>
                <span><i style="background:${SP_CHART_COLORS.red}"></i>${t('Dépenses (DA)')}</span>
              </div>
              ${ovChartBars({
                mode: 'grouped',
                items: finMonths.map(m => ({ label: m.month.length >= 7 ? m.month.slice(2) : m.month, values: [m.revenue, m.expenses] })),
                seriesLabels: [t('Recettes (DA)'), t('Dépenses (DA)')],
                colors: [SP_CHART_COLORS.cow, SP_CHART_COLORS.red],
                left: 48,
                height: 196,
                w: 640,
                yFmt: v => ovCompactNum(v),
                valueFmt: v => fmt.int(v) + ' ' + t('DA'),
                label: t('Recettes vs Dépenses'),
              })}
            ` : html`<div class="empty-state muted">
              <b>${t('Aucune donnée financière')}</b>
              <p style="margin:0 0 12px">${t('Enregistrez une production, une ration ou un soin pour afficher l’évolution mensuelle.')}</p>
              <button type="button" class="btn small primary" data-go="${prodRoute}">${t('Revenus & conso.')} →</button>
            </div>`, {
              cls: 'dash-panel',
              aside: html`<a href="${isCows ? '#/costs/cows' : prodRoute}" class="dash-aside-link">${t('Finances')} →</a>`,
              foot: html`<span class="muted">${t('Marge')} : ${fmt.num(finMarginPct, 1)}% (${costSharePct}% ${t('part des charges')})</span>`,
            })}
          </div>

          <div class="dash-grid-split">
            <div class="panel dash-panel">
              <div class="panel-head">
                <h2>${t('Pouls opérationnel & santé')}</h2>
                <a href="${healthRoute}" class="dash-aside-link">${t('Santé')} →</a>
              </div>
              <div class="panel-body">
                <div class="dash-pulse-grid">
                  <button type="button" class="dash-pulse-tile ${overdueTasks.length ? 'is-crit' : (openTasks.length ? 'is-warn' : 'is-ok')}" data-go="${tasksRoute}">
                    <span class="dash-pulse-lbl">${t('Tâches ouvertes')}</span>
                    <strong class="num">${fmt.int(openTasks.length)}</strong>
                    <small>${overdueTasks.length ? t('{n} en retard', { n: overdueTasks.length }) : t('À jour')}</small>
                  </button>
                  <button type="button" class="dash-pulse-tile ${totalWithdrawalsCount ? 'is-crit' : 'is-ok'}" data-go="${healthRoute}">
                    <span class="dash-pulse-lbl">${t('Délais d’attente')}</span>
                    <strong class="num">${fmt.int(totalWithdrawalsCount)}</strong>
                    <small>${t('{n} intervention(s)', { n: health.length })}</small>
                  </button>
                  <button type="button" class="dash-pulse-tile ${lowFeedsCount ? 'is-warn' : 'is-ok'}" data-go="${nutritionRoute}">
                    <span class="dash-pulse-lbl">${t('Aliments liés')}</span>
                    <strong class="num">${fmt.int(linkedFeeds.length)}</strong>
                    <small>${lowFeedsCount ? t('{n} faible(s)', { n: lowFeedsCount }) : t('Stocks conformes')}</small>
                  </button>
                  <button type="button" class="dash-pulse-tile ${iaRepeatCount ? 'is-crit' : 'is-ok'}" data-go="${listRoute}">
                    <span class="dash-pulse-lbl">${t('Sujets / lots actifs')}</span>
                    <strong class="num">${fmt.int(activeAnimals.length)}</strong>
                    <small>${iaRepeatCount ? (iaThreshold === 4 ? t('{n} alerte(s) 4+ IA', { n: iaRepeatCount }) : t('{n} alerte(s) {k}+ IA', { n: iaRepeatCount, k: iaThreshold })) : (inactiveAnimals.length ? t('{n} clôturé(s) / autre(s)', { n: inactiveAnimals.length }) : t('Tout actif'))}</small>
                  </button>
                </div>

                <div class="dash-sev-box">
                  <div class="dash-sev-head">
                    <span>${t('Synthèse de vigilance')}</span>
                    <strong class="num">${fmt.int(vigilanceTotal)}</strong>
                  </div>
                  <div class="dash-sev-bar" aria-label="${t('Synthèse de vigilance')}">
                    ${pulseCritW > 0 ? html`<i class="is-crit" style="width:${pulseCritW}%"></i>` : ''}
                    ${pulseWarnW > 0 ? html`<i class="is-warn" style="width:${pulseWarnW}%"></i>` : ''}
                    ${pulseOkW > 0 ? html`<i class="is-ok" style="width:${pulseOkW}%"></i>` : ''}
                  </div>
                  <div class="dash-sev-legend">
                    <span><i style="background:var(--red)"></i>${t('Critiques')} : <b class="num">${fmt.int(pulseCrit)}</b></span>
                    <span><i style="background:var(--orange)"></i>${t('Attention')} : <b class="num">${fmt.int(pulseWarn)}</b></span>
                    <span><i style="background:var(--green)"></i>${t('Conformes')} : <b class="num">${fmt.int(pulseOk)}</b></span>
                  </div>
                </div>
              </div>
              <div class="panel-foot">
                <span class="muted">${t('Consultez les onglets dédiés pour le détail des relevés')}</span>
                <a href="${listRoute}" class="dash-aside-link">${t('Liste')} →</a>
              </div>
            </div>

            <div class="panel dash-panel">
              <div class="panel-head">
                <h2>${habitats.length ? habTitle : t('Modules & sections de suivi')}</h2>
                <a href="${habitats.length ? habitatsRoute : `#/species/${sp.code}/settings`}" class="dash-aside-link">${habitats.length ? t('Voir tout') : t('Paramètres')} →</a>
              </div>
              <div class="panel-body">
                ${habitats.length ? html`
                  <div class="dash-chart-stats">
                    <div class="dash-mini-stat">
                      <span>${t('Capacité totale')}</span>
                      <strong class="num">${fmt.int(s.total_capacity || 0)}</strong>
                    </div>
                    <div class="dash-mini-stat">
                      <span>${t('Occupés')}</span>
                      <strong class="num">${fmt.int(totalOccupied)}</strong>
                    </div>
                    <div class="dash-mini-stat">
                      <span>${isFish && totalPondVol > 0 ? t('Volume total') : t('Occupation')}</span>
                      <strong class="num">${isFish && totalPondVol > 0 ? fmt.num(totalPondVol, 1) : occPct}<small>${isFish && totalPondVol > 0 ? ' m³' : '%'}</small></strong>
                    </div>
                  </div>
                  <div class="dash-bench-list" style="margin-bottom:${optionalLinks.length ? '16px' : '0'}">
                    ${habitats.slice(0, 4).map(h => {
                      const cap = Number(h.capacity || 0);
                      const occ = Number(h.occupied || 0);
                      const pct = cap > 0 ? Math.min(100, Math.round((occ / cap) * 100)) : (occ > 0 ? 100 : 0);
                      const cls = pct >= 95 ? 'is-bad' : (pct >= 80 ? 'is-warn' : 'is-ok');
                      return html`<div class="dash-bench-item ${cls}">
                        <div class="dash-bench-top">
                          <span class="dash-bench-lbl">${h.code}${h.name ? ` — ${h.name}` : ''}</span>
                          <span class="dash-bench-val num">${fmt.int(occ)}${cap ? html` <small>/ ${fmt.int(cap)}</small>` : ''}</span>
                        </div>
                        <div class="dash-bench-track">
                          <div class="dash-bench-fill" style="width:${pct}%"></div>
                        </div>
                      </div>`;
                    })}
                  </div>
                ` : ''}

                ${optionalLinks.length ? html`
                  <div class="dash-atelier-grid">
                    ${optionalLinks.map(m => html`<button type="button" class="dash-atelier-card" data-go="${m.route}">
                      <div class="dash-atelier-head">
                        <span class="sp-title-ic">${icon(m.icon)}</span>
                        <b>${m.label}</b>
                        <span class="dash-atelier-num num">${m.num}</span>
                      </div>
                      <div class="dash-atelier-meta">
                        <span>${m.meta}</span>
                      </div>
                      <div class="dash-kpi-bar"><i style="width:${Math.max(12, Math.min(100, m.pct || 0))}%;background:var(--conifer-3)"></i></div>
                    </button>`)}
                  </div>
                ` : (!habitats.length ? html`
                  <div class="dash-atelier-grid">
                    <button type="button" class="dash-atelier-card" data-go="${listRoute}">
                      <div class="dash-atelier-head"><span class="sp-title-ic">${icon('tag')}</span><b>${t('Liste')}</b><span class="dash-atelier-num num">${fmt.int(activeAnimals.length)}</span></div>
                      <div class="dash-atelier-meta"><span>${t('Gérer les sujets et lots')}</span></div>
                      <div class="dash-kpi-bar"><i style="width:100%;background:var(--green)"></i></div>
                    </button>
                    <button type="button" class="dash-atelier-card" data-go="${nutritionRoute}">
                      <div class="dash-atelier-head"><span class="sp-title-ic">${icon('ration')}</span><b>${t('Alimentation')}</b><span class="dash-atelier-num num">${fmt.int(linkedFeeds.length)}</span></div>
                      <div class="dash-atelier-meta"><span>${t('Stocks et distributions')}</span></div>
                      <div class="dash-kpi-bar"><i style="width:80%;background:var(--conifer-3)"></i></div>
                    </button>
                    <button type="button" class="dash-atelier-card" data-go="${healthRoute}">
                      <div class="dash-atelier-head"><span class="sp-title-ic">${icon('health')}</span><b>${t('Santé')}</b><span class="dash-atelier-num num">${fmt.int(health.length)}</span></div>
                      <div class="dash-atelier-meta"><span>${t('Suivi sanitaire & soins')}</span></div>
                      <div class="dash-kpi-bar"><i style="width:70%;background:var(--blue)"></i></div>
                    </button>
                    <button type="button" class="dash-atelier-card" data-go="${prodRoute}">
                      <div class="dash-atelier-head"><span class="sp-title-ic">${icon('finance')}</span><b>${t('Revenus & conso.')}</b><span class="dash-atelier-num num">${fmt.int(production.length)}</span></div>
                      <div class="dash-atelier-meta"><span>${t('Productions et ventes')}</span></div>
                      <div class="dash-kpi-bar"><i style="width:70%;background:var(--hay)"></i></div>
                    </button>
                  </div>
                ` : '')}
              </div>
              <div class="panel-foot">
                <span class="muted">${habitats.length > 4 ? t('+{n} autre(s) habitat(s) dans la vue dédiée', { n: habitats.length - 4 }) : t('Accès rapide aux vues détaillées de l’espèce')}</span>
                <a href="${habitats.length ? habitatsRoute : listRoute}" class="dash-aside-link">${t('Ouvrir')} →</a>
              </div>
            </div>
          </div>
        `;
      } else if (tab === 'groups' || tab === 'resting_place' || tab === 'habitats') {
        tabBody = BL.renderGroupsTab ? BL.renderGroupsTab(d) : '';
      } else if (tab === 'genealogy') {
        tabBody = BL.renderGenealogyTab ? BL.renderGenealogyTab(d) : '';
      } else if (tab === 'growth') {
        d._growthAnimalId = P.species._growthAnimalId || '';
        tabBody = BL.renderGrowthTab ? BL.renderGrowthTab(d) : '';
      } else if (tab === 'list') {
        const lf = P.species._listFilter || (P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} });
        if (!lf.custom || typeof lf.custom !== 'object') lf.custom = {};
        const listPenOptions = habitats.map(h => [String(h.id), `${h.code}${h.name ? ' — ' + h.name : ''}`]);
        const habitatLabelMap = Object.fromEntries(listPenOptions);
        const listGroupNames = Array.from(new Set(animals.map(a => String(a.group_name || '').trim()).filter(Boolean))).sort();
        const batchCycles = Array.from(new Set(animals.map(a => String(a.batch_cycle || a.lot || '').trim()).filter(Boolean))).sort();
        const filterAnimals = (rows) => {
          let filtered = typeof PB.filterListRows === 'function' ? PB.filterListRows(rows, lf) : rows;
          if (P.species._activeRuleMemberIds && P.species._activeRuleMemberIds.size) {
            const ids = P.species._activeRuleMemberIds;
            filtered = filtered.filter(a => ids.has(String(a.id)));
          }
          return filtered;
        };

        const useTagIcon = listMeta.use_tag_icon != null ? !!listMeta.use_tag_icon : true;
        const rowPhase = (a) => {
          if (a.phase) return a.phase;
          if (a.ia_pregnant) return 'pregnant';
          if (Number(a.ia_count || 0) > 0) return 'inseminated';
          if (String(a.status || 'active').toLowerCase() !== 'active') return 'dry';
          return 'open';
        };
        const rowRoute = (a) => (a.is_legacy_cattle && a.legacy_kind && a.legacy_id)
          ? `#/animal/${a.legacy_kind}/${a.legacy_id}`
          : `#/animal/${sp.code}/${a.id}`;
        const renderTagCell = (a) => {
          const route = rowRoute(a);
          if (!useTagIcon) {
            return html`<a href="${route}" data-go="${route}"><b>${a.tag_or_batch}</b></a>`;
          }
          const ph = rowPhase(a);
          const lbl = a.tag_or_batch || `#${a.id}`;
          if (typeof PUI.subjectTag === 'function') {
            return PUI.subjectTag({
              number: lbl,
              href: route,
              dataGo: route,
              phase: ph,
              size: 'sm',
              plain: 1,
              tip: `${lbl}${a.name ? ' — ' + a.name : ''}`,
              ariaLabel: `${name} ${lbl}`,
            });
          }
          return GT.tag({ id: a.id, kind: sp.code, kindLabel: name, number: lbl, phase: ph, alerts: [] }, { size: 'sm', plain: 1, attrs: `data-go="${route}"` });
        };

        const activeCustomDims = enabledDims.includes('custom') ? customDims.filter(cd => cd && cd.key) : [];
        const listRowsHtml = (rows) => {
          if (hasStructuredDivisions) {
            const span = 6 + (showPurposeCol ? 1 : 0) + (showStageCol ? 1 : 0) + (showBatchCycleCol ? 1 : 0) + activeCustomDims.length;
            return rows.length ? rows.map(a => {
              const ca = (a.custom_attrs && typeof a.custom_attrs === 'object') ? a.custom_attrs : {};
              const route = rowRoute(a);
              return html`<tr data-go="${route}">
                <td>${renderTagCell(a)}</td>
                <td>${a.name || '—'}</td>
                ${showPurposeCol ? html`<td>${a.production_purpose ? t(purposeMap[a.production_purpose] || a.production_purpose) : '—'}</td>` : ''}
                ${showStageCol ? html`<td>${a.age_stage ? t(stageMap[a.age_stage] || a.age_stage) : '—'}</td>` : ''}
                ${showBatchCycleCol ? html`<td>${a.batch_cycle || a.lot || '—'}</td>` : ''}
                ${activeCustomDims.map(cd => html`<td>${ca[cd.key] || '—'}</td>`)}
                <td>${a.habitat_label || '—'}</td>
                <td>${a.birth_or_stock_date ? fmt.date(a.birth_or_stock_date) : '—'}</td>
                <td class="n">${fmt.int(a.count || 0)}</td>
                <td>${statusPill(a.status)}${a.ia_alert_repeat ? html` <span class="pill red" title="${esc(iaThreshold === 4 ? t('4+ IA sans gestation : véto ou changer la paillette') : t('{k}+ IA sans gestation : véto ou changer la paillette', { k: iaThreshold }))}">${t('{n} IA · véto / paillette', { n: a.ia_count || iaThreshold })}</span>` : ''}</td>
                <td class="n">${renderSubjectAction(a, true)}</td>
              </tr>`;
            }).map(x => x.s).join('') : html`<tr class="static"><td colspan="${span}">${GT.empty(t(listLabels.org_empty_title), t(listLabels.org_empty_text))}</td></tr>`.s;
          }
          return rows.length ? rows.map(a => html`<tr data-go="${rowRoute(a)}">
            <td>${renderTagCell(a)}</td>
            <td>${a.name || '—'}</td>
            <td>${a.breed || '—'}</td>
            <td>${a.sex ? (sexMap[a.sex] || t(a.sex)) : '—'}</td>
            <td>${a.group_name || (a.lot ? t(SHEEP_LOT_LABELS[a.lot] || a.lot) : '—')}</td>
            <td>${ageLabel(a.birth_or_stock_date)}</td>
            <td>${a.habitat_label || '—'}</td>
            <td class="n">${fmt.int(a.count || 1)}</td>
            <td class="n">${a.avg_weight_kg != null ? fmt.num(a.avg_weight_kg, 1) : '—'}</td>
            <td>${statusPill(a.status)}${a.ia_alert_repeat ? html` <span class="pill red" title="${esc(iaThreshold === 4 ? t('4+ IA sans gestation : véto ou changer la paillette') : t('{k}+ IA sans gestation : véto ou changer la paillette', { k: iaThreshold }))}">${t('{n} IA · véto / paillette', { n: a.ia_count || iaThreshold })}</span>` : ''}</td>
            <td class="n">${renderSubjectAction(a)}</td>
          </tr>`).map(x => x.s).join('') : html`<tr class="static"><td colspan="11">${GT.empty(t(listLabels.empty_title), t(listLabels.empty_text))}</td></tr>`.s;
        };
        const visibleAnimals = filterAnimals(animals);
        P.species._listRedraw = () => {
          const filtered = filterAnimals(animals);
          const tb = $('[data-list-tbody]');
          if (tb) tb.innerHTML = listRowsHtml(filtered);
          const cntEl = $('[data-list-count]');
          if (cntEl) cntEl.textContent = t('{n} lot(s) ou sujet(s) affiché(s)', { n: filtered.length });
        };

        const tableTitleKey = displayMode === 'groups'
          ? (listLabels.groups_list_title || listLabels.org_list_title)
          : (hasStructuredDivisions ? listLabels.org_list_title : listLabels.list_title);
        const tableSectionHtml = GT.section(t(tableTitleKey, { name }), html`
          <div class="toolbar" style="margin-bottom:8px">
            <input class="field-in in-md" type="search" data-list-q placeholder="${t('Rechercher (lot, nom, race…)')}" value="${esc(lf.q)}">
            <select class="field-in in-sm" data-list-status>
              <option value="all" ${lf.status === 'all' ? raw('selected') : ''}>${t('Tous statuts')}</option>
              <option value="active" ${lf.status === 'active' ? raw('selected') : ''}>${t('Actif')}</option>
              <option value="closed" ${lf.status === 'closed' ? raw('selected') : ''}>${t('Clôturé')}</option>
              <option value="sold" ${lf.status === 'sold' ? raw('selected') : ''}>${t('Vendu')}</option>
              <option value="sick" ${lf.status === 'sick' ? raw('selected') : ''}>${t('Malade')}</option>
              <option value="deceased" ${lf.status === 'deceased' || lf.status === 'dead' ? raw('selected') : ''}>${t('Décédé')}</option>
            </select>
            ${hasStructuredDivisions ? html`
              ${showPurposeCol && purposeOpts.length ? html`<select class="field-in in-sm" data-list-purpose>
                <option value="">${t(listLabels.purpose_filter_all)}</option>
                ${purposeOpts.map(it => html`<option value="${esc(it.key)}" ${lf.purpose === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
              </select>` : ''}
              ${showStageCol && stageOpts.length ? html`<select class="field-in in-sm" data-list-stage>
                <option value="">${t(listLabels.stage_filter_all)}</option>
                ${stageOpts.map(it => html`<option value="${esc(it.key)}" ${lf.stage === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
              </select>` : ''}
              ${enabledDims.includes('sex') ? html`<select class="field-in in-sm" data-list-sex>
                <option value="">${t('Tous sexes')}</option>
                ${sexOpts.map(it => html`<option value="${esc(it.key)}" ${lf.sex === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
              </select>` : ''}
              ${showBatchCycleCol && batchCycles.length ? html`<select class="field-in in-sm" data-list-batch-cycle>
                <option value="">${t('Tous cycles')}</option>
                ${batchCycles.map(bc => html`<option value="${esc(bc)}" ${lf.batch_cycle === bc ? raw('selected') : ''}>${esc(bc)}</option>`)}
              </select>` : ''}
              ${activeCustomDims.map(cd => {
                const cOpts = Array.isArray(cd.options) ? cd.options : [];
                if (!cOpts.length) return '';
                const curV = (lf.custom && lf.custom[cd.key]) || '';
                return html`<select class="field-in in-sm" data-list-custom="${esc(cd.key)}">
                  <option value="">${esc(optLabel(cd))}</option>
                  ${cOpts.map(co => html`<option value="${esc(co.key || co.label_fr)}" ${curV === (co.key || co.label_fr) ? raw('selected') : ''}>${esc(optLabel(co))}</option>`)}
                </select>`;
              })}
            ` : html`
              <select class="field-in in-sm" data-list-sex>
                <option value="">${t('Tous sexes')}</option>
                ${sexOpts.map(it => html`<option value="${esc(it.key)}" ${lf.sex === it.key ? raw('selected') : ''}>${esc(optLabel(it))}</option>`)}
              </select>
            `}
            <select class="field-in in-sm" data-list-pen>
              <option value="">${t('Tous les habitats')}</option>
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
            <button type="button" class="btn primary" data-add-animal>${icon('plus')}${hasStructuredDivisions ? t(listLabels.org_add_item) : t(listLabels.add_item)}</button>
          </div>
          <div class="table-wrap"><table class="t">
            ${hasStructuredDivisions
              ? html`<thead><tr><th>${t(listLabels.org_tag_column || listLabels.tag_column)}</th><th>${t('Nom')}</th>${showPurposeCol ? html`<th>${t(listLabels.purpose_column)}</th>` : ''}${showStageCol ? html`<th>${t(listLabels.stage_column)}</th>` : ''}${showBatchCycleCol ? html`<th>${t(listLabels.batch_cycle_column || 'Lot / Cycle')}</th>` : ''}${activeCustomDims.map(cd => html`<th>${esc(optLabel(cd))}</th>`)}<th>${habTitle}</th><th>${t(listLabels.org_date_column)}</th><th class="n">${t('Effectif')}</th><th>${t('Statut')}</th><th></th></tr></thead>`
              : html`<thead><tr><th>${t(listLabels.tag_column)}</th><th>${t('Nom')}</th><th>${t(listLabels.breed_column)}</th><th>${t('Sexe')}</th><th>${t('Groupe / Lot')}</th><th>${t(listLabels.date_column)}</th><th>${habTitle}</th><th class="n">${t('Effectif')}</th><th class="n">${t('Poids moyen (kg)')}</th><th>${t('Statut')}</th><th></th></tr></thead>`}
            <tbody data-list-tbody>${raw(listRowsHtml(visibleAnimals))}</tbody>
          </table></div>
        `);

        let groupSectionHtml = '';
        if (showGroupView && typeof PUI.groupPartitionView === 'function') {
          const dimLabelsMap = { purpose: purposeMap, age_stage: stageMap, sex: sexMap };
          const serverPartitions = d.groups_summary && d.groups_summary.partitions;
          const partData = (serverPartitions && serverPartitions.grouping_mode === groupingMode)
            ? serverPartitions
            : (typeof PB.partitionListByGroups === 'function'
              ? PB.partitionListByGroups(animals, groupsCfg, {
                groups: (d.groups_summary && d.groups_summary.groups) || [],
                dimensionLabels: dimLabelsMap,
                habitatLabels: habitatLabelMap,
              })
              : { grouping_mode: groupingMode, buckets: [] });
          P.species._lastPartitions = partData;
          const buckets = Array.isArray(partData.buckets) ? partData.buckets : [];
          const dimMetaByKey = Object.fromEntries((groupsMeta.dimension_catalog || []).map(x => [x.key, optLabel(x)]));
          const partModeLbl = groupingMode === 'conditional'
            ? t('Répartition conditionnelle')
            : (groupingMode === 'unconditional' ? t('Groupes simples') : t('Sans groupement'));
          const gvBody = PUI.groupPartitionView({
            buckets,
            groupingMode,
            modeLabel: partModeLbl,
            activeBucketId: P.species._activeGroupBucketId || '',
            unit: sp.unit_label || t('têtes'),
            batchLabel: t('lot(s)'),
            summaryText: t('{n} groupe(s) · cliquez sur une carte pour filtrer la liste', { n: buckets.length }),
            emptyTitle: groupingMode === 'unconditional' ? t('Aucun groupe simple actif') : t('Aucune partition disponible'),
            emptyText: groupingMode === 'unconditional'
              ? t('Créez un groupe ou renseignez le champ Groupe sur un sujet/lot.')
              : t('Ajoutez des lots ou activez des critères de répartition dans Paramètres.'),
            clearLabel: t('Tout afficher'),
            createLabel: t('Nouveau groupe'),
            settingsRoute: `species/${sp.code}/settings`,
            settingsLabel: t('Critères & groupes'),
            criteriaFormatter: (item) => {
              if (item.dimension === 'group') return [item.kind === 'unconditional' ? t('Manuel') : t('Règle')];
              if (item.custom_key) {
                const cDim = customDims.find(x => x.key === item.custom_key);
                return [cDim ? optLabel(cDim) : item.custom_key];
              }
              return [dimMetaByKey[item.dimension] || item.dimension];
            },
          });
          groupSectionHtml = GT.section(t('Groupes & répartition'), gvBody);
        }

        if (displayMode === 'number') {
          const unitLbl = sp.unit_label || t('têtes');
          const activeTotal = Number(
            s.total_count != null
              ? s.total_count
              : animals.filter(a => a.status === 'active').reduce((acc, a) => acc + Number(a.count || 0), 0)
          );
          const headcountBody = (typeof PUI.headcountCard === 'function')
            ? PUI.headcountCard({
              label: t('Effectif actif actuel'),
              formattedCount: fmt.int(activeTotal),
              count: activeTotal,
              unit: unitLbl,
              note: (!hasStructuredDivisions && groupingMode === 'none' && animals.length > 0)
                ? t('{n} lot(s) enregistré(s) — toutes les données existantes sont conservées.', { n: animals.length })
                : '',
              deltas: [-10, -1, 1, 10],
              displayAttr: 'data-hc-display',
              deltaAttr: 'data-hc-delta',
              inputAttr: 'data-hc-input',
              inputValue: activeTotal,
              inputLabel: t('Nouvel effectif'),
              applyAttr: 'data-hc-apply',
              applyLabel: t('Mettre à jour'),
              settingsRoute: `species/${sp.code}/settings`,
              settingsLabel: t('Mode d’affichage'),
            })
            : '';
          const headcountCard = GT.section(t('{name} — effectif', { name }), headcountBody);
          tabBody = (hasStructuredDivisions || showGroupView)
            ? html`${headcountCard}${groupSectionHtml}${tableSectionHtml}`
            : headcountCard;
        } else {
          tabBody = showGroupView ? html`${groupSectionHtml}${tableSectionHtml}` : tableSectionHtml;
        }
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
          ? production.filter(p => (p.metric_key && p.metric_key === prodKey) || labelsToMatch.includes(p.metric_type))
          : production;
        /* Libellé d'un relevé dans la langue active, y compris pour les clés
         * brutes renvoyées par le serveur (« live_production », anciens
         * libellés français…) : catalogue → type_prefs → types personnalisés
         * → t(clé) en dernier recours. */
        const metricLabel = (mt, mk) => {
          const key = String(mk == null || mk === '' ? (mt == null ? '' : mt) : mk);
          const lblFallback = String(mt == null ? '' : mt);
          const pt = catalog.find(x => x.key === key || x.name_fr === lblFallback || x.name_ar === lblFallback);
          const ct = (prodViewCfg.custom_types || []).find(x => x.key === key || x.label_fr === lblFallback || x.label_ar === lblFallback);
          const pf = typePrefs[pt ? pt.key : key] || {};
          if (I18N.lang === 'ar') {
            return pf.label_ar || (ct && ct.label_ar) || (pt && pt.name_ar) || t(lblFallback || key);
          }
          return pf.label_fr || (ct && ct.label_fr) || (pt && pt.name_fr) || t(lblFallback || key);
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
            const hay = [p.notes, p.quality_notes, p.lot_or_batch, p.metric_type, p.metric_key,
              metricLabel(p.metric_type, p.metric_key)].join(' ').toLowerCase();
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
              ${!prodKey ? html`<td><b>${metricLabel(p.metric_type, p.metric_key)}</b></td>` : ''}
              <td>${p.pen_id ? habLabel(p.pen_id) : '—'}</td>
              <td>${p.lot_or_batch ? p.lot_or_batch : (p.head_count ? t('{n} têtes', { n: p.head_count }) : '—')}</td>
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
          ${prodLinks.length ? html`<div class="toolbar" style="margin-bottom:10px">
            <button type="button" class="btn small ${!prodKey ? 'primary' : ''}" data-go="#/species/${sp.code}/production">${t('Tous')}</button>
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
            <tbody data-prod-tbody>${raw(prodRowsHtml(visibleProduction))}</tbody>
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
          <dl class="kpi-strip five">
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

      const addHabLbl = t(listMeta.add_habitat_label || listMeta.habitat_singular || 'Enclos');
      return html`
        ${GT.head(html`<span class="sp-title-ic">${icon(sp.icon || 'paw')}</span> ${name}`,
          isCows ? t('Configuration complète des vaches : reproduction, alertes, production, rations et règles par phase.') : (isFish ? t('Suivi aquacole complet : lots, bassins, qualité de l’eau, alimentation, santé, production et paramètres.') : t('Suivi multi-espèces : sujets/lots, enclos, stock des aliments, santé, production et paramètres.')),
          isCows ? '' : html`${(tab === 'list' && displayMode === 'number' && !hasStructuredDivisions) ? '' : html`<button type="button" class="btn primary" data-add-animal>${icon('plus')}${hasStructuredDivisions ? t(listLabels.org_add_item) : t(listLabels.head_add_item)}</button>`}<button type="button" class="btn" data-add-habitat>${icon('plus')}${addHabLbl}</button>`)}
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
      const listMeta = resolveUiListMeta(sp, ss);
      const groupsMeta = resolveGroupsMeta(sp, ss);
      const listLabels = listMeta.labels || {};
      const activeGroupsCfg = resolveGroupsConfig(ss.groups_config, groupsMeta);
      const { purposeOpts, stageOpts, sexOpts, customDims, optLabel } = buildDivisionHelpers(listMeta, activeGroupsCfg);

      const openAnimalModal = (existing) => {
        if (existing && existing.is_legacy_cattle && existing.legacy_kind && existing.legacy_id) {
          location.hash = `#/animal/${existing.legacy_kind}/${existing.legacy_id}`;
          return;
        }
        const listCfg = resolveListConfig(ss.list_config, listMeta);
        const groupingMode = activeGroupsCfg.grouping_mode || 'none';
        const enabledDims = Array.isArray(activeGroupsCfg.enabled_dimensions) ? activeGroupsCfg.enabled_dimensions : [];
        const orgEnabled = !!(listCfg.poultry_organization || groupingMode === 'conditional');
        const showDivisionFields = orgEnabled || !!(existing && (existing.production_purpose || existing.age_stage || existing.batch_cycle));
        const exAttrs = (existing && existing.custom_attrs && typeof existing.custom_attrs === 'object') ? existing.custom_attrs : {};
        const cur = existing ? Object.assign({}, existing, {
          pen_id: existing.pen_id == null ? '' : String(existing.pen_id),
          dam_id: existing.dam_id == null ? '' : String(existing.dam_id),
          sire_id: existing.sire_id == null ? '' : String(existing.sire_id),
          status: String(existing.status || 'active').toLowerCase() === 'dead' ? 'deceased' : (existing.status || 'active'),
          production_purpose: existing.production_purpose || '',
          age_stage: existing.age_stage || '',
          batch_cycle: existing.batch_cycle || '',
        }) : { count: 1, status: 'active', sex: listMeta.default_sex || '', pen_id: '', dam_id: '', sire_id: '', production_purpose: '', age_stage: '', batch_cycle: '' };
        customDims.forEach(cd => {
          if (cd && cd.key) cur[`ca_${cd.key}`] = exAttrs[cd.key] || '';
        });
        const habFieldLabel = t(listMeta.habitat_singular || 'Enclos');
        const fields = [
          { name: 'tag_or_batch', label: t(listLabels.tag_field), required: true },
          { name: 'name', label: t(listLabels.name_field) },
          { name: 'breed', label: t(listLabels.breed_field) },
        ];
        if (showDivisionFields) {
          if (enabledDims.length === 0 || enabledDims.includes('purpose') || (existing && existing.production_purpose)) {
            fields.push(purposeOpts.length
              ? { name: 'production_purpose', type: 'choice', label: t(listLabels.purpose_field), choices: [{ value: '', label: '—' }].concat(purposeOpts.map(it => ({ value: it.key, label: optLabel(it) }))) }
              : { name: 'production_purpose', label: t(listLabels.purpose_field) });
          }
          if (enabledDims.length === 0 || enabledDims.includes('age_stage') || (existing && existing.age_stage)) {
            fields.push(stageOpts.length
              ? { name: 'age_stage', type: 'choice', label: t(listLabels.stage_field), choices: [{ value: '', label: '—' }].concat(stageOpts.map(it => ({ value: it.key, label: optLabel(it) }))) }
              : { name: 'age_stage', label: t(listLabels.stage_field) });
          }
          if (enabledDims.includes('batch_cycle') || (existing && existing.batch_cycle)) {
            fields.push({ name: 'batch_cycle', label: t(listLabels.batch_cycle_field || 'Code bande / Cycle') });
          }
        }
        customDims.forEach(cd => {
          if (!cd || !cd.key) return;
          const showCustom = enabledDims.includes('custom') || !!exAttrs[cd.key];
          if (!showCustom) return;
          const cOpts = Array.isArray(cd.options) ? cd.options : [];
          fields.push(cOpts.length
            ? { name: `ca_${cd.key}`, type: 'choice', label: optLabel(cd), choices: [{ value: '', label: '—' }].concat(cOpts.map(co => ({ value: co.key || co.label_fr, label: optLabel(co) }))) }
            : { name: `ca_${cd.key}`, label: optLabel(cd) });
        });
        fields.push(
          { name: 'sex', type: 'choice', label: t('Sexe'), choices: [{ value: '', label: '—' }].concat(sexOpts.map(it => ({ value: it.key, label: optLabel(it) }))) },
          { name: 'birth_or_stock_date', type: 'date', label: t(listLabels.date_field) },
          { name: 'count', type: 'number', step: '1', label: t('Effectif'), required: true },
          { name: 'avg_weight_kg', type: 'number', step: '0.1', label: t('Poids moyen (kg)') },
          { name: 'pen_id', type: 'choice', label: habFieldLabel, choices: [{ value: '', label: '—' }].concat(habitats.map(h => ({ value: String(h.id), label: `${h.code}${h.name ? ' — ' + h.name : ''}` }))) },
          { name: 'status', type: 'choice', label: t('Statut'), choices: [{ value: 'active', label: t('Actif') }, { value: 'closed', label: t('Clôturé') }, { value: 'sold', label: t('Vendu') }, { value: 'sick', label: t('Malade') }, { value: 'deceased', label: t('Décédé') }] },
          { name: 'color', label: t('Couleur') },
          { name: 'notes', type: 'textarea', label: t('Notes') },
        );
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
        if (hasSheepProgram || (mods.growth && !listMeta.suppress_individual_growth)) {
          fields.push(
            { name: 'bw_kg', type: 'number', step: '0.1', label: t('Poids naissance (kg)') },
            { name: 'w30_kg', type: 'number', step: '0.1', label: t('Poids 30 j (kg)') },
            { name: 'w90_kg', type: 'number', step: '0.1', label: t('Poids 90 j (kg)') },
            { name: 'milk_yield', type: 'number', step: '0.1', label: t('Lait de la mère / production (kg/j)') },
          );
        }
        const availGroups = (d.groups_summary && d.groups_summary.groups) || (d.groupsEval && d.groupsEval.groups) || [];
        if (mods.groups || groupingMode === 'unconditional' || groupingMode === 'conditional') {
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
          onSubmit: v => {
            const clean = Object.assign({}, v);
            const customAttrs = Object.assign({}, exAttrs);
            customDims.forEach(cd => {
              if (!cd || !cd.key) return;
              const fk = `ca_${cd.key}`;
              if (Object.prototype.hasOwnProperty.call(clean, fk)) {
                const cv = String(clean[fk] || '').trim();
                if (cv) customAttrs[cd.key] = cv;
                else delete customAttrs[cd.key];
                delete clean[fk];
              }
            });
            return call('save_species_animal', {
              ...clean,
              custom_attrs: customAttrs,
              id: existing ? existing.id : undefined,
              animal_type_code: sp.code,
            });
          },
          done: t('Enregistrement sauvegardé.'),
        });
      };

      const openHabitatModal = (existing) => {
        const defaultShape = isFish ? 'circle_oval' : (sp.default_shape || 'rectangle');
        const cur = existing || {
          habitat_type: isFish ? 'pond' : (sp.habitat_type || 'pen'),
          shape: defaultShape,
          status: 'available',
          capacity: 20,
        };
        const fields = [
          { name: 'code', label: t('Code'), required: true },
          { name: 'name', label: t('Nom') },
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
            shape: (existing && existing.shape) || defaultShape,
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
        const resolveMetricSpec = (valStr) => {
          const vStr = String(valStr || '').trim();
          const pt = catalog.find(x => x.key !== 'other' && (
            x.name_fr === vStr || x.name_ar === vStr || x.key === vStr
            || (typePrefs[x.key] && (typePrefs[x.key].label_fr === vStr || typePrefs[x.key].label_ar === vStr))
          )) || null;
          const ct = !pt ? (customList.find(x => x.label_fr === vStr || x.label_ar === vStr || x.key === vStr) || null) : null;
          return { pt, ct, key: pt ? pt.key : (ct ? ct.key : '') };
        };
        const initSpec = resolveMetricSpec(src.metric_type || defType);
        const pref = typePrefs[fixedKey || (initSpec.pt && initSpec.pt.key) || ''] || {};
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
        const initValues = {
          log_date: src.log_date || GT.today(),
          metric_type: src.metric_type || defType,
          pen_id: src.pen_id == null ? '' : String(src.pen_id),
          disposition: src.disposition || 'sold',
          lot_or_batch: src.lot_or_batch || '',
          quantity: src.quantity == null ? '' : src.quantity,
          unit: src.unit || pref.unit || (matchedCt && matchedCt.unit) || (matchedPt && (matchedPt.default_unit || matchedPt.unit)) || 'kg',
          unit_price: isEdit ? (src.unit_price == null ? '' : src.unit_price) : (src.unit_price == null ? defPrice : src.unit_price),
          head_count: src.head_count == null ? '' : src.head_count,
          quality_notes: isEdit ? (src.quality_notes || '') : (src.quality_notes || defQuality),
          revenue_amount: src.revenue_amount == null ? '' : src.revenue_amount,
          revenue_pinned: isEdit
            ? (src.revenue_pinned != null
              ? !!Number(src.revenue_pinned)
              : (src.revenue_amount != null && !(Number(src.unit_price || 0) > 0)))
            : false,
          calculation_method: src.calculation_method || defMethod,
          unit_weight: isEdit ? (src.unit_weight == null ? '' : src.unit_weight) : (src.unit_weight == null ? defUnitWeight : src.unit_weight),
          notes: src.notes || '',
        };
        const syncLiveRevenue = (name, val, ctx) => {
          if (!ctx || typeof ctx.collect !== 'function' || typeof ctx.setValue !== 'function') return;
          if (name === 'revenue_amount') {
            const hasManual = String(val == null ? '' : val).trim() !== '';
            ctx.setValue('revenue_pinned', hasManual ? '1' : '0');
            if (!hasManual && typeof PB.computeProductionCalculation === 'function') {
              const cur = ctx.collect();
              const res = PB.computeProductionCalculation(Object.assign({}, cur, { revenue_pinned: false }));
              if (res && res.valid && res.formulaRevenue > 0) ctx.setValue('revenue_amount', res.formulaRevenue);
            }
            return;
          }
          if (name === 'revenue_pinned') {
            if (!isCheckedVal(val) && typeof PB.computeProductionCalculation === 'function') {
              const cur = ctx.collect();
              const res = PB.computeProductionCalculation(Object.assign({}, cur, { revenue_pinned: false }));
              if (res && res.valid) ctx.setValue('revenue_amount', res.formulaRevenue > 0 ? res.formulaRevenue : '');
            }
            return;
          }
          if (['quantity', 'unit_price', 'unit_weight', 'head_count', 'calculation_method', 'disposition'].includes(name)) {
            const cur = ctx.collect();
            if (!isCheckedVal(cur.revenue_pinned) && typeof PB.computeProductionCalculation === 'function') {
              const res = PB.computeProductionCalculation(Object.assign({}, cur, { revenue_pinned: false }));
              if (res && res.valid) {
                ctx.setValue('revenue_amount', res.formulaRevenue > 0 ? res.formulaRevenue : (cur.disposition !== 'sold' ? 0 : ''));
              }
            }
          }
        };
        GT.form({
          title: isEdit ? t('Modifier la production') : t('Nouveau relevé de production'),
          wide: true,
          values: initValues,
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
            { name: 'revenue_pinned', type: 'checkbox', label: t('Recette manuelle'), checkboxLabel: t('Figer le montant saisi (ne pas recalculer)') },
            { name: 'notes', type: 'textarea', label: t('Notes') },
          ],
          onFieldInput: (name, val, ctx) => {
            syncLiveRevenue(name, val, ctx);
          },
          onFieldChange: (name, val, ctx) => {
            if (!isEdit && name === 'metric_type') {
              const spec = resolveMetricSpec(val);
              const pt = spec.pt;
              const ct = spec.ct;
              const pf = pt ? (typePrefs[pt.key] || {}) : {};
              ctx.setValue('unit', pf.unit || (ct && ct.unit) || (pt && (pt.default_unit || pt.unit)) || 'kg');
              ctx.setValue('unit_weight', pf.unit_weight != null ? pf.unit_weight : (ct && ct.unit_weight != null ? ct.unit_weight : ''));
              ctx.setValue('unit_price', pf.default_price != null ? pf.default_price : (ct && ct.default_price != null ? ct.default_price : ''));
              ctx.setValue('calculation_method', pf.calculation_method || (ct && ct.calculation_method) || (pt && pt.default_method) || 'manual');
              ctx.setValue('quality_notes', pf.quality_standard || (ct && ct.quality_standard) || '');
              syncLiveRevenue('unit_price', '', ctx);
              return;
            }
            syncLiveRevenue(name, val, ctx);
          },
          preview: v => (BL.computeProductionPreviewHtml ? BL.computeProductionPreviewHtml(v, calcMethods) : ''),
          onSubmit: v => {
            const spec = resolveMetricSpec(v.metric_type);
            const payload = {
              ...v,
              metric_key: spec.key || src.metric_key || undefined,
              revenue_pinned: isCheckedVal(v.revenue_pinned),
              animal_type_code: sp.code,
            };
            if (isEdit) payload.id = src.id;
            return call('save_species_production', payload);
          },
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
        const animals = (d.animals || []).filter(a => a.status !== 'sold' && a.status !== 'dead' && a.status !== 'deceased');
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
        /* Mode d'affichage de la liste & configuration des groupes personnalisables. */
        if (!isCows && P.species._listConfigDraft) {
          payload.list_config = Object.assign({}, P.species._listConfigDraft);
        }
        if (!isCows && P.species._groupsConfigDraft) {
          payload.groups_config = cloneObj(P.species._groupsConfigDraft);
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
      const ensureListFilter = () => {
        if (!P.species._listFilter) P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
        if (!P.species._listFilter.custom || typeof P.species._listFilter.custom !== 'object') P.species._listFilter.custom = {};
        return P.species._listFilter;
      };
      const onListFilter = (el, key) => {
        if (!el) return;
        const ev = el.tagName === 'SELECT' ? 'onchange' : 'oninput';
        el[ev] = () => {
          const f = ensureListFilter();
          f[key] = el.value;
          P.species._activeGroupBucketId = '';
          P.species._activeRuleMemberIds = null;
          if (P.species._listRedraw) P.species._listRedraw();
        };
      };
      onListFilter($('[data-list-q]', root), 'q');
      onListFilter($('[data-list-status]', root), 'status');
      onListFilter($('[data-list-sex]', root), 'sex');
      onListFilter($('[data-list-pen]', root), 'pen');
      onListFilter($('[data-list-group]', root), 'group');
      onListFilter($('[data-list-purpose]', root), 'purpose');
      onListFilter($('[data-list-stage]', root), 'stage');
      onListFilter($('[data-list-batch-cycle]', root), 'batch_cycle');
      $$('[data-list-custom]', root).forEach(el => {
        el.onchange = () => {
          const f = ensureListFilter();
          f.custom[el.dataset.listCustom] = el.value;
          P.species._activeGroupBucketId = '';
          P.species._activeRuleMemberIds = null;
          if (P.species._listRedraw) P.species._listRedraw();
        };
      });
      const listReset = $('[data-list-reset]', root);
      if (listReset) listReset.onclick = () => {
        P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
        P.species._activeGroupBucketId = '';
        P.species._activeRuleMemberIds = null;
        GT.rerender();
      };
      $$('[data-group-filter]', root).forEach(card => {
        card.onclick = () => {
          const bid = card.dataset.groupFilter || '';
          const dim = card.dataset.groupDim || '';
          const val = card.dataset.groupVal || '';
          const cKey = card.dataset.groupCustomKey || '';
          if (P.species._activeGroupBucketId === bid) {
            P.species._activeGroupBucketId = '';
            P.species._activeRuleMemberIds = null;
            P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
            GT.rerender();
            return;
          }
          const f = { q: '', status: 'active', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
          P.species._activeRuleMemberIds = null;
          if (bid.startsWith('rule:')) {
            const parts = (P.species._lastPartitions && P.species._lastPartitions.buckets) || [];
            const found = parts.find(b => String(b.id) === bid);
            if (found && Array.isArray(found.members)) {
              P.species._activeRuleMemberIds = new Set(found.members.map(m => String(m.id)));
            } else if (val) {
              f.group = val;
            }
          } else if (dim === 'group') f.group = val;
          else if (dim === 'purpose') f.purpose = val;
          else if (dim === 'age_stage') f.stage = val;
          else if (dim === 'sex') f.sex = val;
          else if (dim === 'housing') f.pen = val;
          else if (dim === 'batch_cycle') f.batch_cycle = val;
          else if (cKey) f.custom[cKey] = val;
          P.species._listFilter = f;
          P.species._activeGroupBucketId = bid;
          GT.rerender();
        };
      });
      const clearGrpBtn = $('[data-group-clear]', root);
      if (clearGrpBtn) clearGrpBtn.onclick = () => {
        P.species._activeGroupBucketId = '';
        P.species._activeRuleMemberIds = null;
        P.species._listFilter = { q: '', status: 'all', sex: '', pen: '', group: '', purpose: '', stage: '', batch_cycle: '', custom: {} };
        GT.rerender();
      };
      const createGrpBtn = $('[data-group-create]', root);
      if (createGrpBtn) createGrpBtn.onclick = () => {
        if (BL.openGroupModal) BL.openGroupModal(d, null);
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
        const ensureGroupsDraft = () => {
          if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
          const gc = P.species._groupsConfigDraft;
          if (!Array.isArray(gc.enabled_dimensions)) gc.enabled_dimensions = [];
          if (!Array.isArray(gc.custom_dimensions)) gc.custom_dimensions = [];
          if (!gc.dimension_options || typeof gc.dimension_options !== 'object') gc.dimension_options = {};
          return gc;
        };
        const listModeEl = e.target.closest('[data-sp-list-mode]');
        if (listModeEl && P.species._listConfigDraft) {
          if (e.type !== 'change') return;
          const nextMode = listModeEl.value === 'number' ? 'number' : (listModeEl.value === 'groups' ? 'groups' : 'table');
          if (P.species._listConfigDraft.display_mode === nextMode && ss.list_config && ss.list_config.display_mode === nextMode) return;
          P.species._listConfigDraft.display_mode = nextMode;
          const gc = ensureGroupsDraft();
          if (nextMode === 'groups' && gc.grouping_mode === 'none') {
            gc.grouping_mode = gc.enabled_dimensions.length ? 'conditional' : 'unconditional';
            P.species._listConfigDraft.poultry_organization = true;
          }
          ss.list_config = Object.assign({}, P.species._listConfigDraft);
          ss.groups_config = cloneObj(gc);
          call('save_species_settings', sp.code, {
            list_config: Object.assign({}, P.species._listConfigDraft),
            groups_config: cloneObj(gc),
          })
            .then(() => { GT.toast(t('Mode d’affichage enregistré.')); GT.rerender(); })
            .catch(err => { GT.toast(err.message, { error: true }); });
          return;
        }
        const poultryOrgEl = e.target.closest('[data-sp-poultry-org]');
        if (poultryOrgEl && P.species._listConfigDraft) {
          if (e.type !== 'change') return;
          const nextOrg = !!poultryOrgEl.checked;
          if (P.species._listConfigDraft.poultry_organization === nextOrg && ss.list_config && !!ss.list_config.poultry_organization === nextOrg) return;
          P.species._listConfigDraft.poultry_organization = nextOrg;
          const gc = ensureGroupsDraft();
          if (nextOrg && gc.grouping_mode === 'none') {
            if (!gc.enabled_dimensions.length && groupsMeta.default_groups_config && Array.isArray(groupsMeta.default_groups_config.enabled_dimensions)) {
              gc.enabled_dimensions = groupsMeta.default_groups_config.enabled_dimensions.slice();
            }
            gc.grouping_mode = gc.enabled_dimensions.length ? 'conditional' : 'unconditional';
          } else if (!nextOrg) {
            gc.grouping_mode = 'none';
          }
          ss.list_config = Object.assign({}, P.species._listConfigDraft);
          ss.groups_config = cloneObj(gc);
          call('save_species_settings', sp.code, {
            list_config: Object.assign({}, P.species._listConfigDraft),
            groups_config: cloneObj(gc),
          })
            .then(() => { GT.toast(t(listLabels.org_toast || 'Option d’organisation enregistrée.')); GT.rerender(); })
            .catch(err => { GT.toast(err.message, { error: true }); });
          return;
        }
        const gcModeEl = e.target.closest('[data-gc-mode]');
        if (gcModeEl) {
          if (e.type !== 'change') return;
          const gc = ensureGroupsDraft();
          const nextGMode = ['none', 'unconditional', 'conditional'].includes(gcModeEl.value) ? gcModeEl.value : 'none';
          gc.grouping_mode = nextGMode;
          gc.scale_preset = '';
          if (nextGMode === 'conditional' && !gc.enabled_dimensions.length) {
            const defDims = (groupsMeta.default_groups_config && groupsMeta.default_groups_config.enabled_dimensions) || [];
            gc.enabled_dimensions = defDims.length ? defDims.slice() : ['housing', 'batch_cycle'];
          }
          if (P.species._listConfigDraft) {
            P.species._listConfigDraft.poultry_organization = nextGMode !== 'none';
            if (nextGMode !== 'none' && P.species._listConfigDraft.display_mode === 'number') {
              P.species._listConfigDraft.display_mode = 'groups';
            }
            ss.list_config = Object.assign({}, P.species._listConfigDraft);
          }
          ss.groups_config = cloneObj(gc);
          call('save_species_settings', sp.code, {
            list_config: P.species._listConfigDraft ? Object.assign({}, P.species._listConfigDraft) : undefined,
            groups_config: cloneObj(gc),
          })
            .then(() => { GT.toast(t('Mode de groupement enregistré.')); GT.rerender(); })
            .catch(err => { GT.toast(err.message, { error: true }); });
          return;
        }
        const gcDimEl = e.target.closest('[data-gc-dim]');
        if (gcDimEl) {
          if (e.type !== 'change') return;
          const gc = ensureGroupsDraft();
          const dk = gcDimEl.dataset.gcDim;
          const set = new Set(gc.enabled_dimensions);
          if (gcDimEl.checked) set.add(dk);
          else set.delete(dk);
          gc.enabled_dimensions = Array.from(set);
          gc.scale_preset = '';
          if (gcDimEl.checked && ['purpose', 'age_stage', 'sex'].includes(dk) && !Array.isArray(gc.dimension_options[dk])) {
            const fbOpts = dk === 'purpose'
              ? (listMeta.divisions && listMeta.divisions.purpose) || []
              : (dk === 'age_stage'
                ? (listMeta.divisions && listMeta.divisions.stage) || []
                : (listMeta.divisions && listMeta.divisions.sex) || []);
            gc.dimension_options[dk] = cloneObj(fbOpts);
          }
          ss.groups_config = cloneObj(gc);
          GT.rerender();
          return;
        }
        const optFrEl = e.target.closest('[data-gc-opt-fr]');
        if (optFrEl) {
          const [dk, idxStr] = optFrEl.dataset.gcOptFr.split(':');
          const gc = ensureGroupsDraft();
          const list = Array.isArray(gc.dimension_options[dk]) ? gc.dimension_options[dk] : [];
          const item = list[Number(idxStr)];
          if (item) {
            item.label_fr = optFrEl.value;
            if (!item.key && typeof PB.slugify === 'function') item.key = PB.slugify(optFrEl.value, 'opt');
          }
          return;
        }
        const optArEl = e.target.closest('[data-gc-opt-ar]');
        if (optArEl) {
          const [dk, idxStr] = optArEl.dataset.gcOptAr.split(':');
          const gc = ensureGroupsDraft();
          const list = Array.isArray(gc.dimension_options[dk]) ? gc.dimension_options[dk] : [];
          const item = list[Number(idxStr)];
          if (item) item.label_ar = optArEl.value;
          return;
        }
        const cdimFrEl = e.target.closest('[data-gc-cdim-fr]');
        if (cdimFrEl) {
          const gc = ensureGroupsDraft();
          const item = gc.custom_dimensions[Number(cdimFrEl.dataset.gcCdimFr)];
          if (item) {
            item.label_fr = cdimFrEl.value;
            if (!item.key && typeof PB.slugify === 'function') item.key = PB.slugify(cdimFrEl.value, 'crit');
          }
          return;
        }
        const cdimArEl = e.target.closest('[data-gc-cdim-ar]');
        if (cdimArEl) {
          const gc = ensureGroupsDraft();
          const item = gc.custom_dimensions[Number(cdimArEl.dataset.gcCdimAr)];
          if (item) item.label_ar = cdimArEl.value;
          return;
        }
        const cdimOptsEl = e.target.closest('[data-gc-cdim-opts]');
        if (cdimOptsEl) {
          const gc = ensureGroupsDraft();
          const item = gc.custom_dimensions[Number(cdimOptsEl.dataset.gcCdimOpts)];
          if (item) {
            item.options = String(cdimOptsEl.value || '')
              .split(',')
              .map(s => s.trim())
              .filter(Boolean)
              .map(lbl => ({
                key: typeof PB.slugify === 'function' ? PB.slugify(lbl, 'opt') : lbl.toLowerCase().replace(/[^a-z0-9_]+/g, '_'),
                label_fr: lbl,
                label_ar: lbl,
              }));
          }
          return;
        }
        const modEl = e.target.closest('[data-sp-module]');
        if (modEl && P.species._modulesDraft) {
          const mKey = modEl.dataset.spModule;
          const val = !!modEl.checked;
          P.species._modulesDraft[mKey] = val;
          if (mKey === 'groups') P.species._modulesDraft.habitats = val;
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
        const ovDonutBtn = e.target.closest('[data-sp-ov-donut]');
        if (ovDonutBtn) {
          const mode = ovDonutBtn.dataset.spOvDonut;
          if (mode && mode !== P.species._ovDonutMode) {
            P.species._ovDonutMode = mode;
            GT.rerender();
          }
          return;
        }
        const ovTrendBtn = e.target.closest('[data-sp-ov-trend]');
        if (ovTrendBtn) {
          const mode = ovTrendBtn.dataset.spOvTrend;
          if (mode && mode !== P.species._ovTrendMode) {
            P.species._ovTrendMode = mode;
            GT.rerender();
          }
          return;
        }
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
            stage_key: '', stage: '', age_range_days: '', vaccine_or_protocol: '', isolation_days: 7, withdrawal_days: 0, repeat_days: 0, notes: '',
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
        const gcPresetBtn = e.target.closest('[data-gc-preset]');
        if (gcPresetBtn) {
          const pKey = gcPresetBtn.dataset.gcPreset;
          const preset = (groupsMeta.scale_presets || []).find(pr => pr.key === pKey);
          if (preset) {
            if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
            const gc = P.species._groupsConfigDraft;
            gc.grouping_mode = preset.grouping_mode || 'none';
            gc.enabled_dimensions = Array.isArray(preset.enabled_dimensions) ? preset.enabled_dimensions.slice() : [];
            gc.scale_preset = preset.key;
            if (!P.species._listConfigDraft) P.species._listConfigDraft = resolveListConfig(ss.list_config, listMeta);
            P.species._listConfigDraft.display_mode = preset.display_mode || (gc.grouping_mode === 'none' ? 'number' : 'groups');
            P.species._listConfigDraft.poultry_organization = gc.grouping_mode !== 'none';
            ss.list_config = Object.assign({}, P.species._listConfigDraft);
            ss.groups_config = cloneObj(gc);
            call('save_species_settings', sp.code, {
              list_config: Object.assign({}, P.species._listConfigDraft),
              groups_config: cloneObj(gc),
            })
              .then(() => { GT.toast(t('Profil de groupes appliqué.')); GT.rerender(); })
              .catch(err => { GT.toast(err.message, { error: true }); });
          }
          return;
        }
        const gcAddOptBtn = e.target.closest('[data-gc-add-opt]');
        if (gcAddOptBtn) {
          const dk = gcAddOptBtn.dataset.gcAddOpt;
          if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
          const gc = P.species._groupsConfigDraft;
          if (!gc.dimension_options || typeof gc.dimension_options !== 'object') gc.dimension_options = {};
          if (!Array.isArray(gc.dimension_options[dk])) {
            const fbOpts = dk === 'purpose'
              ? (listMeta.divisions && listMeta.divisions.purpose) || []
              : (dk === 'age_stage'
                ? (listMeta.divisions && listMeta.divisions.stage) || []
                : (listMeta.divisions && listMeta.divisions.sex) || []);
            gc.dimension_options[dk] = cloneObj(fbOpts);
          }
          const idx = gc.dimension_options[dk].length + 1;
          gc.dimension_options[dk].push({ key: `opt_${idx}`, label_fr: '', label_ar: '' });
          GT.rerender();
          return;
        }
        const gcDelOptBtn = e.target.closest('[data-gc-del-opt]');
        if (gcDelOptBtn) {
          const [dk, idxStr] = gcDelOptBtn.dataset.gcDelOpt.split(':');
          if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
          const gc = P.species._groupsConfigDraft;
          if (!gc.dimension_options || typeof gc.dimension_options !== 'object') gc.dimension_options = {};
          if (!Array.isArray(gc.dimension_options[dk])) {
            const fbOpts = dk === 'purpose'
              ? (listMeta.divisions && listMeta.divisions.purpose) || []
              : (dk === 'age_stage'
                ? (listMeta.divisions && listMeta.divisions.stage) || []
                : (listMeta.divisions && listMeta.divisions.sex) || []);
            gc.dimension_options[dk] = cloneObj(fbOpts);
          }
          const delIdx = Number(idxStr);
          gc.dimension_options[dk] = gc.dimension_options[dk].filter((_, i) => i !== delIdx);
          GT.rerender();
          return;
        }
        if (e.target.closest('[data-gc-add-cdim]')) {
          if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
          const gc = P.species._groupsConfigDraft;
          if (!Array.isArray(gc.custom_dimensions)) gc.custom_dimensions = [];
          if (!Array.isArray(gc.enabled_dimensions)) gc.enabled_dimensions = [];
          if (!gc.enabled_dimensions.includes('custom')) gc.enabled_dimensions.push('custom');
          gc.custom_dimensions.push({ key: `crit_${gc.custom_dimensions.length + 1}`, label_fr: '', label_ar: '', options: [] });
          GT.rerender();
          return;
        }
        const gcDelCdimBtn = e.target.closest('[data-gc-del-cdim]');
        if (gcDelCdimBtn) {
          const delIdx = Number(gcDelCdimBtn.dataset.gcDelCdim);
          if (!P.species._groupsConfigDraft) P.species._groupsConfigDraft = resolveGroupsConfig(ss.groups_config, groupsMeta);
          const gc = P.species._groupsConfigDraft;
          gc.custom_dimensions = (gc.custom_dimensions || []).filter((_, i) => i !== delIdx);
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
            P.species._listConfigDraft = null;
            P.species._groupsConfigDraft = null;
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
            P.species._listConfigDraft = null;
            P.species._groupsConfigDraft = null;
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
        const hcDeltaBtn = e.target.closest('[data-hc-delta]');
        if (hcDeltaBtn) {
          const deltaVal = Number(hcDeltaBtn.dataset.hcDelta);
          try {
            await call('set_species_headcount', sp.code, null, deltaVal);
            GT.toast(t('Effectif mis à jour.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('[data-hc-apply]')) {
          const inp = $('[data-hc-input]', root);
          const rawVal = inp ? inp.value : '';
          const parsed = Number(rawVal);
          if (rawVal === '' || Number.isNaN(parsed) || parsed < 0) {
            GT.toast(t('Saisissez un effectif valide (0 ou plus).'), { error: true });
            return;
          }
          try {
            await call('set_species_headcount', sp.code, Math.round(parsed), null);
            GT.toast(t('Effectif mis à jour.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const toggleStatusBtn = e.target.closest('[data-toggle-animal-status]');
        if (toggleStatusBtn) {
          const rid = +toggleStatusBtn.dataset.toggleAnimalStatus;
          const nextSt = toggleStatusBtn.dataset.nextStatus || 'closed';
          try {
            await call('set_species_animal_status', rid, nextSt);
            GT.toast(t(nextSt === 'closed' ? 'Lot clôturé.' : 'Lot réouvert.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        const insemBtn = e.target.closest('[data-species-inseminations]');
        if (insemBtn) {
          if (typeof GT.openInseminationsModal === 'function') {
            GT.openInseminationsModal(sp.code, +insemBtn.dataset.speciesInseminations);
          }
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
          try { await call('delete_species_health', +dhl.dataset.delHealth); GT.toast(t('Supprimé.')); GT.refresh(); } catch (err) { GT.toast(err.message, { error: true }); }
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
            P.species._listConfigDraft = null;
            P.species._groupsConfigDraft = null;
            GT.toast(t('Modèle appliqué.'));
            if (GT.refreshMeta) await GT.refreshMeta();
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
          return;
        }
        if (e.target.closest('[data-sp-sync-stage-tasks]')) {
          try {
            const res = await call('sync_stage_health_tasks', sp.code);
            if (res && (res.updated || res.cleaned)) {
              GT.toast(t('{c} créée(s), {u} mise(s) à jour, {n} nettoyée(s).', { c: res.created || 0, u: res.updated || 0, n: res.cleaned || 0 }));
            } else {
              GT.toast(t('{n} tâche(s) générée(s).', { n: (res && res.created) || 0 }));
            }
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
          if (BL.openWeightModal) BL.openWeightModal(d, null);
          return;
        }
        const editW = e.target.closest('[data-edit-weight]');
        if (editW) {
          const weightsList = (d.growthSummary && d.growthSummary.weights) || [];
          const wRow = weightsList.find(x => String(x.id) === editW.dataset.editWeight);
          if (wRow && BL.openWeightModal) BL.openWeightModal(d, wRow);
          return;
        }
        const delW = e.target.closest('[data-del-weight]');
        if (delW) {
          if (!await GT.confirm(t('Supprimer cette pesée ?'), { danger: true })) return;
          try {
            await call('delete_species_weight', sp.code, +delW.dataset.delWeight);
            GT.toast(t('Pesée supprimée.'));
            GT.refresh();
          } catch (err) { GT.toast(err.message, { error: true }); }
        }
      });

      const hcInputEl = $('[data-hc-input]', root);
      if (hcInputEl) {
        hcInputEl.addEventListener('keydown', (e) => {
          if (e.key === 'Enter') {
            e.preventDefault();
            const applyBtn = $('[data-hc-apply]', root);
            if (applyBtn) applyBtn.click();
          }
        });
      }

      const genSel = $('[data-gen-animal-select]', root);
      if (genSel) {
        genSel.addEventListener('change', () => {
          const val = genSel.value;
          location.hash = val ? `#/species/${sp.code}/genealogy/${val}` : `#/species/${sp.code}/genealogy`;
        });
      }

      const growthSel = $('[data-growth-animal-select]', root);
      if (growthSel) {
        growthSel.addEventListener('change', () => {
          P.species._growthAnimalId = growthSel.value || '';
          GT.rerender();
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
